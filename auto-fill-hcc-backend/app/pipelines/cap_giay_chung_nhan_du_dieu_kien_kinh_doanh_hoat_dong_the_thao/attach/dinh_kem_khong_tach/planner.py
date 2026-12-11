"""Đính kèm [Bộ VHTTDL] Cấp Giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao (1.002396) — chế độ KHÔNG tách.

Cổng `dichvucong.bvhttdl.gov.vn` — form và bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. Bảng có 3 dòng, mỗi dòng
một `<app-upload-flie-multi>` → engine FE `fixed-slot` (slotIndex = thứ tự input file), không có dòng "Giấy tờ khác". Thứ
tự dòng trên cổng KHÁC số thứ tự in trong tên thành phần (dòng 1 là thành phần "(3)"):

  0 : (3) Thông tin giấy chứng nhận đăng ký doanh nghiệp (khai thác CSDL quốc gia về ĐKDN) — 1 bản chính, 1 bản sao
  1 : (1) Đơn đề nghị cấp giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao (Mẫu số 02 PL III NĐ 31/2024) — bản chính
  2 : (2) Bản tóm tắt tình hình chuẩn bị các điều kiện kinh doanh (Mẫu số 3 NĐ 36/2019) — bản sao; 3 nội dung yêu cầu (đội
      ngũ nhân viên chuyên môn, vận động viên / huấn luyện viên, cơ sở vật chất) nằm chung một tệp → KHÔNG tách

Ảnh ánh xạ của file mapping: 3 thành phần → 3 tệp, mỗi dòng một tệp riêng, không có tệp dùng chung. Một tệp scan gộp nhiều
giấy (LLM trả alsoTypes, hoặc thấy tiêu đề IN HOA của giấy đó phía sau) → tắt tách thì đính chung tệp đó vào dòng của giấy
gộp khi dòng chưa có tệp riêng. CCCD / hộ chiếu của người đại diện (tải lên để điền) → dòng Đơn; giấy ngoài danh mục → dòng
Đơn kèm cảnh báo. Trang "Chi tiết thủ tục hành chính" / giấy thủ tục khác → không đính.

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

T_GCN = "gcn_dkdn"
T_DON = "don_de_nghi"
T_TOM_TAT = "ban_tom_tat"
T_CCCD = "cccd"
T_HO_CHIEU = "ho_chieu"
T_KHONG_LQ = "khong_lien_quan"
T_OTHER = "other"

ROW_GCN, ROW_DON, ROW_TOM_TAT = 0, 1, 2
SLOT_TEXTS = {
    ROW_GCN: "(3) Thông tin giấy chứng nhận đăng ký doanh nghiệp được khai thác trên cơ sở dữ liệu quốc gia về đăng ký "
             "doanh nghiệp",
    ROW_DON: "(1) Đơn đề nghị cấp giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao (theo mẫu số 02 Phụ lục III "
             "Nghị định số 31/2024/NĐ-CP ngày 15/3/2024)",
    ROW_TOM_TAT: "(2) Bản tóm tắt tình hình chuẩn bị các điều kiện kinh doanh (theo Mẫu số 3 Phụ lục Nghị định 36/2019/NĐ-CP "
                 "ngày 29/4/2019)",
}
ROW_LOAI_BAN = {ROW_GCN: "Bản chính", ROW_DON: "Bản chính", ROW_TOM_TAT: "Bản sao"}
ROW_DISPLAY = {
    ROW_GCN: "Thông tin giấy chứng nhận đăng ký doanh nghiệp",
    ROW_DON: "Đơn đề nghị cấp giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao",
    ROW_TOM_TAT: "Bản tóm tắt tình hình chuẩn bị các điều kiện kinh doanh",
}

ROUTES: dict[str, int] = {
    T_GCN: ROW_GCN, T_DON: ROW_DON, T_TOM_TAT: ROW_TOM_TAT, T_CCCD: ROW_DON, T_HO_CHIEU: ROW_DON, T_OTHER: ROW_DON,
}
DISPLAY = {
    T_GCN: ROW_DISPLAY[ROW_GCN],
    T_DON: ROW_DISPLAY[ROW_DON],
    T_TOM_TAT: ROW_DISPLAY[ROW_TOM_TAT],
    T_CCCD: "Căn cước công dân",
    T_HO_CHIEU: "Hộ chiếu",
}
_ALLOWED = set(ROUTES) | {T_KHONG_LQ}
_GOP_DUOC = {T_GCN, T_DON, T_TOM_TAT}

# Dự phòng khi LLM không trả: tiêu đề (chữ đã bỏ dấu); dấu hiệu SỚM NHẤT là loại chính.
_DAU_HIEU: tuple[tuple[str, str], ...] = (
    (r"don de nghi cap giay chung nhan du dieu kien", T_DON),
    (r"tom tat tinh hinh chuan bi|tinh hinh chuan bi cac dieu kien kinh doanh", T_TOM_TAT),
    (r"giay chung nhan dang ky doanh nghiep", T_GCN),
    (r"chi tiet thu tuc hanh chinh", T_KHONG_LQ),
    (r"can cuoc cong dan|\bcan cuoc\b", T_CCCD),
    (r"\bho chieu\b|passport", T_HO_CHIEU),
)
_HEAD_CHARS = 1500
# Tiêu đề IN HOA đứng riêng dòng của giấy khác trong cùng tệp (Đơn chỉ nhắc GCN ĐKDN bằng chữ thường ở mục 2).
_TIEU_DE_SAU: tuple[tuple[str, str], ...] = (
    (r"(?m)^\s*(THÔNG TIN )?GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP\s*$", T_GCN),
    (r"ĐƠN ĐỀ NGHỊ CẤP GIẤY CHỨNG NHẬN ĐỦ ĐIỀU KIỆN", T_DON),
    (r"TÌNH HÌNH CHUẨN BỊ CÁC ĐIỀU KIỆN KINH DOANH", T_TOM_TAT),
)

# Thứ tự quan trọng: tên tệp Đơn có chữ "GCN" ("Don de nghi cap GCN du dieu kien…") → dò Đơn trước GCN.
_TEN_TEP: tuple[tuple[str, str], ...] = (
    ("chitietthutuc", T_KHONG_LQ),
    ("tomtat", T_TOM_TAT),
    ("tinhhinhchuanbi", T_TOM_TAT),
    ("dondenghi", T_DON),
    ("dangkydoanhnghiep", T_GCN),
    ("gcndkdn", T_GCN),
    ("cancuoc", T_CCCD),
    ("cccd", T_CCCD),
    ("hochieu", T_HO_CHIEU),
    ("passport", T_HO_CHIEU),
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
        "slotKey": f"gcnthethao_{doc_type}",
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
                f"Không đính '{file_name}': là trang chi tiết thủ tục / giấy của thủ tục khác, không thuộc hồ sơ cấp Giấy "
                "chứng nhận đủ điều kiện kinh doanh hoạt động thể thao."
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
    # CCCD / hộ chiếu / giấy ngoài danh mục nằm nhờ dòng Đơn không thay được Đơn.
    filled = {item["slotIndex"] for item in attachments if item["detectedType"] in _GOP_DUOC}
    if resolved:
        for row in (ROW_GCN, ROW_DON, ROW_TOM_TAT):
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
