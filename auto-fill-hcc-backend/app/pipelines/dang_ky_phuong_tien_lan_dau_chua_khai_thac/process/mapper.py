"""Map compact facts → Form.io data[...] cho "Đăng ký phương tiện lần đầu đối với phương tiện chưa khai thác trên đường
thủy nội địa" (1.004088, cổng DVC Bộ Xây dựng).

Theo file Mapping_DangKyPhuongTienThuyNoiDia_LanDau_ChuaKhaiThac (DOM thật):
- Trang có HAI instance Form.io dùng CHUNG field-key: #1 Phần I người nộp, #2 eForm Đơn + Bản kê khai. Ô trùng key phát
  ``occurrence`` 0 (Phần I) / 1 (eForm) — không khai thì engine lấy ô đầu tiên còn mở, Phần I khoá theo VNeID là trượt
  sang eForm. "Nơi cấp" Phần I là ô chọn, ở eForm là ô chữ (comp riêng). Nút "Sao chép thông tin người nộp" không bấm:
  điền thẳng eForm theo tờ khai.
- data[chonDoiTuong] cả hai instance phát TRƯỚC (Cá nhân / Tổ chức theo chủ phương tiện) để cổng mở đúng panel.
- Phần I người nộp, cùng cách chọn với 1.000703 / 1.013237 (cổng Bộ Xây dựng): người khai (chủ cá nhân / người đại diện
  tổ chức) khớp tài khoản đăng nhập, hoặc extension không gửi tài khoản → Phần I theo người khai; nộp thay → chỉ lấy nhân
  thân từ CCCD KHỚP tài khoản, không có thẻ thì giữ họ tên / số theo tài khoản. ⚑ "Lấy người nộp theo tờ khai"
  (options.submitterMode="owner_as_submitter"): bỏ mốc tài khoản, người nộp = người khai; khác tài khoản thì Họ tên + số
  + ngày sinh phát kèm enableInput, hồ sơ không có ngày sinh thì xoá ngày sinh tài khoản cổng đổ sẵn.
- eForm luôn theo tờ khai: panel cá nhân / tổ chức, thông tin phương tiện (số đo chỉ giữ số — placeholder ghi đơn vị;
  mạn khô Bản kê khai ghi mm → đổi sang m), số hóa đơn kèm loại chứng từ + số tham chiếu, cam đoan, xác nhận UBND xã
  (chỉ khi Đơn đã có), "Tại" = tỉnh (danh mục cấp tỉnh, Đơn ký ở địa danh cấp xã).
- "Ghi chú" (data[tenHoSo]) = "Đăng ký lần đầu phương tiện <tên> – phương tiện chưa khai thác[, không thuộc diện đăng kiểm]".
"""

from __future__ import annotations

import re
from typing import Any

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
    _text,
)
from app.pipelines.cap_moi_chung_chi_hanh_nghe_moi_gioi_bat_dong_san.process.mapper import _kinh_gui_province, _province
from app.pipelines.cap_moi_chung_chi_hanh_nghe_xay_dung.process.mapper import _issuer_select, _issuer_text
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.process.mapper import _person_matches
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.process.mapper import (
    _gender,
    _gender_from_identity,
    _is_to_chuc,
)

from .schema import UI_COMP_BY_NAME

__all__ = ["OWNER_AS_SUBMITTER", "enrich"]

PHAN_I = 0
EFORM = 1
_TITLE_RE = re.compile(r"^(ông|bà|giám đốc|tổng giám đốc|phó giám đốc|chủ tịch|chủ hộ kinh doanh|chủ phương tiện)"
                       r"\s*[:.-]?\s+", re.IGNORECASE)
_NUMBER_RE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(?:\(?\s*(m|mm|cm|tấn|tan|người|nguoi|chiếc)\s*\)?)?\s*\.?\s*$",
                        re.IGNORECASE)
_UNIT_TAIL_RE = re.compile(r"\s*\(?\s*(tấn|người)\s*\)?\s*\.?\s*$", re.IGNORECASE)
_PROVINCE_IN_TEXT_RE = re.compile(r"\b(tỉnh|thành\s*phố|tp\.?)\s+[^,;]+$", re.IGNORECASE)


def _person_id(value: Any) -> str | None:
    """Số định danh 12 số / CMND 9 số; chuỗi có chữ (hộ chiếu) hoặc độ dài khác thì bỏ."""
    text = _text(value)
    if not text or re.search(r"[A-Za-z]", text):
        return None
    digits = _identity(text)
    return digits if digits and len(digits) in (9, 12) else None


