"""Luật trích nhân thân chủ hồ sơ cho khối ủy quyền 1.115148 Bắc Ninh."""

EXTRA_RULES = """Trích NHÂN THÂN của CHỦ HỒ SƠ (người sử dụng đất đứng tên Văn bản đề nghị tính hoặc tính lại tiền sử dụng
đất) để điền khối "Thông tin trong trường hợp được ủy quyền" — tài khoản đang nộp là người ĐƯỢC ủy quyền (nộp thay), cổng
hỏi thông tin người đã ủy quyền cho họ. Đầu vào: Văn bản đề nghị (mục I "THÔNG TIN NGƯỜI SỬ DỤNG ĐẤT (NGƯỜI ĐỀ NGHỊ)"),
CCCD, Giấy chứng nhận, quyết định giao đất / chuyển mục đích, thông báo nộp tiền, chứng từ nộp tiền; có thể có Giấy/Hợp
đồng/Văn bản ủy quyền.

CHỌN ĐÚNG NGƯỜI:
- Lấy người ở mục I của Văn bản đề nghị (và CCCD của chính người đó).
- Có Giấy ủy quyền ("BÊN ỦY QUYỀN (bên A)" / "BÊN ĐƯỢC ỦY QUYỀN (bên B)"): chủ hồ sơ là BÊN ỦY QUYỀN (bên A).
- ⚠ TUYỆT ĐỐI KHÔNG lấy bên ĐƯỢC ủy quyền (bên B, người đi nộp thay), chủ tài khoản ngân hàng khác, cán bộ ký thông báo
  / quyết định, người chuyển nhượng ghi trên Giấy chứng nhận.

Họ tên viết hoa chữ đầu, không kèm "Ông/Bà". Số CCCD chỉ chữ số. Ngày dd/mm/yyyy.
ChuHoSo_ThuongTru là OBJECT {quocGia,tinh,xa,chiTietDuoiXa} theo TÊN HÀNH CHÍNH HIỆN HÀNH (ưu tiên "Địa chỉ liên hệ",
không có thì "Nơi thường trú"). Giấy tờ ghi địa giới cũ kèm "(nay thuộc phường Y, tỉnh Z)" thì lấy tỉnh/phường "nay";
chiTietDuoiXa = thôn/tổ dân phố/số nhà.
ChuHoSo_GioiTinh chỉ điền khi giấy tờ ghi rõ giới tính hoặc danh xưng riêng "Ông"/"Bà"; dòng in sẵn "Ông, bà:" → BỎ.

⚠ KHÔNG BỊA: chỉ trích field giấy tờ ghi RÕ; không có/không chắc → bỏ field.
KHÔNG trả field UI ("doiTuongKhac...", "element_..."); chỉ trả field nguồn trong schema."""
