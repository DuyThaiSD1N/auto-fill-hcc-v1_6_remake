"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đăng ký thay đổi biện pháp bảo đảm bằng QSDĐ, 1.011442).

Cùng template và cùng bộ ô với các thủ tục đất đai Quảng Trị. Theo file mapping của thủ tục này (hồ sơ mẫu Đặng Văn Lộc
ủy quyền Đặng Văn Hải):
- Phần I người nộp = bên được ủy quyền (không ủy quyền thì chủ hồ sơ); Phần II chủ hồ sơ = bên bảo đảm. Họ tên giữ đúng chữ
  trên CCCD (in hoa giữ in hoa, viết tay viết thường → hoa chữ đầu); giới tính giấy không ghi thì suy từ số định danh.
- data[isOwnerDossier] chỉ tích khi tự nộp; data[isCheckPostOfficerQBH] chỉ tích khi tự nộp (có ủy quyền giữ mặc định
  không tích như file mapping).
- Số điện thoại / email của NGÂN HÀNG (người yêu cầu đăng ký ở Phiếu mục 1) không bao giờ vào ô của người nộp, chủ hồ sơ:
  thiếu thì ô "Điện thoại liên hệ" (bắt buộc) để trống tô đỏ, cảnh báo hỏi người nộp.
- data[noidungyeucaugiaiquyet]: "Đăng ký thay đổi nội dung biện pháp bảo đảm bằng quyền sử dụng đất (thửa đất số …, tờ bản
  đồ số …, tại …; Hợp đồng số … ngày …): thay đổi <mục> từ <trước> thành <sau> theo <văn bản căn cứ>".
- Eform: data[diaChiThuaDat] = mục "Tại:" Giấy chứng nhận nguyên văn; data[test4] / data[test5] = số tờ / số thửa; khối
  vợ/chồng chỉ khi Giấy chứng nhận có người thứ hai.
