"""Map compact facts → UI field cho e-form Bắc Ninh 2881 (1.115474 đăng ký tài sản gắn liền với thửa đất đã cấp GCN).

Theo mapping Excel 14/12/2026:
- "- Tên" = HỌ TÊN + ", sinh năm YYYY" (họ tên ưu tiên CCCD rồi Đơn; năm sinh CCCD rồi Đơn / GCN).
- Giấy tờ nhân thân, địa chỉ chép nguyên văn Đơn (địa chỉ giữ cả "(nay là …)"); Đơn thiếu giấy tờ thì ghép từ CCCD.
- Mã số thuế: Đơn ghi thì theo Đơn, không thì số định danh cá nhân (MST cá nhân từ 01/7/2025).
- Mục II nguyên văn đủ các gạch đầu dòng (textarea); mục IV (4) trở đi gộp vào ô (3) vì eForm chỉ có ô (2), (3).
- Người nhận kết quả (khối dự phòng nkqChuHoSo) = người đứng Đơn.
Khối ủy quyền (purpose "authorized_person") dùng chung ``enrich_authorized`` / ``authorized_subject`` của 1.115460.
"""

import re

from app.pipelines._shared.compact_agent.issuer import normalize_issuer
from app.pipelines.dang_ky_bien_dong_doi_ten_nguoi_su_dung_dat_bac_ninh.process.mapper import (  # noqa: F401
    _DATE_RE,
    _address_detail,
    _by_name,
    _digits,
    _flatten_address,
    _text,
    authorized_subject,
    enrich_authorized,
)
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_bac_ninh.process import schema as S

_YEAR_RE = re.compile(r"(?:19|20)\d{2}")
_SINH_NAM_RE = re.compile(r"(?:sinh\s*năm|năm\s*sinh|sinh\s*ngày)\s*:?\s*(?:\d{1,2}[/.-]\d{1,2}[/.-])?((?:19|20)\d{2})",
                          re.IGNORECASE)
_DANH_XUNG_RE = re.compile(r"^(?:ông|bà|ông\s*/\s*bà|ông,\s*bà)\s*:?\s+", re.IGNORECASE)
_FOOTNOTE_RE = re.compile(r"^\s*\(\s*\d+\s*\)\s*:?\s*|\s*\(\s*\d+\s*\)\s*$")
_BULLET_RE = re.compile(r"^[-–+•]\s*")
_NUMBER_PREFIX_RE = re.compile(r"^\(\s*\d+\s*\)\s*")


def _year(value) -> str | None:
    m = _YEAR_RE.search(str(value or ""))
    return m.group(0) if m else None


def _name_year_from_don(value) -> tuple[str | None, str | None]:
    """Dòng "- Tên" Đơn "NGUYỄN VĂN A, sinh năm 1980" → ("NGUYỄN VĂN A", "1980")."""
    text = _FOOTNOTE_RE.sub("", _text(value) or "")
    if not text:
        return None, None
    m = _SINH_NAM_RE.search(text)
    name = re.split(r"[,;]", text, maxsplit=1)[0]
    name = _DANH_XUNG_RE.sub("", name).strip(" :.")
    return name or None, m.group(1) if m else None


def _ten(v: dict) -> str | None:
    don_name, don_year = _name_year_from_don(v.get("Don_Ten"))
    name = _text(v.get("Cccd_HoTen")) or don_name
    if not name:
        return None
    name = _DANH_XUNG_RE.sub("", name).strip(" :.")
    year = _year(v.get("Cccd_NamSinh")) or don_year
    return f"{name}, sinh năm {year}" if year else name


def _giay_to(v: dict, so_dd: str | None) -> str | None:
    """Nguyên văn Đơn; Đơn không ghi thì ghép từ CCCD ("Thẻ căn cước số … do Bộ Công an cấp ngày …")."""
    text = _FOOTNOTE_RE.sub("", _text(v.get("Don_GiayToNhanThan")) or "")
    if text:
        return text
    if not so_dd:
        return None
    noi_cap = _text(v.get("Cccd_NoiCap"))
    noi_cap = normalize_issuer(noi_cap) if noi_cap else None
    loai = "Thẻ căn cước" if noi_cap and "bộ công an" in noi_cap.lower() else "Căn cước công dân"
    out = f"{loai} số {so_dd}"
    if noi_cap:
        out += f" do {noi_cap} cấp"
    ngay = _text(v.get("Cccd_NgayCap"))
    if ngay and _DATE_RE.fullmatch(ngay):
        out += f" ngày {ngay}" if noi_cap else f" cấp ngày {ngay}"
    return out


