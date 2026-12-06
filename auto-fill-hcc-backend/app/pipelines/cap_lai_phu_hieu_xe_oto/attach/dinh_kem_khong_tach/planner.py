"""Đính kèm "Thành phần hồ sơ" cho "Cấp, cấp lại Phù hiệu cho xe ô tô … kinh doanh vận tải" (cổng DVC Bộ Xây
dựng — Angular Reactive Form, engine FE `attp-row`).

Bảng 2 dòng:
  (1) Chứng nhận đăng ký xe ô tô … (kèm hợp đồng thuê / hợp đồng dịch vụ giữa thành viên và HTX nếu xe không
      thuộc sở hữu đơn vị KDVT) ← "1 Bản sao" — Chứng nhận đăng ký + hợp đồng (thường gộp 1 file).
  (2) Giấy đề nghị cấp (cấp lại) phù hiệu theo mẫu ← "1 Bản chính".
GPKDVT / GCN đăng ký doanh nghiệp / CCCD không có dòng ở bước 2 → đính chung dòng (2) Giấy đề nghị mang tên chuẩn
của loại giấy; giấy chưa rõ loại mang tiêu đề LLM đọc trên giấy + cảnh báo (GPKDVT còn có ô riêng trong tờ khai).
Phân loại **LLM-first**: tệp LLM đã trả (kể cả other) giữ kết quả LLM; rule keyword chỉ DỰ PHÒNG khi LLM không trả
tệp đó.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.compact_agent.runner import _extract_docx_text, _is_docx
from . import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_DE_NGHI = "de_nghi"
_XE = "ho_so_xe"
_GPKD = "giay_phep_kdvt"
_DKDN = "dang_ky_doanh_nghiep"
_CCCD = "cccd"
_OTHER = "other"

# componentName = đoạn text ĐẶC TRƯNG của dòng (FE khớp substring đã fold dấu vào tên dòng).
_ROWS: dict[str, dict[str, str]] = {
    _XE: {
        "componentName": "Chứng nhận đăng ký xe ô tô",
        "loaiBan": "Bản sao",
        "documentName": "Chứng nhận đăng ký xe ô tô và hợp đồng thuê",
    },
    _DE_NGHI: {
        "componentName": "Giấy đề nghị cấp (cấp lại) phù hiệu",
        "loaiBan": "Bản chính",
        "documentName": "Giấy đề nghị cấp, cấp lại phù hiệu",
    },
}
_ROW_OF: dict[str, str] = {_XE: _XE, _DE_NGHI: _DE_NGHI}
# Không có dòng riêng ở bước 2 → đính chung dòng Giấy đề nghị; giá trị = ghi chú thêm cho cán bộ (nếu có).
_SKIP_DOCS: dict[str, str] = {
    _CCCD: "",
    _GPKD: "là Giấy phép kinh doanh vận tải — đã đính chung dòng 'Giấy đề nghị'; tờ khai còn ô 'Đính kèm GPKDVT' "
           "nếu cần đính thêm ở đó.",
    _DKDN: "",
}
_ALLOWED_DOC_TYPES = set(_ROW_OF) | set(_SKIP_DOCS) | {_OTHER}

# Tên tệp đính ≤45 ký tự, không ngoặc / "/" / dấu chấm (cổng cắt tên dài, hiểu nhầm dấu chấm là đuôi tệp).
_TITLE_MAX = 45
# Giấy không có dòng riêng nhưng biết loại → tên chuẩn; đăng ký DN/HTX/hộ KD ưu tiên tiêu đề LLM đọc trên giấy.
_SKIP_NAMES: dict[str, str] = {
    _CCCD: "Căn cước công dân",
    _GPKD: "Giấy phép kinh doanh vận tải",
    _DKDN: "Giấy chứng nhận đăng ký doanh nghiệp",
}


def _clip_title(value: Any) -> str:
    text = " ".join(re.sub(r"[()\[\]{}.]", " ", str(value or "")).replace("/", "-").split()).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX]
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    """Tên giấy chưa rõ loại: tiêu đề LLM đọc trên giấy; không có thì tên tệp bỏ đuôi (đã làm sạch)."""
    title = re.sub(r"\.(pdf|jpe?g|png|heic|docx?)\s*$", "", str(title or ""), flags=re.IGNORECASE)
    return _clip_title(title) or _clip_title(PurePath(file_name).stem) or "Giấy tờ kèm theo"


def _is_identity_text(text: str) -> bool:
    h = _fold(text)
    return any(m in h for m in ("can cuoc cong dan", "chung minh nhan dan", "the can cuoc", "ho chieu", "passport"))


def _rule_doc_type(text: str) -> str:
    """Route TẤT ĐỊNH theo OCR (dự phòng cho LLM)."""
    h = _fold(text)
    if not h:
        return ""
    if "phu hieu" in h and ("giay de nghi cap" in h or "so luong phu hieu nop lai" in h):
        return _DE_NGHI
    if (
        "chung nhan dang ky xe" in h
        or "car registration" in h
        or "hop dong dich vu giua xa vien" in h
        or "hop dong thue" in h
        or "hop dong hop tac kinh doanh" in h
        or ("so khung" in h and ("so may" in h or "so dong co" in h))
    ):
        return _XE
    if "giay phep kinh doanh van tai" in h:
        return _GPKD
    if "chung nhan dang ky doanh nghiep" in h or "chung nhan dang ky hop tac xa" in h or (
        "chung nhan dang ky ho kinh doanh" in h
    ):
        return _DKDN
    if _is_identity_text(h):
        return _CCCD
    return ""


def _normalize_doc_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return _OTHER
    if text in _ALLOWED_DOC_TYPES:
        return text
    if "giay phep" in text or "gpkd" in text:
        return _GPKD
    if "doanh nghiep" in text or "hop tac xa" in text:
        return _DKDN
    if "de nghi" in text:
        return _DE_NGHI
    if any(k in text for k in ("ho so xe", "ho_so_xe", "hop dong", "dang ky xe")):
        return _XE
    if any(k in text for k in ("cccd", "can cuoc", "cmnd", "ho chieu")):
        return _CCCD
    return _OTHER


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
        out[idx] = _normalize_doc_type(str(item.get("docType") or item.get("type") or ""))
        if titles is not None and str(item.get("tenGiay") or "").strip():
            titles[idx] = str(item["tenGiay"]).strip()
    return out


def _build_row_item(file: dict, file_index: int, row_id: str, doc_type: str) -> dict:
    row = _ROWS[row_id]
    file_name = str(file.get("name") or f"file-{file_index + 1}")
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": row["documentName"],
        "componentName": row["componentName"],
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
    llm_titles = llm_titles or {}
    by_name = {item.get("name"): item for item in ocr_results}
    items: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    extra_items: list[dict] = []
    extra_files: list[str] = []

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        text = str(by_name.get(file_name, {}).get("text") or "")
        # LLM-first: tệp LLM đã trả (kể cả other) giữ kết quả LLM; rule chỉ dự phòng khi LLM không trả tệp đó.
        rule_type = "" if idx in llm_types else _rule_doc_type(text)
        if idx in llm_types:
            doc_type, source = llm_types[idx], "llm"
        elif rule_type:
            doc_type, source = rule_type, "rule"
        else:
            doc_type, source = _OTHER, "unknown"

        if doc_type in _SKIP_DOCS or doc_type == _OTHER:
            # Không có dòng riêng hoặc chưa rõ loại → dòng Giấy đề nghị (dòng Đơn), tên riêng (không trùng tên Giấy
            # đề nghị) để FE không coi là trùng tài liệu của dòng.
            item = _build_row_item(file, idx, _DE_NGHI, doc_type)
            if doc_type in (_CCCD, _GPKD):
                item["documentName"] = _SKIP_NAMES[doc_type]
            elif doc_type == _DKDN:
                item["documentName"] = _clip_title(llm_titles.get(idx)) or _SKIP_NAMES[_DKDN]
            else:
                item["documentName"] = _other_name(file_name, llm_titles.get(idx))
            extra_items.append(item)
            extra_files.append(file_name)
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "routedTo": _DE_NGHI})
            if _SKIP_DOCS.get(doc_type):
                warnings.append(f"'{file_name}' {_SKIP_DOCS[doc_type]}")
            continue

        if doc_type in _ROW_OF:
            row_id = _ROW_OF[doc_type]
            items.append(_build_row_item(file, idx, row_id, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "rowId": row_id, "source": source})
            continue

    if (items or extra_items) and not any(it["componentName"] == _ROWS[_XE]["componentName"] for it in items):
        warnings.append("Chưa có Chứng nhận đăng ký xe ô tô (thành phần bắt buộc).")
    if (items or extra_items) and not any(it["componentName"] == _ROWS[_DE_NGHI]["componentName"] for it in items):
        warnings.append("Chưa có Giấy đề nghị cấp (cấp lại) phù hiệu (thành phần bắt buộc).")
    # Thêm SAU kiểm tra thiếu thành phần: giấy đính chung dòng (2) không thay được Giấy đề nghị.
    items.extend(extra_items)
    # Cùng một dòng → trùng tên thì đánh số để cán bộ phân biệt từng tệp.
    seen: dict[tuple[str, str], int] = {}
    for item in items:
        key = (item["componentName"], item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = f"{item['documentName'][:_TITLE_MAX - 3].strip()} {seen[key]}"
    if extra_files:
        warnings.append(
            f"Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính chung dòng \"{_ROWS[_DE_NGHI]['componentName']}\": "
            + ", ".join(extra_files)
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
    ocr_results.extend(_extract_docx_text(f) for f in raw_files if _is_docx(f))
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
    skipped_ocr = [f["name"] for f in raw_files if f.get("type") not in _OCR_TYPES and not _is_docx(f)]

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
