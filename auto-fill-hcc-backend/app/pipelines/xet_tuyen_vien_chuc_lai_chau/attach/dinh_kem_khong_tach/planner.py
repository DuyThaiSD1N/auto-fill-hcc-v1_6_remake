"""Đính kèm cho "Xét tuyển Viên chức (NĐ 85/2023) (Lai Châu)".

Thành phần hồ sơ có DUY NHẤT 1 ô (Lai Châu, nút "Chọn tệp tin"): Phiếu đăng ký dự tuyển Mẫu 01
(kèm hợp đồng lao động NĐ 115/2020) — Bản chính. Mọi file (Phiếu + CCCD + giấy khác) bơm vào ô này theo slotIndex 0
(engine fixed-slot), MỖI file một item cùng slotKey → FE gom vào cùng input (như các ô cố định Lai Châu khác);
cổng giới hạn 6 MB mỗi tệp nên không ghép các file thành một PDF.

Tên tài liệu: LLM nhận ra Phiếu → tên Phiếu; giấy khác mang tiêu đề LLM đọc trên giấy (không có thì tên tệp bỏ đuôi).
LLM-first: tệp LLM đã trả (kể cả other) giữ kết quả LLM; dò chữ "phiếu đăng ký dự tuyển" chỉ dự phòng khi LLM không trả
tệp đó. Cùng một ô → tên trùng đánh số " 2", " 3" (FE coi trùng tên là đã đính).
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_SLOT_KEY = "phieu_du_tuyen_vien_chuc"
_SLOT_INDEX = 0
_SLOT_NAME = "Phiếu đăng ký dự tuyển theo mẫu số 01 ban hành kèm theo Nghị định số 85/2023/NĐ-CP"
_PHIEU = "phieu_dang_ky_du_tuyen"
_OTHER = "other"
_DOCUMENT_NAME = "Phiếu đăng ký dự tuyển viên chức"
# Tên tệp đính ≤45 ký tự, không ngoặc / "/" / dấu chấm (cổng cắt tên dài, hiểu nhầm dấu chấm là đuôi tệp).
_TITLE_MAX = 45


def _clip_title(value: Any) -> str:
    text = " ".join(re.sub(r"[()\[\]{}.]", " ", str(value or "")).replace("/", "-").split()).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX]
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    """Tên giấy không phải Phiếu: tiêu đề LLM đọc trên giấy; không có thì tên tệp bỏ đuôi (đã làm sạch)."""
    title = re.sub(r"\.(pdf|jpe?g|png|heic|docx?)\s*$", "", str(title or ""), flags=re.IGNORECASE)
    return _clip_title(title) or _clip_title(PurePath(file_name).stem) or "Giấy tờ kèm theo"


def _numbered(name: str, number: int) -> str:
    """Thêm hậu tố số, cắt tên ở ranh giới chữ để cả tên vẫn ≤45 ký tự."""
    suffix = f" {number}"
    if len(name) + len(suffix) > _TITLE_MAX:
        name = name[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" ,;:-")
    return f"{name}{suffix}"


def _rule_type(text: str) -> str:
    """Dự phòng khi LLM không trả tệp: nhận Phiếu đăng ký dự tuyển theo chữ OCR."""
    haystack = fold(text or "")
    if "phieu dang ky du tuyen" in haystack:
        return _PHIEU
    if "mau so 01" in haystack and ("du tuyen vien chuc" in haystack or "nghi dinh so 85/2023" in haystack):
        return _PHIEU
    return _OTHER if haystack.strip() else ""


async def _classify_with_llm(
    documents: list[dict[str, Any]], titles: dict[int, str] | None = None
) -> dict[int, str]:
    """→ {index: "phieu_dang_ky_du_tuyen" | "other"}; ``titles`` (tuỳ chọn) nhận ``tenGiay`` của giấy other."""
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=300, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    out: dict[int, str] = {}
    for item in parsed.get("documents", []) or []:
        try:
            index = int(item.get("index"))
            out[index] = _PHIEU if fold(str(item.get("type") or "")) == _PHIEU else _OTHER
            if titles is not None and out[index] == _OTHER and str(item.get("tenGiay") or "").strip():
                titles[index] = str(item["tenGiay"]).strip()
        except (TypeError, ValueError, AttributeError):
            continue
    return out


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str]]:
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}
    text_by_name = {item.get("name"): str(item.get("text") or "") for item in ocr_results or []}
    counts: dict[str, int] = {}
    attachments: list[dict] = []
    extra: list[str] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        doc_type = llm_types[index] if index in llm_types else _rule_type(text_by_name.get(file_name, ""))
        if doc_type == _PHIEU:
            name = _DOCUMENT_NAME
        else:
            name = _other_name(file_name, llm_titles.get(index))
            extra.append(file_name)
        counts[name] = counts.get(name, 0) + 1
        if counts[name] > 1:
            name = _numbered(name, counts[name])
        attachments.append({
            "fileIndex": index,
            "fileName": file_name,
            "documentName": name,
            "componentName": _SLOT_NAME,
            "target": "fixed-slot",
            "needsAddComponent": False,
            "detectedType": _PHIEU if doc_type == _PHIEU else _OTHER,
            "slotKey": _SLOT_KEY,
            "slotIndex": _SLOT_INDEX,
            "slotName": _SLOT_NAME,
        })
    warnings = []
    if extra:
        warnings.append(f"Giấy tờ không có dòng riêng đã đính chung ô \"{_SLOT_NAME}\": " + ", ".join(extra))
    return attachments, warnings


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options, session
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    if not raw_files:
        return {"attachments": [], "extracted": {}, "errors": ["Chưa có file nào để đính kèm."]}
    errors: list[str] = []

    started = time.monotonic()
    ocr_files = [item for item in raw_files if item.get("type") in _OCR_TYPES]
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    by_name = {item.get("name"): item for item in ocr_results}
    llm_documents = [
        {"index": index, "text": str(by_name[file["name"]].get("text"))}
        for index, file in enumerate(raw_files)
        if str(by_name.get(file["name"], {}).get("text") or "").strip()
    ]
    started = time.monotonic()
    llm_types: dict[int, str] = {}
    llm_titles: dict[int, str] = {}
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings = build_plan_items(raw_files, ocr_results, llm_types, llm_titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [item.get("name") for item in ocr_results if item.get("text")],
            "llmDocuments": [raw_files[doc["index"]]["name"] for doc in llm_documents],
            "slots": [{"slotKey": _SLOT_KEY, "slotIndex": _SLOT_INDEX, "slotName": _SLOT_NAME}],
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
