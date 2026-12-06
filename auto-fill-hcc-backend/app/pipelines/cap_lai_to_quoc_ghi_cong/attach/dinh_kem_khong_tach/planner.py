"""Đính kèm cho thủ tục Cấp lại Bằng Tổ quốc ghi công.

Bước "Thành phần hồ sơ" có 2 ô cố định (dòng 1 Bằng cũ "nếu còn", dòng 2 Đơn Mẫu 16) và mục
"Thêm giấy tờ"/"Giấy tờ khác" cho các giấy tờ còn lại. Planner phân loại từng file rồi:
- Bằng TQGC cũ → fixed-slot 0; Đơn Mẫu 16 → fixed-slot 1 (kèm slotKeywords để extension khớp theo chữ).
- CCCD, Công văn UBND, Danh sách đề nghị → target "new" (đính vào "Giấy tờ khác").
- Giấy chưa rõ loại → ô Bằng cũ nếu đã có Đơn mà chưa có Bằng cũ (tấm bằng OCR hay hỏng), ngược lại ô Đơn Mẫu 16;
  mang tiêu đề LLM đọc trên giấy (không có thì tên tệp bỏ đuôi) + cảnh báo; không bỏ tệp nào.
LLM phân loại mọi tệp có chữ; luật dò chữ chỉ dự phòng cho tệp LLM không trả kết quả.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines.cap_lai_to_quoc_ghi_cong.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_DON_MAU16 = "don_de_nghi_mau16"
_BANG_CU = "bang_tqgc_cu"
_DANH_SACH = "danh_sach_de_nghi"
_CONG_VAN = "cong_van_ubnd"
_IDENTITY = "identity_document"
_OTHER = "other"

# 2 ô cố định trên form, đúng thứ tự cổng đang hiển thị (attachmentContext req_495c5769d53a, 02/12/2026):
# dòng 1 "Bằng “Tổ quốc ghi công” cũ nếu còn", dòng 2 "Đơn đề nghị theo Mẫu số 16…". Extension khớp dòng
# theo slotKeywords trước (không phụ thuộc thứ tự), slotIndex chỉ là dự phòng — trước đây không gửi
# slotKeywords mà slotIndex lại ghi Đơn = 0 nên Đơn và Bằng cũ bị đính ngược dòng.
SLOTS: list[dict[str, Any]] = [
    {
        "slotKey": _BANG_CU,
        "slotIndex": 0,
        "slotName": 'Bằng "Tổ quốc ghi công" cũ nếu còn',
        "slotKeywords": ["cu neu con"],
        "detectedType": 'Bằng "Tổ quốc ghi công" cũ',
        "documentName": "Bằng Tổ quốc ghi công cũ",
    },
    {
        "slotKey": _DON_MAU16,
        "slotIndex": 1,
        "slotName": 'Đơn đề nghị theo Mẫu số 16 Phụ lục I Nghị định số 131/2021/NĐ-CP',
        "slotKeywords": ["don de nghi theo mau so 16", "mau so 16 phu luc i"],
        "detectedType": "Đơn đề nghị cấp lại Bằng Tổ quốc ghi công (Mẫu số 16)",
        "documentName": "Đơn đề nghị cấp lại Bằng Tổ quốc ghi công",
    },
]
_SLOT_BY_KEY = {s["slotKey"]: s for s in SLOTS}

# Giấy tờ khác đính vào mục "Thêm giấy tờ" (target "new").
_NEW_DOCS: dict[str, dict[str, str]] = {
    _IDENTITY: {"documentName": "Căn cước công dân", "detectedType": "Căn cước công dân"},
    _CONG_VAN: {"documentName": "Công văn đề nghị của UBND cấp xã", "detectedType": "Công văn UBND"},
    _DANH_SACH: {
        "documentName": "Danh sách cấp lại Bằng Tổ quốc ghi công",
        "detectedType": "Danh sách đề nghị cấp lại",
    },
}
_ALLOWED_DOC_TYPES = set(_SLOT_BY_KEY) | set(_NEW_DOCS) | {_OTHER}
# Tên tệp do engine đặt theo documentName; cổng cắt / từ chối tên dài từ 50 ký tự tính cả ".pdf".
_TITLE_MAX = 45


def _is_identity_text(text: str) -> bool:
    haystack = _fold(text)
    return any(
        marker in haystack
        for marker in (
            "can cuoc cong dan",
            "chung minh nhan dan",
            "the can cuoc",
            "citizen identity card",
            "identity card",
            "ho chieu",
            "passport",
        )
    )


def _rule_doc_type(text: str) -> str:
    """Phân loại nhanh bằng rule. Nhận diện Đơn Mẫu 16 TRƯỚC để tránh bị cụm 'Tổ quốc ghi công'
    kéo nhầm sang danh sách/công văn/bằng cũ."""
    haystack = _fold(text)
    if not haystack:
        return ""

    # 1. Đơn đề nghị Mẫu 16 — cụm tiêu đề + mục đặc trưng.
    if "to quoc ghi cong" in haystack and (
        "don de nghi" in haystack or "mau so 16" in haystack
    ) and (
        "thong tin nguoi de nghi" in haystack
        or "thong tin ve liet si" in haystack
        or "cap doi/cap lai" in haystack
        or "de nghi cap" in haystack
    ):
        return _DON_MAU16

    # 2. Danh sách đề nghị cấp lại (bảng nhiều cột).
    if ("danh sach" in haystack and "to quoc ghi cong" in haystack) or (
        "danh sach de nghi cap lai bang" in haystack
    ):
        return _DANH_SACH

    # 3. Công văn UBND.
    if "cv-ubnd" in haystack or ("cong van" in haystack and "ubnd" in haystack) or (
        "kinh gui" in haystack and "so noi vu" in haystack and "cap lai bang" in haystack
    ):
        return _CONG_VAN

    # 4. CCCD/giấy tùy thân.
    if _is_identity_text(haystack):
        return _IDENTITY

    # 5. Bằng Tổ quốc ghi công cũ (bản chụp tấm bằng) — bảo thủ, chủ yếu để LLM quyết.
    if "to quoc ghi cong" in haystack and "liet si" in haystack:
        return _BANG_CU

    return ""


def _normalize_doc_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return _OTHER
    if "mau so 16" in text or "mau16" in text or ("don de nghi" in text and "to quoc ghi cong" in text):
        return _DON_MAU16
    if "danh sach" in text:
        return _DANH_SACH
    if "cong van" in text or "cv-ubnd" in text or "ubnd" in text:
        return _CONG_VAN
    if "can cuoc" in text or "cccd" in text or "cmnd" in text or "identity" in text or "ho chieu" in text:
        return _IDENTITY
    if "bang" in text and "cu" in text:
        return _BANG_CU
    return value if value in _ALLOWED_DOC_TYPES else _OTHER


def _clip_title(value: Any) -> str:
    text = " ".join(re.sub(r"[()\[\]{}./\\]", " ", str(value or "")).split()).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX]
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    """Tên giấy chưa xếp loại: tiêu đề LLM đọc trên giấy; không có thì tên tệp bỏ đuôi (đã làm sạch)."""
    title = re.sub(r"\.(pdf|jpe?g|png|heic|docx?)\s*$", "", str(title or ""), flags=re.IGNORECASE)
    return _clip_title(title) or _clip_title(PurePath(file_name).stem) or "Giấy tờ kèm theo"


def _dedupe_names(items: list[dict]) -> None:
    """Hai tệp cùng tên trong một dòng thì engine coi là trùng và bỏ qua tệp sau → đánh số từ tệp thứ hai."""
    seen: dict[tuple, int] = {}
    for item in items:
        key = (item["target"], item.get("slotKey") or item["componentName"], item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = f"{item['documentName'][:_TITLE_MAX - 3].strip()} {seen[key]}"
            if item["target"] == "new":
                item["componentName"] = item["documentName"]


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, str]:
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
        if titles is not None and str(item.get("tenGiay") or "").strip():
            titles[idx] = str(item["tenGiay"]).strip()
    return out


def _build_fixed_item(file: dict, file_index: int, slot_key: str) -> dict:
    slot = _SLOT_BY_KEY[slot_key]
    file_name = str(file.get("name") or f"file-{file_index + 1}")
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": slot["documentName"],
        "componentName": slot["slotName"],
        "target": "fixed-slot",
        "needsAddComponent": False,
        "detectedType": slot["detectedType"],
        "slotKey": slot["slotKey"],
        "slotIndex": slot["slotIndex"],
        "slotName": slot["slotName"],
        "slotKeywords": list(slot["slotKeywords"]),
    }


def _build_new_item(file: dict, file_index: int, doc_type: str) -> dict:
    cfg = _NEW_DOCS[doc_type]
    file_name = str(file.get("name") or f"file-{file_index + 1}")
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": cfg["documentName"],
        "componentName": cfg["documentName"],
        "target": "new",
        "componentIndex": None,
        "needsAddComponent": True,
        "detectedType": cfg["detectedType"],
    }


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict],
    llm_types: dict[int, str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}
    by_name = {item.get("name"): item for item in ocr_results}
    items: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    extra_files: list[str] = []

    decided: list[tuple[str, str]] = []
    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        text = str(by_name.get(file_name, {}).get("text") or "")
        # LLM-first: tệp LLM đã trả kết quả (kể cả other) giữ nguyên; luật dò chữ chỉ dự phòng khi LLM im lặng.
        rule_type = "" if idx in llm_types else _rule_doc_type(text)
        llm_type = llm_types.get(idx, "")
        decided.append((rule_type or (llm_type if llm_type in _ALLOWED_DOC_TYPES else _OTHER), rule_type))

    # Giấy chưa rõ loại: Đơn Mẫu 16 là tờ khai đánh máy, OCR đọc chắc; còn tấm Bằng cũ là giấy trang trí, OCR hay ra
    # chữ ảo / gần rỗng nên LLM trả other (req_ac33a59ce268). Hồ sơ đã có Đơn mà chưa có Bằng cũ thì giấy chưa rõ loại
    # vào dòng 1 Bằng cũ; chưa có Đơn thì vào dòng Đơn như cũ.
    found = {doc_type for doc_type, _ in decided}
    unknown_slot = _BANG_CU if _DON_MAU16 in found and _BANG_CU not in found else _DON_MAU16

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        doc_type, rule_type = decided[idx]

        if doc_type in _SLOT_BY_KEY:
            items.append(_build_fixed_item(file, idx, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "source": "rule" if rule_type else "llm"})
            continue
        if doc_type in _NEW_DOCS:
            items.append(_build_new_item(file, idx, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "source": "rule" if rule_type else "llm"})
            continue

        # Chưa rõ loại → ô cố định (luôn có, không phụ thuộc nút "Thêm giấy tờ"), mang tiêu đề thật của giấy.
        item = _build_fixed_item(file, idx, unknown_slot)
        item["documentName"] = _other_name(file_name, llm_titles.get(idx))
        item["detectedType"] = _OTHER
        items.append(item)
        classified.append({"fileName": file_name, "docType": _OTHER, "source": "unknown", "routedTo": unknown_slot})
        extra_files.append(file_name)

    _dedupe_names(items)
    if extra_files:
        warnings.append(
            f"Giấy tờ chưa rõ loại đã đính chung dòng \"{_SLOT_BY_KEY[unknown_slot]['slotName']}\": "
            + ", ".join(extra_files) + "."
        )
    return items, warnings, classified


async def plan(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    """Entry point đính kèm cho cap-lai-to-quoc-ghi-cong."""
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
            "slots": SLOTS,
        },
        "stats": {
            "ocr_latency_ms": ocr_ms,
            "llm_latency_ms": llm_ms,
            "total_latency_ms": ocr_ms + llm_ms,
        },
        "errors": errors,
    }
