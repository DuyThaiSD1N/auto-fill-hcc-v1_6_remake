"""Bổ sung ô còn trống trên tờ khai cấp lại giấy phép khai thác khoáng sản (Form.io, cổng Bộ Công Thương
dichvucong-tthc.moit.gov.vn)."""

PROCEDURE_KEYS = ("cap-lai-giay-phep-khai-thac-khoang-san",)

# Cổng đánh dấu ô bắt buộc bằng class "required" của component và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc
# thẳng các dấu đó nên không khai thêm tên ô.
REQUIRED = ()

# Cùng khối tài khoản / chủ hồ sơ với 2.001474 / 2.000004: "Nội dung yêu cầu giải quyết" là ghi chú tự do; các ô mã định
# danh tổ chức / chủ hồ sơ có dấu * trong nhãn nhưng cổng không bắt buộc (file mapping); lý do cấp đổi / gia hạn chỉ áp
# dụng khi cấp đổi kết hợp.
NO_ASK = ("noidungyeucaugiaiquyet", "taxCode", "ownertaxCode", "ownerIdentityNumber", "lyDoDN", "thGiDN")
