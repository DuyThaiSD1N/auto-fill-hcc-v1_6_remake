"""Prompt LLM liệt kê giấy tờ trong từng tệp — chế độ KHÔNG tách, "Đăng ký giám sát việc giám hộ" (3.000323). Bảng loại
giấy ở đây cũng là bảng loại cho các giấy đã cắt của chế độ tách."""

from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach.prompt import (
    build_system_prompt,
    build_user_prompt,
)

__all__ = ["LOAI_GIAY", "SYSTEM_PROMPT", "build_user_prompt"]

LOAI_GIAY = """
<allowed_types>
- to_khai: TỜ KHAI ĐĂNG KÝ GIÁM SÁT VIỆC GIÁM HỘ (Mẫu số 11) do người yêu cầu ký — bản giấy của tờ khai điện tử.
- thoa_thuan: VĂN BẢN THỎA THUẬN CỬ / CHỌN NGƯỜI GIÁM SÁT VIỆC GIÁM HỘ, văn bản cử người giám sát việc giám hộ, biên
  bản họp gia đình thống nhất cử người giám sát; kể cả trang ý kiến đồng ý của người được cử và lời chứng chứng thực chữ
  ký in kèm văn bản đó.
- uy_quyen: VĂN BẢN ỦY QUYỀN / GIẤY ỦY QUYỀN thực hiện việc đăng ký giám sát việc giám hộ (BÊN ỦY QUYỀN, BÊN ĐƯỢC ỦY
  QUYỀN).
- trich_luc: TRÍCH LỤC ĐĂNG KÝ GIÁM HỘ / bản sao trích lục hộ tịch về việc giám hộ.
- cccd: Thẻ căn cước / CCCD / CMND / hộ chiếu (một hoặc hai mặt).
- other: giấy khai sinh, giấy tờ khác, trang trắng, không xác định.
</allowed_types>

<disambiguation>
- Tờ khai Mẫu 11 nhắc "theo Văn bản thỏa thuận cử người giám sát…" và "Trích lục đăng ký giám hộ số…" trong nội dung →
  vẫn chỉ là to_khai; chỉ tính thoa_thuan / trich_luc khi có TRANG RIÊNG mang tiêu đề giấy đó.
- Văn bản thỏa thuận ghi căn cứ "Trích lục đăng ký giám hộ số…" → vẫn là thoa_thuan.
- Trang "BẢN CHỤP THẺ CĂN CƯỚC" / ảnh hai mặt thẻ in kèm hồ sơ → cccd.
- Tờ khai đăng ký GIÁM HỘ (không có chữ "giám sát") hoặc tờ khai chấm dứt giám hộ là giấy khác → other.
</disambiguation>
""".strip()

SYSTEM_PROMPT = build_system_prompt(
    "Đăng ký giám sát việc giám hộ",
    LOAI_GIAY,
    '{"documents":[{"index":0,"docTypes":["to_khai","thoa_thuan","cccd"],"tenGiay":"Tờ khai đăng ký giám sát việc giám '
    'hộ"},{"index":1,"docTypes":["thoa_thuan"],"tenGiay":"Văn bản thỏa thuận cử người giám sát việc giám hộ"},'
    '{"index":2,"docTypes":["cccd"],"tenGiay":"Thẻ căn cước"}]}',
    ten_giay=True,
)
