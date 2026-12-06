"""Đính kèm cho "[Bắc Ninh] Đính chính GCN đã cấp lần đầu có sai sót".

E-form Bắc Ninh (Liferay) có sẵn 4 nhóm thành phần hồ sơ, mỗi nhóm gồm 2 dòng con
Bản chính / Bản sao (input file `filethanhPhanHoSobanChinh<id>KhongKySo`). FE khớp
NHÓM theo `componentName` (substring nhãn dòng đã fold dấu), tick checkbox nhóm rồi
gán file vào ô Bản chính.

Gom file theo CHÚ GIẢI hồ sơ mẫu:
- Đơn Mẫu 18 (hoặc Đơn đăng ký đất đai Mẫu 13 người dân hay nộp thay) + CCCD người yêu cầu
  → nhóm "Mẫu số 18. Đơn đăng ký biến động đất đai..." (TP-H05.000026).
- Bản gốc GCN → nhóm "Giấy chứng nhận đã cấp" (mã TP-H05.000165.S, crawl 13/10/2026 eformId 2892;
  link cũ 1.115476 vẫn là TP-H05.000040 → gửi làm fallbackComponentName).
- Giấy tờ chứng minh sai sót → nhóm "Giấy tờ chứng minh sai sót".
- Văn bản ủy quyền → nhóm "Văn bản về việc ủy quyền".

LLM phân loại là chính; từ khóa nội dung OCR / tên file chỉ dự phòng khi LLM không trả kết quả cho tệp.
"""
import re
import time
import unicodedata
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_ALLOWED_LLM_TYPES = {"identity", "application", "land_certificate", "authorization", "error_proof"}

# Nhãn nhận dạng NHÓM thành phần hồ sơ (FE khớp theo substring đã fold dấu).
_COMP_APPLICATION = "Đơn đăng ký biến động đất đai"
# Khớp nhóm GCN theo MÃ thành phần. Không dùng "Giấy chứng nhận đã cấp" trần: nhóm "Giấy tờ chứng
# minh sai sót" cũng chứa cụm đó ở cuối câu. Cổng đổi mã TP-H05.000040 → TP-H05.000165.S (crawl
# 13/10/2026): giữ mã cũ thì FE không thấy dòng nào, file GCN rơi khỏi hồ sơ.
_COMP_LAND_CERT = "TP-H05.000165"
# Link cũ 1.115476 vẫn mở eform cũ, nhóm GCN còn mã TP-H05.000040 (crawl 27/10/2026) → gửi kèm làm
# fallbackComponentName, FE thử khi không thấy mã mới trên trang.
_COMP_LAND_CERT_OLD = "TP-H05.000040"
_COMP_ERROR_PROOF = "Giấy tờ chứng minh sai sót"
_COMP_AUTHORIZATION = "Văn bản về việc ủy quyền"

# type → (componentName, nhãn hiển thị mặc định)
_ROUTE = {
    "application": (_COMP_APPLICATION, "Đơn đăng ký biến động Mẫu số 18"),
    "identity": (_COMP_APPLICATION, "Căn cước công dân"),
    "land_certificate": (_COMP_LAND_CERT, "Giấy chứng nhận quyền sử dụng đất"),
    "authorization": (_COMP_AUTHORIZATION, "Văn bản ủy quyền"),
    "error_proof": (_COMP_ERROR_PROOF, "Giấy tờ chứng minh sai sót"),
}


def _truncate_text(text: str, limit: int = 3000) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[:limit] + "..."


def _canonical_type(value: str) -> str:
    doc_type = re.sub(r"[\s-]+", "_", str(value or "").strip().lower())
    return doc_type if doc_type in _ALLOWED_LLM_TYPES else "error_proof"


def _looks_like_identity(haystack: str) -> bool:
    if any(k in haystack for k in (
        "can cuoc cong dan", "the can cuoc", "cccd", "chung minh nhan dan", "ho chieu", "passport",
    )):
        return True
    if "so dinh danh ca nhan" not in haystack:
        return False
    markers = ("co gia tri den", "date of expiry", "noi thuong tru", "place of residence",
               "que quan", "place of origin", "dac diem nhan dang")
    return sum(1 for m in markers if m in haystack) >= 2


def _detect_route_type(ocr_text: str) -> str | None:
    """Dự phòng khi LLM không trả kết quả cho tệp: route theo nội dung OCR. None = không rõ."""
    haystack = _fold(ocr_text or "")
    if not haystack.strip():
        return None
    # Đơn Mẫu 18 (ưu tiên trước identity: đơn cũng ghi số định danh người khai). Đơn đăng ký đất đai
    # Mẫu 13 cũng là đơn của người dân; phải bắt TRƯỚC nhánh GCN vì đơn này có cụm "đề nghị cấp Giấy
    # chứng nhận" + "quyền sử dụng đất" → trước đây bị đính nhầm vào ô GCN.
    if any(k in haystack for k in ("mau so 18", "dang ky bien dong", "mau so 13", "don dang ky dat dai")):
        return "application"
    if "giay uy quyen" in haystack or "van ban uy quyen" in haystack or "hop dong uy quyen" in haystack:
        return "authorization"
    # GCN QSDĐ (sổ đỏ/hồng).
    if ("quyen su dung dat" in haystack or "quyen so huu" in haystack) and "giay chung nhan" in haystack:
        return "land_certificate"
    if _looks_like_identity(haystack):
        return "identity"
    return None


