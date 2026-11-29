"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (xóa đăng ký biện pháp bảo đảm bằng QSDĐ, 1.011443).

Phần I/II và khối vợ/chồng + số tờ / số thửa giống đính chính GCN Quảng Trị nên bọc mapper đó
(dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper): họ tên đúng chữ trên giấy (in hoa giữ in hoa), giới tính
suy từ số định danh, data[isCheckPostOfficerQBH] luôn tích, khối vợ/chồng chỉ điền khi Giấy chứng nhận có người thứ hai,
ô cổng đổ sẵn theo tài khoản trả trống. Khác theo file mapping của thủ tục này:
- data[noidungyeucaugiaiquyet]: "Xóa đăng ký biện pháp bảo đảm (thế chấp) bằng quyền sử dụng đất đối với thửa đất số …,
  tờ bản đồ số …, địa chỉ thửa đất: … (nay là …), diện tích đất thế chấp …; <Giấy chứng nhận …>; đã đăng ký thế chấp ngày
  … với <bên nhận bảo đảm> theo hồ sơ số …. Người yêu cầu: <ông/bà> <tên> (<vai>)."
- data[diaChiThuaDat]: địa chỉ thửa nguyên văn Phiếu + "(nay là …)" (hàm của thu hồi GCN Quảng Trị 1.012818).
"""

from __future__ import annotations

from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name, _date, _parcel_number, _text
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.mapper import person_as_written
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri.process.mapper import parcel_address

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = "Xóa đăng ký biện pháp bảo đảm (thế chấp) bằng quyền sử dụng đất"
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_DIA_CHI_THUA = "data[diaChiThuaDat]"


def _clean(value: Any) -> str | None:
    return (_text(value) or "").strip(" .;,") or None


def noi_dung(values: dict, owner: dict[str, Any]) -> str:
    parts = []
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    if so_thua:
        parts.append(f"thửa đất số {so_thua}")
    if so_to:
        parts.append(f"tờ bản đồ số {so_to}")
    address = parcel_address(values)
    if address:
        parts.append(f"địa chỉ thửa đất: {address}")
    area = _clean(values.get("TheChap_DienTich"))
    if area:
        parts.append(f"diện tích đất thế chấp {area}")
    text = NOI_DUNG_THU_TUC + (" đối với " + ", ".join(parts) if parts else "")
    gcn = _clean(values.get("TheChap_GiayChungNhan"))
    if gcn:
        text += f"; {gcn}"
    registered, bank, file_no = (_date(values.get("TheChap_NgayDangKy")), _clean(values.get("TheChap_BenNhanBaoDam")),
                                 _clean(values.get("TheChap_HoSoSo")))
    if registered or bank:
        text += "; đã đăng ký thế chấp" + (f" ngày {registered}" if registered else "") + (f" với {bank}" if bank else "")
        if file_no:
            text += f" theo hồ sơ số {file_no}"
    text += "."
    name = owner.get("name")
    if name:
        title = {"Nam": "ông", "Nữ": "bà"}.get(owner.get("gender") or "", "")
        role = (_clean(values.get("NguoiYeuCau_Vai")) or "bên bảo đảm").lower()
        who = " ".join(part for part in (title, name.title() if name.isupper() else name) if part)
        text += f" Người yêu cầu: {who} ({role})."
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
                             "bên bảo đảm đứng tên Giấy chứng nhận / Phiếu yêu cầu") for text in warnings]
    if not owner.get("phone"):
        warnings.append("Phiếu yêu cầu không ghi số điện thoại — ô 'Điện thoại liên hệ' (bắt buộc) để trống, hỏi người dân "
                        "trước khi nộp.")
    return out, warnings
