"""Đính kèm KHÔNG TÁCH cho 12 dòng thành phần hồ sơ trên cổng iGate Quảng Trị (1.014365) — cài đặt tách tắt.

Bảng 12 dòng quy trình 26-ĐĐ-TC.CN-VPĐKĐĐ (mat-checkbox + Số lượng + "Loại bản" + "Chọn tệp tin", engine FE `attp-row`;
cổng tick sẵn cả 12 dòng, mặc định "Bản chính"). Ánh xạ theo ảnh ánh xạ đính kèm của người dùng (mọi dòng "Bản chính"):

  dòng 1: Đơn đề nghị tách thửa đất, hợp thửa đất theo Mẫu số 21         -> don_tach_thua
  dòng 2: Bản vẽ tách thửa đất, hợp thửa đất lập theo Mẫu số 22          -> ban_ve
  dòng 3: Đơn đăng ký biến động … Mẫu số 18 (đứng tên bên nhận)           -> don_bien_dong
  dòng 4: Giấy chứng nhận đã cấp                                          -> gcn
  dòng 5: văn bản của cơ quan có thẩm quyền về tách, hợp thửa (nếu có)    -> van_ban_co_quan
  dòng 6: hợp đồng / văn bản chuyển đổi, chuyển nhượng, thừa kế, tặng cho -> hop_dong_chuyen_quyen
  dòng 7: hợp đồng bán, tặng cho … tài sản trên đất thuê trả tiền hằng năm -> hop_dong_dat_thue
  dòng 8: văn bản cho thuê, cho thuê lại QSDĐ trong dự án kết cấu hạ tầng  -> van_ban_cho_thue
  dòng 9: văn bản thỏa thuận cấp chung một Giấy chứng nhận                -> thoa_thuan_cap_chung
  dòng 10: văn bản người sử dụng đất đồng ý cho chủ sở hữu tài sản        -> dong_y_chu_tai_san
  dòng 11: văn bản của bên nhận thế chấp đồng ý                           -> dong_y_the_chap
  dòng 12: văn bản về việc đại diện                                       -> authorization
  Bảng kê thành phần hồ sơ (tệp riêng): đính chung dòng 1 — không dùng "Thêm giấy tờ", không bỏ tệp.
  "+ Thêm giấy tờ": chỉ căn cước nằm trong tệp riêng (tệp không vào dòng nào); modal không thêm được dòng thì FE đính chung
  dòng 1.

Dòng không có tệp bỏ tick (``untickUnplannedRows``). KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào MỖI dòng của các loại giấy nó
chứa (mỗi dòng một lần); file gộp nhiều giấy giữ TÊN GỐC; giấy lạ đính dòng 1 giữ tên gốc để cán bộ soát.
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
BANG_KE = "bang_ke"
_DON_ROW = 1
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"

# Chuỗi FE khớp dòng (substring đã fold của cột "Tên giấy tờ"); FE xét dòng đúng STT trước rồi mới dò chữ.
_ROWS: dict[int, str] = {
    1: "Đơn đề nghị tách thửa đất, hợp thửa đất theo Mẫu số 21",
    2: "Bản vẽ tách thửa đất, hợp thửa đất lập theo Mẫu số 22",
    3: "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18",
    4: "Giấy chứng nhận đã cấp",
    5: "Các văn bản của cơ quan có thẩm quyền có thể hiện nội dung tách thửa đất, hợp thửa đất",
    6: "Hợp đồng hoặc văn bản về việc chuyển quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất",
    7: "Hợp đồng hoặc văn bản về việc bán hoặc tặng cho hoặc để thừa kế hoặc góp vốn bằng tài sản gắn liền với đất",
    8: "Văn bản về việc cho thuê, cho thuê lại quyền sử dụng đất",
    9: "Văn bản thỏa thuận về việc cấp chung một Giấy chứng nhận",
    10: "Văn bản của người sử dụng đất đồng ý cho chủ sở hữu tài sản gắn liền với đất",
    11: "Văn bản của bên nhận thế chấp về việc đồng ý cho bên thế chấp",
    12: "Văn bản về việc đại diện theo quy định của pháp luật về dân sự",
}

# Loại giấy -> (chỗ nhận, loại bản, tên tài liệu khi đính). Chỗ nhận: STT dòng, hoặc tên dòng tạo qua "+ Thêm giấy tờ".
_ROUTES: dict[str, tuple[int | str, str, str]] = {
    "don_tach_thua": (1, _BAN_CHINH, "Đơn đề nghị tách thửa đất, hợp thửa đất"),
    "ban_ve": (2, _BAN_CHINH, "Bản vẽ tách thửa đất, hợp thửa đất"),
    "don_bien_dong": (3, _BAN_CHINH, "Đơn đăng ký biến động đất đai"),
    "gcn": (4, _BAN_CHINH, "Giấy chứng nhận đã cấp"),
    "van_ban_co_quan": (5, _BAN_CHINH, "Văn bản cơ quan thẩm quyền về tách, hợp thửa"),
    "hop_dong_chuyen_quyen": (6, _BAN_CHINH, "Hợp đồng chuyển quyền sử dụng đất"),
    "hop_dong_dat_thue": (7, _BAN_CHINH, "Hợp đồng về tài sản trên đất thuê hằng năm"),
    "van_ban_cho_thue": (8, _BAN_CHINH, "Văn bản cho thuê, cho thuê lại đất"),
    "thoa_thuan_cap_chung": (9, _BAN_CHINH, "Văn bản thỏa thuận cấp chung Giấy chứng nhận"),
    "dong_y_chu_tai_san": (10, _BAN_CHINH, "Văn bản đồng ý của người sử dụng đất"),
    "dong_y_the_chap": (11, _BAN_CHINH, "Văn bản đồng ý của bên nhận thế chấp"),
    "authorization": (12, _BAN_CHINH, "Văn bản về việc đại diện"),
    "identity": ("Căn cước công dân", _BAN_SAO, "Căn cước công dân"),
}
_RANK = {doc_type: rank for rank, doc_type in enumerate(_ROUTES)}
_ALLOWED = set(_ROUTES) | {BANG_KE, _OTHER}
# Tên LLM hay trả lệch → loại của thủ tục này.
_SYNONYMS = {"don": "don_tach_thua", "don_mau_21": "don_tach_thua", "ban_ve_tach_thua": "ban_ve",
             "don_mau_18": "don_bien_dong", "hop_dong": "hop_dong_chuyen_quyen",
             "hop_dong_chuyen_nhuong": "hop_dong_chuyen_quyen", "cccd": "identity", "uy_quyen": "authorization",
             "danh_muc": BANG_KE, "bia": BANG_KE}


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
    folded = _fold(str(value or "")).replace(" ", "_")
    folded = _SYNONYMS.get(folded, folded)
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
            # Modal không tạo được dòng → FE đính chung dòng 1 (Đơn Mẫu 21) thay vì bỏ tệp.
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
        # Cổng tick sẵn cả 12 dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def whole_file_items(file_index: int, file_name: str, types: list[str]) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI dòng của các loại giấy trong tệp; căn cước chỉ "+ Thêm giấy tờ" khi tệp không vào dòng nào. Tệp
    gộp nhiều giấy giữ TÊN GỐC; tệp chỉ có bảng kê thành phần hồ sơ đính chung dòng Đơn."""
    if types and all(doc_type == BANG_KE for doc_type in types):
        # Bảng kê thành phần hồ sơ không có dòng riêng → đính chung dòng Đơn, không bỏ tệp người dân đưa.
        return [attachment(file_index, file_name, _DON_ROW, "Bảng kê thành phần hồ sơ", BANG_KE)], [
            f"'{file_name}' là bảng kê thành phần hồ sơ — đính chung dòng {_DON_ROW} (Đơn Mẫu số 21); cán bộ bỏ nếu "
            "không cần."]
    known = [doc_type for doc_type in types if doc_type not in (_OTHER, BANG_KE)] or [_OTHER]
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
                        "21); cán bộ kiểm tra lại.")
    elif len(places) > 1:
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào "
                        f"{', '.join(place_label(place) for place in places)}. Bật 'Có tách hồ sơ khi đính kèm' để mỗi "
                        "chỗ chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    out = []
    for doc_type, text in (
        ("don_tach_thua", "Đơn đề nghị tách thửa đất, hợp thửa đất Mẫu số 21 (dòng 1)"),
        ("ban_ve", "Bản vẽ tách thửa đất, hợp thửa đất Mẫu số 22 (dòng 2)"),
        ("don_bien_dong", "Đơn đăng ký biến động Mẫu số 18 của bên nhận chuyển quyền (dòng 3)"),
        ("gcn", "Giấy chứng nhận đã cấp (dòng 4)"),
        ("hop_dong_chuyen_quyen", "hợp đồng / văn bản chuyển quyền sử dụng đất (dòng 6)"),
    ):
        if doc_type not in found:
            out.append(f"Không thấy {text} trong giấy tờ tải lên — cán bộ bổ sung trước khi nộp.")
    return out


def _order(item: dict) -> tuple[int, int, int]:
    return item.get("componentIndex") or 99, _RANK.get(item["detectedType"], len(_RANK)), item["fileIndex"]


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
    # Dòng bảng theo STT trước, "Thêm giấy tờ" sau.
    attachments.sort(key=_order)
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
