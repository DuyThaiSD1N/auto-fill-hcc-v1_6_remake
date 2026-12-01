"""Bổ sung ô còn trống trên tờ khai đăng ký biến động chuyển nhượng, thừa kế, tặng cho (1.013831) — cổng iGate Quảng Trị
(cùng template Form.io với giao đất, chuyển mục đích Quảng Trị)."""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.handfree.field_review import NO_ASK  # noqa: F401

PROCEDURE_KEYS = ("dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()
