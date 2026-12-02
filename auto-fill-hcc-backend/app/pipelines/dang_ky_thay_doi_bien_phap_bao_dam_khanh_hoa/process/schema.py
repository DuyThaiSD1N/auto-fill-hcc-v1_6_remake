"""Facts nguồn cho "Khánh Hòa - Đăng ký thay đổi biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất"
(1.011442).

Form Form.io bước 1 CÙNG TEMPLATE ba khối với các thủ tục đất đai Khánh Hòa (file
Mapping_DangKyThayDoi_BPBD_QSDD_NguyenThiTinh_BacNinh, sheet "ĐK thay đổi BPBĐ - VPĐKĐĐ" trùng khít tập data[...]) nên dùng
chung UI_COMP_BY_NAME. Bộ facts người / thửa đất lấy của đăng ký biện pháp bảo đảm Khánh Hòa (1.011441), viết lại mô tả theo
hồ sơ thay đổi, bỏ các mục của hồ sơ đăng ký mới (hợp đồng thế chấp, bên nhận bảo đảm, số Giấy chứng nhận) và người thứ
hai (form không có khối vợ/chồng), thêm nội dung Phiếu mục 3 và vai người yêu cầu ở Phiếu mục 1.

Nguồn theo thứ tự của file mapping: CCCD → Giấy chứng nhận → Phiếu yêu cầu 02a → hồ sơ kỹ thuật thửa đất / quyết định căn
cứ. Bẫy chính: Giấy chứng nhận ghi hai người nhưng mục IV đã chuyển quyền cho một người; Giấy chứng nhận / hồ sơ kỹ thuật chỉ
ghi năm sinh và số CMND cũ; hồ sơ kỹ thuật lập theo bản đồ cũ (tờ 06 thửa 263, Giấy chứng nhận tờ 38 thửa 95); CCCD ghi xã
cũ, Phiếu ghi xã mới; con dấu, chữ ký ngân hàng nằm ngay trên Phiếu.
"""

from app.pipelines.dang_ky_bien_phap_bao_dam_khanh_hoa.process.schema import FIELDS as _BPBD_FIELDS
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_LoaiChuThe": '"Tổ chức" nếu bên bảo đảm (người đứng tên Giấy chứng nhận) là công ty/doanh nghiệp/HTX/cơ quan; '
    '"Cá nhân" nếu là người. Ngân hàng là bên NHẬN bảo đảm, không xét ở đây.',
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = BÊN BẢO ĐẢM: người sử dụng đất HIỆN TẠI trên Giấy chứng nhận (mục I; nếu mục 'IV. "
    "Những thay đổi sau khi cấp' ghi đã chuyển quyền 'thành của bà …' thì lấy người đó), người ký ô 'BÊN BẢO ĐẢM' của Phiếu "
    "yêu cầu Mẫu 02a. Chép theo CCCD (giữ chữ IN HOA như thẻ), bỏ 'Hộ', 'Ông/Bà'. KHÔNG lấy ngân hàng, phó trưởng phòng ký "
    "Phiếu, Tổng Giám đốc ký quyết định, cán bộ ký giấy.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy, CHỈ theo thẻ CCCD ('Ngày sinh / Date of birth', đối "
    "chiếu MRZ). Giấy chứng nhận / hồ sơ kỹ thuật chỉ ghi 'Sinh năm' → bỏ field, không bịa 01/01.",
    "ChuHoSo_SoDinhDanh": "Số CCCD 12 số của CHỦ HỒ SƠ, chỉ chữ số, theo thẻ CCCD ('Số / No.'). KHÔNG lấy số CMND cũ 9 số "
    "ghi trên Giấy chứng nhận, mã số thuế ngân hàng trên con dấu.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy: mặt sau thẻ ('Ngày, tháng, năm / Date, month, year'). KHÔNG "
    "lấy ngày cấp Giấy chứng nhận, ngày chứng thực, ngày ký Phiếu.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ viết ĐẦY ĐỦ: thẻ ký 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ "
    "XÃ HỘI' → 'Cục Cảnh sát quản lý hành chính về trật tự xã hội'; thẻ căn cước mới → 'Bộ Công an'. KHÔNG lấy cơ quan cấp "
    "Giấy chứng nhận.",
    "ChuHoSo_DiaChi": "NƠI CƯ TRÚ HIỆN TẠI của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}, địa danh HIỆN HÀNH: Phiếu "
    "mục 1 'Địa chỉ liên hệ' KHI người yêu cầu đăng ký là bên bảo đảm ('Xóm 2 Thôn Liên Ấp xã Liên Bão TP Bắc Ninh' -> "
    "tinh='Bắc Ninh', xa='Xã Liên Bão', chiTietDuoiXa='Xóm 2, Thôn Liên Ấp'), rồi 'Nơi thường trú' trên CCCD (bỏ cấp "
    "huyện), rồi Giấy chứng nhận. KHÔNG lấy địa chỉ thửa đất, địa chỉ ngân hàng.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHÍNH bên bảo đảm: Phiếu mục 1 'Số điện thoại' KHI người yêu cầu đăng ký là bên "
    "bảo đảm; giấy ủy quyền. Người yêu cầu là ngân hàng (bên nhận bảo đảm) thì số đó KHÔNG phải của chủ hồ sơ → bỏ field.",
    "ChuHoSo_Email": "Email của CHÍNH bên bảo đảm nếu giấy ghi địa chỉ thật (Phiếu mục 1 'Thư điện tử'); trống thì bỏ.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT (tài sản bảo đảm) object {quocGia,tinh,xa,chiTietDuoiXa}: Giấy chứng nhận mục "
    "II.1.b 'Địa chỉ' ('xã Việt Đoàn, huyện Tiên Du, tỉnh Bắc Ninh' -> tinh='Bắc Ninh', xa='Việt Đoàn'; hệ thống tự đổi xã "
    "cũ sang xã hiện hành), giữ thôn / xứ đồng nếu giấy ghi. KHÔNG lấy nơi cư trú của người, địa chỉ ngân hàng.",
    "ThuaDat_DiaChiDayDu": "Địa chỉ thửa đất dạng chữ, chép NGUYÊN VĂN Giấy chứng nhận mục II.1.b 'Địa chỉ' trên một dòng, giữ "
    "địa danh cũ (vd 'xã Việt Đoàn, huyện Tiên Du, tỉnh Bắc Ninh'); có phần '(nay là …)' thì giữ cả phần đó.",
    "ThuaDat_SoThua": "Số thửa: Giấy chứng nhận 'a) Thửa đất số', trang bổ sung 'Thửa đất số'. Chỉ số. KHÔNG lấy 'Số thửa' của "
    "hồ sơ kỹ thuật thửa đất (bản đồ cũ).",
    "ThuaDat_SoTo": "Số tờ bản đồ: Giấy chứng nhận 'tờ bản đồ số', trang bổ sung 'Tờ bản đồ số'. Chỉ số. KHÔNG lấy 'Số tờ bản "
    "đồ' của hồ sơ kỹ thuật thửa đất (bản đồ cũ).",
}

