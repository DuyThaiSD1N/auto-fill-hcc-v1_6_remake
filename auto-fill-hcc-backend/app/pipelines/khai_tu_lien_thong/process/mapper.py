"""Map compact facts khai tử sang biểu mẫu liên thông khai tử (Angular, formcontrolname).

Chọn nguồn (tờ khai → giấy báo tử → CCCD) và phân vai người yêu cầu/người mất đã có sẵn và đã
được kiểm thử ở mapper của "khai-tu". Module này KHÔNG chọn nguồn lại: gọi mapper đó ra bộ field
biểu mẫu cũ rồi dịch sang tên field liên thông. Đổi tên field ở mapper "khai-tu" thì phải sửa
phần dịch ở đây; tests/unit/test_khai_tu_lien_thong.py bắt lỗi này.

Phạm vi bám ĐÚNG mapping BA "126_Liên thông khai tử- Quảng ngãi" (file "Người có công" là bản đủ
nhất, 109 dòng). Quy tắc: dòng nào BA ghi nguồn là giấy tờ (CCCD / Tờ khai / Giấy báo tử) thì điền;
dòng ghi "Tự chọn" mà BA có giá trị mặc định thì điền mặc định và đánh dấu để cán bộ rà; dòng ghi
"Tự nhập" hoặc "Không có trong giấy tờ đã cung cấp" thì KHÔNG điền.

- PHẦN I người yêu cầu (dòng 1-12): KHÔNG ghi đè — cổng đã đổ sẵn từ tài khoản đăng nhập (CSDL dân
  cư), chính xác hơn OCR. Chỉ chọn "Quan hệ với người chết" (ô cổng để trống).
- PHẦN II người được khai tử (dòng 15-44): điền. Ba ô tick BA ghi "Tự chọn"/"Không tick" nên bỏ.
- PHẦN III chủ hộ (dòng 45-49): họ tên + số định danh của người yêu cầu THEO GIẤY TỜ (không sao từ khối người yêu
  cầu trên trang — đó là tài khoản VNeID đăng nhập); quan hệ của người được khai tử với chủ hộ suy ngược từ quan
  hệ trên tờ khai (mẹ khai cho con → "Con").
- PHẦN IV-A "Hưởng theo luật BHXH" (dòng 50-78): BA đã bỏ khỏi phạm vi (2026-09-14).
- PHẦN IV-B/IV-C (dòng 79-109) và khối "Người hoặc tổ chức nhận mai táng" của nhánh chuyển BHXH: chọn radio
  Cá nhân (tờ khai mai táng ghi tên tổ chức thì "Cơ quan tổ chức"), BỎ tick "Là người yêu cầu" và điền thẳng
  danh tính người nhận từ TỜ KHAI đề nghị hỗ trợ chi phí mai táng (người dùng chốt 04/12/2026: tick thì cổng
  chép người đăng nhập VNeID, thường là cán bộ, không phải người đứng ra mai táng). Đối tượng bảo trợ/người có
  công, quyết định trợ cấp, thời gian và nơi mai táng, quê quán: BA ghi không có trong giấy tờ nên bỏ.
"""

import re
import unicodedata

from app.pipelines._shared.area_remap import ward_hints
from app.pipelines._shared.compact_agent.issuer import normalize_issuer
from app.pipelines._shared.ethnic_normalize import lien_thong_ethnic
from app.pipelines._shared.formatting import upper_person_name
from app.pipelines.khai_tu.process import mapper as khai_tu_mapper
from app.pipelines.khai_tu_lien_thong.process.schema import UI_COMP_BY_NAME

# Số hiệu đầy đủ trên giấy báo tử, vd "Số: 01/UBND-GBT".
_NOTICE_NUMBER_RE = re.compile(r"\bs[ốo]\s*[:.]?\s*(\d{1,6}\s*/\s*[0-9a-zđ][0-9a-zđ.\-/]*)", re.IGNORECASE)
_DATE_RE = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})\b")


def _fold(value) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text.replace("Đ", "D").replace("đ", "d")).strip().lower()


def _digits(value) -> str:
    return re.sub(r"\D+", "", str(value or ""))


def _split_name(full_name) -> tuple[str, str, str]:
    """Form tách 3 ô: Họ = tiếng đầu, Tên = tiếng cuối, Chữ đệm = phần giữa."""
    parts = str(full_name or "").split()
    if not parts:
        return "", "", ""
    if len(parts) == 1:
        return "", "", parts[0]
    return parts[0], " ".join(parts[1:-1]), parts[-1]


