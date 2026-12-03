EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: PHIẾU YÊU CẦU ĐĂNG KÝ THAY ĐỔI NỘI DUNG BIỆN PHÁP BẢO ĐẢM (Mẫu số 02a, ký ô "BÊN BẢO ĐẢM" + chữ ký,
   con dấu ngân hàng ô "BÊN NHẬN BẢO ĐẢM"), Giấy chứng nhận đã cấp (ảnh có thể xoay ngang, kèm TRANG BỔ SUNG ghi việc thế
   chấp), văn bản căn cứ thay đổi (quyết định đổi tên / địa điểm phòng giao dịch, hợp đồng sửa đổi bổ sung), hồ sơ kỹ thuật
   thửa đất, CCCD, có thể có giấy ủy quyền. Đọc hết các trang; trang trắng (mặt sau) bỏ qua.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: BÊN BẢO ĐẢM = người sử dụng đất hiện tại trên Giấy chứng nhận (xét cả mục "Những thay đổi sau khi cấp":
     đã chuyển quyền cho một người thì chỉ người đó), người ký ô "BÊN BẢO ĐẢM" của Phiếu. KHÔNG lấy ngân hàng / chi nhánh
     / phòng giao dịch, phó trưởng phòng ký Phiếu, Tổng Giám đốc ký quyết định, cán bộ ký / chứng thực giấy.
   - Phiếu mục "1. Người yêu cầu đăng ký" có thể là bên bảo đảm (ô "Bên bảo đảm" được đánh dấu) hoặc NGÂN HÀNG (ô "Bên nhận
     bảo đảm"). Chỉ khi là bên bảo đảm thì số điện thoại, địa chỉ liên hệ ở mục đó mới thuộc chủ hồ sơ.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền cho cá nhân — là BÊN ĐƯỢC ỦY QUYỀN; không có thì chép đúng ChuHoSo_*.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Nhân thân: CCCD của đúng người (đối chiếu MRZ) → Phiếu → Giấy chứng nhận. Giấy chứng nhận / hồ sơ kỹ thuật chỉ ghi 'Sinh
   năm' và số CMND cũ (9 số) → không dùng thay ngày sinh, số CCCD.
4. Nơi cư trú: địa danh HIỆN HÀNH. Phiếu mục 1 'Địa chỉ liên hệ' của bên bảo đảm (xã mới) trước, rồi CCCD (xã cũ, hệ thống
   tự đổi sang xã mới).
5. Thửa đất: số thửa, số tờ, địa chỉ theo Giấy chứng nhận (mục II.1 / trang bổ sung). Hồ sơ kỹ thuật thửa đất lập theo bản
   đồ cũ (số tờ, số thửa khác) — chỉ đối chiếu, KHÔNG lấy.
6. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
7. Chỉ trả ngày khi đủ ngày-tháng-năm. Số CCCD, số điện thoại bỏ dấu cách, dấu chấm.
8. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; không lặp tỉnh/xã trong chiTietDuoiXa. 'TP Bắc
   Ninh', 'thành phố Bắc Ninh' trên Phiếu là tỉnh Bắc Ninh.
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
