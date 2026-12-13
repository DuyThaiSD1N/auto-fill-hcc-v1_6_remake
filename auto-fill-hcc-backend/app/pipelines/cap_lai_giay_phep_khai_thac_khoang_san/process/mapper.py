"""Map facts "Cấp lại giấy phép khai thác khoáng sản" (1.116659) → Form.io data[...] (cổng Bộ Công Thương).

Field-key TRÙNG giữa form tài khoản và tờ khai Mẫu 03 (chonDoiTuong/fullname/address/phoneNumber) → occurrence 0 = khối
tài khoản, 1 = tờ khai. Khối tài khoản lấy từ CCCD CHỈ khi CCCD khớp tài khoản đang đăng nhập (options.formContext: họ tên
+ số định danh), như 2.000004 cùng cổng. Ô "Điện thoại" / "Thư điện tử" của tài khoản là đầu mối liên hệ hồ sơ → theo file
mapping lấy số / email của tổ chức đề nghị (CCCD không in).

Ô số lượng của tờ khai là input number pattern [0-9.]*: "2.465.000 m³" → "2465000" + đơn vị "m³" ở select bên cạnh;
"11,34 ha" → "11.34"; mức sâu "+291" → "291" (không gõ được dấu).
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines._shared.area_remap import canonical_province, remap_area
from app.pipelines._shared.compact_agent.issuer import normalize_issuer
from app.pipelines.cap_lai_giay_phep_khai_thac_khoang_san.process.schema import UI_COMP_BY_NAME
from app.pipelines.dang_ky_khuyen_mai_may_rui.process.mapper import (
    _account_anchor,
    _area,
    _area_label,
    _date,
    _digits,
    _fold,
    _full_address,
    _identity,
    _matches_account,
    _phone,
    _tax_code,
    _text,
)

_ACCOUNT = 0
_DECLARATION = 1
_DEFAULT_REQUEST = "Đề nghị cấp lại giấy phép khai thác khoáng sản"
_TO_CHUC = "Tổ chức"
_CA_NHAN = "Cá nhân"
_ORG_PREFIXES = ("cong ty", "tong cong ty", "doanh nghiep", "hop tac xa", "chi nhanh", "xi nghiep", "lien hiep")

# Đơn vị theo option select của cổng (file mapping): khối lượng tấn / m³; công suất tấn/năm / m³/năm; diện tích ha / km²
# / m²; thời gian năm / tháng.
_VOLUME_UNITS = (("m3", "m³"), ("m³", "m³"), ("met khoi", "m³"), ("tan", "tấn"))
_AREA_UNITS = (("km2", "km²"), ("km²", "km²"), ("m2", "m²"), ("m²", "m²"), ("ha", "ha"), ("hec ta", "ha"),
               ("hecta", "ha"))
_TIME_UNITS = (("thang", "tháng"), ("nam", "năm"))


def _by_name(fields: list[dict]) -> dict:
    return {f["name"]: f["value"] for f in fields if f.get("value") not in (None, "", {}, [])}


def _multiline(value: Any) -> str | None:
    if value in (None, "", {}, []) or isinstance(value, dict):
        return None
    lines = [" ".join(line.split()) for line in str(value).splitlines()]
    text = "\n".join(line for line in lines if line).strip()
    return text or None


def _cap_first(value: Any) -> str | None:
    text = _text(value)
    return text[:1].upper() + text[1:] if text else None


def _low_first(value: Any) -> str | None:
    text = _text(value)
    return text[:1].lower() + text[1:] if text else None


def _number(value: Any) -> str | None:
    """Số đầu tiên trong chuỗi → dạng ô number của cổng (chỉ chữ số và dấu chấm thập phân).

    Kiểu Việt: dấu chấm phân cách nghìn, dấu phẩy thập phân ("2.465.000" → "2465000", "11,34" → "11.34"). Chỉ có dấu chấm
    mà không đúng nhóm nghìn ("2.5") thì coi là thập phân. Số âm không gõ được vào ô → None.
    """
    text = str(value or "").replace(" ", "")
    match = re.search(r"([+-]?)(\d[\d.,]*)", text)
    if not match or match.group(1) == "-":
        return None
    token = match.group(2).rstrip(".,")
    if "," in token:
        whole, _, decimal = token.partition(",")
        whole, decimal = whole.replace(".", ""), decimal.replace(",", "").replace(".", "")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", token):
        whole, decimal = token.replace(".", ""), ""
    else:
        whole, _, decimal = token.partition(".")
        decimal = decimal.replace(".", "")
    whole = whole.lstrip("0") or "0"
    decimal = decimal.rstrip("0")
    return f"{whole}.{decimal}" if decimal else whole


def _unit(value: Any, table: tuple[tuple[str, str], ...]) -> str | None:
    """Đơn vị in NGAY SAU con số: trong các đơn vị của bảng (fold, so trọn từ) lấy cái đứng sớm nhất — "11,34 ha
    (113.350 m²)" là ha, không phải m² trong ngoặc."""
    text = _fold(re.sub(r"^[^\d]*[+-]?\d[\d.,\s]*", "", str(value or "")))
    text = text.replace("³", "3").replace("²", "2")
    best: tuple[int, str] | None = None
    for needle, label in table:
        pattern = re.escape(_fold(needle).replace("³", "3").replace("²", "2"))
        match = re.search(rf"(?<![a-z0-9]){pattern}(?![a-z0-9])", text)
        if match and (best is None or match.start() < best[0]):
            best = (match.start(), label)
    return best[1] if best else None


