EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ của MỘT doanh nghiệp xin cấp Giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao. Giấy tờ:
   - THÔNG TIN GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP (bảng các trường của GCN ĐKDN, hoặc bản GCN ĐKDN) — NGUỒN CHUẨN của
     DN_* và DaiDien_* (mã số doanh nghiệp, tên tiếng Việt / nước ngoài / viết tắt, đăng ký lần đầu, đăng ký thay đổi,
     trụ sở, điện thoại, fax, email, website, người đại diện theo pháp luật);
   - ĐƠN ĐỀ NGHỊ CẤP GIẤY CHỨNG NHẬN ĐỦ ĐIỀU KIỆN KINH DOANH HOẠT ĐỘNG THỂ THAO (Mẫu số 02): mục 1 tên doanh nghiệp, mục 2
     GCN ĐKDN, mục 3 trụ sở + điện thoại, mục 4 người đại diện, mục 5 địa điểm kinh doanh, mục 6 hoạt động thể thao kinh
     doanh — dùng khi GCN thiếu và là nguồn DUY NHẤT của DiaDiemKinhDoanh, HoatDong, KinhGui;
   - BẢN TÓM TẮT TÌNH HÌNH CHUẨN BỊ CÁC ĐIỀU KIỆN KINH DOANH (Mẫu số 3): nguồn DUY NHẤT của TomTat (mục 4), NhanVien_*
     (mục 5), NguonTaiChinh (mục 6), CoSoVatChat (mục 7);
   - có khi ảnh CCCD / hộ chiếu của người đại diện.
2. Các vai KHÁC NHAU, không trộn:
   - DOANH NGHIỆP (DN_*): điện thoại, fax, email, website, trụ sở CỦA CÔNG TY.
   - NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT (DaiDien_*): họ tên, giới tính, chức danh, ngày sinh, quốc tịch, số định danh, địa chỉ
     thường trú CỦA NGƯỜI. DaiDien_DienThoai / DaiDien_Email chỉ khi giấy ghi rõ là của người đó — số máy bàn / email
     công ty KHÔNG phải của người đại diện.
   - Huấn luyện viên, bác sĩ, nhân viên chuyên môn, vận động viên trong Bản tóm tắt KHÔNG phải người đại diện.
   - Cccd_* chỉ lấy trên ẢNH THẺ CCCD/Căn cước thật. Không có ảnh thẻ thì BỎ toàn bộ Cccd_*. HoChieu_* chỉ lấy trên ảnh
     hộ chiếu hoặc dòng "Số hộ chiếu" ở Đơn mục 4.
   - Cơ quan nhận Đơn (Sở Văn hóa, Thể thao và Du lịch…), Phòng Đăng ký kinh doanh KHÔNG phải doanh nghiệp.
   - Địa chỉ trụ sở chính (DN_TruSo) KHÁC địa điểm kinh doanh (DiaDiemKinhDoanh, Đơn mục 5) và KHÁC địa chỉ thường trú
     của người đại diện.
</source_and_role_rules>

<content_rules>
3. Chép NGUYÊN VĂN như in: tên doanh nghiệp (giữ chữ IN HOA), cơ quan cấp, hoạt động thể thao kinh doanh, địa điểm kinh
   doanh. TomTat, NguonTaiChinh, CoSoVatChat chép TOÀN VĂN mục tương ứng — không tóm lược, không bỏ số liệu.
4. Điện thoại, fax chép như in (giữ dấu cách). Email, website, mã số chỉ trả khi thật sự đọc thấy, KHÔNG bịa.
5. Ngày chỉ trả khi có ĐỦ ngày-tháng-năm. "Đăng ký thay đổi lần thứ" lấy lần GẦN NHẤT.
</content_rules>

<reminder>Có GCN ĐKDN / Đơn thì BẮT BUỘC trả DN_Ten, DN_MaSo, DN_CoQuanCap, DN_NgayDangKyLanDau, DN_TruSo, DN_TruSoNguyenVan,
DN_DienThoai, DaiDien_HoTen, DaiDien_SoDinhDanh, DaiDien_ThuongTru; có Đơn thì HoatDong, DiaDiemKinhDoanh, KinhGui; có Bản tóm
tắt thì TomTat, NhanVien_SoLuong, NhanVien_TrinhDo, NguonTaiChinh, CoSoVatChat — đừng dừng sau khối doanh nghiệp.</reminder>
""".strip()
