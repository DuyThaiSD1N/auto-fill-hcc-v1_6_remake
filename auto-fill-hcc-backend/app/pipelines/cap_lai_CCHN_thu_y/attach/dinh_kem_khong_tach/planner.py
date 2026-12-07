"""Đính kèm bước "Thành phần hồ sơ" cho thủ tục "Cấp lại Chứng chỉ hành nghề thú y" (Sở Nông nghiệp và
Môi trường — Angular mat-table, engine FE `attp-row`).

Bảng thành phần hồ sơ có 1 dòng cố định: "Đơn đăng ký cấp lại." (mẫu 03.HNTY), cột "Loại bản" là radio
rdo_File "1 Bản chính / 1 Bản sao" và cột đính kèm có "Scan tệp tin" / "Chọn tệp tin". FE khớp dòng bằng
componentName (substring fold), tick checkbox + chọn loaiBan "Bản chính" + set file.

Vì form CHỈ có 1 ô đính kèm, mọi giấy tờ kể cả CCCD đều vào dòng này (ô upload nhận nhiều file): Đơn
03.HNTY giữ tên chuẩn, Chứng chỉ hành nghề cũ / ảnh 4x6 / CCCD tên theo loại, giấy tờ khác mang tiêu đề LLM đọc
trên giấy (rỗng thì tên tệp bỏ đuôi).

Phân loại **LLM-first**: tệp LLM đã trả (kể cả other) giữ kết quả LLM; rule keyword chỉ DỰ PHÒNG khi LLM không
trả tệp đó. CCCD KHÔNG có dòng riêng → đính chung dòng Đơn + cảnh báo; không bỏ file nào.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines.cap_lai_CCHN_thu_y.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

# Cột "Loại bản" của dòng duy nhất: mẫu hướng dẫn chốt "1 Bản chính".
_LOAI_BAN = "Bản chính"

_DON = "don_cap_lai"
_CCHN_CU = "cchn_cu"
_ANH_THE = "anh_the"
_CCCD = "cccd"
_OTHER = "other"

_ROWS: dict[str, dict[str, str]] = {
    _DON: {
        "componentName": "Đơn đăng ký cấp lại",
        "loaiBan": _LOAI_BAN,
        "documentName": "Đơn đăng ký cấp lại chứng chỉ hành nghề thú y",
    },
}
# Tên tài liệu của các loại đã nhận diện nhưng không có dòng riêng (đính chung dòng Đơn). ≤45 ký tự,
# không ngoặc, không dấu chấm — extension đặt tên tệp tải lên theo documentName.
_EXTRA_LABELS: dict[str, str] = {
    _CCHN_CU: "Chứng chỉ hành nghề thú y đã cấp",
    _ANH_THE: "Ảnh chân dung 4x6",
    _CCCD: "Căn cước công dân",
}
_TITLE_MAX = 45
# CCCD KHÔNG có dòng riêng trên bảng → đính chung dòng Đơn.
_SKIP_DOCS = {_CCCD}
_ALLOWED_DOC_TYPES = set(_ROWS) | _SKIP_DOCS | {_CCHN_CU, _ANH_THE, _OTHER}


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
    """Route TẤT ĐỊNH theo OCR (dự phòng cho LLM)."""
    h = _fold(text)
    if not h:
        return ""
    # Đơn đăng ký cấp lại Mẫu 03.HNTY — nhận TRƯỚC chứng chỉ cũ vì đơn cũng nhắc "chứng chỉ hành nghề".
    if "don dang ky cap lai" in h or "03.hnty" in h or "03 hnty" in h \
            or ("don dang ky" in h and "hanh nghe thu y" in h) \
            or ("cap lai" in h and "hanh nghe thu y" in h and "nguoi lam don" in h):
        return _DON
    # Chứng chỉ hành nghề thú y đã cấp.
    if "chung chi hanh nghe thu y" in h and ("so dang ky" in h or "co gia tri den" in h):
        return _CCHN_CU
    # CCCD/CMND (bỏ qua).
    if _is_identity_text(h):
        return _CCCD
    return ""


def _is_photo_only(file: dict, text: str) -> bool:
    """Ảnh chân dung 4x6: file ẢNH mà OCR ra (gần như) không có chữ."""
    return str(file.get("type") or "") in {"image/jpeg", "image/png", "image/jpg"} and len(_fold(text)) < 20


def _normalize_doc_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return _OTHER
    if "don" in text or "03" in text:
        return _DON
    if "cchn" in text or "chung chi" in text:
        return _CCHN_CU
    if "anh" in text or "4x6" in text:
        return _ANH_THE
    if any(k in text for k in ("cccd", "can cuoc", "cmnd", "ho chieu")):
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


def _build_row_item(file: dict, file_index: int, doc_type: str, document_name: str) -> dict:
    row = _ROWS[_DON]
    file_name = str(file.get("name") or f"file-{file_index + 1}")
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": document_name,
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
    extra_files: list[str] = []

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        text = str(by_name.get(file_name, {}).get("text") or "")
        # LLM-first: tệp LLM đã trả (kể cả other) giữ kết quả LLM; dò chữ chỉ dự phòng khi LLM không trả tệp đó.
        rule_type = "" if idx in llm_types else _rule_doc_type(text)
        if idx in llm_types:
            doc_type, source = (llm_types[idx] if llm_types[idx] in _ALLOWED_DOC_TYPES else _OTHER), "llm"
        elif rule_type:
            doc_type, source = rule_type, "rule"
        elif _is_photo_only(file, text):
            # Ảnh 4x6 gần như không có chữ nên LLM/rule đều bó tay; ảnh không OCR ra chữ trong hồ sơ này
            # chỉ có thể là ảnh chân dung → khỏi cảnh báo oan.
            doc_type, source = _ANH_THE, "rule"
        else:
            doc_type, source = _OTHER, "unknown"

        # Form chỉ có 1 dòng "Đơn đăng ký cấp lại" (ô upload nhận NHIỀU file) → mọi giấy tờ vào dòng này.
        # Đơn → tên chuẩn; chứng chỉ cũ/ảnh 4x6/CCCD → tên theo loại; giấy tờ khác → tiêu đề LLM đọc trên giấy.
        if doc_type == _DON:
            document_name = _ROWS[_DON]["documentName"]
        elif doc_type in _EXTRA_LABELS:
            document_name = _EXTRA_LABELS[doc_type]
        else:
            document_name = _other_name(file_name, llm_titles.get(idx))
        items.append(_build_row_item(file, idx, doc_type, document_name))
        if doc_type in _SKIP_DOCS or doc_type == _OTHER:
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "routedTo": _DON})
            extra_files.append(file_name)
        else:
            classified.append({"fileName": file_name, "docType": doc_type, "source": source})

    _dedupe_names(items)
    if extra_files:
        warnings.append(
            "Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính chung dòng \"Đơn đăng ký cấp lại\": "
            + ", ".join(extra_files) + "."
        )

    if not any(item["detectedType"] == _DON for item in items):
        warnings.append(
            "Không tìm thấy Đơn đăng ký cấp lại Chứng chỉ hành nghề thú y (Mẫu 03.HNTY) trong hồ sơ."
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
