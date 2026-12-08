"""Compact schema cho "Thủ tục công nhận điểm du lịch" (mã 1.004528, QT-128, Thông tư 06/2017/TT-BVHTTDL).

Cổng Bộ VHTTDL `dichvucong.bvhttdl.gov.vn` — Angular Material bọc trong `liz-*`, DOM không có formcontrolname, form và
bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. LLM chỉ trả FACT nguồn; `mapper.enrich` suy tất định ra ô UI theo
(section = `.group-header`, name = `<mat-label>`) cho engine `fill-liz.js`. Theo file mapping "Mapping cong nhan diem du
lich" (DOM gốc tiếng Việt, tiêu đề khối có thật).

Hồ sơ của MỘT tổ chức / cá nhân sở hữu, quản lý điểm du lịch: Đơn đề nghị (Mẫu số 01 Phụ lục II, một trang — nguồn
chính) + Bản thuyết minh về điều kiện công nhận (mục I thông tin chung: tên điểm, địa điểm, tổ chức + GCN ĐKDN, người đại
diện + di động, liên hệ). Trang có:
  - "Thông tin người nộp hồ sơ" — cá nhân đăng nhập (thường là người đại diện ký Đơn); Tên + CMND/MST cổng khoá;
  - "Thông tin người ủy quyền" — khối ẩn, hiện khi tích ô cùng tên; mapping: người nộp (cá nhân) nộp thay tổ chức sở hữu
    điểm du lịch → điền tổ chức (tên, MST = số GCN ĐKDN, ngày cấp lần đầu, cơ quan cấp, liên hệ, địa chỉ);
  - "Thông tin đơn đề nghị công nhận điểm du lịch" — Fax, Website (nếu có), Tên điểm du lịch;
  - "Thông tin biên lai" — thủ tục không thu phí → để trống cả 5 ô.
Ô cam kết "Tôi cam kết chịu trách nhiệm…" (hai ô đầu / cuối trang) là checkbox gốc, không phải liz-checkbox → cảnh báo.
"""

_DON = "Đơn đề nghị công nhận điểm du lịch (Mẫu số 01)"
_TM = "Bản thuyết minh về điều kiện công nhận điểm du lịch"

