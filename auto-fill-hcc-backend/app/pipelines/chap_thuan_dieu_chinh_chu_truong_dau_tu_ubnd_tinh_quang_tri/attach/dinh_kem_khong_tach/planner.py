"""Đính kèm KHÔNG TÁCH cho chấp thuận điều chỉnh chủ trương đầu tư trên cổng iGate Quảng Trị (1.009646, nộp Ban quản lý
khu kinh tế) — cài đặt tách tắt.

Bảng "Thành phần hồ sơ" ĐỔI THEO trường hợp (quy trình) chọn khi nộp; mỗi dòng: mat-checkbox + loại bản + "Chọn tệp tin"
multiple (engine FE `attp-row`), cổng tick sẵn mọi dòng. Planner đọc bảng thật extension gửi lên
(``options.attachmentContext.components``: STT + tên dòng), xếp VAI từng dòng theo chữ (``row_roles``) rồi đính giấy vào dòng
cùng vai. Extension cũ không gửi bảng → bảng 5 dòng Trường hợp 1 điều chỉnh chung (ảnh ánh xạ của người dùng):

  dòng 1: Giải trình … điểm b, c, d, đ, e, g và h khoản 1 Điều 33 …  -> giai_trinh                         — Bản chính
  dòng 2: Quyết định của nhà đầu tư … đối với nhà đầu tư là tổ chức  -> quyet_dinh_nha_dau_tu (không có: bỏ tick)
  dòng 3: Văn bản đề nghị điều chỉnh dự án đầu tư                     -> van_ban_de_nghi + mọi giấy KHÔNG có dòng riêng
                                                                        (xác nhận giao dịch bảo đảm, bản sao Quyết định
                                                                        chủ trương, căn cước …) đính chung — Bản chính
  dòng 4: Báo cáo tình hình triển khai dự án … đến thời điểm điều chỉnh -> bao_cao_tinh_hinh                — Bản chính
  dòng 5: Bản sao Hợp đồng BCC …                                       -> hop_dong_bcc (không có: bỏ tick)

Các trường hợp khác (danh mục hồ sơ mẫu TH2–TH9): dòng báo cáo tình hình, hợp đồng chuyển nhượng, tư cách pháp lý (của nhà
đầu tư / của tổ chức kinh tế sau tổ chức lại), Giấy chứng nhận đăng ký đầu tư – Quyết định chấp thuận chủ trương, năng lực
tài chính, giao dịch bảo đảm, xác nhận tình trạng tài sản bảo đảm, tài liệu khác, thỏa thuận góp vốn, hợp đồng hợp tác kinh
doanh, Giấy chứng nhận quyền sử dụng đất, bản án, quyết định giao / cho thuê đất, văn bản cập nhật địa điểm. Bảng có HAI
dòng "Văn bản đề nghị" (cổng gắn trùng mẫu) → Văn bản đề nghị đính cả hai dòng (nhiều bản thì chia lần lượt), dòng sau giữ
loại bản mặc định của cổng.

Loại bản là của DÒNG. Trong một dòng giấy chính đứng trước giấy đính chung. Dòng không có tệp bỏ tick
(``untickUnplannedRows``). Bìa – danh mục hồ sơ: sheet "Ánh xạ thành phần" ghi không đính, nhưng không bỏ tệp người dân đưa
(như 1.009645) → đính chung dòng Văn bản đề nghị, cuối dòng, kèm cảnh báo để cán bộ bỏ. KHÔNG TÁCH: mỗi file đính NGUYÊN
KHỐI vào MỖI dòng của các loại giấy nó chứa (mỗi dòng một lần); file gộp nhiều giấy giữ TÊN GỐC.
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
_DE_NGHI = "van_ban_de_nghi"
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"

Row = tuple[int, str, str]  # (STT 1-based, tên nguyên văn, chữ đã fold + bỏ dấu câu)

# Bảng khi extension không gửi attachmentContext: 5 dòng Trường hợp 1 điều chỉnh chung (ảnh ánh xạ, cột "Tên giấy tờ" —
# FE khớp chuỗi con nên bỏ phần "(Hình thức nộp: …)").
DEFAULT_ROWS = [
    "Giải trình hoặc cung cấp tài liệu liên quan đến việc điều chỉnh những nội dung quy định tại các điểm b, c, d, đ, e, g "
    "và h khoản 1 Điều 33 của Luật Đầu tư (nếu có)",
    "Quyết định của nhà đầu tư về việc điều chỉnh dự án đầu tư đối với nhà đầu tư là tổ chức",
    "Văn bản đề nghị điều chỉnh dự án đầu tư",
    "Báo cáo tình hình triển khai dự án đầu tư đến thời điểm điều chỉnh",
    "Bản sao Hợp đồng BCC (đối với dự án đầu tư theo hình thức Hợp đồng BCC)",
]

# Vai của dòng theo chữ (đã fold, bỏ dấu câu). XÉT THEO THỨ TỰ: câu dài hay nhắc cụm của vai khác ("tư cách pháp lý của các
# bên tham gia hợp tác kinh doanh", "báo cáo tình hình … đến thời điểm chuyển nhượng", "quyết định chấp thuận … của bên góp
# vốn") nên vai cụ thể đứng trước vai chung.
_ROW_KEYS: list[tuple[str, tuple[str, ...]]] = [
    ("dia_diem", ("cap nhat thong tin dia diem", "sap xep don vi hanh chinh", "sap xep dvhc")),
    ("giai_trinh", ("giai trinh",)),
    ("bao_cao", ("bao cao tinh hinh",)),
    ("xac_nhan_tsbd", ("tinh trang phap ly cua tai san bao dam",)),
    ("tu_cach_tckt", ("to chuc kinh te sau khi to chuc lai", "to chuc kinh te duoc hinh thanh")),
    ("tu_cach", ("tu cach phap ly",)),
    ("nang_luc", ("nang luc tai chinh", "bao cao tai chinh")),
    ("chu_truong", ("giay chung nhan dang ky dau tu", "gcn dang ky dau tu", "chap thuan chu truong dau tu",
                    "chap thuan nha dau tu", "qd chap thuan")),
    ("chuyen_nhuong", ("chuyen nhuong mot phan hoac toan bo du an", "hop dong chuyen nhuong du an")),
    ("giao_dich_bao_dam", ("giao dich bao dam", "hop dong the chap")),
    ("gop_von", ("gop von",)),
    ("bcc", ("hop dong bcc", "hop tac kinh doanh")),
    ("ban_an", ("toa an", "trong tai")),
    ("giao_dat", ("giao dat cho thue dat", "ban giao dat", "quyet dinh giao dat", "qd giao dat", "cho thue dat")),
    ("gcn_qsdd", ("giay chung nhan quyen su dung dat", "gcn quyen su dung dat")),
    ("quyet_dinh_ndt", ("quyet dinh cua nha dau tu", "nghi quyet", "bi to chuc lai")),
    ("khac", ("tai lieu khac",)),
    ("de_nghi", ("van ban de nghi",)),
]
# Loại bản mặc định theo vai dòng (ảnh ánh xạ TH1: dòng 1, 3, 4 "Bản chính"; danh mục mẫu: bản sao giấy tờ của cơ quan / đối
# tác "Bản sao"). Vai không có ở đây (giao dịch bảo đảm: bản chính văn bản ngân hàng hoặc bản sao hợp đồng thế chấp) giữ mặc
# định cổng.
_ROW_LOAI_BAN: dict[str, str] = {
    "de_nghi": _BAN_CHINH, "dia_diem": _BAN_CHINH, "giai_trinh": _BAN_CHINH, "bao_cao": _BAN_CHINH,
    "xac_nhan_tsbd": _BAN_CHINH, "khac": _BAN_CHINH,
    "tu_cach": _BAN_SAO, "tu_cach_tckt": _BAN_SAO, "nang_luc": _BAN_SAO, "chu_truong": _BAN_SAO,
    "chuyen_nhuong": _BAN_SAO, "gop_von": _BAN_SAO, "bcc": _BAN_SAO, "ban_an": _BAN_SAO, "giao_dat": _BAN_SAO,
    "gcn_qsdd": _BAN_SAO, "quyet_dinh_ndt": _BAN_SAO,
}

# Loại giấy -> (vai dòng nhận theo thứ tự ưu tiên, tên tài liệu khi đính ≤45 ký tự). Không dòng nào mang các vai đó → đính
# chung dòng Văn bản đề nghị. Thứ tự khai = thứ tự đính trong cùng một dòng (giấy chính trước, giấy đính chung sau).
_ROUTES: dict[str, tuple[tuple[str, ...], str]] = {
    "van_ban_de_nghi": (("de_nghi",), "Văn bản đề nghị điều chỉnh dự án đầu tư"),
    "van_ban_cap_nhat_dia_diem": (("dia_diem", "de_nghi"), "Văn bản đề nghị cập nhật thông tin địa điểm"),
    "giai_trinh": (("giai_trinh",), "Văn bản giải trình nội dung điều chỉnh"),
    "bao_cao_tinh_hinh": (("bao_cao",), "Báo cáo tình hình thực hiện dự án đầu tư"),
    "quyet_dinh_nha_dau_tu": (("quyet_dinh_ndt",), "Quyết định của nhà đầu tư"),
    "hop_dong_chuyen_nhuong": (("chuyen_nhuong",), "Hợp đồng chuyển nhượng dự án đầu tư"),
    "giao_dich_bao_dam": (("giao_dich_bao_dam",), "Văn bản xác nhận giao dịch bảo đảm"),
    "xac_nhan_tai_san_bao_dam": (("xac_nhan_tsbd", "khac"), "Xác nhận tình trạng tài sản bảo đảm"),
    "thoa_thuan_gop_von": (("gop_von",), "Thỏa thuận góp vốn bằng quyền sử dụng đất"),
    "hop_dong_bcc": (("bcc",), "Hợp đồng hợp tác kinh doanh"),
    "ban_an": (("ban_an",), "Bản án, quyết định của Tòa án"),
    "quyet_dinh_giao_dat": (("giao_dat",), "Quyết định giao đất, cho thuê đất"),
    "gcn_qsdd": (("gcn_qsdd",), "Giấy chứng nhận quyền sử dụng đất"),
    "nang_luc_tai_chinh": (("nang_luc",), "Tài liệu năng lực tài chính"),
    "quyet_dinh_chu_truong": (("chu_truong",), "Quyết định chấp thuận chủ trương đầu tư"),
    "identity": (("tu_cach", "tu_cach_tckt"), "Căn cước của nhà đầu tư"),
    "tu_cach_phap_ly": (("tu_cach_tckt", "tu_cach"), "Giấy chứng nhận đăng ký doanh nghiệp"),
    "authorization": ((), "Văn bản ủy quyền"),
}
_OTHER_ROLES = ("khac",)
_RANK = {doc_type: rank for rank, doc_type in enumerate(_ROUTES)}
_ALLOWED = set(_ROUTES) | {_DANH_MUC, _OTHER}
# Tên LLM hay trả lệch → loại của thủ tục này.
_SYNONYMS = {"de_nghi": _DE_NGHI, "van_ban_de_nghi_dieu_chinh": _DE_NGHI, "cap_nhat_dia_diem": "van_ban_cap_nhat_dia_diem",
             "bao_cao": "bao_cao_tinh_hinh", "cccd": "identity", "uy_quyen": "authorization", "bia": _DANH_MUC,
             "gcn": "gcn_qsdd", "quyen_su_dung_dat": "gcn_qsdd", "nang_luc": "nang_luc_tai_chinh",
             "chu_truong": "quyet_dinh_chu_truong", "gcn_dang_ky_dau_tu": "quyet_dinh_chu_truong",
             "hop_dong_the_chap": "giao_dich_bao_dam", "bcc": "hop_dong_bcc", "gop_von": "thoa_thuan_gop_von",
             "giao_dat": "quyet_dinh_giao_dat", "gcn_dkdn": "tu_cach_phap_ly"}


_TITLE_MAX = 45
_EXT_RE = re.compile(r"\.(pdf|jpe?g|png|heic|webp|tiff?|docx?|xlsx?)$", re.IGNORECASE)
_NAME_BAD_RE = re.compile(r"[()\[\]{}/\\.]")
_NON_WORD = re.compile(r"[^a-z0-9]+")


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


def row_roles(rows: list[Row]) -> dict[str, list[Row]]:
    """Vai -> các dòng mang vai đó theo STT (bảng có thể có hai dòng "Văn bản đề nghị")."""
    roles: dict[str, list[Row]] = {}
    for row in rows:
        role = row_role(row)
        if role:
            roles.setdefault(role, []).append(row)
    return roles


def de_nghi_row(roles: dict[str, list[Row]], rows: list[Row]) -> Row:
    """Dòng nhận giấy không có dòng riêng: dòng Văn bản đề nghị đầu tiên; bảng lạ không có thì dòng đầu."""
    return (roles.get("de_nghi") or rows)[0]


def target(doc_type: str, roles: dict[str, list[Row]], rows: list[Row]) -> Row:
    preferred = _ROUTES[doc_type][0] if doc_type in _ROUTES else _OTHER_ROLES
    for role in preferred:
        if roles.get(role):
            return roles[role][0]
    return de_nghi_row(roles, rows)


def attachment(file_index: int, file_name: str, row: Row, name: str, doc_type: str, loai_ban: str | None) -> dict:
    item = {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": row[1],
        "componentIndex": row[0],
        "quantity": 1,
        "target": "attp-row",
        # Cổng tick sẵn mọi dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }
    # Không gửi loại bản → FE giữ ô chọn mặc định của cổng.
    if loai_ban:
        item["loaiBan"] = loai_ban
    return item


def _loai_ban(row: Row, roles: dict[str, list[Row]]) -> str | None:
    role = row_role(row)
    if role == "de_nghi" and roles.get("de_nghi") and row != roles["de_nghi"][0]:
        return None  # dòng "Văn bản đề nghị" thứ hai (cổng gắn trùng mẫu): giữ mặc định cổng
    return _ROW_LOAI_BAN.get(role or "")


def _de_nghi_rows_for(order: int, count: int, rows: list[Row]) -> list[Row]:
    """Văn bản đề nghị thứ ``order`` (0-based) trong ``count`` bản → các dòng "Văn bản đề nghị" nó nhận: một bản thì mọi
    dòng; nhiều bản thì chia lần lượt (bản thứ k → dòng thứ k, bản dư vào dòng cuối, dòng dư nhận bản đầu)."""
    if count <= 1 or len(rows) <= 1:
        return list(rows)
    picked = [rows[min(order, len(rows) - 1)]]
    if order == 0:
        picked.extend(rows[count:])
    return picked


def whole_file_items(file_index: int, file_name: str, types: list[str], roles: dict[str, list[Row]], rows: list[Row],
                     de_nghi_order: tuple[int, int] = (0, 1)) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI dòng của các loại giấy trong tệp; tệp gộp nhiều giấy giữ TÊN GỐC."""
    if types and all(doc_type == _DANH_MUC for doc_type in types):
        # Bìa / danh mục hồ sơ không có dòng riêng → đính chung dòng Văn bản đề nghị, không bỏ tệp người dân đưa.
        row = de_nghi_row(roles, rows)
        return [attachment(file_index, file_name, row, "Danh mục hồ sơ", _DANH_MUC, _loai_ban(row, roles))], [
            f"'{file_name}' là bìa / danh mục hồ sơ — đính chung dòng {row[0]} (Văn bản đề nghị); cán bộ bỏ nếu không "
            "cần."]
    known = [doc_type for doc_type in types if doc_type != _DANH_MUC] or [_OTHER]
    if len(known) > 1 and _OTHER in known:
        known.remove(_OTHER)
    places: dict[Row, str] = {}
    for doc_type in known:
        if doc_type == _DE_NGHI and roles.get("de_nghi"):
            for row in _de_nghi_rows_for(*de_nghi_order, roles["de_nghi"]):
                places.setdefault(row, doc_type)
        else:
            places.setdefault(target(doc_type, roles, rows), doc_type)
    bundled = len(known) > 1
    items = [attachment(file_index, file_name, row,
                        file_name if bundled or doc_type == _OTHER else _ROUTES[doc_type][1], doc_type,
                        _loai_ban(row, roles))
             for row, doc_type in places.items()]
    warnings = []
    if known == [_OTHER] and row_role(next(iter(places))) != "khac":
        # Giấy lạ đã vào dòng "Tài liệu khác" của cổng là đúng chỗ; còn lại tạm đính dòng Văn bản đề nghị → nhắc cán bộ.
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng {items[0]['componentIndex']}"
                        "; cán bộ kiểm tra lại.")
    elif len(places) > 1 and bundled:
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào "
                        f"{', '.join(f'dòng {row[0]}' for row in sorted(places))}. Bật 'Có tách hồ sơ khi đính kèm' để mỗi "
                        "dòng chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    if found & {_DE_NGHI, "van_ban_cap_nhat_dia_diem"}:
        return []
    return ["Không thấy Văn bản đề nghị điều chỉnh dự án đầu tư trong giấy tờ tải lên — cán bộ bổ sung trước khi nộp."]


