"""Đính kèm [Bộ VHTTDL] Sửa đổi, bổ sung giấy phép thiết lập trang TTĐT tổng hợp (1.005452) — chế độ KHÔNG tách.

Cổng `dichvucong.bvhttdl.gov.vn` — form và bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. Bảng có 2 dòng, mỗi dòng
một `<app-upload-flie-multi>` → engine FE `fixed-slot` (slotIndex = thứ tự input file):

  0 : Các tài liệu chứng minh có liên quan (nếu có)                                       (Bản sao, không bắt buộc)
  1 : Đơn đề nghị sửa đổi, bổ sung giấy phép … theo Mẫu số 22 … NĐ 147/2024/NĐ-CP       (Bản chính, bắt buộc)

Ảnh ánh xạ của file mapping: tệp "Các tài liệu chứng minh có liên quan" gộp 3 giấy (bản sao GCN ĐKDN, bản sao giấy phép
đã cấp, tài liệu mô tả ứng dụng) → đính nguyên tệp vào dòng 1; Đơn Mẫu 22 (2 trang) → dòng 2. Mọi giấy không phải Đơn
(GCN, giấy phép, mô tả ứng dụng, CCCD, giấy chứng minh khác) đều vào dòng 1 — bảng không có dòng "Giấy tờ khác". Tệp mở
đầu bằng Đơn mà gộp cả giấy chứng minh (thấy tiêu đề phía sau, LLM trả alsoTypes, hoặc dài hơn một Đơn) → đính thêm vào
dòng 1 khi dòng đó chưa có tệp riêng. Trang "Chi tiết thủ tục hành chính" / giấy thủ tục khác → không đính.

Phân loại: LLM trước; LLM không trả (lỗi / OCR rỗng) thì dự phòng theo tiêu đề trên OCR, cuối cùng theo tên tệp.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import _pdf_bytes, _so_trang_pdf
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
# Đơn Mẫu 22 dài 2–3 trang; tệp mở đầu bằng Đơn mà dài hơn thế là Đơn gộp giấy chứng minh.
_DON_MAX_PAGES = 4

T_DON = "don_de_nghi"
T_GCN = "gcn_dkdn"
T_GIAY_PHEP = "giay_phep"
T_MO_TA = "mo_ta_ung_dung"
T_CCCD = "cccd"
T_KHONG_LQ = "khong_lien_quan"
T_OTHER = "other"

ROW_CHUNG_MINH, ROW_DON = 0, 1
SLOT_TEXTS = {
    ROW_CHUNG_MINH: "Các tài liệu chứng minh có liên quan (nếu có).",
    ROW_DON: "Đơn đề nghị sửa đổi, bổ sung giấy phép thiết lập trang thông tin điện tử tổng hợp theo Mẫu số 22 tại Phụ "
             "lục ban hành kèm theo Nghị định số 147/2024/NĐ-CP",
}
ROW_LOAI_BAN = {ROW_CHUNG_MINH: "Bản sao", ROW_DON: "Bản chính"}
ROW_DISPLAY = {ROW_CHUNG_MINH: "Các tài liệu chứng minh có liên quan", ROW_DON: "Đơn đề nghị sửa đổi, bổ sung Mẫu 22"}

ROUTES: dict[str, int] = {
    T_DON: ROW_DON, T_GCN: ROW_CHUNG_MINH, T_GIAY_PHEP: ROW_CHUNG_MINH, T_MO_TA: ROW_CHUNG_MINH,
    T_CCCD: ROW_CHUNG_MINH, T_OTHER: ROW_CHUNG_MINH,
}
DISPLAY = {
    T_DON: ROW_DISPLAY[ROW_DON],
    T_GCN: "Bản sao Giấy chứng nhận đăng ký doanh nghiệp",
    T_GIAY_PHEP: "Bản sao Giấy phép thiết lập trang TTĐT tổng hợp",
    T_MO_TA: "Tài liệu mô tả ứng dụng",
    T_CCCD: "Căn cước công dân",
}
_ALLOWED = set(ROUTES) | {T_KHONG_LQ}
_CHUNG_MINH = {T_GCN, T_GIAY_PHEP, T_MO_TA, T_OTHER}

# Dự phòng khi LLM không trả: tiêu đề (chữ đã bỏ dấu); dấu hiệu SỚM NHẤT là loại chính.
_DAU_HIEU: tuple[tuple[str, str], ...] = (
    (r"don de nghi sua doi\W+bo sung\W+giay phep", T_DON),
    (r"giay chung nhan\W+dang ky (doanh nghiep|dau tu)", T_GCN),
    (r"(?<!bo sung )giay phep\W+thiet lap trang", T_GIAY_PHEP),
    (r"tai lieu mo ta ung dung", T_MO_TA),
    (r"chi tiet thu tuc hanh chinh", T_KHONG_LQ),
    (r"can cuoc cong dan|\bcan cuoc\b", T_CCCD),
)
_HEAD_CHARS = 1500
# Tiêu đề IN HOA của giấy chứng minh đứng sau Đơn (Đơn Phần III chỉ nhắc bằng chữ thường). Tiêu đề Đơn có "BỔ SUNG GIẤY
# PHÉP THIẾT LẬP…" → loại bằng lookbehind.
_TIEU_DE_SAU: tuple[tuple[str, str], ...] = (
    (r"GIẤY CHỨNG NHẬN ĐĂNG KÝ (DOANH NGHIỆP|ĐẦU TƯ)", T_GCN),
    (r"(?<!SUNG\s)GIẤY PHÉP\s+THIẾT LẬP TRANG", T_GIAY_PHEP),
    (r"TÀI LIỆU MÔ TẢ ỨNG DỤNG", T_MO_TA),
)

_TEN_TEP: tuple[tuple[str, str], ...] = (
    ("chitietthutuc", T_KHONG_LQ),
    ("chungminh", T_OTHER),
    ("dondenghi", T_DON),
    ("mauso22", T_DON),
    ("mau22", T_DON),
    ("gcn", T_GCN),
    ("dangkydoanhnghiep", T_GCN),
    ("giayphep", T_GIAY_PHEP),
    ("mota", T_MO_TA),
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
        if doc_type in _CHUNG_MINH | {T_DON} and doc_type != primary and doc_type not in out:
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
    """Đơn đứng đầu mà phía sau có TIÊU ĐỀ IN HOA của giấy chứng minh → tệp gộp cả giấy đó."""
    if primary != T_DON:
        return []
    return [t for pattern, t in _TIEU_DE_SAU if re.search(pattern, str(text or ""))]


def loai_theo_ten_tep(file_name: str) -> str | None:
    compact = re.sub(r"[^a-z0-9]", "", _fold(PurePath(file_name).stem))
    return next((doc_type for key, doc_type in _TEN_TEP if key in compact), None)


def _bo_gop(file: dict, doc_type: str) -> bool:
    return doc_type == T_DON and (_so_trang_pdf(_pdf_bytes(file)) or 1) > _DON_MAX_PAGES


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
        "slotKey": f"sdgpttdt_{doc_type}",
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
                f"Không đính '{file_name}': là trang chi tiết thủ tục / giấy của thủ tục khác, không thuộc hồ sơ sửa đổi, "
                "bổ sung giấy phép trang thông tin điện tử tổng hợp."
            )
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "skipped": True})
            continue
        resolved.append((index, file_name, doc_type, also))
        classified.append({"fileName": file_name, "docType": doc_type, "alsoTypes": also, "source": source,
                           "slotIndex": ROUTES[doc_type]})

    own_rows = {ROUTES[doc_type] for _, _, doc_type, _ in resolved}
    covered: set[int] = set()
    for index, file_name, doc_type, also in resolved:
        slot = ROUTES[doc_type]
        if doc_type == T_OTHER:
            name = _other_name(file_name, llm_titles.get(index)) if llm_titles.get(index) else ROW_DISPLAY[slot]
        else:
            name = DISPLAY[doc_type]
        attachments.append(_item(index, file_name, slot, name, doc_type))
        gop = {ROUTES[t] for t in also} | ({ROW_CHUNG_MINH} if _bo_gop(files[index], doc_type) else set())
        for row in sorted(gop - {slot} - own_rows - covered):
            covered.add(row)
            attachments.append(_item(index, file_name, row, ROW_DISPLAY[row], "chung_minh" if row == ROW_CHUNG_MINH
                                     else T_DON))
            warnings.append(
                f"Tệp '{file_name}' gộp Đơn với giấy chứng minh — đã đính chung tệp này vào cả dòng \"{SLOT_TEXTS[row]}\". "
                "Bật cài đặt \"Tách giấy tờ\" để mỗi dòng chỉ nhận đúng trang của giấy đó."
            )

    _dedupe_names(attachments)
    filled = {item["slotIndex"] for item in attachments}
    if resolved:
        if ROW_DON not in filled:
            warnings.append(f"Thiếu {ROW_DISPLAY[ROW_DON]} — dòng 2 (bắt buộc) của bảng thành phần hồ sơ đang trống.")
        if ROW_CHUNG_MINH not in filled:
            warnings.append(
                "Chưa có tài liệu chứng minh (dòng 1, không bắt buộc) — Đơn Phần III thường kèm bản sao Giấy chứng nhận "
                "đăng ký doanh nghiệp / giấy phép đã cấp; cán bộ kiểm tra."
            )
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
