"""Quy tắc bóc tách đặc thù thủ tục "Đăng ký thành lập công ty TNHH một thành viên" (2.001583).

Chỉ chứa quy tắc TRÍCH FIELD riêng của thủ tục. KHÔNG lặp lại chuẩn hoá ngày/họ tên/tách địa chỉ — những thứ đó đã nằm ở
QUY TẮC CHUNG của shared compact_agent.
"""

EXTRA_RULES = """
<nguon_giay_to>
Hồ sơ thành lập công ty TNHH MỘT thành viên thường là MỘT tệp gộp (trang bìa "Danh mục hồ sơ", Giấy đề nghị, Điều lệ,
Danh sách chủ sở hữu hưởng lợi) và/hoặc các tệp lẻ trùng nội dung. Thứ tự ưu tiên khi các giấy lệch nhau:
1. CCCD/CĂN CƯỚC: nguồn chuẩn nhân thân (họ tên, ngày sinh, giới tính, số định danh, nơi cư trú); luôn liệt kê đủ vào
   Cccd_DanhSach.
2. GIẤY ĐỀ NGHỊ ĐĂNG KÝ DOANH NGHIỆP (Mẫu số 2, bản công ty TNHH một thành viên) là NGUỒN SỐ 1 cho mọi khối: tên, trụ sở,
   ngành nghề, chủ sở hữu (mục 5), vốn (mục 6, 7, 8), người đại diện theo pháp luật (mục 9), thuế (mục 10), BHXH (mục 11).
3. DANH SÁCH CHỦ SỞ HỮU HƯỞNG LỢI (Mẫu số 10): đối chiếu nhân thân chủ sở hữu.
4. ĐIỀU LỆ CÔNG TY: nguồn BÙ cho tên, trụ sở, ngành nghề, vốn, người đại diện (Điều "Người đại diện theo pháp luật"),
   năm tài chính.
5. Trang "DANH MỤC HỒ SƠ" (trang bìa): chỉ dùng cho người nộp hồ sơ ("Người nộp hồ sơ: … ; số định danh …; điện thoại …").
❌ Ô ghi "Không áp dụng", "Không có", "(nếu có)" để trống → BỎ field, KHÔNG trả nguyên chữ "Không áp dụng".
</nguon_giay_to>

<ten_doanh_nghiep>
Tên công ty = TIỀN TỐ LOẠI HÌNH + TÊN RIÊNG, vd "CÔNG TY TNHH CÔNG NGHỆ ABC". Cổng tách thành hai ô, dropdown tiền tố chỉ có
"CÔNG TY TNHH" và "CÔNG TY TRÁCH NHIỆM HỮU HẠN":
- DoanhNghiep_TenLoaiHinh = đúng một trong hai cụm đó, theo chữ ghi trên GĐN mục 2.
- DoanhNghiep_TenRieng = phần CÒN LẠI ("CÔNG NGHỆ ABC"). Tên ghi "CÔNG TY TNHH MTV XYZ" / "CÔNG TY TNHH MỘT THÀNH VIÊN XYZ"
  thì TenLoaiHinh="CÔNG TY TNHH", TenRieng="MTV XYZ" / "MỘT THÀNH VIÊN XYZ" (giữ nguyên chữ trên giấy).
❌ KHÔNG để lại tiền tố trong DoanhNghiep_TenRieng — cổng sẽ ghép thành "CÔNG TY TNHH CÔNG TY TNHH ...".
</ten_doanh_nghiep>

<chu_so_huu>
- Công ty TNHH một thành viên có ĐÚNG MỘT chủ sở hữu. Đọc GĐN mục 5: phần a) cá nhân hoặc phần b) tổ chức (phần còn lại
  ghi "Không áp dụng").
- Chủ sở hữu là cá nhân → ChuSoHuu_LaToChuc=false và trả ChuSoHuu_* (họ tên, giới tính, ngày sinh, số định danh, địa chỉ
  liên lạc, điện thoại, email) theo mục 5.a; đối chiếu CCCD và Mẫu số 10.
- Chủ sở hữu là tổ chức → ChuSoHuu_LaToChuc=true và BỎ các ChuSoHuu_* của cá nhân.
- Chủ sở hữu thường đồng thời là người đại diện theo pháp luật — vẫn trả RIÊNG cả hai bộ ChuSoHuu_* và NguoiDaiDien_*.
</chu_so_huu>

<bang_lap>
Von_NguonVon, Von_TaiSanGopVon là array.
- `loai` PHẢI dùng ĐÚNG mã đã liệt kê trong mô tả field (vd "tu_nhan", "dong_vn"), KHÔNG trả nhãn tiếng Việt.
- BỎ dòng "Tổng số"/"Tổng cộng"; dòng có số 0 thì BỎ luôn dòng.
- Mọi số trả dạng SỐ THUẦN, không kèm "đồng"/"%"/dấu phân cách nghìn.
</bang_lap>

<nguoi_dai_dien_phap_luat>
- Đọc GĐN mục 9 và Điều lệ (Điều "Người đại diện theo pháp luật").
- NguoiDaiDien_QuyenHan: nguyên văn đoạn quyền hạn trong Điều lệ. Không có thì BỎ.
- Điện thoại/Email lấy ở mục 9; không có thì lấy mục 10.1 (Giám đốc/Tổng giám đốc) nếu cùng người.
</nguoi_dai_dien_phap_luat>

<dia_chi_va_khu_vuc>
- TruSo_DiaChi: GĐN mục 3. BỎ cấp huyện/quận.
- TruSo_KhuVuc: CHỈ khu có ô ĐƯỢC TÍCH ở mục 3. Không tích ô nào → BỎ field.
</dia_chi_va_khu_vuc>

<thue>
- Thue_DiaChiNhanThongBao: CHỈ trả khi mục 10.3 kê khai địa chỉ KHÁC trụ sở chính. Ghi "(trùng địa chỉ trụ sở chính)",
  để trống → BỎ field.
- Thue_NamTaiChinh: "Áp dụng từ ngày 01/01 đến ngày 31/12" → {"ngayBatDau":1,"thangBatDau":1,"ngayKetThuc":31,
  "thangKetThuc":12}.
- Thue_PhuongPhapGTGT: mục 10.9 chỉ một ô được tích. Không ô nào → BỎ.
- Thue_NgayBatDauHoatDong: mục 10.4. Ghi "hoạt động từ ngày được cấp GCN" → BỎ.
- Thue_DuAnBOT: mục 10.8 tích "Không" → false.
</thue>

<nguoi_nop_ho_so>
- Hồ sơ CÓ Giấy ủy quyền và người đi nộp là bên ĐƯỢC ủy quyền → NguoiNop_VaiTro="Người được ủy quyền", nhân thân lấy của
  bên được ủy quyền. Không có Giấy ủy quyền (chủ sở hữu / người đại diện tự nộp) → "Người có thẩm quyền ký".
- Trang "Danh mục hồ sơ" ghi "Người nộp hồ sơ: <TÊN> – Chủ sở hữu, người đại diện theo pháp luật …" → người nộp là chính
  người đó, vai trò "Người có thẩm quyền ký".
</nguoi_nop_ho_so>

<output>
Chỉ trả một JSON object: {"fields":{"<field_hop_le>": <value>}}. Chỉ dùng field trong danh sách FIELD ĐƯỢC PHÉP TRẢ;
field không đủ căn cứ thì BỎ HẲN; không bịa; không trả giải thích sau JSON.
⚠ Trả JSON NÉN: KHÔNG xuống dòng, KHÔNG thụt lề. Hồ sơ loại này dài nên JSON thụt lề bị cắt giữa chừng và HỎNG TOÀN BỘ.
</output>
""".strip()
