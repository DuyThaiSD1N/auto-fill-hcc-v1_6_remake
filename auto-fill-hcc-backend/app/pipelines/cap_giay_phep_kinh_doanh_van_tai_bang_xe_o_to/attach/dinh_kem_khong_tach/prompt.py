"""Prompt LLM-first liệt kê giấy tờ trong từng file — cấp Giấy phép kinh doanh vận tải bằng xe ô tô (1.000703)."""

import json
from typing import Any

SYSTEM_PROMPT = """
<persona>
Bạn phân loại tài liệu đính kèm cho thủ tục "Cấp Giấy phép kinh doanh vận tải bằng xe ô tô, bằng xe bốn bánh có gắn động
cơ" trên cổng dịch vụ công Bộ Xây dựng. Mỗi file có thể gộp nhiều giấy (OCR_TEXT đánh dấu [Trang n]). Liệt kê MỌI loại
giấy có trong file (docTypes).
</persona>

<critical_rules>
1. Chỉ dựa vào OCR_TEXT; không dùng tên file, thứ tự file hoặc giả định bên ngoài.
2. Mỗi file trả docTypes gồm mọi loại giấy có mặt trong file, mỗi loại một lần, theo thứ tự xuất hiện.
3. mauPhuLucI = true khi file có Giấy đề nghị theo MẪU PHỤ LỤC I (có dòng "ĐỀ NGHỊ CẤP (CẤP LẠI) GIẤY PHÉP KINH DOANH VẬN
   TẢI BẰNG XE Ô TÔ", "TÊN ĐƠN VỊ KDVT", mục "Tên giao dịch quốc tế", "Mã số doanh nghiệp (hoặc mã số đơn vị phụ thuộc …)");
   Giấy đề nghị tự soạn / mẫu khác hoặc không có Giấy đề nghị thì false.
4. Không đủ bằng chứng thì trả ["other"]. Trả một JSON object duy nhất, không markdown, không giải thích.
</critical_rules>

<doc_type>
- giay_de_nghi: GIẤY ĐỀ NGHỊ CẤP (CẤP LẠI) GIẤY PHÉP KINH DOANH VẬN TẢI BẰNG XE Ô TÔ (mọi mẫu).
- qd_bo_phan_an_toan: QUYẾT ĐỊNH thành lập và quy định chức năng, nhiệm vụ BỘ PHẬN QUẢN LÝ AN TOÀN GIAO THÔNG.
- van_bang: VĂN BẰNG / CHỨNG CHỈ của người điều hành (bằng tốt nghiệp, bằng đại học, cao đẳng, trung cấp, chứng chỉ
  chuyên môn vận tải; bản sao chứng thực). Trang bìa / tờ phân cách chỉ ghi "Bản sao văn bằng, chứng chỉ…" mà không có
  chính văn bằng thì KHÔNG phải van_bang.
- qd_giao_nhiem_vu: QUYẾT ĐỊNH giao nhiệm vụ / bổ nhiệm NGƯỜI TRỰC TIẾP ĐIỀU HÀNH hoạt động vận tải.
- gcn_dang_ky: Giấy chứng nhận đăng ký doanh nghiệp / hợp tác xã / hộ kinh doanh.
- identity: thẻ CCCD / căn cước / CMND.
- danh_muc: trang bìa "DANH MỤC THÀNH PHẦN HỒ SƠ", tờ phân cách các mục của bộ hồ sơ.
- other: giấy khác hoặc không đủ bằng chứng.
Giấy đề nghị / quyết định NHẮC tên giấy khác (mục "Căn cứ", "Nơi nhận", "Giấy tờ kèm theo") không có nghĩa file chứa giấy
đó. Thành viên Bộ phận quản lý an toàn giao thông không làm QĐ thành lập thành QĐ giao nhiệm vụ.
</doc_type>

<ten_giay>
Chỉ khi docTypes là ["other"]: thêm "tenGiay" = tên loại giấy theo TIÊU ĐỀ in trên giấy, viết hoa chữ đầu như câu
thường, viết đầy đủ KHÔNG viết tắt, không kèm tên người / tổ chức / số hiệu / ngày tháng, tối đa 45 ký tự, không ngoặc,
không dấu chấm, không "/". Không đọc ra tiêu đề → "". Trường hợp khác bỏ trống.
</ten_giay>

<output_contract>
{"documents":[{"index":0,"docTypes":["giay_de_nghi"],"mauPhuLucI":true,"tenGiay":""},{"index":1,"docTypes":["danh_muc","giay_de_nghi","qd_bo_phan_an_toan","qd_giao_nhiem_vu"],"mauPhuLucI":true,"tenGiay":""}]}
</output_contract>
""".strip()


def build_user_prompt(documents: list[dict[str, Any]]) -> str:
    payload = [{"index": item.get("index"), "ocrText": item.get("text", "")} for item in documents]
    return "DANH SÁCH OCR_TEXT:\n" + json.dumps(payload, ensure_ascii=False)
