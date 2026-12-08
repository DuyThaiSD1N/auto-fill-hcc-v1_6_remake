"""Luật prompt riêng cho thủ tục 1.115586 — Thu hồi GCN cấp lần đầu không đúng quy định và cấp lại — Lai Châu."""

EXTRA_RULES = """Hồ sơ là ĐỀ NGHỊ THU HỒI Giấy chứng nhận quyền sử dụng đất đã cấp LẦN ĐẦU không đúng quy định (do chính người sử dụng đất phát hiện) để cấp lại. Đầu vào thường gồm: bản scan Giấy chứng nhận đã cấp (2 trang: bìa + mục I, IV / mục II thửa đất + III sơ đồ, có khi in ngược chiều); MỘT tệp kiến nghị chung nhiều trang: Đơn đề nghị tự viết ("ĐƠN ĐỀ NGHỊ", "V/v thu hồi giấy chứng nhận quyền sử dụng đất", "Kính gửi UBND phường ...", "Tên tôi là ... – Căn cước CD số ...", "Cư trú tại ..."), giấy chứng minh (vd Bảng tổng hợp áp giá đền bù), Giấy ủy quyền (I/ Bên ủy quyền, II/ Bên được ủy quyền, chữ viết tay), Lời chứng chứng thực chữ ký; có thể có thẻ CCCD.

AI LÀ CHỦ HỒ SƠ: người viết Đơn đề nghị = Bên ủy quyền (mục I) của Giấy ủy quyền = người được chứng thực chữ ký. Bên được ủy quyền (mục II) chỉ là người đi nộp → CHỈ vào Uq_BenDuocUyQuyen, không vào Uq_HoTen / Cccd_*. Thẻ CCCD: Cccd_* chỉ đọc từ thẻ của CHỦ HỒ SƠ; hồ sơ chỉ có thẻ của người khác thì bỏ hết Cccd_*.

SỐ / NGÀY:
- Số CCCD 12 chữ số. Đơn viết tay hay lệch một chữ số so với Giấy ủy quyền / Lời chứng thực — trả NGUYÊN số ghi trên TỪNG giấy vào đúng field của giấy đó (Don_SoGiayTo, Uq_SoCccd, ChungThuc_SoCccd), KHÔNG tự sửa cho khớp.
- KHÔNG nhầm số CCCD với số phát hành Giấy chứng nhận ("BQ 185313"), số vào sổ cấp GCN ("CH00132"), số chứng thực ("2264"), số thửa, số tờ bản đồ, diện tích, mã vạch.
- Giấy chứng nhận chỉ ghi "năm sinh" và "Số CMND" CŨ (9 số) — KHÔNG dùng cho ngày sinh hay số giấy tờ.
- Giấy ủy quyền viết tay "Năm sinh: 01/01/1963" → Uq_NgaySinh "01/01/1963"; ngày dạng "09/08/2021" giữ dd/mm/yyyy.

ĐỊA CHỈ: Don_DiaChi lấy dòng "Cư trú tại" của Đơn (kê khai theo đơn vị hành chính mới, vd "Bản Tả Làn Than, phường Tân Phong, tỉnh Lai Châu"). TUYỆT ĐỐI KHÔNG lấy địa chỉ thửa đất (mục II Giấy chứng nhận, "tại Tổ dân phố ..." trong Giấy ủy quyền), địa chỉ thường trú cũ in trên Giấy chứng nhận ("thị xã Lai Châu"), hay nơi nhận đơn ("Kính gửi").

GHI CHÚ TỆP KIẾN NGHỊ: TepKienNghi_CacGiay chỉ mô tả tệp CHỨA Đơn đề nghị và chỉ khi tệp đó có từ hai giấy trở lên; số trang theo mốc "Trang i/N" của chính tệp đó. Không mô tả tệp Giấy chứng nhận hay tệp CCCD. Không bịa ngày / số không có trên giấy.

KHÔNG trả field UI như CongDan_tenCongDan, HoSoOnline_ghiChu. Không trả thông tin thửa đất (số thửa, tờ bản đồ, diện tích, mục đích) — form không có ô cho chúng. Không chắc thì bỏ field."""
