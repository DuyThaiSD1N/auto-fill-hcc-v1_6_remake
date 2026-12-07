"""Đính kèm bước "Thành phần hồ sơ" cho thủ tục "Cấp mới/cấp lại Giấy chứng nhận số nhà" (cổng DVC Đà
Nẵng — Angular mat-table, engine FE `attp-row`, CÙNG cổng #68/#75).

Bảng CÓ 2 DÒNG:
  1. "Đơn đề nghị cấp/cấp lại Giấy chứng nhận biển số nhà và sơ đồ" — Bản chính.
  2. "Giấy chứng nhận biển số nhà" — Bản sao (cấp mới không có bản cũ → đính Giấy chứng nhận QSDĐ làm minh chứng).

⚠ Tên dòng 2 ("Giấy chứng nhận biển số nhà") là CHUỖI CON của dòng 1 → PHẢI kèm componentIndex để FE
khớp đúng dòng (findAttachmentRowByComponent ưu tiên rows[componentIndex-1]). loaiBan "Bản chính"/"Bản
sao". CCCD / giấy không rõ loại (không có dòng riêng) → đính chung dòng 1, giữ tên tệp gốc.

Phân loại **LLM-primary**: LLM đọc OCR quyết định loại; rule keyword chỉ DỰ PHÒNG.
"""

import re
import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines.cap_gcn_so_nha_da_nang.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_DON = "don_de_nghi"
_GCN = "giay_chung_nhan"
_CCCD = "cccd"
_OTHER = "other"

# componentName = ĐOẠN TEXT ĐẶC TRƯNG của dòng; componentIndex = số thứ tự dòng trên bảng (1-based) để FE
# khớp đúng dòng khi tên bị lồng nhau.
_ROWS: dict[str, dict[str, Any]] = {
    _DON: {
        "componentName": "Đơn đề nghị cấp/cấp lại Giấy chứng nhận biển số nhà và sơ đồ",
        "componentIndex": 1,
        "loaiBan": "Bản chính",
        "documentName": "Đơn đề nghị cấp Giấy chứng nhận biển số nhà",
    },
    _GCN: {
        "componentName": "Giấy chứng nhận biển số nhà",
        "componentIndex": 2,
        "loaiBan": "Bản sao",
        "documentName": "Giấy chứng nhận biển số nhà",
    },
}
# CCCD không có dòng riêng → đính chung dòng chính (xem build_plan_items).
_SKIP_DOCS = {_CCCD}
_ALLOWED_DOC_TYPES = set(_ROWS) | _SKIP_DOCS | {_OTHER}


_TITLE_MAX = 45
_EXT_RE = re.compile(r"\.(pdf|jpe?g|png|heic|docx?|tiff?)$", re.I)
_GIAY_TO_KEM = "Giấy tờ kèm theo"
_CCCD_NAME = "Căn cước công dân"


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


def _dedupe_names(items: list[dict]) -> None:
    """Hai tệp cùng dòng cùng tên → engine FE coi là trùng tài liệu; đánh số " 2", " 3"."""
    seen: dict[tuple[str, str], int] = {}
    for item in items:
        key = (item["componentName"], item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = _numbered(item["documentName"], seen[key])


def _is_identity_text(text: str) -> bool:
    h = _fold(text)
    return any(m in h for m in ("can cuoc cong dan", "chung minh nhan dan", "the can cuoc", "ho chieu", "passport"))


def _rule_doc_type(text: str) -> str:
    """Route TẤT ĐỊNH theo OCR (dự phòng cho LLM)."""
    h = _fold(text)
    if not h:
        return ""
    if "don de nghi" in h and ("so nha" in h or "bien so nha" in h):
        return _DON
    if "giay chung nhan quyen su dung dat" in h or "quyen su dung dat" in h:
        return _GCN
    if "giay chung nhan" in h and "so nha" in h:  # GCN biển số nhà cũ (cấp lại).
        return _GCN
    if _is_identity_text(h):
        return _CCCD
    return ""


def _normalize_doc_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return _OTHER
    if "don" in text or "de nghi" in text:
        return _DON
    if "chung nhan" in text or "gcn" in text or "so do" in text or "quyen su dung" in text:
        return _GCN
    if "cccd" in text or "can cuoc" in text or "cmnd" in text or "ho chieu" in text:
        return _CCCD
    return value if value in _ALLOWED_DOC_TYPES else _OTHER


async def _classify_with_llm(documents: list[dict[str, Any]],
                             titles: dict[int, str] | None = None) -> dict[int, str]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=500, enable_thinking=settings.agent_reasoning)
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


def _build_row_item(file: dict, file_index: int, doc_type: str) -> dict:
    row = _ROWS[doc_type]
    file_name = str(file.get("name") or f"file-{file_index + 1}")
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": row["documentName"],
        "componentName": row["componentName"],
        "componentIndex": row["componentIndex"],
        "loaiBan": row["loaiBan"],
        "target": "attp-row",
        "needsAddComponent": False,
        "detectedType": doc_type,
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
    extra_files: list[str] = []

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        text = str(by_name.get(file_name, {}).get("text") or "")
        llm_type = llm_types.get(idx, "")
        rule_type = _rule_doc_type(text)
        # LLM-primary: ưu tiên phán đoán LLM; rule keyword chỉ dự phòng khi LLM trả other/không hợp lệ.
        if idx in llm_types:
            # LLM đã trả lời (kể cả other) thì giữ; luật dò chữ chỉ dự phòng khi LLM không trả gì cho tệp.
            doc_type, source = llm_type, "llm"
        elif rule_type:
            doc_type, source = rule_type, "rule"
        else:
            doc_type, source = _OTHER, "unknown"

        if doc_type in _ROWS:
            items.append(_build_row_item(file, idx, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source})
            continue
        # CCCD / giấy không có dòng riêng / không rõ loại → đính chung dòng chính, giữ tên tệp gốc (không biết chắc
        # là giấy gì); detectedType giữ loại thật.
        item = _build_row_item(file, idx, _DON)
        item["documentName"] = (_CCCD_NAME if doc_type == _CCCD
                                else _other_name(file_name, (llm_titles or {}).get(idx)))
        item["detectedType"] = doc_type
        items.append(item)
        classified.append({"fileName": file_name, "docType": doc_type, "source": source, "routedTo": _DON})
        extra_files.append(file_name)

    _dedupe_names(items)
    if extra_files:
        warnings.append(
            f"Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính chung dòng \"{_ROWS[_DON]['componentName']}\": "
            + ", ".join(extra_files) + "."
        )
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
