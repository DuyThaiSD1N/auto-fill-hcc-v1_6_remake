"""Đính kèm KHÔNG TÁCH cho 1.115148 trên cổng iGate Quảng Trị — cài đặt tách tắt.

Bảng 2 dòng (mat-checkbox + mat-select loại bản + "Chọn tệp tin", engine FE `attp-row`; cổng tick sẵn CẢ HAI dòng và cả
hai đều bắt buộc nên KHÔNG bỏ tick dòng nào, không đổi loại bản mặc định của cổng). Ánh xạ thành phần hồ sơ (ảnh ánh xạ):

  dòng 1 : "Văn bản đề nghị tính hoặc tính lại tiền sử dụng đất" -> van_ban_de_nghi (Đơn + bản cam kết), cùng Giấy chứng
           nhận, CCCD, giấy ủy quyền, quyết định, giấy lạ (bảng không có dòng riêng cho các giấy này)
  dòng 2 : "Thông báo nộp tiền sử dụng đất hoặc thông báo điều chỉnh…"  -> thong_bao_nop_tien (thiếu thì cảnh báo: bắt buộc)
  "+ Thêm giấy tờ": "Biên lai đã nộp tiền vào Ngân sách nhà nước"        -> chung_tu_nop_tien (modal lỗi → đính dòng 1)

KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào mỗi chỗ của các loại giấy nó chứa (file Đơn + cam kết + Giấy chứng nhận → dòng 1
một lần; file có cả thông báo nộp tiền thì đính thêm ở dòng 2 cho dòng bắt buộc có tệp). Loại giấy và prompt phân loại
dùng chung với bản Lâm Đồng / Khánh Hòa.
"""

import re
import time
from typing import Any

from app.config import settings
from app.pipelines._shared.documents import representative_excerpt
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import _LLM_TEXT_MAX_CHARS, _ocr_for_classify
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_lam_dong.attach.dinh_kem_khong_tach.planner import _doc_types
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_OTHER = "other"
_VAN_BAN = "van_ban_de_nghi"
_THONG_BAO = "thong_bao_nop_tien"

_ROWS: dict[int, str] = {
    1: "Văn bản đề nghị tính hoặc tính lại tiền sử dụng đất",
    2: "Thông báo nộp tiền sử dụng đất hoặc thông báo điều chỉnh",
}
BIEN_LAI = "Biên lai đã nộp tiền vào Ngân sách nhà nước"

# Loại giấy -> (chỗ nhận: số dòng hoặc tên dòng tạo qua "+ Thêm giấy tờ", tên tài liệu khi đính). Loại vắng → dòng 1.
_ROUTES: dict[str, tuple[int | str, str]] = {
    _VAN_BAN: (1, "Văn bản đề nghị tính lại tiền sử dụng đất"),
    "gcn": (1, "Giấy chứng nhận quyền sử dụng đất"),
    "identity": (1, "Căn cước công dân"),
    "authorization": (1, "Văn bản ủy quyền"),
    "quyet_dinh": (1, "Quyết định giao đất, chuyển mục đích"),
    "don_gpxd": (1, "Đơn đề nghị cấp giấy phép xây dựng"),
    _THONG_BAO: (2, "Thông báo nộp tiền sử dụng đất"),
    "chung_tu_nop_tien": (BIEN_LAI, BIEN_LAI),
}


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



def target(doc_type: str) -> int | str:
    return _ROUTES[doc_type][0] if doc_type in _ROUTES else 1


def document_name(doc_type: str) -> str:
    return _ROUTES[doc_type][1] if doc_type in _ROUTES else ""


def place_label(place: int | str) -> str:
    return f"dòng {place}" if isinstance(place, int) else f"Thêm giấy tờ '{place}'"


def attachment(file_index: int, file_name: str, place: int | str, name: str, doc_type: str) -> dict:
    if isinstance(place, str):
        return {"fileIndex": file_index, "fileName": file_name, "documentName": name, "componentName": place,
                "loaiBan": "Bản chính", "quantity": 1, "target": "add-document-dialog", "needsAddComponent": True,
                # Modal không tạo được dòng → FE đính chung dòng 1 thay vì bỏ tệp.
                "fallbackComponentName": _ROWS[1], "detectedType": doc_type}
    return {"fileIndex": file_index, "fileName": file_name, "documentName": name, "componentName": _ROWS[place],
            "componentIndex": place, "target": "attp-row", "needsAddComponent": False, "detectedType": doc_type}


def whole_file_items(file_index: int, file_name: str, doc_types: list[str]) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI chỗ của các loại giấy trong tệp; tệp gộp nhiều giấy hoặc giấy lạ giữ TÊN GỐC."""
    known = [doc_type for doc_type in doc_types if doc_type != _OTHER] or [_OTHER]
    places: dict[int | str, str] = {}
    for doc_type in known:
        places.setdefault(target(doc_type), doc_type)
    bundled = len(known) > 1
    items = [attachment(file_index, file_name, place, file_name if bundled or doc_type == _OTHER
                        else document_name(doc_type), doc_type) for place, doc_type in places.items()]
    warnings = []
    if known == [_OTHER]:
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng 1; cán bộ kiểm tra lại.")
    elif bundled:
        names = ", ".join(document_name(doc_type) for doc_type in known)
        where = ", ".join(place_label(place) for place in places)
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ ({names}) — đính nguyên file vào {where}.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    out = []
    if _VAN_BAN not in found:
        out.append("Không thấy Văn bản / Đơn đề nghị tính lại tiền sử dụng đất (dòng 1) trong giấy tờ tải lên.")
    if _THONG_BAO not in found:
        out.append("Dòng 2 'Thông báo nộp tiền sử dụng đất' là thành phần bắt buộc nhưng hồ sơ chưa có — bổ sung thông "
                   "báo nộp tiền (hoặc thông báo điều chỉnh) trước khi bấm Tiếp tục.")
    return out


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    types_by_file = {index: _doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        doc_types = types_by_file.get(index, [])
        items, notes = whole_file_items(index, file_name, doc_types)
        attachments.extend(items)
        warnings.extend(notes)
        classified.append({"fileName": file_name, "docTypes": doc_types,
                           "source": "llm" if index in types_by_file else "unknown",
                           "places": [item.get("componentIndex") or item["componentName"] for item in items]})
    if files:
        warnings.extend(missing_warnings({doc_type for types in types_by_file.values() for doc_type in types}))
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
            result[int(item.get("index"))] = _doc_types(item.get("docTypes", item.get("docType")))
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
