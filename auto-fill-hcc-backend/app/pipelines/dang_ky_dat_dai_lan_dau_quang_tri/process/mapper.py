"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đăng ký đất đai, cấp GCN lần đầu, 1.013978).

Cùng template với giao đất, chuyển mục đích Quảng Trị nên dùng lại cách chia vai và xoá ô cổng đổ sẵn theo tài khoản
của mapper đó (giao_thue_chuyen_muc_dich_dat_quang_tri.process.mapper). Khác theo file mapping của thủ tục này:
- Họ tên giữ đúng chữ trên giấy (CCCD in hoa thì in hoa), không đổi kiểu chữ.
- Giới tính: giấy tờ không ghi thì suy từ chữ số thứ 4 của số định danh 12 số (chẵn: Nam, lẻ: Nữ).
- data[noidungyeucaugiaiquyet]: "Đăng ký đất đai, cấp Giấy chứng nhận quyền sử dụng đất lần đầu cho <ông/bà> <tên> –
  thửa đất số …, tờ bản đồ số …, diện tích … m² (<loại đất>), địa chỉ …; nguồn gốc: …" — mapper tự ghép.
- data[test1]/[test2] ("Số CMND" / "Họ tên"): vợ/chồng cùng đứng tên nếu có, không có thì chính chủ hồ sơ.
- data[diaChiThuaDat]: địa chỉ thửa đất một dòng, kèm "(<xã cũ> cũ)" khi Đơn ghi tên đơn vị trước sắp xếp.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import (
    _area,
    _by_name,
    _identity,
    _parcel_number,
    _province,
    _text,
    _ward,
    account_is_applicant,
    submitter_is_declarant,
)
from app.pipelines.giao_thue_chuyen_muc_dich_dat_giao_rung_gia_han_tuyen_quang.process.mapper import place_text
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.mapper import (
    BLANK_PART_ONE,
    BLANK_PART_TWO,
    REQUIRED_BLANK,
    authorized,
    person,
)

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = "Đăng ký đất đai, cấp Giấy chứng nhận quyền sử dụng đất lần đầu"


def _gender_from_identity(number: str | None) -> str | None:
    """Chữ số thứ 4 của số định danh 12 số mã giới tính + thế kỷ sinh: chẵn là Nam, lẻ là Nữ."""
    if not number or len(number) != 12 or not number.isdigit():
        return None
    return "Nam" if int(number[3]) % 2 == 0 else "Nữ"


def person_as_written(values: dict, role: str) -> dict[str, Any]:
    data = person(values, role)
    data["name"] = _text(values.get(f"{role}_HoTen"))
    data["gender"] = data["gender"] or _gender_from_identity(data["number"])
    return data


def _area_m2(value: Any) -> str | None:
    """"667,1 m2" / "667.1m²" -> "667,1"."""
    text = _text(value)
    if not text:
        return None
    match = re.search(r"\d+(?:[.,]\d+)?", text)
    return match.group(0).replace(".", ",") if match else None


def parcel_address(values: dict, *, with_old: bool) -> str | None:
    text = place_text(_area(values.get("ThuaDat_DiaChi")))
    old = _text(values.get("ThuaDat_XaCu"))
    if text and with_old and old and old.lower().removesuffix(" cũ") not in text.lower():
        text = f"{text} ({old.removesuffix(' cũ')} cũ)"
    return text


def noi_dung(values: dict, owner: dict[str, Any]) -> str:
    who = ""
    if owner["name"]:
        title = {"Nam": "ông", "Nữ": "bà"}.get(owner["gender"] or "", "")
        who = " ".join(part for part in ("cho", title, owner["name"].title()) if part)
    parts = []
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    if so_thua:
        parts.append(f"thửa đất số {so_thua}")
    if so_to:
        parts.append(f"tờ bản đồ số {so_to}")
    area, kind = _area_m2(values.get("ThuaDat_DienTich")), _text(values.get("ThuaDat_LoaiDat"))
    if area:
        parts.append(f"diện tích {area} m²" + (f" ({kind})" if kind else ""))
    address = parcel_address(values, with_old=False)
    if address:
        parts.append(f"địa chỉ {address}")
    text = " ".join(part for part in (NOI_DUNG_THU_TUC, who) if part)
    if parts:
        text += " – " + ", ".join(parts)
    origin = _text(values.get("ThuaDat_NguonGoc"))
    if origin:
        text += f"; nguồn gốc: {origin.rstrip('. ')}"
    return text + "."


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()

    def add(name: str, value: Any) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": value})
        seen.add(name)

    def add_person(prefix: str, who: dict[str, Any]) -> None:
        names = {"number": "identityNumber", "issued": "identityDate", "issuer": "identityAgency", "name": "fullname",
                 "birthday": "birthday", "gender": "gender", "email": "email", "phone": "phoneNumber"}
        for key, field in names.items():
            if prefix:  # khối chủ hồ sơ: ownerIdentityNumber, ownerFullname…
                field = "owner" + field[:1].upper() + field[1:]
            add(f"data[{field}]", who[key])
        area = who["area"]
        # Chỉ có tỉnh mà thiếu cả phường/xã lẫn chi tiết thì nhiều khả năng là tỉnh đoán -> bỏ cả cụm.
        if area and (_text(area.get("xa")) or _text(area.get("diaChi"))):
            suffix = "1" if prefix else ""
            add(f"data[province{suffix}]", _province(area))
            add(f"data[district{suffix}]", _ward(area))
            add("data[ownerAddress]" if prefix else "data[address]", _text(area.get("diaChi")))

    owner = person_as_written(values, "ChuHoSo")
    is_authorized = authorized(values) and not submitter_is_declarant(options, owner["name"])
    applicant = person_as_written(values, "NguoiNop") if is_authorized else owner
    if not owner["name"]:
        warnings.append("Thiếu tên chủ hồ sơ (người sử dụng đất đứng tên Đơn đăng ký).")
    if is_authorized and not applicant["phone"] and owner["phone"]:
        applicant = {**applicant, "phone": owner["phone"]}
        warnings.append("Giấy ủy quyền không ghi số điện thoại người nộp — đã điền số liên hệ trên Đơn, cán bộ sửa nếu "
                        "người nộp có số khác.")

    # --- Phần I: người nộp; Phần II: chủ hồ sơ ---
    add_person("", applicant)
    add("data[isOwnerDossier]", not is_authorized)
    if not is_authorized:
        add("data[isCheckPostOfficerQBH]", True)
    add_person("owner", owner)

    # --- Phần III: nội dung yêu cầu ---
    add("data[noidungyeucaugiaiquyet]", noi_dung(values, owner))

    # --- Phần IV: "Số CMND" / "Họ tên" + thửa đất ---
    spouse_name = _text(values.get("VoChong_HoTen"))
    if spouse_name:
        add("data[test1]", _identity(values.get("VoChong_SoDinhDanh")))
        add("data[test2]", spouse_name)
    else:
        add("data[test1]", owner["number"])
        add("data[test2]", owner["name"])
    add("data[diaChiThuaDat]", parcel_address(values, with_old=True))
    add("data[test4]", _parcel_number(values.get("ThuaDat_SoTo")))
    add("data[test5]", _parcel_number(values.get("ThuaDat_SoThua")))

    # Ô chữ/ngày thiếu nguồn -> TRỐNG (cổng đổ sẵn theo tài khoản); tài khoản chính là người nộp thì giữ Phần I.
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
