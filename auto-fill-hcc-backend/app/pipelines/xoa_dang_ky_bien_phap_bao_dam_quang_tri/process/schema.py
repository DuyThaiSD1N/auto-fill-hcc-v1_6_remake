"""Facts nguồn cho "Quảng Trị - Xóa đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất" (1.011443).

Form Form.io bước 1 CÙNG TEMPLATE với giao đất, chuyển mục đích Quảng Trị (file Mapping_XoaDangKyTheChap, sheet "Mapping
form DVC" trùng khít tập data[...]) nên dùng chung UI_COMP_BY_NAME và bộ facts, viết lại mô tả theo hồ sơ xóa thế chấp:
chủ hồ sơ = bên bảo đảm (Phiếu yêu cầu Mẫu 03a mục 1), thửa đất + Giấy chứng nhận theo Phiếu mục 2, thông tin đăng ký thế
chấp theo trang bổ sung Giấy chứng nhận. Địa chỉ thửa chép nguyên văn (địa danh cũ + phần "nay là …").
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = BÊN BẢO ĐẢM: người sử dụng đất đứng tên mục 'I. Người sử dụng đất' Giấy chứng nhận, "
    "người ở mục '1.1. Họ và tên' Phiếu yêu cầu xóa đăng ký (ký ở ô 'BÊN BẢO ĐẢM'). Chép theo CCCD / Giấy chứng nhận (giữ "
    "chữ IN HOA nếu giấy in hoa), bỏ danh xưng 'Ông/Bà'. KHÔNG lấy ngân hàng, giám đốc phòng giao dịch, cán bộ ký giấy.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy, theo CCCD. Phiếu / Giấy chứng nhận chỉ ghi 'Sinh năm' → "
    "bỏ field.",
    "ChuHoSo_SoDinhDanh": "Số CCCD 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Phiếu mục 1.1 ('CCCD số'), Giấy chứng nhận.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, Phiếu mục 1.1 ('… cấp ngày 01/02/2021'). KHÔNG lấy ngày "
    "cấp Giấy chứng nhận.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp ('do Cục CSQLHC về TTXH cấp' -> 'Cục Cảnh sát "
    "quản lý hành chính về trật tự xã hội'). KHÔNG lấy cơ quan cấp Giấy chứng nhận.",
    "ChuHoSo_NoiCuTru": "NƠI CƯ TRÚ HIỆN TẠI của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: Phiếu mục '1.2. Địa chỉ "
    "liên hệ' (địa danh mới), rồi CCCD; Giấy chứng nhận (địa danh cũ) chỉ khi không có nguồn khác. KHÔNG lấy địa chỉ thửa.",
    "ChuHoSo_DienThoai": "Số điện thoại Phiếu mục '1.3. Số điện thoại'. Để trống / dấu chấm thì bỏ field.",
    "ChuHoSo_Email": "Email Phiếu mục 1.3 ('Địa chỉ thư điện tử') nếu có địa chỉ thật.",
    "VoChong_HoTen": "Họ tên người thứ hai cùng đứng tên mục I Giấy chứng nhận / Phiếu mục 1 ('Và vợ/chồng …'). Chỉ một người "
    "thì bỏ field.",
    "VoChong_SoDinhDanh": "Số CCCD/CMND của người ở VoChong_HoTen, chỉ chữ số.",
    "Don_NoiDungDeNghi": "Bỏ field (thủ tục này ghép nội dung yêu cầu từ các mục TheChap_* và ThuaDat_*).",
    "ThuaDat_SoThua": "Số thửa: Phiếu mục '2.1. Thửa đất số', Giấy chứng nhận ('Thửa đất số'). Chỉ số.",
    "ThuaDat_SoTo": "Số tờ bản đồ: Phiếu mục 2.1 ('Tờ bản đồ số'), Giấy chứng nhận. Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT chép NGUYÊN VĂN Phiếu mục '2.2. Địa chỉ thửa đất' PHẦN TRƯỚC ngoặc '(nay là …)' (vd "
    "'thôn Tây, xã Hòa Bình, huyện Mẫu, tỉnh Bắc Ninh'), một dòng chữ; không có Phiếu thì theo Giấy chứng nhận "
    "mục II.1.b. KHÔNG phải nơi cư trú.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "ThuaDat_DiaChiHienNay", "desc": "Phần trong ngoặc '(nay là …)' sau địa chỉ thửa ở Phiếu mục 2.2, chép nguyên "
     "văn phần sau chữ 'nay là' (vd 'thôn Đông, xã Hòa Bình, thành phố Bắc Ninh'). Không có thì bỏ field."},
    {"name": "TheChap_DienTich", "desc": "Phiếu mục '2.3. Diện tích đất thế chấp' chép nguyên văn kể cả phần bằng chữ, vd "
     "'288,9 m² (bằng chữ: Hai trăm tám mươi tám phẩy chín mét vuông)'."},
    {"name": "TheChap_GiayChungNhan", "desc": "Phiếu mục '2.4.' chép NGUYÊN VĂN câu về Giấy chứng nhận (tên giấy, số phát hành, "
     "số vào sổ cấp GCN, cơ quan cấp, ngày cấp), vd 'Giấy chứng nhận quyền sử dụng đất … số DD 123456, số vào sổ cấp GCN: "
     "CS 01234 do Sở … cấp ngày 01/02/2021'. Không có Phiếu thì ghép từ Giấy chứng nhận."},
    {"name": "TheChap_NgayDangKy", "desc": "Ngày đăng ký thế chấp ghi ở trang bổ sung / mục IV Giấy chứng nhận ('05/03/2021: "
     "Thế chấp QSDĐ với …'), dd/mm/yyyy."},
    {"name": "TheChap_BenNhanBaoDam", "desc": "BÊN NHẬN BẢO ĐẢM (ngân hàng, tổ chức tín dụng) viết ĐẦY ĐỦ theo trang bổ sung "
     "Giấy chứng nhận / con dấu Phiếu, vd 'Ngân hàng Nông nghiệp và Phát triển nông thôn Việt Nam – Chi nhánh huyện A – "
     "Phòng giao dịch B'. Không ghi họ tên giám đốc."},
    {"name": "TheChap_HoSoSo", "desc": "Số hồ sơ đăng ký thế chấp ở trang bổ sung ('theo hồ sơ số 01234.5678.TC'), nguyên văn."},
    {"name": "NguoiYeuCau_Vai", "desc": "Ô được tích ở Phiếu mục '1. Người yêu cầu xóa thế chấp' (vd 'Bên bảo đảm', 'Bên nhận "
     "bảo đảm'). Không ô nào tích thì bỏ field."},
]

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "TheChap_NgayDangKy"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
# Địa chỉ thửa là chữ nguyên văn Phiếu (địa danh cũ), không tách cấp.
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