def _quantity(value: Any, table: tuple[tuple[str, str], ...]) -> tuple[str | None, str | None]:
    return _number(value), _unit(value, table)


def _rate_unit(value: Any) -> str | None:
    unit = _unit(value, _VOLUME_UNITS)
    return f"{unit}/năm" if unit else None


def _doi_tuong(values: dict) -> str | None:
    raw = _fold(values.get("DeNghi_DoiTuong"))
    if "to chuc" in raw or "doanh nghiep" in raw:
        return _TO_CHUC
    if "ca nhan" in raw:
        return _CA_NHAN
    name = _fold(values.get("DeNghi_Ten"))
    if values.get("DeNghi_SoDKDN") or values.get("DeNghi_SoGiayPhepDauTu") or name.startswith(_ORG_PREFIXES):
        return _TO_CHUC
    return _CA_NHAN if name else None


def _place_phrase(area: dict | None) -> str | None:
    """"xã Phú Lạc, tỉnh Thái Nguyên" cho câu nội dung yêu cầu (tiền tố viết thường như văn bản hành chính)."""
    if not area:
        return None
    parts = [_low_first(area.get("xa")), _low_first(area.get("tinh"))]
    return ", ".join(p for p in parts if p) or None


def _request_content(values: dict, area: dict | None) -> str | None:
    """Ô "Nội dung yêu cầu giải quyết" (theo mẫu file mapping): giấy phép cũ + khoáng sản + khu vực + ngày văn bản."""
    so, ngay = _text(values.get("GiayPhep_So")), _date(values.get("GiayPhep_Ngay"))
    ten_ks, khu_vuc = _low_first(values.get("KhoangSan_Ten")), _low_first(values.get("KhoangSan_KhuVuc"))
    if not (so or ten_ks):
        return None
    text = "Đề nghị cấp lại Giấy phép khai thác khoáng sản"
    text += (f" số {so}" if so else "") + (f" ngày {ngay}" if ngay else "")
    if ten_ks:
        text += f" khai thác {ten_ks}"
    where = ", ".join(p for p in (khu_vuc, _place_phrase(area)) if p)
    if where:
        text += f" tại {where}"
    ngay_lap = _date(values.get("VanBan_NgayLap"))
    return text + (f" (Văn bản đề nghị ngày {ngay_lap})" if ngay_lap else "")


