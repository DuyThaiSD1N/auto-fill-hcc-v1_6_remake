"""Đính kèm "Thành phần hồ sơ" cho "Cấp giấy phép chặt hạ, dịch chuyển cây xanh" (cổng DVC Bộ Xây dựng —
Angular Reactive Form, engine FE `attp-row`).

Bảng thành phần hồ sơ 2 dòng: (1) Đơn đề nghị (Mẫu 01) — loaiBan "Bản chính"; (2) Ảnh chụp hiện trạng cây
xanh — loaiBan "Scan tệp tin". FE khớp dòng bằng componentName (substring fold).

Phân loại **LLM-primary**: LLM đọc OCR quyết định loại; rule keyword + heuristic ảnh chỉ DỰ PHÒNG. CCCD và
GCN QSDĐ không có dòng riêng → đính CHUNG dòng "Đơn đề nghị"; giấy chưa rõ loại (không phải ảnh) cũng đính chung
dòng này, mang tiêu đề LLM đọc trên giấy + cảnh báo.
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

_DON = "don_de_nghi"
_ANH = "anh_hien_trang"
_CCCD = "cccd"
_GCN = "gcn_qsdd"
_OTHER = "other"

_ROWS: dict[str, dict[str, str]] = {
    _DON: {
        "componentName": "Đơn đề nghị cấp giấy phép chặt hạ, dịch chuyển cây xanh",
        "loaiBan": "Bản chính",
        "documentName": "Đơn đề nghị chặt hạ, dịch chuyển cây xanh",
    },
    _ANH: {
        "componentName": "Ảnh chụp hiện trạng cây xanh",
        "loaiBan": "Scan tệp tin",
        "documentName": "Ảnh chụp hiện trạng cây xanh",
    },
    # CCCD không có dòng riêng → đính CHUNG dòng "Đơn đề nghị" (cột 1) theo yêu cầu.
    _CCCD: {
        "componentName": "Đơn đề nghị cấp giấy phép chặt hạ, dịch chuyển cây xanh",
        "loaiBan": "Bản chính",
        "documentName": "Căn cước công dân",
    },
    # GCN QSDĐ (tài liệu liên quan nơi có cây) cũng không có dòng riêng → đính CHUNG dòng "Đơn đề nghị".
    _GCN: {
        "componentName": "Đơn đề nghị cấp giấy phép chặt hạ, dịch chuyển cây xanh",
        "loaiBan": "Bản chính",
        "documentName": "Giấy chứng nhận quyền sử dụng đất",
    },
}
_SKIP_DOCS: set[str] = set()
_ALLOWED_DOC_TYPES = set(_ROWS) | _SKIP_DOCS | {_OTHER}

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


def _numbered(name: str, number: int) -> str:
    """Thêm hậu tố số, cắt tên ở ranh giới chữ để cả tên vẫn ≤45 ký tự."""
    suffix = f" {number}"
    if len(name) + len(suffix) > _TITLE_MAX:
        name = name[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" ,;:-")
    return f"{name}{suffix}"


def _dedupe_names(items: list[dict]) -> None:
    """Engine attp-row đặt tên tệp tải lên theo documentName và chống trùng theo tên trong từng dòng → tên trùng
    trong cùng dòng đánh số " 2", " 3"."""
    seen: dict[tuple[str, str], int] = {}
    for item in items:
        key = (str(item.get("componentName")), item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = _numbered(item["documentName"], seen[key])


def _is_identity_text(text: str) -> bool:
    h = _fold(text)
    return any(m in h for m in ("can cuoc cong dan", "chung minh nhan dan", "the can cuoc", "ho chieu", "passport"))


# Dấu hiệu văn bản hành chính (quốc hiệu, tiêu ngữ, tiêu đề giấy tờ). Ảnh chụp cây ngoài phố hay dính chữ
# biển hiệu/bảng quảng cáo → OCR ra vài chữ rời rạc, không có dấu hiệu nào trong số này.
_ADMIN_MARKERS = (
    "cong hoa xa hoi", "doc lap", "tu do", "hanh phuc", "kinh gui", "don de nghi", "giay chung nhan",
    "can cuoc", "chung minh", "uy ban", "quyet dinh", "so do",
)


def _is_photo_like(text: str) -> bool:
    """File ẢNH hiện trạng: OCR rỗng/chỉ nhãn ảnh/rác (chữ cái < 20), HOẶC ít chữ (< 200 chữ cái) và không có
    dấu hiệu văn bản hành chính nào (ảnh dính chữ biển hiệu)."""
    h = _fold(text)
    letters = sum(1 for c in h if c.isalpha())
    if letters < 20:
        return True
    return letters < 200 and not any(m in h for m in _ADMIN_MARKERS)


def _rule_doc_type(text: str) -> str:
    h = _fold(text)
    if not h:
        return ""
    if "don de nghi" in h and ("chat ha" in h or "dich chuyen" in h) and "cay xanh" in h:
        return _DON
    # GCN QSDĐ ghi số CCCD của chủ đất → nhận GCN TRƯỚC identity.
    if "giay chung nhan" in h and "quyen su dung dat" in h:
        return _GCN
    if _is_identity_text(h):
        return _CCCD
    return ""


def _normalize_doc_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return _OTHER
    if text in _ALLOWED_DOC_TYPES:
        return text
    if "gcn" in text or "giay chung nhan" in text or "quyen su dung dat" in text or "qsdd" in text:
        return _GCN
    if "anh" in text or "hien trang" in text or "hinh anh" in text:
        return _ANH
    if "don" in text or "de nghi" in text or "01" in text:
        return _DON
    if "cccd" in text or "can cuoc" in text or "cmnd" in text or "ho chieu" in text:
        return _CCCD
    return _OTHER


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, str]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=400, enable_thinking=settings.agent_reasoning)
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
        # LLM-first: tệp LLM đã trả (kể cả other) giữ kết quả LLM; dò chữ chỉ dự phòng khi LLM không trả tệp đó.
        if idx in llm_types:
            doc_type, source = llm_types[idx], "llm"
        else:
            rule_type = _rule_doc_type(text)
            doc_type, source = (rule_type, "rule") if rule_type else (_OTHER, "unknown")

        if doc_type in _ROWS:
            items.append(_build_row_item(file, idx, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source})
            continue
        if doc_type in _SKIP_DOCS:
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "skipped": True})
            continue

        # DỰ PHÒNG: ảnh hiện trạng (OCR rỗng/rác) → dòng "Ảnh chụp hiện trạng cây xanh". CHỈ áp dụng cho
        # file ẢNH thật — KHÔNG cho docx (đơn Word luôn có chữ, không bao giờ là ảnh cây).
        if not _is_docx(file) and _is_photo_like(text):
            items.append(_build_row_item(file, idx, _ANH))
            classified.append({"fileName": file_name, "docType": _ANH, "source": "photo-fallback"})
            continue

        # Không rõ loại → dòng Đơn, mang tên giấy riêng để FE không coi là trùng tài liệu của dòng.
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
    # docx (đơn Word): trích text trực tiếp (không qua OCR ảnh) để phân loại đúng theo nội dung.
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
