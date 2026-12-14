"""Bổ sung ô còn trống trên tờ khai trợ cấp hưu trí xã hội (Form.io, cổng Bộ Y tế dichvucongbyt.moh.gov.vn)."""

PROCEDURE_KEYS = ("dieu-chinh-huu-tri-xa-hoi",)

# Cổng đánh dấu ô bắt buộc trên nhãn (label.field-required) và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()

# "Ghi chú" của chủ hồ sơ là ô tự do, không phải thông tin trên giấy tờ.
NO_ASK = ("ghiChu",)

# Sửa tự do (Bộ Y tế, 13/12/2026): điền xong, còn ở bước 1 Thông tin hồ sơ, công dân nói / gõ "sửa ô X là …" bất cứ
# lúc nào → trợ lý sửa đúng ô đó bằng agent điều phối + chuyên môn của vòng bản 2 (chat/field_review, extension cờ
# supportsFieldFreeEditFormio). Vòng "Bổ sung ô còn thiếu" vẫn là bản 1 (không khai FIELD_REVIEW_V2).
FREE_EDIT = True

# Sửa tự do: cách người dân gọi các phần của tờ khai (agent điều phối tìm đúng phần khi công dân sửa ô).
VOCABULARY = """- "người hưởng", "người hưởng trợ cấp", "người cao tuổi", "ông", "bà", "bố tôi", "mẹ tôi" = phần thông tin chủ hồ sơ / người hưởng trợ cấp hưu trí xã hội.
- "người được ủy quyền", "người lĩnh thay", "người nhận thay" = phần thông tin người được ủy quyền (nếu tờ khai có).
- "tôi", "người đi nộp", "người nộp", "người làm hồ sơ" = phần thông tin người nộp hồ sơ."""
