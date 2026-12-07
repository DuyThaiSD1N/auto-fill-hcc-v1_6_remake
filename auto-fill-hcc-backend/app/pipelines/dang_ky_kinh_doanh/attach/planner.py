"""Đính kèm cho thủ tục Đăng ký thành lập hộ kinh doanh (cổng HkdOnline, ASP.NET).

Nghiệp vụ hiện tại chỉ dùng 2 loại đính kèm của cổng:
- BUSREGFRM: "Giấy đề nghị đăng ký hộ kinh doanh".
- OTHERS ("Khác"): mọi giấy tờ còn lại (CCCD, biên bản, ủy quyền...).

LLM-FIRST: LLM phân loại business_form / personal_legal / other → category. Marker OCR (_detect_category)
CHỈ dự phòng khi LLM không trả gì — giấy ủy quyền ghi "nộp hồ sơ đề nghị đăng ký hộ kinh doanh" từng khớp
marker giấy đề nghị và bị đè thành BUSREGFRM dù LLM đã trả other.
FE (content/procedures/business-registration.js) tự suy ra attId (ô modal) + droptypleValue
(ô "Loại đính kèm") từ category, và tự tính danh sách loại cần khai báo trong modal.
"""
import re
import time
import unicodedata
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared import normalize_document_name
from app.pipelines._shared.kinh_doanh_tach_giay_to import plan_with_split, split_requested
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

# category cổng dùng: BUSREGFRM (Giấy đề nghị) | CPID (giấy tờ pháp lý cá nhân) | OTHERS (Khác).
_CAT_BUSREG = "BUSREGFRM"
_CAT_CPID = "CPID"
_CAT_OTHERS = "OTHERS"

_LABEL_BY_CAT = {
    _CAT_BUSREG: "Giấy đề nghị đăng ký hộ kinh doanh",
    _CAT_CPID: "Bản sao giấy tờ pháp lý của cá nhân",
    _CAT_OTHERS: "Khác",
}

# LLM type → category cổng.
_LLM_TO_CAT = {
    "business_form": _CAT_BUSREG,
    "personal_legal": _CAT_CPID,
    "other": _CAT_OTHERS,
}


def _truncate_text(text: str, limit: int = 3000) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    return text[:limit] + "..."


# Marker tiêu đề/nội dung đặc trưng của GIẤY ĐỀ NGHỊ ĐĂNG KÝ HỘ KINH DOANH.
_BUSREG_MARKERS = (
    "giay de nghi dang ky ho kinh doanh",
    "de nghi dang ky ho kinh doanh",
    "giay de nghi dang ky thanh lap ho kinh doanh",
)

# Marker giấy tờ pháp lý CÁ NHÂN (CCCD/Căn cước/CMND/Hộ chiếu) → CPID.
_CPID_MARKERS = (
    "can cuoc cong dan",
    "the can cuoc",
    "chung minh nhan dan",
    "chung minh thu",
    "ho chieu",
    "passport",
)


def _detect_category(ocr_text: str) -> str | None:
    """Route TẤT ĐỊNH theo nội dung OCR. None = không rõ (để LLM/mặc định quyết)."""
    haystack = _fold(ocr_text or "")
    if not haystack.strip():
        return None
    # BUSREGFRM ưu tiên: giấy đề nghị cũng có "số định danh cá nhân" của chủ hộ, không được coi là CPID.
    if any(m in haystack for m in _BUSREG_MARKERS):
        return _CAT_BUSREG
    # "de nghi dang ky" + "ho kinh doanh" rời nhau (OCR ngắt dòng) vẫn là giấy đề nghị.
    if "ho kinh doanh" in haystack and "de nghi dang ky" in haystack:
        return _CAT_BUSREG
    if any(m in haystack for m in _CPID_MARKERS):
        return _CAT_CPID
    return None


# Tên thành tên tệp khi FE dựng file: cổng cắt / từ chối từ 50 ký tự tính cả ".pdf".
_MAX_NAME = 45
_FALLBACK_NAME = "Giấy tờ kèm theo"


def _clip(text: str, limit: int = _MAX_NAME) -> str:
    """Tiêu đề LLM có thể mang số hiệu "x/UBND": normalize_document_name nhận TÊN TỆP (Path.stem cắt mất phần trước
    "/") → tự làm sạch: bỏ đuôi tệp, ngoặc, "/", dấu chấm; cắt ở ranh giới chữ."""
    text = re.sub(r"\.(pdf|jpe?g|png|docx?)\s*$", "", unicodedata.normalize("NFC", str(text or "")), flags=re.I)
    text = " ".join(re.sub(r"[^\w\s,\-]", " ", text).split()).strip(" -_,")
    if len(text) > limit:
        text = text[:limit + 1].rsplit(" ", 1)[0][:limit]
    return text.strip(" -_,")


def _fallback_name(category: str, file_name: str) -> str:
    """LLM không đặt tên: loại đã học → tên loại; "Khác" (giấy lạ) → tên tệp bỏ đuôi (tên máy đặt → tên chung)."""
    if category != _CAT_OTHERS:
        return _LABEL_BY_CAT[category]
    return _clip(normalize_document_name(file_name, _FALLBACK_NAME).replace("_", " ")) or _FALLBACK_NAME


def _unique_document_name(base: str, used: set[str], fallback: str) -> str:
    value = _clip(base) or _clip(fallback) or _FALLBACK_NAME
    name, n = value, 2
    while _fold(name) in used:
        name = f"{_clip(value, _MAX_NAME - len(f' {n}'))} {n}"
        n += 1
    used.add(_fold(name))
    return name


