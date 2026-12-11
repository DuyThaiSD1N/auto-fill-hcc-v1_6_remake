"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (giao đất, cho thuê đất, chuyển mục đích sử dụng đất, 1.117088, trước 1.013949).

- Phần I   người nộp  -> data[identityNumber/identityDate/identityAgency/fullname/birthday/gender/email/phoneNumber/
                          address/province/district]. Có giấy ủy quyền: bên được ủy quyền; không thì chủ hồ sơ.
- Phần II  chủ hồ sơ  -> data[isOwnerDossier] (tự nộp: tích), data[isCheckPostOfficerQBH] (tự nộp: tích), owner*,
                          province1/district1.
- Phần III            -> data[noidungyeucaugiaiquyet].
- Phần IV  eform      -> data[test1]/[test2] (vợ/chồng), data[diaChiThuaDat], data[test4] (số tờ), data[test5] (số thửa).
Dân tộc (ndkethnicId/ethnicId1) giữ mặc định của cổng: giấy tờ không ghi dân tộc.
Cổng đổ sẵn Phần I/II theo TÀI KHOẢN đăng nhập (họ tên, CCCD, ngày sinh của cán bộ) → ô chữ/ngày thiếu nguồn trả TRỐNG.
Bật "Lấy người nộp theo tờ khai" (submitter_is_declarant): Phần I khai chủ hồ sơ, bỏ bên được ủy quyền.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines._shared.compact_agent.issuer import normalize_issuer
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import (
    _area,
    _by_name,
    _date,
    _fold,
    _identity,
    _parcel_number,
    _phone,
    _province,
    _text,
    _ward,
    account_is_applicant,
    submitter_is_declarant,
)
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_tuyen_quang.process.mapper import _gender
from app.pipelines.giao_thue_chuyen_muc_dich_dat_giao_rung_gia_han_tuyen_quang.process.mapper import place_text

from .schema import UI_COMP_BY_NAME

# Ô chữ/ngày cổng có thể đổ sẵn theo tài khoản: thiếu nguồn thì xoá trắng. Ô chọn (Tỉnh, Phường/xã, giới tính, nơi
# cấp) không xoá: engine chưa bỏ chọn được ô Choices.
BLANK_PART_ONE = ("data[identityNumber]", "data[identityDate]", "data[fullname]", "data[birthday]", "data[email]",
                  "data[phoneNumber]", "data[address]")
BLANK_PART_TWO = ("data[ownerIdentityNumber]", "data[ownerIdentityDate]", "data[ownerFullname]", "data[ownerBirthday]",
                  "data[ownerEmail]", "data[ownerPhoneNumber]", "data[ownerAddress]")
# Ô có dấu (*) trên form: trả trống thì tô đỏ cho cán bộ nhập.
REQUIRED_BLANK = ("data[identityNumber]", "data[fullname]", "data[phoneNumber]")

NOI_DUNG_THU_TUC = "Giao đất, cho thuê đất, chuyển mục đích sử dụng đất"
# "đất đất trồng cây" (Đơn gõ lặp chữ) -> "đất trồng cây".
_REPEATED_WORD = re.compile(r"\b(\w+)(\s+\1\b)+", re.IGNORECASE)


def _name(value: Any) -> str | None:
    """Họ tên chép từ CCCD in hoa -> viết hoa chữ đầu như Đơn ("NGUYỄN VĂN A" -> "Nguyễn Văn A")."""
    text = _text(value)
    return text.title() if text and text.isupper() else text


def person(values: dict, role: str) -> dict[str, Any]:
    """Thuộc tính đã chuẩn hóa của một vai; ngày cấp, nơi cấp chỉ đi cùng số giấy tờ của chính người đó."""
    number = _identity(values.get(f"{role}_SoDinhDanh"))
    issuer = _text(values.get(f"{role}_NoiCap"))
    return {
        "name": _name(values.get(f"{role}_HoTen")),
        "number": number,
        "issued": _date(values.get(f"{role}_NgayCap")) if number else None,
        "issuer": normalize_issuer(issuer) if number and issuer else None,
        "birthday": _date(values.get(f"{role}_NgaySinh")),
        "gender": _gender(values.get(f"{role}_GioiTinh")),
        "email": _text(values.get(f"{role}_Email")),
        "phone": _phone(values.get(f"{role}_DienThoai")),
        "area": _area(values.get(f"{role}_NoiCuTru")),
    }


def authorized(values: dict) -> bool:
    """Có giấy ủy quyền: bên được ủy quyền khác chủ hồ sơ → người nộp là bên được ủy quyền."""
    agent = _text(values.get("NguoiNop_HoTen"))
    return bool(agent and _fold(agent) != _fold(_text(values.get("ChuHoSo_HoTen"))))