FIELDS: list[dict] = [
    # ---- CCCD (của người đi nộp — mapper so với số định danh tài khoản) ----
    {"name": "Cccd_HoTen", "desc": "Họ và tên in trên thẻ CCCD / Căn cước (nếu hồ sơ có ảnh thẻ). Không có thẻ thì bỏ field."},
    {"name": "Cccd_SoDinhDanh", "desc": "Số CCCD / số định danh cá nhân trên thẻ, 12 chữ số."},
    {"name": "Cccd_NgaySinh", "desc": "Ngày sinh trên thẻ, dd/mm/yyyy."},
    {"name": "Cccd_NgayCap", "desc": "Ngày cấp thẻ (mặt sau, dòng 'Ngày, tháng, năm'), dd/mm/yyyy."},
    {"name": "Cccd_NoiCap", "desc": "Nơi cấp thẻ: 'BỘ CÔNG AN' hoặc 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI'."},
    {"name": "Cccd_NoiCuTru", "desc": "Nơi thường trú / Nơi cư trú trên thẻ, object {tinh,xa,chiTietDuoiXa}."},

    # ---- TỔ CHỨC / CÁ NHÂN SỞ HỮU, QUẢN LÝ ĐIỂM DU LỊCH (Đơn) ----
    {
        "name": "ToChuc_Ten",
        "desc": f"Dòng 'Tên tổ chức, cá nhân sở hữu, quản lý điểm du lịch' của {_DON}, nguyên văn (vd 'Công ty TNHH …'). "
                f"Không có Đơn thì mục I.3 'Tổ chức sở hữu, quản lý điểm du lịch' của {_TM} (chỉ phần tên, trước dấu ';').",
    },
    {
        "name": "ToChuc_DiaChi",
        "desc": f"Dòng 'Địa chỉ' của {_DON} (không có thì mục I.2 'Địa điểm' của {_TM}), object {{tinh,xa,chiTietDuoiXa}}: "
                "chiTietDuoiXa = thôn / số nhà, đường (KHÔNG kèm xã, tỉnh).",
    },
    {"name": "ToChuc_DienThoai", "desc": f"Dòng 'Điện thoại' của {_DON} (hoặc mục I.5 'Liên hệ' {_TM}), chép như in."},
    {"name": "ToChuc_Fax", "desc": f"Số 'Fax' của {_DON} (hoặc mục I.5 {_TM}), chép như in. Không có thì bỏ."},
    {"name": "ToChuc_Email", "desc": f"Dòng 'Email' của {_DON} (hoặc mục I.5 {_TM}). Không đọc thấy thì bỏ, KHÔNG bịa."},
    {"name": "ToChuc_Website", "desc": f"Dòng 'Website (nếu có)' của {_DON} (hoặc mục I.5 {_TM}). Không có thì bỏ."},
    {
        "name": "Diem_Ten",
        "desc": f"Tên điểm du lịch: mục I.1 'Tên điểm du lịch' của {_TM}, hoặc cụm tên điểm trong đoạn 'Căn cứ Luật Du "
                f"lịch…, chúng tôi thấy <tên điểm> đã đáp ứng…' của {_DON}. Nguyên văn, bỏ dấu chấm cuối.",
    },
    {"name": "KinhGui", "desc": f"Dòng 'Kính gửi' của {_DON}, nguyên văn (vd 'Sở Du lịch tỉnh …')."},

    # ---- GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP (Bản thuyết minh mục I.3) ----
    {"name": "Gcn_So", "desc": f"Số 'Giấy chứng nhận đăng ký doanh nghiệp số …' (mã số doanh nghiệp) ở mục I.3 {_TM}, chỉ chữ số."},
    {"name": "Gcn_NgayCapLanDau", "desc": f"Ngày 'cấp lần đầu ngày …' của giấy chứng nhận ở mục I.3 {_TM}, dd/mm/yyyy. KHÔNG lấy ngày đăng ký thay đổi."},
    {"name": "Gcn_CoQuanCap", "desc": f"Cơ quan cấp giấy chứng nhận ở mục I.3 {_TM} (cụm 'do … cấp'), nguyên văn (vd 'Phòng Đăng ký kinh doanh – Sở Tài chính tỉnh …')."},

    # ---- NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT (người ký) ----
    {"name": "DaiDien_HoTen", "desc": f"Họ tên người ký {_DON} (dưới 'NGƯỜI ĐẠI DIỆN') / mục I.4 'Người đại diện theo pháp luật' {_TM}, bỏ 'Ông/Bà'."},
    {"name": "DaiDien_DienThoai", "desc": f"Số 'điện thoại di động' của người đại diện ở mục I.4 {_TM}, chép như in. Không có thì bỏ."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _n in ("Cccd_NgaySinh", "Cccd_NgayCap", "Gcn_NgayCapLanDau"):
    COMPACT_COMP_BY_NAME[_n] = "x-date"
for _n in ("Cccd_NoiCuTru", "ToChuc_DiaChi"):
    COMPACT_COMP_BY_NAME[_n] = "x-select-area"

# ---- UI fields cho engine fill-liz.js — khớp (section, mat-label) ----
S_NOP = "Thông tin người nộp hồ sơ"
S_UQ = "Thông tin người ủy quyền"
S_DON = "Thông tin đơn đề nghị công nhận điểm du lịch"

# Nhãn ô tích bật khối ủy quyền (liz-checkbox, trùng chữ với group-header của khối).
UY_QUYEN_CHECKBOX = "Thông tin người ủy quyền"
LABEL_TEN_UQ = "Tên người / Tên đơn vị ủy quyền"
LABEL_MST_UQ = "CMND/Hộ chiếu/MST Doanh nghiệp"
# Nhãn trên cổng có dấu ":" cuối — engine bỏ dấu câu cuối nhãn khi khớp.
LABEL_WEBSITE = "Website (nếu có)"

# (section, nhãn, comp, aliases). Cố ý BỎ "Tên người nộp" + "CMND/Hộ chiếu/MST" (cổng khoá theo tài khoản), "Ngày sinh"
# của khối ủy quyền (bên ủy quyền là tổ chức) và khối biên lai (không thu phí).
UI_FIELDS: list[tuple[str, str, str, tuple[str, ...]]] = [
    (S_NOP, "Ngày sinh", "liz-date", ()),
    (S_NOP, "Ngày cấp", "liz-date", ()),
    (S_NOP, "Nơi cấp", "liz-input", ()),
    (S_NOP, "Số điện thoại", "liz-input", ()),
    (S_NOP, "Email", "liz-input", ()),
    (S_NOP, "Địa chỉ hành chính", "liz-select", ()),
    (S_NOP, "Địa chỉ chi tiết", "liz-input", ()),

    (S_UQ, LABEL_TEN_UQ, "liz-input", ()),
    (S_UQ, LABEL_MST_UQ, "liz-input", ()),
    (S_UQ, "Ngày cấp", "liz-date", ()),
    (S_UQ, "Nơi cấp", "liz-input", ()),
    (S_UQ, "Số điện thoại", "liz-input", ()),
    (S_UQ, "Email", "liz-input", ()),
    (S_UQ, "Địa chỉ hành chính", "liz-select", ()),
    (S_UQ, "Địa chỉ chi tiết", "liz-input", ()),

    (S_DON, "Fax", "liz-input", ()),
    (S_DON, LABEL_WEBSITE, "liz-input", ("Website",)),
    (S_DON, "Tên điểm du lịch", "liz-input", ()),
]

COMP_BY_UI = {(s, l): c for s, l, c, _a in UI_FIELDS}
ALIASES_BY_UI = {(s, l): list(a) for s, l, _c, a in UI_FIELDS if a}
