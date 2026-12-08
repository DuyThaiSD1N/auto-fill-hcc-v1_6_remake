"""Dựng ô UI từ dữ kiện nguồn — thủ tục 1.115586 (Lai Châu).

Bước 2 (bộ ô ``CongDan_*``): người nộp = CHỦ HỒ SƠ = người viết Đơn đề nghị. Thứ tự nguồn nhân thân theo file mapping
"Mapping_TTHC_1.115586_ThuHoiCapLaiGCN_DVC_LaiChau" (sheet CHÚ THÍCH): thẻ CCCD → Giấy ủy quyền (Bên ủy quyền) → Lời
chứng thực → Đơn đề nghị → Giấy chứng nhận (danh xưng, họ tên). Riêng ĐỊA CHỈ ưu tiên Đơn ("Cư trú tại", kê khai theo đơn
vị hành chính mới) → Giấy ủy quyền → thẻ (thẻ / GCN in địa danh trước sáp nhập).

Giấy ủy quyền / Lời chứng thực / thẻ chỉ dùng khi thuộc đúng người viết Đơn (cùng họ tên, hoặc cùng số CCCD). Số CCCD trên
Đơn viết tay lệch giấy có chứng thực (hồ sơ mẫu: 012060000302 ≠ 012060000002) → lấy số của Giấy ủy quyền / Lời chứng
thực (mapping dòng 14) và cảnh báo đối chiếu căn cước gốc.

Bước 3: ô "Ghi chú" liệt kê giấy trong tệp "Văn bản kiến nghị" đính chung (mapping dòng 14, ≤ 500 ký tự), khai ``scope``
fieldset "Thông tin khác" để trang bước 2 bỏ qua ô. "Về việc" cổng điền sẵn đúng tên thủ tục → không phát.

Cổng đổ sẵn bước 2 theo tài khoản đăng nhập (cán bộ) → ô chữ không có nguồn phát ``clear`` (ô bắt buộc thêm
``markEmpty``), trừ khi extension báo tài khoản chính là người nộp — như 1.115557.
"""

import re

from app.pipelines._shared.area_remap import province_label
from app.pipelines._shared.compact_agent.issuer import default_issuer
from app.pipelines.chuyen_muc_dich_su_dung_dat_mien_nui_lai_chau.process.mapper import (
    _area,
    _by_name,
    _date,
    _email,
    _full_address,
    _gender,
    _id_number,
    _issuer,
    _issuer_province,
    _phone,
    _plain,
    _same_person,
    account_is_applicant,
)
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_cap_lai_lai_chau.process.schema import (
    BLANK_TEXT_FIELDS,
    GHI_CHU_MAX,
    GHI_CHU_SCOPE,
    REQUIRED_BLANK,
    UI_ALIASES,
    UI_COMP_BY_NAME,
)

_LABELS = {
    "CongDan_tenCongDan": "Họ và tên",
    "CongDan_ngaySinhCongDan": "Ngày sinh",
    "CongDan_soCmnd": "Số CMND/CCCD",
    "CongDan_diaChi": "Số nhà/Đường/Tổ/Ấp/Thôn/Xóm",
}
_GHI_CHU_HEAD = "Tệp “Văn bản kiến nghị” là tệp đính kèm chung"
_PAGE_RE = re.compile(r"\d+(?:\s*[-–]\s*\d+)?")


def _belongs(name, number, owner: str | None, owner_ids: set[str]) -> bool:
    """Giấy thuộc chủ hồ sơ: cùng họ tên HOẶC cùng số CCCD đã biết. Không có gì để so → coi là đúng người."""
    compared = False
    if _plain(name) and owner:
        if _same_person(name, owner):
            return True
        compared = True
    digits = _id_number(number)
    if digits and owner_ids:
        if digits in owner_ids:
            return True
        compared = True
    return not compared


def _without(values: dict, prefix: str) -> dict:
    return {key: value for key, value in values.items() if not key.startswith(prefix)}


def _pages(value) -> str | None:
    match = _PAGE_RE.search(str(value or ""))
    return re.sub(r"\s*[-–]\s*", "-", match.group(0)) if match else None


def _last_page(pages: str) -> int:
    return int(pages.split("-")[-1])


