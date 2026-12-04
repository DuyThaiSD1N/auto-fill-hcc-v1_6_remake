"""Map compact marriage facts (có yếu tố nước ngoài) to legacy x-* UI fields.

Khác ket_hon nội địa: KHÔNG mặc định quốc tịch = Việt Nam, KHÔNG mặc định nơi cư trú = trong nước.
Bên nước ngoài → radio cư trú "2" (Khác) + ô NuocNgoai (quốc gia + địa chỉ), loại giấy tờ = "Hộ chiếu" hoặc "Giấy tờ khác...".
"""

import re
import unicodedata

from app.pipelines._shared.area_remap import city_province_area
from app.pipelines._shared.formatting import upper_person_name
from app.pipelines._shared.nationality import normalize_nationality
from app.pipelines._shared.tai_khoan import (
    account_context,
    apply_account_marriage,
    is_account_person,
    matches_account,
)
from app.pipelines._shared.compact_agent.issuer import (
    ISSUER_BO_CONG_AN,
    ISSUER_CUC,
    default_issuer,
    id_doc_type,
    normalize_issuer,
)
from app.pipelines.ket_hon_nuoc_ngoai.process.schema import UI_COMP_BY_NAME

# Loại giấy tờ cho giấy tờ NƯỚC NGOÀI — PHẢI khớp ĐÚNG text option dropdown (ô có tìm kiếm, gõ
# chuỗi lệch sẽ lọc ra 0 kết quả → không chọn được). Dropdown hiện có: Căn cước công dân, Chứng minh nhân
# dân, Hộ chiếu, Thẻ căn cước, Giấy chứng nhận căn cước, Các loại giấy tờ tùy thân khác (option cũ "Giấy tờ
# khác bao gồm các giấy tờ có dán" không còn: chưa lần nào chọn được). Thẻ căn cước / chứng minh thư nước
# ngoài → "Chứng minh nhân dân"; giấy khác (thẻ cử tri...) → option "khác" + ô tên giấy tờ.
FOREIGN_ID_CARD_DOC_TYPE = "Chứng minh nhân dân"
FOREIGN_DOC_TYPE = "Các loại giấy tờ tùy thân khác"
_FOREIGN_ID_CARD_HINTS = ("chung minh", "can cuoc", "identity card", "id card", "identification card", "居民身份证",
                          "身份证")
# Hộ chiếu nước ngoài có option RIÊNG trong dropdown → chọn thẳng, không qua "Giấy tờ khác..." (chọn
# "Hộ chiếu" thì cổng không mở ô tên giấy tờ TenGiayTo_*).
PASSPORT_DOC_TYPE = "Hộ chiếu"

# Category tình trạng hôn nhân (LLM trả) → ĐÚNG text option dropdown.
# CỐ Ý KHÔNG có "dang_co_vo_chong": người đi đăng ký kết hôn luôn độc thân → nếu LLM lỡ trả
# "đang có vợ/chồng" (bịa từ ngữ cảnh) thì .get() ra None → DROP tất định.
_MARITAL_STATUS = {
    "chua_ket_hon": "Hiện tại chưa đăng ký kết hôn với ai",
    "ly_hon": "Đã đăng ký kết hôn hoặc đã có vợ/chồng nhưng đã ly hôn; hiện tại chưa đăng ký kết hôn với ai",
    "goa": "Đã đăng ký kết hôn hoặc đã có vợ/chồng nhưng vợ/chồng đã chết; hiện tại chưa đăng ký kết hôn với ai",
}


def _fold(value) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text.replace("Đ", "D").replace("đ", "d")).strip().lower()


def _is_vn(value) -> bool:
    return _fold(value) in ("viet nam", "vietnam", "vn")