async def _classify_with_llm(documents: list[dict[str, Any]]) -> dict[int, dict[str, str]]:
    if not documents:
        return {}

    docs = [{"index": item["index"], "text": _truncate_text(item.get("text", ""))} for item in documents]
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(docs)},
    ]
    raw = await client.chat(messages, max_tokens=600, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    parsed_docs = parsed.get("documents", []) or []

    def _coerce(item: dict) -> dict[str, str]:
        t = str(item.get("type") or "").strip().lower()
        return {
            "type": t if t in _LLM_TO_CAT else "other",
            "documentName": str(item.get("documentName") or "").strip(),
        }

    out: dict[int, dict[str, str]] = {}

    # Bền vững: LLM trả đúng số lượng → map theo THỨ TỰ (tránh lệch 0/1-based index gán nhầm file).
    if len(parsed_docs) == len(documents):
        for pos, item in enumerate(parsed_docs):
            out[documents[pos]["index"]] = _coerce(item)
        return out

    raw_items: list[tuple[int, dict]] = []
    for item in parsed_docs:
        try:
            raw_items.append((int(item.get("index")), item))
        except Exception:  # noqa: BLE001
            continue
    offset = 0 if any(r == 0 for r, _ in raw_items) else 1
    valid = {d["index"] for d in documents}
    for r, item in raw_items:
        idx = r - offset
        if idx in valid:
            out[idx] = _coerce(item)
    return out


def _build_item(file: dict, idx: int, category: str, document_name: str) -> dict:
    return {
        "fileIndex": idx,
        "fileName": str(file.get("name") or f"file-{idx + 1}"),
        "documentName": document_name,
        "componentName": _LABEL_BY_CAT[category],
        "target": "new",
        "needsAddComponent": False,
        "detectedType": _LABEL_BY_CAT[category],
        "category": category,
    }


async def _plan_files(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    _ = options or {}
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    # Tên file từ mobile/scan có thể giống hệt nhau. Raw index mới là định danh nội bộ;
    # ghép OCR theo tên sẽ làm mọi file trùng tên nhận nội dung của file cuối cùng.
    ocr_inputs = [
        (idx, file) for idx, file in enumerate(raw_files) if file.get("type") in _OCR_TYPES
    ]
    ocr_files = [file for _, file in ocr_inputs]

    from app.services import ocr

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    ocr_text_by_index: dict[int, str] = {}
    for position, (raw_index, file) in enumerate(ocr_inputs):
        result = ocr_results[position] if position < len(ocr_results) else {
            "text": "", "error": "thiếu kết quả OCR",
        }
        ocr_text_by_index[raw_index] = str(result.get("text") or "")
        if result.get("error"):
            errors.append(
                f"OCR fileIndex={raw_index} {file.get('name')}: {result['error']}"
            )

    llm_docs = [
        {"index": idx, "text": ocr_text_by_index.get(idx, "")}
        for idx, _file in enumerate(raw_files)
    ]

    t1 = time.monotonic()
    llm_types: dict[int, dict[str, str]] = {}
    if any(d["text"].strip() for d in llm_docs):
        try:
            llm_types = await _classify_with_llm(llm_docs)
        except Exception as e:  # noqa: BLE001
            errors.append(f"attachment_agent: {e}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    attachments: list[dict] = []
    classified: list[dict] = []
    used_names: set[str] = set()
    for idx, file in enumerate(raw_files):
        detected = llm_types.get(idx) or {"type": "", "documentName": ""}
        ocr_text = ocr_text_by_index.get(idx, "")
        # LLM quyết loại; marker OCR chỉ dự phòng khi LLM không trả gì (lỗi/thiếu tài liệu).
        llm_type = detected.get("type") or ""
        if llm_type in _LLM_TO_CAT:
            category = _LLM_TO_CAT[llm_type]
        else:
            category = _detect_category(ocr_text) or _CAT_OTHERS

        fallback = _fallback_name(category, str(file.get("name") or ""))
        document_name = _unique_document_name(detected.get("documentName") or "", used_names, fallback)

        item = _build_item(file, idx, category, document_name)
        attachments.append(item)
        classified.append({
            "fileName": file.get("name"),
            "category": category,
            "documentName": document_name,
        })

    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [r.get("name") for r in ocr_results if r.get("text")],
            "llmDocuments": [f["name"] for f in raw_files],
            "sessionId": (session or {}).get("request_id"),
            "classified": classified,
        },
        "stats": {
            "ocr_latency_ms": ocr_ms,
            "llm_latency_ms": llm_ms,
            "total_latency_ms": ocr_ms + llm_ms,
        },
        "errors": errors,
    }


# Giấy tờ hay gặp trong tệp scan gộp của thủ tục — gợi ý cho LLM chia trang.
_SPLIT_DOC_HINTS = (
    "Giấy đề nghị đăng ký hộ kinh doanh (Mẫu số 1, thường 3-4 trang); CCCD của chủ hộ/thành viên hộ gia "
    "đình; giấy tờ trụ sở (Giấy chứng nhận quyền sử dụng đất, hợp đồng thuê/mượn nhà); văn bản ủy quyền; "
    "biên bản họp thành viên hộ gia đình."
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    # "Tách tệp có nhiều giấy tờ": cán bộ hay scan cả bộ (giấy đề nghị + CCCD + giấy tờ trụ sở...) thành một
    # PDF mà planner phân loại NGUYÊN tệp → chia theo trang, phân loại từng giấy, extension cắt theo sourceSegments.
    if split_requested(options):
        return await plan_with_split(_plan_files, files, options, session, doc_hints=_SPLIT_DOC_HINTS)
    return await _plan_files(files, options, session)