# Mục của hồ sơ đăng ký mới (hợp đồng, bên nhận bảo đảm, số Giấy chứng nhận) không vào form thay đổi; form không có khối
# vợ/chồng và nội dung yêu cầu chép nguyên văn Phiếu nên người thứ hai không cần.
_DROP = {"GCN_SoPhatHanh", "GCN_SoVaoSo", "HopDong_So", "HopDong_Ngay", "BenNhanBaoDam", "VoChong_HoTen",
         "VoChong_SoDinhDanh"}

_EXTRA_FIELDS: list[dict] = [
    {"name": "Phieu_NoiDungThayDoi", "desc": "Chép NGUYÊN VĂN Phiếu yêu cầu Mẫu 02a mục '3. Nội dung yêu cầu đăng ký thay "
     "đổi' (đoạn có thể nối sang trang sau), giữ dấu câu, chữ hoa, dấu gạch như Phiếu; nối dòng bị ngắt do khổ giấy bằng dấu "
     "cách. Vd 'Thay đổi Bên nhận thế chấp từ Ngân hàng TMCP Ngoại thương Việt Nam - Chi nhánh Kinh Bắc – Phòng giao dịch "
     "Từ Sơn thành Ngân hàng TMCP Ngoại thương Việt Nam - Chi nhánh Kinh Bắc – Phòng giao dịch Nguyễn Trãi.' Không chép "
     "mục 2, mục 4–6."},
    {"name": "ThayDoi_CanCu", "desc": "VĂN BẢN CĂN CỨ đăng ký thay đổi (không phải hợp đồng thế chấp gốc, không phải Giấy chứng "
     "nhận), rút gọn '<loại văn bản> số <số hiệu> ngày <dd/mm/yyyy>' (vd 'Quyết định số 865/QĐ-VCB-TCNS ngày 21/04/2025'): "
     "Phiếu mục 5 'Giấy tờ kèm theo' và chính văn bản đó (số bị dấu che thì lấy theo Phiếu). Không có thì bỏ."},
    {"name": "NguoiYeuCau_Vai", "desc": "Ô được đánh dấu ở Phiếu mục '1. Người yêu cầu đăng ký': 'Bên bảo đảm', 'Bên nhận bảo "
     "đảm', 'Bên kế thừa', 'Quản tài viên' hoặc 'Chi nhánh của pháp nhân'. Không rõ ô nào thì bỏ."},
    {"name": "NguoiYeuCau_DienThoai", "desc": "Số điện thoại ở Phiếu mục 1 (của người yêu cầu đăng ký), chỉ chữ số."},
]

FIELDS: list[dict] = [
    {**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _BPBD_FIELDS if field["name"] not in _DROP
] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_DiaChi", "NguoiNop_DiaChi", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