- Ô cổng đổ sẵn theo tài khoản mà thiếu nguồn thì trả trống.
"""

from __future__ import annotations

from typing import Any

from app.pipelines._shared import fold as _fold
from app.pipelines.cap_doi_gcn_quyen_su_dung_dat_quang_tri.process.mapper import name_case
from app.pipelines.dang_ky_bien_dong_chuyen_muc_dich_sdd_khong_xin_phep_quang_tri.process.mapper import is_organization
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import (
    _by_name,
    _identity,
    _parcel_number,
    _phone,
    _province,
    _text,
    _ward,
    account_is_applicant,
    submitter_is_declarant,
)
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.mapper import person_as_written
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.mapper import (
    BLANK_PART_ONE,
    BLANK_PART_TWO,
    REQUIRED_BLANK,
    authorized,
)
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri.process.mapper import parcel_address

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = "Đăng ký thay đổi nội dung biện pháp bảo đảm bằng quyền sử dụng đất"
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_PARCEL = ("data[test4]", "data[test5]", "data[diaChiThuaDat]")
# Người yêu cầu đăng ký là chi nhánh / phòng giao dịch của pháp nhân → dòng 8 bảng đính kèm (văn bản giao nhiệm vụ).
_BRANCH = ("chi nhanh", "phong giao dich")


def _clean(value: Any) -> str | None:
    return (_text(value) or "").strip(" .;,:") or None


def _sentence_case(text: str) -> str:
    """"Thay đổi …" → "thay đổi …" khi nối sau dấu hai chấm; chữ viết tắt in hoa ("QĐ …") giữ nguyên."""
    return text[:1].lower() + text[1:] if text[:1].isupper() and not text[:2].isupper() else text


def noi_dung(values: dict) -> str | None:
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    address = parcel_address(values)
    where = ", ".join(part for part in (f"thửa đất số {so_thua}" if so_thua else "",
                                         f"tờ bản đồ số {so_to}" if so_to else "",
                                         f"tại {address}" if address else "") if part)
    bracket = "; ".join(part for part in (where, _clean(values.get("HopDong_BaoDam")) or "") if part)

    before, after = _clean(values.get("ThayDoi_Truoc")), _clean(values.get("ThayDoi_Sau"))
    if before and after:
        change = f"thay đổi {_clean(values.get('ThayDoi_Muc')) or 'thông tin'} từ {before} thành {after}"
    else:
        change = _sentence_case(_clean(values.get("ThayDoi_NoiDung")) or "")
    basis = _clean(values.get("ThayDoi_CanCu"))
    if change and basis and _fold(basis) not in _fold(change):
        change += f" theo {basis}"
    if not change and not bracket:
        return None
    text = NOI_DUNG_THU_TUC + (f" ({bracket})" if bracket else "")
    return text + (f": {change}" if change else "")


def _without_bank_contact(who: dict[str, Any], bank_phone: str | None) -> dict[str, Any]:
    if bank_phone and who.get("phone") == bank_phone:
        return {**who, "phone": None}
    return who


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

    def person(role: str) -> dict[str, Any]:
        who = person_as_written(values, role)
        who["name"] = name_case(who["name"])
        who["email"] = who["email"].strip().lower() if who["email"] else None
        return who

    # Người yêu cầu đăng ký (Phiếu mục 1) là tổ chức khác chủ hồ sơ (ngân hàng) → số liên hệ đó không thuộc người nào ở
    # Phần I / II.
    requester = _clean(values.get("NguoiYeuCau_Ten"))
    owner = person("ChuHoSo")
    requester_is_bank = bool(requester and is_organization(requester, None)
                             and _fold(requester) != _fold(owner["name"] or ""))
    bank_phone = _phone(values.get("NguoiYeuCau_DienThoai")) if requester_is_bank else None
    owner = _without_bank_contact(owner, bank_phone)
    is_authorized = authorized(values) and not submitter_is_declarant(options, owner["name"])
    applicant = _without_bank_contact(person("NguoiNop"), bank_phone) if is_authorized else owner

    # --- Phần I: người nộp; Phần II: chủ hồ sơ ---
    add_person(False, applicant)
    add("data[isOwnerDossier]", not is_authorized)
    if not is_authorized:
        add("data[isCheckPostOfficerQBH]", True)
    add_person(True, owner)

    # --- Phần III: nội dung yêu cầu ---
    add(_NOI_DUNG, noi_dung(values))

    # --- Phần IV: eform vợ/chồng + thửa đất ---
    spouse = _text(values.get("VoChong_HoTen"))
    if spouse:
        add("data[test1]", _identity(values.get("VoChong_SoDinhDanh")))
        add("data[test2]", name_case(spouse))
    add("data[diaChiThuaDat]", parcel_address(values))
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
        warnings.append("Thiếu tên chủ hồ sơ (bên bảo đảm đứng tên Giấy chứng nhận / bên ủy quyền).")
    if not applicant["phone"] and not keep_part_one:
        bank_note = " Số trên Phiếu yêu cầu là của ngân hàng (bên nhận bảo đảm), không dùng." if requester_is_bank else ""
        warnings.append("Không giấy tờ nào ghi số điện thoại của người nộp — ô 'Điện thoại liên hệ' (bắt buộc) để trống, "
                        f"hỏi người nộp trước khi nộp.{bank_note}")
    if not (filled & {_NOI_DUNG}) or not (_clean(values.get("ThayDoi_Truoc")) or _clean(values.get("ThayDoi_NoiDung"))):
        warnings.append("Chưa đọc được nội dung thay đổi ở Phiếu yêu cầu Mẫu 02a mục 3 — kiểm tra ô 'Nội dung giải quyết' "
                        "trước khi nộp.")
    mandate = _clean(values.get("UyQuyen_NoiDung"))
    if mandate and "xoa" in _fold(mandate) and "thay doi" not in _fold(mandate):
        warnings.append(f"Giấy ủy quyền ghi nội dung \"{mandate}\" (XÓA biện pháp bảo đảm) trong khi thủ tục là đăng ký THAY "
                        "ĐỔI — đối chiếu lại với người dân, có thể phải lập lại giấy ủy quyền.")
    if requester_is_bank and any(marker in _fold(requester) for marker in _BRANCH):
        warnings.append(f"Người yêu cầu đăng ký (Phiếu mục 1) là chi nhánh / phòng giao dịch: {requester} — dòng 8 bảng đính "
                        "kèm cần văn bản pháp nhân giao nhiệm vụ nếu cơ quan đăng ký yêu cầu; không thì bỏ tích dòng đó.")
    if is_authorized and not applicant["area"]:
        warnings.append(f"Không có CCCD của người nộp ({applicant['name'] or 'bên được ủy quyền'}) — địa chỉ thường trú ở "
                        "Phần I để trống; nhập theo CCCD / VNeID.")
    if not filled & set(_PARCEL):
        warnings.append("Chưa có số tờ, số thửa, địa chỉ thửa đất (Giấy chứng nhận chưa có trong hồ sơ) — các ô thửa đất để "
                        "trống; bổ sung theo Giấy chứng nhận trước khi nộp.")
    return out, warnings
