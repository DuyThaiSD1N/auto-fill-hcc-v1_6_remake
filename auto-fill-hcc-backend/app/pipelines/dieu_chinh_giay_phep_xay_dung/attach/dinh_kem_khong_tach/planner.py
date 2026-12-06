"""Đính kèm "Thành phần hồ sơ" cho "Cấp điều chỉnh giấy phép xây dựng" (cổng Bộ Xây dựng dvc.moc.gov.vn —
Angular mat-table, engine FE `attp-row`, CÙNG cổng #114 tham_dinh_bcnckt).

Bảng có 5 dòng thành phần hồ sơ; FE khớp dòng bằng componentName substring fold, tick + chọn loaiBan +
set file. Phân loại **LLM-primary**; rule keyword chỉ DỰ PHÒNG. CCCD/ủy quyền → other → đính chung dòng Đơn, mang
tiêu đề LLM đọc trên giấy + cảnh báo.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import representative_excerpt, split_ocr_pages
from . import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}


def _truncate(text: str, limit: int = 2500) -> str:
    """Loại giấy tờ nhận ra từ TRANG ĐẦU (tiêu đề); cắt ngắn để 3 file 9–11 trang không vượt context LLM."""
    # Đầu TỪNG trang + bỏ dòng OCR rác lặp lại (xem representative_excerpt).
    return representative_excerpt(text, limit)

_GPXD = "gpxd_da_cap"
_HSTK = "hstk_dieu_chinh"
_THAM_DINH = "bao_cao_tham_dinh"
_DAT_DAI = "giay_to_dat_dai"
_DON = "don_dieu_chinh"
_OTHER = "other"

# componentName = ĐOẠN TEXT ĐẶC TRƯNG của dòng (FE khớp substring fold). loaiBan tất cả "Bản chính".
_ROWS: dict[str, dict[str, str]] = {
    _GPXD: {
        "componentName": "Giấy phép xây dựng kèm theo hồ sơ bản vẽ đã được cấp",
        "loaiBan": "Bản chính",
        "documentName": "Giấy phép xây dựng đã cấp kèm bản vẽ",
    },
    _HSTK: {
        "componentName": "Bộ bản vẽ thiết kế xây dựng điều chỉnh",
        "loaiBan": "Bản chính",
        "documentName": "Bộ bản vẽ thiết kế xây dựng điều chỉnh",
    },
    _THAM_DINH: {
        "componentName": "Báo cáo kết quả thẩm định và văn bản phê duyệt thiết kế xây dựng điều chỉnh",
        "loaiBan": "Bản chính",
        "documentName": "Thẩm định, phê duyệt thiết kế điều chỉnh",
    },
    _DAT_DAI: {
        "componentName": "Giấy tờ hợp pháp về đất đai",
        "loaiBan": "Bản chính",
        "documentName": "Giấy tờ hợp pháp về đất đai",
    },
    _DON: {
        "componentName": "Đơn đề nghị điều chỉnh, gia hạn, cấp lại giấy phép xây dựng",
        "loaiBan": "Bản chính",
        "documentName": "Đơn đề nghị điều chỉnh giấy phép xây dựng",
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
    """Route TẤT ĐỊNH theo OCR (dự phòng cho LLM). Dấu hiệu đặc trưng trước, GCN/GPXD sau."""
    h = _fold(text)
    if not h:
        return ""
    if "don de nghi" in h and ("dieu chinh" in h or "gia han" in h or "cap lai" in h) and "giay phep xay dung" in h:
        return _DON
    if "giay phep moi truong" not in h and "giay phep xay dung" in h and ("cap cho" in h or "so" in h) \
            and "don de nghi" not in h:
        return _GPXD
    if ("ban ve" in h or "thiet ke" in h) and "dieu chinh" in h:
        return _HSTK
    if "ket qua tham dinh" in h and ("phe duyet" in h or "thiet ke" in h):
        return _THAM_DINH
    if "giay chung nhan quyen su dung dat" in h or ("giay chung nhan" in h and "quyen su dung dat" in h):
        return _DAT_DAI
    return ""


def _normalize_doc_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return _OTHER
    if text in _ALLOWED_DOC_TYPES:
        return text
    if "don" in text and ("dieu chinh" in text or "gia han" in text or "cap lai" in text):
        return _DON
    if "tham dinh" in text or "phe duyet" in text:
        return _THAM_DINH
    if "thiet ke" in text or ("ban ve" in text and "dieu chinh" in text):
        return _HSTK
    if "dat dai" in text or "qsdd" in text or "chung nhan" in text or "so do" in text:
        return _DAT_DAI
    if "gpxd" in text or "giay phep xay dung" in text:
        return _GPXD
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
        # Cổng tick sẵn mọi dòng → dòng không đính bị bắt buộc khi chuyển bước; FE bỏ tick trước khi đính.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


# Đầu trang (vùng tiêu đề) — đủ để thấy "GIẤY PHÉP XÂY DỰNG Số: 12/GPXD" / "GIẤY CHỨNG NHẬN QUYỀN SỬ
# DỤNG ĐẤT" mà không vớ phải các cụm này khi chúng chỉ được NHẮC TỚI trong thân đơn.
_PAGE_HEAD_CHARS = 300
_GPXD_TITLE_RE = re.compile(r"giay phep xay dung\s*so\s*:?\s*\d|/\s*gpxd")
# Dòng bắt buộc của thủ tục: thiếu là hồ sơ thiếu thật, phải báo cán bộ/công dân.
_REQUIRED_ROWS = (_DON, _GPXD, _HSTK)


def _page_doc_type(page: str) -> str:
    """Loại giấy tờ của MỘT trang theo tiêu đề đầu trang — để nhận giấy tờ nằm GỘP trong tệp khác."""
    head = _fold(page)[:_PAGE_HEAD_CHARS]
    if "don de nghi" in head:
        return _DON
    if _GPXD_TITLE_RE.search(head):
        return _GPXD
    if "giay chung nhan quyen su dung dat" in head:
        return _DAT_DAI
    if "ket qua tham dinh" in head:
        return _THAM_DINH
    return ""


def _is_approved_drawing_set(text: str) -> bool:
    """Bộ bản vẽ ĐÃ ĐƯỢC CẤP PHÉP (bản cũ): tờ nào cũng mang dấu/khung "Giấy phép xây dựng" của cơ
    quan cấp phép và không nhắc "điều chỉnh". Bản vẽ điều chỉnh chưa được duyệt nên gần như không
    có dấu này (hồ sơ thật: bản cũ 39 lần trên 13 trang, bản điều chỉnh 1 lần)."""
    folded = _fold(text)
    stamps = folded.count("giay phep xay dung")
    pages = max(1, len(split_ocr_pages(text)))
    return "dieu chinh" not in folded and stamps >= max(3, pages // 3)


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
    texts: dict[int, str] = {}
    covered: set[str] = set()
    extra_files: list[str] = []

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        text = str(by_name.get(file_name, {}).get("text") or "")
        texts[idx] = text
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
        # Bản vẽ cũ / điều chỉnh do prompt phân biệt (dấu cấp phép). Đếm dấu trên toàn tệp chỉ dự phòng khi LLM
        # không trả tệp này: bộ mang dấu cấp phép trên từng tờ là bản ĐÃ ĐƯỢC CẤP → dòng GPXD đã cấp.
        if source == "rule" and doc_type == _HSTK and _is_approved_drawing_set(text):
            doc_type, source = _GPXD, f"{source}+approved_drawings"

        if doc_type in _ROWS:
            items.append(_build_row_item(file, idx, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source})
            covered.add(doc_type)
            continue
        # Không rõ loại → dòng Đơn, tên theo tiêu đề LLM đọc trên giấy (khác tên Đơn nên FE không coi là trùng tài
        # liệu của dòng). KHÔNG tính vào `covered`: trang Đơn gộp trong tệp khác vẫn phải được nhận ở vòng dưới.
        item = _build_row_item(file, idx, _DON)
        item["documentName"] = _other_name(file_name, llm_titles.get(idx))
        item["detectedType"] = _OTHER
        items.append(item)
        extra_files.append(file_name)
        classified.append({"fileName": file_name, "docType": _OTHER, "source": source, "routedTo": _DON})

    # Tệp GỘP (vd đơn + GPXD đã cấp + sổ đỏ trong một bản scan): dòng nào chưa có tệp riêng mà
    # có trang mang đúng tiêu đề của dòng đó → đính CÙNG tệp vào dòng đó (engine attp-row nhận
    # một tệp ở nhiều dòng). Dòng đã có tệp riêng thì thôi, không đính trùng.
    for idx, file in enumerate(files):
        # LLM đã đọc tệp và trả other → giữ other, không để tiêu đề trang dò chữ xếp lại tệp vào dòng khác.
        if llm_types.get(idx) == _OTHER:
            continue
        page_types = {_page_doc_type(page) for page in split_ocr_pages(texts.get(idx, ""))}
        for doc_type in [t for t in _ROWS if t in page_types and t not in covered]:
            items.append(_build_row_item(file, idx, doc_type))
            covered.add(doc_type)
            file_name = str(file.get("name") or f"file-{idx + 1}")
            classified.append({"fileName": file_name, "docType": doc_type, "source": "bundled_page"})

    _dedupe_names(items)
    for doc_type in _REQUIRED_ROWS:
        if doc_type not in covered:
            warnings.append(
                f"Chưa có tệp nào cho dòng '{_ROWS[doc_type]['componentName']}' — nếu giấy tờ này nằm "
                "trong tệp khác mà hệ thống chưa nhận ra thì cán bộ đính thêm thủ công."
            )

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
