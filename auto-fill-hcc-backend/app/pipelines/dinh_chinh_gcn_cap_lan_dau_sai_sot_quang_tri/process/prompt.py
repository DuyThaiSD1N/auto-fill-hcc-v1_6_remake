EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường là MỘT bản scan gộp: Đơn đăng ký biến động (Mẫu số 14/18), đơn cam kết tài sản, giấy ủy quyền kèm lời
   chứng của công chứng viên, biên bản làm việc xác định sai sót, giấy khai sinh, giấy chứng nhận kết hôn, bản sao Giấy
   chứng nhận, CCCD; có thể kèm ảnh chụp bản gốc Giấy chứng nhận. Đọc hết các trang trước khi chốt vai.
2. Ba vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất đứng ĐẦU trên Đơn (= bên ủy quyền đứng đầu).
   - VỢ/CHỒNG (VoChong_*): người đứng tên thứ hai trên Đơn ('và bà …'). Con ký đơn cam kết, tổ trưởng xác nhận, công
     chứng viên, cán bộ ký Giấy chứng nhận KHÔNG giữ vai nào.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Giấy chứng nhận là giấy BỊ ĐÍNH CHÍNH: họ tên, số CMND, địa chỉ in trên đó có thể sai hoặc đã cũ. Thông tin người
   lấy theo CCCD, Đơn, giấy ủy quyền; chỉ số thửa, số tờ, địa chỉ thửa đất lấy từ Giấy chứng nhận.
4. Mọi thuộc tính đi theo ĐÚNG người (khớp họ tên, số CCCD). Lời chứng công chứng liệt kê số thẻ của từng người — nguồn
   đối chiếu hợp lệ. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
5. Chỉ trả ngày khi đủ ngày-tháng-năm. 'Sinh năm: 1996' chỉ có năm → bỏ field, không bịa ngày.
6. Số CCCD bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG số đó; thẻ đã đổi (số cũ / ngày cũ trên giấy kết hôn) thì
   lấy theo thẻ hiện tại.
7. Số điện thoại người nộp chỉ lấy số ghi cho chính bên được ủy quyền; số trên Đơn là của chủ hồ sơ.
8. Địa chỉ trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ tổ/thôn trong chiTietDuoiXa.
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
