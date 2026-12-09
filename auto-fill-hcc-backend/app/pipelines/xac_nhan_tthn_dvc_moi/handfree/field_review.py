"""Bổ sung ô còn trống trên form SurveyJS cấp Giấy xác nhận tình trạng hôn nhân (dichvucong.gov.vn/nop-ho-so).

Ô bắt buộc lấy theo chính cổng (isRequired / dấu "*" ở nhãn) nên không khai thêm. Ô đọc theo các câu đang hiện
trên trang: chọn tình trạng hôn nhân, mục đích, loại / nơi cư trú xong thì các ô chi tiết tương ứng hiện ra và
được hỏi tiếp ở lượt sau.
"""

PROCEDURE_KEYS = ("xac-nhan-tinh-trang-hon-nhan",)

REQUIRED = ()

# Kính gửi (engine dựng theo xã của tài khoản quầy) và khối "Địa điểm, ngày lập tờ khai" (Tại, Ngày, Tháng,
# Năm) — không phải thông tin của công dân.
NO_ASK = ("citizenField27", "citizenField29", "citizenField78", "citizenField71", "citizenField72")

# Số lượng bản sao: cổng / engine để sẵn 0 trước khi có ai hỏi → còn 0 thì vẫn tô đỏ và hỏi.
ZERO_IS_EMPTY = ("citizenField70",)

# Sửa tự do (thử trên 5 thủ tục tư pháp trang mới, 09/12/2026): điền xong, công dân nói / gõ "sửa ô X là …" bất cứ lúc
# nào trước khi nộp → trợ lý sửa đúng ô đó bằng agent điều phối + chuyên môn của vòng bản 2 (chat/field_review, extension
# cờ supportsFieldFreeEdit). Vòng "Bổ sung ô còn thiếu" vẫn là bản 1 (không khai FIELD_REVIEW_V2).
FREE_EDIT = True

# Sửa tự do: cách người dân gọi các phần của tờ khai (agent điều phối tìm đúng phần khi công dân sửa ô).
VOCABULARY = """- "người cần xác nhận", "người được xác nhận", "tôi", "bản thân" = phần thông tin người được cấp Giấy xác nhận tình
  trạng hôn nhân.
- "chồng", "vợ", "chồng cũ", "vợ cũ" = các ô thông tin vợ / chồng trong phần tình trạng hôn nhân.
- "mục đích", "để làm gì", "dùng vào việc" = ô mục đích sử dụng giấy xác nhận."""
