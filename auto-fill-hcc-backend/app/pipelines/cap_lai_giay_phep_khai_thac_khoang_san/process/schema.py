"""Compact schema cho "Cấp lại giấy phép khai thác khoáng sản thuộc thẩm quyền của Chủ tịch Ủy ban nhân dân cấp
tỉnh" (mã 1.116659) — cổng DVC Bộ Công Thương dichvucong-tthc.moit.gov.vn, tiếp nhận ở Sở Công Thương (DVCQG tích "Sở").

Bước 1 là HAI form Form.io trên cùng trang: form tài khoản/chủ hồ sơ và tờ khai "Văn bản đề nghị cấp lại giấy phép khai
thác khoáng sản" (Mẫu 03 – Phụ lục II, TT 54/2026/TT-BCT). Field-key lấy theo file mapping người dùng gửi 11/12/2026 (bóc
từ DOM tổ_chức.html / cá_nhân.html).
⚠ Tờ khai dùng lại 4 field-key của khối tài khoản: data[chonDoiTuong] (Đối tượng đề nghị), data[fullname] (Họ và tên cá
nhân đề nghị, panel panCaNhan), data[address] (Trụ sở tại), data[phoneNumber] (Điện thoại) → mapper gắn OCCURRENCE 0 (tài
khoản) / 1 (tờ khai). Tỉnh / xã nơi có mỏ là key riêng data[province1] / data[district1].

Nguồn: Văn bản đề nghị Mẫu 03 (kèm Phụ lục ranh giới, tọa độ) — nguồn chính; Bản đồ khu vực khai thác Mẫu 19; Báo cáo
kết quả hoạt động khai thác (BC KQKT); Báo cáo ĐTM đã phê duyệt; CCCD người nộp (nếu có).
"""

# Mọi field nằm ở Mẫu 03 (≤4 trang kể cả Phụ lục), trang đầu BC KQKT (email) và bìa ĐTM → OCR vài trang đầu mỗi PDF;
# báo cáo ĐTM thật dài hàng trăm trang.
OCR_MAX_PAGES = 6

_VB = "Văn bản đề nghị cấp lại giấy phép khai thác khoáng sản (Mẫu 03)"
_KQKT = "Báo cáo kết quả hoạt động khai thác khoáng sản"
_SL = ("chép NGUYÊN VĂN số kèm đơn vị như in (vd '2.465.000 m³', '110.000 tấn/năm', '11,34 ha'); chỉ phần khoáng sản "
       "CHÍNH, bỏ phần khoáng sản đi kèm và chữ giải thích trong ngoặc.")

