"""Bổ sung ô còn trống trên tờ khai đính chính GCN đã cấp lần đầu có sai sót (1.012796) — cổng iGate Quảng Trị (cùng
template Form.io với giao đất, chuyển mục đích Quảng Trị)."""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.handfree.field_review import NO_ASK  # noqa: F401

PROCEDURE_KEYS = ("dinh-chinh-gcn-cap-lan-dau-sai-sot-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") — extension đọc thẳng nên không khai thêm tên ô.
REQUIRED = ()
