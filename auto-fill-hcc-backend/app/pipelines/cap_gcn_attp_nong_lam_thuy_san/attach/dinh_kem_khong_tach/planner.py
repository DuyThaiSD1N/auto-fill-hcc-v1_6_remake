"""Lập kế hoạch đính kèm hồ sơ ATTP trên cổng MAE.

Hai dòng Phụ lục I/II có sẵn trong bảng Angular nên dùng engine ``attp-row``.
CCCD không có dòng cố định nên dùng modal "Thêm giấy tờ" (mỗi tệp một item, không gộp PDF). Giấy đăng ký kinh doanh và giấy khác đính chung
dòng Đơn (Phụ lục I) — cán bộ hay scan gộp GCN ĐKKD với giấy khám sức khỏe, bỏ cả tệp là mất giấy. Giấy đính chung
mang tiêu đề LLM đọc ở trang đầu (rỗng thì tên tệp bỏ đuôi); LLM đã trả loại cho tệp thì dò chữ không chạy.
"""

import asyncio
import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines.cap_gcn_attp_nong_lam_thuy_san.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_DON = "don_de_nghi"
_THUYET_MINH = "thuyet_minh"
_CCCD = "cccd"
_GCN_DKKD = "gcn_dkkd"
_OTHER = "other"
_LOAI_BAN = "Bản chính"

_ROWS: dict[str, dict[str, str]] = {
    _DON: {
        "componentName": "Đơn đề nghị cấp Giấy chứng nhận cơ sở đủ điều kiện an toàn thực phẩm theo mẫu tại Phụ lục I",
        "loaiBan": "Bản chính",
        "documentName": "Đơn đề nghị cấp chứng nhận an toàn thực phẩm",
    },
    _THUYET_MINH: {
        "componentName": "Bản thuyết minh về cơ sở vật chất, trang thiết bị, dụng cụ bảo đảm điều kiện vệ sinh an toàn thực phẩm",
        "loaiBan": "Bản chính",
        "documentName": "Bản thuyết minh điều kiện an toàn thực phẩm",
    },
}
_CCCD_COMPONENT = (
    "Trường hợp nộp trực tiếp thì xuất trình bản chính hoặc bản sao có chứng thực giấy chứng minh nhân dân "
    "hoặc hộ chiếu còn giá trị sử dụng."
)
_ALLOWED_DOC_TYPES = set(_ROWS) | {_GCN_DKKD, _CCCD, _OTHER}
_GCN_DKKD_LABEL = "Giấy chứng nhận đăng ký kinh doanh"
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
    folded = _fold(text)
    if not folded:
        return ""
    if (
        "don de nghi cap" in folded
        and "co so du dieu kien an toan thuc pham" in folded
        and ("ten co so" in folded or "mat hang san xuat" in folded)
    ):
        return _DON
    if (
        "ban thuyet minh" in folded
        and "dieu kien bao dam an toan thuc pham" in folded
        and ("thong tin chung" in folded or "mo ta ve san pham" in folded)
    ):
        return _THUYET_MINH
    if any(marker in folded for marker in ("can cuoc cong dan", "the can cuoc", "chung minh nhan dan", "passport")):
        return _CCCD
    if any(marker in folded for marker in (
        "giay chung nhan dang ky doanh nghiep",
        "giay chung nhan dang ky ho kinh doanh",
        "ma so doanh nghiep",
        "dang ky hoat dong chi nhanh",
    )):
        return _GCN_DKKD
    return ""


def _normalize_doc_type(value: str) -> str:
    folded = _fold(value)
    if "thuyet minh" in folded:
        return _THUYET_MINH
    if "don" in folded and "de nghi" in folded:
        return _DON
    if any(marker in folded for marker in ("cccd", "can cuoc", "cmnd", "ho chieu")):
        return _CCCD
    if "dang ky" in folded or "doanh nghiep" in folded or "ho kinh doanh" in folded:
        return _GCN_DKKD
    return value if value in _ALLOWED_DOC_TYPES else _OTHER


async def _classify_one(document: dict[str, Any]) -> tuple[str, str]:
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt([{**document, "index": 0}])},
    ]
    raw = await client.chat(messages, max_tokens=300, enable_thinking=settings.agent_reasoning)
    for item in client.extract_json_block(raw).get("documents", []) or []:
        return _normalize_doc_type(str(item.get("docType") or item.get("type") or "")), str(item.get("tenGiay") or "")
    return "", ""


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, str]:
    """Mỗi tệp một lượt LLM: tệp scan gộp dài (hàng chục nghìn ký tự) chung một lượt làm model xếp nhầm tệp
    khác. Kết quả ghép theo THỨ TỰ, lỗi một tệp chỉ rơi tệp đó về keyword dự phòng."""
    results = await asyncio.gather(*(_classify_one(doc) for doc in documents), return_exceptions=True)
    out: dict[int, str] = {}
    for doc, result in zip(documents, results):
        if not isinstance(result, tuple) or not result[0]:
            continue
        out[doc["index"]] = result[0]
        if titles is not None and result[1].strip():
            titles[doc["index"]] = result[1].strip()
    return out


