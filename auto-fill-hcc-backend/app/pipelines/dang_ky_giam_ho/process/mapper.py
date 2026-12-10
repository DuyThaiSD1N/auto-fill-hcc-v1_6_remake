"""Map compact guardian-registration facts to iframe x-* UI fields."""

import re
import unicodedata
from datetime import date, datetime

from app.pipelines._shared.area_remap import remap_area
from app.pipelines._shared.formatting import normalize_date
from app.pipelines._shared.compact_agent.issuer import default_issuer, id_doc_type, normalize_issuer
from app.pipelines.dang_ky_giam_ho.process.schema import UI_COMP_BY_NAME, UI_COMP_BY_NAME_CHAM_DUT


def _by_name(fields: list[dict]) -> dict:
    return {f["name"]: f["value"] for f in fields if f.get("value") not in (None, "", {}, [])}


# Các khoá có ở cả hai vai Guardian_/Ward_; Ward_BirthCertificate* chỉ người được giám hộ có nên không đổi.
_ROLE_SWAP_SUFFIXES = (
    "FullName",
    "BirthDate",
    "Gender",
    "Ethnicity",
    "Nationality",
    "IdNumber",
    "IdIssueDate",
    "IdIssuePlace",
    "ResidenceDomestic",
)


def _parse_dmy(value) -> date | None:
    try:
        return datetime.strptime(normalize_date(value), "%d/%m/%Y").date()
    except (TypeError, ValueError):
        return None


def _swap_roles_if_guardian_minor(values: dict, today: date | None = None) -> dict:
    """Hồ sơ chỉ có CCCD, không có tờ khai ghi vai trò → AI có thể gán ngược trẻ làm người giám hộ.

    Luật buộc người giám hộ đã thành niên, nên chỉ đổi khi người giám hộ chưa đủ 18 tuổi VÀ người
    được giám hộ sinh trước. Giám hộ người lớn mất năng lực hành vi (hai bên đều thành niên) không bị đụng.
    """
    guardian_birth = _parse_dmy(values.get("Guardian_BirthDate"))
    ward_birth = _parse_dmy(values.get("Ward_BirthDate"))
    if not guardian_birth or not ward_birth or ward_birth >= guardian_birth:
        return values
    today = today or date.today()
    guardian_age = today.year - guardian_birth.year - (
        (today.month, today.day) < (guardian_birth.month, guardian_birth.day)
    )
    if guardian_age >= 18:
        return values
    swapped = dict(values)
    for suffix in _ROLE_SWAP_SUFFIXES:
        guardian_key, ward_key = f"Guardian_{suffix}", f"Ward_{suffix}"
        guardian_value, ward_value = values.get(guardian_key), values.get(ward_key)
        # Bên nào rỗng thì bên nhận cũng rỗng, không để sót giá trị cũ của người kia.
        swapped.pop(guardian_key, None)
        swapped.pop(ward_key, None)
        if ward_value not in (None, "", {}, []):
            swapped[guardian_key] = ward_value
        if guardian_value not in (None, "", {}, []):
            swapped[ward_key] = guardian_value
    return swapped


def _fold(value) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text.replace("Đ", "D").replace("đ", "d")).strip().lower()


