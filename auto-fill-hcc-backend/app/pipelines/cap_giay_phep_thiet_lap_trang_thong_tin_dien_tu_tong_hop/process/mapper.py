"""Map facts → UI fields (section, mat-label) cho engine fill-liz.js — cấp GP thiết lập trang TTĐT tổng hợp (2.001098).

Mỗi field emit {name=<mat-label>, comp, value, section=<group-header>, after?, aliases?} (xem schema).

Phân vai theo file mapping:
  - người nộp = chủ tài khoản: Ngày sinh / Ngày cấp / Nơi cấp / Địa chỉ lấy từ CCCD CỦA NGƯỜI NỘP; không có thẻ mà số tài
    khoản trùng số giấy tờ của người đại diện trên GCN ĐKDN thì lấy mục người đại diện của giấy chứng nhận. Email = email
    doanh nghiệp. Ô "Số điện thoại" chỉ nhận số DI ĐỘNG → lấy số di động trong dòng điện thoại của chính người nộp (nhân
    sự 10a / 10b / đầu mối liên hệ trùng tên tài khoản; chưa biết tên tài khoản thì người 10a như mapping);
  - doanh nghiệp (chủ hồ sơ) → tích "Thông tin người ủy quyền" rồi điền tên, mã số, ngày đăng ký lần đầu, cơ quan cấp,
    email, địa chỉ trụ sở — trừ khi đăng nhập bằng chính tài khoản doanh nghiệp. Chỉ tích khi đủ tên, mã số, địa chỉ;
  - khối Mẫu 16 Phần I–III chép nguyên văn; biên lai = doanh nghiệp, đủ 5 ô mới điền.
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
from app.pipelines.cap_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.process.schema import (
    AFTER_BY_UI,
    ALIASES_BY_UI,
    COMP_BY_UI,
    LABEL_CAP_NGAY,
    LABEL_DT,
    LABEL_GCN,
    LABEL_MAY_CHU,
    S_ANY,
    S_BL,
    S_DM,
    S_NOP,
    S_P1,
    S_QL,
    S_TN,
    S_UQ,
    UY_QUYEN_CHECKBOX,
)

_MOBILE_RE = re.compile(r"^0(3|5|7|8|9)\d{8}$")
_DANH_XUNG = re.compile(r"^(ông|bà|anh|chị)\s+", re.IGNORECASE)
# Một số điện thoại trong dòng ghi nhiều số: "024 3795 6688 (máy lẻ 102) – 0987 654 321".
_SO_DT = re.compile(r"(?:\+84|0)[\d .]{7,14}\d")


def _by_name(fields: list[dict]) -> dict:
    return {f["name"]: f["value"] for f in fields if f.get("value") not in (None, "", {}, [])}


def _short(value: Any) -> str | None:
    text = _text(value)
    return (text.rstrip(" ;,") or None) if text else None


def _multiline(value: Any) -> str | None:
    if isinstance(value, list):
        value = "\n".join(str(v) for v in value if v not in (None, ""))
    if value in (None, "", {}) or isinstance(value, dict):
        return None
    lines = [" ".join(line.split()) for line in str(value).splitlines()]
    return "\n".join(line for line in lines if line) or None


def _mobile_in(value: Any) -> str | None:
    """Số DI ĐỘNG đầu tiên trong dòng điện thoại (bỏ số máy bàn, máy lẻ)."""
    for match in _SO_DT.finditer(str(value or "")):
        digits = _phone(match.group(0))
        if digits and _MOBILE_RE.match(digits):
            return digits
    return None


def _mst(value: Any) -> str | None:
    digits = re.sub(r"\D", "", _text(value) or "")
    return digits if len(digits) in (10, 13) else None


def _ten(value: Any) -> str:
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
        if after := AFTER_BY_UI.get((section, label)):
            item["after"] = after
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
    ma_so = _mst(values.get("ToChuc_MaSo"))
    email_tc = _email(values.get("ToChuc_Email"))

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
    put(S_NOP, "Email", email_tc)

    nguoi = [(_ten(values.get(f"{p}_HoTen")), values.get(f"{p}_DienThoai")) for p in ("TN", "QL", "DauMoi")]
    if nop_name:
        dong_dt = next((dt for ten, dt in nguoi if ten and ten == nop_name), None)
    else:
        dong_dt = nguoi[0][1]  # chưa biết tên tài khoản → giả định người 10a tự nộp (như mapping)
    mobile = _mobile_in(dong_dt)
    put(S_NOP, "Số điện thoại", mobile)
    if not mobile:
        warnings.append(
            "Ô \"Số điện thoại\" người nộp chỉ nhận số DI ĐỘNG; hồ sơ không có số di động của người nộp (chủ tài khoản) — "
            "cán bộ nhập tay."
        )

    # ---- Khối người ủy quyền = doanh nghiệp chủ hồ sơ ----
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
            put(S_UQ, "Tên người / Tên đơn vị ủy quyền", to_chuc)
            put(S_UQ, "CMND/Hộ chiếu/MST Doanh nghiệp", ma_so)
            put(S_UQ, "Ngày cấp", _date(values.get("ToChuc_NgayCapLanDau")))
            put(S_UQ, "Nơi cấp", _short(values.get("ToChuc_CoQuanCap")))
            put(S_UQ, "Số điện thoại", _mobile_in(values.get("ToChuc_DienThoai")))
            put(S_UQ, "Email", email_tc)
            put(S_UQ, "Địa chỉ hành chính", hanh_chinh)
            put(S_UQ, "Địa chỉ chi tiết", chi_tiet)
            warnings.append(
                f"Đã tích \"Thông tin người ủy quyền\" và điền doanh nghiệp chủ hồ sơ ({to_chuc}) — eForm không có ô riêng "
                "cho tên, điện thoại, thư điện tử doanh nghiệp (Phần I mục 2, 5 Mẫu 16). Nộp bằng tài khoản của chính "
                "doanh nghiệp thì bỏ tích."
                + ("" if _mobile_in(values.get("ToChuc_DienThoai")) else
                   " Số máy bàn doanh nghiệp không điền vào ô Số điện thoại (ô chỉ nhận di động).")
            )

    # ---- Mẫu 16 Phần I. Thông tin chung ----
    tru_so_text = _short(values.get("ToChuc_TruSoNguyenVan"))
    put(S_ANY, "Tên cơ quan chủ quản (nếu có)", _short(values.get("ToChuc_CoQuanChuQuan")))
    put(S_ANY, "Địa chỉ trụ sở chính", tru_so_text)
    put(S_ANY, "Địa chỉ trụ sở giao dịch (nếu có)", _short(values.get("ToChuc_TruSoGiaoDich")))
    put(S_ANY, LABEL_GCN, ma_so or _short(values.get("ToChuc_MaSo")))
    put(S_ANY, "Cơ quan cấp", _short(values.get("ToChuc_CoQuanCap")))
    put(S_ANY, LABEL_CAP_NGAY, _date(values.get("ToChuc_NgayCapLanDau")))
    put(S_P1, "Nơi cấp", _short(values.get("ToChuc_NoiCap")))
    put(S_ANY, "Fax", _short(values.get("ToChuc_Fax")))
    put(S_ANY, "Website", _short(values.get("ToChuc_Website")))

    # ---- Phần II. Mô tả tóm tắt ----
    for fact, label in (
        ("Trang_Ten", "Tên trang (nếu có)"),
        ("Trang_MucDich", "Mục đích thiết lập trang thông tin điện tử tổng hợp"),
        ("Trang_NoiDung", "Nội dung thông tin cung cấp trên trang thông tin điện tử tổng hợp; các chuyên mục, loại hình "
                          "thông tin"),
        ("Trang_DoiTuong", "Đối tượng phục vụ"),
        ("Trang_NguonTin", "Nguồn tin"),
        ("Trang_BaoChiLienKet", "Tên cơ quan báo chí, lĩnh vực thông tin liên kết (nếu có hoạt động hợp tác liên kết "
                                "với cơ quan báo chí sản xuất tin bài)"),
        ("Trang_PhuongThuc", "Phương thức cung cấp thông tin"),
        ("Trang_TenMien", "a) Trên trang thông tin điện tử tại tên miền"),
        ("Trang_UngDung", "b) Qua ứng dụng"),
        ("Trang_KhoUngDung", "Phân phối trên kho ứng dụng"),
        ("Trang_NhaCungCapInternet", "Nhà cung cấp dịch vụ kết nối Internet"),
        ("Trang_MayChu", LABEL_MAY_CHU),
        ("Trang_ThoiHan", "Thời gian đề nghị cấp phép"),
        ("Trang_EmailNhanMa", "Địa chỉ thư điện tử nhận đoạn mã (thể hiện biểu tượng trang thông tin điện tử tổng hợp "
                              "đã được cấp phép)"),
    ):
        put(S_ANY, label, _short(values.get(fact)))
    for prefix, section in (("TN", S_TN), ("QL", S_QL)):
        put(section, "Họ và tên", _short(values.get(f"{prefix}_HoTen")))
        put(section, "Chức danh", _short(values.get(f"{prefix}_ChucDanh")))
        put(section, LABEL_DT, _short(values.get(f"{prefix}_DienThoai")))

    # ---- Phần III. Tài liệu kèm theo + đầu mối liên hệ ----
    put(S_ANY, "Tài liệu kèm theo", _multiline(values.get("TaiLieuKemTheo")))
    put(S_DM, "Họ và tên", _short(_DANH_XUNG.sub("", _short(values.get("DauMoi_HoTen")) or "")))
    put(S_DM, "Chức vụ", _short(values.get("DauMoi_ChucVu")))
    put(S_DM, "Điện thoại", _short(values.get("DauMoi_DienThoai")))
    put(S_DM, "Email", _email(values.get("DauMoi_Email")))

    # ---- Thông tin biên lai = doanh nghiệp; nhập một ô thì cổng bắt nhập đủ 5 ô ----
    bien_lai = {
        "Tên khách hàng/đơn vị": to_chuc,
        "MST/Số CCCD": ma_so,
        "Địa chỉ": tru_so_text,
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
    if not _short(values.get("Trang_TenMien")):
        warnings.append("Chưa đọc được tên miền trang thông tin điện tử (Phần II mục 7a Mẫu 16) — cán bộ kiểm tra.")
    warnings.append(
        "Sau khi rà soát phải tự tích ô cam kết \"Tôi cam kết chịu trách nhiệm trước pháp luật…\", chưa tích thì nút "
        "\"Lưu và nộp hồ sơ\" bị khoá."
    )
    return out, warnings
