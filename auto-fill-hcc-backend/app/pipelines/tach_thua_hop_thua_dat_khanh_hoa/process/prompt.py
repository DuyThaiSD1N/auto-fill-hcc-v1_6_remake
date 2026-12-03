EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: ĐƠN ĐỀ NGHỊ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (Mẫu số 21, "Kính gửi: Chi nhánh Văn phòng Đăng ký đất
   đai …", "I. KÊ KHAI CỦA NGƯỜI SỬ DỤNG ĐẤT", trang 2 "II. Ý KIẾN CỦA VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI" để trống), Giấy chứng
   nhận đã cấp (2 trang, có thể in xoay ngang), BẢN VẼ TÁCH THỬA ĐẤT (Mẫu số 22 hoặc in "MẪU 5", khổ A3 xoay ngang); có thể
   có CCCD, giấy ủy quyền, văn bản của cơ quan có thẩm quyền. Đọc hết các trang trước khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất ở Đơn mục I.1 (= người viết đơn, người đứng tên Giấy chứng nhận, người sử dụng đất ký
     Bản vẽ). Người cùng đứng tên chỉ vào ChuHoSo_NguoiCungSuDung — form có MỘT chủ hồ sơ.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền cho cá nhân — là BÊN ĐƯỢC ỦY QUYỀN; không có thì chép đúng ChuHoSo_*.
   Người đo vẽ, người kiểm tra, phó giám đốc duyệt Bản vẽ, giám đốc ký Giấy chứng nhận, tài khoản dịch vụ công đang đăng
   nhập KHÔNG giữ vai nào.
3. Nhân thân: CCCD → Giấy chứng nhận → Đơn → Bản vẽ. Đơn mục I.1.a ghi liền 'HỌ TÊN, dd/mm/yyyy, CCCD <số>': tách đúng
   họ tên, ngày sinh, số CCCD. Ngày cấp / nơi cấp CCCD chỉ có trên thẻ CCCD — "ngày cấp GCN" là của Giấy chứng nhận.
4. Nơi cư trú: Đơn mục I.1.c (địa danh mới) trước, rồi CCCD. Địa chỉ thửa đất là chỗ thửa đất, KHÔNG phải nơi cư trú.
   "Nam Nha Trang", "Bắc Nha Trang", "Tây Nha Trang" là PHƯỜNG MỚI, không phải cấp huyện.
5. Thửa đất gốc: số thửa, số tờ, địa chỉ, diện tích theo Giấy chứng nhận, rồi Đơn mục 2.a, Bản vẽ. Số thửa tạm sau tách
   ("315-1"), số thửa / số tờ liền kề trong sơ đồ ("314", "Tờ 43") không phải thửa gốc. Nội dung đề nghị (mục 2), lý do
   (mục 3), đề nghị cấp Giấy chứng nhận (mục 5) chép NGUYÊN VĂN từ Đơn; ô Đơn để trống thì giữ trống. Thà bỏ trống còn
   hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm. Số CCCD, số điện thoại bỏ dấu chấm, dấu cách. Mục chỉ có dấu chấm ("……") là không
   có dữ liệu.
7. Địa chỉ trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; không lặp tỉnh/xã trong chiTietDuoiXa.
8. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
