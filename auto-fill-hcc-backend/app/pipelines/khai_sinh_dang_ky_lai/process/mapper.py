"""Map role-based compact facts to the legacy đăng ký lại khai sinh UI fields."""

import re
import unicodedata
from datetime import date, datetime, timedelta, timezone

from app.pipelines._shared.area_remap import city_province_area, is_current_area, near_match_ward, remap_area
from app.pipelines._shared.formatting import upper_person_name as _upper_person_name
from app.pipelines._shared.ethnic_normalize import normalize_ethnic
from app.pipelines._shared.hospital_lookup import hospital_area
from app.pipelines._shared.compact_agent.issuer import default_issuer, id_doc_type, normalize_issuer
from app.pipelines._shared.legacy_fields.dang_ky_lai import ALLOWED as UI_COMP_BY_NAME
from app.pipelines._shared.tai_khoan import account_context, matches_account
from app.pipelines.cai_chinh_dvc_moi.process.mapper import is_lam_dong_xuan_huong
from app.monitor import recorder as mon
from app.pipelines.khai_sinh_dang_ky_lai.process import reason as _reason_mod

_COMP_BY_NAME = {
    **UI_COMP_BY_NAME,
    "QuanHe": "x-radio",
    "LoaiDangKy": "x-radio",
    "nksLoaiKhaiSinh": "x-select-default",
    "DanTocC": "x-select",
    "CapBanSao": "x-radio",
    "SoLuong": "raw",
    # Nhánh "Khác" của mục Nơi cư trú — ô nhập tự do, dùng cho cha/mẹ đã chết.
    # x-select-area nhận value là CHUỖI thì extension điền thẳng vào ô text.
    "ChaNoiCuTru_NuocNgoai": "x-select-area",
    "MeNoiCuTru_NuocNgoai": "x-select-area",
}


def upper_person_name(value) -> str:
    """Như helper dùng chung, nhưng bỏ chú thích trạng thái tờ khai hay viết kèm họ tên.

    Ô "Họ, chữ đệm, tên" trên eForm chỉ nhận họ tên; "HỒ BÁ THÍCH (MẤT)" là chữ người dân
    ghi thêm trên tờ khai, không phải tên. Trạng thái đã mất đã có chỗ riêng — mục Nơi cư trú.
    """
    return _upper_person_name(_reason_mod.split_name_note(value)[0])


_STRUCTURAL_DEFAULTS = [
    {"name": "LoaiDangKy", "comp": "x-radio", "value": "2"},
    {"name": "nksLoaiKhaiSinh", "comp": "x-select-default", "value": "Đã xác định được cả cha lẫn mẹ"},
]
# Hai lựa chọn còn lại của nksLoaiKhaiSinh; giá trị vẫn nằm ở vị trí mặc định trong `out` vì ô
# này phải chọn trước để cổng hiện/ẩn đúng mục cha, mẹ.
_BIRTH_TYPE_NO_FATHER = "Chưa xác định được cha"
_BIRTH_TYPE_NO_MOTHER = "Chưa xác định được mẹ"

# Ô mục IV (cha) mà extension xoá được: ô chữ, ô ngày, dropdown.
_FATHER_CLEARABLE_FIELDS = (
    "HoTenChaKS",
    "SoDinhDanhCha",
    "SoGiayToDinhDanhCha",
    "LoaiGiayToDinhDanhCha",
    "NgayCapDDCha",
    "NoiCapDDCha",
    "NamSinhChaKS",
    "DanTocChaKS",
    "QuocTichChaKS",
    "ChaLoaiCuTru",
)


