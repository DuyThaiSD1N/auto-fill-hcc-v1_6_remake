EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Đơn đề nghị chuyển mục đích sử dụng đất / giao đất / cho thuê đất (Mẫu số 01, 02), Đơn đăng ký
   biến động đất đai (Mẫu số 14) hoặc đơn gia hạn (Mẫu số 04), Giấy chứng nhận đã cấp (bản photo và bản màu), trích lục
   bản đồ địa chính, CCCD, các tờ khai thuế / lệ phí trước bạ; có thể có giấy ủy quyền. Một file có thể gộp nhiều giấy —
   đọc hết các trang trước khi chốt vai.
2. Ba vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất đứng ĐẦU trên Đơn / Giấy chứng nhận / trích lục ("Ông …").
   - VỢ/CHỒNG (VoChong_*): người đứng tên sau ("và vợ Bà …", "Và vợ: Bà …"). Không phải chủ hồ sơ, không phải người nộp.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN. Không có giấy ủy quyền thì bỏ toàn bộ
     NguoiNop_*. Cán bộ thuế, người trích lục, người ký cấp Giấy chứng nhận không giữ vai nào.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Tờ khai thuế ghi gộp "Họ và tên: A + B": A là chủ hồ sơ, B là vợ/chồng; ngày sinh, số định danh ở tờ khai là của A.
4. Mọi thuộc tính đi theo ĐÚNG người (khớp họ tên, số CCCD). Không mượn của người khác; thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
5. Chỉ trả ngày khi đủ ngày-tháng-năm; "02.03.1975" -> "02/03/1975". "Sinh năm: 1975" chỉ có năm → bỏ field.
6. Số CCCD bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG dòng với số đó (Đơn ghi "CCCD số: …; Ngày cấp: …; Nơi cấp:
   …"), hoặc mặt sau thẻ của đúng người.
7. Giới tính chỉ từ CCCD, danh xưng Ông/Bà gắn với chính người đó, hoặc vai vợ (Nữ)/chồng (Nam). Không suy từ tên.
8. Nơi cư trú: Đơn và tờ khai ghi địa danh MỚI ("Tổ dân phố …, Phường …, tỉnh …") đứng trước CCCD (hay in địa danh cũ
   có huyện/thành phố). Địa chỉ trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ tổ/thôn/số nhà trong
   chiTietDuoiXa. Ví dụ "Tổ dân phố 3, Phường Đông Hà, tỉnh Quảng Trị" -> tinh="Quảng Trị", xa="Phường Đông
   Hà", chiTietDuoiXa="Tổ dân phố 3".
9. ThuaDat_DiaChi là địa điểm thửa đất, KHÔNG phải nơi cư trú (dù hay trùng nhau).
10. Ghi chú viết tay trên bản photo (số điện thoại, tên viết tắt, mũi tên ký hiệu loại đất) không phải nội dung
   giấy; số điện thoại lấy theo Đơn/tờ khai.
11. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
