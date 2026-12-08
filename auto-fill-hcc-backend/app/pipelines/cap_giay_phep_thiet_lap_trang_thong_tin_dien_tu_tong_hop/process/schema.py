"""Compact schema cho "Thủ tục cấp Giấy phép thiết lập trang thông tin điện tử tổng hợp" (mã 2.001098, QT-78).

Cổng Bộ VHTTDL `dichvucong.bvhttdl.gov.vn` — Angular Material bọc trong `liz-*`, DOM không có formcontrolname, form và
bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. LLM chỉ trả FACT nguồn; `mapper.enrich` suy tất định ra ô UI theo
(section = `.group-header`, name = `<mat-label>`) cho engine `fill-liz.js`. Theo file mapping
"Mapping_QT78_Cap_GP_trang_TTDT_tong_hop" (hồ sơ mẫu Công ty CP Công nghệ iDân, dữ liệu mô phỏng).

Hồ sơ của MỘT cơ quan / tổ chức / doanh nghiệp: Đơn đề nghị Mẫu số 16 (NĐ 147/2024/NĐ-CP, nguồn thao tác chính) + bản
sao GCN đăng ký doanh nghiệp + Đề án hoạt động + bản in giao diện + văn bản thỏa thuận hợp tác với cơ quan báo chí. Trang:
  - "Thông tin người nộp hồ sơ" — cá nhân đăng nhập; tên + số định danh cổng khoá;
  - "Thông tin người ủy quyền" (khối ẩn, hiện khi tích ô cùng tên) = chủ hồ sơ là doanh nghiệp: mapping đưa Phần I mục 2
    (tên) và mục 5 (điện thoại, thư điện tử) của Mẫu 16 vào khối này vì eForm không có ô riêng;
  - khối Mẫu 16 Phần I / II / III (Thông tin chung, Mô tả tóm tắt, Nhân sự chịu trách nhiệm / quản lý nội dung, Đầu mối
    liên hệ);
  - "Thông tin biên lai" — nhập một ô thì phải đủ 5 ô.

⚑ DOM MẪU BỊ GOOGLE DỊCH: nhãn / tiêu đề khối thật chưa biết. Nhãn lấy theo chữ của Mẫu số 16 (cột "Tên trường" của file
mapping), kèm alias. Nhãn duy nhất trên trang gửi section RỖNG; nhãn LẶP với khối khác ("Nơi cấp", "Họ và tên", "Chức
danh", "Email"…) KHÔNG được gửi section rỗng (engine sẽ trả ô đầu tiên cùng nhãn — của người nộp): gửi tiêu đề nhóm suy từ
DOM ("Nhân sự chịu trách nhiệm trước pháp luật", "Nhân sự quản lý nội dung", "Đầu mối liên hệ") hoặc cụm đoán + `after`.
"""

_DON = "Đơn đề nghị cấp giấy phép thiết lập trang thông tin điện tử tổng hợp (Mẫu số 16)"
_GCN = "Giấy chứng nhận đăng ký doanh nghiệp (bản sao)"
_DE_AN = "Đề án hoạt động trang thông tin điện tử tổng hợp"