def _person_name(value: Any) -> str | None:
    """Bỏ danh xưng / chức danh đầu chuỗi và phần chức danh sau dấu gạch ("Nguyễn Văn A – Giám đốc" → "Nguyễn Văn A")."""
    text = _text(value)
    if not text:
        return None
    text = re.split(r"\s+[–—-]\s+", text)[0].strip()
    while text and _TITLE_RE.match(text):
        text = _TITLE_RE.sub("", text, count=1).strip()
    return text or None


def so_do(value: Any) -> str | None:
    """"7,20 (m)" / "1,5 tấn" / "04 người" → "7,20" / "1,5" / "04" (placeholder của cổng đã ghi đơn vị). Chuỗi không
    phải một số (vd "Không áp dụng (…) – 0 tấn") giữ nguyên chữ, chỉ bỏ đơn vị tấn / người ở cuối."""
    text = _text(value)
    if not text:
        return None
    m = _NUMBER_RE.match(text)
    if m:
        return m.group(1)
    return _UNIT_TAIL_RE.sub("", text).strip() or None


def man_kho(value: Any) -> str | None:
    """Mạn khô theo mét: "0,35 m" → "0,35"; Bản kê khai ghi "350 mm" → "0,35"; "35 cm" → "0,35"."""
    text = _text(value)
    if not text:
        return None
    m = _NUMBER_RE.match(text)
    if not m:
        return _UNIT_TAIL_RE.sub("", text).strip() or None
    number, unit = m.group(1), _fold(m.group(2) or "")
    if unit not in ("mm", "cm"):
        return number
    meters = float(number.replace(",", ".")) / (1000 if unit == "mm" else 100)
    out = f"{meters:.3f}".rstrip("0")
    if out.endswith("."):
        out += "0"
    if len(out.split(".")[1]) < 2:
        out += "0"
    return out.replace(".", ",")


def nam(value: Any) -> str | None:
    """"Năm 2026" / "2026 – tại …" → "2026"."""
    m = re.search(r"\b(1[89]\d{2}|20\d{2})\b", _text(value) or "")
    return m.group(1) if m else _text(value)


def so_hoa_don(so: Any, loai: Any, tham_chieu: Any) -> str | None:
    """"0004128" + "Giấy nộp tiền vào NSNN" + số tham chiếu → "0004128 (Giấy nộp tiền vào NSNN, số tham chiếu …)"."""
    number = _text(so)
    if not number:
        return None
    extras = [part for part in (_text(loai), f"số tham chiếu {_text(tham_chieu)}" if _text(tham_chieu) else None)
              if part and _fold(part) not in _fold(number)]
    return f"{number} ({', '.join(extras)})" if extras else number


def ghi_chu(ten: str | None, dang_kiem: Any) -> str | None:
    if not ten:
        return None
    tail = ", không thuộc diện đăng kiểm" if _fold(dang_kiem).startswith("khong") else ""
    return f"Đăng ký lần đầu phương tiện {ten} – phương tiện chưa khai thác{tail}"


