"""Bổ sung ô còn trống trên eForm khai tử có yếu tố nước ngoài (cổng Bộ Tư pháp, mẫu 2053 — chat/field_review).

Mục I cổng đổ theo tài khoản; ô bắt buộc còn lại của mẫu là "Ngày chết". Hỏi thêm họ tên người được khai tử và loại đăng
ký (đúng hạn / quá hạn / người chết đã lâu) khi mapper chưa điền được.
"""

PROCEDURE_KEYS = ("khai-tu-nuoc-ngoai",)

REQUIRED = ("loaiDangKy", "HoTen", "NgayMat")

# loaiDangKy nằm ngay dưới tiêu đề "II. Thông tin về người được đăng ký khai tử" nhưng là yêu cầu của người đi đăng ký;
# ThongTin = ô "Số lượng bản sao", cổng chỉ dựng sau khi chọn "Có" ở ô Đề nghị cấp bản sao → hỏi không kèm tên phần.
NO_SECTION = ("loaiDangKy", "CapBanSao", "ThongTin")

# "có, hai bản" → chọn Có rồi điền luôn số lượng.
COPY_QUANTITY = ("CapBanSao", "ThongTin")

# Sửa tự do trên eForm cũ (người dùng yêu cầu 11/12/2026, khai sinh / kết hôn / khai tử eForm): điền xong, còn ở bước Kê
# khai (chưa Xem trước), công dân nói / gõ "sửa ô X là …" → trợ lý sửa đúng ô bằng agent điều phối + chuyên môn của vòng
# bản 2 (extension cờ supportsFieldFreeEdit + supportsFieldFreeEditEform).
FREE_EDIT = True

# Sửa tự do: cách người dân gọi các phần của tờ khai (agent điều phối tìm đúng phần khi công dân sửa ô).
VOCABULARY = """- "người mất", "người chết", "người đã mất", "người quá cố", "người được khai tử" = phần thông tin người được đăng ký khai tử.
- "người đi khai", "người đi nộp", "người yêu cầu", "tôi" = phần thông tin người yêu cầu."""
