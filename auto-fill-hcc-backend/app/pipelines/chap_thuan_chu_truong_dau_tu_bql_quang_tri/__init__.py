"""Pipeline Quảng Trị - Thủ tục chấp thuận chủ trương đầu tư thuộc thẩm quyền của Ban quản lý khu công nghiệp, khu chế xuất,
khu công nghệ cao, khu kinh tế (1.009748) — cổng iGate Quảng Trị, Ban quản lý khu kinh tế (quy trình 11/KKT).

Link kê khai DVCQG cùng key khai `provinceOnlyAgency` + `selectSo` (tích "Sở", để trống ô "Chọn Sở", bấm thẻ "Nộp trực
tuyến" của Ban quản lý khu kinh tế — `submitCardIncludes`). Trên trang điền (DOM) tên thủ tục là "Thủ tục chấp thuận chủ
trương đầu tư của Ban Quản lý quy định tại khoản 7 Điều 33 Nghị định số 31/2021/NĐ-CP".

``process`` (file Mapping_ChapThuanChuTruongDauTu_BQLKKT_NhamDacDat_DVC_QuangTri): Form.io bước 1 cùng bộ ô với 1.009645;
người nộp, chủ hồ sơ = NHÀ ĐẦU TƯ đứng tên Văn bản đề nghị Mẫu I.1.1 (hồ sơ cơ quan nhà nước lập: cơ quan trình); họ tên giữ
IN HOA như giấy; trích yếu = "Đề nghị chấp thuận chủ trương đầu tư [đồng thời chấp thuận nhà đầu tư] dự án <tên> tại <địa
điểm> – Nhà đầu tư: <tên> – Tổng vốn đầu tư <số> đồng.".

``attach``: bảng 10 dòng cổng tick sẵn (ảnh ánh xạ): giải trình công nghệ → dòng 1, Văn bản đề nghị + bìa – danh mục → dòng
5, bản kê + Giấy chứng nhận → dòng 6, năng lực tài chính → dòng 7, văn bản của UBND → dòng 8, căn cước → dòng 9, Đề xuất Mẫu
I.1.3 → dòng 10; hồ sơ cơ quan nhà nước lập: Đề xuất Mẫu I.1.2 → dòng 2, Tờ trình + giải trình công nghệ → dòng 3; dòng
không có giấy bỏ tick. Planner đọc bảng thật của cổng, xếp vai từng dòng theo chữ.
"""