def _tinh(*candidates: Any) -> str | None:
    """Ô "Tại" là danh mục CẤP TỈNH: lấy tỉnh của Kính gửi / trụ sở; địa danh nơi ký chỉ dùng khi có chữ tỉnh / TP."""
    for value in candidates:
        if isinstance(value, dict):
            label = _province(value.get("tinh"))
        else:
            text = _text(value)
            label = _kinh_gui_province(text) if text and _PROVINCE_IN_TEXT_RE.search(text) else None
        if label:
            return label
    return None


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[tuple[str, int | None]] = set()

    def add(name: str, value, extra: dict | None = None, *, occ: int | None = None, comp: str | None = None) -> None:
        key = (name, occ)
        if key in seen or value in (None, "", {}, []):
            return
        comp = comp or UI_COMP_BY_NAME.get(name)
        if not comp:
            return
        field = {"name": name, "comp": comp, "value": value, **(extra or {})}
        if occ is not None:
            field["occurrence"] = occ
        out.append(field)
        seen.add(key)

    def clear(name: str, *, occ: int | None = None) -> None:
        # Cổng đổ sẵn giá trị của tài khoản VNeID, không phải của người theo tờ khai → xoá trắng + tô đỏ.
        key = (name, occ)
        if key in seen or name not in UI_COMP_BY_NAME:
            return
        field = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": "", "clear": True, "markEmpty": True}
        if occ is not None:
            field["occurrence"] = occ
        out.append(field)
        seen.add(key)

    def add_area(keys: tuple[str, str, str], area: dict | None, *, occ: int | None) -> bool:
        if not area or not (_text(area.get("xa")) or _text(area.get("diaChi"))):
            return False
        add(keys[0], _province(area.get("tinh")), occ=occ)
        add(keys[1], _text(area.get("xa")), occ=occ)
        add(keys[2], _text(area.get("diaChi")), occ=occ)
        return True

    # --- Mốc tài khoản đăng nhập (extension gửi formContext) ---
    ctx = (options or {}).get("formContext") or {}
    ctx_name = _text(ctx.get("applicantFullname") or ctx.get("fullname"))
    ctx_identity = _identity(ctx.get("applicantIdentityNumber") or ctx.get("identityNumber"))
    has_ctx = bool(ctx_name or ctx_identity)

    # --- Chủ phương tiện ---
    chu_ten = _text(values.get("ChuPT_Ten"))
    ma_tc = _identity(values.get("ChuPT_MaDinhDanhToChuc"))
    is_to_chuc = bool(ma_tc) or _is_to_chuc(values.get("ChuPT_LoaiDoiTuong"), chu_ten)
    tru_so = _area(values.get("ChuPT_TruSo"))
    phone = _phone(values.get("ChuPT_DienThoai"))
    email = _email(values.get("ChuPT_Email"))
    loai = "Tổ chức" if is_to_chuc else "Cá nhân"

    # --- Người khai: chủ cá nhân / người đại diện của tổ chức ---
    name = (_person_name(values.get("NguoiDeNghi_HoTen"))
            or (_person_name(values.get("ChuPT_NguoiDaiDien")) or _person_name(values.get("Don_NguoiKy"))
                if is_to_chuc else chu_ten))
    id_number = _person_id(values.get("NguoiDeNghi_SoDinhDanh"))
    ngay_sinh = _date(values.get("NguoiDeNghi_NgaySinh"))
    ngay_cap = _date(values.get("NguoiDeNghi_NgayCap"))
    noi_cap = values.get("NguoiDeNghi_NoiCap")
    cccd_area = _area(values.get("NguoiDeNghi_DiaChi"))
    person_area = cccd_area or (None if is_to_chuc else tru_so)
    gender = _gender(values.get("NguoiDeNghi_GioiTinh")) or _gender_from_identity(id_number)

    # Đổi đối tượng TRƯỚC để cổng mở panel doanh nghiệp (Phần I) / cá nhân - tổ chức (eForm) rồi mới điền.
    add("data[chonDoiTuong]", loai, occ=PHAN_I)
    add("data[chonDoiTuong]", loai, occ=EFORM)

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

    area_filled = id_from_tax = area_from_tru_so = False
    if self_submit:
        add("data[fullname]", name, unlock, occ=PHAN_I)
        if id_number:
            add("data[identityNumber]", id_number, unlock, occ=PHAN_I)
        elif is_to_chuc and ma_tc:
            # Tooltip cổng: người nộp là tổ chức → ô "CCCD/CMND/MST" nhận mã số doanh nghiệp / MST.
            add("data[identityNumber]", ma_tc, unlock, occ=PHAN_I)
            id_from_tax = True
        add("data[birthday]", ngay_sinh, unlock, occ=PHAN_I)
        if override:
            clear("data[birthday]", occ=PHAN_I)  # hồ sơ không có ngày sinh người khai → bỏ ngày sinh của tài khoản
        add("data[gender]", gender, occ=PHAN_I)
        add("data[identityDate]", ngay_cap, occ=PHAN_I)
        add("data[identityAgency]", _issuer_select(noi_cap, ngay_cap, id_number), occ=PHAN_I)
        add("data[email]", email, occ=PHAN_I)
        add("data[phoneNumber]", phone, occ=PHAN_I)
        nop_area = person_area
        if not nop_area and tru_so:
            nop_area, area_from_tru_so = tru_so, True
        area_filled = add_area(("data[province]", "data[district]", "data[address]"), nop_area, occ=PHAN_I)
    elif nop_ok:
        nop_ngay_cap = _date(values.get("NguoiNop_NgayCap"))
        add("data[fullname]", nop_name, occ=PHAN_I)
        add("data[identityNumber]", nop_id, occ=PHAN_I)
        add("data[birthday]", _date(values.get("NguoiNop_NgaySinh")), occ=PHAN_I)
        add("data[gender]", _gender(values.get("NguoiNop_GioiTinh")) or _gender_from_identity(nop_id), occ=PHAN_I)
        add("data[identityDate]", nop_ngay_cap, occ=PHAN_I)
        add("data[identityAgency]", _issuer_select(values.get("NguoiNop_NoiCap"), nop_ngay_cap, nop_id), occ=PHAN_I)
        add("data[phoneNumber]", _phone(values.get("NguoiNop_DienThoai")) or phone, occ=PHAN_I)
        area_filled = add_area(("data[province]", "data[district]", "data[address]"),
                               _area(values.get("NguoiNop_DiaChi")), occ=PHAN_I)
    if not override:
        add("data[fullname]", ctx_name, occ=PHAN_I)
        add("data[identityNumber]", ctx_identity, occ=PHAN_I)
        add("data[gender]", _gender_from_identity(ctx_identity), occ=PHAN_I)
    if area_filled:
        add("data[nation]", "Việt Nam")
    if override:
        warnings.append(f"Đang bật \"Lấy người nộp theo tờ khai\": phần người nộp ghi theo "
                        f"{'người đại diện của chủ phương tiện' if is_to_chuc else 'chủ phương tiện'} "
                        f"({name or id_number}), khác tài khoản đăng nhập ({ctx_name or ctx_identity}) — kiểm tra lại "
                        "trước khi nộp.")

    ten_pt = _text(values.get("PhuongTien_Ten"))
    add("data[tenHoSo]", ghi_chu(ten_pt, values.get("PhuongTien_DangKiem")))

    # --- Phần I-b: panel thông tin doanh nghiệp (chỉ hiện khi Tổ chức) ---
    if is_to_chuc:
        add("data[organization]", chu_ten, occ=PHAN_I)
        add("data[taxCode]", ma_tc)
        add("data[organizationPhoneNumber]", phone)
        if add_area(("data[province1]", "data[district1]", "data[address1]"), tru_so, occ=PHAN_I):
            add("data[nation1]", "Việt Nam")

    # --- Phần II: eForm — panel cá nhân / tổ chức (theo tờ khai, không theo tài khoản) ---
    if is_to_chuc:
        add("data[organization]", chu_ten, occ=EFORM)
        add("data[maDinhDanhToChuc]", ma_tc)
        add("data[nguoiDaiDien]", _text(values.get("ChuPT_NguoiDaiDien")) or name)
        add_area(("data[province1]", "data[district1]", "data[address1]"), tru_so, occ=EFORM)
        add("data[phoneNumber1]", phone)
        add("data[email1]", email)
    else:
        add("data[fullname]", name, occ=EFORM)
        add("data[birthday]", ngay_sinh, occ=EFORM)
        add("data[identityNumber]", id_number, occ=EFORM)
        add("data[identityDate]", ngay_cap, occ=EFORM)
        # Ô chữ (Phần I là ô chọn) → chỉ có một ô <input> mang key này.
        add("data[identityAgency]", _issuer_text(noi_cap, ngay_cap, id_number), comp="dom-input", occ=None)
        add_area(("data[province]", "data[district]", "data[address]"), cccd_area or tru_so, occ=EFORM)
        add("data[phoneNumber]", phone, occ=EFORM)
        add("data[email]", email, occ=EFORM)

    # --- Phần II: eForm — THÔNG TIN ĐỀ NGHỊ ---
    add("data[daiDien]", _text(values.get("ChuPT_DaiDienDongSoHuu")))
    add("data[tenPhuongTien]", ten_pt)
    add("data[loaiPhuongTien]", _text(values.get("PhuongTien_Loai")))
    add("data[vatLieuVo]", _text(values.get("PhuongTien_VatLieuVo")))
    add("data[namHoatDong]", _text(values.get("PhuongTien_NamHoatDong")))
    add("data[namDong]", nam(values.get("PhuongTien_NamDong")))
    add("data[congDung]", _text(values.get("PhuongTien_CongDung")))
    add("data[noiDong]", _text(values.get("PhuongTien_NoiDong")))
    add("data[Lmax]", so_do(values.get("PhuongTien_ChieuDai")))
    add("data[Bmax]", so_do(values.get("PhuongTien_ChieuRong")))
    add("data[D]", so_do(values.get("PhuongTien_ChieuCaoMan")))
    add("data[d]", so_do(values.get("PhuongTien_ChieuChim")))
    add("data[mayLoaiCongSuat]", _text(values.get("PhuongTien_MayLoaiCongSuat")))
    add("data[tinhTrangThanVo]", _text(values.get("PhuongTien_TinhTrangThanVo")))
    add("data[sucKeoDay]", so_do(values.get("PhuongTien_SucKeoDay")))
    add("data[trongTaiToanPhan]", so_do(values.get("PhuongTien_TrongTai")))
    add("data[sucChoNguoi]", so_do(values.get("PhuongTien_SucChoNguoi")))
    add("data[manKho]", man_kho(values.get("PhuongTien_ManKho")))
    add("data[mayChinh]", _text(values.get("PhuongTien_MayChinh")))
    add("data[mayPhu]", _text(values.get("PhuongTien_MayPhu")))
    add("data[phuongTienNayDuoc]", _text(values.get("NguonGoc_PhuongTienNayDuoc")))
    add("data[diaChiDong]", _text(values.get("NguonGoc_DiaChi")) or _text(values.get("PhuongTien_NoiDong")))
    add("data[soHoaDon]", so_hoa_don(values.get("NguonGoc_SoChungTu"), values.get("NguonGoc_LoaiChungTu"),
                                     values.get("NguonGoc_SoThamChieu")))
    add("data[thoiGianMua]", _date(values.get("NguonGoc_ThoiGian")))
    add("data[ngayHoaDon]", _date(values.get("NguonGoc_NgayChungTu")))
    if chu_ten or ten_pt:
        add("data[camDoan]", True)

    # --- Phần II: eForm — xác nhận UBND cấp xã + nơi ký ---
    add("data[noiDungXacNhan]", _text(values.get("XacNhan_NoiDung")))
    add("data[sign]", _text(values.get("XacNhan_NguoiKy")))
    tai = _tinh(values.get("Don_KinhGui"), tru_so, cccd_area, values.get("Don_DiaDanh"))
    add("data[TinTTTe]", tai)
    add("data[TDTTK]", _date(values.get("Don_NgayLap")))
    add("data[nguoiLamDon]", title_name(_person_name(values.get("Don_NguoiKy")) or name))

    # --- Cảnh báo ---
    if not chu_ten:
        warnings.append("Không đọc được tên chủ phương tiện (Đơn mục 'Tổ chức, cá nhân đăng ký') — vui lòng nhập tay.")
    if not has_person:
        warnings.append("Không đọc được người đứng ra khai (chủ phương tiện / người đại diện) — kiểm tra Phần I người nộp.")
    if has_ctx and has_person and not self_submit and not nop_ok:
        warnings.append("Người nộp (tài khoản đăng nhập) khác chủ phương tiện và hồ sơ không có CCCD của người nộp — vui "
                        "lòng tự nhập ngày cấp, nơi cấp, số điện thoại, địa chỉ của người nộp, hoặc bật \"Lấy người nộp "
                        "theo tờ khai\".")
    if id_from_tax:
        warnings.append("Hồ sơ không có số căn cước của người đại diện — ô CCCD/CMND/MST Phần I đã điền mã số doanh "
                        "nghiệp, kiểm tra lại.")
    if area_from_tru_so:
        warnings.append("Không có CCCD người đại diện — Tỉnh/TP, Phường/xã Phần I đã lấy theo trụ sở chủ phương tiện, "
                        "kiểm tra lại.")
    # Nộp thay không có CCCD người nộp: cảnh báo chung ở trên đã nhắc tự nhập điện thoại, địa chỉ.
    if ("data[phoneNumber]", PHAN_I) not in seen and (self_submit or nop_ok):
        warnings.append("Hồ sơ không ghi số điện thoại — ô Số điện thoại Phần I (bắt buộc) vui lòng nhập tay.")
    if ("data[province]", PHAN_I) not in seen and (self_submit or nop_ok):
        warnings.append("Chưa có địa chỉ người nộp — vui lòng chọn tay Tỉnh/TP và Phường/xã Phần I (bắt buộc).")
    if not ten_pt:
        warnings.append("Chưa đọc được tên phương tiện — vui lòng nhập tay ở phần Thông tin đề nghị.")
    if not tai:
        warnings.append("Chưa xác định được tỉnh/TP nơi làm đơn (ô 'Tại', bắt buộc; cổng chọn sẵn Thành phố Đà Nẵng) — "
                        "vui lòng chọn tay.")
    if "data[noiDungXacNhan]" not in {name_ for name_, _ in seen}:
        warnings.append("Đơn chưa có xác nhận của UBND cấp xã — khối 'Nội dung xác nhận' để trống.")
    return out, warnings
