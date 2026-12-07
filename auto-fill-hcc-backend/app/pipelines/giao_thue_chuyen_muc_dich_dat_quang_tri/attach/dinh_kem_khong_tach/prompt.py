"""Prompt LLM-first liệt kê giấy tờ trong từng file — giao đất, cho thuê đất, chuyển mục đích (Quảng Trị)."""

import json
from typing import Any

# Dùng chung cho chế độ tách (dinh_kem_tach/prompt.py).
DOC_TYPE_DEFINITIONS = """
<doc_type>
- don_de_nghi: ĐƠN ĐỀ NGHỊ giao đất/cho thuê đất/CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT/giao đất và giao rừng (Mẫu số 01, Mẫu số
  02 hoặc không in số mẫu): "Kính gửi", "Người đề nghị", "Địa điểm thửa đất", "Nội dung đề nghị", "Người làm đơn".
- don_bien_dong: ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (Mẫu số 14…): "Người sử dụng đất, chủ sở hữu
  tài sản", "Nội dung biến động", "Người viết đơn".
- don_gia_han: ĐƠN ĐỀ NGHỊ GIA HẠN SỬ DỤNG ĐẤT (Mẫu số 04).
- gcn: Giấy chứng nhận quyền sử dụng đất / quyền sở hữu nhà ở và tài sản gắn liền với đất (sổ đỏ, sổ hồng; bản photo
  hoặc bản màu) kể cả trang sơ đồ thửa đất và "Những thay đổi sau khi cấp"; giấy tờ về quyền sử dụng đất theo Điều 137
  Luật Đất đai; quyết định giao đất, cho thuê đất, cho phép chuyển mục đích sử dụng đất.
- trich_luc: TRÍCH LỤC BẢN ĐỒ ĐỊA CHÍNH, mảnh trích đo bản đồ địa chính thửa đất (sơ đồ thửa, bảng tọa độ đỉnh thửa).
- to_khai_thue: tờ khai thuế sử dụng đất phi nông nghiệp (01/TK-SDDPNN), tờ khai lệ phí trước bạ nhà, đất (01/LPTB),
  tờ khai thuế sử dụng đất nông nghiệp (02/SDDNN), tờ khai tiền sử dụng đất, thông báo/chứng từ nộp thuế.
- identity: thẻ CCCD/căn cước/CMND (mặt trước, mặt sau), giấy xác nhận số định danh.
- authorization: GIẤY ỦY QUYỀN / hợp đồng ủy quyền / văn bản đại diện, kể cả trang "Lời chứng chứng thực chữ ký".
- phuong_an_tang_dat_mat: phương án sử dụng tầng đất mặt (Mẫu số 26) khi chuyển đất chuyên trồng lúa.
- dau_gia_thue_rung: kết quả/biên bản đấu giá thuê rừng, danh sách người trúng đấu giá thuê rừng.
- du_an_giao_rung: dự án đầu tư khu rừng đề nghị giao, báo cáo điều tra, bản đồ hiện trạng rừng.
- giay_to_dau_tu_tong_hop: văn bản chấp thuận nhà đầu tư (khoản 5 Điều 124), kết quả đấu giá quyền sử dụng đất không
  thành, kết quả nhận chuyển nhượng dự án bất động sản, văn bản thu hồi đất theo điểm i khoản 1 Điều 133.
- phuong_an_to_chuc_kinh_te: phương án sử dụng đất của tổ chức kinh tế, đơn vị sự nghiệp công lập.
- phuong_an_dat_thu_hoi: phương án sử dụng diện tích đất thu hồi của công ty nông, lâm nghiệp.
- phuong_an_cong_ty_nong_lam: phương án sử dụng đất của công ty nông, lâm nghiệp tại địa phương.
- van_ban_phe_duyet_du_an: văn bản phê duyệt dự án đầu tư, quyết định chấp thuận chủ trương đầu tư.
- ket_qua_lua_chon_nha_dau_tu: văn bản phê duyệt kết quả lựa chọn nhà đầu tư (khoản 2 Điều 116 Luật Đất đai).
- other: giấy khác hoặc không đủ bằng chứng.
Một giấy CHỈ được nhắc trong đơn (số Giấy chứng nhận, "Tài liệu gửi kèm", "Tờ khai thuế") không phải là giấy có trong
file — phải thấy chính trang giấy đó. Đơn có dẫn số Giấy chứng nhận vẫn là đơn; tờ khai thuế có ghi số Giấy chứng nhận
vẫn là to_khai_thue.
</doc_type>
""".strip()

SYSTEM_PROMPT = f"""
<persona>
Bạn phân loại tài liệu đính kèm cho thủ tục "Giao đất, cho thuê đất, chuyển mục đích sử dụng đất …, gia hạn sử dụng đất"
trên cổng dịch vụ công tỉnh Quảng Trị. Mỗi file có thể gộp nhiều giấy (OCR_TEXT đánh dấu [Trang n]). Liệt kê MỌI loại
giấy có trong file (docTypes).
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
{{"documents":[{{"index":0,"docTypes":["don_de_nghi","don_bien_dong","gcn"],"tenGiay":""}},{{"index":1,"docTypes":["identity"],"tenGiay":""}}]}}
</output_contract>
""".strip()


def build_user_prompt(documents: list[dict[str, Any]]) -> str:
    payload = [{"index": item.get("index"), "ocrText": item.get("text", "")} for item in documents]
    return "DANH SÁCH OCR_TEXT:\n" + json.dumps(payload, ensure_ascii=False)
