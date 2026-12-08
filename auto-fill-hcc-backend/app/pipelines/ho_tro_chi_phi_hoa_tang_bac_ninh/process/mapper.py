"""Định tuyến dữ liệu nguồn vào hai thao tác riêng trên eForm Bắc Ninh."""

import re
import unicodedata
from typing import Any


def _values(fields: list[dict]) -> dict[str, Any]:
    return {
        field["name"]: field["value"]
        for field in fields
        if field.get("name") and field.get("value") not in (None, "", {}, [])
    }


def _text(value: Any) -> str | None:
    if value in (None, "", {}, []):
        return None
    return " ".join(str(value).replace("\n", " ").split()).strip() or None


def _truthy(value: Any) -> bool:
    if value is True or value == 1:
        return True
    return str(value or "").strip().lower() in {"true", "yes", "co", "có", "1"}


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _values(fields)
    purpose = str((options or {}).get("purpose") or "registration_form")
    if purpose == "authorized_person":
        return _authorized_fields(values)
    return _registration_fields(values)


# Có Biên bản ủy quyền thì mục II của tờ khai (người đứng ra hỏa táng) điền BÊN ỦY QUYỀN đứng đầu danh sách, không phải
# người đứng tên hợp đồng / hóa đơn (người dùng chốt 07/12/2026, req_d2dc3f07c0a6). Số tài khoản / ngân hàng vẫn theo
# nguồn cũ; ô bên ủy quyền không có (vd số điện thoại) thì để trống, không mượn của người khác.
_MUC_II_THEO_UY_QUYEN = (
    ("NguoiDungRa_HoTen", "NguoiUyQuyen_HoTen"),
    ("NguoiDungRa_NgaySinh", "NguoiUyQuyen_NgaySinh"),
    ("NguoiDungRa_SoDinhDanh", "NguoiUyQuyen_SoDinhDanh"),
    ("NguoiDungRa_NgayCap", "NguoiUyQuyen_NgayCap"),
    ("NguoiDungRa_NoiCap", "NguoiUyQuyen_NoiCap"),
    ("NguoiDungRa_DiaChiThuongTru", "NguoiUyQuyen_DiaChiThuongTru"),
    ("NguoiDungRa_SoDienThoai", "NguoiUyQuyen_SoDienThoai"),
    ("NguoiDungRa_QuanHeVoiNguoiChet", "NguoiUyQuyen_QuanHeVoiNguoiChet"),
)


def _address_text(address: Any) -> str | None:
    if not isinstance(address, dict):
        return _text(address)
    parts = [_text(address.get(key)) for key in ("diaChi", "chiTietDuoiXa", "xa", "tinh")]
    return ", ".join(part for part in parts if part) or None


def _fold(value: Any) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn").replace("Đ", "D").replace("đ", "d")
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _dia_chi_theo_bien_ban(values: dict[str, Any]) -> str | None:
    """Địa chỉ mục II theo ô "Nơi cư trú" của Biên bản. LLM hay thay bằng nơi thường trú in trên CCCD (thẻ có thể cũ,
    req_d2dc3f07c0a6: biên bản "TDP Phúc Sơn", CCCD 2021 "Khu Công Bình") → chuỗi không chứa ô biên bản thì ghép lại:
    ô biên bản + xã / tỉnh (của chuỗi cũ thì bỏ phần trước tên xã)."""
    full = _text(values.get("NguoiUyQuyen_DiaChiThuongTru"))
    cell = _text(values.get("NguoiUyQuyen_NoiCuTruBienBan"))
    if not cell or (full and _fold(cell) in _fold(full)):
        return full or _address_text(values.get("NguoiUyQuyen_ThuongTru"))
    address = values.get("NguoiUyQuyen_ThuongTru") if isinstance(values.get("NguoiUyQuyen_ThuongTru"), dict) else {}
    tail = [part for part in (_text(address.get("xa")), _text(address.get("tinh"))) if part]
    if not tail and full and "," in full:
        tail = [full.split(",", 1)[1].strip()]
    rest = [part for part in tail if _fold(part) not in _fold(cell)]
    return ", ".join([cell, *rest])


def _muc_ii_theo_uy_quyen(values: dict[str, Any]) -> dict[str, Any]:
    if not _truthy(values.get("UyQuyen_CoBienBan")):
        return values
    if not _text(values.get("NguoiUyQuyen_HoTen")) or not _text(values.get("NguoiUyQuyen_SoDinhDanh")):
        return values
    out = dict(values)
    out["NguoiUyQuyen_DiaChiThuongTru"] = _dia_chi_theo_bien_ban(values)
    for target, source in _MUC_II_THEO_UY_QUYEN:
        out[target] = out.get(source)
    return out


