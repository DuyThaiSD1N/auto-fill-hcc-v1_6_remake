"""Đính kèm cho thủ tục Thi tuyển công chức.

Form bước "Thành phần hồ sơ" chỉ có một ô cố định: Phiếu đăng ký dự tuyển (slot 0).
Cổng không có ô riêng cho CCCD/bằng cấp/chứng chỉ/giấy chưa rõ loại → các tệp đó đính chung
ô Phiếu (mỗi tệp một item, giữ tên tệp gốc) + cảnh báo để cán bộ soát; không bỏ tệp nào.
"""

from __future__ import annotations

import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines.thi_tuyen_cong_chuc_mot_cua_moha.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

SLOT = {
    "slotKey": "phieu_dang_ky_du_tuyen",
    "slotIndex": 0,
    "slotName": "Phiếu đăng ký dự tuyển/thi tuyển công chức",
    "detectedType": "Phiếu đăng ký dự tuyển",
}


def is_excluded_document(text: str, file_name: str = "") -> bool:
    _ = file_name
    haystack = _fold(text or "")
    if not haystack:
        return False
    excluded_markers = (
        "can cuoc cong dan",
        "cccd",
        "chung minh nhan dan",
        "the can cuoc",
        "citizen identity card",
        "hochieu",
        "ho chieu",
        "passport",
        "bang tot nghiep",
        "chung chi",
        "giay kham suc khoe",
    )
    return any(marker in haystack for marker in excluded_markers)


def detect_slot_key(text: str, file_name: str = "") -> str:
    """Rule fallback: nhận diện Phiếu đăng ký dự tuyển công chức từ OCR text."""
    _ = file_name
    haystack = _fold(text or "")
    if not haystack:
        return ""
    has_registration_form = "phieu dang ky du tuyen" in haystack or "phieu dang ky thi tuyen cong chuc" in haystack
    if has_registration_form and (
        "cong chuc" in haystack or "nghi dinh so 170/2025" in haystack or "vi tri viec lam du tuyen" in haystack
    ):
        return SLOT["slotKey"]
    if (
        ("mau so 01" in haystack or "mau so 02" in haystack)
        and "vi tri viec lam du tuyen" in haystack
        and "co quan to chuc don vi du tuyen" in haystack
    ):
        return SLOT["slotKey"]
    if "nghi dinh so 170/2025" in haystack and "du tuyen" in haystack:
        return SLOT["slotKey"]
    return ""


def _slot_from_llm_type(value: str) -> str:
    text = _fold(value or "")
    if text == "phieu_dang_ky_du_tuyen" or "phieu dang ky du tuyen" in text:
        return SLOT["slotKey"]
    return ""


async def _classify_documents_with_llm(documents: list[dict[str, Any]]) -> dict[int, str]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=300, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    out: dict[int, str] = {}
    for item in parsed.get("documents", []):
        try:
            idx = int(item.get("index"))
        except Exception:  # noqa: BLE001
            continue
        out[idx] = _slot_from_llm_type(str(item.get("type") or ""))
    return out


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict],
    llm_slots: dict[int, str] | None = None,
) -> tuple[list[dict], list[str]]:
    llm_slots = llm_slots or {}
    by_name = {item.get("name"): item for item in ocr_results}
    items: list[dict] = []
    warnings: list[str] = []
    extra_files: list[str] = []

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        ocr_item = by_name.get(file_name, {})
        text = str(ocr_item.get("text") or "")
        rule_slot = detect_slot_key(text, file_name)
        slot_key = rule_slot or llm_slots.get(idx, "")
        is_phieu = slot_key == SLOT["slotKey"]
        if not is_phieu:
            # Không có ô riêng → đính chung ô Phiếu, giữ tên tệp gốc (không biết chắc là giấy gì).
            extra_files.append(file_name)
        items.append(
            {
                "fileIndex": idx,
                "fileName": file_name,
                "documentName": SLOT["detectedType"] if is_phieu else file_name,
                "componentName": SLOT["slotName"],
                "target": "fixed-slot",
                "needsAddComponent": False,
                "detectedType": SLOT["detectedType"] if is_phieu else "other",
                "slotKey": SLOT["slotKey"],
                "slotIndex": SLOT["slotIndex"],
                "slotName": SLOT["slotName"],
            }
        )

    if extra_files:
        warnings.append(
            f"Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính chung dòng \"{SLOT['slotName']}\": "
            + ", ".join(extra_files)
        )
    return items, warnings


async def plan(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    """Entry point đính kèm cho thi-tuyen-cong-chuc."""
    _ = session
    _ = options or {}
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_files = [f for f in raw_files if f.get("type") in _OCR_TYPES]

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    for r in ocr_results:
        if r.get("error"):
            errors.append(f"OCR {r.get('name')}: {r['error']}")

    ocr_by_name = {r.get("name"): r for r in ocr_results}
    llm_docs: list[dict[str, Any]] = []
    for idx, f in enumerate(raw_files):
        text = str(ocr_by_name.get(f.get("name"), {}).get("text") or "")
        if text.strip() and not detect_slot_key(text, str(f.get("name") or "")) and not is_excluded_document(text, str(f.get("name") or "")):
            llm_docs.append({"index": idx, "fileName": f.get("name"), "text": text})

    t1 = time.monotonic()
    llm_slots: dict[int, str] = {}
    if llm_docs:
        try:
            llm_slots = await _classify_documents_with_llm(llm_docs)
        except Exception as e:  # noqa: BLE001
            errors.append(f"attachment_agent: {e}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    attachments, warnings = build_plan_items(raw_files, ocr_results, llm_slots)
    errors.extend(warnings)
    skipped_ocr = [f["name"] for f in raw_files if f.get("type") not in _OCR_TYPES]
    ocr_text = "\n\n---\n\n".join(
        f"===== {r.get('name') or '(không tên)'} =====\n{str(r.get('text') or '').strip()}"
        for r in ocr_results
        if r.get("text")
    )

    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [r.get("name") for r in ocr_results if r.get("text")],
            "llmDocuments": [doc["fileName"] for doc in llm_docs],
            "skippedOcr": skipped_ocr,
            "slots": [SLOT],
        },
        "ocr_text": ocr_text,
        "stats": {
            "ocr_latency_ms": ocr_ms,
            "llm_latency_ms": llm_ms,
            "total_latency_ms": ocr_ms + llm_ms,
        },
        "errors": errors,
    }
