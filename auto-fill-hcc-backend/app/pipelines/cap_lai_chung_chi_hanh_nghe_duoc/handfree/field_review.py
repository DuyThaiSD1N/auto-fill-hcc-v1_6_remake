"""Bổ sung ô còn trống trên tờ khai cấp lại chứng chỉ hành nghề dược (1.014100, Form.io, cổng Bộ Y tế
dichvucongbyt.moh.gov.vn)."""

PROCEDURE_KEYS = ("cap-lai-chung-chi-hanh-nghe-duoc",)

# Cổng đánh dấu ô bắt buộc trên nhãn (label.field-required) và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()

# "Ghi chú" của chủ hồ sơ là ô tự do (mapper ghi lý do cấp lại theo Đơn mục 11), không hỏi thêm người dân.
NO_ASK = ("ghiChu",)

# Sửa tự do (Bộ Y tế, 13/12/2026): điền xong, còn ở bước 1 Thông tin hồ sơ, công dân nói / gõ "sửa ô X là …" bất cứ
# lúc nào → trợ lý sửa đúng ô đó bằng agent điều phối + chuyên môn của vòng bản 2 (chat/field_review, extension cờ
# supportsFieldFreeEditFormio). Vòng "Bổ sung ô còn thiếu" vẫn là bản 1 (không khai FIELD_REVIEW_V2).
FREE_EDIT = True

# Sửa tự do: cách người dân gọi các phần của tờ khai (agent điều phối tìm đúng phần khi công dân sửa ô).
VOCABULARY = """- "tôi", "dược sĩ", "người hành nghề dược", "người xin cấp", "người đề nghị" = phần thông tin người đề nghị cấp (họ tên, ngày sinh, giấy tờ tùy thân, địa chỉ, điện thoại).
- "bằng", "văn bằng", "chứng chỉ cũ", "chứng chỉ đã cấp", "chứng chỉ hành nghề dược cũ" = phần văn bằng chuyên môn / giấy phép, chứng chỉ đã cấp.
- "nơi làm việc", "nơi hành nghề", "nơi thực hành" = phần cơ sở / vị trí hành nghề (nếu tờ khai có).
- "người đi nộp", "người nộp", "người làm hồ sơ" = phần thông tin người nộp hồ sơ.
- "chủ hồ sơ", "người đứng tên hồ sơ" = phần thông tin chủ hồ sơ."""
