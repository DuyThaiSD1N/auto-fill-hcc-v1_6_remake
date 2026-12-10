"""Map facts → UI fields (section, mat-label) cho engine fill-liz.js — đăng cai tổ chức giải thi đấu vô địch từng môn thể
thao cấp tỉnh (1.001782).

Mỗi field emit {name=<mat-label>, comp, value, section=<group-header>, aliases?} (xem schema).

Phân vai theo file mapping:
  - "Ghi chú" = "<đơn vị> nộp hồ sơ đề nghị đăng cai <tên giải>; thời gian dự kiến từ ngày … đến ngày …; hồ sơ gồm: …";
  - người nộp = chủ tài khoản (mẫu: người đại diện của đơn vị). Ngày sinh / Ngày cấp / Nơi cấp / Địa chỉ lấy từ CCCD CỦA
    NGƯỜI NỘP; không có thẻ thì địa chỉ theo trụ sở đơn vị (mapping: nộp với tư cách tổ chức). Số điện thoại (chỉ nhận
    DI ĐỘNG) + Email theo dòng liên hệ của người đại diện khi người nộp là người đó, còn lại email đơn vị;
  - đơn vị đăng cai → tích "Thông tin người ủy quyền" rồi điền tên, MST (nếu hồ sơ có), điện thoại di động, email, trụ
    sở — trừ khi đăng nhập bằng tài khoản của chính đơn vị (MST);
  - biên lai = đơn vị, đủ 5 ô mới điền (hồ sơ thường không ghi MST → để trống);
  - bảng phí "Số lượng" = 1.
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
    _short,
    _ten,
)
from app.pipelines.chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin.process.mapper import _chi_tiet
from app.pipelines.dang_cai_to_chuc_giai_thi_dau_vo_dich_tung_mon_the_thao_cap_tinh.process.schema import (
    ALIASES_BY_UI,
    COMP_BY_UI,
    LABEL_GHI_CHU,
    LABEL_MST_UQ,
    LABEL_SO_LUONG,
    LABEL_TEN_UQ,
    S_BL,
    S_CHUNG,
    S_NOP,
    S_UQ,
    UY_QUYEN_CHECKBOX,
)

HO_SO_GOM = "Đơn xin đăng cai tổ chức giải thi đấu, Điều lệ giải, Chương trình thi đấu (mỗi loại 01 bản chính)"
_NGAY = re.compile(r"\b(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})\b")


def _ngay_in(value: Any) -> str | None:
    """Ngày giữ như in trên Đơn ("06/3/2027"), chỉ bỏ chữ "ngày" và khoảng trắng thừa."""
    match = _NGAY.search(str(value or ""))
    return "/".join(match.groups()) if match else None


def _ghi_chu(values: dict) -> str | None:
    ten_giai = _short(values.get("TenGiai"))
    if not ten_giai:
        return None
    ten_giai = ten_giai.rstrip(" .;,")
    don_vi = _short(values.get("DonVi_Ten"))
    cau = f"{don_vi} nộp hồ sơ đề nghị đăng cai {ten_giai}" if don_vi else f"Nộp hồ sơ đề nghị đăng cai {ten_giai}"
    tu, den = _ngay_in(values.get("ThoiGian_TuNgay")), _ngay_in(values.get("ThoiGian_DenNgay"))
    if tu and den:
        cau += f"; thời gian dự kiến từ ngày {tu} đến ngày {den}"
    elif tu:
        cau += f"; thời gian dự kiến từ ngày {tu}"
    return f"{cau}; hồ sơ gồm: {HO_SO_GOM}."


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
    dd_name = _ten(values.get("DaiDien_HoTen"))
    don_vi = _short(values.get("DonVi_Ten"))
    ma_so = _mst(values.get("DonVi_MaSo"))
    email_dv = _email(values.get("DonVi_Email"))
    tru_so = _area(values.get("DonVi_TruSo"))

    # ---- Ghi chú + Số lượng (bảng phí) ----
    ghi_chu = _ghi_chu(values)
    put(S_CHUNG, LABEL_GHI_CHU, ghi_chu)
    if not ghi_chu:
        warnings.append("Chưa đọc được tên giải thi đấu (mục II.1 Đơn xin đăng cai) — ô \"Ghi chú\" để trống.")
    put(S_CHUNG, LABEL_SO_LUONG, "1")

    # ---- Khối người nộp (Tên + CMND/MST cổng khoá theo tài khoản → không phát) ----
    has_card = bool(card_id or card_name)
    card_is_nop = has_card and (not ctx_id or not card_id or card_id == ctx_id)
    if not dd_name:
        dd_is_nop = False
    elif ctx_id or ctx_name:
        dd_is_nop = bool((ctx_name and dd_name == ctx_name) or (card_is_nop and card_name and card_name == dd_name))
    else:
        # Không có mốc tài khoản: giả định của mapping (người đại diện nộp thay đơn vị), trừ khi thẻ CCCD trong hồ sơ là
        # của người khác.
        dd_is_nop = not has_card or not card_name or card_name == dd_name
        if dd_is_nop:
            warnings.append(
                f"Chưa đọc được tài khoản đang đăng nhập — Số điện thoại / Email người nộp lấy theo người đại diện "
                f"({_short(values.get('DaiDien_HoTen'))}); nộp bằng tài khoản người khác thì cán bộ sửa lại."
            )

    if card_is_nop:
        area = _area(values.get("Cccd_NoiCuTru"))
        put(S_NOP, "Ngày sinh", _date(values.get("Cccd_NgaySinh")))
        put(S_NOP, "Ngày cấp", _date(values.get("Cccd_NgayCap")))
        put(S_NOP, "Nơi cấp", _issuer(values.get("Cccd_NoiCap")))
    else:
        area = None
        warnings.append(
            ("CCCD trong hồ sơ không phải của chủ tài khoản đang đăng nhập" if has_card
             else "Hồ sơ không có CCCD của người nộp")
            + " — Ngày sinh, Ngày cấp, Nơi cấp của khối \"Thông tin người nộp hồ sơ\" để trống, cán bộ tự nhập nếu cần."
        )
    if not area and tru_so:
        area = tru_so
        warnings.append(
            "Địa chỉ hành chính / Địa chỉ chi tiết của người nộp điền theo trụ sở đơn vị đăng cai (hồ sơ không có CCCD của "
            "người nộp) — nộp với tư cách cá nhân thì cán bộ sửa theo nơi cư trú."
        )
    put(S_NOP, "Địa chỉ hành chính", _admin_select(area))
    put(S_NOP, "Địa chỉ chi tiết", _chi_tiet(area))

    mobile = _mobile_in(values.get("DaiDien_DienThoai")) if dd_is_nop else None
    put(S_NOP, "Số điện thoại", mobile)
    put(S_NOP, "Email", (_email(values.get("DaiDien_Email")) if dd_is_nop else None) or email_dv)
    if not mobile:
        warnings.append(
            "Ô \"Số điện thoại\" người nộp (bắt buộc) chỉ nhận số DI ĐỘNG; hồ sơ không có số di động của người nộp (chủ tài "
            "khoản) — cán bộ nhập tay."
        )

    # ---- Khối người ủy quyền = đơn vị đăng cai ----
    hanh_chinh = _admin_select(tru_so)
    chi_tiet = _chi_tiet(tru_so)
    tu_nop = bool(ma_so) and _mst(raw_ctx_id) == ma_so
    if don_vi and not tu_nop:
        thieu = [label for label, value in (
            ("Địa chỉ hành chính", hanh_chinh), ("Địa chỉ chi tiết", chi_tiet),
        ) if not value]
        if thieu:
            warnings.append(
                f"Không tích \"Thông tin người ủy quyền\" cho {don_vi} vì thiếu: {', '.join(thieu)} — nộp thay đơn vị thì "
                "cán bộ tự tích và nhập."
            )
        else:
            # Tích TRƯỚC: khối chỉ render sau khi tích, engine dựng lại chỉ mục rồi mới tìm ô bên dưới.
            out.append({"name": UY_QUYEN_CHECKBOX, "comp": "liz-checkbox", "value": True, "section": ""})
            put(S_UQ, LABEL_TEN_UQ, don_vi)
            put(S_UQ, LABEL_MST_UQ, ma_so)
            mobile_dv = _mobile_in(values.get("DonVi_DienThoai"))
            put(S_UQ, "Số điện thoại", mobile_dv)
            put(S_UQ, "Email", email_dv)
            put(S_UQ, "Địa chỉ hành chính", hanh_chinh)
            put(S_UQ, "Địa chỉ chi tiết", chi_tiet)
            warnings.append(
                f"Đã tích \"Thông tin người ủy quyền\" và điền đơn vị đăng cai ({don_vi}) — người nộp là cá nhân nộp thay "
                "đơn vị. Nộp bằng tài khoản của chính đơn vị thì bỏ tích."
                + ("" if ma_so else " Hồ sơ không ghi mã số thuế của đơn vị — ô CMND/Hộ chiếu/MST để trống.")
                + ("" if mobile_dv else " Số máy bàn của đơn vị không điền vào ô Số điện thoại (ô chỉ nhận di động).")
            )

    # ---- Thông tin biên lai = đơn vị; nhập một ô thì cổng bắt nhập đủ 5 ô ----
    bien_lai = {
        "Tên khách hàng/đơn vị": don_vi,
        "MST/Số CCCD": ma_so,
        "Địa chỉ": _short(values.get("DonVi_TruSoNguyenVan")),
        "Số điện thoại": _phone(values.get("DonVi_DienThoai")),
        "Email": email_dv,
    }
    if all(bien_lai.values()):
        for label, value in bien_lai.items():
            put(S_BL, label, value)
    else:
        thieu = [label for label, value in bien_lai.items() if not value]
        warnings.append("Không điền \"Thông tin biên lai\" (cổng bắt nhập đủ 5 ô, hồ sơ thiếu: " + ", ".join(thieu) + ").")

    if not dd_name:
        warnings.append("Chưa đọc được người đại diện của đơn vị (mục I Đơn xin đăng cai) — cán bộ đối chiếu người nộp.")
    if kinh_gui := _short(values.get("KinhGui")):
        warnings.append(
            f"Đơn kính gửi \"{kinh_gui}\" — kiểm tra ô Cơ quan giải quyết (cổng khoá theo cơ quan chọn lúc vào thủ tục) "
            "đúng Sở Văn hóa, Thể thao và Du lịch của tỉnh này."
        )
    warnings.append(
        "Sau khi rà soát phải tự tích ô cam kết \"Tôi cam kết chịu trách nhiệm trước pháp luật…\", chưa tích thì nút "
        "\"Lưu và nộp hồ sơ\" bị khoá."
    )
    return out, [w for w in warnings if w]
