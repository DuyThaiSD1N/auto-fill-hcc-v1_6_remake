"""Bổ sung ô còn trống trên tờ khai điều chỉnh dự án đầu tư (1.009759) — cổng iGate Quảng Trị (cùng template Form.io Phần
I/II với 1.009645, không có khối eform)."""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.handfree.field_review import NO_ASK  # noqa: F401

PROCEDURE_KEYS = ("dieu-chinh-du-an-dau-tu-bql-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()
