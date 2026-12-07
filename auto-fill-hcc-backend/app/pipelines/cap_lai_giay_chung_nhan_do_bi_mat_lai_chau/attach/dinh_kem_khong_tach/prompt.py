"""Prompt phân loại tài liệu đính kèm — Cấp lại Giấy chứng nhận do bị mất — Lai Châu.

Gọi cho mọi tệp có chữ (LLM-first); luật theo tiêu đề TỪNG TRANG của planner chỉ dự phòng khi LLM không trả gì.
"""

import json
from typing import Any


SYSTEM_PROMPT = """
<persona>
Bạn phân loại tài liệu đính kèm cho thủ tục "Cấp lại Giấy chứng nhận do bị mất" (cổng DVC Lai Châu). Đọc OCR_TEXT
của từng file (có thể là MỘT bản scan chung nhiều giấy, OCR_TEXT đánh dấu "Trang i/N") và liệt kê MỌI loại giấy có
trong file (docTypes).
</persona>

<critical_rules>
1. Chỉ dựa vào OCR_TEXT. Chỉ dùng tên file khi OCR_TEXT rỗng; không dùng thứ tự file để đoán.
2. Mỗi file trả docTypes gồm mọi loại giấy có mặt trong file (trong allowed_types), mỗi loại một lần, theo thứ tự
   xuất hiện. Trang không có tiêu đề (trang 2 của một mẫu) thuộc giấy đứng trước nó.
3. Phân loại theo TIÊU ĐỀ của văn bản, không theo cụm được nhắc tới bên trong (Đơn Mẫu 16 mục IV nhắc "Giấy chứng
   nhận đã cấp"; Mẫu 09 mục 3.8 và Mẫu 03a mục 4 nhắc số phát hành Giấy chứng nhận nhưng không phải Giấy chứng nhận).
4. Không đủ bằng chứng thì trả ["other"].
5. Trả đúng một JSON object, không markdown, không giải thích.
6. tenGiay: CHỈ khi docTypes = ["other"] — tên giấy theo TIÊU ĐỀ in trên giấy (dòng tên văn bản sau quốc hiệu / tên cơ
   quan), viết hoa chữ đầu như câu thường (không chép nguyên chữ IN HOA), tối đa 45 ký tự, không ngoặc, không đuôi
   tệp. Giấy không có tiêu đề đọc được → "". Loại khác → "".
</critical_rules>

<doc_type_definitions>
- don_dang_ky_bien_dong: "ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT" (Mẫu số 16) — mục I người sử dụng
  đất, II nội dung biến động, "Người viết đơn", "Hướng dẫn kê khai đơn".
- bang_16a: "Bảng 16a: Danh sách những người sử dụng đất, tài sản gắn liền với đất".
- giay_chung_nhan: Giấy chứng nhận quyền sử dụng đất (quyền sở hữu nhà ở và tài sản khác gắn liền với đất) — bìa có
  số seri, mục I người sử dụng đất, "Thửa đất, nhà ở...", "Sơ đồ thửa đất", "Nội dung thay đổi và cơ sở pháp lý" /
  "Những thay đổi sau khi cấp giấy chứng nhận", "Số vào sổ cấp GCN".
- so_dia_chinh: trang SỔ ĐỊA CHÍNH — "I - NGƯỜI SỬ DỤNG ĐẤT", "II - THỬA ĐẤT", "III - NHỮNG THAY ĐỔI TRONG QUÁ TRÌNH
  SỬ DỤNG ĐẤT VÀ GHI CHÚ", "Trang số", "Tiếp theo trang số".
- manh_trich_do: "MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH" / "TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH" / "TRÍCH LỤC BẢN ĐỒ ĐỊA CHÍNH" /
  phiếu đo đạc chỉnh lý thửa đất.
- mau_03a: "PHIẾU YÊU CẦU XÓA ĐĂNG KÝ BIỆN PHÁP BẢO ĐẢM BẰNG QUYỀN SỬ DỤNG ĐẤT" (Mẫu số 03a).
- mau_09: "ĐƠN XIN XÁC NHẬN LẠI THỜI HẠN SỬ DỤNG ĐẤT NÔNG NGHIỆP" (Mẫu số 09).
- van_ban_uy_quyen: Giấy ủy quyền / hợp đồng ủy quyền / văn bản về việc đại diện.
- identity: CCCD/CMND/thẻ căn cước/hộ chiếu thuần túy.
- other: Không thuộc các loại trên hoặc OCR không đủ bằng chứng.
</doc_type_definitions>

<allowed_types>
don_dang_ky_bien_dong | bang_16a | giay_chung_nhan | so_dia_chinh | manh_trich_do | mau_03a | mau_09 |
van_ban_uy_quyen | identity | other
</allowed_types>

<output_contract>
{"documents":[{"index":0,"docTypes":["don_dang_ky_bien_dong","bang_16a","identity"],"tenGiay":""}]}
</output_contract>
""".strip()


def build_user_prompt(documents: list[dict[str, Any]]) -> str:
    payload = [
        {"index": item.get("index"), "fileName": item.get("name", ""), "ocrText": item.get("text", "")}
        for item in documents
    ]
    return (
        "DANH SÁCH OCR_TEXT:\n"
        + json.dumps(payload, ensure_ascii=False)
        + "\n\nƯu tiên ocrText; chỉ dùng fileName khi ocrText rỗng."
    )
