"""Compact schema cho "Thủ tục cấp Giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao" (1.002396, QT-58).

Cổng Bộ VHTTDL `dichvucong.bvhttdl.gov.vn` (nộp về Sở VHTTDL tỉnh, lĩnh vực G16-VH14 Thể dục thể thao) — trang `/nop-ho-so`
liz-* (form và bảng thành phần hồ sơ chung một trang, DOM không có formcontrolname). LLM chỉ trả FACT nguồn;
`mapper.enrich` suy tất định ra ô UI theo (section = `.group-header`, name = `<mat-label>`) cho engine `fill-liz.js`.
Theo file mapping "Mapping QT-58 Cap GCN du dieu kien KD the thao - Lai Chau" (hồ sơ mẫu, dữ liệu mô phỏng).

Hồ sơ của MỘT doanh nghiệp: Thông tin Giấy chứng nhận đăng ký doanh nghiệp (khai thác CSDL ĐKDN — nguồn chuẩn của khối
doanh nghiệp) + Đơn đề nghị Mẫu 02 Phụ lục III NĐ 31/2024 (mục 1–7) + Bản tóm tắt tình hình chuẩn bị các điều kiện kinh
doanh Mẫu 3 NĐ 36/2019 (mục 1–7); có khi CCCD / hộ chiếu của người đại diện theo pháp luật. Trang có:
  - "Ghi chú" (textarea name="description") — câu đề nghị + hoạt động thể thao kinh doanh;
  - "Thông tin người nộp hồ sơ" — mapping giả định người nộp = người đại diện theo pháp luật; tên + số định danh cổng
    khoá; số điện thoại / email là của cá nhân người nộp (không lấy số máy bàn của doanh nghiệp);
  - "Thông tin người được giải quyết" — chủ hồ sơ = doanh nghiệp (tên, MST, ngày đăng ký lần đầu, cơ quan cấp, trụ sở);
  - "Thông tin doanh nghiệp" — nhãn như các thủ tục liz khác (bản xuất bản tài liệu không kinh doanh);
  - "Tóm tắt tình hình chuẩn bị các điều kiện kinh doanh" (Bản tóm tắt mục 4–7) và "Đề nghị cấp giấy chứng nhận…" (Đơn
    mục 2, 4, 5) — HTML của mapping lưu khi Google Dịch đang bật nên nhãn gốc CHƯA CHẮC: mỗi ô gửi nhãn đoán theo mẫu
    đơn, nhãn dịch máy làm alias, kèm `labelHas` / `labelNot` (engine khớp ô trong khối có nhãn chứa đủ các cụm) và
    `occurrence` khi một khối có hai ô cùng nhãn ("Ngày cấp" GCN rồi "Ngày cấp" hộ chiếu);
  - bảng phí hai dòng "Số lượng" (quantity0 / quantity1, bắt buộc > 0) → 1 cả hai;
  - "Thông tin biên lai" — nhập một ô thì phải đủ 5 ô (mapping: theo doanh nghiệp).
Ô cam kết là checkbox gốc (không phải liz-checkbox) → cảnh báo tự tích. Ô liz-checkbox "Thông tin người ủy quyền" (DOM dịch
máy "Quyền thông tin") mapping để trống → không tích.
"""

_GCN = "Giấy chứng nhận đăng ký doanh nghiệp / bảng 'Thông tin giấy chứng nhận đăng ký doanh nghiệp'"
_DON = "Đơn đề nghị cấp giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao (Mẫu số 02)"
_TT = "Bản tóm tắt tình hình chuẩn bị các điều kiện kinh doanh (Mẫu số 3)"
_AREA = "object {tinh,xa,chiTietDuoiXa}: chiTietDuoiXa = số nhà, ngõ, đường, thôn (KHÔNG kèm phường/xã, tỉnh)"

