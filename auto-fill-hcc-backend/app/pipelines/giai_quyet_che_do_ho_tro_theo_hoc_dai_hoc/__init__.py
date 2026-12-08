"""Pipeline "Giải quyết chế độ hỗ trợ để theo học đến trình độ đại học tại các cơ sở giáo dục thuộc hệ thống giáo dục
quốc dân" (1.010821) — cổng Bộ Nội vụ, quy trình liên thông UBND xã → Sở Nội vụ.

Bước 1 gồm hai Form.io (Mapping_Kit_Phi_Hai_Ho_tro_hoc_DH_Bo_Noi_vu.xlsx): Form.io #1 cùng họ field với cấp trích lục hồ
sơ người có công (1.010828) — Phần I người nộp khoá họ tên / ngày sinh / CCCD theo tài khoản, Phần II chủ hồ sơ = người
làm đơn, "Ghi chú", bảng "Hồ sơ kèm theo gồm"; Form.io #2 là eForm Đơn Mẫu số 20 NĐ 131/2021 (người có công, người đề
nghị, hình thức nhận trợ cấp, bảng người được đề nghị hưởng chế độ ưu đãi giáo dục), ô trùng tên Phần I điền với
``occurrence`` 1. Hồ sơ thực tế hay là bộ miễn, giảm học phí NĐ 238/2025 (Đơn Phụ lục IV, Phiếu cung cấp thông tin, Giấy
xác nhận Phụ lục V…) không có người có công → mục người có công để trống + cảnh báo, người đề nghị và bảng lấy theo người
học. Hỗ trợ "Lấy người nộp theo tờ khai" (options.submitterMode). ``attach`` đính 2 dòng attp-row: Đơn + Phiếu cung cấp
thông tin → dòng 1, Giấy xác nhận của cơ sở giáo dục và mọi giấy còn lại → dòng 2.
"""
