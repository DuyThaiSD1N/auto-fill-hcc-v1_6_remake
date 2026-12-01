EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường là MỘT bản scan gộp: Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số 18), giấy tờ chứng
   minh việc thay đổi thông tin (đơn xin xác nhận số định danh có XÁC NHẬN của Công an xã, giấy xác nhận số CMND cũ – số
   định danh, trích lục cải chính hộ tịch…), CCCD của chủ hồ sơ và các thành viên hộ; có thể có Giấy chứng nhận đã cấp,
   giấy ủy quyền. Đọc hết các trang trước khi chốt vai.
2. Ba vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất đứng ĐẦU ở Đơn mục I ('Tên: Hộ ông A, năm sinh …' → A; 'Ông A và bà B' → A).
   - VỢ/CHỒNG (VoChong_*): người đứng tên thứ hai ở Đơn mục I ('và bà B'). Đơn chỉ ghi 'Hộ ông A' thì vợ/chồng là người
     có CCCD trong hồ sơ KHÁC GIỚI với chủ hồ sơ, năm sinh chênh dưới 15 năm; con cái (sinh sau chủ hồ sơ từ 15 năm trở
     lên) và người khác KHÔNG phải vợ/chồng. Có nhiều người hợp điều kiện hoặc không chắc thì bỏ VoChong_*.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   Cán bộ công an ký xác nhận, cán bộ ký Giấy chứng nhận, tài khoản dịch vụ công đang đăng nhập KHÔNG giữ vai nào.
3. Hồ sơ đổi thông tin có HAI bộ số: số CŨ (đã hủy, sai, CMND 9 số) và số MỚI đang dùng. Mục II 'Chỉnh lý thông tin
   "CCCD số: <cũ>" thành "CCCD số: <mới>"', giấy xác nhận 'số định danh đã bị hủy: <cũ>; số định danh mới đang sử dụng:
   <mới>'. Mọi field số CCCD, ngày cấp, nơi cấp lấy theo số MỚI và thẻ CCCD hiện tại; ngày cấp thẻ cũ KHÔNG dùng. Dòng MRZ
   mặt sau thẻ (IDVNM…) là nguồn đối chiếu số và ngày sinh.
4. Địa chỉ chủ hồ sơ theo địa danh MỚI: phần '(nay là …)' của mục 'Địa chỉ' trên Đơn, 'Nơi thường trú' trên đơn xin xác
   nhận, rồi CCCD (thường in địa danh cũ). Địa chỉ thửa đất chỉ lấy từ Giấy chứng nhận — KHÔNG lấy địa chỉ người ở Đơn mục I.
5. 'SĐC: Q05-T012', 'số vào sổ CH 01234' là số vào sổ, KHÔNG phải số tờ / số thửa. Mọi thuộc tính đi theo ĐÚNG người.
   Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm. 'năm sinh 1970' chỉ có năm → bỏ field nếu không có CCCD.
7. Số CCCD, số điện thoại bỏ dấu chấm, dấu cách.
8. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ thôn/tổ/số nhà trong chiTietDuoiXa.
   'thành phố Bắc Ninh' trên Đơn mà xã thuộc tỉnh Bắc Ninh là tỉnh Bắc Ninh (tỉnh sau sắp xếp 2025).
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
