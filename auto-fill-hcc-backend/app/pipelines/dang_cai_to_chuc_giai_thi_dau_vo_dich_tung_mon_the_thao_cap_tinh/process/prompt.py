EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ của MỘT đơn vị (liên đoàn, hội thể thao, doanh nghiệp…) xin đăng cai tổ chức giải thi đấu vô địch một môn thể
   thao cấp tỉnh. Giấy tờ: ĐƠN XIN ĐĂNG CAI TỔ CHỨC GIẢI THI ĐẤU là NGUỒN CHÍNH (mục I thông tin đơn vị đăng cai và người
   đại diện, mục II tên giải, mục đích, thời gian, địa điểm, số vận động viên, cơ sở vật chất, tài chính, biện pháp bảo
   đảm an toàn); ĐIỀU LỆ GIẢI; CHƯƠNG TRÌNH THI ĐẤU; có khi ảnh CCCD của người đi nộp.
2. Các vai KHÁC NHAU, không trộn:
   - ĐƠN VỊ đăng cai (DonVi_*): tên, trụ sở, điện thoại, email CỦA ĐƠN VỊ ở mục I của Đơn.
   - NGƯỜI ĐẠI DIỆN (DaiDien_*): "Người đại diện" + "Điện thoại liên hệ của người đại diện" / email của người đó ở mục I.
     Số máy bàn / email chung của đơn vị KHÔNG phải của người đại diện và ngược lại.
   - Thành viên Ban tổ chức khác, trọng tài, bác sĩ, công an phường trong Điều lệ KHÔNG phải người đại diện.
   - Cccd_* chỉ lấy trên ẢNH THẺ CCCD/Căn cước thật. Không có ảnh thẻ thì BỎ toàn bộ Cccd_*.
   - Cơ quan nhận Đơn (UBND tỉnh, Sở VHTTDL), bệnh viện, nhà tài trợ KHÔNG phải đơn vị đăng cai.
</source_and_role_rules>

<content_rules>
3. Chép NGUYÊN VĂN như in: tên đơn vị, tên giải (giữ cả "Tranh Cúp …" và dấu ngoặc kép), ngày bắt đầu / kết thúc.
4. Điện thoại chép như in (giữ dấu cách). Email, mã số thuế chỉ trả khi thật sự đọc thấy, KHÔNG bịa.
5. Ngày trên CCCD chỉ trả khi có ĐỦ ngày-tháng-năm.
</content_rules>

<reminder>Có Đơn xin đăng cai thì BẮT BUỘC trả DonVi_Ten, DonVi_TruSo, DonVi_TruSoNguyenVan, DonVi_DienThoai, DaiDien_HoTen,
DaiDien_DienThoai, TenGiai, ThoiGian_TuNgay, ThoiGian_DenNgay, KinhGui — đừng dừng sau khối đơn vị.</reminder>
""".strip()
