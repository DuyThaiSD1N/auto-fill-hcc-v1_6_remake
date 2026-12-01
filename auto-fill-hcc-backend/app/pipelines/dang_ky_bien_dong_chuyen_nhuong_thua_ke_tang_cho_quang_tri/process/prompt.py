EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Đơn đăng ký biến động đất đai (Mẫu số 18, mỗi thửa một Đơn, có thể nộp trùng bản), Giấy chứng
   nhận đã cấp, hợp đồng chuyển nhượng / tặng cho / văn bản thừa kế (công chứng), giấy ủy quyền (công chứng), tờ khai lệ
   phí trước bạ, tờ khai thuế thu nhập cá nhân; có thể có CCCD, giấy chứng nhận kết hôn. Đọc hết các trang.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: người đứng đầu mục '1.1 Tên' của Đơn = BÊN NHẬN chuyển nhượng / tặng cho / thừa kế (Bên B hợp đồng,
     '[04] Người nộp thuế' tờ khai lệ phí trước bạ). KHÔNG lấy bên chuyển nhượng (Bên A), người đứng tên trên Giấy chứng
     nhận cũ, công chứng viên, người làm chứng.
   - VỢ/CHỒNG (VoChong_*): người thứ hai mục '1.4 Tên' của Đơn = 'Và vợ là bà …' của Bên B. KHÔNG lấy vợ/chồng Bên A.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN ('Bằng giấy này chúng tôi ủy quyền cho:
     Ông …'), thường cũng là 'Người viết đơn' ký 'UQ'. Không có ủy quyền thì bỏ toàn bộ NguoiNop_*.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Nhân thân: CCCD → văn bản công chứng (hợp đồng, giấy ủy quyền: số, ngày cấp, nơi cấp, nơi thường trú) → Đơn → tờ
   khai. Văn bản công chứng chỉ ghi 'Sinh năm' → ngày sinh đầy đủ lấy ở tờ khai ('[05] Ngày, tháng, năm sinh',
   '[11.4]') nếu đúng người.
4. HỒ SƠ NHIỀU THỬA (nhiều Đơn / nhiều Giấy chứng nhận): điền theo thửa của Đơn ĐẦU TIÊN (thứ tự tệp); Giấy chứng nhận,
   số thửa, số tờ phải là của chính thửa đó. Các thửa còn lại ghi ở ThuaDat_ThuaKhac.
5. Mọi thuộc tính đi theo ĐÚNG người (khớp họ tên, số CCCD). Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm; 'Sinh năm: 1980' chỉ có năm → bỏ field (trừ khi tờ khai có ngày đủ).
7. Số CCCD bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG số đó ('do Bộ Công an cấp ngày 01/02/2026').
8. Địa chỉ trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; ưu tiên địa danh HIỆN HÀNH (văn bản công chứng
   mới, Đơn ghi 'tỉnh Lào Cai' thay 'tỉnh Yên Bái' cũ).
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
