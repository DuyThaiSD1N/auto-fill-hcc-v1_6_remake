"""Đính kèm cho "[Bắc Ninh] Giao/thuê/chuyển mục đích/gia hạn SDĐ".

Kiến trúc: **LLM phân loại là chính** → NHÃN RÚT GỌN (catalog.py) → BE map sang componentName
= mã thành phần TP-H05.* theo CỤM (giao/thuê | chuyển mục đích | gia hạn, suy từ đơn) hoặc ô đính
kèm BỔ SUNG → FE khớp đúng ô để upload.

Rule từ khóa / tên file CHỈ là fallback khi OCR rỗng hoặc LLM không chắc ("khac"/nhãn lạ). FE khớp
thành phần theo mã TP (bền hơn mô tả dài dễ trùng).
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


def _don_by_title(h: str) -> str | None:
    """Loại đơn theo tiêu đề/mẫu số (h đã fold). None = không phải đơn rõ loại."""
    if "mau so 04a" in h or "gia han su dung dat" in h:
        return "don_gia_han"
    if "mau so 02" in h or "chuyen muc dich su dung dat" in h:
        return "don_chuyen_muc_dich"
    if "mau so 01" in h or "giao dat" in h or "cho thue dat" in h:
        return "don_giao_thue"
    return None


def _refine_don(label: str, ocr_text: str) -> str:
    """LLM hay lẫn 3 loại đơn → chốt lại theo TIÊU ĐỀ đơn (đầu văn bản) khi đọc được."""
    if label not in catalog.DON_CUM:
        return label
    head = _fold(ocr_text or "")[:600]
    m = re.search(r"don de nghi.{0,120}", head)
    return (m and _don_by_title(m.group(0))) or _don_by_title(head) or label


def _label_by_keywords(ocr_text: str) -> str | None:
    """Fallback theo nội dung OCR → nhãn rút gọn. None = không rõ."""
    h = _fold(ocr_text or "")
    if not h.strip():
        return None
    # Phiếu đo đạc/trích đo nhắc lại "Giấy chứng nhận QSDĐ" ở mục giấy tờ → xét TRƯỚC GCN.
    if any(k in h for k in (
        "phieu xac nhan ket qua do dac", "trich luc ban do dia chinh", "trich do ban do dia chinh",
        "ban trich do",
    )):
        return "trich_luc"
    # GCN THẬT (sổ đỏ) có "số vào sổ" — dấu hiệu chỉ có trên Giấy chứng nhận, KHÔNG có trên đơn.
    # Ưu tiên "gcn" cả khi file gộp cả đơn: 1 file chứa cả đơn + GCN → gắn vào ô GCN.
    if "so vao so" in h and "giay chung nhan" in h:
        return "gcn"
    # Đơn đề nghị nhận diện TRƯỚC "giấy chứng nhận" (thân đơn hay nhắc GCN → dễ nhầm).
    if "don de nghi" in h:
        return _don_by_title(h) or "don_chuyen_muc_dich"
    # Tờ khai thuế có ô "người được ủy quyền"/miễn giảm → xét TRƯỚC ủy quyền.
    if "to khai" in h and ("thue" in h or "le phi" in h):
        return "to_khai_thue"
    if "tang dat mat" in h or "mau so 26" in h:
        return "tang_dat_mat"
    if "giay uy quyen" in h or "hop dong uy quyen" in h or "ben duoc uy quyen" in h:
        return "uy_quyen"
    if "dau gia" in h and "rung" in h:
        return "thue_rung"
    if "hien trang rung" in h:
        return "hien_trang_rung"
    if "phuong an su dung dat" in h:
        return "phuong_an_su_dung_dat"
    if "quyet dinh" in h and any(k in h for k in ("giao dat", "cho thue dat", "chuyen muc dich")):
        return "quyet_dinh_giao_dat"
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
    if "uy quyen" in h:
        return "uy_quyen"
    if "mau so 04" in h or "mau 04" in h or "gia han" in h:
        return "don_gia_han"
    if "mau so 02" in h or "mau 02" in h or "chuyen muc dich" in h:
        return "don_chuyen_muc_dich"
    if "mau so 01" in h or "mau 01" in h:
        return "don_giao_thue"
    if "trich luc" in h or "trich do" in h or "do dac" in h:
        return "trich_luc"
    if "to khai" in h:
        return "to_khai_thue"
    if "can cuoc" in h or "cccd" in h or "cmnd" in h or "cmt" in h:
        return "cccd"
    if any(k in h for k in ("so dat", "so do", "so hong", "gcn", "qsdd", "chung nhan")):
        return "gcn"
    if "don de nghi" in h or "don dk" in h or "don dki" in h:
        return "don_chuyen_muc_dich"
    return None


def _detect_cum(labels: list[str]) -> str:
    """Cụm thành phần (giao/thuê | chuyển mục đích | gia hạn) theo ĐƠN đầu tiên trong bộ file."""
    for label in labels:
        if label in catalog.DON_CUM:
            return catalog.DON_CUM[label]
    return catalog.CUM_MAC_DINH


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


def _build_item(file: dict, idx: int, label: str, document_name: str, cum: str) -> dict:
    target, component_name = catalog.resolve(label, cum)
    item = {
        "fileIndex": idx,
        "fileName": str(file.get("name") or f"file-{idx + 1}"),
        "documentName": document_name,
        "componentName": component_name,  # mã TP-H05.* (existing) hoặc "" (bổ sung)
        "target": target,
        "slotKey": "banChinh",
        "needsAddComponent": False,
        "detectedType": label,
    }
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

    # Lượt 1: chốt nhãn từng file. Lượt 2 mới map mã vì ô GCN/trích lục/miễn giảm phụ thuộc CỤM,
    # mà cụm lại suy từ đơn (có thể nằm ở file sau GCN).
    labeled: list[tuple[str, str, dict[str, str]]] = []
    for idx, file in enumerate(raw_files):
        detected = llm_types.get(idx)
        ocr_text = str(ocr_by_name.get(file.get("name"), {}).get("text") or "")

        # LLM LÀ CHÍNH: LLM đã trả cho tệp (kể cả "khac"/nhãn lạ) thì giữ.
        label = (detected or {}).get("label") or ""
        route_src = "llm" if detected is not None else ""
        # LLM không trả kết quả cho tệp (lỗi / thiếu): từ khóa nội dung → tên file.
        if detected is None:
            fb = _label_by_keywords(ocr_text) or _label_by_filename(file.get("name"))
            if fb:
                label = fb
                route_src = "keyword_filename"
        if not catalog.is_valid(label):
            label = "khac"
        route_src = route_src or "default"
        if route_src != "llm":
            # Chốt loại đơn theo tiêu đề chỉ ở đường dự phòng; LLM đã phân biệt 3 loại đơn theo tiêu đề trong prompt.
            label = _refine_don(label, ocr_text)
        labeled.append((label, route_src, detected or {}))

    cum = _detect_cum([label for label, _, _ in labeled])

    attachments: list[dict] = []
    classified: list[dict] = []
    used_names: set[str] = set()
    for idx, file in enumerate(raw_files):
        label, route_src, detected = labeled[idx]
        fallback_label = catalog.display_name(label)
        # documentName: tiêu đề LLM đọc trên giấy; giấy lạ không có tiêu đề → tên tệp bỏ đuôi; còn lại nhãn hiển thị.
        title = str(detected.get("documentName") or "")
        base = title or (str(file.get("name") or "") if label == "khac" else fallback_label)
        document_name = _unique_document_name(base, used_names, fallback_label)

        item = _build_item(file, idx, label, document_name, cum)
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
            "cum": cum,
            "classified": classified,
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
