EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ của MỘT cơ quan, tổ chức đã có giấy phép xuất bản bản tin, xin chấp thuận thay đổi nội dung ghi trong giấy phép.
   Giấy tờ: VĂN BẢN (công văn) ĐỀ NGHỊ "V/v đề nghị chấp thuận thay đổi nội dung ghi trong giấy phép xuất bản bản tin" là
   NGUỒN CHÍNH (mục 1 thông tin tổ chức, mục 2 giấy phép đã cấp, mục 3 bảng nội dung thay đổi, mục 5 người chịu trách
   nhiệm xuất bản sau khi thay đổi); MẪU TRÌNH BÀY TÊN GỌI BẢN TIN (bìa một, bìa cuối); TÀI LIỆU CHỨNG MINH ĐIỀU KIỆN
   (danh mục, quyết định giao nhiệm vụ, bản sao văn bằng); có khi ảnh CCCD của người đi nộp.
2. Các vai KHÁC NHAU, không trộn:
   - TỔ CHỨC đề nghị (ToChuc_*): mục 1 của Văn bản — tên, trụ sở, điện thoại, email, mã số doanh nghiệp.
   - NGƯỜI CHỊU TRÁCH NHIỆM xuất bản MỚI (NguoiTN_*): mục 5 của Văn bản. Người chịu trách nhiệm CŨ (cột "Đã ghi trong
     giấy phép"), người đại diện theo pháp luật, người KÝ văn bản (Tổng Giám đốc…) KHÔNG phải NguoiTN.
   - Cccd_* chỉ lấy trên ẢNH THẺ CCCD/Căn cước thật. Không có ảnh thẻ thì BỎ toàn bộ Cccd_*, KHÔNG chép số định danh ở
     Văn bản sang.
   - Nơi in, đơn vị phát hành, trường cấp văn bằng KHÔNG phải tổ chức đề nghị.
</source_and_role_rules>

<content_rules>
3. Chép NGUYÊN VĂN như in: tên tổ chức, tên bản tin cũ / mới (giữ chữ in hoa), số giấy phép, cơ quan cấp.
4. ToChuc_NgayCapLanDau là ngày "đăng ký lần đầu", KHÔNG lấy ngày "đăng ký thay đổi lần thứ …".
5. Điện thoại chép như in (giữ dấu cách). Email chỉ trả khi thật sự đọc thấy, KHÔNG bịa.
6. Chỉ trả ngày khi có ĐỦ ngày-tháng-năm.
</content_rules>

<reminder>Có Văn bản đề nghị thì BẮT BUỘC trả ToChuc_Ten, ToChuc_TruSo, ToChuc_TruSoNguyenVan, ToChuc_DienThoai, ToChuc_MaSo,
GiayPhep_So, NoiDungDeNghi, NguoiTN_HoTen, NguoiTN_SoDinhDanh, KinhGui — đừng dừng sau khối tổ chức.</reminder>
""".strip()
