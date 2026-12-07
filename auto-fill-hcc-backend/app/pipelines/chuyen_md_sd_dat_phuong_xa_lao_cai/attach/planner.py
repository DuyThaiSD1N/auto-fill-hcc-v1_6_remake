"""Đính kèm cho [Lào Cai] Chuyển mục đích sử dụng đất cấp phường/xã (1.115679).

LLM đọc OCR từng file → nhãn rút gọn (catalog.py). BE đổi nhãn thành:
  - ô fixed-slot của đúng MỘT dòng bảng "Thành phần hồ sơ" (FE khoanh vùng theo sectionHeader, tích checkbox
    dòng rồi bơm tệp);
  - hoặc một dòng "Giấy tờ khác" (target=new, tên = documentName) cho giấy tờ không có dòng riêng: giấy uỷ
    quyền, hồ sơ nghĩa vụ tài chính, hồ sơ đo đạc, GCN đăng ký doanh nghiệp, thông báo kết quả, tài liệu khác.
CCCD không có dòng riêng → cũng xuống "Giấy tờ khác" (giữ tên) kèm cảnh báo; không bỏ tệp nào.

MỖI TỆP CHỈ VÀO MỘT DÒNG: hồ sơ mẫu của thủ tục này quét gộp cả cụm nghĩa vụ tài chính + đo đạc vào một PDF
(14 trang, 6,33 MB) — vượt trần 6 MB của cổng nên planner loại từ đầu và báo lại để cán bộ tách tệp.
"""

import re
import time
import unicodedata
from typing import Any

from app.config import settings
from app.pipelines._shared import fold, normalize_document_name
from app.pipelines._shared.documents import join_ocr_documents
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client

from . import catalog
from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
# Cổng Lào Cai: "Đính kèm Tệp tin vào các thành phần hồ sơ tương ứng… Dung lượng tối đa là 6 Mb".
_MAX_FILE_BYTES = 6 * 1024 * 1024


def _truncate_text(text: str, limit: int = 3500) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[:limit] + "..."


def _data_url_size(data_url: str) -> int:
    payload = re.sub(r"\s+", "", str(data_url or "").partition(",")[2])
    if not payload:
        return 0
    padding = len(payload) - len(payload.rstrip("="))
    return max(0, (len(payload) * 3) // 4 - padding)


# Tên thành tên tệp khi FE dựng file: cổng cắt / từ chối từ 50 ký tự tính cả ".pdf".
_MAX_NAME = 45
_FALLBACK_NAME = "Giấy tờ kèm theo"


def _clip(text: str, limit: int = _MAX_NAME) -> str:
    text = text.strip(" -_,")
    if len(text) > limit:
        text = text[:limit + 1].rsplit(" ", 1)[0][:limit]
    return text.strip(" -_,")


def _clean_title(text: str) -> str:
    """Tiêu đề LLM có số hiệu "1678/QĐ-UBND": normalize_document_name nhận TÊN TỆP (Path.stem cắt mất phần trước
    "/") → tự làm sạch: "/", ngoặc, dấu chấm, ký tự lạ thành khoảng trắng."""
    text = re.sub(r"\.(pdf|jpe?g|png|docx?)\s*$", "", unicodedata.normalize("NFC", str(text or "")), flags=re.I)
    return " ".join(re.sub(r"[^\w\s,\-]", " ", text).split())


def _unique_document_name(base: str, used: set[str], fallback: str) -> str:
    value = _clip(_clean_title(base)) or _clip(fallback)
    key = fold(value)
    if key and key not in used:
        used.add(key)
        return value
    suffix = 2
    while True:
        candidate = f"{_clip(value, _MAX_NAME - len(f' {suffix}'))} {suffix}"
        if fold(candidate) not in used:
            used.add(fold(candidate))
            return candidate
        suffix += 1


def _fallback_name(label: str, file_name: str) -> str:
    """Tên khi LLM không đọc được tiêu đề: loại đã học → tên loại; giấy lạ → tên tệp bỏ đuôi → tên chung."""
    if label != "khac":
        return catalog.display_name(label)
    return _clip(normalize_document_name(file_name, _FALLBACK_NAME).replace("_", " ")) or _FALLBACK_NAME


async def _classify_with_llm(documents: list[dict[str, Any]]) -> dict[int, dict[str, str]]:
    if not documents:
        return {}
    docs = [{"index": item["index"], "text": _truncate_text(item.get("text", ""))} for item in documents]
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(docs)},
    ]
    raw = await client.chat(messages, max_tokens=900, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw) or {}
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
    offset = 0 if any(idx == 0 for idx, _ in raw_items) else 1
    valid = {d["index"] for d in documents}
    for raw_idx, item in raw_items:
        idx = raw_idx - offset
        if idx in valid:
            out[idx] = _coerce(item)
    return out


def _fixed_item(entry: dict, position: int) -> dict:
    slot = catalog.slot(position)
    return {
        "fileIndex": entry["idx"],
        "fileName": entry["fileName"],
        "documentName": entry["documentName"],
        "componentName": slot["slotName"],
        "target": "fixed-slot",
        "needsAddComponent": False,
        "detectedType": entry["label"],
        "slotKey": slot["slotKey"],
        "slotName": slot["slotName"],
        "sectionHeader": slot["sectionHeader"],
        "slotKeywords": slot["slotKeywords"],
        "tickRow": True,
    }