_DAN_TOC_CANON = {"mong": "Mông", "hmong": "Mông (Hmông)"}
# Quốc tịch Đài Loan: giấy ghi "Trung Hoa Dân Quốc" (Republic of China) hoặc dính chữ "Trung Quốc(Đài Loan)"; Mexico.
# Giá trị = đúng chữ option danh mục quốc gia của cổng.
_TAIWAN = "Trung Quốc (Đài Loan)"
_MEXICO = "Mê-hi-cô (Mexican)"
_NATIONALITY_FIX = {"trung hoa dan quoc": _TAIWAN, "republic of china": _TAIWAN, "trung quoc(dai loan)": _TAIWAN,
                    "trung quoc (dai loan)": _TAIWAN, "dai loan": _TAIWAN, "taiwan": _TAIWAN,
                    "mexico": _MEXICO, "mexican": _MEXICO, "mexicana": _MEXICO, "me-hi-co": _MEXICO,
                    # Tờ khai người Hàn Quốc hay ghi tên nước bằng tiếng Anh như trên hộ chiếu.
                    "republic of korea": "Hàn Quốc", "korea, republic of": "Hàn Quốc", "korea republic of": "Hàn Quốc",
                    "korea (republic of)": "Hàn Quốc", "south korean": "Hàn Quốc", "dai han dan quoc": "Hàn Quốc"}

# Cột tờ khai bù vào nhóm nhân thân Nam_*/Nu_* khi hồ sơ không có giấy tờ tùy thân của người đó (thường là bên nước
# ngoài chỉ có tờ khai) mà LLM bỏ trống cả nhóm.
_DECLARATION_KEYS = ("HoTen", "NgaySinh", "DanToc", "QuocTich", "NoiCuTru", "TenGiayTo", "NgayCap", "NoiCap",
                     "SoLanKetHon")
# Có giấy tờ tùy thân mà nhóm vẫn thiếu những dòng này thì cũng lấy theo tờ khai (giấy tờ không ghi số lần kết hôn).
_DECLARATION_GAP_KEYS = ("QuocTich", "NoiCuTru", "SoLanKetHon")
# Căn cứ để biết người đó là người Việt hay người nước ngoài; không có thì không đoán quốc tịch / loại giấy tờ.
_ORIGIN_KEYS = ("QuocTich", "NoiCuTru", "NoiCap", "TenGiayTo")
# Số giấy tờ trong dòng "Giấy tờ tùy thân" của tờ khai ("Hộ chiếu : M12345678 Ngày cấp: ..."): chữ cái đầu (hộ
# chiếu) + từ 5 chữ số, không lấy ngày tháng.
_ID_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{0,3}\d[A-Za-z0-9]{4,}(?![A-Za-z0-9])")


def _id_number(value) -> str:
    raw = str(value or "").strip()
    for match in _ID_TOKEN_RE.finditer(raw):
        if sum(ch.isdigit() for ch in match.group(0)) >= 5:
            return match.group(0)
    return raw


def _nationality(value) -> str:
    fixed = _NATIONALITY_FIX.get(_fold(value))
    return fixed or normalize_nationality(value, default="", exact_only=True)

# Option cuối của dropdown dân tộc; chọn nó thì cổng mở ô nhập "Nhập dân tộc:" ngay bên cạnh.
DAN_TOC_KHAC = "Khác"

# Ô "Cơ quan cấp" hỏi CƠ QUAN, không hỏi địa danh. Hộ chiếu in HAI dòng dễ lẫn: "Nơi cấp"/"Place
# of issue" chỉ là tỉnh/thành (vd "Giang Tô"), còn "Cơ quan có thẩm quyền cấp hộ chiếu" mới là thứ
# cần điền (vd "Cục Quản lý Di dân Quốc gia nước Cộng hòa Nhân dân Trung Hoa"). Field tên "NoiCap"
# kéo agent bám nhầm dòng đầu, nên phải có chốt chặn không phụ thuộc agent.
#
# Tên CƠ QUAN ở mọi nước đều mang một từ chỉ VAI TRÒ; một địa danh trơ trọi thì không có từ nào.
_ISSUER_ROLE_MARKERS = (
    "cuc", "bo ", "so tu phap", "cong an", "co quan", "uy ban", "canh sat", "vien kiem sat",
    "ministry", "department", "administration", "authority", "bureau", "immigration", "police",
)