def _full_date(value) -> str:
    """Ô ngày để định dạng mặc định Ngày/Tháng/Năm; nguồn chỉ có năm thì để cán bộ tự đổi định dạng."""
    match = _DATE_RE.search(str(value or ""))
    if not match:
        return ""
    day, month, year = match.groups()
    return f"{int(day):02d}/{int(month):02d}/{year}"


def _ngay_hoac_nam(value) -> str:
    """Giấy tờ ghi đủ ngày thì trả dd/mm/yyyy; chỉ có tháng/năm hay năm thì trả đúng phần đọc được.

    Ô "ngaysinh" của cổng có mat-select định dạng nên vẫn điền được; trước đây bỏ trống hoàn toàn.
    """
    text = str(value or "").strip()
    du_ngay = _DATE_RE.search(text)
    if du_ngay:
        day, month, year = du_ngay.groups()
        return f"{int(day):02d}/{int(month):02d}/{year}"
    thang_nam = re.search(r"(?<!\d)(\d{1,2})[/\-.](\d{4})(?!\d)", text)
    if thang_nam:
        return f"{int(thang_nam.group(1)):02d}/{thang_nam.group(2)}"
    nam = re.search(r"(?<!\d)(1[89]\d{2}|20\d{2})(?!\d)", text)
    return nam.group(1) if nam else ""


def _thoi_diem_chet(ngay, gio, phut) -> str:
    """BA dòng 31 yêu cầu cả giờ phút: "18 giờ 15 phút, ngày 01/08/2026".

    Có đủ ngày + giờ + phút thì trả "dd/mm/yyyy HH:MM" để extension chọn định dạng
    "Ngày/Tháng/Năm giờ:phút"; thiếu giờ thì giữ nguyên phần ngày đọc được.
    """
    ngay_chuan = _ngay_hoac_nam(ngay)
    gio_text, phut_text = str(gio or "").strip(), str(phut or "").strip()
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", ngay_chuan) and gio_text.isdigit() and phut_text.isdigit():
        return f"{ngay_chuan} {int(gio_text):02d}:{int(phut_text):02d}"
    return ngay_chuan


def _form_area(value) -> dict | None:
    """{tinh, xa, diaChi} cho app-input type="diachi".

    Extension gõ tên rồi chọn option CHỨA chuỗi đã gõ, nên bỏ tiền tố đơn vị hành chính: gõ
    "Tỉnh Quảng Ngãi" sẽ trượt khi danh mục chỉ ghi "Quảng Ngãi".
    """
    if not isinstance(value, dict):
        return None
    tinh = re.sub(r"^(tỉnh|thành phố|tp\.?)\s+", "", str(value.get("tinh") or "").strip(), flags=re.IGNORECASE)
    xa = re.sub(r"^(xã|phường|thị trấn|đặc khu|tt\.?)\s+", "", str(value.get("xa") or "").strip(), flags=re.IGNORECASE)
    area = {"tinh": tinh.strip(), "xa": xa.strip(), "diaChi": str(value.get("diaChi") or "").strip()}
    area = {key: text for key, text in area.items() if text}
    return area if area.get("tinh") or area.get("xa") else None


def _death_notice_number(number, ocr_text: str) -> str:
    """Số hiệu đầy đủ của giấy báo tử ("01/UBND-GBT" theo mẫu BA).

    Prompt "khai-tu" chỉ lấy phần số đầu vì biểu mẫu cũ chỉ nhận số. Biểu mẫu liên thông ghi đủ số
    hiệu, nên tìm lại trên OCR số hiệu có cùng phần số đầu; không thấy thì giữ giá trị agent trả.
    Bỏ qua số trích lục khai tử (TLKT) vì đó không phải giấy báo tử.
    """
    raw = " ".join(str(number or "").split())
    if not raw or _digits(raw) != raw:
        return raw
    for match in _NOTICE_NUMBER_RE.finditer(ocr_text or ""):
        full = re.sub(r"\s+", "", match.group(1)).rstrip(".-/")
        if int(re.match(r"\d+", full).group()) == int(raw) and "tlkt" not in _fold(full):
            return full
    return raw