def _noi_dung_lines(value) -> list[str]:
    """Mục II nhiều gạch đầu dòng: mỗi gạch một dòng; dòng không mở bằng gạch là chữ bị ngắt dòng → nối vào dòng trước.
    Đơn không có gạch đầu dòng nào thì giữ nguyên từng dòng."""
    raw = [" ".join(line.replace("…", " ").split()) for line in str(value or "").replace("\r", "\n").split("\n")]
    raw = [re.sub(r"(?:\s*\.){2,}\s*$", "", line).strip() for line in raw]
    raw = [line for line in raw if line and line not in ("-", "–")]
    if not any(_BULLET_RE.match(line) for line in raw):
        return raw
    out: list[str] = []
    for line in raw:
        if out and not _BULLET_RE.match(line):
            out[-1] = f"{out[-1]} {line}"
        else:
            out.append(line)
    return out


def _giay_to_item(value) -> str | None:
    text = _NUMBER_PREFIX_RE.sub("", _text(value) or "")
    return text.strip(" ;,") or None


def _giay_to_3(v: dict) -> str | None:
    """Ô (3) = mục (3) của Đơn; (4), (5)… nối sau "; (4) …" (eForm không có ô riêng)."""
    them = v.get("Don_GiayToThem")
    if isinstance(them, str):
        them = [p for p in re.split(r"\s*;\s*(?=\(\s*\d+\s*\))", them) if p.strip()]
    items = [_giay_to_item(x) for x in (them if isinstance(them, list) else [])]
    items = [x for x in items if x]
    head = _giay_to_item(v.get("Don_GiayTo3"))
    if not head:
        return "; ".join(items) or None
    if not items:
        return head
    parts = [head, *(f"({n}) {item}" for n, item in enumerate(items, start=4))]
    return "; ".join([p.rstrip(" .") for p in parts[:-1]] + [parts[-1]])


def enrich(fields: list[dict]) -> list[dict]:
    """Suy ra UI field điền vào e-form Bắc Ninh 2881 từ fact nguồn (mapping Excel 14/12/2026)."""
    v = _by_name(fields)
    out: list[dict] = []
    seen: set[str] = set()

    def add(name: str, value) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        comp = S.UI_COMP_BY_NAME.get(name)
        if not comp:
            return
        out.append({"name": name, "comp": comp, "value": value})
        seen.add(name)

    don_name, _ = _name_year_from_don(v.get("Don_Ten"))
    ho_ten = _DANH_XUNG_RE.sub("", _text(v.get("Cccd_HoTen")) or don_name or "").strip(" :.") or None
    so_dd = _digits(v.get("Cccd_SoDinhDanh"))
    dia_chi = _flatten_address(v.get("Don_DiaChi"))
    phone = _digits(v.get("Don_DienThoai"))
    email = _text(v.get("Don_Email"))

    kinh_gui = _FOOTNOTE_RE.sub("", _text(v.get("Don_KinhGui")) or "")
    add(S.K_KINHGUI, kinh_gui or None)
    add(S.K_TEN, _ten(v))
    add(S.K_GIAYTO, _giay_to(v, so_dd))
    add(S.K_DIACHI, dia_chi)
    add(S.K_MST, _digits(_text(v.get("Don_MaSoThue"))) or so_dd)
    add(S.K_DIENTHOAI, phone)
    add(S.K_EMAIL, email)
    add(S.K_NOIDUNG, "\n".join(_noi_dung_lines(v.get("Don_NoiDungBienDong"))) or None)
    add(S.K_MIENGIAM, _text(v.get("Don_MienGiam")))
    add(S.K_GIAYTO2, _giay_to_item(v.get("Don_GiayTo2")))
    add(S.K_GIAYTO3, _giay_to_3(v))
    add(S.K_THANHVIENHO, _text(v.get("Don_ThanhVienHo")))
    add(S.K_TRANHCHAP, _text(v.get("Don_TranhChap")))
    add(S.K_RANHGIOI, _text(v.get("Don_RanhGioi")))
    add(S.E_NOI_KHAI, _text(v.get("Don_NoiKhai")))
    add(S.E_NGAY_KHAI, _text(v.get("Don_NgayKhai")) if _DATE_RE.fullmatch(_text(v.get("Don_NgayKhai")) or "") else None)

    # Người nhận kết quả = người đứng Đơn. Tỉnh / xã người nhận là select cascade, để user chọn tay.
    add(S.N_HOTEN, ho_ten)
    add(S.N_CCCD, so_dd)
    add(S.N_SDT, phone)
    add(S.N_EMAIL, email)
    add(S.N_DIACHI, _address_detail(dia_chi) or dia_chi)

    return out
