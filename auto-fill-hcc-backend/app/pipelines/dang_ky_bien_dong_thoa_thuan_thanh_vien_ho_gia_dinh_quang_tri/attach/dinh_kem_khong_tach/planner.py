"""Đính kèm KHÔNG TÁCH cho đăng ký biến động theo thỏa thuận, bản án, xử lý tài sản thế chấp… trên cổng iGate Quảng Trị
(1.013980) — cài đặt tách tắt.

Bảng "Thành phần hồ sơ" ĐỔI THEO trường hợp giải quyết chọn ở hộp thoại: quy trình 19-ĐĐ-TC.CN-VPĐKĐĐ (xử lý tài sản thế
chấp, DOM file mapping) chỉ hiện MỘT dòng "(3) Một trong các văn bản sau: + Hợp đồng chuyển nhượng …" (mat-checkbox + số
lượng + loại bản "Bản sao" + "Chọn tệp tin" multiple, engine FE `attp-row`), còn lại qua "+ Thêm giấy tờ". Planner đọc bảng
thật extension gửi lên (``options.attachmentContext.components``: STT + tên dòng) và xếp vai từng dòng theo chữ:

  dòng Đơn Mẫu 18 / Giấy chứng nhận / bản vẽ tách hợp thửa / mảnh trích đo / văn bản đại diện  -> giấy cùng loại
  dòng còn lại (văn bản căn cứ: "Một trong các văn bản sau", "Văn bản thỏa thuận …", bản án …)  -> can_cu, Bản sao
  không có dòng tương ứng -> "+ Thêm giấy tờ" (theo file mapping: Đơn Mẫu 18 + Mẫu 18a, Giấy chứng nhận, văn bản cam kết
  về tài sản, giấy cam kết thành viên hộ, tờ khai thuế; căn cước, giấy khai sinh cũng đính để không bỏ tệp — điểm cần xác
  nhận 9). Modal không thêm được dòng thì FE đính chung dòng căn cứ (fallbackComponentName).

Cổng tick sẵn dòng → FE bỏ tick hết rồi chỉ tick dòng có tệp (``untickUnplannedRows``). Extension cũ không gửi bảng → dùng
bảng một dòng của quy trình 19 (DOM file mapping). KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào MỖI chỗ của các loại giấy nó
chứa (mỗi chỗ một lần); file gộp nhiều giấy giữ TÊN GỐC; giấy lạ đính dòng căn cứ giữ tên gốc để cán bộ soát.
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
_CAN_CU = "can_cu"
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"

Row = tuple[int, str, str]  # (STT 1-based, tên nguyên văn, tên fold)

# Bảng khi extension không gửi attachmentContext: DOM quy trình 19 (file mapping, sheet "Mapping" dòng 35) — FE khớp chuỗi
# con nên đầu câu là đủ.
_DEFAULT_ROWS = [
    "(3) Một trong các văn bản sau: + Hợp đồng chuyển nhượng quyền sử dụng đất, tài sản gắn liền với đất giữa người sử "
    "dụng đất, chủ sở hữu tài sản gắn liền với đất với người nhận chuyển nhượng",
]
# Vai của dòng theo chữ. Dòng căn cứ xét TRƯỚC (câu dài có thể nhắc "Giấy chứng nhận"); dòng không vai nào cũng là căn cứ.
_CAN_CU_ROW_KEYS = ("mot trong cac van ban", "van ban thoa thuan", "ban an", "van ban cho phep", "bien ban hoa giai",
                    "hop dong mua ban tai san cong", "quyet dinh giai quyet", "phan quyet")
_ROW_KEYS: dict[str, tuple[str, ...]] = {
    "don": ("mau so 18", "don dang ky bien dong"),
    "gcn": ("giay chung nhan da cap", "ban goc giay chung nhan"),
    "ban_ve": ("ban ve tach thua", "tach thua dat, hop thua dat"),
    "trich_do": ("manh trich do",),
    "authorization": ("van ban ve viec dai dien",),
}

# Loại giấy -> (tên dòng "+ Thêm giấy tờ" khi cổng không có dòng riêng, loại bản, tên tài liệu khi đính). Thứ tự khai = thứ
# tự đính trong cùng một chỗ (giấy căn cứ trước, giấy kèm theo sau).
_ROUTES: dict[str, tuple[str, str, str]] = {
    "can_cu": ("Văn bản căn cứ đăng ký biến động", _BAN_SAO, "Văn bản căn cứ đăng ký biến động"),
    "don": ("Đơn đăng ký biến động đất đai Mẫu số 18", _BAN_CHINH,
            "Đơn đăng ký biến động đất đai"),
    "gcn": ("Bản gốc Giấy chứng nhận đã cấp", _BAN_CHINH, "Bản gốc Giấy chứng nhận đã cấp"),
    "cam_ket": ("Văn bản cam kết về tài sản, xác nhận thành viên hộ gia đình", _BAN_CHINH,
                "Văn bản cam kết về tài sản, xác nhận thành viên hộ gia đình"),
    "ban_ve": ("Bản vẽ tách thửa đất, hợp thửa đất", _BAN_CHINH, "Bản vẽ tách thửa đất, hợp thửa đất"),
    "trich_do": ("Mảnh trích đo bản đồ địa chính thửa đất", _BAN_CHINH, "Mảnh trích đo bản đồ địa chính thửa đất"),
    "to_khai": ("Tờ khai thuế, lệ phí trước bạ", _BAN_CHINH, "Tờ khai thuế, lệ phí trước bạ"),
    "authorization": ("Văn bản về việc đại diện", _BAN_CHINH, "Văn bản về việc đại diện"),
    "identity": ("Căn cước công dân", _BAN_SAO, "Căn cước công dân"),
    "ho_tich": ("Giấy khai sinh", _BAN_SAO, "Giấy khai sinh"),
}
_RANK = {doc_type: rank for rank, doc_type in enumerate(_ROUTES)}
_ALLOWED = set(_ROUTES) | {_OTHER}
# Tên LLM hay trả lệch → loại của thủ tục này.
_SYNONYMS = {"thoa_thuan": _CAN_CU, "van_ban_thoa_thuan": _CAN_CU, "ban_an": _CAN_CU, "hop_dong": _CAN_CU,
             "don_dang_ky": "don", "to_khai_thue": "to_khai", "cccd": "identity", "khai_sinh": "ho_tich",
             "uy_quyen": "authorization", "giay_cam_ket": "cam_ket"}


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


def portal_rows(components: list[dict] | None) -> list[Row]:
    rows: list[Row] = []
    for component in components or []:
        if not isinstance(component, dict):
            continue
        try:
            index = int(component.get("index"))
        except (TypeError, ValueError):
            continue
        name = " ".join(str(component.get("componentName") or "").split())
        if index > 0 and name:
            rows.append((index, name, _fold(name)))
    return rows


def default_rows() -> list[Row]:
    return [(i + 1, name, _fold(name)) for i, name in enumerate(_DEFAULT_ROWS)]


def row_roles(rows: list[Row]) -> dict[str, Row]:
    """Vai -> dòng đầu tiên mang vai đó; dòng căn cứ là dòng có chữ văn bản căn cứ, không thì dòng đầu không vai nào."""
    roles: dict[str, Row] = {}
    unassigned: list[Row] = []
    for row in rows:
        if any(key in row[2] for key in _CAN_CU_ROW_KEYS):
            roles.setdefault(_CAN_CU, row)
            continue
        role = next((name for name, keys in _ROW_KEYS.items() if any(key in row[2] for key in keys)), None)
        if role:
            roles.setdefault(role, row)
        else:
            unassigned.append(row)
    if _CAN_CU not in roles and unassigned:
        roles[_CAN_CU] = unassigned[0]
    return roles


def target(doc_type: str, roles: dict[str, Row]) -> Row | str:
    """Dòng của cổng mang vai của loại giấy, không thì tên dòng tạo qua "+ Thêm giấy tờ". Giấy lạ → dòng căn cứ."""
    if doc_type == _OTHER:
        return roles.get(_CAN_CU) or "Giấy tờ khác"
    return roles.get(doc_type) or _ROUTES[doc_type][0]


def place_label(place: Row | str) -> str:
    return f"dòng {place[0]}" if isinstance(place, tuple) else f"Thêm giấy tờ '{place}'"


def attachment(file_index: int, file_name: str, place: Row | str, name: str, doc_type: str,
               fallback: Row | None) -> dict:
    loai_ban = _ROUTES[doc_type][1] if doc_type in _ROUTES else _BAN_SAO
    if isinstance(place, str):
        item = {
            "fileIndex": file_index,
            "fileName": file_name,
            "documentName": name,
            "componentName": place,
            "loaiBan": loai_ban,
            "quantity": 1,
            "target": "add-document-dialog",
            "needsAddComponent": True,
            "detectedType": doc_type,
        }
        if fallback:
            # Modal không tạo được dòng → FE đính chung dòng căn cứ của cổng thay vì bỏ tệp.
            item["fallbackComponentName"] = fallback[1]
        return item
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": place[1],
        "componentIndex": place[0],
        "loaiBan": loai_ban,
        "quantity": 1,
        "target": "attp-row",
        # Cổng tick sẵn dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def whole_file_items(file_index: int, file_name: str, types: list[str], roles: dict[str, Row],
                     fallback: Row | None) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI chỗ của các loại giấy trong tệp; tệp gộp nhiều giấy hoặc giấy lạ giữ TÊN GỐC."""
    known = [doc_type for doc_type in types if doc_type != _OTHER] or [_OTHER]
    places: dict[Row | str, str] = {}
    for doc_type in known:
        places.setdefault(target(doc_type, roles), doc_type)
    bundled = len(known) > 1
    items = [attachment(file_index, file_name, place,
                        file_name if bundled or doc_type == _OTHER else _ROUTES[doc_type][2], doc_type, fallback)
             for place, doc_type in places.items()]
    warnings = []
    if known == [_OTHER]:
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào "
                        f"{place_label(next(iter(places)))}; cán bộ kiểm tra lại.")
    elif len(places) > 1:
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào "
                        f"{', '.join(place_label(place) for place in places)}. Bật 'Có tách hồ sơ khi đính kèm' để mỗi "
                        "chỗ chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    out = []
    if _CAN_CU not in found:
        out.append("Không thấy văn bản căn cứ đăng ký biến động (văn bản thỏa thuận của thành viên hộ gia đình / vợ chồng, "
                   "bản án, quyết định, hợp đồng xử lý tài sản thế chấp …) trong giấy tờ tải lên — cán bộ bổ sung trước khi "
                   "nộp.")
    if "don" not in found:
        out.append("Không thấy Đơn đăng ký biến động Mẫu số 18 trong giấy tờ tải lên — cán bộ bổ sung trước khi nộp.")
    if "gcn" not in found:
        out.append("Không thấy bản gốc Giấy chứng nhận đã cấp trong giấy tờ tải lên — cán bộ kiểm tra lại.")
    return out


