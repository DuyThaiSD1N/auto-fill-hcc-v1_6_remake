"""Bổ sung ô còn trống trên tờ khai cấp mới giấy phép hoạt động khám bệnh, chữa
bệnh (Form.io, cổng Bộ Y tế dichvucongbyt.moh.gov.vn)."""

PROCEDURE_KEYS = ("cap-moi-giay-phep-hoat-dong-kham-benh-chua-benh",)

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
VOCABULARY = """- "cơ sở", "phòng khám", "phòng chẩn trị", "bệnh viện", "công ty" = phần thông tin cơ sở (tên cơ sở, địa chỉ, điện thoại, email).
- "chủ cơ sở", "người đứng đầu", "giám đốc", "người đại diện" = phần người đại diện / người đứng đầu cơ sở.
- "người phụ trách chuyên môn", "bác sĩ phụ trách" = phần người chịu trách nhiệm chuyên môn kỹ thuật.
- "tôi", "người đi nộp", "người nộp", "người làm hồ sơ" = phần thông tin người nộp hồ sơ.
- "chủ hồ sơ", "người đứng tên hồ sơ" = phần thông tin chủ hồ sơ."""
