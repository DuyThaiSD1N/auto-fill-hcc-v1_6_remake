"""Phân loại tài liệu vào đúng danh mục đính kèm của hồ sơ chấm dứt HKD."""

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

_TYPE_CONFIG = {
    "family_minutes": ("DISSOLUTION_FAMILY_MINUTES", "Bản sao biên bản họp thành viên hộ gia đình"),
    "tax_termination_notice": ("TAX_TERMINATION_NOTICE", "Thông báo về việc chấm dứt hiệu lực mã số thuế của Cơ quan thuế"),
    "dissolution_notice": ("DISSOLUTION_NOTICE", "Thông báo về việc chấm dứt hoạt động hộ kinh doanh"),
    "registration_certificate": ("BUSINESS_REG_CERT_ORIGINAL", "Bản gốc Giấy chứng nhận đăng ký hộ kinh doanh"),
    "other": ("OTHERS", "Khác"),
}

_MARKERS = (
    ("family_minutes", ("bien ban hop thanh vien ho gia dinh",)),
    # File scan gộp thường đặt Mẫu số 1 ở trang đầu rồi mới tới GCN/Thông báo thuế: ưu tiên
    # thành phần chính để không đẩy cả bộ hồ sơ vào loại thuế chỉ vì marker ở trang sau.
    ("dissolution_notice", ("thong bao ve viec cham dut hoat dong ho kinh doanh",)),
    ("tax_termination_notice", (
        "cham dut hieu luc ma so thue", "hoan thanh nghia vu nop thue de nop ho so giai the",
        "hoan thanh nghia vu thue de giai the",
    )),
    ("registration_certificate", ("giay chung nhan dang ky ho kinh doanh",)),
)


def _detect_type(text: str) -> str | None:
    folded = _fold(text or "")
    for doc_type, markers in _MARKERS:
        if any(marker in folded for marker in markers):
            return doc_type
    return None


def _truncate(text: str, limit: int = 3500) -> str:
    value = re.sub(r"\s+", " ", text or "").strip()
    return value if len(value) <= limit else value[:limit] + "..."


async def _classify(documents: list[dict[str, Any]]) -> dict[int, dict[str, str]]:
    if not documents:
        return {}
    raw = await client.chat([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(documents)},
    ], max_tokens=700, enable_thinking=settings.agent_reasoning)
    items = client.extract_json_block(raw).get("documents", []) or []
    allowed = set(_TYPE_CONFIG)
    out: dict[int, dict[str, str]] = {}
    if len(items) == len(documents):
        for position, item in enumerate(items):
            doc_type = str(item.get("type") or "other").lower()
            out[documents[position]["index"]] = {
                "type": doc_type if doc_type in allowed else "other",
                "documentName": str(item.get("documentName") or "").strip(),
            }
    return out


# Tên thành tên tệp khi FE dựng file: cổng cắt / từ chối từ 50 ký tự tính cả ".pdf".
_MAX_NAME = 45
_FALLBACK_NAME = "Giấy tờ kèm theo"
# Tên khi LLM không đặt tên: tên dòng cổng (componentName, giữ nguyên để khớp) dài quá 45 → bản rút gọn, không viết tắt.
_DOC_NAMES = {
    "family_minutes": "Biên bản họp thành viên hộ gia đình",
    "tax_termination_notice": "Thông báo chấm dứt hiệu lực mã số thuế",
    "dissolution_notice": "Thông báo chấm dứt hoạt động hộ kinh doanh",
    "registration_certificate": "Giấy chứng nhận đăng ký hộ kinh doanh",
}


def _clip(text: str, limit: int = _MAX_NAME) -> str:
    """Tiêu đề LLM có thể mang số hiệu "x/UBND": normalize_document_name nhận TÊN TỆP (Path.stem cắt mất phần trước
    "/") → tự làm sạch: bỏ đuôi tệp, ngoặc, "/", dấu chấm; cắt ở ranh giới chữ."""
    text = re.sub(r"\.(pdf|jpe?g|png|docx?)\s*$", "", unicodedata.normalize("NFC", str(text or "")), flags=re.I)
    text = " ".join(re.sub(r"[^\w\s,\-]", " ", text).split()).strip(" -_,")
    if len(text) > limit:
        text = text[:limit + 1].rsplit(" ", 1)[0][:limit]
    return text.strip(" -_,")


