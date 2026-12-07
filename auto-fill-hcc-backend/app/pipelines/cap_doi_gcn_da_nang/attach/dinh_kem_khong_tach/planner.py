"""Đính kèm "Thành phần hồ sơ" cho "Cấp đổi Giấy chứng nhận QSDĐ..." (cổng DVC Đà Nẵng — engine `attp-row`).

Bảng thành phần hồ sơ có 3 dòng:
  (1) Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số 18)   → Bản chính
  (2) Bản gốc Giấy chứng nhận đã cấp                                         → Bản gốc
  (3) Mảnh trích đo bản đồ địa chính thửa đất                                → Bản sao
FE khớp dòng bằng componentName (substring fold), tick + chọn loaiBan + set file. Phân loại **LLM-primary**;
rule keyword chỉ DỰ PHÒNG. CCCD / Giấy ủy quyền / GCN ĐKDN không có dòng riêng → bỏ qua (chỉ đối chiếu).
"""

import re
import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from . import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_DON_M18 = "don_m18"
_BAN_GOC_GCN = "ban_goc_gcn"
_MANH_TRICH_DO = "manh_trich_do"
_CCCD = "cccd"
_OTHER = "other"

# componentName = ĐOẠN TEXT ĐẶC TRƯNG của dòng (FE khớp substring fold vào nhãn dòng lấy từ DOM).
# loaiBan theo radio thật của từng dòng (đọc từ HTML đính kèm).
_ROWS: dict[str, dict[str, str]] = {
    _DON_M18: {"componentName": "Đơn đăng ký biến động đất đai", "loaiBan": "Bản chính",
               "documentName": "Đơn đăng ký biến động đất đai Mẫu số 18"},
    _BAN_GOC_GCN: {"componentName": "Bản gốc Giấy chứng nhận đã cấp", "loaiBan": "Bản gốc",
               "documentName": "Bản gốc Giấy chứng nhận đã cấp"},
    _MANH_TRICH_DO: {"componentName": "Mảnh trích đo bản đồ địa chính", "loaiBan": "Bản sao",
               "documentName": "Mảnh trích đo bản đồ địa chính thửa đất"},
}

# CCCD chỉ đối chiếu → bỏ qua.
_SKIP_DOCS = {_CCCD}
_ALLOWED_DOC_TYPES = set(_ROWS) | _SKIP_DOCS | {_OTHER}


_TITLE_MAX = 45
_EXT_RE = re.compile(r"\.(pdf|jpe?g|png|heic|docx?|tiff?)$", re.I)
_GIAY_TO_KEM = "Giấy tờ kèm theo"


def _clip_title(value: Any) -> str:
    """Tiêu đề LLM đọc trên giấy → tên tài liệu: bỏ đuôi tệp, ngoặc, "/", dấu chấm; cắt ở ranh giới chữ ≤45."""
    text = _EXT_RE.sub("", str(value or "").strip())
    text = re.sub(r"[()\[\]{}.]", " ", text).replace("/", "-")
    text = re.sub(r"\s+", " ", text).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX].rstrip(" -,;:")
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    return _clip_title(title) or _clip_title(_EXT_RE.sub("", file_name)) or _GIAY_TO_KEM


def _numbered(name: str, n: int) -> str:
    """Tên trùng thứ n trong cùng dòng: cắt phần gốc ở ranh giới chữ để cả hậu tố vẫn ≤45."""
    suffix = f" {n}"
    base = name
    if len(base) + len(suffix) > _TITLE_MAX:
        base = base[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" -,;:")
    return base + suffix



def _is_identity_text(text: str) -> bool:
    h = _fold(text)
    return any(m in h for m in ("can cuoc cong dan", "chung minh nhan dan", "the can cuoc", "ho chieu", "passport"))


def _rule_doc_type(text: str) -> str:
    """Route TẤT ĐỊNH theo OCR (dự phòng cho LLM). Dấu hiệu đặc trưng trước."""
    h = _fold(text)
    if not h:
        return ""
    if "don dang ky bien dong" in h or "mau so 18" in h:
        return _DON_M18
    if "manh trich do" in h or "trich do ban do dia chinh" in h or "phieu do dac" in h or ("do dac" in h and "thua dat" in h):
        return _MANH_TRICH_DO
    if "giay chung nhan quyen su dung dat" in h or ("giay chung nhan" in h and "quyen su dung dat" in h) or "trang bo sung" in h:
        return _BAN_GOC_GCN
    if _is_identity_text(h):
        return _CCCD
    return ""


def _normalize_doc_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return _OTHER
    if text in _ALLOWED_DOC_TYPES:
        return text
    if "18" in text or ("don" in text and "bien dong" in text):
        return _DON_M18
    if "trich do" in text or "do dac" in text or "phieu" in text:
        return _MANH_TRICH_DO
    if "gcn" in text or "chung nhan" in text or "so do" in text or "bo sung" in text:
        return _BAN_GOC_GCN
    if "cccd" in text or "can cuoc" in text or "cmnd" in text or "ho chieu" in text:
        return _CCCD
    return _OTHER


