EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ đính chính Giấy chứng nhận đã cấp thường gồm: Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số
   18, viết tay, 2 trang), bản gốc Giấy chứng nhận đã cấp (mẫu mới có mã QR, 2 trang), CCCD hai mặt; có thể có giấy tờ
   chứng minh sai sót (giấy xác nhận số CMND – CCCD, giấy xác nhận cư trú, trích lục hộ tịch, văn bản của cơ quan có
   thẩm quyền), giấy ủy quyền. Đọc hết các trang trước khi chốt vai.
2. Ba vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất đứng ĐẦU ở Đơn mục I (= người đứng tên ở mục 1 Giấy chứng nhận, người viết đơn).
   - VỢ/CHỒNG (VoChong_*): khối người THỨ HAI ở Đơn mục I hoặc người đứng tên thứ hai trên Giấy chứng nhận ('và vợ bà B').
     Khối người thứ hai để trống, Giấy chứng nhận 'Sử dụng riêng' một người → bỏ toàn bộ VoChong_*.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   Cán bộ ký Giấy chứng nhận (Giám đốc chi nhánh), người ký CCCD (Cục trưởng), Chủ tịch UBND ở phần xác nhận, tài khoản
   dịch vụ công đang đăng nhập KHÔNG giữ vai nào.
3. Thứ tự nguồn cho thông tin NGƯỜI: CCCD (chữ in) → Đơn (viết tay) → Giấy chứng nhận. Giấy chứng nhận là giấy BỊ ĐÍNH
   CHÍNH: số CMND cũ, địa chỉ cũ in trên đó không dùng khi CCCD/Đơn có thông tin hiện tại. Dòng MRZ mặt sau thẻ
   (IDVNM…, ngày sinh yymmdd, tên không dấu) là nguồn đối chiếu số CCCD, ngày sinh, giới tính.
4. Nơi cư trú chủ hồ sơ: CCCD 'Nơi thường trú' (chép chi tiết thôn/khu theo thẻ dù Đơn viết tay khác dấu) → Đơn mục I
   'Địa chỉ'. CCCD in địa danh cũ trước sắp xếp mà Đơn ghi phường/xã mới thì dùng tên mới. KHÔNG lấy địa chỉ thửa đất.
5. Số tờ, số thửa, địa chỉ thửa đất CHỈ lấy từ Giấy chứng nhận / mảnh trích đo. Số phát hành ('AA 01234567'), số vào sổ
   ('CN 1234'), 'SĐC: …' KHÔNG phải số tờ / số thửa. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đọc chắc đủ ngày-tháng-năm. Mặt sau CCCD mờ không đọc được ngày cấp → bỏ ChuHoSo_NgayCap, không đoán.
7. Số CCCD, số điện thoại bỏ dấu chấm, dấu cách. Email viết tay bỏ dấu chấm chen giữa các ký tự, viết thường.
8. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện / thành phố thuộc tỉnh cũ; giữ thôn/khu/tổ/số nhà
   trong chiTietDuoiXa.
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
