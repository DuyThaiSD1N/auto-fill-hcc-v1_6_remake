EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Đơn đề nghị tách thửa đất, hợp thửa đất (Mẫu số 21); Bản vẽ tách thửa đất, hợp thửa đất (Mẫu số 22);
   Đơn đăng ký biến động đất đai (Mẫu số 18) đứng tên BÊN NHẬN chuyển quyền; Giấy chứng nhận đã cấp (thường ghi địa danh
   CŨ); hợp đồng / văn bản chuyển nhượng, tặng cho, thừa kế quyền sử dụng đất; có thể có bảng kê thành phần hồ sơ, CCCD,
   giấy ủy quyền. Đọc hết các trang trước khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất đề nghị tách / hợp thửa — mục 1 Đơn Mẫu 21, người đứng tên Giấy chứng nhận, BÊN CHUYỂN
     QUYỀN (Bên A) của hợp đồng.
   - BÊN NHẬN chuyển quyền (BenNhan_HoTen): người đứng tên Đơn Mẫu 18, Bên B của hợp đồng. KHÔNG dùng cho ChuHoSo_*,
     NguoiNop_*, VoChong_*.
   - VỢ/CHỒNG (VoChong_*): người cùng đứng tên người sử dụng đất VỚI CHỦ HỒ SƠ (Giấy chứng nhận, Đơn Mẫu 21). Chủ hồ sơ đứng
     tên một mình thì bỏ VoChong_*.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền / văn bản đại diện cho chủ hồ sơ — là BÊN ĐƯỢC ỦY QUYỀN. Tự nộp thì
     bỏ toàn bộ NguoiNop_*.
   - KHÔNG giữ vai nào: chủ thửa liền kề trên bản vẽ, người lập bản vẽ / đơn vị đo đạc, công chứng viên, người ký Giấy chứng
     nhận, tài khoản dịch vụ công đang đăng nhập.
3. Thông tin cá nhân của chủ hồ sơ: CCCD → Đơn Mẫu 21 → Bản vẽ → Giấy chứng nhận → Bên A của hợp đồng. Giấy chứng nhận ghi
   địa danh cũ, chỉ 'sinh năm': chỉ để đối chiếu.
4. Thửa đất GỐC: số thửa, số tờ, số Giấy chứng nhận theo Giấy chứng nhận → Đơn Mẫu 21 mục 2.1 → Bản vẽ → hợp đồng. Địa chỉ
   thửa theo địa danh MỚI của Đơn / Bản vẽ / hợp đồng (ThuaDat_DiaChi); địa chỉ in trên Giấy chứng nhận chép riêng vào
   ThuaDat_DiaChiTrenGcn. Phần '(GCN ghi: …)' trong Đơn là địa chỉ cũ, không đưa vào ThuaDat_DiaChi.
5. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo bên chuyển với bên nhận.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm; chỉ có năm → bỏ field.
7. Số CCCD / CMND, số điện thoại bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG số đó; giấy không ghi nơi cấp thì bỏ
   field.
8. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ tổ/thôn trong chiTietDuoiXa.
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
