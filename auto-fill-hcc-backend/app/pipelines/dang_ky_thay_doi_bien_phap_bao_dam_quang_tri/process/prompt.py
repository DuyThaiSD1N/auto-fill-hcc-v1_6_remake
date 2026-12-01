EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ đăng ký thay đổi biện pháp bảo đảm thường gồm: PHIẾU YÊU CẦU ĐĂNG KÝ THAY ĐỔI NỘI DUNG BIỆN PHÁP BẢO ĐẢM (Mẫu số
   02a, ký ô "BÊN BẢO ĐẢM" + chữ ký, con dấu ngân hàng ô "BÊN NHẬN BẢO ĐẢM"), Giấy chứng nhận đã cấp (có trang "Những thay
   đổi sau khi cấp" ghi việc thế chấp), văn bản căn cứ thay đổi (quyết định đổi tên ngân hàng, hợp đồng sửa đổi bổ sung,
   văn bản chuyển giao quyền đòi nợ), giấy ủy quyền, CCCD của bên ủy quyền và bên được ủy quyền. Đọc hết các trang.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: BÊN BẢO ĐẢM = người sử dụng đất đứng tên Giấy chứng nhận = bên ủy quyền ở giấy ủy quyền = người ký ô "BÊN
     BẢO ĐẢM" của Phiếu. Phiếu mục "1. Người yêu cầu đăng ký" thường là NGÂN HÀNG (bên nhận bảo đảm) — ngân hàng, chi
     nhánh, phòng giao dịch, mã số thuế, địa chỉ, số điện thoại của ngân hàng KHÔNG thuộc chủ hồ sơ.
   - NGƯỜI NỘP (NguoiNop_*): BÊN ĐƯỢC ỦY QUYỀN ở giấy ủy quyền. Không có giấy ủy quyền thì bỏ toàn bộ NguoiNop_*.
   - VỢ/CHỒNG (VoChong_*): chỉ khi Giấy chứng nhận ghi người thứ hai cùng đứng tên. "Hộ ông …" một người → bỏ.
   Giám đốc / phó giám đốc ngân hàng ký Phiếu, Tổng Giám đốc ký quyết định, cán bộ chứng thực, cán bộ ký Giấy chứng nhận,
   tài khoản dịch vụ công đang đăng nhập KHÔNG giữ vai nào.
3. Nhân thân: CCCD của đúng người (chữ in, đối chiếu MRZ) → giấy ủy quyền (viết tay, chỉ ghi năm sinh). Hai nguồn lệch ngày
   cấp → theo CCCD. Giấy ủy quyền để trống nơi cấp → theo mặt sau CCCD.
4. Nội dung thay đổi: Phiếu mục 2 (hợp đồng bảo đảm + văn bản căn cứ) và mục 3 (thông tin trước đây / nay sửa lại là).
   Tiêu đề Phiếu có thể in nhầm "PHẦN KÊ KHAI CỦA NGƯỜI YÊU CẦU XÓA ĐĂNG KÝ" — vẫn là Phiếu đăng ký thay đổi.
5. Thửa đất: số tờ, số thửa, địa chỉ ("Tại:") theo Giấy chứng nhận, chép nguyên văn (giữ địa danh cũ, giữ chữ trong số tờ
   như "7P"). Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm. Số CCCD, số điện thoại bỏ dấu cách, dấu chấm.
7. Nơi thường trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ ("Tiên Du"); giữ thôn / tổ / số nhà trong
   chiTietDuoiXa.
8. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