# Quan hệ NGƯỜI YÊU CẦU với người chết (đọc trên tờ khai) → quan hệ NGƯỜI CHẾT với người yêu cầu.
# Dùng cho ô "Mối quan hệ của người được khai tử với chủ hộ" khi chủ hộ chính là người kê khai:
# tờ khai ghi "Mẹ" (mẹ khai cho con) thì người chết là "Con". Nhãn lấy đúng danh mục của cổng.
_QUAN_HE_NGUOC = {
    ("cha", "bo", "ba", "tia", "cha de", "cha nuoi", "me", "me de", "me nuoi"): "Con",
    ("vo",): "Chồng",
    ("chong",): "Vợ",
    ("ong", "ong noi", "ong ngoai", "ba", "ba noi", "ba ngoai"): "Cháu",
    ("anh", "anh ruot", "chi", "chi ruot"): "Em",
}
# Nhóm phải nhìn giới tính NGƯỜI CHẾT mới chốt được nhãn.
_QUAN_HE_NGUOC_THEO_GIOI = {
    ("con", "con de", "con nuoi", "con dau", "con re"): ("Cha", "Mẹ"),
    ("chau", "chau noi", "chau ngoai"): ("Ông", "Bà"),
    ("em", "em ruot"): ("Anh", "Chị"),
}


# "Kính gửi: (1) ỦY BAN NHÂN DÂN XÃ X" — phần sau chữ cấp xã cuối cùng của dòng.
_RECEIVER_RE = re.compile(r"(?i)k[íi]nh\s*g[ửu]i\b(.*)")
_WARD_MARK_RE = re.compile(r"(?i)\b(?:xã|phường|thị\s*trấn|đặc\s*khu)\s+")


def _receiving_wards(ocr_text: str) -> list[str]:
    """Tên xã nơi nhận hồ sơ trên dòng "Kính gửi" (các cụm 2–4 tiếng đầu, bước sửa chính tả chỉ nhận cụm là xã hiện
    hành). Khai tử đăng ký ở xã nơi cư trú cuối cùng của người chết, nên tên xã ô cư trú đọc lệch thường là xã này."""
    out = []
    for line in str(ocr_text or "").splitlines():
        found = _RECEIVER_RE.search(line)
        marks = list(_WARD_MARK_RE.finditer(found.group(1))) if found else []
        if not marks:
            continue
        words = found.group(1)[marks[-1].end():].split()
        out.extend(" ".join(words[:size]) for size in (4, 3, 2) if len(words) >= size)
    return out


# Tờ khai hỗ trợ chi phí mai táng (Mẫu 04) mục II.1 "a) Tên cơ quan, tổ chức: ...": có chữ thật (không phải dấu
# chấm điền) thì cơ quan / tổ chức đứng ra mai táng.
_TEN_TO_CHUC_RE = re.compile(r"ten\s+co\s+quan\s*,?\s*to\s+chuc\s*:(.*)")


def _to_chuc_nhan_mai_tang(ocr_text: str) -> bool:
    for line in str(ocr_text or "").splitlines():
        found = _TEN_TO_CHUC_RE.search(_fold(line))
        if found and len(re.sub(r"[^a-z0-9]+", "", found.group(1))) >= 3:
            return True
    return False


def _fold_giu_vi_tri(text: str) -> str:
    """Bỏ dấu + chữ thường mà GIỮ ĐÚNG độ dài (chuỗi NFC, mỗi ký tự ra một ký tự): vị trí khớp trên bản bỏ dấu
    cắt thẳng được chuỗi gốc, nên giá trị lấy ra giữ nguyên dấu."""
    out = []
    for ch in text:
        base = "d" if ch in "đĐ" else unicodedata.normalize("NFD", ch)[0].lower()
        out.append(base if len(base) == 1 else ch)
    return "".join(out)


def _gia_tri_that(value) -> str:
    """Bỏ dòng chấm điền ("....", "…") và dấu câu thừa hai đầu; không còn chữ / số thì coi là trống."""
    text = re.sub(r"\s+", " ", str(value or "")).strip(" .,:;…_-")
    return text if re.search(r"\w", text) else ""


