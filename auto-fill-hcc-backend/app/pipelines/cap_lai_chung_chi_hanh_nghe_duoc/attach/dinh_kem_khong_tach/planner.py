"""Đính kèm "Cấp lại Chứng chỉ hành nghề dược" (1.014100) — chế độ KHÔNG tách.

Cổng Bộ Y tế (bước 2 "Thành phần hồ sơ", Angular mat-table, engine FE `attp-row` như cấp CCHN dược 1.014092: tick dòng
+ rdo + input file, khớp dòng bằng substring tên giấy). Bảng 2 dòng (file mapping "Mapping Cap lai CCHN duoc - Bo Y te"):
  1) "Đơn đề nghị cấp lại Chứng chỉ hành nghề dược, có ảnh chân dung …"       ← Đơn Mẫu 04 (+ ảnh, CCCD, giấy khác)
  2) "Chứng chỉ hành nghề dược đã được cấp trừ trường hợp … bị mất"           ← bản chứng chỉ cũ

Ảnh ánh xạ: hồ sơ mẫu là MỘT tệp 3 trang (Đơn 1–2, chứng chỉ 3) → không tách thì đính CHUNG tệp đó vào cả 2 dòng. Tệp
gộp nhận bằng alsoTypes của LLM; LLM không trả thì theo tiêu đề in hoa "CHỨNG CHỈ HÀNH NGHỀ DƯỢC" + "CHỨNG NHẬN" phía sau
Đơn, hoặc (OCR rỗng) Đơn dài hơn 2 trang. CCCD, ảnh chân dung, giấy chưa rõ loại → dòng Đơn (không có dòng riêng).
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import _pdf_bytes, _so_trang_pdf
from app.pipelines.cap_chung_chi_hanh_nghe_duoc.attach.dinh_kem_khong_tach.planner import (
    _TITLE_MAX,
    _is_photo_like,
    _other_name,
    _with_suffix,
)
from app.pipelines.cap_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.attach.dinh_kem_khong_tach.planner import (
    classify_with,
)
from app.pipelines.cong_nhan_diem_du_lich.attach.dinh_kem_khong_tach.planner import _canon, _fold
from app.process.schemas import FileItem

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
# Cùng quy ước với 1.014092: tải bản scan → rdo "Scan tệp tin".
_LOAI_BAN = "Scan tệp tin"
_CLASSIFY_PAGES = 6
# Đơn Mẫu 04 dài 2 trang (trang 2 có ảnh + chữ ký); tệp mở đầu bằng Đơn mà dài hơn là Đơn gộp chứng chỉ.
_DON_MAX_PAGES = 2

T_DON = "don_de_nghi"
T_CCHN = "cchn_da_cap"
T_ANH = "anh_chan_dung"
T_CCCD = "cccd"
T_KHONG_LQ = "khong_lien_quan"
T_OTHER = "other"

ROW_DON, ROW_CCHN = "don", "cchn"
COMPONENT = {
    # Đoạn chữ ĐẶC TRƯNG của tên dòng (FE khớp substring fold).
    ROW_DON: "Đơn đề nghị cấp lại Chứng chỉ hành nghề dược",
    ROW_CCHN: "Chứng chỉ hành nghề dược đã được cấp",
}
ROW_DISPLAY = {ROW_DON: "Đơn đề nghị cấp lại CCHN dược Mẫu 04", ROW_CCHN: "Chứng chỉ hành nghề dược đã cấp"}
ROUTES = {T_DON: ROW_DON, T_CCHN: ROW_CCHN, T_ANH: ROW_DON, T_CCCD: ROW_DON, T_OTHER: ROW_DON}
DISPLAY = {T_DON: ROW_DISPLAY[ROW_DON], T_CCHN: ROW_DISPLAY[ROW_CCHN], T_ANH: "Ảnh chân dung",
           T_CCCD: "Căn cước công dân"}
_ALLOWED = set(ROUTES) | {T_KHONG_LQ}

_DAU_HIEU: tuple[tuple[str, str], ...] = (
    (r"don de nghi\W+cap lai\W+chung chi hanh nghe duoc|nguoi lam don", T_DON),
    # Không dùng số "…/CCHN-D-…": Đơn mục 8 cũng ghi số chứng chỉ đã cấp.
    (r"chung chi hanh nghe duoc\W+giam doc so y te|chung nhan\W+ong/ba", T_CCHN),
    (r"chi tiet thu tuc hanh chinh", T_KHONG_LQ),
    (r"can cuoc cong dan|\bcan cuoc\b|chung minh nhan dan", T_CCCD),
)
_HEAD_CHARS = 1500
# Bản chứng chỉ phía sau Đơn: tiêu đề IN HOA không đứng sau "CẤP LẠI" + dòng "CHỨNG NHẬN" của quyết định cấp.
_CCHN_SAU = re.compile(r"(?<!LẠI\s)CHỨNG CHỈ HÀNH NGHỀ DƯỢC")

_TEN_TEP: tuple[tuple[str, str], ...] = (
    ("chitietthutuc", T_KHONG_LQ),
    ("dondenghi", T_DON),
    ("mauso04", T_DON),
    ("hoso", T_DON),
    ("chungchi", T_CCHN),
    ("cchn", T_CCHN),
    ("cancuoc", T_CCCD),
    ("cccd", T_CCCD),
    ("anhthe", T_ANH),
    ("chandung", T_ANH),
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
    return [T_CCHN] if primary != T_CCHN and any(normalize_doc_type(v) == T_CCHN for v in values) else []


def loai_theo_tieu_de(text: str) -> str | None:
    head = _fold(text)[:_HEAD_CHARS]
    best: tuple[int, str] | None = None
    for pattern, doc_type in _DAU_HIEU:
        match = re.search(pattern, head)
        if match and (best is None or match.start() < best[0]):
            best = (match.start(), doc_type)
    return best[1] if best else None


def gop_theo_tieu_de(text: str, primary: str) -> list[str]:
    """Đơn đứng đầu mà phía sau có bản chứng chỉ (tiêu đề in hoa + "CHỨNG NHẬN") → tệp gộp cả chứng chỉ."""
    raw = str(text or "")
    if primary == T_DON and _CCHN_SAU.search(raw) and "chung nhan" in _fold(raw):
        return [T_CCHN]
    return []


def loai_theo_ten_tep(file_name: str) -> str | None:
    compact = re.sub(r"[^a-z0-9]", "", _fold(PurePath(file_name).stem))
    return next((doc_type for key, doc_type in _TEN_TEP if key in compact), None)


async def _classify_with_llm(documents, errors=None, titles=None):
    return await classify_with(
        documents, SYSTEM_PROMPT, build_user_prompt, normalize_doc_type, _normalize_also, errors, titles)


def _item(index: int, file_name: str, row: str, document_name: str, doc_type: str) -> dict:
    return {
        "fileIndex": index,
        "fileName": file_name,
        "documentName": document_name,
        "componentName": COMPONENT[row],
        "loaiBan": _LOAI_BAN,
        "target": "attp-row",
        "needsAddComponent": False,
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
    resolved: list[tuple[int, str, str, list[str], str]] = []

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        data = str(file.get("dataUrl") or "")
        if data and data in seen_data:
            warnings.append(f"Tệp '{file_name}' trùng nội dung với '{seen_data[data]}' — chỉ đính một lần.")
            classified.append({"fileName": file_name, "docType": None, "source": "duplicate", "skipped": True})
            continue
        if data:
            seen_data[data] = file_name

        text = texts.get(index, "")
        raw = llm_types.get(index)
        if raw is not None:
            doc_type, also = raw if isinstance(raw, tuple) else (raw, [])
            doc_type = normalize_doc_type(doc_type)
            also = _normalize_also(also, doc_type)
            source = "llm"
        elif (rule := loai_theo_tieu_de(text)) is not None:
            doc_type, also, source = rule, gop_theo_tieu_de(text, rule), "ocr"
        elif (rule := loai_theo_ten_tep(file_name)) is not None:
            doc_type, also, source = rule, [], "filename"
        elif text and _is_photo_like(text):
            doc_type, also, source = T_ANH, [], "photo-fallback"
        else:
            doc_type, also, source = T_OTHER, [], "default"
        # OCR rỗng: Đơn dài hơn một Đơn là bộ hồ sơ gộp (mapping: Đơn 2 trang + chứng chỉ 1 trang).
        if source in ("filename", "default") and doc_type == T_DON and \
                (_so_trang_pdf(_pdf_bytes(file)) or 1) > _DON_MAX_PAGES:
            also = [T_CCHN]

        if doc_type == T_KHONG_LQ:
            warnings.append(
                f"Không đính '{file_name}': là trang chi tiết thủ tục / giấy của thủ tục khác, không thuộc hồ sơ cấp lại "
                "chứng chỉ hành nghề dược."
            )
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "skipped": True})
            continue
        resolved.append((index, file_name, doc_type, also, source))
        classified.append({"fileName": file_name, "docType": doc_type, "alsoTypes": also, "source": source,
                           "row": ROUTES[doc_type]})

    own_rows = {ROUTES[t] for _, _, t, _, _ in resolved if t in (T_DON, T_CCHN)}
    la: list[str] = []
    gop_done: set[str] = set()
    for index, file_name, doc_type, also, _source in resolved:
        row = ROUTES[doc_type]
        if doc_type == T_OTHER:
            name = _other_name(file_name, llm_titles.get(index))
            la.append(file_name)
        else:
            name = DISPLAY[doc_type]
        attachments.append(_item(index, file_name, row, name, doc_type))
        for extra in also:
            extra_row = ROUTES[extra]
            if extra_row == row or extra_row in own_rows or extra_row in gop_done:
                continue
            gop_done.add(extra_row)
            attachments.append(_item(index, file_name, extra_row, ROW_DISPLAY[extra_row], extra))
            warnings.append(
                f"Tệp '{file_name}' gộp Đơn với bản chứng chỉ đã cấp — đã đính chung tệp này vào cả dòng \"Chứng chỉ "
                "hành nghề dược đã được cấp\". Bật cài đặt \"Tách giấy tờ\" để mỗi dòng chỉ nhận đúng trang của giấy đó."
            )

    # Nhiều tệp cùng tên trong một dòng phải khác tên (FE coi tệp trùng tên đã có trên dòng là đã đính).
    counts: dict[tuple[str, str], int] = {}
    for item in attachments:
        key = (item["componentName"], item["documentName"])
        counts[key] = counts.get(key, 0) + 1
        if counts[key] > 1:
            item["documentName"] = _with_suffix(item["documentName"], counts[key], _TITLE_MAX)

    if la:
        warnings.append(
            f"Giấy tờ chưa rõ loại đã đính chung dòng \"{COMPONENT[ROW_DON]}\" (bảng không có dòng \"Giấy tờ khác\"): "
            + ", ".join(la) + "."
        )
    rows = {item["componentName"] for item in attachments}
    if resolved:
        if COMPONENT[ROW_DON] not in rows:
            warnings.append("Thiếu Đơn đề nghị cấp lại Chứng chỉ hành nghề dược (Mẫu số 04, có ảnh chân dung) — dòng 1.")
        if COMPONENT[ROW_CCHN] not in rows:
            warnings.append(
                "Chưa có bản Chứng chỉ hành nghề dược đã được cấp (dòng 2) — bắt buộc khi cấp lại do HƯ HỎNG; chỉ bỏ "
                "trống khi chứng chỉ bị mất (Đơn tích ô cam kết về việc mất chứng chỉ)."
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