def _gender(value: Any) -> str | None:
    folded = _fold(value)
    return "Nam" if folded in {"nam", "male"} else "Nữ" if folded in {"nu", "female"} else None


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[tuple[str, int | None]] = set()

    def add(name: str, value, *, occurrence: int | None = None, default: bool = False) -> None:
        key = (name, occurrence)
        if key in seen or value in (None, "", {}, []):
            return
        comp = UI_COMP_BY_NAME.get(name)
        if not comp:
            return
        item = {"name": name, "comp": comp, "value": value}
        if occurrence is not None:
            item["occurrence"] = occurrence
        if default:
            item["default"] = True
        out.append(item)
        seen.add(key)

    def warn_unreadable(label: str, raw: Any, parsed: Any) -> None:
        if raw not in (None, "") and not parsed:
            warnings.append(f"{label} đọc được \"{_text(raw)}\" nhưng không đủ chữ số — vui lòng nhập tay.")

    # === Facts bên đề nghị (chủ hồ sơ + khối tổ chức, cá nhân trên tờ khai) ===
    applicant = _text(values.get("DeNghi_Ten"))
    kind = _doi_tuong(values)
    tax = _tax_code(values.get("DeNghi_SoDKDN"))
    phone = _phone(values.get("DeNghi_DienThoai"))
    fax = _phone(values.get("DeNghi_Fax"))
    email = _text(values.get("DeNghi_Email"))
    raw_address = values.get("DeNghi_DiaChi")
    head_office = _area(raw_address)
    full_address = _full_address(raw_address, head_office)
    warn_unreadable("Số Giấy chứng nhận đăng ký doanh nghiệp", values.get("DeNghi_SoDKDN"), tax)
    warn_unreadable("Điện thoại", values.get("DeNghi_DienThoai"), phone)
    warn_unreadable("Fax", values.get("DeNghi_Fax"), fax)
    if not applicant:
        warnings.append("Không đọc được tên tổ chức, cá nhân đề nghị trên Văn bản đề nghị Mẫu 03.")

    # === Phần I: khối TÀI KHOẢN — nhân thân chỉ từ CCCD khớp tài khoản đăng nhập ===
    anchor = _account_anchor(options)
    person_name = _text(values.get("NguoiNop_HoTen"))
    person_id = _digits(values.get("NguoiNop_SoDinhDanh")) or None
    if person_name or person_id:
        if not any(anchor):
            warnings.append("Chưa đọc được tài khoản đăng nhập trên form — không điền khối thông tin tài khoản.")
        elif not _matches_account(person_name, person_id, anchor):
            warnings.append("CCCD trong hồ sơ không khớp tài khoản đăng nhập — không lấy CCCD đó cho khối thông tin tài khoản.")
        else:
            residence = _area(values.get("NguoiNop_NoiCuTru"))
            add("data[fullname]", person_name, occurrence=_ACCOUNT)
            add("data[identityNumber]", person_id)
            add("data[identityDate]", _date(values.get("NguoiNop_NgayCap")))
            issuer = _text(values.get("NguoiNop_NoiCap"))
            add("data[idIssuePlace]", normalize_issuer(issuer) if issuer else None)
            add("data[gender]", _gender(values.get("NguoiNop_GioiTinh")))
            add("data[birthday]", _date(values.get("NguoiNop_NgaySinh")))
            if residence:
                add("data[province]", _area_label(residence.get("tinh")), occurrence=_ACCOUNT)
                add("data[district]", _area_label(residence.get("xa")))
                add("data[address]", _text(residence.get("diaChi")), occurrence=_ACCOUNT)
    # Điện thoại / email tài khoản = đầu mối liên hệ hồ sơ (ô bắt buộc, cổng để trống) → của bên đề nghị.
    add("data[phoneNumber]", phone, occurrence=_ACCOUNT)
    add("data[email]", email)

    # === Khu vực mỏ (dùng cho nội dung yêu cầu + Phần IV) ===
    raw_place = values.get("KhoangSan_DiaBan")
    mine_area = None
    if isinstance(raw_place, dict) and (raw_place.get("tinh") or raw_place.get("xa")):
        mine_area = _area({"tinh": raw_place.get("tinh"), "xa": raw_place.get("xa") or raw_place.get("phuong")})

    request = _request_content(values, mine_area)
    add("data[noidungyeucaugiaiquyet]", request or _DEFAULT_REQUEST, default=not request)

    # === Phần II: CHỦ HỒ SƠ = bên đề nghị; bỏ tích để mở khối, điền tường minh ===
    add("data[isOwnerDossier]", False)
    add("data[ownerFullname]", applicant.upper() if applicant and kind == _TO_CHUC else applicant)
    # Cổng điền sẵn CCCD chủ hồ sơ = CCCD tài khoản. Chủ hồ sơ là tổ chức → ghi RỖNG; cá nhân → số CCCD của chính người
    # đề nghị (CCCD cùng tên), không có thì cũng ghi rỗng để không nộp CCCD người đăng nhập dưới tên người khác.
    owner_id = ""
    if kind == _CA_NHAN and person_id and _fold(person_name) == _fold(applicant):
        owner_id = _identity(person_id) or ""
    out.append({"name": "data[ownerIdentityNumber]", "comp": UI_COMP_BY_NAME["data[ownerIdentityNumber]"],
                "value": owner_id})
    if kind == _TO_CHUC:
        add("data[ownertaxCode]", tax)
    add("data[ownerPhoneNumber]", phone)
    add("data[ownerAddress]", full_address)

    # === Phần III: đầu văn bản + tổ chức, cá nhân đề nghị (occurrence 1 cho key trùng) ===
    place = canonical_province(_text(values.get("VanBan_DiaDanh")) or "") or _area_label((head_office or {}).get("tinh"))
    add("data[diaD]", place)
    add("data[NgayLD]", _date(values.get("VanBan_NgayLap")))
    add("data[chonDoiTuong]", kind, occurrence=_DECLARATION)
    if kind == _TO_CHUC:
        add("data[organization]", applicant.upper() if applicant else None)
        license_no = tax or _text(values.get("DeNghi_SoGiayPhepDauTu"))
        add("data[giayPhep]", license_no)
        add("data[ngayCap]", _date(values.get("DeNghi_NgayCapDKDN")))
        add("data[noiCap]", _text(values.get("DeNghi_NoiCapDKDN")))
    elif kind == _CA_NHAN:
        add("data[fullname]", applicant.upper() if applicant else None, occurrence=_DECLARATION)
    add("data[address]", full_address, occurrence=_DECLARATION)
    add("data[phoneNumber]", phone, occurrence=_DECLARATION)
    add("data[fax]", fax)

    # === Phần IV: nội dung đề nghị ===
    add("data[tenKS]", _cap_first(values.get("KhoangSan_Ten")))
    add("data[taiKT]", _cap_first(values.get("KhoangSan_KhuVuc")))
    if mine_area:
        add("data[province1]", _area_label(mine_area.get("tinh")))
        add("data[district1]", _area_label(mine_area.get("xa")))
        if mine_area.get("tinh") and not mine_area.get("xa"):
            warnings.append("Không xác định được xã nơi có mỏ (có thể là tên trước sáp nhập) — vui lòng chọn tay.")
    add("data[soGP]", _text(values.get("GiayPhep_So")))
    add("data[ngayGP]", _date(values.get("GiayPhep_Ngay")))

    for raw_key, amount_key, unit_key in (
        ("TruLuong_CongNhan", "data[trLKS]", "data[dVi]"),
        ("TruLuong_DaKhaiThac", "data[khLuong1]", "data[dViT1]"),
        ("TruLuong_ConLai", "data[khLuong2]", "data[dViT2]"),
        ("TruLuong_DuocPhep", "data[khLuong3]", "data[dViT3]"),
    ):
        amount, unit = _quantity(values.get(raw_key), _VOLUME_UNITS)
        add(amount_key, amount)
        add(unit_key, unit if amount else None)
    add("data[phPKT]", _cap_first(values.get("PhuongPhap")))
    capacity = values.get("CongSuat")
    add("data[khLuong4]", _number(capacity))
    add("data[dViT4]", _rate_unit(capacity) if _number(capacity) else None)
    area_amount, area_unit = _quantity(values.get("DienTich"), _AREA_UNITS)
    add("data[dTichKT]", area_amount)
    add("data[dViT5]", area_unit if area_amount else None)
    for raw_key, ui_key in (("MucSau_Tu", "data[tuCS]"), ("MucSau_Den", "data[denCS]")):
        raw = values.get(raw_key)
        depth = _number(raw)
        add(ui_key, depth)
        if raw not in (None, "") and not depth:
            warnings.append(f"Mức sâu khai thác \"{_text(raw)}\" là số âm — ô của cổng không nhận dấu, vui lòng nhập tay.")
    for raw_key, amount_key, unit_key in (
        ("ThoiHan", "data[thGiKT]", "data[dViKT]"),
        ("ThoiGianXDCB", "data[thGianXD]", "data[dViXD]"),
    ):
        amount, unit = _quantity(values.get(raw_key), _TIME_UNITS)
        add(amount_key, amount)
        add(unit_key, unit if amount else None)
    add("data[lyDoDN]", _multiline(values.get("LyDoCapDoi")))
    add("data[thGiDN]", _text(values.get("ThoiGianGiaHan")))
    add("data[lyDoGH]", _multiline(values.get("LyDoGiaHan")))

    # === Phần V: cam kết ===
    add("data[hoTenNguoiKy]", _text(values.get("DeNghi_NguoiKy")))

    return out, warnings
