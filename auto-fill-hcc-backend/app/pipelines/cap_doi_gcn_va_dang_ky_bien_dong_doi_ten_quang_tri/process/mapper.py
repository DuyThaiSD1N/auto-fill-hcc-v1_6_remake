"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đăng ký cấp đổi GCN và đăng ký biến động đổi tên hoặc thay
đổi thông tin về người sử dụng đất, 1.014366).

Phần I/II, khối vợ/chồng, số tờ/số thửa giống đính chính GCN Quảng Trị nên bọc mapper đó
(dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper: họ tên đúng chữ trên giấy, data[isOwnerDossier] tích khi tự
nộp, data[isCheckPostOfficerQBH] luôn tích, có ủy quyền thì không mượn số điện thoại chủ hồ sơ, xoá ô cổng đổ sẵn theo tài
khoản). Khác theo file mapping của thủ tục này:
- data[address] / data[ownerAddress] viết hoa chữ đầu ("thôn Trưng Trắc B" → "Thôn Trưng Trắc B", như bản 1.013833).
- data[noidungyeucaugiaiquyet]: nguyên văn mục "2. Nội dung biến động" của Đơn Mẫu 18 (đủ các ý); Đơn không có đoạn đó thì
  ghép tên thủ tục + thửa đất.
- data[diaChiThuaDat]: địa chỉ thửa theo địa danh MỚI của mảnh trích đo / Đơn ("Tổ dân phố 5 (phường Nam Lý cũ), phường
  Đồng Hới, tỉnh Quảng Trị"), bỏ phần "(trên Giấy chứng nhận ghi: …)"; "A (nay là B)" → B; chỉ có Giấy chứng nhận thì chép
  nguyên văn địa chỉ trên đó (dùng chung hàm của thu hồi GCN Quảng Trị 1.012791).
"""

from __future__ import annotations

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name, _parcel_number
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh
from app.pipelines.thu_hoi_gcn_da_cap_khong_dung_quy_dinh_quang_tri.process.mapper import parcel_address

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = (
    "Đăng ký cấp đổi Giấy chứng nhận và đăng ký biến động đổi tên hoặc thay đổi thông tin về người sử dụng đất, chủ sở hữu "
    "tài sản gắn liền với đất"
)
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_DIA_CHI_THUA = "data[diaChiThuaDat]"
_ADDRESS = ("data[address]", "data[ownerAddress]")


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
    for item in out:
        value = item.get("value")
        if item["name"] in _ADDRESS and isinstance(value, str) and value:
            item["value"] = value[:1].upper() + value[1:]
    if not dinh_chinh.noi_dung(values):
        warnings.append("Đơn không ghi mục '2. Nội dung biến động' — ô 'Nội dung giải quyết' tạm ghi tên thủ tục; sửa theo "
                        "yêu cầu của người dân (thông tin thay đổi từ … thành …) trước khi nộp.")
    warnings = [text.replace("người sử dụng đất đứng đầu trên Đơn đăng ký biến động",
                             "người sử dụng đất đứng tên mục 1 Đơn đăng ký biến động Mẫu số 18") for text in warnings]
    return out, warnings
