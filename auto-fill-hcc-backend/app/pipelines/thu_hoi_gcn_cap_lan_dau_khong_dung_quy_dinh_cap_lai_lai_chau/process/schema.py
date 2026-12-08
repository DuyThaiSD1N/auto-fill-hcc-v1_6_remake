"""Compact schema cho thủ tục 1.115586 — Thu hồi GCN cấp lần đầu không đúng quy định và cấp lại — Lai Châu.

LLM chỉ trả dữ kiện nguồn đọc từ giấy tờ; ô UI do mapper dựng.

Bước 3 theo file mapping "Mapping_TTHC_1.115586_ThuHoiCapLaiGCN_DVC_LaiChau": chỉ ô "Ghi chú" (``HoSoOnline_ghiChu``,
textarea ≤ 500 ký tự, trong ``fieldset#fieldset-thong-tin-khac``) cần điền — liệt kê giấy nằm chung trong tệp "Văn bản
kiến nghị" (Đơn đề nghị + Bảng áp giá + Giấy ủy quyền + Lời chứng thực). "Về việc" cổng điền sẵn đủ tên thủ tục (đã gồm
"cấp lại") → GIỮ NGUYÊN, không phát. Bảng thành phần hồ sơ do planner đính kèm lo.

Bước 2 (file mapping chưa bóc được DOM bước này — sheet "Cảnh báo trường ẩn" mục 1) dùng đúng bộ ô ``CongDan_*`` chuẩn
Lai Châu như 1.115557: người nộp = CHỦ HỒ SƠ = người viết Đơn đề nghị (Bên ủy quyền khi có Giấy ủy quyền). Nguồn nhân
thân theo thứ tự ưu tiên của mapping: thẻ CCCD → Giấy ủy quyền (bên ủy quyền) → Lời chứng thực → Đơn đề nghị → Giấy
chứng nhận (chỉ danh xưng / họ tên). Đơn viết tay hay sai một chữ số CCCD (hồ sơ mẫu: Đơn 012060000302 ≠ Giấy ủy quyền +
Lời chứng thực 012060000002) → số trên giấy có chứng thực thắng, cảnh báo đối chiếu.

Cố ý KHÔNG phát: Quốc gia (chọn sẽ sinh dòng địa chỉ nước ngoài), Fax, Website, Số/Ngày/Nơi cấp GCN/GP (dành cho tổ chức —
KHÔNG nhập số phát hành Giấy chứng nhận QSDĐ), ô ẩn maDMDiaChi, khối ẩn ``ChuHoSo_*``, "Về việc", "Giấy tờ khác".
"""

