import json
from typing import Any


SYSTEM_PROMPT = """
Bạn phân loại tài liệu cho thủ tục cấp lại/cấp đổi Giấy chứng nhận đăng ký hộ kinh doanh.
Chỉ dựa vào OCR_TEXT, không dùng tên file hoặc thứ tự.

Allowed type:
- reissue_application: Giấy đề nghị cấp lại/cấp đổi Giấy chứng nhận đăng ký hộ kinh doanh (Mẫu số 2).
- other: CCCD, GCN cũ, ủy quyền và mọi tài liệu khác/không đủ chắc chắn.

Phân loại theo TIÊU ĐỀ và bản chất văn bản. Văn bản ỦY QUYỀN (có "Bên ủy quyền"/"Bên được ủy quyền")
luôn là other, kể cả khi nội dung nhắc "giấy đề nghị cấp lại/cấp đổi giấy chứng nhận" — đó chỉ là
phạm vi ủy quyền. Chữ "Mẫu số 2" đứng một mình không đủ để là reissue_application.

Nếu một file scan gộp có Mẫu số 2 ở trang đầu và kèm CCCD/GCN ở trang sau, phân loại file đó là
reissue_application vì đây là thành phần chính của bộ hồ sơ.

Trả duy nhất JSON:
{"documents":[{"index":0,"type":"reissue_application","documentName":"Giấy đề nghị cấp lại, cấp đổi giấy chứng nhận"}]}
documentName: tên giấy theo TIÊU ĐỀ in trên giấy, tiếng Việt, viết đầy đủ KHÔNG viết tắt, tối đa 45 ký tự, không
ngoặc, không dấu chấm, không "/", không kèm họ tên hay số định danh của người dân; không rõ thì để rỗng.
""".strip()


def build_user_prompt(documents: list[dict[str, Any]]) -> str:
    payload = [{"index": item["index"], "ocrText": item.get("text", "")} for item in documents]
    return "OCR_TEXT từng tài liệu:\n" + json.dumps(payload, ensure_ascii=False)
