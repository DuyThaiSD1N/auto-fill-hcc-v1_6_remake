"""Bổ sung ô còn trống trên tờ khai đăng ký giám sát việc giám hộ (eForm Bộ Tư pháp, 3.000323) sau khi điền.

Người yêu cầu (I) cổng điền sẵn từ tài khoản. Hỏi người giám sát (II: họ tên / tên pháp nhân) và việc giám hộ được giám
sát (III: cơ quan, ngày đăng ký giám hộ, nội dung giám sát). Ô cổng chấm đỏ khi bấm Xem trước vẫn được extension gộp
thêm vào danh sách bắt buộc."""

PROCEDURE_KEYS = ("dang-ky-giam-sat-viec-giam-ho",)

REQUIRED = ("Hoten", "coquandk", "ngaydk", "noidung")
