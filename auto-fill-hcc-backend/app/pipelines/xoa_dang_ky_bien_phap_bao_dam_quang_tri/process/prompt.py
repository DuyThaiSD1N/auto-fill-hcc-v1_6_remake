EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: PHIẾU YÊU CẦU XÓA ĐĂNG KÝ BIỆN PHÁP BẢO ĐẢM (Mẫu số 03a, có chữ ký bên bảo đảm + chữ ký, con dấu
   bên nhận bảo đảm — ngân hàng), Giấy chứng nhận đã cấp kèm TRANG BỔ SUNG ghi việc đăng ký thế chấp; có thể có CCCD,
   giấy ủy quyền, văn bản bên nhận bảo đảm đồng ý xóa đăng ký. Đọc hết các trang.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: BÊN BẢO ĐẢM = người sử dụng đất đứng tên Giấy chứng nhận, người ở mục '1.1 Họ và tên' Phiếu yêu cầu khi
     người yêu cầu là bên bảo đảm. KHÔNG lấy ngân hàng / bên nhận bảo đảm, giám đốc phòng giao dịch ký phiếu, cán bộ ký
     Giấy chứng nhận.
   - VỢ/CHỒNG (VoChong_*): người thứ hai cùng đứng tên Giấy chứng nhận ('Và vợ/chồng …'). Giấy chỉ một người thì bỏ.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền cho cá nhân — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Nhân thân: CCCD → Phiếu yêu cầu (mục 1.1 'CCCD số … do … cấp ngày …', 1.2 'Địa chỉ liên hệ') → Giấy chứng nhận.
   Phiếu / Giấy chứng nhận chỉ ghi 'Sinh năm' → không đủ ngày sinh.
4. Thửa đất, Giấy chứng nhận, thông tin thế chấp: Phiếu mục 2 + Giấy chứng nhận + trang bổ sung; chép NGUYÊN VĂN.
5. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm. Số CCCD bỏ dấu cách, dấu chấm; ngày cấp, nơi cấp đi CÙNG số đó ('do Cục CSQLHC về
   TTXH cấp ngày 09/05/2021').
7. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa} theo địa danh HIỆN HÀNH (Phiếu mục 1.2); bỏ cấp huyện cũ.
   'thành phố Bắc Ninh' trên Phiếu là tỉnh Bắc Ninh.
8. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
