"""Bổ sung ô còn trống trên tờ khai cấp mới chứng chỉ hành nghề hoạt động xây dựng (Form.io, cổng Bộ Xây dựng
dvc.moc.gov.vn, eForm G17.000149)."""

PROCEDURE_KEYS = ("cap-moi-chung-chi-hanh-nghe-xay-dung",)

# Form.io gắn class "required" cho ô bắt buộc ngay từ đầu và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()

# "Ghi chú" (tenHoSo) là ô tự do; SĐT người được ủy quyền chỉ khi nộp thay theo ủy quyền; các ô ẩn của cổng (note,
# noidungyeucaugiaiquyet, ownerFullname, kinhGui) và mục 11 "Thông báo đánh giá hồ sơ … sát hạch" của mẫu đơn cũ (Mẫu 01
# NĐ 212/2026 không còn) không phải câu hỏi cho người dân.
NO_ASK = ("tenHoSo", "AuthorityApplicantPhoneNumber", "note", "noidungyeucaugiaiquyet", "ownerFullname", "kinhGui",
          "soThongBao", "ngayCapThongBao", "noiCapThongBao")