def ghi_chu(values: dict) -> str | None:
    """'Tệp “Văn bản kiến nghị” là tệp đính kèm chung N trang: Tr.1 …; Tr.2 ….' — chỉ khi tệp có từ hai giấy trở lên."""
    raw = values.get("TepKienNghi_CacGiay")
    if not isinstance(raw, list):
        return None
    parts: list[tuple[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        pages, text = _pages(item.get("trang")), _plain(item.get("moTa"))
        if pages and text:
            parts.append((pages, text))
    if len(parts) < 2:
        return None
    total = re.sub(r"\D", "", str(values.get("TepKienNghi_SoTrang") or ""))
    count = int(total) if total else max(_last_page(pages) for pages, _ in parts)
    head = f"{_GHI_CHU_HEAD} {count} trang: "
    body: list[str] = []
    for index, (pages, text) in enumerate(parts):
        piece = f"Tr.{pages} {text}"
        # Giấy cuối kết bằng "."; còn giấy sau thì phải chừa chỗ cho đuôi "; …" khi bị cắt.
        tail = "." if index == len(parts) - 1 else "; …"
        if len(head + "; ".join([*body, piece]) + tail) > GHI_CHU_MAX:
            break
        body.append(piece)
    if not body:
        return None
    out = head + "; ".join(body)
    return out + ("." if len(body) == len(parts) else "; …")


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()

    def add(name: str, value, **extra) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        comp = UI_COMP_BY_NAME.get(name)
        if not comp:
            return
        field = {"name": name, "comp": comp, "value": value, **extra}
        if name in UI_ALIASES:
            field["aliases"] = UI_ALIASES[name]
        out.append(field)
        seen.add(name)

    # Chủ hồ sơ = người viết Đơn. Giấy ủy quyền / Lời chứng thực của NGƯỜI KHÁC thì bỏ cả bộ đó.
    don_name, don_id = _plain(values.get("Don_HoTen")), _id_number(values.get("Don_SoGiayTo"))
    owner = don_name or _plain(values.get("Uq_HoTen")) or _plain(values.get("ChungThuc_HoTen"))
    ids = {don_id} - {None}
    if not _belongs(values.get("Uq_HoTen"), values.get("Uq_SoCccd"), owner, ids):
        values = _without(values, "Uq_")
    if not _belongs(values.get("ChungThuc_HoTen"), values.get("ChungThuc_SoCccd"), owner, ids):
        values = _without(values, "ChungThuc_")
    uq_id, ct_id = _id_number(values.get("Uq_SoCccd")), _id_number(values.get("ChungThuc_SoCccd"))
    ids |= {uq_id, ct_id} - {None}
    card = values
    if not _belongs(values.get("Cccd_HoTen"), values.get("Cccd_SoDinhDanh"), owner, ids):
        card = _without(values, "Cccd_")

    name = (
        _plain(card.get("Cccd_HoTen")) or don_name or _plain(values.get("Uq_HoTen"))
        or _plain(values.get("ChungThuc_HoTen")) or _plain(values.get("Gcn_HoTen"))
    )
    # GCN cấp sai có thể đứng tên người khác: danh xưng chỉ dùng khi người đứng đầu là chủ hồ sơ.
    gcn = values if _same_person(values.get("Gcn_HoTen"), name) else {}

    identity_no = _id_number(card.get("Cccd_SoDinhDanh")) or uq_id or ct_id or don_id
    issue_date = _date(card.get("Cccd_NgayCap")) or _date(values.get("Uq_NgayCap"))
    issuer = (
        _issuer(card.get("Cccd_NoiCap")) or _issuer(values.get("Uq_NoiCap"))
        or (default_issuer(issue_date) if issue_date else None)
    )

    add("CongDan_tenCongDan", name.upper() if name else None)
    add(
        "CongDan_ngaySinhCongDan",
        _date(card.get("Cccd_NgaySinh")) or _date(values.get("Uq_NgaySinh")) or _date(values.get("Don_NgaySinh")),
    )
    add(
        "CongDan_gioiTinhCongDan",
        _gender(card.get("Cccd_GioiTinh")) or _gender(values.get("Uq_XungHo")) or _gender(gcn.get("Gcn_XungHo")),
    )
    add("CongDan_danTocCongDan", _plain(card.get("Cccd_DanToc")))
    add("CongDan_soCmnd", identity_no)
    add("CongDan_ngayCapCmnd", issue_date)
    add("CongDan_noiCapCmnd", issuer)
    add("CongDan_soCCCD", identity_no)
    add("CongDan_maTinhCapCMND", _issuer_province(issuer))

    card_residence = _area(card.get("Cccd_NoiCuTru"))
    declared = _area(values.get("Don_DiaChi")) or _area(values.get("Uq_DiaChi"))
    residence = declared or card_residence
    if residence:
        add("CongDan_maTinhThanh", province_label(residence.get("tinh")) if residence.get("tinh") else None)
        add("CongDan_maPhuongXa", _plain(residence.get("xa")))
        add("CongDan_diaChi", _plain(residence.get("diaChi")))
        add("CongDan_noiOHienTai", _full_address(residence))
    add("CongDan_diaChiThuongTru", _full_address(declared) or _full_address(card_residence))
    add("CongDan_diDong", _phone(values.get("Don_DienThoai")))
    add("CongDan_email", _email(values.get("Don_Email")))

    add("HoSoOnline_ghiChu", ghi_chu(values), scope=GHI_CHU_SCOPE)

    if don_id and identity_no and don_id != identity_no:
        source = "thẻ căn cước" if _id_number(card.get("Cccd_SoDinhDanh")) else "Giấy ủy quyền / Lời chứng thực"
        warnings.append(
            f"Số căn cước trên Đơn đề nghị ({don_id}) khác số trên {source} ({identity_no}) — đã điền {identity_no}; "
            "đối chiếu căn cước gốc của chủ hồ sơ."
        )
    agent = _plain(values.get("Uq_BenDuocUyQuyen"))
    if agent and name and not _same_person(agent, name):
        warnings.append(
            f"Hồ sơ có Giấy ủy quyền cho {agent.upper()} đi nộp — Thông tin người nộp đã điền theo chủ hồ sơ "
            f"{name.upper()} (người viết Đơn); nếu khai người nộp là người được ủy quyền thì sửa lại bước này."
        )

    if not account_is_applicant(options, identity_no):
        missing_required = []
        for field_name in BLANK_TEXT_FIELDS:
            if field_name in seen:
                continue
            item = {"name": field_name, "comp": UI_COMP_BY_NAME[field_name], "value": "", "clear": True}
            if field_name in REQUIRED_BLANK:
                item["markEmpty"] = True
                missing_required.append(_LABELS[field_name])
            out.append(item)
            seen.add(field_name)
        if missing_required:
            warnings.append(
                "Giấy tờ không có " + ", ".join(missing_required) + " của chủ hồ sơ — đã xoá giá trị cổng đổ sẵn "
                "theo tài khoản, vui lòng nhập tay."
            )
        if "CongDan_danTocCongDan" not in seen:
            warnings.append(
                "Dân tộc không có trên giấy tờ (thẻ căn cước gắn chip không in) — kiểm tra ô Dân tộc, cổng tự gán "
                "theo tài khoản đăng nhập."
            )
    return out, warnings
