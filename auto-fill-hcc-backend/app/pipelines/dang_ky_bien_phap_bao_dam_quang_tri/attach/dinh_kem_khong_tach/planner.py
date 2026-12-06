"""Đính kèm KHÔNG TÁCH cho 20 dòng thành phần hồ sơ trên cổng iGate Quảng Trị (1.011441) — cài đặt tách tắt.

Bảng 20 dòng (mat-checkbox + số lượng + "Loại bản" + "Chọn tệp tin", engine FE `attp-row`; cổng tick sẵn cả 20 dòng nên FE
bỏ tick hết rồi chỉ tick lại dòng có tệp). Ánh xạ thành phần hồ sơ (hai ảnh ánh xạ của người dùng):

  dòng 1 : "Giấy tờ quy định tại khoản 1 và khoản 2 Điều 27 Nghị định số 99/2022/NĐ-CP" (Bản chính)
           -> phieu_yeu_cau (khoản 1) + hop_dong_the_chap (khoản 2) + bien_ban_dinh_gia
  dòng 5 : Phiếu yêu cầu đăng ký biện pháp bảo đảm Mẫu số 01a (Bản chính)       -> phieu_yeu_cau
  dòng 7 : Giấy chứng nhận đối với quyền sử dụng đất (bản gốc) (Bản chính)      -> gcn
  dòng 9 : Hợp đồng bảo đảm hoặc hợp đồng bảo đảm có công chứng (Bản sao)       -> hop_dong_the_chap
  dòng 13: (i) thực hiện thông qua người đại diện (Bản chính)                   -> authorization
  Dòng 2–4, 6, 8, 10–12, 14–20 (dự án đầu tư, tài sản hình thành trong tương lai, công trình xây dựng, miễn phí…) không
  áp dụng → không khai. Dòng 3, 4, 6 trùng chữ dòng 1; dòng 10 chứa chữ dòng 7 → FE thử STT trước nên vẫn vào đúng dòng.
  CCCD không có dòng → "+ Thêm giấy tờ" (1 Bản sao), modal không thêm được thì FE đính chung dòng 5.

KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào MỖI dòng của các loại giấy nó chứa, mỗi dòng một lần (ảnh ánh xạ: file 20 trang
gộp Phiếu + hợp đồng + lời chứng + biên bản định giá + Giấy chứng nhận → dòng 1, 5, 7, 9). File gộp giữ TÊN GỐC.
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
_PHIEU_ROW = 5
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"

# STT -> (đoạn chữ cột "Tên giấy tờ", loại bản của dòng).
_ROWS: dict[int, tuple[str, str]] = {
    1: ("Giấy tờ quy định tại khoản 1 và khoản 2 Điều 27 Nghị định số 99/2022/NĐ-CP", _BAN_CHINH),
    5: ("Phiếu yêu cầu đăng ký biện pháp bảo đảm bằng quyền sử dụng đất", _BAN_CHINH),
    7: ("Giấy chứng nhận đối với quyền sử dụng đất (bản gốc)", _BAN_CHINH),
    9: ("Hợp đồng bảo đảm hoặc hợp đồng bảo đảm có công chứng", _BAN_SAO),
    13: ("Trường hợp thực hiện thông qua người đại diện", _BAN_CHINH),
}

# Loại giấy -> (các chỗ nhận, tên tài liệu khi đính). Chỗ nhận: STT dòng, hoặc tên dòng tạo qua "+ Thêm giấy tờ".
_ROUTES: dict[str, tuple[tuple[int | str, ...], str]] = {
    "phieu_yeu_cau": ((_PHIEU_ROW, 1), "Phiếu yêu cầu đăng ký biện pháp bảo đảm"),
    "hop_dong_the_chap": ((9, 1), "Hợp đồng thế chấp quyền sử dụng đất"),
    "bien_ban_dinh_gia": ((1,), "Biên bản xác định giá trị tài sản bảo đảm"),
    "gcn": ((7,), "Giấy chứng nhận quyền sử dụng đất"),
    "authorization": ((13,), "Văn bản đại diện, ủy quyền"),
    "identity": (("Căn cước công dân",), "Căn cước công dân"),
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


def targets(doc_type: str) -> tuple[int | str, ...]:
    return _ROUTES[doc_type][0] if doc_type in _ROUTES else (_PHIEU_ROW,)


def place_label(place: int | str) -> str:
    return f"dòng {place}" if isinstance(place, int) else f"Thêm giấy tờ '{place}'"


def attachment(file_index: int, file_name: str, place: int | str, name: str, doc_type: str) -> dict:
    if isinstance(place, str):
        return {
            "fileIndex": file_index,
            "fileName": file_name,
            "documentName": name,
            "componentName": place,
            "loaiBan": _BAN_SAO,
            "quantity": 1,
            "target": "add-document-dialog",
            "needsAddComponent": True,
            # Modal không tạo được dòng → FE đính chung dòng Phiếu yêu cầu thay vì bỏ tệp.
            "fallbackComponentName": _ROWS[_PHIEU_ROW][0],
            "detectedType": doc_type,
        }
    row_name, loai_ban = _ROWS[place]
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": row_name,
        "componentIndex": place,
        "loaiBan": loai_ban,
        "target": "attp-row",
        # Cổng tick sẵn cả 20 dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def whole_file_items(file_index: int, file_name: str, types: list[str]) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI chỗ của các loại giấy trong tệp; tệp gộp nhiều giấy hoặc giấy lạ giữ TÊN GỐC."""
    known = [doc_type for doc_type in types if doc_type != _OTHER] or [_OTHER]
    places: dict[int | str, str] = {}
    for doc_type in known:
        for place in targets(doc_type):
            places.setdefault(place, doc_type)
    bundled = len(known) > 1
    items = [attachment(file_index, file_name, place,
                        file_name if bundled or doc_type == _OTHER else _ROUTES[doc_type][1], doc_type)
             for place, doc_type in places.items()]
    warnings = []
    if known == [_OTHER]:
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng {_PHIEU_ROW} (Phiếu yêu "
                        "cầu); cán bộ kiểm tra lại.")
    elif bundled:
        rows = sorted((p for p in places if isinstance(p, int)))
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào dòng {', '.join(map(str, rows))}. Bật 'Có "
                        "tách hồ sơ khi đính kèm' để mỗi dòng chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    out = []
    if "phieu_yeu_cau" not in found:
        out.append("Không thấy Phiếu yêu cầu đăng ký Mẫu số 01a (dòng 5) — cán bộ bổ sung trước khi nộp.")
    if "hop_dong_the_chap" not in found:
        out.append("Không thấy hợp đồng thế chấp / hợp đồng bảo đảm (dòng 9) — cán bộ kiểm tra.")
    if "gcn" not in found:
        out.append("Không thấy Giấy chứng nhận quyền sử dụng đất (bản gốc, dòng 7) — cán bộ kiểm tra.")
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
    attachments.sort(key=lambda item: (item.get("componentIndex") or 99, item["fileIndex"]))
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
