"""Pipeline Quảng Trị - Thủ tục chấp thuận điều chỉnh chủ trương đầu tư thuộc thẩm quyền của Chủ tịch Uỷ ban nhân dân cấp
tỉnh (1.009646) — cổng iGate Quảng Trị, nộp tại Ban quản lý khu kinh tế.

Người dùng gửi CÙNG file mapping (Mapping_DieuChinhDuAnDauTu_TH1_DieuChinhChung_NhamDacDat_DVC_QuangTri_BQLKKT), ảnh ánh xạ
đính kèm Trường hợp 1 và bộ hồ sơ mẫu 9 trường hợp với 1.009759, cùng cách chọn cơ quan (tích "Sở", để trống ô "Chọn Sở",
bấm thẻ Ban quản lý khu kinh tế). Theo yêu cầu người dùng (07/12/2026) đây là pipeline RIÊNG, không import từ 1.009759 — sửa
luật điền / đính kèm của thủ tục này thì sửa ở đây.

``process``: Form.io bước 1 cùng bộ ô với 1.009645; chủ hồ sơ = nhà đầu tư đề nghị điều chỉnh theo mẫu Văn bản đề nghị
(Mẫu I.1.8, biến thể a–h, I.1.6, I.1.7); trích yếu = "Đề nghị điều chỉnh Dự án <tên> (mã số dự án …) theo <quyết định chấp
thuận …>: <nội dung điều chỉnh>. Nhà đầu tư: <tên>.".

``attach``: bảng thành phần hồ sơ đổi theo trường hợp (Trường hợp 1: giải trình, quyết định của nhà đầu tư tổ chức, Văn
bản đề nghị, báo cáo tình hình, hợp đồng BCC); planner đọc bảng thật của cổng, xếp vai từng dòng theo chữ; giấy không có
dòng riêng (kể cả bìa – danh mục) đính chung dòng Văn bản đề nghị.
"""
