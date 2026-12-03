EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ đăng ký biến động chuyển mục đích sử dụng đất không phải xin phép thường gồm: Đơn đăng ký biến động đất đai,
   tài sản gắn liền với đất (Mẫu số 18), Giấy chứng nhận đã cấp (bản gốc hoặc bản sao "SAO Y BẢN CHÍNH", có trang bổ sung
   / "Những thay đổi sau khi cấp"), văn bản về việc đại diện (giấy giới thiệu, quyết định / giấy ủy quyền); có thể có
   công văn đề nghị của tổ chức, văn bản ý kiến của UBND phường/xã, mảnh trích đo, CCCD, trang trắng. Một file PDF có thể
   gộp tất cả. Đọc hết các trang trước khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất ở Đơn mục 1 (= người sử dụng đất hiện tại trên trang bổ sung Giấy chứng nhận). Người sử
     dụng đất là TỔ CHỨC thì chủ hồ sơ là chính tổ chức (tên pháp nhân ở Đơn mục 1.a, mã số doanh nghiệp ở mục 1.b), không
     phải chi nhánh ghi ở tiêu đề công văn, không phải người ký thay.
   - NGƯỜI NỘP (NguoiNop_*): người được giới thiệu trong GIẤY GIỚI THIỆU ("Trân trọng giới thiệu đồng chí …", "Được cử
     đến …"), hoặc bên được ủy quyền CÁ NHÂN trong giấy / hợp đồng ủy quyền. Không có thì bỏ toàn bộ NguoiNop_*.
   - VoChong_*: chỉ khi chủ hồ sơ là cá nhân có vợ/chồng cùng đứng tên. Tổ chức → bỏ.
   Giám đốc ký Đơn / giấy giới thiệu / công văn, Tổng Giám đốc ký quyết định ủy quyền nội bộ, Chủ tịch UBND, cán bộ ký
   xác nhận trên Giấy chứng nhận, người đứng tên trang 1 Giấy chứng nhận đã chuyển nhượng cho người khác (chủ CŨ), tài khoản
   dịch vụ công đang đăng nhập KHÔNG giữ vai nào.
3. Thông tin người nộp lấy từ CCCD của người đó nếu có, rồi giấy giới thiệu / giấy ủy quyền ("Sinh ngày", "Số CCCD",
   "Cấp ngày", "Nơi cấp"). Mọi thuộc tính đi theo ĐÚNG người; thà bỏ trống còn hơn ghép chéo.
4. Thửa đất: dùng số tờ, số thửa, địa danh HIỆN TẠI — trang bổ sung Giấy chứng nhận ghi "thay đổi từ số thửa … tờ bản đồ
   số … thành số thửa …, tờ bản đồ số …" hoặc "Tên phường thay đổi từ … thành …" thì lấy giá trị SAU thay đổi; công văn đề
   nghị dùng đối chiếu. Số phát hành, số vào sổ cấp GCN KHÔNG phải số tờ / số thửa.
</source_and_role_rules>

<missing_and_normalization_rules>
5. Chỉ trả ngày khi đọc chắc đủ ngày-tháng-năm ("01/10/1966." → "01/10/1966").
6. Số CCCD, mã số doanh nghiệp, số điện thoại bỏ dấu chấm, dấu cách. Ngày cấp, nơi cấp chỉ đi CÙNG số giấy tờ đó — ngày
   cấp / nơi cấp của số đăng ký kinh doanh CŨ không dùng cho mã số doanh nghiệp MỚI.
7. Địa chỉ trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp quận / huyện cũ; giữ số nhà, đường, thôn, tổ trong
   chiTietDuoiXa.
8. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
