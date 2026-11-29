"""Map fact Giấy xác nhận Mẫu 03 + CCCD + giấy chứng nhận người có công sang Form.io của thủ tục 1.010833.

Phần I / Phần II cùng tập ô và cùng hai chế độ người nộp với cấp trích lục hồ sơ người có công nên bọc mapper đó
(cap_trich_luc_sao_ho_so_nguoi_co_cong.process.mapper): mốc tài khoản đăng nhập quyết định tự nộp / nộp thay; bật "Lấy
người nộp theo tờ khai" (options.submitterMode="owner_as_submitter") thì Phần I ghi theo thân nhân kể cả ô khoá
(enableInput), tích "Người nộp hồ sơ là chủ hồ sơ". Khác theo file mapping của thủ tục này:
- Nơi ở (Tỉnh / Phường-Xã / Địa chỉ chi tiết) lấy mục 1.đ Mẫu 03 (địa danh hiện hành) TRƯỚC CCCD (thẻ in địa danh trước
  sắp xếp); Mẫu 03 thiếu phường/xã mới dùng CCCD.
- data[ghiChu]: "Đề nghị cấp giấy xác nhận thân nhân của người có công: <thân nhân> là <quan hệ> của <ông/bà> <người có
  công> – <thuộc diện> (<giấy chứng nhận số … do … cấp ngày …>)".
- Bảng "Hồ sơ kèm theo gồm": bản sao giấy chứng nhận người có công, bản sao CCCD, Giấy xác nhận Mẫu 03 (Bản chính).
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.cap_trich_luc_sao_ho_so_nguoi_co_cong.process import mapper as trich_luc
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.process.mapper import (
    _area,
    _by_name,
    _date,
    _fold,
    _gender,
    _identity,
    _same_name,
    _text,
)

from .schema import MAX_HO_SO_ROWS, UI_COMP_BY_NAME

NOI_DUNG = "Đề nghị cấp giấy xác nhận thân nhân của người có công"
MAU_03_TITLE = "Giấy xác nhận thân nhân người có công với cách mạng (Mẫu số 03 Phụ lục I Nghị định số 338/2025/NĐ-CP)"
_HO_SO = "data[hoSoDinhKem]"


def _yes(value: Any) -> bool:
    return _fold(_text(value) or "").startswith(("co", "true", "x", "yes"))


def _display_name(value: str | None) -> str | None:
    """"NHÂM VĂN A" -> "Nhâm Văn A" cho câu tên giấy tờ; tên đã viết thường giữ nguyên."""
    return value.title() if value and value.isupper() else value


def _title(gender: str | None) -> str:
    return {"Nam": "ông", "Nữ": "bà"}.get(gender or "", "")


def gcn_text(values: dict) -> str | None:
    """"Giấy chứng nhận thương binh số 01234/TB do <cơ quan> cấp ngày dd/mm/yyyy"."""
    name, number = _text(values.get("GCN_TenGiay")), _text(values.get("GCN_So"))
    if not (name or number):
        return None
    agency, issued = _text(values.get("GCN_CoQuanCap")), _date(values.get("GCN_NgayCap"))
    text = name or "Giấy chứng nhận người có công"
    text = text[:1].upper() + text[1:]
    if number:
        text += f" số {number}"
    if agency:
        text += f" do {agency}"
    if issued:
        text += f" cấp ngày {issued}" if agency else f" ngày {issued}"
    return text


def ghi_chu(values: dict, applicant: str | None) -> str | None:
    ncc = _text(values.get("NCC_HoTen"))
    if not (applicant and ncc):
        return None
    relation = _text(values.get("Don_QuanHe"))
    who = " ".join(part for part in (_title(_gender(values.get("NCC_GioiTinh"))), ncc) if part)
    text = f"{NOI_DUNG}: {applicant} là {relation[:1].lower() + relation[1:] if relation else 'thân nhân'} của {who}"
    dien, gcn, number = _text(values.get("NCC_ThuocDien")), gcn_text(values), _text(values.get("GCN_So"))
    if dien:
        dien = dien[:1].lower() + dien[1:]
        # Ngoặc trên Mẫu 03 chỉ ghi số giấy → thay bằng câu đủ cơ quan, ngày cấp.
        if gcn and number and number in dien:
            dien = re.sub(r"\([^()]*" + re.escape(number) + r"[^()]*\)", f"({gcn})", dien)
        elif gcn:
            dien += f" ({gcn})"
        text += f" – {dien}"
    elif gcn:
        text += f" ({gcn})"
    return text.rstrip(" .") + "."


def ho_so_rows(values: dict, cccd_same: bool) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    gcn = gcn_text(values)
    if gcn:
        ncc = _display_name(_text(values.get("NCC_HoTen")))
        owner = " ".join(part for part in (_title(_gender(values.get("NCC_GioiTinh"))), ncc) if part)
        copy = _yes(values.get("GCN_ChungThuc"))
        rows.append(((f"Bản sao chứng thực {gcn}" if copy else gcn)
                     + (f" của {owner}" if owner else ""), "Bản sao chứng thực" if copy else "Bản sao"))
    identity = _identity(values.get("Person1_SoDinhDanh"))
    name = _display_name(_text(values.get("Person1_HoTen")))
    if cccd_same and (identity or name):
        copy = _yes(values.get("Person1_ChungThuc"))
        text = "Căn cước công dân" + (f" số {identity}" if identity else "") + (f" của {name}" if name else "")
        rows.append(((f"Bản sao chứng thực {text}" if copy else text),
                     "Bản sao chứng thực" if copy else "Bản sao"))
    if _text(values.get("Don_HoTen")) or _identity(values.get("Don_SoDinhDanh")):
        rows.append((MAU_03_TITLE, "Bản chính"))
    return rows[:MAX_HO_SO_ROWS]


def _cccd_same(values: dict) -> bool:
    don_id, cccd_id = _identity(values.get("Don_SoDinhDanh")), _identity(values.get("Person1_SoDinhDanh"))
    if don_id and cccd_id:
        return don_id == cccd_id
    don_name, cccd_name = _text(values.get("Don_HoTen")), _text(values.get("Person1_HoTen"))
    return not (don_name and cccd_name) or _same_name(don_name, cccd_name)


_AREA_FACTS = ("Don_NoiThuongTru", "Person1_NoiCuTru", "NguoiNop_NoiCuTru")


def _with_detail_key(item: dict) -> dict:
    """Compact prompt trả chi tiết dưới xã ở "chiTietDuoiXa"; helper _area của mapper 1.010828 chỉ đọc "diaChi"."""
    value = item.get("value")
    if item.get("name") in _AREA_FACTS and isinstance(value, dict) and value.get("chiTietDuoiXa") \
            and not value.get("diaChi"):
        return {**item, "value": {**value, "diaChi": value["chiTietDuoiXa"]}}
    return item


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    fields = [_with_detail_key(item) for item in fields]
    values = _by_name(fields)
    don_area = _area(values.get("Don_NoiThuongTru"))
    source = fields
    if don_area and _text(don_area.get("xa")):
        # Mẫu 03 ghi nơi ở theo địa danh mới → bỏ nơi cư trú trên thẻ để mapper 1.010828 lấy nơi ở của Mẫu 03.
        source = [item for item in fields if item.get("name") != "Person1_NoiCuTru"]
    out, warnings = trich_luc.enrich(source, options)

    out = [item for item in out if not item["name"].startswith(_HO_SO)]
    seen = {item["name"] for item in out}
    applicant = next((item["value"] for item in out if item["name"] == "data[ownerFullname]"), None)
    note = ghi_chu(values, applicant)
    if note and "data[ghiChu]" not in seen:
        out.append({"name": "data[ghiChu]", "comp": UI_COMP_BY_NAME["data[ghiChu]"], "value": note})
    for index, (title, kind) in enumerate(ho_so_rows(values, _cccd_same(values))):
        for suffix, value in (("textField1", title), ("textField2", kind)):
            name = f"{_HO_SO}[{index}][{suffix}]"
            out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": value})

    warnings = [text.replace("người làm đơn", "thân nhân đề nghị xác nhận").replace(
        "(Đơn đề nghị/CCCD)", "(Giấy xác nhận Mẫu 03/CCCD)").replace("trên Đơn", "trên Giấy xác nhận Mẫu 03")
        for text in warnings]
    if not _text(values.get("NCC_HoTen")):
        warnings.append("Chưa đọc được họ tên người có công (mục 2 Giấy xác nhận Mẫu 03) — ô 'Ghi chú' để trống.")
    return out, warnings
