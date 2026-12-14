"""Compact schema cho "Đăng ký phương tiện lần đầu đối với phương tiện chưa khai thác trên đường thủy nội địa"
(1.004088) — cổng DVC Bộ Xây dựng dvc.moc.gov.vn (Form.io, engine fillFormStandard dom-*).

Hồ sơ thường gồm: Đơn đề nghị đăng ký phương tiện thủy nội địa (mẫu cổng Mauon, có xác nhận của UBND cấp xã) + Bản kê
khai điều kiện an toàn (phương tiện không thuộc diện đăng kiểm, mẫu MauBankekhai) hoặc Giấy chứng nhận an toàn kỹ thuật
(thuộc diện đăng kiểm) + Hợp đồng mua bán / đóng mới + biên bản bàn giao + Giấy nộp tiền / biên lai lệ phí trước bạ +
CCCD của chủ phương tiện.

Vai:
- ChuPT_*      : CHỦ PHƯƠNG TIỆN (cá nhân hoặc tổ chức) đứng tên Đơn.
- NguoiDeNghi_*: nhân thân CÁ NHÂN đứng ra khai = chính chủ phương tiện (cá nhân) / người đại diện theo pháp luật (tổ
                 chức) → Phần I người nộp (mặc định khi khớp tài khoản, hoặc khi bật "Lấy người nộp theo tờ khai") + panel
                 cá nhân của eForm.
- NguoiNop_*   : tài khoản đăng nhập nộp thay — CHỈ từ thẻ CCCD context chỉ ra.
- PhuongTien_* : đặc điểm phương tiện (Đơn / Bản kê khai / hợp đồng).
- NguonGoc_*   : phương tiện này được (mua lại / đóng mới …), thời gian, chứng từ lệ phí trước bạ.
- XacNhan_*    : xác nhận của UBND cấp xã trên Đơn.
- Don_*        : Kính gửi, nơi ký, ngày ký, người ký.
"""

_NGUOI = ("nhân thân CÁ NHÂN đứng ra khai: chủ phương tiện là cá nhân → chính người đó; là tổ chức → người đại diện theo "
          "pháp luật ký Đơn")

# --- Chủ phương tiện ---
FIELDS: list[dict] = [
    {"name": "ChuPT_LoaiDoiTuong", "desc": '"Tổ chức" nếu chủ phương tiện là công ty / doanh nghiệp / HTX / hộ kinh doanh '
        '/ cơ quan (có "Mã định danh tổ chức"); "Cá nhân" nếu là một người. Đọc Đơn mục "Tổ chức, cá nhân đăng ký".'},
    {"name": "ChuPT_Ten", "desc": "Tên chủ phương tiện: cá nhân → họ tên IN HOA như CCCD; tổ chức → tên đầy đủ. Đơn / "
        "Bản kê khai mục 'Tổ chức, cá nhân đăng ký' (bỏ phần 'đại diện cho các đồng sở hữu …'), hợp đồng 'BÊN MUA'. "
        "KHÔNG lấy bên bán / cơ sở đóng phương tiện."},
    {"name": "ChuPT_MaDinhDanhToChuc", "desc": "Mã định danh tổ chức / mã số doanh nghiệp / MST (CHỈ khi tổ chức). Đơn "
        "mục 'Mã định danh tổ chức'. Chỉ chữ số. Đơn ghi 'Không áp dụng' thì bỏ."},
    {"name": "ChuPT_DaiDienDongSoHuu", "desc": "Đơn mục 'đại diện cho các đồng sở hữu': chép NGUYÊN VĂN phần Đơn ghi sau "
        "nhãn (vd 'Không có (chủ sở hữu duy nhất)' hoặc tên người đại diện). Đơn để trống / chỉ có dấu chấm thì bỏ."},
    {"name": "ChuPT_TruSo", "desc": "Trụ sở chính (tổ chức) / nơi đăng ký thường trú (cá nhân) của chủ phương tiện, object "
        "{quocGia,tinh,xa,chiTietDuoiXa} theo đơn vị hành chính MỚI. Đơn mục 'Trụ sở chính (1)' → CCCD 'Nơi cư trú' → "
        "hợp đồng 'Nơi thường trú' bên mua. chiTietDuoiXa chỉ số nhà / thôn / xóm, bỏ ngoặc ghi chú."},
    {"name": "ChuPT_DienThoai", "desc": "Số điện thoại chủ phương tiện — Đơn / Bản kê khai mục 'Điện thoại'. Chỉ chữ số."},
    {"name": "ChuPT_Email", "desc": "Email chủ phương tiện — Đơn / Bản kê khai mục 'Email'. Chép nguyên văn, chữ thường."},
    {"name": "ChuPT_NguoiDaiDien", "desc": "CHỈ khi tổ chức: họ tên + chức danh người đại diện theo pháp luật (vd 'Nguyễn "
        "Văn A – Giám đốc'), theo dòng ký 'CHỦ PHƯƠNG TIỆN' của Đơn / GCN đăng ký doanh nghiệp."},
]

