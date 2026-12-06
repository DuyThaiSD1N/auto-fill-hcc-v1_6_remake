"""Pipeline Quảng Trị - Đăng ký tách thửa, hợp thửa đất đồng thời với chuyển quyền sử dụng đất, quyền sở hữu tài sản gắn liền
với đất cho cá nhân (1.014365) — iGate Quảng Trị, Chi nhánh Văn phòng Đăng ký đất đai khu vực (quy trình
26-ĐĐ-TC.CN-VPĐKĐĐ).

Thủ tục CẤP TỈNH: link kê khai DVCQG cùng key khai `provinceOnlyAgency` + `agencySoToggle` (lựa chọn "Phường/ Xã | Văn phòng
đất đai"). Bước 1 cùng template Form.io với các thủ tục đất đai Quảng Trị (file
Mapping_TachThua_ChuyenQuyen_NhamDacDat_DVC_QuangTri_KV6): người nộp, chủ hồ sơ = người sử dụng đất đề nghị tách thửa (mục
1 Đơn Mẫu 21, bên chuyển quyền) — KHÔNG phải người đứng tên Đơn Mẫu 18 (bên nhận); trích yếu ghép Đơn Mẫu 21 mục 2.1 + bên
nhận + hợp đồng chuyển quyền; khối vợ/chồng + thửa đất GỐC (địa chỉ thửa theo địa danh mới). ``attach`` đính bảng 12 dòng
(ảnh ánh xạ của người dùng): Đơn Mẫu 21 → 1, Bản vẽ Mẫu 22 → 2, Đơn Mẫu 18 → 3, Giấy chứng nhận → 4, hợp đồng chuyển quyền
→ 6, các văn bản "nếu có" → 5, 7–12; dòng không có giấy bỏ tick; bảng kê thành phần hồ sơ không đính.
"""
