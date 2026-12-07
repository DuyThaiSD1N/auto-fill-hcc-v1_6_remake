"""Đính kèm KHÔNG TÁCH cho bảng thành phần hồ sơ của 1.013314 trên cổng Khánh Hòa — cài đặt tách tắt.

Bảng (ảnh bước "Thành phần hồ sơ" + file mapping Phần V, 27/11/2026) chỉ có MỘT dòng: checkbox + "Chọn tệp tin" "Tờ khai
xác nhận tình trạng chỗ ở hợp pháp, diện tích nhà ở tối thiểu để đăng ký thường trú, đăng ký tạm trú (Mẫu số 02 …)", loại
bản ghi cứng "1 Bản chính" — cùng kiểu bảng một dòng của 1.115148 Khánh Hòa (engine FE `attp-row`, không gửi loaiBan,
componentIndex đếm từ 1). Mọi tệp (Tờ khai, CCCD, Giấy chứng nhận, hợp đồng thuê / mượn / ở nhờ, giấy ủy quyền, giấy lạ)
đính vào dòng duy nhất, mỗi tệp một lần, tên tài liệu theo giấy chính của tệp; thiếu Tờ khai thì cảnh báo. Có
attachmentContext thì dò dòng THẬT trên trang theo từ khóa; trang không có dòng đó → dòng đầu tiên + cảnh báo.
"""

import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import representative_excerpt
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import (
    _LLM_TEXT_MAX_CHARS,
    _dedupe_names,
    _ocr_for_classify,
    _other_name,
    _titles_from,
)
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_TO_KHAI = "to_khai"
_OTHER = "other"

_ROW = 1
ROW_NAME = (
    "Tờ khai xác nhận tình trạng chỗ ở hợp pháp, diện tích nhà ở tối thiểu để đăng ký thường trú, đăng ký tạm trú (Mẫu "
    "số 02 ban hành kèm theo Nghị định số 58/2026/NĐ-CP ngày 13/02/2026 của Chính phủ)"
)
# Từ khóa (đã fold) dò dòng thật khi extension gửi attachmentContext — tên đầy đủ trước rồi cụm đặc trưng.
_KEYS: tuple[str, ...] = (_fold(ROW_NAME), "tinh trang cho o hop phap", "cho o hop phap", "dien tich nha o toi thieu")

# Loại giấy -> tên tài liệu khi đính. Thứ tự = ưu tiên chọn giấy chính của file gộp (Tờ khai luôn thắng).
_NAMES: dict[str, str] = {
    _TO_KHAI: "Tờ khai xác nhận tình trạng chỗ ở hợp pháp",
    "giay_to_cho_o": "Giấy tờ chứng minh chỗ ở hợp pháp",
    "gcn": "Giấy chứng nhận quyền sử dụng đất",
    "authorization": "Giấy ủy quyền",
    "identity": "Căn cước công dân",
}
_PRIORITY: tuple[str, ...] = tuple(_NAMES)
_ALLOWED = set(_NAMES) | {_OTHER}


def portal_rows(options: dict | None) -> list[tuple[int, str, str]]:
    """(STT, tên nguyên văn, tên fold) các dòng extension đọc trên trang (attachmentContext); [] nếu không gửi."""
    components = ((options or {}).get("attachmentContext") or {}).get("components")
    rows: list[tuple[int, str, str]] = []
    for component in components or []:
        if not isinstance(component, dict):
            continue
        try:
            index = int(component.get("index"))
        except (TypeError, ValueError):
            continue
        name = str(component.get("componentName") or "").strip()
        if index > 0 and name:
            rows.append((index, name, _fold(name)))
    return rows


def resolve_row(rows: list[tuple[int, str, str]]) -> tuple[int, str, str | None]:
    """(STT, tên dòng gửi FE, cảnh báo). Không có attachmentContext → dòng 1 của bảng đã crawl."""
    if not rows:
        return _ROW, ROW_NAME, None
    for key in _KEYS:
        hits = [item for item in rows if key in item[2]]
        if hits:
            index, name, _ = min(hits, key=lambda item: (len(item[2]), item[0]))
            return index, name, None
    index, name, _ = rows[0]
    return index, name, f"Trang không có dòng Tờ khai Mẫu 02 — đính vào dòng '{name[:80]}'; cán bộ kiểm tra lại."


def document_name(doc_type: str) -> str:
    return _NAMES.get(doc_type, "")