FIELDS: list[dict] = [
    # --- Người nộp = chủ tài khoản đăng nhập; CHỈ lấy từ thẻ CCCD ---
    {"name": "NguoiNop_HoTen", "desc": "Họ tên trên thẻ CCCD/căn cước có trong hồ sơ. IN HOA. KHÔNG lấy người ký "
        f"{_VB} nếu hồ sơ không có thẻ."},
    {"name": "NguoiNop_SoDinhDanh", "desc": "Số CCCD/định danh cá nhân in trên CÙNG thẻ căn cước đó. Chỉ chữ số."},
    {"name": "NguoiNop_NgaySinh", "desc": "Ngày sinh in trên CÙNG thẻ căn cước đó, dd/mm/yyyy."},
    {"name": "NguoiNop_GioiTinh", "desc": 'Giới tính in trên CÙNG thẻ căn cước đó: "Nam"/"Nữ".'},
    {"name": "NguoiNop_NgayCap", "desc": "Ngày cấp in ở mặt sau CÙNG thẻ căn cước đó, dd/mm/yyyy. KHÔNG lấy ngày hết hạn."},
    {"name": "NguoiNop_NoiCap", "desc": "Cơ quan cấp thẻ (chức danh người ký mặt sau, vd 'Cục trưởng Cục Cảnh sát quản "
        "lý hành chính về trật tự xã hội'), chép như in. Không đọc được thì bỏ."},
    {"name": "NguoiNop_NoiCuTru", "desc": "Nơi thường trú / nơi cư trú in trên CÙNG thẻ căn cước đó, object "
        "{quocGia,tinh,xa,chiTietDuoiXa}; chiTietDuoiXa chỉ phần số nhà/tổ/thôn/đường, KHÔNG kèm phường/xã/tỉnh."},

    # --- Tổ chức, cá nhân đề nghị = CHỦ HỒ SƠ (phần đầu Mẫu 03) ---
    {"name": "DeNghi_DoiTuong", "desc": f'"Tổ chức" khi bên đề nghị trên {_VB} là công ty / doanh nghiệp / hợp tác xã / '
        'tổ chức (có Giấy chứng nhận đăng ký doanh nghiệp, giấy phép đầu tư); "Cá nhân" khi là một người (hộ kinh doanh '
        "do cá nhân đứng tên)."},
    {"name": "DeNghi_Ten", "desc": f"Tên tổ chức, cá nhân đề nghị: dòng in đậm ngay dưới 'Kính gửi' của {_VB}, chép "
        "nguyên văn. Không có thì lấy tên đơn vị góc trái trên Bản đồ Mẫu 19 / tên tổ chức trên "
        f"{_KQKT}."},
    {"name": "DeNghi_DiaChi", "desc": f"Dòng 'Trụ sở tại:' của {_VB} (cá nhân: địa chỉ thường trú), object {{quocGia,"
        "tinh,xa,chiTietDuoiXa,fullText}}. fullText = nguyên dòng địa chỉ, bỏ chữ 'Trụ sở tại:'."},
    {"name": "DeNghi_DienThoai", "desc": f"'Điện thoại' ở phần đầu {_VB} (không có thì trên {_KQKT}). Chép nguyên "
        "chữ số đọc được, kể cả khoảng trắng; không tự bù số."},
    {"name": "DeNghi_Fax", "desc": f"'Fax' ở phần đầu {_VB}. Để chấm hoặc không in thì bỏ."},
    {"name": "DeNghi_Email", "desc": f"Email của tổ chức, cá nhân đề nghị in trên {_VB} hoặc {_KQKT} (mục 'Tổ chức được "
        "cấp phép khai thác'). Không in thì bỏ."},
    {"name": "DeNghi_SoDKDN", "desc": f"Số 'Giấy chứng nhận đăng ký doanh nghiệp số …' trên {_VB}. Chép nguyên chữ số."},
    {"name": "DeNghi_NgayCapDKDN", "desc": "Ngày cấp LẦN ĐẦU ở CÙNG câu Giấy chứng nhận đăng ký doanh nghiệp ('số … ngày "
        "… tháng … năm …'), dd/mm/yyyy. KHÔNG lấy ngày đăng ký thay đổi."},
    {"name": "DeNghi_NoiCapDKDN", "desc": "Cơ quan cấp ở CÙNG câu Giấy chứng nhận đăng ký doanh nghiệp: phần 'do … cấp' "
        "đầu tiên, chép nguyên văn kể cả cụm '(đăng ký thay đổi lần thứ … do … cấp)' nếu có, bỏ chữ 'do' và 'cấp' bao "
        "ngoài. KHÔNG kèm phần 'hoặc Giấy phép đầu tư …'."},
    {"name": "DeNghi_SoGiayPhepDauTu", "desc": "Số ở cụm 'hoặc Giấy phép đầu tư số …' (chỉ khi văn bản ghi). Chép nguyên văn."},
    {"name": "DeNghi_NguoiKy", "desc": f"Họ tên NGƯỜI KÝ ở khối 'Tổ chức, cá nhân' cuối {_VB} (dòng tên dưới chữ ký), "
        "chép họ tên người, bỏ chức danh. Không có thì người ký cuối Bản đồ Mẫu 19 / người đại diện theo pháp luật trên "
        f"{_KQKT}."},

    # --- Đầu văn bản Mẫu 03 ---
    {"name": "VanBan_DiaDanh", "desc": f"Địa danh ở đầu dòng '<địa danh>, ngày … tháng … năm …' của {_VB}, chép phần "
        "trước dấu phẩy."},
    {"name": "VanBan_NgayLap", "desc": f"Ngày ở dòng '<địa danh>, ngày … tháng … năm …' đầu {_VB}, dd/mm/yyyy."},

    # --- Giấy phép đang khai thác + khu vực mỏ ---
    {"name": "KhoangSan_Ten", "desc": f"Tên loại khoáng sản ở câu 'cho phép khai thác … tại khu vực (mỏ) …' của {_VB} "
        "(vd 'đá vôi làm vật liệu xây dựng thông thường'), chép nguyên văn, viết hoa chữ đầu."},
    {"name": "KhoangSan_KhuVuc", "desc": "Tên khu vực / tên mỏ ở CÙNG câu (phần sau 'tại khu vực (mỏ)' và trước 'thuộc'), "
        "vd 'Mỏ đá vôi Lũng Mây'. Bỏ chữ 'khu vực (mỏ)'."},
    {"name": "KhoangSan_DiaBan", "desc": "Địa danh nơi có mỏ ở CÙNG câu (phần sau 'thuộc'), object {tinh,xa}; vd 'xã Phú "
        "Lạc, tỉnh Thái Nguyên' → {tinh:'Tỉnh Thái Nguyên', xa:'Xã Phú Lạc'}."},
    {"name": "GiayPhep_So", "desc": f"Số Giấy phép khai thác khoáng sản ĐANG CÓ ('theo Giấy phép khai thác khoáng sản số "
        f"…') trên {_VB}, vd '2150/GP-UBND'."},
    {"name": "GiayPhep_Ngay", "desc": "Ngày cấp ở CÙNG cụm Giấy phép khai thác khoáng sản số … ngày …, dd/mm/yyyy."},

    # --- Trữ lượng, công suất, không gian (đều theo Mẫu 03) ---
    {"name": "TruLuong_CongNhan", "desc": "Trữ lượng (khối lượng) được công nhận (phê duyệt, xác nhận): " + _SL},
    {"name": "TruLuong_DaKhaiThac", "desc": "a) Trữ lượng (khối lượng) ĐÃ khai thác: " + _SL},
    {"name": "TruLuong_ConLai", "desc": "b) Trữ lượng (khối lượng) CÒN LẠI chưa khai thác: " + _SL},
    {"name": "TruLuong_DuocPhep", "desc": "Mục '1. Trữ lượng (khối lượng) khoáng sản được phép khai thác' – a) Khoáng sản "
        "chính trong phần ĐỀ NGHỊ cấp lại: " + _SL},
    {"name": "PhuongPhap", "desc": "Mục '2. Phương pháp khai thác' (vd 'lộ thiên', 'hầm lò'), chép nguyên văn, viết hoa chữ "
        "đầu."},
    {"name": "CongSuat", "desc": "Mục '3. Công suất khai thác tối đa' trong phần ĐỀ NGHỊ cấp lại: " + _SL + " KHÔNG lấy công "
        f"suất của giấy phép cũ ghi trên {_KQKT}."},
    {"name": "DienTich", "desc": "Mục '4. a) Diện tích khu vực khai thác' (hoặc 'Diện tích' ở Phụ lục / Bản đồ Mẫu 19): "
        "chép số + đơn vị đầu tiên như in (vd '11,34 ha'), bỏ phần trong ngoặc."},
    {"name": "MucSau_Tu", "desc": "Mục '4. b) Mức sâu khai thác: Từ … (m)' — số sau chữ 'Từ' (mức cao nhất), giữ dấu +/-."},
    {"name": "MucSau_Den", "desc": "Mục '4. b) … đến … (m)' — số sau chữ 'đến' (mức thấp nhất), giữ dấu +/-."},
    {"name": "ThoiHan", "desc": "Mục '5. Thời hạn khai thác': số + đơn vị (vd '10 năm', '6 tháng')."},
    {"name": "ThoiGianXDCB", "desc": "'Thời gian xây dựng cơ bản mỏ là: …' trong mục 5: số + đơn vị (vd '06 tháng')."},
    {"name": "LyDoCapDoi", "desc": "Nội dung sau 'Lý do đề nghị cấp đổi:', chép nguyên văn."},
    {"name": "ThoiGianGiaHan", "desc": "Nội dung sau '- Thời gian đề nghị gia hạn hoặc nội dung đề nghị điều chỉnh:', chép "
        "nguyên văn."},
    {"name": "LyDoGiaHan", "desc": "Nội dung sau '- Lý do gia hạn (cấp lại, điều chỉnh):', chép nguyên văn cả đoạn."},
]

