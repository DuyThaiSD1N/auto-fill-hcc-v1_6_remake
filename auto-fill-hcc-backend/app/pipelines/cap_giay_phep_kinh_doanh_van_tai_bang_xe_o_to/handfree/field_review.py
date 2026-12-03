"""Bổ sung ô còn trống trên tờ khai cấp Giấy phép kinh doanh vận tải bằng xe ô tô (Form.io, cổng Bộ Xây dựng
dvc.moc.gov.vn)."""

PROCEDURE_KEYS = ("cap-giay-phep-kinh-doanh-van-tai-bang-xe-o-to",)

# Form.io gắn class "required" cho ô bắt buộc ngay từ đầu và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()

# "Ghi chú" (tenHoSo) là ô tự do; SĐT người được ủy quyền chỉ khi nộp thay theo ủy quyền; các ô ẩn của cổng (note,
# noidungyeucaugiaiquyet, ownerFullname, ViTriDatHang, MauSonDacTrung) không phải câu hỏi cho người dân.
NO_ASK = ("tenHoSo", "AuthorityApplicantPhoneNumber", "note", "noidungyeucaugiaiquyet", "ownerFullname", "ViTriDatHang",
          "MauSonDacTrung")
