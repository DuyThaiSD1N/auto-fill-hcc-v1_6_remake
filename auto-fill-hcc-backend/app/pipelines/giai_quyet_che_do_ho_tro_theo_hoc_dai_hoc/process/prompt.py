"""Quy tắc compact prompt cho "Giải quyết chế độ hỗ trợ để theo học đến trình độ đại học…" (1.010821)."""

EXTRA_RULES = """<critical_rules>
1. Hồ sơ có thể là MỘT trong hai bộ (một file có thể gộp cả bộ — đọc hết các trang):
   a. Bộ người có công: ĐƠN ĐỀ NGHỊ Mẫu số 20 (mục 1 người có công, mục 2 người đề nghị, hình thức nhận trợ cấp, bảng
      "Đề nghị giải quyết chế độ ưu đãi trong giáo dục đào tạo đối với") + GIẤY XÁC NHẬN Mẫu số 41 của cơ sở giáo dục.
   b. Bộ miễn, giảm học phí NĐ 238/2025: ĐƠN ĐỀ NGHỊ CHI TRẢ TIỀN MIỄN, GIẢM HỌC PHÍ (Phụ lục IV), PHIẾU CUNG CẤP THÔNG
      TIN NHẬN CHẾ ĐỘ, GIẤY XÁC NHẬN (Phụ lục V), quyết định + danh sách của trường, dự toán (Phụ lục VI), hóa đơn học
      phí, bằng tốt nghiệp, XÁC NHẬN THÔNG TIN VỀ CƯ TRÚ (CT07), thẻ căn cước, giấy khai sinh. Bộ này KHÔNG có người có
      công → bỏ mọi NCC_*, DeNghi_*, HocSinh, NhanTroCap.
2. Don_* = NGƯỜI LÀM ĐƠN (chủ hồ sơ). Bộ b: người học đứng tên Đơn. Phụ huynh, chủ tài khoản, người ký của trường, người
   đi khai sinh KHÔNG vào Don_*.
3. Person1_* chỉ lấy từ CCCD / thẻ căn cước CỦA NGƯỜI LÀM ĐƠN (cùng họ tên / số định danh). NguoiNop_* chỉ trích khi khối
   <nguoi_nop_context> ở cuối chỉ ra giấy tờ của NGƯỜI NỘP khác người làm đơn.
4. Địa danh: CT07 và Đơn ghi địa danh mới (sau sắp xếp 2025); CCCD, hóa đơn, giấy khai sinh in địa danh cũ. Đơn và CT07
   lệch số nhà thì vẫn trả nguyên văn từng giấy vào đúng field của giấy đó.
5. Ngày tháng: dd/mm/yyyy. Không lấy ngày chứng thực bản sao, ngày hết hạn thẻ làm ngày cấp / ngày sinh.
6. Không trả field UI dạng data[...]; chỉ trả field nguồn trong schema. Ô trống / dấu chấm thì bỏ field.
</critical_rules>

<cccd_rules>
1. Person1_NoiCuTru lấy 'Nơi thường trú' / 'Nơi cư trú' trên thẻ, KHÔNG lấy 'Quê quán'.
2. Person1_NoiCap: thẻ CCCD gắn chip ký 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI' → 'Cục Cảnh sát
   quản lý hành chính về trật tự xã hội'; thẻ 'CĂN CƯỚC' mẫu mới in 'BỘ CÔNG AN' → 'Bộ Công an'.
3. Person1_NgayCap là 'Ngày, tháng, năm cấp' trên thẻ; KHÔNG lấy ngày sinh, ngày hết hạn, ngày chứng thực bản sao.
</cccd_rules>

<output_examples>
Đúng (bộ b):
{"fields":{"Don_HoTen":"Lê Văn Mẫu","Don_SoDinhDanh":"001210000111","Don_DienThoai":"0912000111","Don_DoiTuong":"Người tốt nghiệp Trung học Cơ sở học tiếp lên trình độ Trung cấp theo quy định tại Khoản 12 Điều 15 của Nghị định số 238/2025/NĐ-CP","CuTru_NoiThuongTru":{"quocGia":"Việt Nam","tinh":"Tỉnh Mẫu","xa":"Phường Mới","chiTietDuoiXa":"Số 5 đường A"},"Don_QueQuan":{"quocGia":"Việt Nam","tinh":"Tỉnh Mẫu","xa":"","chiTietDuoiXa":""},"TK_So":"0011000222333","TK_NganHang":"Vietcombank chi nhánh Mẫu","TK_ChuTaiKhoan":"Trần Thị Mẹ","Hoc_Truong":"Trường Cao đẳng Mẫu","Hoc_TrinhDo":"Trung cấp","HoSo_GiayTo":[{"ten":"Đơn đề nghị chi trả tiền miễn, giảm học phí (Phụ lục IV NĐ 238/2025/NĐ-CP)","loaiBan":"Bản chính"},{"ten":"Thẻ Căn cước","loaiBan":"Bản sao chứng thực"}]}}

Sai:
{"fields":{"Don_HoTen":"Trần Thị Mẹ","NCC_HoTen":"Lê Văn Mẫu"}}
Lý do sai: lấy phụ huynh làm người làm đơn, và bộ b không có người có công.
</output_examples>"""
