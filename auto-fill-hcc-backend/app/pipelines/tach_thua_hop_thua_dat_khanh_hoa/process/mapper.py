"""Map facts nguồn sang Form.io bước 1 cổng iGate Khánh Hòa (tách thửa hoặc hợp thửa đất, 1.012784).

Ba khối người nộp / chủ hồ sơ / thửa đất giống đăng ký tài sản Khánh Hòa nên bọc mapper đó
(dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa.process.mapper), như đăng ký thay đổi biện pháp bảo đảm Khánh Hòa:
có ủy quyền thì Phần I là bên được ủy quyền, không thì Phần I = Phần II = người sử dụng đất đứng Đơn; ô cổng đổ sẵn theo
tài khoản mà giấy không có (ngày cấp, nơi cấp CCCD khi hồ sơ không kèm thẻ) thì trả trống. Theo file mapping (hồ sơ mẫu
Lê Văn Bình, phường Nam Nha Trang):
- data[diaChiThuaDat] = địa chỉ thửa nguyên văn Giấy chứng nhận ("tổ dân phố 3, phường Nam Nha Trang, tỉnh Khánh Hòa");
  data[SoThuaDat] / data[SoToBanDo] theo Giấy chứng nhận; data[village2] = phường của thửa đất, khác phường nơi ở.
- data[noidungyeucaugiaiquyet] = NGUYÊN VĂN Đơn mục 2 ("Tách thửa đất số 315, tờ bản đồ số: 42, diện tích: … m²; loại
  đất: …, thành 02 thửa: …"); ô diện tích thửa gốc Đơn để trống thì ghi diện tích theo Giấy chứng nhận và nhắc cán bộ; nối
  thêm "Lý do: <mục 3>" (nếu có) và "Đề nghị cấp Giấy chứng nhận: <mục 5>". Không đọc được mục 2 thì ghép từ các facts
  thửa đất / Giấy chứng nhận / thửa sau tách; không có gì thì câu chung và nhắc cán bộ.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name, _date, _fold, _parcel_number, _text
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa.process import mapper as tai_san

from .schema import UI_COMP_BY_NAME

NOI_DUNG_MAC_DINH = "Đề nghị tách thửa đất, hợp thửa đất"
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_TACH = "Tách thửa đất"

# Dòng hướng dẫn in nghiêng của Mẫu 21 trong ngoặc: "(Liệt kê các thửa đất tách thửa)", "(Mô tả chi tiết việc tách, hợp
# thửa)", "(ghi có hoặc không thay đổi người sử dụng đất)".
_HINT = re.compile(r"\(\s*(?:liệt kê|mô tả|ghi có|ghi rõ|xem kỹ)[^)]*\)", re.IGNORECASE)
_DOTS = re.compile(r"\.{3,}|…+|_{2,}")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,;:.])")
# Đơn liệt kê mỗi thửa sau tách một dòng ("… loại đất: ODT+CLN\nThửa thứ hai: …"): nối dòng thì ngăn bằng "; " như file
# mapping, không dính "ODT+CLN Thửa thứ hai".
_NEXT_PARCEL = re.compile(r"(?<=[^\s,;:.(])\s+(?=Thửa (?:thứ|số)\b)")
# Lần đầu "diện tích" trong mục 2.a là của thửa GỐC; Đơn để trống thì chỉ còn "diện tích: m²".
_AREA_LABEL = re.compile(r"diện tích", re.IGNORECASE)
_AREA_VALUE = re.compile(r"diện tích\s*:?\s*(?P<value>[^;]*?)\s*(?:m²|m2)", re.IGNORECASE)


def _clean(value: Any) -> str | None:
    text = _HINT.sub(" ", _DOTS.sub(" ", _text(value) or ""))
    text = _NEXT_PARCEL.sub("; ", _SPACE_BEFORE_PUNCT.sub(r"\1", " ".join(text.split())))
    return text.strip(" .;,:") or None


def _number_as_written(value: Any) -> str | None:
    """"512,4 m²" -> "512,4"; "512.4m2" -> "512.4" (giữ dấu thập phân như trên giấy)."""
    match = re.search(r"\d+(?:[.,]\d+)?", _text(value) or "")
    return match.group(0) if match else None


def lead(values: dict) -> str:
    kind = _fold(values.get("Don_HinhThuc"))
    if "hop" in kind and "tach" in kind:
        return "Tách thửa đất đồng thời với hợp thửa đất"
    if "hop" in kind:
        return "Hợp thửa đất"
    return _TACH


def fill_blank_area(text: str, area: str | None) -> tuple[str, bool]:
    """Ô diện tích thửa GỐC của Đơn để trống ("diện tích: m²") thì ghi diện tích theo Giấy chứng nhận. Chỉ xét lần
    "diện tích" ĐẦU TIÊN — các lần sau là của thửa sau tách, không bao giờ điền diện tích thửa gốc vào đó."""
    first = _AREA_LABEL.search(text)
    match = _AREA_VALUE.match(text, first.start()) if area and first else None
    if not match or match.group("value").strip(" :"):
        return text, False
    return f"{text[:match.start()]}diện tích: {area} m²{text[match.end():]}", True


def composed(values: dict) -> str | None:
    """Đơn mục 2 không đọc được: ghép theo đúng thứ tự nhãn của Mẫu 21 từ các facts thửa đất / Giấy chứng nhận."""
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    area, kind = _number_as_written(values.get("ThuaDat_DienTich")), _clean(values.get("ThuaDat_LoaiDat"))
    address = _clean(values.get("ThuaDat_DiaChiDayDu"))
    book, issued = _clean(values.get("GCN_SoVaoSo")), _date(values.get("GCN_NgayCap"))
    count, parts = _clean(values.get("Don_SoThuaSauTach")), _clean(values.get("Don_ThuaSauTach"))
    if not (so_thua or so_to or area or address):
        return None
    head = ", ".join(part for part in (
        f"{lead(values)} số {so_thua}" if so_thua else lead(values),
        f"tờ bản đồ số: {so_to}" if so_to else "",
        f"diện tích: {area} m²" if area else "",
    ) if part)
    text = "; ".join(part for part in (
        head,
        f"loại đất: {kind}" if kind else "",
        f"địa chỉ thửa đất: {address}" if address else "",
        "Giấy chứng nhận: " + " ".join(part for part in (f"số vào sổ cấp GCN: {book}" if book else "",
                                                          f"ngày cấp GCN: {issued}" if issued else "") if part)
        if book or issued else "",
    ) if part)
    if lead(values) == _TACH and (count or parts):
        text += ", thành " + (f"{count} thửa" if count else "các thửa") + (f": {parts}" if parts else "")
    return text


def noi_dung(values: dict) -> tuple[str, bool, bool]:
    """(nội dung, là câu mặc định, đã điền diện tích thửa gốc thay Đơn)."""
    filled = False
    text = _clean(values.get("Don_NoiDungDeNghi"))
    if text and lead(values) == _TACH:
        text, filled = fill_blank_area(text, _number_as_written(values.get("ThuaDat_DienTich")))
    text = text or composed(values)
    if not text:
        return NOI_DUNG_MAC_DINH, True, False
    sentences = [text]
    for label, name in (("Lý do", "Don_LyDo"), ("Đề nghị cấp Giấy chứng nhận", "Don_DeNghiCapGCN")):
        value = _clean(values.get(name))
        if value:
            sentences.append(f"{label}: {value}")
    return ". ".join(sentences) + ".", False, filled


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out, warnings = tai_san.enrich(fields, options)
    out = [item for item in out if item["name"] != _NOI_DUNG]
    text, is_default, filled_area = noi_dung(values)
    item: dict[str, Any] = {"name": _NOI_DUNG, "comp": UI_COMP_BY_NAME[_NOI_DUNG], "value": text}
    if is_default:
        item["default"] = True
        warnings.append("Chưa đọc được Đơn đề nghị tách thửa đất, hợp thửa đất mục 2 — ô 'Nội dung yêu cầu giải quyết' đang "
                        "để câu chung, cán bộ ghi lại thửa đất gốc và các thửa sau tách.")
    out.append(item)
    warnings = [text.replace("người đứng Đơn đăng ký biến động",
                             "người sử dụng đất ở Đơn đề nghị tách thửa đất, hợp thửa đất (Mẫu số 21)")
                for text in warnings]
    if filled_area:
        warnings.append(f"Đơn mục 2 để trống diện tích thửa đất gốc — ô 'Nội dung yêu cầu giải quyết' đã ghi "
                        f"{_number_as_written(values.get('ThuaDat_DienTich'))} m² theo Giấy chứng nhận; nhắc người dân "
                        "bổ sung vào Đơn.")
    if not _parcel_number(values.get("ThuaDat_SoThua")) or not _parcel_number(values.get("ThuaDat_SoTo")):
        warnings.append("Thiếu số thửa hoặc số tờ bản đồ của thửa đất gốc — kiểm tra Giấy chứng nhận / Đơn mục 2 rồi nhập ô "
                        "'Số thửa', 'Số tờ'.")
    return out, warnings
