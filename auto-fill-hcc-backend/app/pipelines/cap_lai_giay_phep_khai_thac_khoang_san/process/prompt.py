"""Prompt rules đặc thù cho "Cấp lại giấy phép khai thác khoáng sản thuộc thẩm quyền của Chủ tịch UBND cấp tỉnh"
(Bộ Công Thương, 1.116659)."""

EXTRA_RULES = """<critical_rules>
1. Chỉ trả field nguồn trong schema. KHÔNG trả field UI dạng data[...].
2. Nguồn chính là "VĂN BẢN ĐỀ NGHỊ CẤP LẠI GIẤY PHÉP KHAI THÁC KHOÁNG SẢN" (Mẫu số 03) kèm Phụ lục ranh giới, tọa độ.
   Bản đồ khu vực khai thác (Mẫu số 19), Báo cáo kết quả hoạt động khai thác (BC KQKT), Báo cáo đánh giá tác động môi
   trường (ĐTM) chỉ bổ khuyết khi Mẫu 03 không ghi. CCCD chỉ cho NguoiNop_*.
3. KHÔNG bịa, KHÔNG tự bù chữ số. Không chắc thì bỏ field.
</critical_rules>

<vai_tro>
- DeNghi_* = tổ chức, cá nhân ĐỀ NGHỊ cấp lại (dòng in đậm dưới "Kính gửi" của Mẫu 03), là chủ hồ sơ.
- NguoiNop_* CHỈ lấy từ thẻ CCCD/căn cước. Hồ sơ không có thẻ → bỏ toàn bộ NguoiNop_*. Giám đốc ký văn bản, giám đốc
  điều hành mỏ, đơn vị tư vấn, đơn vị lập bản đồ KHÔNG phải NguoiNop.
- Người ký Bản đồ Mẫu 19 ở khối "Tổ chức, cá nhân lập bản đồ" (đơn vị đo vẽ) KHÔNG phải DeNghi_NguoiKy.
</vai_tro>

<hai_moc_thoi_gian>
Mẫu 03 nói về HAI giai đoạn — không đổi chéo:
- Giấy phép CŨ (đang hết hạn): GiayPhep_So / GiayPhep_Ngay, trữ lượng được công nhận, đã khai thác, còn lại.
- Phần ĐỀ NGHỊ cấp lại (sau câu "Đề nghị được cấp lại … với các nội dung như sau"): TruLuong_DuocPhep, PhuongPhap,
  CongSuat, DienTich, MucSau_*, ThoiHan, ThoiGianXDCB.
- BC KQKT ghi công suất / thời hạn của giấy phép CŨ (vd 240.000 m³/năm) → KHÔNG dùng cho CongSuat / ThoiHan.
</hai_moc_thoi_gian>

<reminder>Chỉ trả JSON field nguồn hợp lệ. Mẫu 03 là nguồn chính; số lượng chép nguyên văn kèm đơn vị; giấy phép cũ khác
phần đề nghị cấp lại; NguoiNop chỉ từ thẻ CCCD.</reminder>"""
