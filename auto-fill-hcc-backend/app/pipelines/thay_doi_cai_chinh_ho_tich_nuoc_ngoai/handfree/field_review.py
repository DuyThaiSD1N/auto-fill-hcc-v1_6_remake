"""Bổ sung ô còn trống trên eForm thay đổi, cải chính hộ tịch có yếu tố nước ngoài (2.000748, cổng Bộ Tư pháp).

Mục I người yêu cầu cổng đổ sẵn từ VNeID nên thường đủ, chỉ hỏi khi điền xong vẫn trống; kèm quan hệ với người có nội
dung thay đổi. Mục II: họ tên, ngày sinh, giới tính, dân tộc, quốc tịch, nơi cư trú. Mục III: việc đăng ký, giấy hộ tịch
đã đăng ký (số, ngày, nơi), nội dung và lý do. Ô cổng chấm đỏ khi bấm Xem trước vẫn được extension gộp thêm.
"""

PROCEDURE_KEYS = ("thay-doi-cai-chinh-ho-tich-nuoc-ngoai",)

REQUIRED = (
    "HoVaTenC", "SoGiayToTuyThanC", "NgayCapDDC", "NoiCapDDC", "nycQuanHe",
    "ntdHoTen", "ntdNgaySinh", "ntdGioiTinh", "ntdDanToc", "ntdQuocTich", "ntdNoiCuTru_TrongNuoc",
    "viecDangKy", "nghiepVuDK", "soDangKyHSGoc", "ngayDangKyHSGoc", "noiDangKyHSGoc", "noiDungDK", "lyDoDK",
)

# Mục III là yêu cầu chung của hồ sơ, số lượng bản sao nằm cuối form → hỏi không kèm tên phần.
NO_SECTION = ("viecDangKy", "nghiepVuDK", "soDangKyHSGoc", "quyenDangKyHSGoc", "ngayDangKyHSGoc", "noiDangKyHSGoc",
              "noiDungDK", "lyDoDK", "SoLuong")

# Quan hệ không phải "Bản thân" (cha đẻ, mẹ đẻ, con…) → tích "Khác" rồi ghi đúng lời công dân vào ô cạnh đó (cùng name
# nycQuanHe, không có tên riêng; fill-legacy tìm theo cấu trúc qua tên nycQuanHeKhac).
OTHER_TEXT = {"nycQuanHe": ("Khác", "nycQuanHeKhac")}
