"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (tách thửa hoặc hợp thửa đất, 1.012784).

Phần I/II và khối vợ/chồng + số tờ / số thửa giống đính chính GCN Quảng Trị nên bọc mapper đó
(dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper): họ tên đúng chữ trên giấy (in hoa giữ in hoa), giới tính
suy từ số định danh, data[isCheckPostOfficerQBH] luôn tích, không ủy quyền thì người nộp = chủ hồ sơ và tích
data[isOwnerDossier], ô cổng đổ sẵn theo tài khoản (ngày sinh, CCCD của cán bộ) mà thiếu nguồn thì trả trống. Khác theo
file mapping của thủ tục này:
- data[noidungyeucaugiaiquyet] (trích yếu ghép Đơn mục 2.1 + 3 + 5): "Đề nghị tách thửa đất số …, tờ bản đồ số … (… cũ),
  diện tích … m² (<loại đất>), địa chỉ thửa đất: …; Giấy chứng nhận số …, số vào sổ cấp GCN: …, do … cấp ngày …, thành …
  thửa (<thửa sau tách>). Lý do: <mục 3>. Đề nghị cấp Giấy chứng nhận: <mục 5>. Người sử dụng đất: Ông …". Hồ sơ hợp
  thửa thì mở đầu "Đề nghị hợp thửa đất" + nguyên văn mục 2.2 / 2.3.
- data[diaChiThuaDat]: địa chỉ thửa nguyên văn Đơn mục 2.1 (địa danh mới).
- data[test4]: số tờ HIỆN TẠI ("141 (31 cũ)" → "141").
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name, _date, _fold, _parcel_number, _text
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.mapper import person_as_written
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri.process.mapper import parcel_address
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.process.mapper import gcn_numbers

from .schema import UI_COMP_BY_NAME

_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_DIA_CHI_THUA = "data[diaChiThuaDat]"
_TITLE = {"Nam": "Ông", "Nữ": "Bà"}


def _clean(value: Any) -> str | None:
    text = re.sub(r"\.{3,}|…+", " ", _text(value) or "")
    return " ".join(text.split()).strip(" .;,:") or None


def _number_as_written(value: Any) -> str | None:
    """"918.0 m²" -> "918.0"; "918,0m2" -> "918,0" (giữ dấu thập phân như trên Đơn)."""
    match = re.search(r"\d+(?:[.,]\d+)?", _text(value) or "")
    return match.group(0) if match else None


def _lead(values: dict) -> str:
    kind = _fold(values.get("Don_HinhThuc"))
    if "hop" in kind and "tach" in kind:
        return "Đề nghị tách thửa đất đồng thời với hợp thửa đất"
    if "hop" in kind:
        return "Đề nghị hợp thửa đất"
    return "Đề nghị tách thửa đất"


def land_user(owner: dict[str, Any]) -> str | None:
    name = owner.get("name")
    if not name:
        return None
    name = name.title() if name.isupper() else name
    return " ".join(part for part in (_TITLE.get(owner.get("gender") or "", ""), name) if part)


def parcel_text(values: dict) -> str:
    """"số 79, tờ bản đồ số 141 (31 cũ), diện tích 918.0 m² (<loại đất>), địa chỉ thửa đất: …"."""
    parts = []
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    if so_thua:
        parts.append(f"số {so_thua}")
    if so_to:
        old = _parcel_number(values.get("ThuaDat_SoToCu"))
        parts.append(f"tờ bản đồ số {so_to}" + (f" ({old} cũ)" if old and old != so_to else ""))
    area, kind = _number_as_written(values.get("ThuaDat_DienTich")), _clean(values.get("ThuaDat_LoaiDat"))
    if area:
        parts.append(f"diện tích {area} m²" + (f" ({kind})" if kind else ""))
    elif kind:
        parts.append(f"loại đất: {kind}")
    address = parcel_address(values)
    if address:
        parts.append(f"địa chỉ thửa đất: {address}")
    return ", ".join(parts)


def gcn_text(values: dict) -> str | None:
    issue, book = gcn_numbers(values)
    agency, issued = _clean(values.get("GCN_CoQuanCap")), _date(values.get("GCN_NgayCap"))
    parts = [f"Giấy chứng nhận số {issue}" if issue else "Giấy chứng nhận" if book or agency or issued else ""]
    if book:
        parts.append(f"số vào sổ cấp GCN: {book}")
    if agency or issued:
        parts.append(" ".join(part for part in ("do " + agency if agency else "", "cấp ngày " + issued if issued else "")
                              if part))
    return ", ".join(part for part in parts if part) or None


def noi_dung(values: dict, owner: dict[str, Any]) -> str:
    lead = _lead(values)
    merge = _clean(values.get("Don_NoiDungDeNghi"))
    parcel = parcel_text(values)
    if lead != "Đề nghị tách thửa đất" and merge:
        text = f"{lead}: {merge}"
    else:
        text = f"{lead} {parcel}" if parcel else lead
    gcn = gcn_text(values)
    if gcn:
        text += f"; {gcn}"
    count, parts = _clean(values.get("Don_SoThuaSauTach")), _clean(values.get("Don_ThuaSauTach"))
    if lead == "Đề nghị tách thửa đất" and (count or parts):
        text += ", thành " + (f"{count} thửa" if count else "các thửa") + (f" ({parts})" if parts else "")
    sentences = [text]
    for label, name in (("Lý do", "Don_LyDo"), ("Đề nghị cấp Giấy chứng nhận", "Don_DeNghiCapGCN")):
        value = _clean(values.get(name))
        if value:
            sentences.append(f"{label}: {value}")
    who = land_user(owner)
    if who:
        sentences.append(f"Người sử dụng đất: {who}")
    return ". ".join(sentences) + "."


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = dinh_chinh.enrich(fields, options)
    values = _by_name(fields)
    owner = person_as_written(values, "ChuHoSo")
    patched = {_NOI_DUNG: noi_dung(values, owner), _DIA_CHI_THUA: parcel_address(values)}
    out = [item for item in out if item["name"] not in patched]
    for name, value in patched.items():
        if value:
            out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": value})
    warnings = [text.replace("người sử dụng đất đứng đầu trên Đơn đăng ký biến động",
                             "người sử dụng đất mục 1.1 Đơn đề nghị tách thửa đất, hợp thửa đất Mẫu 21")
                for text in warnings]
    if not _parcel_number(values.get("ThuaDat_SoThua")) or not _parcel_number(values.get("ThuaDat_SoTo")):
        warnings.append("Thiếu số thửa hoặc số tờ bản đồ của thửa đất gốc — kiểm tra Đơn mục 2.1 / Giấy chứng nhận rồi nhập ô "
                        "'Số tờ', 'Số thửa'.")
    has_phone = any(item["name"] == "data[phoneNumber]" and item.get("value") for item in out)
    if not has_phone and not any("điện thoại" in text for text in warnings):
        warnings.append("Đơn không ghi số điện thoại — ô 'Điện thoại liên hệ' (bắt buộc) để trống, hỏi người dân trước khi "
                        "nộp.")
    return out, warnings