# Mục II.2 tờ khai đề nghị hỗ trợ chi phí mai táng (Mẫu 04): "2. Trường hợp hộ gia đình, cá nhân đứng ra mai
# táng" tới hết khối (lời cam đoan / xác nhận của UBND / file kế tiếp).
# Tiêu đề mục II ("II. THÔNG TIN CƠ QUAN, TỔ CHỨC, HỘ GIA ĐÌNH, CÁ NHÂN ĐỨNG RA MAI TÁNG...") cũng chứa cụm cuối,
# nên neo "trường hợp hộ gia đình, cá nhân" trước; không thấy mới lấy lần xuất hiện CUỐI của cụm ngắn.
_MTP_DAU_RE = re.compile(r"truong\s*hop\s*ho\s*gia\s*dinh\s*,?\s*(?:hoac\s*)?ca\s*nhan\s*dung\s*ra\s*mai\s*tang")
_MTP_DAU_LUI_RE = re.compile(r"ca\s*nhan\s*dung\s*ra\s*mai\s*tang")
_MTP_CUOI_RE = re.compile(r"toi\s*xin\s*cam\s*doan|xac\s*nhan\s*cua|^=====", re.MULTILINE)
_MTP_NHAN = {
    "ho_ten": re.compile(r"ho\s*(?:va|,)?\s*ten\b[^:\n]*:[ \t]*"),
    "ngay_sinh": re.compile(r"ngay\s*/?\s*thang\s*/?\s*nam\s*sinh[ \t]*:?[ \t]*"),
    "thuong_tru": re.compile(r"(?:ho\s*khau\s*thuong\s*tru|noi\s*thuong\s*tru|noi\s*cu\s*tru)[ \t]*:[ \t]*"),
    "quan_he": re.compile(r"quan\s*he\s*voi\s*nguoi\s*chet[ \t]*:[ \t]*"),
    "noi_cap": re.compile(r"noi\s*cap[ \t]*:?[ \t]*"),
}
_MTP_SO_RE = re.compile(r"(?:cmnd|cccd|can\s*cuoc|chung\s*minh|dinh\s*danh|giay\s*to)[^0-9\n]{0,40}?(\d{12}|\d{9})(?!\d)")
_MTP_NGAY_CAP_RE = re.compile(r"cap\s*ngay[ \t]*:?[ \t]*(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4})")


def _to_khai_mai_tang(ocr_text: str) -> dict:
    """Người đứng ra mai táng theo tờ khai Mẫu 04 (mục II.2), đọc tất định từ OCR; không có tờ khai thì {}."""
    text = unicodedata.normalize("NFC", str(ocr_text or ""))
    folded = _fold_giu_vi_tri(text)
    dau = _MTP_DAU_RE.search(folded) or next(reversed(list(_MTP_DAU_LUI_RE.finditer(folded))), None)
    if not dau:
        return {}
    cuoi = _MTP_CUOI_RE.search(folded, dau.end())
    goc, khoi = text[dau.end():cuoi.start() if cuoi else None], folded[dau.end():cuoi.start() if cuoi else None]

    def sau_nhan(key: str) -> str:
        """Giá trị THẬT đầu tiên sau nhãn (nhãn chỉ có dòng chấm điền thì xét lần xuất hiện sau)."""
        for found in _MTP_NHAN[key].finditer(khoi):
            het_dong = khoi.find("\n", found.end())
            value = _gia_tri_that(goc[found.end():het_dong if het_dong >= 0 else None])
            if value:
                return value
        return ""

    out = {
        "ho_ten": sau_nhan("ho_ten"),
        "ngay_sinh": _full_date(sau_nhan("ngay_sinh")),
        "thuong_tru": sau_nhan("thuong_tru"),
        "quan_he": sau_nhan("quan_he"),
        "noi_cap": sau_nhan("noi_cap"),
    }
    so = _MTP_SO_RE.search(khoi)
    out["so"] = so.group(1) if so else ""
    ngay_cap = _MTP_NGAY_CAP_RE.search(khoi)
    out["ngay_cap"] = _full_date(ngay_cap.group(1)) if ngay_cap else ""
    return {key: value for key, value in out.items() if value}


