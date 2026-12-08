"""Map compact source facts → Form.io data[...] cho Khánh Hòa - xác nhận điều kiện diện tích nhà ở để đăng ký thường trú
(1.013314), theo file mapping "Mapping_XN-cho-o-hop-phap_Mau02_KhanhHoa.xlsx" (27/11/2026).

Form TRÙNG 1.115148 Khánh Hòa nên dùng lại cách dựng hai khối của mapper đó:
  - Chủ hồ sơ = NGƯỜI ĐỀ NGHỊ trên Tờ khai Mẫu 02 (mục I): ownerFullname, ownerIdentityNumber, ownerBirthday,
    ownerPhoneNumber, ownerAddress (MỘT ô chữ: "<chi tiết>, <Phường/Xã>, <Tỉnh>" — nơi cư trú mục I.4 / CCCD).
  - Người nộp: có giấy của người nộp thay (Giấy ủy quyền bên B, hoặc CCCD của người KHÁC chủ hồ sơ) → người đó, BỎ tick
    "Người nộp hồ sơ đồng thời là chủ hồ sơ"; còn lại (tự nộp) → chính chủ hồ sơ, TICK ô đó. Bật "Lấy người nộp theo tờ
    khai" (options.submitterMode) → luôn là người đề nghị.
Ô chữ/ngày giấy tờ không có thì TRẢ VỀ TRỐNG (clear, ô bắt buộc tô đỏ) — cổng đổ sẵn khối người nộp và ngày sinh chủ hồ sơ
theo TÀI KHOẢN đăng nhập; tài khoản chính là người nộp thì giữ khối người nộp của cổng.

"Nội dung yêu cầu giải quyết" ghép tất định theo dữ liệu mẫu của file mapping: mục III.1 của Tờ khai (cụm "địa chỉ nêu
trên" thay bằng địa chỉ chỗ ở hợp pháp mục II.1) + "Tổng số người thuê, mượn, ở nhờ" + "Tổng số diện tích chỗ ở hợp pháp
thuê, mượn, ở nhờ". Không có mục III thì "Đề nghị xác nhận chỗ ở hợp pháp tại địa chỉ <II.1>"; không có gì → tên thủ tục.

Địa chỉ khối người nộp (nation / province / district / address) = CHỖ Ở HỢP PHÁP mục II.1 (người dùng chốt 08/12/2026,
req_acaa4c304899), cả khi tự nộp lẫn nộp thay; không đọc được chỗ ở thì lùi về nơi cư trú của người nộp. Ô ownerAddress
của chủ hồ sơ vẫn là nơi cư trú.

Nơi cư trú chủ hồ sơ ƯU TIÊN Tờ khai mục I.4 (người dùng chốt 04/12/2026, req_c313a60fa390: LLM lấy "Địa chỉ thường trú"
cũ in trên Giấy chứng nhận của chính người đề nghị). Runner gửi OCR qua options["_ocr_text"]; dòng "Nơi cư trú" mục I
của Tờ khai có chữ mà LLM trả địa chỉ khác thì lấy theo dòng đó.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.pipelines._shared.area_remap import _province_known, canonical_province, canonical_ward, remap_area
from app.pipelines.cap_doi_gcn_khanh_hoa.process.mapper import PORTAL_PROVINCE, _person_area, _phone_vn, phone_warning
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import (
    _by_name,
    _date,
    _fold,
    _identity,
    _province,
    _text,
    _ward,
    account_is_applicant,
    submitter_is_declarant,
)
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_khanh_hoa.process.mapper import (
    _BLANK_APPLICANT,
    _BLANK_OWNER,
    _REQUIRED_LABELS,
    _full_address,
)
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_lam_dong.process.mapper import _cccd_issuer, _gender

from .schema import TEN_THU_TUC, UI_COMP_BY_NAME

# Mục III.1 của Tờ khai hay viết "chỗ ở hợp pháp tại địa chỉ nêu trên" → thay bằng địa chỉ mục II.1 (như dữ liệu mẫu).
_HERE =re.compile(r"(?i)địa chỉ\s+(?:nêu|ghi)\s+(?:trên|ở trên)")
# Tiền tố đơn vị hành chính viết thường khi nằm giữa câu ("tại … phường Nha Trang, tỉnh Khánh Hòa").
_ADMIN_PREFIX = re.compile(r"^(Phường|Xã|Thị trấn|Đặc khu|Tỉnh|Thành phố)\b")


def _lower_prefix(text: str | None) -> str | None:
    return _ADMIN_PREFIX.sub(lambda m: m.group(1).lower(), text) if text else None


def sentence_address(area: dict | None) -> str | None:
    """Địa chỉ chỗ ở trong câu: "Số 25 đường Lê Thánh Tôn, phường Nha Trang, tỉnh Khánh Hòa"."""
    if not area:
        return None
    parts = [_text(area.get("diaChi")), _lower_prefix(_ward(area)), _lower_prefix(_province(area))]
    return ", ".join(part for part in parts if part) or None


def _clause(value: Any) -> str | None:
    text = _text(value)
    if not text:
        return None
    text = re.sub(r"(?i)(\d)\s*m2\b", r"\1 m²", text).rstrip(" .")
    return text or None


def request_text(values: dict, home: dict | None) -> str:
    address = sentence_address(home)
    sentences: list[str] = []
    status = _clause(values.get("ToKhai_TinhTrangChoO"))
    if status:
        if address and _HERE.search(status):
            status = _HERE.sub(lambda _m: f"địa chỉ {address}", status, count=1)
        elif address and _fold(_text(home.get("diaChi")) or address) not in _fold(status):
            sentences.append(f"Địa chỉ chỗ ở hợp pháp: {address}")
        sentences.append(status[0].upper() + status[1:])
    elif address:
        sentences.append(f"Đề nghị xác nhận chỗ ở hợp pháp tại địa chỉ {address}")
    people = _clause(values.get("ToKhai_SoNguoiThueMuon"))
    if people:
        sentences.append(f"Tổng số người thuê, mượn, ở nhờ: {people}")
    area = _clause(values.get("ToKhai_DienTichThueMuon"))
    if area:
        sentences.append(f"Tổng số diện tích chỗ ở hợp pháp thuê, mượn, ở nhờ: {area}")
    return ". ".join(sentences) + "." if sentences else TEN_THU_TUC


# ---- Nơi cư trú theo Tờ khai mục I.4 ----
# Khoanh mục "I. THÔNG TIN NGƯỜI ĐỀ NGHỊ" tới mục "II. THÔNG TIN VỀ CHỖ Ở HỢP PHÁP" (so trên chữ đã bỏ dấu).
_SECTION_I_START = re.compile(r"thong tin (?:ve )?nguoi de nghi")
_SECTION_I_END = re.compile(r"^\W*(?:ii|11|ll)\s*[.):]|thong tin ve cho o")
_SECTION_I_MAX_LINES = 30
# Ranh giới tệp / trang của join_ocr_documents: mục I không bao giờ vắt sang, CCCD tệp sau cũng có dòng "Nơi cư trú".
_BOUNDARY = re.compile(r"^(?:={3,}|─{3,}|-{3,}$)")
_RESIDENCE_LABEL_FOLD = re.compile(r"^\W*(?:\d+\s*[.):]\s*)?noi (?:cu tru|thuong tru|o hien (?:tai|nay))\b")
_RESIDENCE_LABEL = re.compile(
    r"(?i)n[ơo]i\s+(?:c[ưu]\s+tr[úu]|th[ưu][ờo]ng\s+tr[úu]|[ởo]\s+hi[ệe]n\s+(?:t[ạa]i|nay))\s*[:：.]?\s*")
# Dòng tiếp theo là mục khác ("5. …", "Số điện thoại: …") chứ không phải phần địa chỉ xuống dòng.
_NEXT_ITEM = re.compile(r"^\W*(?:\d+|[ivx]+)\s*[.)]\s|^[^:]{1,40}:")
_DOT_LEADER = re.compile(r"[.…_]{2,}")
# Có số / chữ chỉ địa danh mới coi là địa chỉ ("Như CCCD", "như trên" thì bỏ, để LLM quyết).
_ADDRESS_HINT = re.compile(r"\d|\b(?:thon|to|xom|ap|khu|duong|pho|ngo|ngach|hem|kiet|so|ban|lang|buon|khom|tdp|kp|"
                           r"phuong|xa|thi tran|dac khu|quan|huyen|tinh|thanh pho|tp)\b")
_UNIT = re.compile(r"(?i)(?<!\w)(phường|xã|thị\s+trấn|đặc\s+khu|quận|huyện|thị\s+xã|thành\s+phố|tỉnh|tp\b\.?|tx\b\.?|p\.)"
                   r"\s*")
_WARD_LABELS = {"phường": "Phường", "p.": "Phường", "xã": "Xã", "thị trấn": "Thị trấn", "đặc khu": "Đặc khu"}
_DISTRICT_KINDS = {"quận", "huyện", "thị xã", "tx", "tx."}
_CITY_KINDS = {"thành phố", "tp", "tp."}


def residence_line(ocr_text: Any) -> str | None:
    """Chữ người dân ghi ở dòng "Nơi cư trú" mục I của Tờ khai Mẫu 02 (kể cả phần xuống dòng); không có → None."""
    lines = [line.strip(" |*#\t") for line in unicodedata.normalize("NFC", str(ocr_text or "")).splitlines()]
    start = next((i for i, line in enumerate(lines) if _SECTION_I_START.search(_fold(line))), None)
    if start is None:
        return None
    end = min(len(lines), start + 1 + _SECTION_I_MAX_LINES)
    for i in range(start + 1, end):
        folded = _fold(lines[i])
        if _SECTION_I_END.search(folded) or _BOUNDARY.match(lines[i]):
            return None
        if not _RESIDENCE_LABEL_FOLD.search(folded):
            continue
        label = _RESIDENCE_LABEL.search(lines[i])
        if label:
            parts = [lines[i][label.end():]]
        elif ":" in lines[i]:
            parts = [lines[i].split(":", 1)[1]]
        else:
            return None
        for line in lines[i + 1:min(end, i + 3)]:
            folded = _fold(line)
            if not line or _BOUNDARY.match(line) or _SECTION_I_END.search(folded) or _NEXT_ITEM.search(folded):
                break
            parts.append(line)
        text = _text(", ".join(_DOT_LEADER.sub(" ", part).strip(" ,;.-–") for part in parts if part.strip(" .…_")))
        return text if text and _ADDRESS_HINT.search(_fold(text)) else None
    return None


def _split_trailing_province(label: str, name: str) -> tuple[str, str]:
    """ "Cam Lâm Khánh Hòa" (thiếu dấu phẩy, thiếu chữ "tỉnh") → ("Cam Lâm", "Khánh Hòa"). Chỉ tách khi cặp tỉnh - phường/xã
    tra được trong danh mục (kể cả qua bảng sáp nhập), để tên phường trùng đuôi tên tỉnh không bị cắt cụt."""
    words = name.split()
    for size in range(min(4, len(words) - 1), 0, -1):
        head, tail = " ".join(words[:-size]), " ".join(words[-size:])
        if not _province_known(tail):
            continue
        area = remap_area({"quocGia": "Việt Nam", "tinh": tail, "xa": f"{label} {head}", "diaChi": ""}) or {}
        if canonical_ward(area.get("tinh"), area.get("xa")):
            return head, tail
    return name, ""


def parse_residence(text: Any) -> dict | None:
    """ "30/11 Phước Tường Phường Nam Nha Trang" / "Tổ 5, phường Phước Long, thành phố Nha Trang, tỉnh Khánh Hòa" →
    {quocGia, tinh, xa, diaChi} (đã quy đổi đơn vị hành chính cũ; thiếu tỉnh thì thử tỉnh cổng)."""
    text = _text(text)
    if not text:
        return None
    matches = list(_UNIT.finditer(text))
    units: list[tuple[str, str, int]] = []
    for index, match in enumerate(matches):
        stop = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        # Tên đơn vị dừng ở dấu phẩy; cụm sau dấu phẩy là tên tỉnh không ghi chữ "tỉnh" ("…, TP Nha Trang, Khánh Hòa").
        name, _comma, rest = text[match.end():stop].partition(",")
        name, rest = name.strip(" ;.-–"), rest.split(",")[0].strip(" ;.-–")
        if name:
            units.append((" ".join(match.group(1).lower().split()), name, match.start()))
        if rest and _province_known(rest):
            units.append(("tỉnh", rest, match.start() + 1))
    # Phường/xã là đơn vị phường/xã CUỐI ("12 đường Xã Đàn, phường Kim Liên"); chi tiết là mọi chữ đứng trước nó.
    wards = [unit for unit in units if unit[0] in _WARD_LABELS]
    ward = wards[-1] if wards else None
    tail = [unit for unit in units if not ward or unit[2] > ward[2]]
    tinh = huyen = ""
    for kind, name, _pos in tail:
        if kind == "tỉnh" or (kind in _CITY_KINDS and canonical_province(name)):
            tinh = name
        elif kind in _DISTRICT_KINDS or kind in _CITY_KINDS:
            huyen = huyen or name
    xa = ""
    if ward:
        ward_name = ward[1]
        if not tinh and not huyen:
            ward_name, tinh = _split_trailing_province(_WARD_LABELS[ward[0]], ward_name)
        xa = f"{_WARD_LABELS[ward[0]]} {ward_name}"
    cut = ward[2] if ward else (tail[0][2] if tail else len(text))
    detail = text[:cut].strip(" ,;.-–")
    if not tinh and huyen:
        # Thành phố / huyện cũ ("thành phố Nha Trang") ở ô tỉnh → remap_area đổi ra tỉnh, tên cũ làm gợi ý cấp huyện.
        tinh = huyen
    area = {"quocGia": "Việt Nam", "tinh": tinh, "xa": xa, "diaChi": detail}
    if huyen and tinh != huyen:
        area["huyen"] = huyen
    if not any((tinh, xa, detail)):
        return None
    # Quy đổi MỘT lần (remap hai lần không an toàn: "Xã Phước Thuận, Ninh Thuận" → "Xã Ninh Phước" lại trùng tên xã cũ
    # của Ninh Hòa). Thiếu tỉnh thì thử tỉnh cổng như _person_area, chỉ nhận khi phường/xã thuộc tỉnh đó.
    result = remap_area(dict(area), allow_diachi_fallback=True) or area
    if not _text(result.get("tinh")) and _text(result.get("xa")):
        candidate = remap_area({**area, "tinh": PORTAL_PROVINCE}, allow_diachi_fallback=True) or {}
        if canonical_ward(candidate.get("tinh"), candidate.get("xa")):
            result = candidate
    return result


def _compact(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", _fold(value))


def _same_detail(a: Any, b: Any) -> bool:
    first, second = _compact(a), _compact(b)
    if not first or not second:
        return False
    short, long = sorted((first, second), key=len)
    return short == long or (len(short) >= 6 and short in long)


def prefer_declared_residence(llm: dict | None, declared: dict | None) -> dict | None:
    """Tờ khai mục I.4 thắng: LLM khớp Tờ khai (chi tiết + phường/xã + tỉnh) thì giữ bản LLM (đã chuẩn hoá từ cả CCCD),
    lệch thì lấy theo Tờ khai — chỉ mượn tỉnh của LLM khi cùng phường/xã."""
    if not declared:
        return llm
    if not llm:
        return declared
    d_detail, d_ward, d_tinh = _text(declared.get("diaChi")), _ward(declared), _province(declared)
    l_ward, l_tinh = _ward(llm), _province(llm)
    detail_ok = not d_detail or _same_detail(d_detail, llm.get("diaChi"))
    # Phường/xã trên dòng OCR đọc lệch, không có trong danh mục mà chi tiết khớp → vẫn tin bản LLM.
    unknown_ward = bool(d_ward) and not canonical_ward(declared.get("tinh") or llm.get("tinh"), declared.get("xa"))
    ward_ok = not d_ward or _fold(d_ward) == _fold(l_ward) or (unknown_ward and detail_ok and bool(l_ward))
    tinh_ok = not d_tinh or _fold(d_tinh) == _fold(l_tinh)
    if detail_ok and ward_ok and tinh_ok:
        return llm
    if not d_tinh and d_ward and ward_ok and l_tinh:
        return {**declared, "tinh": llm.get("tinh")}
    return declared


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()
    rejected_phones: set[str] = set()

    def add(name: str, value: Any, *, default: bool = False) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        comp = UI_COMP_BY_NAME.get(name)
        if not comp:
            return
        item = {"name": name, "comp": comp, "value": value}
        if default:
            item["default"] = True
        out.append(item)
        seen.add(name)

    def phone(value: Any) -> str | None:
        number, rejected = _phone_vn(value)
        if rejected:
            rejected_phones.add(rejected)
        return number

    # Chỗ ở hợp pháp đề nghị xác nhận nằm ở Khánh Hòa (UBND phường/xã của cổng tiếp nhận) → thiếu tỉnh thì thử tỉnh cổng.
    home = _person_area(values.get("ChoO_DiaChi"), (PORTAL_PROVINCE,))

    owner_name = _text(values.get("ChuHoSo_HoTen"))
    owner_identity = _identity(values.get("ChuHoSo_SoDinhDanh"))
    owner = {
        "name": owner_name,
        "identity": owner_identity,
        "birthday": _date(values.get("ChuHoSo_NgaySinh")),
        "gender": _gender(values.get("ChuHoSo_GioiTinh"), owner_identity),
        "phone": phone(values.get("ChuHoSo_DienThoai")),
        "email": _text(values.get("ChuHoSo_Email")),
        "id_date": _date(values.get("ChuHoSo_NgayCapCccd")),
        "id_agency": _cccd_issuer(values.get("ChuHoSo_NoiCapCccd"), values.get("ChuHoSo_NgayCapCccd")),
        # Nơi cư trú hiện tại (thường ở tỉnh khác) — KHÔNG mượn địa chỉ chỗ ở đề nghị xác nhận; Tờ khai mục I.4 thắng
        # CCCD / Giấy chứng nhận.
        "residence": prefer_declared_residence(
            _person_area(values.get("ChuHoSo_ThuongTru"), (PORTAL_PROVINCE,)),
            parse_residence(residence_line((options or {}).get("_ocr_text"))),
        ),
    }

    # Người nộp thay chỉ tính khi thật sự là NGƯỜI KHÁC (LLM có lúc chép lại chính chủ hồ sơ vào object).
    rep = values.get("NguoiNopThay")
    rep = rep if isinstance(rep, dict) else {}
    rep_name = _text(rep.get("hoTen"))
    rep_identity = _identity(rep.get("soDinhDanh"))
    same_as_owner = bool((rep_name and owner_name and _fold(rep_name) == _fold(owner_name))
                         or (rep_identity and owner_identity and rep_identity == owner_identity))
    has_rep = bool(rep_name or rep_identity) and not same_as_owner and not submitter_is_declarant(options, owner_name)

    # ---- Chủ hồ sơ ----
    add("data[ownerFullname]", owner["name"])
    add("data[ownerIdentityNumber]", owner["identity"])
    add("data[ownerBirthday]", owner["birthday"])
    add("data[ownerPhoneNumber]", owner["phone"])
    add("data[ownerAddress]", _full_address(owner["residence"]))
    add("data[isOwnerDossier]", not has_rep)

    # ---- Người nộp ----
    if has_rep:
        # Hai người khác nhau → không mượn SĐT/email/nơi ở của chủ hồ sơ cho người đi nộp thay.
        sub = {
            "name": rep_name,
            "identity": rep_identity,
            "birthday": _date(rep.get("ngaySinh")),
            "gender": _gender(rep.get("gioiTinh"), rep_identity),
            "phone": phone(rep.get("dienThoai")),
            "email": None,
            "id_date": _date(rep.get("ngayCapCccd")),
            "id_agency": _cccd_issuer(rep.get("noiCapCccd"), rep.get("ngayCapCccd")),
            "residence": _person_area(rep.get("thuongTru"), (PORTAL_PROVINCE,)),
        }
    else:
        sub = owner
    add("data[fullname]", sub["name"])
    add("data[birthday]", sub["birthday"])
    add("data[gender]", sub["gender"])
    add("data[email]", sub["email"])
    add("data[phoneNumber]", sub["phone"])
    add("data[identityNumber]", sub["identity"])
    add("data[identityDate]", sub["id_date"])
    add("data[identityAgency]", sub["id_agency"])
    add("data[noidungyeucaugiaiquyet]", request_text(values, home))
    add("data[chonDoiTuong]", "Cá nhân", default=True)
    # Địa chỉ khối người nộp = CHỖ Ở HỢP PHÁP mục II.1 (người dùng chốt 08/12/2026, req_acaa4c304899), KHÔNG phải nơi cư
    # trú mục I.4 của người đề nghị; Tờ khai không đọc được chỗ ở thì mới lùi về nơi cư trú của người nộp.
    usable = lambda area: bool(area and (_text(area.get("xa")) or _text(area.get("diaChi"))))  # noqa: E731
    residence = home if usable(home) else sub["residence"]
    # Chỉ có tỉnh mà thiếu cả phường/xã lẫn chi tiết thì nhiều khả năng là tỉnh đoán → bỏ cả cụm.
    if usable(residence):
        add("data[nation]", residence.get("quocGia") or "Việt Nam", default=True)
        add("data[province]", _province(residence))
        ward = _ward(residence)
        add("data[district]", ward)
        add("data[address]", _text(residence.get("diaChi")))
        tinh = _text(residence.get("tinh"))
        if ward and tinh and not canonical_ward(tinh, ward):
            warnings.append(f"Phường/xã '{ward}' (người nộp) không có trong danh mục {_province(residence)} — cán bộ "
                            "chọn lại.")

    if not owner_name or not owner_identity:
        warnings.append("Thiếu họ tên/số định danh người đề nghị từ Tờ khai Mẫu 02 hoặc CCCD.")
    if not home:
        warnings.append("Chưa đọc được địa chỉ chỗ ở hợp pháp (Tờ khai mục II.1) — nội dung yêu cầu thiếu địa chỉ, cán "
                        "bộ kiểm tra lại.")
    warnings.extend(phone_warning(rejected_phones))

    # ---- Ô giấy tờ không có → trả về TRỐNG (cổng đổ sẵn theo tài khoản) ----
    keep_applicant = account_is_applicant(options, sub["identity"])
    missing = [label for name, label in _REQUIRED_LABELS.items()
               if name not in seen and not (keep_applicant and name in _BLANK_APPLICANT + ("data[province]",
                                                                                         "data[district]"))]
    if missing:
        warnings.append("Ô bắt buộc chưa có trong giấy tờ: " + "; ".join(missing) + " — đã để trống, cán bộ nhập tay.")
    for name in _BLANK_APPLICANT + _BLANK_OWNER:
        if name in seen or (keep_applicant and name in _BLANK_APPLICANT):
            continue
        item = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": "", "clear": True}
        if name in _REQUIRED_LABELS:
            item["markEmpty"] = True
        out.append(item)
        seen.add(name)
    return out, warnings
