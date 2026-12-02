"""Compact schema cho 1.014203 — cổng Bộ Y tế (Form.io). Field-key data[...] theo bảng mapping 02/12/2026, TRÙNG KHÍT
1.014076 cộng data[fax] của người nộp.

Vai:
- CHỦ HỒ SƠ (ChuHoSo_*) = người đứng đầu cơ sở (A: Giám đốc trung tâm) / người đại diện theo pháp luật (B, C).
- NGƯỜI LIÊN HỆ (NguoiLienHe_*) = người liên hệ ghi trên văn bản đề nghị / báo cáo / danh mục hồ sơ — thường chính là
  người nộp (tài khoản đăng nhập): lấy SĐT + email cho Phần I.
- NGƯỜI NỘP (NguoiNop_*) = tài khoản đăng nhập; chỉ trích khi hồ sơ có CCCD KHỚP tài khoản (<nguoi_nop_context>).
Thông tin CƠ SỞ (CoSo_*), số văn bản, nội dung thay đổi không có ô riêng — chỉ để soạn ô Ghi chú.

Mỗi data[key] xuất hiện 1 lần → KHÔNG occurrence.
"""

_PERSON_FIELDS = [
    ("HoTen", "Họ và tên {who}. Lấy từ {src}. Ghi đúng như giấy tờ, BỎ tiền tố xưng hô/học hàm/chức danh "
        '("Ông", "Bà", "BSCKII.", "DSCKI.", "DS.", "Giám đốc").'),
    ("NgaySinh", "Ngày sinh {who}, dd/mm/yyyy — {src}."),
    ("GioiTinh", 'Giới tính {who}: "Nam" hoặc "Nữ" — {src}.'),
    ("SoDinhDanh", "Số CCCD/căn cước/số định danh cá nhân {who} (12 chữ số; CMND cũ 9 chữ số) — {src}. Chỉ chữ số. "
        "KHÔNG lấy Mã số doanh nghiệp, số CCHN dược, số giấy chứng nhận."),
    ("NgayCap", "Ngày cấp CCCD/căn cước {who} (mặt sau thẻ, hoặc dòng 'CCCD số … cấp ngày …' trong văn bản đề nghị), "
        "dd/mm/yyyy. KHÔNG lấy ngày cấp Giấy chứng nhận GDP / GCN đủ điều kiện kinh doanh dược / CCHN."),
    ("NoiCap", 'Nơi cấp CCCD/căn cước {who}. "CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI" → '
        '"Cục Cảnh sát quản lý hành chính về trật tự xã hội"; thẻ CĂN CƯỚC mới → "Bộ Công an". KHÔNG lấy "Sở Y tế …" '
        "(nơi cấp CCHN / giấy chứng nhận)."),
    ("ThuongTru", "NƠI THƯỜNG TRÚ / nơi cư trú CÁ NHÂN {who}, object {{quocGia,tinh,xa,chiTietDuoiXa}} — CHỈ lấy trên "
        "thẻ CCCD. KHÔNG lấy địa chỉ trụ sở / kho / văn phòng của cơ sở. tinh='Tỉnh/Thành phố …', xa=phường/xã, "
        "chiTietDuoiXa=số nhà/ngõ/đường/thôn (KHÔNG kèm phường/xã/tỉnh)."),
]

_CHU_SRC = (
    "CCCD của người đứng đầu / người đại diện → văn bản đề nghị mục 'Người đứng đầu cơ sở' / 'Người đại diện theo pháp "
    "luật' (sinh ngày, CCCD số, cấp ngày, điện thoại) → Hồ sơ tổng thể Mẫu 05/GDP dòng 'Giám đốc' → báo cáo (người ký "
    "'GIÁM ĐỐC' / 'THỦ TRƯỞNG ĐƠN VỊ')"
)

FIELDS: list[dict] = [
    {
        "name": "TruongHop",
        "desc": 'Trường hợp của bộ hồ sơ, đúng MỘT chữ: "A" = cơ sở phân phối thuốc KHÔNG vì mục đích thương mại đề nghị '
                'thẩm định, đánh giá đáp ứng GDP lần đầu (có tài liệu pháp lý thành lập cơ sở, đơn vị sự nghiệp như '
                'Trung tâm Kiểm soát bệnh tật); "B" = ĐÁNH GIÁ ĐỊNH KỲ (có báo cáo hoạt động 03 năm, duy trì đáp ứng '
                'GDP/GPP); "C" = KIỂM SOÁT THAY ĐỔI (có Báo cáo thay đổi Mẫu 06/GDP, tài liệu kỹ thuật tương ứng với '
                'sự thay đổi). Danh mục hồ sơ thường ghi sẵn "Trường hợp A/B/C".',
    },
]
# === CHỦ HỒ SƠ = người đứng đầu / người đại diện theo pháp luật của cơ sở ===
for _name, _tmpl in _PERSON_FIELDS:
    FIELDS.append({
        "name": f"ChuHoSo_{_name}",
        "desc": _tmpl.format(who="CHỦ HỒ SƠ (người đứng đầu / người đại diện theo pháp luật của cơ sở)", src=_CHU_SRC),
    })
