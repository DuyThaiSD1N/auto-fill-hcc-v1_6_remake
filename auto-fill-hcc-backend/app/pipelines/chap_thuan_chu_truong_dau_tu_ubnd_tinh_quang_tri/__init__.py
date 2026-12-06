"""Pipeline Quảng Trị - Thủ tục chấp thuận chủ trương đầu tư thuộc thẩm quyền của Chủ tịch Uỷ ban nhân dân cấp tỉnh
(1.009645) — cổng iGate Quảng Trị, nộp tại Sở Tài chính.

Link kê khai DVCQG cùng key khai `provinceOnlyAgency` + `selectSo` (tích "Sở", ô thứ hai Sở Tài chính). Bước 1 cùng template
Form.io với các thủ tục Quảng Trị nhưng KHÔNG có khối eform thửa đất (file
Mapping_ChapThuanChuTruongDauTu_NDTDeXuat_NhamDacDat_DVC_QuangTri_STC): người nộp, chủ hồ sơ = NHÀ ĐẦU TƯ đề xuất dự án
(Văn bản đề nghị Mẫu I.1.1), trích yếu = "Đề nghị chấp thuận chủ trương đầu tư [đồng thời chấp thuận nhà đầu tư] dự án
<tên dự án> tại <địa điểm>". ``attach`` đính bảng 8 dòng cổng tick sẵn (ảnh ánh xạ của người dùng): Đề xuất dự án + giải
trình công nghệ → dòng 1, năng lực tài chính → dòng 2, giấy tờ quyền sử dụng đất / văn bản về dự án → dòng 3, Tờ trình
(hồ sơ cơ quan nhà nước lập) → dòng 7, Văn bản đề nghị + CCCD → dòng 8; dòng không có giấy bỏ tick.
"""
