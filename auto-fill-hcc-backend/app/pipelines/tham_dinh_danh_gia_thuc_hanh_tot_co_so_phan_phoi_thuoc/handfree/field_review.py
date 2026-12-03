"""Bổ sung ô còn trống trên tờ khai thẩm định, đánh giá đáp ứng thực hành tốt cơ sở phân phối thuốc 1.014203 (Form.io,
cổng Bộ Y tế)."""

PROCEDURE_KEYS = ("tham-dinh-danh-gia-thuc-hanh-tot-co-so-phan-phoi-thuoc",)

# Cổng đánh dấu ô bắt buộc trên nhãn (label.field-required) và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()

# "Ghi chú" của chủ hồ sơ là ô tự do (tóm tắt cơ sở), không hỏi người dân.
NO_ASK = ("ghiChu",)
