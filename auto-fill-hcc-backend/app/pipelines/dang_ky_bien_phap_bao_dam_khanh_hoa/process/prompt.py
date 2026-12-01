EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường là MỘT file gộp: PHIẾU YÊU CẦU ĐĂNG KÝ BIỆN PHÁP BẢO ĐẢM bằng quyền sử dụng đất (Mẫu số 01a, có thể nộp 2
   bản cùng nội dung), HỢP ĐỒNG THẾ CHẤP quyền sử dụng đất + LỜI CHỨNG của công chứng viên, BIÊN BẢN XÁC ĐỊNH GIÁ TRỊ TÀI SẢN
   BẢO ĐẢM, Giấy chứng nhận đã cấp (bản photo và bản màu); có thể có CCCD, giấy ủy quyền. Đọc hết các trang.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: BÊN BẢO ĐẢM (bên thế chấp) đứng ĐẦU — người thứ nhất ở mục '3. Bên bảo đảm' Phiếu / 'BÊN THẾ CHẤP (BÊN B)'
     hợp đồng / 'Ông …' mục 1 Giấy chứng nhận. KHÔNG lấy ngân hàng (bên nhận bảo đảm), giám đốc ký hợp đồng, công chứng
     viên, người tiếp nhận hồ sơ ghi ở 'PHẦN GHI CỦA CƠ QUAN ĐĂNG KÝ', cán bộ ký Giấy chứng nhận, người quan hệ khách hàng /
     kiểm soát ký biên bản định giá.
   - VỢ/CHỒNG (VoChong_*): người THỨ HAI của bên bảo đảm ('Và vợ: Bà …' Giấy chứng nhận, người thứ hai mục 3 Phiếu).
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền cho cá nhân — là BÊN ĐƯỢC ỦY QUYỀN; không có thì chép đúng ChuHoSo_*.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Nhân thân: CCCD → lời chứng công chứng ('Sinh ngày', 'CC số … cấp ngày …') → Phiếu → hợp đồng → biên bản → Giấy chứng
   nhận. Phiếu / hợp đồng / biên bản chỉ ghi 'Năm sinh' → ngày sinh lấy ở lời chứng của ĐÚNG người.
4. Thửa đất: Phiếu mục 5.1 / Giấy chứng nhận / hợp đồng Điều 1 của TÀI SẢN BẢO ĐẢM. KHÔNG lấy 'Thửa đất số …, Tờ bản đồ số
   …' trong địa chỉ trụ sở ngân hàng (Phiếu mục 4.2, hợp đồng 'Trụ sở tại').
5. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm. Số CCCD bỏ dấu cách, dấu chấm ('0240 8500 1234' -> '024085001234'); ngày cấp, nơi
   cấp đi CÙNG số đó.
7. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa} theo địa danh HIỆN HÀNH ('thành phố Bắc Ninh' trên giấy là tỉnh
   Bắc Ninh); bỏ cấp huyện cũ, không lặp tỉnh/xã trong chiTietDuoiXa.
8. Số điện thoại bỏ dấu chấm cuối câu. KHÔNG lấy số điện thoại của ngân hàng.
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
