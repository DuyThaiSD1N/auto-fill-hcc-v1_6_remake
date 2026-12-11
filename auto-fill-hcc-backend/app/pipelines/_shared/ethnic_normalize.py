"""Chuan hoa ten dan toc ve dung nhan option dropdown.

Xu ly cac bien the OCR pho bien va ten viet tat/sai chinh ta.
Dat biet phan biet:
  - "Mong" (viet khong dau) -> "Mong"
  - "H.Mong", "H'Mong", "Hmong"... -> "Mong (Hmong)"

Cach dung:
    from app.pipelines._shared.ethnic_normalize import normalize_ethnic
    normalize_ethnic("H.Mong")   # -> "Mong (Hmong)"
    normalize_ethnic("Giay")     # -> "Giay"
    normalize_ethnic("Kinh")     # -> "Kinh"
"""

from __future__ import annotations

import re
import unicodedata


def _fold(text: str) -> str:
    """Bo dau, lowercase, bo dau cham/phay/khoang trang thua."""
    t = unicodedata.normalize("NFD", str(text or ""))
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    t = t.replace("\u0110", "D").replace("\u0111", "d")
    # Bo cac ky tu dac biet thuong gap trong OCR viet tat dan toc.
    # Ke ca dau nhay CONG (U+2018/U+2019/U+02BC): OCR tra "K’Ho" chu khong phai "K'Ho".
    t = re.sub(r"['.`‘’ʼ´\-()[\]]", "", t)
    return re.sub(r"\s+", " ", t).strip().lower()


# Bang mapping: fold(bien_the_ocr) -> ten_chuan_trong_dropdown
# Key: da fold (bo dau, bo dau cham, lowercase)
# Value: ten chinh xac theo dropdown x-select
_ETHNIC_MAP: dict[str, str] = {
    # ===== KINH =====
    "kinh": "Kinh",

    # ===== MONG / HMONG (phan biet 2 option) =====
    # "Mong" ghi khong dau -> option "Mong"
    "mong": "Mông",
    # H.Mong, H'Mong, HMong, H Mong... -> option "Mong (Hmong)"
    "hmong": "Mông (Hmông)",
    "h mong": "Mông (Hmông)",
    "mong hmong": "Mông (Hmông)",

    # ===== TAY =====
    "tay": "Tày",
    "tay den": "Tày",

    # ===== THAI =====
    "thai": "Thái",
    "thai den": "Thái",
    "thai trang": "Thái",

    # ===== MUONG =====
    "muong": "Mường",

    # ===== KHMER =====
    "khmer": "Khmer",
    "kho me": "Khmer",
    "khome": "Khmer",

    # ===== NUNG =====
    "nung": "Nùng",

    # ===== HOA =====
    "hoa": "Hoa",
    "nguoi hoa": "Hoa",
    "trung": "Hoa",
    "trung hoa": "Hoa",
    "hoa kieu": "Hoa",

    # ===== DAO =====
    "dao": "Dao",
    "yao": "Dao",

    # ===== GIA RAI =====
    "gia rai": "Gia Rai",
    "giarai": "Gia Rai",
    "jarai": "Gia Rai",

    # ===== E DE =====
    "e de": "Ê Đê",
    "ede": "Ê Đê",

    # ===== BA NA =====
    "ba na": "Ba Na",
    "bana": "Ba Na",
    "bahnar": "Ba Na",

    # ===== SAN CHAY =====
    "san chay": "Sán Chay",
    "cao lan": "Sán Chay",

    # ===== CHAM =====
    "cham": "Chăm",
    "chiem thanh": "Chăm",

    # ===== CO HO =====
    "co ho": "Cơ Ho",

    # ===== CHU RU ===== (giấy hay viết liền "Churu")
    "chu ru": "Chu Ru",
    "churu": "Chu Ru",
    "coho": "Cơ Ho",
    "co ho kho": "Cơ Ho",
    "coho kho": "Cơ Ho",
    "kho": "Cơ Ho",
    "k ho": "Cơ Ho",
    "k'ho": "Cơ Ho",
    "kho": "Cơ Ho",
    "ho": "Cơ Ho",  # LLM thường chỉ đọc được "Ho" khi chữ "K'" bị mờ/nhiễu

    # ===== XO DANG =====
    "xo dang": "Xơ Đăng",
    "sedang": "Xơ Đăng",

    # ===== SAN DIU =====
    "san diu": "Sán Dìu",

    # ===== HROI (BA NA nhom nho) =====
    "hre": "Hrê",
    "hre": "Hrê",

    # ===== MNONG =====
    "mnong": "Mnông",
    "m nong": "Mnông",

    # ===== THO =====
    "tho": "Thổ",

    # ===== XTIENG =====
    "xtieng": "Xtiêng",
    "x tieng": "Xtiêng",

    # ===== BANA nhom (Bahnar) =====
    "bahnar": "Ba Na",

    # ===== CO TU =====
    "co tu": "Cơ Tu",
    "katu": "Cơ Tu",

    # ===== GIE TRIENG =====
    "gie trieng": "Giẻ Triêng",
    "gie-trieng": "Giẻ Triêng",

    # ===== MA =====
    "ma": "Mạ",

    # ===== KHOR =====
    "kho mu": "Khơ Mú",
    "khmu": "Khơ Mú",

    # ===== LO LO =====
    "lo lo": "Lô Lô",

    # ===== CHUT =====
    "chut": "Chứt",

    # ===== MANG =====
    "mang": "Mảng",

    # ===== PA THEN =====
    "pa then": "Pà Thẻn",
    "pathen": "Pà Thẻn",

    # ===== CO =====
    "co": "Co",

    # ===== TA OI =====
    "ta oi": "Tà Ôi",
    "ta-oi": "Tà Ôi",

    # ===== BRAO =====
    "brao": "Brâu",

    # ===== RO MAM =====
    "ro mam": "Rơ Măm",
    "romam": "Rơ Măm",

    # ===== GIAY =====
    "giay": "Giáy",
    "giáy": "Giáy",
    "zay": "Giáy",

    # ===== HA NHI =====
    "ha nhi": "Hà Nhì",
    "hanhi": "Hà Nhì",

    # ===== PHU LA =====
    "phu la": "Phù Lá",
    "phula": "Phù Lá",

    # ===== LA CHI =====
    "la chi": "La Chí",
    "lachi": "La Chí",

    # ===== LA HA =====
    "la ha": "La Ha",

    # ===== CO LAO =====
    "co lao": "Cơ Lao",
    "colao": "Cơ Lao",

    # ===== KHANG =====
    "khang": "Kháng",

    # ===== XINH MUN =====
    "xinh mun": "Xinh Mun",
    "xinhmun": "Xinh Mun",

    # ===== LU =====
    "lu": "Lự",

    # ===== LAO =====
    "lao": "Lào",

    # ===== LA HU =====
    "la hu": "La Hủ",
    "lahu": "La Hủ",

    # ===== SI LA =====
    "si la": "Si La",
    "sila": "Si La",

    # ===== PU PEO =====
    "pu peo": "Pu Péo",
    "pupeo": "Pu Péo",

    # ===== CONG =====
    "cong": "Cống",

    # ===== O DU =====
    "o du": "Ơ Đu",
    "odu": "Ơ Đu",

    # ===== NGAI =====
    "ngai": "Ngái",

    # ===== BO Y =====
    "bo y": "Bố Y",
    "boy": "Bố Y",

    # ===== BRU VAN KIEU =====
    "bru van kieu": "Bru - Vân Kiều",
    "bru-van kieu": "Bru - Vân Kiều",
    "van kieu": "Bru - Vân Kiều",

    # ===== RA GLAI =====
    "ra glai": "Raglai",
    "raglai": "Raglai",

    # ===== CHUA =====
    "chut": "Chứt",
}


