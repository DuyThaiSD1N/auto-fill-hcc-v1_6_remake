EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Đơn đăng ký đất đai, tài sản gắn liền với đất (Mẫu số 15/19, có thể viết tay) kèm Danh sách những
   người sử dụng chung thửa đất, sở hữu chung tài sản (Mẫu số 13a/15a/19a); CCCD (một file có thể gộp Đơn + CCCD);
   có thể có giấy tờ nguồn gốc đất, mảnh trích đo, chứng từ nghĩa vụ tài chính, văn bản đại diện / ủy quyền. Đọc hết
   các trang trước khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất đứng tên mục 1 của Đơn. Người sử dụng đất là TỔ CHỨC thì chủ hồ sơ là chính tổ chức
     (tên tổ chức, mã số doanh nghiệp / số quyết định thành lập), không phải người ký thay.
   - VoChong_*: người CÙNG SỬ DỤNG ĐẤT với chủ hồ sơ — vợ/chồng cùng đứng tên trên Đơn, hoặc người đầu tiên trong Danh
     sách những người sử dụng chung thửa đất kèm theo Đơn. Người đã chết, bên chuyển nhượng cũ, người có đất liền kề
     KHÔNG giữ vai này.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền / văn bản đại diện — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ
     NguoiNop_*. Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. CCCD là nguồn ưu tiên cho họ tên, số định danh, ngày sinh, giới tính, ngày cấp, nơi cấp của đúng người; Đơn và Danh
   sách người sử dụng chung dùng đối chiếu. Hai nguồn lệch nơi cấp thì theo CCCD ('BỘ CÔNG AN' -> 'Bộ Công an').
4. Mọi thuộc tính đi theo ĐÚNG người (khớp họ tên, số CCCD). Không mượn của người khác; thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
5. Chỉ trả ngày khi đủ ngày-tháng-năm; "Năm sinh 1980" chỉ có năm → bỏ field.
6. Số CCCD bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG dòng với số đó.
7. Địa chỉ trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ. Phường/xã, tỉnh lấy theo địa danh HIỆN HÀNH
   ghi trên Đơn (CCCD thường in xã, huyện trước sắp xếp). Đơn ghi kèm "(Nay thuộc <thôn mới>, xã …)" thì giữ trong
   chiTietDuoiXa dạng "<thôn ghi trên Đơn> (Nay thuộc <thôn mới>)".
8. THỬA ĐẤT tách hẳn nơi cư trú. Số thửa, số tờ, diện tích, mục đích theo Đơn mục 2, đối chiếu mảnh trích đo nếu có.
9. Ô vuông đánh dấu (☑, ☒, x) ở mục 4 "Đề nghị của người sử dụng đất" mới là đề nghị được chọn; ô trống (☐) bỏ qua.
10. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
