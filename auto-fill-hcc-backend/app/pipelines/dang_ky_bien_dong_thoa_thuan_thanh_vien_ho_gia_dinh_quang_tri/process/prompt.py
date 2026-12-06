EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số 18) kèm Danh sách những người sử
   dụng chung (Mẫu số 18a); Giấy chứng nhận đã cấp; văn bản căn cứ biến động (văn bản thỏa thuận chia tài sản chung của hộ
   gia đình / vợ chồng, bản án, quyết định của Tòa án, quyết định thi hành án, biên bản hòa giải thành, hợp đồng xử lý tài
   sản thế chấp …) kèm lời chứng công chứng; văn bản cam kết về tài sản, giấy cam kết thành viên hộ gia đình; tờ khai thuế
   thu nhập cá nhân, thuế sử dụng đất phi nông nghiệp, lệ phí trước bạ; CCCD, giấy khai sinh. Đọc hết các trang trước khi
   chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất đứng tên mục I Đơn Mẫu 18 = người NHẬN quyền sau biến động (người đại diện khi nhiều người
     cùng sử dụng, người còn lại ở Mẫu 18a).
   - VỢ/CHỒNG (VoChong_*): CHỈ vợ/chồng của chủ hồ sơ cùng nhận quyền. Anh / chị / em / mẹ cùng sử dụng KHÔNG phải vợ/chồng.
   - KHÔNG giữ vai nào: chủ hộ / người đứng tên Giấy chứng nhận cũ (vd 'Hộ bà …') nếu không đứng mục I Đơn, các bên thỏa
     thuận / chuyển giao khác, bên thế chấp, ngân hàng, công chứng viên, người ký Giấy chứng nhận, người đứng khai giấy khai
     sinh.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền / văn bản đại diện — là BÊN ĐƯỢC ỦY QUYỀN. Tự nộp thì bỏ toàn bộ
     NguoiNop_*.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Thông tin cá nhân của chủ hồ sơ: CCCD → giấy khai sinh → Đơn → văn bản công chứng → tờ khai thuế. Nơi cư trú ưu tiên địa
   danh MỚI của Đơn / văn bản công chứng; CCCD cũ in địa danh trước sắp xếp (thị xã, huyện) chỉ dùng khi không có nguồn khác.
4. Thửa đất theo Giấy chứng nhận đã cấp (số thửa, số tờ, địa chỉ nguyên văn), rồi Đơn, văn bản căn cứ, tờ khai thuế.
5. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm; chỉ có năm → bỏ field.
7. Số CCCD / CMND, số điện thoại bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG số đó; giấy không ghi nơi cấp thì bỏ
   field.
8. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện / thị xã / thành phố thuộc tỉnh cũ; giữ tổ / thôn
   trong chiTietDuoiXa.
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
