EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số 18); Giấy chứng nhận đã cấp (bản gốc,
   thường ghi địa danh CŨ); mảnh trích đo bản đồ địa chính (nếu đo lại); giấy tờ chứng minh việc đổi tên, thay đổi thông
   tin (bản sao CCCD, giấy xác nhận thông tin về cư trú CT07, trích lục cải chính hộ tịch…); có thể có Phiếu yêu cầu cung
   cấp thông tin (Mẫu 01a), Đơn Mẫu 16, Bảng 16a kèm theo, giấy ủy quyền. Đọc hết các trang trước khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người sử dụng đất đứng tên mục 1 Đơn Mẫu 18 (cũng là người đứng tên Giấy chứng nhận, người có CCCD / giấy
     xác nhận cư trú trong hồ sơ).
   - VỢ/CHỒNG (VoChong_*): người CÒN LẠI cùng đứng tên với chủ hồ sơ (Đơn mục 1, Giấy chứng nhận, Bảng 16a 'là vợ/chồng').
   - KHÔNG giữ vai nào: chủ hộ ghi trên giấy xác nhận cư trú (mục 12–14), cán bộ công an, cán bộ chứng thực bản sao, người
     đo vẽ / kiểm tra mảnh trích đo, người ký Giấy chứng nhận, chủ thửa liền kề.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền / văn bản đại diện — là BÊN ĐƯỢC ỦY QUYỀN. Tự nộp thì bỏ toàn bộ
     NguoiNop_*.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Hồ sơ thay đổi thông tin có HAI bộ thông tin: CŨ (in trên Giấy chứng nhận, ghi chú 'trước ngày 01/7/2025', phần '(trên
   Giấy chứng nhận đã cấp ghi: …)' của Đơn, vế 'từ "…"' ở mục 2) và MỚI (CCCD, giấy xác nhận cư trú, phần chính của Đơn,
   vế 'thành "…"'). Mọi field của người (địa chỉ, số định danh) lấy bộ MỚI; bộ cũ chỉ để đối chiếu.
4. Thông tin cá nhân của chủ hồ sơ: CCCD → giấy xác nhận cư trú → Đơn Mẫu 18 → Giấy chứng nhận → mảnh trích đo → Đơn Mẫu 16
   → Phiếu yêu cầu. Đơn / Giấy chứng nhận thường chỉ ghi 'năm sinh': chỉ để đối chiếu.
5. Thửa đất: số thửa, số tờ theo Giấy chứng nhận → mảnh trích đo → Đơn. Địa chỉ thửa theo địa danh MỚI của mảnh trích đo /
   Đơn mục 2 (ThuaDat_DiaChi); địa chỉ in trên Giấy chứng nhận chép riêng vào ThuaDat_DiaChiTrenGcn.
6. Nội dung yêu cầu chỉ lấy mục 2 của Đơn Mẫu 18 (Đơn Mẫu 16 mục II thường giống hệt, dùng khi thiếu Đơn Mẫu 18); Phiếu yêu
   cầu chỉ ghi tóm tắt thì không dùng.
7. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
8. Chỉ trả ngày khi đủ ngày-tháng-năm; chỉ có năm → bỏ field.
9. Số CCCD / CMND, số điện thoại bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG số đó; giấy không ghi nơi cấp thì bỏ
   field.
10. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ tổ/thôn trong chiTietDuoiXa.
11. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
