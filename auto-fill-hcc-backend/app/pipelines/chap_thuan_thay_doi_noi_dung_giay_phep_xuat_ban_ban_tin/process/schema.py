"""Compact schema cho "Thủ tục chấp thuận thay đổi nội dung ghi trong giấy phép xuất bản bản tin" (1.009386, QT-90).

Cổng Bộ VHTTDL `dichvucong.bvhttdl.gov.vn` (nộp về Sở VHTTDL tỉnh, lĩnh vực G14-TT02 Báo chí) — Angular Material bọc trong
`liz-*`, DOM không có formcontrolname, form và bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. LLM chỉ trả FACT
nguồn; `mapper.enrich` suy tất định ra ô UI theo (section = `.group-header`, name = `<mat-label>`) cho engine
`fill-liz.js`. Theo file mapping "Mapping QT-90 Thay doi giay phep ban tin - Lai Chau" (hồ sơ mẫu, dữ liệu mô phỏng).

Hồ sơ của MỘT cơ quan, tổ chức đã có giấy phép xuất bản bản tin: Văn bản (công văn) đề nghị thay đổi — nguồn chính, mục 1
thông tin tổ chức, mục 2 giấy phép đã cấp, mục 3 bảng nội dung thay đổi, mục 5 người chịu trách nhiệm xuất bản sau khi
thay đổi — + Mẫu trình bày tên gọi bản tin (bản màu) + Tài liệu chứng minh điều kiện người chịu trách nhiệm (danh mục,
quyết định giao nhiệm vụ, văn bằng). Form KHÔNG có ô riêng cho giấy phép / nội dung thay đổi. Trang có:
  - "Ghi chú" (textarea name="description", phần thông tin chung) — mapping: tóm tắt mục 3 nội dung đề nghị thay đổi;
  - "Thông tin người nộp hồ sơ" — cá nhân đăng nhập (mẫu: người chịu trách nhiệm xuất bản MỚI nộp thay tổ chức); tên +
    số định danh cổng khoá;
  - "Thông tin người ủy quyền" (tích ô cùng tên) = tổ chức đề nghị (MST, ngày đăng ký lần đầu, cơ quan cấp, trụ sở);
  - "Thông tin biên lai" — nhập một ô thì phải đủ 5 ô (mapping điền theo tổ chức).
Ô cam kết là checkbox gốc (không phải liz-checkbox) → cảnh báo tự tích.
"""

_VB = "Văn bản đề nghị thay đổi nội dung ghi trong giấy phép xuất bản bản tin (công văn của cơ quan, tổ chức)"
_MAU = "Mẫu trình bày tên gọi bản tin"
_TL = "Tài liệu chứng minh điều kiện (danh mục tài liệu, quyết định giao nhiệm vụ chịu trách nhiệm xuất bản)"

