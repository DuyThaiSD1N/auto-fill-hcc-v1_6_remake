"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (giao đất ở không đấu giá, 1.013962).

Cùng template với các thủ tục đất đai Quảng Trị; Phần I/II theo khuôn đính chính GCN Quảng Trị
(dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper: giới tính giấy không ghi thì suy từ số định danh,
data[isCheckPostOfficerQBH] luôn tích, data[isOwnerDossier] chỉ tích khi tự nộp, có ủy quyền thì không mượn số điện thoại
chủ hồ sơ, xoá ô cổng đổ sẵn theo tài khoản). Khác theo file mapping của thủ tục này:
- Họ tên Đơn viết IN HOA -> viết hoa chữ đầu ("NGUYỄN THỊ MINH THU" -> "Nguyễn Thị Minh Thu", dữ liệu mẫu).
- Ngày Đơn viết tắt năm 2 số ("cấp ngày 25/6/21") -> năm đủ 4 số.
- data[noidungyeucaugiaiquyet] (trích yếu): ghép "Đề nghị giao đất ở [tái định cư] có thu tiền sử dụng đất tại thửa đất
  số …, tờ bản đồ số …, <địa điểm> (thuộc <khu>); diện tích … m²; loại đất: …; thời hạn sử dụng: … – theo Quyết định số
  … ngày … của …" (Đơn Mẫu 01 không có câu đề nghị viết thành lời).
- data[diaChiThuaDat]: "Thửa đất số …, tờ bản đồ số …, <địa điểm> (thuộc <khu>)" của thửa ĐƯỢC GIAO; data[test4]/[test5]
  số tờ / số thửa của thửa đó; data[test1]/[test2] CCCD / họ tên vợ/chồng (Đơn mục 1.2).
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import (
    _area,
    _by_name,
    _date,
    _fold,
    _identity,
    _parcel_number,
    _province,
    _text,
    _ward,
    account_is_applicant,
    submitter_is_declarant,
)
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.mapper import _area_m2, person_as_written
from app.pipelines.giao_thue_chuyen_muc_dich_dat_giao_rung_gia_han_tuyen_quang.process.mapper import place_text
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.mapper import (
    BLANK_PART_ONE,
    BLANK_PART_TWO,
    REQUIRED_BLANK,
    authorized,
)

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = "Đề nghị giao đất ở có thu tiền sử dụng đất không thông qua đấu giá quyền sử dụng đất"
_DATE_FACTS = ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "QuyetDinh_Ngay")
_SHORT_YEAR = re.compile(r"^(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{2})$")
# Trích lục / bản vẽ chỉ ghi mã loại đất.
_LOAI_DAT_THEO_MA = {"odt": "Đất ở tại đô thị (ODT)", "ont": "Đất ở tại nông thôn (ONT)"}


def _full_year(value: Any) -> Any:
    """"25/6/21" -> "25/06/2021"; "15/6/96" -> "15/06/1996" (năm 2 số lớn hơn năm nay thì là thế kỷ trước)."""
    match = _SHORT_YEAR.match(_text(value) or "")
    if not match:
        return value
    day, month, year = (int(part) for part in match.groups())
    century = 2000 if year <= date.today().year % 100 else 1900
    return f"{day:02d}/{month:02d}/{century + year}"


def _ten(value: Any) -> str | None:
    """Họ tên viết IN HOA trên Đơn / CCCD -> viết hoa chữ đầu như dữ liệu mẫu."""
    text = _text(value)
    return text.title() if text and text.isupper() else text


def _person(values: dict, role: str) -> dict[str, Any]:
    who = person_as_written(values, role)
    who["name"] = _ten(who["name"])
    return who


def tai_dinh_cu(values: dict) -> bool:
    value = values.get("GiaoDat_TaiDinhCu")
    return value is True or _fold(value).startswith(("co", "true", "yes"))


def khu_dat(values: dict) -> str | None:
    text = _text(values.get("ThuaDat_KhuDat"))
    return (re.sub(r"(?i)^thuộc\s+", "", text).strip(" ,;.") or None) if text else None


def loai_dat(values: dict) -> str | None:
    text = _text(values.get("ThuaDat_LoaiDat"))
    if not text:
        return None
    text = _LOAI_DAT_THEO_MA.get(_fold(text), text)
    return text[:1].upper() + text[1:]


def thoi_han(values: dict) -> str | None:
    text = _text(values.get("ThuaDat_ThoiHan"))
    return "lâu dài" if text and _fold(text) == "lau dai" else text


def can_cu(values: dict) -> str | None:
    """"Quyết định số 1250/QĐ-UBND ngày 10/10/2026 của Chủ tịch UBND phường Đông Hà"."""
    so = _text(values.get("QuyetDinh_So"))
    if so:
        so = re.sub(r"\s*/\s*", "/", re.sub(r"(?i)^(quyết\s*định\s*)?(số\s*:?\s*)?", "", so)).strip() or None
    if not so:
        return None
    ngay, co_quan = _date(values.get("QuyetDinh_Ngay")), _text(values.get("QuyetDinh_CoQuan"))
    return " ".join(part for part in (f"Quyết định số {so}", f"ngày {ngay}" if ngay else "",
                                      f"của {co_quan}" if co_quan else "") if part)


