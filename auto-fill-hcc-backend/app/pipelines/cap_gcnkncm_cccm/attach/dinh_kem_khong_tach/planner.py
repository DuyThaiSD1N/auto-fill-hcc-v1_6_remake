"""Lập kế hoạch đính kèm "Cấp, cấp lại, chuyển đổi GCNKNCM, CCCM" (cổng Bộ Xây dựng dvc.moc — attp-row).

Bảng 4 dòng (mat-checkbox + rdo_File Bản chính/Bản sao + input file) → engine FE `attp-row`. componentName =
đoạn text đặc trưng của dòng (FE khớp substring đã fold dấu).
⚠ Dòng GCNKNCM/CCCM có NHÃN dạng dấu chấm trong DOM (không có text đặc trưng) → componentName best-effort
+ componentIndex; CẦN VERIFY trên trang thật. CCCD và giấy chưa rõ loại không có dòng riêng → đính chung dòng
Đơn đề nghị: CCCD tên "Căn cước công dân", giấy chưa rõ loại mang tiêu đề LLM đọc trên giấy + cảnh báo.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines.cap_gcnkncm_cccm.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_DON = "don_de_nghi"
_GCNKNCM = "gcnkncm"
_SUC_KHOE = "giay_kham_suc_khoe"
_ANH = "anh_the"
_CCCD = "cccd"
_OTHER = "other"

# componentIndex 1-based theo thứ tự DOM THẬT (xác nhận trên trang live 2026-09-04):
# ① Sức khỏe · ② GCNKNCM (thuyền trưởng/máy trưởng/CCCM) · ③ Ảnh 2x3 · ④ Đơn đề nghị.
_ROWS: dict[str, dict[str, Any]] = {
    _SUC_KHOE: {
        "componentName": "Giấy chứng nhận sức khỏe do cơ sở y tế",
        "componentIndex": 1,
        "loaiBan": "Bản chính",
        "documentName": "Giấy chứng nhận sức khỏe",
    },
    _GCNKNCM: {
        # Dòng dài "Xuất trình… giấy tờ chứng nhận về thuyền trưởng hoặc máy trưởng hoặc chứng chỉ chuyên môn…"
        "componentName": "thuyền trưởng hoặc máy trưởng",
        "componentIndex": 2,
        "loaiBan": "Bản chính",
        "documentName": "Giấy chứng nhận, chứng chỉ chuyên môn",
    },
    _ANH: {
        "componentName": "02 (hai) ảnh màu",
        "componentIndex": 3,
        "loaiBan": "Bản chính",
        "documentName": "02 ảnh màu 2x3",
    },
    _DON: {
        "componentName": "Đơn đề nghị theo quy định",
        "componentIndex": 4,
        "loaiBan": "Bản chính",
        "documentName": "Đơn đề nghị cấp, cấp lại, chuyển đổi",
    },
}
_SKIP_DOCS = {_CCCD}
_ALLOWED = set(_ROWS) | _SKIP_DOCS | {_OTHER}

# Tên tệp đính ≤45 ký tự, không ngoặc / "/" / dấu chấm (cổng cắt tên dài, hiểu nhầm dấu chấm là đuôi tệp).
_TITLE_MAX = 45


def _clip_title(value: Any) -> str:
    text = " ".join(re.sub(r"[()\[\]{}.]", " ", str(value or "")).replace("/", "-").split()).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX]
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    """Tên giấy chưa rõ loại: tiêu đề LLM đọc trên giấy; không có thì tên tệp bỏ đuôi (đã làm sạch)."""
    title = re.sub(r"\.(pdf|jpe?g|png|heic|docx?)\s*$", "", str(title or ""), flags=re.IGNORECASE)
    return _clip_title(title) or _clip_title(PurePath(file_name).stem) or "Giấy tờ kèm theo"


def _normalize(value: str) -> str:
    f = _fold(value)
    if "suc khoe" in f:
        return _SUC_KHOE
    if "don" in f and "de nghi" in f:
        return _DON
    if "kha nang chuyen mon" in f or "gcnkncm" in f or "chung chi chuyen mon" in f:
        return _GCNKNCM
    if any(m in f for m in ("cccd", "can cuoc", "cmnd", "ho chieu")):
        return _CCCD
    if "anh" in f and ("the" in f or "2x3" in f or "3x4" in f):
        return _ANH
    return value if value in _ALLOWED else _OTHER


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, str]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=800, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    out: dict[int, str] = {}
    for item in parsed.get("documents", []) or []:
        try:
            idx = int(item.get("index"))
        except Exception:  # noqa: BLE001
            continue
        out[idx] = _normalize(str(item.get("docType") or item.get("type") or ""))
        if titles is not None and str(item.get("tenGiay") or "").strip():
            titles[idx] = str(item["tenGiay"]).strip()
    return out


def _build_row_item(file: dict, file_index: int, doc_type: str) -> dict:
    row = _ROWS[doc_type]
    return {
        "fileIndex": file_index,
        "fileName": str(file.get("name") or f"file-{file_index + 1}"),
        "documentName": row["documentName"],
        "componentName": row["componentName"],
        "componentIndex": row["componentIndex"],
        "loaiBan": row["loaiBan"],
        "target": "attp-row",
        # Cổng tick sẵn mọi dòng → dòng không đính bị bắt buộc khi chuyển bước; FE bỏ tick trước khi đính.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict],
    llm_types: dict[int, str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    _ = ocr_results
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    extra_files: list[str] = []

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        # LLM-PRIMARY: hoàn toàn tin LLM phân loại (KHÔNG dùng rule keyword). Thiếu → other.
        llm_type = llm_types.get(index, "")
        doc_type = llm_type if llm_type in _ALLOWED else _OTHER
        source = "llm" if doc_type != _OTHER else "unknown"

        if doc_type in _ROWS:
            attachments.append(_build_row_item(file, index, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source})
        else:
            # Không có dòng riêng/không rõ loại → dòng Đơn, tên riêng (không trùng tên Đơn) để FE không coi là trùng
            # tài liệu của dòng.
            item = _build_row_item(file, index, _DON)
            item["documentName"] = (
                "Căn cước công dân" if doc_type == _CCCD else _other_name(file_name, llm_titles.get(index))
            )
            item["detectedType"] = doc_type
            attachments.append(item)
            extra_files.append(file_name)
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "routedTo": _DON})

    # Cùng một dòng → trùng tên thì đánh số để cán bộ phân biệt từng tệp.
    seen: dict[tuple[str, str], int] = {}
    for item in attachments:
        key = (item["componentName"], item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = f"{item['documentName'][:_TITLE_MAX - 3].strip()} {seen[key]}"
    if extra_files:
        warnings.append(
            f"Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính chung dòng \"{_ROWS[_DON]['componentName']}\": "
            + ", ".join(extra_files)
        )
    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_files = [f for f in raw_files if f.get("type") in _OCR_TYPES]
    errors: list[str] = []

    from app.services import ocr

    started = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    by_name = {item.get("name"): item for item in ocr_results}
    llm_docs = [
        {"index": index, "text": str(by_name.get(f.get("name"), {}).get("text") or "")}
        for index, f in enumerate(raw_files)
        if str(by_name.get(f.get("name"), {}).get("text") or "").strip()
    ]
    started = time.monotonic()
    llm_types: dict[int, str] = {}
    llm_titles: dict[int, str] = {}
    if llm_docs:
        try:
            llm_types = await _classify_with_llm(llm_docs, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, llm_titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [item.get("name") for item in ocr_results if item.get("text")],
            "llmDocuments": [raw_files[d["index"]]["name"] for d in llm_docs],
            "classified": classified,
            "rows": [{"docType": dt, **row} for dt, row in _ROWS.items()],
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