FIELDS: list[dict] = [
    # ---- CCCD (của người đi nộp — mapper so với số định danh tài khoản) ----
    {"name": "Cccd_HoTen", "desc": "Họ và tên in trên thẻ CCCD / Căn cước (nếu hồ sơ có ảnh thẻ). Không có thẻ thì bỏ field."},
    {"name": "Cccd_SoDinhDanh", "desc": "Số CCCD / số định danh cá nhân trên thẻ, 12 chữ số."},
    {"name": "Cccd_NgaySinh", "desc": "Ngày sinh trên thẻ, dd/mm/yyyy."},
    {"name": "Cccd_NgayCap", "desc": "Ngày cấp thẻ (mặt sau, dòng 'Ngày, tháng, năm'), dd/mm/yyyy."},
    {"name": "Cccd_NoiCap", "desc": "Nơi cấp thẻ: 'BỘ CÔNG AN' hoặc 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI'."},
    {"name": "Cccd_NoiCuTru", "desc": "Nơi thường trú / Nơi cư trú trên thẻ, object {tinh,xa,chiTietDuoiXa}."},

    # ---- CƠ QUAN, TỔ CHỨC ĐỀ NGHỊ (mục 1 Văn bản đề nghị) ----
    {
        "name": "ToChuc_Ten",
        "desc": f"Dòng 'Tên cơ quan, tổ chức' mục 1 của {_VB}, nguyên văn, bỏ dấu chấm cuối (không có thì tên cơ quan ban "
                "hành ở góc trái tiêu đề, viết hoa chữ đầu như câu thường).",
    },
    {
        "name": "ToChuc_TruSo",
        "desc": f"Dòng 'Địa chỉ trụ sở chính' mục 1 của {_VB}, object {{tinh,xa,chiTietDuoiXa}}: chiTietDuoiXa = số nhà, "
                "đường (KHÔNG kèm phường/xã, tỉnh).",
    },
    {"name": "ToChuc_TruSoNguyenVan", "desc": "Cùng địa chỉ trụ sở chính như ToChuc_TruSo nhưng chép nguyên văn cả dòng, bỏ dấu chấm cuối."},
    {"name": "ToChuc_DienThoai", "desc": f"Số 'Điện thoại' của tổ chức ở mục 1 {_VB}, chép như in."},
    {"name": "ToChuc_Email", "desc": f"'Thư điện tử' / Email của tổ chức ở mục 1 {_VB}. Không đọc thấy thì bỏ, KHÔNG bịa."},
    {
        "name": "ToChuc_MaSo",
        "desc": f"'Mã số doanh nghiệp' / mã số thuế của tổ chức ở dòng Giấy chứng nhận đăng ký doanh nghiệp mục 1 {_VB}, "
                "chỉ chữ số.",
    },
    {"name": "ToChuc_NgayCapLanDau", "desc": f"Ngày 'đăng ký lần đầu' ở mục 1 {_VB}, dd/mm/yyyy. KHÔNG lấy ngày 'đăng ký thay đổi lần thứ …'."},
    {"name": "ToChuc_CoQuanCap", "desc": f"'Cơ quan cấp' giấy chứng nhận đăng ký doanh nghiệp ở mục 1 {_VB}, nguyên văn (vd 'Phòng Đăng ký kinh doanh, Sở Tài chính tỉnh …')."},

    # ---- GIẤY PHÉP ĐÃ CẤP + NỘI DUNG ĐỀ NGHỊ THAY ĐỔI (ô Ghi chú) ----
    {"name": "GiayPhep_So", "desc": f"Số giấy phép xuất bản bản tin đã được cấp (mục 2 {_VB}), vd '15/GP-STTTT'."},
    {"name": "GiayPhep_Ngay", "desc": f"Ngày cấp giấy phép xuất bản bản tin đã được cấp (mục 2 {_VB}), dd/mm/yyyy."},
    {
        "name": "NoiDungDeNghi",
        "desc": f"Tóm tắt bảng mục 3 'Nội dung đề nghị thay đổi' của {_VB} thành MỘT câu bắt đầu bằng 'Đề nghị chấp thuận "
                "thay đổi', mỗi dòng của bảng một ý: tên bản tin → 'tên bản tin “<cũ>” thành “<mới>”'; người chịu trách "
                "nhiệm → 'người chịu trách nhiệm xuất bản bản tin từ ông/bà <tên cũ> sang ông/bà <tên mới>' (chỉ họ tên, "
                "bỏ chức vụ); nội dung khác → '<nội dung> từ “<cũ>” thành “<mới>”'. GIỮ NGUYÊN VĂN giá trị cũ / mới như "
                "Văn bản ghi, gộp các ý bằng ', ' và ' và '. Không thêm lý do, không nêu số giấy phép.",
    },

    # ---- NGƯỜI CHỊU TRÁCH NHIỆM XUẤT BẢN SAU KHI THAY ĐỔI (mục 5 Văn bản đề nghị) ----
    {
        "name": "NguoiTN_HoTen",
        "desc": f"'Họ và tên' mục 5 'Thông tin người chịu trách nhiệm xuất bản bản tin sau khi thay đổi' của {_VB} (không "
                f"có thì người được giao ở Điều 1 quyết định trong {_TL}). KHÔNG lấy người chịu trách nhiệm CŨ, người ký.",
    },
    {"name": "NguoiTN_NgaySinh", "desc": f"'Ngày, tháng, năm sinh' mục 5 {_VB} (hoặc ngày sinh trong {_TL}), dd/mm/yyyy."},
    {"name": "NguoiTN_SoDinhDanh", "desc": f"'Số định danh cá nhân' / số CCCD mục 5 {_VB} (hoặc trong {_TL}), chỉ chữ số."},
    {"name": "NguoiTN_NgayCap", "desc": f"'Ngày cấp' số định danh ở mục 5 {_VB}, dd/mm/yyyy."},
    {"name": "NguoiTN_NoiCap", "desc": f"'Nơi cấp' số định danh ở mục 5 {_VB}, nguyên văn."},
    {
        "name": "NguoiTN_NoiCuTru",
        "desc": f"'Nơi cư trú' mục 5 {_VB}, object {{tinh,xa,chiTietDuoiXa}}: chiTietDuoiXa = số nhà, phố (KHÔNG kèm "
                "phường/xã, tỉnh).",
    },
    {"name": "NguoiTN_DienThoai", "desc": f"'Điện thoại' của người chịu trách nhiệm ở mục 5 {_VB}, chép như in."},
    {"name": "NguoiTN_Email", "desc": f"'Thư điện tử' của người chịu trách nhiệm ở mục 5 {_VB}."},

    {"name": "KinhGui", "desc": f"Dòng 'Kính gửi' của {_VB}, nguyên văn, bỏ dấu chấm cuối."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _n in ("Cccd_NgaySinh", "Cccd_NgayCap", "ToChuc_NgayCapLanDau", "GiayPhep_Ngay", "NguoiTN_NgaySinh",
           "NguoiTN_NgayCap"):
    COMPACT_COMP_BY_NAME[_n] = "x-date"
for _n in ("Cccd_NoiCuTru", "ToChuc_TruSo", "NguoiTN_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_n] = "x-select-area"

# ---- UI fields cho engine fill-liz.js — khớp (section, mat-label) ----
S_NOP = "Thông tin người nộp hồ sơ"
S_UQ = "Thông tin người ủy quyền"
# "Ghi chú" (textarea name="description") ở phần thông tin chung, không thuộc khối nào → section rỗng, engine chỉ nhận
# khi nhãn là DUY NHẤT trên trang (như 1.005452 cùng cổng).
S_CHUNG = ""
S_BL = "biên lai"

UY_QUYEN_CHECKBOX = "Thông tin người ủy quyền"
LABEL_GHI_CHU = "Ghi chú"
LABEL_TEN_UQ = "Tên người / Tên đơn vị ủy quyền"
LABEL_MST_UQ = "CMND/Hộ chiếu/MST Doanh nghiệp"

# (section, nhãn, comp, aliases). Cố ý BỎ "Tên người nộp / Tên đơn vị" + "CMND/Hộ chiếu/MST" (cổng khoá theo tài khoản),
# "Ngày sinh" của khối ủy quyền (bên ủy quyền là tổ chức), "CCCD nhân viên tư vấn" và ô VNPost (mapping: để trống).
UI_FIELDS: list[tuple[str, str, str, tuple[str, ...]]] = [
    (S_CHUNG, LABEL_GHI_CHU, "liz-input", ()),

    (S_NOP, "Ngày sinh", "liz-date", ()),
    (S_NOP, "Ngày cấp", "liz-date", ()),
    (S_NOP, "Nơi cấp", "liz-input", ()),
    (S_NOP, "Số điện thoại", "liz-input", ()),
    (S_NOP, "Email", "liz-input", ()),
    (S_NOP, "Địa chỉ hành chính", "liz-select", ()),
    (S_NOP, "Địa chỉ chi tiết", "liz-input", ()),

    (S_UQ, LABEL_TEN_UQ, "liz-input", ("Tên người / Đơn vị ủy quyền",)),
    (S_UQ, LABEL_MST_UQ, "liz-input", ()),
    (S_UQ, "Ngày cấp", "liz-date", ()),
    (S_UQ, "Nơi cấp", "liz-input", ()),
    (S_UQ, "Số điện thoại", "liz-input", ()),
    (S_UQ, "Email", "liz-input", ()),
    (S_UQ, "Địa chỉ hành chính", "liz-select", ()),
    (S_UQ, "Địa chỉ chi tiết", "liz-input", ()),

    # Thông tin biên lai — nhập một ô thì cổng bắt nhập đủ 5 ô.
    (S_BL, "Tên khách hàng/đơn vị", "liz-input", ("Tên khách hàng/ Đơn vị", "Tên khách hàng/ đơn vị", "Tên khách hàng")),
    (S_BL, "MST/Số CCCD", "liz-input", ("MST/ Số CCCD", "Mã số thuế/Số CCCD")),
    (S_BL, "Địa chỉ", "liz-input", ()),
    (S_BL, "Số điện thoại", "liz-input", ()),
    (S_BL, "Email", "liz-input", ()),
]

COMP_BY_UI = {(s, l): c for s, l, c, _a in UI_FIELDS}
ALIASES_BY_UI = {(s, l): list(a) for s, l, _c, a in UI_FIELDS if a}
