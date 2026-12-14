"""Map dữ kiện compact "Đăng ký giám sát việc giám hộ" sang ô x-* của eForm Bộ Tư pháp.

Địa chỉ, nơi cấp, loại giấy tờ tùy thân dùng chung luật với đăng ký giám hộ (cùng eForm, cùng danh mục).
"""

import re

from app.pipelines._shared.formatting import normalize_date
from app.pipelines.dang_ky_giam_ho.process.mapper import (
    _area,
    _commune_label,
    _copy_value,
    _detail,
    _doc_type,
    _fold,
    _issuer,
    _province_label,
    _upper_name,
)
from app.pipelines.dang_ky_giam_sat_viec_giam_ho.process.schema import UI_COMP_BY_NAME

CA_NHAN = "1"  # ô tích LoaiNguoiGiamSat id "...-1"
PHAP_NHAN = "2"  # id "...-2"

# Người yêu cầu thường chính là người giám sát: ô của người giám sát còn trống thì lấy của người yêu cầu.
_SAME_PERSON_SUFFIXES = ("FullName", "BirthDate", "IdNumber", "IdIssueDate", "IdIssuePlace", "ResidenceDomestic")


def _by_name(fields: list[dict]) -> dict:
    return {f["name"]: f["value"] for f in fields if f.get("value") not in (None, "", {}, [])}


def _digits(value) -> str:
    return re.sub(r"\D", "", str(value or ""))


def supervisor_kind(values: dict) -> str:
    """Pháp nhân khi tờ khai khai mục pháp nhân (hoặc chỉ có tên pháp nhân, không có người giám sát cá nhân)."""
    kind = _fold(values.get("Supervisor_Type"))
    if "phap nhan" in kind:
        return PHAP_NHAN
    if "ca nhan" in kind:
        return CA_NHAN
    if values.get("Org_Name") and not values.get("Supervisor_FullName"):
        return PHAP_NHAN
    return CA_NHAN


def fill_supervisor_from_requester(values: dict) -> dict:
    """Người giám sát cá nhân trùng người yêu cầu (cùng họ tên hoặc cùng số định danh) → bù ô trống từ người yêu cầu."""
    if supervisor_kind(values) != CA_NHAN:
        return values
    same_name = _fold(values.get("Supervisor_FullName")) and \
        _fold(values.get("Supervisor_FullName")) == _fold(values.get("Requester_FullName"))
    sup_id, req_id = _digits(values.get("Supervisor_IdNumber")), _digits(values.get("Requester_IdNumber"))
    if not (same_name or (sup_id and sup_id == req_id)):
        return values
    out = dict(values)
    for suffix in _SAME_PERSON_SUFFIXES:
        if out.get(f"Supervisor_{suffix}") in (None, "", {}, []) and out.get(f"Requester_{suffix}"):
            out[f"Supervisor_{suffix}"] = out[f"Requester_{suffix}"]
    return out


def clean_agency(value) -> str:
    """"(9) Ủy ban nhân dân xã X, tỉnh Y (người giám hộ: ...; người được giám hộ: ...)" → "Ủy ban nhân dân xã X, tỉnh Y"."""
    text = _detail(value)
    text = re.sub(r"^\(\s*\d{1,2}\s*\)\s*:?\s*", "", text)
    text = re.sub(r"\s*\([^()]*giám\s+hộ[^()]*\)", "", text, flags=re.IGNORECASE)
    # OCR chỉ lấy một dòng: ngoặc ghi người giám hộ xuống dòng sau nên còn mở mà không đóng.
    text = re.sub(r"\s*\((?:\s*(?:người|ông|bà|cháu))[^)]*$", "", text, flags=re.IGNORECASE)
    return text.strip(" ;,.:")


def copy_quantity(value) -> str:
    digits = _digits(value)
    return str(int(digits)) if digits and int(digits) > 0 else ""


