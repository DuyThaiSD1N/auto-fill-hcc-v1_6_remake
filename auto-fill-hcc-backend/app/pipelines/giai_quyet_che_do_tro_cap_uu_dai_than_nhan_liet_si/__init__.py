"""Pipeline "Giải quyết chế độ trợ cấp ưu đãi đối với thân nhân liệt sĩ" (1.010801) — cổng Bộ Nội vụ, cấp UBND xã.

Bước 1 gồm hai Form.io: Form.io #1 cùng họ field với cấp trích lục hồ sơ người có công (1.010828) — Phần I người nộp
khoá họ tên / ngày sinh / CCCD theo tài khoản, Phần II chủ hồ sơ = người khai Bản khai tình hình thân nhân liệt sĩ (Mẫu
số 05), "Ghi chú", bảng "Hồ sơ kèm theo gồm"; Form.io #2 là eForm Mẫu 05 (người khai, liệt sĩ, bảng thân nhân), ô người
khai TRÙNG tên với Phần I nên điền với ``occurrence`` 1. Hỗ trợ cài đặt "Lấy người nộp theo tờ khai"
(options.submitterMode). ``attach`` đính 3 dòng attp-row: Bản khai Mẫu 05 → dòng 1, bản sao chứng thực Bằng "Tổ quốc ghi
công" → dòng 2, văn bản đồng thuận / giấy khai sinh / giấy xác nhận của cơ sở giáo dục / giấy xác nhận khuyết tật / giấy
xác nhận thu nhập Mẫu 47 → dòng 3 (nhiều tệp chung một dòng).
"""
