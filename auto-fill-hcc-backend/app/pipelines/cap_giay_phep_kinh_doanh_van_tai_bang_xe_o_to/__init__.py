"""Pipeline "Cấp Giấy phép kinh doanh vận tải bằng xe ô tô, bằng xe bốn bánh có gắn động cơ" (TTHC 1.000703) — cổng DVC
Bộ Xây dựng dvc.moc.gov.vn (Form.io, engine fillFormStandard dom-* + đính kèm attp-row), nộp tại Sở Xây dựng tỉnh.

Chủ thể đề nghị là ĐƠN VỊ KINH DOANH VẬN TẢI (doanh nghiệp / HTX / hộ kinh doanh), người nộp trực tuyến là cá nhân đăng
nhập (thường là chủ hộ / người đại diện theo pháp luật). Theo file Mapping_GPKD_VanTai_BoXayDung:
  Phần I-II  Người nộp + panel doanh nghiệp → data[...] phẳng (chonDoiTuong = Tổ chức, organization/taxCode/…).
  Phần III   Đầu tờ khai điện tử           → data[SoVanBan/TinhThanh/DT/T_CoQuan].
  Phần IV-VI Đơn vị KDVT, người điều hành, đại diện, loại hình → data[T_DonViKinhDoanh][...], data[ThamDinh][...],
             cam kết data[xacNhanThongTin], chữ ký data[diadientheophap].
  Bước 2     Bảng 4 dòng attp-row: Giấy đề nghị → dòng 1, QĐ thành lập bộ phận quản lý an toàn → dòng 2, văn bằng
             người điều hành → dòng 3, QĐ giao nhiệm vụ người điều hành → dòng 4.
Hỗ trợ cài đặt "Lấy người nộp theo tờ khai" (options.submitterMode="owner_as_submitter"): Phần I = người đại diện theo
pháp luật của đơn vị, mở khoá các ô cổng khoá theo VNeID khi khác tài khoản.
"""
