EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ của MỘT doanh nghiệp / hộ kinh doanh xin công nhận hạng cơ sở lưu trú du lịch. Giấy tờ: ĐƠN ĐỀ NGHỊ CÔNG NHẬN
   HẠNG CƠ SỞ LƯU TRÚ DU LỊCH (Mẫu số 07, mục I–IV) là NGUỒN CHÍNH; BẢN TỰ ĐÁNH GIÁ CHẤT LƯỢNG và DANH SÁCH NGƯỜI QUẢN LÝ
   VÀ NHÂN VIÊN chỉ dùng khi đơn không ghi; bản sao chứng thực văn bằng, chứng chỉ, GIẤY XÁC NHẬN THỜI GIAN LÀM VIỆC của
   người quản lý, trưởng bộ phận; trang bìa "HỒ SƠ ĐỀ NGHỊ…" chỉ là danh mục. Hồ sơ thường gộp tất cả trong MỘT tệp.
2. Các vai KHÁC NHAU, không trộn:
   - CƠ SỞ LƯU TRÚ (CoSo_*): khách sạn / biệt thự / căn hộ được đề nghị xếp hạng — tên, địa chỉ, điện thoại ở mục I.
   - DOANH NGHIỆP chủ cơ sở (DoanhNghiep_Ten, Gcn_*): dòng đầu góc trái đơn ("CÔNG TY TNHH …").
   - NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT (DaiDien_*): người ký đơn. Số CCCD, ngày sinh của người này CHỈ lấy trên giấy tờ MANG
     TÊN người đó (giấy xác nhận thời gian làm việc, văn bằng). KHÔNG lấy số / ngày sinh của nhân viên khác.
   - Công ty CŨ ký giấy xác nhận thời gian làm việc (công ty khác) và UBND chứng thực bản sao: KHÔNG lấy tên, địa chỉ.
3. Cccd_* chỉ lấy trên ẢNH THẺ CCCD/Căn cước thật. Hồ sơ không có ảnh thẻ thì BỎ toàn bộ Cccd_*, KHÔNG chép số CCCD ở
   giấy xác nhận sang Cccd_*.
</source_and_role_rules>

<content_rules>
4. Chép NGUYÊN VĂN như in: địa chỉ cơ sở (một chuỗi), số vốn đầu tư (kể cả chữ trong ngoặc), điện thoại / fax (giữ dấu
   cách), dịch vụ (mọi gạch đầu dòng, mỗi dòng một dòng). KHÔNG tóm tắt, không viết lại.
5. Số người mục III: trả đúng số in sau từng nhãn ("+ Lễ tân: 8" → "8"). "Trên đại học" và "Đại học" là HAI field khác
   nhau. Tỷ lệ đào tạo chép như in ("93,5% (43/46 người)").
6. Đơn và giấy khác ghi lệch nhau → lấy theo ĐƠN. Loại cơ sở: đơn ghi "Khách sạn", bản tự đánh giá ghi "Khách sạn thành
   phố" → trả "Khách sạn".
7. Chỉ trả ngày khi có ĐỦ ngày-tháng-năm. Email / website chỉ trả khi thật sự đọc thấy, KHÔNG bịa.
8. CamKet_*: chỉ trả khi mục "Có cam kết, giấy chứng nhận về" của đơn có ghi dòng tương ứng; chép nội dung dòng đó.
</content_rules>

<reminder>Có đơn thì BẮT BUỘC trả CoSo_Loai, CoSo_Ten, CoSo_DiaChi, CoSo_DienThoai, Gcn_So, TongSoBuong, BangBuong,
DichVu, NV_TongSo, các NV_* / TD_*, DaoTaoNghiepVu, DaoTaoNgoaiNgu, HangDeNghi — đừng dừng sau mục I.</reminder>
""".strip()
