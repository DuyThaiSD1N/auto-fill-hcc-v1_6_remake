"""Bổ sung ô còn trống trên tờ khai đổi, cấp lại Giấy xác nhận khuyết tật (Form.io, cổng Bộ Y tế dichvucongbyt.moh.gov.vn)."""

PROCEDURE_KEYS = ("doi-cap-lai-giay-xac-nhan-khuyet-tat",)

# Cổng đánh dấu ô bắt buộc trên nhãn (label.field-required) và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()

# "Ghi chú" của chủ hồ sơ là ô tự do. Bảng dạng khuyết tật (khuyetTatRadio*, mỗi nhóm khuyết tật một khối) và bảng mức độ
# thực hiện hoạt động (mucDoRadio*): hàng chục ô Có/Không mà câu hỏi nằm ở chữ bên cạnh, không gắn vào ô — hỏi bằng giọng
# không đọc được câu hỏi; mapper điền từ đơn, cán bộ soát trên trang.
NO_ASK = (
    "ghiChu", "khuyetTatRadio", *(f"khuyetTatRadio{i}" for i in range(1, 8)),
    *(f"mucDoRadio{i}" for i in range(1, 11)),
)

# Sửa tự do (Bộ Y tế, 13/12/2026): điền xong, còn ở bước 1 Thông tin hồ sơ, công dân nói / gõ "sửa ô X là …" bất cứ
# lúc nào → trợ lý sửa đúng ô đó bằng agent điều phối + chuyên môn của vòng bản 2 (chat/field_review, extension cờ
# supportsFieldFreeEditFormio). Vòng "Bổ sung ô còn thiếu" vẫn là bản 1 (không khai FIELD_REVIEW_V2).
FREE_EDIT = True

# Sửa tự do: cách người dân gọi các phần của tờ khai (agent điều phối tìm đúng phần khi công dân sửa ô).
VOCABULARY = """- "người khuyết tật", "người bị khuyết tật", "con tôi", "cháu" = phần thông tin người khuyết tật.
- "người đại diện", "người giám hộ", "bố", "mẹ", "người chăm sóc" = phần thông tin người đại diện hợp pháp của người khuyết tật.
- "tôi", "người đi nộp", "người nộp", "người làm hồ sơ" = phần thông tin người nộp hồ sơ.
- "chủ hồ sơ", "người đứng tên hồ sơ" = phần thông tin chủ hồ sơ."""
