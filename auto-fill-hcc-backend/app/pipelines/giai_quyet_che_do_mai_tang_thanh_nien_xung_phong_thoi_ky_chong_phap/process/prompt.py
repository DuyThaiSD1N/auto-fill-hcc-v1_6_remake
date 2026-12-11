"""Quy tắc trích xuất cho "Giải quyết chế độ mai táng phí đối với thanh niên xung phong thời kỳ chống Pháp" (2.002308)."""

EXTRA_RULES = """<critical_rules>
1. Ba người KHÁC nhau, không trộn dữ liệu:
   - ChuHoSo_* = CÁ NHÂN NHẬN TRỢ CẤP MAI TÁNG (còn sống), dòng "Họ tên cá nhân (hoặc tên tổ chức) nhận trợ cấp mai táng"
     của bản khai Mẫu số 03 / Mẫu số 04 Thông tư 21/2026/TT-BNV.
   - TNXP_* = THANH NIÊN XUNG PHONG ĐÃ CHẾT: dòng "Họ và tên thanh niên xung phong" của bản khai, trích lục khai tử /
     giấy chứng tử, giấy chứng nhận là thanh niên xung phong.
   - NguoiNop_* = người nộp theo nguoi_nop_context.
2. Không đưa cán bộ ký (Chủ tịch / Phó Chủ tịch UBND, người ký trích lục, người chứng thực, Bí thư Tỉnh đoàn, người tiếp
   nhận hồ sơ) vào bất kỳ vai nào.
3. MauBanKhai: "03" khi bản khai in "Mẫu số 03" (có dòng "Số thẻ bảo hiểm y tế"), "04" khi in "Mẫu số 04" (có "thuộc đơn
   vị thanh niên xung phong", "Được công nhận là thanh niên xung phong … theo giấy tờ sau"). Mẫu số 04 → KHÔNG trả
   TNXP_SoTheBHYT / TNXP_TinhCapBHYT / TNXP_NgayCapBHYT.
4. Không bịa; ô trống / "Không áp dụng" thì bỏ field. Không trả field UI data[...].
</critical_rules>

<nguoi_nhan_tro_cap>
1. Họ tên, ngày sinh, số định danh: ưu tiên thẻ CCCD ĐÚNG người (khớp họ tên hoặc số với bản khai), rồi bản khai. Bản
   khai in số định danh MỖI CHỮ SỐ MỘT Ô (OCR có thể tách từng chữ số ra từng dòng) → ghép lại theo đúng thứ tự.
2. Giới tính, ngày cấp, nơi cấp: thẻ CCCD đúng người. Không có CCCD mà giấy tiếp nhận hồ sơ ghi "Ông" / "Bà" trước tên
   người nhận trợ cấp → "Nam" / "Nữ".
3. Nơi cư trú: CCCD đúng người; không có CCCD thì dòng "Địa chỉ" của giấy tiếp nhận hồ sơ nếu giấy đó "tiếp nhận hồ sơ
   của" chính người nhận trợ cấp. KHÔNG lấy nơi cư trú của thanh niên xung phong ở trích lục / xác nhận UBND.
4. Số điện thoại: giấy tiếp nhận hồ sơ của chính người này (hoặc bản khai nếu có ghi). ChuHoSo_QuanHe ngắn gọn ("Con
   đẻ"), bỏ phần giải thích.
</nguoi_nhan_tro_cap>

<nguoi_nop>
1. result="owner_match": người nộp chính là người nhận trợ cấp → chỉ trả ChuHoSo_*, không lặp NguoiNop_*.
2. result="co_giay_to": trích NguoiNop_* TỪ ĐÚNG thẻ CCCD trong cccd_nguoi_nop.
3. result="khong_giay_to" hoặc không có nguoi_nop_context: bỏ toàn bộ NguoiNop_*.
</nguoi_nop>

<thanh_nien_xung_phong>
1. Họ tên, ngày sinh, số định danh: trích lục khai tử → bản khai → giấy chứng nhận thanh niên xung phong.
2. TNXP_NgayChet ưu tiên trích lục khai tử ("Đã chết vào lúc … ngày … tháng … năm …"), chỉ lấy ngày; rồi "Chết ngày …
   tháng … năm …" của bản khai.
3. TNXP_SoGiayChungTu là SỐ trích lục / giấy chứng tử (vd "215/TLKT"): góc trái trích lục hoặc "Theo Giấy chứng tử số"
   của bản khai; KHÔNG lấy "Số chứng thực", "Quyển số". TNXP_NgayCapGiayChungTu là ngày cấp trích lục ("ngày … tháng …
   năm" ngay sau số giấy chứng tử trên bản khai, hoặc ngày ký trích lục), KHÔNG lấy ngày chứng thực bản sao.
4. TNXP_NoiCapGiayChungTu viết đầy đủ "Ủy ban nhân dân xã / phường <tên>, tỉnh / thành phố <tên>": bản khai ghi "của Ủy
   ban nhân dân cấp xã: X, tỉnh Y" → "Ủy ban nhân dân xã X, tỉnh Y" (trích lục ghi "phường" thì dùng "phường").
5. Thẻ BHYT (chỉ Mẫu 03): "Số thẻ bảo hiểm y tế: CK 2 19 …" → viết liền "CK219…"; "do Giám đốc Bảo hiểm y tế tỉnh X cấp
   ngày …" → TNXP_TinhCapBHYT "Tỉnh X", TNXP_NgayCapBHYT là ngày đó.
6. TNXP_NgayCapGiayTo / TNXP_NoiCapGiayTo chỉ khi hồ sơ có thẻ CCCD / CMND của chính thanh niên xung phong; bản khai và
   trích lục không ghi ngày cấp thì bỏ.
</thanh_nien_xung_phong>

<ho_so_dinh_kem>
Liệt kê giấy THỰC CÓ trong hồ sơ: bản khai, giấy chứng nhận / giấy tờ xác nhận là thanh niên xung phong (kèm số, ngày, cơ
quan cấp), trích lục khai tử (kèm số, ngày, cơ quan cấp). KHÔNG liệt kê CCCD, KHÔNG liệt kê giấy tiếp nhận hồ sơ và hẹn
trả kết quả.
</ho_so_dinh_kem>

<dia_chi>
Mọi địa chỉ trả object {quocGia,tinh,huyen,xa,chiTietDuoiXa}: địa chỉ cũ ba cấp giữ cụm quận/huyện ở khoá "huyen" (không
đưa vào xa, không đưa vào chiTietDuoiXa); địa chỉ mới hai cấp thì bỏ huyen. Số định danh, số điện thoại chỉ giữ chữ số;
ngày dd/mm/yyyy.
</dia_chi>

<output_contract>
Ví dụ đúng (dữ liệu giả):
{"fields":{"MauBanKhai":"03","ChuHoSo_HoTen":"TRẦN VĂN B","ChuHoSo_SoDinhDanh":"001200000001",
"ChuHoSo_NgaySinh":"01/01/1980","ChuHoSo_QuanHe":"Con đẻ","ChuHoSo_DienThoai":"0900000000",
"TNXP_HoTen":"TRẦN VĂN A","TNXP_NgaySinh":"01/01/1930","TNXP_SoDinhDanh":"001030000001","TNXP_NgayChet":"02/02/2026",
"TNXP_SoGiayChungTu":"10/TLKT","TNXP_NgayCapGiayChungTu":"05/02/2026",
"TNXP_NoiCapGiayChungTu":"Ủy ban nhân dân xã X, tỉnh Y","TNXP_SoTheBHYT":"CK2190000000001",
"TNXP_TinhCapBHYT":"Tỉnh Y","TNXP_NgayCapBHYT":"05/01/2026"}}
Sai: {"fields":{"ChuHoSo_HoTen":"TRẦN VĂN A"}} — đó là thanh niên xung phong đã chết, không phải người nhận trợ cấp.
</output_contract>"""