def _registration_fields(values: dict[str, Any]) -> tuple[list[dict], list[str]]:
    values = _muc_ii_theo_uy_quyen(values)
    # Các key semantic NgaySinh/SoCCCD/CapNgay/NoiCap/Địa chỉ bị lặp giữa mục I và II.
    # Dùng đúng name element của eForm 1.014582 để không bao giờ điền nhầm người.
    mapping = [
        ("element_75750", "Don_KinhGui"),
        ("element_75752", "NguoiChet_HoTen"),
        ("element_75753", "NguoiChet_NgaySinh"),
        ("element_75754", "NguoiChet_GioiTinh"),
        ("element_75755", "NguoiChet_DanToc"),
        ("element_75756", "NguoiChet_SoDinhDanh"),
        ("element_75757", "NguoiChet_NgayCap"),
        ("element_75758", "NguoiChet_NoiCap"),
        ("element_75759", "NguoiChet_DiaChiThuongTru"),
        ("element_75760", "NguoiChet_NgayChet"),
        ("element_75761", "KhaiTu_So"),
        ("element_75762", "KhaiTu_CoQuanCap"),
        ("element_75763", "KhaiTu_NgayCap"),
        ("element_75764", "HoaTang_ThoiGian"),
        ("element_75765", "HoaTang_DiaDiem"),
        ("element_75767", "NguoiDungRa_HoTen"),
        ("element_75768", "NguoiDungRa_NgaySinh"),
        ("element_75769", "NguoiDungRa_SoDinhDanh"),
        ("element_75770", "NguoiDungRa_NgayCap"),
        ("element_75771", "NguoiDungRa_NoiCap"),
        ("element_75772", "NguoiDungRa_DiaChiThuongTru"),
        ("element_75773", "NguoiDungRa_SoDienThoai"),
        ("element_75774", "NguoiDungRa_SoTaiKhoan"),
        ("element_75775", "NguoiDungRa_NganHang"),
        ("element_75776", "NguoiDungRa_QuanHeVoiNguoiChet"),
        ("element_75778", "Don_CoQuanDeNghi"),
        ("element_75780", "Don_NgayLap"),
    ]
    out = [
        {"name": target, "comp": "bn-input", "value": value}
        for target, source in mapping
        if (value := _text(values.get(source)))
    ]
    warnings = [] if out else ["Không bóc tách được dữ liệu của Đơn đề nghị hỗ trợ kinh phí hỏa táng."]
    return out, warnings


def _authorized_fields(values: dict[str, Any]) -> tuple[list[dict], list[str]]:
    if not _truthy(values.get("UyQuyen_CoBienBan")):
        return [], ["Không tìm thấy Biên bản/Văn bản ủy quyền trong hồ sơ."]

    out: list[dict] = []

    def add(name: str, value: Any, comp: str = "bn-input") -> None:
        value = _text(value)
        if value:
            out.append({"name": name, "comp": comp, "value": value})

    add("doiTuongKhachoTen", values.get("NguoiUyQuyen_HoTen"))
    add("doiTuongKhacgioiTinhId", values.get("NguoiUyQuyen_GioiTinh"), "bn-select")
    add("doiTuongKhacsoDinhDanh", values.get("NguoiUyQuyen_SoDinhDanh"))
    add("doiTuongKhacngayCap", values.get("NguoiUyQuyen_NgayCap"))
    add("doiTuongKhacnoiCap", values.get("NguoiUyQuyen_NoiCap"))
    add("doiTuongKhacngaySinh", values.get("NguoiUyQuyen_NgaySinh"))
    add("doiTuongKhacemail", values.get("NguoiUyQuyen_Email"))
    add("doiTuongKhacsoDienThoai", values.get("NguoiUyQuyen_SoDienThoai"))
    address = values.get("NguoiUyQuyen_ThuongTru")
    if isinstance(address, dict):
        add("doiTuongKhactinhThanhId", address.get("tinh"), "bn-select")
        add("doiTuongKhacphuongXaId", address.get("xa"), "bn-select")
        add("doiTuongKhacdiaChiChiTiet", values.get("NguoiUyQuyen_NoiCuTruBienBan") or address.get("diaChi"))

    identity = _text(values.get("NguoiUyQuyen_SoDinhDanh"))
    name = _text(values.get("NguoiUyQuyen_HoTen"))
    if not name or not identity:
        return [], ["Biên bản ủy quyền chưa cho biết đủ họ tên và CCCD của người ủy quyền."]
    return out, []
