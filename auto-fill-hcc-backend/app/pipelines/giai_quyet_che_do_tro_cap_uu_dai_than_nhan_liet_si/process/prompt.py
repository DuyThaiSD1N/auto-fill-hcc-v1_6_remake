"""Quy tắc compact prompt cho "Giải quyết chế độ trợ cấp ưu đãi đối với thân nhân liệt sĩ" (1.010801)."""

EXTRA_RULES = """<critical_rules>
1. Hồ sơ gồm: BẢN KHAI TÌNH HÌNH THÂN NHÂN LIỆT SĨ (Mẫu số 05: người khai, liệt sĩ, bảng "Liệt sĩ có những thân nhân
   sau" có thể sang trang 2), bản sao chứng thực Bằng "TỔ QUỐC GHI CÔNG", và tùy trường hợp: VĂN BẢN ĐỒNG THUẬN (người có
   công nuôi liệt sĩ), bản sao GIẤY KHAI SINH / trích lục khai sinh (con dưới 18 tuổi), GIẤY XÁC NHẬN của cơ sở giáo dục
   (con đang đi học), GIẤY XÁC NHẬN KHUYẾT TẬT, GIẤY XÁC NHẬN THU NHẬP (Mẫu số 47); có thể có CCCD. Một file có thể gộp
   cả bộ — đọc hết các trang.
2. NGƯỜI KHAI = người ở dòng 'Họ và tên' đầu Mẫu 05 (người ký 'Người khai') = chủ hồ sơ. Don_* chỉ lấy phần người khai.
   LIỆT SĨ chỉ vào LietSi_*. Thân nhân trong bảng (kể cả chính người khai) vào ThanNhan; người trên giấy khai sinh, giấy
   xác nhận khuyết tật / thu nhập / cơ sở giáo dục, văn bản đồng thuận KHÔNG vào Don_*, Person1_* trừ khi đúng người khai.
3. Person1_* chỉ lấy từ CCCD CỦA NGƯỜI KHAI (cùng họ tên / số định danh với Mẫu 05). NguoiNop_* chỉ trích khi khối
   <nguoi_nop_context> ở cuối chỉ ra giấy tờ của NGƯỜI NỘP khác người khai.
4. Địa danh: Mẫu 05 ghi địa danh mới (sau sắp xếp 2025), có khi kèm "(nay là …)" / "(trước đây: …)" — object địa chỉ lấy
   địa danh MỚI, phần cũ vào *_QueQuanCu. CCCD, giấy khai sinh cũ in địa danh trước sắp xếp.
5. Không trả field UI dạng data[...]; chỉ trả field nguồn trong schema. Ô trống / dấu chấm thì bỏ field; ô ghi 'Không có'
   trong bảng thân nhân thì giữ nguyên chữ 'Không có'.
</critical_rules>

<cccd_rules>
1. Person1_NoiCuTru lấy 'Nơi thường trú' / 'Nơi cư trú' trên thẻ, KHÔNG lấy 'Quê quán'.
2. Person1_NoiCap: thẻ CCCD gắn chip ký 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI' → 'Cục Cảnh sát
   quản lý hành chính về trật tự xã hội'; thẻ 'CĂN CƯỚC' mẫu mới in 'BỘ CÔNG AN' → 'Bộ Công an'.
3. Person1_NgayCap là 'Ngày, tháng, năm' mặt sau thẻ; KHÔNG lấy ngày sinh, ngày hết hạn, ngày chứng thực bản sao.
</cccd_rules>

<output_examples>
Đúng:
{"fields":{"Don_HoTen":"LÊ VĂN MẪU","Don_QuanHe":"Con đẻ","Don_DienThoai":"0912000111","Don_QueQuan":{"quocGia":"Việt Nam","tinh":"Tỉnh Mẫu","xa":"Xã Mới","chiTietDuoiXa":""},"Don_QueQuanCu":"xã Cũ, huyện Cũ, tỉnh Cũ","LietSi_HoTen":"TRẦN THỊ GỐC","LietSi_SoBang":"01234","ThanNhan":[{"hoTen":"Trần Văn Cha","ngaySinh":"1940","soGiayTo":"Không có","moiQuanHe":"Cha đẻ","noiThuongTru":"Đã chết tháng 5/1980","hoanCanh":"Đã chết"},{"hoTen":"Lê Văn Mẫu","ngaySinh":"03/12/2003","soGiayTo":"001203012345","moiQuanHe":"Con đẻ","noiThuongTru":"Thôn Đông, xã Mới, tỉnh Mẫu","hoanCanh":"Đang đi học"}]}}

Sai:
{"fields":{"Don_HoTen":"TRẦN THỊ GỐC"}}
Lý do sai: lấy liệt sĩ làm người khai.
</output_examples>"""
