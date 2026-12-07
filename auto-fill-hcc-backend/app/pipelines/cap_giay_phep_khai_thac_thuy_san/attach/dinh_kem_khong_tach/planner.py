"""Đính kèm bước "Thành phần hồ sơ" cho thủ tục "Cấp, cấp lại Giấy phép khai thác thủy sản" (cổng Nông
nghiệp & Môi trường — Angular mat-table, engine FE `attp-row`).

Bảng có 2 dòng cố định (hồ sơ nộp 1 trong 2):
  1) "Đơn đề nghị theo Mẫu số 04.KT ..."      ← cấp MỚI.
  2) "Đơn đề nghị cấp lại theo Mẫu số 05.KT ..." ← cấp LẠI.
FE khớp dòng bằng componentName (substring fold), tick checkbox + chọn loaiBan + set file. loaiBan =
"Scan tệp tin".

Phân loại **LLM-first**: tệp LLM đã trả kết quả (kể cả other) giữ phán đoán của LLM; rule keyword chỉ dự phòng
khi LLM không trả tệp đó. Giấy phép cũ, CCCD và giấy tờ khác không có dòng riêng → đính CHUNG vào dòng Đơn có
trong cùng lượt (giấy lạ mang tiêu đề LLM đọc trên giấy), không bỏ tệp nào; lượt không có Đơn thì đính vào dòng 1
và cảnh báo.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines.cap_giay_phep_khai_thac_thuy_san.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_LOAI_BAN = "Scan tệp tin"

_CAP_MOI = "don_cap_moi"
_CAP_LAI = "don_cap_lai"
_CCCD = "cccd"
_GIAY_PHEP_CU = "giay_phep_cu"
_OTHER = "other"

_ROWS: dict[str, dict[str, str]] = {
    _CAP_MOI: {
        "componentName": "Đơn đề nghị theo Mẫu số 04",
        "loaiBan": _LOAI_BAN,
        "documentName": "Đơn đề nghị cấp giấy phép khai thác thủy sản",
    },
    _CAP_LAI: {
        "componentName": "Đơn đề nghị cấp lại theo Mẫu số 05",
        "loaiBan": _LOAI_BAN,
        "documentName": "Đơn cấp lại giấy phép khai thác thủy sản",
    },
}
# CCCD + tờ GIẤY PHÉP cũ: KHÔNG có dòng riêng trên bảng → đi kèm dòng Đơn (xem build_plan_items).
_SKIP_DOCS = {_CCCD, _GIAY_PHEP_CU}
# Tên tài liệu của loại đã nhận diện nhưng đi kèm dòng Đơn (extension đặt tên tệp tải lên theo documentName).
_EXTRA_LABELS: dict[str, str] = {
    _CCCD: "Căn cước công dân",
    _GIAY_PHEP_CU: "Giấy phép khai thác thủy sản đã cấp",
}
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


def _rule_doc_type(text: str) -> str:
    """Route TẤT ĐỊNH theo OCR (dự phòng cho LLM). Cấp lại nhận TRƯỚC (đơn cấp lại cũng có 'khai thác')."""
    h = _fold(text)
    if not h:
        return ""
    # Đơn cấp lại (Mẫu 05) — có 'cấp lại' / 'lý do cấp lại' / 'mẫu số 05'.
    if "mau so 05" in h or "cap lai" in h or "ly do cap lai" in h:
        return _CAP_LAI
    # Đơn cấp mới (Mẫu 04).
    if "mau so 04" in h or ("de nghi cap" in h and "giay phep khai thac thuy san" in h):
        return _CAP_MOI
    # Tờ GIẤY PHÉP đã cấp (không phải đơn) — sau 2 nhánh đơn nên "de nghi" đã bị loại.
    if "giay phep khai thac thuy san" in h and "de nghi" not in h:
        return _GIAY_PHEP_CU
    # CCCD/CMND (đi kèm dòng Đơn).
    if _is_identity_text(h):
        return _CCCD
    return ""


def _normalize_doc_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return _OTHER
    # Token của LLM ("giay_phep_cu") phải nhận TRƯỚC nhánh "cap lai" (giấy phép cũ hay bị
    # LLM mô tả kèm chữ "cấp lại").
    if "giay_phep" in text or "giay phep cu" in text:
        return _GIAY_PHEP_CU
    if "cap lai" in text or "05" in text:
        return _CAP_LAI
    if "cap moi" in text or "04" in text:
        return _CAP_MOI
    if "cccd" in text or "can cuoc" in text or "cmnd" in text or "ho chieu" in text:
        return _CCCD
    return value if value in _ALLOWED_DOC_TYPES else _OTHER


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, str]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=800, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    wanted = {int(doc["index"]) for doc in documents}
    out: dict[int, str] = {}
    for item in parsed.get("documents", []) or []:
        try:
            idx = int(item.get("index"))
        except Exception:  # noqa: BLE001
            continue
        # LLM có thể trả thừa phần tử (tách tệp nhiều trang theo trang) → bỏ index lạ, giữ phần tử đầu.
        if idx not in wanted or idx in out:
            continue
        out[idx] = _normalize_doc_type(str(item.get("docType") or item.get("type") or ""))
        if titles is not None and str(item.get("tenGiay") or "").strip():
            titles[idx] = str(item["tenGiay"]).strip()
    return out


def _build_row_item(
    file: dict, file_index: int, doc_type: str, detected_type: str | None = None, document_name: str = "",
) -> dict:
    row = _ROWS[doc_type]
    file_name = str(file.get("name") or f"file-{file_index + 1}")
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        # Tệp đi kèm dòng Đơn: tên theo loại nếu đã nhận diện, giấy khác mang tiêu đề LLM — engine attp-row
        # đặt tên tệp theo documentName.
        "documentName": row["documentName"] if detected_type is None else (document_name or file_name),
        "componentName": row["componentName"],
        "loaiBan": row["loaiBan"],
        "target": "attp-row",
        "needsAddComponent": False,
        "detectedType": detected_type or doc_type,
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

    typed: list[tuple[int, dict, str, str, str]] = []
    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        text = str(by_name.get(file_name, {}).get("text") or "")
        # LLM-first: tệp LLM đã trả (kể cả other) giữ kết quả LLM; dò chữ chỉ dự phòng khi LLM không trả tệp đó.
        if idx in llm_types:
            doc_type, source = llm_types[idx], "llm"
        else:
            rule_type = _rule_doc_type(text)
            doc_type, source = (rule_type, "rule") if rule_type else (_OTHER, "unknown")
        typed.append((idx, file, file_name, doc_type, source))

    # Bảng chỉ có 2 dòng Đơn (nộp 1 trong 2): tệp không phải Đơn đi kèm dòng Đơn đầu tiên của lượt. Lượt
    # không có Đơn vẫn đính vào dòng 1 (cấp mới) để không bỏ tệp; cán bộ chuyển dòng nếu là cấp lại.
    don_row = next((doc_type for *_, doc_type, _src in typed if doc_type in _ROWS), None)
    no_don = don_row is None
    don_row = don_row or _CAP_MOI
    stray: list[str] = []
    for idx, file, file_name, doc_type, source in typed:
        if doc_type in _ROWS:
            items.append(_build_row_item(file, idx, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source})
        else:
            document_name = _EXTRA_LABELS.get(doc_type) or _other_name(file_name, llm_titles.get(idx))
            items.append(_build_row_item(file, idx, don_row, detected_type=doc_type, document_name=document_name))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "routedTo": don_row})
            if no_don:
                stray.append(file_name)

    _dedupe_names(items)
    if stray:
        warnings.append(
            "Không thấy Đơn đề nghị (Mẫu 04.KT / 05.KT) trong các tệp — đã đính vào dòng 1 (Mẫu 04.KT): "
            + ", ".join(stray) + ". Hồ sơ cấp lại thì cán bộ chuyển sang dòng Mẫu 05.KT."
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
