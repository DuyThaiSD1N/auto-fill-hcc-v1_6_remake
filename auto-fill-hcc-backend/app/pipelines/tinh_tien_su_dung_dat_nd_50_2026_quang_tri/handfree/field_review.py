"""Bổ sung ô còn trống trên tờ khai tính hoặc tính lại tiền sử dụng đất (1.115148) — cổng iGate Quảng Trị (cùng template
Form.io với các thủ tục đất đai Quảng Trị, không có khối thửa đất)."""

PROCEDURE_KEYS = ("tinh-tien-su-dung-dat-nd-50-2026-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") — extension đọc thẳng nên không khai thêm tên ô.
REQUIRED = ()

# "Nội dung yêu cầu giải quyết" trợ lý tự ghép từ Đơn; "Số bộ hồ sơ" cổng để sẵn 1; checkCitizen là ô ẩn; dân tộc cổng để
# sẵn "Kinh". KHÔNG thêm district/district1: trên form Quảng Trị đó là ô Phường/xã.
NO_ASK = ("noidungyeucaugiaiquyet", "ProcedureDossierQuantity", "checkCitizen", "ndkethnicId", "ethnicId1")
