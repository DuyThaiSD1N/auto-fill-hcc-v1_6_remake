"""Map facts → UI fields (section, mat-label) cho engine fill-liz.js — sửa đổi, bổ sung GP trang TTĐT tổng hợp (1.005452).

Mỗi field emit {name=<mat-label>, comp, value, section=<group-header>, aliases?} (xem schema).

Phân vai theo file mapping:
  - "Ghi chú" = tóm tắt Phần II.1 nội dung đề nghị của Đơn Mẫu 22;
  - người nộp = chủ tài khoản: Ngày sinh / Ngày cấp / Nơi cấp / Địa chỉ lấy từ CCCD CỦA NGƯỜI NỘP; không có thẻ mà số tài
    khoản trùng số giấy tờ của người đại diện trên GCN ĐKDN thì lấy mục người đại diện của giấy chứng nhận. Số điện thoại
    + Email theo đầu mối liên hệ cuối Đơn (mapping), hoặc người chịu trách nhiệm quản lý nội dung (tài liệu mô tả ứng dụng)
    — của người trùng tên tài khoản; ô "Số điện thoại" chỉ nhận số DI ĐỘNG;
  - doanh nghiệp (chủ hồ sơ) → tích "Thông tin người ủy quyền" rồi điền tên, mã số (GCN ĐKDN, không có thì Đơn), ngày đăng
    ký lần đầu, cơ quan cấp, email, địa chỉ trụ sở MỚI theo Đơn — trừ khi đăng nhập bằng tài khoản doanh nghiệp;
  - biên lai = doanh nghiệp, đủ 5 ô mới điền.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.cap_chung_chi_hanh_nghe_bao_quan_tu_bo_phuc_hoi_di_tich.process.mapper import (
    _admin_select,
    _area,
    _date,
    _email,
    _identity,
    _issuer,
    _phone,
)
from app.pipelines.cap_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.process.mapper import (
    _by_name,
    _mobile_in,
    _mst,
    _multiline,
    _short,
    _ten,
)
from app.pipelines.sua_doi_bo_sung_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.process.schema import (
    ALIASES_BY_UI,
    COMP_BY_UI,
    LABEL_GHI_CHU,
    LABEL_MST_UQ,
    LABEL_TEN_UQ,
    S_BL,
    S_CHUNG,
    S_NOP,
    S_UQ,
    UY_QUYEN_CHECKBOX,
)


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []

    def put(section: str, label: str, value) -> None:
        if value in (None, "", {}, []):
            return
        comp = COMP_BY_UI.get((section, label))
        if not comp:
            return
        item = {"name": label, "comp": comp, "value": value, "section": section}
        if aliases := ALIASES_BY_UI.get((section, label)):
            item["aliases"] = aliases
        out.append(item)

    ctx = (options or {}).get("formContext") or {}
    raw_ctx_id = ctx.get("applicantIdentityNumber") or ctx.get("identityNumber")
    ctx_id = _identity(raw_ctx_id)
    ctx_name = _ten(ctx.get("applicantFullname") or ctx.get("fullname"))
    card_id = _identity(values.get("Cccd_SoDinhDanh"))
    card_name = _ten(values.get("Cccd_HoTen"))
    dd_id = _identity(values.get("DaiDien_SoGiayTo"))
    to_chuc = _short(values.get("ToChuc_Ten"))
    ma_so_gcn = _mst(values.get("ToChuc_MaSoGcn"))
    ma_so_don = _mst(values.get("ToChuc_MaSoDon"))
    ma_so = ma_so_gcn or ma_so_don
    email_tc = _email(values.get("ToChuc_Email"))

    # ---- Ghi chú = tóm tắt nội dung đề nghị sửa đổi, bổ sung ----
    ghi_chu = _multiline(values.get("NoiDungDeNghi"))
    put(S_CHUNG, LABEL_GHI_CHU, ghi_chu)
    if not ghi_chu:
        warnings.append("Chưa đọc được nội dung đề nghị sửa đổi, bổ sung (Phần II mục 1 Đơn Mẫu 22) — ô \"Ghi chú\" để trống.")

    # ---- Khối người nộp (Tên + CMND/MST cổng khoá theo tài khoản → không phát) ----
    has_card = bool(card_id or card_name)
    card_is_nop = has_card and (not ctx_id or not card_id or card_id == ctx_id)
    nop_name = ctx_name or (card_name if card_is_nop else "")
    if card_is_nop:
        area = _area(values.get("Cccd_NoiCuTru"))
        ngay_sinh, ngay_cap = _date(values.get("Cccd_NgaySinh")), _date(values.get("Cccd_NgayCap"))
        noi_cap = _issuer(values.get("Cccd_NoiCap"))
    elif ctx_id and dd_id == ctx_id:
        area = _area(values.get("DaiDien_ThuongTru"))
        ngay_sinh, ngay_cap = _date(values.get("DaiDien_NgaySinh")), _date(values.get("DaiDien_NgayCap"))
        noi_cap = _issuer(values.get("DaiDien_NoiCap"))
        nop_name = nop_name or _ten(values.get("DaiDien_HoTen"))
    else:
        area, ngay_sinh, ngay_cap, noi_cap = None, None, None, None
        warnings.append(
            ("CCCD trong hồ sơ không phải của chủ tài khoản đang đăng nhập" if has_card
             else "Hồ sơ không có CCCD của người nộp (số tài khoản cũng không trùng người đại diện trên GCN ĐKDN)")
            + " — cán bộ tự nhập Ngày sinh, Ngày cấp, Nơi cấp và kiểm tra Địa chỉ hành chính / Địa chỉ chi tiết của khối "
            "\"Thông tin người nộp hồ sơ\"."
        )
    put(S_NOP, "Ngày sinh", ngay_sinh)
    put(S_NOP, "Ngày cấp", ngay_cap)
    put(S_NOP, "Nơi cấp", noi_cap)
    put(S_NOP, "Địa chỉ hành chính", _admin_select(area))
    put(S_NOP, "Địa chỉ chi tiết", _short(area.get("diaChi")) if area else None)

    # Liên hệ của người nộp: đầu mối liên hệ (ưu tiên theo mapping) / người chịu trách nhiệm quản lý nội dung.
    nguoi = [(_ten(values.get(f"{p}_HoTen")), values.get(f"{p}_DienThoai"), values.get(f"{p}_Email"))
             for p in ("DauMoi", "QL")]
    if nop_name:
        lien_he = next(((dt, em) for ten, dt, em in nguoi if ten and ten == nop_name), (None, None))
    else:
        lien_he = next(((dt, em) for _ten_, dt, em in nguoi if dt or em), (None, None))
    mobile = _mobile_in(lien_he[0])
    put(S_NOP, "Số điện thoại", mobile)
    put(S_NOP, "Email", _email(lien_he[1]) or email_tc)
    if not mobile:
        warnings.append(
            "Ô \"Số điện thoại\" người nộp chỉ nhận số DI ĐỘNG; hồ sơ không có số di động của người nộp (chủ tài khoản) — "
            "cán bộ nhập tay."
        )

    # ---- Khối người ủy quyền = doanh nghiệp chủ hồ sơ ----
    if ma_so_gcn and ma_so_don and ma_so_gcn != ma_so_don:
        warnings.append(
            f"Mã số doanh nghiệp trên Đơn ({ma_so_don}) khác Giấy chứng nhận đăng ký doanh nghiệp ({ma_so_gcn}) — đã lấy "
            "theo giấy chứng nhận, cán bộ đối chiếu."
        )
    tru_so = _area(values.get("ToChuc_TruSo"))
    hanh_chinh = _admin_select(tru_so)
    chi_tiet = _short(tru_so.get("diaChi")) if tru_so else None
    tu_nop = bool(ma_so) and _mst(raw_ctx_id) == ma_so
    if to_chuc and not tu_nop:
        thieu = [label for label, value in (
            ("tên doanh nghiệp", to_chuc), ("mã số doanh nghiệp", ma_so),
            ("Địa chỉ hành chính", hanh_chinh), ("Địa chỉ chi tiết", chi_tiet),
        ) if not value]
        if thieu:
            warnings.append(
                f"Không tích \"Thông tin người ủy quyền\" cho {to_chuc} vì thiếu: {', '.join(thieu)} — cán bộ tự tích và "
                "nhập chủ hồ sơ."
            )
        else:
            # Tích TRƯỚC: khối chỉ render sau khi tích, engine dựng lại chỉ mục rồi mới tìm ô bên dưới.
            out.append({"name": UY_QUYEN_CHECKBOX, "comp": "liz-checkbox", "value": True, "section": ""})
            put(S_UQ, LABEL_TEN_UQ, to_chuc)
            put(S_UQ, LABEL_MST_UQ, ma_so)
            put(S_UQ, "Ngày cấp", _date(values.get("ToChuc_NgayCapLanDau")))
            put(S_UQ, "Nơi cấp", _short(values.get("ToChuc_CoQuanCap")))
            mobile_tc = _mobile_in(values.get("ToChuc_DienThoai"))
            put(S_UQ, "Số điện thoại", mobile_tc)
            put(S_UQ, "Email", email_tc)
            put(S_UQ, "Địa chỉ hành chính", hanh_chinh)
            put(S_UQ, "Địa chỉ chi tiết", chi_tiet)
            warnings.append(
                f"Đã tích \"Thông tin người ủy quyền\" và điền doanh nghiệp chủ hồ sơ ({to_chuc}). Nộp bằng tài khoản của "
                "chính doanh nghiệp thì bỏ tích."
                + ("" if mobile_tc else " Số máy bàn doanh nghiệp không điền vào ô Số điện thoại (ô chỉ nhận di động).")
            )

    # ---- Thông tin biên lai = doanh nghiệp; nhập một ô thì cổng bắt nhập đủ 5 ô ----
    bien_lai = {
        "Tên khách hàng/đơn vị": to_chuc,
        "MST/Số CCCD": ma_so,
        "Địa chỉ": _short(values.get("ToChuc_TruSoNguyenVan")),
        "Số điện thoại": _phone(values.get("ToChuc_DienThoai")),
        "Email": email_tc,
    }
    if all(bien_lai.values()):
        for label, value in bien_lai.items():
            put(S_BL, label, value)
    else:
        thieu = [label for label, value in bien_lai.items() if not value]
        warnings.append("Không điền \"Thông tin biên lai\" (cổng bắt nhập đủ 5 ô, hồ sơ thiếu: " + ", ".join(thieu) + ").")

    if kinh_gui := _short(values.get("KinhGui")):
        warnings.append(
            f"Đơn kính gửi \"{kinh_gui}\" — kiểm tra ô Cơ quan giải quyết (cổng khoá theo cơ quan chọn lúc vào thủ tục) "
            "đúng cơ quan, đúng tỉnh này."
        )
    warnings.append(
        "Sau khi rà soát phải tự tích ô cam kết \"Tôi cam kết chịu trách nhiệm trước pháp luật…\", chưa tích thì nút "
        "\"Lưu và nộp hồ sơ\" bị khoá."
    )
    return out, warnings
