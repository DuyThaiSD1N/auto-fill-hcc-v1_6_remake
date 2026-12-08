"""Bổ sung ô còn trống trên tờ khai cấp đổi Giấy chứng nhận do đo đạc lại (1.117058) — cổng iGate Quảng Trị (cùng bộ ô
Phần I / II với giao đất, chuyển mục đích Quảng Trị)."""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.handfree.field_review import NO_ASK  # noqa: F401

PROCEDURE_KEYS = ("cap-doi-gcn-do-dac-lai-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()
