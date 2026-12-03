"""Facts nguồn cho "Khánh Hòa - Xóa đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất" (1.011443).

Form Form.io bước 1 CÙNG TEMPLATE ba khối với các thủ tục đất đai Khánh Hòa (file
Mapping_XoaDangKyTheChap_DVC_KhanhHoa, sheet "DOM Cá nhân" trùng khít tập data[...]) nên dùng chung
UI_COMP_BY_NAME. Bộ facts lấy của đăng ký biện pháp bảo đảm Khánh Hòa (1.011441, cùng khối người / thửa đất), viết lại mô
tả theo hồ sơ xóa thế chấp, rồi thêm các mục thế chấp của bản Quảng Trị cùng mã (Phiếu mục 2.3–2.4, trang bổ sung Giấy
chứng nhận) để ghép nội dung yêu cầu.

Nguồn theo thứ tự của file mapping: CCCD → Phiếu yêu cầu xóa đăng ký Mẫu 03a → Giấy chứng nhận → trang bổ sung Giấy chứng
nhận. Bẫy chính: Phiếu / Giấy chứng nhận chỉ ghi năm sinh; Giấy chứng nhận ghi địa danh cũ, Phiếu mục 1.2 / 2.2 ghi địa danh
mới ("nay là …"); Phiếu thường không ghi số điện thoại; con dấu, chữ ký của ngân hàng nằm ngay trên Phiếu.
"""

from app.pipelines.dang_ky_bien_phap_bao_dam_khanh_hoa.process.schema import FIELDS as _BPBD_FIELDS
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.schema import UI_COMP_BY_NAME  # noqa: F401
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_quang_tri.process.schema import FIELDS as _QT_XOA_FIELDS

_DESC = {
    "ChuHoSo_LoaiChuThe": '"Tổ chức" nếu bên bảo đảm (người đứng tên Giấy chứng nhận) là công ty/doanh nghiệp/HTX/cơ quan; '
    '"Cá nhân" nếu là người. Ngân hàng là bên NHẬN bảo đảm, không xét ở đây.',
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = BÊN BẢO ĐẢM: người ở mục '1.1. Họ và tên' Phiếu yêu cầu xóa đăng ký (ký ở ô 'BÊN BẢO "
    "ĐẢM'), người sử dụng đất đứng tên mục 'I. Người sử dụng đất' Giấy chứng nhận. Chép theo CCCD / Giấy chứng nhận (giữ chữ "
    "IN HOA nếu giấy in hoa), bỏ danh xưng 'Ông/Bà'. KHÔNG lấy ngân hàng, giám đốc phòng giao dịch ký Phiếu, cán bộ ký giấy.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy, CHỈ theo thẻ CCCD. Phiếu / Giấy chứng nhận chỉ ghi 'Sinh "
    "năm' → bỏ field, không bịa 01/01.",
    "ChuHoSo_SoDinhDanh": "Số CCCD 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Phiếu mục 1.1 ('CCCD số'), Giấy chứng nhận ('CCCD "
    "số:').",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, Phiếu mục 1.1 ('… cấp ngày 01/06/2021'). KHÔNG lấy ngày "
    "cấp Giấy chứng nhận, ngày đăng ký thế chấp.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ viết ĐẦY ĐỦ, cùng dòng với số và ngày cấp ('do Cục CSQLHC về TTXH cấp' -> "
    "'Cục Cảnh sát quản lý hành chính về trật tự xã hội'). KHÔNG lấy cơ quan cấp Giấy chứng nhận.",
    "ChuHoSo_DiaChi": "NƠI CƯ TRÚ HIỆN TẠI của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}, địa danh HIỆN HÀNH ('thành "
    "phố Bắc Ninh' trên giấy là tỉnh Bắc Ninh): Phiếu mục '1.2. Địa chỉ liên hệ' (địa danh mới), rồi CCCD; Giấy chứng nhận "
    "(địa danh cũ) chỉ khi không có nguồn khác. KHÔNG lấy địa chỉ thửa đất.",
    "ChuHoSo_DienThoai": "Số điện thoại Phiếu mục '1.3. Số điện thoại'. Để trống / chỉ có dấu chấm thì bỏ field. KHÔNG lấy số "
    "của ngân hàng.",
    "ChuHoSo_Email": "Email Phiếu mục 1.3 ('Địa chỉ thư điện tử') nếu có địa chỉ thật.",
    "VoChong_HoTen": "Họ tên người thứ hai cùng đứng tên mục I Giấy chứng nhận / Phiếu mục 1 ('Và vợ/chồng …'). Chỉ một người "
    "thì bỏ field.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT theo địa danh HIỆN HÀNH, object {quocGia,tinh,xa,chiTietDuoiXa}: phần '(nay là …)' của "
    "Phiếu mục '2.2. Địa chỉ thửa đất' ('nay là thôn Tây, xã Tam Đa, thành phố Bắc Ninh' -> tinh='Bắc Ninh', xa='Xã "
    "Tam Đa', chiTietDuoiXa='thôn Tây'). Không có phần 'nay là' thì lấy địa chỉ thửa trên Phiếu / Giấy chứng nhận "
    "đổi sang xã, tỉnh hiện hành. KHÔNG lấy nơi cư trú.",
    "ThuaDat_DiaChiDayDu": "Địa chỉ thửa đất dạng chữ, chép NGUYÊN VĂN Phiếu mục '2.2. Địa chỉ thửa đất' GIỮ CẢ phần '(nay là "
    "…)' trên một dòng, vd 'thôn Tây, xã Đông Phú, huyện Yên Phong, tỉnh Bắc Ninh (nay là thôn Tây, xã Tam "
    "Đa, thành phố Bắc Ninh)'. Không có Phiếu thì theo Giấy chứng nhận mục II.1.b.",
    "ThuaDat_SoThua": "Số thửa: Phiếu mục '2.1. Thửa đất số', Giấy chứng nhận ('Thửa đất số'), trang bổ sung. Chỉ số.",
    "ThuaDat_SoTo": "Số tờ bản đồ: Phiếu mục 2.1 ('Tờ bản đồ số'), Giấy chứng nhận, trang bổ sung. Chỉ số.",
}

# Bỏ các mục của hồ sơ đăng ký mới (hợp đồng thế chấp, bên nhận bảo đảm theo Phiếu 01a); mục thế chấp lấy của bản xóa
# Quảng Trị.
_DROP = {"GCN_SoPhatHanh", "GCN_SoVaoSo", "HopDong_So", "HopDong_Ngay", "BenNhanBaoDam"}
_THE_CHAP = {"TheChap_DienTich", "TheChap_GiayChungNhan", "TheChap_NgayDangKy", "TheChap_BenNhanBaoDam", "TheChap_HoSoSo",
             "NguoiYeuCau_Vai"}

FIELDS: list[dict] = [
    {**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _BPBD_FIELDS if field["name"] not in _DROP
] + [field for field in _QT_XOA_FIELDS if field["name"] in _THE_CHAP]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "TheChap_NgayDangKy"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_DiaChi", "NguoiNop_DiaChi", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
