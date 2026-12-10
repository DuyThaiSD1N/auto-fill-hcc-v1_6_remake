"""Map facts → UI fields (section, mat-label) cho engine fill-liz.js — chấp thuận thay đổi nội dung ghi trong giấy phép
xuất bản bản tin (1.009386).

Mỗi field emit {name=<mat-label>, comp, value, section=<group-header>, aliases?} (xem schema).

Phân vai theo file mapping:
  - "Ghi chú" = tóm tắt mục 3 nội dung đề nghị thay đổi của Văn bản đề nghị + số, ngày giấy phép đã cấp (mục 2);
  - người nộp = chủ tài khoản (mẫu: người chịu trách nhiệm xuất bản MỚI nộp thay tổ chức). Ngày sinh / Ngày cấp / Nơi cấp /
    Địa chỉ lấy từ CCCD CỦA NGƯỜI NỘP; thiếu thẻ mà người nộp là người chịu trách nhiệm mới (số / tên trùng tài khoản,
    hoặc không có mốc tài khoản — giả định của mapping) thì lấy mục 5 Văn bản đề nghị. Số điện thoại (chỉ nhận DI ĐỘNG) +
    Email theo mục 5 khi người nộp là người đó;
  - tổ chức đề nghị → tích "Thông tin người ủy quyền" rồi điền tên, MST, ngày đăng ký lần đầu, cơ quan cấp, email, trụ sở
    — trừ khi đăng nhập bằng tài khoản của tổ chức (MST);
  - biên lai = tổ chức, đủ 5 ô mới điền.
"""

