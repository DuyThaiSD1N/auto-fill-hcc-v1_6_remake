"""Dịch dữ kiện đã trích sang câu hỏi SurveyJS của tờ khai cấp Giấy XNTTHN (Cổng DVC quốc gia mới).

Giá trị nào không khớp được danh mục / định dạng của cổng thì BỎ TRỐNG cho cán bộ, không gửi giá trị cổng sẽ báo
lỗi validate.
"""

import re
import unicodedata

from app.pipelines._shared.area_remap import accent_only_ward, is_current_area, remap_area
from app.pipelines._shared.cccd import mrz_records
from app.pipelines._shared.compact_agent.issuer import (
    default_issuer,
    id_doc_type,
    issuer_by_issue_date,
    normalize_issuer,
    short_issuer,
)
from app.pipelines._shared.ethnic_normalize import co_ho_local_group, normalize_ethnic
from app.pipelines._shared.formatting import upper_person_name
from app.pipelines._shared.nationality import normalize_nationality
from app.pipelines._shared.tai_khoan import account_context, date_key, matches_account

from .reason import _is_death_doc, labeled_value, section
from .schema import GIOI_TINH, LOAI_CU_TRU, LOAI_GIAY_TO, MUC_DICH, NOI_CU_TRU, QUAN_HE, TINH_TRANG, UI_COMP_BY_NAME

_DATE_RE = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})\b")
_HCM_PROVINCE_KEYS = {"hochiminh", "tphochiminh", "thanhphohochiminh", "tphcm", "hcm"}
_ADDRESS_PART_RE = re.compile(r"[,;\n]|\s[-–]\s")

# Mã option tình trạng hôn nhân của cổng mới (khác eForm cũ: 1 = chưa đăng ký, 2 = đang có vợ/chồng).
_NEVER_MARRIED, _MARRIED, _DIVORCED, _WIDOWED, _PERIOD_MARRIED, _OTHER = "1", "2", "3", "4", "5", "6"
_STATUS_BY_KEY = {
    "chua_ket_hon": _NEVER_MARRIED, "co_vo_chong": _MARRIED, "ly_hon": _DIVORCED, "goa": _WIDOWED,
    "khoang_thoi_gian": _PERIOD_MARRIED, "khac": _OTHER,
}
# "hiện tại" là chữ chốt: nhãn ly hôn/góa cũng có cụm "đã có vợ/chồng" nhưng nói về QUÁ KHỨ.
_NOW_MARRIED_MARKERS = (
    "hien tai dang co", "hien tai co vo", "hien tai co chong", "hien tai da ket hon",
    "hien nay dang co", "hien nay co vo", "hien nay co chong", "hien nay da ket hon",
    "dang co vo", "dang co chong",
)
_WIDOW_MARKERS = ("da chet", "da qua doi", "da mat", "goa")
_NEVER_MARRIED_MARKERS = ("chua dang ky ket hon", "chua ket hon", "chua co vo", "chua co chong", "doc than")
_SELF_RELATIONS = {"ban than", "tu khai", "chinh minh"}
# Nhãn của dòng mục đích trên Giấy XNTTHN cũ ("Giấy này được sử dụng để: ...") đôi khi bị chép cùng nội dung.
_PURPOSE_LABEL_RE = re.compile(r"^\s*gi[aấ]y\s+(?:n[aà]y\s+)?(?:đ|d)ược\s+s[uử]\s+d[uụ]ng\s+(?:đ|d)[eể]\s*:\s*", re.IGNORECASE)
_PURPOSE_BY_KEY = {"ket_hon_co_quan_dai_dien": "1", "ket_hon_nuoc_ngoai": "2", "khac": "3"}


def _fold(value) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text.replace("Đ", "D").replace("đ", "d")).strip().lower()


# Cấu hình theo tài khoản: các đơn vị dưới đây điền SỐ ĐĂNG KÝ GỐC của giấy khai tử kể cả khi người dân nộp bản sao
# trích lục (nơi khác: bản sao → số -BS ở đầu bản sao). Mapper không biết tài khoản nên router (Auto Fill) và
# pipeline_runner (Handfree) gọi with_account_process_options để server tự đặt cờ; cờ luôn bị ghi đè theo tài khoản.
PROCEDURE_KEY = "xac-nhan-tinh-trang-hon-nhan"
DEATH_ORIGINAL_NUMBER_OPTION = "deathOriginalNumber"
_DEATH_ORIGINAL_NUMBER_WARDS = (
    ("quang ngai", "binh son"),
    ("quang tri", "dong thuan"),
)
# Phường Tây Nha Trang, Phường Nha Trang: hồ sơ "Hiện tại đang có vợ/chồng" chọn option "Từ ngày… đến ngày… chưa đăng ký kết hôn với ai;
# hiện tại đang có vợ/chồng" và điền vợ/chồng + giấy chứng nhận kết hôn vào vùng của option đó. Mốc thời gian chỉ lấy từ
# tờ khai; tờ khai không ghi thì để trống cho cán bộ nhập (ô tô đỏ + cảnh báo).
MARRIED_AS_PERIOD_OPTION = "marriedAsPeriod"
_MARRIED_AS_PERIOD_WARDS = (
    ("khanh hoa", "tay nha trang"),
    ("khanh hoa", "nha trang"),
)
_WARD_PREFIXES = ("xa ", "phuong ", "thi tran ", "dac khu ")


def _account_in(user: dict | None, wards: tuple[tuple[str, str], ...]) -> bool:
    """Tỉnh tài khoản chứa tên tỉnh và tên phường/xã (bỏ dấu, bỏ "Xã"/"Phường") khớp ĐÚNG một dòng bảng."""
    if not user:
        return False
    tinh, xa = _fold(user.get("tinh")), _fold(user.get("xa"))
    for prefix in _WARD_PREFIXES:
        if xa.startswith(prefix):
            xa = xa[len(prefix):].strip()
            break
    return any(province in tinh and xa == ward for province, ward in wards)


