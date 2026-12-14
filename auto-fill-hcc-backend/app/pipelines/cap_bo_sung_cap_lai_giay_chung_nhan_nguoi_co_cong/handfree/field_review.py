"""Bổ sung ô còn trống trên tờ khai cấp bổ sung, cấp lại giấy chứng nhận người có công
(Form.io, cổng Bộ Nội vụ dichvucongbnv.moha.gov.vn)."""

PROCEDURE_KEYS = ("cap-bo-sung-cap-lai-giay-chung-nhan-nguoi-co-cong",)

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
VOCABULARY = """- "người làm đơn", "người đề nghị", "người được cấp", "người đứng tên giấy chứng nhận" = phần chi tiết đơn đề nghị (Phần III, Mẫu 25) — quê quán, nơi thường trú.
- "giấy chứng nhận", "giấy cũ", "giấy bị mất", "giấy bị hỏng" = các ô về giấy chứng nhận đã cấp, diện người có công, quyết định trợ cấp, lý do cấp bổ sung / cấp lại.
- "liệt sĩ", "người có công" = các ô thông tin người có công ghi trong đơn.
- "tôi", "người đi nộp", "người nộp", "người làm hồ sơ" = phần thông tin người nộp hồ sơ (Phần I).
- "chủ hồ sơ", "người đứng tên hồ sơ" = phần thông tin chủ hồ sơ (Phần II)."""