def enrich(fields: list[dict], options: dict | None = None) -> list[dict]:
    """Dữ kiện compact → ô UI theo thứ tự trên eForm (ô tích loại người giám sát trước khối người giám sát)."""
    _ = options or {}
    values = fill_supervisor_from_requester(_by_name(fields))
    out: list[dict] = []
    seen: set[str] = set()

    def add(name: str, value) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        comp = UI_COMP_BY_NAME.get(name)
        if not comp:
            return
        out.append({"name": name, "comp": comp, "value": value})
        seen.add(name)

    def add_area(residence: str | None, detail: str, province: str, commune: str, area_value) -> None:
        area = _area(area_value)
        if not area:
            return
        if residence:
            add(residence, "Thường trú")
        add(detail, _detail(area.get("diaChi")))
        add(province, _province_label(area.get("tinh")))
        add(commune, _commune_label(area.get("xa")))

    # I. Người yêu cầu — cổng điền sẵn theo tài khoản, hay sai ngày cấp (lấy nhầm ngày sinh) và thôn/tổ.
    requester_issue_date = normalize_date(values.get("Requester_IdIssueDate"))
    requester_id = values.get("Requester_IdNumber")
    add("HoVaTenC", _upper_name(values.get("Requester_FullName")))
    add("SoDinhDanhC", requester_id)
    if requester_id:
        add("LoaiGiayToDinhDanhC", _doc_type(values.get("Requester_IdIssuePlace"), requester_issue_date))
    add("NgayCapDDC", requester_issue_date)
    add("NoiCapDDC", _issuer(values.get("Requester_IdIssuePlace"), requester_issue_date))
    add_area(None, "TT_SoNhaToDanPhoC", "TT_TinhThanhC", "TT_PhuongXaC", values.get("Requester_ResidenceDomestic"))

    # II. Người giám sát việc giám hộ.
    kind = supervisor_kind(values)
    if kind == PHAP_NHAN:
        if values.get("Org_Name") or values.get("Org_RepresentativeName"):
            add("LoaiNguoiGiamSat", PHAP_NHAN)
        add("Hoten", _detail(values.get("Org_Name")))
        add("Ngaysinh", normalize_date(values.get("Org_FoundedDate")))
        add("Socc", _detail(values.get("Org_LicenseNumber")))
        add("ngaycapcc", normalize_date(values.get("Org_LicenseIssueDate")))
        add("noicapcc", _detail(values.get("Org_LicenseIssuePlace")))
        add_area(None, "noicutru", "tinhtp", "xaphuong", values.get("Org_HeadOffice"))
        rep_issue_date = normalize_date(values.get("Org_RepresentativeIdIssueDate"))
        rep_id = values.get("Org_RepresentativeIdNumber")
        add("hotendem", _upper_name(values.get("Org_RepresentativeName")))
        add("chucvu", _detail(values.get("Org_RepresentativePosition")))
        if rep_id:
            add("loaigiaytocb", _doc_type(values.get("Org_RepresentativeIdIssuePlace"), rep_issue_date))
        add("socccb", rep_id)
        add("ngaycapcccb", rep_issue_date)
        if rep_id or values.get("Org_RepresentativeIdIssuePlace"):
            add("noicapcccb", _issuer(values.get("Org_RepresentativeIdIssuePlace"), rep_issue_date))
    else:
        supervisor_issue_date = normalize_date(values.get("Supervisor_IdIssueDate"))
        supervisor_id = values.get("Supervisor_IdNumber")
        has_supervisor = bool(values.get("Supervisor_FullName") or supervisor_id)
        if has_supervisor:
            add("LoaiNguoiGiamSat", CA_NHAN)
        add("Hoten", _upper_name(values.get("Supervisor_FullName")))
        add("Ngaysinh", normalize_date(values.get("Supervisor_BirthDate")))
        add("giotinh", values.get("Supervisor_Gender"))
        add("dantoc", values.get("Supervisor_Ethnicity"))
        if has_supervisor:
            add("quoctich", values.get("Supervisor_Nationality") or "Việt Nam")
        add("Socc", supervisor_id)
        if supervisor_id:
            add("loaigiaytocc", _doc_type(values.get("Supervisor_IdIssuePlace"), supervisor_issue_date))
        add("ngaycapcc", supervisor_issue_date)
        if supervisor_id or values.get("Supervisor_IdIssuePlace"):
            add("noicapcc", _issuer(values.get("Supervisor_IdIssuePlace"), supervisor_issue_date))
        add_area("noicutru1", "noicutru", "tinhtp", "xaphuong", values.get("Supervisor_ResidenceDomestic"))

    # III. Việc giám hộ được giám sát.
    add("coquandk", clean_agency(values.get("Guardianship_RegistrationAgency")))
    add("ngaydk", normalize_date(values.get("Guardianship_RegistrationDate")))
    add("so", _detail(values.get("Guardianship_RegistrationNumber")))
    add("quyenso", _detail(values.get("Guardianship_BookNumber")))
    add("noidung", _detail(values.get("Supervision_Content")))
    # Ô số lượng bản sao: tờ khai tích "Có" (hoặc chỉ ghi số lượng) → số bản; tích "Không" → để trống.
    if _copy_value(values.get("CopyRequest_WantsCopy")) != "Không":
        quantity = copy_quantity(values.get("CopyRequest_Quantity"))
        if quantity:
            add("spluong", quantity)
        elif _copy_value(values.get("CopyRequest_WantsCopy")) == "Có":
            add("spluong", "1")

    return out