FIELDS: list[dict] = [
    # ---- CCCD (của người đi nộp — mapper so với số định danh tài khoản) ----
    {"name": "Cccd_HoTen", "desc": "Họ và tên in trên thẻ CCCD / Căn cước (nếu hồ sơ có ảnh thẻ). Không có thẻ thì bỏ field."},
    {"name": "Cccd_SoDinhDanh", "desc": "Số CCCD / số định danh cá nhân trên thẻ, 12 chữ số."},
    {"name": "Cccd_NgaySinh", "desc": "Ngày sinh trên thẻ, dd/mm/yyyy."},
    {"name": "Cccd_NgayCap", "desc": "Ngày cấp thẻ (mặt sau, dòng 'Ngày, tháng, năm'), dd/mm/yyyy."},
    {"name": "Cccd_NoiCap", "desc": "Nơi cấp thẻ: 'BỘ CÔNG AN' hoặc 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI'."},
    {"name": "Cccd_NoiCuTru", "desc": "Nơi thường trú / Nơi cư trú trên thẻ, object {tinh,xa,chiTietDuoiXa}."},

    # ---- NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT trên GCN ĐKDN (mục 4) ----
    {"name": "DaiDien_HoTen", "desc": f"Mục 'Người đại diện theo pháp luật' của {_GCN}: Họ và tên."},
    {"name": "DaiDien_SoGiayTo", "desc": f"'Số giấy tờ pháp lý của cá nhân' của người đại diện trên {_GCN}, chỉ chữ số."},
    {"name": "DaiDien_NgaySinh", "desc": f"'Sinh ngày' của người đại diện trên {_GCN}, dd/mm/yyyy."},
    {"name": "DaiDien_NgayCap", "desc": f"'Ngày cấp' giấy tờ pháp lý của người đại diện trên {_GCN}, dd/mm/yyyy."},
    {"name": "DaiDien_NoiCap", "desc": f"'Nơi cấp' giấy tờ pháp lý của người đại diện trên {_GCN}, nguyên văn."},
    {"name": "DaiDien_ThuongTru", "desc": f"'Địa chỉ thường trú' của người đại diện trên {_GCN}, object {{tinh,xa,chiTietDuoiXa}}."},

    # ---- DOANH NGHIỆP (chủ hồ sơ) ----
    {
        "name": "ToChuc_Ten",
        "desc": f"Phần I mục 2 'Tên cơ quan, tổ chức, doanh nghiệp thiết lập trang…' của {_DON}: CHỈ tên (bỏ phần '(tên viết "
                f"tắt: …)'); không có Đơn thì 'Tên công ty viết bằng tiếng Việt' của {_GCN}.",
    },
    {"name": "ToChuc_MaSo", "desc": f"Mã số doanh nghiệp (GCN ĐKDN số) — '{_GCN}: Mã số doanh nghiệp' hoặc Phần I mục 4 {_DON}, chỉ chữ số."},
    {"name": "ToChuc_NgayCapLanDau", "desc": f"Ngày 'Đăng ký lần đầu' / 'cấp lần đầu ngày' của giấy chứng nhận, dd/mm/yyyy. KHÔNG lấy ngày đăng ký thay đổi."},
    {
        "name": "ToChuc_CoQuanCap",
        "desc": f"Cơ quan cấp giấy chứng nhận HIỆN HÀNH: cụm 'do … cấp' SAU 'đăng ký thay đổi lần thứ …' ở Phần I mục 4 {_DON}, "
                f"hoặc tiêu đề góc trái {_GCN} ('PHÒNG ĐĂNG KÝ KINH DOANH VÀ TÀI CHÍNH DOANH NGHIỆP' + 'SỞ TÀI CHÍNH THÀNH PHỐ "
                "…' → 'Phòng Đăng ký kinh doanh và Tài chính doanh nghiệp – Sở Tài chính thành phố …').",
    },
    {"name": "ToChuc_NoiCap", "desc": f"Địa danh 'tại …' cuối Phần I mục 4 {_DON} (vd 'thành phố Hà Nội'). Không có thì bỏ."},
    {
        "name": "ToChuc_TruSo",
        "desc": f"'Địa chỉ trụ sở chính' (Phần I mục 3 {_DON} / mục 2 {_GCN}), object {{tinh,xa,chiTietDuoiXa}}: chiTietDuoiXa = "
                "tầng, tòa nhà, số nhà, phố (KHÔNG kèm phường, tỉnh).",
    },
    {"name": "ToChuc_TruSoNguyenVan", "desc": f"'Địa chỉ trụ sở chính' chép NGUYÊN VĂN một dòng như in trên {_GCN} (không có thì {_DON})."},
    {"name": "ToChuc_TruSoGiaoDich", "desc": f"'Địa chỉ trụ sở giao dịch (nếu có)' Phần I mục 3 {_DON}, nguyên văn kể cả 'Không có; …'."},
    {"name": "ToChuc_CoQuanChuQuan", "desc": f"Phần I mục 1 'Tên cơ quan chủ quản (nếu có)' {_DON}, nguyên văn kể cả 'Không có (…)'. KHÔNG lấy 'Đơn vị chủ quản' ở chân trang giao diện."},
    {"name": "ToChuc_DienThoai", "desc": f"Số điện thoại ở Phần I mục 5 'Điện thoại/Fax' {_DON} (phần trước '/ Fax'), chép như in."},
    {"name": "ToChuc_Fax", "desc": f"Số Fax ở Phần I mục 5 {_DON} (hoặc {_GCN}), chép như in."},
    {"name": "ToChuc_Email", "desc": f"'Thư điện tử' Phần I mục 5 {_DON} / 'Email' {_GCN}."},
    {"name": "ToChuc_Website", "desc": f"'Website' Phần I mục 5 {_DON} / {_GCN}, nguyên văn."},

    # ---- PHẦN II. MÔ TẢ TÓM TẮT (Đơn) — chép NGUYÊN VĂN ----
    {"name": "Trang_Ten", "desc": f"Phần II mục 1 'Tên trang (nếu có)' {_DON}."},
    {"name": "Trang_MucDich", "desc": f"Phần II mục 2 'Mục đích thiết lập…' {_DON}, NGUYÊN VĂN cả đoạn."},
    {"name": "Trang_NoiDung", "desc": f"Phần II mục 3 'Nội dung thông tin…; các chuyên mục, loại hình thông tin' {_DON}, NGUYÊN VĂN cả đoạn."},
    {"name": "Trang_DoiTuong", "desc": f"Phần II mục 4 'Đối tượng phục vụ' {_DON}, nguyên văn."},
    {"name": "Trang_NguonTin", "desc": f"Phần II mục 5 'Nguồn tin' {_DON}, NGUYÊN VĂN cả đoạn."},
    {"name": "Trang_BaoChiLienKet", "desc": f"Phần II mục 6 'Tên cơ quan báo chí, lĩnh vực thông tin liên kết' {_DON}, nguyên văn."},
    {"name": "Trang_PhuongThuc", "desc": f"Câu dẫn của Phần II mục 7 'Phương thức cung cấp thông tin' {_DON} (phần trước 'a)'), nguyên văn."},
    {"name": "Trang_TenMien", "desc": f"Phần II mục 7a 'Trên trang thông tin điện tử tại tên miền' {_DON}, nguyên văn (vd 'abc.vn (https://abc.vn)')."},
    {"name": "Trang_UngDung", "desc": f"Phần II mục 7b: TÊN ứng dụng trong 'Qua ứng dụng “…”' {_DON}, bỏ ngoặc kép. Không có ứng dụng thì bỏ."},
    {"name": "Trang_KhoUngDung", "desc": f"Phần II mục 7b: cụm sau 'phân phối trên kho ứng dụng' {_DON}, nguyên văn."},
    {"name": "Trang_NhaCungCapInternet", "desc": f"Phần II mục 8 'Nhà cung cấp dịch vụ kết nối Internet' {_DON}, nguyên văn."},
    {"name": "Trang_MayChu", "desc": f"Phần II mục 9 'Địa điểm đặt hệ thống máy chủ…' {_DON}, nguyên văn."},
    {"name": "TN_HoTen", "desc": f"Phần II mục 10a 'Nhân sự chịu trách nhiệm trước pháp luật' — Họ và tên {_DON}."},
    {"name": "TN_ChucDanh", "desc": f"Mục 10a — Chức danh {_DON}, nguyên văn."},
    {"name": "TN_DienThoai", "desc": f"Mục 10a — 'Số điện thoại liên lạc (cả cố định và di động)' {_DON}, chép như in (cả hai số)."},
    {"name": "QL_HoTen", "desc": f"Phần II mục 10b 'Nhân sự quản lý nội dung' — Họ và tên {_DON}."},
    {"name": "QL_ChucDanh", "desc": f"Mục 10b — Chức danh {_DON}, nguyên văn."},
    {"name": "QL_DienThoai", "desc": f"Mục 10b — 'Số điện thoại liên lạc (cả cố định và di động)' {_DON}, chép như in."},
    {"name": "Trang_ThoiHan", "desc": f"Phần II mục 11 'Thời gian đề nghị cấp phép' {_DON} (vd '05 năm 00 tháng')."},
    {"name": "Trang_EmailNhanMa", "desc": f"Phần II mục 12 'Địa chỉ thư điện tử nhận đoạn mã…' {_DON}."},
    {"name": "TaiLieuKemTheo", "desc": f"Phần III 'Tài liệu kèm theo' {_DON}: các mục đánh số, MỖI MỤC MỘT DÒNG, nguyên văn."},
    {"name": "DauMoi_HoTen", "desc": f"Dòng '(Đầu mối liên hệ về hồ sơ cấp phép: Ông/Bà … – …)' cuối {_DON}: họ tên, bỏ 'Ông/Bà'."},
    {"name": "DauMoi_ChucVu", "desc": "Dòng 'Đầu mối liên hệ…': chức vụ (sau dấu '–')."},
    {"name": "DauMoi_DienThoai", "desc": "Dòng 'Đầu mối liên hệ…': điện thoại, chép như in."},
    {"name": "DauMoi_Email", "desc": "Dòng 'Đầu mối liên hệ…': thư điện tử."},
    {"name": "KinhGui", "desc": f"Dòng 'Kính gửi' của {_DON}, nguyên văn."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _n in ("Cccd_NgaySinh", "Cccd_NgayCap", "DaiDien_NgaySinh", "DaiDien_NgayCap", "ToChuc_NgayCapLanDau"):
    COMPACT_COMP_BY_NAME[_n] = "x-date"
for _n in ("Cccd_NoiCuTru", "DaiDien_ThuongTru", "ToChuc_TruSo"):
    COMPACT_COMP_BY_NAME[_n] = "x-select-area"

# ---- UI fields cho engine fill-liz.js — khớp (section, mat-label) ----
S_NOP = "Thông tin người nộp hồ sơ"
S_UQ = "Thông tin người ủy quyền"
S_ANY = ""  # nhãn duy nhất trên trang
# Cụm đoán cho nhãn lặp của khối Mẫu 16 Phần I — không khớp khối người nộp / ủy quyền; ô tìm theo `after`.
S_P1 = "Phần I"
S_TN = "Nhân sự chịu trách nhiệm trước pháp luật"
S_QL = "Nhân sự quản lý nội dung"
S_DM = "Đầu mối liên hệ"
S_BL = "biên lai"  # "Thông tin biên lai" (DOM dịch thành "Thông tin biên tập lai")

UY_QUYEN_CHECKBOX = "Thông tin người ủy quyền"
LABEL_GCN = ("Quyết định thành lập/Điều lệ hoạt động/Giấy chứng nhận đăng ký doanh nghiệp/Giấy chứng nhận đăng ký kinh "
             "doanh/Giấy chứng nhận đầu tư số")
LABEL_CAP_NGAY = "Cấp ngày"
LABEL_DT = "Số điện thoại liên lạc (cả cố định và di động)"
LABEL_MAY_CHU = "Địa điểm đặt hệ thống máy chủ cung cấp dịch vụ tại Việt Nam"

# (section, nhãn, comp, after, aliases). Cố ý BỎ "Tên người nộp" + "CMND/Hộ chiếu/MST" (cổng khoá theo tài khoản), "Ngày
# sinh" của khối ủy quyền (chủ hồ sơ là tổ chức).
UI_FIELDS: list[tuple[str, str, str, tuple[str, ...], tuple[str, ...]]] = [
    (S_NOP, "Ngày sinh", "liz-date", (), ()),
    (S_NOP, "Ngày cấp", "liz-date", (), ()),
    (S_NOP, "Nơi cấp", "liz-input", (), ()),
    (S_NOP, "Số điện thoại", "liz-input", (), ()),
    (S_NOP, "Email", "liz-input", (), ()),
    (S_NOP, "Địa chỉ hành chính", "liz-select", (), ()),
    (S_NOP, "Địa chỉ chi tiết", "liz-input", (), ()),

    (S_UQ, "Tên người / Tên đơn vị ủy quyền", "liz-input", (), ("Tên người / Đơn vị ủy quyền",)),
    (S_UQ, "CMND/Hộ chiếu/MST Doanh nghiệp", "liz-input", (), ()),
    (S_UQ, "Ngày cấp", "liz-date", (), ()),
    (S_UQ, "Nơi cấp", "liz-input", (), ()),
    (S_UQ, "Số điện thoại", "liz-input", (), ()),
    (S_UQ, "Email", "liz-input", (), ()),
    (S_UQ, "Địa chỉ hành chính", "liz-select", (), ()),
    (S_UQ, "Địa chỉ chi tiết", "liz-input", (), ()),

    # Phần I. Thông tin chung
    (S_ANY, "Tên cơ quan chủ quản (nếu có)", "liz-input", (), ("Tên cơ quan chủ quản",)),
    (S_ANY, "Địa chỉ trụ sở chính", "liz-input", (), ("Trụ sở chính địa chỉ",)),
    (S_ANY, "Địa chỉ trụ sở giao dịch (nếu có)", "liz-input", (), ("Địa chỉ trụ sở giao dịch",)),
    (S_ANY, LABEL_GCN, "liz-input", (), (LABEL_GCN.removesuffix(" số"),)),
    (S_ANY, "Cơ quan cấp", "liz-input", (), ()),
    (S_ANY, LABEL_CAP_NGAY, "liz-date", (), ()),
    (S_P1, "Nơi cấp", "liz-input", (LABEL_CAP_NGAY,), ()),
    (S_ANY, "Fax", "liz-input", (), ()),
    (S_ANY, "Website", "liz-input", (), ("Trang web",)),

    # Phần II. Mô tả tóm tắt
    (S_ANY, "Tên trang (nếu có)", "liz-input", (), ("Tên trang",)),
    (S_ANY, "Mục đích thiết lập trang thông tin điện tử tổng hợp", "liz-input", (), ()),
    (S_ANY, "Nội dung thông tin cung cấp trên trang thông tin điện tử tổng hợp; các chuyên mục, loại hình thông tin",
     "liz-input", (), ("Nội dung thông tin cung cấp trên trang thông tin điện tử tổng hợp",)),
    (S_ANY, "Đối tượng phục vụ", "liz-input", (), ()),
    (S_ANY, "Nguồn tin", "liz-input", (), ()),
    (S_ANY, "Tên cơ quan báo chí, lĩnh vực thông tin liên kết (nếu có hoạt động hợp tác liên kết với cơ quan báo chí "
            "sản xuất tin bài)", "liz-input", (), ("Tên cơ quan báo chí, lĩnh vực thông tin liên kết",)),
    (S_ANY, "Phương thức cung cấp thông tin", "liz-input", (), ()),
    (S_ANY, "a) Trên trang thông tin điện tử tại tên miền", "liz-input", (), ()),
    (S_ANY, "b) Qua ứng dụng", "liz-input", (), ()),
    (S_ANY, "Phân phối trên kho ứng dụng", "liz-input", (), ()),
    (S_ANY, "Nhà cung cấp dịch vụ kết nối Internet", "liz-input", (), ()),
    (S_ANY, LABEL_MAY_CHU, "liz-input", (), ()),
    (S_TN, "Họ và tên", "liz-input", (), ()),
    (S_TN, "Chức danh", "liz-input", (), ()),
    (S_TN, LABEL_DT, "liz-input", (), ("Số điện thoại liên lạc",)),
    (S_QL, "Họ và tên", "liz-input", (), ()),
    (S_QL, "Chức danh", "liz-input", (), ()),
    (S_QL, LABEL_DT, "liz-input", (), ("Số điện thoại liên lạc",)),
    (S_ANY, "Thời gian đề nghị cấp phép", "liz-input", (), ("Thời gian đề nghị cấp phép: (Tháng, năm)",)),
    (S_ANY, "Địa chỉ thư điện tử nhận đoạn mã (thể hiện biểu tượng trang thông tin điện tử tổng hợp đã được cấp phép)",
     "liz-input", (), ("Địa chỉ thư điện tử nhận đoạn mã",)),

    # Phần III. Tài liệu kèm theo + đầu mối liên hệ
    (S_ANY, "Tài liệu kèm theo", "liz-input", (), ("Tài liệu",)),
    (S_DM, "Họ và tên", "liz-input", (), ()),
    (S_DM, "Chức vụ", "liz-input", (), ()),
    (S_DM, "Điện thoại", "liz-input", (), ()),
    (S_DM, "Email", "liz-input", (), ()),

    # Thông tin biên lai — nhập một ô thì cổng bắt nhập đủ 5 ô.
    (S_BL, "Tên khách hàng/đơn vị", "liz-input", (), ("Tên khách hàng/ đơn vị", "Tên khách hàng")),
    (S_BL, "MST/Số CCCD", "liz-input", (), ("MST/ Số CCCD", "Mã số thuế/Số CCCD")),
    (S_BL, "Địa chỉ", "liz-input", (), ()),
    (S_BL, "Số điện thoại", "liz-input", (), ()),
    (S_BL, "Email", "liz-input", (), ()),
]

COMP_BY_UI = {(s, l): c for s, l, c, _a, _al in UI_FIELDS}
AFTER_BY_UI = {(s, l): list(a) for s, l, _c, a, _al in UI_FIELDS if a}
ALIASES_BY_UI = {(s, l): list(al) for s, l, _c, _a, al in UI_FIELDS if al}
