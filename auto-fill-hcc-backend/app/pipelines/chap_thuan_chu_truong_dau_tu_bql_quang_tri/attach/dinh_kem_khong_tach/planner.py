"""Đính kèm KHÔNG TÁCH cho chấp thuận chủ trương đầu tư thuộc thẩm quyền của Ban quản lý trên cổng iGate Quảng Trị
(1.009748) — cài đặt tách tắt.

Bảng 10 dòng của quy trình 11/KKT (mat-checkbox + loại bản + "Chọn tệp tin" multiple, engine FE `attp-row`; cổng tick sẵn cả 10
dòng). Planner đọc bảng thật extension gửi lên (``options.attachmentContext.components``) và xếp VAI từng dòng theo chữ; extension
cũ không gửi bảng → bảng 10 dòng theo ảnh ánh xạ của người dùng (Trường hợp 1, nhà đầu tư tự nộp):

  dòng 1: Nội dung giải trình về công nghệ …                    -> giai_trinh_cong_nghe                      — Bản chính
  dòng 2: Đề xuất dự án đầu tư (cơ quan có thẩm quyền lập, I.1.2) -> de_xuat_co_quan (TH2)                   — Bản chính
  dòng 3: Hồ sơ … do cơ quan nhà nước lập: Tờ trình …            -> to_trinh (TH2) + giải trình công nghệ của hồ sơ
                                                                    cơ quan nhà nước lập (đính kèm chung)    — Bản chính
  dòng 4: Hợp đồng BCC                                           -> hop_dong_bcc
  dòng 5: Văn bản đề nghị thực hiện dự án đầu tư …               -> van_ban_de_nghi + bìa – danh mục (đính kèm chung) +
                                                                    giấy ủy quyền                           — Bản chính
  dòng 6: … bản sao giấy tờ về quyền sử dụng đất …              -> quyen_su_dung_dat (bản kê + GCN một tệp)  — Bản sao
  dòng 7: Tài liệu chứng minh năng lực tài chính …              -> nang_luc_tai_chinh                        — Bản sao
  dòng 8: Tài liệu khác liên quan đến dự án đầu tư …            -> van_ban_du_an, hop_dong_chuyen_nhuong, giấy lạ — Bản sao
  dòng 9: Tài liệu về tư cách pháp lý của nhà đầu tư             -> identity, tu_cach_phap_ly                — Bản sao
  dòng 10: Đề xuất dự án đầu tư (nhà đầu tư đề xuất, I.1.3)       -> de_xuat, bao_cao_tinh_hinh               — Bản chính

Dòng không có tệp bỏ tick (``untickUnplannedRows``). Trong một dòng giấy chính trước giấy đính chung. KHÔNG TÁCH: mỗi file
đính NGUYÊN KHỐI vào MỖI dòng của các loại giấy nó chứa (mỗi dòng một lần); file gộp nhiều giấy giữ TÊN GỐC.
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
_DANH_MUC = "danh_muc"
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"

Row = tuple[int, str, str]  # (STT 1-based, tên nguyên văn, chữ đã fold + bỏ dấu câu)

# Bảng khi extension không gửi attachmentContext: 10 dòng theo ảnh ánh xạ (cột "Tên giấy tờ", đầu câu — FE khớp chuỗi con).
DEFAULT_ROWS = [
    "Nội dung giải trình về công nghệ sử dụng trong dự án đầu tư đối với dự án thuộc diện thẩm định, lấy ý kiến về công "
    "nghệ theo quy định của pháp luật về chuyển giao công nghệ",
    "Đề xuất dự án đầu tư gồm các nội dung chủ yếu sau: mục tiêu, quy mô đầu tư, vốn đầu tư",
    "Hồ sơ đề nghị chấp thuận chủ trương đầu tư dự án đầu tư do cơ quan nhà nước có thẩm quyền lập bao gồm",
    "Hợp đồng BCC đối với dự án đầu tư theo hình thức hợp đồng BCC",
    "Văn bản đề nghị thực hiện dự án đầu tư, gồm cả cam kết chịu mọi chi phí, rủi ro nếu dự án không được chấp thuận",
    "Trường hợp dự án đầu tư không đề nghị Nhà nước giao đất, cho thuê đất, cho phép chuyển mục đích sử dụng đất thì nộp "
    "bản sao giấy tờ về quyền sử dụng đất",
    "Tài liệu chứng minh năng lực tài chính của nhà đầu tư",
    "Tài liệu khác liên quan đến dự án đầu tư, yêu cầu về điều kiện, năng lực của nhà đầu tư",
    "Tài liệu về tư cách pháp lý của nhà đầu tư",
    "Đề xuất dự án đầu tư gồm các nội dung chủ yếu sau: nhà đầu tư hoặc hình thức lựa chọn nhà đầu tư",
]

# Vai của dòng theo chữ. XÉT THEO THỨ TỰ: dòng Tờ trình mở đầu bằng "Hồ sơ … do cơ quan nhà nước lập" (có thể kể cả Đề xuất),
# Đề xuất của nhà đầu tư nêu "nhà đầu tư hoặc hình thức lựa chọn nhà đầu tư", dòng quyền sử dụng đất có cụm "tài liệu khác
# xác định quyền sử dụng địa điểm" nên đứng trước dòng "Tài liệu khác".
_ROW_KEYS: list[tuple[str, tuple[str, ...]]] = [
    ("giai_trinh_cong_nghe", ("giai trinh ve cong nghe",)),
    ("to_trinh", ("to trinh", "do co quan nha nuoc co tham quyen lap bao gom")),
    ("de_xuat", ("nha dau tu hoac hinh thuc lua chon nha dau tu",)),
    ("de_xuat_co_quan", ("de xuat du an",)),
    ("bcc", ("hop dong bcc", "hop tac kinh doanh")),
    ("de_nghi", ("van ban de nghi",)),
    ("quyen_su_dung_dat", ("quyen su dung dat", "quyen su dung dia diem")),
    ("nang_luc", ("nang luc tai chinh",)),
    ("tu_cach", ("tu cach phap ly",)),
    ("khac", ("tai lieu khac",)),
]
_ROW_LOAI_BAN: dict[str, str] = {
    "giai_trinh_cong_nghe": _BAN_CHINH, "de_xuat_co_quan": _BAN_CHINH, "to_trinh": _BAN_CHINH, "de_nghi": _BAN_CHINH,
    "de_xuat": _BAN_CHINH, "quyen_su_dung_dat": _BAN_SAO, "nang_luc": _BAN_SAO, "khac": _BAN_SAO, "tu_cach": _BAN_SAO,
}

# Loại giấy -> (vai dòng nhận theo thứ tự ưu tiên, tên tài liệu khi đính ≤45 ký tự). Không dòng nào mang các vai đó → dòng
# "Tài liệu khác", không có thì dòng Văn bản đề nghị. Thứ tự khai = thứ tự đính trong cùng một dòng.
_ROUTES: dict[str, tuple[tuple[str, ...], str]] = {
    "giai_trinh_cong_nghe": (("giai_trinh_cong_nghe",), "Giải trình về công nghệ sử dụng trong dự án"),
    "de_xuat_co_quan": (("de_xuat_co_quan", "to_trinh"), "Đề xuất dự án đầu tư"),
    "to_trinh": (("to_trinh",), "Tờ trình chấp thuận chủ trương đầu tư"),
    "hop_dong_bcc": (("bcc",), "Hợp đồng BCC"),
    "van_ban_de_nghi": (("de_nghi",), "Văn bản đề nghị thực hiện dự án đầu tư"),
    "quyen_su_dung_dat": (("quyen_su_dung_dat",), "Giấy tờ về quyền sử dụng đất"),
    "nang_luc_tai_chinh": (("nang_luc",), "Tài liệu chứng minh năng lực tài chính"),
    "van_ban_du_an": (("khac",), "Văn bản, tài liệu về dự án đầu tư"),
    "hop_dong_chuyen_nhuong": (("khac",), "Hợp đồng chuyển nhượng dự án đầu tư"),
    "identity": (("tu_cach",), "Căn cước của nhà đầu tư"),
    "tu_cach_phap_ly": (("tu_cach",), "Tài liệu về tư cách pháp lý của nhà đầu tư"),
    "de_xuat": (("de_xuat",), "Đề xuất dự án đầu tư"),
    "bao_cao_tinh_hinh": (("de_xuat",), "Báo cáo tình hình thực hiện dự án đầu tư"),
    "authorization": (("de_nghi",), "Văn bản ủy quyền"),
}
_OTHER_ROLES = ("khac",)
_RANK = {doc_type: rank for rank, doc_type in enumerate(_ROUTES)}
_ALLOWED = set(_ROUTES) | {_DANH_MUC, _OTHER}
# Hồ sơ do cơ quan nhà nước lập (Trường hợp 2): giải trình công nghệ, bìa đính chung dòng Tờ trình (sheet "Ánh xạ thành phần"
# dòng 3: "TH2: Tờ trình + đính kèm chung TP7").
_STATE_TYPES = {"to_trinh", "de_xuat_co_quan"}
# Tên LLM hay trả lệch → loại của thủ tục này.
_SYNONYMS = {"gcn": "quyen_su_dung_dat", "cccd": "identity", "uy_quyen": "authorization", "de_nghi": "van_ban_de_nghi",
             "nang_luc": "nang_luc_tai_chinh", "cong_nghe": "giai_trinh_cong_nghe", "bia": _DANH_MUC,
             "de_xuat_cq": "de_xuat_co_quan", "bcc": "hop_dong_bcc"}


_TITLE_MAX = 45
_EXT_RE = re.compile(r"\.(pdf|jpe?g|png|heic|webp|tiff?|docx?|xlsx?)$", re.IGNORECASE)
_NAME_BAD_RE = re.compile(r"[()\[\]{}/\\.]")
_NON_WORD = re.compile(r"[^a-z0-9]+")


def _clip_title(raw: Any) -> str:
    """Tên tài liệu ≤45 ký tự, cắt ở ranh giới từ; bỏ đuôi tệp; ngoặc, "/" và dấu chấm thay bằng khoảng trắng."""
    text = " ".join(_NAME_BAD_RE.sub(" ", _EXT_RE.sub("", str(raw or "").strip())).split()).strip(" ,;:-")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX].rstrip(" ,;:-")
    return text


def _other_name(file_name: str, title: Any) -> str:
    """Giấy lạ: tiêu đề LLM đọc trên giấy → tên tệp bỏ đuôi → tên chung."""
    return _clip_title(title) or _clip_title(file_name) or "Giấy tờ kèm theo"


def _name_others(attachments: list[dict], titles: dict[int, str]) -> None:
    """Giấy lạ mang tiêu đề LLM đọc trên giấy; tên khác làm sạch ≤45 ký tự, tệp gộp nhiều giấy giữ tên gốc; tên trùng trong
    cùng dòng đánh số " 2", " 3" (bộ chống trùng của cổng bỏ tệp cùng tên)."""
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


def _row_text(name: str) -> str:
    return " ".join(_NON_WORD.sub(" ", _fold(name)).split())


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
            rows.append((index, name, _row_text(name)))
    return rows


def default_rows() -> list[Row]:
    return [(i + 1, name, _row_text(name)) for i, name in enumerate(DEFAULT_ROWS)]


def row_role(row: Row) -> str | None:
    return next((role for role, keys in _ROW_KEYS if any(key in row[2] for key in keys)), None)


def row_roles(rows: list[Row]) -> dict[str, Row]:
    """Vai -> dòng đầu tiên mang vai đó."""
    roles: dict[str, Row] = {}
    for row in rows:
        role = row_role(row)
        if role:
            roles.setdefault(role, row)
    return roles


def _fallback_row(roles: dict[str, Row], rows: list[Row], state: bool) -> Row:
    """Giấy không có dòng riêng: hồ sơ cơ quan nhà nước lập → dòng Tờ trình, không thì dòng Văn bản đề nghị; bảng lạ → dòng
    đầu."""
    for role in (("to_trinh", "de_nghi") if state else ("de_nghi", "to_trinh")):
        if role in roles:
            return roles[role]
    return rows[0]


def target(doc_type: str, roles: dict[str, Row], rows: list[Row], state: bool = False) -> Row:
    if state and doc_type in ("giai_trinh_cong_nghe", _DANH_MUC) and "to_trinh" in roles:
        return roles["to_trinh"]
    if doc_type == _DANH_MUC:
        return _fallback_row(roles, rows, state)
    preferred = _ROUTES[doc_type][0] if doc_type in _ROUTES else _OTHER_ROLES
    for role in preferred:
        if role in roles:
            return roles[role]
    return _fallback_row(roles, rows, state)


def attachment(file_index: int, file_name: str, row: Row, name: str, doc_type: str) -> dict:
    item = {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": row[1],
        "componentIndex": row[0],
        "quantity": 1,
        "target": "attp-row",
        # Cổng tick sẵn cả 10 dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }
    loai_ban = _ROW_LOAI_BAN.get(row_role(row) or "")
    if loai_ban:  # không gửi → FE giữ ô chọn mặc định của cổng
        item["loaiBan"] = loai_ban
    return item


def whole_file_items(file_index: int, file_name: str, types: list[str], roles: dict[str, Row], rows: list[Row],
                     state: bool = False) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI dòng của các loại giấy trong tệp; tệp gộp nhiều giấy giữ TÊN GỐC."""
    if types and all(doc_type == _DANH_MUC for doc_type in types):
        row = target(_DANH_MUC, roles, rows, state)
        return [attachment(file_index, file_name, row, "Danh mục hồ sơ", _DANH_MUC)], [
            f"'{file_name}' là bìa / danh mục hồ sơ — đính kèm chung dòng {row[0]}; cán bộ bỏ nếu không cần."]
    known = [doc_type for doc_type in types if doc_type not in (_OTHER, _DANH_MUC)] or [_OTHER]
    places: dict[Row, str] = {}
    for doc_type in known:
        places.setdefault(target(doc_type, roles, rows, state), doc_type)
    bundled = len(known) > 1
    items = [attachment(file_index, file_name, row,
                        file_name if bundled or doc_type == _OTHER else _ROUTES[doc_type][1], doc_type)
             for row, doc_type in places.items()]
    warnings = []
    if known == [_OTHER] and row_role(next(iter(places))) != "khac":
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng {items[0]['componentIndex']}"
                        "; cán bộ kiểm tra lại.")
    elif len(places) > 1:
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào "
                        f"{', '.join(f'dòng {row[0]}' for row in sorted(places))}. Bật 'Có tách hồ sơ khi đính kèm' để mỗi "
                        "dòng chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    out = []
    state = bool(found & _STATE_TYPES) and "van_ban_de_nghi" not in found
    if state:
        return out
    if "van_ban_de_nghi" not in found:
        out.append("Không thấy Văn bản đề nghị thực hiện dự án đầu tư (Mẫu I.1.1) trong giấy tờ tải lên — cán bộ bổ sung "
                   "trước khi nộp.")
    if not found & {"de_xuat", "bao_cao_tinh_hinh"}:
        out.append("Không thấy Đề xuất dự án đầu tư (Mẫu I.1.3) trong giấy tờ tải lên — cán bộ bổ sung trước khi nộp.")
    return out