def _looks_like_issuer(value) -> bool:
    """Chuỗi này là tên CƠ QUAN hay chỉ là một địa danh."""
    folded = _fold(value)
    return bool(folded) and any(marker in folded for marker in _ISSUER_ROLE_MARKERS)


def _normalize_dan_toc(value):
    raw = str(value or "").strip()
    if not raw:
        return raw
    key = _fold(raw).replace("'", "").replace("’", "").replace(" ", "")
    return _DAN_TOC_CANON.get(key, raw)


def _by_name(fields: list[dict]) -> dict:
    return {f["name"]: f["value"] for f in fields if f.get("value") not in (None, "", {}, [])}


def _strip_admin_prefix(value):
    text = str(value or "").strip()
    return re.sub(r"^(xã|phường|thị trấn|tt\.?)\s+", "", text, flags=re.IGNORECASE).strip()


def _area(value):
    """Object cư trú thô {quocGia,tinh,xa,diaChi}; KHÔNG mặc định quocGia = Việt Nam."""
    if not isinstance(value, dict):
        return None
    out = {
        "quocGia": value.get("quocGia") or value.get("quoc_gia") or "",
        "tinh": value.get("tinh") or value.get("tỉnh") or "",
        "xa": _strip_admin_prefix(value.get("xa") or value.get("xã") or value.get("phuong") or value.get("phường")),
        "diaChi": value.get("diaChi") or value.get("dia_chi") or value.get("diachi") or "",
    }
    if not out["tinh"] and not out["xa"] and not out["diaChi"] and not out["quocGia"]:
        return None
    return city_province_area(out)


def _digits(value) -> str:
    return re.sub(r"\D", "", str(value or ""))


def _names_align(a, b) -> bool:
    """Cùng một tên, cho phép lệch MỘT ký tự ở MỘT tiếng (mức sai của OCR chữ viết tay)."""
    words_a, words_b = _fold(a).split(), _fold(b).split()
    if not words_a or not words_b:
        return False
    if words_a == words_b:
        return True
    if len(words_a) != len(words_b) or len(words_a) < 2:
        return False
    diff = [(x, y) for x, y in zip(words_a, words_b) if x != y]
    if len(diff) != 1:
        return False
    x, y = diff[0]
    if len(x) == len(y):
        return sum(p != q for p, q in zip(x, y)) == 1
    short, long = sorted((x, y), key=len)
    return len(long) - len(short) == 1 and any(long[:i] + long[i + 1:] == short for i in range(len(long)))


def _ids_close(a: str, b: str) -> bool:
    """Hai số giấy tờ khớp, hoặc chỉ lệch mức OCR (một chữ số / rơi 1–2 chữ số)."""
    if a == b:
        return True
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    short, long = sorted((a, b), key=len)
    if not 0 < len(long) - len(short) <= 2:
        return False
    it = iter(long)
    return all(ch in it for ch in short)


def _card_is_other_person(card_name, card_id, declared_name, declared_id) -> bool:
    """TH1: giấy tờ tùy thân lệch CẢ họ tên lẫn số so với tờ khai → của người khác.

    Trùng số (TH2) hoặc chỉ lệch một trong hai (thường do OCR chữ viết tay) thì vẫn là cùng người.
    """
    if not declared_name or not card_name or _names_align(card_name, declared_name):
        return False
    card_digits, declared_digits = _digits(card_id), _digits(declared_id)
    return not (card_digits and declared_digits and _ids_close(card_digits, declared_digits))


def _ui_field(name: str, value) -> dict | None:
    comp = UI_COMP_BY_NAME.get(name)
    return {"name": name, "comp": comp, "value": value} if comp else None


def _vn_area(value):
    area = _area(value)
    return {**area, "quocGia": area["quocGia"] or "Việt Nam"} if area else None


