"""Facts nguồn cho "Quảng Trị - Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất" (1.011441).

Form Form.io bước 1 CÙNG TEMPLATE với giao đất, chuyển mục đích Quảng Trị (file Mapping_DangKyBienPhapBaoDam_QSDD, sheet
"Mapping DKBPBĐ QSDĐ" trùng khít tập data[...]) nên dùng chung UI_COMP_BY_NAME và bộ facts, viết lại mô tả theo hồ sơ đăng
ký thế chấp: chủ hồ sơ = bên bảo đảm đứng đầu, vợ/chồng = người thứ hai, thửa đất của tài sản bảo đảm; thêm Giấy chứng nhận,
hợp đồng thế chấp, bên nhận bảo đảm để ghép nội dung yêu cầu. Địa chỉ thửa chép nguyên văn (địa danh cũ + phần "Nay là").
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = BÊN BẢO ĐẢM đứng ĐẦU: người thứ nhất mục '3. Bên bảo đảm' Phiếu yêu cầu Mẫu 01a, "
    "'BÊN THẾ CHẤP (BÊN B)' hợp đồng, 'Ông …' mục 1 Giấy chứng nhận. Chép theo CCCD / Phiếu (giữ chữ IN HOA nếu giấy in "
    "hoa), bỏ danh xưng 'Ông/Bà'. KHÔNG lấy ngân hàng, giám đốc, công chứng viên, người tiếp nhận.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, lời chứng công chứng ('Sinh ngày: 05/06/1980'). "
    "Phiếu / hợp đồng chỉ ghi 'Năm sinh' → không đủ.",
    "ChuHoSo_SoDinhDanh": "Số CCCD 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Phiếu mục 3 ('Căn cước công dân số'), hợp đồng, lời "
    "chứng ('CC số: 0450 8501 2345' -> '045085012345'), Giấy chứng nhận.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, lời chứng ('… cấp ngày 01/02/2025'). KHÔNG lấy ngày cấp "
    "Giấy chứng nhận, ngày ký hợp đồng.",
    "ChuHoSo_NoiCap": "Cơ quan cấp CCCD của CHỦ HỒ SƠ: Phiếu mục 3 ('Cơ quan cấp Bộ Công an'), hợp đồng ('do Bộ Công an cấp').",
    "ChuHoSo_NoiCuTru": "NƠI CƯ TRÚ của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: Phiếu mục 3 ('Địa chỉ để cơ quan "
    "đăng ký liên hệ'), hợp đồng / lời chứng ('Nơi thường trú', 'Cùng thường trú'). Địa danh hiện hành. KHÔNG lấy địa chỉ "
    "thửa đất, địa chỉ ngân hàng.",
    "ChuHoSo_DienThoai": "Số điện thoại của bên bảo đảm: Phiếu mục 1 / mục 3 ('Số điện thoại'), hợp đồng Bên B. Chỉ chữ số, "
    "bỏ dấu chấm cuối. KHÔNG lấy số điện thoại ngân hàng (mục 4.3).",
    "VoChong_HoTen": "Họ tên người THỨ HAI của bên bảo đảm ('Và vợ: Bà …' Giấy chứng nhận, người thứ hai mục 3 Phiếu, Bên B "
    "hợp đồng). Chép theo CCCD / Phiếu (giữ chữ IN HOA). Chỉ một người thì bỏ field.",
    "VoChong_SoDinhDanh": "Số CCCD 12 số của người ở VoChong_HoTen, chỉ chữ số.",
    "Don_NoiDungDeNghi": "Bỏ field (thủ tục này ghép nội dung yêu cầu từ GCN_* / HopDong_* / ThuaDat_*).",
    "ThuaDat_SoThua": "Số thửa của TÀI SẢN BẢO ĐẢM: Giấy chứng nhận mục 2.a, Phiếu mục 5.1 '(i) Thửa đất số', hợp đồng Điều 1. "
    "KHÔNG lấy số thửa trụ sở ngân hàng. Chỉ số.",
    "ThuaDat_SoTo": "Số tờ bản đồ của tài sản bảo đảm (Giấy chứng nhận, Phiếu mục 5.1). Không lấy tờ bản đồ trụ sở ngân hàng.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT bảo đảm chép NGUYÊN VĂN Phiếu mục 5.1 '(ii) Địa chỉ thửa đất' / Giấy chứng nhận mục 2.e "
    "PHẦN TRƯỚC ngoặc '(Nay là …)', một dòng chữ, giữ địa danh cũ. KHÔNG phải nơi cư trú.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "ThuaDat_DiaChiHienNay", "desc": "Phần trong ngoặc '(Nay là …)' sau địa chỉ thửa (Phiếu mục 5.1, hợp đồng), chép "
     "nguyên văn phần sau chữ 'Nay là' (vd 'thôn Đông, xã Hòa Bình, thành phố Bắc Ninh'). Không có thì bỏ field."},
    {"name": "GCN_SoPhatHanh", "desc": "Số phát hành (seri) Giấy chứng nhận của tài sản bảo đảm, vd 'AA 01234567'."},
    {"name": "GCN_SoVaoSo", "desc": "Số vào sổ cấp Giấy chứng nhận nguyên văn, vd 'CN 1234- SĐC: Q01-T01'."},
    {"name": "HopDong_So", "desc": "Số hợp đồng thế chấp / hợp đồng bảo đảm (Phiếu mục 2, đầu hợp đồng 'Số: …'), vd '12AB/HĐTC'."},
    {"name": "HopDong_Ngay", "desc": "Ngày ký / công chứng hợp đồng thế chấp, dd/mm/yyyy: lời chứng ('Số: … ngày 01/12/2026'), "
     "đầu hợp đồng ('Hôm nay, ngày …'). Phiếu để trống ngày thì lấy nguồn khác."},
    {"name": "BenNhanBaoDam", "desc": "BÊN NHẬN BẢO ĐẢM (ngân hàng) viết ĐẦY ĐỦ theo Phiếu mục 4.1 / hợp đồng 'BÊN NHẬN THẾ "
     "CHẤP', viết thường trừ chữ đầu các từ riêng, vd 'Ngân hàng Nông nghiệp và Phát triển Nông thôn Việt Nam (Agribank) Chi "
     "nhánh A - Phòng giao dịch B'. Không ghi họ tên giám đốc."},
]

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "HopDong_Ngay"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
# Địa chỉ thửa là chữ nguyên văn (địa danh cũ), không tách cấp.
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
