"""Facts nguồn cho "Quảng Trị - Đăng ký biến động theo thỏa thuận của các thành viên hộ gia đình hoặc của vợ và chồng …"
(1.013980).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file
Mapping_DangKyBienDong_ThoaThuanChiaTaiSanChungHoGiaDinh_DVC_QuangTri_KV6, sheet "Mapping" trùng khít tập
data[...]) nên dùng chung UI_COMP_BY_NAME và bộ facts của giao đất, chuyển mục đích Quảng Trị, viết lại mô tả theo hồ sơ biến
động theo thỏa thuận (sheet "Chú giải nguồn", "Điểm cần xác nhận"):
- chủ hồ sơ = người sử dụng đất đứng tên mục I Đơn Mẫu 18 (người NHẬN quyền theo văn bản thỏa thuận / bản án / xử lý tài sản
  thế chấp, đại diện những người sử dụng chung ở Mẫu 18a); thông tin cá nhân CCCD → giấy khai sinh → Đơn → văn bản công
  chứng → tờ khai thuế; CCCD in địa danh cũ thì nơi cư trú lấy theo Đơn / văn bản công chứng (địa danh mới);
- vợ/chồng = CHỈ vợ/chồng của chủ hồ sơ; người đồng sử dụng khác (anh em ở Mẫu 18a), chủ hộ cũ trên Giấy chứng nhận, các bên
  thỏa thuận khác KHÔNG phải vợ/chồng (điểm cần xác nhận 4: để trống);
- thửa đất theo Giấy chứng nhận đã cấp; địa chỉ thửa chép nguyên văn Giấy chứng nhận (điểm cần xác nhận 6);
- nội dung yêu cầu = nguyên văn mục "II. Nội dung biến động" của Đơn Mẫu 18.
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_KHONG_LAY_NGUOI_KHAC = (
    "KHÔNG lấy chủ hộ / người đứng tên Giấy chứng nhận cũ (vd 'Hộ bà …') khi người đó không đứng mục I Đơn, các bên thỏa "
    "thuận khác, người đồng sử dụng ở Mẫu 18a không đứng mục I, bên chuyển nhượng / bên thế chấp, công chứng viên, người ký "
    "Giấy chứng nhận, tài khoản đang đăng nhập."
)

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất đứng tên mục 'I. Người sử dụng đất …' của Đơn đăng ký biến động "
    "Mẫu số 18 ('- Tên: Ông …'), là người NHẬN quyền theo văn bản thỏa thuận / bản án / xử lý tài sản thế chấp (người đại "
    "diện khi nhiều người cùng sử dụng). Chép theo CCCD của đúng người nếu có, rồi Đơn; giữ chữ IN HOA nếu giấy in hoa, bỏ "
    "danh xưng và phần ', sinh ngày …'. " + _KHONG_LAY_NGUOI_KHAC,
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, rồi giấy khai sinh, Đơn ('sinh ngày 15/06/1977'), "
    "văn bản công chứng ('sinh ngày …'), tờ khai thuế. Danh sách Mẫu 18a chỉ ghi năm → không đủ.",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — CCCD, giấy khai sinh, danh xưng 'Ông' / 'Bà' gắn với chính người đó. Không "
    "suy từ tên.",
    "ChuHoSo_SoDinhDanh": "Số định danh / CCCD 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Đơn ('CCCD: …'), Mẫu 18a, văn bản công "
    "chứng, tờ khai thuế ('Số định danh cá nhân'). KHÔNG lấy số CMND cũ ghi trong ngoặc, số Giấy chứng nhận, số công chứng.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: mặt sau CCCD ('Ngày, tháng, "
    "năm'), Mẫu 18a cột 'Ngày, tháng, năm cấp', văn bản công chứng ('cấp ngày …'). KHÔNG lấy ngày cấp Giấy chứng nhận, ngày "
    "công chứng, ngày ký Đơn.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp: chức danh người ký mặt sau CCCD ('Cục trưởng "
    "Cục Cảnh sát quản lý hành chính về trật tự xã hội' → 'Cục Cảnh sát quản lý hành chính về trật tự xã hội'), văn bản công "
    "chứng ('tại Cục …'), Mẫu 18a cột 'Cơ quan cấp'. KHÔNG lấy cơ quan cấp Giấy chứng nhận, Văn phòng công chứng.",
    "ChuHoSo_NoiCuTru": "NƠI THƯỜNG TRÚ HIỆN TẠI của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: Đơn mục I 'Địa chỉ', "
    "văn bản công chứng ('nơi thường trú tại …') — địa danh mới; CCCD chỉ dùng khi không có nguồn trên (CCCD cũ in địa danh "
    "trước sắp xếp, còn thị xã / huyện). 'Tổ dân phố Tam Sơn, phường Tam Sơn, thành phố Bắc Ninh' → tinh 'Bắc Ninh', xa "
    "'Phường Tam Sơn', chiTietDuoiXa 'Tổ dân phố Tam Sơn'. KHÔNG lấy địa chỉ thửa đất.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ (Đơn mục I 'Điện thoại liên hệ', tờ khai thuế 'Điện thoại'), chỉ chữ số. "
    "Ô để trống → bỏ field.",
    "ChuHoSo_Email": "Email của CHỦ HỒ SƠ (Đơn 'Hộp thư điện tử'); để trống → bỏ field.",
    "VoChong_HoTen": "Họ tên VỢ/CHỒNG của chủ hồ sơ CÙNG đứng tên nhận quyền ('… và vợ Bà …' ở mục I Đơn, Mẫu 18a ghi rõ vợ / "
    "chồng). Người đồng sử dụng khác (anh, chị, em, con, mẹ) KHÔNG phải vợ/chồng → bỏ field. " + _KHONG_LAY_NGUOI_KHAC,
    "VoChong_SoDinhDanh": "Số CCCD của người ở VoChong_HoTen, chỉ chữ số. Không có VoChong_HoTen thì bỏ field.",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN toàn bộ mục 'II. Nội dung biến động' của Đơn đăng ký biến động Mẫu số 18 (vd 'Có nhu "
    "cầu đăng ký cấp mới giấy chứng nhận quyền sử dụng đất: Nhận thoả thuận chia tài sản chung. Thửa đất số: 158; Tờ bản đồ "
    "số: 182; Diện tích: 215,6 m2'), đủ các dòng theo thứ tự, nối dòng bằng '. ' khi dòng trước không có dấu câu. Không tóm "
    "tắt, không thêm tên thủ tục, không chép mục III, IV, V, không chép chú thích.",
    "ThuaDat_SoThua": "Số thửa đất biến động: 'Thửa đất số' trên Giấy chứng nhận, rồi Đơn mục II, văn bản thỏa thuận / bản án, "
    "tờ khai thuế. Chỉ số.",
    "ThuaDat_SoTo": "Số tờ bản đồ của thửa đó: 'tờ bản đồ số' Giấy chứng nhận, rồi Đơn, văn bản thỏa thuận, tờ khai thuế. Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT, một dòng chữ, chép NGUYÊN VĂN mục 'Địa chỉ' thửa đất trên Giấy chứng nhận (vd 'Xóm "
    "Xanh, thôn Tam Sơn, xã Tam Sơn, thị xã Từ Sơn, tỉnh Bắc Ninh'); không có thì 'Địa chỉ' thửa đất trong văn bản thỏa "
    "thuận / công chứng. Tờ khai thuế chỉ ghi xã, tỉnh → chỉ dùng khi không có nguồn trên. KHÔNG phải nơi cư trú.",
}

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
# Địa chỉ thửa là một dòng chữ nguyên văn Giấy chứng nhận, không tách cấp.
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
