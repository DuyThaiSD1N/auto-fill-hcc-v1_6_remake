"""Facts nguồn cho "Quảng Trị - Xác nhận về điều kiện diện tích bình quân nhà ở để đăng ký thường trú …" (1.013314).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file Mapping_XacNhanDienTichNhaO_DKThuongTru, sheet
"Mapping eform": người nộp, chủ hồ sơ owner*/province1/district1, isOwnerDossier, isCheckPostOfficerQBH,
noidungyeucaugiaiquyet) — trùng form 1.115148 Quảng Trị (không có khối eform thửa đất) nên dùng chung UI_COMP_BY_NAME.
Mục II.2 / III của Tờ khai (diện tích, số người đăng ký) không có ô riêng: dùng để ghép ô nội dung yêu cầu.
"""

from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

FIELDS: list[dict] = [
    {"name": "ChuHoSo_HoTen", "desc": "Họ tên CHỦ HỒ SƠ = NGƯỜI ĐỀ NGHỊ ở Tờ khai mục 'I. THÔNG TIN NGƯỜI ĐỀ NGHỊ – 1. Họ, chữ đệm và tên' (người ký 'Người đề nghị'). CCCD của đúng người này có thì chép theo CCCD. KHÔNG lấy chủ nhà / người đứng tên Giấy chứng nhận / bên cho thuê, cho mượn, cán bộ xác nhận."},
    {"name": "ChuHoSo_NgaySinh", "desc": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD của đúng người, rồi Tờ khai mục 'I.2'. Tờ khai chỉ ghi năm ('…/…/1975') → không đủ, bỏ field nếu không có CCCD."},
    {"name": "ChuHoSo_GioiTinh", "desc": "Giới tính CHỦ HỒ SƠ: Nam/Nữ theo CCCD hoặc danh xưng Ông/Bà của chính người đó. Không suy từ tên."},
    {"name": "ChuHoSo_SoDinhDanh", "desc": "Số định danh cá nhân 12 số của CHỦ HỒ SƠ, chỉ chữ số (bỏ dấu chấm): Tờ khai mục 'I.3. Số định danh cá nhân', CCCD. KHÔNG lấy số CMND 9 số cũ ghi trên Giấy chứng nhận / đơn cũ."},
    {"name": "ChuHoSo_NgayCap", "desc": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh (mặt sau CCCD). Không có thì bỏ field."},
    {"name": "ChuHoSo_NoiCap", "desc": "Nơi cấp CCCD của CHỦ HỒ SƠ (mặt sau thẻ: 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI' → 'Cục Cảnh sát quản lý hành chính về trật tự xã hội'; thẻ căn cước mới 'Bộ Công an'). Không có thì bỏ field."},
    {"name": "ChuHoSo_NoiCuTru", "desc": "NƠI CƯ TRÚ (thường trú) của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: 'Nơi thường trú' trên CCCD (có xóm/thôn), rồi Tờ khai mục 'I.4. Nơi cư trú', 'Hộ khẩu thường trú' trên đơn cũ. KHÔNG lấy địa chỉ chỗ ở hợp pháp đề nghị xác nhận (mục II.1)."},
    {"name": "ChuHoSo_DienThoai", "desc": "Số điện thoại của CHỦ HỒ SƠ nếu giấy tờ có ghi, chỉ chữ số."},
    {"name": "ChuHoSo_Email", "desc": "Email của CHỦ HỒ SƠ nếu giấy tờ có ghi; không có thì bỏ field."},
    {"name": "NguoiNop_HoTen", "desc": "Họ tên BÊN ĐƯỢC ỦY QUYỀN, CHỈ khi hồ sơ có giấy ủy quyền cho cá nhân. Chủ nhà / bên cho thuê, cho mượn không phải người nộp. Không có ủy quyền thì BỎ field."},
    {"name": "NguoiNop_NgaySinh", "desc": "Ngày sinh đầy đủ của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy. Chỉ có năm thì bỏ field."},
    {"name": "NguoiNop_GioiTinh", "desc": "Giới tính BÊN ĐƯỢC ỦY QUYỀN: Nam/Nữ theo danh xưng Ông/Bà hoặc CCCD."},
    {"name": "NguoiNop_SoDinhDanh", "desc": "Số CCCD/căn cước của BÊN ĐƯỢC ỦY QUYỀN, chỉ chữ số."},
    {"name": "NguoiNop_NgayCap", "desc": "Ngày cấp căn cước của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy."},
    {"name": "NguoiNop_NoiCap", "desc": "Nơi cấp căn cước của BÊN ĐƯỢC ỦY QUYỀN."},
    {"name": "NguoiNop_NoiCuTru", "desc": "NƠI CƯ TRÚ của BÊN ĐƯỢC ỦY QUYỀN, object {quocGia,tinh,xa,chiTietDuoiXa}."},
    {"name": "NguoiNop_DienThoai", "desc": "Số điện thoại của chính BÊN ĐƯỢC ỦY QUYỀN nếu giấy tờ ghi."},
    {"name": "NguoiNop_Email", "desc": "Email của BÊN ĐƯỢC ỦY QUYỀN nếu có."},
    {"name": "ChoO_DiaChi", "desc": "Địa chỉ CHỖ Ở HỢP PHÁP đề nghị xác nhận (Tờ khai mục 'II.1. Địa chỉ chỗ ở hợp pháp'), viết đủ một dòng: số nhà + đường, phường/xã, tỉnh/thành phố; bỏ cấp quận/huyện cũ, viết đủ chữ viết tắt ('Tp.' -> 'thành phố', 'P.' -> 'phường'). Vd '12 Lê Lợi, phường Đông Hà, tỉnh Quảng Trị'."},
    {"name": "ThuaDat_SoThua", "desc": "Số thửa đất của chỗ ở: 'Thửa đất số' trên Giấy chứng nhận, rồi xác nhận của UBND trên đơn cũ. Chỉ số."},
    {"name": "ThuaDat_SoTo", "desc": "Số tờ bản đồ của chỗ ở: 'tờ bản đồ số' trên Giấy chứng nhận. Chỉ số."},
    {"name": "DienTich_ThuaDat", "desc": "Diện tích thửa đất (m²) dạng số như giấy ghi, vd '107,5': Tờ khai mục II.2 'Diện tích thửa đất', rồi Giấy chứng nhận 'Diện tích'."},
    {"name": "DienTich_XayDung", "desc": "Diện tích xây dựng (m²) ở Tờ khai mục II.2, dạng số, vd '94,7'."},
    {"name": "DienTich_San", "desc": "Diện tích sàn (m²) ở Tờ khai mục II.2, dạng số, vd '94,7'."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
