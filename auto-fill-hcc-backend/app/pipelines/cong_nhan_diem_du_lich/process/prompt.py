EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ của MỘT tổ chức / cá nhân sở hữu, quản lý điểm du lịch xin công nhận điểm du lịch. Giấy tờ: ĐƠN ĐỀ NGHỊ CÔNG
   NHẬN ĐIỂM DU LỊCH (Mẫu số 01, thường một trang) là NGUỒN CHÍNH; BẢN THUYẾT MINH VỀ ĐIỀU KIỆN CÔNG NHẬN ĐIỂM DU LỊCH
   (mục I thông tin chung) bổ sung tên điểm, giấy chứng nhận đăng ký doanh nghiệp, người đại diện; có khi kèm ảnh CCCD
   của người đi nộp. Hồ sơ thường gộp Đơn + Bản thuyết minh trong MỘT tệp.
2. Các vai KHÁC NHAU, không trộn:
   - TỔ CHỨC sở hữu, quản lý (ToChuc_*, Gcn_*): tên, địa chỉ, điện thoại, fax, email, website ở Đơn.
   - ĐIỂM DU LỊCH (Diem_Ten): tên điểm, KHÔNG phải tên công ty.
   - NGƯỜI ĐẠI DIỆN (DaiDien_*): người ký Đơn / mục I.4 Bản thuyết minh.
   - Cccd_* chỉ lấy trên ẢNH THẺ CCCD/Căn cước thật. Không có ảnh thẻ thì BỎ toàn bộ Cccd_*.
   - Đơn vị đo đạc, UBND xã xác nhận ranh giới, cơ quan PCCC trong phần thuyết minh điều kiện: KHÔNG lấy.
</source_and_role_rules>

<content_rules>
3. Chép NGUYÊN VĂN như in: tên tổ chức, tên điểm du lịch, điện thoại / fax (giữ dấu cách), cơ quan cấp giấy chứng nhận.
4. Đơn và Bản thuyết minh ghi lệch nhau → lấy theo ĐƠN (trừ Gcn_* và DaiDien_DienThoai chỉ có ở Bản thuyết minh).
5. Gcn_NgayCapLanDau là ngày "cấp lần đầu", KHÔNG lấy ngày "đăng ký thay đổi lần thứ …".
6. "Đường dây nóng tiếp nhận phản ánh của khách" KHÔNG phải điện thoại của tổ chức.
7. Chỉ trả ngày khi có ĐỦ ngày-tháng-năm. Email / website chỉ trả khi thật sự đọc thấy, KHÔNG bịa.
</content_rules>

<reminder>Có Đơn thì BẮT BUỘC trả ToChuc_Ten, ToChuc_DiaChi, ToChuc_DienThoai, Diem_Ten, KinhGui; có Bản thuyết minh thì
trả thêm Gcn_So, Gcn_NgayCapLanDau, Gcn_CoQuanCap, DaiDien_HoTen.</reminder>
""".strip()
