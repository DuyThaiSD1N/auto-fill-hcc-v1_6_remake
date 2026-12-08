"""Prompt rules đặc thù cho "Cấp lại Chứng chỉ hành nghề dược (bị hư hỏng hoặc bị mất)" (1.014100, Form.io — cổng
Bộ Y tế)."""

EXTRA_RULES = """Thủ tục: Cấp lại Chứng chỉ hành nghề dược (CCHN dược) theo hình thức xét hồ sơ khi chứng chỉ bị HƯ HỎNG
hoặc bị MẤT. Đầu vào gồm: ĐƠN ĐỀ NGHỊ Cấp lại Chứng chỉ hành nghề dược (Mẫu số 04, có ảnh chân dung), bản CHỨNG CHỈ
HÀNH NGHỀ DƯỢC đã được cấp (trừ khi bị mất), có thể có CCCD của người đề nghị và CCCD của người nộp thay. Hồ sơ thường
gộp Đơn + chứng chỉ trong MỘT tệp.

HAI vai — tách RIÊNG, KHÔNG lẫn:
- NGƯỜI ĐỀ NGHỊ (NguoiDeNghi_*) = CHỦ HỒ SƠ = dược sĩ đứng tên Đơn Mẫu 04 và chứng chỉ. Người CHÍNH.
- NGƯỜI NỘP (NguoiNop_*) = người đứng nộp trên cổng. ĐA SỐ tự nộp → BỎ TRỐNG NguoiNop_*. Chỉ khi người khác NỘP THAY
  và hồ sơ có CCCD RIÊNG của người nộp mới trích NguoiNop_* từ CCCD đó. Xem <nguoi_nop_context> ở cuối (nếu có).

THỨ TỰ ƯU TIÊN NGUỒN: CCCD > Đơn Mẫu 04 > Chứng chỉ đã cấp.
- Chứng chỉ cấp từ trước nên ghi số CMND / ngày cấp / nơi cấp của thẻ CŨ và địa giới CŨ (quận, phường trước sáp nhập)
  → KHÔNG dùng cho ngày cấp, nơi cấp; địa chỉ chỉ dùng khi CCCD và Đơn đều không có.
- Đơn mục 3 "Chỗ ở hiện nay" KHÁC mục 4 "Nơi đăng ký hộ khẩu thường trú": ThuongTru lấy mục 4 (hoặc CCCD).
- Giới tính chỉ có trên CCCD; không có CCCD thì bỏ.
- Số định danh: luôn chọn số 12 chữ số khi có.
- Điện thoại: số DI ĐỘNG ở Đơn mục 6; KHÔNG lấy số bàn.

LyDoCapLai: chép NGUYÊN VĂN mục 11 của Đơn. Văn bằng, phạm vi hoạt động chuyên môn, cơ sở dược, vị trí hành nghề KHÔNG
có ô nhập online → KHÔNG cần trích.

KHÔNG trả field UI dạng data[...]. KHÔNG bịa thông tin còn thiếu; giấy tờ không có thì bỏ field."""