def with_account_process_options(options: dict | None, user: dict | None, procedure: str) -> dict:
    """Bản sao options với cờ theo tài khoản do server quyết (bản sao trích lục khai tử vẫn lấy số gốc; Tây Nha Trang
    khai đang có vợ/chồng theo option khoảng thời gian)."""
    result = dict(options or {})
    result.pop(DEATH_ORIGINAL_NUMBER_OPTION, None)
    result.pop(MARRIED_AS_PERIOD_OPTION, None)
    if procedure != PROCEDURE_KEY:
        return result
    if _account_in(user, _DEATH_ORIGINAL_NUMBER_WARDS):
        result[DEATH_ORIGINAL_NUMBER_OPTION] = True
    if _account_in(user, _MARRIED_AS_PERIOD_WARDS):
        result[MARRIED_AS_PERIOD_OPTION] = True
    return result


def death_original_number(options: dict | None) -> bool:
    return bool((options or {}).get(DEATH_ORIGINAL_NUMBER_OPTION))


def married_as_period(options: dict | None) -> bool:
    return bool((options or {}).get(MARRIED_AS_PERIOD_OPTION))


def _compact(value) -> str:
    return re.sub(r"[^a-z0-9]", "", _fold(value))


def _digits(value) -> str:
    return re.sub(r"\D", "", str(value or ""))


def _snap(table: dict, label) -> tuple[str, str] | None:
    """(code, nhãn danh mục) khớp đúng nhãn; không khớp chắc thì None."""
    key = _compact(label)
    if not key:
        return None
    return next(((code, text) for code, text in table.items() if _compact(text) == key), None)


def _full_date(value) -> str:
    match = _DATE_RE.search(str(value or ""))
    if not match:
        return ""
    day, month, year = match.groups()
    return f"{int(day):02d}/{int(month):02d}/{year}"


# Mặt sau thẻ căn cước: ngày cấp in ở dòng "Ngày, tháng, năm / Date, month, year" (CCCD gắn chip) hoặc "Ngày, tháng,
# năm cấp / Date of issue" (căn cước 2024), không có chữ "ngày cấp" nên LLM hay bỏ sót. Ngày có thể rơi xuống dòng
# dưới nhãn. Bỏ dòng ngày sinh / hết hạn.
_OCR_FILE_SPLIT = re.compile(r"^=====.*=====\s*$", re.MULTILINE)
_CARD_ISSUE_LABEL = ("ngay, thang, nam", "ngay thang nam", "ngay cap", "date of issue", "date, month, year")
_CARD_ISSUE_SKIP = ("sinh", "birth", "het han", "expiry", "co gia tri")


def _card_back_issue_date(ocr_text, number: str) -> str:
    """Ngày cấp trên mặt sau thẻ của ĐÚNG người: chỉ đọc tệp có dòng MRZ mang số định danh đó."""
    if len(number) != 12 or not ocr_text:
        return ""
    for segment in _OCR_FILE_SPLIT.split(unicodedata.normalize("NFC", str(ocr_text))):
        if not any(record.get("id") == number for record in mrz_records(segment)):
            continue
        lines = segment.splitlines()
        for index, line in enumerate(lines):
            folded = _fold(line)
            if not any(label in folded for label in _CARD_ISSUE_LABEL) or any(s in folded for s in _CARD_ISSUE_SKIP):
                continue
            for candidate in (line, *lines[index + 1:index + 2]):
                date = _full_date(candidate)
                if date:
                    return date
    return ""


def _iso(ddmmyyyy: str) -> str:
    day, month, year = ddmmyyyy.split("/")
    return f"{year}-{month}-{day}"


def _id_doc_type_with_number(number, hint, issuer: str = "") -> str:
    # Căn cước/CCCD luôn 12 chữ số → số 9 chữ số chỉ có thể là CMND cũ (trừ khi giấy ghi rõ hộ chiếu).
    if len(_digits(number)) == 9 and "chieu" not in _fold(hint):
        return "Chứng minh nhân dân"
    return id_doc_type(hint or "Căn cước", issuer)


def _selectable(area: dict) -> bool:
    ward = str(area.get("xa") or "")
    return bool(ward) and is_current_area(str(area.get("tinh") or ""), ward)


def _ward_after_read_name(area: dict, remapped: dict, ocr_text: str) -> dict | None:
    """LLM lấy thôn/khu làm xã: thẻ CCCD in nơi thường trú hai dòng ("...: Khu A" / "Xã B, Huyện C, Tỉnh D") nên
    dòng đầu bị đọc thành xã. Tìm tên đã đọc trên giấy, cụm ĐẦU TIÊN ngay sau nó remap ra xã hiện hành cùng tỉnh
    là xã thật; tên đã đọc lùi về địa chỉ chi tiết."""
    name = _fold(area.get("xa"))
    if not name or not ocr_text:
        return None
    word = re.compile(rf"(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])")
    lines = ocr_text.splitlines()
    for i, line in enumerate(lines):
        if not word.search(_fold(line)):
            continue
        parts = [p.strip() for p in _ADDRESS_PART_RE.split("\n".join(lines[i:i + 2]))]
        start = next((j for j, part in enumerate(parts) if word.search(_fold(part))), None)
        if start is None:
            continue
        for part in parts[start + 1:start + 4]:
            if not part:
                continue
            found = remap_area({**area, "xa": part, "diaChi": ""})
            if not isinstance(found, dict) or not _selectable(found):
                continue
            if remapped.get("tinh") and _fold(found.get("tinh")) != _fold(remapped.get("tinh")):
                continue
            detail = str(area.get("diaChi") or "").strip()
            return {**found, "diaChi": f"{detail}, {area['xa']}" if detail else area["xa"]}
    return None


