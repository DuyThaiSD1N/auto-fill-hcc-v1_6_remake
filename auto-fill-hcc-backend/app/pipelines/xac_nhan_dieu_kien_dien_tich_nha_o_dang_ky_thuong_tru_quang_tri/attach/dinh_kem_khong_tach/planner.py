"""Đính kèm KHÔNG TÁCH cho 1.013314 trên cổng iGate Quảng Trị — cài đặt tách tắt.

Bảng MỘT dòng "Tờ khai xác nhận tình trạng chỗ ở hợp pháp, diện tích nhà ở tối thiểu … (Mẫu số 02 …)" (mat-checkbox tick
sẵn + mat-select "Bản chính" + "Chọn tệp tin", engine FE `attp-row`; không đổi loại bản). Ánh xạ thành phần hồ sơ (ảnh ánh
xạ + file mapping Phần IV):

  dòng 1          : Tờ khai Mẫu 02                                   -> to_khai
  "+ Thêm giấy tờ": "Giấy chứng nhận quyền sử dụng đất"             -> gcn
                    "Giấy tờ chứng minh chỗ ở hợp pháp"             -> giay_to_cho_o (đơn xác nhận nhà ở cũ, hợp đồng)
                    "Giấy ủy quyền" / "Căn cước công dân"           -> authorization / identity
  Modal không thêm được dòng → FE đính chung dòng 1. Giấy lạ → dòng 1 giữ tên gốc.

KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào mỗi chỗ của các loại giấy nó chứa (thường mỗi giấy là một file scan riêng).
Bộ máy dựng mục dùng chung với tính lại tiền sử dụng đất Quảng Trị, chỉ khác bảng dòng / loại giấy.
"""

import re
import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import representative_excerpt
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import _LLM_TEXT_MAX_CHARS, _ocr_for_classify
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_OTHER = "other"
_TO_KHAI = "to_khai"

ROW_NAME = "Tờ khai xác nhận tình trạng chỗ ở hợp pháp, diện tích nhà ở tối thiểu để đăng ký thường trú"

# Loại giấy -> (chỗ nhận: 1 = dòng Tờ khai, chuỗi = tên dòng tạo qua "+ Thêm giấy tờ", tên tài liệu khi đính).
_ROUTES: dict[str, tuple[int | str, str]] = {
    _TO_KHAI: (1, "Tờ khai xác nhận tình trạng chỗ ở hợp pháp"),
    "gcn": ("Giấy chứng nhận quyền sử dụng đất", "Giấy chứng nhận quyền sử dụng đất"),
    "giay_to_cho_o": ("Giấy tờ chứng minh chỗ ở hợp pháp", "Giấy tờ chứng minh chỗ ở hợp pháp"),
    "authorization": ("Giấy ủy quyền", "Giấy ủy quyền"),
    "identity": ("Căn cước công dân", "Căn cước công dân"),
}
_ALLOWED = set(_ROUTES) | {_OTHER}


_TITLE_MAX = 45
_EXT_RE = re.compile(r"\.(pdf|jpe?g|png|heic|webp|tiff?|docx?|xlsx?)$", re.IGNORECASE)
_NAME_BAD_RE = re.compile(r"[()\[\]{}/\\.]")


def _clip_title(raw: Any) -> str:
    """Tên tài liệu ≤45 ký tự, cắt ở ranh giới từ (cổng cắt / từ chối tên dài); bỏ đuôi tệp; ngoặc, "/" và dấu chấm
    (cổng hiểu nhầm là đuôi tệp) thay bằng khoảng trắng."""
    text = " ".join(_NAME_BAD_RE.sub(" ", _EXT_RE.sub("", str(raw or "").strip())).split()).strip(" ,;:-")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX].rstrip(" ,;:-")
    return text


def _other_name(file_name: str, title: Any) -> str:
    """Giấy lạ: tiêu đề LLM đọc trên giấy → tên tệp bỏ đuôi → tên chung."""
    return _clip_title(title) or _clip_title(file_name) or "Giấy tờ kèm theo"


