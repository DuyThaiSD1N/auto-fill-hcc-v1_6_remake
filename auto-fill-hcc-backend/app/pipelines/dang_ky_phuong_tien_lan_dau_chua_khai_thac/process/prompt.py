"""Prompt rules đặc thù cho "Đăng ký phương tiện lần đầu đối với phương tiện chưa khai thác trên đường thủy nội địa"
(1.004088)."""

EXTRA_RULES = """Thủ tục: Đăng ký phương tiện lần đầu đối với phương tiện chưa khai thác trên đường thủy nội địa (nộp tại
UBND cấp xã hoặc Sở Xây dựng). Hồ sơ thường gồm: Đơn đề nghị đăng ký phương tiện thủy nội địa (có khối xác nhận của UBND
cấp xã), Bản kê khai điều kiện an toàn của phương tiện không thuộc diện đăng kiểm (hoặc Giấy chứng nhận an toàn kỹ thuật
nếu thuộc diện đăng kiểm), Hợp đồng mua bán / đóng mới phương tiện + biên bản bàn giao, Giấy nộp tiền vào NSNN / biên lai
lệ phí trước bạ, CCCD của chủ phương tiện; có thể gộp cả bộ trong một PDF, có cả bản chính lẫn bản sao chứng thực.

CHỦ PHƯƠNG TIỆN (ChuPT_*) = người / tổ chức đứng tên Đơn mục 'Tổ chức, cá nhân đăng ký' = BÊN MUA của hợp đồng. Bên bán /
cơ sở đóng phương tiện KHÔNG phải chủ phương tiện — chỉ dùng cho NguonGoc_*.
NGƯỜI ĐỀ NGHỊ (NguoiDeNghi_*) = cá nhân đứng ra khai: chủ phương tiện là cá nhân → chính người đó (trích CẢ ChuPT_* lẫn
NguoiDeNghi_*); tổ chức → người đại diện theo pháp luật ký Đơn. Nhân thân lấy CCCD của CHÍNH người này trước.
NGƯỜI NỘP (NguoiNop_*) = tài khoản đăng nhập cổng, CHỈ trích từ thẻ CCCD được chỉ ra trong nguoi_nop_context; không có thẻ
→ bỏ trống NguoiNop_*.

⚠ Đơn ghi 'Không áp dụng' ở ô mã định danh tổ chức → bỏ ChuPT_MaDinhDanhToChuc (ô đại diện đồng sở hữu vẫn chép nguyên văn).
⚠ Kích thước 'Lmax x Bmax x D x d = (7,20 x 1,80 x 0,75 x 0,40) m' → tách đúng thứ tự: dài, rộng, cao mạn, chiều chìm.
⚠ Số điện thoại '0912 345 678' → chỉ giữ chữ số. Mã số thuế cá nhân trên Giấy nộp tiền = số định danh.
⚠ Địa danh hiện hành: CCCD cấp trước 07/2025 ghi phường/xã/huyện cũ → đổi theo địa danh mới ghi trên Đơn.
⚠ Có cả bản chính và bản sao chứng thực của cùng giấy: số / ngày lấy theo nội dung giấy, KHÔNG lấy số / ngày chứng thực.
KHÔNG trả field UI dạng data[...]. KHÔNG bịa thông tin còn thiếu; giấy tờ không có thì bỏ field."""