FIELDS: list[dict] = [
    # Thẻ CCCD/CMND/Căn cước của CHỦ HỒ SƠ (người viết Đơn) — nguồn ưu tiên 1 cho nhân thân.
    {"name": "Cccd_HoTen", "desc": "Họ tên trên thẻ CCCD/CMND/Căn cước của người viết Đơn đề nghị."},
    {"name": "Cccd_SoDinhDanh", "desc": "Số định danh/CCCD/CMND trên thẻ; có thể đọc từ MRZ mặt sau."},
    {"name": "Cccd_NgaySinh", "desc": "Ngày sinh trên thẻ, dd/mm/yyyy."},
    {"name": "Cccd_GioiTinh", "desc": 'Giới tính trên thẻ: "Nam" hoặc "Nữ".'},
    {"name": "Cccd_DanToc", "desc": "Dân tộc IN TRÊN THẺ. Thẻ gắn chip/Căn cước mẫu mới không in dân tộc → bỏ field."},
    {"name": "Cccd_NgayCap",
     "desc": "Ngày cấp thẻ (dòng \"Ngày, tháng, năm / Date, month, year\" mặt sau), dd/mm/yyyy. KHÔNG lấy ngày "
             "\"Có giá trị đến\"."},
    {"name": "Cccd_NoiCap",
     "desc": 'Nơi cấp thẻ. Thẻ Căn cước mới ghi "BỘ CÔNG AN" → "Bộ Công an"; thẻ in "CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ '
             'HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI" → "Cục Cảnh sát quản lý hành chính về trật tự xã hội".'},
    {"name": "Cccd_NoiCuTru",
     "desc": "Nơi thường trú/cư trú IN TRÊN THẺ, object {quocGia,tinh,xa,chiTietDuoiXa}. Thẻ cũ hay còn ghi "
             "thị xã/huyện/tỉnh trước sáp nhập."},

    # Đơn đề nghị (= "Văn bản kiến nghị việc cấp Giấy chứng nhận không đúng quy định") — văn bản tự viết.
    {"name": "Don_HoTen", "desc": "Họ tên người viết Đơn đề nghị (\"Tên tôi là: ...\", hoặc tên dưới \"Người viết đơn\")."},
    {"name": "Don_SoGiayTo",
     "desc": "Số căn cước ghi ngay sau tên người viết Đơn (\"Căn cước CD số ...\", \"CCCD số\"), chỉ chữ số. KHÔNG lấy "
             "số phát hành / số vào sổ Giấy chứng nhận (vd \"BQ185313\", \"CH00132\")."},
    {"name": "Don_NgaySinh", "desc": "Ngày sinh người viết Đơn nếu Đơn có ghi, dd/mm/yyyy. Không ghi → bỏ field."},
    {"name": "Don_DiaChi",
     "desc": "Nơi cư trú người viết Đơn (\"Cư trú tại ...\", \"Địa chỉ\"), object {quocGia,tinh,xa,chiTietDuoiXa}. "
             "Viết liền không dấu phẩy \"Bản A phường B, tỉnh C\": phần sau \"tỉnh\" = tinh, \"phường/xã ...\" = xa, "
             "phần còn lại (bản, thôn, tổ) = chiTietDuoiXa giữ nguyên chữ. KHÔNG lấy địa chỉ thửa đất."},
    {"name": "Don_DienThoai", "desc": "Số điện thoại người viết Đơn nếu có; bỏ dấu chấm/khoảng trắng."},
    {"name": "Don_Email", "desc": "Email người viết Đơn nếu có. Không có → bỏ field."},

    # Giấy ủy quyền — mục I BÊN ỦY QUYỀN (chủ hồ sơ) + tên bên được ủy quyền (chỉ để cảnh báo người đi nộp).
    {"name": "Uq_HoTen", "desc": "Giấy ủy quyền, mục \"I/ BÊN ỦY QUYỀN\": họ tên sau \"Ông:\" / \"Bà:\" ĐẦU TIÊN."},
    {"name": "Uq_XungHo", "desc": "Danh xưng đứng trước tên Bên ủy quyền ở mục I: \"Ông\" hoặc \"Bà\"."},
    {"name": "Uq_NgaySinh",
     "desc": "\"Năm sinh\" của Bên ủy quyền ở mục I. Viết đủ ngày \"01/01/1963\" → dd/mm/yyyy; chỉ có năm → trả năm."},
    {"name": "Uq_SoCccd",
     "desc": "\"Thẻ căn cước công dân số\" của Bên ủy quyền ở mục I, chỉ chữ số (chữ viết tay có dấu chấm ngăn)."},
    {"name": "Uq_NoiCap",
     "desc": "Phần \"Do ... cấp\" của Bên ủy quyền ở mục I, chép nguyên chữ (vd viết tắt \"CTCCSQLHCVTTXH\")."},
    {"name": "Uq_NgayCap", "desc": "\"cấp ngày\" của Bên ủy quyền ở mục I, dd/mm/yyyy."},
    {"name": "Uq_DiaChi",
     "desc": "\"Nơi đăng ký cư trú\" của Bên ủy quyền ở mục I, object {quocGia,tinh,xa,chiTietDuoiXa} như Don_DiaChi."},
    {"name": "Uq_BenDuocUyQuyen",
     "desc": "Giấy ủy quyền, mục \"II/ BÊN ĐƯỢC ỦY QUYỀN\": họ tên sau \"Ông/Bà:\". Chỉ họ tên."},

    # Lời chứng thực chữ ký (thường là trang ngay sau Giấy ủy quyền).
    {"name": "ChungThuc_HoTen",
     "desc": "Lời chứng chứng thực chữ ký, mục \"Chứng thực\": họ tên sau \"Ông/bà\" (người ký giấy được chứng thực). "
             "KHÔNG lấy người tiếp nhận hồ sơ hay người ký chứng thực."},
    {"name": "ChungThuc_SoCccd", "desc": "\"Căn cước công dân số\" trong mục \"Chứng thực\", chỉ chữ số."},

    # Giấy chứng nhận đã cấp — chỉ dự phòng họ tên + danh xưng.
    {"name": "Gcn_HoTen",
     "desc": "Họ tên người sử dụng đất đứng ĐẦU ở mục I của Giấy chứng nhận (\"Ông/Bà: ...\"), bỏ danh xưng. Không lấy "
             "người đứng sau chữ \"Và bà/Và ông\"."},
    {"name": "Gcn_XungHo", "desc": "Danh xưng đứng trước tên đó ở mục I Giấy chứng nhận: \"Ông\" hoặc \"Bà\"."},

    # Ô "Ghi chú" bước 3: giấy nằm chung trong tệp chứa Đơn đề nghị.
    {"name": "TepKienNghi_SoTrang",
     "desc": "Tổng số trang của TỆP chứa Đơn đề nghị (theo mốc \"Trang i/N\" của tệp đó), chỉ chữ số."},
    {"name": "TepKienNghi_CacGiay",
     "desc": "CHỈ khi tệp chứa Đơn đề nghị có từ HAI giấy tờ khác nhau trở lên: liệt kê theo thứ tự trang, mỗi giấy một "
             "object {trang, moTa}. trang = \"1\" hoặc \"2-3\" theo mốc \"Trang i/N\" của tệp. moTa ngắn gọn, tên giấy "
             "viết hoa chữ đầu như câu thường + chi tiết nhận dạng, vd \"Đơn đề nghị (12/11/2026)\", \"Bảng tổng hợp áp "
             "giá đền bù Khu TĐC 2B (2006)\", \"Giấy ủy quyền Lò Văn A → Lò Văn B\", \"Lời chứng thực số 2264, quyển số "
             "01-SCT/CK, ĐC ngày 13/11/2026\". Tệp chỉ có Đơn (dù nhiều trang) → bỏ field."},
]

