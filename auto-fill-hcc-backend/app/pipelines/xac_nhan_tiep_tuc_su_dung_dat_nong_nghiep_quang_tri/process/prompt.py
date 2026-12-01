EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: ĐƠN XIN XÁC NHẬN LẠI THỜI HẠN SỬ DỤNG ĐẤT NÔNG NGHIỆP (Mẫu số 09; trang 2 là 'II- Xác nhận của Ủy
   ban nhân dân cấp xã' viết tay, có dấu UBND xã) và Giấy chứng nhận đã cấp; có thể có CCCD, giấy ủy quyền. Một file có
   thể gộp nhiều giấy — đọc hết các trang trước khi chốt vai.
2. Ba vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất đứng ĐẦU ở Đơn mục 1 ('Hộ ông A-bà B' → A).
   - VỢ/CHỒNG (VoChong_*): người đứng sau ('-bà B'). Đơn chỉ một người thì bỏ.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền cho cá nhân — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   Chủ tịch / phó chủ tịch UBND xã ký xác nhận, cán bộ ký Giấy chứng nhận, tài khoản dịch vụ công đang đăng nhập KHÔNG giữ
   vai nào.
3. Nhân thân: CCCD → Đơn mục 1 ('-Ông A CCCD số …; bà B CCCD số …') → Giấy chứng nhận. Đơn không ghi ngày sinh, ngày cấp
   CCCD; Giấy chứng nhận chỉ ghi 'Năm sinh' → không đủ ngày.
4. Địa chỉ liên hệ của chủ hồ sơ theo Đơn mục 2 (địa danh MỚI); CCCD, Giấy chứng nhận cũ in địa danh trước sắp xếp — chỉ
   dùng khi Đơn không ghi. Địa chỉ thửa đất (mục 3.7) là chỗ thửa đất, KHÔNG phải nơi cư trú dù hay trùng thôn.
5. Thửa đất, Giấy chứng nhận, nội dung đề nghị: Đơn mục 3.1–3.8 và mục 4, chép NGUYÊN VĂN; Giấy chứng nhận dùng khi Đơn
   không ghi. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm. Số CCCD, số điện thoại bỏ dấu chấm, dấu cách.
7. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ thôn/tổ/số nhà trong chiTietDuoiXa.
   'tp Bắc Ninh' / 'thành phố Bắc Ninh' trên Đơn là tỉnh Bắc Ninh (tỉnh sau sắp xếp 2025).
8. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
