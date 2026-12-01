EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Đơn đề nghị tính / tính lại tiền sử dụng đất (theo Điều 12 Nghị định số 50/2026/NĐ-CP, hay viết
   tay), bản cam kết, Giấy chứng nhận đã cấp; có thể có thông báo nộp tiền, biên lai, CCCD, giấy ủy quyền. Một file có
   thể gộp nhiều giấy — đọc hết các trang trước khi chốt vai.
2. CHỦ HỒ SƠ là người sử dụng đất đứng tên Đơn (= người đứng tên Giấy chứng nhận, người ký bản cam kết). NGƯỜI NỘP
   (NguoiNop_*) CHỈ khi có giấy ủy quyền — là bên được ủy quyền; không có thì bỏ toàn bộ NguoiNop_*. Không lấy tài
   khoản dịch vụ công đang đăng nhập, cơ quan thuế, người ký cấp Giấy chứng nhận cho vai nào.
3. Mọi thuộc tính đi theo ĐÚNG người. Ngày sinh: Đơn thường không ghi, bản cam kết ghi 'Ngày sinh'; ngày cấp, nơi cấp
   CCCD đi cùng số CCCD trên Đơn / bản cam kết.
</source_and_role_rules>

<missing_and_normalization_rules>
4. Chỉ trả ngày khi đủ ngày-tháng-năm. Số CCCD, số điện thoại bỏ dấu chấm, dấu cách ('0989.123.456' -> '0989123456').
5. Nơi thường trú: số nhà, đường lấy theo Đơn / bản cam kết; phường/xã và tỉnh theo địa danh MỚI ghi trên Đơn (CCCD cũ
   in địa danh trước sắp xếp). Địa chỉ trả object {quocGia,tinh,xa,chiTietDuoiXa}, viết đủ tên ('P.' -> 'Phường',
   'T.' -> 'tỉnh').
6. Giấy chứng nhận có HAI số: số phát hành (2 chữ cái + 8 chữ số, góc dưới mặt 1) và số vào sổ (dòng 'Số vào sổ cấp
   Giấy chứng nhận', vd 'CN 1234'). Đơn hay ghi nhầm số vào sổ vào ô 'Số phát hành' — tách đúng theo bản in Giấy chứng
   nhận.
7. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
