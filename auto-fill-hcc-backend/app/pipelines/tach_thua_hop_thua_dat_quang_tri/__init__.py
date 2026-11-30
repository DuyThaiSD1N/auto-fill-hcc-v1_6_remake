"""Pipeline Quảng Trị - Tách thửa hoặc hợp thửa đất (1.012784) — iGate Quảng Trị, Chi nhánh Văn phòng Đăng ký đất đai
khu vực (DVCQG chỉ chọn Tỉnh).

Bước 1 cùng template Form.io với các thủ tục đất đai Quảng Trị (file Mapping_TachThua, sheet "Tách thửa - Mapping"): chủ
hồ sơ = người sử dụng đất ở mục 1.1 Đơn đề nghị tách thửa đất, hợp thửa đất (Mẫu số 21), vợ/chồng = người cùng đứng tên,
thửa đất gốc theo mục 2.1 (số tờ hiện tại, "141 (31 cũ)" → 141), nội dung yêu cầu ghép từ mục 2.1 + 3 + 5 của Đơn.
``attach`` đính bảng 4 dòng: Đơn Mẫu 21 → dòng 1, Giấy chứng nhận → dòng 2, văn bản của cơ quan có thẩm quyền → dòng 3
(không có thì bỏ tích), Bản vẽ tách thửa Mẫu 22 → dòng 4; CCCD / Đơn đề nghị và cam kết / ủy quyền → "+ Thêm giấy tờ".
Form khác bản Ninh Bình cùng mã (cổng Ninh Bình cấp xã, không có ownerFullname/noidungyeucaugiaiquyet).
"""