def _fallback_name(doc_type: str, file_name: str) -> str:
    """Loại đã học → tên loại; giấy lạ LLM không đọc ra tiêu đề → tên tệp bỏ đuôi (tên máy đặt → tên chung)."""
    if doc_type in _DOC_NAMES:
        return _DOC_NAMES[doc_type]
    return _clip(normalize_document_name(file_name, _FALLBACK_NAME).replace("_", " ")) or _FALLBACK_NAME


def _unique_name(value: str, used: set[str], fallback: str) -> str:
    base = _clip(value) or _clip(fallback) or _FALLBACK_NAME
    name, number = base, 2
    while _fold(name) in used:
        name = f"{_clip(base, _MAX_NAME - len(f' {number}'))} {number}"
        number += 1
    used.add(_fold(name))
    return name


async def _plan_files(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options or {}
    raw_files = [{"name": item.name, "type": item.type, "dataUrl": item.dataUrl} for item in files]
    ocr_indexes = [index for index, item in enumerate(raw_files) if item.get("type") in _OCR_TYPES]
    errors: list[str] = []

    from app.services import ocr

    started = time.monotonic()
    ocr_results = await ocr.ocr_per_file([raw_files[index] for index in ocr_indexes]) if ocr_indexes else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    for result in ocr_results:
        if result.get("error"):
            errors.append(f"OCR {result.get('name')}: {result['error']}")
    # Ghép theo vị trí, không theo tên: ảnh chụp từ điện thoại hay cùng tên "image.jpg", ghép
    # theo tên làm mọi file nhận chung OCR của file cuối và bị dồn vào một loại đính kèm.
    ocr_text = {
        index: str((result or {}).get("text") or "")
        for index, result in zip(ocr_indexes, ocr_results)
    }
    docs = [{"index": index, "text": _truncate(ocr_text.get(index, ""))} for index in range(len(raw_files))]

    llm_started = time.monotonic()
    classified: dict[int, dict[str, str]] = {}
    try:
        # LLM xử lý toàn bộ để phân loại và đặt tên riêng; từ khoá chỉ dự phòng khi LLM không trả.
        classified = await _classify(docs) if any(item["text"] for item in docs) else {}
    except Exception as exc:  # noqa: BLE001
        errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - llm_started) * 1000)

    attachments = []
    summary = []
    used_names: set[str] = set()
    for index, item in enumerate(raw_files):
        text = ocr_text.get(index, "")
        llm = classified.get(index) or {}
        llm_type = str(llm.get("type") or "")
        # LLM quyết loại trước; từ khoá chỉ dự phòng khi LLM không trả (lỗi/thiếu tài liệu) — từ khoá
        # trúng cả văn bản chỉ NHẮC tên thành phần (vd giấy ủy quyền nêu tên thủ tục).
        doc_type = llm_type if llm_type in _TYPE_CONFIG else (_detect_type(text) or "other")
        if doc_type not in _TYPE_CONFIG:
            doc_type = "other"
        category, component = _TYPE_CONFIG[doc_type]
        document_name = _unique_name(str(llm.get("documentName") or ""), used_names,
                                     _fallback_name(doc_type, str(item.get("name") or "")))
        attachments.append({
            "fileIndex": index,
            "fileName": item.get("name") or f"file-{index + 1}",
            "documentName": document_name,
            "componentName": component,
            "target": "new",
            "needsAddComponent": False,
            "detectedType": component,
            "category": category,
        })
        summary.append({
            "fileName": item.get("name"), "type": doc_type,
            "category": category, "documentName": document_name,
        })

    return {
        "attachments": attachments,
        "extracted": {"classified": summary, "sessionId": (session or {}).get("request_id")},
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }


# Giấy tờ hay gặp trong tệp scan gộp của thủ tục — gợi ý cho LLM chia trang.
_SPLIT_DOC_HINTS = (
    "Thông báo chấm dứt hoạt động hộ kinh doanh (Mẫu số 4); Giấy chứng nhận đăng ký hộ kinh doanh; thông "
    "báo của cơ quan thuế (hoàn thành nghĩa vụ thuế, chấm dứt hiệu lực mã số thuế); biên bản họp thành "
    "viên hộ gia đình; CCCD."
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    # "Tách tệp có nhiều giấy tờ": cán bộ hay scan cả bộ (giấy đề nghị + CCCD + giấy tờ trụ sở...) thành một
    # PDF mà planner phân loại NGUYÊN tệp → chia theo trang, phân loại từng giấy, extension cắt theo sourceSegments.
    if split_requested(options):
        return await plan_with_split(_plan_files, files, options, session, doc_hints=_SPLIT_DOC_HINTS)
    return await _plan_files(files, options, session)
