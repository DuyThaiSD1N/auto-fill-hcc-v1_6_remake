"""Compact schema cho "Thủ tục cấp giấy phép xuất bản bản tin" (mã 1.009374, Thông tư 20/2026/TT-BVHTTDL).

Cổng Bộ VHTTDL `dichvucong.bvhttdl.gov.vn` (nộp về Sở VHTTDL tỉnh, mã quy trình QT-89) — Angular Material bọc trong
`liz-*`, DOM không có formcontrolname, form và bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. LLM chỉ trả FACT
nguồn; `mapper.enrich` suy tất định ra ô UI theo (section = `.group-header`, name = `<mat-label>`) cho engine
`fill-liz.js`. Theo file mapping "Mapping_Cap_GP_xuat_ban_ban_tin_Lai_Chau" (hồ sơ mẫu Trường Chính trị tỉnh Lai Châu).

Hồ sơ của MỘT cơ quan, tổ chức đề nghị: Tờ khai Mẫu số 01 (nguồn thao tác chính) + Đơn xin cấp giấy phép (cùng nội dung)
+ Quyết định thành lập + Sơ yếu lý lịch người chịu trách nhiệm xuất bản + Măng-sét bản tin + có khi Công văn điều chỉnh
giấy phép. Trang có:
  - "Thông tin người nộp hồ sơ" — cá nhân đăng nhập; tên + số định danh cổng khoá, phần còn lại lấy CCCD của chính người
    nộp (hồ sơ mẫu không có → để cán bộ nhập). Số điện thoại chỉ nhận số DI ĐỘNG.
  - "Thông tin người được giải quyết" — khối ẩn trên DOM mẫu, giả định = tổ chức đề nghị (như mapping).
  - "Thông tin doanh nghiệp" — tổ chức đề nghị (tên, cơ quan ban hành QĐ thành lập, ngày, địa chỉ trụ sở) + người đại
    diện = người chịu trách nhiệm xuất bản (giả định của mapping).
  - Khối đề nghị cấp giấy phép (Tờ khai mục 1–10).
  - "Thông tin biên lai" — nhập một ô thì phải đủ 5 ô, hồ sơ không có MST/SĐT di động → không điền.

⚑ CHƯA CÓ DOM GỐC của khối đề nghị: tiêu đề (group-header) chưa biết. Nhãn chỉ có ở khối này gửi section RỖNG (engine
khớp theo nhãn khi nhãn duy nhất trên trang). Nhãn LẶP với khối khác ("Cơ quan cấp", "Nơi cấp", "Địa chỉ", "Điện thoại",
"Fax") KHÔNG được gửi section rỗng — bước khớp lỏng của engine coi section rỗng là chứa trong mọi section, sẽ trả ô ĐẦU
TIÊN cùng nhãn (của người nộp / doanh nghiệp). Các ô đó gửi cụm "xuất bản" (bản thủ tục xuất bản tài liệu cùng cổng có
tiêu đề thật "Thông tin đơn đề nghị cấp giấy phép xuất bản") kèm `after` = nhãn ô mốc ngay trước.
"""

_TK = "Tờ khai đề nghị cấp giấy phép xuất bản bản tin (Mẫu số 01)"
_DON = "Đơn xin cấp giấy phép xuất bản Bản tin"
_QD = "Quyết định thành lập cơ quan, tổ chức"
_SYLL = "Sơ yếu lý lịch người chịu trách nhiệm xuất bản"
_MS = "Măng-sét (mẫu trình bày) bản tin"
_CV = "Công văn đề nghị điều chỉnh giấy phép xuất bản"
_TK_DON = f"{_TK} (không có thì {_DON}, cùng mục)"

