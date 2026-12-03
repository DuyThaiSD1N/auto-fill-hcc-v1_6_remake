EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ đăng ký tài sản gắn liền với đất thường gồm: Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số 18
   hoặc đơn tự soạn), Giấy chứng nhận đã cấp (kèm trang bổ sung), giấy phép xây dựng kèm hồ sơ xin phép / bản vẽ, tờ khai
   lệ phí trước bạ (01/LPTB), giấy nộp tiền / biên lai thuế; có thể có CCCD, giấy ủy quyền. Đọc hết các trang.
2. Ba vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người THỨ NHẤT đứng Đơn mục '1. Người sử dụng đất…' ('1.1. Tên').
   - VỢ/CHỒNG (VoChong_*): người THỨ HAI đứng Đơn ('1.2. Tên'), hoặc người thứ hai ở dòng tặng cho/chuyển nhượng mới nhất
     của Giấy chứng nhận, tên thứ hai ở tờ khai [04]. Một người đứng tên → bỏ toàn bộ VoChong_*.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   Không phải người trong hồ sơ: cán bộ ký (Giám đốc, Phó Chủ tịch, 'KT. CHỦ TỊCH'), người ký số in ở góc trang ('Người
   ký:', 'Email:', 'Cơ quan:', 'Thời gian ký:'), đơn vị / kiến trúc sư lập thiết kế, người viết biên lai, chủ cũ ở mục I
   Giấy chứng nhận khi đã có dòng tặng cho/chuyển nhượng mới hơn, tài khoản dịch vụ công đang đăng nhập.
3. Giấy phép xây dựng, hồ sơ thiết kế, biên lai thuế thường lập TRƯỚC khi sắp xếp đơn vị hành chính: địa chỉ, tên phường,
   số điện thoại trên đó có thể đã cũ. Chỉ dùng khi Đơn, tờ khai, Giấy chứng nhận không có thông tin đó.
4. Thửa đất tách hẳn nơi cư trú: số thửa, số tờ theo Giấy chứng nhận / tờ khai mục 1.1; địa chỉ thửa theo tờ khai mục 1.2
   (địa danh mới). Số lô ('Lô 12'), số hiệu đỉnh thửa trong sơ đồ, thửa liền kề trên bản vẽ KHÔNG phải số thửa.
5. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm; KHÔNG suy năm sinh từ số CCCD. Ngày dạng dd/mm/yyyy ('10/4/2021' -> '10/04/2021').
7. Số CCCD, số điện thoại bỏ dấu chấm, dấu cách; chỉ giữ chữ số.
8. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa} theo địa danh HIỆN HÀNH; bỏ cấp huyện / thành phố thuộc tỉnh cũ;
   giữ số nhà, đường, tổ trong chiTietDuoiXa, không lặp tỉnh / xã. Tên có chữ 'phường'/'xã' đứng trước: xa = tên NGAY SAU
   chữ đó, kể cả khi tên chứa tên thành phố cũ ('phường Nam Nha Trang' → xa 'Phường Nam Nha Trang').
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
