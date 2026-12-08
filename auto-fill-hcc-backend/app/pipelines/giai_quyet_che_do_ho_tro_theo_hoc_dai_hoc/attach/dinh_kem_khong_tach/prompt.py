"""Prompt LLM liệt kê giấy tờ trong từng tệp — chế độ KHÔNG tách, "Giải quyết chế độ hỗ trợ để theo học đến trình độ đại
học…" (1.010821). Chế độ tách dùng khung chia trang chung rồi chạy lại planner này trên từng giấy đã cắt."""

from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach.prompt import (
    build_system_prompt,
    build_user_prompt,
)

__all__ = ["SYSTEM_PROMPT", "TYPES_PROMPT", "build_user_prompt"]

TYPES_PROMPT = """
<allowed_types>
- don_de_nghi: ĐƠN ĐỀ NGHỊ của người học / người có công — Đơn đề nghị giải quyết chế độ ưu đãi trong giáo dục đào tạo
  (Mẫu số 20 NĐ 131/2021: "Thông tin về người có công", "Đề nghị giải quyết chế độ ưu đãi trong giáo dục đào tạo đối
  với"), ĐƠN ĐỀ NGHỊ CHI TRẢ TIỀN MIỄN, GIẢM HỌC PHÍ (Phụ lục IV NĐ 238/2025), đơn đề nghị hỗ trợ học tập khác.
- phieu_thong_tin: PHIẾU CUNG CẤP THÔNG TIN NHẬN CHẾ ĐỘ (họ tên phụ huynh, người học, số tài khoản người nhận, ngân hàng).
- giay_xac_nhan: GIẤY XÁC NHẬN của trường / cơ sở giáo dục (Mẫu số 41 NĐ 131/2021, Phụ lục V NĐ 238/2025): "Trường",
  "Xác nhận anh/chị", "Mã số sinh viên", "Hiện là học sinh, sinh viên", "Năm thứ", "Học kỳ", "Mức thu học phí".
- quyet_dinh: QUYẾT ĐỊNH của trường / cơ quan (vd phê duyệt danh sách hưởng chế độ miễn, giảm học phí).
- danh_sach: DANH SÁCH học sinh, sinh viên đề nghị cấp bù / hưởng chế độ (bảng nhiều cột, thường xoay ngang, kèm quyết
  định).
- du_toan: DỰ TOÁN KINH PHÍ CẤP BÙ TIỀN MIỄN, GIẢM HỌC PHÍ (Phụ lục VI NĐ 238/2025).
- hoa_don: HÓA ĐƠN GIÁ TRỊ GIA TĂNG / biên lai thu học phí.
- van_bang: BẰNG TỐT NGHIỆP (THCS, THPT, trung cấp…) / giấy chứng nhận tốt nghiệp tạm thời, kể cả trang bìa "BẰNG TỐT
  NGHIỆP" và trang bản sao.
- xac_nhan_cu_tru: XÁC NHẬN THÔNG TIN VỀ CƯ TRÚ (Mẫu CT07) / giấy xác nhận cư trú, kể cả trang 2 (mục III, chữ ký).
- giay_khai_sinh: GIẤY KHAI SINH / TRÍCH LỤC KHAI SINH, kể cả trang "PHẦN GHI CHÚ VIỆC THAY ĐỔI, CẢI CHÍNH HỘ TỊCH".
- giay_to_nguoi_co_cong: giấy chứng nhận / quyết định công nhận người có công, Bằng "Tổ quốc ghi công", thẻ thương binh.
- cccd: Thẻ Căn cước / CCCD / CMND (bản sao, một hoặc hai mặt).
- other: trang trắng, không xác định.
</allowed_types>

<disambiguation>
- Phiếu cung cấp thông tin và Giấy xác nhận đều nhắc "Thuộc đối tượng … Nghị định 238/2025" → vẫn là phieu_thong_tin /
  giay_xac_nhan, KHÔNG phải don_de_nghi. Chỉ trang có tiêu đề "ĐƠN ĐỀ NGHỊ" mới là don_de_nghi.
- Quyết định có câu "Theo danh sách đính kèm" → quyet_dinh; trang bảng danh sách đi kèm → danh_sach.
- Xác nhận thông tin về cư trú có số định danh, quê quán → vẫn là xac_nhan_cu_tru, KHÔNG phải cccd.
</disambiguation>
""".strip()

SYSTEM_PROMPT = build_system_prompt(
    "Giải quyết chế độ hỗ trợ để theo học đến trình độ đại học tại các cơ sở giáo dục thuộc hệ thống giáo dục quốc dân",
    TYPES_PROMPT,
    '{"documents":[{"index":0,"docTypes":["don_de_nghi","phieu_thong_tin"],"tenGiay":"Đơn đề nghị chi trả tiền miễn, '
    'giảm học phí"},{"index":1,"docTypes":["quyet_dinh","danh_sach","giay_xac_nhan","cccd"],"tenGiay":"Quyết định phê '
    'duyệt danh sách hưởng chế độ"},{"index":2,"docTypes":["giay_xac_nhan"],"tenGiay":"Giấy xác nhận"}]}',
    ten_giay=True,
)
