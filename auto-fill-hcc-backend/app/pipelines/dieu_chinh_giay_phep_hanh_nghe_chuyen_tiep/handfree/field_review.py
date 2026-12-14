"""Bổ sung ô còn trống trên tờ khai điều chỉnh giấy phép hành nghề trong giai
đoạn chuyển tiếp (Form.io, cổng Bộ Y tế dichvucongbyt.moh.gov.vn)."""

PROCEDURE_KEYS = ("dieu-chinh-giay-phep-hanh-nghe-chuyen-tiep",)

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
VOCABULARY = """- "tôi", "người hành nghề", "bác sĩ", "y sĩ", "điều dưỡng", "người xin cấp", "người đề nghị" = phần thông tin người đề nghị cấp (họ tên, ngày sinh, giấy tờ tùy thân, địa chỉ, điện thoại).
- "bằng", "văn bằng", "giấy phép cũ", "giấy phép đã cấp", "chứng chỉ hành nghề cũ" = phần văn bằng chuyên môn / giấy phép, chứng chỉ đã cấp.
- "nơi làm việc", "nơi hành nghề", "nơi thực hành" = phần cơ sở / vị trí hành nghề (nếu tờ khai có).
- "người đi nộp", "người nộp", "người làm hồ sơ" = phần thông tin người nộp hồ sơ.
- "chủ hồ sơ", "người đứng tên hồ sơ" = phần thông tin chủ hồ sơ."""
