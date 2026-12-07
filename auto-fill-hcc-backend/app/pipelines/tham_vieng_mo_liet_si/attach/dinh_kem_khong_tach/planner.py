"""Đính kèm cho thủ tục Thăm viếng mộ liệt sĩ.

Bước "Thành phần hồ sơ" có 3 ô cố định; thứ tự dòng khác nhau giữa các lần cổng cấu hình nên extension khớp dòng
theo chữ (slotKeywords, đã fold dấu), slotIndex (theo thứ tự cổng hiện tại) chỉ là dự phòng cho bản extension chưa
đọc slotKeywords:
- STT1: Hồ sơ/trích lục liệt sĩ, giấy báo tin mộ, giấy xác nhận nơi hy sinh (Mẫu 44).
- STT2: Đơn đề nghị/Giấy giới thiệu thăm viếng (Mẫu 31/42).
- STT3: Giấy chứng nhận gia đình/thân nhân liệt sĩ, quyết định trợ cấp thờ cúng.
- CCCD, Bằng TQGC, giấy chưa rõ loại → cùng ô Đơn (cổng không phải lúc nào cũng có nút "Thêm giấy tờ"); giấy chưa rõ
  loại mang tiêu đề LLM đọc trên giấy (không có thì tên tệp bỏ đuôi).
LLM phân loại mọi tệp có chữ; luật dò chữ chỉ dự phòng cho tệp LLM không trả kết quả.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines.tham_vieng_mo_liet_si.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_HO_SO_LS = "ho_so_liet_si"
_CHUNG_NHAN_TN = "giay_chung_nhan_than_nhan"
_DON = "don_gioi_thieu"
_CCCD = "cccd"
_BANG = "bang_tqgc"
_OTHER = "other"

SLOTS: list[dict[str, Any]] = [
    {
        "slotKey": _HO_SO_LS,
        "slotIndex": 0,
        "slotName": "Giấy báo tin mộ liệt sĩ hoặc giấy xác nhận nơi liệt sĩ hy sinh hoặc trích lục hồ sơ liệt sĩ",
        "slotKeywords": ["giay bao tin mo liet si", "trich luc ho so liet si"],
        "detectedType": "Hồ sơ/trích lục liệt sĩ",
        "documentName": "Hồ sơ, trích lục liệt sĩ",
    },
    {
        "slotKey": _CHUNG_NHAN_TN,
        "slotIndex": 2,
        "slotName": "Giấy chứng nhận gia đình hoặc thân nhân liệt sĩ; quyết định trợ cấp thờ cúng liệt sĩ",
        "slotKeywords": ["giay chung nhan gia dinh hoac than nhan liet si", "tro cap tho cung liet si"],
        "detectedType": "Giấy chứng nhận thân nhân liệt sĩ",
        "documentName": "Giấy chứng nhận thân nhân liệt sĩ",
    },
    {
        "slotKey": _DON,
        "slotIndex": 1,
        "slotName": "Đơn đề nghị theo Mẫu số 31 Phụ lục I Nghị định số 131/2021/NĐ-CP",
        "slotKeywords": ["don de nghi theo mau so 31", "mau so 31 phu luc i"],
        "detectedType": "Đơn đề nghị/Giấy giới thiệu thăm viếng mộ liệt sĩ",
        "documentName": "Đơn, giấy giới thiệu thăm viếng mộ liệt sĩ",
    },
]
_SLOT_BY_KEY = {s["slotKey"]: s for s in SLOTS}

_NEW_DOCS: dict[str, dict[str, str]] = {
    _CCCD: {"documentName": "Căn cước công dân", "detectedType": "Căn cước công dân"},
    _BANG: {"documentName": "Bằng Tổ quốc ghi công", "detectedType": 'Bằng "Tổ quốc ghi công"'},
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
            "ho chieu",
            "passport",
        )
    )


def _rule_doc_type(text: str) -> str:
    """Phân loại nhanh bằng rule. Nhận diện Giấy giới thiệu TRƯỚC."""
    haystack = _fold(text)
    if not haystack:
        return ""

    # 1. Giấy giới thiệu / Đơn đề nghị thăm viếng.
    if "gioi thieu tham vieng mo liet si" in haystack or "tran trong gioi thieu" in haystack or (
        "tham vieng" in haystack and "mo liet si" in haystack and ("gioi thieu" in haystack or "de nghi" in haystack)
    ):
        return _DON

    # 2. Giấy chứng nhận thân nhân / QĐ thờ cúng.
    if ("chung nhan" in haystack and "than nhan liet si" in haystack) or "gia dinh liet si" in haystack or (
        "tro cap tho cung" in haystack
    ):
        return _CHUNG_NHAN_TN

    # 3. Hồ sơ/trích lục liệt sĩ / báo tin mộ / xác nhận nơi hy sinh (Mẫu 44).
    if (
        "bao tin mo liet si" in haystack
        or "trich luc ho so liet si" in haystack
        or ("xac nhan" in haystack and "noi" in haystack and "hy sinh" in haystack)
        or "mau so 44" in haystack
    ):
        return _HO_SO_LS

    # 4. Bằng Tổ quốc ghi công.
    if "to quoc ghi cong" in haystack and "bang so" in haystack:
        return _BANG

    # 5. CCCD/giấy tùy thân.
    if _is_identity_text(haystack):
        return _CCCD

    return ""


def _normalize_doc_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return _OTHER
    if "gioi thieu" in text or ("don" in text and "tham vieng" in text):
        return _DON
    if "than nhan" in text or "gia dinh liet si" in text or "tho cung" in text:
        return _CHUNG_NHAN_TN
    if "trich luc" in text or "ho so liet si" in text or "bao tin mo" in text or "noi hy sinh" in text:
        return _HO_SO_LS
    if "bang" in text and ("to quoc" in text or "ghi cong" in text):
        return _BANG
    if any(k in text for k in ("can cuoc", "cccd", "cmnd", "ho chieu", "identity")):
        return _CCCD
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
        "slotKeywords": slot["slotKeywords"],
    }


def _build_extra_item(file: dict, file_index: int, doc_type: str, title: Any = "") -> dict:
    """Giấy kèm thêm (CCCD, Bằng TQGC, chưa rõ loại) đính chung ô Đơn."""
    item = _build_fixed_item(file, file_index, _DON)
    cfg = _NEW_DOCS.get(doc_type) or {"documentName": _other_name(item["fileName"], title),
                                      "detectedType": "Giấy tờ kèm theo"}
    item["documentName"] = cfg["documentName"]
    item["detectedType"] = cfg["detectedType"]
    return item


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

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        text = str(by_name.get(file_name, {}).get("text") or "")
        # LLM-first: tệp LLM đã trả kết quả (kể cả other) giữ nguyên; luật dò chữ chỉ dự phòng khi LLM im lặng.
        rule_type = "" if idx in llm_types else _rule_doc_type(text)
        llm_type = llm_types.get(idx, "")
        doc_type = rule_type or (llm_type if llm_type in _ALLOWED_DOC_TYPES else _OTHER)

        if doc_type in _SLOT_BY_KEY:
            items.append(_build_fixed_item(file, idx, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "source": "rule" if rule_type else "llm"})
            continue
        items.append(_build_extra_item(file, idx, doc_type, llm_titles.get(idx)))
        if doc_type in _NEW_DOCS:
            classified.append({"fileName": file_name, "docType": doc_type, "source": "rule" if rule_type else "llm"})
            continue

        warnings.append(f"Chưa xác định được loại giấy tờ của file '{file_name}' — đã đính vào dòng Đơn, cán bộ kiểm lại.")
        classified.append({"fileName": file_name, "docType": _OTHER, "source": "unknown"})

    _dedupe_names(items)
    return items, warnings, classified


async def plan(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    """Entry point đính kèm cho tham-vieng-mo-liet-si."""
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
