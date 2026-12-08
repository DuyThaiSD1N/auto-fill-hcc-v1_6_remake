"""Map facts → UI fields (section, mat-label) cho engine fill-liz.js — cấp giấy phép xuất bản bản tin (1.009374).

Mỗi field emit {name=<mat-label>, comp, value, section=<cụm group-header>, after=[nhãn ô mốc]} (xem schema).

Phân vai theo file mapping:
  - người nộp (Phần II) = chủ tài khoản: chỉ điền khi hồ sơ có CCCD CỦA NGƯỜI NỘP (thẻ không phải của người chịu trách
    nhiệm, hoặc trùng số định danh tài khoản). Số điện thoại di động + email người nộp không có trong hồ sơ → cảnh báo;
  - người được giải quyết (Phần III, đang ẩn) + doanh nghiệp (Phần IV) = tổ chức đề nghị; người đại diện pháp luật =
    người chịu trách nhiệm xuất bản (giả định của mapping → cảnh báo);
  - khối đề nghị = Tờ khai mục 1–10. Thứ tự nguồn: CCCD > Quyết định thành lập > Tờ khai > Đơn > SYLL > Măng-sét; riêng
    "Số lượng" lấy Công văn điều chỉnh (văn bản mới nhất) trước.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines._shared.compact_agent.issuer import normalize_issuer
from app.pipelines.cap_giay_phep_ban_tin.process.schema import (
    AFTER_BY_UI,
    COMP_BY_UI,
    LABEL_CAP_NGAY,
    LABEL_DIA_DIEM,
    LABEL_GIAY_TO_TL,
    LABEL_SO_CCCD_TN,
    S_DE,
    S_DE_XB,
    S_DN,
    S_GQ,
    S_NOP,
)
from app.pipelines.cap_giay_phep_xuat_ban_tai_lieu_khong_kinh_doanh.process.mapper import (
    _area,
    _commune_label,
    _date,
    _fold,
    _full_address,
    _identity,
    _phone,
    _province_label,
    _text,
)

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
# Ô "Số điện thoại" của cổng chỉ nhận số DI ĐỘNG (mapping: ^(\+84|0)(32|33|…|87)\d{7,8}$) — số cố định bị từ chối.
_MOBILE_RE = re.compile(r"^0(3|5|7|8|9)\d{8}$")


def _by_name(fields: list[dict]) -> dict:
    return {f["name"]: f["value"] for f in fields if f.get("value") not in (None, "", {}, [])}


def _short(value: Any) -> str | None:
    """Ô một dòng ngắn: bỏ dấu chấm / phẩy thừa cuối câu như tờ khai hay in."""
    text = _text(value)
    return text.rstrip(" .;,") or None if text else None


def _ten(value: Any) -> str | None:
    """Họ tên viết hoa chữ đầu mỗi tiếng ("LÊ VĂN MẪU", "Lê Văn mẫu" → "Lê Văn Mẫu")."""
    text = _short(value)
    if not text:
        return None
    return " ".join(word[:1].upper() + word[1:].lower() for word in text.split())


def _email(value: Any) -> str | None:
    text = _text(value)
    if not text:
        return None
    text = text.replace(" ", "")
    return text if _EMAIL_RE.match(text) else None


def _mobile(value: Any) -> str | None:
    digits = _phone(value)
    return digits if digits and _MOBILE_RE.match(digits) else None


def _account_id(options: dict | None) -> str | None:
    context = (options or {}).get("formContext") or {}
    return _identity(context.get("identityNumber") or context.get("soDinhDanh"))


def _issuer_text(value: Any) -> str | None:
    """Nơi cấp in trên thẻ ("BỘ CÔNG AN", "CỤC TRƯỞNG CỤC CẢNH SÁT…") → tên cơ quan gọn."""
    text = _short(value)
    return normalize_issuer(text) or None if text else None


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
        after = AFTER_BY_UI.get((section, label))
        if after:
            item["after"] = after
        out.append(item)

    # ---- Phân vai thẻ CCCD: của người chịu trách nhiệm hay của người nộp ----
    card_id = _identity(values.get("Cccd_SoDinhDanh"))
    card_name = _ten(values.get("Cccd_HoTen"))
    has_card = bool(card_id or card_name)
    tn_id_tk = _identity(values.get("NguoiTN_SoCccd"))
    tn_name_tk = _ten(values.get("NguoiTN_HoTen"))
    account_id = _account_id(options)
    card_is_tn = has_card and (
        (card_id and tn_id_tk and card_id == tn_id_tk)
        or (not (card_id and tn_id_tk) and card_name and tn_name_tk and _fold(card_name) == _fold(tn_name_tk))
    )
    card_is_nop = has_card and ((account_id and card_id == account_id) or not card_is_tn)

    # ---- Phần II: NGƯỜI NỘP (Tên + CMND + Địa chỉ hành chính bị cổng khoá → không phát) ----
    if card_is_nop:
        nop_area = _area(values.get("Cccd_NoiCuTru"))
        put(S_NOP, "Ngày sinh", _date(values.get("Cccd_NgaySinh")))
        put(S_NOP, "Ngày cấp", _date(values.get("Cccd_NgayCap")))
        put(S_NOP, "Nơi cấp", _issuer_text(values.get("Cccd_NoiCap")))
        put(S_NOP, "Địa chỉ", _text(nop_area.get("diaChi")) if nop_area else None)
        warnings.append(
            "Khối \"Thông tin người nộp hồ sơ\": Số điện thoại (chỉ nhận số DI ĐỘNG) và Email của người nộp không có "
            "trong hồ sơ — cán bộ nhập tay. Không dùng số máy bàn của cơ quan."
        )
    else:
        warnings.append(
            "Hồ sơ không có CCCD của người nộp (chủ tài khoản) — cán bộ tự nhập các ô bắt buộc của khối \"Thông tin người "
            "nộp hồ sơ\": Số điện thoại di động, Email, Ngày cấp, Địa chỉ."
        )

    # ---- Tổ chức đề nghị ----
    to_chuc = _short(values.get("ToChuc_Ten"))
    to_chuc_area = _area(values.get("ToChuc_DiaChi"))
    to_chuc_addr = _full_address(to_chuc_area)
    to_chuc_phone = _phone(values.get("ToChuc_DienThoai"))
    to_chuc_fax = _phone(values.get("ToChuc_Fax"))
    to_chuc_email = _email(values.get("ToChuc_Email"))
    giay_to_tl = _short(values.get("ToChuc_GiayToThanhLap"))
    if not giay_to_tl and _short(values.get("Qd_So")):
        giay_to_tl = f"Quyết định số {_short(values.get('Qd_So'))}"
    ngay_tl = _date(values.get("Qd_Ngay")) or _date(values.get("ToChuc_NgayCapGiayTo"))
    co_quan_cap = _short(values.get("ToChuc_CoQuanCap")) or _short(values.get("Qd_CoQuanBanHanh"))

    # ---- Phần III: NGƯỜI ĐƯỢC GIẢI QUYẾT = tổ chức đề nghị (khối ẩn trên DOM mẫu) ----
    put(S_GQ, "Tên người / Tên đơn vị được giải quyết", to_chuc)
    put(S_GQ, "Số điện thoại", _mobile(values.get("ToChuc_DienThoai")))
    put(S_GQ, "Email", to_chuc_email)
    put(S_GQ, "Địa chỉ", to_chuc_addr)

    # ---- Người chịu trách nhiệm xuất bản (CCCD của chính người đó > tờ khai/đơn > SYLL) ----
    tn_name = tn_name_tk or (card_name if card_is_tn else None)
    tn_id = (card_id if card_is_tn else None) or tn_id_tk
    tn_dob = (_date(values.get("Cccd_NgaySinh")) if card_is_tn else None) or _date(values.get("NguoiTN_NgaySinh"))
    tn_issuer = _short(values.get("NguoiTN_NoiCap")) or (
        _issuer_text(values.get("Cccd_NoiCap")) if card_is_tn else None)
    if card_is_tn:
        tn_home = _full_address(_area(values.get("Cccd_NoiCuTru")))
    else:
        tn_home = _full_address(_area(values.get("NguoiTN_NoiO")))
    tn_contact = _short(values.get("NguoiTN_DiaChiLienLac"))

    # ---- Phần IV: DOANH NGHIỆP = tổ chức đề nghị ----
    put(S_DN, "Cơ quan cấp", co_quan_cap)
    put(S_DN, "Đăng ký lần đầu", ngay_tl)
    put(S_DN, "Tên tiếng việt", to_chuc)
    put(S_DN, "Điện thoại", to_chuc_phone)
    put(S_DN, "Fax", to_chuc_fax)
    put(S_DN, "Email", to_chuc_email)
    if to_chuc_area:
        put(S_DN, "Địa chỉ trụ sở - Tỉnh/TP", _province_label(to_chuc_area.get("tinh")))
        put(S_DN, "Địa chỉ trụ sở - Xã", _commune_label(to_chuc_area.get("xa")))
        put(S_DN, "Địa chỉ chi tiết trụ sở", _text(to_chuc_area.get("diaChi")))
    put(S_DN, "Số CCCD người đại diện pháp luật", tn_id)
    put(S_DN, "Tên người đại diện pháp luật", tn_name)
    put(S_DN, "Địa chỉ người đại diện pháp luật", tn_home or tn_contact)
    if tn_name:
        warnings.append(
            f"Khối \"Thông tin doanh nghiệp\": người đại diện pháp luật điền theo người chịu trách nhiệm xuất bản "
            f"({tn_name}) — kiểm tra lại nếu người đại diện của tổ chức là người khác."
        )

    # ---- Khối đề nghị cấp giấy phép (Tờ khai mục 1–10) ----
    put(S_DE, LABEL_GIAY_TO_TL, giay_to_tl)
    put(S_DE, LABEL_CAP_NGAY, ngay_tl)
    put(S_DE_XB, "Cơ quan cấp", co_quan_cap)
    put(S_DE, "Họ và tên người chịu trách nhiệm xuất bản bản tin", tn_name)
    put(S_DE, "Sinh ngày", tn_dob)
    if tn_name:
        put(S_DE, "Quốc tịch", _short(values.get("NguoiTN_QuocTich")) or "Việt Nam")
    put(S_DE, "Chức danh", _short(values.get("NguoiTN_ChucVu")))
    put(S_DE, LABEL_SO_CCCD_TN, tn_id)
    put(S_DE_XB, "Nơi cấp", tn_issuer)
    put(S_DE, "Địa chỉ liên lạc", tn_contact)
    put(S_DE, "Trình độ chuyên môn, nghiệp vụ", _short(values.get("NguoiTN_TrinhDo")))

    ban_tin = _short(values.get("BanTin_Ten"))
    put(S_DE, "Tên gọi của bản tin", ban_tin)
    put(S_DE, "Mục đích xuất bản", _text(values.get("BanTin_MucDich")))
    put(S_DE, "Nội dung thông tin", _text(values.get("BanTin_NoiDung")))
    put(S_DE, "Đối tượng phục vụ", _text(values.get("BanTin_DoiTuong")))
    put(S_DE, "Phạm vi phát hành", _text(values.get("BanTin_PhamVi")))
    put(S_DE, "Kỳ hạn xuất bản", _short(values.get("BanTin_KyHan")))
    put(S_DE, "Khuôn khổ", _short(values.get("BanTin_KhuonKho")))
    put(S_DE, "Số trang", _short(values.get("BanTin_SoTrang")))

    so_luong_tk = _short(values.get("BanTin_SoLuong"))
    so_luong_cv = _short(values.get("CongVan_SoLuong"))
    so_luong = so_luong_cv or so_luong_tk
    put(S_DE, "Số lượng", so_luong)
    put(S_DE, "Ngôn ngữ thể hiện", _short(values.get("BanTin_NgonNgu")))

    dia_diem = _short(values.get("BanTin_DiaDiem"))
    same_place = bool(dia_diem and to_chuc and _fold(dia_diem) == _fold(to_chuc))
    put(S_DE, LABEL_DIA_DIEM, dia_diem)
    put(S_DE_XB, "Địa chỉ", _short(values.get("BanTin_DiaDiemDiaChi")) or (to_chuc_addr if same_place else None))
    place_phone = _phone(values.get("BanTin_DiaDiemDienThoai")) or (to_chuc_phone if same_place else None)
    put(S_DE_XB, "Điện thoại", place_phone)
    put(S_DE_XB, "Fax", _phone(values.get("BanTin_DiaDiemFax")) or (to_chuc_fax if same_place else None))

    # ---- Cảnh báo đối chiếu ----
    cong_van = _short(values.get("CongVan_SoKyHieu"))
    if cong_van:
        ngay_cv = _date(values.get("CongVan_Ngay"))
        warnings.append(
            f"Hồ sơ kèm Công văn số {cong_van}{f' ngày {ngay_cv}' if ngay_cv else ''} đề nghị ĐIỀU CHỈNH giấy phép đã "
            "cấp — xác nhận đúng thủ tục cấp mới (1.009374) hay sửa đổi, bổ sung giấy phép."
        )
    if so_luong_cv and so_luong_tk and _fold(so_luong_cv) != _fold(so_luong_tk):
        warnings.append(
            f"\"Số lượng\" lấy theo Công văn điều chỉnh ({so_luong_cv}), tờ khai ghi {so_luong_tk} — kiểm tra lại."
        )
    so_luong_ms = _short(values.get("MangSet_SoLuong"))
    if so_luong and so_luong_ms and re.sub(r"\D", "", so_luong_ms) != re.sub(r"\D", "", so_luong):
        warnings.append(
            f"Măng-sét ghi in {so_luong_ms}, khác số lượng đề nghị {so_luong} — măng-sét là bản cũ, cán bộ đối chiếu."
        )
    if card_is_tn and tn_id_tk and card_id != tn_id_tk:
        warnings.append(f"Số CCCD trên thẻ ({card_id}) khác số ghi ở tờ khai ({tn_id_tk}) — đã điền theo thẻ.")
    if not to_chuc:
        warnings.append(
            "Không đọc được tên cơ quan, tổ chức đề nghị (mục 1 Tờ khai) — cán bộ nhập tay khối doanh nghiệp."
        )
    if not ban_tin:
        warnings.append("Không đọc được tên gọi của bản tin (mục 3 Tờ khai) — cán bộ nhập tay.")
    if not place_phone:
        warnings.append(
            "Ô \"Điện thoại\" của địa điểm xuất bản bản tin là ô BẮT BUỘC nhưng hồ sơ không ghi — cán bộ nhập tay."
        )
    warnings.append(
        "Sau khi rà soát phải tự tích ô cam kết \"Tôi cam kết chịu trách nhiệm trước pháp luật…\", chưa tích thì nút "
        "\"Lưu và nộp hồ sơ\" bị khoá."
    )
    return out, warnings
