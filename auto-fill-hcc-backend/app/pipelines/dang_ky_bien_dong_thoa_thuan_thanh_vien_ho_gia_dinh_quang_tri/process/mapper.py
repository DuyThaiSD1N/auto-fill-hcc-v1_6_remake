"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đăng ký biến động theo thỏa thuận của các thành viên hộ gia
đình, vợ chồng; … xử lý tài sản thế chấp, 1.013980).

Phần I/II, khối vợ/chồng, số tờ/số thửa giống đính chính GCN Quảng Trị nên bọc mapper đó
(dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper: họ tên đúng chữ trên giấy, data[isOwnerDossier] tích khi tự
nộp, data[isCheckPostOfficerQBH] luôn tích, có ủy quyền thì không mượn số điện thoại chủ hồ sơ, xoá ô cổng đổ sẵn theo tài
khoản — file mapping ghi rõ ngày sinh / CCCD / họ tên tài khoản đổ sẵn phải GHI ĐÈ; hồ sơ không có số điện thoại thì ô bắt
buộc để trống tô đỏ). Khác theo file mapping của thủ tục này:
- data[noidungyeucaugiaiquyet]: nguyên văn mục "II. Nội dung biến động" của Đơn Mẫu 18; Đơn không có thì ghép tên thủ tục +
  thửa đất.
- data[diaChiThuaDat]: địa chỉ thửa nguyên văn Giấy chứng nhận (điểm cần xác nhận 6); "A (nay là B)" → B (dùng chung hàm của
  thu hồi GCN Quảng Trị 1.012791).
"""

from __future__ import annotations

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name, _parcel_number
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh
from app.pipelines.thu_hoi_gcn_da_cap_khong_dung_quy_dinh_quang_tri.process.mapper import parcel_address

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = "Đăng ký biến động quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất"
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_DIA_CHI_THUA = "data[diaChiThuaDat]"


def noi_dung(values: dict) -> str:
    text = dinh_chinh.noi_dung(values)
    if text:
        return text.rstrip(";, ")
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    where = ", ".join(part for part in (f"thửa đất số {so_thua}" if so_thua else "",
                                         f"tờ bản đồ số {so_to}" if so_to else "") if part)
    return f"{NOI_DUNG_THU_TUC} – {where}" if where else NOI_DUNG_THU_TUC


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = dinh_chinh.enrich(fields, options)
    values = _by_name(fields)
    patched = {_NOI_DUNG: noi_dung(values), _DIA_CHI_THUA: parcel_address(values)}
    out = [item for item in out if item["name"] not in patched]
    for name, value in patched.items():
        if value:
            out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": value})
    warnings = [text.replace("người sử dụng đất đứng đầu trên Đơn đăng ký biến động",
                             "người sử dụng đất đứng tên mục I Đơn đăng ký biến động Mẫu số 18") for text in warnings]
    return out, warnings