def enrich(fields: list[dict], options: dict | None = None) -> list[dict]:
    values = _by_name(fields)
    out: list[dict] = []
    seen: set[str] = set()

    def add(name: str, value, default: bool = False) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        comp = UI_COMP_BY_NAME.get(name)
        if not comp:
            return
        field = {"name": name, "comp": comp, "value": value}
        if default:
            field["default"] = True
        out.append(field)
        seen.add(name)

    def hon_nhan(src: str, dst: str) -> None:
        # Tình trạng hôn nhân + số lần kết hôn (suy 2 chiều).
        status_cat = _fold(values.get(f"{src}_TinhTrangHonNhan")).replace(" ", "_")
        status_label = _MARITAL_STATUS.get(status_cat)
        so_lan = str(values.get(f"{src}_SoLanKetHon") or "").strip()
        # Tờ khai ghi kết hôn lần thứ nhất = chưa từng đăng ký kết hôn → tình trạng chỉ có thể là
        # "chưa đăng ký kết hôn với ai" (như ket_hon nội địa). LLM từng chép quyết định ly hôn của
        # bên kia sang bên kết hôn lần đầu → bỏ luôn khối ly hôn.
        if so_lan == "1":
            status_cat = "chua_ket_hon"
            status_label = _MARITAL_STATUS[status_cat]
        # Chưa kết hôn (theo giấy xác nhận) → suy số lần kết hôn = 1 nếu tờ khai không ghi.
        if not so_lan and status_cat == "chua_ket_hon":
            so_lan = "1"
        # Ngược lại: tờ khai ghi lần 1 mà chưa có tình trạng → suy "chưa đăng ký kết hôn với ai".
        if not status_label and so_lan == "1":
            status_label = _MARITAL_STATUS["chua_ket_hon"]
        add(f"SoLanKetHon_{dst}", so_lan or None)
        add(f"LoaiTinhTrangHonNhan_{dst}", status_label)

        # Đã ly hôn → cổng hiện thêm khối "Số bản án/Quyết định ly hôn" (số, ngày cấp, cơ quan cấp).
        # Add SAU dropdown tình trạng hôn nhân vì khối này chỉ được render khi dropdown vừa chọn xong.
        if status_cat == "ly_hon":
            decision = {
                "soBanAnQuyetDinhLyHon": values.get(f"{src}_BanAnLyHon_So"),
                "ngayCapBanAnQuyetDinhLyHon": values.get(f"{src}_BanAnLyHon_Ngay"),
                "coQuanCapBanAnQuyetDinhLyHon": values.get(f"{src}_BanAnLyHon_CoQuan"),
            }
            decision = {k: v for k, v in decision.items() if v}
            if decision:
                add(f"TTHN_LyHon{dst}", decision)

    def add_person(src: str, dst: str) -> None:
        has_card = bool(values.get(f"{src}_SoDinhDanh") or values.get(f"{src}_HoTen"))
        # LLM hay bỏ trống cả nhóm Nam_*/Nu_* của người KHÔNG có giấy tờ tùy thân trong hồ sơ (chỉ có tờ khai, vd bên
        # Hàn Quốc của req_62e9d515c2b7: chỉ còn họ tên / số / ngày sinh, quốc tịch / hộ chiếu / nơi cư trú bỏ trống)
        # → bù cả nhóm theo cột tờ khai. Có giấy tờ thì chỉ bù dòng giấy tờ không ghi.
        declared = f"ToKhai{src}"
        if not has_card and values.get(f"{declared}_SoGiayTo"):
            values[f"{src}_SoDinhDanh"] = _id_number(values[f"{declared}_SoGiayTo"])
        for key in (_DECLARATION_GAP_KEYS if has_card else _DECLARATION_KEYS):
            if not values.get(f"{src}_{key}") and values.get(f"{declared}_{key}"):
                values[f"{src}_{key}"] = values[f"{declared}_{key}"]
        if not (values.get(f"{src}_SoDinhDanh") or values.get(f"{src}_HoTen")):
            return
        if not has_card and not any(values.get(f"{src}_{key}") for key in _ORIGIN_KEYS):
            # Tờ khai cũng không có quốc tịch / nơi cư trú / giấy tờ → chỉ điền họ tên / số giấy tờ / ngày sinh; không
            # đoán loại giấy tờ, quốc tịch, nơi cư trú khi không có căn cứ.
            add(f"HoTen{dst}", upper_person_name(values.get(f"{src}_HoTen")))
            add(f"SoDinhDanh_{dst}", values.get(f"{src}_SoDinhDanh"))
            add(f"SoGiayToDinhDanh_{dst}", values.get(f"{src}_SoDinhDanh"))
            add(f"NgaySinh{dst}", values.get(f"{src}_NgaySinh"))
            hon_nhan(src, dst)
            return

        # Giấy tờ / tờ khai ghi tên thường gọi ("Mỹ") còn danh mục quốc gia của cổng dùng tên chính thức
        # ("Hoa Kỳ") → không khớp option nào.
        quoc_tich = _nationality(values.get(f"{src}_QuocTich"))
        area = _area(values.get(f"{src}_NoiCuTru"))
        if area and area.get("quocGia"):
            area["quocGia"] = _nationality(area["quocGia"])
        res_country = area.get("quocGia") if area else ""
        issuer_raw = values.get(f"{src}_NoiCap")
        vn_issuer = normalize_issuer(issuer_raw) in (ISSUER_BO_CONG_AN, ISSUER_CUC)

        # Xác định người NƯỚC NGOÀI: quốc tịch hoặc quốc gia cư trú khác Việt Nam.
        # Giấy tờ do cơ quan VN cấp (Bộ Công an/Cục Cảnh sát) → coi là người Việt (ghi đè).
        foreign = False
        if quoc_tich and not _is_vn(quoc_tich):
            foreign = True
        if res_country and not _is_vn(res_country):
            foreign = True
        if vn_issuer:
            foreign = False

        # TH1 — CHỈ bên người Việt: giấy tờ lệch CẢ tên lẫn số so với tờ khai → của người khác, nhân
        # thân theo tờ khai, bỏ ngày cấp/nơi cấp, tô vàng. Bên nước ngoài không xét: tờ khai ghi tên
        # phiên âm tiếng Việt nên tên LUÔN lệch hộ chiếu, chỉ còn số — OCR hỏng số là thành nhầm người.
        side = src
        card_other = not foreign and _card_is_other_person(
            values.get(f"{src}_HoTen"), values.get(f"{src}_SoDinhDanh"),
            values.get(f"ToKhai{side}_HoTen"), values.get(f"ToKhai{side}_SoGiayTo"),
        )
        ho_ten, so_giay_to, ngay_sinh = (
            (values.get(f"ToKhai{side}_HoTen"), values.get(f"ToKhai{side}_SoGiayTo"), values.get(f"ToKhai{side}_NgaySinh"))
            if card_other
            else (values.get(f"{src}_HoTen"), values.get(f"{src}_SoDinhDanh"), values.get(f"{src}_NgaySinh"))
        )
        if card_other:
            issuer_raw = None
            values.pop(f"{src}_NgayCap", None)

        add(f"HoTen{dst}", upper_person_name(ho_ten), card_other)
        add(f"SoDinhDanh_{dst}", so_giay_to, card_other)
        add(f"SoGiayToDinhDanh_{dst}", so_giay_to, card_other)
        add(f"NgaySinh{dst}", ngay_sinh, card_other)
        add(f"NgayCapDD_{dst}", values.get(f"{src}_NgayCap"))
        # Dropdown dân tộc chỉ có 54 DÂN TỘC VIỆT NAM, nên dân tộc của người mang quốc tịch nước
        # ngoài không bao giờ có option khớp. Khớp gần đúng còn tệ hơn bỏ trống: "Hán" bị cổng gom
        # vào option "Hoa" — đúng nghĩa dân tộc học nhưng SAI so với giấy tờ đang cầm. Đúng cách là
        # chọn "Khác" rồi ghi nguyên văn vào ô nhập kề bên.
        # Chỉ xét QUỐC TỊCH, không xét `foreign`: người Việt cư trú ở nước ngoài vẫn mang dân tộc
        # Việt Nam bình thường, phải giữ nguyên option trong dropdown.
        # Agent hay bỏ trống Nam_DanToc của người nước ngoài khi tờ khai ghi trùng tên dân tộc VN
        # ("Hoa") → lấy cột dân tộc chép nguyên văn từ tờ khai.
        dan_toc = _normalize_dan_toc(values.get(f"{src}_DanToc") or values.get(f"ToKhai{side}_DanToc"))
        if quoc_tich and not _is_vn(quoc_tich):
            # Hồ sơ KHÔNG ghi dân tộc thì để TRỐNG cả dropdown: chọn sẵn "Khác" khi không có gì để
            # gõ vào ô kề bên chỉ tạo ra một lựa chọn không có căn cứ trong giấy tờ. Có ghi mới chọn
            # "Khác" rồi ghi nguyên văn — ô nhập chỉ được cổng render SAU khi dropdown chọn "Khác"
            # nên phải phát ngay sau nó.
            if dan_toc:
                add(f"DanToc{dst}", DAN_TOC_KHAC)
                add(f"NhapDanToc{dst}Khac", dan_toc)
        else:
            add(f"DanToc{dst}", dan_toc)

        if foreign:
            # Hộ chiếu (theo tên giấy tờ, hoặc dòng "Giấy tờ tùy thân" trên tờ khai "Hộ chiếu số: ...")
            # → option "Hộ chiếu". Giấy tờ nước ngoài khác: loại = "Giấy tờ khác..." + ô tên giấy tờ =
            # tên giấy tờ thật. Form thật đặt name TenGiayTo_* (x-select-area) — không có ô NhapTenGiayTo_*.
            ten_giay_to = values.get(f"{src}_TenGiayTo")
            doc_hint = _fold(ten_giay_to or values.get(f"ToKhai{side}_SoGiayTo"))
            if "ho chieu" in doc_hint or "passport" in doc_hint:
                add(f"LoaiGiayToDinhDanh_{dst}", PASSPORT_DOC_TYPE)
            elif any(hint in doc_hint or hint in str(ten_giay_to or "") for hint in _FOREIGN_ID_CARD_HINTS):
                add(f"LoaiGiayToDinhDanh_{dst}", FOREIGN_ID_CARD_DOC_TYPE)
            elif ten_giay_to:
                # Không đọc được tên giấy thì để trống loại giấy tờ: không đoán.
                add(f"LoaiGiayToDinhDanh_{dst}", FOREIGN_DOC_TYPE)
                add(f"TenGiayTo_{dst}", ten_giay_to)
            # Giữ NGUYÊN VĂN (không chuẩn hóa về cơ quan VN), nhưng chỉ khi đó thật sự là tên
            # một cơ quan. Đọc nhầm ra địa danh thì để TRỐNG cho người dùng gõ: ô đỏ còn hơn một
            # cái tên tỉnh nằm chình ình ở ô "Cơ quan cấp" mà người soát hồ sơ dễ cho qua.
            add(f"NoiCapDD_{dst}", issuer_raw if _looks_like_issuer(issuer_raw) else None)
            add(f"QuocTich{dst}", quoc_tich)  # KHÔNG mặc định
            add(f"LoaiCuTru_{dst}", "Thường trú")  # foreign vẫn mặc định Thường trú
            # Cư trú: radio "2" (Khác) + ô NuocNgoai {quốc gia, địa chỉ đầy đủ}.
            add(f"NoiCuTru_{dst}", "2")
            if area:
                full_addr = ", ".join(p for p in (area["diaChi"], area["xa"], area["tinh"]) if p)
                add(f"NoiCuTru_{dst}_NuocNgoai", {"quocGia": area["quocGia"], "diaChi": full_addr})
        else:
            issuer = normalize_issuer(issuer_raw) or default_issuer(values.get(f"{src}_NgayCap"))
            add(f"LoaiGiayToDinhDanh_{dst}", id_doc_type("Căn cước", issuer))
            # TH1: không có ngày cấp/nơi cấp của đúng người → không đoán cơ quan cấp.
            add(f"NoiCapDD_{dst}", None if card_other else issuer)
            add(f"QuocTich{dst}", quoc_tich or "Việt Nam")  # giấy tờ VN → Việt Nam
            add(f"LoaiCuTru_{dst}", "Thường trú")
            if area:
                vn_area = {**area, "quocGia": area["quocGia"] or "Việt Nam"}
                add(f"NoiCuTru_{dst}", "1")
                add(f"NoiCuTru_{dst}_TrongNuoc", vn_area)

        hon_nhan(src, dst)

    add_person("Nu", "BenNu")
    add_person("Nam", "BenNam")
    out = apply_account_marriage(out, options, _ui_field, _vn_area,
                                 lambda issuer: id_doc_type("Căn cước", issuer))
    return _clear_account_prefill(out, values, options)


