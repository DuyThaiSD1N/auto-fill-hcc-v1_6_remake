"""Đính kèm cho thủ tục xác định mức độ khuyết tật (1.001699) — chế độ KHÔNG tách: mỗi tệp một mục, đính nguyên tệp.

Chế độ tách (dinh_kem_tach) cắt PDF gộp theo trang rồi chạy lại chính planner này trên từng giấy đã cắt.
Form bước Thành phần hồ sơ có các ô upload cố định. Pipeline này OCR + LLM để
phân loại file vào đúng slot rồi trả target="fixed-slot" cho extension.
CCCD / giấy tờ tùy thân không có ô riêng → đính dòng 1 "Bản sao các giấy tờ liên quan đến khuyết tật".
Giấy chưa rõ loại → đính chung ô Đơn đề nghị (FE gom nhiều tệp cùng slotKey vào một ô), tên = tiêu đề LLM đọc trên
giấy (rỗng thì tên tệp bỏ đuôi) + cảnh báo; không bỏ tệp nào. LLM-first: luật dò chữ chỉ chạy cho tệp LLM không trả
kết quả; LLM trả other thì giữ other.
"""

import re
import time
from pathlib import Path
from typing import Any

from app.config import settings
from app.pipelines._shared import fold
from app.pipelines.khuyet_tat.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_DOC_RELATED = "disability_related_docs"
_DOC_MEDICAL_CONCLUSION = "medical_assessment_conclusion"
_DOC_APPLICATION = "disability_application_form"
_DOC_OTHER = "other"
_DOC_IDENTITY = "identity_card"
# Tên thành tên tệp khi FE dựng file: cổng cắt / từ chối từ 50 ký tự tính cả ".pdf".
_MAX_NAME = 45
_FALLBACK_NAME = "Giấy tờ kèm theo"

SLOTS: list[dict[str, Any]] = [
    {
        "slotKey": _DOC_RELATED,
        "slotIndex": 0,
        "slotName": "Bản sao các giấy tờ liên quan đến khuyết tật",
        "detectedType": "Giấy tờ liên quan đến khuyết tật",
        "documentName": "Giấy tờ liên quan đến khuyết tật",
    },
    {
        "slotKey": _DOC_MEDICAL_CONCLUSION,
        "slotIndex": 1,
        "slotName": "Bản sao kết luận của Hội đồng Giám định y khoa",
        "detectedType": "Kết luận của cơ sở y tế về tình trạng bệnh",
        "documentName": "Kết luận của cơ sở y tế về tình trạng bệnh",
    },
    {
        "slotKey": _DOC_APPLICATION,
        "slotIndex": 3,
        "slotName": "Đơn đề nghị theo Mẫu số 01",
        "detectedType": "Đơn đề nghị xác định mức độ khuyết tật",
        "documentName": "Đơn đề nghị xác định mức độ khuyết tật",
    },
]

_SLOT_BY_KEY = {item["slotKey"]: item for item in SLOTS}
_ALLOWED_DOC_TYPES = set(_SLOT_BY_KEY) | {_DOC_OTHER, _DOC_IDENTITY}


def _clip(text: str, limit: int = _MAX_NAME) -> str:
    """Bỏ đuôi tệp, ngoặc, "/", dấu chấm (cổng hiểu nhầm đuôi tệp / thư mục); cắt ở ranh giới chữ."""
    text = re.sub(r"\.(pdf|jpe?g|png|docx?)\s*$", "", str(text or ""), flags=re.I)
    text = re.sub(r"\s+", " ", re.sub(r"[()\[\]{}/.\\_]", " ", text)).strip(" -,")
    if len(text) > limit:
        text = text[:limit + 1].rsplit(" ", 1)[0][:limit]
    return text.strip(" -,")


def _other_name(file_name: str, title: str) -> str:
    """Giấy chưa rõ loại: tiêu đề LLM đọc trên giấy → tên tệp bỏ đuôi → tên chung."""
    return _clip(title) or _clip(Path(file_name).stem) or _FALLBACK_NAME


def _dedupe_names(items: list[dict]) -> None:
    """Hai tệp cùng tên trong một ô bị extension coi là đã đính → đánh số " 2", " 3", tổng vẫn ≤45."""
    used: set[tuple[str, str]] = set()
    for item in items:
        base, name, n = item["documentName"], item["documentName"], 2
        while (item["slotKey"], fold(name)) in used:
            name, n = f"{_clip(base, _MAX_NAME - len(f' {n}'))} {n}", n + 1
        used.add((item["slotKey"], fold(name)))
        item["documentName"] = name


def _is_identity_text(text: str) -> bool:
    haystack = fold(text)
    return any(
        marker in haystack
        for marker in (
            "can cuoc cong dan",
            "chung minh nhan dan",
            "the can cuoc",
            "citizen identity card",
            "identity card",
            "ho chieu",
        )
    )


