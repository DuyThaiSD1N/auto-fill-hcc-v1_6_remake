"""Map compact facts → Form.io data[...] cho "Cấp mới chứng chỉ hành nghề hoạt động xây dựng" (1.013237, cổng DVC Bộ
Xây dựng, eForm G17.000149).

Theo file Mapping_TTHC_CCHN_XayDung_G17.000149 (DOM thật, hai trường hợp):
- data[chonDoiTuong] phát TRƯỚC: "Tổ chức" khi hồ sơ có công văn của tổ chức đề nghị cho cán bộ (cổng mở panel doanh
  nghiệp), còn lại "Cá nhân".
- Phần I người nộp, cùng cách chọn với 1.000703 (cổng Bộ Xây dựng): người đề nghị khớp tài khoản đăng nhập (hoặc extension
  không gửi tài khoản) → Phần I theo người đề nghị; nộp thay → chỉ lấy nhân thân từ CCCD KHỚP tài khoản, không có thẻ thì
  chỉ ghi lại họ tên / số theo tài khoản. ⚑ "Lấy người nộp theo tờ khai" (options.submitterMode="owner_as_submitter"):
  bỏ mốc tài khoản, người nộp = người đề nghị; khác tài khoản thì Họ tên + số + ngày sinh phát kèm enableInput.
- Tổ chức nộp: ô "CCCD/CMND/MST" = mã số thuế, ngày cấp = ngày đăng ký lần đầu (tooltip của cổng, sheet TH B); nơi cấp
  là danh mục cơ quan cấp CCCD → không chọn, nhắc kiểm tra.
- Nơi cấp CCCD: ô chọn Phần I chốt theo ngày cấp (thẻ từ 01/7/2024 → "Bộ Công an"); ô chữ tự do của Đơn ghi nguyên văn.
- Đơn: "Tại" (cổng chọn sẵn tỉnh khác) theo địa danh Đơn; mục 9 chỉ số năm; mục 10 chứng chỉ cũ chỉ khi Đơn có; bảng quá
  trình chỉ khi cấp mới (cấp lại không kê khai — chú thích (3)); Hạng chữ số La Mã; loại đề nghị radio capMoi / capLai.
- "Ghi chú" (data[tenHoSo]) = câu tóm tắt đề nghị.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines._shared.compact_agent.issuer import default_issuer, issuer_by_issue_date, normalize_issuer
from app.pipelines.cap_giay_phep_kinh_doanh_van_tai_bang_xe_o_to.process.mapper import (
    OWNER_AS_SUBMITTER,
    _area,
    title_name,
)
from app.pipelines.cap_lai_phu_hieu_xe_oto.process.mapper import (
    _by_name,
    _date,
    _email,
    _fold,
    _identity,
    _phone,
    _province_label,
    _text,
)
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.process.mapper import _person_matches
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.process.mapper import (
    _gender,
    _gender_from_identity,
)

from .schema import C, MAX_QUA_TRINH, QUA_TRINH, UI_COMP_BY_NAME

CAP_MOI = "capMoi"
CAP_LAI = "capLai"
_KHONG = {"khong", "khong co", "-", "khong ap dung", "chua duoc cap", "chua co", "khong ke khai"}
_ROMAN = {"1": "I", "2": "II", "3": "III", "i": "I", "ii": "II", "iii": "III"}


def _person_id(value: Any) -> str | None:
    """Số định danh 12 số / CMND 9 số; hộ chiếu (có chữ) giữ nguyên chữ hoa."""
    text = _text(value)
    if not text:
        return None
    digits = _identity(text)
    if digits and len(digits) in (9, 12) and not re.search(r"[A-Za-z]", text):
        return digits
    compact = re.sub(r"[\s.]", "", text).upper()
    return compact if re.fullmatch(r"[A-Z]{1,2}\d{6,8}", compact) else None


def _not_none(value: Any) -> str | None:
    text = _text(value)
    if not text or _fold(text).strip(" .()") in _KHONG or _fold(text).startswith(("chua duoc cap", "khong co (")):
        return None
    return text


def hang(value: Any) -> str | None:
    """'Hạng III' / 'hạng 3' / 'III' → 'III'."""
    folded = _fold(value)
    if not folded:
        return None
    m = re.search(r"\b(iii|ii|i|[123])\b", folded.replace("hang", " "))
    return _ROMAN.get(m.group(1)) if m else None


def so_nam(value: Any) -> str | None:
    """'03 năm (từ tháng 09/2023 …)' → '3'; '3,5 năm' → '3.5'. Ô của cổng chỉ nhận chữ số và dấu chấm."""
    text = _text(value)
    if not text:
        return None
    m = re.search(r"\d+(?:[.,]\d+)?", text)
    if not m:
        return None
    number = m.group(0).replace(",", ".")
    whole, _, frac = number.partition(".")
    return f"{int(whole)}.{frac}" if frac else str(int(whole))


def loai_de_nghi(value: Any) -> str | None:
    folded = _fold(value).replace(" ", "_")
    if "cap_lai" in folded or folded == "caplai":
        return CAP_LAI
    if "cap_moi" in folded or folded == "capmoi":
        return CAP_MOI
    return None


def _full_address(values: dict, area: dict | None) -> str | None:
    text = _text(values.get("NguoiDeNghi_DiaChiDayDu"))
    if text:
        return text
    if not area:
        return None
    parts = [area.get("diaChi"), area.get("xa"), area.get("tinh")]
    return ", ".join(str(p).strip() for p in parts if str(p or "").strip()) or None


def _issuer_select(value: Any, ngay_cap: str | None, identity: str | None) -> str | None:
    """Ô chọn "Nơi cấp" Phần I: tên cơ quan chuẩn, thẻ cấp từ 01/7/2024 → Bộ Công an."""
    raw = _text(value)
    if raw:
        return issuer_by_issue_date(normalize_issuer(raw), ngay_cap)
    return default_issuer(ngay_cap) if ngay_cap and identity and len(identity) == 12 else None


def _issuer_text(value: Any, ngay_cap: str | None, identity: str | None) -> str | None:
    """Ô chữ "Nơi cấp" của Đơn: nguyên văn trên giấy; không đọc được thì suy theo ngày cấp."""
    return _text(value) or (default_issuer(ngay_cap) if ngay_cap and identity and len(identity) == 12 else None)


def qua_trinh(value: Any) -> list[dict]:
    rows = []
    for item in value if isinstance(value, list) else []:
        if not isinstance(item, dict):
            continue
        row = {
            "thoiGianCongTac": _not_none(item.get("thoiGian")),
            "donViCongTac": _not_none(item.get("donVi")),
            "kinhNghiemThucHien": _multiline(item.get("kinhNghiem")),
            "ghiChu": _text(item.get("ghiChu")),
        }
        if row["thoiGianCongTac"] or row["donViCongTac"] or row["kinhNghiemThucHien"]:
            rows.append(row)
    return rows


def _multiline(value: Any) -> str | None:
    """Giữ xuống dòng giữa các ý của ô "Kê khai kinh nghiệm" (textarea), gọn khoảng trắng trong từng dòng."""
    if value in (None, "", [], {}):
        return None
    lines = [" ".join(line.split()) for line in str(value).replace("\r", "").split("\n")]
    text = "\n".join(line for line in lines if line).strip()
    return None if not text or _fold(text).strip(" .") in _KHONG else text


def ghi_chu(loai: str | None, name: str | None, linh_vuc: str | None, hang_: str | None, so_cu: str | None,
            to_chuc: str | None) -> str | None:
    who = title_name(name) if name else None
    if loai == CAP_LAI:
        text = "Đề nghị cấp lại chứng chỉ hành nghề hoạt động xây dựng" + (f" số {so_cu}" if so_cu else "")
    elif loai == CAP_MOI:
        text = "Đề nghị cấp mới chứng chỉ hành nghề hoạt động xây dựng"
        if linh_vuc:
            text += f" {linh_vuc[:1].lower()}{linh_vuc[1:]}"
        if hang_:
            text += f" hạng {hang_}"
    else:
        return None
    if who:
        text += f" – {who}"
    if to_chuc:
        text += f" – nộp qua {to_chuc}"
    return text


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()

    def add(name: str, value, extra: dict | None = None) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        comp = UI_COMP_BY_NAME.get(name)
        if not comp:
            return
        out.append({"name": name, "comp": comp, "value": value, **(extra or {})})
        seen.add(name)

    def clear(name: str) -> None:
        # Cổng đổ sẵn giá trị của tài khoản VNeID, không phải của người theo tờ khai → xoá trắng + tô đỏ.
        if name in seen or name not in UI_COMP_BY_NAME:
            return
        out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": "", "clear": True, "markEmpty": True})
        seen.add(name)

    def add_area(province_key: str, district_key: str, address_key: str, area: dict | None) -> bool:
        if not area or not (_text(area.get("xa")) or _text(area.get("diaChi"))):
            return False
        add(province_key, _province_label(area.get("tinh")))
        add(district_key, _text(area.get("xa")))
        add(address_key, _text(area.get("diaChi")))
        return True

    # --- Mốc tài khoản đăng nhập (extension gửi formContext) ---
    ctx = (options or {}).get("formContext") or {}
    ctx_name = _text(ctx.get("applicantFullname") or ctx.get("fullname"))
    ctx_identity = _identity(ctx.get("applicantIdentityNumber") or ctx.get("identityNumber"))
    has_ctx = bool(ctx_name or ctx_identity)

    name = _text(values.get("NguoiDeNghi_HoTen"))
    id_number = _person_id(values.get("NguoiDeNghi_SoDinhDanh"))
    ngay_sinh = _date(values.get("NguoiDeNghi_NgaySinh"))
    ngay_cap = _date(values.get("NguoiDeNghi_NgayCap"))
    area = _area(values.get("NguoiDeNghi_DiaChi"))
    phone = _phone(values.get("NguoiDeNghi_DienThoai"))
    email = _email(values.get("NguoiDeNghi_Email"))
    gender = _gender(values.get("NguoiDeNghi_GioiTinh")) or _gender_from_identity(id_number)

    to_chuc = _text(values.get("ToChuc_Ten"))
    org_tax = _identity(values.get("ToChuc_MaSoThue"))
    org_area = _area(values.get("ToChuc_DiaChi"))
    org_phone = _phone(values.get("ToChuc_DienThoai"))

    # Tổ chức nộp hồ sơ → cổng mở panel "Thông tin doanh nghiệp"; phát TRƯỚC mọi ô khác.
    add("data[chonDoiTuong]", "Tổ chức" if to_chuc else "Cá nhân")

    # --- Phần I: người nộp ---
    has_person = bool(name or id_number)
    matches_account = has_ctx and has_person and _person_matches(name, id_number, ctx_name, ctx_identity)
    theo_to_khai = str((options or {}).get("submitterMode") or "") == OWNER_AS_SUBMITTER
    self_submit = has_person and (not has_ctx or matches_account or theo_to_khai)
    override = self_submit and has_ctx and not matches_account
    unlock = {"enableInput": True} if override else None

    nop_name = _text(values.get("NguoiNop_HoTen"))
    nop_id = _person_id(values.get("NguoiNop_SoDinhDanh"))
    nop_ok = (not self_submit and has_ctx and bool(nop_name or nop_id)
              and _person_matches(nop_name, nop_id, ctx_name, ctx_identity))

    org_identity = bool(to_chuc and org_tax)
    if org_identity:
        # Tooltip của cổng: người nộp là doanh nghiệp / tổ chức → ô "CCCD/CMND/MST" điền mã số thuế, ngày cấp = ngày
        # đăng ký lần đầu; "Nơi cấp" là danh mục cơ quan cấp giấy tờ tùy thân → không chọn.
        add("data[identityNumber]", org_tax, unlock)
        add("data[identityDate]", _date(values.get("ToChuc_NgayDangKy")))
        seen.add("data[identityAgency]")
    area_filled = False
    if self_submit:
        add("data[fullname]", name, unlock)
        add("data[identityNumber]", id_number, unlock)
        add("data[birthday]", ngay_sinh, unlock)
        if override:
            clear("data[birthday]")  # hồ sơ không có ngày sinh người đề nghị → bỏ ngày sinh của tài khoản
        add("data[gender]", gender)
        add("data[identityDate]", ngay_cap)
        add("data[identityAgency]", _issuer_select(values.get("NguoiDeNghi_NoiCap"), ngay_cap, id_number))
        add("data[email]", email)
        add("data[phoneNumber]", phone or org_phone)
        area_filled = add_area("data[province]", "data[district]", "data[address]", area)
    elif nop_ok:
        nop_ngay_cap = _date(values.get("NguoiNop_NgayCap"))
        add("data[fullname]", nop_name)
        add("data[identityNumber]", nop_id)
        add("data[birthday]", _date(values.get("NguoiNop_NgaySinh")))
        add("data[gender]", _gender(values.get("NguoiNop_GioiTinh")) or _gender_from_identity(nop_id))
        add("data[identityDate]", nop_ngay_cap)
        add("data[identityAgency]", _issuer_select(values.get("NguoiNop_NoiCap"), nop_ngay_cap, nop_id))
        add("data[phoneNumber]", _phone(values.get("NguoiNop_DienThoai")) or org_phone or phone)
        area_filled = add_area("data[province]", "data[district]", "data[address]", _area(values.get("NguoiNop_DiaChi")))
    if not override:
        add("data[fullname]", ctx_name)
        add("data[identityNumber]", ctx_identity)
        add("data[gender]", _gender_from_identity(ctx_identity))
    if area_filled:
        add("data[nation]", "Việt Nam")
    if override:
        warnings.append(f"Đang bật \"Lấy người nộp theo tờ khai\": phần người nộp ghi theo người đề nghị cấp chứng chỉ "
                        f"({name or id_number}), khác tài khoản đăng nhập ({ctx_name or ctx_identity}) — kiểm tra lại "
                        "trước khi nộp.")

    loai = loai_de_nghi(values.get("DeNghi_LoaiDeNghi"))
    linh_vuc = _text(values.get("DeNghi_LinhVuc"))
    hang_ = hang(values.get("DeNghi_Hang"))
    so_cu = _not_none(values.get("CCHNCu_So"))
    add("data[tenHoSo]", ghi_chu(loai, name, linh_vuc, hang_, so_cu, to_chuc))

    # --- Phần I-b: panel thông tin doanh nghiệp ---
    if to_chuc:
        add("data[organization]", to_chuc)
        add("data[taxCode]", org_tax)
        add("data[organizationPhoneNumber]", org_phone)
        if add_area("data[province1]", "data[district1]", "data[address1]", org_area):
            add("data[nation1]", "Việt Nam")

    # --- Phần II: Đơn đề nghị Mẫu 01 ---
    dia_danh = _text(values.get("DeNghi_DiaDanh"))
    add(f"{C}[tinhThanh]", _province_label(dia_danh) if dia_danh else None)
    add(f"{C}[ngayThangNam]", _date(values.get("DeNghi_NgayLap")))
    add(f"{C}[hoVaTen]", name)
    add(f"{C}[ngaySinh]", ngay_sinh)
    add(f"{C}[quocTich]", _text(values.get("NguoiDeNghi_QuocTich")))
    add(f"{C}[soCCCD]", id_number)
    add(f"{C}[ngayCapCCCD]", ngay_cap)
    add(f"{C}[noiCapCCCD]", _issuer_text(values.get("NguoiDeNghi_NoiCap"), ngay_cap, id_number))
    add(f"{C}[diaChiThuongTru]", _full_address(values, area))
    add(f"{C}[soDienThoai]", phone)
    add(f"{C}[email]", email)
    add(f"{C}[donViCongTac]", _not_none(values.get("NguoiDeNghi_DonViCongTac")))
    add(f"{C}[trinhDoChuyenMon]", _text(values.get("NguoiDeNghi_TrinhDo")))
    add(f"{C}[thoiGianKinhNghiem]", so_nam(values.get("NguoiDeNghi_KinhNghiem")))
    if so_cu:
        add(f"{C}[soChungChi]", so_cu)
        add(f"{C}[ngayCapChungChi]", _date(values.get("CCHNCu_NgayCap")))
        add(f"{C}[noiCapChungChi]", _not_none(values.get("CCHNCu_NoiCap")))
        add(f"{C}[linhVucHoatDong]", _not_none(values.get("CCHNCu_LinhVuc")))
    rows = [] if loai == CAP_LAI else qua_trinh(values.get("QuaTrinh"))
    for index, row in enumerate(rows[:MAX_QUA_TRINH]):
        for field, value in row.items():
            add(QUA_TRINH.format(i=index, field=field), value)
    add(f"{C}[linhVucHanhNghe]", linh_vuc)
    add(f"{C}[hang]", hang_)
    add(f"{C}[loaiDeNghi]", loai)
    if loai == CAP_LAI:
        add(f"{C}[lyDoCapLai]", _multiline(values.get("DeNghi_LyDoCapLai")))

    # --- Cảnh báo ---
    if not has_person:
        warnings.append("Không đọc được người đề nghị cấp chứng chỉ (Đơn Mẫu 01 / CCCD) — kiểm tra Phần I người nộp và "
                        "các mục 1–6 của Đơn.")
    if has_ctx and has_person and not self_submit and not nop_ok:
        warnings.append("Người nộp (tài khoản đăng nhập) khác người đề nghị cấp chứng chỉ và hồ sơ không có CCCD của người "
                        "nộp — vui lòng tự nhập ngày cấp, nơi cấp, số điện thoại, địa chỉ của người nộp.")
    if "data[phoneNumber]" not in seen:
        warnings.append("Hồ sơ không ghi số điện thoại — ô Số điện thoại (bắt buộc) vui lòng nhập tay.")
    if not email:
        warnings.append("Đơn không ghi địa chỉ hòm thư điện tử — ô Email của Đơn (bắt buộc) vui lòng nhập tay.")
    for key, label in ((f"{C}[trinhDoChuyenMon]", "mục 8 Trình độ chuyên môn"),
                       (f"{C}[thoiGianKinhNghiem]", "mục 9 Thời gian kinh nghiệm (số năm)"),
                       (f"{C}[linhVucHanhNghe]", "Lĩnh vực hành nghề"), (f"{C}[hang]", "Hạng")):
        if key not in seen:
            warnings.append(f"Chưa đọc được {label} (bắt buộc) — vui lòng nhập theo Đơn.")
    if not loai:
        warnings.append("Chưa xác định được Đơn đánh dấu Cấp mới hay Cấp lại — vui lòng chọn 'Loại đề nghị'.")
    if loai == CAP_MOI and not rows:
        warnings.append("Chưa đọc được bảng quá trình hoạt động chuyên môn (Đơn mục 11) — vui lòng kê khai theo Đơn.")
    if len(rows) > MAX_QUA_TRINH:
        warnings.append(f"Bảng quá trình có {len(rows)} dòng — đã điền {MAX_QUA_TRINH} dòng đầu, các dòng còn lại nhập tay.")
    if loai == CAP_LAI and not so_cu:
        warnings.append("Đơn đề nghị CẤP LẠI nhưng chưa đọc được số chứng chỉ hành nghề đã cấp (mục 10) — vui lòng nhập.")
    if org_identity:
        warnings.append(f"Hồ sơ do tổ chức nộp ({to_chuc}): ô CCCD/CMND/MST đã điền mã số thuế theo hướng dẫn của cổng; ô "
                        "'Nơi cấp' (danh mục cơ quan cấp giấy tờ tùy thân) chọn tay nếu cổng yêu cầu.")
    return out, warnings
