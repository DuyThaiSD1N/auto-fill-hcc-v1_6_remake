"""Pipeline Quảng Trị - Thu hồi Giấy chứng nhận đã cấp lần đầu không đúng quy định của pháp luật đất đai do người sử dụng
đất phát hiện và cấp lại Giấy chứng nhận sau khi thu hồi (1.012818) — iGate Quảng Trị.

Đi từ link kê khai DVCQG (ke_khai_links cùng key) sang cổng tỉnh iGate Quảng Trị (UBND phường/xã). Bước 1 cùng template
Form.io với các thủ tục đất đai Quảng Trị (file Mapping_ThuHoiGCN): người nộp, chủ hồ sơ, nội dung yêu cầu = đoạn đề nghị
thu hồi của Đơn, khối "Số CMND / Họ tên" vợ/chồng + thửa đất theo Giấy chứng nhận. ``attach`` đính bảng 2 dòng: văn bản
kiến nghị (Đơn) → dòng 1, Giấy chứng nhận đã cấp → dòng 2.
"""
