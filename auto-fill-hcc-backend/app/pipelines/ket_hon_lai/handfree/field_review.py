"""Bổ sung ô còn trống trên tờ khai đăng ký lại kết hôn sau khi điền (chat/field_review).

Cùng khuôn eForm với đăng ký kết hôn, thêm khối "đăng ký kết hôn trước đây" (số, quyển số, ngày, nơi đăng ký — cổng
không đánh dấu bắt buộc nên hỏi như ô không bắt buộc) → cùng bộ ô bắt buộc.
"""

PROCEDURE_KEYS = ("dang-ky-lai-ket-hon",)

# Theo chấm đỏ của eForm sau "Xem trước", thêm số định danh + số giấy tờ. Mỗi bên: họ tên, dân tộc, số định danh, loại
# giấy tờ, số giấy tờ, ô chọn nơi cư trú (Trong nước / Khác), khối nơi cư trú trong nước, tình trạng hôn nhân. Khối
# trong nước chỉ hiện sau khi tích "Trong nước" — thiếu ô chọn thì lúc chưa tích không còn ô bắt buộc nào ở dòng nơi cư
# trú, ô bị tô cam rồi cổng chặn Xem trước.
REQUIRED = (
    "HoTenBenNu", "DanTocBenNu", "SoDinhDanh_BenNu", "LoaiGiayToDinhDanh_BenNu", "SoGiayToDinhDanh_BenNu",
    "NoiCuTru_BenNu", "NoiCuTru_BenNu_TrongNuoc", "LoaiTinhTrangHonNhan_BenNu",
    "HoTenBenNam", "DanTocBenNam", "SoDinhDanh_BenNam", "LoaiGiayToDinhDanh_BenNam", "SoGiayToDinhDanh_BenNam",
    "NoiCuTru_BenNam", "NoiCuTru_BenNam_TrongNuoc", "LoaiTinhTrangHonNhan_BenNam",
)

# Yêu cầu chung của hai bên nhưng nằm dưới tiêu đề "II. Thông tin bên nam" → hỏi không kèm tên phần: loại đăng ký,
# khối đăng ký kết hôn trước đây, đề nghị cấp bản sao. ThongTin = ô "Số lượng bản sao", cổng chỉ dựng sau khi chọn
# "Có" ở ô Đề nghị cấp bản sao.
NO_SECTION = ("loaiDangKy", "noiDangKyTruocDay", "ngayDangKyTruocDay", "soDangKyTruocDay", "quyenDangKyTruocDay",
              "CapBanSao", "ThongTin")

# Ô "Đề nghị cấp bản sao" (Có/Không) và ô số lượng cổng chỉ dựng sau khi chọn Có: công dân nói "có, ba bản" hoặc chỉ
# "ba bản" thì chọn Có rồi điền luôn số lượng, không hỏi lại.
COPY_QUANTITY = ("CapBanSao", "ThongTin")

# Sửa tự do trên eForm cũ (người dùng yêu cầu 11/12/2026, khai sinh / kết hôn / khai tử eForm): điền xong, còn ở bước Kê
# khai (chưa Xem trước), công dân nói / gõ "sửa ô X là …" → trợ lý sửa đúng ô bằng agent điều phối + chuyên môn của vòng
# bản 2 (extension cờ supportsFieldFreeEdit + supportsFieldFreeEditEform).
FREE_EDIT = True

# Sửa tự do: cách người dân gọi hai bên trên tờ khai (agent điều phối tìm đúng phần khi công dân sửa ô).
VOCABULARY = """- "chồng", "chú rể", "anh ấy", "bên trai", "nhà trai" = phần thông tin bên nam.
- "vợ", "cô dâu", "chị ấy", "bên gái", "nhà gái" = phần thông tin bên nữ.
- "người yêu cầu", "người đi nộp" = phần thông tin người yêu cầu (nếu tờ khai có)."""
