"""Bổ sung ô còn trống trên tờ khai di chuyển hồ sơ khi người hưởng trợ cấp ưu đãi thay đổi nơi thường trú (Form.io, cổng Bộ Nội vụ dichvucongbnv.moha.gov.vn)."""

PROCEDURE_KEYS = ("di-chuyen-ho-so-nguoi-huong-tro-cap",)

# Cổng đánh dấu ô bắt buộc trên nhãn (label.field-required) / class "required" và báo lỗi dưới ô sau khi bấm Tiếp tục —
# extension đọc thẳng các dấu đó (cả form người nộp lẫn eForm thủ tục) nên không khai thêm tên ô.
REQUIRED = ()

# "Ghi chú" của chủ hồ sơ là ô tự do, không phải thông tin trên giấy tờ.
NO_ASK = ("ghiChu",)

# Sửa tự do (Bộ Nội vụ, 14/12/2026): điền xong, còn ở bước 1 Thông tin hồ sơ, công dân nói / gõ "sửa ô X là …" bất cứ
# lúc nào → trợ lý sửa đúng ô đó bằng agent điều phối + chuyên môn của vòng bản 2 (chat/field_review, extension cờ
# supportsFieldFreeEditFormio — bộ đọc Form.io đã chạy trên dichvucongbnv.moha.gov.vn). Vòng "Bổ sung ô còn thiếu" vẫn
# là bản 1 (không khai FIELD_REVIEW_V2).
FREE_EDIT = True

# Sửa tự do: cách người dân gọi các phần của tờ khai (agent điều phối tìm đúng phần khi công dân sửa ô).
VOCABULARY = """- "người hưởng", "người hưởng trợ cấp", "người có công", "bố tôi", "mẹ tôi" = phần chi tiết người hưởng trợ cấp trong đơn (Phần III, Mẫu 27) và chủ hồ sơ.
- "quê", "quê quán" = quê quán người hưởng; "chỗ ở mới", "nơi chuyển đến", "thường trú" = nơi thường trú người hưởng.
- "tôi", "người đi nộp", "người nộp", "người làm hồ sơ" = phần thông tin người nộp hồ sơ (Phần I).
- "chủ hồ sơ", "người đứng tên hồ sơ" = phần thông tin chủ hồ sơ (Phần II)."""