def _the_cccd(ocr_text: str, so: str) -> dict:
    """Ngày sinh / giới tính in ở mặt trước thẻ CCCD mang ĐÚNG số này (tờ khai mai táng không ghi giới tính)."""
    if not so:
        return {}
    folded = _fold_giu_vi_tri(unicodedata.normalize("NFC", str(ocr_text or "")))
    for found in re.finditer(r"so\s*(?:/\s*no\.?)?\s*:?\s*" + re.escape(so) + r"(?!\d)", folded):
        # Chỉ nhận số in ngay dưới tiêu đề thẻ ("CĂN CƯỚC CÔNG DÂN / Citizen Identity Card"), không nhận dòng
        # "Giấy CMND số: ..." trên tờ khai.
        if not re.search(r"can\s*cuoc|chung\s*minh\s*nhan\s*dan|identity", folded[max(0, found.start() - 120):found.start()]):
            continue
        cua_so = folded[found.end():found.end() + 400]
        sang_the_khac = re.search(r"can\s*cuoc|chung\s*minh", cua_so)
        if sang_the_khac:
            cua_so = cua_so[:sang_the_khac.start()]
        out = {}
        gioi = re.search(r"gioi\s*tinh[^:\n]*:\s*(nam|nu)\b", cua_so)
        if gioi:
            out["gioi_tinh"] = "Nam" if gioi.group(1) == "nam" else "Nữ"
        sinh = re.search(r"ngay\s*sinh[^:\n]*:\s*(\d{1,2}/\d{1,2}/\d{4})", cua_so)
        if sinh:
            out["ngay_sinh"] = _full_date(sinh.group(1))
        if out:
            return out
    return {}


_XA_TIEN_TO_RE = re.compile(r"^(xa|phuong|thi tran|dac khu)\b")
_CHI_TIET_TIEN_TO_RE = re.compile(r"^(thon|xom|to|khu|ban|ap|lang|so|duong|ngo|ngach|hem|kiet|tdp|khom|buon)\b")


def _tach_dia_chi(text) -> dict | None:
    """"thôn Phương Hải, Xã Vĩnh Định, Tỉnh Quảng Trị" → {tinh, xa, diaChi}. Cụm có tiền tố xã/phường là xã; không
    có tiền tố thì cụm thứ hai (địa chỉ cũ bốn cấp "thôn, xã, huyện, tỉnh" cũng ra đúng xã)."""
    parts = [part.strip(" .") for part in str(text or "").split(",") if part.strip(" .")]
    if len(parts) < 2:
        return None
    tinh, truoc = parts[-1], parts[:-1]
    vi_tri = next((i for i, part in enumerate(truoc) if _XA_TIEN_TO_RE.match(_fold(part))), None)
    if vi_tri is None:
        if len(truoc) == 1:
            return ({"tinh": tinh, "diaChi": truoc[0]} if _CHI_TIET_TIEN_TO_RE.match(_fold(truoc[0]))
                    else {"tinh": tinh, "xa": truoc[0]})
        vi_tri = 1
    return {"tinh": tinh, "xa": truoc[vi_tri], "diaChi": ", ".join(truoc[:vi_tri])}


def _nguoi_nhan_mai_tang(values: dict, ocr_text: str) -> tuple[dict, bool]:
    """(danh tính người nhận mai táng phí, có đọc được từ tờ khai mai táng không).

    Ưu tiên TỜ KHAI đề nghị hỗ trợ chi phí mai táng; ô tờ khai không ghi (giới tính, đôi khi ngày sinh / ngày cấp)
    bù từ ảnh thẻ CCCD mang đúng số giấy tờ đó. Hồ sơ không có tờ khai mai táng thì tạm lấy người yêu cầu trên giấy
    tờ (tờ khai khai tử → thẻ của chính người đó) — là suy đoán, nơi gọi tô vàng.
    """
    nguoi = _to_khai_mai_tang(ocr_text)
    tu_to_khai = bool(nguoi.get("ho_ten"))
    so_yc = _digits(values.get("NguoiYeuCau_SoDinhDanh"))
    so_the = _digits(values.get("Cccd_SoDinhDanh"))
    if not tu_to_khai:
        nguoi = {
            "ho_ten": values.get("NguoiYeuCau_HoTen") or values.get("Cccd_HoTen"),
            "so": so_yc or so_the,
            "ngay_cap": values.get("NguoiYeuCau_NgayCap"),
            "noi_cap": values.get("NguoiYeuCau_NoiCap"),
            "thuong_tru": values.get("NguoiYeuCau_NoiCuTru"),
            "quan_he": values.get("ToKhai_QuanHeNguoiYeuCau"),
        }
    so = _digits(nguoi.get("so"))
    # Thẻ CCCD của chính người này (agent trích ra Cccd_*): bù các ô còn trống.
    if so and so == so_the:
        for key, ten in (("ngay_sinh", "Cccd_NgaySinh"), ("gioi_tinh", "Cccd_GioiTinh"), ("ngay_cap", "Cccd_NgayCap"),
                         ("noi_cap", "Cccd_NoiCap"), ("thuong_tru", "Cccd_NoiCuTru")):
            nguoi[key] = nguoi.get(key) or values.get(ten)
    # Agent có thể làm rơi khối thẻ (hai bộ Cccd_* trùng khoá) → đọc lại thẳng trên OCR thẻ.
    for key, value in _the_cccd(ocr_text, so).items():
        nguoi[key] = nguoi.get(key) or value
    return {key: value for key, value in nguoi.items() if value not in (None, "", {}, [])}, tu_to_khai


