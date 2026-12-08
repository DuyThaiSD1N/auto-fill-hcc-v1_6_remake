"""Map fact Đơn + Phiếu + Giấy xác nhận + CT07 + CCCD sang Form.io của thủ tục 1.010821.

Phần I / Phần II cùng tập ô và cùng hai chế độ người nộp với cấp trích lục hồ sơ người có công nên bọc mapper đó
(cap_trich_luc_sao_ho_so_nguoi_co_cong.process.mapper): mốc tài khoản đăng nhập quyết định tự nộp / nộp thay; bật "Lấy
người nộp theo tờ khai" (options.submitterMode="owner_as_submitter") thì Phần I ghi theo người làm đơn kể cả ô khoá. Khác
theo file mapping của thủ tục này:
- Chủ hồ sơ = người làm đơn (bộ miễn, giảm học phí NĐ 238: người học). Đơn không đọc được người làm đơn thì lấy người đề
  nghị (mục 2 Mẫu 20), rồi người có công (mục 1).
- Nơi thường trú: Xác nhận thông tin về cư trú CT07 (địa danh hiện hành, giấy của cơ quan cư trú) → Đơn → CCCD (thẻ in
  địa danh trước sắp xếp). CT07 và Đơn lệch số nhà thì lấy CT07 + cảnh báo.
- eForm Mẫu 20 dùng LẠI tên ô của Phần I → Phần I phát ``occurrence`` 0, eForm ``occurrence`` 1. Mục người có công chỉ
  điền khi hồ sơ có người có công; không có (bộ NĐ 238) thì xoá ngày sinh cổng tự đổ theo tài khoản + cảnh báo các ô bắt
  buộc. Người đề nghị: mục 2 Mẫu 20; không có người có công thì theo chủ hồ sơ (file mapping), quê quán theo CT07.
- Hình thức nhận: ô tích trên Mẫu 20, không có thì có số tài khoản → "Qua Tài khoản cá nhân". eForm không có ô số tài
  khoản → số tài khoản / ngân hàng / chủ tài khoản ghi vào "Ghi chú".
- Bảng "Đề nghị giải quyết chế độ ưu đãi trong giáo dục đào tạo đối với": chép bảng Mẫu 20; không có bảng thì một dòng
  người học = chủ hồ sơ.
- Bảng "Hồ sơ kèm theo gồm": mọi giấy tờ có trong hồ sơ theo thứ tự (HoSo_GiayTo), tối đa 12 dòng.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines._shared.area_remap import province_label
from app.pipelines.cap_trich_luc_sao_ho_so_nguoi_co_cong.process import mapper as trich_luc
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.process.mapper import (
    _area,
    _by_name,
    _date,
    _fold,
    _gender,
    _gender_from_identity,
    _identity,
    _issuer,
    _phone,
    _text,
)

from .schema import AREA_FACTS, MAX_HO_SO_ROWS, MAX_HOC_SINH, SHARED_NAMES, UI_COMP_BY_NAME

DON_TITLE = "Đơn đề nghị"
NOI_DUNG = "Đề nghị giải quyết chế độ hỗ trợ theo học cho"
_HO_SO = "data[hoSoDinhKem]"
_FULL_DATE = re.compile(r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{4}\b")
_PERSON = ("HoTen", "NgaySinh", "GioiTinh", "SoDinhDanh", "NgayCap", "NoiCap", "DienThoai")
_NCC_REQUIRED = (("NCC_HoTen", "họ tên"), ("NCC_NgaySinh", "ngày sinh"), ("NCC_SoDinhDanh", "CCCD"),
                 ("NCC_NgayCap", "ngày cấp"), ("NCC_NoiCap", "nơi cấp"), ("NCC_LoaiDoiTuong", "loại đối tượng"),
                 ("NCC_SoHoSo", "số hồ sơ"), ("NCC_NoiQuanLy", "nơi quản lý hồ sơ"))


def _with_detail_key(item: dict) -> dict:
    """Compact prompt trả chi tiết dưới xã ở "chiTietDuoiXa"; helper _area dùng chung chỉ đọc "diaChi"."""
    value = item.get("value")
    if item.get("name") in AREA_FACTS and isinstance(value, dict) and value.get("chiTietDuoiXa") \
            and not value.get("diaChi"):
        return {**item, "value": {**value, "diaChi": value["chiTietDuoiXa"]}}
    return item


def _display_name(value: str | None) -> str | None:
    """"KIT PHI HẢI" -> "Kit Phi Hải" cho câu ghi chú; tên đã viết thường giữ nguyên."""
    return value.title() if value and value.isupper() else value


def _sentence(value: Any) -> str | None:
    """"CÔNG NGHỆ THÔNG TIN (UDPM)" -> "Công nghệ thông tin (UDPM)": chữ IN HOA về câu thường, giữ phần trong ngoặc."""
    text = _text(value)
    if not text or not text.isupper():
        return text
    out = "".join(part if part.startswith("(") else part.lower() for part in re.split(r"(\([^)]*\))", text))
    return out[:1].upper() + out[1:]


def _school(value: Any) -> str | None:
    text = _text(value)
    if not text:
        return None
    text = _display_name(text) or text
    return text if _fold(text).startswith("truong") else f"Trường {text}"


def _end(text: str) -> str:
    return text if text.endswith((".", "!", "?")) else text + "."


def _item(item: Any, *keys: str) -> str | None:
    if not isinstance(item, dict):
        return None
    return next((_text(item.get(key)) for key in keys if _text(item.get(key))), None)


def _rows(value: Any) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _kind(value: Any) -> str:
    folded = _fold(value)
    if "chung thuc" in folded:
        return "Bản sao chứng thực"
    if "sao" in folded:
        return "Bản sao"
    return "Bản chính"


def _digits(value: Any) -> str | None:
    text = re.sub(r"\D+", "", str(_text(value) or ""))
    return text or None


def _fill_don(fields: list[dict], values: dict) -> list[dict]:
    """Đơn không đọc được người làm đơn → người đề nghị (mục 2 Mẫu 20), rồi người có công (mục 1)."""
    if _text(values.get("Don_HoTen")) or _identity(values.get("Don_SoDinhDanh")):
        return fields
    prefix = "DeNghi_" if _text(values.get("DeNghi_HoTen")) else "NCC_" if _text(values.get("NCC_HoTen")) else None
    if not prefix:
        return fields
    extra = [{"name": f"Don_{key}", "value": values[f"{prefix}{key}"]} for key in _PERSON
             if values.get(f"{prefix}{key}") not in (None, "", {}, [])]
    if prefix == "DeNghi_" and values.get("DeNghi_NoiThuongTru"):
        extra.append({"name": "Don_NoiThuongTru", "value": values["DeNghi_NoiThuongTru"]})
    return [item for item in fields if not str(item.get("name")).startswith("Don_")] + extra


def _detail_key(area: dict | None) -> str:
    return re.sub(r"[^0-9a-z]+", "", _fold((area or {}).get("diaChi")))


def _residence(fields: list[dict], values: dict) -> tuple[list[dict], list[str]]:
    """CT07 (địa danh hiện hành) → Đơn → CCCD: bỏ nơi cư trú trên thẻ khi đã có nguồn mới để mapper 1.010828 lấy đúng."""
    cu_tru, don = _area(values.get("CuTru_NoiThuongTru")), _area(values.get("Don_NoiThuongTru"))
    warnings: list[str] = []
    if cu_tru and _text(cu_tru.get("xa")):
        if don and _detail_key(don) and _detail_key(cu_tru) and _detail_key(don) != _detail_key(cu_tru):
            warnings.append(f"Địa chỉ thường trú trên Đơn ('{don.get('diaChi')}') khác Xác nhận thông tin về cư trú "
                            f"('{cu_tru.get('diaChi')}') — đã lấy theo Xác nhận cư trú, cần đối chiếu lại.")
        keep = [item for item in fields if item.get("name") not in ("Don_NoiThuongTru", "Person1_NoiCuTru")]
        return keep + [{"name": "Don_NoiThuongTru", "value": values["CuTru_NoiThuongTru"]}], warnings
    if don and _text(don.get("xa")):
        return [item for item in fields if item.get("name") != "Person1_NoiCuTru"], warnings
    return fields, warnings


def _join(*parts: Any) -> str | None:
    return ", ".join(p for p in (_text(part) for part in parts) if p) or None


def ghi_chu(values: dict, student: str | None, has_ncc: bool) -> str | None:
    student = _display_name(student)
    if not student:
        return None
    text = f"{NOI_DUNG} {student}"
    bits = [_school(values.get("Hoc_Truong"))]
    for label, key in (("ngành", "Hoc_Nganh"), ("trình độ", "Hoc_TrinhDo"), ("khóa", "Hoc_KhoaHoc")):
        value = _sentence(values.get(key))
        bits.append(f"{label} {value}" if value else None)
    term = _text(values.get("Hoc_HocKy"))
    if term and not _fold(term).startswith(("hk", "hoc ky")):
        term = f"học kỳ {term}"
    year = _text(values.get("Hoc_NamHoc"))
    bits.append(" ".join(p for p in (term, f"năm học {year}" if year else None) if p) or None)
    bits = [bit for bit in bits if bit]
    if bits:
        text += " – " + ", ".join(bits)
    text = _end(text)
    if has_ncc:
        ncc = _display_name(_text(values.get("NCC_HoTen")))
        kind = _text(values.get("NCC_LoaiDoiTuong"))
        if ncc:
            text += f" Người có công: {ncc}" + (f" ({kind})" if kind else "") + "."
    target = _text(values.get("Don_DoiTuong"))
    if target:
        text += " " + _end(f"Đối tượng: {target}")
    decision = _text(values.get("QD_So"))
    if decision:
        issued = _date(values.get("QD_Ngay"))
        text += f" Quyết định số {decision}" + (f" ngày {issued}" if issued else "") + "."
    account = _digits(values.get("TK_So"))
    if account:
        bank, holder = _text(values.get("TK_NganHang")), _text(values.get("TK_ChuTaiKhoan"))
        text += f" Nhận qua tài khoản {account}" + (f" – {bank}" if bank else "") \
            + (f", chủ tài khoản {_display_name(holder)}" if holder else "") + "."
    return text


def ho_so_rows(values: dict) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in _rows(values.get("HoSo_GiayTo")):
        title = _item(item, "ten", "tenGiayTo", "name")
        key = _fold(title)
        if not title or key in seen:
            continue
        seen.add(key)
        rows.append((title, _kind(_item(item, "loaiBan", "kind"))))
    if not rows and (_text(values.get("Don_HoTen")) or _identity(values.get("Don_SoDinhDanh"))):
        rows.append((DON_TITLE, "Bản chính"))
    return rows[:MAX_HO_SO_ROWS]


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    fields = [_with_detail_key(item) for item in fields]
    values = _by_name(fields)
    fields = _fill_don(fields, values)
    values = _by_name(fields)
    source, residence_warnings = _residence(fields, values)
    out, warnings = trich_luc.enrich(source, options)
    warnings.extend(residence_warnings)
    out = [item for item in out if not item["name"].startswith(_HO_SO)]
    for item in out:
        if item["name"] in SHARED_NAMES:
            item["occurrence"] = 0
    owner = {item["name"]: item.get("value") for item in out if item["name"].startswith("data[owner")}
    seen = {(item["name"], item.get("occurrence")) for item in out}

    def add(name: str, value: Any, occurrence: int | None = None) -> None:
        if value in (None, "", {}, []) or (name, occurrence) in seen:
            return
        field = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": value}
        if occurrence is not None:
            field["occurrence"] = occurrence
        out.append(field)
        seen.add((name, occurrence))

    def clear(name: str, occurrence: int) -> None:
        if (name, occurrence) in seen:
            return
        out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": "", "occurrence": occurrence,
                    "clear": True, "markEmpty": True})
        seen.add((name, occurrence))

    # --- eForm Mẫu 20, 1. Thông tin về người có công (ô trùng tên Phần I → occurrence 1) ---
    has_ncc = any(_text(values.get(key)) for key in ("NCC_HoTen", "NCC_SoDinhDanh", "NCC_SoHoSo"))
    if has_ncc:
        ncc_identity = _identity(values.get("NCC_SoDinhDanh"))
        add("data[fullname]", _text(values.get("NCC_HoTen")), 1)
        birthday = _date(values.get("NCC_NgaySinh"))
        if birthday:
            add("data[birthday]", birthday, 1)
        else:
            clear("data[birthday]", 1)
        add("data[gender]", _gender(values.get("NCC_GioiTinh")) or _gender_from_identity(ncc_identity), 1)
        add("data[identityNumber]", ncc_identity, 1)
        add("data[identityDate]", _date(values.get("NCC_NgayCap")), 1)
        add("data[identityAgency]", _issuer(values.get("NCC_NoiCap")) or _text(values.get("NCC_NoiCap")))
        add("data[textField]", _phone(values.get("NCC_DienThoai")))
        add("data[la]", _text(values.get("NCC_LoaiDoiTuong")))
        add("data[tyLeTonThuong]", _text(values.get("NCC_TyLeTonThuong")))
        add("data[soHoSo]", _text(values.get("NCC_SoHoSo")))
        add("data[noiQuanLy]", _text(values.get("NCC_NoiQuanLy")))
        missing = [label for key, label in _NCC_REQUIRED if not _text(values.get(key))]
        if missing:
            warnings.append("Chưa đọc được " + ", ".join(missing) + " của người có công — mục '1. Thông tin về người có "
                            "công' của tờ khai bắt buộc, cần tự nhập.")
    else:
        # Cổng tự đổ ngày sinh tài khoản vào ô người có công → xoá, không để ngày của người khác.
        clear("data[birthday]", 1)
        warnings.append("Hồ sơ không có thông tin người có công (Đơn Mẫu số 20 mục 1) — mục '1. Thông tin về người có "
                        "công' của tờ khai (họ tên, ngày sinh, CCCD, ngày cấp, nơi cấp, loại đối tượng, số hồ sơ, nơi "
                        "quản lý hồ sơ — đều bắt buộc) để trống, cần tự nhập hoặc xác nhận đúng thủ tục trước khi nộp.")

    # --- Thông tin về người đề nghị ---
    if _text(values.get("DeNghi_HoTen")):
        identity = _identity(values.get("DeNghi_SoDinhDanh"))
        person = {
            "name": _text(values.get("DeNghi_HoTen")), "birthday": _date(values.get("DeNghi_NgaySinh")),
            "gender": _gender(values.get("DeNghi_GioiTinh")) or _gender_from_identity(identity), "identity": identity,
            "date": _date(values.get("DeNghi_NgayCap")),
            "issuer": _issuer(values.get("DeNghi_NoiCap")) or _text(values.get("DeNghi_NoiCap")),
            "phone": _phone(values.get("DeNghi_DienThoai")), "relation": _text(values.get("DeNghi_QuanHe")),
        }
        home = _area(values.get("DeNghi_QueQuan"))
        residence = _area(values.get("DeNghi_NoiThuongTru"))
        residence_cells = ((province_label(residence.get("tinh")), _text(residence.get("xa")),
                            trich_luc._street_or_area(residence)) if residence else (None, None, None))
    elif not has_ncc:
        person = {
            "name": owner.get("data[ownerFullname]"), "birthday": owner.get("data[ownerBirthday]"),
            "gender": owner.get("data[ownerGender]"), "identity": owner.get("data[ownerIdentityNumber]"),
            "date": owner.get("data[ownerIdentityDate]"), "issuer": owner.get("data[ownerIdIssuePlace]"),
            "phone": owner.get("data[ownerPhoneNumber]"), "relation": None,
        }
        home = _area(values.get("Don_QueQuan"))
        residence_cells = (owner.get("data[ownerProvince]"), owner.get("data[ownerDistrict]"),
                           owner.get("data[ownerAddress]"))
    else:
        person, home, residence_cells = None, None, (None, None, None)
    if person:
        add("data[fullname1]", person["name"])
        add("data[birthday1]", person["birthday"])
        add("data[gender1]", person["gender"])
        add("data[identityNumber1]", person["identity"])
        add("data[identityDate1]", person["date"])
        add("data[identityAgency1]", person["issuer"])
        add("data[phoneNumber1]", person["phone"])
        add("data[la1]", person["relation"])
        if home:
            add("data[province]", province_label(home.get("tinh")), 1)
            add("data[district]", _text(home.get("xa")), 1)
            add("data[address]", _text(home.get("diaChi")), 1)
            if _text(home.get("tinh")) and not _text(home.get("xa")):
                warnings.append("Quê quán của người đề nghị trên giấy tờ chỉ ghi tới tỉnh — ô 'Quê quán: Phường/Xã' để "
                                "trống, cần tự chọn nếu cổng yêu cầu.")
        for name, value in zip(("data[province1]", "data[district1]", "data[address1]"), residence_cells):
            add(name, value)

    # --- 2. Hình thức nhận trợ cấp ưu đãi ---
    how = _fold(values.get("NhanTroCap"))
    account = _digits(values.get("TK_So"))
    if "truc tiep" in how:
        add("data[trucTiep]", True)
    elif "tai khoan" in how or account:
        add("data[quaTK]", True)
        if account:
            warnings.append(f"Đã tích 'Qua Tài khoản cá nhân'; tờ khai không có ô số tài khoản nên số tài khoản {account} "
                            "được ghi ở 'Ghi chú' — nếu cổng hiện ô tài khoản thì nhập lại.")

    # --- Đề nghị giải quyết chế độ ưu đãi trong giáo dục đào tạo đối với ---
    students = [{"hoTen": _item(item, "hoTen", "hoVaTen"), "ngaySinh": _item(item, "ngaySinh", "ngayThangNamSinh"),
                 "soGiayTo": _item(item, "soGiayTo", "soCCCD", "cccd"),
                 "noiThuongTru": _item(item, "noiThuongTru", "noiDangKyThuongTru", "diaChi"),
                 "quanHe": _item(item, "quanHe", "quanHeVoiNguoiCoCong")}
                for item in _rows(values.get("HocSinh"))][:MAX_HOC_SINH]
    students = [row for row in students if row["hoTen"]]
    if not students and owner.get("data[ownerFullname]"):
        students = [{"hoTen": owner.get("data[ownerFullname]"), "ngaySinh": owner.get("data[ownerBirthday]"),
                     "soGiayTo": owner.get("data[ownerIdentityNumber]"),
                     "noiThuongTru": _join(owner.get("data[ownerAddress]"), owner.get("data[ownerDistrict]"),
                                           owner.get("data[ownerProvince]")), "quanHe": None}]
        if has_ncc:
            warnings.append("Chưa đọc được bảng 'Đề nghị giải quyết chế độ ưu đãi trong giáo dục đào tạo đối với' của Đơn "
                            "Mẫu 20 — đã ghi một dòng theo chủ hồ sơ, cần đối chiếu lại.")
    year_only = []
    for index, row in enumerate(students):
        base = f"data[dataGrid][{index}]"
        add(f"{base}[textField1]", row["hoTen"])
        born = row["ngaySinh"]
        if born and _FULL_DATE.search(born):
            add(f"{base}[birthday1]", _date(born))
        elif born:
            year_only.append(f"dòng {index + 1} ({row['hoTen']}: {born})")
        add(f"{base}[textField3]", row["soGiayTo"])
        add(f"{base}[textArea]", row["noiThuongTru"])
        add(f"{base}[textField4]", row["quanHe"])
    if year_only:
        warnings.append("Ô 'Ngày tháng năm sinh' của bảng người được đề nghị là lịch, giấy chỉ ghi năm sinh ở "
                        + ", ".join(year_only) + " — để trống, cán bộ chọn ngày nếu cổng bắt buộc.")

    # --- Phần II: Ghi chú + Hồ sơ kèm theo gồm ---
    add("data[ghiChu]", ghi_chu(values, students[0]["hoTen"] if students else None, has_ncc))
    for index, (title, kind) in enumerate(ho_so_rows(values)):
        add(f"{_HO_SO}[{index}][textField1]", title)
        add(f"{_HO_SO}[{index}][textField2]", kind)
    return out, warnings
