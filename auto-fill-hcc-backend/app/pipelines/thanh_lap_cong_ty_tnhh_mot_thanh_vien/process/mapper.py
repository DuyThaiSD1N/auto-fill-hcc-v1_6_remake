"""Map facts "thành lập công ty TNHH một thành viên" (2.001583) sang field UI của MỘT trang WebForms.

Tên control lấy nguyên văn từ cột "formcontrolname / field-key" của file mapping 12 sheet (đọc từ HTML thật của cổng
dangkyquamang.dkkd.gov.vn, hồ sơ loại hình LLC1). Các trang chung với TNHH hai thành viên (địa chỉ, ngành nghề, tên, vốn,
người đại diện, thuế, BHXH, người nộp) dùng cùng control; khác ở:
  - trang "Thông tin về chủ sở hữu" (Information_of_owner.aspx, khối ``OWN_PCtl``) thay cho danh sách thành viên;
  - DOM của bản này viết khối liên hệ trụ sở là ``DCONTClt`` và ba checkbox trang thuế đuôi ``_IDld`` → khai bản theo
    mapping làm tên chính, bản viết kia làm alias.
Ô cổng để sẵn (radio "Chủ sở hữu là: Cá nhân", ô "Sửa đổi dữ liệu" đã tích, "Địa chỉ liên lạc: Trùng địa chỉ thường trú")
KHÔNG đụng: đổi chúng là postback thay khối.
"""

from __future__ import annotations

from typing import Any

from app.pipelines._shared.area_remap import remap_area
from app.pipelines._shared.formatting import normalize_date
from app.pipelines.thanh_lap_ctythnn_2_nguoi.process.mapper import (
    _CAPITAL_ASSET_ROWS,
    _CAPITAL_SOURCE_ROWS,
    _SOCIAL_INSURANCE_BY_LABEL,
    _TAX_METHOD_BY_LABEL,
    _ZONE_FIELD_BY_LABEL,
    _business_line_items,
    _by_name,
    _clean_city,
    _clean_ward,
    _digits,
    _email,
    _fold,
    _gender_code,
    _main_business_code,
    _number,
    _phone,
    _ratio,
    _row_by_kind,
    _rows,
    _text,
)
from app.pipelines.thanh_lap_cong_ty_tnhh_mot_thanh_vien.process.schema import DEFAULT_PAGE, PAGES

# Chữ "Không áp dụng"/"Không có" chép từ giấy không phải giá trị.
_NONE_WORDS = {"khong ap dung", "khong co", "khong", "khong ap dung da ke khai so dinh danh ca nhan"}

# Dropdown tiền tố tên (DROP_NAME_TYPE) của cổng chỉ có hai lựa chọn.
_NAME_TYPES = ("CÔNG TY TRÁCH NHIỆM HỮU HẠN", "CÔNG TY TNHH")


def _val(value: Any) -> str:
    text = _text(value)
    return "" if _fold(text).strip(" .()") in _NONE_WORDS else text


def _addr(value: Any) -> dict[str, str]:
    """Địa chỉ LLM trả theo quy tắc chung {quocGia,tinh,xa,chiTietDuoiXa} (bản cũ ghi diaChi) → 4 ô của cổng."""
    if isinstance(value, dict):
        out = {
            "quocGia": _val(value.get("quocGia") or value.get("quoc_gia")) or "Việt Nam",
            "tinh": _clean_city(_val(value.get("tinh") or value.get("province"))),
            "xa": _clean_ward(_val(value.get("xa") or value.get("phuongXa") or value.get("ward"))),
            "diaChi": _val(value.get("chiTietDuoiXa") or value.get("diaChi") or value.get("dia_chi")
                           or value.get("address")),
        }
        remapped = remap_area(out)
        if remapped:
            out = {**out, **remapped,
                   "xa": _clean_ward(remapped.get("xa") or out.get("xa") or ""),
                   "tinh": _clean_city(remapped.get("tinh") or out.get("tinh") or "")}
        return out if any(out.get(k) for k in ("tinh", "xa", "diaChi")) else {}
    text = _val(value)
    if not text:
        return {}
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if len(parts) >= 3:
        return {"quocGia": "Việt Nam", "tinh": _clean_city(parts[-1]), "xa": _clean_ward(parts[-2]),
                "diaChi": ", ".join(parts[:-2])}
    if len(parts) == 2:
        return {"quocGia": "Việt Nam", "tinh": _clean_city(parts[-1]), "diaChi": parts[0]}
    return {"quocGia": "Việt Nam", "diaChi": text}


