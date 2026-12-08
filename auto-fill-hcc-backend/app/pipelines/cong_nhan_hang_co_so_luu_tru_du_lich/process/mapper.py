"""Map facts → UI fields (section, mat-label) cho engine fill-liz.js — công nhận hạng cơ sở lưu trú du lịch (1.004594).

Mỗi field emit {name=<mat-label>, comp, value, section=<cụm group-header>, after?, aliases?} (xem schema).

Phân vai theo file mapping:
  - người nộp (Phần II) = chủ tài khoản: Ngày sinh / Ngày cấp / Nơi cấp / Địa chỉ chỉ điền khi hồ sơ có CCCD CỦA NGƯỜI
    NỘP; không có thẻ mà tài khoản trùng số định danh người đại diện (đọc trên giấy xác nhận thời gian làm việc) thì điền
    ngày sinh của người đó. Email = email cơ sở trên Đơn (mapping); số điện thoại chỉ nhận DI ĐỘNG — số máy bàn của cơ
    sở thì không điền, cảnh báo;
  - Đơn mục I–III → các khối cơ sở lưu trú, cơ sở vật chất, nhân viên; bảng loại buồng và dòng phí → cảnh báo nhập tay;
  - biên lai = doanh nghiệp chủ cơ sở (tên, số GCN ĐKDN, địa chỉ / điện thoại / email cơ sở), chỉ khi đủ 5 ô.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines._shared.compact_agent.issuer import normalize_issuer
from app.pipelines.cap_giay_phep_xuat_ban_tai_lieu_khong_kinh_doanh.process.mapper import (
    _area,
    _date,
    _fold,
    _identity,
    _phone,
    _text,
)
from app.pipelines.cong_nhan_hang_co_so_luu_tru_du_lich.process.schema import (
    AFTER_BY_UI,
    ALIASES_BY_UI,
    CAM_KET,
    COMP_BY_UI,
    LABEL_DT_XAY_DUNG,
    LABEL_FAX,
    LABEL_GCN,
    LABEL_MST_BL,
    LABEL_TEN_CO_SO,
    S_ANY,
    S_BL,
    S_CS,
    S_NOP,
    S_NV,
    S_VC,
)

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
# Ô "Số điện thoại" người nộp của cổng chỉ nhận số DI ĐỘNG — số cố định bị từ chối.
_MOBILE_RE = re.compile(r"^0(3|5|7|8|9)\d{8}$")
_SO_SAO = {"mot": 1, "hai": 2, "ba": 3, "bon": 4, "nam": 5}


def _by_name(fields: list[dict]) -> dict:
    return {f["name"]: f["value"] for f in fields if f.get("value") not in (None, "", {}, [])}


def _short(value: Any) -> str | None:
    text = _text(value)
    return text.rstrip(" .;,") or None if text else None


def _multiline(value: Any) -> str | None:
    """Ô textarea (dịch vụ): giữ xuống dòng giữa các gạch đầu dòng, gọn khoảng trắng từng dòng."""
    if value in (None, "", {}, []) or isinstance(value, dict):
        return None
    lines = [" ".join(line.split()) for line in str(value).splitlines()]
    return "\n".join(line for line in lines if line) or None


def _so(value: Any) -> str | None:
    """Số đếm: "46 người" → "46", "62 buồng (128 giường)" → "62", "1.050" → "1050"."""
    match = re.search(r"\d[\d.]*", str(value or ""))
    return match.group(0).replace(".", "") if match else None


def _phan_tram(value: Any) -> str | None:
    """Tỷ lệ: "93,5% (43/46 người)" → "93,5" (số đứng trước dấu %; không có % thì số đầu tiên)."""
    text = str(value or "")
    match = re.search(r"(\d+(?:[.,]\d+)?)\s*%", text) or re.search(r"\d+(?:[.,]\d+)?", text)
    return (match.group(1) if match.groups() else match.group(0)) if match else None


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
    text = _short(value)
    return normalize_issuer(text) or None if text else None


def so_sao(value: Any) -> int | None:
    """Hạng đề nghị → số sao ("Khách sạn 3 sao (hạng ba sao)" → 3)."""
    text = _fold(value)
    match = re.search(r"(\d)\s*sao", text)
    if match:
        return int(match.group(1))
    match = re.search(r"\b(mot|hai|ba|bon|nam)\s+sao", text)
    return _SO_SAO[match.group(1)] if match else None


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

    co_so_email = _email(values.get("CoSo_Email"))
    co_so_phone = _short(values.get("CoSo_DienThoai"))
    co_so_addr = _short(values.get("CoSo_DiaChi"))

    # ---- Phần II: NGƯỜI NỘP (Tên + CMND + Địa chỉ hành chính bị cổng khoá → không phát) ----
    account_id = _account_id(options)
    card_id = _identity(values.get("Cccd_SoDinhDanh"))
    has_card = bool(card_id or _short(values.get("Cccd_HoTen")))
    card_is_nop = has_card and (not account_id or not card_id or card_id == account_id)
    dai_dien_id = _identity(values.get("DaiDien_SoCccd"))
    if card_is_nop:
        nop_area = _area(values.get("Cccd_NoiCuTru"))
        put(S_NOP, "Ngày sinh", _date(values.get("Cccd_NgaySinh")))
        put(S_NOP, "Ngày cấp", _date(values.get("Cccd_NgayCap")))
        put(S_NOP, "Nơi cấp", _issuer_text(values.get("Cccd_NoiCap")))
        put(S_NOP, "Địa chỉ", _text(nop_area.get("diaChi")) if nop_area else None)
    else:
        if account_id and dai_dien_id and account_id == dai_dien_id:
            put(S_NOP, "Ngày sinh", _date(values.get("DaiDien_NgaySinh")))
        warnings.append(
            "Hồ sơ không có CCCD của người nộp (chủ tài khoản) — cán bộ tự nhập Ngày cấp, Nơi cấp, Địa chỉ của khối "
            "\"Thông tin người nộp hồ sơ\"."
        )
    put(S_NOP, "Email", co_so_email)
    mobile = _mobile(values.get("CoSo_DienThoai"))
    put(S_NOP, "Số điện thoại", mobile)
    if not mobile:
        warnings.append(
            "Ô \"Số điện thoại\" người nộp chỉ nhận số DI ĐỘNG; Đơn chỉ có số máy bàn của cơ sở"
            + (f" ({co_so_phone})" if co_so_phone else "") + " — cán bộ nhập số di động của người nộp."
        )

    # ---- Đơn mục I: thông tin chung về cơ sở lưu trú ----
    put(S_ANY, "Loại cơ sở lưu trú du lịch", _short(values.get("CoSo_Loai")))
    put(S_ANY, LABEL_TEN_CO_SO, _short(values.get("CoSo_Ten")))
    put(S_CS, "Địa chỉ", co_so_addr)
    put(S_ANY, "Điện thoại", co_so_phone)
    put(S_ANY, LABEL_FAX, _short(values.get("CoSo_Fax")))
    put(S_CS, "Email", co_so_email)
    put(S_ANY, "Website", _short(values.get("CoSo_Website")))
    gcn_so = _short(values.get("Gcn_So"))
    put(S_ANY, LABEL_GCN, gcn_so)
    put(S_ANY, "Cơ quan cấp", _short(values.get("Gcn_CoQuanCap")))
    thieu_cam_ket = []
    for fact, label in CAM_KET:
        if _short(values.get(fact)):
            out.append({"name": label, "comp": "liz-checkbox", "value": True, "section": ""})
        else:
            thieu_cam_ket.append(label)
    if len(thieu_cam_ket) < len(CAM_KET):
        warnings.append(
            "Đã tích các ô \"Có cam kết, giấy chứng nhận về\" theo Đơn — kiểm tra lại đủ "
            f"{len(CAM_KET) - len(thieu_cam_ket)} ô đã tích (form chỉ có ô tích, không có ô số giấy chứng nhận)."
        )
    if thieu_cam_ket:
        warnings.append("Đơn không ghi cam kết / giấy chứng nhận về: " + ", ".join(thieu_cam_ket).lower()
                        + " — ô tương ứng chưa tích, cán bộ đối chiếu.")

    # ---- Đơn mục II: cơ sở vật chất kỹ thuật ----
    put(S_ANY, "Tổng vốn đầu tư ban đầu", _short(values.get("VonDauTuBanDau")))
    put(S_ANY, "Tổng vốn đầu tư nâng cấp (nếu có)", _short(values.get("VonDauTuNangCap")))
    put(S_ANY, "Tổng diện tích mặt bằng (m2)", _short(values.get("DienTichMatBang")))
    put(S_ANY, LABEL_DT_XAY_DUNG, _short(values.get("DienTichXayDung")))
    put(S_VC, "Tổng số", _so(values.get("TongSoBuong")))
    put(S_ANY, "Dịch vụ có trong cơ sở lưu trú du lịch", _multiline(values.get("DichVu")))
    bang_buong = _short(values.get("BangBuong"))
    warnings.append(
        "Bảng loại buồng (nút \"+ Thêm dòng\", mỗi dòng bấm \"Lưu\") chưa tự điền được — cán bộ nhập tay"
        + (f": {bang_buong}." if bang_buong else " theo bảng buồng của Đơn mục II.")
    )

    # ---- Đơn mục III: người quản lý và nhân viên phục vụ ----
    put(S_NV, "Tổng số", _so(values.get("NV_TongSo")))
    for fact, label in (
        ("NV_BanGiamDoc", "Ban giám đốc"), ("NV_LeTan", "Lễ tân"), ("NV_Bep", "Bếp"), ("NV_Buong", "Buồng"),
        ("NV_BanBar", "Bàn, bar"), ("NV_BoPhanKhac", "Bộ phận khác"),
        ("TD_TrenDaiHoc", "Trên đại học"), ("TD_DaiHoc", "Đại học"), ("TD_CaoDang", "Cao đẳng"),
        ("TD_TrungCap", "Trung cấp"), ("TD_SoCap", "Sơ cấp"), ("TD_Thpt", "THPT"), ("ChungChiKhac", "Chứng chỉ khác"),
    ):
        put(S_ANY, label, _so(values.get(fact)))
    put(S_ANY, "Được đào tạo nghiệp vụ (%)", _phan_tram(values.get("DaoTaoNghiepVu")))
    put(S_ANY, "Được đào tạo ngoại ngữ (%)", _phan_tram(values.get("DaoTaoNgoaiNgu")))

    # ---- Phí thẩm định theo hạng đề nghị ----
    hang = so_sao(values.get("HangDeNghi"))
    if hang in (1, 2, 3):
        dong = "hạng 1 sao, 2 sao" if hang < 3 else "hạng 3 sao"
        warnings.append(
            f"Hạng đề nghị {hang} sao — phần phí: nhập Số lượng 1 ở dòng \"Phí thẩm định {dong}\"; dòng phí còn lại "
            "không áp dụng (cổng gắn bắt buộc cả 2 dòng, cán bộ xử lý theo hướng dẫn của Sở)."
        )
    elif hang in (4, 5):
        warnings.append(
            f"Đơn đề nghị hạng {hang} sao — thuộc thẩm quyền Cục Du lịch Quốc gia Việt Nam, KHÔNG phải thủ tục hạng 1–3 "
            "sao này. Kiểm tra lại thủ tục."
        )
    else:
        warnings.append("Không đọc được hạng đề nghị (mục IV của Đơn) — cán bộ chọn dòng phí thẩm định theo hạng.")

    # ---- Thông tin biên lai = doanh nghiệp chủ cơ sở; nhập một ô thì cổng bắt nhập đủ 5 ô ----
    bien_lai = {
        "Tên khách hàng/đơn vị": _short(values.get("DoanhNghiep_Ten")),
        LABEL_MST_BL: _identity(gcn_so),
        "Địa chỉ": co_so_addr,
        "Số điện thoại": _phone(values.get("CoSo_DienThoai")),
        "Email": co_so_email,
    }
    if all(bien_lai.values()):
        for label, value in bien_lai.items():
            put(S_BL, label, value)
    else:
        thieu = [label for label, value in bien_lai.items() if not value]
        warnings.append("Không điền \"Thông tin biên lai\" (cổng bắt nhập đủ 5 ô, hồ sơ thiếu: " + ", ".join(thieu) + ").")

    if not _short(values.get("CoSo_Ten")):
        warnings.append("Chưa đọc được tên cơ sở lưu trú du lịch (Đơn mục I) — cán bộ kiểm tra Đơn Mẫu số 07.")
    return out, warnings