def _detect_route_by_filename(name: str) -> str | None:
    """Fallback CUỐI khi OCR rỗng (file scan không ra text): đoán theo TÊN FILE.
    Chỉ dùng khi nội dung không quyết được — nội dung OCR vẫn ưu tiên trước."""
    h = _fold(name or "")
    if not h.strip():
        return None
    if "uy quyen" in h:
        return "authorization"
    if "mau so 18" in h or ("don" in h and (
        "bien dong" in h or "dang ky" in h or "dki" in h or "dkbd" in h or re.search(r"\bdk\b", h)
    )):
        return "application"
    if "can cuoc" in h or "cccd" in h or "cmnd" in h or "cmt" in h or "the cc" in h:
        return "identity"
    if any(k in h for k in ("so dat", "so do", "so hong", "gcn", "qsdd", "quyen su dung dat", "giay chung nhan")):
        return "land_certificate"
    return None


_NAME_MAX = 45
_EXT_RE = re.compile(r"\.(pdf|jpe?g|png|heic|webp|docx?|xlsx?)$", re.I)


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head = text[:limit + 1]
    return (head.rsplit(" ", 1)[0] if " " in head else text[:limit]).strip(" -_")


def _clean_name(raw: str) -> str:
    """Tên tài liệu: chỉ chữ, số, khoảng trắng, "_", "-" (cổng báo "Tên tài liệu không hợp lệ" với ký tự khác); ≤45 ký
    tự cắt ở ranh giới từ — cổng cắt / từ chối tên dài, dấu chấm bị hiểu nhầm là đuôi tệp."""
    text = unicodedata.normalize("NFC", _EXT_RE.sub("", (raw or "").strip()))
    text = "".join(ch if ch.isalnum() or ch in " _-" else " " for ch in text)
    return _clip(re.sub(r"\s+", " ", text).strip(), _NAME_MAX)


def _unique_document_name(base: str, used: set[str], fallback: str) -> str:
    name = _clean_name(base) or _clean_name(fallback) or "Giấy tờ kèm theo"
    candidate, n = name, 2
    while _fold(candidate) in used:
        suffix = f" {n}"
        candidate = _clip(name, _NAME_MAX - len(suffix)) + suffix
        n += 1
    used.add(_fold(candidate))
    return candidate


async def _classify_with_llm(documents: list[dict[str, Any]]) -> dict[int, dict[str, str]]:
    if not documents:
        return {}
    docs = [{"index": item["index"], "text": _truncate_text(item.get("text", ""))} for item in documents]
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(docs)},
    ]
    raw = await client.chat(messages, max_tokens=700, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    parsed_docs = parsed.get("documents", []) or []

    def _coerce(item: dict) -> dict[str, str]:
        return {
            "type": _canonical_type(str(item.get("type") or "")),
            "documentName": str(item.get("documentName") or "").strip(),
        }

    out: dict[int, dict[str, str]] = {}
    # Bền vững: LLM trả đúng số lượng → map theo THỨ TỰ (tránh lệch 0/1-based index).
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


def _build_item(file: dict, idx: int, doc_type: str, document_name: str) -> dict:
    component_name, _ = _ROUTE.get(doc_type, _ROUTE["error_proof"])
    item = {
        "fileIndex": idx,
        "fileName": str(file.get("name") or f"file-{idx + 1}"),
        "documentName": document_name,
        "componentName": component_name,
        "target": "existing",
        "slotKey": "banChinh",  # gán vào ô Bản chính (không ký số) của nhóm
        "needsAddComponent": False,
        "detectedType": document_name,
    }
    if component_name == _COMP_LAND_CERT:
        item["fallbackComponentName"] = _COMP_LAND_CERT_OLD
    return item


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options or {}
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_files = [f for f in raw_files if f.get("type") in _OCR_TYPES]

    from app.services import ocr

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    for r in ocr_results:
        if r.get("error"):
            errors.append(f"OCR {r.get('name')}: {r['error']}")

    ocr_by_name = {r.get("name"): r for r in ocr_results}
    llm_docs = [
        {"index": idx, "text": str(ocr_by_name.get(file.get("name"), {}).get("text") or "")}
        for idx, file in enumerate(raw_files)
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
        detected = llm_types.get(idx)
        ocr_text = str(ocr_by_name.get(file.get("name"), {}).get("text") or "")
        # LLM LÀ CHÍNH: LLM đã trả cho tệp thì giữ (type lạ đã quy về error_proof). LLM không trả kết quả cho tệp
        # (lỗi / thiếu) mới dò từ khóa nội dung OCR → tên file → mặc định error_proof.
        doc_type = (detected.get("type") or "error_proof") if detected is not None else None
        route_src = "llm" if doc_type else None
        if doc_type is None:
            doc_type = _detect_route_type(ocr_text)
            route_src = "ocr" if doc_type else None
        if doc_type is None:
            doc_type = _detect_route_by_filename(file.get("name"))
            if doc_type:
                route_src = "filename"
        if doc_type is None:
            doc_type = "error_proof"
            route_src = "default"

        _, fallback_label = _ROUTE.get(doc_type, _ROUTE["error_proof"])
        # documentName: tiêu đề LLM đọc trên giấy; giấy chưa rõ loại không có tiêu đề → tên tệp bỏ đuôi.
        title = str((detected or {}).get("documentName") or "")
        unclear = doc_type in ("error_proof", "other")
        base_name = title or (str(file.get("name") or "") if unclear else fallback_label)
        document_name = _unique_document_name(base_name, used_names, fallback_label)

        item = _build_item(file, idx, doc_type, document_name)
        attachments.append(item)
        classified.append({
            "fileName": file.get("name"),
            "type": doc_type,
            "documentName": document_name,
            "componentName": item["componentName"],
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
