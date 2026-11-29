"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (tính / tính lại tiền sử dụng đất, 1.115148).

Cùng template và cách chia vai với đăng ký đất đai lần đầu Quảng Trị (họ tên giữ đúng chữ trên giấy, giới tính suy từ
số định danh khi giấy không ghi, ô chữ/ngày cổng đổ sẵn theo tài khoản mà thiếu nguồn thì xoá trắng), chỉ khác:
- không có khối "Số CMND / Họ tên / thửa đất";
- data[noidungyeucaugiaiquyet] mapper tự ghép theo file mapping: "Đề nghị tính lại tiền sử dụng đất theo khoản 2 Điều 12
  Nghị định số 50/2026/NĐ-CP ngày 31/01/2026 và Nghị quyết số 254/2025/QH15 ngày 11/12/2025 đối với hồ sơ <loại hồ sơ>
  của <ông/bà> <tên> – thửa đất số …, tờ bản đồ số …, diện tích đất ở … m², <địa chỉ> (Giấy chứng nhận số phát hành …,
  số vào sổ cấp GCN …, cấp ngày …)".
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import (
    _area,
    _by_name,
    _date,
    _fold,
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

CAN_CU = ("theo khoản 2 Điều 12 Nghị định số 50/2026/NĐ-CP ngày 31/01/2026 và Nghị quyết số 254/2025/QH15 ngày "
          "11/12/2025")
# "CN 2475", "CS01234": số vào sổ cấp Giấy chứng nhận, không phải số phát hành (2 chữ cái + 8 chữ số).
_SO_VAO_SO = re.compile(r"^(?:CN|CH|CS|VP|CT)\s*-?\s*\d{1,6}$", re.IGNORECASE)


def gcn_numbers(values: dict) -> tuple[str | None, str | None]:
    """(số phát hành, số vào sổ); Đơn ghi số vào sổ vào ô số phát hành thì chuyển sang đúng chỗ."""
    issue, book = _text(values.get("GCN_SoPhatHanh")), _text(values.get("GCN_SoVaoSo"))
    if issue and _SO_VAO_SO.match(issue):
        book = book or issue
        issue = None
    return issue, book


def noi_dung(values: dict, owner: dict[str, Any]) -> str:
    title = _fold(values.get("Don_TieuDe"))
    lead = "Đề nghị tính tiền sử dụng đất" if title and "tinh lai" not in title else "Đề nghị tính lại tiền sử dụng đất"
    kind = _text(values.get("Don_HoSoGoc"))
    text = f"{lead} {CAN_CU} đối với " + (f"hồ sơ {kind.rstrip('. ')}" if kind else "thửa đất")
    if owner["name"]:
        honorific = {"Nam": "ông", "Nữ": "bà"}.get(owner["gender"] or "", "")
        text += " của " + " ".join(part for part in (honorific, owner["name"].title()) if part)
    parts = []
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    if so_thua:
        parts.append(f"thửa đất số {so_thua}")
    if so_to:
        parts.append(f"tờ bản đồ số {so_to}")
    area = _area_m2(values.get("ThuaDat_DienTichDatO"))
    if area:
        parts.append(f"diện tích đất ở {area} m²")
    address = place_text(_area(values.get("ThuaDat_DiaChi")))
    if address:
        parts.append(address)
    if parts:
        text += " – " + ", ".join(parts)
    issue, book = gcn_numbers(values)
    issued = _date(values.get("GCN_NgayCap"))
    gcn = [part for part in (f"số phát hành {issue}" if issue else "", f"số vào sổ cấp GCN {book}" if book else "",
                             f"cấp ngày {issued}" if issued else "") if part]
    if gcn:
        text += f" (Giấy chứng nhận {', '.join(gcn)})"
    return text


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
        warnings.append("Thiếu tên chủ hồ sơ (người sử dụng đất đứng tên Đơn đề nghị).")
    if is_authorized and not applicant["phone"] and owner["phone"]:
        applicant = {**applicant, "phone": owner["phone"]}
        warnings.append("Giấy ủy quyền không ghi số điện thoại người nộp — đã điền số liên hệ trên Đơn, cán bộ sửa nếu "
                        "người nộp có số khác.")

    add_person(False, applicant)
    add("data[isOwnerDossier]", not is_authorized)
    if not is_authorized:
        add("data[isCheckPostOfficerQBH]", True)
    add_person(True, owner)
    add("data[noidungyeucaugiaiquyet]", noi_dung(values, owner))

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
