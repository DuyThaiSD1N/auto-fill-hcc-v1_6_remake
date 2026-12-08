"""Bổ sung ô còn trống trên tờ khai cấp lại chứng chỉ hành nghề dược (1.014100, Form.io, cổng Bộ Y tế
dichvucongbyt.moh.gov.vn)."""

PROCEDURE_KEYS = ("cap-lai-chung-chi-hanh-nghe-duoc",)

# Cổng đánh dấu ô bắt buộc trên nhãn (label.field-required) và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()

# "Ghi chú" của chủ hồ sơ là ô tự do (mapper ghi lý do cấp lại theo Đơn mục 11), không hỏi thêm người dân.
NO_ASK = ("ghiChu",)