def noi_dung(values: dict) -> str | None:
    """Nội dung yêu cầu: nguyên văn Đơn (bỏ chữ gõ lặp); Đơn không có thì ghép tên thủ tục + thửa đất."""
    text = _text(values.get("Don_NoiDungDeNghi"))
    if text:
        text = _REPEATED_WORD.sub(r"\1", re.sub(r"\.{3,}|…+", " ", text))
        return " ".join(text.split()).strip(" ,;") or None
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    where = ", ".join(part for part in (f"thửa đất số {so_thua}" if so_thua else "",
                                         f"tờ bản đồ số {so_to}" if so_to else "") if part)
    return f"{NOI_DUNG_THU_TUC} tại {where}" if where else None


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()

    def add(name: str, value: Any, *, default: bool = False) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        item = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": value}
        if default:
            item["default"] = True
        out.append(item)
        seen.add(name)

    def add_person(prefix: dict[str, str], who: dict[str, Any]) -> None:
        for key in ("number", "issued", "issuer", "name", "birthday", "gender", "email", "phone"):
            add(prefix[key], who[key])
        area = who["area"]
        # Chỉ có tỉnh mà thiếu cả phường/xã lẫn chi tiết thì nhiều khả năng là tỉnh đoán -> bỏ cả cụm.
        if area and (_text(area.get("xa")) or _text(area.get("diaChi"))):
            add(prefix["province"], _province(area))
            add(prefix["district"], _ward(area))
            add(prefix["address"], _text(area.get("diaChi")))

    owner = person(values, "ChuHoSo")
    is_authorized = authorized(values) and not submitter_is_declarant(options, owner["name"])
    applicant = person(values, "NguoiNop") if is_authorized else owner
    if not owner["name"]:
        warnings.append("Thiếu tên chủ hồ sơ (người sử dụng đất/người đề nghị).")
    if is_authorized and not applicant["phone"] and owner["phone"]:
        # Số điện thoại là ô bắt buộc; bên được ủy quyền không ghi số thì dùng số liên hệ trên Đơn.
        applicant = {**applicant, "phone": owner["phone"]}
        warnings.append("Giấy ủy quyền không ghi số điện thoại người nộp — đã điền số liên hệ trên Đơn, cán bộ sửa nếu "
                        "người nộp có số khác.")

    # --- Phần I: người nộp ---
    add_person({"number": "data[identityNumber]", "issued": "data[identityDate]", "issuer": "data[identityAgency]",
                "name": "data[fullname]", "birthday": "data[birthday]", "gender": "data[gender]",
                "email": "data[email]", "phone": "data[phoneNumber]", "address": "data[address]",
                "province": "data[province]", "district": "data[district]"}, applicant)

    # --- Phần II: chủ hồ sơ ---
    add("data[isOwnerDossier]", not is_authorized)
    if not is_authorized:
        add("data[isCheckPostOfficerQBH]", True)
    add_person({"number": "data[ownerIdentityNumber]", "issued": "data[ownerIdentityDate]",
                "issuer": "data[ownerIdentityAgency]", "name": "data[ownerFullname]", "birthday": "data[ownerBirthday]",
                "gender": "data[ownerGender]", "email": "data[ownerEmail]", "phone": "data[ownerPhoneNumber]",
                "address": "data[ownerAddress]", "province": "data[province1]", "district": "data[district1]"}, owner)

    # --- Phần III: nội dung yêu cầu ---
    add("data[noidungyeucaugiaiquyet]", noi_dung(values))

    # --- Phần IV: eform vợ/chồng + thửa đất (chỉ từ nguồn thửa đất, không lấy nơi cư trú thay) ---
    add("data[test1]", _identity(values.get("VoChong_SoDinhDanh")))
    add("data[test2]", _name(values.get("VoChong_HoTen")))
    add("data[diaChiThuaDat]", place_text(_area(values.get("ThuaDat_DiaChi"))))
    add("data[test4]", _parcel_number(values.get("ThuaDat_SoTo")))
    add("data[test5]", _parcel_number(values.get("ThuaDat_SoThua")))

    # Ô chữ/ngày thiếu nguồn -> TRỐNG; tài khoản chính là người nộp thì giữ Phần I cổng đổ sẵn.
    keep_part_one = account_is_applicant(options, applicant["number"])
    for name in BLANK_PART_ONE + BLANK_PART_TWO:
        if name in seen or (keep_part_one and name in BLANK_PART_ONE):
            continue
        item = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": "", "clear": True}
        if name in REQUIRED_BLANK:
            item["markEmpty"] = True
        out.append(item)
        seen.add(name)
    return out, warnings
