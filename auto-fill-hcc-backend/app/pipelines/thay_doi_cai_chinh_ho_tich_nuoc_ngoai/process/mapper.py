"""Mapper 2.000748: lõi eForm cũ 1.004859 (`thay_doi_ho_tich.process.mapper.enrich`) + phần riêng của form này.

- Quan hệ "Khác" → ô ghi chữ ngay sau radio (`nycQuanHeKhac`, vd "Cha đẻ"): LLM trả `NguoiYeuCau_QuanHeCuThe`, thiếu thì
  đọc dòng "Quan hệ với người được ..." của tờ khai trên OCR.
- Số lượng bản sao (`SoLuong`, form không có ô tích Có/Không): theo tờ khai; tờ khai không ghi thì để trống.
- Bỏ `TraKQ` / `CapBanSao` của form cũ (form này không có hai ô đó; phương thức nhận kết quả ở bước 4 của wizard).
- Khối giấy tờ tùy thân Mục II mang cơ quan cấp là UBND (giấy khai sinh của trẻ bị đọc nhầm thành giấy tờ tùy thân) →
  bỏ cả khối, trẻ chưa có thẻ thì để trống như form cũ.
"""

import re

from app.pipelines.thay_doi_ho_tich.process import mapper as _cu

from .schema import UI_COMP_BY_NAME

_BO_RA = {"TraKQ", "CapBanSao"}
_KHOI_GIAY_TO_NTD = ("ntdLoaiGiayToTuyThan", "ntdSoGiayToTuyThan", "ntdNgayCapGiayToTuyThan", "ntdNoiCapGiayToTuyThan")
# Cơ quan đăng ký hộ tịch (cấp giấy khai sinh), không phải cơ quan cấp giấy tờ tùy thân.
_CO_QUAN_HO_TICH = re.compile(r"\b(ubnd|uy ban|so tu phap|dai su quan|lanh su)\b")
# Dòng quan hệ trên tờ khai; giá trị có thể nằm cùng dòng sau dấu ":" hoặc xuống dòng kế.
_DONG_QUAN_HE = re.compile(r"quan\s*he\s*voi\s*nguoi\s*duoc[^\n]*")
_SO_LUONG = re.compile(r"so\s*luong\s*:?\s*(\d{1,2})\s*ban")
_QUAN_HE_BAN_THAN = {"ban than", "khac", "toi"}


def _fold(value) -> str:
    return _cu._fold(value)


def quan_he_cu_the(value) -> str:
    """"cha đẻ." → "Cha đẻ"; rỗng / "Bản thân" / "Khác" → ""."""
    text = re.sub(r"\s+", " ", str(value or "")).strip(" .;:,-")
    if not text or _fold(text) in _QUAN_HE_BAN_THAN or len(text) > 40:
        return ""
    return text[:1].upper() + text[1:]


def _quan_he_tu_ocr(ocr_text: str) -> str:
    """Đọc giá trị sau nhãn "Quan hệ với người được ..." của tờ khai (nhãn dài, OCR hay ngắt dòng trước giá trị)."""
    lines = str(ocr_text or "").splitlines()
    for index, line in enumerate(lines):
        if not _DONG_QUAN_HE.search(_fold(line)):
            continue
        after = line.rsplit(":", 1)[1] if ":" in line else ""
        if not after.strip() and index + 1 < len(lines):
            after = lines[index + 1]
        value = quan_he_cu_the(after)
        if value:
            return value
    return ""


def so_luong_ban_sao(value) -> str:
    match = re.search(r"\d+", str(value if value is not None else ""))
    number = int(match.group()) if match else 0
    return str(number) if 0 < number < 100 else ""


def _so_luong_tu_ocr(ocr_text: str) -> str:
    folded = _fold(ocr_text)
    if "de nghi cap ban sao" not in folded:
        return ""
    match = _SO_LUONG.search(folded[folded.index("de nghi cap ban sao"):])
    return so_luong_ban_sao(match.group(1)) if match else ""


def _dia_chi_chi_tiet(value):
    """LLM trả phần dưới xã ở `chiTietDuoiXa` nhưng lõi form cũ chỉ đọc `diaChi` → ô địa chỉ chi tiết bị trống. Chép
    sang `diaChi` (kể cả địa chỉ lồng trong DanhSachCccd) trước khi gọi lõi."""
    if isinstance(value, list):
        return [_dia_chi_chi_tiet(item) for item in value]
    if not isinstance(value, dict):
        return value
    out = {key: _dia_chi_chi_tiet(item) for key, item in value.items()}
    if out.get("chiTietDuoiXa") and not out.get("diaChi"):
        out["diaChi"] = out["chiTietDuoiXa"]
    return out


def enrich(fields: list[dict], options: dict | None = None) -> list[dict]:
    fields = [{**f, "value": _dia_chi_chi_tiet(f.get("value"))} if isinstance(f, dict) else f for f in fields]
    values = _cu._by_name(fields)
    ocr_text = str((options or {}).get("_ocrText") or "")
    out = [f for f in _cu.enrich(fields, options) if f.get("name") not in _BO_RA]

    noi_cap_ntd = next((f.get("value") for f in out if f.get("name") == "ntdNoiCapGiayToTuyThan"), "")
    if noi_cap_ntd and _CO_QUAN_HO_TICH.search(_fold(noi_cap_ntd)):
        out = [f for f in out if f.get("name") not in _KHOI_GIAY_TO_NTD]

    result: list[dict] = []
    for field in out:
        result.append(field)
        if field.get("name") == "nycQuanHe" and field.get("value") == "Khác":
            text = quan_he_cu_the(values.get("NguoiYeuCau_QuanHeCuThe")) or _quan_he_tu_ocr(ocr_text)
            if text:
                # Ô ghi chữ cổng chỉ dựng sau khi tích "Khác" → phát NGAY SAU radio.
                result.append({"name": "nycQuanHeKhac", "comp": UI_COMP_BY_NAME["nycQuanHeKhac"], "value": text})

    so_luong = so_luong_ban_sao(values.get("SoLuongBanSao")) or _so_luong_tu_ocr(ocr_text)
    if so_luong:
        result.append({"name": "SoLuong", "comp": UI_COMP_BY_NAME["SoLuong"], "value": so_luong})
    return result
