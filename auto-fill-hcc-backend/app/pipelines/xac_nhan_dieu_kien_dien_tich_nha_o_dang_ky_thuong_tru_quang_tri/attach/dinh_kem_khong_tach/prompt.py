"""Prompt LLM-first liệt kê giấy tờ trong từng file — xác nhận điều kiện diện tích nhà ở để đăng ký thường trú (1.013314,
cổng Quảng Trị)."""

import json
from typing import Any

# Dùng chung cho chế độ tách (dinh_kem_tach/prompt.py).
DOC_TYPE_DEFINITIONS = """
<doc_type>
- to_khai: TỜ KHAI "Xác nhận tình trạng chỗ ở hợp pháp, diện tích nhà ở tối thiểu để đăng ký thường trú, đăng ký tạm trú"
  (Mẫu số 02) đang nộp: "I. THÔNG TIN NGƯỜI ĐỀ NGHỊ", "II. THÔNG TIN VỀ CHỖ Ở HỢP PHÁP", "III. NỘI DUNG ĐỀ NGHỊ … XÁC
  NHẬN", "Người đề nghị"; kể cả trang 2 "XÁC NHẬN CỦA ỦY BAN NHÂN DÂN …" còn để trống.
- gcn: Giấy chứng nhận quyền sử dụng đất / quyền sở hữu nhà ở và tài sản gắn liền với đất (sổ đỏ, sổ hồng; bản gốc hoặc bản
  sao chứng thực) của chỗ ở, kể cả trang bìa, thửa đất, sơ đồ và "Những thay đổi sau khi cấp".
- giay_to_cho_o: giấy tờ khác chứng minh chỗ ở hợp pháp — ĐƠN XIN XÁC NHẬN CÓ NHÀ Ở cũ ĐÃ ĐƯỢC UBND / cán bộ địa chính xác
  nhận (dùng để đăng ký tạm trú trước đây), hợp đồng thuê / mượn / cho ở nhờ, văn bản đồng ý cho ở nhờ, hợp đồng mua bán /
  tặng cho nhà ở, giấy phép xây dựng, quyết định giao / cấp nhà ở.
- authorization: GIẤY ỦY QUYỀN / hợp đồng ủy quyền (bên ủy quyền – bên được ủy quyền), kể cả trang lời chứng.
- identity: thẻ CCCD / căn cước / CMND / hộ chiếu (một hoặc hai mặt).
- other: giấy khác hoặc không đủ bằng chứng.
Đơn cũ đã có chữ ký, dấu xác nhận của UBND là giay_to_cho_o, KHÔNG phải to_khai. Tờ khai nhắc "Diện tích thửa đất" vẫn là
to_khai — phải thấy chính trang Giấy chứng nhận mới tính gcn. Giấy chứng nhận ghi "CMND số" vẫn là gcn, không phải identity.
</doc_type>
""".strip()

SYSTEM_PROMPT = f"""
<persona>
Bạn phân loại tài liệu đính kèm cho thủ tục "Xác nhận về điều kiện diện tích bình quân nhà ở để đăng ký thường trú vào chỗ
ở do thuê, mượn, ở nhờ; nhà ở, đất ở không có tranh chấp" trên cổng dịch vụ công tỉnh Quảng Trị. Mỗi file có thể gộp nhiều
giấy (OCR_TEXT đánh dấu [Trang n]). Liệt kê MỌI loại giấy có trong file (docTypes).
</persona>

<critical_rules>
1. Chỉ dựa vào OCR_TEXT; không dùng tên file, thứ tự file hoặc giả định bên ngoài.
2. Mỗi file trả docTypes gồm mọi loại giấy có mặt trong file, mỗi loại một lần, theo thứ tự xuất hiện.
3. PHẢI trả đúng một mục cho MỖI index đầu vào. Không đủ bằng chứng thì trả ["other"].
4. Trả một JSON object duy nhất, không markdown, không giải thích.
5. tenGiay: CHỈ khi docTypes là ["other"] — tên giấy theo TIÊU ĐỀ in trên giấy (dòng tên văn bản sau quốc hiệu /
   tên cơ quan), viết hoa chữ đầu như câu thường (không chép nguyên chữ IN HOA), tối đa 45 ký tự, không ngoặc, không
   đuôi tệp. Giấy không có tiêu đề đọc được → "". docTypes có loại khác → "".
</critical_rules>

{DOC_TYPE_DEFINITIONS}

<output_contract>
{{"documents":[{{"index":0,"docTypes":["to_khai"],"tenGiay":""}},{{"index":1,"docTypes":["giay_to_cho_o"],"tenGiay":""}},{{"index":2,"docTypes":["gcn"],"tenGiay":""}}]}}
</output_contract>
""".strip()


def build_user_prompt(documents: list[dict[str, Any]]) -> str:
    payload = [{"index": item.get("index"), "ocrText": item.get("text", "")} for item in documents]
    return "DANH SÁCH OCR_TEXT:\n" + json.dumps(payload, ensure_ascii=False)
