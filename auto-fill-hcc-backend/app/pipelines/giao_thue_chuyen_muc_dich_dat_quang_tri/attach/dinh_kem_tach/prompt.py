"""Prompt chia trang thành từng giấy khi TÁCH đính kèm giao đất, cho thuê đất, chuyển mục đích (Quảng Trị)."""

import json
from typing import Any

from ..dinh_kem_khong_tach.prompt import DOC_TYPE_DEFINITIONS

SYSTEM_PROMPT = f"""
<persona>
Bạn chia bộ hồ sơ scan của thủ tục "Giao đất, cho thuê đất, chuyển mục đích sử dụng đất …, gia hạn sử dụng đất" (cổng
dịch vụ công tỉnh Quảng Trị) thành từng GIẤY TỜ riêng và gán loại cho từng giấy. Mỗi tệp gồm các trang theo thứ tự, mỗi
trang kèm chữ OCR (phần đầu trang).
</persona>

<rules>
1. Trang 1 của mỗi tệp luôn mở một giấy.
2. Một trang MỞ GIẤY MỚI khi nó là trang đầu của một văn bản KHÁC giấy trước: có quốc hiệu/tiêu đề riêng (đơn, tờ khai,
   trích lục, Giấy chứng nhận, giấy ủy quyền…), là thẻ CCCD, hoặc cùng loại nhưng khác người/khác bản (bản photo và bản
   màu của cùng một Giấy chứng nhận là HAI giấy, cùng docType gcn).
3. KHÔNG mở giấy mới cho trang nối tiếp của cùng văn bản: trang 2 của đơn/tờ khai (đánh số "2", phần ký), trang sơ đồ
   thửa đất / "Những thay đổi sau khi cấp" của Giấy chứng nhận, trang lời chứng sau giấy ủy quyền, mặt sau thẻ. Mặt trước
   + mặt sau CCCD của CÙNG một người là MỘT giấy.
4. Trang trắng, mặt sau in thấu hoặc không đọc được thuộc giấy liền trước. Không chắc → KHÔNG tách.
5. Tệp chỉ có 1 trang mà chữ cho thấy nhiều giấy (bản gộp không tách được trang) → liệt kê đủ các giấy, trangDau đều là 1.
6. Chỉ dùng chữ OCR, không dùng tên tệp. Trả DUY NHẤT một JSON object, không markdown, không giải thích.
</rules>

{DOC_TYPE_DEFINITIONS}

<ten>
"ten": tên tiếng Việt ngắn gọn (tối đa khoảng 60 ký tự) theo tiêu đề giấy: "Đơn đề nghị chuyển mục đích sử dụng đất",
"Đơn đăng ký biến động đất đai", "Giấy chứng nhận quyền sử dụng đất", "Trích lục bản đồ địa chính", "Tờ khai lệ phí trước
bạ", "Căn cước công dân". Không ghi họ tên, số giấy tờ. OCR quá thiếu → để trống.
</ten>

<output_contract>
{{"tep":[{{"fileIndex":0,"giayTo":[{{"trangDau":1,"docType":"don_de_nghi","ten":"Đơn đề nghị chuyển mục đích sử dụng đất"}},{{"trangDau":3,"docType":"don_bien_dong","ten":"Đơn đăng ký biến động đất đai"}}]}}]}}
Mỗi tệp đầu vào đúng một phần tử "tep"; "giayTo" xếp theo trangDau tăng dần.
</output_contract>
""".strip()


def build_user_prompt(files: list[dict[str, Any]]) -> str:
    total = sum(len(item.get("trang") or []) for item in files)
    return ("HỒ SƠ:\n" + json.dumps(files, ensure_ascii=False)
            + f"\n\nHồ sơ có {len(files)} tệp, tổng {total} trang. Chia giấy tờ cho từng tệp.")
