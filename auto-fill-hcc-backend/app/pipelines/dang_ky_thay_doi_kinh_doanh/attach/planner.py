"""Attachment plan cho thay đổi nội dung đăng ký HKD.

Thông báo và GCN đi cùng thành phần chính theo bảng ánh xạ nghiệp vụ. CCCD vào
giấy tờ pháp lý cá nhân; các trường hợp điều kiện giữ đúng tên thành phần trên cổng.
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

_TYPE_CONFIG = {
    "change_notice": ("BUSCHANGEFRM", "Thông báo thay đổi nội dung đăng ký hộ kinh doanh"),
    # Bảng ánh xạ nghiệp vụ gộp GCN hiện tại cùng thành phần chính của Thông báo thay đổi.
    "registration_certificate": ("BUSCHANGEFRM", "Thông báo thay đổi nội dung đăng ký hộ kinh doanh"),
    "personal_legal": ("CPID", "Bản sao giấy tờ pháp lý của cá nhân"),
    "transfer_proof": ("TRANSFER", "Hợp đồng mua bán hoặc các giấy tờ chứng minh hoàn tất việc mua bán; hợp đồng tặng cho; bản sao văn bản xác nhận quyền thừa kế hợp pháp"),
    "family_minutes": ("FAMILYMINUTES", "Bản sao biên bản họp thành viên hộ gia đình"),
    "family_authorization": ("FAMILYAUTH", "Bản sao văn bản ủy quyền của thành viên hộ gia đình cho một thành viên làm chủ hộ kinh doanh"),
    "other": ("OTHERS", "Khác"),
}

_MARKERS = (
    ("change_notice", ("thong bao thay doi noi dung dang ky ho kinh doanh", "dang ky thay doi noi dung dang ky ho kinh doanh")),
    ("registration_certificate", ("giay chung nhan dang ky ho kinh doanh",)),
    ("personal_legal", ("can cuoc cong dan", "the can cuoc", "chung minh nhan dan", "ho chieu", "passport")),
    ("transfer_proof", ("hop dong mua ban ho kinh doanh", "hop dong tang cho ho kinh doanh", "quyen thua ke hop phap")),
    ("family_minutes", ("bien ban hop thanh vien ho gia dinh",)),
    ("family_authorization", ("uy quyen cua thanh vien ho gia dinh", "uy quyen lam chu ho kinh doanh")),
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
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=700, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    items = parsed.get("documents", []) or []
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
    "change_notice": "Thông báo thay đổi đăng ký hộ kinh doanh",
    "registration_certificate": "Giấy chứng nhận đăng ký hộ kinh doanh",
    "personal_legal": "Bản sao giấy tờ pháp lý của cá nhân",
    "transfer_proof": "Hợp đồng mua bán, tặng cho, thừa kế",
    "family_minutes": "Biên bản họp thành viên hộ gia đình",
    "family_authorization": "Văn bản ủy quyền làm chủ hộ kinh doanh",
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
    ocr_files = [item for item in raw_files if item.get("type") in _OCR_TYPES]
    errors: list[str] = []

    from app.services import ocr

    started = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    for result in ocr_results:
        if result.get("error"):
            errors.append(f"OCR {result.get('name')}: {result['error']}")
    # Ghép OCR theo VỊ TRÍ tệp (ocr_per_file trả đúng thứ tự đầu vào): hai ảnh cùng tên (vd "image.jpg") ghép theo tên
    # sẽ nhận chung chữ của tệp cuối.
    ocr_indexes = [index for index, item in enumerate(raw_files) if item.get("type") in _OCR_TYPES]
    ocr_text = {index: str(result.get("text") or "") for index, result in zip(ocr_indexes, ocr_results)}

    docs = [
        {"index": index, "text": _truncate(ocr_text.get(index, ""))}
        for index, item in enumerate(raw_files)
    ]
    llm_started = time.monotonic()
    classified: dict[int, dict[str, str]] = {}
    try:
        # LLM xử lý toàn bộ để phân loại và đặt tên cụ thể; từ khoá chỉ dự phòng khi LLM không trả.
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
        summary.append({"fileName": item.get("name"), "type": doc_type, "category": category, "documentName": document_name})

    return {
        "attachments": attachments,
        "extracted": {"classified": summary, "sessionId": (session or {}).get("request_id")},
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }


# Giấy tờ hay gặp trong tệp scan gộp của thủ tục — gợi ý cho LLM chia trang.
_SPLIT_DOC_HINTS = (
    "Giấy đề nghị đăng ký thay đổi nội dung đăng ký hộ kinh doanh (Mẫu số 2, nhiều trang, có các mục con "
    "in hoa); Giấy chứng nhận đăng ký hộ kinh doanh; CCCD; biên bản họp / văn bản ủy quyền của thành viên"
    " hộ gia đình; hợp đồng chuyển nhượng, tặng cho hộ kinh doanh; giấy tờ trụ sở."
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    # "Tách tệp có nhiều giấy tờ": cán bộ hay scan cả bộ (giấy đề nghị + CCCD + giấy tờ trụ sở...) thành một
    # PDF mà planner phân loại NGUYÊN tệp → chia theo trang, phân loại từng giấy, extension cắt theo sourceSegments.
    if split_requested(options):
        return await plan_with_split(_plan_files, files, options, session, doc_hints=_SPLIT_DOC_HINTS)
    return await _plan_files(files, options, session)
