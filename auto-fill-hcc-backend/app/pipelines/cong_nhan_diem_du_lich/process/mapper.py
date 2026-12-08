"""Map facts → UI fields (section, mat-label) cho engine fill-liz.js — công nhận điểm du lịch (1.004528).

Mỗi field emit {name=<mat-label>, comp, value, section=<group-header>, aliases?} (xem schema).

Phân vai theo file mapping:
  - người nộp = chủ tài khoản (thường là người đại diện ký Đơn): Ngày sinh / Ngày cấp / Nơi cấp / Địa chỉ chỉ điền khi
    hồ sơ có CCCD CỦA NGƯỜI NỘP (số thẻ trùng số tài khoản, hoặc chưa biết số tài khoản). Email = email trên Đơn. Ô "Số
    điện thoại" của cổng chỉ nhận số DI ĐỘNG: Đơn có số di động thì lấy, không thì lấy số di động của người đại diện
    (Bản thuyết minh mục I.4) khi người nộp chính là người đại diện; còn lại cảnh báo;
  - tổ chức sở hữu điểm du lịch KHÁC người nộp → tích "Thông tin người ủy quyền" rồi điền tổ chức (MST = số GCN ĐKDN,
    ngày cấp lần đầu, cơ quan cấp, liên hệ, địa chỉ). Chỉ tích khi đủ tên, MST và địa chỉ — tích mà thiếu thì cổng báo đỏ;
  - khối Đơn: Fax, Website, Tên điểm du lịch. Biên lai để trống (thủ tục không thu phí).
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.cap_chung_chi_hanh_nghe_bao_quan_tu_bo_phuc_hoi_di_tich.process.mapper import (
    _admin_select,
    _area,
    _date,
    _email,
    _fold,
    _identity,
    _issuer,
    _phone,
    _text,
)
from app.pipelines.cong_nhan_diem_du_lich.process.schema import (
    ALIASES_BY_UI,
    COMP_BY_UI,
    LABEL_MST_UQ,
    LABEL_TEN_UQ,
    LABEL_WEBSITE,
    S_DON,
    S_NOP,
    S_UQ,
    UY_QUYEN_CHECKBOX,
)

# Ô "Số điện thoại" của cổng chỉ nhận số DI ĐỘNG — số cố định bị từ chối.
_MOBILE_RE = re.compile(r"^0(3|5|7|8|9)\d{8}$")
_DANH_XUNG = re.compile(r"^(ông|bà|anh|chị)\s+", re.IGNORECASE)


def _by_name(fields: list[dict]) -> dict:
    return {f["name"]: f["value"] for f in fields if f.get("value") not in (None, "", {}, [])}


def _short(value: Any) -> str | None:
    text = _text(value)
    return (text.rstrip(" .;,") or None) if text else None


def _mobile(value: Any) -> str | None:
    digits = _phone(value)
    return digits if digits and _MOBILE_RE.match(digits) else None


def _mst(value: Any) -> str | None:
    """Mã số doanh nghiệp 10 số (chi nhánh 13 số, in dạng '0101234567-001')."""
    digits = re.sub(r"\D", "", _text(value) or "")
    return digits if len(digits) in (10, 13) else None


def _ten_nguoi(value: Any) -> str:
    return _fold(_DANH_XUNG.sub("", _short(value) or ""))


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
    ctx_id = _identity(ctx.get("applicantIdentityNumber") or ctx.get("identityNumber"))
    ctx_name = _ten_nguoi(ctx.get("applicantFullname") or ctx.get("fullname"))
    card_id = _identity(values.get("Cccd_SoDinhDanh"))
    card_name = _ten_nguoi(values.get("Cccd_HoTen"))
    dai_dien = _ten_nguoi(values.get("DaiDien_HoTen"))
    to_chuc = _short(values.get("ToChuc_Ten"))
    email = _email(values.get("ToChuc_Email"))
    phone_don = _short(values.get("ToChuc_DienThoai"))

    # ---- Khối người nộp (Tên + CMND/MST cổng khoá theo tài khoản → không phát) ----
    has_card = bool(card_id or card_name)
    card_is_nop = has_card and (not ctx_id or not card_id or card_id == ctx_id)
    if card_is_nop:
        area = _area(values.get("Cccd_NoiCuTru"))
        put(S_NOP, "Ngày sinh", _date(values.get("Cccd_NgaySinh")))
        put(S_NOP, "Ngày cấp", _date(values.get("Cccd_NgayCap")))
        put(S_NOP, "Nơi cấp", _issuer(values.get("Cccd_NoiCap")))
        put(S_NOP, "Địa chỉ hành chính", _admin_select(area))
        put(S_NOP, "Địa chỉ chi tiết", _short(area.get("diaChi")) if area else None)
    else:
        warnings.append(
            ("CCCD trong hồ sơ không phải của chủ tài khoản đang đăng nhập" if has_card
             else "Hồ sơ không có CCCD của người nộp")
            + " — cán bộ tự nhập Ngày sinh, Ngày cấp, Nơi cấp và kiểm tra Địa chỉ hành chính / Địa chỉ chi tiết của khối "
            "\"Thông tin người nộp hồ sơ\" (cổng điền sẵn theo tài khoản)."
        )
    put(S_NOP, "Email", email)
    nop_la_dai_dien = bool(dai_dien) and (
        dai_dien == ctx_name if ctx_name else (not has_card or (card_is_nop and card_name in ("", dai_dien)))
    )
    mobile = _mobile(phone_don) or (_mobile(values.get("DaiDien_DienThoai")) if nop_la_dai_dien else None)
    put(S_NOP, "Số điện thoại", mobile)
    if not mobile:
        warnings.append(
            "Ô \"Số điện thoại\" người nộp chỉ nhận số DI ĐỘNG; hồ sơ chỉ có số máy bàn"
            + (f" ({phone_don})" if phone_don else "") + " — cán bộ nhập số di động của người nộp."
        )

    # ---- Khối người ủy quyền = tổ chức sở hữu, quản lý điểm du lịch ----
    mst = _mst(values.get("Gcn_So"))
    area_tc = _area(values.get("ToChuc_DiaChi"))
    hanh_chinh = _admin_select(area_tc)
    chi_tiet = _short(area_tc.get("diaChi")) if area_tc else None
    ten_tc = _ten_nguoi(to_chuc)
    # Tự nộp: chủ điểm du lịch là chính cá nhân người nộp / người ký, hoặc đăng nhập bằng tài khoản của tổ chức (MST).
    ctx_mst = _mst(ctx.get("applicantIdentityNumber") or ctx.get("identityNumber"))
    tu_nop = (bool(ten_tc) and ten_tc in {n for n in (ctx_name, card_name, dai_dien) if n}) or (
        bool(mst) and ctx_mst == mst)
    if to_chuc and not tu_nop:
        thieu = [label for label, value in (
            ("tên tổ chức", to_chuc), ("mã số doanh nghiệp (số GCN ĐKDN)", mst),
            ("Địa chỉ hành chính", hanh_chinh), ("Địa chỉ chi tiết", chi_tiet),
        ) if not value]
        if thieu:
            warnings.append(
                f"Không tích \"Thông tin người ủy quyền\" cho {to_chuc} vì thiếu: {', '.join(thieu)} — nộp thay tổ chức "
                "thì cán bộ tự tích và nhập."
            )
        else:
            # Tích TRƯỚC: khối chỉ render sau khi tích, engine dựng lại chỉ mục rồi mới tìm ô bên dưới.
            out.append({"name": UY_QUYEN_CHECKBOX, "comp": "liz-checkbox", "value": True, "section": ""})
            put(S_UQ, LABEL_TEN_UQ, to_chuc)
            put(S_UQ, LABEL_MST_UQ, mst)
            put(S_UQ, "Ngày cấp", _date(values.get("Gcn_NgayCapLanDau")))
            put(S_UQ, "Nơi cấp", _short(values.get("Gcn_CoQuanCap")))
            put(S_UQ, "Số điện thoại", _mobile(phone_don))
            put(S_UQ, "Email", email)
            put(S_UQ, "Địa chỉ hành chính", hanh_chinh)
            put(S_UQ, "Địa chỉ chi tiết", chi_tiet)
            warnings.append(
                f"Đã tích \"Thông tin người ủy quyền\" và điền tổ chức sở hữu điểm du lịch ({to_chuc}) — người nộp là cá "
                "nhân nộp thay tổ chức. Nộp bằng tài khoản của chính tổ chức thì bỏ tích."
            )

    # ---- Khối "Thông tin đơn đề nghị công nhận điểm du lịch" ----
    put(S_DON, "Fax", _short(values.get("ToChuc_Fax")))
    put(S_DON, LABEL_WEBSITE, _short(values.get("ToChuc_Website")))
    diem = _short(values.get("Diem_Ten"))
    put(S_DON, "Tên điểm du lịch", diem)
    if not diem:
        warnings.append("Chưa đọc được tên điểm du lịch (Đơn / Bản thuyết minh mục I.1) — cán bộ nhập tay.")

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