def primary(doc_types: list[str] | set[str]) -> str:
    return next((doc_type for doc_type in _PRIORITY if doc_type in doc_types), _OTHER)


def normalize_doc_type(value: Any) -> str:
    folded = _fold(str(value or ""))
    for doc_type in _ALLOWED:
        if folded == _fold(doc_type):
            return doc_type
    return _OTHER


def _doc_types(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        raw = [raw]
    out: list[str] = []
    for value in raw:
        doc_type = normalize_doc_type(value)
        if doc_type not in out:
            out.append(doc_type)
    return out


def attachment(file_index: int, file_name: str, row: int, row_name: str, name: str, doc_type: str) -> dict:
    # KHÔNG gửi loaiBan: dòng của cổng ghi cứng "1 Bản chính". Nhiều item cùng dòng → FE bơm cả loạt vào một ô.
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": row_name,
        "componentIndex": row,
        "target": "attp-row",
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def missing_declaration_warning(found: set[str]) -> str | None:
    """Thành phần hồ sơ duy nhất của cổng là Tờ khai Mẫu 02 — thiếu thì nhắc."""
    if _TO_KHAI in found:
        return None
    return ("Chưa nhận diện được Tờ khai xác nhận tình trạng chỗ ở hợp pháp (Mẫu số 02) trong hồ sơ — cán bộ kiểm tra "
            "lại, cần thì bổ sung.")


async def _classify_with_llm(documents: list[dict[str, Any]],
                             titles: dict[int, str] | None = None) -> dict[int, list[str]]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=600, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    _titles_from(parsed, titles)
    result: dict[int, list[str]] = {}
    for item in parsed.get("documents", []) or []:
        try:
            result[int(item.get("index"))] = _doc_types(item.get("docTypes", item.get("docType")))
        except (TypeError, ValueError, AttributeError):
            continue
    return result


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    rows: list[tuple[int, str, str]] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    titles = titles or {}
    types_by_file = {index: _doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    row, row_name, note = resolve_row(rows or [])
    attachments: list[dict] = []
    warnings: list[str] = [note] if note else []
    classified: list[dict] = []
    found: set[str] = set()

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        doc_types = types_by_file.get(index, [])
        found.update(doc_types)
        doc_type = primary(doc_types)
        bundled = [item for item in doc_types if item in _NAMES]
        # File gộp nhiều giấy giữ TÊN GỐC để cán bộ nhận ra; giấy lạ mang tiêu đề LLM đọc trên giấy; file một giấy mang
        # tên giấy.
        if len(bundled) > 1:
            name = file_name
        elif doc_type == _OTHER:
            name = _other_name(file_name, titles.get(index))
        else:
            name = document_name(doc_type)
        attachments.append(attachment(index, file_name, row, row_name, name, doc_type))
        classified.append({"fileName": file_name, "docType": doc_type, "docTypes": doc_types,
                           "source": "llm" if index in types_by_file else "unknown", "rows": [row]})
        if doc_type == _OTHER:
            warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — vẫn đính vào dòng {row}; cán bộ "
                            "kiểm tra lại.")
        elif len(bundled) > 1:
            warnings.append(f"'{file_name}' gộp nhiều giấy tờ ({', '.join(document_name(t) for t in bundled)}) — đính "
                            f"nguyên file một lần vào dòng {row}.")

    if files:
        message = missing_declaration_warning(found)
        if message:
            warnings.append(message)
    _dedupe_names(attachments)
    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    rows = portal_rows(options)
    raw_files = [{"name": item.name, "type": item.type, "dataUrl": item.dataUrl} for item in files]
    ocr_files = [item for item in raw_files if item.get("type") in _OCR_TYPES]
    errors: list[str] = []

    started = time.monotonic()
    ocr_results = await _ocr_for_classify(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    by_name = {item.get("name"): item for item in ocr_results}
    llm_documents = [
        {"index": index, "text": representative_excerpt(str(by_name[file.get("name")].get("text")),
                                                        _LLM_TEXT_MAX_CHARS)}
        for index, file in enumerate(raw_files)
        if str(by_name.get(file.get("name"), {}).get("text") or "").strip()
    ]
    started = time.monotonic()
    llm_types: dict[int, list[str]] = {}
    titles: dict[int, str] = {}
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents, titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, rows, titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [item["name"] for item in raw_files],
            "ocrDocuments": [item.get("name") for item in ocr_results if item.get("text")],
            "llmDocuments": [raw_files[item["index"]]["name"] for item in llm_documents],
            "classified": classified,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
