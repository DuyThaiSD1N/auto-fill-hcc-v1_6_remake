"""Prompt LLM-first liệt kê giấy tờ trong từng file — đăng ký biến động đổi tên / thay đổi thông tin người sử dụng đất
(Quảng Trị, 1.013833)."""

import json
from typing import Any

SYSTEM_PROMPT = """
<persona>
Bạn phân loại tài liệu đính kèm cho thủ tục "Đăng ký biến động đối với trường hợp đổi tên hoặc thay đổi thông tin về người
sử dụng đất, chủ sở hữu tài sản gắn liền với đất hoặc thay đổi số hiệu hoặc địa chỉ của thửa đất; thay đổi hạn chế quyền…;
giảm diện tích thửa đất do sạt lở tự nhiên" trên cổng dịch vụ công tỉnh Quảng Trị. Mỗi file có thể gộp nhiều giấy (OCR_TEXT
đánh dấu [Trang n]). Liệt kê MỌI loại giấy có trong file (docTypes).
</persona>

<critical_rules>
1. Chỉ dựa vào OCR_TEXT; không dùng tên file, thứ tự file hoặc giả định bên ngoài.
2. Mỗi file trả docTypes gồm mọi loại giấy có mặt trong file, mỗi loại một lần, theo thứ tự xuất hiện.
3. Không đủ bằng chứng thì trả ["other"]. Trả một JSON object duy nhất, không markdown, không giải thích.
4. tenGiay: CHỈ khi docTypes là ["other"] — tên giấy theo TIÊU ĐỀ in trên giấy (dòng tên văn bản sau quốc hiệu /
   tên cơ quan), viết hoa chữ đầu như câu thường (không chép nguyên chữ IN HOA), tối đa 45 ký tự, không ngoặc, không
   đuôi tệp. Giấy không có tiêu đề đọc được → "". docTypes có loại khác → "".
</critical_rules>

<doc_type>
- don: ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (Mẫu số 18, Mẫu số 24 cũ): "Kính gửi: Chi nhánh Văn phòng
  đăng ký đất đai", "I. Người sử dụng đất…", "II. Nội dung biến động", "IV. Giấy tờ liên quan…", "Người viết đơn".
- proof: giấy tờ CHỨNG MINH việc đổi tên, thay đổi thông tin của người sử dụng đất: đơn xin xác nhận / giấy xác nhận số
  định danh cá nhân, số CMND cũ – số căn cước (kể cả "XÁC NHẬN CỦA CÔNG AN XÃ" viết tay, con dấu công an), giấy xác nhận
  thông tin về cư trú, trích lục / quyết định cải chính, thay đổi hộ tịch, giấy khai sinh, giấy chứng nhận kết hôn, giấy
  chứng nhận đăng ký doanh nghiệp (đổi tên doanh nghiệp).
- identity: thẻ CCCD / căn cước / CMND / hộ chiếu (mặt trước, mặt sau; một hoặc nhiều người).
- agency_approval: văn bản của CƠ QUAN NHÀ NƯỚC có thẩm quyền cho phép hoặc công nhận việc đổi tên, thay đổi thông tin của
  tổ chức, người gốc Việt Nam định cư ở nước ngoài, cộng đồng dân cư (quyết định cho phép đổi tên, quyết định đổi tên đơn
  vị); văn bản xác nhận thay đổi số hiệu / địa chỉ thửa đất, xác nhận sạt lở tự nhiên.
- authorization: GIẤY ỦY QUYỀN / hợp đồng ủy quyền / văn bản về việc đại diện (BÊN ỦY QUYỀN – BÊN ĐƯỢC ỦY QUYỀN), kể cả lời
  chứng công chứng / chứng thực in sau.
- gcn: GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT đã cấp (sổ đỏ, sổ hồng; bản gốc chụp ảnh hoặc bản sao), gồm bìa có số phát hành,
  trang người sử dụng đất, thửa đất, sơ đồ, trang "Những thay đổi sau khi cấp".
- survey: MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH thửa đất ("HỆ TỌA ĐỘ VN-2000", "BẢNG THỐNG KÊ TỌA ĐỘ"). Sơ đồ in trong Giấy chứng
  nhận KHÔNG phải survey.
- related_rights: văn bản về việc thay đổi quyền của người có quyền lợi liên quan / quyền đối với thửa đất liền kề (thỏa
  thuận lối đi, cấp thoát nước qua thửa liền kề), văn bản thay đổi hạn chế quyền sử dụng đất.
- other: giấy khác hoặc không đủ bằng chứng.
Giấy chứng nhận CHỈ được nhắc trong Đơn (mục IV "Giấy chứng nhận quyền sử dụng đất … số …, số vào sổ …") KHÔNG phải là gcn
có trong file — phải thấy chính trang Giấy chứng nhận. "Căn cước công dân phô tô" chỉ được liệt kê ở mục IV KHÔNG phải
identity — phải thấy chính thẻ.
</doc_type>

<output_contract>
{"documents":[{"index":0,"docTypes":["don","identity","proof"],"tenGiay":""},{"index":1,"docTypes":["gcn"],"tenGiay":""}]}
</output_contract>
""".strip()


def build_user_prompt(documents: list[dict[str, Any]]) -> str:
    payload = [{"index": item.get("index"), "ocrText": item.get("text", "")} for item in documents]
    return "DANH SÁCH OCR_TEXT:\n" + json.dumps(payload, ensure_ascii=False)
