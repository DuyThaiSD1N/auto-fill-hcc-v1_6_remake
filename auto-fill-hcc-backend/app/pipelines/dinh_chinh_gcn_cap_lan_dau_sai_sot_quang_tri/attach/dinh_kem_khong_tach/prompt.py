"""Prompt LLM-first liệt kê giấy tờ trong từng file — đính chính Giấy chứng nhận đã cấp lần đầu có sai sót (Quảng Trị)."""

import json
from typing import Any

# Dùng chung cho chế độ tách (dinh_kem_tach/prompt.py).
DOC_TYPE_DEFINITIONS = """
<doc_type>
- don_bien_dong: ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT do người dân khai (Mẫu số 14, 18, 11/ĐK hoặc
  không ghi mẫu): "Kính gửi", "Người sử dụng đất, chủ sở hữu tài sản", "Nội dung biến động", "Người viết đơn"; kể cả
  trang "Hướng dẫn kê khai đơn" in kèm.
- gcn: GIẤY CHỨNG NHẬN ĐÃ CẤP (bị đính chính) — Giấy chứng nhận quyền sử dụng đất / quyền sở hữu nhà ở (sổ đỏ, sổ hồng;
  bản gốc chụp ảnh hoặc bản sao chứng thực), gồm bìa có số seri, trang "Chứng nhận", sơ đồ thửa đất, trang "Những thay
  đổi sau khi cấp".
- authorization: GIẤY ỦY QUYỀN / hợp đồng ủy quyền (BÊN ỦY QUYỀN – BÊN ĐƯỢC ỦY QUYỀN), kể cả trang "Lời chứng của công
  chứng viên" in sau.
- chung_minh_sai_sot: GIẤY TỜ CHỨNG MINH thông tin đúng để đối chiếu với thông tin sai trên Giấy chứng nhận: đơn cam kết
  tài sản, biên bản làm việc xác định nguyên nhân / nội dung sai sót, giấy khai sinh, giấy chứng nhận kết hôn, trích lục
  hộ tịch, quyết định / giấy xác nhận của cơ quan có thẩm quyền, hợp đồng chuyển nhượng, tặng cho, trích đo.
- identity: thẻ CCCD / căn cước / CMND (mặt trước, mặt sau; một hoặc nhiều người), giấy xác nhận số định danh.
- other: giấy khác hoặc không đủ bằng chứng.
Một giấy CHỈ được nhắc trong Đơn ("Giấy tờ … nộp kèm theo đơn này", số Giấy chứng nhận) không phải là giấy có trong file —
phải thấy chính trang giấy đó. Đơn / đơn cam kết có dẫn số Giấy chứng nhận vẫn là don_bien_dong / chung_minh_sai_sot.
</doc_type>
""".strip()

SYSTEM_PROMPT = f"""
<persona>
Bạn phân loại tài liệu đính kèm cho thủ tục "Đính chính Giấy chứng nhận đã cấp lần đầu có sai sót" trên cổng dịch vụ công
tỉnh Quảng Trị. Mỗi file có thể là MỘT bản scan gộp nhiều giấy (OCR_TEXT đánh dấu [Trang n]). Liệt kê MỌI loại giấy có
trong file (docTypes).
</persona>

<critical_rules>
1. Chỉ dựa vào OCR_TEXT; không dùng tên file, thứ tự file hoặc giả định bên ngoài.
2. Mỗi file trả docTypes gồm mọi loại giấy có mặt trong file, mỗi loại một lần, theo thứ tự xuất hiện.
3. Không đủ bằng chứng thì trả ["other"]. Trả một JSON object duy nhất, không markdown, không giải thích.
4. tenGiay: CHỈ khi docTypes là ["other"] — tên giấy theo TIÊU ĐỀ in trên giấy (dòng tên văn bản sau quốc hiệu /
   tên cơ quan), viết hoa chữ đầu như câu thường (không chép nguyên chữ IN HOA), tối đa 45 ký tự, không ngoặc, không
   đuôi tệp. Giấy không có tiêu đề đọc được → "". docTypes có loại khác → "".
</critical_rules>

{DOC_TYPE_DEFINITIONS}

<output_contract>
{{"documents":[{{"index":0,"docTypes":["don_bien_dong","chung_minh_sai_sot","authorization","gcn","identity"],"tenGiay":""}},{{"index":1,"docTypes":["gcn"],"tenGiay":""}}]}}
</output_contract>
""".strip()


def build_user_prompt(documents: list[dict[str, Any]]) -> str:
    payload = [{"index": item.get("index"), "ocrText": item.get("text", "")} for item in documents]
    return "DANH SÁCH OCR_TEXT:\n" + json.dumps(payload, ensure_ascii=False)
