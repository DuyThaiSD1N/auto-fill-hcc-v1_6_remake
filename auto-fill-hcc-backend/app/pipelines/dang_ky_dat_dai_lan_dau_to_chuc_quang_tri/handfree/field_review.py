"""Bổ sung ô còn trống trên tờ khai đăng ký đất đai, cấp GCN lần đầu đối với tổ chức (1.012753) — cổng iGate Quảng Trị
(cùng template Form.io với các thủ tục đất đai Quảng Trị)."""

PROCEDURE_KEYS = ("dang-ky-dat-dai-lan-dau-to-chuc-quang-tri",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()

# Như 1.013949 Quảng Trị, thêm các ô của eform "phải nộp tiền" mà người dân không tự khai: phần ghi của người nhận hồ sơ
# (số / quyển / ngày tiếp nhận), số vào sổ / số phát hành / ngày cấp GCN (đăng ký lần đầu chưa có GCN), ngày ký đơn do cổng
# gán. KHÔNG thêm district/district1: trên form Quảng Trị đó là ô Phường/xã của người nộp / chủ hồ sơ.
NO_ASK = ("noidungyeucaugiaiquyet", "ProcedureDossierQuantity", "checkCitizen", "ndkethnicId", "ethnicId1", "test1",
          "test2", "textField1", "textField2", "textNgay", "textThang", "textNam", "textField5", "textField6",
          "textField7", "textArea", "textNgay1", "textThang2", "textNam3", "ndkbirthDateStr")