FIELDS: list[dict] = [
    # ---- CCCD / Căn cước (của người đại diện hoặc người đi nộp) ----
    {"name": "Cccd_HoTen", "desc": "Họ và tên in trên thẻ CCCD / Căn cước (nếu hồ sơ có ảnh thẻ). Không có thẻ thì bỏ field."},
    {"name": "Cccd_SoDinhDanh", "desc": "Số CCCD / số định danh cá nhân trên thẻ, 12 chữ số."},
    {"name": "Cccd_NgaySinh", "desc": "Ngày sinh trên thẻ, dd/mm/yyyy."},
    {"name": "Cccd_GioiTinh", "desc": "Giới tính trên thẻ: 'Nam' hoặc 'Nữ'."},
    {"name": "Cccd_NgayCap", "desc": "Ngày cấp thẻ (mặt sau, dòng 'Ngày, tháng, năm'), dd/mm/yyyy."},
    {"name": "Cccd_NoiCap", "desc": "Nơi cấp thẻ: 'BỘ CÔNG AN' hoặc 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI'."},
    {"name": "Cccd_NoiCuTru", "desc": f"Nơi thường trú / Nơi cư trú trên thẻ, {_AREA}."},
    {"name": "Cccd_NoiCuTruNguyenVan", "desc": "Cùng nơi cư trú trên thẻ nhưng chép nguyên văn cả dòng."},

    # ---- DOANH NGHIỆP (GCN ĐKDN là nguồn chuẩn; không có thì Đơn mục 1–3 / Bản tóm tắt mục 1–2) ----
    {"name": "DN_Ten", "desc": f"'Tên công ty viết bằng tiếng Việt' trên {_GCN} (không có thì Đơn mục 1 'Tên doanh nghiệp đề "
                               "nghị cấp…'), nguyên văn, giữ chữ IN HOA như in."},
    {"name": "DN_TenNuocNgoai", "desc": f"'Tên công ty viết bằng tiếng nước ngoài' trên {_GCN}. Không có thì bỏ."},
    {"name": "DN_TenVietTat", "desc": f"'Tên công ty viết tắt' trên {_GCN}. Không có thì bỏ."},
    {"name": "DN_MaSo", "desc": f"'Mã số doanh nghiệp' trên {_GCN} (= mã số thuế; không có thì số GCN ở Đơn mục 2), chỉ chữ số."},
    {"name": "DN_CoQuanCap", "desc": f"Cơ quan cấp GCN ĐKDN: tiêu đề giấy 'PHÒNG ĐĂNG KÝ KINH DOANH …' / dòng 'Cơ quan cấp' trên "
                                     f"{_GCN} (không có thì phần 'do: … cấp' ở Đơn mục 2), viết thường như câu, nguyên văn."},
    {"name": "DN_NgayDangKyLanDau", "desc": f"Ngày 'Đăng ký lần đầu' trên {_GCN} (không có thì 'cấp ngày … tháng … năm …' ở Đơn "
                                            "mục 2), dd/mm/yyyy. KHÔNG lấy ngày đăng ký thay đổi."},
    {"name": "DN_LanThayDoi", "desc": f"Số lần 'Đăng ký thay đổi lần thứ' GẦN NHẤT trên {_GCN} / Đơn mục 2, chỉ chữ số. Chưa "
                                      "thay đổi lần nào thì bỏ."},
    {"name": "DN_NgayThayDoi", "desc": f"Ngày của lần 'Đăng ký thay đổi' gần nhất trên {_GCN} / Đơn mục 2, dd/mm/yyyy."},
    {"name": "DN_TruSo", "desc": f"'Địa chỉ trụ sở chính' của doanh nghiệp ({_GCN}, Đơn mục 3), {_AREA}."},
    {"name": "DN_TruSoNguyenVan", "desc": "Cùng địa chỉ trụ sở chính như DN_TruSo nhưng chép nguyên văn cả dòng, bỏ dấu chấm cuối."},
    {"name": "DN_DienThoai", "desc": f"'Điện thoại' của DOANH NGHIỆP trên {_GCN} / Đơn mục 3, chép như in."},
    {"name": "DN_Fax", "desc": f"'Fax' của doanh nghiệp trên {_GCN}, chép như in. Không có thì bỏ."},
    {"name": "DN_Email", "desc": f"'Email' của doanh nghiệp trên {_GCN}. Không đọc thấy thì bỏ, KHÔNG bịa."},
    {"name": "DN_Website", "desc": f"'Website' của doanh nghiệp trên {_GCN}. Không có thì bỏ."},

    # ---- NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT (GCN ĐKDN, rồi Đơn mục 4) ----
    {"name": "DaiDien_HoTen", "desc": f"Họ tên 'Người đại diện theo pháp luật' ({_GCN} / Đơn mục 4 / {_TT} mục 3), chỉ họ "
                                      "tên, bỏ 'Ông/Bà' và chức danh."},
    {"name": "DaiDien_GioiTinh", "desc": "Giới tính của người đại diện theo pháp luật: 'Nam' hoặc 'Nữ'."},
    {"name": "DaiDien_ChucDanh", "desc": "Chức danh của người đại diện theo pháp luật (vd 'Giám đốc', 'Tổng giám đốc')."},
    {"name": "DaiDien_NgaySinh", "desc": "Ngày sinh của người đại diện theo pháp luật, dd/mm/yyyy."},
    {"name": "DaiDien_QuocTich", "desc": "Quốc tịch của người đại diện theo pháp luật (vd 'Việt Nam')."},
    {"name": "DaiDien_SoDinhDanh", "desc": "Số định danh cá nhân / CMND / CCCD của người đại diện theo pháp luật, chỉ chữ số."},
    {"name": "DaiDien_ThuongTru", "desc": f"'Địa chỉ thường trú' của người đại diện theo pháp luật ({_GCN}; không có thì "
                                          f"'Địa chỉ' ở Đơn mục 4), {_AREA}."},
    {"name": "DaiDien_ThuongTruNguyenVan", "desc": "Cùng địa chỉ thường trú như DaiDien_ThuongTru nhưng chép nguyên văn cả dòng."},
    {"name": "DaiDien_DienThoai", "desc": "Số điện thoại DI ĐỘNG riêng của người đại diện nếu giấy tờ có ghi rõ là của người đó. "
                                          "KHÔNG lấy điện thoại / fax của doanh nghiệp."},
    {"name": "DaiDien_Email", "desc": "Email riêng của người đại diện nếu giấy tờ có ghi rõ. KHÔNG lấy email doanh nghiệp."},
    {"name": "HoChieu_So", "desc": "Số hộ chiếu của người đại diện (ảnh hộ chiếu, hoặc 'Số hộ chiếu' ở Đơn mục 4 — chỉ người "
                                   "nước ngoài). Không có thì bỏ."},
    {"name": "HoChieu_NgayCap", "desc": "Ngày cấp hộ chiếu đó, dd/mm/yyyy."},
    {"name": "HoChieu_NoiCap", "desc": "Nơi cấp hộ chiếu đó, nguyên văn."},

    # ---- HOẠT ĐỘNG KINH DOANH (Đơn mục 5–6 + Bản tóm tắt mục 4–7) ----
    {"name": "HoatDong", "desc": f"Hoạt động thể thao kinh doanh ghi ở Đơn mục 6 '… để kinh doanh hoạt động thể thao: …' (không "
                                 f"có thì phần ghi cụ thể ở tiêu đề {_TT}), nguyên văn, bỏ dấu chấm cuối."},
    {"name": "DiaDiemKinhDoanh", "desc": "'Địa điểm kinh doanh hoạt động thể thao' ở Đơn mục 5, nguyên văn cả dòng."},
    {"name": "TomTat", "desc": f"Toàn văn mục 4 'Tóm tắt tình hình chuẩn bị các điều kiện kinh doanh' của {_TT}, chép NGUYÊN VĂN "
                               "(nối các dòng / gạch đầu dòng bằng dấu cách), KHÔNG tóm lược."},
    {"name": "NhanVien_SoLuong", "desc": f"Số lượng nhân viên chuyên môn ở mục 5 {_TT}, chỉ chữ số (vd '05' → '5')."},
    {"name": "NhanVien_TrinhDo", "desc": f"Trình độ chuyên môn của từng nhân viên ở mục 5 {_TT}: mỗi người / nhóm một mục, nối "
                                         "bằng '; ', giữ nguyên văn chức danh và văn bằng, chứng chỉ."},
    {"name": "NguonTaiChinh", "desc": f"Toàn văn mục 6 'Tự xác định nguồn tài chính bảo đảm hoạt động kinh doanh' của {_TT}."},
    {"name": "CoSoVatChat", "desc": f"Toàn văn mục 7 'Mô tả về cơ sở vật chất, trang thiết bị thể thao, khu vực kinh doanh' của "
                                    f"{_TT} (có thể sang trang 2), nguyên văn."},
    {"name": "KinhGui", "desc": f"Dòng 'Kính gửi' của {_DON}, nguyên văn, bỏ dấu chấm cuối."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _n in ("Cccd_NgaySinh", "Cccd_NgayCap", "DN_NgayDangKyLanDau", "DN_NgayThayDoi", "DaiDien_NgaySinh", "HoChieu_NgayCap"):
    COMPACT_COMP_BY_NAME[_n] = "x-date"
for _n in ("Cccd_NoiCuTru", "DN_TruSo", "DaiDien_ThuongTru"):
    COMPACT_COMP_BY_NAME[_n] = "x-select-area"

# ---- UI fields cho engine fill-liz.js ----
S_CHUNG = ""
S_NOP = "Thông tin người nộp hồ sơ"
S_GQ = "Thông tin người được giải quyết"
S_DN = "Thông tin doanh nghiệp"
# Hai khối dưới: tiêu đề gốc chưa chắc (HTML mapping bị dịch "TÓM TẮT Chuẩn hóa các điều kiện kinh doanh" / "Đề xuất cấp giấy
# chứng nhận…") → dùng cụm ngắn chắc có trong tiêu đề; engine khớp tiêu đề chứa cụm này.
S_TT = "Tóm tắt"
S_DE_NGHI = "cấp giấy chứng nhận"
S_BL = "biên lai"

LABEL_GHI_CHU = "Ghi chú"
# Bảng phí, lệ phí: hai ô "Số lượng" (name="quantity0" / "quantity1", placeholder "Số lượng lớn hơn 0") không thuộc khối nào.
LABEL_SO_LUONG = "Số lượng lớn hơn 0"


def _ui(section: str, name: str, comp: str = "liz-input", *aliases: str, **extra) -> dict:
    spec = {"section": section, "name": name, "comp": comp}
    if aliases:
        spec["aliases"] = list(aliases)
    spec.update(extra)
    return spec


# id → ô UI. Cố ý BỎ "Tên người nộp / Tên đơn vị" + "CMND/Hộ chiếu/MST" (cổng khoá theo tài khoản), "CCCD nhân viên tư vấn",
# ô VNPost (mapping: để trống), "Ngày sinh" khối người được giải quyết (doanh nghiệp không có ngày sinh).
UI: dict[str, dict] = {
    "ghi_chu": _ui(S_CHUNG, LABEL_GHI_CHU),
    "so_luong_1": _ui(S_CHUNG, LABEL_SO_LUONG, "liz-input", "Số lượng"),
    "so_luong_2": _ui(S_CHUNG, LABEL_SO_LUONG, "liz-input", "Số lượng", occurrence=1),

    "nop_ngay_sinh": _ui(S_NOP, "Ngày sinh", "liz-date"),
    "nop_dien_thoai": _ui(S_NOP, "Số điện thoại"),
    "nop_email": _ui(S_NOP, "Email"),
    "nop_ngay_cap": _ui(S_NOP, "Ngày cấp", "liz-date"),
    "nop_noi_cap": _ui(S_NOP, "Nơi cấp"),
    "nop_dia_chi": _ui(S_NOP, "Địa chỉ", "liz-input", "Địa chỉ chi tiết"),
    "nop_hanh_chinh": _ui(S_NOP, "Địa chỉ hành chính", "liz-select"),

    "gq_ten": _ui(S_GQ, "Tên người / Tên đơn vị được giải quyết", "liz-input", "Tên người / Đơn vị được giải quyết"),
    "gq_ma_so": _ui(S_GQ, "CMND/Hộ chiếu", "liz-input", "CMND/Hộ chiếu/MST Doanh nghiệp"),
    "gq_dien_thoai": _ui(S_GQ, "Số điện thoại"),
    "gq_email": _ui(S_GQ, "Email"),
    "gq_ngay_cap": _ui(S_GQ, "Ngày cấp", "liz-date"),
    "gq_noi_cap": _ui(S_GQ, "Nơi cấp"),
    "gq_dia_chi": _ui(S_GQ, "Địa chỉ", "liz-input", "Địa chỉ chi tiết"),
    "gq_hanh_chinh": _ui(S_GQ, "Địa chỉ hành chính", "liz-select"),

    "dn_ma_so": _ui(S_DN, "Mã số thuế"),
    "dn_co_quan_cap": _ui(S_DN, "Cơ quan cấp"),
    "dn_lan_dau": _ui(S_DN, "Đăng ký lần đầu", "liz-date"),
    "dn_ngay_thay_doi": _ui(S_DN, "Ngày đăng ký thay đổi", "liz-date"),
    "dn_ten": _ui(S_DN, "Tên tiếng việt", "liz-input", "Tên tiếng Việt"),
    "dn_ten_nuoc_ngoai": _ui(S_DN, "Tên nước ngoài"),
    "dn_ten_viet_tat": _ui(S_DN, "Tên viết tắt"),
    "dn_dien_thoai": _ui(S_DN, "Điện thoại"),
    "dn_fax": _ui(S_DN, "Fax"),
    "dn_email": _ui(S_DN, "Email"),
    "dn_website": _ui(S_DN, "Website", "liz-input", "Trang web"),
    "dn_tinh": _ui(S_DN, "Địa chỉ trụ sở - Tỉnh/TP", "liz-input", "Địa chỉ trụ sở - Tỉnh/Thành phố"),
    "dn_xa": _ui(S_DN, "Địa chỉ trụ sở - Xã", "liz-input", "Địa chỉ trụ sở - Xã/Phường"),
    "dn_chi_tiet": _ui(S_DN, "Địa chỉ chi tiết trụ sở", "liz-input", "Địa chỉ trụ sở chi tiết"),
    "dn_dd_cccd": _ui(S_DN, "Số CCCD người đại diện pháp luật", "liz-input", "Số CCCD người đại diện theo pháp luật"),
    "dn_dd_ten": _ui(S_DN, "Tên người đại diện pháp luật", "liz-input", "Tên người đại diện theo pháp luật"),
    "dn_dd_dia_chi": _ui(S_DN, "Địa chỉ người đại diện pháp luật", "liz-input", "Địa chỉ người đại diện theo pháp luật"),

    "tt_hoat_dong": _ui(
        S_TT, "Tình hình chuẩn bị các điều kiện kinh doanh (ghi cụ thể hoạt động thể thao kinh doanh)", "liz-input",
        "Chuẩn bị các điều kiện kinh doanh (ghi cụ thể hoạt động thể thao kinh doanh)",
        "Chuẩn bị cấu hình các điều kiện kinh doanh (ghi cụ thể hoạt động kinh doanh)",
        labelHas=["dieu kien kinh doanh"], labelNot=["tom tat", "so luong", "co so vat chat", "nguon tai chinh"],
    ),
    "tt_tom_tat": _ui(
        S_TT, "Tóm tắt tình hình chuẩn bị các điều kiện kinh doanh ...(ghi cụ thể hoạt động thể thao kinh doanh)", "liz-input",
        "Tóm tắt tình hình chuẩn bị các điều kiện kinh doanh ...(ghi cụ thể hoạt động kinh doanh)",
        labelHas=["tom tat"],
    ),
    "tt_so_nhan_vien": _ui(S_TT, "Số lượng nhân viên chuyên môn", labelHas=["so luong", "nhan vien"]),
    "tt_trinh_do": _ui(S_TT, "Trình độ chuyên môn của từng nhân viên", labelHas=["trinh do"]),
    "tt_tai_chinh": _ui(
        S_TT, "Tự xác định nguồn tài chính bảo đảm hoạt động kinh doanh", "liz-input",
        "Tự xác định nguồn tài chính đảm bảo hoạt động kinh doanh", labelHas=["nguon tai chinh"],
    ),
    "tt_co_so_vat_chat": _ui(
        S_TT, "Mô tả về cơ sở vật chất, trang thiết bị thể thao, khu vực kinh doanh", labelHas=["co so vat chat"],
    ),

    "dn2_so_gcn": _ui(
        S_DE_NGHI, "Số giấy chứng nhận đăng ký doanh nghiệp", "liz-input", "Số giấy chứng nhận đăng nhập doanh nghiệp",
        labelHas=["so giay chung nhan"],
    ),
    "dn2_don_vi_cap": _ui(S_DE_NGHI, "Đơn vị cấp", "liz-input", "Cơ quan cấp", "Nơi cấp", labelHas=["don vi cap"]),
    "dn2_ngay_cap": _ui(S_DE_NGHI, "Ngày cấp", "liz-date", labelHas=["ngay cap"]),
    "dn2_lan_thay_doi": _ui(
        S_DE_NGHI, "Đăng ký thay đổi lần thứ", "liz-input", "Đăng ký thay đổi số lần", "Đăng ký thay đổi lần",
        labelHas=["thay doi"], labelNot=["ngay"],
    ),
    "dn2_ngay_thay_doi": _ui(
        S_DE_NGHI, "Ngày đăng ký thay đổi", "liz-date", "Ngày thay đổi", "Ngày thay đổi bài đăng",
        labelHas=["ngay", "thay doi"],
    ),
    "dn2_ngay_sinh": _ui(
        S_DE_NGHI, "Ngày tháng năm sinh", "liz-date", "Ngày, tháng, năm sinh", "Ngày sinh", labelHas=["sinh"],
    ),
    "dn2_gioi_tinh": _ui(
        S_DE_NGHI, "Giới tính (nếu là người nước ngoài)", "liz-select", "Giới tính", labelHas=["gioi tinh"],
    ),
    "dn2_chuc_danh": _ui(
        S_DE_NGHI, "Chức danh (nếu là người nước ngoài)", "liz-input", "Chức danh", "Chức năng (nếu là người nước ngoài)",
        labelHas=["chuc danh"],
    ),
    "dn2_quoc_tich": _ui(
        S_DE_NGHI, "Quốc tịch (nếu là người nước ngoài)", "liz-select", "Quốc tịch", labelHas=["quoc tich"],
    ),
    "dn2_so_ho_chieu": _ui(
        S_DE_NGHI, "Số hộ chiếu (nếu là người nước ngoài)", "liz-input", "Số hộ chiếu",
        labelHas=["ho chieu"], labelNot=["ngay", "noi cap"],
    ),
    # Ô "Ngày cấp" thứ HAI của khối (sau "Số hộ chiếu").
    "dn2_ngay_cap_ho_chieu": _ui(S_DE_NGHI, "Ngày cấp", "liz-date", labelHas=["ngay cap"], occurrence=1),
    "dn2_noi_cap_ho_chieu": _ui(
        S_DE_NGHI, "Nơi cấp hộ chiếu (nếu là người nước ngoài)", "liz-input", "Nơi cấp hộ chiếu",
        labelHas=["noi cap"],
    ),
    "dn2_dia_chi": _ui(
        S_DE_NGHI, "Địa chỉ (nếu là người nước ngoài)", "liz-input", "Địa chỉ",
        labelHas=["dia chi"], labelNot=["dia diem"],
    ),
    "dn2_dia_diem": _ui(
        S_DE_NGHI, "Địa điểm kinh doanh hoạt động thể thao", "liz-input", "Địa điểm kinh doanh",
        "Địa điểm kinh doanh có thể thao tác", labelHas=["dia diem"],
    ),

    # Thông tin biên lai — nhập một ô thì cổng bắt nhập đủ 5 ô.
    "bl_ten": _ui(S_BL, "Tên khách hàng/đơn vị", "liz-input", "Tên khách hàng/ Đơn vị", "Tên khách hàng/ đơn vị",
                  "Tên khách hàng"),
    "bl_ma_so": _ui(S_BL, "MST/Số CCCD", "liz-input", "MST/ Số CCCD", "Mã số thuế/Số CCCD"),
    "bl_dia_chi": _ui(S_BL, "Địa chỉ"),
    "bl_dien_thoai": _ui(S_BL, "Số điện thoại"),
    "bl_email": _ui(S_BL, "Email"),
}

__all__ = [
    "ALIASES", "ALLOWED", "COMPACT_COMP_BY_NAME", "FIELDS", "LABEL_GHI_CHU", "LABEL_SO_LUONG", "S_BL", "S_CHUNG",
    "S_DE_NGHI", "S_DN", "S_GQ", "S_NOP", "S_TT", "UI",
]
