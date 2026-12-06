"""Đính kèm KHÔNG TÁCH cho 4 dòng thành phần hồ sơ trên cổng iGate Quảng Trị (đăng ký biến động chuyển mục đích sử dụng đất
không phải xin phép, 1.013992) — cài đặt tách tắt.

Bảng 4 dòng (checkbox + Số bản + Loại bản + "Chọn tệp tin", engine FE `attp-row`; cổng tick sẵn cả 4 dòng nên FE bỏ tick
hết rồi chỉ tick lại dòng có tệp). Ánh xạ thành phần hồ sơ (ảnh ánh xạ đính kèm hồ sơ mẫu ho-so-agribank.pdf + file mapping
Phần V):

  dòng 1: "(1) Đơn đăng ký biến động đất đai … theo Mẫu số 18 …"          -> don (1 Bản chính); Eform / Mus18.docx chỉ là
          mẫu trống, không đính
  dòng 2: "(2) Giấy chứng nhận đã cấp."                                   -> gcn (1 Bản sao)
  dòng 3: "(3) Mảnh trích đo bản đồ địa chính thửa đất …"                  -> survey (Bản sao); chỉ khi đo đạc lại, hồ sơ
          không có thì bỏ tích
  dòng 4: "(4) Văn bản về việc đại diện theo quy định của pháp luật về dân sự …" -> representation (Bản sao): giấy giới
          thiệu, giấy / hợp đồng ủy quyền, quyết định ủy quyền của tổ chức
  "+ Thêm giấy tờ": căn cước ("Căn cước công dân"), công văn đề nghị / văn bản ý kiến của UBND ("Văn bản liên quan đến
          chuyển mục đích sử dụng đất"), giấy chưa nhận diện ("Giấy tờ khác") — CHỈ khi tệp không vào dòng nào (tệp riêng);
          tệp gộp đã đính ở dòng 1–4 thì các giấy này "đã nằm trong file chung", không thêm dòng. Modal không thêm được dòng
          thì FE đính chung dòng 1.

KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào MỖI dòng của các loại giấy nó chứa (mỗi dòng một lần); file gộp nhiều giấy giữ
TÊN GỐC. Hồ sơ mẫu: ho-so-agribank.pdf 10 trang (Đơn tr.1, giấy giới thiệu tr.2, công văn đề nghị tr.3–4, công văn UBND phường
tr.5, trang trắng tr.6, Giấy chứng nhận tr.7–8, quyết định ủy quyền tr.9–10) → cùng một file vào dòng 1, 2, 4; dòng 3 bỏ tích.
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
_DON_ROW = 1
_GCN_ROW = 2
_TRICH_DO_ROW = 3
_DAI_DIEN_ROW = 4
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"
_CCCD = "Căn cước công dân"
_LIEN_QUAN = "Văn bản liên quan đến chuyển mục đích sử dụng đất"
_GIAY_TO_KHAC = "Giấy tờ khác"

# STT -> đoạn chữ của cột "Tên giấy tờ" (cổng ghi "(1)" … "(4)" trước tên).
_ROWS: dict[int, str] = {
    _DON_ROW: "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18",
    _GCN_ROW: "Giấy chứng nhận đã cấp",
    _TRICH_DO_ROW: "Mảnh trích đo bản đồ địa chính thửa đất",
    _DAI_DIEN_ROW: "Văn bản về việc đại diện theo quy định của pháp luật về dân sự",
}

# Loại giấy -> (chỗ nhận, loại bản, tên tài liệu khi đính). Chỗ nhận: STT dòng, hoặc tên dòng tạo qua "+ Thêm giấy tờ".
_ROUTES: dict[str, tuple[int | str, str, str]] = {
    "don": (_DON_ROW, _BAN_CHINH, "Đơn đăng ký biến động đất đai"),
    "gcn": (_GCN_ROW, _BAN_SAO, "Giấy chứng nhận đã cấp"),
    "survey": (_TRICH_DO_ROW, _BAN_SAO, "Mảnh trích đo bản đồ địa chính thửa đất"),
    "representation": (_DAI_DIEN_ROW, _BAN_SAO, "Văn bản về việc đại diện"),
    "identity": (_CCCD, _BAN_SAO, _CCCD),
    "related": (_LIEN_QUAN, _BAN_SAO, "Văn bản liên quan chuyển mục đích sử dụng đất"),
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
    return _ROUTES[doc_type][0] if doc_type in _ROUTES else _GIAY_TO_KHAC


def place_label(place: int | str) -> str:
    return f"dòng {place}" if isinstance(place, int) else f"Thêm giấy tờ '{place}'"


def attachment(file_index: int, file_name: str, place: int | str, name: str, doc_type: str) -> dict:
    loai_ban = _ROUTES[doc_type][1] if doc_type in _ROUTES else _BAN_SAO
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
            # Modal không tạo được dòng → FE đính chung dòng Đơn thay vì bỏ tệp; không đính vào dòng 3 / dòng 4 — căn cước,
            # công văn không phải mảnh trích đo hay văn bản đại diện.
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
        # Cổng tick sẵn cả 4 dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại (dòng 3 mảnh trích đo
        # chỉ khi đo đạc lại, dòng 4 chỉ khi nộp qua người đại diện).
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def whole_file_items(file_index: int, file_name: str, types: list[str]) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI dòng của các loại giấy trong tệp; căn cước / văn bản liên quan chỉ "+ Thêm giấy tờ" khi tệp không
    vào dòng nào. Tệp gộp nhiều giấy hoặc giấy lạ giữ TÊN GỐC."""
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
             for place, doc_type in sorted(places.items(), key=lambda pair: (isinstance(pair[0], str), str(pair[0])))]
    warnings = []
    if known == [_OTHER]:
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính qua '+ Thêm giấy tờ' (tên "
                        f"'{_GIAY_TO_KHAC}'); cán bộ kiểm tra lại.")
    elif len(places) > 1:
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào "
                        f"{', '.join(place_label(item.get('componentIndex') or item['componentName']) for item in items)}."
                        " Bật 'Có tách hồ sơ khi đính kèm' để mỗi chỗ chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    out = []
    if "don" not in found:
        out.append(f"Không thấy Đơn đăng ký biến động Mẫu số 18 (dòng {_DON_ROW}) — cán bộ bổ sung hoặc nhập qua Eform "
                   "trước khi nộp.")
    if "gcn" not in found:
        out.append(f"Không thấy Giấy chứng nhận đã cấp (dòng {_GCN_ROW}) — scan đủ các trang, kèm trang bổ sung / những "
                   "thay đổi sau khi cấp.")
    if "survey" not in found:
        out.append(f"Không có mảnh trích đo (dòng {_TRICH_DO_ROW}) — dòng này bỏ tích để không bị báo thiếu tệp; chỉ nộp "
                   "khi đề nghị đo đạc xác định lại kích thước, diện tích thửa đất.")
    if "representation" not in found:
        out.append(f"Không có văn bản về việc đại diện (dòng {_DAI_DIEN_ROW}) — dòng này bỏ tích; chủ hồ sơ là tổ chức "
                   "hoặc người khác nộp thay thì bổ sung giấy giới thiệu / giấy ủy quyền.")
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