def _other_item(entry: dict) -> dict:
    # FE: target=new trên cổng có danh sách "Giấy tờ khác" → thêm dòng, gõ tên rồi gán tệp.
    return {
        "fileIndex": entry["idx"],
        "fileName": entry["fileName"],
        "documentName": entry["documentName"],
        "componentName": entry["documentName"],
        "target": "new",
        "needsAddComponent": True,
        "detectedType": entry["label"],
        # Cổng iGate VNPT: bấm option "Chọn tệp tin" mở hộp thoại file của hệ điều hành → FE chỉ gán thẳng.
        "noChooserClick": True,
    }


def build_plan_items(
    files: list[dict],
    llm_types: dict[int, dict[str, str]] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    llm_types = llm_types or {}
    entries: list[dict] = []
    used_names: set[str] = set()
    for position, file in enumerate(files):
        idx = int(file.get("_index", position))
        detected = llm_types.get(idx) or {}
        label = detected.get("label") or "khac"
        fallback = _fallback_name(label, str(file.get("name") or ""))
        entries.append({
            "idx": idx,
            "fileName": str(file.get("name") or f"file-{idx + 1}"),
            "label": label,
            "documentName": _unique_document_name(detected.get("documentName") or fallback, used_names, fallback),
        })

    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    extra_files: list[str] = []
    for entry in entries:
        base = {"fileName": entry["fileName"], "label": entry["label"], "documentName": entry["documentName"]}
        if entry["label"] in catalog.SKIPPED_LABELS:
            # Không có dòng riêng → "Giấy tờ khác" để không rơi tệp.
            attachments.append(_other_item(entry))
            classified.append({**base, "target": "new", "routedTo": "giay_to_khac", "reason": "not_a_component"})
            extra_files.append(entry["fileName"])
            continue

        position = catalog.row_for(entry["label"])
        if position:
            item = _fixed_item(entry, position)
            attachments.append(item)
            classified.append({**base, "target": "fixed-slot", "slotKey": item["slotKey"]})
        else:
            if entry["label"] == "khac":
                extra_files.append(entry["fileName"])
            attachments.append(_other_item(entry))
            classified.append({**base, "target": "new"})

    labels = {entry["label"] for entry in entries}
    if not labels.intersection(catalog.DON_LABELS):
        warnings.append(
            "Không thấy Đơn đề nghị (Mẫu số 02 chuyển mục đích, Mẫu số 03 chuyển hình thức hoặc Mẫu số 17 "
            "gia hạn) — đây là thành phần bắt buộc, dòng Đơn sẽ để trống. Cán bộ kiểm tra lại hồ sơ."
        )
    if "don_mau_02" in labels and "gcn" not in labels:
        warnings.append(
            "Hồ sơ chuyển mục đích nhưng không thấy Giấy chứng nhận quyền sử dụng đất — dòng "
            f"\"{catalog.row_name(catalog.ROW_GCN)}\" sẽ để trống. Nếu Giấy chứng nhận nằm chung tệp với "
            "giấy tờ khác thì cán bộ tách riêng rồi đính bổ sung."
        )
    if extra_files:
        warnings.append(
            "Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính vào \"Giấy tờ khác\" để không bỏ sót — cán bộ "
            f"kiểm tra lại: {', '.join(extra_files)}."
        )

    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options or {}
    errors: list[str] = []
    raw_files = [
        {"name": file.name, "type": file.type, "dataUrl": file.dataUrl, "_index": idx}
        for idx, file in enumerate(files)
    ]
    valid_files: list[dict] = []
    for file in raw_files:
        size = _data_url_size(file.get("dataUrl", ""))
        if size > _MAX_FILE_BYTES:
            errors.append(
                f"File '{file['name']}' vượt quá 6 MB ({size / 1024 / 1024:.2f} MB) — cổng Lào Cai không "
                "nhận, đã bỏ qua. Hãy tách tệp hoặc quét lại ở DPI thấp hơn rồi đính bổ sung."
            )
        else:
            valid_files.append(file)

    ocr_files = [file for file in valid_files if file.get("type") in _OCR_TYPES]
    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    for result in ocr_results:
        if result.get("error"):
            errors.append(f"OCR {result.get('name')}: {result['error']}")

    ocr_by_name = {result.get("name"): result for result in ocr_results}
    llm_docs = [
        {"index": file["_index"], "text": str(ocr_by_name.get(file.get("name"), {}).get("text") or "")}
        for file in valid_files
    ]

    t1 = time.monotonic()
    llm_types: dict[int, dict[str, str]] = {}
    if any(doc["text"].strip() for doc in llm_docs):
        try:
            llm_types = await _classify_with_llm(llm_docs)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    attachments, warnings, classified = build_plan_items(valid_files, llm_types)
    errors.extend(warnings)

    return {
        "attachments": attachments,
        "extracted": {
            "documents": [file["name"] for file in raw_files],
            "ocrDocuments": [result.get("name") for result in ocr_results if result.get("text")],
            "llmDocuments": [file["name"] for file in valid_files],
            "sessionId": (session or {}).get("request_id"),
            "classified": classified,
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "ocr_text": join_ocr_documents(ocr_results),
        "llm_output": {str(idx): value for idx, value in llm_types.items()},
        "errors": errors,
    }