FIELDS += [
    {
        "name": "ChuHoSo_DienThoai",
        "desc": "Số điện thoại DI ĐỘNG của CHỦ HỒ SƠ — Hồ sơ tổng thể dòng 'Giám đốc: …, số điện thoại: …', văn bản đề "
                "nghị 'Người đại diện theo pháp luật … điện thoại …', báo cáo 'Giám đốc … điện thoại'. Chỉ chữ số. "
                "KHÔNG lấy số máy bàn của cơ sở (02xx…) và số của người chịu trách nhiệm chuyên môn.",
    },
    {
        "name": "NguoiLienHe_HoTen",
        "desc": "Họ tên NGƯỜI LIÊN HỆ / người nộp ghi trên văn bản đề nghị ('Người liên hệ'), Báo cáo thay đổi "
                "('Người liên hệ'), Danh mục hồ sơ ('Người nộp, người liên hệ'). BỎ xưng hô/chức danh.",
    },
    {
        "name": "NguoiLienHe_DienThoai",
        "desc": "Số điện thoại DI ĐỘNG của người liên hệ (cùng dòng 'Người liên hệ … điện thoại …'). Chỉ chữ số.",
    },
    {
        "name": "NguoiLienHe_Email",
        "desc": "Email của người liên hệ (cùng dòng 'Người liên hệ … email …'). KHÔNG lấy email chung của cơ sở.",
    },
    {
        "name": "CoSo_Ten",
        "desc": "Tên cơ sở ('Tên cơ sở'), chép nguyên văn IN HOA nếu giấy in hoa (vd 'TRUNG TÂM KIỂM SOÁT BỆNH TẬT TỈNH "
                "…', 'CÔNG TY TNHH …', 'NHÀ THUỐC …').",
    },
    {
        "name": "CoSo_MaSoDoanhNghiep",
        "desc": "Mã số doanh nghiệp / mã số hộ kinh doanh của cơ sở (chỉ chữ số). Đơn vị sự nghiệp không có → bỏ.",
    },
    {
        "name": "CoSo_TruSo",
        "desc": "Địa chỉ TRỤ SỞ CHÍNH / văn phòng của cơ sở, chuỗi đầy đủ (vd 'Số 08 đường …, phường …, tỉnh …'). Không "
                "kèm điện thoại/email.",
    },
    {
        "name": "CoSo_DiaDiemKho",
        "desc": "Địa điểm phân phối / kinh doanh (KHO) của cơ sở, chép nguyên văn (vd 'Kho vắc xin, sinh phẩm và thuốc – "
                "Cơ sở 2: Số 459 đường …', 'Lô CN-05, Cụm công nghiệp …'). Không kèm điện thoại.",
    },
    {
        "name": "CoSo_Fax",
        "desc": "Số Fax của cơ sở (văn bản đề nghị 'fax', Hồ sơ tổng thể 'Địa chỉ Văn phòng … Fax', Báo cáo thay đổi dòng "
                "cơ sở 'Fax'). 'không có' → bỏ.",
    },
    {
        "name": "CoSo_Email",
        "desc": "Email chung của cơ sở (dòng trụ sở / điện thoại cơ sở, vd 'ksbt…@…', 'duocpham…@…').",
    },
    {
        "name": "CoSo_NguoiDungDau",
        "desc": "Người đứng đầu / người đại diện theo pháp luật CHÉP NGUYÊN VĂN kèm học hàm và chức danh như trên văn bản "
                "đề nghị (vd 'BSCKII. Trần Văn Bình – Giám đốc', 'Ông Nhâm Đắc Đạt – Giám đốc').",
    },
    {
        "name": "CoSo_NguoiPTCM",
        "desc": "Người chịu trách nhiệm chuyên môn về dược kèm số CCHN, dạng '<học hàm. Họ tên>, CCHN dược số <số>' "
                "(vd 'DSCKI. Phạm Thị Lan, CCHN dược số 0999/CCHN-D-SYT-HY').",
    },
    {
        "name": "CoSo_TieuChuan",
        "desc": '"GDP" (cơ sở phân phối / bán buôn) hoặc "GPP" (cơ sở bán lẻ: nhà thuốc, quầy thuốc) — theo giấy chứng '
                "nhận / văn bản đề nghị.",
    },
    {
        "name": "CoSo_GiayPhep",
        "desc": "CHỈ trường hợp B: các giấy phép đã được cấp, gom một câu, vd 'Giấy chứng nhận đủ điều kiện kinh doanh "
                "dược số 186/ĐKKDD-TB và Giấy chứng nhận GDP số 41/GDP-TB cấp ngày 05/03/2024'.",
    },
    {
        "name": "CoSo_LanDanhGiaTruoc",
        "desc": "CHỈ trường hợp B: ngày kết thúc lần đánh giá đáp ứng GDP/GPP liền trước, dd/mm/yyyy (vd biên bản đánh "
                "giá ký ngày 25/01/2024 / 'Lần đánh giá GDP liền trước: 23–25/01/2024' → '25/01/2024').",
    },
    {
        "name": "VanBanDeNghi_SoNgay",
        "desc": "Số + ngày của VĂN BẢN ĐỀ NGHỊ cấp Giấy chứng nhận GDP/GPP (A, B), dạng '<số> ngày dd/mm/yyyy' (vd "
                "'1856/KSBT-DVT ngày 30/11/2026'). KHÔNG lấy số báo cáo, số quyết định.",
    },
    {
        "name": "BaoCaoThayDoi_SoNgay",
        "desc": "CHỈ trường hợp C: số + ngày của Báo cáo thay đổi (Mẫu 06/GDP), dạng '<số> ngày dd/mm/yyyy' (vd "
                "'25/2026/BC-ĐĐ ngày 02/12/2026').",
    },
    {
        "name": "NoiDungThayDoi",
        "desc": "CHỈ trường hợp C: chép NGUYÊN VĂN các mục sau câu 'Cơ sở chúng tôi xin báo cáo các nội dung thay đổi "
                "như sau' của Báo cáo thay đổi, giữ số thứ tự '1.', '2.', '3.', nối các mục bằng '; '.",
    },
]
# === NGƯỜI NỘP — chỉ trích khi hồ sơ CÓ CCCD khớp tài khoản đăng nhập (xem <nguoi_nop_context>). ===
for _name, _tmpl in _PERSON_FIELDS:
    FIELDS.append({
        "name": f"NguoiNop_{_name}",
        "desc": _tmpl.format(who="NGƯỜI NỘP (tài khoản đăng nhập)", src="CCCD của NGƯỜI NỘP"),
    })