def _same_address(a: Any, b: Any) -> bool:
    left, right = _addr(a), _addr(b)
    return bool(left and right) and all(_fold(left.get(k)) == _fold(right.get(k)) for k in ("tinh", "xa", "diaChi"))


def _address_fields(prefix: str, value: Any) -> list[dict[str, Any]]:
    """Bốn ô địa chỉ của cổng (Quốc gia / Tỉnh / Xã / Số nhà) dưới cùng một container."""
    address = _addr(value)
    if not address:
        return []
    return [
        {"name": f"{prefix}$COUNTRY_IDFld", "comp": "dom-select", "value": address.get("quocGia") or "Việt Nam"},
        {"name": f"{prefix}$CITY_IDFld", "comp": "dom-select", "value": address.get("tinh")},
        {"name": f"{prefix}$WARD_IDFld", "comp": "dom-select", "value": address.get("xa")},
        {"name": f"{prefix}$STREET_NUMBERFld", "comp": "dom-input", "value": address.get("diaChi")},
    ]


def _company_name(values: dict[str, Any]) -> tuple[str, str]:
    """(tiền tố cho dropdown, tên riêng). LLM để "MTV"/"MỘT THÀNH VIÊN" ở tiền tố thì dời sang tên riêng; tên riêng còn
    dính tiền tố thì cắt bỏ."""
    prefix = _val(values.get("DoanhNghiep_TenLoaiHinh")).upper()
    name = _val(values.get("DoanhNghiep_TenRieng")).upper()
    for option in _NAME_TYPES:
        if _fold(name).startswith(_fold(option) + " "):
            name = name[len(option):].strip()
            prefix = prefix or option
            break
    chosen = next((o for o in _NAME_TYPES if _fold(prefix).startswith(_fold(o))), "")
    rest = prefix[len(chosen):].strip() if chosen else ""
    if rest and not _fold(name).startswith(_fold(rest)):
        name = f"{rest} {name}".strip()
    return chosen or "CÔNG TY TNHH", name


def _owner(values: dict[str, Any]) -> dict[str, Any]:
    """Chủ sở hữu là cá nhân (Mẫu số 2 mục 5.a). Chủ sở hữu là tổ chức → {} (khối tổ chức chưa có DOM)."""
    if values.get("ChuSoHuu_LaToChuc") is True or _fold(values.get("ChuSoHuu_LaToChuc")) in {"true", "co"}:
        return {}
    owner = {
        "fullName": _val(values.get("ChuSoHuu_HoTen")).upper(),
        "gender": _gender_code(values.get("ChuSoHuu_GioiTinh")),
        "birthDate": normalize_date(values.get("ChuSoHuu_NgaySinh")) or "",
        "docNo": _digits(values.get("ChuSoHuu_SoDinhDanh")) or _val(values.get("ChuSoHuu_SoDinhDanh")),
        "address": values.get("ChuSoHuu_DiaChi"),
        "phone": _phone(values.get("ChuSoHuu_DienThoai")),
        "fax": _val(values.get("ChuSoHuu_Fax")),
        "website": _val(values.get("ChuSoHuu_Website")),
        "email": _email(values.get("ChuSoHuu_Email")),
    }
    return owner if owner["fullName"] or owner["docNo"] else {}