ALLOWED = {f["name"] for f in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("Cccd_NgaySinh", "Cccd_NgayCap", "Don_NgaySinh", "Uq_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("Cccd_NoiCuTru", "Don_DiaChi", "Uq_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"

# Ô bước 2 (bộ CongDan_* chuẩn Lai Châu, như 1.115557) + ô Ghi chú bước 3. <select> -> dom-select, còn lại dom-input.
UI_COMP_BY_NAME = {
    "CongDan_tenCongDan": "dom-input",            # Họ và tên (*) — cổng tự chuyển IN HOA.
    "CongDan_ngaySinhCongDan": "dom-input",       # Ngày Sinh (*) dd/mm/yyyy.
    "CongDan_gioiTinhCongDan": "dom-select",      # Giới tính (*) — mặc định "Nữ" nên luôn phải chọn lại.
    "CongDan_danTocCongDan": "dom-select",        # Dân tộc (*) — selectpicker; chỉ thẻ cũ in dân tộc.
    "CongDan_soCmnd": "dom-input",                # Số CMND/CCCD (*)
    "CongDan_ngayCapCmnd": "dom-input",           # Ngày cấp CMND/CCCD
    "CongDan_noiCapCmnd": "dom-input",            # Nơi cấp CMND/CCCD
    # Địa chỉ 2 cấp tỉnh → xã: phát maTinhThanh TRƯỚC (danh mục xã nạp theo tỉnh).
    "CongDan_maTinhThanh": "dom-select",          # Tỉnh/Thành phố (*)
    "CongDan_maPhuongXa": "dom-select",           # Phường/Xã/Thị trấn (*)
    "CongDan_diaChi": "dom-input",                # Số nhà/Đường/Tổ/Ấp/Thôn/Xóm (*)
    "CongDan_diDong": "dom-input",                # Di động — nhập liền.
    "CongDan_maTinhCapCMND": "dom-select",        # Nơi cấp CMND (CA Tỉnh) — chỉ CMND do công an tỉnh cấp.
    "CongDan_email": "dom-input",                 # Email
    "CongDan_soCCCD": "dom-input",                # Số CCCD (trùng Số CMND/CCCD)
    "CongDan_noiOHienTai": "dom-input",           # Nơi ở hiện tại (chuỗi đầy đủ)
    "CongDan_diaChiThuongTru": "dom-input",       # Địa chỉ thường trú (chuỗi đầy đủ)
    # Bước 3: textarea "Ghi chú" (Nth.Validator.String maxLength 500). Khai scope fieldset "Thông tin khác" → trang bước 2
    # không có khối đó thì extension bỏ qua ô, không báo trượt; điền khi chạy lại ở bước 3.
    "HoSoOnline_ghiChu": "dom-input",
}

UI_ALIASES = {"CongDan_soCCCD": ["soCCCD"]}
GHI_CHU_SCOPE = "#fieldset-thong-tin-khac"
GHI_CHU_MAX = 500

# Cổng đổ sẵn bước 2 theo TÀI KHOẢN đăng nhập (cán bộ nộp thay) → ô chữ CongDan_* không có nguồn phải xoá về trống.
# Ô chọn (dom-select) không xoá: engine chưa có nhánh bỏ chọn. Ô Ghi chú bước 3 không thuộc nhóm này.
BLANK_TEXT_FIELDS = tuple(
    name for name, comp in UI_COMP_BY_NAME.items() if comp == "dom-input" and name.startswith("CongDan_")
)
# Ô bắt buộc (*) mà xoá về trống thì tô đỏ để cán bộ thấy.
REQUIRED_BLANK = {"CongDan_tenCongDan", "CongDan_ngaySinhCongDan", "CongDan_soCmnd", "CongDan_diaChi"}