FIELDS: list[dict] = [
    # ---- CCCD (của người nộp hoặc của người chịu trách nhiệm — mapper tự phân vai) ----
    {"name": "Cccd_HoTen", "desc": "Họ và tên in trên thẻ CCCD / Căn cước (nếu hồ sơ có ảnh thẻ). Không có thẻ thì bỏ field."},
    {"name": "Cccd_SoDinhDanh", "desc": "Số CCCD / số định danh cá nhân trên thẻ, 12 chữ số."},
    {"name": "Cccd_NgaySinh", "desc": "Ngày sinh trên thẻ, dd/mm/yyyy."},
    {"name": "Cccd_NgayCap", "desc": "Ngày cấp thẻ (mặt sau), dd/mm/yyyy."},
    {"name": "Cccd_NoiCap", "desc": "Nơi cấp thẻ: 'BỘ CÔNG AN' hoặc 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI'."},
    {"name": "Cccd_NoiCuTru", "desc": "Nơi thường trú / Nơi cư trú trên thẻ, object {tinh,xa,chiTietDuoiXa}."},

    # ---- TỔ CHỨC ĐỀ NGHỊ (Tờ khai mục 1) ----
    {
        "name": "ToChuc_Ten",
        "desc": f"Mục 1 'Tên cơ quan, tổ chức đề nghị cấp giấy phép xuất bản Bản tin' của {_TK_DON}: phần sau dấu hai "
                "chấm, nguyên văn (vd 'Trường Chính trị tỉnh Lai Châu'). KHÔNG lấy dòng cơ quan cấp trên ở góc trái.",
    },
    {
        "name": "ToChuc_DiaChi",
        "desc": f"Dòng 'Địa chỉ' của mục 1 {_TK_DON}, object {{tinh,xa,chiTietDuoiXa}}: chiTietDuoiXa = số nhà, đường "
                "(KHÔNG kèm phường/tỉnh). KHÔNG lấy địa chỉ của cơ quan chủ quản, nơi in hay người chịu trách nhiệm.",
    },
    {
        "name": "ToChuc_DienThoai",
        "desc": f"Số ở dòng 'Điện thoại & Fax' / 'Điện thoại' của mục 1 {_TK_DON}, chép như in (vd '0213.3790776').",
    },
    {
        "name": "ToChuc_Fax",
        "desc": f"Số fax của tổ chức (mục 1 {_TK_DON}). Dòng ghi gộp 'Điện thoại & Fax: X' thì trả X.",
    },
    {
        "name": "ToChuc_Email",
        "desc": f"Email của tổ chức: dòng 'Email' trên {_MS} (khung 'Địa chỉ liên hệ') hoặc trên tờ khai/đơn. Không có thì bỏ.",
    },
    {
        "name": "ToChuc_GiayToThanhLap",
        "desc": f"Dòng 'Quyết định/Giấy phép thành lập/Giấy chứng nhận đăng ký doanh nghiệp/Các giấy tờ khác' mục 1 "
                f"{_TK}: chỉ phần TÊN + SỐ giấy (vd 'Quyết định số 109-QĐ/TU'), KHÔNG kèm 'Cấp ngày …'. Đơn ghi 'Được "
                "thành lập (hoặc cho phép thành lập) theo: …' thì lấy tương tự.",
    },
    {"name": "ToChuc_NgayCapGiayTo", "desc": f"Ngày ở cụm 'Cấp ngày …' / '…, ngày … tháng … năm …' của giấy thành lập trong mục 1 {_TK_DON}, dd/mm/yyyy."},
    {"name": "ToChuc_CoQuanCap", "desc": f"Dòng 'Cơ quan cấp' / 'Cơ quan cấp giấy phép' mục 1 {_TK_DON}, nguyên văn (vd 'Ban Thường vụ Tỉnh uỷ Lai Châu')."},

    # ---- QUYẾT ĐỊNH THÀNH LẬP (đối chiếu / bù khi tờ khai thiếu) ----
    {"name": "Qd_So", "desc": f"Số hiệu của {_QD} (dòng 'Số: …' góc trái, vd '109-QĐ/TU'), chép đúng."},
    {"name": "Qd_Ngay", "desc": f"Ngày ban hành {_QD} ('…, ngày … tháng … năm …' góc phải), dd/mm/yyyy."},
    {
        "name": "Qd_CoQuanBanHanh",
        "desc": f"Cơ quan ban hành {_QD}: dòng '… QUYẾT ĐỊNH' (vd 'BAN THƯỜNG VỤ TỈNH UỶ QUYẾT ĐỊNH' → 'Ban Thường vụ Tỉnh "
                "uỷ'), GHÉP với tên tỉnh ở góc trái ('TỈNH UỶ LAI CHÂU') → 'Ban Thường vụ Tỉnh uỷ Lai Châu'.",
    },

    # ---- NGƯỜI CHỊU TRÁCH NHIỆM XUẤT BẢN (Tờ khai mục 2) ----
    {"name": "NguoiTN_HoTen", "desc": f"Mục 2 'Người chịu trách nhiệm xuất bản Bản tin' — 'Họ và tên' trên {_TK_DON}; không có thì 'Họ và tên khai sinh' trên {_SYLL}."},
    {"name": "NguoiTN_NgaySinh", "desc": f"'Ngày sinh' mục 2 {_TK_DON} (hoặc 'Sinh ngày' {_SYLL}), dd/mm/yyyy."},
    {"name": "NguoiTN_QuocTich", "desc": f"'Quốc tịch' mục 2 {_TK_DON} (vd 'Việt Nam')."},
    {"name": "NguoiTN_ChucVu", "desc": f"'Chức vụ' mục 2 {_TK_DON}, nguyên văn (vd 'Hiệu trưởng Trường Chính trị tỉnh Lai Châu')."},
    {"name": "NguoiTN_SoCccd", "desc": f"'Số CMND/CCCD' mục 2 {_TK_DON}, chỉ chữ số. KHÔNG lấy số của người ký tờ khai nếu là người khác."},
    {"name": "NguoiTN_NgayCap", "desc": f"'Ngày cấp' CMND/CCCD mục 2 {_TK_DON}, dd/mm/yyyy."},
    {"name": "NguoiTN_NoiCap", "desc": f"'Nơi cấp' CMND/CCCD mục 2 {_TK_DON}, nguyên văn."},
    {"name": "NguoiTN_DiaChiLienLac", "desc": f"'Địa chỉ liên lạc' mục 2 {_TK}, chép NGUYÊN VĂN như in (kể cả khi thiếu phường); không có tờ khai thì lấy {_DON}."},
    {"name": "NguoiTN_TrinhDo", "desc": f"'Trình độ chuyên môn, nghiệp vụ' mục 2 {_TK_DON} (vd 'Thạc sĩ'). Không lấy chuyên ngành của {_SYLL}."},
    {"name": "NguoiTN_NoiO", "desc": f"'Nơi ở hiện nay' trên {_SYLL}, object {{tinh,xa,chiTietDuoiXa}}."},

    # ---- BẢN TIN (Tờ khai mục 3–8, 10) ----
    {"name": "BanTin_Ten", "desc": f"Mục 3 'Tên gọi của Bản tin' {_TK} (Đơn: mục 4 'Tên Bản tin'), nguyên văn."},
    {"name": "BanTin_MucDich", "desc": f"Mục 4 'Mục đích xuất bản' {_TK} (Đơn: phần '- Mục đích thông tin' của mục 6). Chép NGUYÊN VĂN cả đoạn, không tóm tắt."},
    {"name": "BanTin_NoiDung", "desc": f"Mục 5 'Nội dung thông tin' {_TK} (Đơn: phần '- Nội dung thông tin' của mục 6). Chép NGUYÊN VĂN cả đoạn."},
    {"name": "BanTin_DoiTuong", "desc": f"Mục 6 'Đối tượng phục vụ' {_TK} (Đơn: mục 7 'Đối tượng phát hành'), nguyên văn kể cả dấu '…'."},
    {"name": "BanTin_PhamVi", "desc": f"Mục 7 'Phạm vi phát hành' {_TK} (Đơn: mục 8), nguyên văn."},
    {"name": "BanTin_KyHan", "desc": f"'Kỳ hạn xuất bản' trong mục 'Thể thức xuất bản' {_TK_DON} (vd '3 số/năm')."},
    {"name": "BanTin_KhuonKho", "desc": f"'Khuôn khổ' trong mục 'Thể thức xuất bản' {_TK_DON} (vd '19cm x 27cm')."},
    {"name": "BanTin_SoTrang", "desc": f"'Số trang' trong mục 'Thể thức xuất bản' {_TK_DON} (vd 'Tối đa 60 trang')."},
    {"name": "BanTin_SoLuong", "desc": f"'Số lượng' trong mục 'Thể thức xuất bản' {_TK_DON} (vd '40 bản'). KHÔNG lấy số 'In … bản' trên măng-sét."},
    {"name": "BanTin_NgonNgu", "desc": f"'Ngôn ngữ thể hiện' trong mục 'Thể thức xuất bản' {_TK_DON} (vd 'Tiếng Việt')."},
    {"name": "BanTin_DiaDiem", "desc": f"Mục 10 'Địa điểm xuất bản Bản tin' {_TK} (Đơn: mục 5): tên nơi xuất bản, nguyên văn, bỏ dấu chấm cuối."},
    {"name": "BanTin_DiaDiemDiaChi", "desc": f"Dòng 'Địa chỉ' NGAY DƯỚI mục 'Địa điểm xuất bản Bản tin' {_TK_DON}, chép nguyên văn."},
    {"name": "BanTin_DiaDiemDienThoai", "desc": f"Dòng 'Điện thoại & Fax' / 'Điện thoại' dưới mục 'Địa điểm xuất bản Bản tin' {_TK_DON}, chép như in."},
    {"name": "BanTin_DiaDiemFax", "desc": f"Số fax dưới mục 'Địa điểm xuất bản Bản tin' {_TK_DON}; dòng gộp 'Điện thoại & Fax: X' thì trả X."},

    # ---- ĐỐI CHIẾU: công văn điều chỉnh (văn bản mới nhất) + măng-sét ----
    {"name": "CongVan_SoKyHieu", "desc": f"Số, ký hiệu của {_CV} (vd '204-CV/TCT'). Không có công văn thì bỏ."},
    {"name": "CongVan_Ngay", "desc": f"Ngày của {_CV}, dd/mm/yyyy."},
    {
        "name": "CongVan_SoLuong",
        "desc": f"Số lượng SAU điều chỉnh trên {_CV} ('Số lượng: từ 50 bản điều chỉnh xuống còn 40 bản' → '40 bản'). Công "
                "văn không điều chỉnh số lượng thì bỏ.",
    },
    {"name": "MangSet_SoLuong", "desc": f"Số bản in ghi trên {_MS} ('In 50 bản' → '50 bản'). Không có thì bỏ."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _n in ("Cccd_NgaySinh", "Cccd_NgayCap", "ToChuc_NgayCapGiayTo", "Qd_Ngay", "NguoiTN_NgaySinh", "NguoiTN_NgayCap",
           "CongVan_Ngay"):
    COMPACT_COMP_BY_NAME[_n] = "x-date"
for _n in ("Cccd_NoiCuTru", "ToChuc_DiaChi", "NguoiTN_NoiO"):
    COMPACT_COMP_BY_NAME[_n] = "x-select-area"

# ---- UI fields cho engine fill-liz.js — khớp (section, mat-label) ----
S_NOP = "Thông tin người nộp hồ sơ"
S_GQ = "Thông tin người được giải quyết"
S_DN = "Thông tin doanh nghiệp"
# Khối đề nghị: tiêu đề chưa có trong DOM mẫu → nhãn duy nhất trên trang gửi section rỗng; nhãn lặp với khối khác gửi
# cụm "xuất bản" (engine khớp section chứa nhau) — xem docstring.
S_DE = ""
S_DE_XB = "xuất bản"

LABEL_GIAY_TO_TL = "Quyết định/Giấy phép thành lập/Giấy chứng nhận đăng ký doanh nghiệp/Các giấy tờ khác"
LABEL_CAP_NGAY = "Cấp ngày"
LABEL_SO_CCCD_TN = "Số CMND/Căn cước công dân (hoặc Hộ chiếu) số"
LABEL_DIA_DIEM = "Địa điểm xuất bản bản tin"

# (section, nhãn, comp, after = nhãn ô mốc đứng ngay trước khi nhãn lặp trên trang).
# Cố ý BỎ các ô cổng khoá (Tên người nộp, CMND/Hộ chiếu/MST, Địa chỉ hành chính) và khối biên lai.
UI_FIELDS: list[tuple[str, str, str, tuple[str, ...]]] = [
    (S_NOP, "Ngày sinh", "liz-date", ()),
    (S_NOP, "Ngày cấp", "liz-date", ()),
    (S_NOP, "Nơi cấp", "liz-input", ()),
    (S_NOP, "Địa chỉ", "liz-input", ()),

    (S_GQ, "Tên người / Tên đơn vị được giải quyết", "liz-input", ()),
    (S_GQ, "Số điện thoại", "liz-input", ()),
    (S_GQ, "Email", "liz-input", ()),
    (S_GQ, "Địa chỉ", "liz-input", ()),

    (S_DN, "Cơ quan cấp", "liz-input", ()),
    (S_DN, "Đăng ký lần đầu", "liz-date", ()),
    (S_DN, "Tên tiếng việt", "liz-input", ()),
    (S_DN, "Điện thoại", "liz-input", ()),
    (S_DN, "Fax", "liz-input", ()),
    (S_DN, "Email", "liz-input", ()),
    (S_DN, "Địa chỉ trụ sở - Tỉnh/TP", "liz-input", ()),
    (S_DN, "Địa chỉ trụ sở - Xã", "liz-input", ()),
    (S_DN, "Địa chỉ chi tiết trụ sở", "liz-input", ()),
    (S_DN, "Số CCCD người đại diện pháp luật", "liz-input", ()),
    (S_DN, "Tên người đại diện pháp luật", "liz-input", ()),
    (S_DN, "Địa chỉ người đại diện pháp luật", "liz-input", ()),

    (S_DE, LABEL_GIAY_TO_TL, "liz-input", ()),
    (S_DE, LABEL_CAP_NGAY, "liz-date", ()),
    (S_DE_XB, "Cơ quan cấp", "liz-input", (LABEL_CAP_NGAY,)),
    (S_DE, "Họ và tên người chịu trách nhiệm xuất bản bản tin", "liz-input", ()),
    (S_DE, "Sinh ngày", "liz-date", ()),
    (S_DE, "Quốc tịch", "liz-select", ()),
    (S_DE, "Chức danh", "liz-input", ()),
    (S_DE, LABEL_SO_CCCD_TN, "liz-input", ()),
    (S_DE_XB, "Nơi cấp", "liz-input", (LABEL_SO_CCCD_TN,)),
    (S_DE, "Địa chỉ liên lạc", "liz-input", ()),
    (S_DE, "Trình độ chuyên môn, nghiệp vụ", "liz-input", ()),
    (S_DE, "Tên gọi của bản tin", "liz-input", ()),
    (S_DE, "Mục đích xuất bản", "liz-input", ()),
    (S_DE, "Nội dung thông tin", "liz-input", ()),
    (S_DE, "Đối tượng phục vụ", "liz-input", ()),
    (S_DE, "Phạm vi phát hành", "liz-input", ()),
    (S_DE, "Kỳ hạn xuất bản", "liz-input", ()),
    (S_DE, "Khuôn khổ", "liz-input", ()),
    (S_DE, "Số trang", "liz-input", ()),
    (S_DE, "Số lượng", "liz-input", ()),
    (S_DE, "Ngôn ngữ thể hiện", "liz-input", ()),
    (S_DE, LABEL_DIA_DIEM, "liz-input", ()),
    (S_DE_XB, "Địa chỉ", "liz-input", (LABEL_DIA_DIEM,)),
    (S_DE_XB, "Điện thoại", "liz-input", ()),
    (S_DE_XB, "Fax", "liz-input", ()),
]

COMP_BY_UI = {(s, l): c for s, l, c, _a in UI_FIELDS}
AFTER_BY_UI = {(s, l): list(a) for s, l, _c, a in UI_FIELDS if a}