def _strip_admin_prefix(value):
    text = " ".join(str(value or "").split()).strip()
    return re.sub(
        r"^(xã|phường|thị trấn|tt\.?|tỉnh|thành phố|tp\.?)\s+",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()


def _parse_area_text(value: str) -> dict | None:
    parts = [p.strip(" .") for p in re.split(r"[,;\n-]+", value or "") if p.strip(" .")]
    if not parts:
        return None
    out = {"quocGia": "Việt Nam", "tinh": "", "xa": "", "diaChi": ""}
    district_prefix = re.compile(r"^(huyện|quận|thành phố|tp\.?|thị xã)\s+", re.IGNORECASE)
    if len(parts) >= 4 and district_prefix.match(parts[-2]):
        out["tinh"] = parts[-1]
        out["xa"] = parts[-3]
        out["diaChi"] = ", ".join(parts[:-3]).strip()
    elif len(parts) >= 3:
        out["tinh"] = parts[-1]
        out["xa"] = parts[-2]
        out["diaChi"] = ", ".join(parts[:-2]).strip()
    elif len(parts) == 2:
        out["tinh"] = parts[-1]
        out["diaChi"] = parts[0]
    else:
        out["diaChi"] = parts[0]
    return out if any(out.values()) else None


def _area(value):
    if isinstance(value, str):
        return remap_area(_parse_area_text(value), allow_diachi_fallback=True)
    if not isinstance(value, dict):
        return None
    out = {
        "quocGia": value.get("quocGia") or value.get("quoc_gia") or "Việt Nam",
        "tinh": value.get("tinh") or value.get("tỉnh") or "",
        "xa": value.get("xa") or value.get("xã") or value.get("phuong") or value.get("phường") or "",
        "diaChi": value.get("diaChi") or value.get("dia_chi") or value.get("diachi") or "",
    }
    if not out["tinh"] and not out["xa"] and not out["diaChi"]:
        return None
    return remap_area(out, allow_diachi_fallback=True)


def _province_label(value) -> str:
    text = " ".join(str(value or "").split()).strip()
    if not text:
        return ""
    folded = _fold(text)
    if folded.startswith("thanh pho "):
        return text
    # Viết tắt "TP X" / "TP. X" / "T.P X" không có trong danh mục cổng (chỉ "Thành phố X") → bỏ để gắn lại.
    text = re.sub(r"^t\.?\s?p\b\.?\s*", "", text, flags=re.IGNORECASE).strip() or text
    folded = _fold(_strip_admin_prefix(text))
    if folded in {
        "ha noi",
        "hai phong",
        "da nang",
        "ho chi minh",
        "tp ho chi minh",
        "can tho",
        "hue",
        "bac ninh",
        "quang ninh",
    }:
        return f"Thành phố {_strip_admin_prefix(text)}"
    return f"Tỉnh {_strip_admin_prefix(text)}"


def _commune_label(value) -> str:
    text = " ".join(str(value or "").split()).strip()
    if not text:
        return ""
    if _fold(text).startswith(("xa ", "phuong ", "thi tran ", "tt ")):
        return text
    return text


def _detail(value) -> str:
    return " ".join(str(value or "").split()).strip()


def _upper_name(value) -> str:
    text = " ".join(str(value or "").split()).strip()
    return text.upper() if text else ""


def _issuer(issue_place, issue_date) -> str:
    place = normalize_issuer(issue_place)
    if place:
        return place
    date = normalize_date(issue_date)
    return default_issuer(date) if date else ""


def _doc_type(issue_place, issue_date) -> str:
    issuer = _issuer(issue_place, issue_date)
    return id_doc_type("", issuer) if issuer else ""


def _copy_value(value) -> str:
    folded = _fold(value)
    if folded in {"yes", "true", "1", "co", "có"}:
        return "Có"
    if folded in {"no", "false", "0", "khong", "không"}:
        return "Không"
    return " ".join(str(value or "").split()).strip()


def _birth_certificate_from_info(value) -> dict:
    text = " ".join(str(value or "").split()).strip()
    if not text:
        return {}
    out: dict[str, str] = {}

    number = re.search(r"(?:giấy\s+khai\s+sinh\s+)?số\s*[:\-]?\s*([A-Z0-9./-]+)", text, re.IGNORECASE)
    if number:
        out["number"] = number.group(1).strip()

    issue_date = re.search(
        r"(?:ngày\s+(?:đăng\s+ký|cấp)|cấp\s+ngày)\s*[:\-]?\s*"
        r"(\d{1,2}[/-]\d{1,2}[/-]\d{4})",
        text,
        re.IGNORECASE,
    )
    if issue_date:
        out["issue_date"] = issue_date.group(1)

    issue_place = re.search(
        r"(?:do|nơi\s+đăng\s+ký\s+khai\s+sinh\s*:?)\s*"
        r"(.+?)(?=(?:\s+cấp\s+ngày|\s*;\s*ngày|\s+ngày\s+đăng\s+ký|$))",
        text,
        re.IGNORECASE,
    )
    if issue_place:
        out["issue_place"] = issue_place.group(1).strip(" ;,.")
    return out


def enrich(fields: list[dict], options: dict | None = None) -> list[dict]:
    """Derive deterministic UI fields from compact source facts."""
    _ = options or {}
    values = _swap_roles_if_guardian_minor(_by_name(fields))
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

    def add_area(prefix: str, area_value) -> None:
        area = _area(area_value)
        if not area:
            return
        if prefix == "Requester":
            add("TT_SoNhaToDanPhoC", _detail(area.get("diaChi")))
            add("TT_TinhThanhC", _province_label(area.get("tinh")))
            add("TT_PhuongXaC", _commune_label(area.get("xa")))
            return
        if prefix == "Guardian":
            add("cutru1", "Thường trú")
            add("noicutruA", _detail(area.get("diaChi")))
            add("tinhA", _province_label(area.get("tinh")))
            add("xaA", _commune_label(area.get("xa")))
            return
        if prefix == "Ward":
            add("cutru2", "Thường trú")
            add("noicutruB", _detail(area.get("diaChi")))
            add("TinhB", _province_label(area.get("tinh")))
            add("XaB", _commune_label(area.get("xa")))

    requester_issue_date = normalize_date(values.get("Requester_IdIssueDate"))
    requester_issuer = _issuer(values.get("Requester_IdIssuePlace"), requester_issue_date)
    requester_id = values.get("Requester_IdNumber")
    add("HoVaTenC", _upper_name(values.get("Requester_FullName")))
    add("SoDinhDanhC", requester_id)
    if requester_id:
        add("LoaiGiayToDinhDanhC", _doc_type(values.get("Requester_IdIssuePlace"), requester_issue_date))
    add("NgayCapDDC", requester_issue_date)
    add("NoiCapDDC", requester_issuer)
    add_area("Requester", values.get("Requester_ResidenceDomestic"))

    guardian_issue_date = normalize_date(values.get("Guardian_IdIssueDate"))
    guardian_issuer = _issuer(values.get("Guardian_IdIssuePlace"), guardian_issue_date)
    has_guardian = bool(values.get("Guardian_FullName") or values.get("Guardian_IdNumber"))
    add("hotenA", _upper_name(values.get("Guardian_FullName")))
    add("ngaysinhA", normalize_date(values.get("Guardian_BirthDate")))
    add("gioitinhA", values.get("Guardian_Gender"))
    add("dantocA", values.get("Guardian_Ethnicity"))
    if has_guardian:
        add("quoctichA", values.get("Guardian_Nationality") or "Việt Nam")
    add("sodinhdanhA", values.get("Guardian_IdNumber"))
    if values.get("Guardian_IdNumber"):
        add("loaigiaytoA", _doc_type(values.get("Guardian_IdIssuePlace"), guardian_issue_date))
        add("sodinhdanhA1", values.get("Guardian_IdNumber"))
    add("ngaycapA", guardian_issue_date)
    add("noicapA", guardian_issuer)
    add_area("Guardian", values.get("Guardian_ResidenceDomestic"))

    ward_issue_date = normalize_date(values.get("Ward_IdIssueDate"))
    ward_issuer = _issuer(values.get("Ward_IdIssuePlace"), ward_issue_date)
    has_ward = bool(values.get("Ward_FullName") or values.get("Ward_IdNumber"))
    add("hotenB", _upper_name(values.get("Ward_FullName")))
    add("ngaysinhB", normalize_date(values.get("Ward_BirthDate")))
    add("gioitinhB", values.get("Ward_Gender"))
    add("dantocB", values.get("Ward_Ethnicity"))
    if has_ward:
        add("quoctichB", values.get("Ward_Nationality") or "Việt Nam")
    add("sodinhdanhB", values.get("Ward_IdNumber"))
    birth_cert = {
        "number": values.get("Ward_BirthCertificateNumber"),
        "issue_date": normalize_date(values.get("Ward_BirthCertificateIssueDate")),
        "issue_place": values.get("Ward_BirthCertificateIssuePlace"),
    }
    info_birth_cert = _birth_certificate_from_info(values.get("Ward_BirthCertificateInfo"))
    birth_cert = {key: value or info_birth_cert.get(key) for key, value in birth_cert.items()}
    if values.get("Ward_IdNumber") and (ward_issue_date or ward_issuer):
        add("loaigiaytoB", _doc_type(values.get("Ward_IdIssuePlace"), ward_issue_date))
        add("sodinhdanhB1", values.get("Ward_IdNumber"))
        add("ngaycapB", ward_issue_date)
        add("noicapB", ward_issuer)
    elif birth_cert.get("number") or birth_cert.get("issue_date") or birth_cert.get("issue_place"):
        add("loaigiaytoB", "Giấy tờ khác bao gồm các giấy tờ có dán")
        add("sodinhdanhB1", birth_cert.get("number") or values.get("Ward_IdNumber"))
        add("ngaycapB", normalize_date(birth_cert.get("issue_date")))
        add("noicapB", birth_cert.get("issue_place"))
    add_area("Ward", values.get("Ward_ResidenceDomestic"))

    add("lydo", values.get("Registration_Reason"))
    copy = _copy_value(values.get("CopyRequest_WantsCopy"))
    if copy:
        add("CapBanSao", copy)
        if copy == "Có":
            add("soluong", values.get("CopyRequest_Quantity") or "1")

    return out


def enrich_cham_dut(fields: list[dict], options: dict | None = None) -> list[dict]:
    """Đăng ký chấm dứt giám hộ: cùng facts compact nhưng tên ô theo eForm 1912.

    eForm 1912 chỉ có MỘT ô số định danh cho mỗi người (dùng chung cho dòng "Giấy tờ tùy thân"),
    nên người được giám hộ chưa có CCCD thì số giấy khai sinh không được ghi đè số định danh.
    """
    _ = options or {}
    # Hai biểu mẫu dùng chung bộ khoá Guardian_/Ward_ nên cùng một luật đổi vai.
    values = _swap_roles_if_guardian_minor(_by_name(fields))
    out: list[dict] = []
    seen: set[str] = set()

    def add(name: str, value) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        comp = UI_COMP_BY_NAME_CHAM_DUT.get(name)
        if not comp:
            return
        out.append({"name": name, "comp": comp, "value": value})
        seen.add(name)

    def add_area(residence: str, detail: str, province: str, commune: str, area_value) -> None:
        area = _area(area_value)
        if not area:
            return
        add(residence, "Thường trú")
        add(detail, _detail(area.get("diaChi")))
        add(province, _province_label(area.get("tinh")))
        add(commune, _commune_label(area.get("xa")))

    requester_issue_date = normalize_date(values.get("Requester_IdIssueDate"))
    requester_id = values.get("Requester_IdNumber")
    add("HoVaTenC", _upper_name(values.get("Requester_FullName")))
    add("SoDinhDanhC", requester_id)
    if requester_id:
        add("LoaiGiayToDinhDanhC", _doc_type(values.get("Requester_IdIssuePlace"), requester_issue_date))
    add("NgayCapDDC", requester_issue_date)
    add("NoiCapDDC", _issuer(values.get("Requester_IdIssuePlace"), requester_issue_date))
    add_area("cutru3", "TT_SoNhaToDanPhoC", "TT_TinhThanhC", "TT_PhuongXaC",
             values.get("Requester_ResidenceDomestic"))

    guardian_issue_date = normalize_date(values.get("Guardian_IdIssueDate"))
    guardian_id = values.get("Guardian_IdNumber")
    add("HoVaTenM", _upper_name(values.get("Guardian_FullName")))
    add("NgaySinhM", normalize_date(values.get("Guardian_BirthDate")))
    add("GioiTinhM", values.get("Guardian_Gender"))
    add("DanTocM", values.get("Guardian_Ethnicity"))
    if values.get("Guardian_FullName") or guardian_id:
        add("QuocTichM", values.get("Guardian_Nationality") or "Việt Nam")
    add("SoDinhDanhM", guardian_id)
    if guardian_id:
        add("LoaiGiayToDinhDanhM", _doc_type(values.get("Guardian_IdIssuePlace"), guardian_issue_date))
    add("NgayCapDDM", guardian_issue_date)
    add("NoiCapDDM", _issuer(values.get("Guardian_IdIssuePlace"), guardian_issue_date))
    add_area("cutru1", "DiaChiM", "TT_TinhThanhM", "TT_PhuongXaM", values.get("Guardian_ResidenceDomestic"))

    ward_issue_date = normalize_date(values.get("Ward_IdIssueDate"))
    ward_issuer = _issuer(values.get("Ward_IdIssuePlace"), ward_issue_date)
    ward_id = values.get("Ward_IdNumber")
    add("HoVaTenCha", _upper_name(values.get("Ward_FullName")))
    add("NgaySinhCha", normalize_date(values.get("Ward_BirthDate")))
    add("GioiTinhCha", values.get("Ward_Gender"))
    add("DanTocCha", values.get("Ward_Ethnicity"))
    if values.get("Ward_FullName") or ward_id:
        add("QuocTichCha", values.get("Ward_Nationality") or "Việt Nam")
    birth_cert = {
        "number": values.get("Ward_BirthCertificateNumber"),
        "issue_date": normalize_date(values.get("Ward_BirthCertificateIssueDate")),
        "issue_place": values.get("Ward_BirthCertificateIssuePlace"),
    }
    info_birth_cert = _birth_certificate_from_info(values.get("Ward_BirthCertificateInfo"))
    birth_cert = {key: value or info_birth_cert.get(key) for key, value in birth_cert.items()}
    add("SoDinhDanhCha", ward_id)
    if ward_id and (ward_issue_date or ward_issuer):
        add("LoaiGiayToDinhDanhCha", _doc_type(values.get("Ward_IdIssuePlace"), ward_issue_date))
        add("NgayCapDDCha", ward_issue_date)
        add("NoiCapDDCha", ward_issuer)
    elif birth_cert.get("number") or birth_cert.get("issue_date") or birth_cert.get("issue_place"):
        add("LoaiGiayToDinhDanhCha", "Giấy khai sinh")
        add("SoDinhDanhCha", birth_cert.get("number"))
        add("NgayCapDDCha", normalize_date(birth_cert.get("issue_date")))
        add("NoiCapDDCha", birth_cert.get("issue_place"))
    add_area("cutru2", "DiaChiCha", "TT_TinhThanhCha", "TT_PhuongXaCha", values.get("Ward_ResidenceDomestic"))

    add("SoDKTai", _detail(values.get("PriorRegistration_Number")))
    add("NgayDKTai", normalize_date(values.get("PriorRegistration_Date")))
    add("CoQuanDk", _detail(values.get("PriorRegistration_Agency")))
    add("LyDoChamDuQH", _detail(values.get("Termination_Reason")))
    copy = _copy_value(values.get("CopyRequest_WantsCopy"))
    if copy:
        add("CapBanSao", copy)
        if copy == "Có":
            add("SoLuong", values.get("CopyRequest_Quantity") or "1")

    return out
