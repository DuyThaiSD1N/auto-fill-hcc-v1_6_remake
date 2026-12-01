"""Facts nguồn cho "Quảng Trị - Đăng ký biến động … đổi tên hoặc thay đổi thông tin về người sử dụng đất" (1.013833).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file Mapping_DangKyBienDong_ThayDoiThongTin, sheet
"Mapping ĐK biến động" trùng khít tập data[...]) nên dùng chung UI_COMP_BY_NAME và bộ facts của đính chính GCN Quảng Trị
(cũng nguồn Đơn đăng ký biến động Mẫu 18), viết lại mô tả theo hồ sơ thay đổi thông tin:
- chủ hồ sơ = người đứng đầu Đơn mục I ("Hộ ông A" → A); số CCCD / ngày cấp là của thẻ HIỆN TẠI (số mới sau chỉnh lý),
  không lấy số cũ đã hủy ở mục II / giấy xác nhận của Công an xã;
- địa chỉ chủ hồ sơ theo địa danh MỚI ("nay là …" của Đơn, đơn xin xác nhận) → CCCD;
- vợ/chồng: người thứ hai ở Đơn mục I; Đơn chỉ ghi hộ thì người khác giới cùng hộ có CCCD trong hồ sơ (mapper cảnh báo);
- nội dung yêu cầu = nguyên văn mục II; thửa đất chỉ theo Giấy chứng nhận.
"""

