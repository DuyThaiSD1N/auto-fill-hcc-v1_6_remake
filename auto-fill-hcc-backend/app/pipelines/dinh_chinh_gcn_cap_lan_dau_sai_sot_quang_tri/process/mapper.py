"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đính chính GCN đã cấp lần đầu có sai sót, 1.012796).

Cùng template với giao đất, chuyển mục đích Quảng Trị; khác theo file mapping của thủ tục này:
- Họ tên giữ đúng chữ trên giấy (CCCD in hoa → in hoa); giới tính giấy không ghi thì suy từ số định danh.
- data[isCheckPostOfficerQBH] ("Người nộp không phải là cán bộ được ủy quyền nộp hồ sơ") LUÔN tích: người nộp là công
  dân (tự nộp hoặc bên được ủy quyền), không phải cán bộ bưu điện. data[isOwnerDossier] chỉ tích khi tự nộp.
- Có ủy quyền mà giấy không ghi số điện thoại của bên được ủy quyền → KHÔNG mượn số của chủ hồ sơ (file mapping: số trên
  Đơn là của chủ sử dụng đất), để trống tô đỏ cho người nộp nhập.
- data[noidungyeucaugiaiquyet]: nguyên văn mục "II. Nội dung biến động" của Đơn (bỏ dấu chấm chấm).
- Khối eform: data[test1]/[test2] = CCCD / tên ĐÚNG của vợ/chồng; data[diaChiThuaDat] = địa chỉ thửa đất một dòng;
  data[test4]/[test5] = số tờ / số thửa.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import (
    _area,
    _by_name,
    _identity,
    _parcel_number,
    _province,
    _text,
    _ward,
    account_is_applicant,
    submitter_is_declarant,
)
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.mapper import person_as_written
from app.pipelines.giao_thue_chuyen_muc_dich_dat_giao_rung_gia_han_tuyen_quang.process.mapper import place_text
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.mapper import (
    BLANK_PART_ONE,
    BLANK_PART_TWO,
    REQUIRED_BLANK,
    authorized,
)

from .schema import UI_COMP_BY_NAME


def noi_dung(values: dict) -> str | None:
    text = _text(values.get("Don_NoiDungDeNghi"))
    if not text:
        return None
    return " ".join(re.sub(r"\.{3,}|…+", " ", text).split()).strip(" ,;") or None


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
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

    owner = person_as_written(values, "ChuHoSo")
    is_authorized = authorized(values) and not submitter_is_declarant(options, owner["name"])
    applicant = person_as_written(values, "NguoiNop") if is_authorized else owner
    if not owner["name"]:
        warnings.append("Thiếu tên chủ hồ sơ (người sử dụng đất đứng đầu trên Đơn đăng ký biến động).")
    if is_authorized and not applicant["phone"]:
        warnings.append("Giấy ủy quyền không ghi số điện thoại của người nộp — ô 'Điện thoại liên hệ' (bắt buộc) để trống "
                        "cho người nộp tự nhập; số trên Đơn là của chủ sử dụng đất.")

    # --- Phần I: người nộp; Phần II: chủ hồ sơ ---
    add_person(False, applicant)
    add("data[isOwnerDossier]", not is_authorized)
    add("data[isCheckPostOfficerQBH]", True)
    add_person(True, owner)

    # --- Phần III: nội dung yêu cầu ---
    add("data[noidungyeucaugiaiquyet]", noi_dung(values))

    # --- Phần IV: eform vợ/chồng + thửa đất ---
    add("data[test1]", _identity(values.get("VoChong_SoDinhDanh")))
    add("data[test2]", _text(values.get("VoChong_HoTen")))
    add("data[diaChiThuaDat]", place_text(_area(values.get("ThuaDat_DiaChi"))))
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
