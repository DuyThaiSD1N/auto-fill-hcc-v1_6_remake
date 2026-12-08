"""Đính kèm KHÔNG TÁCH cho cấp đổi Giấy chứng nhận do đo đạc lại (iGate Quảng Trị, 1.117058) — cài đặt tách tắt.

Bảng 2 dòng (checkbox + Số lượng + Loại bản + "Chọn tệp tin", engine FE `attp-row`; cổng tick sẵn cả 2 dòng nên FE bỏ tick
hết rồi chỉ tick lại dòng có tệp). Ánh xạ thành phần hồ sơ (ảnh ánh xạ đính kèm + sheet "Ánh xạ đính kèm" của file
Mapping_CapDoiGCN_DoDacLai_Mau16_NhamDacDat_DVC_QuangTri_KV6):

  dòng 1: "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 16 …"  -> don (1 Bản chính): một tệp chung
          đơn + hướng dẫn kê khai + Bảng 16a, không tách; Eform / "Mẫu đơn số 16 PL V.docx" là mẫu trống, không đính
  dòng 2: "Mảnh trích đo bản đồ địa chính thửa đất …"                               -> survey (1 Bản chính)
  "+ Thêm giấy tờ": "Bản gốc Giấy chứng nhận đã cấp" (Bản chính; cổng không có dòng Giấy chứng nhận nhưng Đơn mục IV(1)
          kê khai), bản phô tô căn cước (Bản sao), văn bản ủy quyền (Bản chính) — CHỈ khi tệp không vào dòng nào (tệp
          riêng); tệp gộp đã đính ở dòng 1/2 thì các giấy này "đã nằm trong file chung". Modal không thêm được dòng thì FE
          đính chung dòng 1.

KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào MỖI dòng của các loại giấy nó chứa (mỗi dòng một lần); file gộp nhiều giấy giữ
TÊN GỐC. Giấy lạ đính dòng 1 (Đơn) giữ tên gốc để cán bộ soát. "Lấy giấy tờ từ kho" không dùng.
"""

import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import representative_excerpt
from app.pipelines.cap_doi_gcn_quyen_su_dung_dat_quang_tri.attach.dinh_kem_khong_tach.planner import _name_others
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import _LLM_TEXT_MAX_CHARS, _ocr_for_classify
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_OTHER = "other"
_DON_ROW = 1
_SURVEY_ROW = 2
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"
GCN = "Bản gốc Giấy chứng nhận đã cấp"
_CCCD = "Bản phô tô căn cước công dân"

# STT -> đoạn chữ của cột "Tên giấy tờ" trên cổng.
_ROWS: dict[int, str] = {
    _DON_ROW: "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 16",
    _SURVEY_ROW: "Mảnh trích đo bản đồ địa chính thửa đất",
}

# Loại giấy -> (chỗ nhận, loại bản, tên tài liệu khi đính). Chỗ nhận: STT dòng, hoặc tên dòng tạo qua "+ Thêm giấy tờ".
_ROUTES: dict[str, tuple[int | str, str, str]] = {
    "don": (_DON_ROW, _BAN_CHINH, "Đơn đăng ký biến động đất đai"),
    "survey": (_SURVEY_ROW, _BAN_CHINH, "Mảnh trích đo bản đồ địa chính thửa đất"),
    "gcn": (GCN, _BAN_CHINH, GCN),
    "identity": (_CCCD, _BAN_SAO, _CCCD),
    "authorization": ("Văn bản ủy quyền", _BAN_CHINH, "Văn bản ủy quyền"),
}
_ALLOWED = set(_ROUTES) | {_OTHER}

# LLM đôi khi trả tên dài / tên của thủ tục khác.
_SYNONYMS = {
    "don_bien_dong": "don", "don_dang_ky_bien_dong": "don", "mau_16": "don", "bang_16a": "don",
    "manh_trich_do": "survey", "trich_do": "survey", "trich_luc": "survey",
    "giay_chung_nhan": "gcn", "so_do": "gcn",
    "cccd": "identity", "can_cuoc": "identity", "cmnd": "identity",
    "uy_quyen": "authorization", "giay_uy_quyen": "authorization",
}


def normalize_doc_type(value: Any) -> str:
    folded = _fold(str(value or "")).replace(" ", "_")
    direct = next((doc_type for doc_type in _ALLOWED if folded == _fold(doc_type)), None)
    return direct or next((doc_type for alias, doc_type in _SYNONYMS.items() if folded == _fold(alias)), _OTHER)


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
            # Modal không tạo được dòng → FE đính chung dòng Đơn thay vì bỏ tệp.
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
        "quantity": 1,
        "target": "attp-row",
        # Cổng tick sẵn cả 2 dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def whole_file_items(file_index: int, file_name: str, types: list[str]) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI dòng của các loại giấy trong tệp; giấy ngoài 2 dòng chỉ "+ Thêm giấy tờ" khi tệp không vào
    dòng nào. Tệp gộp nhiều giấy hoặc giấy lạ giữ TÊN GỐC."""
    known = [doc_type for doc_type in types if doc_type != _OTHER] or [_OTHER]
    places: dict[int | str, str] = {}
    for doc_type in known:
        place = target(doc_type)
        if isinstance(place, int):
            places.setdefault(place, doc_type)
    if not places:
        for doc_type in known:
            places.setdefault(target(doc_type), doc_type)
    bundled = len(known) > 1
    items = [attachment(file_index, file_name, place,
                        file_name if bundled or doc_type == _OTHER else _ROUTES[doc_type][2], doc_type)
             for place, doc_type in places.items()]
    warnings = []
    if known == [_OTHER]:
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng {_DON_ROW} (Đơn Mẫu số "
                        "16); cán bộ kiểm tra lại.")
    elif len(places) > 1:
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào "
                        f"{', '.join(place_label(place) for place in places)}. Bật 'Có tách hồ sơ khi đính kèm' để mỗi "
                        "chỗ chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    out = []
    if "don" not in found:
        out.append(f"Không thấy Đơn đăng ký biến động Mẫu số 16 (dòng {_DON_ROW}) — cán bộ bổ sung (kèm Bảng 16a) trước khi "
                   "nộp.")
    if "survey" not in found:
        out.append(f"Không thấy Mảnh trích đo bản đồ địa chính thửa đất (dòng {_SURVEY_ROW}) — thủ tục cấp đổi do đo đạc lại "
                   "cần mảnh trích đo; cán bộ bổ sung trước khi nộp.")
    if "gcn" not in found:
        out.append(f"Không thấy bản gốc Giấy chứng nhận đã cấp — Đơn mục IV kê khai Giấy chứng nhận; scan đủ các trang rồi "
                   f"đính qua '+ Thêm giấy tờ' (tên '{GCN}', Bản chính).")
    return out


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
    attachments.sort(key=lambda item: item.get("componentIndex") or 99)
    _name_others(attachments, titles or {})
    return attachments, warnings, classified


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, list[str]]:
    if not documents:
        return {}
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": build_user_prompt(documents)}]
    raw = await client.chat(messages, max_tokens=900, enable_thinking=settings.agent_reasoning)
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
