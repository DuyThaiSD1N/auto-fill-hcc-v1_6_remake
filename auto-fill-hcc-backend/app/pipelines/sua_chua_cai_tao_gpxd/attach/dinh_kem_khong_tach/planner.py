"""Đính kèm "Thành phần hồ sơ" cho "Cấp GPXD sửa chữa, cải tạo" (cổng Bộ Xây dựng dvc.moc.gov.vn —
Angular mat-table, engine FE `attp-row`).

FE khớp dòng bằng componentName substring fold, tick + chọn loaiBan + set file. Phân loại **LLM-primary**;
rule keyword chỉ DỰ PHÒNG. CCCD/ủy quyền/chứng chỉ → other → đính chung dòng Đơn, mang tiêu đề LLM đọc trên giấy
+ cảnh báo.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import representative_excerpt
from . import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}


def _truncate(text: str, limit: int = 2500) -> str:
    """Loại giấy tờ nhận ra từ TRANG ĐẦU; cắt ngắn để hồ sơ nhiều trang không vượt context LLM."""
    # Đầu TỪNG trang + bỏ dòng OCR rác lặp lại (xem representative_excerpt).
    return representative_excerpt(text, limit)


_DON = "don_gpxd"
_GCN = "gcn_qsdd"
_BV_HIEN_TRANG = "ban_ve_hien_trang"
_BV_THIET_KE = "ban_ve_thiet_ke"
_ANH = "anh_hien_trang"
_OTHER = "other"

# componentName = ĐOẠN TEXT ĐẶC TRƯNG của dòng (FE khớp substring fold). loaiBan tất cả "Bản chính".
_ROWS: dict[str, dict[str, str]] = {
    _DON: {
        "componentName": "Đơn đề nghị cấp giấy phép xây dựng theo Mẫu số 01",
        "loaiBan": "Bản chính",
        "documentName": "Đơn đề nghị cấp giấy phép xây dựng",
    },
    _GCN: {
        "componentName": "giấy tờ hợp pháp về đất đai chứng minh sự phù hợp mục đích sử dụng đất",
        "loaiBan": "Bản chính",
        "documentName": "Giấy tờ hợp pháp về đất đai",
    },
    _BV_HIEN_TRANG: {
        "componentName": "Bản vẽ hiện trạng của các bộ phận công trình dự kiến sửa chữa",
        "loaiBan": "Bản chính",
        "documentName": "Bản vẽ hiện trạng bộ phận sửa chữa, cải tạo",
    },
    _BV_THIET_KE: {
        "componentName": "Bộ bản vẽ thiết kế xây dựng trong hồ sơ thiết kế xây dựng",
        "loaiBan": "Bản chính",
        "documentName": "Bộ bản vẽ thiết kế sửa chữa, cải tạo",
    },
    _ANH: {
        "componentName": "hiện trạng công trình và công trình lân cận trước khi sửa chữa",
        "loaiBan": "Bản chính",
        "documentName": "Ảnh chụp hiện trạng công trình và lân cận",
    },
}
_ALLOWED_DOC_TYPES = set(_ROWS) | {_OTHER}


# Tên giấy gửi lên cổng: ≤45 ký tự, không ngoặc / "/" / dấu chấm (cổng cắt tên dài, hiểu nhầm dấu chấm là đuôi tệp).
_TITLE_MAX = 45


def _clip_title(value: Any) -> str:
    text = " ".join(re.sub(r"[()\[\]{}.]", " ", str(value or "")).replace("/", "-").split()).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX]
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    """Tên giấy chưa xếp loại: tiêu đề LLM đọc trên giấy; không có thì tên tệp bỏ đuôi (đã làm sạch)."""
    title = re.sub(r"\.(pdf|jpe?g|png|heic|docx?)\s*$", "", str(title or ""), flags=re.IGNORECASE)
    return _clip_title(title) or _clip_title(PurePath(file_name).stem) or "Giấy tờ kèm theo"


def _dedupe_names(items: list[dict]) -> None:
    """Trùng tên trong cùng dòng → đánh số " 2", " 3" để cán bộ phân biệt từng tệp."""
    counts: dict[tuple, int] = {}
    for item in items:
        key = (item.get("target"), item.get("componentName"), item["documentName"])
        counts[key] = counts.get(key, 0) + 1
        if counts[key] > 1:
            item["documentName"] = f"{item['documentName'][:_TITLE_MAX - 3].strip()} {counts[key]}"


def _rule_doc_type(text: str) -> str:
    """Route TẤT ĐỊNH theo OCR (dự phòng cho LLM)."""
    h = _fold(text)
    if not h:
        return ""
    if "don de nghi cap giay phep xay dung" in h or ("don de nghi" in h and "giay phep xay dung" in h and "mau so 01" in h):
        return _DON
    if "giay chung nhan quyen su dung dat" in h or ("giay chung nhan" in h and "quyen su dung dat" in h):
        return _GCN
    if "ban ve hien trang" in h:
        return _BV_HIEN_TRANG
    if ("ban ve thiet ke" in h or "thiet ke ky thuat" in h or "thiet ke ban ve thi cong" in h) and "hien trang" not in h:
        return _BV_THIET_KE
    if ("anh chup" in h or "hinh anh" in h) and "hien trang" in h:
        return _ANH
    return ""


def _normalize_doc_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return _OTHER
    if text in _ALLOWED_DOC_TYPES:
        return text
    if "don" in text and "giay phep" in text:
        return _DON
    if "hien trang" in text and ("anh" in text or "hinh" in text):
        return _ANH
    if "ban ve" in text and "hien trang" in text:
        return _BV_HIEN_TRANG
    if "ban ve" in text or "thiet ke" in text:
        return _BV_THIET_KE
    if "dat" in text or "qsdd" in text or "chung nhan" in text or "so do" in text:
        return _GCN
    return _OTHER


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


def _build_row_item(file: dict, file_index: int, doc_type: str) -> dict:
    row = _ROWS[doc_type]
    file_name = str(file.get("name") or f"file-{file_index + 1}")
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": row["documentName"],
        "componentName": row["componentName"],
        "loaiBan": row["loaiBan"],
        "target": "attp-row",
        # Cổng tick sẵn mọi dòng (33 dòng, 5 khối) → dòng không đính bị bắt buộc khi chuyển bước; FE bỏ tick trước khi đính.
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
        rule_type = _rule_doc_type(text)
        # LLM-first: tệp LLM đã trả kết quả (kể cả other) giữ phán đoán của LLM; luật dò chữ chỉ dự phòng khi LLM
        # lỗi / không trả tệp đó.
        if idx in llm_types:
            doc_type, source = (llm_type if llm_type in _ROWS else _OTHER), "llm"
        elif rule_type:
            doc_type, source = rule_type, "rule"
        else:
            doc_type, source = _OTHER, "unknown"

        if doc_type in _ROWS:
            items.append(_build_row_item(file, idx, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source})
            continue
        # Không rõ loại → dòng Đơn, tên theo tiêu đề LLM đọc trên giấy (khác tên Đơn nên FE không coi là trùng).
        item = _build_row_item(file, idx, _DON)
        item["documentName"] = _other_name(file_name, llm_titles.get(idx))
        item["detectedType"] = _OTHER
        items.append(item)
        extra_files.append(file_name)
        classified.append({"fileName": file_name, "docType": _OTHER, "source": source, "routedTo": _DON})

    _dedupe_names(items)
    if extra_files:
        warnings.append(
            f"Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính chung dòng \"{_ROWS[_DON]['componentName']}\": "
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
    ocr_ms = int((time.monotonic() - t0) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    ocr_by_name = {item.get("name"): item for item in ocr_results}
    llm_docs: list[dict[str, Any]] = []
    for idx, file in enumerate(raw_files):
        text = str(ocr_by_name.get(file.get("name"), {}).get("text") or "")
        if text.strip():
            llm_docs.append({"index": idx, "text": _truncate(text)})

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
            "rows": [{"docType": k, **v} for k, v in _ROWS.items()],
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
