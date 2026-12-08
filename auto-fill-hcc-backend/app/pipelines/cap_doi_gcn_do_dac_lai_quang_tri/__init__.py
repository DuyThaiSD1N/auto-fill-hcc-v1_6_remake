"""Pipeline Quảng Trị - Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất (1.117058) —
trường hợp cấp đổi do thay đổi kích thước cạnh, diện tích, số hiệu thửa đất do đo đạc lập bản đồ địa chính / trích đo
địa chính mà ranh giới thửa đất không thay đổi. iGate Quảng Trị, Chi nhánh Văn phòng Đăng ký đất đai khu vực (quy trình
05-ĐĐ-TC.CN-VPĐKĐĐ, QĐ 4231/QĐ-UBND ngày 05/10/2026), thủ tục CẤP TỈNH: link kê khai DVCQG cùng key khai
`provinceOnlyAgency` + `agencySoToggle`.

Khác bản 1.012783 cùng tên (Đơn Mẫu 18, bảng 3 dòng, có khối eform vợ/chồng + thửa đất): file
Mapping_CapDoiGCN_DoDacLai_Mau16_NhamDacDat_DVC_QuangTri_KV6 — bước 1 chỉ có người nộp, chủ hồ sơ, nội dung giải quyết
(KHÔNG có ô số tờ / số thửa / địa chỉ thửa đất / vợ chồng); nguồn là Đơn đăng ký biến động Mẫu số 16 (QĐ 59/2026/QĐ-UBND)
+ Bảng 16a. ``attach`` đính bảng 2 dòng: Đơn Mẫu 16 → dòng 1, mảnh trích đo → dòng 2; bản gốc Giấy chứng nhận đã cấp
(cổng không có dòng) → "+ Thêm giấy tờ".
"""
