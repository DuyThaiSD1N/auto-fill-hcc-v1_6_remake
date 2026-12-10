"""Đính kèm [Bộ VHTTDL] Đăng cai tổ chức giải thi đấu vô địch từng môn thể thao cấp tỉnh (1.001782) — chế độ KHÔNG tách.

Cổng `dichvucong.bvhttdl.gov.vn` — form và bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. Bảng có 3 dòng, mỗi dòng
một `<app-upload-flie-multi>` → engine FE `fixed-slot` (slotIndex = thứ tự input file), cả 3 dòng Bản chính, không có
dòng "Giấy tờ khác". Thứ tự dòng trên cổng KHÁC thứ tự hồ sơ (Đơn đứng thứ hai):

  0 : Điều lệ giải thể thao
  1 : Đơn xin đăng cai tổ chức (nêu rõ tên giải, mục đích, thời gian, địa điểm, số vận động viên, cơ sở vật chất, trang
      thiết bị kỹ thuật, nguồn tài chính, biện pháp bảo đảm an toàn, trật tự)
  2 : Chương trình thi đấu

Ảnh ánh xạ của file mapping: mỗi giấy một dòng; MỘT tệp scan chứa cả 3 giấy (Đơn trang 1–4, Điều lệ 5–9, Chương trình
10–12) → đính chung tệp đó vào cả 3 dòng ("đính kèm chung", không tách). Tệp mở đầu bằng một giấy mà gộp giấy khác (LLM
trả alsoTypes, hoặc thấy tiêu đề IN HOA của giấy đó phía sau) → đính thêm vào dòng của giấy đó khi dòng chưa có tệp riêng.
LLM phân loại chỉ đọc 14.000 ký tự đầu mỗi tệp, nên tiêu đề IN HOA của giấy đi sau luôn được dò thêm trên toàn bộ chữ OCR.
CCCD (nếu tải lên để điền) → dòng Đơn; giấy ngoài danh mục → dòng Đơn kèm cảnh báo. Trang "Chi tiết thủ tục hành chính" /
giấy thủ tục khác → không đính.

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
# Hồ sơ mẫu gộp cả 3 giấy trong một tệp 12 trang, Chương trình thi đấu bắt đầu ở trang 10 → đọc đủ 12 trang mới thấy.
_CLASSIFY_PAGES = 12

T_DON = "don_dang_cai"
T_DIEU_LE = "dieu_le"
T_CHUONG_TRINH = "chuong_trinh_thi_dau"
T_CCCD = "cccd"
T_KHONG_LQ = "khong_lien_quan"
T_OTHER = "other"

ROW_DIEU_LE, ROW_DON, ROW_CHUONG_TRINH = 0, 1, 2
SLOT_TEXTS = {
    ROW_DIEU_LE: "Điều lệ giải thể thao",
    ROW_DON: "Đơn xin đăng cai tổ chức, trong đó nêu rõ tên giải thi đấu, mục đích, thời gian, địa điểm, số lượng vận động "
             "viên tham gia hoạt động, cơ sở vật chất, trang thiết bị kỹ thuật, nguồn tài chính và các giải pháp bảo đảm "
             "an toàn, trật tự khi tổ chức",
    ROW_CHUONG_TRINH: "Chương trình thi đấu",
}
ROW_LOAI_BAN = {ROW_DIEU_LE: "Bản chính", ROW_DON: "Bản chính", ROW_CHUONG_TRINH: "Bản chính"}
ROW_DISPLAY = {
    ROW_DIEU_LE: "Điều lệ giải thể thao",
    ROW_DON: "Đơn xin đăng cai tổ chức giải thi đấu",
    ROW_CHUONG_TRINH: "Chương trình thi đấu",
}

ROUTES: dict[str, int] = {
    T_DIEU_LE: ROW_DIEU_LE, T_DON: ROW_DON, T_CHUONG_TRINH: ROW_CHUONG_TRINH, T_CCCD: ROW_DON, T_OTHER: ROW_DON,
}
DISPLAY = {
    T_DIEU_LE: ROW_DISPLAY[ROW_DIEU_LE],
    T_DON: ROW_DISPLAY[ROW_DON],
    T_CHUONG_TRINH: ROW_DISPLAY[ROW_CHUONG_TRINH],
    T_CCCD: "Căn cước công dân",
}
_ALLOWED = set(ROUTES) | {T_KHONG_LQ}
_GOP_DUOC = {T_DON, T_DIEU_LE, T_CHUONG_TRINH}

# Dự phòng khi LLM không trả: tiêu đề (chữ đã bỏ dấu); dấu hiệu SỚM NHẤT là loại chính.
_DAU_HIEU: tuple[tuple[str, str], ...] = (
    (r"don xin dang cai|de nghi (cho phep )?dang cai to chuc", T_DON),
    (r"(^|\n)\s*dieu le\s*(\n|giai)", T_DIEU_LE),
    (r"chuong trinh thi dau|lich thi dau", T_CHUONG_TRINH),
    (r"chi tiet thu tuc hanh chinh", T_KHONG_LQ),
    (r"can cuoc cong dan|\bcan cuoc\b", T_CCCD),
)
_HEAD_CHARS = 1500
# Tiêu đề IN HOA đứng riêng dòng của giấy khác trong cùng tệp (mục "Hồ sơ kèm theo" chỉ nhắc bằng chữ thường).
_TIEU_DE_SAU: tuple[tuple[str, str], ...] = (
    (r"ĐƠN XIN ĐĂNG CAI", T_DON),
    (r"(?m)^\s*ĐIỀU LỆ\s*$", T_DIEU_LE),
    (r"(?m)^\s*(CHƯƠNG TRÌNH|LỊCH) THI ĐẤU\s*$", T_CHUONG_TRINH),
)

_TEN_TEP: tuple[tuple[str, str], ...] = (
    ("chitietthutuc", T_KHONG_LQ),
    ("dieule", T_DIEU_LE),
    ("chuongtrinh", T_CHUONG_TRINH),
    ("lichthidau", T_CHUONG_TRINH),
    ("dangcai", T_DON),
    ("donxin", T_DON),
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
    """Phía sau giấy đầu có TIÊU ĐỀ IN HOA của giấy khác trong danh mục → tệp gộp cả giấy đó."""
    if primary not in _GOP_DUOC:
        return []
    return [t for pattern, t in _TIEU_DE_SAU if t != primary and re.search(pattern, str(text or ""))]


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
        "slotKey": f"dcgtt_{doc_type}",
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
            # LLM chỉ đọc 14.000 ký tự đầu (tệp gộp 12 trang bị cắt trước Chương trình thi đấu) → cộng thêm tiêu đề IN HOA
            # đứng riêng dòng tìm trên TOÀN BỘ chữ OCR.
            also = _normalize_also(list(also or []) + gop_theo_tieu_de(texts.get(index, ""), doc_type), doc_type)
            source = "llm"
        elif (rule := loai_theo_tieu_de(texts.get(index, ""))) is not None:
            doc_type, also, source = rule, gop_theo_tieu_de(texts.get(index, ""), rule), "ocr"
        elif (rule := loai_theo_ten_tep(file_name)) is not None:
            doc_type, also, source = rule, [], "filename"
        else:
            doc_type, also, source = T_OTHER, [], "default"

        if doc_type == T_KHONG_LQ:
            warnings.append(
                f"Không đính '{file_name}': là trang chi tiết thủ tục / giấy của thủ tục khác, không thuộc hồ sơ đăng cai "
                "tổ chức giải thi đấu."
            )
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "skipped": True})
            continue
        resolved.append((index, file_name, doc_type, also))
        classified.append({"fileName": file_name, "docType": doc_type, "alsoTypes": also, "source": source,
                           "slotIndex": ROUTES[doc_type]})

    own_rows = {ROUTES[doc_type] for _, _, doc_type, _ in resolved if doc_type in _GOP_DUOC}
    covered: set[int] = set()
    for index, file_name, doc_type, also in resolved:
        slot = ROUTES[doc_type]
        if doc_type == T_OTHER:
            name = _other_name(file_name, llm_titles.get(index))
            warnings.append(
                f"'{file_name}' không thuộc 3 thành phần hồ sơ (bảng không có dòng \"Giấy tờ khác\") — đã đính vào dòng 2 "
                f"\"{ROW_DISPLAY[ROW_DON]}\", cán bộ kiểm tra."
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
    # CCCD / giấy ngoài danh mục nằm nhờ dòng Đơn không thay được Đơn.
    filled = {item["slotIndex"] for item in attachments if item["detectedType"] in _GOP_DUOC}
    if resolved:
        for row in (ROW_DIEU_LE, ROW_DON, ROW_CHUONG_TRINH):
            if row not in filled:
                warnings.append(
                    f"Thiếu {ROW_DISPLAY[row]} — dòng {row + 1} (bắt buộc) của bảng thành phần hồ sơ đang trống.")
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