def _rule_doc_type(text: str) -> str:
    haystack = fold(text)
    if not haystack:
        return ""

    if (
        "don de nghi" in haystack
        and (
            "xac dinh muc do khuyet tat" in haystack
            or "xac dinh lai muc do khuyet tat" in haystack
            or "cap giay xac nhan khuyet tat" in haystack
            or "mau so 01" in haystack
            or "thong tu so 01 2019" in haystack
            or "thong tu so 08 2023" in haystack
        )
    ):
        return _DOC_APPLICATION

    if (
        "hoi dong giam dinh y khoa" in haystack
        or "ket luan giam dinh y khoa" in haystack
        or ("ket luan" in haystack and "kha nang tu phuc vu" in haystack)
        or ("ket luan" in haystack and "suy giam kha nang lao dong" in haystack)
        or ("ket luan" in haystack and "tinh trang benh" in haystack)
        or ("ket luan" in haystack and "muc do khuyet tat" in haystack)
    ):
        # Dòng kết luận GĐYK chỉ nhận kết luận trước 01/6/2012 — luật dự phòng không đọc được ngày nên xếp về dòng
        # giấy tờ liên quan (nhận mọi giấy tờ y tế); phân biệt theo ngày là việc của LLM.
        return _DOC_RELATED

    if any(
        marker in haystack
        for marker in (
            "benh an",
            "tom tat benh an",
            "giay ra vien",
            "phieu kham",
            "giay kham",
            "kham benh",
            "dieu tri",
            "phau thuat",
            "chan doan",
            "benh vien",
            "trung tam y te",
            "co so y te",
        )
    ):
        return _DOC_RELATED

    return ""


def _normalize_doc_type(value: str) -> str:
    raw = str(value or "").strip()
    if raw in _ALLOWED_DOC_TYPES:
        return raw
    text = fold(raw)
    if not text or text == "other":
        return _DOC_OTHER
    if "identity" in text or "can cuoc" in text:
        return _DOC_IDENTITY
    if "application" in text or "don de nghi" in text or "mau so 01" in text:
        return _DOC_APPLICATION
    if "medical" in text or "giam dinh" in text or "ket luan" in text:
        return _DOC_MEDICAL_CONCLUSION
    if "related" in text or "benh an" in text or "giay kham" in text:
        return _DOC_RELATED
    return _DOC_OTHER


async def _classify_with_llm(
    documents: list[dict[str, Any]], titles: dict[int, str] | None = None,
) -> dict[int, str]:
    """docType theo index; ``titles`` (nếu truyền) nhận tiêu đề LLM đọc trên giấy chưa rõ loại."""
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
        title = str(item.get("tenGiay") or item.get("title") or "").strip()
        if titles is not None and title:
            titles[idx] = title
    return out


def _build_item(file: dict, file_index: int, slot_key: str) -> dict:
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

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        text = str(by_name.get(file_name, {}).get("text") or "")
        llm_type = llm_types.get(idx, "")
        if idx in llm_types:
            # LLM-first: LLM đã trả loại cho tệp (kể cả other) thì không chạy luật dò chữ.
            doc_type = llm_type if llm_type in _SLOT_BY_KEY else ""
            identity = llm_type == _DOC_IDENTITY
        else:
            doc_type = _rule_doc_type(text)
            identity = not doc_type and _is_identity_text(text)

        if identity:
            # CCCD không có dòng riêng → đính dòng 1 "Bản sao các giấy tờ liên quan" (người dùng chốt 16/11/2026).
            item = _build_item(file, idx, _DOC_RELATED)
            item["documentName"] = "Căn cước công dân"
            item["detectedType"] = "cccd"
            items.append(item)
            classified.append({
                "fileName": file_name,
                "docType": "cccd",
                "source": "llm" if llm_type == _DOC_IDENTITY else "identity",
                "routedTo": _DOC_RELATED,
            })
            continue

        if not doc_type:
            item = _build_item(file, idx, _DOC_APPLICATION)
            item["documentName"] = _other_name(file_name, llm_titles.get(idx, ""))
            item["detectedType"] = _DOC_OTHER
            items.append(item)
            classified.append({
                "fileName": file_name,
                "docType": _DOC_OTHER,
                "source": "unknown",
                "routedTo": _DOC_APPLICATION,
            })
            extra_files.append(file_name)
            continue

        items.append(_build_item(file, idx, doc_type))
        classified.append({
            "fileName": file_name,
            "docType": doc_type,
            "source": "llm" if llm_type in _SLOT_BY_KEY else "rule",
            "slotIndex": _SLOT_BY_KEY[doc_type]["slotIndex"],
        })

    if extra_files:
        warnings.append(
            "Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính chung dòng "
            f"\"{_SLOT_BY_KEY[_DOC_APPLICATION]['slotName']}\": " + ", ".join(extra_files) + "."
        )
    _dedupe_names(items)
    return items, warnings, classified


async def plan(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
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
