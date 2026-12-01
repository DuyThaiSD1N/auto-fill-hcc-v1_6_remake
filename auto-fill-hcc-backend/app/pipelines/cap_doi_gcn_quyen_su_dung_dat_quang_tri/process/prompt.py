EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ cấp đổi Giấy chứng nhận thường gồm: Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số 18, viết
   tay, 2 trang), bản gốc Giấy chứng nhận đã cấp, bản phô tô CCCD; có thể có mảnh trích đo bản đồ địa chính, giấy ủy
   quyền, giấy xác nhận số CMND cũ – số định danh. Đọc hết các trang trước khi chốt vai.
2. Ba vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất đứng ĐẦU ở Đơn mục I ('Tên: Phạm thị Lan CMTND số 125.123.456' → 'Phạm thị Lan').
   - VỢ/CHỒNG (VoChong_*): khối người THỨ HAI ở Đơn mục I hoặc người đứng tên thứ hai trên Giấy chứng nhận ('và vợ bà B').
     Khối người thứ hai để trống, Giấy chứng nhận chỉ một người → bỏ toàn bộ VoChong_*.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   Cán bộ ký Giấy chứng nhận, Chủ tịch UBND ở phần xác nhận, tài khoản dịch vụ công đang đăng nhập KHÔNG giữ vai nào.
3. Cấp đổi vì đổi giấy tờ nhân thân có HAI số: số CMND 9 số CŨ (ghi cạnh tên ở mục I, ở mục II 'thay đổi từ số CMTND:
   <cũ>', trên Giấy chứng nhận) và số CCCD 12 số MỚI ('Giấy tờ nhân thân/pháp nhân: CCCD số …', 'thành CCCD: <mới>'). Mọi
   field số CCCD, ngày cấp, nơi cấp lấy theo số MỚI và thẻ CCCD hiện tại. Dòng MRZ mặt sau thẻ (IDVNM…) là nguồn đối chiếu.
4. Địa chỉ chủ hồ sơ: Đơn mục I 'Địa chỉ' (phần '(nay là …)' nếu có) → CCCD 'Nơi thường trú' → Giấy chứng nhận. Đơn để
   trống mục 'Địa chỉ' là bình thường, KHÔNG lấy dòng 'Kính gửi', địa danh nơi ký ('B.N., ngày …'), địa chỉ thửa đất.
5. Số tờ, số thửa, địa chỉ thửa đất CHỈ lấy từ Giấy chứng nhận / mảnh trích đo. Số phát hành Giấy chứng nhận ('AD 012345'),
   'SĐC: Q05-T012', 'số vào sổ CH 01234' KHÔNG phải số tờ / số thửa. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn
   hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm. 'năm sinh 1959' chỉ có năm → bỏ field nếu không có CCCD.
7. Số CCCD, số điện thoại bỏ dấu chấm, dấu cách ('0.912.345.678' → '0912345678').
8. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện / thành phố thuộc tỉnh cũ; giữ thôn/khu/tổ/số nhà
   trong chiTietDuoiXa. Xã/phường cũ thuộc 'Thành phố …' cũ thì là 'Phường …' ('Vũ Ninh, Thành phố Bắc Ninh' → xa 'Phường
   Vũ Ninh', tinh 'Bắc Ninh').
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