# Khối cá nhân nhận mai táng phí của hai nhánh loại trừ nhau trên cổng (LĐTBXH / chuyển BHXH, chọn theo đối tượng
# hưởng ở bước 1). Mỗi trang chỉ có một bộ; extension bỏ qua bộ của nhánh không có trên trang.
_O_NGUOI_NHAN = (
    {"tick": "CanhanIsNyc", "ho_ten": "CanhanTen", "ngay_sinh": "CanhanNgaysinh", "gioi_tinh": "CanhanGioiTinh",
     "so": "CanhanSoGiayto", "ngay_cap": "CanhanNgaycapGiayto", "noi_cap": "CanhanNoicapGiayto",
     "loai_cu_tru": "CanhanLoaiCutru", "dia_chi": "CanhanDiaChi", "quan_he": "NnmtpQuanheNguoichet"},
    {"tick": "BhxhNhantrocapIsNyc", "ho_ten": "BhxhNhantrocapHoten", "ngay_sinh": "BhxhNhantrocapNgaysinh",
     "gioi_tinh": "BhxhNhantrocapGioitinh", "so": "BhxhNhantrocapGiayto", "ngay_cap": "BhxhNhantrocapNgaycapGiayto",
     "noi_cap": "BhxhNhantrocapNoicapGiayto", "loai_cu_tru": "BhxhNhantrocapLoaicutru",
     "dia_chi": "BhxhNhantrocapDiachi", "quan_he": "BhxhNhantrocapQuanhe"},
)


def _quan_he_nguoc(quan_he, gioi_tinh_nguoi_mat) -> str:
    """Trả nhãn trong danh mục của cổng; không chắc thì trả rỗng, KHÔNG đoán."""
    khoa = _fold(quan_he)
    if not khoa:
        return ""
    for cac_khoa, nhan in _QUAN_HE_NGUOC.items():
        if khoa in cac_khoa:
            return nhan
    gioi = _fold(gioi_tinh_nguoi_mat)
    for cac_khoa, (nam, nu) in _QUAN_HE_NGUOC_THEO_GIOI.items():
        if khoa in cac_khoa:
            if gioi.startswith("nam"):
                return nam
            if gioi.startswith("nu"):
                return nu
            return ""  # thiếu giới tính người chết thì không chốt được
    return ""