def _order(item: dict) -> tuple[int, int, int]:
    return item.get("componentIndex") or 999, _RANK.get(item["detectedType"], len(_RANK)), item["fileIndex"]


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    components: list[dict] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    live = portal_rows(components)
    rows = live or default_rows()
    roles = row_roles(rows)
    fallback = roles.get(_CAN_CU) or rows[0]
    types_by_file = {index: doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index, [])
        items, notes = whole_file_items(index, file_name, types, roles, fallback)
        attachments.extend(items)
        warnings.extend(notes)
        classified.append({"fileName": file_name, "docTypes": types,
                           "source": "llm" if index in types_by_file else "unknown",
                           "places": [item.get("componentIndex") or item["componentName"] for item in items]})
    if files:
        if not live:
            warnings.append("Không đọc được bảng thành phần hồ sơ trên cổng — tạm xếp theo bảng một dòng của quy trình xử "
                            "lý tài sản thế chấp; cán bộ kiểm tra lại dòng đính kèm.")
        warnings.extend(missing_warnings({doc_type for types in types_by_file.values() for doc_type in types}))
    # Dòng bảng theo STT trước, "Thêm giấy tờ" sau; trong một chỗ giấy căn cứ trước.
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
    components = ((options or {}).get("attachmentContext") or {}).get("components")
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

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, components, titles=titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [item["name"] for item in raw_files],
            "ocrDocuments": [item.get("name") for item in ocr_results if item.get("text")],
            "llmDocuments": [raw_files[item["index"]]["name"] for item in llm_documents],
            "portalRows": len(portal_rows(components)),
            "classified": classified,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