_CCCD_LABEL = "Căn cước công dân"


def _build_row_item(
    file: dict, file_index: int, doc_type: str, detected_type: str | None = None, document_name: str = "",
) -> dict:
    row = _ROWS[doc_type]
    file_name = str(file.get("name") or f"file-{file_index + 1}")
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        # Engine attp-row đặt tên tệp tải lên theo documentName (cài đặt tài khoản tắt "đổi tên tệp" thì FE
        # tự giữ tên gốc).
        "documentName": document_name or _ROWS[doc_type]["documentName"],
        "componentName": row["componentName"],
        "loaiBan": row["loaiBan"],
        "target": "attp-row",
        "needsAddComponent": False,
        "detectedType": detected_type or doc_type,
    }


def _build_cccd_items(cccd_group: list[tuple[int, dict]]) -> list[dict]:
    """Mỗi tệp CCCD một item cho modal 'Thêm giấy tờ' — KHÔNG gộp PDF (tệp có thể của nhiều người). FE tạo
    dòng một lần theo componentName rồi engine attp-row gắn nhiều tệp vào cùng dòng."""
    items: list[dict] = []
    for position, (index, file) in enumerate(cccd_group, start=1):
        items.append({
            "fileIndex": index,
            "fileName": str(file.get("name") or f"file-{index + 1}"),
            "documentName": _CCCD_LABEL if position == 1 else _numbered(_CCCD_LABEL, position),
            "componentName": _CCCD_COMPONENT,
            "loaiBan": _LOAI_BAN,
            "quantity": 1,
            "target": "add-document-dialog",
            "needsAddComponent": True,
            "detectedType": _CCCD,
        })
    return items


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict],
    llm_types: dict[int, str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}
    ocr_by_name = {item.get("name"): item for item in ocr_results}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    cccd_group: list[tuple[int, dict]] = []

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        text = str(ocr_by_name.get(file_name, {}).get("text") or "")
        # LLM quyết loại; keyword chỉ dự phòng khi LLM không trả gì cho tệp (lỗi/thiếu) — keyword "giấy chứng
        # nhận đăng ký hộ kinh doanh" khớp cả giấy khác chỉ NHẮC số ĐKKD (GCN ATTP cũ) rồi bỏ không đính.
        llm_type = llm_types.get(index, "")
        rule_type = "" if llm_type else _rule_doc_type(text)
        if llm_type in _ALLOWED_DOC_TYPES:
            doc_type, source = llm_type, "llm"
        elif rule_type in _ROWS or rule_type in (_CCCD, _GCN_DKKD):
            doc_type, source = rule_type, "rule"
        else:
            doc_type, source = _OTHER, "unknown"

        if doc_type in _ROWS:
            attachments.append(_build_row_item(file, index, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source})
        elif doc_type == _CCCD:
            cccd_group.append((index, file))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source})
        else:
            # Giấy ĐKKD và giấy ngoài 2 loại đã định nghĩa → ĐÍNH CHUNG vào HÀNG TỜ KHAI (Đơn Phụ lục I),
            # KHÔNG bỏ qua; tên theo tiêu đề LLM đọc ở trang đầu (attp-row nhận nhiều file/1 dòng).
            title = llm_titles.get(index) or (_GCN_DKKD_LABEL if doc_type == _GCN_DKKD else "")
            attachments.append(_build_row_item(file, index, _DON, detected_type=doc_type,
                                               document_name=_other_name(file_name, title)))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "routedTo": _DON})

    _dedupe_names(attachments)
    attachments.extend(_build_cccd_items(cccd_group))

    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options or {}
    _ = session
    errors: list[str] = []
    raw_files = [{"name": file.name, "type": file.type, "dataUrl": file.dataUrl} for file in files]
    ocr_files = [file for file in raw_files if file.get("type") in _OCR_TYPES]

    from app.services import ocr

    started = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    ocr_by_name = {item.get("name"): item for item in ocr_results}
    unresolved: list[dict[str, Any]] = []
    for index, file in enumerate(raw_files):
        text = str(ocr_by_name.get(file.get("name"), {}).get("text") or "")
        if text.strip():
            # Mọi tài liệu có chữ đều qua LLM; keyword chỉ dự phòng trong build_plan_items.
            unresolved.append({"index": index, "text": text})

    llm_started = time.monotonic()
    llm_types: dict[int, str] = {}
    llm_titles: dict[int, str] = {}
    if unresolved:
        try:
            llm_types = await _classify_with_llm(unresolved, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - llm_started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, llm_titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [file["name"] for file in raw_files],
            "ocrDocuments": [item.get("name") for item in ocr_results if item.get("text")],
            "llmDocuments": [raw_files[item["index"]]["name"] for item in unresolved],
            "classified": classified,
            "rows": [{"docType": doc_type, **row} for doc_type, row in _ROWS.items()],
        },
        "stats": {
            "ocr_latency_ms": ocr_ms,
            "llm_latency_ms": llm_ms,
            "total_latency_ms": ocr_ms + llm_ms,
        },
        "errors": errors,
    }
