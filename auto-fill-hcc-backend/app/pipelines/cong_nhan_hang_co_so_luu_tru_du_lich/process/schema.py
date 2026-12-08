"""Compact schema cho "Thủ tục công nhận hạng cơ sở lưu trú du lịch: hạng 1 sao, 2 sao, 3 sao đối với khách sạn, biệt
thự du lịch, căn hộ du lịch, tàu thủy lưu trú du lịch" (mã 1.004594, quy trình QT-124, nộp về Sở Du lịch / Sở VHTTDL).

Cổng Bộ VHTTDL `dichvucong.bvhttdl.gov.vn` — Angular Material bọc trong `liz-*`, DOM không có formcontrolname; form và
bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. LLM chỉ trả FACT nguồn; `mapper.enrich` suy tất định ra ô UI theo
(section = `.group-header`, name = `<mat-label>`) cho engine `fill-liz.js`. Theo file mapping "Mapping - Cong nhan hang
co so luu tru du lich - BVHTTDL" (hồ sơ mẫu một khách sạn 3 sao ở Ninh Bình, toàn bộ hồ sơ là MỘT tệp PDF 21 trang).

Hồ sơ của MỘT doanh nghiệp / hộ kinh doanh có cơ sở lưu trú: Đơn đề nghị Mẫu số 07 (nguồn chính, mục I–IV) + Bản tự
đánh giá chất lượng + Danh sách người quản lý và nhân viên + bản sao chứng thực văn bằng, chứng chỉ, giấy xác nhận thời
gian làm việc của người quản lý, trưởng bộ phận. Trang có:
  - "Thông tin người nộp hồ sơ" — tên + số định danh + địa chỉ hành chính cổng khoá theo tài khoản. Nhãn lấy theo DOM
    thật của thủ tục xuất bản tài liệu cùng cổng (khối dùng chung): "Ngày sinh", "Số điện thoại", "Email", "Ngày cấp",
    "Nơi cấp", "Địa chỉ" (mapping gọi là "Địa chỉ chi tiết" → alias). Số điện thoại chỉ nhận số DI ĐỘNG.
  - Khối ủy quyền — chỉ khi nộp thay, hồ sơ không có giấy ủy quyền → không điền.
  - Thông tin chung về cơ sở lưu trú (Đơn mục I) + 4 ô tích cam kết / giấy chứng nhận.
  - Cơ sở vật chất kỹ thuật (Đơn mục II) — bảng loại buồng là datagrid "Thêm dòng", engine chưa điền được → cảnh báo.
  - Người quản lý và nhân viên phục vụ (Đơn mục III).
  - Phí thẩm định (2 dòng số lượng theo hạng) — không phải mat-form-field có nhãn → cảnh báo chọn theo hạng đề nghị.
  - "Thông tin biên lai" — mapping điền theo doanh nghiệp; nhập một ô thì phải đủ 5 ô → chỉ điền khi có đủ cả 5.

⚑ DOM MẪU BỊ GOOGLE DỊCH (thẻ `translated-ltr`): nhãn và tiêu đề khối trong file mapping đã bị biến đổi ("Du lịch cơ sở
loại", "Cơ sở kỹ thuật cơ sở", "Bàn, thanh", "Sơ đồ"…). Nhãn ở đây là nhãn gốc suy từ Đơn Mẫu số 07 (cổng chép theo
mẫu), kèm alias. Tiêu đề khối chưa biết → nhãn DUY NHẤT trên trang gửi section RỖNG (engine khớp theo nhãn). Nhãn LẶP
với khối khác ("Địa chỉ", "Email", "Tổng số") KHÔNG được gửi section rỗng (bước khớp lỏng của engine coi section rỗng là
chứa trong mọi section → trả ô đầu tiên cùng nhãn, của người nộp) — gửi cụm đoán ("cơ sở lưu trú", "vật chất", "nhân
viên") kèm `after` = nhãn ô mốc duy nhất đứng ngay trước (engine tìm ô mốc theo nhãn khi đoán sai tiêu đề).
"""

