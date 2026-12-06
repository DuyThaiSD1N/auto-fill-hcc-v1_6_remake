"""Bổ sung ô còn trống trên tờ khai đăng ký tách thửa, hợp thửa đất đồng thời với chuyển quyền sử dụng đất cho cá nhân
(1.014365) — cổng iGate Quảng Trị (cùng template Form.io với giao đất, chuyển mục đích Quảng Trị)."""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.handfree.field_review import NO_ASK  # noqa: F401

PROCEDURE_KEYS = ("tach-thua-hop-thua-dong-thoi-chuyen-quyen-su-dung-dat-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()
