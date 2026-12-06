"""Bổ sung ô còn trống trên tờ khai chấp thuận chủ trương đầu tư (1.009645) — cổng iGate Quảng Trị (cùng template Form.io
Phần I/II với các thủ tục Quảng Trị, không có khối eform thửa đất)."""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.handfree.field_review import NO_ASK  # noqa: F401

PROCEDURE_KEYS = ("chap-thuan-chu-truong-dau-tu-ubnd-tinh-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()