# Dân tộc Bru - Vân Kiều: mỗi cổng ghi một kiểu ("Bru Vân Kiều" liên thông, "Bru-Vân Kiều" Cổng DVC quốc gia mới /
# eForm, "Bru - Vân Kiều"), giấy tờ có khi chỉ ghi "Bru" hoặc "Vân Kiều" → coi là một dân tộc. Extension cũng khớp
# option theo đúng quy tắc này (gõ lọc "Bru" rồi chọn option tên chính), không phụ thuộc cách viết BE gửi. Khóa đã bỏ
# dấu, bỏ mọi ký tự không phải chữ/số; nhóm địa phương liên thông "Bru Vân Kiều (Bru)" không thuộc nhóm này.
_BRU_VAN_KIEU_KEYS = frozenset({"bru", "bruvankieu", "vankieu"})


def is_bru_van_kieu(value: str | None) -> bool:
    return re.sub(r"[^a-z0-9]", "", _fold(value or "")) in _BRU_VAN_KIEU_KEYS


def normalize_ethnic(value: str | None) -> str:
    """Chuan hoa ten dan toc ve dung nhan option dropdown.

    Tra ve ten chuan neu tim thay trong bang, nguyen ban neu khong tim thay.
    Khong bao gio tra chuoi rong neu dau vao co gia tri.
    """
    if not value:
        return value or ""
    raw = str(value).strip()
    if not raw:
        return raw
    if is_bru_van_kieu(raw):
        return "Bru - Vân Kiều"
    key = _fold(raw)
    return _ETHNIC_MAP.get(key, raw)


