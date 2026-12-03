"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đăng ký biến động chuyển mục đích sử dụng đất không phải xin
phép, 1.013992).

Cùng template và cùng bộ ô với các thủ tục đất đai Quảng Trị (giao_thue_chuyen_muc_dich_dat_quang_tri: chia vai, xoá ô cổng
đổ sẵn theo tài khoản; dang_ky_dat_dai_lan_dau_quang_tri.person_as_written: họ tên đúng chữ trên giấy, giới tính suy từ số
định danh 12 số). Khác theo file mapping của thủ tục này (hồ sơ mẫu Agribank – ông HÀ VĂN PHÚC):
- Chủ hồ sơ có thể là TỔ CHỨC (tên pháp nhân / mã số doanh nghiệp 10 hoặc 13 số): giữ nguyên tên như Đơn (không hoa chữ
  đầu mỗi tiếng), bỏ ngày sinh / giới tính, không điền khối "Thông tin vợ(chồng)"; cảnh báo cán bộ bỏ chọn Giới tính /
  Dân tộc cổng đổ theo tài khoản và nhập ngày cấp, nơi cấp mã số doanh nghiệp khi hồ sơ không có.
- Người nộp = người được giới thiệu / bên được ủy quyền (Phần I), bỏ tích data[isOwnerDossier]; data[isCheckPostOfficerQBH]
  ("Người nộp không phải là cán bộ được ủy quyền nộp hồ sơ") LUÔN tích. Giấy giới thiệu không ghi số điện thoại → Phần I
  dùng số liên hệ ở Đơn mục 1.d (file mapping: data[phoneNumber] = 0912000444 theo Đơn 18).
- data[noidungyeucaugiaiquyet]: nguyên văn mục "2. Nội dung biến động" của Đơn; một ý thì bỏ gạch đầu dòng và dấu chấm
  cuối ("Chuyển mục đích sử dụng đất từ Đất ở tại đô thị thành Đất thương mại, dịch vụ").
