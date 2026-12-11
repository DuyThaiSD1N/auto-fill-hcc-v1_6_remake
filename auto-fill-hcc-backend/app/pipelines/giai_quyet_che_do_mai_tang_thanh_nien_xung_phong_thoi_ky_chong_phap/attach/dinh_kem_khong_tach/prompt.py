"""Prompt LLM liệt kê giấy tờ trong từng tệp — chế độ KHÔNG tách, "Giải quyết chế độ mai táng phí đối với thanh niên xung
phong thời kỳ chống Pháp" (2.002308). Bảng loại giấy ở đây cũng là bảng loại cho các giấy đã cắt của chế độ tách."""

from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach.prompt import (
    build_system_prompt,
    build_user_prompt,
)

__all__ = ["LOAI_GIAY", "SYSTEM_PROMPT", "build_user_prompt"]

LOAI_GIAY = """
<allowed_types>
- ban_khai_mau_03: BẢN KHAI của cá nhân hoặc tổ chức đề nghị giải quyết chế độ trợ cấp mai táng đối với thanh niên xung
  phong đã chết theo MẪU SỐ 03 Thông tư 21/2026/TT-BNV — trường hợp ĐANG hưởng BHYT theo Quyết định 170/2008/QĐ-TTg: có
  dòng "Số thẻ bảo hiểm y tế", "do Giám đốc Bảo hiểm y tế … cấp ngày".
- ban_khai_mau_04: BẢN KHAI cùng tiêu đề theo MẪU SỐ 04 — trường hợp KHÔNG hưởng BHYT: có "thuộc đơn vị thanh niên xung
  phong", "Được công nhận là thanh niên xung phong thời kỳ kháng chiến chống Pháp theo giấy tờ sau", KHÔNG có số thẻ BHYT.
- xac_nhan_tnxp: giấy tờ XÁC NHẬN LÀ THANH NIÊN XUNG PHONG — giấy chứng nhận là thanh niên xung phong hoàn thành nhiệm vụ
  (Tỉnh đoàn / Thành đoàn, Mẫu số 05), thẻ đội viên thanh niên xung phong, giấy khen, lý lịch cán bộ / đảng viên ghi thời
  gian tham gia thanh niên xung phong (thường là bản sao chứng thực).
- trich_luc_khai_tu: TRÍCH LỤC KHAI TỬ / GIẤY CHỨNG TỬ / giấy báo tử (bản sao, có thể kèm khung lời chứng chứng thực).
- giay_tiep_nhan: GIẤY TIẾP NHẬN HỒ SƠ VÀ HẸN TRẢ KẾT QUẢ (Trung tâm Phục vụ hành chính công / bộ phận một cửa, có "Mã hồ
  sơ", "Thành phần hồ sơ nộp gồm") — giấy phát sinh sau khi nộp, không phải thành phần hồ sơ.
- cccd: Thẻ Căn cước / CCCD / CMND.
- other: trang trắng, không xác định.
</allowed_types>

<disambiguation>
- Mẫu 03 và Mẫu 04 cùng tiêu đề "BẢN KHAI … THANH NIÊN XUNG PHONG ĐÃ CHẾT": phân biệt bằng số mẫu in đầu trang ("Mẫu số 03"
  / "Mẫu số 04") và nội dung (số thẻ BHYT → 03; đơn vị TNXP + giấy tờ công nhận → 04).
- Bản khai có dòng "Theo Giấy chứng tử số …" và mục "Xác nhận của UBND cấp xã" → vẫn là bản khai, không phải trích lục.
- Giấy chứng nhận thanh niên xung phong nhắc tới "đã chết" / "trích lục khai tử" → vẫn là xac_nhan_tnxp.
- Trang chỉ có khung "BẢN SAO / CHỨNG THỰC BẢN SAO ĐÚNG VỚI BẢN CHÍNH" in cùng trang một giấy thuộc giấy đó.
- Giấy tiếp nhận hồ sơ liệt kê "Bản khai…", "Trích lục khai tử…" trong bảng thành phần hồ sơ → vẫn là giay_tiep_nhan.
</disambiguation>
""".strip()

SYSTEM_PROMPT = build_system_prompt(
    "Giải quyết chế độ mai táng phí đối với thanh niên xung phong thời kỳ chống Pháp",
    LOAI_GIAY,
    '{"documents":[{"index":0,"docTypes":["ban_khai_mau_03","trich_luc_khai_tu","giay_tiep_nhan"],"tenGiay":"Bản khai"},'
    '{"index":1,"docTypes":["ban_khai_mau_04","xac_nhan_tnxp","trich_luc_khai_tu"],"tenGiay":"Bản khai"},'
    '{"index":2,"docTypes":["cccd"],"tenGiay":"Căn cước công dân"}]}',
    ten_giay=True,
)
