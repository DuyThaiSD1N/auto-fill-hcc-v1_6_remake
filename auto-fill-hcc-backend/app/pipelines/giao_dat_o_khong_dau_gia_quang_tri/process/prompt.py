EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Đơn đề nghị giao đất (Mẫu số 01, viết tay) do người đề nghị ký; quyết định làm căn cứ giao đất (vd
   quyết định phê duyệt phương án bồi thường, hỗ trợ, tái định cư kèm Phụ lục bảng bồi thường và bảng bố trí tái định cư;
   hoặc quyết định / xác nhận cho cán bộ, giáo viên, cá nhân thường trú chưa có đất ở); trích lục bản đồ địa chính; chỉnh
   lý bản đồ địa chính; bản vẽ cắm mốc phân lô; có thể có CCCD, giấy ủy quyền. Đọc hết các trang trước khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người đề nghị giao đất (Đơn mục 1.1 'Chủ hộ (cá nhân)', ký 'Người làm đơn') = người được giao đất trong
     quyết định.
   - VỢ/CHỒNG (VoChong_*): Đơn mục 1.2. Để trống thì bỏ; không lấy bố mẹ, người tặng cho đất nhắc trong quyết định.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   Người ký quyết định, người trích lục, đơn vị đo vẽ, chủ đầu tư, cán bộ kiểm tra không giữ vai nào. Không lấy tài khoản
   dịch vụ công đang đăng nhập cho vai nào.
3. Quyết định bồi thường thường liệt kê NHIỀU hộ: chỉ đọc dòng có tên / số CCCD của chủ hồ sơ. Trên dòng đó có hai thửa
   khác nhau: thửa BỊ THU HỒI (cột 'Số tờ BĐ', 'Số thửa', 'Theo GCN đã cấp') và lô đất ĐƯỢC GIAO (cột 'Vị trí lô đất
   giao'). ThuaDat_* luôn là thửa ĐƯỢC GIAO, khớp Đơn mục 3 và trích lục.
4. Mọi thuộc tính đi theo ĐÚNG người (khớp họ tên, số CCCD). Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
5. Chỉ trả ngày khi đủ ngày-tháng-năm; năm viết tắt 2 số thì viết đủ ('25/6/21' -> '25/06/2021'). 'Sinh năm 1996' chỉ có
   năm → bỏ field.
6. Số CCCD bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG số đó (Đơn mục 1.1 'CCCD số … cấp ngày … Nơi cấp …').
7. Giới tính chỉ từ CCCD hoặc danh xưng Ông/Bà gắn với chính người đó. Không suy từ tên.
8. Địa chỉ trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ tổ/thôn/số nhà trong chiTietDuoiXa. Đơn viết
   tay tắt ('Đg. Hà') thì đối chiếu quyết định để viết đủ tên.
9. Chữ viết tay ghi nhầm mục (diện tích đất ghi vào dòng 'Diện tích khu vực biển') vẫn là diện tích đất.
10. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
