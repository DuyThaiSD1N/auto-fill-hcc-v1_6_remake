"""Bổ sung ô còn trống trên tờ khai thu hồi GCN đã cấp lần đầu không đúng quy định (1.012818) — cổng iGate Quảng Trị
(cùng template Form.io với giao đất, chuyển mục đích Quảng Trị)."""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.handfree.field_review import NO_ASK  # noqa: F401

PROCEDURE_KEYS = ("thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()
