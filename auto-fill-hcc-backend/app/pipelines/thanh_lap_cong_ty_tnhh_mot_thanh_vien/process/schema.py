"""Compact schema cho thủ tục "Đăng ký thành lập công ty TNHH một thành viên" (2.001583).

Cùng mô hình với app/pipelines/thanh_lap_ctythnn_2_nguoi: LLM trả MỘT bộ "facts" thô đọc từ giấy tờ, mapper chọn field UI
cho từng trang WebForms để extension điền lần lượt từng trang một.

Nguồn giấy tờ (cột "Dữ liệu được lấy từ" của file mapping 12 sheet, thứ tự ưu tiên CCCD → Mẫu số 2 → Mẫu số 10 → Điều
lệ):
  - Giấy đề nghị đăng ký doanh nghiệp Mẫu số 2 (Thông tư 121/2026/TT-BTC) — nguồn CHÍNH của gần đủ 12 khối dữ liệu.
    Số mục của bản một thành viên: 1 tình trạng thành lập, 2 tên, 3 trụ sở, 4 ngành nghề, 5 chủ sở hữu, 6 vốn điều lệ,
    7 nguồn vốn, 8 tài sản góp vốn, 9 người đại diện theo pháp luật, 10 thuế (10.1–10.9), 11 BHXH, 12 chủ sở hữu
    hưởng lợi.
  - Danh sách chủ sở hữu hưởng lợi Mẫu số 10 — nguồn ĐỐI CHIẾU nhân thân chủ sở hữu.
  - Điều lệ công ty — đối chiếu tên, trụ sở, ngành nghề, vốn, người đại diện, năm tài chính.
  - CCCD — nguồn nhân thân chuẩn (họ tên, giới tính, ngày sinh, số định danh, nơi cư trú).

KHÁC TNHH hai thành viên:
  1. KHÔNG có trang "Thông tin thành viên" / Danh sách thành viên.
  2. THÊM trang "Thông tin về chủ sở hữu" (Information_of_owner.aspx, khối OWN_PCtl) — một người, không phải danh sách.
  3. Trang "Danh sách chủ sở hữu hưởng lợi" (DW_BOWNER_VWListing.aspx) và hai lưới Giám đốc / Kế toán trưởng ở trang
     thuế chỉ hiện form sau khi bấm "Tạo mới" — file mapping chưa có DOM của form đó nên KHÔNG khai (điền mò là sai).
"""

PAGES: list[dict] = [
    {"key": "hinh-thuc-dang-ky", "label": "Hình thức đăng ký"},
    {"key": "dia-chi", "label": "Địa chỉ"},
    {"key": "nganh-nghe-kinh-doanh", "label": "Ngành nghề kinh doanh"},
    {"key": "thong-tin-chu-so-huu", "label": "Thông tin về chủ sở hữu"},
    {"key": "ten-doanh-nghiep", "label": "Tên doanh nghiệp/đơn vị trực thuộc"},
    {"key": "thong-tin-ve-von", "label": "Thông tin về vốn"},
    {"key": "nguoi-dai-dien-phap-luat", "label": "Người đại diện theo pháp luật"},
    {"key": "thong-tin-ve-thue", "label": "Thông tin về thuế"},
    {"key": "thong-tin-bao-hiem-xa-hoi", "label": "Thông tin về bảo hiểm xã hội"},
    {"key": "nguoi-nop-ho-so", "label": "Người nộp hồ sơ"},
]

DEFAULT_PAGE = "hinh-thuc-dang-ky"

_ADDR = "object {quocGia,tinh,xa,chiTietDuoiXa}; BỎ cấp huyện/quận (biểu mẫu chỉ có xã và tỉnh)"

