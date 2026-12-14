"""Bổ sung ô còn trống trên trang nộp hồ sơ 4 tab cổng Bắc Ninh 1.115474 (tab khối người ủy quyền / tab Nhập đơn đăng
ký). Tên ô = class eform-element-<Khoá> của ô đơn (eform 2881), không có thì name element_<id> / phần đuôi id
doiTuongKhac* của khối ủy quyền."""

PROCEDURE_KEYS = ("dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-bac-ninh",)

# Cổng không đánh dấu ô bắt buộc trên đơn → mọi ô trống là không bắt buộc.
REQUIRED = ()

# "Kính gửi" khớp cơ quan tiếp nhận chọn ở tab đầu; khối "Xác nhận của UBND cấp xã" (hiện trạng sử dụng đất, nơi / ngày)
# chỉ dùng cho chuyển mục đích không phải xin phép, người nộp không nhập.
NO_ASK = ("KinhGui", "HienTrangSuDungDat", "element_77765", "element_77767", "element_77768")