def _identity_candidates(values: dict[str, Any]) -> list[dict[str, Any]]:
    """Mọi CCCD trong hồ sơ → extension chọn đúng thẻ của tài khoản đang đăng nhập."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for card in _rows(values.get("Cccd_DanhSach")):
        doc_no = _digits(card.get("soDinhDanh"))
        if not doc_no or doc_no in seen:
            continue
        seen.add(doc_no)
        out.append({
            "fullName": _text(card.get("hoTen")),
            "gender": _text(card.get("gioiTinh")),
            "birthDate": normalize_date(card.get("ngaySinh")) or "",
            "docNo": doc_no,
            "address": _addr(card.get("noiCuTru") or card.get("diaChi")),
        })
    return out


def enrich(fields: list[dict], *, page: str | None = None) -> list[dict]:
    values = _by_name(fields)
    selected_page = page or DEFAULT_PAGE
    out: list[dict] = []
    seen: set[str] = set()

    def add(name: str, comp: str, value: Any, aliases: list[str] | None = None) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        item: dict[str, Any] = {"name": name, "comp": comp, "value": value}
        if aliases:
            item["aliases"] = aliases
        out.append(item)
        seen.add(name)

    def add_address(prefix: str, value: Any) -> None:
        for field in _address_fields(prefix, value):
            add(field["name"], field["comp"], field["value"])

    if selected_page == "hinh-thuc-dang-ky":
        # Cổng chọn sẵn "Thành lập mới"; việc của trang này là Lưu để mở các trang sau.
        add("ctl00$C$REORGCtl$REORG_TYPE_IDFld", "dom-select", "Thành lập mới")

    elif selected_page == "dia-chi":
        add_address("ctl00$C$ADDRCtl", values.get("TruSo_DiaChi"))
        zones = values.get("TruSo_KhuVuc")
        for zone in (zones if isinstance(zones, list) else [zones]):
            field = _ZONE_FIELD_BY_LABEL.get(_fold(zone))
            if field:
                add(f"ctl00$C$ZONECtl${field}", "dom-checkbox", True)
        contact = "ctl00$C$DCONTClt"
        add(f"{contact}$HO_PHONEFld", "dom-input", _phone(values.get("TruSo_DienThoai")),
            aliases=["ctl00$C$DCONTCtl$HO_PHONEFld"])
        add(f"{contact}$HO_FAXFld", "dom-input", _val(values.get("TruSo_Fax")), aliases=["ctl00$C$DCONTCtl$HO_FAXFld"])
        add(f"{contact}$HO_EMAILFld", "dom-input", _email(values.get("TruSo_Email")),
            aliases=["ctl00$C$DCONTCtl$HO_EMAILFld"])
        add(f"{contact}$HO_URLFld", "dom-input", _val(values.get("TruSo_Website")),
            aliases=["ctl00$C$DCONTCtl$HO_URLFld"])

    elif selected_page == "nganh-nghe-kinh-doanh":
        items = _business_line_items(values)
        codes = [item["code"] for item in items if item["code"]]
        main_code = _main_business_code(values)
        # GridView dựng bằng postback: extension đọc __businessLines để thêm lần lượt từng mã rồi đánh dấu ngành chính.
        if codes:
            add("__businessLines", "raw", {"codes": codes, "main": main_code, "items": items})
        if main_code:
            add("ctl00$C$newBusinessLineCode", "dom-input", main_code)
        add("ctl00$C$BUSINESS_ACT_TEXTFld", "dom-input", _val(values.get("NganhNghe_NgoaiHeThong")))

    elif selected_page == "thong-tin-chu-so-huu":
        owner = _owner(values)
        person = "ctl00$C$OWN_PCtl$PERSCtl"
        if owner:
            add(f"{person}$FULL_NAMEFld", "dom-input", owner["fullName"])
            add(f"{person}$GENDER_IDFld", "dom-radio", owner["gender"])
            add(f"{person}$DATE_OF_BIRTHFld", "dom-date", owner["birthDate"])
            add(f"{person}$PERS_DOC_NOFld", "dom-input", owner["docNo"])
            add_address(f"{person}$ADDRCCtl", owner["address"])
            add(f"{person}$PHONEFld", "dom-input", owner["phone"])
            add(f"{person}$FAXFld", "dom-input", owner["fax"])
            add(f"{person}$URLFld", "dom-input", owner["website"])
            add(f"{person}$EMAILFld", "dom-input", owner["email"])

    elif selected_page == "ten-doanh-nghiep":
        prefix, name = _company_name(values)
        add("ctl00$C$DROP_NAME_TYPE", "dom-select", prefix)
        add("ctl00$C$NAMEFld", "dom-input", name)
        add("ctl00$C$NAME_FFld", "dom-input", _val(values.get("DoanhNghiep_TenNuocNgoai")))
        add("ctl00$C$SHORT_NAMEFld", "dom-input", _val(values.get("DoanhNghiep_TenVietTat")))

    elif selected_page == "thong-tin-ve-von":
        base = "ctl00$C$UC_DW_CAPITALEditCtl"
        add(f"{base}$CPT_CHARTER_AMOUNTFld", "dom-input", _number(values.get("Von_DieuLe")))
        add(f"{base}$WwWebTextBox1", "dom-input", _number(_val(values.get("Von_NgoaiTe_GiaTri"))))
        add(f"{base}$CL_CURRENCY_IDFld", "dom-select", _val(values.get("Von_NgoaiTe_LoaiTien")).upper())
        source_rows = _rows(values.get("Von_NguonVon"))
        for index, kind in enumerate(_CAPITAL_SOURCE_ROWS, start=2):
            row = _row_by_kind(source_rows, kind)
            slot = f"{base}$CtlSourceList$ctl{index:02d}"
            add(f"{slot}$RATIO_PERCENTFld", "dom-input", _ratio(row.get("tyLe")))
            add(f"{slot}$AMOUNTFld", "dom-input", _number(row.get("soTien")))
        asset_rows = _rows(values.get("Von_TaiSanGopVon"))
        for index, kind in enumerate(_CAPITAL_ASSET_ROWS, start=2):
            row = _row_by_kind(asset_rows, kind)
            slot = f"{base}$CtlList$ctl{index:02d}"
            add(f"{slot}$ASSET_RATIO_PERCENTFld", "dom-input", _ratio(row.get("tyLe")))
            add(f"{slot}$ASSET_AMOUNTFld", "dom-input", _number(row.get("giaTri")))

    elif selected_page == "nguoi-dai-dien-phap-luat":
        # Mục menu trỏ tới DANH SÁCH người đại diện (Information_of_Legal_representative.aspx): extension bấm "Tạo mới"
        # rồi điền form chi tiết — cùng khối REPCtl$PERSCtl với bản TNHH hai thành viên.
        base = "ctl00$C$REPCtl"
        person = f"{base}$PERSCtl"
        add(f"{person}$FULL_NAMEFld", "dom-input", _val(values.get("NguoiDaiDien_HoTen")).upper())
        add(f"{person}$GENDER_IDFld", "dom-radio", _gender_code(values.get("NguoiDaiDien_GioiTinh")))
        add(f"{person}$DATE_OF_BIRTHFld", "dom-date", normalize_date(values.get("NguoiDaiDien_NgaySinh")))
        add(f"{person}$PERS_DOC_NOFld", "dom-input", _digits(values.get("NguoiDaiDien_SoDinhDanh")))
        add_address(f"{person}$ADDRCCtl", values.get("NguoiDaiDien_DiaChi"))
        add(f"{person}$PHONEFld", "dom-input", _phone(values.get("NguoiDaiDien_DienThoai")))
        add(f"{person}$FAXFld", "dom-input", _val(values.get("NguoiDaiDien_Fax")))
        add(f"{person}$URLFld", "dom-input", _val(values.get("NguoiDaiDien_Website")))
        add(f"{person}$EMAILFld", "dom-input", _email(values.get("NguoiDaiDien_Email")))
        add(f"{base}$POWERSId", "dom-input", _val(values.get("NguoiDaiDien_QuyenHan")), aliases=[f"{base}$POWERSFld"])

    elif selected_page == "thong-tin-ve-thue":
        base = "ctl00$C$UC_DW_TAXEditCtl"
        # Hai lưới Giám đốc / Kế toán trưởng chỉ hiện form sau "Tạo mới" — mapping chưa có DOM nên không map.
        tax_addr = values.get("Thue_DiaChiNhanThongBao")
        if not _addr(tax_addr) or _same_address(tax_addr, values.get("TruSo_DiaChi")):
            add(f"{base}$REP_RECV_ADDR_TYPEFld", "dom-radio", "Giống địa chỉ trụ sở chính")
        else:
            add(f"{base}$REP_RECV_ADDR_TYPEFld", "dom-radio", "Địa chỉ khác")
            add_address(f"{base}$ADDRCtl", tax_addr)
        add(f"{base}$REP_RECEIVER_PHONEFld", "dom-input", _phone(values.get("Thue_DienThoai")))
        add(f"{base}$REP_RECEIVER_FAXFld", "dom-input", _val(values.get("Thue_Fax")))
        add(f"{base}$REP_RECEIVER_EMAILFld", "dom-input", _email(values.get("Thue_Email")))
        add(f"{base}$TAX_ACCOUNTING_IDFld", "dom-select", _val(values.get("Thue_HinhThucHachToan")))
        if values.get("Thue_CoBaoCaoHopNhat") is True:
            add(f"{base}$CONSOLIDATED_FINANCIAL_YN_IDld", "dom-checkbox", True,
                aliases=[f"{base}$CONSOLIDATED_FINANCIAL_YN_IDId", f"{base}$CONSOLIDATED_FINANCIAL_YN_IDIdl"])
        fiscal = values.get("Thue_NamTaiChinh") if isinstance(values.get("Thue_NamTaiChinh"), dict) else {}
        add(f"{base}$FIN_YEAR_START_DAYFld", "dom-select", _digits(fiscal.get("ngayBatDau")).lstrip("0"))
        add(f"{base}$FIN_YEAR_START_MONTHFld", "dom-select", _digits(fiscal.get("thangBatDau")).lstrip("0"))
        add(f"{base}$FIN_YEAR_END_DAYFld", "dom-select", _digits(fiscal.get("ngayKetThuc")).lstrip("0"))
        add(f"{base}$FIN_YEAR_END_MONTHFld", "dom-select", _digits(fiscal.get("thangKetThuc")).lstrip("0"))
        add(f"{base}$BUSINESS_START_DATEFld", "dom-date", normalize_date(values.get("Thue_NgayBatDauHoatDong")))
        add(f"{base}$TOTAL_OF_LABORSFld", "dom-input", _digits(values.get("Thue_SoLaoDong")))
        if values.get("TruSo_KhuVuc"):
            add(f"{base}$INDZONE_EXPZONE_YESNO_IDld", "dom-checkbox", True,
                aliases=[f"{base}$INDZONE_EXPZONE_YESNO_IDId"])
        add(f"{base}$TAX_CAL_METHOD_IDRbBox", "dom-radio",
            _TAX_METHOD_BY_LABEL.get(_fold(values.get("Thue_PhuongPhapGTGT")), ""))
        if values.get("Thue_DuAnBOT") is True:
            add("ctl00$C$IS_BOT_BT_ID_YESNO_IDld", "dom-checkbox", True,
                aliases=["ctl00$C$IS_BOT_BT_ID_YESNO_IDId", "ctl00$C$IS_BOT_BT_ID_YESNO_IDIdd"])

    elif selected_page == "thong-tin-bao-hiem-xa-hoi":
        # Extension dò radio "Phương thức đóng BHXH" (ctl00$C$PAY_INSU_METHOD_IDRbBox) theo NHÃN hiển thị.
        add("__bhxhMethod", "raw", _SOCIAL_INSURANCE_BY_LABEL.get(_fold(values.get("BHXH_PhuongThucDong")), ""))

    elif selected_page == "nguoi-nop-ho-so":
        base = "ctl00$C$PERSCtl"
        role = _fold(values.get("NguoiNop_VaiTro"))
        add("ctl00$C$PERS_SUBGroup", "dom-radio",
            "IS_AUTHORIZED_BUTTON" if "uy quyen" in role else "IS_REPRESENTATIVE_BUTTON")
        add(f"{base}$FULL_NAMEFld", "dom-input", _val(values.get("NguoiNop_HoTen")).upper())
        add(f"{base}$GENDER_IDFld", "dom-radio", _gender_code(values.get("NguoiNop_GioiTinh")))
        add(f"{base}$DATE_OF_BIRTHFld", "dom-date", normalize_date(values.get("NguoiNop_NgaySinh")))
        add(f"{base}$PERS_DOC_NOFld", "dom-input", _digits(values.get("NguoiNop_SoDinhDanh")))
        add_address(f"{base}$ADDRCCtl", values.get("NguoiNop_DiaChi"))
        add(f"{base}$PHONEFld", "dom-input", _phone(values.get("NguoiNop_DienThoai")))
        add(f"{base}$FAXFld", "dom-input", _val(values.get("NguoiNop_Fax")))
        add(f"{base}$EMAILFld", "dom-input", _email(values.get("NguoiNop_Email")))
        add("ctl00$C$POSTAL_SERVICEFld", "dom-input", _val(values.get("NguoiNop_DiaChiNhanKetQua")))
        # Nhân thân người đại diện theo pháp luật để engine đối chiếu tài khoản ĐKKD đang đăng nhập (xem bản TNHH hai
        # thành viên): đúng người đó → "người có thẩm quyền ký", người khác → "người được ủy quyền".
        legal_rep = {"fullName": _val(values.get("NguoiDaiDien_HoTen")),
                     "docNo": _digits(values.get("NguoiDaiDien_SoDinhDanh"))}
        if legal_rep["fullName"] or legal_rep["docNo"]:
            add("__legalRep", "raw", legal_rep)
        candidates = _identity_candidates(values)
        if candidates:
            add("__identityCandidates", "raw", candidates)

    return out


def enrich_all(fields: list[dict]) -> dict[str, list[dict]]:
    """Map 1 bộ facts thành field cho TẤT CẢ trang đã có đặc tả (extension lặp: fill → Lưu → trang kế)."""
    return {p["key"]: enrich(fields, page=p["key"]) for p in PAGES}
