"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (xác nhận tiếp tục sử dụng đất nông nghiệp, 1.013947).

Phần I/II và khối vợ/chồng + số tờ / số thửa giống đính chính GCN Quảng Trị nên bọc mapper đó
(dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper): họ tên đúng chữ trên giấy (in hoa giữ in hoa), giới tính
suy từ số định danh, data[isCheckPostOfficerQBH] luôn tích, không ủy quyền thì người nộp = chủ hồ sơ và tích
data[isOwnerDossier], ô cổng đổ sẵn theo tài khoản mà thiếu nguồn thì trả trống. Khác theo file mapping của thủ tục này:
- data[noidungyeucaugiaiquyet]: "Đề nghị xác nhận lại thời hạn sử dụng đất nông nghiệp <mục 4> – <mục 1>; thửa đất số …,
  tờ bản đồ số …, xứ đồng …, diện tích … m², mục đích sử dụng: …; địa điểm: <mục 3.7>; GCN QSDĐ số phát hành …, số vào sổ
  …, ngày cấp …".
- data[diaChiThuaDat]: địa chỉ thửa nguyên văn Đơn mục 3.7 + "(nay là …)" (hàm của thu hồi GCN Quảng Trị 1.012818).
- data[test5] giữ nguyên số thửa có "/" ("34/1").
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import (
    _by_name,
    _date,
    _fold,
    _identity,
    _parcel_number,
    _text,
)
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.mapper import (
    _area_m2,
    _gender_from_identity,
    person_as_written,
)
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri.process.mapper import parcel_address
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.process.mapper import gcn_numbers

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = "Đề nghị xác nhận lại thời hạn sử dụng đất nông nghiệp"
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_DIA_CHI_THUA = "data[diaChiThuaDat]"
_TITLE = {"Nam": "ông", "Nữ": "bà"}


def _clean(value: Any) -> str | None:
    return (_text(value) or "").strip(" .;,") or None


def _display_name(name: str) -> str:
    return name.title() if name.isupper() else name


def _purpose(value: Any) -> str | None:
    """"Nông Nghiệp." -> "Nông nghiệp"; giữ nguyên chữ có mã viết hoa ("Đất trồng lúa (LUC)")."""
    text = _clean(value)
    if not text:
        return None
    words = text.split()
    if len(words) > 1 and all(word[:1].isupper() for word in words) and not any(
            len(word) > 1 and word.isupper() for word in words):
        text = text[:1] + text[1:].lower()
    return text


def land_users(values: dict, owner: dict[str, Any]) -> str | None:
    """Đơn mục 1 nguyên văn ("Hộ ông A-bà B" -> "Hộ ông A - bà B"); Đơn không ghi thì ghép từ chủ hồ sơ + vợ/chồng."""
    text = _clean(values.get("Don_NguoiSuDungDat"))
    if text:
        text = re.split(r"(?i)[,;]?\s*\b(?:cccd|cmnd|căn cước)\b", text)[0].strip(" ,;-")
        return re.sub(r"(?i)\s*[-–]\s*(?=(?:ông|bà)\b)", " - ", text) or None
    people = []
    if owner.get("name"):
        people.append(" ".join(part for part in (_TITLE.get(owner.get("gender") or "", ""),
                                                   _display_name(owner["name"])) if part))
    spouse = _text(values.get("VoChong_HoTen"))
    if spouse:
        title = _TITLE.get(_gender_from_identity(_identity(values.get("VoChong_SoDinhDanh"))) or "", "")
        people.append(" ".join(part for part in (title, _display_name(spouse)) if part))
    return " - ".join(people) or None


def noi_dung(values: dict, owner: dict[str, Any]) -> str:
    request = (dinh_chinh.noi_dung(values) or "").rstrip(". ")
    folded = _fold(request)
    if folded.startswith("de nghi"):
        text = request
    elif folded.startswith("xac nhan"):
        text = "Đề nghị " + request[:1].lower() + request[1:]
    else:
        text = " ".join(part for part in (NOI_DUNG_THU_TUC, request) if part)
    who = land_users(values, owner)
    if who:
        text += f" – {who}"
    parcel = []
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    if so_thua:
        parcel.append(f"thửa đất số {so_thua}")
    if so_to:
        parcel.append(f"tờ bản đồ số {so_to}")
    field_name = _clean(values.get("ThuaDat_XuDong"))
    if field_name:
        parcel.append(f"xứ đồng {field_name}")
    area = _area_m2(values.get("ThuaDat_DienTich"))
    if area:
        parcel.append(f"diện tích {area} m²")
    purpose = _purpose(values.get("ThuaDat_MucDich"))
    if purpose:
        parcel.append(f"mục đích sử dụng: {purpose}")
    sections = [", ".join(parcel)] if parcel else []
    address = parcel_address(values)
    if address:
        sections.append(f"địa điểm: {address}")
    issue, book = gcn_numbers(values)
    issued = _date(values.get("GCN_NgayCap"))
    gcn = [part for part in (f"số phát hành {issue}" if issue else "", f"số vào sổ {book}" if book else "",
                             f"ngày cấp {issued}" if issued else "") if part]
    if gcn:
        sections.append("GCN QSDĐ " + ", ".join(gcn))
    if sections:
        text += ("; " if who else " – ") + "; ".join(sections)
    return text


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
                             "người sử dụng đất đứng đầu Đơn xin xác nhận lại thời hạn sử dụng đất Mẫu 09")
                for text in warnings]
    has_phone = any(item["name"] == "data[phoneNumber]" and item.get("value") for item in out)
    if not has_phone and not any("điện thoại" in text for text in warnings):
        warnings.append("Đơn không ghi số điện thoại — ô 'Điện thoại liên hệ' (bắt buộc) để trống, hỏi người dân trước khi "
                        "nộp.")
    return out, warnings