from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.schema import FIELDS as _BASE_FIELDS
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất đứng ĐẦU ở mục 'I. Người sử dụng đất, chủ sở hữu tài sản gắn "
    "liền với đất' của Đơn đăng ký biến động (Mẫu số 18): 'Tên: Hộ ông Lê Văn An, năm sinh 1970' → 'Lê Văn An'; 'Ông A và "
    "bà B' → A. Chép theo CCCD của đúng người nếu có (giữ chữ IN HOA như thẻ), rồi Đơn; bỏ 'Hộ', 'ông', 'bà'. Không lấy bên "
    "được ủy quyền, cán bộ công an ký xác nhận, tài khoản đang đăng nhập.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD ('Ngày sinh'), đơn xin xác nhận ('Sinh ngày'), "
    "giấy ủy quyền. Đơn Mẫu 18 chỉ ghi 'năm sinh' → không đủ, bỏ field nếu không có nguồn khác.",
    "ChuHoSo_SoDinhDanh": "Số CCCD/căn cước 12 số HIỆN TẠI của CHỦ HỒ SƠ, chỉ chữ số: thẻ CCCD ('Số / No.', đối chiếu MRZ "
    "mặt sau), Đơn mục I 'Giấy tờ nhân thân', số MỚI ở mục II ('Chỉnh lý thông tin \"CCCD số: <cũ>\" thành \"CCCD số: "
    "<mới>\"' → <mới>), giấy xác nhận ('số định danh cá nhân mới đang sử dụng'). KHÔNG lấy số cũ đã hủy, số CMND 9 số.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD HIỆN TẠI của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: mặt sau thẻ "
    "('Ngày, tháng, năm'), đơn xin xác nhận ('… cấp ngày …' ngay sau số định danh mới). KHÔNG lấy ngày cấp thẻ CŨ (số đã "
    "hủy), ngày cấp Giấy chứng nhận, ngày làm đơn, ngày công an xác nhận.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD HIỆN TẠI của CHỦ HỒ SƠ: thẻ CCCD gắn chip ký 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH "
    "VỀ TRẬT TỰ XÃ HỘI' → 'Cục Cảnh sát quản lý hành chính về trật tự xã hội'; thẻ căn cước mới → 'Bộ Công an'; đơn xin "
    "xác nhận ('… tại Cục Cảnh sát QLHC về TTXH'). KHÔNG lấy cơ quan cấp Giấy chứng nhận.",
    "ChuHoSo_NoiCuTru": "NƠI CƯ TRÚ HIỆN TẠI của CHỦ HỒ SƠ theo địa danh MỚI, object {quocGia,tinh,xa,chiTietDuoiXa}: phần "
    "'(nay là …)' của mục 'Địa chỉ' trên Đơn (vd 'Thôn Tây, xã Cam Thành, huyện Cam Lộ, tỉnh Quảng Trị (nay là thôn Đông, "
    "xã Cam Lộ, tỉnh Quảng Trị)' → tinh 'Quảng Trị', xa 'Xã Cam Lộ', chiTietDuoiXa 'Thôn Đông'), 'Nơi thường trú' trên đơn "
    "xin xác nhận, rồi CCCD (địa danh cũ). KHÔNG lấy địa chỉ thửa đất, 'Kính gửi'.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ: Đơn mục I 'Điện thoại liên hệ', chỉ chữ số. Không ghi thì bỏ field.",
    "ChuHoSo_Email": "Email ở Đơn mục I 'Hộp thư điện tử' nếu có địa chỉ thật; '…' / để trống thì bỏ field.",
    "VoChong_HoTen": "Họ tên VỢ/CHỒNG của chủ hồ sơ: người đứng tên thứ hai ở Đơn mục I ('và bà …'). Đơn chỉ ghi 'Hộ ông "
    "A' thì lấy người có CCCD trong hồ sơ KHÁC GIỚI với chủ hồ sơ, năm sinh chênh dưới 15 năm (con cái, người sinh sau chủ "
    "hồ sơ từ 15 năm trở lên KHÔNG phải vợ/chồng). Theo CCCD của người đó (giữ chữ IN HOA như thẻ); bỏ 'ông', 'bà'. Nhiều "
    "người hợp điều kiện hoặc không chắc thì bỏ field.",
    "VoChong_SoDinhDanh": "Số CCCD 12 số của đúng người ở VoChong_HoTen, chỉ chữ số (thẻ CCCD, Đơn). KHÔNG lấy CMND 9 số cũ.",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN mục 'II. Nội dung biến động' của Đơn (giữ ngoặc kép, vd 'Chỉnh lý thông tin \"CCCD "
    "số: 045070001234\" thành \"CCCD số: 045072012345\"'; nhiều ý thì giữ dấu '-' đầu mỗi ý). Bỏ dòng chấm chấm trống. "
    "Không tóm tắt, không thêm tên thủ tục.",
    "ThuaDat_SoThua": "Số thửa đất: 'Thửa đất số' trên Giấy chứng nhận, rồi Đơn nếu ghi rõ 'thửa đất số'. Chỉ số. KHÔNG lấy "
    "'SĐC', số vào sổ.",
    "ThuaDat_SoTo": "Số tờ bản đồ: 'Tờ bản đồ số' trên Giấy chứng nhận, rồi Đơn nếu ghi rõ 'tờ bản đồ số'. Chỉ số. KHÔNG lấy "
    "'SĐC: Q05-T012' (quyển/trang sổ địa chính).",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT, object {quocGia,tinh,xa,chiTietDuoiXa}: trang 'Những thay đổi sau khi cấp' của Giấy "
    "chứng nhận ('Đổi tên địa chỉ thửa đất thành …'), rồi mục 'Địa chỉ' thửa đất trang 1 Giấy chứng nhận. Hồ sơ không có "
    "Giấy chứng nhận thì bỏ field — KHÔNG lấy 'Địa chỉ' người sử dụng đất ở Đơn mục I.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "Don_NguoiSuDungDat", "desc": "Chép NGUYÊN VĂN dòng 'Tên' ở Đơn mục I (vd 'Hộ ông Lê Văn An, năm sinh 1970' "
     "hoặc 'Ông Lê Văn An và bà Trần Thị Bình'), bỏ dấu phẩy cuối."},
]

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _BASE_FIELDS] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
