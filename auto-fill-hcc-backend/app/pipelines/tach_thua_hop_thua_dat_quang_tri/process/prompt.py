EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Giấy chứng nhận đã cấp (2 mặt, có trang "Những thay đổi sau khi cấp Giấy chứng nhận"), ĐƠN ĐỀ NGHỊ
   TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (Mẫu số 21), BẢN VẼ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (Mẫu số 22, nhiều trang, có thể in xoay
   ngang), CCCD, ĐƠN ĐỀ NGHỊ VÀ CAM KẾT; có thể có giấy ủy quyền. Một file có thể gộp nhiều giấy — đọc hết các trang trước
   khi chốt vai.
2. Ba vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất ở Đơn mục 1.1 (= người viết đơn, người sử dụng đất ký Bản vẽ).
   - VỢ/CHỒNG (VoChong_*): người cùng đứng tên trên Giấy chứng nhận / Đơn. Giấy chứng nhận "Sử dụng riêng" một người thì bỏ.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền cho cá nhân — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   Người lập bản vẽ / công ty đo đạc, giám đốc chi nhánh văn phòng đăng ký đất đai ký Giấy chứng nhận, chủ tịch UBND xác
   nhận thay đổi, tài khoản dịch vụ công đang đăng nhập KHÔNG giữ vai nào.
3. Nhân thân: CCCD → Giấy chứng nhận → Đơn → Bản vẽ → Đơn cam kết. Đơn, Bản vẽ chỉ ghi "Sinh năm" → không đủ ngày sinh.
4. Nơi cư trú chủ hồ sơ: tỉnh, phường/xã theo Đơn mục 1.2 (địa danh MỚI); CCCD, Giấy chứng nhận cũ in địa danh trước sắp
   xếp — chỉ dùng phần thôn/tổ/số nhà khi Đơn không ghi. Địa chỉ thửa đất là chỗ thửa đất, KHÔNG phải nơi cư trú.
5. Thửa đất gốc: Đơn mục 2.1 + Giấy chứng nhận (kể cả nội dung thay đổi ở trang 2: tờ bản đồ cũ "nay là" tờ mới, loại đất
   nông thôn "nay là" đô thị). Số tờ trả số HIỆN TẠI. Các thửa sau tách, lý do (mục 3), đề nghị cấp GCN (mục 5) chép
   NGUYÊN VĂN từ Đơn. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm. Số CCCD, số điện thoại bỏ dấu chấm, dấu cách. Mục để trống bằng dấu chấm ("……")
   là không có dữ liệu.
7. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ thôn/tổ/số nhà trong chiTietDuoiXa.
8. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
