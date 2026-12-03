"""Đính kèm KHÔNG TÁCH cho thành phần hồ sơ giao đất ở không đấu giá trên cổng iGate Quảng Trị (1.013962) — cài đặt
tách tắt.

Bảng MỘT dòng (mat-checkbox + radio "1 Bản chính / 1 Bản sao" + "Chọn tệp tin", engine FE `attp-row`; cổng tick sẵn,
mặc định "1 Bản chính") + nút "+ Thêm giấy tờ". Ánh xạ (ảnh ánh xạ + sheet "Mapping form trực tuyến" dòng 35–40 của người
dùng):

  dòng 1: Đơn theo Mẫu số 01                               -> don_de_nghi, Bản chính
  "+ Thêm giấy tờ": quyết định phê duyệt phương án bồi thường, hỗ trợ, tái định cư / giao đất (1 Bản sao — bản sao y),
                    trích lục bản đồ địa chính, chỉnh lý bản đồ địa chính, bản vẽ hoàn công cắm mốc phân lô, giấy chứng
                    minh đối tượng được giao đất, căn cước (1 Bản sao), giấy ủy quyền (1 Bản chính). Modal không thêm
                    được dòng thì FE đính chung dòng 1.

KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào MỖI chỗ của các loại giấy nó chứa (mỗi chỗ một lần); file gộp nhiều giấy giữ
TÊN GỐC. Giấy lạ đính dòng 1 giữ tên gốc để cán bộ soát.
"""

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
_DON_ROW = 1
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"

_ROWS: dict[int, str] = {
    1: "Đơn theo Mẫu số 01",
}

# Loại giấy -> (chỗ nhận, loại bản, tên tài liệu khi đính). Chỗ nhận: STT dòng, hoặc tên dòng tạo qua "+ Thêm giấy tờ".
_ROUTES: dict[str, tuple[int | str, str, str]] = {
    "don_de_nghi": (1, _BAN_CHINH, "Đơn đề nghị giao đất (Mẫu số 01)"),
    "quyet_dinh": ("Quyết định phê duyệt phương án bồi thường, hỗ trợ, tái định cư / giao đất", _BAN_SAO,
                   "Quyết định phê duyệt phương án bồi thường, hỗ trợ, tái định cư / giao đất"),
    "trich_luc": ("Trích lục bản đồ địa chính", _BAN_CHINH, "Trích lục bản đồ địa chính"),
    "chinh_ly": ("Chỉnh lý bản đồ địa chính", _BAN_CHINH, "Chỉnh lý bản đồ địa chính"),
    "ban_ve_cam_moc": ("Bản vẽ hoàn công cắm mốc phân lô", _BAN_CHINH, "Bản vẽ hoàn công cắm mốc phân lô"),
    "doi_tuong": ("Giấy tờ chứng minh đối tượng được giao đất ở", _BAN_SAO,
                  "Giấy tờ chứng minh đối tượng được giao đất ở"),
    "identity": ("Căn cước công dân", _BAN_SAO, "Căn cước công dân"),
    "authorization": ("Văn bản ủy quyền", _BAN_CHINH, "Văn bản ủy quyền"),
}
_ALLOWED = set(_ROUTES) | {_OTHER}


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
    return _ROUTES[doc_type][0] if doc_type in _ROUTES else _DON_ROW


def place_label(place: int | str) -> str:
    return f"dòng {place}" if isinstance(place, int) else f"Thêm giấy tờ '{place}'"


def attachment(file_index: int, file_name: str, place: int | str, name: str, doc_type: str) -> dict:
    loai_ban = _ROUTES[doc_type][1] if doc_type in _ROUTES else _BAN_CHINH
    if isinstance(place, str):
        return {
            "fileIndex": file_index,
            "fileName": file_name,
            "documentName": name,
            "componentName": place,
            "loaiBan": loai_ban,
            "quantity": 1,
            "target": "add-document-dialog",
            "needsAddComponent": True,
            # Modal không tạo được dòng → FE đính chung dòng 1 thay vì bỏ tệp.
            "fallbackComponentName": _ROWS[_DON_ROW],
            "detectedType": doc_type,
        }
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": _ROWS[place],
        "componentIndex": place,
        "loaiBan": loai_ban,
        "target": "attp-row",
        # Cổng tick sẵn dòng Đơn → FE bỏ tick trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def whole_file_items(file_index: int, file_name: str, types: list[str]) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI chỗ của các loại giấy trong tệp; tệp gộp nhiều giấy hoặc giấy lạ giữ TÊN GỐC."""
    known = [doc_type for doc_type in types if doc_type != _OTHER] or [_OTHER]
    places: dict[int | str, str] = {}
    for doc_type in known:
        places.setdefault(target(doc_type), doc_type)
    bundled = len(known) > 1
    items = [attachment(file_index, file_name, place,
                        file_name if bundled or doc_type == _OTHER else _ROUTES[doc_type][2], doc_type)
             for place, doc_type in places.items()]
    warnings = []
    if known == [_OTHER]:
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng {_DON_ROW} (Đơn theo "
                        "Mẫu số 01); cán bộ kiểm tra lại.")
    elif len(places) > 1:
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào "
                        f"{', '.join(place_label(place) for place in places)}. Bật 'Có tách hồ sơ khi đính kèm' để mỗi "
                        "chỗ chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    if "don_de_nghi" in found:
        return []
    return ["Không thấy Đơn đề nghị giao đất (Mẫu số 01, dòng 1) trong giấy tờ tải lên — cán bộ bổ sung trước khi nộp."]


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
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
    # Dòng bảng theo STT trước, "Thêm giấy tờ" sau.
    attachments.sort(key=lambda item: item.get("componentIndex") or 99)
    return attachments, warnings, classified


async def _classify_with_llm(documents: list[dict[str, Any]]) -> dict[int, list[str]]:
    if not documents:
        return {}
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": build_user_prompt(documents)}]
    raw = await client.chat(messages, max_tokens=900, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    result: dict[int, list[str]] = {}
    for item in parsed.get("documents", []) or []:
        try:
            result[int(item.get("index"))] = doc_types(item.get("docTypes", item.get("docType")))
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
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types)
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