def _name_others(attachments: list[dict], titles: dict[int, str]) -> None:
    """Giấy lạ (loại other) mang tiêu đề LLM đọc trên giấy; tên khác làm sạch ≤45 ký tự, tệp gộp nhiều giấy giữ tên
    gốc; tên trùng trong cùng dòng đánh số " 2", " 3" — FE dựng tên tệp từ documentName, hai tệp cùng tên trong một
    dòng bị bộ chống trùng của cổng bỏ."""
    for item in attachments:
        file_name = str(item.get("fileName") or "")
        current = str(item.get("documentName") or "")
        if item.get("detectedType") == _OTHER:
            title = titles.get(item.get("fileIndex")) or ("" if current == file_name else current)
            item["documentName"] = _other_name(file_name, title)
        elif current != file_name:
            item["documentName"] = _clip_title(current) or current
    seen: dict[tuple, int] = {}
    for item in attachments:
        key = (item.get("componentIndex") or item.get("componentName"), item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            suffix = f" {seen[key]}"
            base = item["documentName"]
            if len(base) + len(suffix) > _TITLE_MAX:
                base = base[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" ,;:-")
            item["documentName"] = base + suffix



def normalize_doc_type(value: Any) -> str:
    folded = _fold(str(value or ""))
    return next((doc_type for doc_type in _ALLOWED if folded == _fold(doc_type)), _OTHER)


def doc_types(raw: Any) -> list[str]:
    out: list[str] = []
    for value in raw if isinstance(raw, list) else [raw]:
        doc_type = normalize_doc_type(value)
        if doc_type not in out:
            out.append(doc_type)
    return out


def target(doc_type: str) -> int | str:
    return _ROUTES[doc_type][0] if doc_type in _ROUTES else 1


def document_name(doc_type: str) -> str:
    return _ROUTES[doc_type][1] if doc_type in _ROUTES else ""


def place_label(place: int | str) -> str:
    return "dòng 1" if place == 1 else f"Thêm giấy tờ '{place}'"


def attachment(file_index: int, file_name: str, place: int | str, name: str, doc_type: str) -> dict:
    if isinstance(place, str):
        return {"fileIndex": file_index, "fileName": file_name, "documentName": name, "componentName": place,
                "loaiBan": "Bản sao" if doc_type in ("gcn", "identity") else "Bản chính", "quantity": 1,
                "target": "add-document-dialog", "needsAddComponent": True,
                # Modal không tạo được dòng → FE đính chung dòng Tờ khai thay vì bỏ tệp.
                "fallbackComponentName": ROW_NAME, "detectedType": doc_type}
    return {"fileIndex": file_index, "fileName": file_name, "documentName": name, "componentName": ROW_NAME,
            "componentIndex": 1, "target": "attp-row", "needsAddComponent": False, "detectedType": doc_type}


def whole_file_items(file_index: int, file_name: str, types: list[str]) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI chỗ của các loại giấy trong tệp; tệp gộp nhiều giấy hoặc giấy lạ giữ TÊN GỐC."""
    known = [doc_type for doc_type in types if doc_type != _OTHER] or [_OTHER]
    places: dict[int | str, str] = {}
    for doc_type in known:
        places.setdefault(target(doc_type), doc_type)
    bundled = len(known) > 1
    items = [attachment(file_index, file_name, place, file_name if bundled or doc_type == _OTHER
                        else document_name(doc_type), doc_type) for place, doc_type in places.items()]
    warnings = []
    if known == [_OTHER]:
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng 1 (Tờ khai); cán bộ kiểm "
                        "tra lại.")
    elif len(places) > 1:
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào "
                        f"{', '.join(place_label(place) for place in places)}.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    if _TO_KHAI in found:
        return []
    return ["Không thấy Tờ khai xác nhận tình trạng chỗ ở hợp pháp (Mẫu số 02) — thành phần bắt buộc của dòng 1, cán bộ "
            "bổ sung trước khi nộp."]


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    types_by_file = {index: doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index, [])
        items, notes = whole_file_items(index, file_name, types)
        attachments.extend(items)
        warnings.extend(notes)
        classified.append({"fileName": file_name, "docTypes": types,
                           "source": "llm" if index in types_by_file else "unknown",
                           "places": [item.get("componentIndex") or item["componentName"] for item in items]})
    if files:
        warnings.extend(missing_warnings({doc_type for types in types_by_file.values() for doc_type in types}))
    # Dòng có sẵn trước, rồi các lần "+ Thêm giấy tờ".
    attachments.sort(key=lambda item: item["target"] != "attp-row")
    _name_others(attachments, titles or {})
    return attachments, warnings, classified


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, list[str]]:
    if not documents:
        return {}
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": build_user_prompt(documents)}]
    raw = await client.chat(messages, max_tokens=600, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    result: dict[int, list[str]] = {}
    for item in parsed.get("documents", []) or []:
        try:
            result[int(item.get("index"))] = doc_types(item.get("docTypes", item.get("docType")))
            if titles is not None:
                titles[int(item.get("index"))] = str(item.get("tenGiay") or "")
        except (TypeError, ValueError, AttributeError):
            continue
    return result


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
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

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, titles=titles)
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
