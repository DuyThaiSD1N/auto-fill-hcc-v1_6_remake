"""Bổ sung ô còn trống trên tờ khai chấp thuận chủ trương đầu tư thuộc thẩm quyền của Ban quản lý (1.009748) — cổng iGate
Quảng Trị (cùng template Form.io Phần I/II với các thủ tục Quảng Trị, không có khối eform)."""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.handfree.field_review import NO_ASK  # noqa: F401

PROCEDURE_KEYS = ("chap-thuan-chu-truong-dau-tu-bql-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()