from __future__ import annotations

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
from app.pipelines.chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin.process.schema import (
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


def _chi_tiet(area: dict | None) -> str | None:
    """Ô "Địa chỉ chi tiết": số nhà, đường — viết hoa chữ đầu ("số 12 phố …" → "Số 12 phố …")."""
    text = _short(area.get("diaChi")) if area else None
    return text[:1].upper() + text[1:] if text else None


def _ghi_chu(values: dict) -> str | None:
    """Tóm tắt nội dung đề nghị thay đổi + "(Giấy phép xuất bản bản tin số … ngày …)" như mẫu của mapping."""
    noi_dung = _multiline(values.get("NoiDungDeNghi"))
    if not noi_dung:
        return None
    noi_dung = noi_dung.rstrip(" .;,")
    so = _short(values.get("GiayPhep_So"))
    if so and so not in noi_dung:
        ngay = _date(values.get("GiayPhep_Ngay"))
        noi_dung += f" (Giấy phép xuất bản bản tin số {so}{f' ngày {ngay}' if ngay else ''})"
    return noi_dung + "."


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
    tn_id = _identity(values.get("NguoiTN_SoDinhDanh"))
    tn_name = _ten(values.get("NguoiTN_HoTen"))
    to_chuc = _short(values.get("ToChuc_Ten"))
    ma_so = _mst(values.get("ToChuc_MaSo"))
    email_tc = _email(values.get("ToChuc_Email"))

    # ---- Ghi chú = tóm tắt nội dung đề nghị thay đổi ----
    ghi_chu = _ghi_chu(values)
    put(S_CHUNG, LABEL_GHI_CHU, ghi_chu)
    if not ghi_chu:
        warnings.append("Chưa đọc được nội dung đề nghị thay đổi (mục 3 Văn bản đề nghị) — ô \"Ghi chú\" để trống.")

    # ---- Khối người nộp (Tên + CMND/MST cổng khoá theo tài khoản → không phát) ----
    has_card = bool(card_id or card_name)
    card_is_nop = has_card and (not ctx_id or not card_id or card_id == ctx_id)
    card_is_tn = has_card and bool(
        (card_id and tn_id and card_id == tn_id) or (not (card_id and tn_id) and card_name and card_name == tn_name))
    if not (tn_id or tn_name):
        tn_is_nop = False
    elif ctx_id or ctx_name:
        tn_is_nop = bool((ctx_id and tn_id == ctx_id) or (not (ctx_id and tn_id) and ctx_name and tn_name == ctx_name))
    else:
        # Không có mốc tài khoản: giả định của mapping (người chịu trách nhiệm mới nộp thay tổ chức), trừ khi thẻ CCCD
        # trong hồ sơ là của người khác.
        tn_is_nop = not has_card or card_is_tn
        warnings.append(
            f"Chưa đọc được tài khoản đang đăng nhập — khối \"Thông tin người nộp hồ sơ\" điền theo người chịu trách nhiệm "
            f"xuất bản mới ({_short(values.get('NguoiTN_HoTen'))}); nộp bằng tài khoản người khác thì cán bộ sửa lại."
            if tn_is_nop else ""
        )
    tn_area = _area(values.get("NguoiTN_NoiCuTru"))
    if card_is_nop:
        area = _area(values.get("Cccd_NoiCuTru")) or (tn_area if tn_is_nop else None)
        ngay_sinh = _date(values.get("Cccd_NgaySinh")) or (_date(values.get("NguoiTN_NgaySinh")) if tn_is_nop else None)
        ngay_cap = _date(values.get("Cccd_NgayCap")) or (_date(values.get("NguoiTN_NgayCap")) if tn_is_nop else None)
        noi_cap = _issuer(values.get("Cccd_NoiCap")) or (_issuer(values.get("NguoiTN_NoiCap")) if tn_is_nop else None)
    elif tn_is_nop:
        area = tn_area
        ngay_sinh, ngay_cap = _date(values.get("NguoiTN_NgaySinh")), _date(values.get("NguoiTN_NgayCap"))
        noi_cap = _issuer(values.get("NguoiTN_NoiCap"))
    else:
        area, ngay_sinh, ngay_cap, noi_cap = None, None, None, None
        warnings.append(
            ("CCCD trong hồ sơ không phải của chủ tài khoản đang đăng nhập" if has_card
             else "Hồ sơ không có CCCD của người nộp (tài khoản cũng không trùng người chịu trách nhiệm xuất bản mới)")
            + " — cán bộ tự nhập Ngày sinh, Ngày cấp, Nơi cấp, Số điện thoại, Email và kiểm tra Địa chỉ hành chính / Địa "
            "chỉ chi tiết của khối \"Thông tin người nộp hồ sơ\"."
        )
    put(S_NOP, "Ngày sinh", ngay_sinh)
    put(S_NOP, "Ngày cấp", ngay_cap)
    put(S_NOP, "Nơi cấp", noi_cap)
    put(S_NOP, "Địa chỉ hành chính", _admin_select(area))
    put(S_NOP, "Địa chỉ chi tiết", _chi_tiet(area))

    mobile = _mobile_in(values.get("NguoiTN_DienThoai")) if tn_is_nop else None
    put(S_NOP, "Số điện thoại", mobile)
    put(S_NOP, "Email", (_email(values.get("NguoiTN_Email")) if tn_is_nop else None) or email_tc)
    if not mobile:
        warnings.append(
            "Ô \"Số điện thoại\" người nộp (bắt buộc) chỉ nhận số DI ĐỘNG; hồ sơ không có số di động của người nộp (chủ tài "
            "khoản) — cán bộ nhập tay."
        )

    # ---- Khối người ủy quyền = cơ quan, tổ chức đề nghị ----
    tru_so = _area(values.get("ToChuc_TruSo"))
    hanh_chinh = _admin_select(tru_so)
    chi_tiet = _chi_tiet(tru_so)
    tu_nop = bool(ma_so) and _mst(raw_ctx_id) == ma_so
    if to_chuc and not tu_nop:
        thieu = [label for label, value in (
            ("tên tổ chức", to_chuc), ("mã số doanh nghiệp", ma_so),
            ("Địa chỉ hành chính", hanh_chinh), ("Địa chỉ chi tiết", chi_tiet),
        ) if not value]
        if thieu:
            warnings.append(
                f"Không tích \"Thông tin người ủy quyền\" cho {to_chuc} vì thiếu: {', '.join(thieu)} — nộp thay tổ chức thì "
                "cán bộ tự tích và nhập."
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
                f"Đã tích \"Thông tin người ủy quyền\" và điền tổ chức đề nghị ({to_chuc}) — người nộp là cá nhân nộp thay "
                "tổ chức (nên kèm giấy ủy quyền / giới thiệu nếu Sở yêu cầu). Nộp bằng tài khoản của chính tổ chức thì bỏ tích."
                + ("" if mobile_tc else " Số máy bàn của tổ chức không điền vào ô Số điện thoại (ô chỉ nhận di động).")
            )

    # ---- Thông tin biên lai = tổ chức; nhập một ô thì cổng bắt nhập đủ 5 ô ----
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

    if not (tn_id or tn_name):
        warnings.append(
            "Chưa đọc được người chịu trách nhiệm xuất bản sau khi thay đổi (mục 5 Văn bản đề nghị) — cán bộ đối chiếu."
        )
    if kinh_gui := _short(values.get("KinhGui")):
        warnings.append(
            f"Văn bản kính gửi \"{kinh_gui}\" — kiểm tra ô Cơ quan giải quyết (cổng khoá theo cơ quan chọn lúc vào thủ tục) "
            "đúng cơ quan, đúng tỉnh này."
        )
    warnings.append(
        "Sau khi rà soát phải tự tích ô cam kết \"Tôi cam kết chịu trách nhiệm trước pháp luật…\", chưa tích thì nút "
        "\"Lưu và nộp hồ sơ\" bị khoá."
    )
    return out, [w for w in warnings if w]
