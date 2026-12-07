EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ đề nghị chấp thuận chủ trương đầu tư thường gồm: Văn bản đề nghị thực hiện dự án đầu tư (Mẫu I.1.1); Đề xuất dự
   án đầu tư (Mẫu I.1.3, hoặc Mẫu I.1.2 khi cơ quan nhà nước lập); bản sao CCCD hoặc tài liệu tư cách pháp lý của tổ chức;
   tài liệu năng lực tài chính (xác nhận số dư, cam kết cấp tín dụng của ngân hàng, báo cáo tài chính); giấy tờ quyền sử
   dụng đất, văn bản của UBND tỉnh; giải trình công nghệ; có thể có bìa – danh mục hồ sơ, Tờ trình của UBND, giấy ủy quyền.
   Đọc hết các trang trước khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: NHÀ ĐẦU TƯ đứng tên Văn bản đề nghị (mục 'I. THÔNG TIN VỀ NHÀ ĐẦU TƯ', ký 'NHÀ ĐẦU TƯ'). Hồ sơ do cơ quan
     nhà nước lập (Tờ trình đề nghị chấp thuận chủ trương đầu tư, Đề xuất Mẫu I.1.2 do UBND ký, KHÔNG có Văn bản đề nghị
     của nhà đầu tư) → chủ hồ sơ là cơ quan trình; nhà đầu tư dự kiến nêu trong Tờ trình không giữ vai.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   - KHÔNG giữ vai nào: ngân hàng và người ký giấy xác nhận số dư / cam kết tín dụng, bên chuyển nhượng đất ghi trên Giấy
     chứng nhận, người ký văn bản của UBND, người chứng thực bản sao, người đại diện ngân hàng.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Thông tin cá nhân của nhà đầu tư: CCCD → Văn bản đề nghị (Mẫu I.1.1) → Đề xuất dự án (Mẫu I.1.3) → giấy khác (Giấy xác
   nhận số dư có 'cấp ngày' của số định danh). Giấy chứng nhận quyền sử dụng đất chỉ ghi 'sinh năm': chỉ để đối chiếu.
   Ô ghi 'Không áp dụng', '…' là để trống, không phải giá trị.
4. Dự án: tên dự án, địa điểm thực hiện theo Văn bản đề nghị mục III.1 → Đề xuất dự án mục II.1 (Mẫu I.1.3) / mục 1–3
   (Mẫu I.1.2) → Tờ trình. Địa điểm dự án KHÔNG phải địa chỉ của nhà đầu tư. Tổng vốn đầu tư theo Văn bản đề nghị mục
   III.4 → Đề xuất dự án → Tờ trình. Nhà đầu tư của dự án (DuAn_NhaDauTu) lấy cả khi hồ sơ do cơ quan nhà nước lập (nhà
   đầu tư được đề xuất chấp thuận trong Tờ trình / Đề xuất Mẫu I.1.2).
5. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm; chỉ có năm → bỏ field.
7. Số CCCD / mã số doanh nghiệp, số điện thoại bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG số đó; giấy không ghi
   thì bỏ field.
8. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ thôn / tổ trong chiTietDuoiXa.
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
