EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Đơn đề nghị thu hồi / hủy Giấy chứng nhận (văn bản kiến nghị việc cấp Giấy chứng nhận không đúng
   quy định) do chủ sử dụng đất ký; Giấy chứng nhận đã cấp (ảnh chụp có thể xoay ngang); có thể có CCCD, giấy ủy quyền.
   Đọc hết các trang trước khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người viết và ký Đơn ('Tôi tên là …', 'Chủ sử dụng đất' ký tên) — có thể là người đứng THỨ HAI trên Giấy
     chứng nhận ('Hộ ông A … Và bà B': bà B ký Đơn thì chủ hồ sơ là bà B).
   - VỢ/CHỒNG (VoChong_*): người CÒN LẠI cùng đứng tên ở mục 'I. Người sử dụng đất' của Giấy chứng nhận (không phải chủ
     hồ sơ). Người ở thửa trùng (chủ Giấy chứng nhận khác được nhắc trong Đơn), cán bộ ký Giấy chứng nhận KHÔNG giữ vai nào.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Thông tin cá nhân của chủ hồ sơ: CCCD → Đơn; Giấy chứng nhận (cấp nhiều năm trước, CMND 9 số, 'Năm sinh', địa danh
   cũ) chỉ để đối chiếu, KHÔNG lấy ngày sinh / số CMND / địa chỉ cũ trên đó cho chủ hồ sơ.
4. Thông tin thửa đất (số thửa, số tờ, địa chỉ thửa): Giấy chứng nhận trước, Đơn sau — Đơn có thể đánh máy sai số thửa
   (vd mục kê ghi một số, đoạn trình bày ghi số khác khớp Giấy chứng nhận).
5. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm; 'Năm sinh: 1960' chỉ có năm → bỏ field.
7. Số CCCD / CMND bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG số đó; Đơn không ghi nơi cấp thì bỏ field.
8. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ tổ/thôn trong chiTietDuoiXa.
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
