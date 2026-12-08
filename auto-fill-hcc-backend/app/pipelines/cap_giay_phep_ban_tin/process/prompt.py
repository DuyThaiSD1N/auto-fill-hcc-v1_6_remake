EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ của MỘT cơ quan, tổ chức đề nghị cấp giấy phép xuất bản bản tin. Giấy tờ: TỜ KHAI đề nghị cấp giấy phép xuất
   bản bản tin (Mẫu số 01, mục 1–10) là NGUỒN CHÍNH; ĐƠN xin cấp giấy phép xuất bản Bản tin (cùng nội dung, đánh số mục
   khác) chỉ dùng khi tờ khai không ghi; Quyết định thành lập; Sơ yếu lý lịch người chịu trách nhiệm xuất bản; Măng-sét
   bản tin (trang bìa + trang thông tin); có khi Công văn đề nghị điều chỉnh giấy phép; có khi ảnh CCCD.
2. Ba vai KHÁC NHAU, không trộn thuộc tính:
   - TỔ CHỨC đề nghị (ToChuc_*): tên, địa chỉ, điện thoại & fax của cơ quan (mục 1).
   - NGƯỜI CHỊU TRÁCH NHIỆM xuất bản (NguoiTN_*): cá nhân ở mục 2 (thường là người đứng đầu tổ chức).
   - NGƯỜI KÝ tờ khai/đơn (vd "KT HIỆU TRƯỞNG – PHÓ HIỆU TRƯỞNG …") — KHÔNG trả, không lấy làm người chịu trách nhiệm.
   Cơ quan chủ quản (Đơn mục 3, vd "Tỉnh ủy …") và NƠI IN (Tờ khai mục 9, công ty in) KHÔNG phải tổ chức đề nghị: không
   lấy tên, địa chỉ, điện thoại của họ.
3. Cccd_* chỉ lấy trên ẢNH THẺ CCCD/Căn cước thật. Hồ sơ không có ảnh thẻ thì BỎ toàn bộ Cccd_*, KHÔNG chép số CCCD ở
   tờ khai sang.
</source_and_role_rules>

<content_rules>
4. Mục đích xuất bản, Nội dung thông tin, Đối tượng phục vụ, Phạm vi phát hành: chép NGUYÊN VĂN cả đoạn (kể cả dấu
   "…" cuối), KHÔNG tóm tắt, không viết lại.
5. Tờ khai và đơn ghi lệch nhau (vd địa chỉ liên lạc thiếu phường, "Lê Văn mẫu" viết thường) → lấy theo TỜ KHAI, chép
   như in.
6. Số lượng: lấy "Số lượng" của tờ khai. Số "In … bản" trên măng-sét CHỈ trả vào MangSet_SoLuong; số lượng sau điều
   chỉnh trên công văn CHỈ trả vào CongVan_SoLuong.
7. Số điện thoại / fax chép như in (giữ dấu chấm). Dòng gộp "Điện thoại & Fax: X" → trả X cho CẢ field điện thoại và
   field fax tương ứng. Email chỉ trả khi thật sự đọc thấy, KHÔNG bịa.
8. Chỉ trả ngày khi có ĐỦ ngày-tháng-năm ("ngày 08 tháng 6 năm 2006" → 08/06/2006). Chỉ có năm thì bỏ field.
</content_rules>

<reminder>Có tờ khai (hoặc đơn) thì BẮT BUỘC trả ToChuc_Ten, NguoiTN_HoTen, BanTin_Ten, BanTin_MucDich, BanTin_NoiDung,
BanTin_SoLuong, BanTin_DiaDiem, BanTin_DiaDiemDienThoai — đừng dừng sau khi trả xong khối tổ chức.</reminder>
""".strip()