def enrich(
    fields: list[dict],
    options: dict | None = None,
    *,
    reasoning_context: str = "",
    ocr_text: str = "",
) -> list[dict]:
    """Dịch output mapper "khai-tu" sang field biểu mẫu liên thông, theo đúng thứ tự trên form."""
    values = {f["name"]: f["value"] for f in fields if f.get("value") not in (None, "", {}, [])}
    # Field "default" của mapper cũ là giá trị giữ chỗ cho biểu mẫu cũ ("NGƯỜI YÊU CẦU", địa chỉ chỉ
    # có quốc gia...), không phải dữ kiện giấy tờ.
    # Xã nơi nhận hồ sơ ghi trên giấy: gợi ý MẠNH cho bước sửa chính tả xã (xem area_remap.ward_hints).
    with ward_hints(*_receiving_wards(ocr_text), strong=True):
        legacy = {
            item["name"]: item["value"]
            for item in khai_tu_mapper.enrich(fields, options, reasoning_context=reasoning_context)
            if not item.get("default")
        }
    out: list[dict] = []

    def add(name: str, value, default: bool = False, sao_tu: str = "") -> None:
        """`sao_tu` = tên ô trên trang để extension sao giá trị sang (khi giấy tờ không có dữ liệu)."""
        if not sao_tu and value in (None, "", {}, []):
            return
        comp = UI_COMP_BY_NAME[name]
        if isinstance(comp, tuple):
            comp = comp[1] if sao_tu else comp[0]
        item = {"name": name, "comp": comp, "value": {"tu": sao_tu} if sao_tu else value}
        if default:
            item["default"] = True  # extension tô viền vàng để cán bộ rà
        out.append(item)

    # ===== PHẦN I: người yêu cầu (BA dòng 1-12) =====
    # Cổng đã đổ sẵn khối này từ tài khoản đăng nhập (CSDL dân cư) — chuẩn hơn OCR và có thể lệch
    # dấu so với giấy tờ, nên KHÔNG ghi đè. Chỉ chọn quan hệ với người chết, ô cổng để trống.
    quan_he = legacy.get("QuanHe")
    add("NycQuanHe", quan_he)

    ho, chu_dem, ten = _split_name(legacy.get("HoTen"))
    add("NdktHo", ho)
    add("NdktChuDem", chu_dem)
    add("NdktTen", ten)
    add("NdktNgaySinh", _ngay_hoac_nam(legacy.get("NgaySinh")))
    add("NdktGioiTinh", legacy.get("GioiTinh"))
    add("NdktSoGiayto", legacy.get("SoDinhDanh"))
    add("NdktNgayCapGiayTo", _full_date(legacy.get("NgayCapDD")))
    add("NdktNoiCapGiayTo", legacy.get("NoiCapDD"))
    add("NdktMaQuoctich", legacy.get("nktQuocTich"))
    add("NdktMaDantoc", lien_thong_ethnic(legacy.get("nktDanToc")))

    residence = legacy.get("nktNoiCuTru_TrongNuoc")
    residence_area = _form_area(residence)
    if residence_area:
        # Loại cư trú không in trên giấy tờ nào: mặc định Thường trú, tô vàng.
        add("NctccLoaiCutru", "Thường trú", default=True)
        add("NctccMaQuocgia", residence.get("quocGia") or "Việt Nam")
        add("NctccDiaChi", residence_area)
    add("NctccNgayChet", _thoi_diem_chet(legacy.get("NgayMat"), legacy.get("GioMat"), legacy.get("PhutMat")))

    # Mapper cũ lấy nơi cư trú trên CCCD thế chỗ nơi chết khi giấy tờ không ghi. BA chỉ nhận nơi chết
    # từ tờ khai/giấy báo tử, nên chỉ điền khi agent đọc được nơi chết thật.
    death_place = legacy.get("nktNoiChet_TrongNuoc") if values.get("NguoiMat_NoiChet") else None
    death_place_area = _form_area(death_place)
    if death_place_area:
        add("NoichetMaQuocgia", death_place.get("quocGia") or "Việt Nam")
        add("NoichetDiachi", death_place_area)
    add("NguyenNhanChet", legacy.get("NguyenNhanMat"))

    if legacy.get("gbtLoai"):
        add("GbtLoaiGiayto", "Giấy báo tử")
        add("GbtSogiayto", _death_notice_number(legacy.get("gbtSo"), ocr_text))
        add("GbtNgaycap", _full_date(legacy.get("gbtNgay")))
        add("GbtNoicap", legacy.get("gbtCoQuanCap"))

    # Radio đi trước để Angular hiện ô số lượng rồi extension mới điền số.
    copy_request = legacy.get("CapBanSao")
    if copy_request == "Có":
        add("CapBanSao", "1")
        add("BanSaoSoluong", legacy.get("SoLuong"))
    elif copy_request == "Không":
        add("CapBanSao", "0")

    # Người đứng ra mai táng theo tờ khai mai táng (dùng cho chủ hộ khi thiếu người yêu cầu và cho PHẦN IV).
    with ward_hints(*_receiving_wards(ocr_text), strong=True):
        nguoi_nhan, tu_to_khai = _nguoi_nhan_mai_tang(values, ocr_text)
        dia_chi_nhan = nguoi_nhan.get("thuong_tru")
        if isinstance(dia_chi_nhan, str):
            dia_chi_nhan = _tach_dia_chi(dia_chi_nhan)
        dia_chi_nhan = _form_area(khai_tu_mapper._area(dia_chi_nhan)) if dia_chi_nhan else None

    # ===== PHẦN III: chủ hộ, phần xóa đăng ký thường trú (BA dòng 47-49) =====
    # BA ghi giá trị hai ô đầu là của người yêu cầu → lấy người yêu cầu THEO GIẤY TỜ (tờ khai khai tử → thẻ của chính
    # người đó; không có thì người đứng ra mai táng trên tờ khai mai táng). KHÔNG sao từ khối người yêu cầu trên trang:
    # cổng đổ khối đó theo tài khoản VNeID đăng nhập, thường là cán bộ (req_17b22f29e11d, người dùng chốt 04/12/2026).
    # Quan hệ suy ngược từ quan hệ của CHÍNH người đó trên tờ khai. Không có giấy tờ thì để trống cho cán bộ nhập.
    # KHÔNG tự tick "Là người kê khai" (BA xếp "Tự chọn"): chủ hộ là dữ kiện hộ khẩu, giấy tờ trong hồ sơ không
    # nói. Đánh dấu vàng để cán bộ rà.
    chu_ho_ten, chu_ho_so, chu_ho_quan_he = legacy.get("HoVaTenC"), legacy.get("SoDinhDanhC"), quan_he
    if not chu_ho_ten and nguoi_nhan.get("ho_ten"):
        chu_ho_ten, chu_ho_so, chu_ho_quan_he = nguoi_nhan["ho_ten"], nguoi_nhan.get("so"), nguoi_nhan.get("quan_he")
    if chu_ho_ten:
        add("XoaChuhoHoten", upper_person_name(chu_ho_ten), default=True)
        add("XoaChuhoGiayto", _digits(chu_ho_so), default=True)
        add("XoaChuhoQuanhe", _quan_he_nguoc(chu_ho_quan_he, legacy.get("GioiTinh")), default=True)

    # ===== PHẦN IV-B/IV-C: người nhận mai táng phí (BA dòng 84-95, 100, 106) =====
    # Radio "Người hoặc tổ chức nhận mai táng" chọn trước: chưa chọn thì cổng chưa hiện khối cá nhân
    # (req_75ad2459f950). Tờ khai mai táng ghi tên cơ quan / tổ chức đứng ra mai táng thì chọn "Cơ quan tổ chức"
    # và bỏ khối cá nhân, để cán bộ nhập phần tổ chức.
    # Khối cá nhân: KHÔNG tick "Là người yêu cầu" — cổng sẽ chép người đăng nhập VNeID (thường là cán bộ), không
    # phải người đứng ra mai táng (req_5c48e71524b7, người dùng chốt 04/12/2026). Gửi bỏ tick (trang điền lại có
    # thể đang tick, các ô bị khoá) rồi điền thẳng danh tính theo tờ khai mai táng.
    if _to_chuc_nhan_mai_tang(ocr_text):
        add("IsCqtc", "Cơ quan tổ chức", default=True)
    else:
        # Không có tờ khai mai táng thì người nhận là suy đoán (người yêu cầu trên giấy tờ) → tô vàng.
        doan = not tu_to_khai
        add("IsCqtc", "Cá nhân", default=doan)
        for o in _O_NGUOI_NHAN:
            add(o["tick"], False)
            add(o["ho_ten"], upper_person_name(nguoi_nhan.get("ho_ten")), default=doan)
            add(o["ngay_sinh"], _ngay_hoac_nam(nguoi_nhan.get("ngay_sinh")), default=doan)
            add(o["gioi_tinh"], nguoi_nhan.get("gioi_tinh"), default=doan)
            add(o["so"], _digits(nguoi_nhan.get("so")), default=doan)
            add(o["ngay_cap"], _full_date(nguoi_nhan.get("ngay_cap")), default=doan)
            add(o["noi_cap"], normalize_issuer(nguoi_nhan.get("noi_cap")), default=doan)
            if dia_chi_nhan:
                add(o["loai_cu_tru"], "Thường trú", default=doan)
                add(o["dia_chi"], dia_chi_nhan, default=doan)
            add(o["quan_he"], nguoi_nhan.get("quan_he"), default=doan)
            if o["tick"] == "CanhanIsNyc":
                add("NnmtpQqMaQuocgia", "Việt Nam")
    # Chỉ hiện ở nhánh "Người có công"; nhánh khác extension báo không khớp ô này, chấp nhận được.
    add("NccQqMaQuocgia", "Việt Nam")
    return out