- Eform: data[diaChiThuaDat] = địa chỉ thửa một dòng theo địa danh mới; data[test4] / data[test5] = số tờ / số thửa MỚI.
- Họ tên cá nhân viết tay viết thường → hoa chữ đầu mỗi tiếng; tên IN HOA như giấy giữ nguyên. Số nhà / thôn viết hoa chữ
  đầu; email viết thường.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.cap_doi_gcn_quyen_su_dung_dat_quang_tri.process.mapper import name_case
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import (
    _area,
    _by_name,
    _identity,
    _is_to_chuc,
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

_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_PARCEL = ("data[test4]", "data[test5]", "data[diaChiThuaDat]")
# Gạch đầu dòng của một ý trong mục "2. Nội dung biến động" ("- Chuyển mục đích …").
_BULLET = re.compile(r"(?:^|\s)[-–•+]\s")
_LEADING_BULLET = re.compile(r"^[-–•+]\s*")


def is_organization(name: Any, number: Any) -> bool:
    """Tổ chức: mã số doanh nghiệp 10 / 13 số (CCCD 12, CMND 9) hoặc tên mang dấu hiệu pháp nhân (ngân hàng, công ty…)."""
    digits = _identity(number) or ""
    return len(digits) in (10, 13) or _is_to_chuc(None, name)


def _styled(who: dict[str, Any], organization: bool) -> dict[str, Any]:
    out = dict(who)
    if organization:
        # Tổ chức không có ngày sinh, giới tính; tên pháp nhân giữ đúng chữ trên Đơn.
        out["birthday"] = out["gender"] = None
    else:
        out["name"] = name_case(out["name"])
    out["email"] = out["email"].strip().lower() if out["email"] else None
    return out


def noi_dung(values: dict) -> str | None:
    """Nguyên văn mục 2 của Đơn (bỏ dấu chấm chấm); một ý duy nhất thì bỏ gạch đầu dòng và dấu chấm cuối."""
    text = _text(values.get("Don_NoiDungDeNghi"))
    if not text:
        return None
    text = " ".join(re.sub(r"\.{3,}|…+", " ", text).split())
    if len(_BULLET.findall(text)) <= 1:
        text = _LEADING_BULLET.sub("", text)
    return text.strip(" ,;.") or None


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
            detail = _text(area.get("diaChi"))
            add("data[ownerAddress]" if owner_block else "data[address]", detail and detail[:1].upper() + detail[1:])

    raw_owner = person_as_written(values, "ChuHoSo")
    owner_is_org = is_organization(raw_owner["name"], raw_owner["number"])
    owner = _styled(raw_owner, owner_is_org)
    is_authorized = authorized(values) and not submitter_is_declarant(options, owner["name"])
    if is_authorized:
        raw_applicant = person_as_written(values, "NguoiNop")
        applicant = _styled(raw_applicant, is_organization(raw_applicant["name"], raw_applicant["number"]))
    else:
        applicant = owner
    if is_authorized and not applicant["phone"] and owner["phone"]:
        # Ô bắt buộc; số trên Đơn mục 1.d là số liên hệ của người sử dụng đất — file mapping dùng cho Phần I.
        applicant = {**applicant, "phone": owner["phone"]}
        warnings.append("Giấy giới thiệu / ủy quyền không ghi số điện thoại người nộp — ô 'Điện thoại liên hệ' đã điền số "
                        "liên hệ ở Đơn mục 1.d; cán bộ sửa nếu người nộp có số riêng.")

    # --- Phần I: người nộp; Phần II: chủ hồ sơ ---
    add_person(False, applicant)
    add("data[isOwnerDossier]", not is_authorized)
    add("data[isCheckPostOfficerQBH]", True)
    add_person(True, owner)

    # --- Phần III: nội dung yêu cầu ---
    add(_NOI_DUNG, noi_dung(values))

    # --- Phần IV: eform vợ/chồng (chỉ chủ hồ sơ cá nhân) + thửa đất ---
    spouse = _text(values.get("VoChong_HoTen"))
    if spouse and not owner_is_org:
        add("data[test1]", _identity(values.get("VoChong_SoDinhDanh")))
        add("data[test2]", name_case(spouse))
    add("data[diaChiThuaDat]", place_text(_area(values.get("ThuaDat_DiaChi"))))
    add("data[test4]", _parcel_number(values.get("ThuaDat_SoTo")))
    add("data[test5]", _parcel_number(values.get("ThuaDat_SoThua")))
    filled = set(seen)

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

    if not owner["name"]:
        warnings.append("Thiếu tên chủ hồ sơ (người sử dụng đất ở mục 1 Đơn đăng ký biến động Mẫu số 18).")
    if _NOI_DUNG not in filled:
        warnings.append("Đơn không ghi mục '2. Nội dung biến động' — ô 'Nội dung giải quyết' để trống, nhập nội dung chuyển "
                        "mục đích (vd 'Chuyển mục đích sử dụng đất từ … thành …').")
    if not applicant["phone"] and not keep_part_one:
        warnings.append("Không có số điện thoại (Đơn mục 1.d, giấy giới thiệu) — ô 'Điện thoại liên hệ' (bắt buộc) để "
                        "trống, hỏi người nộp trước khi nộp.")
    if owner_is_org:
        note = (f"Chủ hồ sơ là tổ chức ({owner['name'] or 'tên ở Đơn mục 1'}) — khối chủ hồ sơ bỏ Ngày sinh; ô Giới tính, "
                "Dân tộc cổng đổ theo tài khoản thì cán bộ bỏ chọn.")
        if owner["number"] and not owner["issued"]:
            note += (f" Hồ sơ không có giấy chứng nhận đăng ký doanh nghiệp mang mã số {owner['number']} — ô Ngày cấp, Nơi "
                     "cấp để trống (ngày cấp / nơi cấp của số đăng ký cũ không dùng); nhập theo giấy đăng ký doanh nghiệp.")
        warnings.append(note)
    if is_authorized and not applicant["area"]:
        warnings.append(f"Hồ sơ không có CCCD của người nộp ({applicant['name'] or 'người được giới thiệu'}) — địa chỉ "
                        "thường trú ở Phần I để trống; nhập theo CCCD / VNeID của người nộp.")
    if not filled & set(_PARCEL):
        warnings.append("Chưa có số tờ, số thửa, địa chỉ thửa đất (Giấy chứng nhận chưa có trong hồ sơ) — các ô thửa đất để "
                        "trống; bổ sung theo Giấy chứng nhận trước khi nộp.")
    return out, warnings
