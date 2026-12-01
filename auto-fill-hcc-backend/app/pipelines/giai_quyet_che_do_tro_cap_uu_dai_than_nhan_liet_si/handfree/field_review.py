"""Bổ sung ô còn trống trên tờ khai giải quyết chế độ trợ cấp ưu đãi đối với thân nhân liệt sĩ (Form.io, cổng Bộ Nội vụ)."""

PROCEDURE_KEYS = ("giai-quyet-che-do-tro-cap-uu-dai-than-nhan-liet-si",)

# Cổng đánh dấu ô bắt buộc trên nhãn (label.field-required) / class "required" và báo lỗi dưới ô sau khi bấm Tiếp tục —
# extension đọc thẳng các dấu đó nên không khai thêm tên ô.
REQUIRED = ()

# "Ghi chú" của chủ hồ sơ là ô tự do, không phải thông tin trên giấy tờ.
NO_ASK = ("ghiChu",)
