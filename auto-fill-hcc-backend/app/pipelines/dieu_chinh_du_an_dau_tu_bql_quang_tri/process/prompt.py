EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ đề nghị điều chỉnh dự án đầu tư thường gồm: Văn bản đề nghị điều chỉnh dự án đầu tư (Mẫu I.1.8, I.1.8.a–h; điều
   chỉnh tiến độ Mẫu I.1.6; cập nhật địa điểm Mẫu I.1.7); văn bản giải trình; báo cáo tình hình thực hiện dự án (Mẫu
   I.1.9); bản sao Quyết định chấp thuận chủ trương đầu tư / Giấy chứng nhận đăng ký đầu tư; bản sao CCCD hoặc Giấy chứng
   nhận đăng ký doanh nghiệp; có thể có văn bản xác nhận giao dịch bảo đảm, hợp đồng chuyển nhượng / thế chấp / hợp tác kinh
   doanh, thỏa thuận góp vốn, bản án, quyết định cho thuê đất, báo cáo tài chính, bìa – danh mục hồ sơ, giấy ủy quyền.
   Đọc hết các trang trước khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: nhà đầu tư ĐỀ NGHỊ điều chỉnh, xác định theo MẪU Văn bản đề nghị:
     • I.1.8, I.1.8.c, I.1.8.h, I.1.6, I.1.7 → mục 'I. NHÀ ĐẦU TƯ';
     • I.1.8.a (chuyển nhượng) → 'NHÀ ĐẦU TƯ CHUYỂN NHƯỢNG DỰ ÁN' (không phải bên nhận chuyển nhượng);
     • I.1.8.b (nhận chuyển nhượng dự án là tài sản bảo đảm) → 'BÊN NHẬN CHUYỂN NHƯỢNG' (không phải bên chuyển nhượng /
       bên bảo đảm, không phải ngân hàng);
     • I.1.8.d (tổ chức lại) → 'TỔ CHỨC KINH TẾ ĐƯỢC HÌNH THÀNH SAU KHI TỔ CHỨC LẠI';
     • I.1.8.e (góp vốn) / I.1.8.g (hợp tác kinh doanh) bằng quyền sử dụng đất → nhà đầu tư SỬ DỤNG quyền sử dụng đất thuộc
       dự án (không phải doanh nghiệp nhận góp vốn / bên hợp tác).
     Chủ hồ sơ là doanh nghiệp / tổ chức: tên doanh nghiệp, mã số doanh nghiệp / mã số thuế, trụ sở, điện thoại, email của
     DOANH NGHIỆP; người đại diện theo pháp luật không phải chủ hồ sơ.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền nộp hồ sơ — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   - KHÔNG giữ vai nào: ngân hàng / bên nhận bảo đảm và người ký văn bản của ngân hàng, cơ quan ban hành quyết định, tòa án,
     đối tác còn lại, người chứng thực bản sao.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Thông tin cá nhân của chủ hồ sơ: CCCD → Văn bản đề nghị → Báo cáo tình hình → Quyết định chấp thuận chủ trương → giấy khác.
   Ô ghi 'Không áp dụng', '…' là để trống, không phải giá trị.
4. Dự án: tên dự án, mã số dự án, văn bản chấp thuận theo đoạn mở đầu Văn bản đề nghị → Quyết định chấp thuận chủ trương →
   Báo cáo tình hình → bìa hồ sơ. Nội dung điều chỉnh CHỈ tóm tắt từ Văn bản đề nghị (nếu có hai Văn bản đề nghị, vd Mẫu
   I.1.6 và I.1.7, nối hai nội dung bằng '; ').
5. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm; chỉ có năm → bỏ field.
7. Số CCCD / mã số doanh nghiệp, số điện thoại bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG số đó; giấy không ghi
   thì bỏ field.
8. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ thôn / tổ / số nhà trong chiTietDuoiXa.
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
