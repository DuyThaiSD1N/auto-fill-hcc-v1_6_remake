"""Compact schema cho "Thủ tục sửa đổi, bổ sung Giấy phép thiết lập trang thông tin điện tử tổng hợp" (1.005452, QT-79).

Cổng Bộ VHTTDL `dichvucong.bvhttdl.gov.vn` — Angular Material bọc trong `liz-*`, DOM không có formcontrolname, form và
bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. LLM chỉ trả FACT nguồn; `mapper.enrich` suy tất định ra ô UI theo
(section = `.group-header`, name = `<mat-label>`) cho engine `fill-liz.js`. Theo file mapping "Mapping - Sua doi bo sung
GP trang TTDT tong hop - Lai Chau" (hồ sơ mẫu Công ty TNHH Công nghệ Truyền thông iDân, dữ liệu mô phỏng).

Hồ sơ của MỘT doanh nghiệp đã có giấy phép: Đơn đề nghị Mẫu số 22 (NĐ 147/2024/NĐ-CP, nguồn chính) + tệp "Các tài liệu
chứng minh có liên quan" (bản sao GCN đăng ký doanh nghiệp, bản sao giấy phép đã cấp, tài liệu mô tả ứng dụng…). Mẫu 22
KHÔNG có ô online riêng cho website, giấy phép đề nghị sửa đổi, phương thức cung cấp, Phần II — chỉ nằm trong tệp đính
kèm. Trang có:
  - "Ghi chú" (textarea name="description", phần thông tin chung) — mapping: tóm tắt Phần II.1 nội dung đề nghị;
  - "Thông tin người nộp hồ sơ" — cá nhân đăng nhập (mẫu: người đại diện theo pháp luật); tên + số định danh cổng khoá;
  - "Thông tin người ủy quyền" (khối ẩn, hiện khi tích ô cùng tên) = doanh nghiệp chủ hồ sơ;
  - "Thông tin biên lai" — nhập một ô thì phải đủ 5 ô.
Ô cam kết là checkbox gốc (không phải liz-checkbox) → cảnh báo tự tích.

⚑ DOM MẪU BỊ GOOGLE DỊCH: nhãn lấy theo cột "Tên trường" (nhãn gốc suy ra) của file mapping, giống bản 2.001098.
"""

_DON = "Đơn đề nghị sửa đổi, bổ sung giấy phép (Mẫu số 22)"
_GCN = "Giấy chứng nhận đăng ký doanh nghiệp (bản sao)"
_GP = "Giấy phép thiết lập trang thông tin điện tử tổng hợp đã cấp (bản sao)"
_UD = "Tài liệu mô tả ứng dụng"