_SIDE_BY_GENDER = {"Nam": ("BenNam", "Nam"), "Nữ": ("BenNu", "Nu")}


def _clear_account_prefill(out: list[dict], values: dict, options: dict | None) -> list[dict]:
    """Cổng đổ sẵn nhân thân tài khoản đăng nhập vào khối bên cùng giới (dân tộc, quốc tịch, loại giấy tờ, ngày cấp,
    cơ quan cấp). Khối đó điền theo NGƯỜI KHÁC mà hồ sơ không có ô nào đó → ô còn giá trị của tài khoản, ghép nhầm sang
    người này (req_62e9d515c2b7: người Hàn Quốc mang dân tộc "Kinh" của tài khoản): gửi lệnh xoá cho ô trống.

    Ngày cấp xoá như kết hôn trong nước. Dân tộc / loại giấy tờ / cơ quan cấp chỉ xoá khi người đó là người nước ngoài
    (quốc tịch nước ngoài hoặc cư trú ở nước ngoài) — người Việt luôn được mapper điền hai ô sau. Không xoá gì khi một
    giấy của bên đó (giấy tờ tùy thân, tờ khai) khớp chủ tài khoản."""
    account = account_context(options)
    side, src = _SIDE_BY_GENDER.get(account.get("GioiTinh"), (None, None))
    if not side or not (account.get("HoTen") or account.get("SoDinhDanh")):
        return out
    filled = {f["name"]: f.get("value") for f in out}
    name, number = filled.get(f"HoTen{side}"), filled.get(f"SoDinhDanh_{side}")
    if not (name or number) or is_account_person(account, name, number, filled.get(f"NgaySinh{side}")):
        return out
    for prefix in (src, f"ToKhai{src}"):
        card_name = values.get(f"{prefix}_HoTen")
        card_number = values.get(f"{prefix}_SoDinhDanh") or values.get(f"{prefix}_SoGiayTo")
        if (card_name or card_number) and matches_account(account, card_name, card_number,
                                                          values.get(f"{prefix}_NgaySinh")):
            return out
    names = [f"NgayCapDD_{side}"] if account.get("NgayCap") else []
    quoc_tich = filled.get(f"QuocTich{side}")
    if (quoc_tich and not _is_vn(quoc_tich)) or filled.get(f"NoiCuTru_{side}") == "2":
        names += [f"DanToc{side}", f"LoaiGiayToDinhDanh_{side}", f"NoiCapDD_{side}"]
    clears = [{"name": n, "comp": UI_COMP_BY_NAME[n], "value": "", "clear": True} for n in names if n not in filled]
    return [*out, *clears]
