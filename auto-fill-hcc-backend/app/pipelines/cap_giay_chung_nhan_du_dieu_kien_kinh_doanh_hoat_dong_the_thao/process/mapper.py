"""Map facts → UI fields (section, mat-label) cho engine fill-liz.js — cấp Giấy chứng nhận đủ điều kiện kinh doanh hoạt động
thể thao (1.002396, QT-58).

Mỗi field emit đúng spec ô trong ``schema.UI`` ({name=<mat-label>, comp, section=<group-header>, aliases?, labelHas?,
labelNot?, occurrence?}) + value.

Phân vai theo file mapping:
  - "Ghi chú" = "Hồ sơ đề nghị cấp Giấy chứng nhận đủ điều kiện kinh doanh <hoạt động thể thao ở Đơn mục 6>.";
  - người nộp = chủ tài khoản (mapping giả định: người đại diện theo pháp luật). Ngày cấp / Nơi cấp chỉ theo CCCD của người
    nộp; Ngày sinh, Địa chỉ theo CCCD → GCN ĐKDN → Đơn. Số điện thoại (chỉ DI ĐỘNG) + Email là của cá nhân — giấy tờ không
    có thì để trống, không lấy số máy bàn / email của doanh nghiệp;
  - "Thông tin người được giải quyết" = doanh nghiệp (tên, MST, điện thoại, email, ngày đăng ký lần đầu, cơ quan cấp, trụ sở);
  - khối doanh nghiệp + người đại diện theo GCN ĐKDN; khối tóm tắt theo Bản tóm tắt mục 4–7; khối đề nghị theo Đơn mục 2, 4,
    5 (giới tính / chức danh / quốc tịch điền cả với công dân Việt Nam như mẫu; hộ chiếu chỉ khi hồ sơ có);
  - biên lai = doanh nghiệp, đủ 5 ô mới điền; bảng phí hai dòng "Số lượng" = 1.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.cap_chung_chi_hanh_nghe_bao_quan_tu_bo_phuc_hoi_di_tich.process.mapper import (
    _admin_select,
    _area,
    _commune_label,
    _date,
    _email,
    _fold,
    _identity,
    _issuer,
    _phone,
    _province_label,
    _text,
)
from app.pipelines.cap_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.process.mapper import (
    _by_name,
    _mobile_in,
    _mst,
    _short,
    _ten,
)
from app.pipelines.cap_giay_chung_nhan_du_dieu_kien_kinh_doanh_hoat_dong_the_thao.process.schema import UI
from app.pipelines.chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin.process.mapper import _chi_tiet

DE_NGHI = "Hồ sơ đề nghị cấp Giấy chứng nhận đủ điều kiện kinh doanh"


def _so(value: Any) -> str | None:
    """Ô số (input type=number): số nguyên đầu tiên, bỏ số 0 đứng đầu ("05" → "5", "lần thứ 01" → "1")."""
    match = re.search(r"\d+", _text(value) or "")
    return str(int(match.group(0))) if match and int(match.group(0)) > 0 else None


def _gioi_tinh(value: Any) -> str | None:
    folded = _fold(value)
    if folded.startswith("nu") or folded in ("female", "f"):
        return "Nữ"
    if folded.startswith("nam") or folded in ("male", "m"):
        return "Nam"
    return None


def _full(nguyen_van: Any, area: dict | None) -> str | None:
    """Địa chỉ đủ một dòng: nguyên văn như in; không có thì ghép số nhà, xã, tỉnh."""
    text = _short(nguyen_van)
    if text:
        return text.rstrip(" .")
    if not area:
        return None
    parts = [_chi_tiet(area), _commune_label(area.get("xa")) if area.get("xa") else None,
             _province_label(area.get("tinh"))]
    return ", ".join(p for p in parts if p) or None


def _ghi_chu(hoat_dong: str | None) -> str:
    if not hoat_dong:
        return f"{DE_NGHI} hoạt động thể thao."
    if _fold(hoat_dong).startswith("hoat dong"):
        return f"{DE_NGHI} {hoat_dong[:1].lower()}{hoat_dong[1:]}."
    return f"{DE_NGHI} hoạt động thể thao: {hoat_dong}."


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []

    def put(ui_id: str, value) -> None:
        if value in (None, "", {}, []):
            return
        out.append({**UI[ui_id], "value": value})

    ctx = (options or {}).get("formContext") or {}
    ctx_id = _identity(ctx.get("applicantIdentityNumber") or ctx.get("identityNumber"))
    ctx_name = _ten(ctx.get("applicantFullname") or ctx.get("fullname"))

    # ---- Người đại diện theo pháp luật: CCCD (nếu là thẻ của người đó) > GCN ĐKDN > Đơn ----
    card_id = _identity(values.get("Cccd_SoDinhDanh"))
    card_name = _ten(values.get("Cccd_HoTen"))
    has_card = bool(card_id or card_name)
    dd_name_raw = _short(values.get("DaiDien_HoTen"))
    dd_name = _ten(dd_name_raw)
    dd_id_doc = _identity(values.get("DaiDien_SoDinhDanh"))
    card_is_dd = has_card and (
        not dd_name or (card_name and card_name == dd_name) or (card_id and dd_id_doc and card_id == dd_id_doc)
    )
    dd_id = (card_id if card_is_dd else None) or dd_id_doc
    dd_ten = dd_name_raw or (_short(values.get("Cccd_HoTen")) if card_is_dd else None)
    dd_ngay_sinh = (_date(values.get("Cccd_NgaySinh")) if card_is_dd else None) or _date(values.get("DaiDien_NgaySinh"))
    dd_gioi_tinh = _gioi_tinh(values.get("DaiDien_GioiTinh")) or (
        _gioi_tinh(values.get("Cccd_GioiTinh")) if card_is_dd else None)
    dd_area = (_area(values.get("Cccd_NoiCuTru")) if card_is_dd else None) or _area(values.get("DaiDien_ThuongTru"))
    dd_dia_chi = (
        _full(values.get("Cccd_NoiCuTruNguyenVan"), _area(values.get("Cccd_NoiCuTru"))) if card_is_dd else None
    ) or _full(values.get("DaiDien_ThuongTruNguyenVan"), _area(values.get("DaiDien_ThuongTru")))

    # ---- Doanh nghiệp (GCN ĐKDN) ----
    dn_ten = _short(values.get("DN_Ten"))
    ma_so = _mst(values.get("DN_MaSo"))
    co_quan_cap = _short(values.get("DN_CoQuanCap"))
    lan_dau = _date(values.get("DN_NgayDangKyLanDau"))
    ngay_thay_doi = _date(values.get("DN_NgayThayDoi"))
    tru_so = _area(values.get("DN_TruSo"))
    tru_so_full = _full(values.get("DN_TruSoNguyenVan"), tru_so)
    dn_phone = _phone(values.get("DN_DienThoai"))
    dn_email = _email(values.get("DN_Email"))

    # ---- Ghi chú + bảng phí hai dòng "Số lượng" ----
    hoat_dong = _short(values.get("HoatDong"))
    put("ghi_chu", _ghi_chu(hoat_dong.rstrip(" .") if hoat_dong else None))
    if not hoat_dong:
        warnings.append("Chưa đọc được hoạt động thể thao kinh doanh (Đơn mục 6) — ô \"Ghi chú\" chỉ ghi câu đề nghị chung.")
    put("so_luong_1", "1")
    put("so_luong_2", "1")

    # ---- Khối người nộp (Tên + CMND/MST cổng khoá theo tài khoản → không phát) ----
    if ctx_id or ctx_name:
        dd_is_nop = bool((ctx_id and dd_id and ctx_id == dd_id) or (ctx_name and dd_name and ctx_name == dd_name))
        card_is_nop = has_card and bool((ctx_id and card_id == ctx_id) or (not ctx_id and ctx_name == card_name))
    else:
        # Không có mốc tài khoản: giả định của mapping — người đại diện theo pháp luật đi nộp.
        dd_is_nop = bool(dd_name or card_is_dd)
        card_is_nop = card_is_dd
        if dd_is_nop:
            warnings.append(
                f"Chưa đọc được tài khoản đang đăng nhập — khối \"Thông tin người nộp hồ sơ\" điền theo người đại diện theo "
                f"pháp luật ({dd_ten}); nộp bằng tài khoản người khác thì cán bộ sửa lại."
            )

    if card_is_nop:
        nop_area = _area(values.get("Cccd_NoiCuTru"))
        put("nop_ngay_sinh", _date(values.get("Cccd_NgaySinh")))
        put("nop_ngay_cap", _date(values.get("Cccd_NgayCap")))
        put("nop_noi_cap", _issuer(values.get("Cccd_NoiCap")))
        put("nop_dia_chi", _full(values.get("Cccd_NoiCuTruNguyenVan"), nop_area))
        put("nop_hanh_chinh", _admin_select(nop_area))
    elif dd_is_nop:
        put("nop_ngay_sinh", dd_ngay_sinh)
        put("nop_dia_chi", dd_dia_chi)
        put("nop_hanh_chinh", _admin_select(dd_area))
        warnings.append(
            "Hồ sơ không có CCCD của người nộp — \"Ngày cấp\" (bắt buộc) và \"Nơi cấp\" của khối \"Thông tin người nộp hồ "
            "sơ\" để trống, cán bộ nhập theo giấy tờ tùy thân."
        )
    else:
        warnings.append(
            "Người nộp (chủ tài khoản) không phải người đại diện theo pháp luật trong hồ sơ và hồ sơ không có CCCD của người "
            "đó — khối \"Thông tin người nộp hồ sơ\" để trống, cán bộ tự nhập."
        )
    mobile = _mobile_in(values.get("DaiDien_DienThoai")) if dd_is_nop else None
    put("nop_dien_thoai", mobile)
    nop_email = _email(values.get("DaiDien_Email")) if dd_is_nop else None
    put("nop_email", nop_email)
    thieu = [label for label, value in (("Số điện thoại", mobile), ("Email", nop_email)) if not value]
    if thieu:
        warnings.append(
            f"Ô {' / '.join(thieu)} của người nộp (bắt buộc) là liên hệ CÁ NHÂN, giấy tờ không ghi — cán bộ nhập tay (không "
            "dùng điện thoại / email của doanh nghiệp)."
        )

    # ---- Người được giải quyết = doanh nghiệp ----
    put("gq_ten", dn_ten)
    put("gq_ma_so", ma_so)
    put("gq_dien_thoai", dn_phone)
    put("gq_email", dn_email)
    put("gq_ngay_cap", lan_dau)
    put("gq_noi_cap", co_quan_cap)
    put("gq_dia_chi", tru_so_full)
    put("gq_hanh_chinh", _admin_select(tru_so))

    # ---- Thông tin doanh nghiệp ----
    put("dn_ma_so", ma_so)
    put("dn_co_quan_cap", co_quan_cap)
    put("dn_lan_dau", lan_dau)
    put("dn_ngay_thay_doi", ngay_thay_doi)
    put("dn_ten", dn_ten)
    put("dn_ten_nuoc_ngoai", _short(values.get("DN_TenNuocNgoai")))
    put("dn_ten_viet_tat", _short(values.get("DN_TenVietTat")))
    put("dn_dien_thoai", dn_phone)
    put("dn_fax", _short(values.get("DN_Fax")))
    put("dn_email", dn_email)
    put("dn_website", _short(values.get("DN_Website")))
    if tru_so:
        put("dn_tinh", _province_label(tru_so.get("tinh")))
        put("dn_xa", _commune_label(tru_so.get("xa")) if tru_so.get("xa") else None)
        put("dn_chi_tiet", _chi_tiet(tru_so))
    put("dn_dd_cccd", dd_id)
    put("dn_dd_ten", dd_ten)
    put("dn_dd_dia_chi", dd_dia_chi)

    # ---- Tóm tắt tình hình chuẩn bị các điều kiện kinh doanh (Bản tóm tắt) ----
    put("tt_hoat_dong", hoat_dong.rstrip(" .") if hoat_dong else None)
    put("tt_tom_tat", _short(values.get("TomTat")))
    put("tt_so_nhan_vien", _so(values.get("NhanVien_SoLuong")))
    put("tt_trinh_do", _short(values.get("NhanVien_TrinhDo")))
    put("tt_tai_chinh", _short(values.get("NguonTaiChinh")))
    put("tt_co_so_vat_chat", _short(values.get("CoSoVatChat")))
    if not values.get("TomTat") and not values.get("CoSoVatChat"):
        warnings.append("Chưa đọc được Bản tóm tắt tình hình chuẩn bị các điều kiện kinh doanh (Mẫu số 3) — khối tóm tắt "
                        "để trống.")

    # ---- Đề nghị cấp GCN (Đơn mục 2, 4, 5) ----
    put("dn2_so_gcn", ma_so)
    put("dn2_don_vi_cap", co_quan_cap)
    put("dn2_ngay_cap", lan_dau)
    put("dn2_lan_thay_doi", _so(values.get("DN_LanThayDoi")))
    put("dn2_ngay_thay_doi", ngay_thay_doi)
    put("dn2_ngay_sinh", dd_ngay_sinh)
    put("dn2_gioi_tinh", dd_gioi_tinh)
    put("dn2_chuc_danh", _short(values.get("DaiDien_ChucDanh")))
    put("dn2_quoc_tich", _short(values.get("DaiDien_QuocTich")))
    if so_hc := _short(values.get("HoChieu_So")):
        put("dn2_so_ho_chieu", so_hc)
        put("dn2_ngay_cap_ho_chieu", _date(values.get("HoChieu_NgayCap")))
        put("dn2_noi_cap_ho_chieu", _short(values.get("HoChieu_NoiCap")))
    put("dn2_dia_chi", dd_dia_chi)
    dia_diem = _short(values.get("DiaDiemKinhDoanh"))
    put("dn2_dia_diem", dia_diem.rstrip(" .") if dia_diem else None)
    if not dia_diem:
        warnings.append("Chưa đọc được địa điểm kinh doanh hoạt động thể thao (Đơn mục 5) — cán bộ nhập tay.")

    # ---- Thông tin biên lai = doanh nghiệp; nhập một ô thì cổng bắt nhập đủ 5 ô ----
    bien_lai = {
        "bl_ten": dn_ten, "bl_ma_so": ma_so, "bl_dia_chi": tru_so_full, "bl_dien_thoai": dn_phone, "bl_email": dn_email,
    }
    if all(bien_lai.values()):
        for ui_id, value in bien_lai.items():
            put(ui_id, value)
    else:
        thieu = [UI[ui_id]["name"] for ui_id, value in bien_lai.items() if not value]
        warnings.append("Không điền \"Thông tin biên lai\" (cổng bắt nhập đủ 5 ô, hồ sơ thiếu: " + ", ".join(thieu) + ").")

    if not dn_ten or not ma_so:
        warnings.append("Chưa đọc được tên / mã số doanh nghiệp (Thông tin GCN đăng ký doanh nghiệp) — cán bộ đối chiếu.")
    if not dd_name and not card_is_dd:
        warnings.append("Chưa đọc được người đại diện theo pháp luật của doanh nghiệp — cán bộ đối chiếu.")
    if kinh_gui := _short(values.get("KinhGui")):
        warnings.append(
            f"Đơn kính gửi \"{kinh_gui}\" — kiểm tra ô Cơ quan giải quyết (cổng khoá theo cơ quan chọn lúc vào thủ tục) "
            "đúng Sở Văn hóa, Thể thao và Du lịch nơi đặt địa điểm kinh doanh."
        )
    warnings.append(
        "Sau khi rà soát phải tự tích ô cam kết \"Tôi cam kết chịu trách nhiệm trước pháp luật…\", chưa tích thì nút "
        "\"Lưu và nộp hồ sơ\" bị khoá."
    )
    return out, [w for w in warnings if w]
