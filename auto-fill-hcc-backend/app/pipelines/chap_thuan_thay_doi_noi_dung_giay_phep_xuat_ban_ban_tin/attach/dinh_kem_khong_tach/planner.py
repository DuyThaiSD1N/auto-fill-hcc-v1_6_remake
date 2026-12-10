"""Đính kèm [Bộ VHTTDL] Chấp thuận thay đổi nội dung ghi trong giấy phép xuất bản bản tin (1.009386) — chế độ KHÔNG tách.

Cổng `dichvucong.bvhttdl.gov.vn` — form và bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. Bảng có 3 dòng, mỗi dòng
một `<app-upload-flie-multi>` → engine FE `fixed-slot` (slotIndex = thứ tự input file), cả 3 dòng Bản chính, không có
dòng "Giấy tờ khác":

  0 : Văn bản đề nghị thay đổi của cơ quan, tổ chức
  1 : Mẫu trình bày tên gọi bản tin (bản màu) … bản dịch tiếng Việt được công chứng (tên gọi bằng tiếng nước ngoài)
  2 : Tài liệu chứng minh đáp ứng điều kiện quy định tại khoản 1 Điều 14 Thông tư số 20/2026/TT-BVHTTDL

Ảnh ánh xạ của file mapping: mỗi tệp một dòng, không tách, không gộp chéo; tệp tài liệu chứng minh gộp danh mục + quyết
định giao nhiệm vụ + bản sao văn bằng → đính nguyên tệp vào dòng 3. CCCD (nếu tải lên để điền) → dòng 3 cùng giấy tờ của
người chịu trách nhiệm; giấy ngoài danh mục (giấy ủy quyền, giấy phép đã cấp…) → dòng 1 kèm cảnh báo. Tệp mở đầu bằng
Văn bản đề nghị mà gộp cả mẫu trình bày / tài liệu chứng minh (thấy tiêu đề phía sau, hoặc LLM trả alsoTypes) → đính thêm
vào dòng đó khi dòng đó chưa có tệp riêng. Trang "Chi tiết thủ tục hành chính" / giấy thủ tục khác → không đính.

Phân loại: LLM trước; LLM không trả (lỗi / OCR rỗng) thì dự phòng theo tiêu đề trên OCR, cuối cùng theo tên tệp.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.pipelines.cap_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.attach.dinh_kem_khong_tach import (
    planner as _ttdt,
)
from app.pipelines.cong_nhan_diem_du_lich.attach.dinh_kem_khong_tach.planner import (
    _canon,
    _dedupe_names,
    _fold,
    _other_name,
)
from app.process.schemas import FileItem

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_CLASSIFY_PAGES = 6

T_VB = "van_ban_de_nghi"
T_MAU = "mau_trinh_bay"
T_CHUNG_MINH = "chung_minh_dieu_kien"
T_CCCD = "cccd"
T_KHONG_LQ = "khong_lien_quan"
T_OTHER = "other"

ROW_VB, ROW_MAU, ROW_CHUNG_MINH = 0, 1, 2
SLOT_TEXTS = {
    ROW_VB: "Văn bản đề nghị thay đổi của cơ quan, tổ chức",
    ROW_MAU: "Mẫu trình bày tên gọi bản tin (bản màu) đáp ứng điều kiện quy định tại điểm b khoản 2 Điều 14 Thông tư số "
             "20/2026/TT-BVHTTDL ngày 30/6/2026, bản dịch tiếng Việt được công chứng (đối với tên gọi bản tin thể hiện "
             "bằng tiếng nước ngoài)",
    ROW_CHUNG_MINH: "Tài liệu chứng minh đáp ứng điều kiện quy định tại khoản 1 Điều 14 Thông tư số 20/2026/TT-BVHTTDL "
                    "ngày 30/6/2026",
}
ROW_LOAI_BAN = {ROW_VB: "Bản chính", ROW_MAU: "Bản chính", ROW_CHUNG_MINH: "Bản chính"}
ROW_DISPLAY = {
    ROW_VB: "Văn bản đề nghị thay đổi",
    ROW_MAU: "Mẫu trình bày tên gọi bản tin",
    ROW_CHUNG_MINH: "Tài liệu chứng minh điều kiện",
}

ROUTES: dict[str, int] = {
    T_VB: ROW_VB, T_MAU: ROW_MAU, T_CHUNG_MINH: ROW_CHUNG_MINH, T_CCCD: ROW_CHUNG_MINH, T_OTHER: ROW_VB,
}
DISPLAY = {
    T_VB: ROW_DISPLAY[ROW_VB],
    T_MAU: ROW_DISPLAY[ROW_MAU],
    T_CHUNG_MINH: ROW_DISPLAY[ROW_CHUNG_MINH],
    T_CCCD: "Căn cước công dân",
}
_ALLOWED = set(ROUTES) | {T_KHONG_LQ}
_GOP_DUOC = {T_VB, T_MAU, T_CHUNG_MINH}

# Dự phòng khi LLM không trả: tiêu đề (chữ đã bỏ dấu); dấu hiệu SỚM NHẤT là loại chính. Mẫu trình bày / danh mục ghi
# "(Kèm theo Công văn … đề nghị chấp thuận thay đổi…)" SAU tiêu đề của chính nó nên vẫn ra đúng loại.
_DAU_HIEU: tuple[tuple[str, str], ...] = (
    (r"de nghi chap thuan thay doi noi dung|van ban de nghi thay doi", T_VB),
    (r"mau trinh bay ten goi|mang\W?set", T_MAU),
    (r"tai lieu chung minh dap ung dieu kien|giao nhiem vu chiu trach nhiem xuat ban"
     r"|\bbang (thac si|ky su|cu nhan|tien si|tot nghiep)|so yeu ly lich", T_CHUNG_MINH),
    (r"chi tiet thu tuc hanh chinh", T_KHONG_LQ),
    (r"can cuoc cong dan|\bcan cuoc\b", T_CCCD),
)
_HEAD_CHARS = 1500
# Tiêu đề IN HOA của giấy đứng sau Văn bản đề nghị (mục "Hồ sơ kèm theo" chỉ nhắc bằng chữ thường).
_TIEU_DE_SAU: tuple[tuple[str, str], ...] = (
    (r"MẪU TRÌNH BÀY TÊN GỌI", T_MAU),
    (r"DANH MỤC TÀI LIỆU CHỨNG MINH|BẰNG (THẠC SĨ|KỸ SƯ|CỬ NHÂN|TIẾN SĨ|TỐT NGHIỆP)", T_CHUNG_MINH),
)

_TEN_TEP: tuple[tuple[str, str], ...] = (
    ("chitietthutuc", T_KHONG_LQ),
    ("mautrinhbay", T_MAU),
    ("tengoibantin", T_MAU),
    ("mangset", T_MAU),
    ("chungminh", T_CHUNG_MINH),
    ("dieukien", T_CHUNG_MINH),
    ("vanbang", T_CHUNG_MINH),
    ("vanbandenghi", T_VB),
    ("denghithaydoi", T_VB),
    ("congvan", T_VB),
    ("cancuoc", T_CCCD),
    ("cccd", T_CCCD),
)


def normalize_doc_type(value: Any) -> str:
    canon = _canon(value)
    for doc_type in _ALLOWED:
        if canon == _canon(doc_type):
            return doc_type
    return T_OTHER


def _normalize_also(values: Any, primary: str) -> list[str]:
    if not isinstance(values, list):
        return []
    out: list[str] = []
    for value in values:
        doc_type = normalize_doc_type(value)
        if doc_type in _GOP_DUOC and doc_type != primary and doc_type not in out:
            out.append(doc_type)
    return out


def loai_theo_tieu_de(text: str) -> str | None:
    head = _fold(text)[:_HEAD_CHARS]
    best: tuple[int, str] | None = None
    for pattern, doc_type in _DAU_HIEU:
        match = re.search(pattern, head)
        if match and (best is None or match.start() < best[0]):
            best = (match.start(), doc_type)
    return best[1] if best else None


def gop_theo_tieu_de(text: str, primary: str) -> list[str]:
    """Văn bản đề nghị đứng đầu mà phía sau có TIÊU ĐỀ IN HOA của giấy khác trong danh mục → tệp gộp cả giấy đó."""
    if primary != T_VB:
        return []
    return [t for pattern, t in _TIEU_DE_SAU if re.search(pattern, str(text or ""))]


def loai_theo_ten_tep(file_name: str) -> str | None:
    compact = re.sub(r"[^a-z0-9]", "", _fold(PurePath(file_name).stem))
    return next((doc_type for key, doc_type in _TEN_TEP if key in compact), None)


async def _classify_with_llm(documents, errors=None, titles=None):
    """Dùng chung vòng gọi LLM từng tệp của bản 2.001098, chỉ đổi prompt + bộ chuẩn hoá loại."""
    return await _ttdt.classify_with(
        documents, SYSTEM_PROMPT, build_user_prompt, normalize_doc_type, _normalize_also, errors, titles)


def _item(index: int, file_name: str, slot_index: int, document_name: str, doc_type: str) -> dict:
    return {
        "fileIndex": index,
        "fileName": file_name,
        "documentName": document_name,
        "componentName": SLOT_TEXTS[slot_index],
        "loaiBan": ROW_LOAI_BAN[slot_index],
        "target": "fixed-slot",
        "needsAddComponent": False,
        # Cố ý không trùng FIXED_SLOT_KEYWORDS của extension để FE đi thẳng theo slotIndex.
        "slotKey": f"ctgpbt_{doc_type}",
        "slotIndex": slot_index,
        "slotName": SLOT_TEXTS[slot_index],
        "detectedType": doc_type,
    }


def build_plan_items(
    files: list[dict],
    texts: dict[int, str] | None = None,
    llm_types: dict[int, tuple[str, list[str]] | str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    texts = texts or {}
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}

    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    seen_data: dict[str, str] = {}
    resolved: list[tuple[int, str, str, list[str]]] = []

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        data = str(file.get("dataUrl") or "")
        if data and data in seen_data:
            warnings.append(f"Tệp '{file_name}' trùng nội dung với '{seen_data[data]}' — chỉ đính một lần.")
            classified.append({"fileName": file_name, "docType": None, "source": "duplicate", "skipped": True})
            continue
        if data:
            seen_data[data] = file_name

        raw = llm_types.get(index)
        if raw is not None:
            doc_type, also = raw if isinstance(raw, tuple) else (raw, [])
            doc_type = normalize_doc_type(doc_type)
            also = _normalize_also(also, doc_type)
            source = "llm"
        elif (rule := loai_theo_tieu_de(texts.get(index, ""))) is not None:
            doc_type, also, source = rule, gop_theo_tieu_de(texts.get(index, ""), rule), "ocr"
        elif (rule := loai_theo_ten_tep(file_name)) is not None:
            doc_type, also, source = rule, [], "filename"
        else:
            doc_type, also, source = T_OTHER, [], "default"

        if doc_type == T_KHONG_LQ:
            warnings.append(
                f"Không đính '{file_name}': là trang chi tiết thủ tục / giấy của thủ tục khác, không thuộc hồ sơ chấp thuận "
                "thay đổi nội dung giấy phép xuất bản bản tin."
            )
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "skipped": True})
            continue
        resolved.append((index, file_name, doc_type, also))
        classified.append({"fileName": file_name, "docType": doc_type, "alsoTypes": also, "source": source,
                           "slotIndex": ROUTES[doc_type]})

    own_rows = {ROUTES[doc_type] for _, _, doc_type, _ in resolved if doc_type != T_OTHER}
    covered: set[int] = set()
    for index, file_name, doc_type, also in resolved:
        slot = ROUTES[doc_type]
        if doc_type == T_OTHER:
            name = _other_name(file_name, llm_titles.get(index))
            warnings.append(
                f"'{file_name}' không thuộc 3 thành phần hồ sơ (bảng không có dòng \"Giấy tờ khác\") — đã đính vào dòng 1 "
                "\"Văn bản đề nghị thay đổi\", cán bộ kiểm tra."
            )
        else:
            name = DISPLAY[doc_type]
        attachments.append(_item(index, file_name, slot, name, doc_type))
        for row in sorted({ROUTES[t] for t in also} - {slot} - own_rows - covered):
            covered.add(row)
            gop_type = next(t for t in also if ROUTES[t] == row)
            attachments.append(_item(index, file_name, row, ROW_DISPLAY[row], gop_type))
            warnings.append(
                f"Tệp '{file_name}' gộp nhiều thành phần hồ sơ — đã đính chung tệp này vào cả dòng \"{ROW_DISPLAY[row]}\". "
                "Bật cài đặt \"Tách giấy tờ\" để mỗi dòng chỉ nhận đúng trang của giấy đó."
            )

    _dedupe_names(attachments)
    # Giấy ngoài danh mục nằm nhờ dòng 1 không thay được Văn bản đề nghị.
    filled = {item["slotIndex"] for item in attachments if item["detectedType"] != T_OTHER}
    if resolved:
        for row, why in (
            (ROW_VB, ""),
            (ROW_MAU, " (bắt buộc khi đổi tên bản tin)"),
            (ROW_CHUNG_MINH, " (bắt buộc khi đổi người chịu trách nhiệm xuất bản)"),
        ):
            if row not in filled:
                warnings.append(f"Thiếu {ROW_DISPLAY[row]} — dòng {row + 1}{why} của bảng thành phần hồ sơ đang trống.")
    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    errors: list[str] = []

    from app.services import ocr
    from app.services.pdf_utils import trim_files_for_classify

    started = time.monotonic()
    ocr_input = [(i, f) for i, f in enumerate(trim_files_for_classify(raw_files, _CLASSIFY_PAGES))
                 if f.get("type") in _OCR_TYPES]
    ocr_results = await ocr.ocr_per_file([f for _, f in ocr_input]) if ocr_input else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    texts: dict[int, str] = {}
    for (index, _), item in zip(ocr_input, ocr_results):
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")
        if str(item.get("text") or "").strip():
            texts[index] = str(item["text"])

    llm_documents = [{"index": index, "text": text} for index, text in sorted(texts.items())]
    started = time.monotonic()
    llm_types: dict[int, tuple[str, list[str]]] = {}
    llm_titles: dict[int, str] = {}
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents, errors, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, texts, llm_types, llm_titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [raw_files[i]["name"] for i in texts],
            "llmDocuments": [raw_files[d["index"]]["name"] for d in llm_documents],
            "classified": classified,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