def _fold(value: str) -> str:
    text = unicodedata.normalize("NFD", value or "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("Đ", "D").replace("đ", "d")
    return re.sub(r"\s+", " ", text).strip().lower()


# Cấu hình theo tài khoản: phường Hiệp Hòa (Bắc Ninh) hồ sơ có giấy ủy quyền thì người yêu cầu (mục I)
# là BÊN ỦY QUYỀN; nơi khác vẫn là bên được ủy quyền đi nộp. Mapper không biết tài khoản nên router
# (Auto Fill) và pipeline_runner (Handfree) gọi with_account_process_options để server tự đặt cờ; cờ
# luôn bị ghi đè theo tài khoản, client không tự bật được cho xã khác.
PROCEDURE_KEY = "khai-sinh-dang-ky-lai"
# Phường Xuân Hương (Lâm Đồng): cha/mẹ đã chết thì chọn sẵn Loại cư trú "Không có thông tin" và
# Quốc gia nơi cư trú "Việt Nam" (nhánh "Khác"), ô Địa chỉ vẫn ghi "Đã chết", và bỏ trống cụm giấy tờ
# tùy thân của người đã chết (12/11/2026). Nơi khác giữ như cũ.
DECEASED_PARENT_NO_INFO_OPTION = "deceasedParentNoInfo"
# OCR mọi giấy của hồ sơ (runner đặt vào options của enrich) — chỉ để đọc câu "sinh ra ... (nay là ...)".
OCR_TEXT_OPTION = "_ocr_text"
_WARD_PREFIXES = ("xa ", "phuong ", "thi tran ")


def is_bac_ninh_hiep_hoa(user: dict | None) -> bool:
    """True khi tài khoản thuộc phường Hiệp Hòa, Bắc Ninh ("Tỉnh"/"Thành phố Bắc Ninh" đều khớp).

    Xã khớp ĐÚNG tên sau khi bỏ tiền tố (catalog cũ còn ghi "Xã Hiệp Hòa") để không dính nơi khác
    có tên chứa "Hiệp Hòa".
    """
    if not user:
        return False
    xa = _fold(user.get("xa") or "")
    for prefix in _WARD_PREFIXES:
        if xa.startswith(prefix):
            xa = xa[len(prefix):].strip()
            break
    return "bac ninh" in _fold(user.get("tinh") or "") and xa == "hiep hoa"


def with_account_process_options(options: dict | None, user: dict | None, procedure: str) -> dict:
    """Trả bản sao options với cờ người ủy quyền = người yêu cầu do server quyết theo tài khoản."""
    result = dict(options or {})
    result.pop(_reason_mod.GRANTOR_AS_REQUESTER_OPTION, None)
    result.pop(DECEASED_PARENT_NO_INFO_OPTION, None)
    if procedure == PROCEDURE_KEY and is_bac_ninh_hiep_hoa(user):
        result[_reason_mod.GRANTOR_AS_REQUESTER_OPTION] = True
    if procedure == PROCEDURE_KEY and is_lam_dong_xuan_huong(user):
        result[DECEASED_PARENT_NO_INFO_OPTION] = True
    return result


def _digits(value) -> str:
    return re.sub(r"\D+", "", str(value or ""))


# Cách viết quốc tịch Việt Nam hay gặp trên tờ khai/trích lục: "VN", "VNM" (mã ISO), "V.N", "Việt",
# "Vietnamese", "Người Việt Nam", "CHXHCN Việt Nam", "Việt Nam (VN)"... So sau khi bỏ dấu, dấu câu,
# khoảng trắng và số chú thích "(2)" của mẫu in.
_VN_NATIONALITY_RE = re.compile(
    r"(?:quoctich)?(?:nguoi|nuoc|chxhcn|conghoaxahoichunghia|cnxhcn)?"
    r"(?:vietnamese|vietnamien|vietnam|vietnan|viet|vnm|vn)+"
)


def _nationality(value) -> str:
    """Chuẩn hoá quốc tịch: mọi cách viết tắt của Việt Nam → "Việt Nam" (khớp option dropdown).

    Rỗng → "Việt Nam" như trước; quốc tịch khác giữ nguyên chữ trên giấy.
    """
    raw = str(value or "").strip()
    compact = re.sub(r"[^a-z]+", "", _fold(raw))
    if not compact or _VN_NATIONALITY_RE.fullmatch(compact):
        return "Việt Nam"
    return raw


def _is_deceased_marker(area) -> bool:
    """Kiem tra neu LLM danh dau cha/me da mat bang {"diaChi": "Da chet"} hoac tuong tu."""
    if not isinstance(area, dict):
        return False
    tinh = str(area.get("tinh") or "").strip()
    xa = str(area.get("xa") or "").strip()
    dia = str(area.get("diaChi") or "").strip()
    # Chi co diaChi = "Da chet" / bien the, khong co tinh/xa that su
    if tinh or xa:
        return False
    folded = _fold(dia)
    return bool(folded) and any(
        kw in folded for kw in ("da chet", "dachet", "d.d. chat", "l.d.d. chat", "chet", "da mat")
    )


def _is_deceased_in_context(tag: str, context: str) -> bool:
    """Kiem tra reason context co chot cha (tag='cha') hoac me (tag='me') la da chet khong.

    Dung khi LLM khong tra *_ResidenceDomestic nhung reason da xac dinh Trang thai: da chet
    tu tai lieu khai tu / giay chung tu trong ho so.
    """
    if not context:
        return False
    section = _reason_mod._section(context, tag)
    if not section:
        return False
    status = _fold(_reason_mod._labeled_value(section, "Trạng thái"))
    return "da chet" in status or "chet" in status


def _normalize_domestic_area(value):
    """Chuan hoa viet tat don vi hanh chinh, sau do remap xa/phuong theo sap nhap."""
    if not isinstance(value, dict):
        return value

    normalized = dict(value)

    province = re.sub(r"\s+", " ", str(normalized.get("tinh") or "")).strip()
    province_key = re.sub(r"[^a-z0-9]+", "", _fold(province))
    if province_key in {"hochiminh", "tphochiminh", "thanhphohochiminh", "tphcm", "hcm"}:
        normalized["tinh"] = "Thành phố Hồ Chí Minh"
    elif re.match(r"^TP\.?\s*", province, flags=re.IGNORECASE):
        normalized["tinh"] = re.sub(
            r"^TP\.?\s*", "Thành phố ", province, count=1, flags=re.IGNORECASE
        ).strip()

    commune = re.sub(r"\s+", " ", str(normalized.get("xa") or "")).strip()
    commune_prefixes = (
        (r"^P(?:\.\s*|\s+)", "Phường "),
        (r"^X(?:\.\s*|\s+)", "Xã "),
        (r"^TT(?:\.\s*|\s+)", "Thị trấn "),
    )
    for pattern, replacement in commune_prefixes:
        if re.match(pattern, commune, flags=re.IGNORECASE):
            normalized["xa"] = re.sub(
                pattern, replacement, commune, count=1, flags=re.IGNORECASE
            ).strip()
            break
    else:
        for prefix, replacement in (
            ("phường", "Phường "),
            ("xã", "Xã "),
            ("thị trấn", "Thị trấn "),
        ):
            if re.match(rf"^{prefix}\s+", commune, flags=re.IGNORECASE):
                normalized["xa"] = re.sub(
                    rf"^{prefix}\s+", replacement, commune, count=1, flags=re.IGNORECASE
                ).strip()
                break

    tail = _ward_from_detail_tail(normalized.get("tinh"), normalized.get("xa"), normalized.get("diaChi"))
    if tail:
        normalized["xa"], normalized["diaChi"], district = tail
        return city_province_area(remap_area(normalized, huyen_hint=district) or normalized)

    # remap_area mặc định TẮT fallback (chỉ đổi xã khi khớp trực tiếp; xã sai → giữ nguyên, không bịa).
    return city_province_area(remap_area(normalized) or normalized)


# Ô xã đang là tên CẤP HUYỆN cũ ("Thành phố X", "Huyện Y"): AI đọc giấy hay làm vậy khi CCCD ghi xã cũ
# ở cuối dòng địa chỉ trên rồi xuống dòng mới ghi huyện ("Tổ 5, Khu 2" / "Phường Z, Thành phố X, ...")
# — ghép hai dòng thành "Tổ 5, Khu 2 Z" và lấy huyện làm xã. Tên huyện không có trên cổng nên ô Xã bị trống.
_DISTRICT_AS_WARD_RE = re.compile(r"(?i)^(thành phố|tp\.?|thị xã|tx\.?|huyện|quận)\s*(.+)$")
# Đầu cụm là thôn/tổ/khu/số nhà thì đó là địa chỉ chi tiết, không phải tên xã.
_DETAIL_HEAD_RE = re.compile(r"^(?:(?:thon|to|khu|xom|ap|so)\b|\d)")


def _ward_from_detail_tail(tinh, xa, dia_chi) -> tuple[str, str, str] | None:
    """(xã, địa chỉ còn lại, tên huyện) khi ô xã là tên cấp huyện và CUỐI địa chỉ chi tiết là tên một xã
    (cũ trong bảng sáp nhập hoặc hiện hành) của đúng tỉnh; không chắc → None, giữ hành vi cũ.

    Chỉ chạy khi ô xã chọn không được trên cổng (xã hiện hành mang tên huyện cũ thì để nguyên), và
    tên tìm được phải quy ra một xã hiện hành — không bịa xã khi cuối địa chỉ chỉ có tổ/khu.
    """
    tinh = str(tinh or "").strip()
    xa = re.sub(r"\s+", " ", str(xa or "")).strip()
    dia_chi = str(dia_chi or "").strip()
    if not tinh or not dia_chi or not _DISTRICT_AS_WARD_RE.match(xa) or is_current_area(tinh, xa):
        return None
    head, sep, last = dia_chi.rpartition(",")
    words = last.split()
    for size in range(min(4, len(words)), 0, -1):
        cand = " ".join(words[-size:])
        if not cand or _DETAIL_HEAD_RE.match(_fold(cand)):
            continue
        # Tắt sửa chính tả: chỉ nhận tên khớp đúng bảng, tránh "sửa" một chữ lẻ thành xã khác.
        found = remap_area(
            {"quocGia": "Việt Nam", "tinh": tinh, "xa": cand}, huyen_hint=xa, correct_spelling=False
        )
        if not isinstance(found, dict) or not found.get("xa") or not is_current_area(found.get("tinh"), found["xa"]):
            continue
        rest = " ".join(words[:-size])
        remaining = f"{head}{sep} {rest}" if rest else head
        return cand, remaining.strip(" ,"), xa
    return None


# Bản cam đoan ĐKL hay ghi "Tôi sinh ra ... tại phường Phước Tân, thị xã Nha Trang, tỉnh Phú Khánh (nay là phường Nha
# Trang, tỉnh Khánh Hòa)": chính người dân đã quy nơi sinh cũ về xã hiện hành.
_BORN_NOW_RE = re.compile(r"(?i)\bsinh\s+ra\b[^()\n]{0,250}?\(\s*nay\s+là\s+([^()\n]{3,120})\)")
_NOW_COMMUNE_RE = re.compile(r"(?i)(?<![^\W\d_])(phường|xã|thị trấn)\s+([^,;()]+)")
_NOW_PROVINCE_RE = re.compile(r"(?i)(?<![^\W\d_])(?:tỉnh|thành phố|tp\.?)\s*([^,;()]+)")


def _born_now_area(text: str, province: str) -> dict | None:
    """Xã hiện hành của nơi sinh theo câu "sinh ra ... (nay là <xã>, <tỉnh>)" trong hồ sơ, đúng tỉnh ``province``.
    Hai câu chỉ ra hai xã khác nhau → không dùng."""
    found: dict[str, dict] = {}
    for match in _BORN_NOW_RE.finditer(text or ""):
        now = match.group(1)
        commune = _NOW_COMMUNE_RE.search(now)
        if not commune:
            continue
        prov = _NOW_PROVINCE_RE.search(now)
        area = _normalize_domestic_area({
            "quocGia": "Việt Nam",
            "tinh": prov.group(1).strip() if prov else province,
            "xa": f"{commune.group(1)} {commune.group(2).strip()}",
        })
        if _fold(area.get("tinh")) != _fold(province) or not is_current_area(area["tinh"], area["xa"]):
            continue
        found[_fold(area["xa"])] = area
    return next(iter(found.values())) if len(found) == 1 else None


def _birth_place(value, text: str = ""):
    """Nơi sinh của người được đăng ký lại. Sinh ở bệnh viện có trong bảng → phường/xã theo địa chỉ bệnh viện, không
    theo xã người dân ghi kèm ("Bệnh viện Hoàn Mỹ phường Xuân Trường" — Hoàn Mỹ Đà Lạt ở Xuân Hương). Nơi sinh còn ghi
    xã CŨ mà hồ sơ có câu "sinh ra ... (nay là <xã>)" cùng tỉnh → lấy xã đó, không đoán qua bảng sáp nhập: "Bảo sanh
    Phước Hải Nha Trang" là tên nhà bảo sanh, bảng đổi Phường Phước Hải sang Nam Nha Trang, còn bản cam đoan ghi nơi sinh
    nay là phường Nha Trang (req_884a7d9f5942)."""
    area = hospital_area(value)
    if isinstance(area, dict) and area.get("xa") and text:
        province = _normalize_domestic_area({**area, "xa": ""}).get("tinh") or ""
        if province and not is_current_area(province, area["xa"]):
            now = _born_now_area(text, province)
            if now:
                return {**_normalize_domestic_area(area), "tinh": now["tinh"], "xa": now["xa"]}
    return _normalize_domestic_area(area)


_DECEASED_AREA = {"quocGia": "Việt Nam", "tinh": "", "xa": "", "diaChi": "Đã chết"}


def _resolve_residence(values: dict, prefix: str, context: str = ""):
    """Lay dia chi cu tru cua cha/me:
    - Neu ResidenceDomestic la dia chi that -> dung truc tiep.
    - Neu ResidenceDomestic danh dau 'Da chet' HOAC reason context xac dinh da chet:
        -> BẮT BUỘC tra _DECEASED_AREA {"diaChi":"Đã chết"} de UI dien "Da chet".
        (KHÔNG dùng HometownFromDeathCert trong trường hợp này — đó là địa chỉ cũ
        trên giấy khai tử, không phải nơi cư trú hiện tại).
    - Neu ResidenceDomestic khong co NHƯNG co HometownFromDeathCert -> dung dia chi do.
    - Khong co ca hai -> tra None.
    """
    # prefix la "Father" hoac "Mother"; tag trong reason la "cha" hoac "me"
    reason_tag = "cha" if prefix == "Father" else "me"

    residence = values.get(f"{prefix}_ResidenceDomestic")
    is_deceased = (residence and _is_deceased_marker(residence)) or _is_deceased_in_context(reason_tag, context)

    if residence and not is_deceased:
        return _normalize_domestic_area(residence)

    # Cha/me da chet -> BẮT BUỘC tra "Đã chết", KHÔNG dùng HometownFromDeathCert
    if is_deceased:
        return _DECEASED_AREA

    # Khong co ResidenceDomestic nhung co HometownFromDeathCert (dia chi tu trich luc khai tu)
    # -> dung lam fallback khi KHÔNG xác định được là đã chết
    hometown_death = values.get(f"{prefix}_HometownFromDeathCert")
    if hometown_death and isinstance(hometown_death, dict):
        tinh = str(hometown_death.get("tinh") or "").strip()
        xa = str(hometown_death.get("xa") or "").strip()
        dia = str(hometown_death.get("diaChi") or "").strip()
        if tinh or xa or dia:
            return _normalize_domestic_area(hometown_death)

    return None


def _add_residence(add, prefix: str, residence, default: bool = False, no_info: bool = False) -> None:
    """Phát mục "Nơi cư trú" của cha/mẹ (prefix = "Cha" | "Me").

    Cha/mẹ ĐÃ CHẾT: giấy tờ ghi "Đã chết" thay cho địa chỉ. Nhánh "Trong nước" chỉ có dropdown
    tỉnh/xã nên KHÔNG gõ được chữ này — phải tick "Khác" để form hiện ô nhập tự do rồi mới ghi
    chữ vào đó. Mặc định không đặt *LoaiCuTru vì người đã mất không còn loại cư trú; tài khoản bật
    cờ deceasedParentNoInfo (no_info) thì chọn "Không có thông tin" và Quốc gia "Việt Nam".
    """
    if residence and _is_deceased_marker(residence):
        if no_info:
            add(f"{prefix}LoaiCuTru", "Không có thông tin", default)
        add(f"{prefix}NoiCuTru", "Khác", default)
        if no_info:
            # Dict không có tỉnh/xã → extension chọn ô Quốc gia rồi ghi chữ vào ô Địa chỉ.
            add(f"{prefix}NoiCuTru_NuocNgoai", {"quocGia": "Việt Nam", "diaChi": residence.get("diaChi")}, default)
        else:
            add(f"{prefix}NoiCuTru_NuocNgoai", residence.get("diaChi"), default)
        return
    add(f"{prefix}LoaiCuTru", "Thường trú", default)
    if residence:
        add(f"{prefix}NoiCuTru", "1", default)
        add(f"{prefix}NoiCuTru_TrongNuoc", residence, default)


# Phường Xuân Hương (cờ deceasedParentNoInfo): cha/mẹ đã chết thì KHÔNG điền cụm giấy tờ tùy thân
# (số định danh, loại giấy tờ, số giấy tờ, ngày cấp, cơ quan cấp) — xoá trắng cả ô cổng điền sẵn.
_DECEASED_ID_DOC_FIELDS = ("SoDinhDanh", "LoaiGiayToDinhDanh", "SoGiayToDinhDanh", "NgayCapDD", "NoiCapDD")


def _clear_deceased_id_doc(clear, prefix: str) -> None:
    """Xoá cụm giấy tờ tùy thân của cha/mẹ đã chết (prefix = "Cha" | "Me"); clear() chặn add() sau đó."""
    for name in _DECEASED_ID_DOC_FIELDS:
        clear(f"{name}{prefix}")


def _by_name(fields: list[dict]) -> dict:
    return {f["name"]: f["value"] for f in fields if f.get("value") not in (None, "", {}, [])}


def _id_doc_type(number, issuer: str = "") -> str:
    """CMND 9 số -> "Chứng minh nhân dân"; số 12 chữ số thì NƠI CẤP quyết định loại thẻ.

    Cùng là 12 chữ số nhưng thẻ Căn cước mới (Bộ Công an, từ 01/7/2024) và CCCD gắn chip cũ
    (Cục Cảnh sát QLHC về TTXH) là hai option khác nhau trên cổng ("Thẻ căn cước" / "Căn cước công dân").
    """
    if len(_digits(number)) == 9:
        return "Chứng minh nhân dân"
    return id_doc_type("Căn cước", issuer)


# Biểu mẫu không cho để trống ô "Giấy tờ tùy thân" của người yêu cầu/mẹ/cha. Hồ sơ không có số
# (cha mẹ đã chết, người thứ ba không kèm thẻ…) vẫn phải chọn một loại → để mặc định CCCD, tô vàng.
_NO_ID_DOC_TYPE = "Căn cước công dân"


def _copy_value(value) -> str:
    folded = _fold(str(value or ""))
    if folded in {"yes", "true", "1", "co"}:
        return "Có"
    if folded in {"no", "false", "0", "khong"}:
        return "Không"
    return ""


def _copy_quantity(value) -> str:
    digits = _digits(value)
    return str(int(digits)) if digits and int(digits) > 0 else ""


def _is_birth_reregistration_declaration(title) -> bool:
    """Chi to khai dang ky lai khai sinh moi duoc phep dieu khien cac o cap ban sao."""
    folded = _fold(str(title or ""))
    return (
        "to khai" in folded
        and "dang ky lai" in folded
        and "khai sinh" in folded
        and "trich luc" not in folded
    )


def _issuer_or_default(values: dict, prefix: str) -> str:
    issuer = normalize_issuer(values.get(f"{prefix}_IdIssuePlace"))
    if issuer:
        return issuer
    number = values.get(f"{prefix}_IdNumber")
    # CMND (9 so): noi cap la "Cong an tinh ..." GHI TREN GIAY — KHONG mac dinh.
    if len(_digits(number)) == 9:
        return ""
    if number or values.get(f"{prefix}_IdIssueDate"):
        return default_issuer(values.get(f"{prefix}_IdIssueDate"))
    return ""


# Ô tích "(5) Quan hệ với người được khai sinh" của biểu mẫu legacy.
_ROLE_BY_RELATION_TICK = {"BanThan": "Subject", "ChaDe": "Father", "MeDe": "Mother"}

# Nguồn đủ chắc để GHI ĐÈ khối người yêu cầu do cổng điền sẵn từ VNeID: đọc từ giấy ủy quyền, từ
# tờ khai, hoặc đối chiếu được người đăng nhập chính là người được đăng ký lại khai sinh.
_REQUESTER_OVERWRITE_SOURCES = frozenset({"uy_quyen", "nguoi_uy_quyen", "to_khai", "cccd_con", "to_khai_khac", "the_nguoi_dang_nhap"})

# Mục I được cổng điền sẵn từ tài khoản VNeID đang đăng nhập. Khi tờ khai chốt người yêu cầu là
# NGƯỜI KHÁC (người nộp hộ đăng nhập bằng tài khoản của chính họ), mọi ô ta không đọc được vẫn
# đang mang dữ liệu của tài khoản đó: giữ lại là ghép HỌ TÊN người này với GIẤY TỜ TÙY THÂN người
# kia — sai người ngay ở mục đầu tiên mà nhìn vào vẫn thấy "đủ dữ liệu" nên không ai soát ra.
# Xóa trắng thì ô hiện đỏ và người dùng gõ lại.
_REQUESTER_IDENTITY_FIELDS = (
    "HoVaTenC",
    "SoDinhDanhC",
    "SoGiayToDinhDanhC",
    "LoaiGiayToDinhDanhC",
    "NgayCapDDC",
    "NoiCapDDC",
)

# Thứ tự đọc dân tộc người yêu cầu theo ô tích đã chốt (không có "Khac": người thứ ba
# không có nguồn dân tộc trong hồ sơ nên để cổng giữ dữ liệu VNeID).
_ETHNICITY_BY_TICK = {
    "BanThan": ("Subject_Ethnicity", "Father_Ethnicity", "Mother_Ethnicity"),
    "ChaDe": ("Father_Ethnicity", "Subject_Ethnicity", "Mother_Ethnicity"),
    "MeDe": ("Mother_Ethnicity", "Subject_Ethnicity", "Father_Ethnicity"),
}


def _context_flag(context: str, tag: str, label: str) -> str:
    if not context:
        return ""
    return _fold(_reason_mod._labeled_value(_reason_mod._section(context, tag), label))


def _has_declaration(values: dict, context: str) -> bool:
    """Hồ sơ có TỜ KHAI đăng ký lại khai sinh hay không — nguồn ưu tiên số 1 của khối người yêu cầu."""
    flag = _context_flag(context, "to_khai_dang_ky_lai", "Có tờ khai đăng ký lại khai sinh")
    if flag:
        return flag == "co"
    # reason không dựng được context (LLM phân vai hỏng) → tin bằng chứng tiêu đề tài liệu của LLM.
    return _is_birth_reregistration_declaration(values.get("Requester_SourceDocumentTitle"))


_RELATION_TICKS = {"banthan": "BanThan", "chade": "ChaDe", "mede": "MeDe", "khac": "Khac"}


def _canonical_relation(value) -> str:
    """Quy chữ quan hệ ghi trên tờ khai về đúng giá trị của ô tích: BanThan/ChaDe/MeDe/Khac."""
    folded = _fold(value)
    if not folded or "khong xac dinh" in folded:
        return ""
    # Agent có thể trả thẳng mã ô tích ("BanThan") thay vì chữ tiếng Việt ("Bản thân").
    tick = _RELATION_TICKS.get(folded.replace(" ", ""))
    if tick:
        return tick
    if any(kw in folded for kw in ("ban than", "chinh minh", "chinh chu", "tu khai")):
        return "BanThan"
    # So khớp theo TỪ: "cháu"/"em" không được nuốt thành "cha"/"mẹ".
    words = folded.split()
    if "me" in words:
        return "MeDe"
    if "cha" in words or "bo" in words:
        return "ChaDe"
    return "Khac"


def _same_person(name_a, id_a, name_b, id_b) -> bool:
    digits_a, digits_b = _digits(id_a), _digits(id_b)
    if digits_a and digits_b:
        return digits_a == digits_b
    folded_a, folded_b = _fold(name_a), _fold(name_b)
    return bool(folded_a and folded_b and folded_a == folded_b)


# Ô "Giấy tờ tùy thân" của mục I: số định danh, ngày cấp, nơi cấp. Đây là thuộc tính CỦA TẤM THẺ
# nên thẻ là nguồn đúng theo định nghĩa. Họ tên KHÔNG nằm trong nhóm này: tên khai sinh cũ có thể
# khác tên đang dùng, mà mục I phải mang tên hiện tại người yêu cầu tự ghi.
_ID_DOC_KEYS = frozenset({"so_dinh_danh", "ngay_cap", "noi_cap"})

_FULL_DATE_RE = re.compile(r"^\s*\d{1,2}[/-]\d{1,2}[/-]\d{4}\s*$")


def _full_date(value) -> str:
    """Chỉ nhận chuỗi ĐỦ ngày/tháng/năm; năm trơ trọi ("1971") thì trả rỗng."""
    if not isinstance(value, str) or not _FULL_DATE_RE.match(value):
        return ""
    return value.strip()


def _subject_birth_date(values: dict):
    """Ngày sinh mục II — ƯU TIÊN ngày in trên CCCD/CMND CỦA CHÍNH người được đăng ký lại.

    Tờ khai đăng ký lại là chữ VIẾT TAY nên cả dòng số lẫn dòng "ghi bằng chữ" đều hay bị OCR đọc
    lệch (req_6c001ed89615: phần chữ ra "một ngàn chín trăm bảy mươi" trong khi số ghi 25/5/1971),
    còn ngày trên thẻ thì in sẵn. Chỉ nhận thẻ khi đọc được ĐỦ ngày/tháng/năm — thẻ chỉ ra năm thì
    không hơn gì tờ khai. Hết đường mới trả nguyên giá trị thô (có thể chỉ là năm) để không mất dữ
    liệu với hồ sơ cũ thật sự chỉ xác định được năm sinh.
    """
    return (
        _full_date(values.get("Subject_BirthDateFromId"))
        or _full_date(values.get("Subject_BirthDate"))
        or values.get("Subject_BirthDate")
    )


# Số định danh Việt Nam chỉ có ĐÚNG 9 chữ số (CMND cũ) hoặc 12 chữ số (CCCD/căn cước).
_VALID_ID_DIGIT_LENGTHS = (9, 12)


def _is_valid_id_number(value) -> bool:
    """Con số này có thể là một số định danh thật không.

    OCR chữ viết tay trên tờ khai hay nuốt hoặc nhân đôi chữ số, ra những con số 10-11 chữ số
    trông vẫn "hợp lý" nên không ai soát ra bằng mắt — cổng thì báo lỗi đỏ. Điền số sai người
    còn tệ hơn bỏ trống: ô đỏ thì người dùng gõ lại, còn số sai độ dài trông y như số thật.
    Chuỗi CÓ CHỮ (hộ chiếu, giấy tờ nước ngoài) không có luật độ dài nào để áp → cho qua.
    """
    text = str(value or "").strip()
    if not text:
        return False
    if not text.isdigit():
        return True
    return len(text) in _VALID_ID_DIGIT_LENGTHS


def _self_full_name(context: str) -> str:
    """Họ tên đã được reason.py chốt cho ca người yêu cầu tự đi làm cho chính mình.

    Tờ khai viết tay ghi hai lần cùng một người (dòng người yêu cầu + mục người được đăng ký lại)
    nên OCR đọc lệch một dòng là chuyện thường; reason.py phân xử bằng số tài liệu ghi đúng tên.
    """
    if not context:
        return ""
    return _reason_mod._labeled_value(
        _reason_mod._section(context, "quan_he_nguoi_yeu_cau"), "Họ tên thống nhất"
    )


def _requester_is_subject(values: dict, relation: str, context: str = "") -> bool:
    """Người yêu cầu và người được đăng ký lại khai sinh có phải MỘT người không.

    Tờ khai đã tự ghi "Bản thân" thì đó là lời khai chính chủ. KHÔNG dùng số định danh để bác lại:
    chính con số đó mới là thứ hay bị OCR làm hỏng (rụng/thừa chữ số) và là thứ ta đang muốn thay
    bằng số đọc từ thẻ. Chỉ bác khi HAI BÊN cùng có họ tên mà tên khác hẳn nhau — lúc đó ô quan hệ
    bị tick nhầm, không được mượn thẻ của người khác sang mục I.
    """
    if relation != "BanThan":
        return False
    # reason.py đã chốt hai dòng đó là một người (chỉ lệch một tiếng do OCR) → không bác nữa.
    if _self_full_name(context):
        return True
    req_name = _fold(values.get("Requester_FullName"))
    subject_name = _fold(values.get("Subject_FullName"))
    return not (req_name and subject_name and req_name != subject_name)


def _relation_by_identity(values: dict) -> str:
    """Tờ khai không ghi quan hệ → đối chiếu nhân thân người yêu cầu với từng vai."""
    req_name = values.get("Requester_FullName")
    req_id = values.get("Requester_IdNumber")
    if not req_name and not req_id:
        return ""
    for prefix, tick in (("Subject", "BanThan"), ("Father", "ChaDe"), ("Mother", "MeDe")):
        if _same_person(req_name, req_id, values.get(f"{prefix}_FullName"), values.get(f"{prefix}_IdNumber")):
            return tick
    return ""


def _relation_from_reason(context: str) -> str:
    """Kết luận quan hệ do agent phân vai ĐỌC VÀ TƯ DUY, đã qua kiểm chứng ở reason.py.

    Đây là căn cứ chính để tích ô (5); reason.py đã ép về "bản thân" khi hồ sơ không có tờ khai.
    """
    return _canonical_relation(
        _context_flag(context, "quan_he_nguoi_yeu_cau", "Kết luận")
    )


def _relation_from_context(context: str) -> str:
    """Mỏ neo người yêu cầu của cổng (dòng "Vai trò đồng thời" trong reason context)."""
    role = _context_flag(context, "nguoi_yeu_cau", "Vai trò đồng thời")
    if not role or "khong xac dinh" in role:
        return ""
    if "con" in role:
        return "BanThan"
    if "me" in role:
        return "MeDe"
    if "cha" in role:
        return "ChaDe"
    return ""


def _person_from_role(values: dict, prefix: str, context: str) -> dict:
    """Gom nhân thân của một vai về đúng shape khối người yêu cầu."""
    if prefix == "Subject":
        area = values.get("Subject_ResidenceDomestic")
        area = _normalize_domestic_area(area) if isinstance(area, dict) else None
    else:
        area = _resolve_residence(values, prefix, context)
        # Người đang đi làm thủ tục không thể là người đã chết → không bê marker "Đã chết" sang.
        if _is_deceased_marker(area):
            area = None
    return {
        "ho_ten": values.get(f"{prefix}_FullName"),
        "so_dinh_danh": values.get(f"{prefix}_IdNumber"),
        "ngay_cap": values.get(f"{prefix}_IdIssueDate"),
        "noi_cap": _issuer_or_default(values, prefix),
        "noi_cu_tru": area,
    }


def _authorized_context(context: str) -> dict:
    """Khối <nguoi_duoc_uy_quyen> reason.py đọc tất định từ mục "Bên được ủy quyền"."""
    section = _reason_mod._section(context, _reason_mod._AUTHORIZED_TAG) if context else ""

    def read(label: str) -> str:
        value = _reason_mod._labeled_value(section, label)
        return "" if "khong xac dinh" in _fold(value) else value

    return {
        "ho_ten": read("Họ tên"),
        "so_dinh_danh": _digits(read("Số CCCD/CMND")),
        "ngay_cap": read("Ngày cấp"),
        "noi_cap": read("Nơi cấp"),
        "noi_cu_tru": read("Nơi cư trú"),
    }


def _authorized_requester(values: dict, context: str) -> dict | None:
    """Hồ sơ có GIẤY ỦY QUYỀN → người yêu cầu là BÊN ĐƯỢC ỦY QUYỀN, thắng cả tờ khai lẫn CCCD con.

    Người đi nộp hồ sơ theo ủy quyền chính là bên được ủy quyền, nên mục I phải mang nhân thân người
    đó. Họ tên/số định danh lấy theo khối Python đọc thẳng từ giấy (agent hay nhầm sang BÊN ủy quyền);
    field Authorized_* của agent chỉ được bù khi chỉ về CÙNG người đó.
    """
    parsed = _authorized_context(context)
    agent = {
        "ho_ten": values.get("Authorized_FullName"),
        "so_dinh_danh": values.get("Authorized_IdNumber"),
    }
    has_agent = bool(agent["ho_ten"] or agent["so_dinh_danh"])
    if parsed["ho_ten"] or parsed["so_dinh_danh"]:
        agent_ids = (_digits(agent["so_dinh_danh"]), parsed["so_dinh_danh"])
        use_agent = has_agent and (
            (all(agent_ids) and agent_ids[0] == agent_ids[1])
            or _reason_mod._names_align(parsed["ho_ten"], agent["ho_ten"])
        )
    elif has_agent and "uy quyen" in _fold(values.get("Authorized_SourceDocumentTitle")):
        use_agent = True
    else:
        return None

    residence = values.get("Authorized_ResidenceDomestic") if use_agent else None
    ngay_cap = (use_agent and values.get("Authorized_IdIssueDate")) or parsed["ngay_cap"]
    person = {
        "ho_ten": parsed["ho_ten"] or (agent["ho_ten"] if use_agent else ""),
        "so_dinh_danh": next(
            (
                value
                for value in (parsed["so_dinh_danh"], agent["so_dinh_danh"] if use_agent else "")
                if _is_valid_id_number(value)
            ),
            None,
        ),
        "ngay_cap": ngay_cap,
        "noi_cap": normalize_issuer((use_agent and values.get("Authorized_IdIssuePlace")) or parsed["noi_cap"]),
        "noi_cu_tru": (
            _normalize_domestic_area(residence)
            if isinstance(residence, dict)
            else _reason_mod.authorized_residence_area(parsed["noi_cu_tru"])
        ),
    }

    # Người được ủy quyền trùng đúng một vai trong hồ sơ (vd con đã thành niên ủy quyền cho cha) thì
    # tick theo vai đó và bù giấy tờ tùy thân từ CCCD của chính vai đó; không trùng ai → "Khác".
    relation = "Khac"
    for prefix, tick in (("Subject", "BanThan"), ("Father", "ChaDe"), ("Mother", "MeDe")):
        if _same_person(
            person["ho_ten"], person["so_dinh_danh"],
            values.get(f"{prefix}_FullName"), values.get(f"{prefix}_IdNumber"),
        ):
            relation = tick
            base = _person_from_role(values, prefix, context)
            person = {key: person.get(key) or base.get(key) for key in person}
            break

    if not person["noi_cap"] and person["ngay_cap"] and len(_digits(person["so_dinh_danh"])) != 9:
        person["noi_cap"] = default_issuer(person["ngay_cap"])
    return {
        **person,
        "quan_he": relation,
        "quan_he_default": False,
        # Giấy ủy quyền thường chỉ ghi số thẻ, không ghi nơi cấp → loại thẻ (CCCD cũ hay Căn cước
        # mới) chỉ là đoán; đánh dấu để extension tô vàng cho cán bộ soát.
        "loai_giay_to_default": not person["noi_cap"],
        "source": "uy_quyen",
    }


def _grantor_requester(values: dict, context: str) -> dict | None:
    """Tài khoản bật cờ grantorAsRequester (phường Hiệp Hòa): người yêu cầu là BÊN ỦY QUYỀN.

    Nhân thân đọc từ khối <nguoi_uy_quyen> reason.py dựng tất định từ mục "Bên ủy quyền". Bên ủy quyền
    trùng một vai trong hồ sơ (thường là cha/mẹ, hoặc chính người được đăng ký lại) thì tick theo vai đó
    và giấy tờ tùy thân lấy theo CCCD của vai đó — thẻ sạch hơn dòng viết trên giấy ủy quyền; không trùng
    ai → "Khác". None khi không đọc được bên ủy quyền.
    """
    section = _reason_mod._section(context, _reason_mod.GRANTOR_TAG) if context else ""
    if not section:
        return None

    def read(label: str) -> str:
        value = _reason_mod._labeled_value(section, label)
        return "" if "khong xac dinh" in _fold(value) else value

    identity = _digits(read("Số CCCD/CMND"))
    person = {
        "ho_ten": read("Họ tên"),
        "so_dinh_danh": identity if _is_valid_id_number(identity) else None,
        "ngay_cap": read("Ngày cấp"),
        "noi_cap": normalize_issuer(read("Nơi cấp")),
        "noi_cu_tru": _reason_mod.authorized_residence_area(read("Nơi cư trú")),
    }
    if not person["ho_ten"] and not person["so_dinh_danh"]:
        return None

    relation = "Khac"
    for prefix, tick in (("Subject", "BanThan"), ("Father", "ChaDe"), ("Mother", "MeDe")):
        if _same_person(
            person["ho_ten"], person["so_dinh_danh"],
            values.get(f"{prefix}_FullName"), values.get(f"{prefix}_IdNumber"),
        ):
            relation = tick
            base = _person_from_role(values, prefix, context)
            for key in _ID_DOC_KEYS:
                person[key] = base.get(key) or person[key]
            person = {key: person.get(key) or base.get(key) for key in person}
            break

    if not person["noi_cap"] and person["ngay_cap"] and len(_digits(person["so_dinh_danh"])) != 9:
        person["noi_cap"] = default_issuer(person["ngay_cap"])
    return {
        **person,
        "quan_he": relation,
        "quan_he_default": False,
        "loai_giay_to_default": not person["noi_cap"],
        "source": "nguoi_uy_quyen",
    }


def _other_declaration_requester(values: dict, context: str) -> dict | None:
    """Hồ sơ nộp NHẦM tờ khai của thủ tục khác (vd cấp bản sao trích lục) → vẫn điền mục I theo
    dòng người yêu cầu trên tờ đó, nhưng ô quan hệ LUÔN tích "Khác".

    Dòng quan hệ của biểu mẫu khác hỏi chuyện khác và hay bị OCR đọc thành chữ vô nghĩa ("Bản
    chính"), nên không suy vai từ đó; đánh dấu default để extension tô vàng cho cán bộ tự tích lại.
    Người yêu cầu trùng số định danh với một vai trong hồ sơ thì giấy tờ tùy thân lấy theo CCCD
    của chính vai đó — thẻ in sẵn sạch hơn chữ viết tay (ngày cấp hay bị đọc lệch tháng).
    """
    section = _reason_mod._section(context, _reason_mod.OTHER_DECLARATION_TAG) if context else ""
    if not section:
        return None

    def read(label: str) -> str:
        value = _reason_mod._labeled_value(section, label)
        return "" if "khong xac dinh" in _fold(value) else value

    identity = _digits(read("Số CCCD/CMND"))
    person = {
        "ho_ten": read("Họ tên"),
        "so_dinh_danh": identity if _is_valid_id_number(identity) else None,
        "ngay_cap": read("Ngày cấp"),
        "noi_cap": normalize_issuer(read("Nơi cấp")),
        "noi_cu_tru": _reason_mod.authorized_residence_area(read("Nơi cư trú")),
    }
    if not person["ho_ten"] and not person["so_dinh_danh"]:
        return None

    ethnicity = ""
    for prefix in ("Subject", "Father", "Mother"):
        if _same_person(
            person["ho_ten"], person["so_dinh_danh"],
            values.get(f"{prefix}_FullName"), values.get(f"{prefix}_IdNumber"),
        ):
            base = _person_from_role(values, prefix, context)
            for key in _ID_DOC_KEYS:
                person[key] = base.get(key) or person[key]
            person["noi_cu_tru"] = person["noi_cu_tru"] or base.get("noi_cu_tru")
            ethnicity = values.get(f"{prefix}_Ethnicity") or ""
            break

    if not person["noi_cap"] and person["ngay_cap"] and len(_digits(person["so_dinh_danh"])) != 9:
        person["noi_cap"] = default_issuer(person["ngay_cap"])
    return {
        **person,
        "dan_toc": ethnicity,
        "quan_he": "Khac",
        "quan_he_default": True,
        "source": "to_khai_khac",
    }


def _applicant_card_requester(context: str) -> dict | None:
    """Hồ sơ không tờ khai kèm CCCD của CHÍNH người đăng nhập cổng (cán bộ/người nộp hộ).

    reason.py đã đối chiếu số định danh của tài khoản VNeID với từng thẻ và dựng khối
    <nguoi_yeu_cau> từ đúng tấm thẻ đó (chỉ khi người đó không phải con/cha/mẹ). Mục I trên cổng
    luôn là người đăng nhập nên điền theo thẻ; người này ngoài gia đình nên tích "Khác".
    """
    section = _reason_mod._section(context, "nguoi_yeu_cau") if context else ""
    if _reason_mod._labeled_value(section, "Căn cứ phân vai") != _reason_mod.APPLICANT_CARD_BASIS:
        return None

    def read(label: str) -> str:
        value = _reason_mod._labeled_value(section, label)
        return "" if "khong xac dinh" in _fold(value) else value

    identity = _digits(read("Số CCCD/CMND"))
    person = {
        "ho_ten": read("Họ tên"),
        "so_dinh_danh": identity if _is_valid_id_number(identity) else None,
        "ngay_cap": read("Ngày cấp"),
        "noi_cap": normalize_issuer(read("Nơi cấp")),
        "noi_cu_tru": _reason_mod.authorized_residence_area(read("Nơi cư trú")),
    }
    if not person["ho_ten"] and not person["so_dinh_danh"]:
        return None
    if not person["noi_cap"] and person["ngay_cap"] and len(_digits(person["so_dinh_danh"])) != 9:
        person["noi_cap"] = default_issuer(person["ngay_cap"])
    return {
        **person,
        "dan_toc": read("Dân tộc"),
        "quan_he": "Khac",
        "quan_he_default": False,
        "source": "the_nguoi_dang_nhap",
    }


def _resolve_requester(values: dict, context: str, options: dict | None = None) -> dict:
    """Chốt ô tích quan hệ (5) rồi mới chốt nhân thân khối "Thông tin người yêu cầu".

    Hồ sơ có GIẤY ỦY QUYỀN thì người yêu cầu LUÔN là BÊN ĐƯỢC ỦY QUYỀN (người đi nộp), thắng cả tờ
    khai — xem _authorized_requester. Riêng tài khoản bật cờ grantorAsRequester (phường Hiệp Hòa):
    người yêu cầu là BÊN ỦY QUYỀN (_grantor_requester); không đọc được bên ủy quyền thì đi tiếp theo
    tờ khai/CCCD như hồ sơ không có giấy ủy quyền. Không có giấy ủy quyền thì quyết định bằng việc hồ
    sơ CÓ hay KHÔNG có tờ khai/đơn:

    A. CÓ TỜ KHAI: tờ khai là nguồn duy nhất của cả ô tích lẫn nhân thân người yêu cầu. Ghi đè
       thẳng lên dữ liệu cổng điền sẵn từ tài khoản VNeID đang đăng nhập (người nộp hộ thường
       KHÁC người ghi trên tờ khai). Thứ tự chốt ô tích:
         1. Dòng "Quan hệ với người được khai sinh" của chính tờ khai.
         2. Kết luận của agent phân vai (<quan_he_nguoi_yeu_cau>) đã qua kiểm chứng ở reason.py.
         3. Đối chiếu nhân thân người yêu cầu với từng vai, rồi tới mỏ neo người yêu cầu của cổng.
       Nhân thân điền theo đúng vai đã tick, thiếu thì lấy bù từ CCCD của chính vai đó (Bản thân ←
       con, Cha ← cha, Mẹ ← mẹ) vì CCCD sạch hơn chữ viết tay trên tờ khai.

    B. KHÔNG CÓ TỜ KHAI lẫn giấy ủy quyền: không giấy tờ nào nói ai là người yêu cầu, nên đối chiếu NGƯỜI ĐANG
       ĐĂNG NHẬP CỔNG (nhân thân VNeID cổng tự điền sẵn vào khối này) với <con>:
         - TRÙNG người (số định danh, hoặc họ tên khi một bên không có số) → chính chủ tự đi làm
           cho mình: tick "Bản thân" và điền khối người yêu cầu từ CCCD của chính họ trong hồ sơ
           (sạch hơn dữ liệu cổng tự đổ).
         - KHÔNG trùng → người thứ ba đi nộp hộ, không suy được quan hệ: tick "Khác" và KHÔNG ghi
           đè khối này, để cổng giữ nguyên dữ liệu VNeID; dữ liệu quét được đổ vào con/cha/mẹ.
    """
    # Có giấy ủy quyền: người đi nộp là bên được ủy quyền, kể cả khi tờ khai ghi người khác.
    # Phường Hiệp Hòa: người yêu cầu là bên ủy quyền.
    if _reason_mod.grantor_as_requester(options):
        grantor = _grantor_requester(values, context)
        if grantor:
            return grantor
    else:
        authorized = _authorized_requester(values, context)
        if authorized:
            return authorized

    # Agent chỉ được trả Requester_* khi đọc từ tờ khai, nên bản thân việc có Requester_* đã là bằng
    # chứng; _has_declaration còn bắt được ca tờ khai chỉ tích ô quan hệ mà bỏ trống họ tên.
    has_requester_facts = any(
        values.get(name) for name in (
            "Requester_FullName", "Requester_IdNumber", "Requester_RelationToSubject",
            "Requester_Relationship", "Requester_ResidenceDomestic",
        )
    )
    if has_requester_facts or _has_declaration(values, context):
        residence = values.get("Requester_ResidenceDomestic")
        declared = {
            "ho_ten": values.get("Requester_FullName"),
            "so_dinh_danh": values.get("Requester_IdNumber"),
            "ngay_cap": values.get("Requester_IdIssueDate"),
            "noi_cap": _issuer_or_default(values, "Requester"),
            "noi_cu_tru": _normalize_domestic_area(residence) if isinstance(residence, dict) else None,
        }
        relation = (
            _canonical_relation(values.get("Requester_RelationToSubject"))
            or _relation_from_reason(context)
            or _canonical_relation(values.get("Requester_Relationship"))
            or _relation_by_identity(values)
            or _relation_from_context(context)
        )
        # Agent trích xuất cũng đọc lại dòng quan hệ viết tay và hay tích Cha/Mẹ theo chữ OCR nhiễu,
        # đè lên kết luận đã phân xử ở reason.py → đối chiếu tên lần nữa ngay tại đây.
        parent = {"ChaDe": "Father_FullName", "MeDe": "Mother_FullName"}.get(relation)
        if parent and _reason_mod.names_say_self_not_parent(
            values.get("Requester_FullName"), values.get("Subject_FullName"), values.get(parent)
        ):
            relation = "BanThan"
        role = _ROLE_BY_RELATION_TICK.get(relation)
        base = _person_from_role(values, role, context) if role else {}
        # Người yêu cầu CHÍNH LÀ người được đăng ký lại ("Bản thân") → hồ sơ có CCCD của đúng người
        # đó, và giấy tờ tùy thân đọc từ THẺ luôn sạch hơn dòng viết tay trên tờ khai: số định danh
        # trên tờ khai hay bị OCR rụng chữ số (vd "0240806368" thay cho "024068006368"), điền vào
        # mục I là sai người ngay từ ô đầu tiên.
        # NƠI CƯ TRÚ và HỌ TÊN vẫn ưu tiên tờ khai: tờ khai viết hôm nay, còn thẻ có thể cấp từ
        # nhiều năm trước và địa giới hành chính đã đổi.
        card_first = _requester_is_subject(values, relation, context)
        # `base` chỉ là NGƯỜI YÊU CẦU khi ô tích đáng tin: vai cha/mẹ thì chính ô tích khẳng định
        # điều đó, riêng "Bản thân" phải qua thêm phép so tên (ô tích rất hay bị tick nhầm).
        trust_base = bool(role) and (relation != "BanThan" or card_first)
        sources = {
            key: (base.get(key), declared.get(key))
            if card_first and key in _ID_DOC_KEYS
            else (declared.get(key), base.get(key)) if trust_base
            else (declared.get(key),)
            for key in declared
        }
        person = {key: next((v for v in order if v), None) for key, order in sources.items()}
        # Chốt chặn cuối, KHÔNG phụ thuộc agent: agent được phép bỏ Subject_IdNumber khi nó thấy
        # hồ sơ không có thẻ, lúc đó phép đảo ưu tiên bên trên không có gì để lấy và số hỏng của
        # tờ khai lại lọt xuống. Quét lại đúng những nguồn được phép, lấy số ĐÚNG ĐỘ DÀI; không
        # nguồn nào đạt thì để TRỐNG hẳn cho người dùng gõ, hơn là điền con số sai trông như thật.
        if not _is_valid_id_number(person.get("so_dinh_danh")):
            person["so_dinh_danh"] = next(
                (v for v in sources["so_dinh_danh"] if _is_valid_id_number(v)), None
            )
        # Hai dòng tờ khai cùng chỉ một người thì phải mang CÙNG một họ tên đã được phân xử.
        self_name = _self_full_name(context) if relation == "BanThan" else ""
        if self_name:
            person["ho_ten"] = self_name
        # Tờ khai đọc được nhưng không ra chữ quan hệ nào → tick "Khác" (an toàn nhất, không ép
        # người yêu cầu thành con/cha/mẹ) và đánh dấu default để người dùng soát lại.
        return {
            **person,
            "quan_he": relation or "Khac",
            "quan_he_default": not relation,
            "source": "to_khai",
        }

    # Không có tờ khai: mỏ neo VNeID của cổng là căn cứ DUY NHẤT còn lại. Chỉ dùng nó để nhận ra
    # ca chính chủ tự đi làm — không dùng để suy người yêu cầu là cha/mẹ, vì người nộp hộ nào cũng
    # đăng nhập bằng tài khoản của chính họ.
    applicant = _reason_mod._requester_context(options)
    if _same_person(*applicant, values.get("Subject_FullName"), values.get("Subject_IdNumber")):
        person = _person_from_role(values, "Subject", context)
        if person.get("ho_ten") or person.get("so_dinh_danh"):
            return {**person, "quan_he": "BanThan", "quan_he_default": False, "source": "cccd_con"}

    # Người đăng nhập chính là cha / mẹ trên giấy tờ (cha mẹ làm cho con bằng tài khoản của mình) → Cha đẻ / Mẹ đẻ.
    for role, tick in (("Mother", "MeDe"), ("Father", "ChaDe")):
        if (applicant[0] or applicant[1]) and _same_person(
                *applicant, values.get(f"{role}_FullName"), values.get(f"{role}_IdNumber")):
            person = _person_from_role(values, role, context)
            if person.get("ho_ten") or person.get("so_dinh_danh"):
                return {**person, "quan_he": tick, "quan_he_default": False, "source": f"tai_khoan_{tick}"}

    # Hồ sơ kèm CCCD của chính người đăng nhập (cán bộ) → mục I theo thẻ đó.
    card = _applicant_card_requester(context)
    if card:
        return card

    other = _other_declaration_requester(values, context)
    if other:
        return other

    if not (applicant[0] or applicant[1]):
        # Không có mốc tài khoản: không biết ai đang đăng nhập → theo kết luận agent đọc từ giấy (viền vàng để soát);
        # agent không kết luận được thì để trống ô quan hệ, không tự tích "Khác".
        relation = _relation_from_reason(context)
        role = _ROLE_BY_RELATION_TICK.get(relation)
        if role:
            return {**_person_from_role(values, role, context), "quan_he": relation, "quan_he_default": True,
                    "source": "giay_to_khong_tai_khoan"}
        return {"quan_he": "", "quan_he_default": False, "source": "khong_tai_khoan"}

    return {"quan_he": "Khac", "quan_he_default": True, "source": "khong_to_khai"}


def _requester_is_portal_account(requester: dict, options: dict | None) -> bool:
    """Người yêu cầu ta vừa chốt có đúng là tài khoản VNeID đang đăng nhập cổng không.

    Trùng thì dữ liệu cổng điền sẵn ở mục I là của CHÍNH người đó — ô nào ta không đọc được cứ
    để cổng giữ, xóa đi là mất dữ liệu đúng. Không trùng (hoặc cổng không truyền mỏ neo) thì
    những ô đó là của người khác.
    """
    name, identity = _reason_mod._requester_context(options)
    if not name and not identity:
        return False
    return _same_person(name, identity, requester.get("ho_ten"), requester.get("so_dinh_danh"))


def _requester_is_account_despite_ocr(requester: dict, values: dict, context: str, options: dict | None) -> bool:
    """Người yêu cầu ĐỌC TỪ TỜ KHAI là chủ tài khoản dù OCR lệch — phép so tuyệt đối ở trên coi đó
    là người khác. So bằng số thô trên tờ khai (kể cả số thiếu chữ số) để nhận ra số bị rơi."""
    if requester.get("source") != "to_khai":
        return False
    account = account_context(options)
    if not (account.get("HoTen") or account.get("SoDinhDanh")):
        return False
    birthday = next(
        (
            value
            for tag in ("nguoi_yeu_cau", "to_khai_goc_nguoi_yeu_cau")
            if (value := _reason_mod._labeled_value(_reason_mod._section(context, tag), "Ngày sinh"))
        ),
        "",
    )
    id_number = requester.get("so_dinh_danh") or values.get("Requester_IdNumber")
    return matches_account(account, requester.get("ho_ten"), id_number, birthday)


# Khoá người yêu cầu → khoá tài khoản (`tai_khoan.account_context`).
_ACCOUNT_KEY_BY_REQUESTER = {
    "ho_ten": "HoTen", "so_dinh_danh": "SoDinhDanh", "ngay_cap": "NgayCap", "noi_cap": "NoiCap",
    "dan_toc": "DanToc", "noi_cu_tru": "NoiCuTru",
}


def _with_account(requester: dict, options: dict | None) -> dict:
    """Người yêu cầu là CHÍNH chủ tài khoản → ô nào tài khoản có giá trị thì lấy theo tài khoản: dữ liệu
    VNeID là bản chuẩn CSDLQG, tờ khai viết tay hay bị OCR đọc sai. Ô bị đổi ghi vào trace."""
    account = account_context(options)
    person = dict(requester)
    changes = []
    for key, account_key in _ACCOUNT_KEY_BY_REQUESTER.items():
        value = account.get(account_key)
        # Ngày cấp / nơi cấp thuộc TẤM THẺ: hồ sơ đã có giấy tờ của người đó mang cùng số thì theo giấy nộp trong hồ sơ —
        # tài khoản giữ ngày của lần cấp mới nhất, khác ngày trên thẻ cũ người dân đang nộp (cán bộ ghi theo thẻ nộp).
        if key in ("ngay_cap", "noi_cap") and requester.get(key) and _digits(requester.get("so_dinh_danh")) == _digits(
                account.get("SoDinhDanh")):
            continue
        if key == "noi_cu_tru" and value:
            value = _normalize_domestic_area({"quocGia": "Việt Nam", **value})
        if not value:
            continue
        if value != person.get(key):
            changes.append({"muc": "I", "field": key, "cu": person.get(key), "moi": value})
        person[key] = value
    if changes:
        mon.output("account_override", changes)
    return person


def _ids_near(a, b) -> bool:
    a, b = _digits(a), _digits(b)
    return bool(a and b) and len(a) == len(b) and sum(x != y for x, y in zip(a, b)) <= 2


def _unify_parent_requester(requester: dict, values: dict, quan_he, account_person: bool, options: dict | None) -> None:
    """Người yêu cầu chính là mẹ / cha đã tích: mục I và mục III/IV là MỘT người nên chỉ được một họ tên, một số.

    Tờ khai viết tay ghi người đó hai lần (dòng người yêu cầu + mục mẹ / cha), OCR đọc lệch một dòng là chuyện
    thường. Khớp tài khoản đăng nhập → cả hai theo tài khoản (bản chuẩn CSDLQG); không có tài khoản → mục I theo
    khối mẹ / cha (đã được phân vai đối chiếu với thẻ). Hai dòng lệch hẳn (khác người) thì không đụng.
    """
    role = {"MeDe": "Mother", "ChaDe": "Father"}.get(quan_he)
    if not role:
        return
    role_name, role_id = values.get(f"{role}_FullName"), values.get(f"{role}_IdNumber")
    # Số chỉ đủ làm căn cứ khi một bên không có họ tên: số của hai người cùng tỉnh, cùng lứa có thể chỉ lệch vài chữ số.
    names = requester.get("ho_ten") and role_name
    same = (_reason_mod._names_align(requester.get("ho_ten"), role_name) if names
            else _ids_near(requester.get("so_dinh_danh"), role_id))
    if not same:
        return
    if account_person:
        account = account_context(options)
        for key, account_key in (("FullName", "HoTen"), ("IdNumber", "SoDinhDanh"), ("Ethnicity", "DanToc")):
            if account.get(account_key):
                values[f"{role}_{key}"] = account[account_key]
        return
    if role_name:
        requester["ho_ten"] = role_name
    if _is_valid_id_number(role_id):
        requester["so_dinh_danh"] = role_id


def _previous_registration_number(values: dict) -> str:
    number = str(values.get("PreviousRegistration_Number") or "").strip()
    if not number:
        return ""
    has_registration_context = bool(values.get("PreviousRegistration_Date"))
    if number.isdigit() and 1 <= int(number) <= 30 and not has_registration_context:
        return ""
    return number


_AGENCY_PREFIX_RE = re.compile(r"^\s*(?:ủy\s+ban\s+nhân\s+dân|uỷ\s+ban\s+nhân\s+dân|ubnd)\s*[.:,-]?\s*", re.IGNORECASE)
# Đuôi cấp huyện cũ viết liền sau tên xã: "Phường 1, thành phố Đà Lạt", "Phường 1 - Đà Lạt".
_AGENCY_DISTRICT_SUFFIX_RE = re.compile(
    r"^(?P<xa>.+?)\s*(?:,|\s-\s|\s–\s)\s*"
    r"(?:(?:thành\s+phố|tp\.?|thị\s+xã|tx\.?|huyện|quận)\s+)?(?P<huyen>[^,]+?)\s*(?:,.*)?$",
    re.IGNORECASE,
)


def _agency_area(province: str, commune: str, district: str) -> tuple[str, str]:
    area = _normalize_domestic_area({
        "quocGia": "Việt Nam",
        "tinh": province,
        "xa": commune,
        "huyen": district,
    }) or {}
    return str(area.get("tinh") or province).strip(), str(area.get("xa") or "").strip()


def _previous_registration_agency(values: dict) -> tuple[str, str, bool]:
    """Tỉnh + xã/phường của cơ quan đăng ký khai sinh trước đây, dạng khớp ô chọn của cổng.

    Tờ khai hay ghi "Ủy ban nhân dân phường X" — bỏ phần "UBND", mở rộng "P."/"X." và đổi tên xã
    cũ sang tên sau sáp nhập (cùng quy tắc với các ô địa bàn khác) để ô chọn khớp được option.

    TỈNH phải đi qua đúng phép remap đó chứ không lấy thẳng giá trị agent đọc được: giấy khai sinh
    cũ ghi tỉnh TRƯỚC sáp nhập (vd "Bắc Giang"), mà ô chọn trên cổng chỉ còn danh mục hiện hành
    ("Bắc Ninh"). Trả tỉnh cũ thì ô tỉnh không khớp option nào, ô Xã/Phường nạp theo tỉnh cũng
    trống theo — cả khối cơ quan đăng ký trước đây bỏ trắng dù hồ sơ ghi đủ.

    CẤP HUYỆN cũ là gợi ý bắt buộc với phường đánh số: "Phường 1" của Lâm Đồng có ở cả TP Đà Lạt cũ
    (→ Phường Xuân Hương - Đà Lạt) lẫn TP Bảo Lộc cũ, chỉ (tỉnh, xã) thì remap không dám chọn và
    ô chọn nhận "Phường 1" — tên không còn trên cổng. Lấy huyện từ field riêng, hoặc từ đuôi
    ", thành phố Đà Lạt" / " - Đà Lạt" agent để dính trong tên xã.

    Trả kèm cờ cho biết tên xã là PHỎNG ĐOÁN từ phép dò gần đúng chứ không phải chữ đọc được.
    """
    province = str(values.get("PreviousRegistration_AgencyProvince") or "").strip()
    commune = str(values.get("PreviousRegistration_AgencyCommune") or "").strip()
    commune = _AGENCY_PREFIX_RE.sub("", commune).strip()
    district = _AGENCY_PREFIX_RE.sub("", str(values.get("PreviousRegistration_AgencyDistrict") or "")).strip()
    if not province and not commune:
        return "", "", False
    out_province, out_commune = _agency_area(province, commune, district)
    if out_commune and is_current_area(out_province, out_commune):
        return out_province, out_commune, False

    # Tên xã nguyên chuỗi không khớp → thử tách đuôi cấp huyện. Phải thử SAU nguyên chuỗi vì danh
    # mục hiện hành cũng có tên mang gạch ("Phường Cam Ly - Đà Lạt").
    split = _AGENCY_DISTRICT_SUFFIX_RE.match(commune)
    if split:
        split_province, split_commune = _agency_area(
            province, split.group("xa").strip(), district or split.group("huyen").strip()
        )
        if split_commune and is_current_area(split_province, split_commune):
            return split_province, split_commune, False

    # Đến đây là ô Xã/Phường KHÔNG chọn được trên cổng: hoặc bảng remap không có tên này, hoặc
    # cả tỉnh đã tổ chức lại nên remap_area() chủ động bỏ trống. Thử gỡ đúng một lỗi đọc dấu
    # của OCR trước khi chịu bỏ trắng — giấy viết tay ghi "xã Đông Lỗ" ra "xã Đông lễ" là đủ
    # để mọi bảng tra trượt. Dò cả theo tỉnh mới (đã remap) lẫn tỉnh nguyên văn trên giấy.
    guess = near_match_ward(out_province, commune) or near_match_ward(province, commune)
    if guess:
        return out_province, guess, True
    return out_province, out_commune, False


def enrich(fields: list[dict], options: dict | None = None) -> list[dict]:
    """Derive deterministic UI fields while preserving the extension response shape."""
    values = _by_name(fields)
    # Số CCCD 12 chữ số luôn bắt đầu bằng 0 (mã tỉnh 001–096): model trả số dạng NUMBER thì rơi số 0 đầu, còn 11 chữ số
    # bắt đầu bằng chữ số khác 0. OCR rụng một chữ số ở GIỮA thì số vẫn bắt đầu bằng 0 — không đụng (để trống còn hơn bịa).
    for key, value in list(values.items()):
        if key.endswith("_IdNumber") and re.fullmatch(r"[1-9]\d{10}", str(value).strip()):
            values[key] = "0" + str(value).strip()
    # Ngày cấp sau hôm nay là không thể có — thường là ngày hết hạn in ở mặt trước thẻ bị đọc nhầm → bỏ, để trống.
    today = datetime.now(timezone(timedelta(hours=7))).date()
    for key, value in list(values.items()):
        match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(value or "").strip()) if key.endswith("_IdIssueDate") else None
        if match:
            try:
                issued = date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
            except ValueError:
                continue
            if issued > today:
                values.pop(key)
    # Vai cha/mẹ mà reason.py dựng lại từ tờ khai được đánh dấu default — hồ sơ đang có hai tên
    # cho cùng một vai. Cờ phải chảy tiếp ra field UI để extension tô vàng cho cán bộ soát.
    default_names = {f.get("name") for f in fields if f.get("default")}
    context: str = (options or {}).get("_reasoning_context") or ""
    deceased_no_info = (options or {}).get(DECEASED_PARENT_NO_INFO_OPTION) is True
    out: list[dict] = []
    seen: set[str] = set()

    def add(name: str, value, default: bool = False) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        comp = _COMP_BY_NAME.get(name)
        if not comp:
            return
        field = {"name": name, "comp": comp, "value": value}
        if default:
            field["default"] = True
        out.append(field)
        seen.add(name)

    def clear(name: str) -> None:
        """Yêu cầu extension XÓA giá trị cổng đã điền sẵn ở ô ta không có dữ liệu."""
        if name in seen:
            return
        comp = _COMP_BY_NAME.get(name)
        if not comp:
            return
        out.append({"name": name, "comp": comp, "value": "", "clear": True})
        seen.add(name)

    for default in _STRUCTURAL_DEFAULTS:
        add(default["name"], default["value"])

    # I. Nguoi yeu cau.
    # Buoc 1 BAT BUOC: chot o tich "(5) Quan he voi nguoi duoc khai sinh" TRUOC khi dien nhan than —
    # bieu mau legacy dung lai ca khoi nguoi yeu cau moi lan doi o tich, dien ho ten/CCCD truoc se bi xoa.
    requester = _resolve_requester(values, context, options)
    quan_he = requester.get("quan_he")
    account_person = False
    add("QuanHe", quan_he, default=bool(requester.get("quan_he_default")))

    # Buoc 2: chi ghi de khoi nhan than khi da BIET CHAC nguoi yeu cau la ai — tu to khai, hoac tu
    # doi chieu nguoi dang nhap cong voi <con>. Khong xac dinh duoc thi giu nguyen du lieu cong da
    # dien san tu tai khoan VNeID, chi tick "Khac" o buoc 1.
    if requester.get("source") in _REQUESTER_OVERWRITE_SOURCES:
        if requester.get("ho_ten") or requester.get("so_dinh_danh"):
            account_person = _requester_is_portal_account(requester, options) or _requester_is_account_despite_ocr(
                requester, values, context, options
            )
            if account_person:
                requester = _with_account(requester, options)
            _unify_parent_requester(requester, values, quan_he, account_person, options)
            req_id = requester.get("so_dinh_danh")
            add("HoVaTenC", upper_person_name(requester.get("ho_ten")))
            add("SoDinhDanhC", req_id)
            add("SoGiayToDinhDanhC", req_id)
            if req_id:
                add(
                    "LoaiGiayToDinhDanhC",
                    _id_doc_type(req_id, requester.get("noi_cap")),
                    default=bool(requester.get("loai_giay_to_default")),
                )
            elif not account_person:
                add("LoaiGiayToDinhDanhC", _NO_ID_DOC_TYPE, default=True)
            # Người khác mà không có số dùng được thì ngày cấp, nơi cấp cũng bỏ (bị xóa bên dưới):
            # cụm giấy tờ không số chỉ là nửa tấm thẻ.
            if req_id or account_person:
                add("NgayCapDDC", requester.get("ngay_cap"))
                add("NoiCapDDC", requester.get("noi_cap"))

            # Đã ghi đè khối này bằng nhân thân người khác thì mọi ô còn lại của mục I vẫn đang
            # mang dữ liệu tài khoản đang đăng nhập → xóa, không để nửa người này nửa người kia.
            # (Không đọc được gì thì KHÔNG vào nhánh này: khối cổng điền vẫn là một người trọn vẹn.)
            if not account_person:
                for _name in _REQUESTER_IDENTITY_FIELDS:
                    clear(_name)

        req_area = requester.get("noi_cu_tru")
        if req_area:
            add("nycLoaiCuTru", "Thường trú")
            add("nycNoiCuTru", "1")
            add("nycNoiCuTru_TrongNuoc", req_area)
        else:
            add("nycLoaiCuTru", "Thường trú", default=True)
            add("nycNoiCuTru", "1", default=True)
            add("nycNoiCuTru_TrongNuoc", {"quocGia": "Việt Nam"}, default=True)

        # Dan toc nguoi yeu cau doc theo dung vai da tick. "Khac" la nguoi thu ba (anh/chi/em/uy quyen)
        # nen khong co nguon dan toc trong ho so -> de trong cho cong giu du lieu VNeID. Rieng nguoi
        # yeu cau doc tu to khai thu tuc khac ma trung the cua mot vai thi da co san dan toc vai do.
        if requester.get("dan_toc"):
            add("DanTocC", normalize_ethnic(requester.get("dan_toc")))
        for _name in _ETHNICITY_BY_TICK.get(quan_he, ()):
            if values.get(_name):
                add("DanTocC", normalize_ethnic(values.get(_name)))
                break

    # II. Nguoi duoc dang ky lai khai sinh.
    has_subject = any(name.startswith("Subject_") for name in values)
    if has_subject:
        # Người yêu cầu tự đi làm cho chính mình: mục I và mục II là MỘT người nên phải cùng một
        # họ tên đã được reason.py phân xử, không để mỗi mục mang một dòng OCR khác nhau.
        self_name = _self_full_name(context) if quan_he == "BanThan" else ""
        # Con chốt CCCD theo thế hệ (tờ khai lệch mọi CCCD) → tô vàng nhân thân cho cán bộ soát.
        ks_default = "Subject_FullName" in default_names
        subject = {
            "HoTen": self_name or values.get("Subject_FullName"),
            "NgaySinh": _subject_birth_date(values),
            "GioiTinh": values.get("Subject_Gender"),
            "DanToc": values.get("Subject_Ethnicity"),
        }
        # Tự đi làm cho chính mình và người yêu cầu đã khớp tài khoản → mục II cũng là chủ tài khoản,
        # lấy theo VNeID. Bản thân người con cũng phải khớp tài khoản: ô "Bản thân" OCR tích nhầm thì
        # không kéo người con thành chủ tài khoản.
        account = account_context(options) if account_person and quan_he == "BanThan" else {}
        if account and matches_account(account, subject["HoTen"], values.get("Subject_IdNumber"), subject["NgaySinh"]):
            changes = [
                {"muc": "II", "field": key, "cu": subject[key], "moi": account[key]}
                for key in subject if account.get(key) and account[key] != subject[key]
            ]
            subject.update({key: account[key] for key in subject if account.get(key)})
            if changes:
                mon.output("account_override", changes)
        add("HoTenKS", upper_person_name(subject["HoTen"]), ks_default)
        add("NgaySinhChon", subject["NgaySinh"], ks_default)
        add("GioiTinhKS", subject["GioiTinh"], ks_default)
        add("DanTocKS", normalize_ethnic(subject["DanToc"]),
            "Subject_Ethnicity" in default_names and subject["DanToc"] == values.get("Subject_Ethnicity"))
        add("QuocTichKS", _nationality(values.get("Subject_Nationality")))
        if values.get("Subject_BirthPlaceDomestic"):
            add("nksNoiSinh", "1")
            add("nksNoiSinh_TrongNuoc", _birth_place(values.get("Subject_BirthPlaceDomestic"),
                                                     (options or {}).get(OCR_TEXT_OPTION) or ""))
        if values.get("Subject_HometownDomestic"):
            add("nksQueQuan", "1")
            add("nksQueQuan_TrongNuoc", _normalize_domestic_area(values.get("Subject_HometownDomestic")))

    # III. Me. LUÔN ghi đè thông tin mẹ lên form ngay cả khi không có số CCCD, để xóa dữ liệu cũ
    # mà cổng có thể đã điền sẵn. Chỉ bỏ qua hoàn toàn khi KHÔNG có bất kỳ thông tin Mother_* nào.
    has_mother_info = any(key.startswith("Mother_") and values.get(key) for key in values)
    if has_mother_info:
        me_default = "Mother_FullName" in default_names
        me_residence = _resolve_residence(values, "Mother", context)
        if deceased_no_info and me_residence and _is_deceased_marker(me_residence):
            _clear_deceased_id_doc(clear, "Me")
        # Ghi đè họ tên mẹ, nếu có
        if values.get("Mother_FullName"):
            add("HoTenMeKS", upper_person_name(values.get("Mother_FullName")), me_default)
        # Ghi đè số định danh mẹ (nếu không có thì clear để xóa dữ liệu cũ)
        mother_id = values.get("Mother_IdNumber")
        if mother_id:
            # Số bù riêng từ tờ khai (hồ sơ không có CCCD của người này) cũng tô vàng.
            id_default = me_default or "Mother_IdNumber" in default_names
            add("SoDinhDanhMe", mother_id, id_default)
            add("SoGiayToDinhDanhMe", mother_id, id_default)
            add("LoaiGiayToDinhDanhMe", _id_doc_type(mother_id, _issuer_or_default(values, "Mother")), id_default)
        else:
            # Không có số CCCD mẹ -> clear ô số để xóa dữ liệu cổng điền sẵn; loại giấy tờ bắt buộc chọn.
            clear("SoDinhDanhMe")
            clear("SoGiayToDinhDanhMe")
            add("LoaiGiayToDinhDanhMe", _NO_ID_DOC_TYPE, default=True)
        # Các thông tin khác của mẹ
        add("NgayCapDDMe", values.get("Mother_IdIssueDate"), me_default)
        add("NoiCapDDMe", _issuer_or_default(values, "Mother"), me_default)
        # Năm sinh tờ khai lệch thế hệ với con nhưng vẫn giữ vai theo tờ khai → tô vàng riêng ô này.
        add("NamSinhMeKS", values.get("Mother_BirthDateOrYear"), me_default or "Mother_BirthDateOrYear" in default_names)
        add("DanTocMeKS", normalize_ethnic(values.get("Mother_Ethnicity")), me_default or "Mother_Ethnicity" in default_names)
        add("QuocTichMeKS", _nationality(values.get("Mother_Nationality")), me_default)
        _add_residence(add, "Me", me_residence, me_default, deceased_no_info)

    # IV. Cha. LUÔN ghi đè thông tin cha lên form ngay cả khi không có số CCCD, để xóa dữ liệu cũ
    # mà cổng có thể đã điền sẵn. Chỉ bỏ qua hoàn toàn khi KHÔNG có bất kỳ thông tin Father_* nào.
    has_father_info = any(key.startswith("Father_") and values.get(key) for key in values)
    if has_father_info:
        cha_default = "Father_FullName" in default_names
        cha_residence = _resolve_residence(values, "Father", context)
        if deceased_no_info and cha_residence and _is_deceased_marker(cha_residence):
            _clear_deceased_id_doc(clear, "Cha")
        # Ghi đè họ tên cha, nếu có
        if values.get("Father_FullName"):
            add("HoTenChaKS", upper_person_name(values.get("Father_FullName")), cha_default)
        # Ghi đè số định danh cha (nếu không có thì clear để xóa dữ liệu cũ)
        father_id = values.get("Father_IdNumber")
        if father_id:
            # Số bù riêng từ tờ khai (hồ sơ không có CCCD của người này) cũng tô vàng.
            id_default = cha_default or "Father_IdNumber" in default_names
            add("SoDinhDanhCha", father_id, id_default)
            add("SoGiayToDinhDanhCha", father_id, id_default)
            add("LoaiGiayToDinhDanhCha", _id_doc_type(father_id, _issuer_or_default(values, "Father")), id_default)
        else:
            # Không có số CCCD cha -> clear ô số để xóa dữ liệu cổng điền sẵn; loại giấy tờ bắt buộc chọn.
            clear("SoDinhDanhCha")
            clear("SoGiayToDinhDanhCha")
            add("LoaiGiayToDinhDanhCha", _NO_ID_DOC_TYPE, default=True)
        # Các thông tin khác của cha
        add("NgayCapDDCha", values.get("Father_IdIssueDate"), cha_default)
        add("NoiCapDDCha", _issuer_or_default(values, "Father"), cha_default)
        add("NamSinhChaKS", values.get("Father_BirthDateOrYear"), cha_default or "Father_BirthDateOrYear" in default_names)
        add("DanTocChaKS", normalize_ethnic(values.get("Father_Ethnicity")), cha_default or "Father_Ethnicity" in default_names)
        add("QuocTichChaKS", _nationality(values.get("Father_Nationality")), cha_default)
        _add_residence(add, "Cha", cha_residence, cha_default, deceased_no_info)
    elif has_subject:
        # Hồ sơ đọc được nhưng KHÔNG có thông tin cha: xoá trắng khối cha để không sót dữ liệu cổng
        # đã điền sẵn. Radio/ô địa chỉ extension không xoá được nên không gửi.
        for _name in _FATHER_CLEARABLE_FIELDS:
            clear(_name)

    # Loại khai sinh theo cha/mẹ đã xác định. Chỉ dựa vào tên/số định danh: field lẻ như quốc tịch
    # không đủ để coi là có người đó. Thiếu cả hai thì nhiều khả năng là OCR hỏng → giữ mặc định.
    has_father = bool(values.get("Father_FullName") or values.get("Father_IdNumber"))
    has_mother = bool(values.get("Mother_FullName") or values.get("Mother_IdNumber"))
    birth_type = None
    if has_mother and not has_father:
        birth_type = _BIRTH_TYPE_NO_FATHER
    elif has_father and not has_mother:
        birth_type = _BIRTH_TYPE_NO_MOTHER
    if birth_type:
        for field in out:
            if field["name"] == "nksLoaiKhaiSinh":
                field["value"] = birth_type

    # Thong tin dang ky truoc day.
    agency_province, agency_commune, agency_guessed = _previous_registration_agency(values)
    add("coQuanDKTruocDay_filter", agency_province)
    # Ô Xã/Phường nạp option theo tỉnh -> phải đứng SAU ô tỉnh. Tên suy ra từ phép dò gần đúng
    # là phỏng đoán, không phải chữ đọc được -> đánh dấu default để extension tô vàng.
    add("coQuanDKTruocDay", agency_commune, agency_guessed)
    add("soDKTruocDay", _previous_registration_number(values))
    add("quyenSoDKTruocDay", values.get("PreviousRegistration_BookNumber"))
    add("ngayDKTruocDay", values.get("PreviousRegistration_Date"))

    # Chi dien yeu cau ban sao khi to khai co khai bao that.
    if _is_birth_reregistration_declaration(values.get("CopyRequest_SourceDocumentTitle")):
        copy = _copy_value(values.get("CopyRequest_WantsCopy"))
        if copy:
            add("CapBanSao", copy)
            if copy == "Có":
                add("SoLuong", _copy_quantity(values.get("CopyRequest_Quantity")))

    return out
