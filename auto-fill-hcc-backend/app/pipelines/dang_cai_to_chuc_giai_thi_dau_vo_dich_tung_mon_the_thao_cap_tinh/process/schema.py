"""Compact schema cho "Thủ tục đăng cai tổ chức giải thi đấu vô địch từng môn thể thao của tỉnh, thành phố trực thuộc trung
ương" (1.001782, QT-56).

Cổng Bộ VHTTDL `dichvucong.bvhttdl.gov.vn` (nộp về Sở VHTTDL tỉnh, lĩnh vực Thể dục thể thao) — cùng trang `/nop-ho-so`
liz-* như 1.009386 (form và bảng thành phần hồ sơ chung một trang, DOM không có formcontrolname). LLM chỉ trả FACT nguồn;
`mapper.enrich` suy tất định ra ô UI theo (section = `.group-header`, name = `<mat-label>`) cho engine `fill-liz.js`.
Theo file mapping "Mapping_Dang_cai_giai_the_thao_S1_Nop_ho_so" (hồ sơ mẫu, dữ liệu mô phỏng).

Hồ sơ của MỘT đơn vị đăng cai (liên đoàn, hội thể thao, doanh nghiệp…): Đơn xin đăng cai tổ chức giải thi đấu — nguồn
chính (mục I thông tin đơn vị + người đại diện, mục II tên giải, thời gian, địa điểm…) + Điều lệ giải + Chương trình thi
đấu; có khi ảnh CCCD của người đi nộp. Trang có:
  - "Ghi chú" (textarea name="description") — tóm tắt: đơn vị + tên giải + thời gian dự kiến + hồ sơ gồm;
  - "Thông tin người nộp hồ sơ" — cá nhân đăng nhập (mẫu: người đại diện của đơn vị); tên + số định danh cổng khoá;
  - "Thông tin người ủy quyền" (tích ô cùng tên) = đơn vị đăng cai (tên, MST nếu có, điện thoại, email, trụ sở);
  - "Thông tin biên lai" — nhập một ô thì phải đủ 5 ô;
  - bảng phí "Số lượng" (lệ phí 0 đ, bắt buộc > 0) → 1.
Ô cam kết là checkbox gốc (không phải liz-checkbox) → cảnh báo tự tích.
"""

from app.pipelines.chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin.process.schema import (
    LABEL_GHI_CHU,
    LABEL_MST_UQ,
    LABEL_TEN_UQ,
    S_BL,
    S_CHUNG,
    S_NOP,
    S_UQ,
    UY_QUYEN_CHECKBOX,
)

_DON = "Đơn xin đăng cai tổ chức giải thi đấu"