# --- Nhân thân cá nhân đứng ra khai ---
FIELDS += [
    {"name": "NguoiDeNghi_HoTen", "desc": f"Họ tên — {_NGUOI}. CCCD → Đơn → Bản kê khai → hợp đồng. IN HOA, có dấu."},
    {"name": "NguoiDeNghi_SoDinhDanh", "desc": f"Số định danh / CCCD / căn cước — {_NGUOI}. CCCD → Đơn mục 'Số định danh "
        "cá nhân…' → hợp đồng → Giấy nộp tiền 'Mã số thuế' (MST cá nhân = số định danh). Chỉ chữ số."},
    {"name": "NguoiDeNghi_NgaySinh", "desc": f"Ngày sinh dd/mm/yyyy — {_NGUOI}. CCCD → Đơn 'ngày, tháng, năm sinh' → hợp "
        "đồng."},
    {"name": "NguoiDeNghi_GioiTinh", "desc": f'Giới tính "Nam"/"Nữ" — {_NGUOI}. CHỈ từ CCCD (Đơn không có ô giới tính).'},
    {"name": "NguoiDeNghi_NgayCap", "desc": f"Ngày cấp CCCD dd/mm/yyyy — {_NGUOI}. CCCD 'Ngày, tháng, năm cấp' → Đơn (ghi "
        "trong ngoặc sau số định danh) → hợp đồng. KHÔNG lấy ngày hết hạn."},
    {"name": "NguoiDeNghi_NoiCap", "desc": f"Nơi cấp CCCD — {_NGUOI}. Chép nguyên văn cơ quan cấp in trên CCCD / dữ liệu "
        "chip / hợp đồng (vd 'Cục Cảnh sát quản lý hành chính về trật tự xã hội', 'Bộ Công an')."},
    {"name": "NguoiDeNghi_DiaChi", "desc": f"Nơi cư trú trên CCCD — {_NGUOI} — object {{quocGia,tinh,xa,chiTietDuoiXa}} "
        "theo đơn vị hành chính MỚI. Không có CCCD thì bỏ."},
]

# --- Người nộp thay (tài khoản đăng nhập) ---
FIELDS += [
    {"name": "NguoiNop_HoTen", "desc": "Họ tên NGƯỜI NỘP (tài khoản đăng nhập) — CHỈ từ thẻ CCCD nguoi_nop_context chỉ "
        "ra; không có thẻ đó thì bỏ."},
    {"name": "NguoiNop_SoDinhDanh", "desc": "Số CCCD người nộp, cùng thẻ trên. Chỉ chữ số."},
    {"name": "NguoiNop_NgaySinh", "desc": "Ngày sinh người nộp, dd/mm/yyyy, cùng thẻ trên."},
    {"name": "NguoiNop_GioiTinh", "desc": 'Giới tính người nộp "Nam"/"Nữ", cùng thẻ trên.'},
    {"name": "NguoiNop_NgayCap", "desc": "Ngày cấp CCCD người nộp, dd/mm/yyyy, cùng thẻ trên."},
    {"name": "NguoiNop_NoiCap", "desc": "Nơi cấp CCCD người nộp, cùng thẻ trên."},
    {"name": "NguoiNop_DiaChi", "desc": "Nơi cư trú người nộp trên thẻ trên, object {quocGia,tinh,xa,chiTietDuoiXa}."},
    {"name": "NguoiNop_DienThoai", "desc": "Số điện thoại người nộp nếu hồ sơ ghi cạnh đúng tên người này. Chỉ chữ số."},
]