def _area(value, ocr_text: str = ""):
    if not isinstance(value, dict):
        return None
    province = str(value.get("tinh") or "").strip()
    if re.sub(r"[^a-z0-9]+", "", _fold(province)) in _HCM_PROVINCE_KEYS:
        province = "Thành phố Hồ Chí Minh"
    area = {
        "quocGia": value.get("quocGia") or "Việt Nam",
        "tinh": province,
        "xa": str(value.get("xa") or "").strip(),
        "diaChi": str(value.get("diaChi") or "").strip(),
    }
    if not area["tinh"] and not area["xa"] and not area["diaChi"]:
        return None
    if _fold(area["quocGia"]) not in ("viet nam", "vn"):
        return area
    huyen = str(value.get("huyen") or "").strip()
    remapped = remap_area({**area, "huyen": huyen} if huyen else dict(area))
    if not isinstance(remapped, dict):
        return area
    if area["xa"] and not _selectable(remapped):
        # Tên xã chỉ lệch dấu thanh với một xã hiện hành của tỉnh (OCR chữ viết tay đọc nhầm dấu) → xã đó.
        ward = accent_only_ward(str(remapped.get("tinh") or ""), str(remapped.get("xa") or ""))
        if ward:
            return {**remapped, "xa": ward}
        recovered = _ward_after_read_name(area, remapped, ocr_text)
        if recovered:
            return recovered
    # Xã không chọn được trên cổng (kể cả thôn/xóm remap đã đẩy về địa chỉ chi tiết): extension để trống mà không báo.
    # Bỏ trống xã, giữ tên đã đọc ở cuối địa chỉ chi tiết, đánh dấu để tô viền vàng.
    ward = str(remapped.get("xa") or "")
    if area["xa"] and not _selectable(remapped):
        detail = str(remapped.get("diaChi") or "").strip()
        if ward and _fold(ward) not in _fold(detail):
            detail = f"{detail}, {ward}" if detail else ward
        remapped = {**remapped, "xa": "", "diaChi": detail, "_xaChuaChon": True}
    return remapped


def _submitter_phone(value, context: str) -> str:
    """Số điện thoại người nộp đọc từ giấy: chỉ khi người nộp có trong hồ sơ và số đúng dạng di động/cố định VN."""
    if _fold(labeled_value(section(context, "nguoi_nop"), "Có trong hồ sơ")) != "co":
        return ""
    digits = _digits(value)
    if digits.startswith("84") and len(digits) in (11, 12):
        digits = "0" + digits[2:]
    return digits if re.fullmatch(r"0\d{9,10}", digits) else ""


def _relation(values: dict, context: str, options: dict | None) -> tuple[str, str, bool, str]:
    """(mã quan hệ, chữ quan hệ khác, suy đoán, cảnh báo). Kết luận của bước phân vai → đối chiếu tài khoản."""
    reasoned = labeled_value(section(context, "quan_he"), "Kết luận")
    account = account_context(options)
    subject = (values.get("NguoiDuocCap_HoTen"), values.get("NguoiDuocCap_SoDinhDanh"), values.get("NguoiDuocCap_NgaySinh"))
    # None = không đủ dữ kiện đối chiếu (cổng không truyền tài khoản / không đọc được người được cấp).
    is_account = matches_account(account, *subject) if (
        (account.get("HoTen") or account.get("SoDinhDanh")) and (subject[0] or subject[1])) else None
    # Cùng đúng 12 chữ số định danh là cùng một người, kể cả khi OCR đọc lệch họ ("Phan" / "Phạm").
    account_id = _digits(account.get("SoDinhDanh"))
    if len(account_id) == 12 and account_id == _digits(subject[1]):
        is_account = True
    other_warning = "Người nộp khác người được cấp — cán bộ ghi mối quan hệ khác."
    if reasoned and _fold(reasoned) not in _SELF_RELATIONS:
        return "2", reasoned, False, ""
    if reasoned and is_account is not False:
        return "1", "", False, ""
    # Tài khoản đăng nhập rõ ràng là người khác: "Tự khai" trên tờ khai là của người yêu cầu, không phải người nộp.
    if is_account is False:
        return "2", "", True, other_warning
    if is_account:
        return "1", "", True, ""
    return "", "", False, "Chưa xác định được quan hệ của người nộp với người được cấp — cán bộ chọn ô Quan hệ."


def _status_code(value) -> str | None:
    """Mã chữ LLM trả → mã option; LLM lỡ trả chữ thì nhận theo từ khoá. Thứ tự từ khoá không đảo: nhãn ly hôn/góa
    cũng kết thúc bằng "chưa đăng ký kết hôn", còn "đã ly hôn RỒI CƯỚI LẠI" phải ra đang có vợ/chồng."""
    folded = _fold(value)
    if not folded:
        return None
    code = _STATUS_BY_KEY.get(folded.strip(" \"'."))
    if code:
        return code
    now_married = any(marker in folded for marker in _NOW_MARRIED_MARKERS)
    if now_married and "tu ngay" in folded and "den" in folded:
        return _PERIOD_MARRIED
    if now_married:
        return _MARRIED
    if "ly hon" in folded:
        return _DIVORCED
    if any(marker in folded for marker in _WIDOW_MARKERS):
        return _WIDOWED
    if any(marker in folded for marker in _NEVER_MARRIED_MARKERS):
        return _NEVER_MARRIED
    return None


