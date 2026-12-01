EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Đơn đăng ký đất đai, tài sản gắn liền với đất (Mẫu số 19, hay viết tay) kèm tờ khai lệ phí
   trước bạ / thuế thu nhập cá nhân; giấy tờ nguồn gốc đất (hợp đồng chuyển nhượng viết tay, văn bản cam kết, văn bản
   khai nhận / từ chối nhận di sản, giấy chứng tử); phiếu đo đạc chỉnh lý / mảnh trích đo, bản mô tả ranh giới; CCCD;
   có thể có giấy ủy quyền. Một file có thể gộp nhiều giấy — đọc hết các trang trước khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất đứng tên Đơn đăng ký (= người nhận chuyển nhượng / người nhận di sản còn sống).
   - VỢ/CHỒNG (VoChong_*): chỉ người CÒN SỐNG cùng đứng tên trên Đơn. Người đã chết, người để lại di sản, bên chuyển
     nhượng, con từ chối nhận di sản, người ký liền kề, công chứng viên KHÔNG giữ vai nào.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN. Không có thì bỏ toàn bộ NguoiNop_*.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. BẢN IN TRƯỚC CHỮ VIẾT TAY: Đơn viết tay hay sai năm / sai chữ. Ngày sinh, số CCCD, ngày cấp, nơi cấp có cả trên văn
   bản công chứng (văn bản khai nhận di sản, lời chứng) thì lấy theo bản in đó.
4. Mọi thuộc tính đi theo ĐÚNG người (khớp họ tên, số CCCD). Không mượn của người khác; thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
5. Chỉ trả ngày khi đủ ngày-tháng-năm; "Sinh năm 1975" chỉ có năm → bỏ field.
6. Số CCCD bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG dòng với số đó.
7. Địa chỉ trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện/thành phố cũ; giữ tổ/thôn/số nhà/đường trong
   chiTietDuoiXa. Nơi thường trú lấy phường/xã MỚI theo Đơn, tờ khai; số nhà, đường theo CCCD / văn bản công chứng.
8. THỬA ĐẤT tách hẳn nơi cư trú. Số thửa, số tờ, diện tích, loại đất theo phiếu đo đạc / mảnh trích đo (văn bản cơ
   quan duyệt) đối chiếu với Đơn; hợp đồng / văn bản di sản kê nhiều thửa thì chỉ lấy thửa ghi trên Đơn.
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