_DON = "Đơn đề nghị công nhận hạng cơ sở lưu trú du lịch (Mẫu số 07)"
_TDG = "Bản tự đánh giá chất lượng của cơ sở lưu trú du lịch"
_DS = "Danh sách người quản lý và nhân viên trong cơ sở lưu trú du lịch"
_XN = "giấy xác nhận thời gian làm việc / văn bằng (bản sao chứng thực)"

FIELDS: list[dict] = [
    # ---- CCCD (chỉ khi hồ sơ có ẢNH THẺ) ----
    {"name": "Cccd_HoTen", "desc": "Họ và tên in trên thẻ CCCD / Căn cước (nếu hồ sơ có ảnh thẻ). Không có thẻ thì bỏ field."},
    {"name": "Cccd_SoDinhDanh", "desc": "Số CCCD / số định danh cá nhân trên thẻ, 12 chữ số."},
    {"name": "Cccd_NgaySinh", "desc": "Ngày sinh trên thẻ, dd/mm/yyyy."},
    {"name": "Cccd_NgayCap", "desc": "Ngày cấp thẻ (mặt sau), dd/mm/yyyy."},
    {"name": "Cccd_NoiCap", "desc": "Nơi cấp thẻ: 'BỘ CÔNG AN' hoặc 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI'."},
    {"name": "Cccd_NoiCuTru", "desc": "Nơi thường trú / Nơi cư trú trên thẻ, object {tinh,xa,chiTietDuoiXa}."},

    # ---- NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT (người ký Đơn) ----
    {"name": "DaiDien_HoTen", "desc": f"Họ tên người ký {_DON} ở khung 'NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT HOẶC CHỦ CƠ SỞ LƯU TRÚ DU LỊCH' (vd 'VŨ ĐÌNH THIẾT')."},
    {"name": "DaiDien_SoCccd", "desc": f"Số định danh / CCCD của CHÍNH người ký Đơn, đọc trên {_XN} mang tên người đó. Không thấy thì bỏ."},
    {"name": "DaiDien_NgaySinh", "desc": f"Ngày sinh của CHÍNH người ký Đơn trên {_XN} mang tên người đó, dd/mm/yyyy."},
    {"name": "DoanhNghiep_Ten", "desc": f"Tên doanh nghiệp / hộ kinh doanh ở dòng ĐẦU góc trái {_DON} (vd 'CÔNG TY TNHH DU LỊCH …'), KHÔNG lấy dòng tên khách sạn bên dưới."},

    # ---- ĐƠN MỤC I: THÔNG TIN CHUNG VỀ CƠ SỞ ----
    {"name": "CoSo_Loai", "desc": f"Phần LOẠI của dòng 'Loại, tên cơ sở lưu trú du lịch' {_DON} (vd 'Khách sạn'); không có thì 'Loại cơ sở lưu trú du lịch' của {_TDG}."},
    {"name": "CoSo_Ten", "desc": f"Phần TÊN của dòng 'Loại, tên cơ sở lưu trú du lịch' {_DON}, nguyên văn kể cả tên tiếng nước ngoài trong ngoặc (vd 'Khách sạn Sông Mẫu Riverside (Song Mau Riverside Hotel)')."},
    {"name": "CoSo_DiaChi", "desc": f"Dòng 'Địa chỉ' mục I {_DON}, chép NGUYÊN VĂN một chuỗi (vd 'Số 168 đường Tràng An, phường Hoa Lư, tỉnh Ninh Bình')."},
    {"name": "CoSo_DienThoai", "desc": f"'Điện thoại' mục I {_DON}, chép như in."},
    {"name": "CoSo_Fax", "desc": f"'Fax' mục I {_DON}, chép như in."},
    {"name": "CoSo_Email", "desc": f"'Email' mục I {_DON}."},
    {"name": "CoSo_Website", "desc": f"'Website' mục I {_DON}."},
    {"name": "Gcn_So", "desc": f"Số ở dòng 'Giấy chứng nhận đăng ký doanh nghiệp/hộ kinh doanh số' {_DON}, CHỈ phần số (vd '2700987654'), không kèm ngoặc."},
    {"name": "Gcn_CoQuanCap", "desc": f"'cơ quan cấp' giấy chứng nhận ĐKDN {_DON}, nguyên văn (vd 'Phòng Đăng ký kinh doanh – Sở Tài chính tỉnh Ninh Bình')."},
    {"name": "CamKet_AnNinh", "desc": f"Nội dung dòng '(1) Đủ điều kiện về an ninh, trật tự' {_DON} (số giấy, nơi cấp, ngày). Đơn không ghi thì bỏ."},
    {"name": "CamKet_Pccc", "desc": f"Nội dung dòng '(2) Phòng cháy, chữa cháy' {_DON}. Đơn không ghi thì bỏ."},
    {"name": "CamKet_MoiTruong", "desc": f"Nội dung dòng '(3) Bảo vệ môi trường' {_DON}. Đơn không ghi thì bỏ."},
    {"name": "CamKet_Attp", "desc": f"Nội dung dòng '(4) An toàn thực phẩm' {_DON}. Đơn không ghi thì bỏ."},

    # ---- ĐƠN MỤC II: CƠ SỞ VẬT CHẤT KỸ THUẬT ----
    {"name": "VonDauTuBanDau", "desc": f"'Tổng vốn đầu tư ban đầu' {_DON}, nguyên văn kể cả chữ trong ngoặc (vd '85.000.000.000 đồng (Tám mươi lăm tỷ đồng)')."},
    {"name": "VonDauTuNangCap", "desc": f"'Tổng vốn đầu tư nâng cấp (nếu có)' {_DON}, nguyên văn. Không có thì bỏ."},
    {"name": "DienTichMatBang", "desc": f"'Tổng diện tích mặt bằng (m2)' {_DON}, chỉ con số như in (vd '2.450')."},
    {"name": "DienTichXayDung", "desc": f"'Tổng diện tích mặt bằng xây dựng (m2)' {_DON}, chỉ con số như in (vd '1.380')."},
    {"name": "TongSoBuong", "desc": f"'Tổng số buồng' {_DON} (vd '62 buồng (128 giường)'); không có thì mục 1.3 'Quy mô buồng ngủ' của {_TDG}."},
    {
        "name": "BangBuong",
        "desc": f"Bảng loại buồng mục II {_DON}: mỗi dòng 'Loại buồng: số lượng buồng – giá công bố', các dòng nối bằng "
                "'; ' (vd 'Superior – 01 giường đôi: 24 – 1.200.000; Deluxe – 02 giường đơn: 20 – 1.500.000'). Bỏ dòng "
                "'Tổng cộng'.",
    },
    {"name": "DichVu", "desc": f"'Dịch vụ có trong cơ sở lưu trú du lịch' {_DON}: chép NGUYÊN VĂN mọi gạch đầu dòng, mỗi dòng một dòng (giữ '- ')."},

    # ---- ĐƠN MỤC III: NGƯỜI QUẢN LÝ VÀ NHÂN VIÊN ----
    {"name": "NV_TongSo", "desc": f"'Tổng số' người mục III {_DON} (vd '46 người'); Đơn không ghi thì dòng 'Tổng số' phần Tổng hợp của {_DS}."},
    {"name": "NV_BanGiamDoc", "desc": f"Số 'Ban giám đốc' mục III {_DON} (Đơn không ghi thì Tổng hợp của {_DS})."},
    {"name": "NV_LeTan", "desc": f"Số 'Lễ tân' mục III {_DON}."},
    {"name": "NV_Bep", "desc": f"Số 'Bếp' mục III {_DON}."},
    {"name": "NV_Buong", "desc": f"Số 'Buồng' mục III {_DON}."},
    {"name": "NV_BanBar", "desc": f"Số 'Bàn, bar' mục III {_DON}."},
    {"name": "NV_BoPhanKhac", "desc": f"Số 'Bộ phận khác' mục III {_DON}."},
    {"name": "TD_TrenDaiHoc", "desc": f"Số người 'Trên đại học' (phần Trình độ mục III {_DON})."},
    {"name": "TD_DaiHoc", "desc": f"Số người 'Đại học' (Trình độ mục III {_DON}) — KHÔNG lẫn với 'Trên đại học'."},
    {"name": "TD_CaoDang", "desc": f"Số người 'Cao đẳng' (Trình độ mục III {_DON})."},
    {"name": "TD_TrungCap", "desc": f"Số người 'Trung cấp' (Trình độ mục III {_DON})."},
    {"name": "TD_SoCap", "desc": f"Số người 'Sơ cấp' (Trình độ mục III {_DON})."},
    {"name": "TD_Thpt", "desc": f"Số người 'THPT' (Trình độ mục III {_DON})."},
    {"name": "ChungChiKhac", "desc": f"Số người 'Chứng chỉ khác' mục III {_DON}."},
    {"name": "DaoTaoNghiepVu", "desc": f"'Được đào tạo nghiệp vụ (%)' mục III {_DON}, chép như in (vd '93,5% (43/46 người)')."},
    {"name": "DaoTaoNgoaiNgu", "desc": f"'Được đào tạo ngoại ngữ (%)' mục III {_DON}, chép như in (vd '60,9% (28/46 người)')."},

    # ---- ĐƠN MỤC IV ----
    {"name": "HangDeNghi", "desc": f"Mục 'IV. Hạng đề nghị' {_DON} (vd 'Khách sạn 3 sao (hạng ba sao)')."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _n in ("Cccd_NgaySinh", "Cccd_NgayCap", "DaiDien_NgaySinh"):
    COMPACT_COMP_BY_NAME[_n] = "x-date"
COMPACT_COMP_BY_NAME["Cccd_NoiCuTru"] = "x-select-area"

# ---- UI fields cho engine fill-liz.js — khớp (section, mat-label) ----
S_NOP = "Thông tin người nộp hồ sơ"
S_ANY = ""  # nhãn duy nhất trên trang
S_CS = "cơ sở lưu trú"  # tiêu đề đoán của khối Đơn mục I (DOM mẫu bị dịch)
S_VC = "vật chất"  # "Cơ sở vật chất kỹ thuật" (DOM dịch thành "Cơ sở kỹ thuật cơ sở")
S_NV = "nhân viên"  # "Người quản lý và nhân viên phục vụ"
S_BL = "biên lai"  # "Thông tin biên lai" (DOM dịch thành "Thông tin biên tập lai")

LABEL_TEN_CO_SO = "Tên cơ sở lưu trú du lịch"
LABEL_FAX = "Fax"
LABEL_DT_XAY_DUNG = "Tổng diện tích mặt bằng xây dựng (m2)"
LABEL_GCN = "Giấy chứng nhận đăng ký doanh nghiệp/hộ kinh doanh số"
LABEL_MST_BL = "MST/Số CCCD"

# Ô tích cam kết — engine khớp theo chữ của <liz-checkbox> (chứa trọn nhãn), không theo section.
CAM_KET = (
    ("CamKet_AnNinh", "Đủ điều kiện về an ninh, trật tự"),
    ("CamKet_Pccc", "Phòng cháy, chữa cháy"),
    ("CamKet_MoiTruong", "Bảo vệ môi trường"),
    ("CamKet_Attp", "An toàn thực phẩm"),
)

# (section, nhãn, comp, after = nhãn ô mốc đứng ngay trước, aliases = cách cổng có thể in khác).
# Cố ý BỎ các ô cổng khoá (Tên người nộp, CMND/Hộ chiếu/MST, Địa chỉ hành chính), khối ủy quyền, ghi chú, VNPost.
UI_FIELDS: list[tuple[str, str, str, tuple[str, ...], tuple[str, ...]]] = [
    (S_NOP, "Ngày sinh", "liz-date", (), ()),
    (S_NOP, "Số điện thoại", "liz-input", (), ()),
    (S_NOP, "Email", "liz-input", (), ()),
    (S_NOP, "Ngày cấp", "liz-date", (), ()),
    (S_NOP, "Nơi cấp", "liz-input", (), ()),
    (S_NOP, "Địa chỉ", "liz-input", (), ("Địa chỉ chi tiết",)),

    (S_ANY, "Loại cơ sở lưu trú du lịch", "liz-input", (), ("Loại cơ sở lưu trú",)),
    (S_ANY, LABEL_TEN_CO_SO, "liz-input", (), ("Tên cơ sở lưu trú",)),
    (S_CS, "Địa chỉ", "liz-input", (LABEL_TEN_CO_SO,), ()),
    (S_ANY, "Điện thoại", "liz-input", (), ()),
    (S_ANY, LABEL_FAX, "liz-input", (), ()),
    (S_CS, "Email", "liz-input", (LABEL_FAX,), ()),
    (S_ANY, "Website", "liz-input", (), ("Trang web",)),
    (S_ANY, LABEL_GCN, "liz-input", (), (
        "Giấy chứng nhận đăng ký doanh nghiệp/số doanh nghiệp",
        "Giấy chứng nhận đăng ký doanh nghiệp/hộ kinh doanh",
        "Giấy chứng nhận đăng ký doanh nghiệp",
    )),
    (S_ANY, "Cơ quan cấp", "liz-input", (), ()),

    (S_ANY, "Tổng vốn đầu tư ban đầu", "liz-input", (), ()),
    (S_ANY, "Tổng vốn đầu tư nâng cấp (nếu có)", "liz-input", (), ("Tổng vốn đầu tư nâng cấp",)),
    (S_ANY, "Tổng diện tích mặt bằng (m2)", "liz-input", (), ()),
    (S_ANY, LABEL_DT_XAY_DUNG, "liz-input", (), ()),
    (S_VC, "Tổng số", "liz-input", (LABEL_DT_XAY_DUNG,), ("Tổng số buồng",)),
    (S_ANY, "Dịch vụ có trong cơ sở lưu trú du lịch", "liz-input", (), ()),

    (S_NV, "Tổng số", "liz-input", (), ("Tổng số người",)),
    (S_ANY, "Ban giám đốc", "liz-input", (), ()),
    (S_ANY, "Lễ tân", "liz-input", (), ()),
    (S_ANY, "Bếp", "liz-input", (), ()),
    (S_ANY, "Buồng", "liz-input", (), ()),
    (S_ANY, "Bàn, bar", "liz-input", (), ()),
    (S_ANY, "Bộ phận khác", "liz-input", (), ()),
    (S_ANY, "Trên đại học", "liz-input", (), ()),
    (S_ANY, "Đại học", "liz-input", (), ()),
    (S_ANY, "Cao đẳng", "liz-input", (), ()),
    (S_ANY, "Trung cấp", "liz-input", (), ()),
    (S_ANY, "Sơ cấp", "liz-input", (), ()),
    (S_ANY, "THPT", "liz-input", (), ()),
    (S_ANY, "Chứng chỉ khác", "liz-input", (), ()),
    (S_ANY, "Được đào tạo nghiệp vụ (%)", "liz-input", (), ("Được đào tạo nghiệp vụ",)),
    (S_ANY, "Được đào tạo ngoại ngữ (%)", "liz-input", (), ("Được đào tạo ngoại ngữ",)),

    # Khối biên lai: KHÔNG dùng `after` — tiêu đề "biên lai" không khớp thì cả 5 ô cùng không điền (nhập lẻ một ô cổng
    # bắt nhập đủ 5), không để ô mốc kéo riêng ô Địa chỉ vào.
    (S_BL, "Tên khách hàng/đơn vị", "liz-input", (), ("Tên khách hàng/ đơn vị", "Tên khách hàng")),
    (S_BL, LABEL_MST_BL, "liz-input", (), ("MST/ Số CCCD", "Mã số thuế/Số CCCD")),
    (S_BL, "Địa chỉ", "liz-input", (), ()),
    (S_BL, "Số điện thoại", "liz-input", (), ()),
    (S_BL, "Email", "liz-input", (), ()),
]

COMP_BY_UI = {(s, l): c for s, l, c, _a, _al in UI_FIELDS}
AFTER_BY_UI = {(s, l): list(a) for s, l, _c, a, _al in UI_FIELDS if a}
ALIASES_BY_UI = {(s, l): list(al) for s, l, _c, _a, al in UI_FIELDS if al}