# Cổng liên thông (lienthong.dichvucong.gov.vn — khai sinh và khai tử dùng chung danh mục 328 option) ghi tên gốc
# KHÁC nhãn chuẩn ở trên ở 4 dân tộc. Gửi nhãn chuẩn thì ng-select gõ lọc "Bru - Vân Kiều" ra danh sách rỗng và ô dân
# tộc bỏ trống (req_fc7786a871a7: dân tộc con, mẹ, cha đều là Bru Vân Kiều). "Khmer" khớp lỏng sẽ rơi vào nhóm
# địa phương "Khơ Me (Khmer)" → chọn thẳng tên gốc "Khơ Me".
_LIEN_THONG_ETHNIC: dict[str, str] = {
    "Bru - Vân Kiều": "Bru Vân Kiều",
    "Giẻ Triêng": "Giẻ-Triêng",
    "Raglai": "RaGlay",
    "Khmer": "Khơ Me",
}


def lien_thong_ethnic(value: str | None) -> str:
    """Chuẩn hoá như normalize_ethnic rồi đổi sang đúng chữ option trên cổng liên thông."""
    normalized = normalize_ethnic(value)
    return _LIEN_THONG_ETHNIC.get(normalized, normalized)


# 54 dân tộc có trong dropdown eForm hộ tịch (khóa đã bỏ dấu, lowercase). Cùng danh sách với
# trich_luc/process/mapper.py (_FORM_ETHNICITIES). Ngoài danh sách thì phải chọn "Khác" + ghi nguyên văn.
FORM_ETHNICITIES = frozenset({
    "ba na", "bo y", "brau", "bru-van kieu", "cham", "cho ro", "chu ru", "chut", "co", "co ho",
    "co lao", "co tu", "cong", "dao", "e de", "gia rai", "giay", "gie trieng", "ha nhi", "hoa",
    "hre", "khang", "khmer", "kho mu", "kinh", "la chi", "la ha", "la hu", "lao", "lo lo", "lu",
    "ma", "mang", "mnong", "mong", "mong (hmong)", "muong", "ngai", "nung", "o du", "pa then",
    "phu la", "pu peo", "ra glai", "ro mam", "san chay", "san diu", "si la", "ta oi", "tay",
    "thai", "tho", "xo dang", "xtieng",
})


def _fold_option(text: str) -> str:
    t = unicodedata.normalize("NFD", str(text or ""))
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", t.replace("Đ", "D").replace("đ", "d")).strip().lower()


# Nhóm địa phương mà hồ sơ ghi riêng, không có option trong dropdown: luôn chọn "Khác" + ghi
# nguyên văn, KHÔNG quy về dân tộc chuẩn (vd "Cao Lan" giữ "Cao Lan", không đổi thành "Sán Chay").
OTHER_ETHNICITY_NAMES = frozenset({"cil", "cill", "cao lan"})


# Nhóm địa phương của dân tộc Cơ Ho (khóa đã _fold: "K'Ho" → "kho", "Lạch" → "lach"). Biểu mẫu Cổng DVC quốc
# gia mới (khai sinh, khai tử, trích lục, cải chính) KHÔNG có option "Khác" để ghi nguyên văn như eForm cũ.
CO_HO_LOCAL_GROUPS = frozenset({"cil", "cill", "chil", "kho", "k ho", "ko ho", "lach"})


def co_ho_local_group(value: str | None) -> str:
    """Nhóm địa phương của Cơ Ho → "Cơ Ho"; giá trị khác trả nguyên văn.

    Chỉ dùng cho biểu mẫu không có option "Khác". Biểu mẫu còn "Khác" thì dùng ethnicity_for_form.
    """
    raw = str(value or "").strip()
    return "Cơ Ho" if _fold(raw) in CO_HO_LOCAL_GROUPS else raw


def ethnicity_for_form(value: str | None) -> tuple[str, str]:
    """(giá trị dropdown, chữ ghi vào ô "Khác").

    Chuẩn hóa biến thể trước (K'Ho → Cơ Ho, H'Mông → Mông (Hmông)). Tên KHÔNG có trong dropdown
    (vd nhóm địa phương "Cill") thì chọn "Khác" và ghi NGUYÊN VĂN chữ trên giấy — không ép sang một
    dân tộc chuẩn mà giấy tờ không ghi.
    """
    raw = str(value or "").strip()
    if not raw:
        return "", ""
    if _fold(raw) in OTHER_ETHNICITY_NAMES:
        return "Khác", raw
    # Nhãn chuẩn "Bru - Vân Kiều" không trùng khóa "bru-van kieu" của danh sách → trước đây rơi vào "Khác".
    if is_bru_van_kieu(raw):
        return "Bru-Vân Kiều", ""
    normalized = normalize_ethnic(raw)
    if _fold_option(normalized) in FORM_ETHNICITIES:
        return normalized, ""
    return "Khác", raw
