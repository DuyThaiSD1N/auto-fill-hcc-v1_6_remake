"""Pipeline "Cấp giấy xác nhận thân nhân của người có công" (1.010833) — cổng Bộ Nội vụ, cấp UBND xã.

Form.io cùng họ field với cấp trích lục hồ sơ người có công (1.010828): Phần I người nộp khoá họ tên / ngày sinh / CCCD
theo tài khoản, Phần II chủ hồ sơ = thân nhân đề nghị xác nhận (mục 1 Giấy xác nhận Mẫu số 03), "Ghi chú", bảng "Hồ sơ
kèm theo gồm". Hỗ trợ cài đặt "Lấy người nộp theo tờ khai" (options.submitterMode). ``attach`` đính 3 dòng attp-row:
giấy chứng nhận người có công + CCCD → dòng 1, Giấy xác nhận Mẫu 03 → dòng 2 (và dòng 3 Đơn đề nghị khi hồ sơ không có
đơn riêng).
"""
