EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Tờ khai xác nhận tình trạng chỗ ở hợp pháp, diện tích nhà ở tối thiểu (Mẫu số 02, hay viết tay);
   giấy tờ chứng minh chỗ ở hợp pháp (Giấy chứng nhận quyền sử dụng đất, đơn xin xác nhận có nhà ở cũ đã được UBND xác
   nhận, hợp đồng thuê / mượn / ở nhờ); CCCD; có thể có giấy ủy quyền.
2. CHỦ HỒ SƠ là NGƯỜI ĐỀ NGHỊ trên Tờ khai (mục I). Người đứng tên Giấy chứng nhận có thể là chủ cũ hoặc chủ nhà khác — chỉ
   là chủ hồ sơ khi trùng tên người đề nghị (trang 'Những thay đổi sau khi cấp' ghi bên nhận chuyển nhượng). NGƯỜI NỘP
   (NguoiNop_*) CHỈ khi có giấy ủy quyền. Cán bộ địa chính, chủ tịch UBND ký xác nhận không giữ vai nào.
3. Mọi thuộc tính đi theo ĐÚNG người. Số CMND 9 số cũ trên Giấy chứng nhận / đơn cũ không thay số định danh 12 số ở Tờ khai.
</source_and_role_rules>

<missing_and_normalization_rules>
4. Chỉ trả ngày khi đủ ngày-tháng-năm. Tờ khai ghi '…/…/1975' chỉ có năm → bỏ field (trừ khi CCCD có ngày đủ).
5. Số định danh, số điện thoại bỏ dấu chấm, dấu cách.
6. Nơi cư trú (thường trú) tách hẳn địa chỉ chỗ ở hợp pháp đề nghị xác nhận. Địa chỉ người trả object
   {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ xóm/thôn trong chiTietDuoiXa.
7. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