FIELDS: list[dict] = [
    # ---- CCCD (của người đi nộp — mapper so với số định danh tài khoản) ----
    {"name": "Cccd_HoTen", "desc": "Họ và tên in trên thẻ CCCD / Căn cước (nếu hồ sơ có ảnh thẻ). Không có thẻ thì bỏ field."},
    {"name": "Cccd_SoDinhDanh", "desc": "Số CCCD / số định danh cá nhân trên thẻ, 12 chữ số."},
    {"name": "Cccd_NgaySinh", "desc": "Ngày sinh trên thẻ, dd/mm/yyyy."},
    {"name": "Cccd_NgayCap", "desc": "Ngày cấp thẻ (mặt sau, dòng 'Ngày, tháng, năm'), dd/mm/yyyy."},
    {"name": "Cccd_NoiCap", "desc": "Nơi cấp thẻ: 'BỘ CÔNG AN' hoặc 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI'."},
    {"name": "Cccd_NoiCuTru", "desc": "Nơi thường trú / Nơi cư trú trên thẻ, object {tinh,xa,chiTietDuoiXa}."},

    # ---- ĐƠN VỊ ĐĂNG CAI (mục I của Đơn) ----
    {
        "name": "DonVi_Ten",
        "desc": f"'Tên đơn vị' mục I 'Thông tin đơn vị đăng cai' của {_DON}, nguyên văn, bỏ dấu chấm cuối (không có thì tên "
                "cơ quan ban hành ở góc trái tiêu đề, viết hoa chữ đầu như câu thường).",
    },
    {
        "name": "DonVi_TruSo",
        "desc": f"'Địa chỉ trụ sở' mục I của {_DON}, object {{tinh,xa,chiTietDuoiXa}}: chiTietDuoiXa = tầng, tòa nhà, số "
                "nhà, đường (KHÔNG kèm phường/xã, tỉnh).",
    },
    {"name": "DonVi_TruSoNguyenVan", "desc": "Cùng địa chỉ trụ sở như DonVi_TruSo nhưng chép nguyên văn cả dòng, bỏ dấu chấm cuối."},
    {"name": "DonVi_DienThoai", "desc": f"Số 'Điện thoại' của ĐƠN VỊ ở mục I {_DON} (dòng điện thoại / email của đơn vị), chép như in."},
    {"name": "DonVi_Email", "desc": f"Email của ĐƠN VỊ ở mục I {_DON}. Không đọc thấy thì bỏ, KHÔNG bịa."},
    {
        "name": "DonVi_MaSo",
        "desc": "Mã số thuế / mã số doanh nghiệp của đơn vị nếu giấy tờ có ghi, chỉ chữ số. Không có thì bỏ, KHÔNG lấy số "
                "điện thoại, số quyết định, số tài khoản.",
    },

    # ---- NGƯỜI ĐẠI DIỆN của đơn vị (mục I của Đơn) ----
    {
        "name": "DaiDien_HoTen",
        "desc": f"Họ tên 'Người đại diện' ở mục I {_DON} (không có thì người ký Đơn), chỉ họ tên, bỏ 'Ông/Bà' và chức vụ.",
    },
    {"name": "DaiDien_DienThoai", "desc": f"'Điện thoại liên hệ của người đại diện' ở mục I {_DON}, chép như in."},
    {"name": "DaiDien_Email", "desc": f"Email của người đại diện ở mục I {_DON} (dòng điện thoại liên hệ của người đại diện)."},

    # ---- GIẢI THI ĐẤU (mục II của Đơn) → ô Ghi chú ----
    {
        "name": "TenGiai",
        "desc": f"'Tên giải thi đấu' mục II.1 của {_DON} (không có thì tên giải in dưới tiêu đề Đơn / Điều lệ), NGUYÊN VĂN "
                "cả phần 'Tranh Cúp …' nếu có, giữ dấu ngoặc kép, bỏ dấu chấm cuối.",
    },
    {"name": "ThoiGian_TuNgay", "desc": f"Ngày BẮT ĐẦU ở 'Dự kiến thời gian: Từ ngày … đến ngày …' (mục II.3 {_DON}), chép như in, vd '06/3/2027'."},
    {"name": "ThoiGian_DenNgay", "desc": f"Ngày KẾT THÚC ở 'Dự kiến thời gian: Từ ngày … đến ngày …' (mục II.3 {_DON}), chép như in."},

    {"name": "KinhGui", "desc": f"Dòng 'Kính gửi' của {_DON}, nguyên văn (nhiều nơi nhận thì nối bằng '; '), bỏ dấu chấm cuối."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _n in ("Cccd_NgaySinh", "Cccd_NgayCap"):
    COMPACT_COMP_BY_NAME[_n] = "x-date"
for _n in ("Cccd_NoiCuTru", "DonVi_TruSo"):
    COMPACT_COMP_BY_NAME[_n] = "x-select-area"

# Bảng phí, lệ phí: ô "Số lượng" (input name="quantity0", placeholder "Số lượng lớn hơn 0") không thuộc khối nào.
LABEL_SO_LUONG = "Số lượng lớn hơn 0"

# (section, nhãn, comp, aliases). Cố ý BỎ "Tên người nộp / Tên đơn vị" + "CMND/Hộ chiếu/MST" (cổng khoá theo tài khoản),
# "Ngày sinh" / "Ngày cấp" / "Nơi cấp" của khối ủy quyền (bên ủy quyền là đơn vị, hồ sơ không có), "CCCD nhân viên tư vấn"
# và ô VNPost (mapping: để trống).
UI_FIELDS: list[tuple[str, str, str, tuple[str, ...]]] = [
    (S_CHUNG, LABEL_GHI_CHU, "liz-input", ()),
    (S_CHUNG, LABEL_SO_LUONG, "liz-input", ("Số lượng",)),

    (S_NOP, "Ngày sinh", "liz-date", ()),
    (S_NOP, "Ngày cấp", "liz-date", ()),
    (S_NOP, "Nơi cấp", "liz-input", ()),
    (S_NOP, "Số điện thoại", "liz-input", ()),
    (S_NOP, "Email", "liz-input", ()),
    (S_NOP, "Địa chỉ hành chính", "liz-select", ()),
    (S_NOP, "Địa chỉ chi tiết", "liz-input", ()),

    (S_UQ, LABEL_TEN_UQ, "liz-input", ("Tên người / Đơn vị ủy quyền",)),
    (S_UQ, LABEL_MST_UQ, "liz-input", ()),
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

__all__ = [
    "ALIASES", "ALIASES_BY_UI", "ALLOWED", "COMPACT_COMP_BY_NAME", "COMP_BY_UI", "FIELDS", "LABEL_GHI_CHU",
    "LABEL_MST_UQ", "LABEL_SO_LUONG", "LABEL_TEN_UQ", "S_BL", "S_CHUNG", "S_NOP", "S_UQ", "UI_FIELDS",
    "UY_QUYEN_CHECKBOX",
]