def vi_tri(values: dict) -> list[str]:
    """Thửa ĐƯỢC GIAO: số thửa, số tờ, địa điểm một dòng."""
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    return [part for part in (f"thửa đất số {so_thua}" if so_thua else "", f"tờ bản đồ số {so_to}" if so_to else "",
                              place_text(_area(values.get("ThuaDat_DiaChi")))) if part]


def noi_dung(values: dict) -> str:
    where, khu, dien_tich = vi_tri(values), khu_dat(values), _area_m2(values.get("ThuaDat_DienTich"))
    co_quyet_dinh = can_cu(values)
    if not (where or khu or dien_tich or co_quyet_dinh):
        return NOI_DUNG_THU_TUC
    text = f"Đề nghị giao đất ở{' tái định cư' if tai_dinh_cu(values) else ''} có thu tiền sử dụng đất"
    if where:
        text += " tại " + ", ".join(where)
    if khu:
        text += f" (thuộc {khu})"
    tails = [part for part in (f"diện tích {dien_tich} m²" if dien_tich else "",
                               f"loại đất: {loai_dat(values)}" if loai_dat(values) else "",
                               f"thời hạn sử dụng: {thoi_han(values)}" if thoi_han(values) else "") if part]
    if tails:
        text += "; " + "; ".join(tails)
    if co_quyet_dinh:
        text += f" – theo {co_quyet_dinh}"
    return text


def dia_chi_thua(values: dict) -> str | None:
    where = vi_tri(values)
    if not where:
        return None
    text = ", ".join(where)
    text = text[:1].upper() + text[1:]
    khu = khu_dat(values)
    return f"{text} (thuộc {khu})" if khu else text


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    values.update({name: _full_year(values[name]) for name in _DATE_FACTS if name in values})
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()

    def add(name: str, value: Any) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": value})
        seen.add(name)

    def add_person(owner_block: bool, who: dict[str, Any]) -> None:
        names = {"number": "identityNumber", "issued": "identityDate", "issuer": "identityAgency", "name": "fullname",
                 "birthday": "birthday", "gender": "gender", "email": "email", "phone": "phoneNumber"}
        for key, field in names.items():
            add(f"data[owner{field[:1].upper()}{field[1:]}]" if owner_block else f"data[{field}]", who[key])
        area = who["area"]
        # Chỉ có tỉnh mà thiếu cả phường/xã lẫn chi tiết thì nhiều khả năng là tỉnh đoán -> bỏ cả cụm.
        if area and (_text(area.get("xa")) or _text(area.get("diaChi"))):
            suffix = "1" if owner_block else ""
            add(f"data[province{suffix}]", _province(area))
            add(f"data[district{suffix}]", _ward(area))
            add("data[ownerAddress]" if owner_block else "data[address]", _text(area.get("diaChi")))

    owner = _person(values, "ChuHoSo")
    is_authorized = authorized(values) and not submitter_is_declarant(options, owner["name"])
    applicant = _person(values, "NguoiNop") if is_authorized else owner
    if not owner["name"]:
        warnings.append("Thiếu tên chủ hồ sơ (người đề nghị giao đất ở mục 1.1 của Đơn Mẫu số 01).")
    if is_authorized and not applicant["phone"]:
        warnings.append("Giấy ủy quyền không ghi số điện thoại của người nộp — ô 'Điện thoại liên hệ' (bắt buộc) để trống "
                        "cho người nộp tự nhập; số trên Đơn là của người đề nghị giao đất.")

    # --- Phần I: người nộp; Phần II: chủ hồ sơ ---
    add_person(False, applicant)
    add("data[isOwnerDossier]", not is_authorized)
    add("data[isCheckPostOfficerQBH]", True)
    add_person(True, owner)

    # --- Phần III: trích yếu ---
    add("data[noidungyeucaugiaiquyet]", noi_dung(values))

    # --- Phần IV: eform vợ/chồng + thửa đất được giao ---
    add("data[test1]", _identity(values.get("VoChong_SoDinhDanh")))
    add("data[test2]", _ten(values.get("VoChong_HoTen")))
    add("data[diaChiThuaDat]", dia_chi_thua(values))
    add("data[test4]", _parcel_number(values.get("ThuaDat_SoTo")))
    add("data[test5]", _parcel_number(values.get("ThuaDat_SoThua")))

    # Ô chữ/ngày thiếu nguồn -> TRỐNG (cổng đổ sẵn theo tài khoản); tài khoản chính là người nộp thì giữ Phần I.
    keep_part_one = account_is_applicant(options, applicant["number"])
    for name in BLANK_PART_ONE + BLANK_PART_TWO:
        if name in seen or (keep_part_one and name in BLANK_PART_ONE):
            continue
        item = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": "", "clear": True}
        if name in REQUIRED_BLANK:
            item["markEmpty"] = True
        out.append(item)
        seen.add(name)
    return out, warnings
