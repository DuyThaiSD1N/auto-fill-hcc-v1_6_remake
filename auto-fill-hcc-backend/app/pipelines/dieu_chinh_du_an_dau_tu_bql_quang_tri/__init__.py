"""Pipeline Quảng Trị - Thủ tục điều chỉnh dự án đầu tư thuộc thẩm quyền chấp thuận chủ trương đầu tư của Ban Quản lý
(1.009759) — cổng iGate Quảng Trị, nộp tại Ban quản lý khu kinh tế tỉnh.

Link kê khai DVCQG cùng key khai `provinceOnlyAgency` + `selectSo` (tích "Sở", để trống ô "Chọn Sở", Đồng ý rồi bấm thẻ
"Nộp trực tuyến" của Ban quản lý khu kinh tế — `submitCardIncludes`). Bước 1 cùng template Form.io với 1.009645 (file
Mapping_DieuChinhDuAnDauTu_TH1_DieuChinhChung_NhamDacDat_DVC_QuangTri_BQLKKT): người nộp, chủ hồ sơ = nhà đầu tư ĐỀ NGHỊ
điều chỉnh đứng tên Văn bản đề nghị (Mẫu I.1.8 và các biến thể a–h, I.1.6, I.1.7 — 9 trường hợp), trích yếu = "Đề nghị điều
chỉnh Dự án <tên> (mã số dự án …) theo <quyết định chấp thuận …>: <nội dung điều chỉnh>. Nhà đầu tư: <tên>.".

``attach``: bảng thành phần hồ sơ ĐỔI THEO trường hợp (quy trình) chọn khi nộp — Trường hợp 1 điều chỉnh chung có 5 dòng
(giải trình, quyết định của nhà đầu tư tổ chức, Văn bản đề nghị, báo cáo tình hình, hợp đồng BCC), các trường hợp chuyển
nhượng, tổ chức lại, góp vốn, BCC, bản án, chậm bàn giao đất có bảng khác. Planner đọc bảng thật extension gửi lên
(``attachmentContext.components``), xếp vai từng dòng theo chữ rồi đính giấy vào dòng cùng vai; giấy không có dòng riêng đính
chung dòng Văn bản đề nghị (ảnh ánh xạ Trường hợp 1: xác nhận giao dịch bảo đảm, bản sao Quyết định chủ trương + căn cước);
bìa – danh mục hồ sơ cũng đính chung dòng đó kèm cảnh báo (không bỏ tệp người dân đưa).
"""
