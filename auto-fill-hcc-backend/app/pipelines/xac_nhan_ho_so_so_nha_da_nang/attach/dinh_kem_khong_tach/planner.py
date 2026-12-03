"""Đính kèm bước "Thành phần hồ sơ" cho thủ tục "Xác nhận hồ sơ cấp mới/cấp lại Giấy chứng nhận biển số
nhà" (cổng DVC Đà Nẵng — Angular mat-table, engine FE `attp-row`, CÙNG cổng #68/#75/#110).

Bảng CHỈ CÓ 1 DÒNG: "Đơn đề nghị cấp giấy chứng nhận số nhà" — Bản chính. Cổng chỉ yêu cầu duy nhất 1
giấy tờ. Giấy chứng nhận QSDĐ được đính kèm THÊM vào chính dòng này như minh chứng (engine attp-row gộp
nhiều file/1 dòng theo componentName). Vì vậy _DON và _GCN cùng trỏ về 1 dòng. CCCD / giấy lạ cũng đính chung dòng này.

Phân loại **LLM-primary**: LLM đọc OCR quyết định loại; rule keyword chỉ DỰ PHÒNG.
"""

import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines.xac_nhan_ho_so_so_nha_da_nang.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_DON = "don_de_nghi"
_GCN = "giay_chung_nhan"
_CCCD = "cccd"
_OTHER = "other"

# DÒNG DUY NHẤT trên bảng. componentName = ĐOẠN TEXT ĐẶC TRƯNG (FE khớp substring fold). Đơn (bản chính) +
# GCN QSDĐ (minh chứng) đều đổ vào dòng này → cùng componentName để engine gộp file. loaiBan cả 2 = Bản chính.
_SINGLE_ROW = {
    "componentName": "Đơn đề nghị cấp giấy chứng nhận số nhà",
    "componentIndex": 1,
    "loaiBan": "Bản chính",
    "documentName": "Đơn đề nghị cấp giấy chứng nhận số nhà",
}
_ROWS: dict[str, dict[str, Any]] = {
    _DON: _SINGLE_ROW,
    _GCN: _SINGLE_ROW,  # GCN QSDĐ đính kèm minh chứng vào cùng dòng Đơn (cổng chỉ có 1 ô).
}
# CCCD không có dòng riêng → đính chung dòng chính (xem build_plan_items).
_SKIP_DOCS = {_CCCD}
_ALLOWED_DOC_TYPES = set(_ROWS) | _SKIP_DOCS | {_OTHER}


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


async def _classify_with_llm(documents: list[dict[str, Any]]) -> dict[int, str]:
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
        if llm_type in _ROWS or llm_type in _SKIP_DOCS:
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
        item["documentName"] = file_name
        item["detectedType"] = doc_type
        items.append(item)
        classified.append({"fileName": file_name, "docType": doc_type, "source": source, "routedTo": _DON})
        extra_files.append(file_name)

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
    if llm_docs:
        try:
            llm_types = await _classify_with_llm(llm_docs)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types)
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
