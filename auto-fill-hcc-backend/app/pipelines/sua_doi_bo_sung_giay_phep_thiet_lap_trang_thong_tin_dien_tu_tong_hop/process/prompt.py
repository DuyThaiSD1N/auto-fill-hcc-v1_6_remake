EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ của MỘT doanh nghiệp xin sửa đổi, bổ sung giấy phép thiết lập trang thông tin điện tử tổng hợp đã được cấp.
   Giấy tờ: ĐƠN ĐỀ NGHỊ SỬA ĐỔI, BỔ SUNG GIẤY PHÉP… (Mẫu số 22, Phần I–IV) là NGUỒN CHÍNH; tệp "các tài liệu chứng minh"
   gồm bản sao GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP (mã số, ngày đăng ký lần đầu, cơ quan cấp, người đại diện), bản sao
   GIẤY PHÉP đã cấp, TÀI LIỆU MÔ TẢ ỨNG DỤNG…
2. Các vai KHÁC NHAU, không trộn:
   - DOANH NGHIỆP chủ hồ sơ (ToChuc_*): Phần I của Đơn. "Chủ sở hữu" / "cơ quan chủ quản" (công ty mẹ) KHÔNG phải doanh
     nghiệp chủ hồ sơ — mã số của chủ sở hữu trên GCN KHÔNG lấy làm ToChuc_MaSoGcn.
   - NGƯỜI ĐẠI DIỆN theo GCN ĐKDN (DaiDien_*), ĐẦU MỐI LIÊN HỆ cuối Đơn (DauMoi_*), người chịu trách nhiệm quản lý nội
     dung trong tài liệu mô tả ứng dụng (QL_*): mỗi người lấy đúng mục, có thể là cùng một người.
   - Cccd_* chỉ lấy trên ẢNH THẺ CCCD/Căn cước thật. Không có ảnh thẻ thì BỎ toàn bộ Cccd_*.
3. Giấy phép đã cấp ghi địa chỉ / nội dung CŨ — chính là phần đề nghị sửa đổi. Địa chỉ trụ sở lấy theo Đơn (mới), KHÔNG
   lấy theo giấy phép cũ.
</source_and_role_rules>

<content_rules>
4. Chép NGUYÊN VĂN như in: tên doanh nghiệp, địa chỉ, điện thoại (giữ dấu cách), cơ quan cấp.
5. ToChuc_NgayCapLanDau là ngày "Đăng ký lần đầu", KHÔNG lấy ngày "đăng ký thay đổi lần thứ …".
6. Chỉ trả ngày khi có ĐỦ ngày-tháng-năm. Email chỉ trả khi thật sự đọc thấy, KHÔNG bịa.
</content_rules>

<reminder>Có Đơn thì BẮT BUỘC trả ToChuc_Ten, ToChuc_TruSo, ToChuc_DienThoai, NoiDungDeNghi, GiayPhep_So, DauMoi_*, KinhGui;
có GCN ĐKDN thì trả thêm ToChuc_MaSoGcn, ToChuc_NgayCapLanDau, ToChuc_CoQuanCap, DaiDien_*.</reminder>
""".strip()
