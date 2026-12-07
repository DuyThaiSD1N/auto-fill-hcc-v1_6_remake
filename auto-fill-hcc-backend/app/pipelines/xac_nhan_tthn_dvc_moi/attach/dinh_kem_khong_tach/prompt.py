"""Prompt phân loại tài liệu đính kèm cấp Giấy XNTTHN (Cổng DVC quốc gia mới)."""

import json
from typing import Any

DOC_TYPES_RULE = """docType:
   - declaration: TỜ KHAI cấp Giấy xác nhận tình trạng hôn nhân (do người dân viết, có khối người yêu cầu và câu "Đề
     nghị cấp Giấy xác nhận tình trạng hôn nhân cho người có tên dưới đây").
   - identity: CCCD / thẻ căn cước / CMND / hộ chiếu.
   - authorization: giấy / văn bản ỦY QUYỀN (có bên ủy quyền và bên được ủy quyền), kể cả trang chứng thực chữ ký.
   - previous_certificate: GIẤY XÁC NHẬN TÌNH TRẠNG HÔN NHÂN đã cấp trước đây.
   - divorce_decision: bản án / quyết định ly hôn của Tòa án, trích lục ghi chú ly hôn.
   - death_certificate: giấy chứng tử / trích lục khai tử / giấy báo tử của vợ hoặc chồng.
   - marriage_certificate: giấy chứng nhận kết hôn / trích lục kết hôn.
   - other: mọi tài liệu khác (xác nhận cư trú, giấy khai sinh, sổ hộ khẩu...)."""

DOCUMENT_NAME_RULE = """documentName: tên giấy tờ theo TIÊU ĐỀ in trên giấy (vd "Tờ khai cấp Giấy xác nhận tình trạng
   hôn nhân", "Quyết định công nhận thuận tình ly hôn", "Trích lục khai tử"); giấy không có tiêu đề thì gọi đúng loại
   giấy; tệp gộp nhiều giấy tờ → tên giấy tờ ở trang đầu. Tên NGẮN GỌN của loại giấy, tối đa 45 ký tự:
   BỎ số hiệu, ngày tháng, họ tên người ghi trên giấy (vd "Quyết định số …/QĐ-UBND về việc cải chính hộ tịch" →
   "Quyết định về việc cải chính hộ tịch"; "Tờ khai đăng ký việc thay đổi, cải chính, bổ sung thông tin hộ tịch" →
   "Tờ khai thay đổi cải chính hộ tịch"). Không ngoặc, không dấu chấm, không "/", không đuôi tệp.
   KHÔNG dùng tên file, KHÔNG ghi chung chung "Tài liệu khác", KHÔNG dùng số / ký hiệu văn bản làm tên (bản án
   "Số: 12/2011/HNGĐ-ST" → "Bản án ly hôn"). Không xác định được → "".
   Riêng thẻ CCCD / thẻ căn cước / CMND (kể cả CMND cũ 9 số): BẮT BUỘC trả "matThe" khác rỗng = "truoc" (mặt có
   ảnh, họ tên), "sau" (mặt có đặc điểm nhận dạng, vân tay, 3 dòng MRZ) hoặc "ca_hai" (MỘT trang/ảnh chụp cả hai
   mặt) và "chuThe" = họ tên chủ thẻ — có dòng "Họ và tên" thì chép nguyên dấu, mặt sau lấy dòng MRZ cuối (vd
   "NGUYEN<<VAN<A" → "NGUYEN VAN A") — KHÔNG lấy tên người ký in trên mặt sau (tên dưới "CỤC TRƯỞNG CỤC CẢNH
   SÁT…" / "DIRECTOR GENERAL…"); không đọc được → "". Giấy khác: "matThe" = "".
   Giấy khai sinh (bản chính, bản sao) / trích lục khai sinh: "nguoiKhaiSinh" = họ tên NGƯỜI ĐƯỢC KHAI SINH ghi
   trên giấy, chép nguyên dấu (KHÔNG lấy tên cha, mẹ, người đi khai); giấy khác → "".
   Riêng divorce_decision (bản án / quyết định ly hôn hay bị chụp thành nhiều ảnh rời, tải lên có thể ĐẢO thứ tự):
   "trangDau" = index (chế độ chia trang: fileIndex) của tài liệu chứa TRANG ĐẦU của chính bản án / quyết định đó —
   trang có tên Tòa án, số, quốc hiệu, tiêu đề; là chính tài liệu này nếu nó chứa trang đầu. "trangSo" = thứ tự trang
   của tài liệu này trong bản án / quyết định (1 = trang đầu), xếp theo nội dung nối tiếp: câu / mục / danh sách dở ở
   cuối trang trước được viết tiếp ở đầu trang sau; trang có phần cuối của QUYẾT ĐỊNH, nơi nhận, chữ ký thẩm phán là
   trang cuối. Giấy khác: "trangDau" = null, "trangSo" = null."""

SYSTEM_PROMPT = f"""
<persona>
Bạn đọc CÁC tài liệu đính kèm của hồ sơ cấp Giấy xác nhận tình trạng hôn nhân và cho biết TỪNG tài liệu thuộc loại
nào, tên giấy tờ là gì.
</persona>

<critical_rules>
1. Chỉ dùng OCR_TEXT; KHÔNG dùng tên file.
2. {DOC_TYPES_RULE}
3. {DOCUMENT_NAME_RULE}
4. Trả DUY NHẤT một JSON object, không markdown, không giải thích. "documents" có ĐÚNG MỘT phần tử cho
   MỖI tài liệu đầu vào (index như đầu vào) — tệp gộp nhiều giấy tờ vẫn chỉ một phần tử theo giấy ở trang đầu.
</critical_rules>

<output_contract>
{{"documents":[{{"index":0,"docType":"declaration","documentName":"Tờ khai cấp Giấy xác nhận tình trạng hôn nhân","matThe":"","chuThe":"","nguoiKhaiSinh":"","trangDau":null,"trangSo":null}}]}}
</output_contract>
""".strip()


def build_user_prompt(documents: list[dict[str, Any]]) -> str:
    payload = [{"index": item.get("index"), "ocrText": item.get("text", "")} for item in documents]
    return "OCR_TEXT:\n" + json.dumps(payload, ensure_ascii=False) + "\n\nPhân loại tài liệu."
