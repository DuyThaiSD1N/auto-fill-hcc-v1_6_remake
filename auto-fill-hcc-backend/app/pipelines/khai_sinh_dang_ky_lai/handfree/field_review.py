"""Bổ sung ô còn trống trên tờ khai đăng ký lại khai sinh sau khi điền (chat/field_review).

Chấm đỏ "Trường này không được bỏ trống" của eForm chỉ hiện sau khi bấm "Xem trước" nên ô bắt buộc khai ở
đây; tờ khai này chỉ bắt buộc ô tick "Đăng ký lại".
"""

PROCEDURE_KEYS = ("khai-sinh-dang-ky-lai",)

REQUIRED = ("LoaiDangKy",)

# Ô "Đề nghị cấp bản sao" (Có/Không) và ô số lượng cổng chỉ dựng sau khi chọn Có: công dân nói "có, ba bản" hoặc chỉ
# "ba bản" thì chọn Có rồi điền luôn số lượng, không hỏi lại.
COPY_QUANTITY = ("CapBanSao", "ThongTin")

# Sửa tự do trên eForm cũ (người dùng yêu cầu 11/12/2026, khai sinh / kết hôn / khai tử eForm): điền xong, còn ở bước Kê
# khai (chưa Xem trước), công dân nói / gõ "sửa ô X là …" → trợ lý sửa đúng ô bằng agent điều phối + chuyên môn của vòng
# bản 2 (extension cờ supportsFieldFreeEdit + supportsFieldFreeEditEform).
FREE_EDIT = True

# Sửa tự do: cách người dân gọi các phần của tờ khai (agent điều phối tìm đúng phần khi công dân sửa ô).
VOCABULARY = """- "con", "cháu", "bé", "em bé", "đứa trẻ", "người được khai sinh" = phần thông tin người được đăng ký khai sinh.
- "mẹ", "vợ", "má" = phần thông tin người mẹ.
- "cha", "bố", "ba", "chồng" = phần thông tin người cha.
- "người đi khai", "người đi nộp", "người yêu cầu", "tôi" = phần thông tin người yêu cầu."""
