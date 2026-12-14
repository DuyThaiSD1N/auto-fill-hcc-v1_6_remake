"""Bổ sung ô còn trống trên tờ khai đăng ký nội quy lao động của doanh nghiệp
(Form.io, cổng Bộ Nội vụ dichvucongbnv.moha.gov.vn)."""

PROCEDURE_KEYS = ("dang-ky-noi-quy-lao-dong",)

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
VOCABULARY = """- "doanh nghiệp", "công ty", "đơn vị", "trụ sở" = phần chủ hồ sơ là tổ chức / doanh nghiệp (tên, mã số thuế, địa chỉ trụ sở, điện thoại).
- "giám đốc", "người đại diện", "người đại diện theo pháp luật" = các ô họ tên / giấy tờ của người đại diện theo pháp luật trong phần chủ hồ sơ.
- "nội quy", "quyết định ban hành nội quy" = ô ghi chú về quyết định ban hành nội quy lao động.
- "tôi", "người đi nộp", "người nộp", "người làm hồ sơ" = phần thông tin người nộp hồ sơ (Phần I).
- "chủ hồ sơ", "người đứng tên hồ sơ" = phần thông tin chủ hồ sơ (Phần II, doanh nghiệp)."""