# --- Phương tiện ---
FIELDS += [
    {"name": "PhuongTien_Ten", "desc": "Tên phương tiện (vd 'BÌNH AN 05'). Đơn 'Tên phương tiện' → Bản kê khai (ghi kèm "
        "sau loại phương tiện). Chỉ tên, không kèm loại."},
    {"name": "PhuongTien_Loai", "desc": "Loại phương tiện — Bản kê khai 'Loại phương tiện' (bỏ phần '– tên phương tiện "
        "…'), vd 'Thuyền có động cơ (thuyền máy) chở hàng' → hợp đồng."},
    {"name": "PhuongTien_VatLieuVo", "desc": "Vật liệu vỏ — Đơn 'Vật liệu vỏ' → Bản kê khai 'Vật liệu đóng phương tiện'. "
        "Chép nguyên văn."},
    {"name": "PhuongTien_NamHoatDong", "desc": "Đơn mục 'Năm hoạt động', chép nguyên văn (vd 'Chưa hoạt động (đóng mới năm "
        "2026, chưa khai thác)')."},
    {"name": "PhuongTien_NamDong", "desc": "Năm đóng — phần NĂM của Đơn 'Năm và nơi đóng' (vd '2025') → hợp đồng."},
    {"name": "PhuongTien_NoiDong", "desc": "Nơi đóng — phần NƠI của Đơn 'Năm và nơi đóng', bỏ chữ 'tại', viết hoa chữ đầu "
        "(vd 'Thôn A, xã B, tỉnh C')."},
    {"name": "PhuongTien_CongDung", "desc": "Đơn mục 'Công dụng', chép nguyên văn."},
    {"name": "PhuongTien_ChieuDai", "desc": "Chiều dài lớn nhất Lmax, CHỈ SỐ theo mét, giữ dấu phẩy thập phân (vd '7,20')."},
    {"name": "PhuongTien_ChieuRong", "desc": "Chiều rộng lớn nhất Bmax, chỉ số theo mét (vd '1,80')."},
    {"name": "PhuongTien_ChieuCaoMan", "desc": "Chiều cao mạn D, chỉ số theo mét (vd '0,75')."},
    {"name": "PhuongTien_ChieuChim", "desc": "Chiều chìm d, chỉ số theo mét (vd '0,40')."},
    {"name": "PhuongTien_MayLoaiCongSuat", "desc": "Bản kê khai 'Máy (loại, công suất)', chép nguyên văn dạng 'loại / công "
        "suất (sức ngựa)'."},
    {"name": "PhuongTien_TinhTrangThanVo", "desc": "Bản kê khai 'Tình trạng thân vỏ', chép nguyên văn."},
    {"name": "PhuongTien_SucKeoDay", "desc": "Đơn 'Sức kéo, đẩy' — chép nguyên văn phần sau nhãn (vd 'Không áp dụng (không "
        "có chức năng kéo, đẩy) – 0 tấn' hoặc '12 tấn')."},
    {"name": "PhuongTien_TrongTai", "desc": "Trọng tải toàn phần, số theo tấn (vd '1,5'). Đơn → Bản kê khai → hợp đồng."},
    {"name": "PhuongTien_SucChoNguoi", "desc": "Sức chở / số người có thể chở, chỉ số (vd '04'). Đơn → Bản kê khai."},
    {"name": "PhuongTien_ManKho", "desc": "Mạn khô kèm đơn vị như giấy ghi (vd '0,35 m' hoặc '350 mm'). Đơn → Bản kê khai."},
    {"name": "PhuongTien_MayChinh", "desc": "Đơn 'Máy chính (số lượng, kiểu, nước sản xuất, công suất)', chép nguyên văn "
        "nối liền các dòng."},
    {"name": "PhuongTien_MayPhu", "desc": "Đơn 'Máy phụ (nếu có)', chép nguyên văn (vd 'Không có')."},
    {"name": "PhuongTien_DangKiem", "desc": '"Không" nếu hồ sơ có BẢN KÊ KHAI ĐIỀU KIỆN AN TOÀN … KHÔNG THUỘC DIỆN ĐĂNG '
        'KIỂM; "Có" nếu có Giấy chứng nhận an toàn kỹ thuật và bảo vệ môi trường; không rõ thì bỏ.'},
]

