"""Prompt rules đặc thù cho "Cấp Giấy phép kinh doanh vận tải bằng xe ô tô, bằng xe bốn bánh có gắn động cơ" (1.000703)."""

EXTRA_RULES = """Thủ tục: Cấp Giấy phép kinh doanh vận tải bằng xe ô tô (Nghị định 158/2024/NĐ-CP, sửa đổi bởi Nghị định
218/2026/NĐ-CP), nộp tại Sở Xây dựng tỉnh. Hồ sơ thường gồm: Giấy đề nghị cấp Giấy phép kinh doanh vận tải (mẫu Phụ lục I
hoặc mẫu tự soạn của hộ kinh doanh — hai bản cùng nội dung có thể cùng có), Quyết định thành lập và quy định chức năng,
nhiệm vụ Bộ phận quản lý an toàn giao thông, Quyết định giao nhiệm vụ người trực tiếp điều hành vận tải, văn bằng /
chứng chỉ của người điều hành, có thể có GCN đăng ký doanh nghiệp / hộ kinh doanh, CCCD; có thể gộp cả bộ trong một PDF
(trang bìa "Danh mục thành phần hồ sơ" không phải giấy nào).

ĐƠN VỊ (DonVi_*, GCNDK_*) = đơn vị kinh doanh vận tải đứng tên Giấy đề nghị — nguồn chuẩn là Giấy đề nghị.
NGƯỜI ĐẠI DIỆN (DaiDien_*) = người đại diện theo pháp luật ký Giấy đề nghị (chủ hộ / giám đốc). Nhân thân lấy CCCD của
  CHÍNH người này trước, rồi Giấy đề nghị, rồi QĐ giao nhiệm vụ (khi người điều hành cũng là người đại diện).
NGƯỜI ĐIỀU HÀNH (DieuHanh) = người được giao trực tiếp điều hành hoạt động vận tải (Giấy đề nghị mục 'Người điều hành',
  QĐ giao nhiệm vụ Điều 1). Thành viên Bộ phận quản lý an toàn giao thông KHÔNG phải người điều hành.
NGƯỜI NỘP (NguoiNop_*) = tài khoản đăng nhập cổng, CHỈ trích từ thẻ CCCD được chỉ ra trong nguoi_nop_context; không có thẻ
  → bỏ trống NguoiNop_*.

⚠ Giấy đề nghị chỉ ghi 'năm sinh' → ngày sinh đầy đủ lấy ở CCCD hoặc QĐ giao nhiệm vụ ('Sinh ngày: 15/03/1985').
⚠ Số điện thoại '0912 345 678' → chỉ giữ chữ số. Mã số hộ kinh doanh / mã số thuế KHÔNG phải số CCCD.
⚠ Địa danh hiện hành: CCCD cấp trước 07/2025 ghi phường/xã/huyện cũ → đổi theo địa danh mới ghi trên Giấy đề nghị.
KHÔNG trả field UI dạng data[...]. KHÔNG bịa thông tin còn thiếu (nơi đỗ xe, email…); giấy tờ không có thì bỏ field."""
