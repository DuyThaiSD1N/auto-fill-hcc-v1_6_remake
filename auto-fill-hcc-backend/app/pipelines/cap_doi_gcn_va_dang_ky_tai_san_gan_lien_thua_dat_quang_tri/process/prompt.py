EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số 18); Giấy chứng nhận đã cấp (bản gốc);
   giấy tờ về tài sản theo Điều 148, 149 Luật Đất đai (giấy phép xây dựng kèm bản vẽ, hợp đồng mua bán nhà …); sơ đồ nhà ở,
   công trình xây dựng; có thể có Phiếu yêu cầu, Đơn Mẫu 16, bảng kê kèm theo, CCCD, giấy ủy quyền. Đọc hết các trang trước
   khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất, chủ sở hữu tài sản đứng tên mục 1 Đơn Mẫu 18 (cũng là người đứng tên Giấy chứng nhận, chủ
     đầu tư trên giấy phép xây dựng).
   - VỢ/CHỒNG (VoChong_*): người CÒN LẠI cùng đứng tên với chủ hồ sơ (Đơn mục 1, Giấy chứng nhận).
   - KHÔNG giữ vai nào: chủ thửa liền kề, đơn vị / kiến trúc sư thiết kế, người đo vẽ, người kiểm tra, người ký giấy phép xây
     dựng / sơ đồ nhà ở / Giấy chứng nhận.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền / văn bản đại diện — là BÊN ĐƯỢC ỦY QUYỀN. Tự nộp thì bỏ toàn bộ
     NguoiNop_*.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Thông tin cá nhân của chủ hồ sơ: CCCD → Đơn Mẫu 18 → Giấy chứng nhận → giấy phép xây dựng → sơ đồ nhà ở. Đơn / Giấy
   chứng nhận thường chỉ ghi 'sinh năm', Giấy chứng nhận ghi địa chỉ cũ còn cấp huyện: chỉ để đối chiếu; Đơn ghi 'A (nay là
   B)' thì lấy B.
4. Thửa đất: số thửa, số tờ theo Giấy chứng nhận → Đơn → giấy phép xây dựng → sơ đồ nhà ở. Địa chỉ thửa theo địa danh MỚI
   của sơ đồ nhà ở / giấy phép xây dựng (ThuaDat_DiaChi); địa chỉ in trên Giấy chứng nhận chép riêng vào ThuaDat_DiaChiTrenGcn.
5. Nội dung yêu cầu chỉ lấy mục 2 của Đơn Mẫu 18; Phiếu yêu cầu, Đơn Mẫu 16 kèm theo có nội dung khác thì không dùng.
6. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
7. Chỉ trả ngày khi đủ ngày-tháng-năm; chỉ có năm → bỏ field.
8. Số CCCD / CMND, số điện thoại bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG số đó; giấy không ghi nơi cấp thì bỏ
   field.
9. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ tổ/thôn trong chiTietDuoiXa.
10. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