_OCR_DOC_HEADER_RE = re.compile(r"^===== .* =====$", re.MULTILINE)
_DEATH_TITLE_RE = re.compile(r"TRÍCH LỤC KHAI TỬ|GIẤY CHỨNG TỬ|GIẤY BÁO TỬ", re.IGNORECASE)
_DEATH_NUMBER_RE = re.compile(r"\bSố\s*[:.]\s*(\d[\w/\-.]*\w)", re.IGNORECASE)
_WORD_DATE_RE = re.compile(r"ngay\s*(\d{1,2})\s*thang\s*(\d{1,2})\s*nam\s*(\d{4})")
_DEATH_NAME_RE = re.compile(r"^\s*Họ(?:,| và)?\s*(?:chữ đệm,?\s*)?(?:và\s*)?tên\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
_DEATH_GENDER_RE = re.compile(r"gioi tinh\s*:\s*(nam|nu)\b")
_AGENCY_RE = re.compile(r"^\s*(?:UBND|[ỦU]Y BAN NHÂN DÂN)\s+(.+)$", re.IGNORECASE | re.MULTILINE)
_AGENCY_TAIL_RE = re.compile(r"\s+(?:CỘNG H[ÒO]A|CỘNG HOÀ|Độc lập)\b.*$", re.IGNORECASE)
_UNIT_WORDS = ("Xã", "Phường", "Thị Trấn", "Đặc Khu", "Quận", "Huyện", "Thị Xã", "Thành Phố", "Tỉnh")


def _death_agency(header: str) -> str:
    match = _AGENCY_RE.search(header)
    if not match:
        return ""
    rest = _AGENCY_TAIL_RE.sub("", match.group(1)).strip(" .,")
    if not rest:
        return ""
    rest = rest.title() if rest.isupper() else rest
    for unit in _UNIT_WORDS:
        if rest.startswith(unit + " "):
            rest = unit.lower() + rest[len(unit):]
            break
    return f"Ủy ban nhân dân {rest}"


_DEATH_REGISTRATION_RE = re.compile(
    r"Đã (?:được )?đăng ký khai tử tại\s*:?\s*(?:\(\d+\)\s*:?\s*)?(?P<agency>[^\n]*?(?:\n(?!\s*(?:Cấp\s+)?Số\b)[^\n]*?)?)[\s.,]*"
    r"(?:\bCấp\s+)?\bSố\s*:?\s*(?P<number>\d[\w/\-]*)(?P<tail>[^\n]*)", re.IGNORECASE)


# Trích lục lập từ cơ sở dữ liệu hộ tịch điện tử: "Nơi ghi: <cơ quan>, Sổ đăng ký khai tử, quyển số <Q>, số <N>, ngày <D>".
_DEATH_REGISTER_BOOK_RE = re.compile(
    r"Nơi ghi\s*:\s*(?P<agency>[^\n]*?)[\s.,]*Sổ đăng ký khai tử(?P<middle>[^\n]*?)(?<!quyển )\bsố\s*:?\s*"
    r"(?P<number>\d[\w/\-]*)(?P<tail>[^\n]*)", re.IGNORECASE)


def _death_registration(text: str) -> dict:
    """Số / ngày / cơ quan của lần đăng ký khai tử, ở dòng thân "Đã (được) đăng ký khai tử tại: <cơ quan> Số: <N>
    ngày <D>" của trích lục khai tử. Field nào dòng không ghi thì không trả."""
    match = _DEATH_REGISTRATION_RE.search(text) or _DEATH_REGISTER_BOOK_RE.search(text)
    if not match:
        return {}
    date = _WORD_DATE_RE.search(_fold(match.group("tail")))
    agency = re.sub(r"^(?:UBND|[ỦU]Y BAN NHÂN DÂN)\b", "Ủy ban nhân dân", " ".join(match.group("agency").split()).strip(" .,;"),
                    flags=re.IGNORECASE)
    found = {"DeathCert_Number": match.group("number"),
             "DeathCert_Date": "/".join(date.groups()) if date else _full_date(match.group("tail")),
             "DeathCert_Agency": agency}
    return {key: value for key, value in found.items() if value}


# Dòng riêng "(BẢN SAO)" của bản sao trích lục; không bắt dấu "sao y / chứng thực bản sao đúng với bản chính" (bản chụp
# của bản chính vẫn mang số gốc).
_COPY_LINE_RE = re.compile(r"^\W*bản\s+sao\W*$", re.IGNORECASE | re.MULTILINE)


def is_death_copy(text: str) -> bool:
    """Giấy khai tử là BẢN SAO trích lục: số đầu trang có hậu tố "BS" ("<N>/TLKT-BS") hoặc có dòng "(BẢN SAO)". Cổng
    nhận số của đúng tờ người dân nộp: bản sao thì số / ngày / cơ quan ở đầu bản sao, bản chính thì số đăng ký gốc."""
    title = _DEATH_TITLE_RE.search(text)
    header = text[:title.start()] if title else "\n".join(text.splitlines()[:6])
    number = _DEATH_NUMBER_RE.search(header)
    return bool(number and re.search(r"[-/]\s*BS$", number.group(1), re.IGNORECASE)) or bool(_COPY_LINE_RE.search(text))


def _document_number(value) -> str:
    """Số của một giấy phải có chữ số và không phải một ngày tháng: giấy không ghi số thì model đôi khi chép cơ quan
    cấp hoặc ngày cấp vào field số."""
    text = " ".join(str(value or "").split())
    return "" if not re.search(r"\d", text) or _DATE_RE.fullmatch(text) else text


def _death_cert_from_ocr(ocr_text: str, values: dict, original_number: bool = False) -> dict:
    """LLM bỏ sót giấy khai tử khi giấy không ghi người chết là vợ/chồng (hồ sơ chỉ CCCD + trích lục khai tử): đọc
    số / ngày / cơ quan của giấy khai tử của người KHÁC người được cấp — theo dòng đăng ký khai tử ở thân giấy, field
    nào dòng đó không ghi thì theo ĐẦU giấy; giấy là BẢN SAO trích lục thì ngược lại: đầu bản sao trước, dòng đăng ký
    bù field thiếu (``original_number``: cờ đơn vị lấy số gốc kể cả bản sao). Người chết cùng giới với người được cấp
    thì không phải vợ/chồng → bỏ."""
    subject_name = _fold(values.get("NguoiDuocCap_HoTen"))
    subject_gender = _fold(values.get("NguoiDuocCap_GioiTinh"))
    for text in _OCR_DOC_HEADER_RE.split(ocr_text or ""):
        document = {"text": text}
        if not text.strip() or not _is_death_doc(document):
            continue
        folded = _fold(text)
        name = _DEATH_NAME_RE.search(text)
        if subject_name and name and subject_name in _fold(name.group(1)):
            continue
        gender = _DEATH_GENDER_RE.search(folded)
        if gender and subject_gender in ("nam", "nu") and gender.group(1) == subject_gender:
            continue
        # Tiêu đề giấy chia phần đầu (số, địa danh + ngày, cơ quan cấp) với phần thân (ngày chết, số đăng ký gốc).
        title = _DEATH_TITLE_RE.search(text)
        header = text[:title.start()] if title else "\n".join(text.splitlines()[:6])
        number = _DEATH_NUMBER_RE.search(header)
        date = _WORD_DATE_RE.search(_fold(header))
        found = {
            "DeathCert_Number": number.group(1) if number else "",
            "DeathCert_Date": "/".join(date.groups()) if date else _full_date(header),
            "DeathCert_Agency": _death_agency(header),
        }
        registration = _death_registration(text)
        found = ({**registration, **{key: value for key, value in found.items() if value}} if is_death_copy(text) and not original_number
                 else {**found, **registration})
        if found["DeathCert_Number"] or found["DeathCert_Date"]:
            return found
    return {}


def _marital_status(values: dict) -> str | None:
    """Chốt mã option tình trạng hôn nhân từ mã tờ khai + giấy tờ ly hôn / khai tử / kết hôn."""
    divorce = [values.get(f"BanAn_{k}") or values.get(f"DivorceDecision_{k}") for k in ("Number", "Date", "Agency")]
    death = [values.get(f"DeathCert_{k}") for k in ("Number", "Date", "Agency")]
    marriage = [values.get(f"Marriage_{k}") for k in ("SpouseName", "Number", "Date", "Agency")]
    declared = _status_code(values.get("TinhTrangHonNhan"))
    has_divorce, has_death, has_marriage = any(divorce), any(death), any(marriage)
    prior_end = [key for key in (date_key(_full_date(divorce[1])), date_key(_full_date(death[1]))) if key]
    married_key = date_key(_full_date(marriage[2]))
    # Giấy kết hôn hiện tại đăng ký SAU mốc ly hôn/khai tử của cuộc hôn nhân trước → đã kết hôn lại.
    remarried = bool(has_marriage and married_key and prior_end and married_key > max(prior_end))

    if values.get("Period_TuNgay") and values.get("Period_DenNgay") and has_marriage:
        # Xin xác nhận chưa ĐKKH trong khoảng đã qua mà nay đã có vợ/chồng: option riêng, chọn "đang có vợ/chồng" là
        # mất khoảng thời gian người dân cần xác nhận.
        return _PERIOD_MARRIED
    if remarried and not declared:
        return _MARRIED
    if declared == _PERIOD_MARRIED and not has_marriage:
        # Option "khoảng thời gian" chỉ dành cho người NAY đã có vợ/chồng (cổng bắt nhập vợ/chồng + giấy kết hôn):
        # không có dấu vết hôn nhân hiện tại thì khoảng thời gian xin xác nhận là của người vẫn chưa kết hôn.
        declared = _DIVORCED if has_divorce else _WIDOWED if has_death else _NEVER_MARRIED
    if declared == _NEVER_MARRIED and (has_death or has_divorce):
        # "Chưa đăng ký kết hôn" là đuôi chung của ly hôn/góa: có giấy tờ thì mã cụ thể hơn mới đúng.
        return _WIDOWED if has_death else _DIVORCED
    if declared == _OTHER and has_death != has_divorce and not has_marriage:
        # Lượt trích không xếp được loại nhưng hồ sơ có đúng một loại giấy chấm dứt hôn nhân → theo giấy đó.
        return _WIDOWED if has_death else _DIVORCED
    if declared == _DIVORCED and has_death and not has_divorce and not has_marriage:
        # Nguồn tình trạng không có tờ khai mà là ô gộp "Đã ly hôn hoặc góa vợ/chồng" của phiếu tra CSDL dân cư, model lấy
        # chữ đầu "ly hôn"; hồ sơ chỉ có giấy khai tử của vợ/chồng, không có bản án / quyết định ly hôn → góa.
        return _WIDOWED
    if declared:
        return declared
    if has_death:
        return _WIDOWED
    if has_divorce:
        return _DIVORCED
    # Hồ sơ không có tờ khai (chỉ CCCD + phiếu tra CSDL dân cư) vẫn đọc được tên vợ/chồng hiện tại.
    if marriage[0] or (marriage[1] and marriage[2]):
        return _MARRIED
    return None


def _account_subject_values(values: dict, options: dict | None) -> dict:
    """Các field người được cấp lấy theo tài khoản khi người nộp là chính họ; khóa nào tài khoản không gửi thì bỏ qua
    (bản extension cũ chỉ gửi họ tên + số định danh)."""
    account = account_context(options)
    out = {f"NguoiDuocCap_{key}": account[key] for key in ("NgaySinh", "GioiTinh", "DanToc", "NgayCap", "NoiCap")
           if account.get(key)}
    name = str(account.get("HoTen") or "").strip()
    # Tài khoản lưu tên không dấu thì không đè lên tên có dấu đọc từ giấy.
    if name and not (name.isascii() and not str(values.get("NguoiDuocCap_HoTen") or "x").isascii()):
        out["NguoiDuocCap_HoTen"] = name
    number = _digits(account.get("SoDinhDanh"))
    if len(number) == 12:
        out["NguoiDuocCap_SoDinhDanh"] = out["NguoiDuocCap_SoGiayTo"] = number
    residence = account.get("NoiCuTru")
    if isinstance(residence, dict) and residence.get("tinh") and residence.get("xa"):
        out["NguoiDuocCap_NoiCuTru"] = {"quocGia": "Việt Nam", **residence}
    return out


def _court_code(value) -> str:
    """Số quyết định / bản án của toà: ký hiệu viết bằng chữ Đ ("QĐST-HNGĐ") mà OCR hay đọc thành D; bỏ khoảng trắng
    quanh dấu gạch chéo."""
    text = re.sub(r"\s*/\s*", "/", " ".join(str(value or "").split()))
    return re.sub(r"(?<![A-Za-zĐđ])QD(?=[A-Z/\-]|$)|HNGD(?![A-Za-z])|HN-GD",
                  lambda match: match.group(0).replace("D", "Đ"), text)


# Ngày đứng ngay sau các cụm này là ngày của một việc KHÁC mà quyết định / bản án ly hôn dẫn chiếu (biên bản hoà giải,
# thụ lý vụ án, biên lai tạm ứng án phí, đơn), không phải ngày ban hành văn bản.
_REFERENCED_EVENT_MARKERS = ("bien ban", "hoa giai", "thu ly", "bien lai", "don yeu cau", "don xin", "don khoi kien")
_REFERENCE_WINDOW = 80


def _ban_an_date_is_reference(ocr_text, value) -> bool:
    """``BanAn_Date`` chỉ khớp ngày của việc được dẫn chiếu trong văn bản Tòa án (OCR mất dòng "<địa danh>, ngày ..."
    ở đầu quyết định công nhận thuận tình ly hôn, model lấy ngày "biên bản ... hoà giải thành ngày ..."). Mỗi lần ngày đó xuất hiện trên OCR, xét đoạn chữ ngay trước nó trong cùng dòng (từ ngày đứng trước,
    tối đa ``_REFERENCE_WINDOW`` ký tự): còn một lần không đứng sau cụm dẫn chiếu, hoặc ngày không có trên OCR → giữ."""
    target = _full_date(value)
    if not target:
        return False
    seen = False
    for raw_line in str(ocr_text or "").splitlines():
        line = _fold(raw_line)
        dates = [(m.start(), m.end(), _full_date(m.group(0))) for m in _DATE_RE.finditer(line)]
        dates += [(m.start(), m.end(), _full_date("/".join(m.groups()))) for m in _WORD_DATE_RE.finditer(line)]
        dates.sort()
        previous_end = 0
        for start, end, found in dates:
            if found == target:
                seen = True
                before = line[max(previous_end, start - _REFERENCE_WINDOW):start]
                if not any(marker in before for marker in _REFERENCED_EVENT_MARKERS):
                    return False
            previous_end = end
    return seen


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = {f.get("name"): f.get("value") for f in fields or [] if isinstance(f, dict)}
    options = options or {}
    context = str(options.get("_reasoning_context") or "")
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()

    def add(name: str, value, *, code: str | None = None, default: bool = False) -> dict | None:
        if name in seen or value in (None, "", {}, []):
            return None
        field = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": value}
        if code:
            field["code"] = code
        if default:
            field["default"] = True  # extension tô viền vàng: giá trị không đọc từ giấy tờ
        out.append(field)
        seen.add(name)
        return field

    def add_choice(name: str, table: dict, code: str, *, default: bool = False) -> None:
        if code in table:
            add(name, table[code], code=code, default=default)

    def add_date(name: str, raw) -> dict | None:
        text = _full_date(raw)
        return add(name, text, code=_iso(text)) if text else None

    def add_text(name: str, raw) -> None:
        add(name, " ".join(str(raw or "").split()))

    add("citizenPhone", _submitter_phone(values.get("NguoiNop_SoDienThoai"), context))
    # Người nộp là chủ tài khoản định danh trong nước; chọn sẵn để cổng hiện địa chỉ thường trú đã đổ từ tài khoản.
    add_choice("citizenNycNoicutru", NOI_CU_TRU, "1", default=True)
    # Quan hệ chốt trước: chọn "Khác" thì cổng mới hiện ô ghi quan hệ.
    relation, other, guessed, warning = _relation(values, context, options)
    if warning:
        warnings.append(warning)
    add_choice("citizenQuanhevoinguoiduoccapGiayxacnhantinhtranghonnhan", QUAN_HE, relation, default=guessed)
    add("citizenField13", other)

    # "Bản thân": khối người được cấp là CHÍNH chủ tài khoản — cổng đổ sẵn theo tài khoản định danh. Ô nào tài khoản có
    # giá trị thì trả đúng giá trị đó (điền đè cũng không lệch dữ liệu cổng); ô tài khoản không gửi mới theo giấy tờ.
    if relation == "1":
        values = {**values, **_account_subject_values(values, options)}
    # Ba ô tra cứu CSDL dân cư đi đầu (cờ lookup): cổng tra được thì tự đổ + khóa giới tính, dân tộc, giấy tờ.
    personal_id = _digits(values.get("NguoiDuocCap_SoDinhDanh"))
    lookup = [
        add("citizenNDKHochudemtenngdccap", upper_person_name(values.get("NguoiDuocCap_HoTen"))),
        add_date("citizenNDKNgaythangnamsinh", values.get("NguoiDuocCap_NgaySinh")),
        add("citizenNDKSoDinhDanh", personal_id if len(personal_id) == 12 else ""),  # cổng chỉ nhận 12 số
    ]
    for item in lookup:
        if item:
            item["lookup"] = True
    if not values.get("NguoiDuocCap_HoTen"):
        warnings.append("Không đọc được người được cấp Giấy XNTTHN — cán bộ nhập khối người được cấp.")

    # Cổng tra được CSDL dân cư thì tự đổ các ô dưới (extension không ghi đè); tra không ra thì điền theo giấy tờ.
    gender = _snap(GIOI_TINH, values.get("NguoiDuocCap_GioiTinh"))
    if gender:
        add_choice("citizenNDKGioitinh", GIOI_TINH, gender[0])
    # Danh mục cổng không có "Khác": nhóm địa phương Cill/K'Ho/Lạch quy về Cơ Ho.
    ethnic = values.get("NguoiDuocCap_DanToc") or values.get("GiayToKhac_DanToc")
    add("citizenNDKDantoc", normalize_ethnic(co_ho_local_group(ethnic)) or None)
    number = _digits(values.get("NguoiDuocCap_SoGiayTo")) or (
        personal_id if values.get("NguoiDuocCap_NgayCap") else "")
    # Dòng mã máy đọc (MRZ) mặt sau thẻ căn cước mang số hiệu thẻ = 9 chữ số cuối của số định danh; đọc nhầm dòng này thì
    # số giấy tờ còn 9 số và bị coi là CMND → lấy lại số định danh 12 số.
    if len(number) == 9 and len(personal_id) == 12 and personal_id.endswith(number):
        number = personal_id
    nationality = values.get("NguoiDuocCap_QuocTich")
    if nationality or number:
        # Có thẻ căn cước/CMND mà giấy không ghi quốc tịch → công dân Việt Nam, tô vàng.
        nationality = normalize_nationality(nationality, "Việt Nam", exact_only=True)
        add("citizenField20", nationality, code="VN" if _fold(nationality) == "viet nam" else None,
            default=not values.get("NguoiDuocCap_QuocTich"))
    if number:
        # LLM bỏ sót ngày cấp ở mặt sau thẻ → đọc lại từ đúng mặt sau có MRZ mang số đó; có ngày thì cơ quan cấp
        # mặc định theo ngày ở dưới cũng có.
        issue_date = _full_date(values.get("NguoiDuocCap_NgayCap")) or _card_back_issue_date(
            options.get("_ocr_text"), number)
        # Mặc định cơ quan cấp theo ngày chỉ đúng với thẻ căn cước 12 số.
        issuer = normalize_issuer(values.get("NguoiDuocCap_NoiCap")) or (
            default_issuer(issue_date) if len(number) == 12 and issue_date else "")
        # Chốt lại theo ngày cấp trước khi suy loại giấy tờ: tờ khai in sẵn tên Cục, thẻ cấp từ 01/7/2024 là thẻ căn cước.
        issuer = issuer_by_issue_date(issuer, issue_date)
        id_type = _snap(LOAI_GIAY_TO, _id_doc_type_with_number(number, values.get("NguoiDuocCap_LoaiGiayTo"), issuer))
        if id_type:
            add_choice("citizenNDKLoaigiayto", LOAI_GIAY_TO, id_type[0])
        add("citizenNDKSogiaytotuythan", number)
        add_date("citizenNDKNgaycap", issue_date)
        # Ô chữ tự do: tên Cục ghi dạng viết tắt như trên thẻ và trên mẫu tờ khai.
        add("citizenNDKNocap", short_issuer(issuer))

    # Loại cư trú + radio quyết định cụm ô địa chỉ nào hiện ra nên đi trước. Loại cư trú không in trên giấy tờ nào →
    # mặc định Thường trú, tô vàng.
    residence = _area(values.get("NguoiDuocCap_NoiCuTru"), str(options.get("_ocr_text") or ""))
    if residence:
        add_choice("citizenNDKLoaicutru", LOAI_CU_TRU, "1", default=True)
        if _fold(residence.get("quocGia")) in ("viet nam", "vn"):
            add_choice("citizenNDKnoicutru", NOI_CU_TRU, "1")
            add("citizenNDKTinh_ThTru", residence.get("tinh"))
            add("citizenNDKXa_ThTru", residence.get("xa"))
            add("citizenNDKDiaChi_ThTru", residence.get("diaChi"), default=bool(residence.get("_xaChuaChon")))
            if residence.get("_xaChuaChon"):
                warnings.append("Chưa chọn được phường/xã nơi cư trú của người được cấp theo danh mục hiện hành — "
                                "cán bộ chọn lại ô Phường/Xã.")
        else:
            add_choice("citizenNDKnoicutru", NOI_CU_TRU, "2")
            add("citizenNDKQG_Khac", residence.get("quocGia"))
            add("citizenNDKDiachi_Khac", residence.get("diaChi"))

    # Tình trạng hôn nhân: chọn option trước, vùng chi tiết chỉ hiện sau khi chọn.
    if not any(values.get(f"DeathCert_{k}") for k in ("Number", "Date", "Agency")):
        values.update(_death_cert_from_ocr(str(options.get("_ocr_text") or ""), values, death_original_number(options)))
    if _ban_an_date_is_reference(options.get("_ocr_text"), values.get("BanAn_Date")):
        # Ngày của biên bản hoà giải / thụ lý... không phải ngày ban hành → bỏ để ngày trên tờ khai bù.
        values["BanAn_Date"] = None
        if not _full_date(values.get("DivorceDecision_Date")):
            warnings.append("Không đọc được ngày ban hành bản án / quyết định ly hôn — cán bộ nhập theo văn bản của "
                            "Tòa án.")
    status = _marital_status(values)
    # Cờ đơn vị (Tây Nha Trang): đang có vợ/chồng → option khoảng thời gian, các ô vùng đó thiếu thì xoá trống + tô đỏ.
    married_period = status == _MARRIED and married_as_period(options)
    if married_period:
        status = _PERIOD_MARRIED
    if status:
        add_choice("citizenTinhtranghonnhan", TINH_TRANG, status)
    if status == _MARRIED:
        add("citizenHovatencuavochongnguoicoyeucauxacnhantinhtranghonnhan",
            upper_person_name(values.get("Marriage_SpouseName")))
        add_text("citizenField40", values.get("Marriage_Number"))
        add_date("citizenField41", values.get("Marriage_Date"))
        add_text("citizenField42", values.get("Marriage_Agency"))
    elif status == _DIVORCED:
        # Văn bản bản án thật (BanAn_*) thắng dòng người dân tự chép lên tờ khai (DivorceDecision_*) — tờ khai hay
        # chép nhầm năm/cơ quan; ô văn bản không đọc được thì tờ khai bù.
        add_text("citizenSoBananQuyetdinhlyhon", _court_code(
            _document_number(values.get("BanAn_Number")) or _document_number(values.get("DivorceDecision_Number"))))
        add_date("citizenField46", values.get("BanAn_Date") or values.get("DivorceDecision_Date"))
        add_text("citizenField47", values.get("BanAn_Agency") or values.get("DivorceDecision_Agency"))
    elif status == _WIDOWED:
        add_text("citizenSogiaychungtuTrichluckhaituBanan", _document_number(values.get("DeathCert_Number")))
        add_date("citizenField50", values.get("DeathCert_Date"))
        add_text("citizenField51", re.sub(r"^\s*UBND\b", "Ủy ban nhân dân", str(values.get("DeathCert_Agency") or "")))
    elif status == _PERIOD_MARRIED:
        add("citizenField531", upper_person_name(values.get("Marriage_SpouseName")))
        add_text("citizenField53", values.get("Marriage_Agency"))
        add_text("citizenField54", values.get("Marriage_Number"))
        add_date("citizenField55", values.get("Marriage_Date"))
        add_date("citizenField56", values.get("Period_TuNgay"))
        add_date("citizenField57", values.get("Period_DenNgay"))
        if married_period:
            blank = [name for name in ("citizenField531", "citizenField53", "citizenField54", "citizenField55",
                                       "citizenField56", "citizenField57") if name not in seen]
            for name in blank:
                out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": "", "clear": True, "markEmpty": True})
                seen.add(name)
            if {"citizenField56", "citizenField57"} & set(blank):
                warnings.append("Tờ khai không ghi khoảng thời gian chưa đăng ký kết hôn — cán bộ nhập thời điểm bắt "
                                "đầu và kết thúc.")
            if set(blank) - {"citizenField56", "citizenField57"}:
                warnings.append("Chưa đọc đủ thông tin vợ/chồng và giấy chứng nhận kết hôn — cán bộ nhập các ô còn trống.")
    elif status == _OTHER:
        add_text("citizenField59", values.get("TinhTrangHonNhan_NoiDung"))

    # Mục đích đã được bước phân vai khôi phục câu chữ; không chắc thì vẫn điền nhưng tô vàng cho cán bộ soát.
    purpose_block = section(context, "muc_dich")
    purpose_text = _PURPOSE_LABEL_RE.sub("", labeled_value(purpose_block, "Nội dung"))
    purpose = _PURPOSE_BY_KEY.get(_fold(labeled_value(purpose_block, "Loại")).replace(" ", "_"))
    # Không xác định được loại → mặc định "Sử dụng vào mục đích khác" (trường hợp phổ biến nhất), tô vàng.
    add_choice("citizenField60", MUC_DICH, purpose or "3", default=not purpose)
    purpose = purpose or "3"
    if purpose == "3":
        add("citizenField69", purpose_text, default=_fold(labeled_value(purpose_block, "Độ chắc")) == "thap")
    elif purpose in ("1", "2"):
        add("citizenHochudemtendaiienncngoai", upper_person_name(values.get("KetHonVoi_HoTen")))
        add_date("citizenDaidienngaysinh", values.get("KetHonVoi_NgaySinh"))
        if values.get("KetHonVoi_QuocTich"):
            add("citizenDaidienquoctich", normalize_nationality(values["KetHonVoi_QuocTich"], "", exact_only=True))
        id_type = _snap(LOAI_GIAY_TO, values.get("KetHonVoi_LoaiGiayTo"))
        if id_type:
            add_choice("citizenDaidiengiaytotuythan", LOAI_GIAY_TO, id_type[0])
        add_text("citizenDaidiensogiayto", values.get("KetHonVoi_SoGiayTo"))
        add_date("citizenDaidienngaycap", values.get("KetHonVoi_NgayCap"))
        add_text("citizenDaidiencoquancap", values.get("KetHonVoi_CoQuanCap"))
        add_text("citizenDaidiendiachi", values.get("KetHonVoi_DiaChi"))
        add_text("citizenNoidudinhdangkykethon", values.get("KetHonVoi_NoiDuDinh"))
        if values.get("KetHonVoi_QuocGia"):
            add("citizenDaidienquocgia", normalize_nationality(values["KetHonVoi_QuocGia"], "", exact_only=True))

    # Ô bắt buộc, cổng ghi "điền 0 nếu không cần": không đọc được yêu cầu bản sao thì điền 0, tô vàng.
    quantity = _digits(values.get("SoLuongBanSao"))
    if quantity:
        add("citizenField70", str(int(quantity)))
    else:
        add("citizenField70", "0", default=True)
    return out, warnings
