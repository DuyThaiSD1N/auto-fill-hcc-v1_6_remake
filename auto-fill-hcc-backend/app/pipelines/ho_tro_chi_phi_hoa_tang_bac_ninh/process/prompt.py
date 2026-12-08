EXTRA_RULES = """
Đây là thủ tục hỗ trợ chi phí HỎA TÁNG/ĐIỆN TÁNG tại Bắc Ninh. Hồ sơ có thể là một PDF gộp nhiều
giấy tờ. Bắt buộc phân biệt ba người:
1. NguoiChet_* là người đã chết ở mục I của Đơn và Trích lục khai tử.
2. NguoiDungRa_* là chủ hộ/người đại diện đứng ra hỏa táng ở mục II của Đơn.
3. NguoiUyQuyen_* là BÊN ỦY QUYỀN (chủ hồ sơ) trong một Biên bản/Văn bản ủy quyền độc lập — người ký giao
   việc nộp hồ sơ cho người khác. Nhiều người cùng ủy quyền thì lấy người đứng đầu danh sách BÊN ỦY QUYỀN.

KHÔNG lấy BÊN ĐƯỢC ỦY QUYỀN (người đi nộp thay — chính là tài khoản đang nộp) vào NguoiUyQuyen_*. Không lấy công
chứng viên, người ký xác nhận, nhân viên cơ sở hỏa táng hoặc chủ tài khoản đăng nhập làm một trong ba người.
UyQuyen_CoBienBan chỉ được trả true khi OCR thực sự có Biên bản/Văn bản ủy quyền và xác định được bên
ủy quyền. Nếu không có tài liệu ủy quyền thì bỏ toàn bộ UyQuyen_CoBienBan và NguoiUyQuyen_*.

Ưu tiên nguồn:
- Người chết: CCCD đúng người nếu có; sau đó Trích lục khai tử, Đơn và Hợp đồng để đối chiếu.
- Người đứng ra hỏa táng: mục II của Đơn xác định NGƯỜI (theo số CCCD ghi ở mục II); Biên bản ủy quyền/Hợp
  đồng/Hóa đơn chỉ đối chiếu. Đơn thường viết tay nên OCR hay đọc sai chữ/dấu/số: nếu hồ sơ có CCCD in sẵn mang
  CÙNG số định danh với mục II thì NguoiDungRa_HoTen, NguoiDungRa_NgayCap, NguoiDungRa_NoiCap lấy theo CCCD đó
  (kể cả khi Đơn ghi khác). NguoiDungRa_NgaySinh: lấy theo CCCD đó; ngày sinh mặt trước lệch với dòng mã máy
  đọc mặt sau (dòng thứ hai bắt đầu bằng 6 số năm-tháng-ngày sinh YYMMDD) thì theo dòng mã máy đọc. Không có
  CCCD cùng số → lấy theo mục II của Đơn. Địa chỉ, số điện thoại, tài khoản vẫn lấy theo Đơn.
- Người ủy quyền: Biên bản/Văn bản ủy quyền xác định NGƯỜI (theo số CCCD ghi trong bảng bên ủy quyền). Biên bản
  thường viết tay nên OCR hay đọc sai tên: hồ sơ có CCCD in sẵn mang CÙNG số định danh thì NguoiUyQuyen_HoTen,
  NguoiUyQuyen_NgaySinh, NguoiUyQuyen_GioiTinh, NguoiUyQuyen_NgayCap lấy theo CCCD đó; nơi cấp, nơi cư trú và mối
  quan hệ với người chết vẫn lấy theo Biên bản (nơi thường trú in trên CCCD có thể cũ, không thay). Không có CCCD cùng số → lấy theo Biên bản.
Luôn trả cả hai nhóm NguoiDungRa_* và NguoiUyQuyen_* theo đúng nguồn của từng nhóm (kể cả khi trùng người);
mapper tự quyết người nào vào mục II của tờ khai (có Biên bản ủy quyền thì là bên ủy quyền). Không bịa email, ngày sinh, giới tính, ngày cấp, nơi cấp hay số
điện thoại: giấy không ghi thông tin đó cho ĐÚNG người thì bỏ trống, không mượn ngày/số của người khác hay dòng khác.

NguoiChet_DiaChiThuongTru và NguoiDungRa_DiaChiThuongTru là CHUỖI địa chỉ đầy đủ để điền textarea.
NguoiUyQuyen_ThuongTru mới là object địa chỉ phục vụ dropdown Tỉnh/Xã của khối ủy quyền.
KhaiTu_So phải giữ nguyên toàn bộ số trích lục, kể cả phần hậu tố như "/TLKT"; không tự cắt còn số/năm.
Chỉ trả JSON fields theo schema, không trả tên field giao diện element_757xx và không giải thích.
""".strip()
