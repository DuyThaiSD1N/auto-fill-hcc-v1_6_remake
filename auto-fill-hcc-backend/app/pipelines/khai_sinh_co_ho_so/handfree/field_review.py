"""Bổ sung ô còn trống trên tờ khai đăng ký khai sinh cho người đã có hồ sơ, giấy tờ cá nhân (chat/field_review)."""

PROCEDURE_KEYS = ("khai-sinh-da-co-ho-so",)

# Theo chấm "Trường này không được bỏ trống" của eForm: nơi cư trú người yêu cầu, loại đăng ký, loại khai sinh và các ô
# chính của người được khai sinh (họ tên, ngày sinh, giới tính, quốc tịch, nơi sinh, quê quán).
REQUIRED = (
    "nycNoiCuTru", "LoaiDangKy", "nksLoaiKhaiSinh", "HoTenKS", "NgaySinhChon", "GioiTinhKS", "QuocTichKS",
    "nksNoiSinh", "nksQueQuan",
)

# SoLuong = ô "(27) Đề nghị cấp bản sao" (nhập số bản): yêu cầu chung nhưng nằm ngay sau khối "IV. Thông tin về người
# cha" (tờ khai không có phần V) → hỏi không kèm tên phần. Tờ khai này không có cặp Có/Không + ô số lượng.
NO_SECTION = ("SoLuong",)

# Sửa tự do trên eForm cũ (người dùng yêu cầu 11/12/2026, khai sinh / kết hôn / khai tử eForm): điền xong, còn ở bước Kê
# khai (chưa Xem trước), công dân nói / gõ "sửa ô X là …" → trợ lý sửa đúng ô bằng agent điều phối + chuyên môn của vòng
# bản 2 (extension cờ supportsFieldFreeEdit + supportsFieldFreeEditEform).
FREE_EDIT = True

# Sửa tự do: cách người dân gọi các phần của tờ khai (agent điều phối tìm đúng phần khi công dân sửa ô).
VOCABULARY = """- "con", "cháu", "bé", "em bé", "đứa trẻ", "người được khai sinh" = phần thông tin người được đăng ký khai sinh.
- "mẹ", "vợ", "má" = phần thông tin người mẹ.
- "cha", "bố", "ba", "chồng" = phần thông tin người cha.
- "người đi khai", "người đi nộp", "người yêu cầu", "tôi" = phần thông tin người yêu cầu."""