async def _classify_with_llm(documents: list[dict[str, Any]],
                             titles: dict[int, str] | None = None) -> dict[int, str]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=400, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    out: dict[int, str] = {}
    for item in parsed.get("documents", []) or []:
        try:
            idx = int(item.get("index"))
        except Exception:  # noqa: BLE001
            continue
        out[idx] = _normalize_doc_type(str(item.get("docType") or item.get("type") or ""))
        if titles is not None and out[idx] == _OTHER:
            titles[idx] = str(item.get("tenGiay") or "")
    return out


_CCCD_LABEL = "Căn cước công dân"


def _build_row_item(
    file: dict, file_index: int, doc_type: str, *, fallback: bool = False, document_name: str = "",
) -> dict:
    row = _ROWS[doc_type]
    file_name = str(file.get("name") or f"file-{file_index + 1}")
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        # FE (attp-row) đặt tên File tải lên = documentName, rỗng thì dùng tên gốc (giấy chưa biết loại).
        # FE dedup theo (documentName || fileName) → nhiều file cùng loại trong 1 dòng phải mang tên KHÁC
        # nhau (đánh số ở build_plan_items) để không bị coi là trùng.
        "documentName": document_name,
        # Tên thành phần hồ sơ (để tham chiếu/hiển thị; KHÔNG dùng đặt tên file).
        "rowDocumentName": row["documentName"],
        "componentName": row["componentName"],
        "loaiBan": row["loaiBan"],
        "target": "attp-row",
        "needsAddComponent": False,
        "detectedType": doc_type,
        "fallback": fallback,
    }


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict],
    llm_types: dict[int, str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    llm_types = llm_types or {}
    by_name = {item.get("name"): item for item in ocr_results}
    items: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    name_counts: dict[str, int] = {}

    def numbered(label: str) -> str:
        name_counts[label] = name_counts.get(label, 0) + 1
        return label if name_counts[label] == 1 else _numbered(label, name_counts[label])

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        text = str(by_name.get(file_name, {}).get("text") or "")
        llm_type = llm_types.get(idx, "")
        rule_type = _rule_doc_type(text)
        # LLM-PRIMARY: ưu tiên LLM; rule chỉ dùng khi LLM rỗng/không hợp lệ (lỗi 502...).
        if idx in llm_types:
            # LLM đã trả lời (kể cả other) thì giữ; luật dò chữ chỉ dự phòng khi LLM không trả gì cho tệp.
            doc_type, source = llm_type, "llm"
        elif rule_type:
            doc_type, source = rule_type, "rule"
        else:
            doc_type, source = _OTHER, "unknown"

        if doc_type in _ROWS:
            items.append(_build_row_item(file, idx, doc_type, document_name=numbered(_ROWS[doc_type]["documentName"])))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source})
            continue

        # KHÔNG khớp dòng cụ thể (CCCD / giấy tờ khác / không xác định) → MẶC ĐỊNH đưa vào dòng "Đơn đăng ký
        # biến động" (thành phần chính) để KHÔNG bỏ sót file nào. CCCD mang tên theo loại; giấy chưa biết loại mang
        # tiêu đề LLM đọc trên giấy (không có thì tên tệp bỏ đuôi); dòng đơn nhận nhiều file. Cán bộ tự sắp xếp lại.
        fallback_name = numbered(_CCCD_LABEL if doc_type == _CCCD
                                 else _other_name(file_name, (llm_titles or {}).get(idx)))
        items.append(_build_row_item(file, idx, _DON_M18, fallback=True, document_name=fallback_name))
        classified.append({"fileName": file_name, "docType": doc_type, "source": source, "fallbackTo": _DON_M18})

    return items, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options or {}
    _ = session
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_files = [f for f in raw_files if f.get("type") in _OCR_TYPES]

    from app.services import ocr

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    ocr_by_name = {item.get("name"): item for item in ocr_results}
    llm_docs: list[dict[str, Any]] = []
    for idx, file in enumerate(raw_files):
        text = str(ocr_by_name.get(file.get("name"), {}).get("text") or "")
        if text.strip():
            llm_docs.append({"index": idx, "text": text})

    t1 = time.monotonic()
    llm_types: dict[int, str] = {}
    llm_titles: dict[int, str] = {}
    if llm_docs:
        try:
            llm_types = await _classify_with_llm(llm_docs, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, llm_titles)
    errors.extend(warnings)
    skipped_ocr = [f["name"] for f in raw_files if f.get("type") not in _OCR_TYPES]

    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [r.get("name") for r in ocr_results if r.get("text")],
            "llmDocuments": [raw_files[doc["index"]]["name"] for doc in llm_docs],
            "classified": classified,
            "skippedOcr": skipped_ocr,
            "rows": [{"docType": k, **v} for k, v in _ROWS.items()],
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
