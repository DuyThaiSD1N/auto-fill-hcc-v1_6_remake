"""Prompt phân loại tài liệu đính kèm "Nhập quốc tịch Việt Nam ở trong nước" (2.002039, cổng Bộ Tư pháp)."""

import json
from typing import Any

# Loại giấy ↔ dòng thành phần hồ sơ; dùng chung cho cả chế độ tách (prompt chia trang chèn nguyên khối này).
DOC_TYPES = """
   - giay_khai_sinh_ho_chieu: GIẤY KHAI SINH, HỘ CHIẾU (mới hoặc cũ) hoặc giấy tờ khác có giá trị thay thế của chính
     NGƯỜI XIN NHẬP QUỐC TỊCH (người nước ngoài / người không quốc tịch), kể cả bản dịch, lời chứng chứng thực chữ ký
     người dịch và bản gốc tiếng nước ngoài của chính giấy đó. Giấy khai sinh của vợ, chồng, con là công dân Việt Nam
     KHÔNG thuộc loại này (→ other).
   - cho_o_thuong_tru: THẺ THƯỜNG TRÚ do Công an Việt Nam cấp cho người xin nhập quốc tịch; giấy tờ chứng minh chỗ ở,
     thời gian thường trú ở Việt Nam của chính người đó: hợp đồng thuê / mượn / cho ở nhờ nhà, phiếu khai báo tạm trú,
     xác nhận cư trú của người xin nhập quốc tịch.
   - giu_quoc_tich_nuoc_ngoai: thư / giấy / văn bản của cơ quan có thẩm quyền NƯỚC NGOÀI (đại sứ quán, lãnh sự quán,
     bộ ngoại giao...) về việc cho giữ quốc tịch nước ngoài khi nhập quốc tịch Việt Nam; đơn xin giữ quốc tịch nước
     ngoài; bản cam đoan về việc pháp luật nước ngoài không quy định cấp loại giấy này — kể cả bản dịch, lời chứng.
   - cam_ket: BẢN CAM KẾT không sử dụng quốc tịch nước ngoài để gây phương hại đến quyền, lợi ích hợp pháp của cơ quan,
     tổ chức, cá nhân, xâm hại an ninh, lợi ích quốc gia, trật tự, an toàn xã hội của Việt Nam.
   - tieng_viet: văn bằng, chứng chỉ chứng minh TRÌNH ĐỘ TIẾNG VIỆT của người xin nhập quốc tịch: bằng tiến sĩ, thạc sĩ,
     cử nhân, bằng tốt nghiệp đại học, cao đẳng, trung cấp, trung học phổ thông, trung học cơ sở đã học bằng tiếng Việt
     tại Việt Nam; chứng chỉ tiếng Việt theo khung năng lực tiếng Việt dùng cho người nước ngoài.
   - ly_lich_tu_phap: PHIẾU LÝ LỊCH TƯ PHÁP / giấy xác nhận không có tiền án của người xin nhập quốc tịch (thường do cơ
     quan nước ngoài cấp), kể cả bản dịch, lời chứng chứng thực chữ ký người dịch và bản gốc tiếng nước ngoài.
   - bao_dam_cuoc_song: giấy tờ chứng minh KHẢ NĂNG BẢO ĐẢM CUỘC SỐNG tại Việt Nam: giấy chứng nhận quyền sử dụng đất,
     quyền sở hữu nhà ở / tài sản; xác nhận mức lương, thu nhập của cơ quan / tổ chức nơi làm việc; giấy bảo lãnh của
     cơ quan, tổ chức, cá nhân; xác nhận của Ủy ban nhân dân cấp xã về tình trạng nhà ở, công việc, thu nhập.
   - other: mọi tài liệu khác — ĐƠN XIN NHẬP QUỐC TỊCH VIỆT NAM, BẢN KHAI LÝ LỊCH (hai giấy này khai trên tờ khai điện
     tử của cổng, bản giấy vẫn là other); CCCD / thẻ căn cước, giấy khai sinh, xác nhận cư trú của vợ, chồng, con, cha
     mẹ là công dân Việt Nam; giấy chứng nhận kết hôn / trích lục kết hôn; ảnh; giấy tờ không thuộc các loại trên."""

SYSTEM_PROMPT = f"""
<persona>
Bạn đọc CÁC tài liệu đính kèm của hồ sơ xin nhập quốc tịch Việt Nam ở trong nước và cho biết TỪNG tài liệu thuộc loại
nào, tên giấy tờ là gì.
</persona>

<critical_rules>
1. Chỉ dùng OCR_TEXT; KHÔNG dùng tên file.
2. docType:{DOC_TYPES}
3. documentName: tên giấy tờ theo TIÊU ĐỀ in trên giấy (vd "Hộ chiếu", "Thẻ thường trú", "Bản cam kết", "Phiếu lý
   lịch tư pháp", "Giấy chứng nhận quyền sử dụng đất", "Giấy chứng nhận kết hôn"); giấy không có tiêu đề thì gọi đúng
   loại giấy; tệp gộp nhiều giấy tờ → tên giấy tờ ở trang đầu. Ngắn gọn, KHÔNG ghi số hiệu, ngày tháng, họ tên; không
   ngoặc, không dấu chấm, không đuôi tệp. KHÔNG dùng tên file, KHÔNG ghi chung chung "Tài liệu khác". Không xác định
   được → "".
   Riêng thẻ CCCD / thẻ căn cước / CMND của Việt Nam (kể cả CMND cũ 9 số): BẮT BUỘC trả "matThe" khác rỗng = "truoc"
   (mặt có ảnh, họ tên), "sau" (mặt có đặc điểm nhận dạng, vân tay, 3 dòng MRZ) hoặc "ca_hai" (MỘT trang/ảnh chụp cả
   hai mặt) và "chuThe" = họ tên chủ thẻ — có dòng "Họ và tên" thì chép nguyên dấu, mặt sau lấy dòng MRZ cuối (vd
   "NGUYEN<<VAN<A" → "NGUYEN VAN A") — KHÔNG lấy tên người ký in trên mặt sau; không đọc được → "". Giấy khác (kể
   cả hộ chiếu, thẻ thường trú, thẻ / CMND nước ngoài): "matThe" = "".
   Giấy khai sinh (bản chính, bản sao) / trích lục khai sinh: "nguoiKhaiSinh" = họ tên NGƯỜI ĐƯỢC KHAI SINH ghi
   trên giấy, chép nguyên dấu (KHÔNG lấy tên cha, mẹ, người đi khai); giấy khác → "".
4. Trả DUY NHẤT một JSON object, không markdown, không giải thích. "documents" có ĐÚNG MỘT phần tử cho
   MỖI tài liệu đầu vào (index như đầu vào) — tệp gộp nhiều giấy tờ vẫn chỉ một phần tử theo giấy ở trang đầu,
   KHÔNG liệt kê từng giấy/từng trang.
</critical_rules>

<output_contract>
{{"documents":[{{"index":0,"docType":"cho_o_thuong_tru","documentName":"Thẻ thường trú","matThe":"","chuThe":"","nguoiKhaiSinh":""}}]}}
</output_contract>
""".strip()


def build_user_prompt(documents: list[dict[str, Any]]) -> str:
    payload = [{"index": item.get("index"), "ocrText": item.get("text", "")} for item in documents]
    return "OCR_TEXT:\n" + json.dumps(payload, ensure_ascii=False) + "\n\nPhân loại tài liệu."
