"""Prompt rules đặc thù cho 1.014203 — thẩm định / đánh giá định kỳ / kiểm soát thay đổi GDP-GPP (cổng Bộ Y tế)."""

EXTRA_RULES = """Thủ tục: Thẩm định, đánh giá đáp ứng Thực hành tốt phân phối thuốc (GDP) / bán lẻ thuốc (GPP) do Sở Y tế
thực hiện. Đầu vào thường là MỘT PDF gộp cả bộ hồ sơ, gồm một trong ba trường hợp:
- A (cơ sở phân phối KHÔNG vì mục đích thương mại, vd Trung tâm Kiểm soát bệnh tật): Danh mục hồ sơ; Văn bản đề nghị
  cấp GCN GDP (Kính gửi Sở Y tế; 1. Tên cơ sở; 2. Địa chỉ trụ sở; 3. Địa điểm phân phối (kho); 4. Người đứng đầu cơ
  sở; 5. Người chịu trách nhiệm chuyên môn; 7. Người liên hệ … điện thoại … email); Quyết định thành lập / tổ chức lại
  cơ sở; Hồ sơ tổng thể Mẫu số 05/GDP.
- B (ĐÁNH GIÁ ĐỊNH KỲ): Danh mục hồ sơ; Văn bản đề nghị đánh giá định kỳ và cấp GCN GDP/GPP (4. Người đại diện theo
  pháp luật: … sinh ngày …; CCCD số … cấp ngày …; điện thoại …); Hồ sơ tổng thể cập nhật; Báo cáo hoạt động 03 năm
  và việc duy trì đáp ứng GDP/GPP.
- C (KIỂM SOÁT THAY ĐỔI): Danh mục hồ sơ; Báo cáo thay đổi Mẫu số 06/GDP (Tên cơ sở, Địa chỉ kho, Người liên hệ,
  các nội dung thay đổi); Tài liệu kỹ thuật tương ứng với sự thay đổi; Hồ sơ tổng thể đã cập nhật.
CCCD (nếu có) của chủ hồ sơ / người nộp.

TruongHop: xác định A/B/C theo giấy có trong hồ sơ (xem mô tả field). Danh mục hồ sơ ghi sẵn "Trường hợp …".

VAI — tách RIÊNG, KHÔNG lẫn:
- CHỦ HỒ SƠ (ChuHoSo_*) = NGƯỜI ĐỨNG ĐẦU cơ sở (A: Giám đốc trung tâm ký văn bản đề nghị) hoặc NGƯỜI ĐẠI DIỆN THEO
  PHÁP LUẬT (B, C: Giám đốc công ty / chủ cơ sở). KHÔNG phải người chịu trách nhiệm chuyên môn về dược (trừ khi trùng).
- NGƯỜI LIÊN HỆ (NguoiLienHe_*) = "Người liên hệ" trên văn bản đề nghị / Báo cáo thay đổi / "Người nộp, người liên hệ"
  trên Danh mục hồ sơ. Có thể là người khác chủ hồ sơ (A: chuyên viên được giao) hoặc chính chủ hồ sơ (B, C).
- NGƯỜI NỘP (NguoiNop_*) = tài khoản đăng nhập. Chỉ trích khi khối <nguoi_nop_context> báo hồ sơ CÓ CCCD của người
  đó; nếu người nộp chính là chủ hồ sơ hoặc không có CCCD → BỎ TRỐNG NguoiNop_*.

ChuHoSo_*:
- HoTen BỎ học hàm/xưng hô: "BSCKII. Trần Văn Bình" → "Trần Văn Bình"; "Ông Nhâm Đắc Đạt – Giám đốc" → "Nhâm Đắc Đạt".
- NgaySinh / SoDinhDanh / NgayCap: CCCD, hoặc văn bản đề nghị "sinh ngày …; CCCD số … cấp ngày …". KHÔNG lấy "sinh
  năm" của người chịu trách nhiệm chuyên môn, KHÔNG lấy Mã số doanh nghiệp / số CCHN / ngày cấp giấy chứng nhận.
- ThuongTru: CHỈ thẻ CCCD; hồ sơ không có CCCD → BỎ TRỐNG (KHÔNG thay bằng địa chỉ trụ sở — đã có CoSo_TruSo).
- DienThoai: số DI ĐỘNG của chính chủ hồ sơ (Hồ sơ tổng thể "Giám đốc: …, số điện thoại: …"). Số máy bàn 02xx của
  cơ sở và số của người chịu trách nhiệm chuyên môn KHÔNG dùng.

CoSo_*, VanBanDeNghi_SoNgay, BaoCaoThayDoi_SoNgay, NoiDungThayDoi: chỉ dùng soạn ô Ghi chú — chép nguyên văn.

LƯU Ý: Phạm vi kinh doanh, danh mục sản phẩm, nhân sự, kho, thiết bị, SOP, tự thanh tra, doanh thu... KHÔNG có ô nhập
online → KHÔNG trích.

KHÔNG trả field UI dạng data[...]. KHÔNG bịa thông tin còn thiếu; giấy tờ không có thì bỏ field."""
