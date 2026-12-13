"""Bổ sung ô còn trống trên trang nộp hồ sơ 2 tab cổng Bắc Ninh 1.115148 (khối người ủy quyền doiTuongKhac*). Thủ tục
chỉ đính kèm: cổng tự điền nhân thân người nộp từ VNeID."""

PROCEDURE_KEYS = ("tinh-tien-su-dung-dat-nd-50-2026-bac-ninh",)

# Cổng không đánh dấu ô bắt buộc trên khối ủy quyền → mọi ô trống là không bắt buộc.
REQUIRED = ()

NO_ASK = ("KinhGui",)
