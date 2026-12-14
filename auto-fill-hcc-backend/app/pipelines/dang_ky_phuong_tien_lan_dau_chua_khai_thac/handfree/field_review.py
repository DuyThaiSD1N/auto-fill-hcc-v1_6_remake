"""Bổ sung ô còn trống trên tờ khai đăng ký phương tiện thủy nội địa lần đầu, phương tiện chưa khai thác (Form.io, cổng
Bộ Xây dựng dvc.moc.gov.vn)."""

PROCEDURE_KEYS = ("dang-ky-phuong-tien-lan-dau-chua-khai-thac",)

# Form.io gắn class "required" cho ô bắt buộc ngay từ đầu và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó (cả form người nộp lẫn Đơn) nên không khai thêm tên ô.
REQUIRED = ()

# "Ghi chú" (tenHoSo) là ô tự do; SĐT người được ủy quyền chỉ khi nộp thay theo ủy quyền; các ô ẩn của cổng (note,
# noidungyeucaugiaiquyet, ownerFullname, kinhgui1) không phải câu hỏi cho người dân; khối xác nhận của UBND cấp xã
# (noiDungXacNhan, sign) do cán bộ xã ghi, người dân không tự khai.
NO_ASK = ("tenHoSo", "AuthorityApplicantPhoneNumber", "note", "noidungyeucaugiaiquyet", "ownerFullname", "kinhgui1",
          "noiDungXacNhan", "sign")
