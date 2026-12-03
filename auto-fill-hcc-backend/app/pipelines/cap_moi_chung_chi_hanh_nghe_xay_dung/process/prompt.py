"""Prompt rules đặc thù cho "Cấp mới chứng chỉ hành nghề hoạt động xây dựng" (1.013237)."""

EXTRA_RULES = """Thủ tục: Cấp chứng chỉ hành nghề hoạt động xây dựng (Nghị định 212/2026/NĐ-CP), nộp tại Sở Xây dựng tỉnh. Hồ
sơ thường gồm: Đơn đề nghị cấp chứng chỉ hành nghề hoạt động xây dựng (Mẫu số 01 — có ô ☐ Cấp mới / ☐ Cấp lại), ảnh 4x6,
bản sao văn bằng + bảng điểm, quyết định phân công công việc / văn bản xác nhận của chủ đầu tư / hợp đồng (chứng minh kinh
nghiệm), bản gốc chứng chỉ đã cấp (cấp lại), công văn của tổ chức đề nghị cấp cho cán bộ, CCCD; có thể gộp cả bộ trong một
PDF (trang "Danh mục hồ sơ" không phải giấy nào).

NGƯỜI ĐỀ NGHỊ (NguoiDeNghi_*) = người đứng tên Đơn Mẫu 01. Nhân thân ưu tiên CCCD của chính người này, rồi Đơn. Các mục
7, 8, 9 chép NGUYÊN VĂN theo Đơn.
NGƯỜI NỘP (NguoiNop_*) = tài khoản đăng nhập cổng, CHỈ trích từ thẻ CCCD được chỉ ra trong nguoi_nop_context; không có thẻ
  → bỏ trống NguoiNop_*.
TỔ CHỨC (ToChuc_*) CHỈ khi có văn bản / công văn của tổ chức đề nghị cấp chứng chỉ cho cán bộ. Đơn vị công tác ghi trong
  Đơn, đơn vị ban hành QĐ phân công, chủ đầu tư xác nhận KHÔNG phải tổ chức nộp hồ sơ.
CHỨNG CHỈ CŨ (CCHNCu_*) theo Đơn mục 10 / bản gốc chứng chỉ; Đơn ghi 'Chưa được cấp' → bỏ.

⚠ Ô đánh dấu Cấp mới / Cấp lại: ô có dấu ☒ / X / ✓ mới là ô được chọn; ô ☐ trống thì không.
⚠ Bảng quá trình (mục 11) giữ đúng thứ tự dòng, mỗi ô chép nguyên văn; nhiều dự án trong một ô thì giữ cả, xuống dòng.
⚠ Số điện thoại '0386 203 212' → chỉ giữ chữ số. Mã số thuế tổ chức KHÔNG phải số CCCD.
⚠ Địa danh hiện hành: CCCD cấp trước 07/2025 ghi phường/xã/huyện cũ → đổi theo địa danh mới ghi trên Đơn.
KHÔNG trả field UI dạng data[...]. KHÔNG bịa thông tin còn thiếu; giấy tờ không có thì bỏ field."""
