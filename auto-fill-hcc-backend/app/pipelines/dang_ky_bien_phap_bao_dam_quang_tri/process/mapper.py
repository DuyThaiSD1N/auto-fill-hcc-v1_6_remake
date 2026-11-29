"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đăng ký biện pháp bảo đảm bằng QSDĐ, 1.011441).

Phần I/II, khối vợ/chồng + số tờ / số thửa giống đính chính GCN Quảng Trị nên bọc mapper đó
(dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper): họ tên đúng chữ trên giấy, giới tính suy từ số định danh,
data[isCheckPostOfficerQBH] luôn tích, ô cổng đổ sẵn theo tài khoản trả trống. Khác theo file mapping của thủ tục này:
- data[noidungyeucaugiaiquyet]: "Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất (thế chấp quyền sử dụng đất thửa đất số
  …, tờ bản đồ số …, địa chỉ: …; Giấy chứng nhận số phát hành …, số vào sổ cấp GCN: …) theo Hợp đồng thế chấp quyền sử
  dụng đất số … ngày …; Bên bảo đảm: Ông A và Bà B; Bên nhận bảo đảm: …".
- data[diaChiThuaDat]: địa chỉ thửa nguyên văn + "(nay là …)" (hàm của thu hồi GCN Quảng Trị 1.012818).
"""

from __future__ import annotations

from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name, _date, _parcel_number, _text
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.mapper import _gender_from_identity
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_tuyen_quang.process.mapper import _gender
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri.process.mapper import parcel_address

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = "Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất"
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_DIA_CHI_THUA = "data[diaChiThuaDat]"


def _clean(value: Any) -> str | None:
    return (_text(value) or "").strip(" .;,") or None


def _who(values: dict, role: str) -> str | None:
    """"LÊ VĂN A" + giới tính → "Ông Lê Văn A"."""
    name = _clean(values.get(f"{role}_HoTen"))
    if not name:
        return None
    gender = _gender(values.get(f"{role}_GioiTinh")) or _gender_from_identity(
        "".join(ch for ch in str(values.get(f"{role}_SoDinhDanh") or "") if ch.isdigit()))
    title = {"Nam": "Ông", "Nữ": "Bà"}.get(gender or "", "")
    return " ".join(part for part in (title, name.title() if name.isupper() else name) if part)


def noi_dung(values: dict) -> str:
    parts = []
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    if so_thua:
        parts.append(f"thửa đất số {so_thua}")
    if so_to:
        parts.append(f"tờ bản đồ số {so_to}")
    address = parcel_address(values)
    if address:
        parts.append(f"địa chỉ: {address}")
    text = ", ".join(parts)
    seri, book = _clean(values.get("GCN_SoPhatHanh")), _clean(values.get("GCN_SoVaoSo"))
    if seri or book:
        gcn = "Giấy chứng nhận" + (f" số phát hành {seri}" if seri else "")
        text += ("; " if text else "") + gcn + (f", số vào sổ cấp GCN: {book}" if book else "")
    out = NOI_DUNG_THU_TUC + (f" (thế chấp quyền sử dụng đất {text})" if text else "")
    number, signed = _clean(values.get("HopDong_So")), _date(values.get("HopDong_Ngay"))
    if number or signed:
        out += " theo Hợp đồng thế chấp quyền sử dụng đất" + (f" số {number}" if number else "") + (
            f" ngày {signed}" if signed else "")
    owners = [who for who in (_who(values, "ChuHoSo"), _who(values, "VoChong")) if who]
    if owners:
        out += "; Bên bảo đảm: " + " và ".join(owners)
    bank = _clean(values.get("BenNhanBaoDam"))
    if bank:
        out += f"; Bên nhận bảo đảm: {bank}"
    return out


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = dinh_chinh.enrich(fields, options)
    values = _by_name(fields)
    patched = {_NOI_DUNG: noi_dung(values), _DIA_CHI_THUA: parcel_address(values)}
    out = [item for item in out if item["name"] not in patched]
    for name, value in patched.items():
        if value:
            out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": value})
    warnings = [text.replace("người sử dụng đất đứng đầu trên Đơn đăng ký biến động",
                             "bên bảo đảm đứng đầu Phiếu yêu cầu Mẫu 01a") for text in warnings]
    return out, warnings