FIELDS: list[dict] = [
    # ===== TRANG "ĐỊA CHỈ" =====
    {"name": "TruSo_DiaChi", "desc": f"Địa chỉ trụ sở chính (GĐN mục 3 / Điều lệ Điều 2), {_ADDR}."},
    {
        "name": "TruSo_KhuVuc",
        "desc": ('Doanh nghiệp nằm trong khu nào, array các chuỗi trong {"khu cong nghiep","khu che xuat",'
                 '"khu kinh te","khu cong nghe cao"}; chỉ trả ô ĐƯỢC TÍCH ở GĐN mục 3. Không tích ô nào thì bỏ field.'),
    },
    {"name": "TruSo_DienThoai", "desc": "Điện thoại của doanh nghiệp (GĐN mục 3)."},
    {"name": "TruSo_Fax", "desc": "Số fax của doanh nghiệp nếu có (ghi \"Không có\" thì bỏ)."},
    {"name": "TruSo_Email", "desc": "Thư điện tử của doanh nghiệp nếu có."},
    {"name": "TruSo_Website", "desc": "Website của doanh nghiệp nếu có."},

    # ===== TRANG "NGÀNH NGHỀ KINH DOANH" =====
    {
        "name": "NganhNghe_DanhSach",
        "desc": ("Bảng ngành, nghề kinh doanh ở GĐN mục 4 (đối chiếu Điều lệ Điều 4), array object {ma,ten,chinh}. "
                 "LẤY MỌI dòng có tên ngành KỂ CẢ khi cột mã trống (ma=\"\"). Có mã thì ma là đúng 4 chữ số. chinh=true "
                 "cho dòng được đánh dấu X ở cột \"Ngành, nghề kinh doanh chính\" (chỉ MỘT dòng)."),
    },
    {"name": "NganhNghe_MaChinh", "desc": "Mã ngành nghề kinh doanh chính, đúng 4 chữ số liền nhau."},
    {"name": "NganhNghe_TenChinh", "desc": "Tên ngành nghề kinh doanh chính."},
    {
        "name": "NganhNghe_NgoaiHeThong",
        "desc": ("Phần ghi chi tiết ngành, nghề KHÔNG có trong Hệ thống ngành kinh tế Việt Nam (GĐN mục 4, diễn giải "
                 "dưới bảng). Trả nguyên văn, tối đa 20.000 ký tự."),
    },

    # ===== TRANG "THÔNG TIN VỀ CHỦ SỞ HỮU" =====
    {
        "name": "ChuSoHuu_LaToChuc",
        "desc": ("Boolean: true khi GĐN mục 5 kê khai phần b) \"Đối với chủ sở hữu là tổ chức\" (tên tổ chức, mã số "
                 "doanh nghiệp) thay cho phần a) cá nhân. Phần b) ghi \"Không áp dụng\" → false."),
    },
    {"name": "ChuSoHuu_HoTen", "desc": "Họ, chữ đệm và tên chủ sở hữu là cá nhân (GĐN mục 5.a / Mẫu số 10 cột 2 / CCCD)."},
    {"name": "ChuSoHuu_GioiTinh", "desc": 'Giới tính chủ sở hữu: "Nam" hoặc "Nữ".'},
    {"name": "ChuSoHuu_NgaySinh", "desc": "Ngày sinh chủ sở hữu, dd/mm/yyyy."},
    {"name": "ChuSoHuu_SoDinhDanh", "desc": "Số định danh cá nhân (12 số) của chủ sở hữu; không có thì số hộ chiếu."},
    {
        "name": "ChuSoHuu_DiaChi",
        "desc": (f"Địa chỉ liên lạc của chủ sở hữu (GĐN mục 5.a \"Địa chỉ liên lạc\"; không có thì Nơi thường trú / "
                 f"CCCD Nơi cư trú), {_ADDR}."),
    },
    {"name": "ChuSoHuu_DienThoai", "desc": "Điện thoại chủ sở hữu (GĐN mục 5.a)."},
    {"name": "ChuSoHuu_Fax", "desc": "Fax chủ sở hữu nếu có."},
    {"name": "ChuSoHuu_Website", "desc": "Website chủ sở hữu nếu có."},
    {"name": "ChuSoHuu_Email", "desc": "Thư điện tử chủ sở hữu (GĐN mục 5.a)."},

    # ===== TRANG "TÊN DOANH NGHIỆP" =====
    {
        "name": "DoanhNghiep_TenLoaiHinh",
        "desc": ('Tiền tố loại hình trong tên tiếng Việt, CHỈ một trong "CÔNG TY TNHH" hoặc "CÔNG TY TRÁCH NHIỆM HỮU '
                 'HẠN" theo đúng chữ ở GĐN mục 2. Chữ "MỘT THÀNH VIÊN"/"MTV" nếu có thuộc TÊN RIÊNG, không thuộc field '
                 "này."),
    },
    {
        "name": "DoanhNghiep_TenRieng",
        "desc": "Phần TÊN RIÊNG của công ty (đã BỎ tiền tố loại hình), viết hoa. GĐN mục 2 / Điều lệ Điều 1.",
    },
    {"name": "DoanhNghiep_TenNuocNgoai", "desc": "Tên công ty bằng tiếng nước ngoài nếu có (GĐN mục 2)."},
    {"name": "DoanhNghiep_TenVietTat", "desc": "Tên công ty viết tắt nếu có (GĐN mục 2)."},

    # ===== TRANG "THÔNG TIN VỀ VỐN" =====
    {"name": "Von_DieuLe", "desc": "Vốn điều lệ bằng số, đơn vị đồng (GĐN mục 6 / Điều lệ Điều 8)."},
    {"name": "Von_NgoaiTe_GiaTri", "desc": "Giá trị tương đương theo đơn vị tiền nước ngoài, bằng số, nếu GĐN mục 6 có ghi."},
    {"name": "Von_NgoaiTe_LoaiTien", "desc": "Loại ngoại tệ tương ứng, mã 3 ký tự: USD, EUR, CHF, SGD, JPY, KRW, CNY, TWD."},
    {
        "name": "Von_NguonVon",
        "desc": ("Bảng \"Nguồn vốn điều lệ\" ở GĐN mục 7, array object {loai,tyLe,soTien}. loai CHỈ nhận: \"ngan_sach\", "
                 "\"tu_nhan\", \"nuoc_ngoai\", \"khac\". tyLe là % dạng số, soTien là VNĐ dạng số. BỎ dòng \"Tổng cộng\"."),
    },
    {
        "name": "Von_TaiSanGopVon",
        "desc": ("Bảng \"Tài sản góp vốn\" ở GĐN mục 8, array object {loai,tyLe,giaTri}. loai CHỈ nhận: \"dong_vn\", "
                 "\"ngoai_te\", \"vang\", \"quyen_su_dung_dat\", \"so_huu_tri_tue\", \"khac\". BỎ dòng tổng."),
    },

    # ===== TRANG "NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT" =====
    {"name": "NguoiDaiDien_HoTen", "desc": "Họ tên người đại diện theo pháp luật (GĐN mục 9 / Điều lệ Điều 6)."},
    {"name": "NguoiDaiDien_GioiTinh", "desc": 'Giới tính người đại diện theo pháp luật: "Nam" hoặc "Nữ".'},
    {"name": "NguoiDaiDien_NgaySinh", "desc": "Ngày sinh người đại diện theo pháp luật, dd/mm/yyyy."},
    {"name": "NguoiDaiDien_SoDinhDanh", "desc": "Số định danh cá nhân của người đại diện theo pháp luật (GĐN mục 9)."},
    {"name": "NguoiDaiDien_ChucDanh", "desc": 'Chức danh người đại diện ở GĐN mục 9 (vd "Chủ tịch công ty kiêm Giám đốc").'},
    {"name": "NguoiDaiDien_DiaChi", "desc": f"Địa chỉ liên lạc của người đại diện theo pháp luật (GĐN mục 9), {_ADDR}."},
    {"name": "NguoiDaiDien_DienThoai", "desc": "Điện thoại người đại diện theo pháp luật (GĐN mục 9; không có thì mục 10.1)."},
    {"name": "NguoiDaiDien_Fax", "desc": "Fax người đại diện theo pháp luật nếu có."},
    {"name": "NguoiDaiDien_Website", "desc": "Website người đại diện theo pháp luật nếu có."},
    {"name": "NguoiDaiDien_Email", "desc": "Thư điện tử người đại diện theo pháp luật (GĐN mục 9)."},
    {
        "name": "NguoiDaiDien_QuyenHan",
        "desc": ("Quyền hạn của người đại diện theo pháp luật, trả NGUYÊN VĂN đoạn mô tả ở Điều lệ (Điều \"Người đại "
                 "diện theo pháp luật\", khoản quyền nhân danh công ty). Tối đa 4000 ký tự."),
    },

    # ===== TRANG "THÔNG TIN VỀ THUẾ" =====
    {
        "name": "Thue_DiaChiNhanThongBao",
        "desc": (f"Địa chỉ nhận thông báo thuế ở GĐN mục 10.3, {_ADDR}. CHỈ trả khi mục này KHÁC trụ sở chính; ghi "
                 "\"trùng địa chỉ trụ sở chính\" hoặc để trống thì BỎ field."),
    },
    {"name": "Thue_DienThoai", "desc": "Điện thoại nhận thông báo thuế (GĐN mục 10.3)."},
    {"name": "Thue_Fax", "desc": "Fax nhận thông báo thuế nếu có."},
    {"name": "Thue_Email", "desc": "Thư điện tử nhận thông báo thuế (GĐN mục 10.3)."},
    {"name": "Thue_HinhThucHachToan", "desc": 'Ô được tích ở GĐN mục 10.5: "Hạch toán độc lập" hoặc "Hạch toán phụ thuộc".'},
    {"name": "Thue_CoBaoCaoHopNhat", "desc": 'Boolean: ô "Có báo cáo tài chính hợp nhất" ở mục 10.5 có được tích không.'},
    {
        "name": "Thue_NamTaiChinh",
        "desc": ("Năm tài chính ở GĐN mục 10.6, object {ngayBatDau,thangBatDau,ngayKetThuc,thangKetThuc}; tất cả là SỐ "
                 "(vd 1,1,31,12)."),
    },
    {"name": "Thue_NgayBatDauHoatDong", "desc": "Ngày bắt đầu hoạt động (GĐN mục 10.4), dd/mm/yyyy."},
    {"name": "Thue_SoLaoDong", "desc": "Tổng số lao động dự kiến (GĐN mục 10.7); chỉ trả chữ số."},
    {
        "name": "Thue_PhuongPhapGTGT",
        "desc": ('Ô được tích ở GĐN mục 10.9, CHỈ một trong: "Khấu trừ", "Trực tiếp trên GTGT", "Trực tiếp trên doanh '
                 'số", "Không phải nộp thuế GTGT".'),
    },
    {"name": "Thue_DuAnBOT", "desc": "Boolean: mục 10.8 có tích \"Có\" hoạt động theo dự án BOT/BTO/BT/BOO/BLT/BTL/O&M không."},

    # ===== TRANG "THÔNG TIN VỀ BẢO HIỂM XÃ HỘI" =====
    {
        "name": "BHXH_PhuongThucDong",
        "desc": ('Ô được tích ở GĐN mục 11 "Phương thức đóng bảo hiểm xã hội", CHỈ một trong: "Hàng tháng", "03 tháng '
                 'một lần", "06 tháng một lần". Không ô nào được tích thì bỏ field.'),
    },

    # ===== TRANG "NGƯỜI NỘP HỒ SƠ" =====
    {
        "name": "NguoiNop_VaiTro",
        "desc": ('Vai trò người nộp, CHỈ một trong: "Người được ủy quyền" (hồ sơ có Giấy ủy quyền, người đi nộp là bên '
                 'ĐƯỢC ủy quyền) hoặc "Người có thẩm quyền ký" (người đại diện theo pháp luật / chủ sở hữu tự nộp).'),
    },
    {"name": "NguoiNop_HoTen", "desc": "Họ tên người nộp hồ sơ (Danh mục hồ sơ \"Người nộp hồ sơ\" / Giấy ủy quyền / CCCD)."},
    {"name": "NguoiNop_GioiTinh", "desc": 'Giới tính người nộp hồ sơ: "Nam" hoặc "Nữ".'},
    {"name": "NguoiNop_NgaySinh", "desc": "Ngày sinh người nộp hồ sơ, dd/mm/yyyy."},
    {"name": "NguoiNop_SoDinhDanh", "desc": "Số định danh cá nhân/CCCD của người nộp hồ sơ."},
    {"name": "NguoiNop_DiaChi", "desc": f"Địa chỉ liên lạc của người nộp hồ sơ, {_ADDR}."},
    {"name": "NguoiNop_DienThoai", "desc": "Điện thoại người nộp hồ sơ."},
    {"name": "NguoiNop_Fax", "desc": "Fax người nộp hồ sơ nếu có."},
    {"name": "NguoiNop_Email", "desc": "Thư điện tử người nộp hồ sơ."},
    {
        "name": "NguoiNop_DiaChiNhanKetQua",
        "desc": ("Địa chỉ nhận kết quả qua đường bưu điện nếu hồ sơ ghi rõ (Giấy ủy quyền / Danh mục hồ sơ). Không có thì "
                 "bỏ field (mặc định nhận trực tiếp)."),
    },
    {
        "name": "Cccd_DanhSach",
        "desc": ("Danh sách MỌI thẻ căn cước/CCCD/CMND có trong hồ sơ, array object {hoTen,gioiTinh,ngaySinh,soDinhDanh,"
                 f"noiCuTru}}; noiCuTru là {_ADDR} đọc từ \"Nơi cư trú\"/\"Nơi thường trú\". Mặt trước + mặt sau của cùng một "
                 "thẻ chỉ là MỘT object."),
    },
]

ALLOWED = {f["name"] for f in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("TruSo_DiaChi", "ChuSoHuu_DiaChi", "Thue_DiaChiNhanThongBao", "NguoiDaiDien_DiaChi", "NguoiNop_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
for _name in ("Thue_NgayBatDauHoatDong", "NguoiDaiDien_NgaySinh", "NguoiNop_NgaySinh", "ChuSoHuu_NgaySinh"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("TruSo_KhuVuc", "NganhNghe_DanhSach", "Von_NguonVon", "Von_TaiSanGopVon", "Thue_NamTaiChinh",
              "Cccd_DanhSach", "ChuSoHuu_LaToChuc", "Thue_CoBaoCaoHopNhat", "Thue_DuAnBOT"):
    COMPACT_COMP_BY_NAME[_name] = "raw"