def _order(item: dict) -> tuple[int, int, int, int]:
    """Theo STT dòng; trong dòng, giấy CHÍNH của dòng trước giấy đính chung, rồi theo thứ tự loại giấy."""
    preferred = _ROUTES.get(item["detectedType"], ((),))[0]
    row = row_role((item["componentIndex"], "", _row_text(item["componentName"])))
    main = 0 if preferred and preferred[0] == row else 1
    return item["componentIndex"], main, _RANK.get(item["detectedType"], len(_RANK)), item["fileIndex"]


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
    types_by_file = {index: doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    found = {doc_type for types in types_by_file.values() for doc_type in types}
    state = bool(found & _STATE_TYPES) and "van_ban_de_nghi" not in found
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index, [])
        items, notes = whole_file_items(index, file_name, types, roles, rows, state)
        attachments.extend(items)
        warnings.extend(notes)
        classified.append({"fileName": file_name, "docTypes": types,
                           "source": "llm" if index in types_by_file else "unknown",
                           "places": [item["componentIndex"] for item in items]})
    if files:
        if not live:
            warnings.append("Không đọc được bảng thành phần hồ sơ trên cổng — tạm xếp theo bảng 10 dòng của quy trình 11/KKT; "
                            "cán bộ kiểm tra lại dòng đính kèm.")
        warnings.extend(missing_warnings(found))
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
            "classified": classified,
            "portalRows": len(portal_rows(components)),
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