ALLOWED = {f["name"] for f in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _p in ("ChuHoSo_", "NguoiNop_"):
    COMPACT_COMP_BY_NAME[f"{_p}NgaySinh"] = "x-date"
    COMPACT_COMP_BY_NAME[f"{_p}NgayCap"] = "x-date"
    COMPACT_COMP_BY_NAME[f"{_p}ThuongTru"] = "x-select-area"

# ---- UI Form.io fields (data[...]) — comp dom-*. Tên lấy từ HTML thật (file mapping). data[chonDoiTuong] khoá "Cá
# nhân", các ô tổ chức (organization/taxCode/ownerOrganizationFullname/ownerTaxCode) ẩn → KHÔNG khai.
# data[fullname]/data[identityNumber] khoá theo tài khoản: mapper chỉ phát ở chế độ "Lấy người nộp theo tờ khai" (kèm
# enableInput).
UI_COMP_BY_NAME = {
    # Phần I — NGƯỜI NỘP HỒ SƠ.
    "data[fullname]": "dom-input",
    "data[birthday]": "dom-date",
    "data[gender]": "dom-select",
    "data[identityNumber]": "dom-input",
    "data[identityDate]": "dom-date",
    "data[idIssuePlace]": "dom-input",
    "data[province]": "dom-select",
    "data[district]": "dom-select",
    "data[address]": "dom-input",
    "data[phoneNumber]": "dom-input",
    "data[email]": "dom-input",
    "data[fax]": "dom-input",

    # LUÔN bỏ tích để mở + ghi đè Phần II (ô Ghi chú nằm trong Phần II).
    "data[isOwnerDossierCheck]": "dom-checkbox",

    # Phần II — CHỦ HỒ SƠ.
    "data[ownerFullname]": "dom-input",
    "data[ownerBirthday]": "dom-date",
    "data[ownerGender]": "dom-select",
    "data[ownerIdentityNumber]": "dom-input",
    "data[ownerIdentityDate]": "dom-date",
    "data[ownerIdIssuePlace]": "dom-input",
    "data[ownerProvince]": "dom-select",
    "data[ownerDistrict]": "dom-select",
    "data[ownerAddress]": "dom-input",
    "data[ownerPhoneNumber]": "dom-input",
    "data[ownerEmail]": "dom-input",
    "data[ownerFax]": "dom-input",
    "data[ownerNation]": "dom-select",
    "data[ghiChu]": "dom-input",
}
