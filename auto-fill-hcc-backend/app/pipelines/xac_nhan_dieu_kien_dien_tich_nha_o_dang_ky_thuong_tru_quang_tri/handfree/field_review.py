"""Bổ sung ô còn trống trên tờ khai xác nhận diện tích nhà ở để đăng ký thường trú (1.013314) — cổng iGate Quảng Trị (cùng
template Form.io với các thủ tục đất đai Quảng Trị, không có khối thửa đất)."""

from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.handfree.field_review import NO_ASK  # noqa: F401

PROCEDURE_KEYS = ("xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") — extension đọc thẳng nên không khai thêm tên ô.
REQUIRED = ()
