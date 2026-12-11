"""Bổ sung ô còn trống trên tờ khai giao đất, cho thuê đất, chuyển mục đích sử dụng đất (1.117088, trước 1.013949) — cổng iGate Quảng Trị
(Form.io: người nộp / chủ hồ sơ / thông tin hồ sơ / eform vợ-chồng + thửa đất)."""

PROCEDURE_KEYS = ("giao-thue-chuyen-muc-dich-dat-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()

# "Nội dung yêu cầu giải quyết" là nguyên văn Đơn do trợ lý chép; "Số bộ hồ sơ" cổng để sẵn 1; checkCitizen là ô ẩn cổng tự
# gán; dân tộc cổng để sẵn "Kinh"; khối "Thông tin vợ(chồng)" (test1/test2) để trống khi người sử dụng đất không có vợ/chồng
# cùng đứng tên. KHÔNG thêm district/district1: trên form Quảng Trị đó là ô Phường/xã của người nộp / chủ hồ sơ.
NO_ASK = ("noidungyeucaugiaiquyet", "ProcedureDossierQuantity", "checkCitizen", "ndkethnicId", "ethnicId1", "test1",
          "test2")