# --- Nguồn gốc phương tiện, lệ phí trước bạ ---
FIELDS += [
    {"name": "NguonGoc_PhuongTienNayDuoc", "desc": "MỘT câu theo Đơn mục 'Phương tiện này được (mua lại, hoặc đóng tại…)' "
        "kèm dòng tên cá nhân / tổ chức bên dưới: mua lại → ghi mua lại của ai, theo hợp đồng số … ngày …; đóng mới → ghi "
        "rõ đóng tại đâu, bởi đơn vị / cá nhân nào (tên, GCN đăng ký, người đại diện nếu Đơn ghi). Viết hoa chữ đầu."},
    {"name": "NguonGoc_DiaChi", "desc": "Đơn mục 'Địa chỉ' ngay dưới dòng cá nhân / tổ chức đóng hoặc bán phương tiện."},
    {"name": "NguonGoc_ThoiGian", "desc": "Đơn 'Thời gian (mua, tặng, đóng) … ngày … tháng … năm' → ngày dd/mm/yyyy; Đơn "
        "trống thì ngày nhận bàn giao trên biên bản bàn giao."},
    {"name": "NguonGoc_SoChungTu", "desc": "Số hóa đơn / chứng từ nộp lệ phí trước bạ: Đơn 'Hóa đơn nộp lệ phí trước bạ "
        "số' → Giấy nộp tiền vào NSNN / biên lai dòng 'Số:'. Chỉ số chứng từ (vd '0001234')."},
    {"name": "NguonGoc_SoThamChieu", "desc": "Số tham chiếu của Giấy nộp tiền vào NSNN (dòng 'Số tham chiếu'), nếu có."},
    {"name": "NguonGoc_LoaiChungTu", "desc": "Tên chứng từ lệ phí trước bạ (vd 'Giấy nộp tiền vào NSNN', 'Biên lai thu "
        "lệ phí trước bạ')."},
    {"name": "NguonGoc_NgayChungTu", "desc": "Ngày của chứng từ lệ phí trước bạ (Đơn '… ngày … tháng … năm' sau số hóa "
        "đơn → ngày nộp tiền / hạch toán trên chứng từ), dd/mm/yyyy."},
]

# --- Xác nhận UBND cấp xã, nơi ký ---
FIELDS += [
    {"name": "XacNhan_NoiDung", "desc": "Đơn khối 'Xác nhận của đại diện chính quyền địa phương cấp xã': câu xác nhận đã "
        "điền tên (vd 'Xác nhận ông, bà Nguyễn Văn A đăng ký hộ khẩu thường trú tại địa phương có phương tiện nói trên và "
        "không tranh chấp về quyền sở hữu'). Bỏ chữ '(Nội dung:' và ngoặc. CHỈ khi khối đã có chữ ký / dấu xác nhận; "
        "khối còn trống thì bỏ."},
    {"name": "XacNhan_NguoiKy", "desc": "Cùng khối xác nhận: chức danh + cơ quan + họ tên người ký (vd 'KT. CHỦ TỊCH – PHÓ "
        "CHỦ TỊCH UBND xã A – Trần Văn B'). Khối trống thì bỏ."},
    {"name": "Don_KinhGui", "desc": "Dòng 'Kính gửi:' của Đơn, bỏ chữ 'Kính gửi:'."},
    {"name": "Don_DiaDanh", "desc": "Địa danh dòng ký của CHỦ PHƯƠNG TIỆN cuối Đơn ('……, ngày … tháng … năm …'), chỉ tên "
        "địa danh; Đơn không có thì của Bản kê khai."},
    {"name": "Don_NgayLap", "desc": "Ngày ký của CHỦ PHƯƠNG TIỆN cuối Đơn (không phải ngày xác nhận của xã nếu khác), "
        "dd/mm/yyyy; Đơn không có thì của Bản kê khai."},
    {"name": "Don_NguoiKy", "desc": "Họ tên người ký mục 'CHỦ PHƯƠNG TIỆN (Ký và ghi rõ họ tên)' của Đơn, bỏ chức danh."},
]

