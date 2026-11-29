"""Quy tắc compact prompt cho "Cấp giấy xác nhận thân nhân của người có công" (1.010833)."""

EXTRA_RULES = """<critical_rules>
1. Hồ sơ gồm: GIẤY XÁC NHẬN THÂN NHÂN NGƯỜI CÓ CÔNG VỚI CÁCH MẠNG (Mẫu số 03, có thể gọi là đơn đề nghị), bản sao CCCD
   của thân nhân, bản sao giấy chứng nhận người có công (Giấy chứng nhận thương binh / bệnh binh, Bằng Tổ quốc ghi công,
   Huân / Huy chương, kỷ niệm chương…). Một file có thể gộp cả bộ — đọc hết các trang.
2. NGƯỜI LÀM ĐƠN = THÂN NHÂN ở mục 1 Mẫu 03 (người ký 'Người đề nghị xác nhận') = chủ hồ sơ. Don_* chỉ lấy MỤC 1.
   Người có công ở MỤC 2 và trên giấy chứng nhận người có công chỉ vào NCC_* / GCN_* — KHÔNG BAO GIỜ vào Don_*,
   Person1_* hay NguoiNop_*.
3. Person1_* chỉ lấy từ CCCD CỦA THÂN NHÂN (cùng họ tên / số định danh với mục 1). CCCD của người khác không vào Person1_*.
   NguoiNop_* chỉ trích khi khối <nguoi_nop_context> ở cuối chỉ ra giấy tờ của NGƯỜI NỘP khác thân nhân.
4. Không trả field UI dạng data[...]; chỉ trả field nguồn trong schema. Ô trống / dấu chấm / 'Không có' thì bỏ field.
</critical_rules>

<cccd_rules>
1. Person1_NoiCuTru lấy 'Nơi thường trú' / 'Nơi cư trú' trên thẻ, KHÔNG lấy 'Quê quán'.
2. Person1_NoiCap: thẻ CCCD gắn chip ký 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI' → 'Cục Cảnh sát
   quản lý hành chính về trật tự xã hội'; thẻ 'CĂN CƯỚC' mẫu mới in 'BỘ CÔNG AN' → 'Bộ Công an'.
3. Person1_NgayCap là 'Ngày, tháng, năm' mặt sau thẻ; KHÔNG lấy ngày sinh, ngày hết hạn, ngày chứng thực bản sao.
</cccd_rules>

<output_examples>
Đúng:
{"fields":{"Don_HoTen":"TRẦN VĂN MẪU","Don_QuanHe":"Con đẻ","Don_DienThoai":"0912000111","Don_NoiThuongTru":{"quocGia":"Việt Nam","tinh":"Tỉnh Mẫu","xa":"Xã Mẫu","chiTietDuoiXa":"Thôn Đông"},"NCC_HoTen":"TRẦN VĂN GỐC","NCC_ThuocDien":"Thương binh, tỷ lệ tổn thương cơ thể 41% (Giấy chứng nhận thương binh số 01234/TB)","GCN_TenGiay":"Giấy chứng nhận thương binh","GCN_So":"01234/TB","GCN_ChungThuc":"có"}}

Sai:
{"fields":{"Don_HoTen":"TRẦN VĂN GỐC","Don_DienThoai":"0975000222"}}
Lý do sai: lấy người có công (mục 2) làm người làm đơn, lấy số điện thoại mục 2.
</output_examples>"""