def _order(item: dict) -> tuple[int, int, int, int]:
    """Theo STT dòng; trong dòng, giấy CHÍNH của dòng (vai ưu tiên đầu của loại giấy trùng vai dòng, vd Giấy chứng nhận đăng
    ký doanh nghiệp ở dòng tư cách pháp lý của tổ chức kinh tế) trước giấy đính chung, rồi theo thứ tự loại giấy."""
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
    de_nghi_files = [index for index in range(len(files)) if _DE_NGHI in types_by_file.get(index, [])]
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index, [])
        order = (de_nghi_files.index(index), len(de_nghi_files)) if index in de_nghi_files else (0, 1)
        items, notes = whole_file_items(index, file_name, types, roles, rows, order)
        attachments.extend(items)
        warnings.extend(notes)
        classified.append({"fileName": file_name, "docTypes": types,
                           "source": "llm" if index in types_by_file else "unknown",
                           "places": [item["componentIndex"] for item in items]})
    if files:
        if not live:
            warnings.append("Không đọc được bảng thành phần hồ sơ trên cổng — tạm xếp theo bảng 5 dòng của trường hợp điều "
                            "chỉnh chung; cán bộ kiểm tra lại dòng đính kèm.")
        warnings.extend(missing_warnings({doc_type for types in types_by_file.values() for doc_type in types}))
    # Dòng theo STT; trong một dòng giấy chính trước giấy đính chung.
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