ALLOWED = {f["name"] for f in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("NguoiDeNghi_NgaySinh", "NguoiDeNghi_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "NguonGoc_ThoiGian",
              "NguonGoc_NgayChungTu", "Don_NgayLap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuPT_TruSo", "NguoiDeNghi_DiaChi", "NguoiNop_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"

# ---- UI Form.io fields (data[...]) — field-key lấy nguyên DOM (sheet "Mapping eform"). Hai instance Form.io trên CÙNG
# trang dùng chung field-key: #1 Phần I người nộp (occurrence 0), #2 eForm Đơn + Bản kê khai (occurrence 1, mapper gắn).
# Bỏ: ô ẩn (note, noidungyeucaugiaiquyet, ownerFullname, kinhgui1), nút saoChepTuThongTinChung2,
# AuthorityApplicantPhoneNumber (chỉ khi nộp theo ủy quyền).
UI_COMP_BY_NAME: dict[str, str] = {
    # Phần I — người nộp hồ sơ (+ panel doanh nghiệp khi Tổ chức); eForm dùng lại phần lớn key này.
    "data[chonDoiTuong]": "dom-select",
    "data[fullname]": "dom-input",
    "data[birthday]": "dom-date",
    "data[gender]": "dom-select",
    "data[email]": "dom-input",
    "data[tenHoSo]": "dom-input",               # nhãn "Ghi chú".
    "data[identityNumber]": "dom-input",
    "data[identityDate]": "dom-date",
    "data[identityAgency]": "dom-select",       # Phần I là ô chọn; eForm là ô chữ → mapper đổi comp.
    "data[phoneNumber]": "dom-input",
    "data[nation]": "dom-select",
    "data[province]": "dom-select",
    "data[district]": "dom-select",             # "Phường/xã".
    "data[address]": "dom-input",
    "data[organization]": "dom-input",
    "data[nation1]": "dom-select",
    "data[address1]": "dom-input",
    "data[taxCode]": "dom-input",
    "data[province1]": "dom-select",
    "data[organizationPhoneNumber]": "dom-input",
    "data[district1]": "dom-select",
    # eForm — panel tổ chức (thongTinToChuc), key chỉ có ở eForm.
    "data[maDinhDanhToChuc]": "dom-input",
    "data[nguoiDaiDien]": "dom-input",
    "data[phoneNumber1]": "dom-input",
    "data[email1]": "dom-input",
    # eForm — THÔNG TIN ĐỀ NGHỊ (thongTinBanKe).
    "data[daiDien]": "dom-input",
    "data[tenPhuongTien]": "dom-input",
    "data[loaiPhuongTien]": "dom-input",
    "data[vatLieuVo]": "dom-input",
    "data[namHoatDong]": "dom-input",
    "data[namDong]": "dom-input",
    "data[congDung]": "dom-input",
    "data[noiDong]": "dom-input",
    "data[Lmax]": "dom-input",
    "data[Bmax]": "dom-input",
    "data[D]": "dom-input",                     # chiều cao mạn — KHÁC data[d] (chiều chìm).
    "data[d]": "dom-input",
    "data[mayLoaiCongSuat]": "dom-input",
    "data[tinhTrangThanVo]": "dom-input",
    "data[sucKeoDay]": "dom-input",
    "data[trongTaiToanPhan]": "dom-input",
    "data[sucChoNguoi]": "dom-input",
    "data[manKho]": "dom-input",
    "data[mayChinh]": "dom-input",
    "data[mayPhu]": "dom-input",
    "data[phuongTienNayDuoc]": "dom-input",     # textarea.
    "data[diaChiDong]": "dom-input",
    "data[soHoaDon]": "dom-input",
    "data[thoiGianMua]": "dom-date",
    "data[ngayHoaDon]": "dom-date",
    "data[camDoan]": "dom-checkbox",
    # eForm — xác nhận UBND cấp xã + nơi ký.
    "data[noiDungXacNhan]": "dom-input",        # textarea.
    "data[TinTTTe]": "dom-select",              # "Tại" — cổng chọn sẵn Thành phố Đà Nẵng, danh mục cấp tỉnh.
    "data[TDTTK]": "dom-date",
    "data[sign]": "dom-input",
    "data[nguoiLamDon]": "dom-input",
}
