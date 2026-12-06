"""Pipeline Quảng Trị - Đăng ký, cấp Giấy chứng nhận đối với thửa đất có diện tích tăng thêm do thay đổi ranh giới so với
Giấy chứng nhận đã cấp (1.012781) — iGate Quảng Trị, Chi nhánh Văn phòng Đăng ký đất đai khu vực (quy trình
08-ĐĐ-TC.CN-VPĐKĐĐ).

Thủ tục CẤP TỈNH: link kê khai DVCQG cùng key khai `provinceOnlyAgency` + `agencySoToggle` (lựa chọn "Phường/ Xã | Văn phòng
đất đai"). Bước 1 cùng template Form.io với các thủ tục đất đai Quảng Trị (file
Mapping_DangKyBienDong_TangDienTich_NhanCQ_MotPhanThua_NhamDacDat_DVC_QuangTri_KV6): người nộp, chủ hồ sơ = người sử dụng
đất đứng tên Đơn Mẫu 18 (bên NHẬN chuyển quyền), nội dung yêu cầu = nguyên văn mục "2. Nội dung biến động", khối vợ/chồng +
thửa đất GỐC (số tờ / số thửa theo Giấy chứng nhận đã cấp, địa chỉ thửa theo địa danh mới của Mảnh trích đo). ``attach``
đính bảng 8 dòng (cổng hiện chung thành phần của hai trường hợp): a) nhận chuyển quyền một phần thửa → Mảnh trích đo dòng
1, Đơn dòng 2, hợp đồng dòng 3, văn bản đại diện dòng 4, Giấy chứng nhận dòng 8; b) phần diện tích tăng thêm chưa cấp Giấy
chứng nhận → văn bản đại diện dòng 5, Giấy chứng nhận dòng 6, giấy tờ chứng minh dòng 7.
"""
