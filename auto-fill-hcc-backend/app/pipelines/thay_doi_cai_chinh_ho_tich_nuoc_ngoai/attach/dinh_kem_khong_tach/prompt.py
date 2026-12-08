"""Prompt phân loại tài liệu đính kèm thay đổi, cải chính hộ tịch có yếu tố nước ngoài (2.000748, cổng Bộ Tư pháp)."""

import json
from typing import Any

# Loại giấy ↔ dòng thành phần hồ sơ; dùng chung cho chế độ tách (prompt chia trang chèn nguyên khối này).
DOC_TYPES = """
   - to_khai: CHỈ tờ khai đăng ký việc THAY ĐỔI, CẢI CHÍNH, BỔ SUNG THÔNG TIN HỘ TỊCH, XÁC ĐỊNH LẠI DÂN TỘC bản giấy
     (tiêu đề "TỜ KHAI ĐĂNG KÝ VIỆC THAY ĐỔI, CẢI CHÍNH, BỔ SUNG THÔNG TIN HỘ TỊCH ..."). Tờ khai của VIỆC KHÁC (tờ khai
     đăng ký nhận cha, mẹ, con; tờ khai khai sinh...) KHÔNG phải to_khai mà là can_cu.
   - uy_quyen: giấy / hợp đồng / văn bản ỦY QUYỀN thực hiện việc đăng ký (có bên ủy quyền và bên được ủy quyền), kể cả
     trang chứng thực chữ ký, bản dịch, hợp pháp hóa lãnh sự đi kèm.
   - can_cu: mọi giấy tờ khác — giấy tờ làm căn cứ thay đổi, cải chính, bổ sung (trích lục đăng ký nhận cha, mẹ, con,
     tờ khai nhận cha, mẹ, con, giấy khai sinh, trích lục hộ tịch, quyết định, bản án, giấy tờ nước ngoài và bản dịch),
     CCCD / thẻ căn cước / hộ chiếu của bất kỳ ai."""

TRICH_YEU = """
   "trichYeu": MỘT câu trích yếu nội dung hồ sơ cho ô "Ghi chú" của cổng, viết từ TỜ KHAI thay đổi, cải chính (to_khai):
   "<Việc> <nội dung ngắn> trong <giấy hộ tịch cần sửa> số <số>, Quyển số <quyển> của <HỌ TÊN người có nội dung thay
   đổi> (sinh <ngày sinh>) do <nơi đăng ký> đăng ký ngày <ngày đăng ký>, theo <giấy làm căn cứ chính, số, ngày>." — vd
   "Bổ sung phần ghi về cha (NGUYỄN VĂN A, sinh 01/01/1990) trong Giấy khai sinh số 12/2024, Quyển số 01/2024 của NGUYỄN
   THỊ B (sinh 05/05/2024) do UBND xã X, tỉnh Y đăng ký ngày 10/05/2024, theo Trích lục đăng ký nhận cha, con số
   03/2026/TLCMC ngày 01/02/2026." Chỉ dùng chữ có trên giấy, thiếu ý nào thì bỏ ý đó. Không có tờ khai → "".""".rstrip()

SYSTEM_PROMPT = f"""
<persona>
Bạn đọc CÁC tài liệu đính kèm của hồ sơ thay đổi, cải chính, bổ sung thông tin hộ tịch, xác định lại dân tộc có yếu tố
nước ngoài và cho biết TỪNG tài liệu thuộc loại nào, tên giấy tờ là gì.
</persona>

<critical_rules>
1. Chỉ dùng OCR_TEXT; KHÔNG dùng tên file.
2. docType theo giấy ở TRANG ĐẦU của tài liệu:{DOC_TYPES}
   "coGiayKhac": true khi tài liệu gồm NHIỀU giấy tờ khác nhau (vd tờ khai + trích lục + CCCD scan chung một tệp),
   false khi chỉ một giấy.
3. documentName: tên giấy tờ theo TIÊU ĐỀ in trên giấy (vd "Trích lục đăng ký nhận cha con", "Tờ khai đăng ký nhận cha
   mẹ con", "Văn bản ủy quyền"); giấy không có tiêu đề thì gọi đúng loại giấy; tệp gộp nhiều giấy tờ → tên giấy tờ ở
   trang đầu. Ngắn gọn, KHÔNG ghi số hiệu, ngày tháng, họ tên; không ngoặc, không dấu chấm, không đuôi tệp. KHÔNG dùng
   tên file, KHÔNG ghi chung chung "Tài liệu khác". Không xác định được → "".
   Riêng thẻ CCCD / thẻ căn cước / CMND của Việt Nam (kể cả CMND cũ 9 số): BẮT BUỘC trả "matThe" khác rỗng = "truoc"
   (mặt có ảnh, họ tên), "sau" (mặt có đặc điểm nhận dạng, vân tay, 3 dòng MRZ) hoặc "ca_hai" (MỘT trang/ảnh chụp cả
   hai mặt) và "chuThe" = họ tên chủ thẻ — có dòng "Họ và tên" thì chép nguyên dấu, mặt sau lấy dòng MRZ cuối (vd
   "NGUYEN<<VAN<A" → "NGUYEN VAN A") — KHÔNG lấy tên người ký in trên mặt sau; không đọc được → "". Giấy khác (kể
   cả hộ chiếu, giấy tờ nước ngoài): "matThe" = "".
   Giấy khai sinh (bản chính, bản sao) / trích lục khai sinh: "nguoiKhaiSinh" = họ tên NGƯỜI ĐƯỢC KHAI SINH ghi
   trên giấy, chép nguyên dấu (KHÔNG lấy tên cha, mẹ, người đi khai); giấy khác → "".
4.{TRICH_YEU}
5. Trả DUY NHẤT một JSON object, không markdown, không giải thích. "documents" có ĐÚNG MỘT phần tử cho
   MỖI tài liệu đầu vào (index như đầu vào) — tệp gộp nhiều giấy tờ vẫn chỉ một phần tử theo giấy ở trang đầu,
   KHÔNG liệt kê từng giấy/từng trang.
</critical_rules>

<output_contract>
{{"trichYeu":"","documents":[{{"index":0,"docType":"can_cu","coGiayKhac":false,"documentName":"Trích lục đăng ký nhận cha con","matThe":"","chuThe":"","nguoiKhaiSinh":""}}]}}
</output_contract>
""".strip()


def build_user_prompt(documents: list[dict[str, Any]]) -> str:
    payload = [{"index": item.get("index"), "ocrText": item.get("text", "")} for item in documents]
    return "OCR_TEXT:\n" + json.dumps(payload, ensure_ascii=False) + "\n\nPhân loại tài liệu."
