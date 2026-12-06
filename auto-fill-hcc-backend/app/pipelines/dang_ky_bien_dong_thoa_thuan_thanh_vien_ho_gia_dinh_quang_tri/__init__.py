"""Pipeline Quảng Trị - Đăng ký biến động đối với trường hợp thay đổi quyền sử dụng đất, quyền sở hữu tài sản gắn liền với
đất theo thỏa thuận của các thành viên hộ gia đình hoặc của vợ và chồng; … xử lý tài sản thế chấp (1.013980) — iGate Quảng
Trị, Chi nhánh Văn phòng Đăng ký đất đai khu vực.

Thủ tục CẤP TỈNH: link kê khai DVCQG cùng key khai `provinceOnlyAgency` + `agencySoToggle` (lựa chọn "Phường/ Xã | Văn phòng
đất đai"). Bước 1 cùng template Form.io với các thủ tục đất đai Quảng Trị (file
Mapping_DangKyBienDong_ThoaThuanChiaTaiSanChungHoGiaDinh_DVC_QuangTri_KV6): người nộp, chủ hồ sơ = người sử
dụng đất đứng tên mục I Đơn Mẫu 18 (bên NHẬN quyền theo thỏa thuận / bản án / xử lý thế chấp), nội dung yêu cầu = nguyên văn
mục "II. Nội dung biến động", khối vợ/chồng + thửa đất (địa chỉ thửa nguyên văn Giấy chứng nhận).

``attach``: bảng thành phần hồ sơ ĐỔI THEO "trường hợp giải quyết" chọn ở hộp thoại (quy trình 19-ĐĐ-TC.CN-VPĐKĐĐ xử lý tài
sản thế chấp chỉ hiện MỘT dòng "(3) Một trong các văn bản sau: …") nên planner dò dòng theo bảng thật extension gửi lên
(``attachmentContext.components``): văn bản căn cứ biến động → dòng căn cứ của quy trình; Đơn, Giấy chứng nhận, bản vẽ,
mảnh trích đo, văn bản đại diện → dòng riêng nếu cổng có, không thì "+ Thêm giấy tờ" như các giấy kèm theo (văn bản cam kết,
tờ khai thuế, căn cước, giấy khai sinh).
"""
