"""Bổ sung ô còn trống trên tờ khai đăng ký tài sản gắn liền với thửa đất đã cấp GCN (1.013995) — cổng iGate Quảng Trị
(cùng template Form.io với giao đất, chuyển mục đích Quảng Trị)."""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.handfree.field_review import NO_ASK  # noqa: F401

PROCEDURE_KEYS = ("dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()
