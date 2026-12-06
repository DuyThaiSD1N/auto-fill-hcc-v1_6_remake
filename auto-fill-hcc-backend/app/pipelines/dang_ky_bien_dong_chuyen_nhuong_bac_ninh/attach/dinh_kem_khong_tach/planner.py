"""Đính kèm "[Bắc Ninh] Đăng ký biến động QSDĐ (chuyển nhượng/thừa kế/tặng cho/góp vốn…)".

Kiến trúc: **LLM phân loại là chính** → NHÃN RÚT GỌN (catalog.py) → BE map sang componentName CHI
TIẾT (mã KQ) hoặc ô đính kèm BỔ SUNG → FE khớp đúng ô để upload.

Rule từ khóa / tên file CHỈ là fallback khi OCR rỗng hoặc LLM không chắc ("khac"/nhãn lạ). FE khớp
thành phần theo mã KQ (in trong dòng tiêu đề mỗi thành phần — bền hơn mô tả dài dễ trùng).
"""
import re
import time
import unicodedata
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.process.schemas import FileItem
from app.services.llm import client

from . import catalog
from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}


def _truncate_text(text: str, limit: int = 3000) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[:limit] + "..."


def _looks_like_identity(haystack: str) -> bool:
    if any(k in haystack for k in (
        "can cuoc cong dan", "the can cuoc", "cccd", "chung minh nhan dan", "ho chieu", "passport",
    )):
        return True
    if "so dinh danh ca nhan" not in haystack:
        return False
    markers = ("co gia tri den", "date of expiry", "noi thuong tru", "que quan", "dac diem nhan dang")
    return sum(1 for m in markers if m in haystack) >= 2


def _label_by_keywords(ocr_text: str) -> str | None:
    """Fallback theo nội dung OCR → nhãn rút gọn. None = không rõ."""
    h = _fold(ocr_text or "")
    if not h.strip():
        return None
    # GCN THẬT (sổ đỏ) có "số vào sổ" — dấu hiệu chỉ có trên Giấy chứng nhận. Ưu tiên cả khi file gộp.
    if "so vao so" in h and "giay chung nhan" in h:
        return "gcn"
    # Đơn đăng ký biến động nhận diện TRƯỚC "giấy chứng nhận" (thân đơn hay nhắc GCN → dễ nhầm).
    if "don dang ky bien dong" in h or ("dang ky bien dong" in h and "don" in h):
        return "don_bien_dong"
    if "hop dong chuyen nhuong" in h or "hop dong tang cho" in h or "hop dong gop von" in h:
        return "hop_dong_chuyen_quyen"
    if ("khai nhan di san" in h or "phan chia di san" in h or "van ban thua ke" in h):
        return "hop_dong_chuyen_quyen"
    if "bien ban hop" in h and "tang cho" in h:
        return "bien_ban_hop_xa_tang_cho"
    if "ban ve tach thua" in h or "hop thua" in h or "mau so 22" in h:
        return "ban_ve_tach_thua"
    if "trich do" in h and ("dia chinh" in h or "thua dat" in h):
        return "manh_trich_do"
    if "van ban thoa thuan" in h and "chung mot giay chung nhan" in h:
        return "vb_thoa_thuan_chung_gcn"
    if "giay chung nhan" in h and ("quyen su dung dat" in h or "quyen so huu" in h):
        return "gcn"
    if _looks_like_identity(h):
        return "cccd"
    return None


def _label_by_filename(name: str) -> str | None:
    """Fallback CUỐI khi OCR rỗng → nhãn rút gọn theo tên file."""
    h = _fold(name or "")
    if not h.strip():
        return None
    if "can cuoc" in h or "cccd" in h or "cmnd" in h or "cmt" in h:
        return "cccd"
    if "hop dong" in h or "chuyen nhuong" in h or "tang cho" in h or "thua ke" in h or "gop von" in h:
        return "hop_dong_chuyen_quyen"
    if "don" in h and "bien dong" in h:
        return "don_bien_dong"
    if any(k in h for k in ("so dat", "so do", "so hong", "gcn", "qsdd", "chung nhan")):
        return "gcn"
    if "tach thua" in h or "mau 22" in h:
        return "ban_ve_tach_thua"
    if "trich do" in h:
        return "manh_trich_do"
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
        label = str(item.get("label") or "").strip()
        return {
            "label": label if catalog.is_valid(label) else "",
            "documentName": str(item.get("documentName") or "").strip(),
        }

    out: dict[int, dict[str, str]] = {}
    # LLM trả đúng số lượng → map theo THỨ TỰ (tránh lệch 0/1-based index).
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


def _build_item(file: dict, idx: int, label: str, document_name: str) -> dict:
    target, component_name = catalog.resolve(label)
    return {
        "fileIndex": idx,
        "fileName": str(file.get("name") or f"file-{idx + 1}"),
        "documentName": document_name,
        "componentName": component_name,  # mã KQ (existing) hoặc "" (bổ sung)
        "target": target,
        "slotKey": "banChinh",
        "needsAddComponent": False,
        "detectedType": label,
    }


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
        label = (detected or {}).get("label") or ""
        route_src = "llm" if detected is not None else ""
        if detected is None:
            # LLM không trả kết quả cho tệp (lỗi / thiếu) → dự phòng từ khóa nội dung → tên file. LLM đã trả (kể cả
            # "khac") thì giữ, không để luật dò chữ đè.
            fb = _label_by_keywords(ocr_text) or _label_by_filename(file.get("name"))
            if fb:
                label = fb
                route_src = "keyword_filename"
        if not catalog.is_valid(label):
            label = "khac"
            route_src = route_src or "default"

        fallback_label = catalog.display_name(label)
        title = str((detected or {}).get("documentName") or "")
        # Giấy lạ: tiêu đề LLM đọc trên giấy → không có thì tên tệp bỏ đuôi.
        base = title or (str(file.get("name") or "") if label == "khac" else fallback_label)
        document_name = _unique_document_name(base, used_names, fallback_label)

        item = _build_item(file, idx, label, document_name)
        attachments.append(item)
        classified.append({
            "fileName": file.get("name"),
            "label": label,
            "routeSrc": route_src,
            "documentName": document_name,
            "target": item["target"],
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
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
