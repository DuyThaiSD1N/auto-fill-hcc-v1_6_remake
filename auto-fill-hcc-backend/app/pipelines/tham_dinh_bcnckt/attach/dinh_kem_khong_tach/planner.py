"""Đính kèm bước "Thành phần hồ sơ" cho "Thẩm định BCNCKT đầu tư xây dựng" (cổng DVC Bộ Xây dựng
dvc.moc.gov.vn — Angular mat-table, engine FE `attp-row`, CÙNG cổng #113/#76/#91).

Bảng theo NĐ 217/2026 có 15 dòng, PHẦN LỚN "(nếu có)"/điều kiện (đường sắt, tổng mức đầu tư, vi phạm, sửa chữa,
điều chỉnh, BIM). Chỉ classify vào 7 dòng CÓ THẬT phổ biến; QĐ ĐTM và danh sách nhà thầu không còn dòng riêng →
đính chung dòng Tờ trình kèm tên giấy; các dòng còn lại → other → đính chung dòng Tờ trình, mang tiêu đề LLM đọc
trên giấy + cảnh báo. FE khớp dòng bằng componentName substring fold (không dùng componentIndex vì thứ tự DOM ≠ thứ tự hiển
thị); componentName chọn đoạn có mặt ở cả tên dòng cũ lẫn tên dòng theo NĐ 217/2026.

Phân loại **LLM-primary**: LLM đọc OCR quyết định; rule keyword chỉ DỰ PHÒNG.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from . import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_TO_TRINH = "to_trinh"
_MOI_TRUONG = "moi_truong"
_CHU_TRUONG = "chu_truong"
_DAU_NOI = "dau_noi"
_NHA_THAU = "nha_thau"
_QUY_HOACH = "quy_hoach"
_KHAO_SAT = "khao_sat"
_BAO_CAO_NCKT = "bao_cao_nckt"
_GP_DAU_TU = "gp_dau_tu"
_OTHER = "other"

# componentName = ĐOẠN TEXT ĐẶC TRƯNG của dòng (FE khớp substring fold). loaiBan theo cột "Loại bản".
_ROWS: dict[str, dict[str, str]] = {
    _TO_TRINH: {
        "componentName": "Tờ trình thẩm định",
        "loaiBan": "Bản chính",
        "documentName": "Tờ trình thẩm định báo cáo nghiên cứu khả thi",
    },
    _CHU_TRUONG: {
        "componentName": "Văn bản về chủ trương đầu tư xây dựng",
        "loaiBan": "Bản sao",
        "documentName": "Văn bản chủ trương đầu tư xây dựng công trình",
    },
    _DAU_NOI: {
        "componentName": "thỏa thuận, xác nhận về đấu nối hạ tầng kỹ thuật",
        "loaiBan": "Bản sao",
        "documentName": "Văn bản thỏa thuận đấu nối hạ tầng kỹ thuật",
    },
    _QUY_HOACH: {
        "componentName": "của quy hoạch sử dụng làm căn cứ lập dự án",
        "loaiBan": "Bản sao",
        "documentName": "Quyết định phê duyệt quy hoạch, bản vẽ",
    },
    _KHAO_SAT: {
        "componentName": "Hồ sơ khảo sát xây dựng được phê duyệt",
        "loaiBan": "Bản sao",
        "documentName": "Hồ sơ khảo sát xây dựng được phê duyệt",
    },
    _BAO_CAO_NCKT: {
        # Cổng có 2 dòng gần trùng tên (8 và 15) — đoạn này khớp cả hai, FE đính dòng khớp đầu tiên.
        "componentName": "gồm thuyết minh và hồ sơ thiết kế xây dựng",
        "loaiBan": "Bản chính",
        "documentName": "Báo cáo nghiên cứu khả thi, thẩm tra thiết kế",
    },
    _GP_DAU_TU: {
        "componentName": "Giấy phép đầu tư, Giấy chứng nhận ưu đãi đầu tư",
        "loaiBan": "Bản sao",
        "documentName": "Giấy phép, Giấy chứng nhận đầu tư",
    },
}
# Loại giấy cổng không còn dòng riêng → đính chung dòng Tờ trình nhưng giữ tên giấy.
_NO_ROW_NAMES: dict[str, str] = {
    _MOI_TRUONG: "Phê duyệt đánh giá tác động môi trường",
    _NHA_THAU: "Danh sách nhà thầu kèm mã số chứng chỉ",
}
_ALLOWED_DOC_TYPES = set(_ROWS) | set(_NO_ROW_NAMES) | {_OTHER}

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


def _rule_doc_type(text: str) -> str:
    """Route TẤT ĐỊNH theo OCR (dự phòng cho LLM)."""
    h = _fold(text)
    if not h:
        return ""
    if "to trinh" in h and "bao cao nghien cuu kha thi" in h:
        return _TO_TRINH
    if "danh gia tac dong moi truong" in h or "giay phep moi truong" in h:
        return _MOI_TRUONG
    if "chu truong dau tu" in h:
        return _CHU_TRUONG
    if "dau noi ha tang" in h or ("thoa thuan" in h and "ha tang" in h):
        return _DAU_NOI
    if "danh sach" in h and "nha thau" in h and "chung chi" in h:
        return _NHA_THAU
    if "thuyet minh" in h and "bao cao nghien cuu kha thi" in h:
        return _BAO_CAO_NCKT
    if "khao sat" in h and ("dia chat" in h or "ho so khao sat" in h or "ket qua khao sat" in h):
        return _KHAO_SAT
    if "quy hoach" in h and ("1/500" in h or "chi tiet xay dung" in h or "phe duyet" in h):
        return _QUY_HOACH
    if "giay chung nhan dau tu" in h or "giay phep dau tu" in h or "dang ky dau tu" in h:
        return _GP_DAU_TU
    return ""


def _normalize_doc_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return _OTHER
    if "to trinh" in text:
        return _TO_TRINH
    if "moi truong" in text:
        return _MOI_TRUONG
    if "chu truong" in text:
        return _CHU_TRUONG
    if "dau noi" in text:
        return _DAU_NOI
    if "nha thau" in text:
        return _NHA_THAU
    if "quy hoach" in text:
        return _QUY_HOACH
    if "khao sat" in text:
        return _KHAO_SAT
    if "nghien cuu kha thi" in text or "thiet ke" in text or "tham tra" in text:
        return _BAO_CAO_NCKT
    if "dau tu" in text:
        return _GP_DAU_TU
    return value if value in _ALLOWED_DOC_TYPES else _OTHER


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, str]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=600, enable_thinking=settings.agent_reasoning)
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
        if doc_type in _NO_ROW_NAMES:
            item = _build_row_item(file, idx, _TO_TRINH)
            item["documentName"] = _NO_ROW_NAMES[doc_type]
            item["detectedType"] = doc_type
            items.append(item)
            extra_files.append(file_name)
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "routedTo": _TO_TRINH})
            continue
        # other (CCCD/ủy quyền/nội bộ, dòng điều kiện hiếm, không rõ) → dòng Tờ trình, mang tên giấy riêng để FE
        # không coi là trùng tài liệu của dòng.
        item = _build_row_item(file, idx, _TO_TRINH)
        item["documentName"] = _other_name(file_name, llm_titles.get(idx))
        item["detectedType"] = _OTHER
        items.append(item)
        extra_files.append(file_name)
        classified.append({"fileName": file_name, "docType": _OTHER, "source": source, "routedTo": _TO_TRINH})

    _dedupe_names(items)
    if extra_files:
        warnings.append(
            f"Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính chung dòng \"{_ROWS[_TO_TRINH]['componentName']}\": "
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
            "rows": [{"docType": k, **v} for k, v in _ROWS.items()],
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
