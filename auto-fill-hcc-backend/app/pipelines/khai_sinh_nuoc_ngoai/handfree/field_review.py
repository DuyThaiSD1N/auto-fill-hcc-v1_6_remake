"""Bổ sung ô còn trống trên eForm khai sinh có yếu tố nước ngoài (cổng Bộ Tư pháp, mẫu 2093 — chat/field_review)."""

PROCEDURE_KEYS = ("khai-sinh-nuoc-ngoai",)

# Theo chấm "Trường này không được bỏ trống" của eForm khai sinh: nơi cư trú người yêu cầu, loại đăng ký, loại khai
# sinh và các ô chính của người được khai sinh. Quốc tịch con theo thỏa thuận của cha mẹ nên mapper hay để trống.
REQUIRED = (
    "nycNoiCuTru", "LoaiDangKy", "nksLoaiKhaiSinh", "HoTenKS", "NgaySinhChon", "GioiTinhKS", "QuocTichKS",
    "nksNoiSinh", "nksQueQuan",
)

# SoLuong = ô số bản của "(27) Đề nghị cấp bản sao", nằm ngay sau khối "IV. Thông tin về người cha" → hỏi không kèm
# tên phần.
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
