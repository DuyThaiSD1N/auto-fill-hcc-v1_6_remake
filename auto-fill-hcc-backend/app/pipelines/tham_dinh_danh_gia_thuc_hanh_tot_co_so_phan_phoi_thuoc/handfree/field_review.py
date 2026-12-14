"""Bổ sung ô còn trống trên tờ khai thẩm định, đánh giá đáp ứng thực hành tốt cơ sở phân phối thuốc 1.014203 (Form.io,
cổng Bộ Y tế)."""

PROCEDURE_KEYS = ("tham-dinh-danh-gia-thuc-hanh-tot-co-so-phan-phoi-thuoc",)

# Cổng đánh dấu ô bắt buộc trên nhãn (label.field-required) và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()

# "Ghi chú" của chủ hồ sơ là ô tự do (tóm tắt cơ sở), không hỏi người dân.
NO_ASK = ("ghiChu",)

# Sửa tự do (Bộ Y tế, 13/12/2026): điền xong, còn ở bước 1 Thông tin hồ sơ, công dân nói / gõ "sửa ô X là …" bất cứ
# lúc nào → trợ lý sửa đúng ô đó bằng agent điều phối + chuyên môn của vòng bản 2 (chat/field_review, extension cờ
# supportsFieldFreeEditFormio). Vòng "Bổ sung ô còn thiếu" vẫn là bản 1 (không khai FIELD_REVIEW_V2).
FREE_EDIT = True

# Sửa tự do: cách người dân gọi các phần của tờ khai (agent điều phối tìm đúng phần khi công dân sửa ô).
VOCABULARY = """- "cơ sở", "nhà thuốc", "quầy thuốc", "kho thuốc", "công ty", "doanh nghiệp" = phần thông tin cơ sở (tên cơ sở, địa chỉ, điện thoại, email).
- "chủ cơ sở", "người đứng đầu", "giám đốc", "người đại diện" = phần người đại diện / người đứng đầu cơ sở.
- "người phụ trách chuyên môn", "dược sĩ phụ trách", "dược sĩ đứng tên" = phần người phụ trách chuyên môn về dược.
- "người liên hệ" = phần người liên hệ của cơ sở (họ tên, điện thoại, email).
- "tôi", "người đi nộp", "người nộp", "người làm hồ sơ" = phần thông tin người nộp hồ sơ.
- "chủ hồ sơ", "người đứng tên hồ sơ" = phần thông tin chủ hồ sơ."""