FIELDS: list[dict] = [
    # ---- CCCD (của người đi nộp — mapper so với số định danh tài khoản) ----
    {"name": "Cccd_HoTen", "desc": "Họ và tên in trên thẻ CCCD / Căn cước (nếu hồ sơ có ảnh thẻ). Không có thẻ thì bỏ field."},
    {"name": "Cccd_SoDinhDanh", "desc": "Số CCCD / số định danh cá nhân trên thẻ, 12 chữ số."},
    {"name": "Cccd_NgaySinh", "desc": "Ngày sinh trên thẻ, dd/mm/yyyy."},
    {"name": "Cccd_NgayCap", "desc": "Ngày cấp thẻ (mặt sau, dòng 'Ngày, tháng, năm'), dd/mm/yyyy."},
    {"name": "Cccd_NoiCap", "desc": "Nơi cấp thẻ: 'BỘ CÔNG AN' hoặc 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI'."},
    {"name": "Cccd_NoiCuTru", "desc": "Nơi thường trú / Nơi cư trú trên thẻ, object {tinh,xa,chiTietDuoiXa}."},

    # ---- NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT (GCN ĐKDN mục "Người đại diện theo pháp luật") ----
    {"name": "DaiDien_HoTen", "desc": f"Họ tên người đại diện theo pháp luật trên {_GCN} (không có thì người ký {_DON}), bỏ 'Ông/Bà'."},
    {"name": "DaiDien_SoGiayTo", "desc": f"'Số giấy tờ pháp lý của cá nhân' của người đại diện trên {_GCN}, chỉ chữ số."},
    {"name": "DaiDien_NgaySinh", "desc": f"'Sinh ngày' của người đại diện trên {_GCN}, dd/mm/yyyy."},
    {"name": "DaiDien_NgayCap", "desc": f"'Ngày cấp' giấy tờ pháp lý của người đại diện trên {_GCN}, dd/mm/yyyy."},
    {"name": "DaiDien_NoiCap", "desc": f"'Nơi cấp' giấy tờ pháp lý của người đại diện trên {_GCN}, nguyên văn."},
    {
        "name": "DaiDien_ThuongTru",
        "desc": f"'Địa chỉ thường trú' của người đại diện trên {_GCN}, object {{tinh,xa,chiTietDuoiXa}}: chiTietDuoiXa = "
                "số nhà / tổ / thôn (KHÔNG kèm phường/xã, tỉnh).",
    },

    # ---- DOANH NGHIỆP CHỦ HỒ SƠ ----
    {
        "name": "ToChuc_Ten",
        "desc": f"Phần I mục 2 'Tên cơ quan, tổ chức, doanh nghiệp thiết lập trang thông tin điện tử tổng hợp' của {_DON}, "
                f"nguyên văn (không có Đơn thì tên công ty tiếng Việt trên {_GCN}).",
    },
    {"name": "ToChuc_MaSoGcn", "desc": f"'Mã số doanh nghiệp' của CÔNG TY trên {_GCN} (KHÔNG lấy mã số của chủ sở hữu), chỉ chữ số."},
    {"name": "ToChuc_MaSoDon", "desc": f"Mã số doanh nghiệp ghi ở Phần III mục 1 'Tài liệu kèm theo' của {_DON}, chỉ chữ số. Không ghi thì bỏ."},
    {"name": "ToChuc_NgayCapLanDau", "desc": f"Ngày 'Đăng ký lần đầu' trên {_GCN}, dd/mm/yyyy. KHÔNG lấy ngày đăng ký thay đổi."},
    {
        "name": "ToChuc_CoQuanCap",
        "desc": f"Cơ quan cấp {_GCN} theo tiêu đề góc trái, ghép phòng + sở, vd 'Phòng Đăng ký kinh doanh - Sở Tài chính tỉnh …'.",
    },
    {
        "name": "ToChuc_TruSo",
        "desc": f"Phần I mục 3 'Địa chỉ trụ sở chính' của {_DON} (địa chỉ MỚI; không có Đơn thì mục 2 {_GCN}; KHÔNG lấy địa "
                f"chỉ ghi trên {_GP} — đó là địa chỉ cũ), object {{tinh,xa,chiTietDuoiXa}}: chiTietDuoiXa = số nhà, đường, "
                "tòa nhà (KHÔNG kèm phường/xã, tỉnh).",
    },
    {"name": "ToChuc_TruSoNguyenVan", "desc": "Cùng địa chỉ trụ sở chính như ToChuc_TruSo nhưng chép nguyên văn cả dòng."},
    {
        "name": "ToChuc_DienThoai",
        "desc": f"Số ĐIỆN THOẠI ở Phần I mục 4 'Điện thoại/fax' của {_DON} — chỉ số đầu (trước '/'), KHÔNG lấy số fax; chép "
                f"như in. Không có thì mục 2 {_GCN}.",
    },
    {"name": "ToChuc_Email", "desc": f"'Thư điện tử' Phần I mục 4 của {_DON} (hoặc Email mục 2 {_GCN}). Không đọc thấy thì bỏ."},

    # ---- NỘI DUNG ĐỀ NGHỊ (ô Ghi chú) ----
    {
        "name": "NoiDungDeNghi",
        "desc": f"Tóm tắt Phần II mục 1 'Nội dung đề nghị sửa đổi, bổ sung' của {_DON} thành MỘT câu bắt đầu bằng 'Đề nghị', "
                "nêu số giấy phép (Phần I mục 5) và GIỮ NGUYÊN VĂN các giá trị cũ / mới, tên ứng dụng, tên miền trong ngoặc "
                "kép như Đơn ghi; gộp các ý a), b) bằng ' và '. Không thêm lý do.",
    },
    {"name": "GiayPhep_So", "desc": f"Số giấy phép đề nghị sửa đổi (Phần I mục 5 của {_DON} hoặc số trên {_GP}), vd '125/GP-STTTT'."},

    # ---- ĐẦU MỐI LIÊN HỆ / NGƯỜI CHỊU TRÁCH NHIỆM ----
    {"name": "DauMoi_HoTen", "desc": f"Họ tên ở dòng 'Đầu mối liên hệ về hồ sơ cấp phép' cuối {_DON}, bỏ 'Ông/Bà' và chức vụ."},
    {"name": "DauMoi_DienThoai", "desc": "Điện thoại ở dòng 'Đầu mối liên hệ', chép như in."},
    {"name": "DauMoi_Email", "desc": "Thư điện tử ở dòng 'Đầu mối liên hệ'."},
    {"name": "QL_HoTen", "desc": f"Họ tên 'Người chịu trách nhiệm quản lý nội dung' trong {_UD}, bỏ 'Ông/Bà' và chức vụ."},
    {"name": "QL_DienThoai", "desc": f"Điện thoại của người chịu trách nhiệm quản lý nội dung trong {_UD}, chép như in."},
    {"name": "QL_Email", "desc": f"Email của người chịu trách nhiệm quản lý nội dung trong {_UD}."},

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
# "Ghi chú" (textarea name="description") ở phần thông tin chung, không thuộc khối nào → section rỗng, engine chỉ nhận
# khi nhãn là DUY NHẤT trên trang (như cấp lại CCHN di tích).
S_CHUNG = ""
S_BL = "biên lai"  # "Thông tin biên lai" (DOM dịch thành "Thông tin biên tập lai")

UY_QUYEN_CHECKBOX = "Thông tin người ủy quyền"
LABEL_GHI_CHU = "Ghi chú"
LABEL_TEN_UQ = "Tên người / Tên đơn vị ủy quyền"
LABEL_MST_UQ = "CMND/Hộ chiếu/MST Doanh nghiệp"

# (section, nhãn, comp, aliases). Cố ý BỎ "Tên người nộp" + "CMND/Hộ chiếu/MST" (cổng khoá theo tài khoản), "Ngày sinh"
# của khối ủy quyền (chủ hồ sơ là doanh nghiệp), "CCCD nhân viên tư vấn" và ô VNPost (mapping: để trống / không tích).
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
    (S_BL, "Tên khách hàng/đơn vị", "liz-input", ("Tên khách hàng/ đơn vị", "Tên khách hàng")),
    (S_BL, "MST/Số CCCD", "liz-input", ("MST/ Số CCCD", "Mã số thuế/Số CCCD")),
    (S_BL, "Địa chỉ", "liz-input", ()),
    (S_BL, "Số điện thoại", "liz-input", ()),
    (S_BL, "Email", "liz-input", ()),
]

COMP_BY_UI = {(s, l): c for s, l, c, _a in UI_FIELDS}
ALIASES_BY_UI = {(s, l): list(a) for s, l, _c, a in UI_FIELDS if a}
