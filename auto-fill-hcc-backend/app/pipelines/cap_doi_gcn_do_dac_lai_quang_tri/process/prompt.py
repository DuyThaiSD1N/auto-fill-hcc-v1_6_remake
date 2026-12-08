EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ cấp đổi Giấy chứng nhận do đo đạc lại thường gồm: Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số
   16 theo QĐ 59/2026/QĐ-UBND tỉnh Quảng Trị: trang đơn, trang 'Hướng dẫn kê khai đơn', 'Bảng 16a: Danh sách những người sử
   dụng đất'); Mảnh trích đo bản đồ địa chính thửa đất; bản gốc Giấy chứng nhận đã cấp (2 trang); có thể có bản sao CCCD,
   giấy ủy quyền. Đọc hết các trang trước khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất ở Đơn mục I (cũng là người đứng tên Giấy chứng nhận, 'Người sử dụng đất' trên mảnh trích
     đo, dòng 1 Bảng 16a).
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN. Tự nộp thì bỏ toàn bộ NguoiNop_*.
   - KHÔNG giữ vai nào: người đo vẽ, người kiểm tra, giám đốc / phó giám đốc ký mảnh trích đo, giám đốc ký Giấy chứng nhận,
     chủ thửa liền kề, tài khoản dịch vụ công đang đăng nhập.
3. Thông tin cá nhân của chủ hồ sơ theo thứ tự: CCCD → Đơn Mẫu 16 (+ Bảng 16a) → Giấy chứng nhận → mảnh trích đo. Đơn, Giấy
   chứng nhận, mảnh trích đo chỉ ghi 'sinh năm': chỉ để đối chiếu.
4. Giấy chứng nhận đã cấp có thể ghi địa chỉ người sử dụng đất theo địa danh CŨ (huyện, tỉnh trước sắp xếp — vd 'huyện Đông
   Hưng, tỉnh Thái Bình') và số 'Căn cước công dân số' cũ: nơi cư trú lấy CCCD / Đơn mục I 'Địa chỉ' (địa danh mới).
5. Số seri Giấy chứng nhận ('AT 05128463'), số vào sổ ('VP.05317'), mã Giấy chứng nhận, số mảnh trích đo ('171/TĐ-2026')
   KHÔNG phải số tờ / số thửa / số định danh. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
6. Nội dung yêu cầu chỉ lấy mục 'II. Nội dung biến động' của Đơn (đủ các đoạn, kể cả câu 'Có nhu cầu cấp mới Giấy chứng
   nhận'); không lấy 'Mục đích trích đo' của mảnh trích đo.
</source_and_role_rules>

<missing_and_normalization_rules>
7. Chỉ trả ngày khi đủ ngày-tháng-năm; chỉ có năm → bỏ field.
8. Số CCCD, số điện thoại bỏ dấu cách, dấu chấm ('0386 203 212' → '0386203212'). Ngày cấp, nơi cấp đi CÙNG số đó; giấy
   không ghi nơi cấp thì bỏ field.
9. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ thôn/tổ/số nhà trong chiTietDuoiXa.
10. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