ALLOWED = {f["name"] for f in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("NguoiNop_NgaySinh", "NguoiNop_NgayCap", "DeNghi_NgayCapDKDN", "VanBan_NgayLap", "GiayPhep_Ngay"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("NguoiNop_NoiCuTru", "DeNghi_DiaChi", "KhoangSan_DiaBan"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"

# ---- UI Form.io (data[...]) — field-key theo file mapping. Key trùng giữa 2 form → mapper gắn occurrence.
UI_COMP_BY_NAME = {
    # --- Phần I: khối TÀI KHOẢN NỘP HỒ SƠ (occurrence 0 cho key trùng) ---
    "data[fullname]": "dom-input",
    "data[phoneNumber]": "dom-input",
    "data[identityNumber]": "dom-input",
    "data[identityDate]": "dom-date",
    "data[idIssuePlace]": "dom-input",
    "data[email]": "dom-input",
    "data[gender]": "dom-select",
    "data[birthday]": "dom-date",
    "data[province]": "dom-select",
    "data[district]": "dom-select",
    "data[address]": "dom-input",
    "data[noidungyeucaugiaiquyet]": "dom-input",
    # --- Phần II: CHỦ HỒ SƠ = tổ chức, cá nhân đề nghị ---
    "data[isOwnerDossier]": "dom-checkbox",
    "data[ownerFullname]": "dom-input",
    "data[ownerIdentityNumber]": "dom-input",
    "data[ownertaxCode]": "dom-input",
    "data[ownerPhoneNumber]": "dom-input",
    "data[ownerAddress]": "dom-input",
    # --- Phần III: đầu văn bản + tổ chức, cá nhân đề nghị (chonDoiTuong/fullname/address/phoneNumber occurrence 1) ---
    "data[diaD]": "dom-select",
    "data[NgayLD]": "dom-date",
    "data[chonDoiTuong]": "dom-select",
    "data[organization]": "dom-input",       # panToChuc
    "data[giayPhep]": "dom-input",           # panToChuc
    "data[ngayCap]": "dom-date",             # panToChuc
    "data[noiCap]": "dom-input",             # panToChuc
    "data[fax]": "dom-input",
    # --- Phần IV: nội dung đề nghị ---
    "data[tenKS]": "dom-input",
    "data[taiKT]": "dom-input",
    "data[province1]": "dom-select",
    "data[district1]": "dom-select",
    "data[soGP]": "dom-input",
    "data[ngayGP]": "dom-date",
    "data[trLKS]": "dom-input",
    "data[dVi]": "dom-select",
    "data[khLuong1]": "dom-input",
    "data[dViT1]": "dom-select",
    "data[khLuong2]": "dom-input",
    "data[dViT2]": "dom-select",
    "data[khLuong3]": "dom-input",
    "data[dViT3]": "dom-select",
    "data[phPKT]": "dom-input",
    "data[khLuong4]": "dom-input",
    "data[dViT4]": "dom-select",
    "data[dTichKT]": "dom-input",
    "data[dViT5]": "dom-select",
    "data[tuCS]": "dom-input",
    "data[denCS]": "dom-input",
    "data[thGiKT]": "dom-input",
    "data[dViKT]": "dom-select",
    "data[thGianXD]": "dom-input",
    "data[dViXD]": "dom-select",
    "data[lyDoDN]": "dom-input",
    "data[thGiDN]": "dom-input",
    "data[lyDoGH]": "dom-input",
    # --- Phần V: cam kết ---
    "data[hoTenNguoiKy]": "dom-input",
}
