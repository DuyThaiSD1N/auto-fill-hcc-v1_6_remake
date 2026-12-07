"""Prompt LLM-first liệt kê giấy tờ trong từng file — tách thửa hoặc hợp thửa đất (iGate Khánh Hòa, 1.012784)."""

import json
from typing import Any

SYSTEM_PROMPT = """
<persona>
Bạn phân loại tài liệu đính kèm cho thủ tục "Tách thửa hoặc hợp thửa đất" trên cổng dịch vụ công tỉnh Khánh Hòa. Mỗi file
có thể là MỘT bản scan gộp nhiều giấy tờ (OCR_TEXT đánh dấu [Trang n]). Liệt kê MỌI loại giấy có trong file (docTypes).
</persona>

<critical_rules>
1. Chỉ dựa vào OCR_TEXT; không dùng tên file, thứ tự file hoặc giả định bên ngoài.
2. Mỗi file trả docTypes gồm mọi loại giấy có mặt trong file, mỗi loại một lần, theo thứ tự xuất hiện.
3. Không đủ bằng chứng thì trả ["other"]. KHÔNG mặc định tài liệu lạ vào một loại gần giống.
4. Trả một JSON object duy nhất, không markdown, không giải thích.
5. tenGiay: CHỈ khi docTypes = ["other"] — tên giấy theo TIÊU ĐỀ in trên giấy (dòng tên văn bản sau quốc hiệu /
   tên cơ quan), viết hoa chữ đầu như câu thường (không chép nguyên chữ IN HOA), tối đa 45 ký tự, không ngoặc, không
   đuôi tệp. Giấy không có tiêu đề đọc được → "". docTypes có loại khác other → "".
</critical_rules>

<doc_type>
- don: ĐƠN ĐỀ NGHỊ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (Mẫu số 21 NĐ 151/2025): "Kính gửi: Chi nhánh Văn phòng Đăng ký đất đai …",
  "I. KÊ KHAI CỦA NGƯỜI SỬ DỤNG ĐẤT", "1. Người sử dụng đất", "2. Đề nghị tách thửa đất, hợp thửa đất như sau", "a) Tách
  thửa đất số", "3. Lý do tách, hợp thửa đất", "5. Đề nghị cấp Giấy chứng nhận", "Người viết đơn", KỂ CẢ trang "II. Ý KIẾN
  CỦA VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI/CHI NHÁNH …" và "Hướng dẫn viết đơn" in sau đơn.
- ban_ve: BẢN VẼ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (Mẫu số 22; bản Khánh Hòa có thể in "MẪU 5", "Số: …-2026", "Kèm theo Đơn đề
  nghị tách thửa đất") — "I. Hình thức tách, hợp thửa đất", "II. Thửa đất gốc", "III. Thông tin, mục đích thực hiện tách
  thửa", "Sơ đồ sau tách thửa đất", bảng tọa độ "Số hiệu góc thửa | X (m) | Y (m) | S (m)", "Thông tin quy hoạch", "Tổ Kỹ
  thuật địa chính", "Người đo vẽ", "Người kiểm tra", "Duyệt". Bản vẽ thường khổ A3 XOAY NGANG, chữ OCR có thể lộn xộn.
- giay_phep_do_dac: GIẤY PHÉP HOẠT ĐỘNG ĐO ĐẠC VÀ BẢN ĐỒ của đơn vị lập bản vẽ ("Cấp phép nội dung hoạt động đo đạc và bản
  đồ", "Cục Đo đạc, Bản đồ và Thông tin địa lý Việt Nam").
- gcn: GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU TÀI SẢN GẮN LIỀN VỚI ĐẤT đã cấp (sổ đỏ, sổ hồng; bản gốc chụp hoặc
  bản sao): số phát hành ("AA 01234567"), "1. Người sử dụng đất, chủ sở hữu tài sản gắn liền với đất", "2. Thông tin thửa
  đất", "4. Sơ đồ thửa đất", "6. Những thay đổi sau khi cấp Giấy chứng nhận", "Số vào sổ cấp Giấy chứng nhận".
- van_ban_cqctq: VĂN BẢN CỦA CƠ QUAN CÓ THẨM QUYỀN thể hiện nội dung tách thửa, hợp thửa: quyết định / công văn / thông báo
  của UBND, Sở Nông nghiệp và Môi trường… cho phép, chấp thuận tách hoặc hợp thửa của thửa đất cụ thể — phải thấy CHÍNH
  văn bản (quốc hiệu, số hiệu, "QUYẾT ĐỊNH", "Điều 1"…).
- identity: thẻ CCCD / căn cước / CMND (mặt trước, mặt sau có MRZ "IDVNM…"; một hoặc nhiều người), kể cả bản sao chứng thực.
- authorization: GIẤY ỦY QUYỀN / hợp đồng ủy quyền (BÊN ỦY QUYỀN – BÊN ĐƯỢC ỦY QUYỀN), kể cả lời chứng công chứng in sau.
- other: giấy khác hoặc không đủ bằng chứng.
</doc_type>

<overlap_rules>
- Đơn và Bản vẽ đều ghi "thửa đất số … tờ bản đồ số …", số vào sổ Giấy chứng nhận, số CCCD; Đơn mục 4 ghi "Giấy chứng nhận
  và Bản vẽ tách thửa đất …": đó chỉ là NHẮC TÊN, không có nghĩa file chứa Giấy chứng nhận, Bản vẽ hay thẻ CCCD.
- Bản vẽ mục "Thông tin quy hoạch" dẫn chiếu "QĐ số …/QĐ-UBND" vẫn là ban_ve — KHÔNG phải van_ban_cqctq (quyết định không có
  trong file). Giấy chứng nhận trang "Những thay đổi sau khi cấp" dẫn chiếu quyết định vẫn là gcn.
- Con dấu chi nhánh văn phòng đăng ký đất đai trên Bản vẽ / Giấy chứng nhận KHÔNG phải giay_phep_do_dac. Dấu "BẢN SAO" / lời
  chứng thực không đổi loại giấy. Trang trắng không phải một loại giấy.
</overlap_rules>

<allowed_types>
don | ban_ve | giay_phep_do_dac | gcn | van_ban_cqctq | identity | authorization | other
</allowed_types>

<output_contract>
{"documents":[{"index":0,"docTypes":["ban_ve"],"tenGiay":""},{"index":1,"docTypes":["don"],"tenGiay":""},{"index":2,"docTypes":["gcn"],"tenGiay":""}]}
</output_contract>
""".strip()


def build_user_prompt(documents: list[dict[str, Any]]) -> str:
    payload = [{"index": item.get("index"), "ocrText": item.get("text", "")} for item in documents]
    return "DANH SÁCH OCR_TEXT:\n" + json.dumps(payload, ensure_ascii=False)
