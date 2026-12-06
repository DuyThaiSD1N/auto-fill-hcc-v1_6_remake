"""Đính kèm cho [Lào Cai] Đăng ký biến động (1.115671).

LLM đọc OCR từng file → nhãn rút gọn (catalog.py) + nhóm hồ sơ. Nhóm lấy theo VĂN BẢN CĂN CỨ có trong hồ sơ
(thỏa thuận hộ gia đình / cho phép công trình ngầm / cho phép điều chuyển tài sản công / bản án - trọng tài /
xử lý tài sản thế chấp); không có căn cứ nào thì theo nhóm LLM suy ra; vẫn không rõ → nhóm (1). BE đổi nhãn thành:
  - ô fixed-slot của đúng dòng trong nhóm (FE khoanh vùng theo tiêu đề nhóm, tích checkbox dòng rồi bơm tệp);
  - hoặc một dòng "Giấy tờ khác" (target=new, tên = documentName) cho giấy tờ không có dòng trong nhóm: mảnh
    trích đo khi đang ở nhóm (3), đơn/hợp đồng của nhóm khác, hóa đơn, tờ khai thuế, tài liệu khác.
CCCD không có dòng riêng → cũng xuống "Giấy tờ khác" (giữ tên) kèm cảnh báo; không bỏ tệp nào.

Đơn/GCN/bản vẽ/trích đo/ủy quyền có mặt ở MỌI nhóm nên không được dùng để đoán nhóm — chỉ văn bản căn cứ mới
phân biệt được. Chọn sai nhóm thì cán bộ phải bỏ tích cả 6 dòng rồi làm lại, nên thà rơi xuống "Giấy tờ khác".
"""

import re
import time
import unicodedata
from typing import Any

from app.config import settings
from app.pipelines._shared import fold
from app.pipelines._shared.documents import join_ocr_documents
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client

from . import catalog
from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
# Cổng Lào Cai: "Dung lượng tối đa là 6 Mb".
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


# documentName thành tên tệp khi FE dựng file: cổng cắt / từ chối từ 50 ký tự tính cả ".pdf".
_MAX_NAME = 45
_FALLBACK_NAME = "Giấy tờ kèm theo"


def _clip_name(value: str, limit: int = _MAX_NAME) -> str:
    # Ô tên tài liệu chỉ nhận chữ, số, khoảng trắng, "_" và "-"; ngoặc / "/" / dấu chấm làm cổng hiểu nhầm đuôi tệp.
    text = unicodedata.normalize("NFC", str(value or ""))
    text = re.sub(r"\s+", " ", "".join(ch if ch.isalnum() or ch in " _-" else " " for ch in text)).strip(" -_,")
    if len(text) > limit:
        text = text[:limit + 1].rsplit(" ", 1)[0][:limit]
    return text.strip(" -_,")


def _fallback_name(label: str, file_name: str) -> str:
    """Tên khi LLM không đặt: tên cố định của loại; giấy lạ thì tên tệp bỏ đuôi, rỗng nữa thì tên chung."""
    if label != "khac":
        return catalog.display_name(label)
    return _clip_name(re.sub(r"\.[A-Za-z0-9]{1,5}$", "", str(file_name or "")).replace("_", " ")) or _FALLBACK_NAME


def _unique_document_name(base: str, used: set[str], fallback: str) -> str:
    value = _clip_name(base) or _clip_name(fallback) or _FALLBACK_NAME
    key = fold(value)
    if key and key not in used:
        used.add(key)
        return value
    suffix = 2
    while True:
        candidate = f"{_clip_name(value, _MAX_NAME - len(f' {suffix}'))} {suffix}"
        if fold(candidate) not in used:
            used.add(fold(candidate))
            return candidate
        suffix += 1


async def _classify_with_llm(documents: list[dict[str, Any]]) -> tuple[str, dict[int, dict[str, str]]]:
    if not documents:
        return "", {}
    docs = [{"index": item["index"], "text": _truncate_text(item.get("text", ""))} for item in documents]
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(docs)},
    ]
    raw = await client.chat(messages, max_tokens=900, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw) or {}
    parsed_docs = parsed.get("documents", []) or []
    group = str(parsed.get("group") or "").strip().strip("()")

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
        return group, out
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
    return group, out


def _fixed_item(entry: dict, row: tuple[str, int]) -> dict:
    slot = catalog.slot(row)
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


def _pick_group(entries: list[dict], llm_group: str) -> tuple[str, str]:
    """Nhóm hồ sơ = nhóm của VĂN BẢN CĂN CỨ đầu tiên đọc được; không có thì tin LLM; không nữa → nhóm (1)."""
    can_cu = [catalog.CAN_CU_GROUP[e["label"]] for e in entries if e["label"] in catalog.CAN_CU_GROUP]
    if can_cu:
        # Nhiều căn cứ khác nhóm là hồ sơ bất thường → lấy căn cứ xuất hiện đầu tiên, phần còn lại xuống
        # "Giấy tờ khác" để cán bộ nhìn thấy và tự xử lý, thay vì im lặng tích nhầm nhóm.
        return can_cu[0], "can_cu"
    if llm_group in catalog.SECTION_HEADERS:
        return llm_group, "llm"
    return catalog.GROUP_1, "default"


def build_plan_items(
    files: list[dict],
    llm_types: dict[int, dict[str, str]] | None = None,
    llm_group: str = "",
) -> tuple[list[dict], list[str], list[dict], str, str]:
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

    group, group_source = _pick_group(entries, llm_group)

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

        row = catalog.row_for(entry["label"], group)
        if row:
            item = _fixed_item(entry, row)
            attachments.append(item)
            classified.append({**base, "target": "fixed-slot", "slotKey": item["slotKey"]})
        else:
            if entry["label"] == "khac":
                extra_files.append(entry["fileName"])
            attachments.append(_other_item(entry))
            classified.append({**base, "target": "new"})

    if extra_files:
        warnings.append(
            "Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính vào \"Giấy tờ khác\" để không bỏ sót — cán bộ "
            f"kiểm tra lại: {', '.join(extra_files)}."
        )

    return attachments, warnings, classified, group, group_source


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
            errors.append(f"File '{file['name']}' vượt quá 6 MB ({size / 1024 / 1024:.2f} MB) — đã bỏ qua.")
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
    llm_group, llm_types = "", {}
    if any(doc["text"].strip() for doc in llm_docs):
        try:
            llm_group, llm_types = await _classify_with_llm(llm_docs)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    attachments, warnings, classified, group, group_source = build_plan_items(valid_files, llm_types, llm_group)
    errors.extend(warnings)

    return {
        "attachments": attachments,
        "extracted": {
            "documents": [file["name"] for file in raw_files],
            "ocrDocuments": [result.get("name") for result in ocr_results if result.get("text")],
            "llmDocuments": [file["name"] for file in valid_files],
            "sessionId": (session or {}).get("request_id"),
            "group": group,
            "groupSource": group_source,
            "classified": classified,
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "ocr_text": join_ocr_documents(ocr_results),
        "llm_output": {"group": llm_group, **{str(idx): value for idx, value in llm_types.items()}},
        "errors": errors,
    }
