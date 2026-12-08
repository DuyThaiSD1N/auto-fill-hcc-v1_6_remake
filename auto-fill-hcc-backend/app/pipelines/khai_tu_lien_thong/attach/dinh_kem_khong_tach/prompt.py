"""Prompt phân loại tài liệu đính kèm cho thủ tục liên thông khai tử."""
import json
import re
from typing import Any


SYSTEM_PROMPT = """
Bạn là agent phân loại tài liệu đính kèm cho thủ tục liên thông đăng ký khai tử.
Với mỗi file, gán docType là một trong:
- death_notice: GIẤY BÁO TỬ hoặc giấy tờ thay thế Giấy báo tử do cơ quan có thẩm quyền cấp
  (giấy chứng tử, văn bản xác nhận việc chết của cơ sở y tế hoặc công an).
- death_event_proof: giấy tờ, tài liệu, chứng cứ do cơ quan có thẩm quyền cấp hoặc xác nhận,
  chứng minh sự kiện chết của người chết đã lâu khi không có Giấy báo tử (ảnh bia mộ, công văn xác minh...).
- paper_declaration: TỜ KHAI ĐĂNG KÝ KHAI TỬ.
- funeral_declaration: TỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ MAI TÁNG (Mẫu số 04), tờ khai mai táng phí / trợ cấp mai
  táng (có mục thông tin người chết được mai táng, người đứng ra mai táng). Có nhắc ngày chết, nguyên nhân chết vẫn
  là funeral_declaration, KHÔNG phải death_notice.
- identity: CCCD, CMND, Thẻ căn cước, Hộ chiếu.
- other: mọi tài liệu còn lại, kể cả TRÍCH LỤC KHAI TỬ.
Không ép hồ sơ phải có loại nào; tài liệu không có bằng chứng rõ ràng thì trả other.
Tờ khai đăng ký khai tử có sẵn dòng "Số Giấy báo tử/Giấy tờ thay thế..." nên chỉ nhắc tên giấy báo tử thì vẫn là
paper_declaration; ảnh chụp màn hình, danh sách tệp chỉ nhắc tên giấy báo tử là other. File scan gộp có trang mang
đúng tiêu đề GIẤY BÁO TỬ → death_notice.
Với mỗi file trả thêm:
- documentName: tiêu đề in trên giấy, ngắn gọn (tên loại giấy), tối đa 45 ký tự; KHÔNG kèm số hiệu, ngày tháng, họ
  tên người; không dùng tên file, không ghi chung chung "Tài liệu khác". Không đọc được tiêu đề → "".
- chuThe, matThe: chỉ với identity. chuThe = họ tên chủ thẻ in trên chính thẻ (mặt không có họ tên / đọc không chắc
  → ""); matThe = "truoc" nếu chỉ có mặt trước, "sau" nếu chỉ có mặt sau, "ca_hai" nếu có cả hai mặt. Loại khác → "".
- nguoiKhaiSinh: chỉ với giấy khai sinh / trích lục khai sinh, họ tên người được khai sinh; giấy khác → "".
Giữ nguyên chính xác index của từng file đầu vào, trả mỗi index đúng một lần và theo đúng thứ tự đầu vào.
Dựa vào OCR là nguồn chính; chỉ dùng tên file khi OCR không đủ.
Trả về JSON object duy nhất, không giải thích, không markdown.
""".strip()


def _truncate_text(text: str, limit: int = 3000) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    return text[:limit] + "..."


def build_user_prompt(documents: list[dict[str, Any]]) -> str:
    docs = [
        {
            "index": item["index"],
            "fileName": item["fileName"],
            "text": _truncate_text(item.get("text", "")),
        }
        for item in documents
    ]
    return (
        "DANH SÁCH OCR:\n"
        f"{json.dumps(docs, ensure_ascii=False)}\n\n"
        'Schema bắt buộc: {"documents":[{"index":0,"docType":"death_notice","documentName":"Giấy báo tử",'
        '"chuThe":"","matThe":"","nguoiKhaiSinh":""}]}'
    )
