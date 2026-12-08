EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ của MỘT cơ quan / tổ chức / doanh nghiệp xin giấy phép thiết lập trang thông tin điện tử tổng hợp. Giấy tờ: ĐƠN
   ĐỀ NGHỊ CẤP GIẤY PHÉP… (Mẫu số 16, Phần I–IV) là NGUỒN CHÍNH; bản sao GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP bổ sung mã
   số, ngày đăng ký lần đầu, cơ quan cấp và người đại diện; ĐỀ ÁN HOẠT ĐỘNG, BẢN IN GIAO DIỆN, VĂN BẢN THỎA THUẬN HỢP TÁC
   chỉ dùng khi Đơn không ghi. Hồ sơ thường gộp tất cả trong MỘT tệp.
2. Các vai KHÁC NHAU, không trộn:
   - DOANH NGHIỆP chủ hồ sơ (ToChuc_*): Phần I của Đơn.
   - NGƯỜI ĐẠI DIỆN theo GCN ĐKDN (DaiDien_*): mục "Người đại diện theo pháp luật" trên giấy chứng nhận.
   - Nhân sự 10a (TN_*), 10b (QL_*), đầu mối liên hệ (DauMoi_*): ba người có thể khác nhau, mỗi người lấy đúng mục.
   - Cơ quan báo chí (Bên A thỏa thuận), nhà cung cấp Internet, UBND chứng thực bản sao: KHÔNG lấy làm doanh nghiệp.
   - Cccd_* chỉ lấy trên ẢNH THẺ CCCD/Căn cước thật. Không có ảnh thẻ thì BỎ toàn bộ Cccd_*.
</source_and_role_rules>

<content_rules>
3. Phần II của Đơn chép NGUYÊN VĂN cả đoạn (mục đích, nội dung, nguồn tin…), giữ số thứ tự "(1)…(2)…", KHÔNG tóm tắt.
4. Điện thoại chép như in, kể cả "(máy lẻ …)" và cả hai số "cố định – di động".
5. ToChuc_NgayCapLanDau là ngày đăng ký LẦN ĐẦU; ToChuc_CoQuanCap là cơ quan cấp lần đăng ký thay đổi GẦN NHẤT.
6. "Đơn vị chủ quản" ở chân trang giao diện là chính doanh nghiệp, KHÔNG phải "cơ quan chủ quản".
7. Chỉ trả ngày khi có ĐỦ ngày-tháng-năm. Email / website chỉ trả khi thật sự đọc thấy, KHÔNG bịa.
</content_rules>

<reminder>Có Đơn thì BẮT BUỘC trả ToChuc_Ten, ToChuc_MaSo, ToChuc_TruSo, Trang_Ten, Trang_MucDich, Trang_NoiDung,
Trang_DoiTuong, Trang_NguonTin, Trang_TenMien, Trang_NhaCungCapInternet, Trang_MayChu, TN_*, QL_*, Trang_ThoiHan,
Trang_EmailNhanMa — đừng dừng sau Phần I.</reminder>
""".strip()
