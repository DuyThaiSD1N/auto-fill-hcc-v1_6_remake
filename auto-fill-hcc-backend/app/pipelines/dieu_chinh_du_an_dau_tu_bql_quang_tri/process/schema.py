"""Facts nguồn cho "Quảng Trị - Điều chỉnh dự án đầu tư thuộc thẩm quyền chấp thuận chủ trương đầu tư của Ban Quản lý"
(1.009759).

Form Form.io bước 1 cổng iGate Quảng Trị (file Mapping_DieuChinhDuAnDauTu_TH1_DieuChinhChung_NhamDacDat_DVC_QuangTri_BQLKKT,
sheet "Mapping"): Phần I người nộp + Phần II chủ hồ sơ cùng tên ô với 1.009645, Phần III chỉ có noidungyeucaugiaiquyet
(ProcedureDossierQuantity, checkCitizen để cổng tự gán), KHÔNG có eform.

Vai (thứ tự nguồn ① CCCD ② Văn bản đề nghị ③ Báo cáo tình hình ④ Quyết định chấp thuận chủ trương ⑤ giấy khác):
- chủ hồ sơ = nhà đầu tư ĐỀ NGHỊ điều chỉnh, theo mẫu Văn bản đề nghị (9 trường hợp của bộ hồ sơ mẫu):
  I.1.8 chung, I.1.8.c chia / tách / sáp nhập, I.1.8.h theo bản án, I.1.6 tiến độ, I.1.7 cập nhật địa điểm → mục "NHÀ ĐẦU TƯ";
  I.1.8.a chuyển nhượng → "NHÀ ĐẦU TƯ CHUYỂN NHƯỢNG"; I.1.8.b nhận chuyển nhượng dự án là tài sản bảo đảm → "BÊN NHẬN CHUYỂN
  NHƯỢNG"; I.1.8.d tổ chức lại → "TỔ CHỨC KINH TẾ ĐƯỢC HÌNH THÀNH SAU KHI TỔ CHỨC LẠI"; I.1.8.e góp vốn / I.1.8.g hợp tác
  kinh doanh → nhà đầu tư SỬ DỤNG quyền sử dụng đất thuộc dự án (không phải doanh nghiệp nhận góp vốn / đối tác BCC);
- người nộp = bên được ủy quyền khi có giấy ủy quyền, không thì chính chủ hồ sơ;
- ngân hàng (bên nhận bảo đảm), người ký văn bản của ngân hàng, cơ quan ban hành quyết định, tòa án, đối tác, người
  chứng thực không giữ vai nào.
"""

# Cùng bộ field-key Form.io bước 1 với 1.009645 (sheet "Mapping" cột formcontrolname / field-key).
from app.pipelines.chap_thuan_chu_truong_dau_tu_ubnd_tinh_quang_tri.process.schema import UI_COMP_BY_NAME

__all__ = ["ALIASES", "ALLOWED", "COMPACT_COMP_BY_NAME", "FIELDS", "UI_COMP_BY_NAME"]

_KHONG_LAY_NGUOI_KHAC = (
    "KHÔNG lấy ngân hàng / bên nhận bảo đảm và người ký văn bản của ngân hàng; doanh nghiệp nhận góp vốn, đối tác hợp tác kinh "
    "doanh, bên còn lại của hợp đồng (trừ khi chính bên đó là chủ hồ sơ theo luật vai); cơ quan ban hành quyết định, tòa án; "
    "người chứng thực bản sao; tài khoản đang đăng nhập."
)

_LUAT_VAI = (
    "CHỦ HỒ SƠ = nhà đầu tư ĐỀ NGHỊ điều chỉnh theo mẫu Văn bản đề nghị: Mẫu I.1.8 (điều chỉnh chung), I.1.8.c (chia, tách, "
    "sáp nhập dự án), I.1.8.h (theo bản án), I.1.6 (tiến độ, thời hạn), I.1.7 (cập nhật địa điểm) → mục 'I. NHÀ ĐẦU TƯ'; "
    "I.1.8.a (chuyển nhượng dự án) → 'NHÀ ĐẦU TƯ CHUYỂN NHƯỢNG DỰ ÁN', KHÔNG lấy nhà đầu tư nhận chuyển nhượng; I.1.8.b "
    "(nhận chuyển nhượng dự án là tài sản bảo đảm) → 'BÊN NHẬN CHUYỂN NHƯỢNG', KHÔNG lấy bên chuyển nhượng / bên bảo đảm; "
    "I.1.8.d (tổ chức lại tổ chức kinh tế) → 'TỔ CHỨC KINH TẾ ĐƯỢC HÌNH THÀNH SAU KHI TỔ CHỨC LẠI' (mục tổ chức kinh tế bị "
    "tổ chức lại ghi 'Không áp dụng' thì bỏ qua); I.1.8.e (góp vốn bằng quyền sử dụng đất) / I.1.8.g (hợp tác kinh doanh "
    "bằng quyền sử dụng đất) → nhà đầu tư SỬ DỤNG quyền sử dụng đất, tài sản thuộc dự án, KHÔNG lấy doanh nghiệp nhận góp "
    "vốn / bên hợp tác."
)

FIELDS: list[dict] = [
    {"name": "ChuHoSo_HoTen", "desc": "Tên CHỦ HỒ SƠ. " + _LUAT_VAI + " Nhà đầu tư cá nhân → 'Họ tên'; doanh nghiệp / tổ chức "
     "→ 'Tên doanh nghiệp/tổ chức' (ô ghi 'Không áp dụng' thì bỏ qua ô đó, không lấy người đại diện theo pháp luật làm chủ hồ "
     "sơ). Rồi CCCD của đúng người, Báo cáo tình hình mục I, Quyết định chấp thuận chủ trương ('Nhà đầu tư: Ông …'). Chép "
     "đúng chữ trên giấy. " + _KHONG_LAY_NGUOI_KHAC},
    {"name": "ChuHoSo_NgaySinh", "desc": "Ngày sinh đầy đủ của CHỦ HỒ SƠ là CÁ NHÂN, dd/mm/yyyy: CCCD, rồi Văn bản đề nghị "
     "'Ngày sinh'. Chỉ có năm → bỏ field. Chủ hồ sơ là doanh nghiệp / tổ chức thì bỏ field."},
    {"name": "ChuHoSo_GioiTinh", "desc": "Giới tính CHỦ HỒ SƠ là CÁ NHÂN: Nam/Nữ — CCCD, Văn bản đề nghị 'Giới tính', danh "
     "xưng 'Ông' / 'Bà' gắn với chính người đó. Không suy từ tên. Tổ chức thì bỏ field."},
    {"name": "ChuHoSo_SoDinhDanh", "desc": "Số giấy tờ của CHỦ HỒ SƠ, chỉ chữ số: cá nhân → số định danh / CCCD 12 số (CCCD, "
     "'Mã số định danh cá nhân' của Văn bản đề nghị, Quyết định chấp thuận chủ trương); doanh nghiệp / tổ chức → mã số doanh "
     "nghiệp / mã số thuế / số Giấy chứng nhận đăng ký doanh nghiệp. KHÔNG lấy mã số dự án, số tài khoản ngân hàng, số văn "
     "bản, số Giấy chứng nhận quyền sử dụng đất."},
    {"name": "ChuHoSo_NgayCap", "desc": "Ngày cấp của số ở ChuHoSo_SoDinhDanh, dd/mm/yyyy: mặt sau CCCD ('Ngày, tháng, năm "
     "cấp'); doanh nghiệp → ngày đăng ký lần đầu / ngày cấp Giấy chứng nhận đăng ký doanh nghiệp. KHÔNG lấy ngày ký văn bản, "
     "ngày chứng thực, ngày ban hành quyết định chấp thuận chủ trương, ngày hết hạn."},
    {"name": "ChuHoSo_NoiCap", "desc": "Nơi cấp của số đó: cơ quan cấp in trên CCCD (dòng 'BỘ CÔNG AN – Cục Cảnh sát …' dù "
     "không có nhãn), 'Nơi cấp'; doanh nghiệp → 'Cơ quan cấp' Giấy chứng nhận đăng ký doanh nghiệp (vd 'Phòng Đăng ký kinh "
     "doanh – Sở Tài chính tỉnh Quảng Trị'). KHÔNG lấy nơi chứng thực bản sao. Không có thì bỏ field."},
    {"name": "ChuHoSo_NoiCuTru", "desc": "Địa chỉ của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: cá nhân → 'Nơi cư trú' "
     "trên CCCD, rồi 'Địa chỉ liên hệ' của Văn bản đề nghị; doanh nghiệp / tổ chức → 'Địa chỉ trụ sở'. Địa danh sau sắp xếp "
     "01/7/2025 (bỏ cấp huyện), giữ thôn / tổ / số nhà trong chiTietDuoiXa. KHÔNG lấy địa điểm thực hiện dự án, địa chỉ thửa "
     "đất, địa chỉ ngân hàng."},
    {"name": "ChuHoSo_DienThoai", "desc": "Số điện thoại của CHỦ HỒ SƠ, chỉ chữ số ('0386 203 212' -> '0386203212'): 'Điện "
     "thoại' trong mục của chủ hồ sơ trên Văn bản đề nghị, rồi Báo cáo tình hình, Quyết định chấp thuận chủ trương. Không "
     "lấy số của ngân hàng, đối tác, cơ quan."},
    {"name": "ChuHoSo_Email", "desc": "Email của CHỦ HỒ SƠ trong mục của chủ hồ sơ trên Văn bản đề nghị, rồi Báo cáo tình "
     "hình. Ô ghi '…', 'Không áp dụng' → bỏ field."},
    {"name": "NguoiNop_HoTen", "desc": "Họ tên BÊN ĐƯỢC ỦY QUYỀN nộp hồ sơ ('Bên được ủy quyền', 'tôi ủy quyền cho: Ông/Bà …'), "
     "CHỈ khi hồ sơ có giấy / văn bản ủy quyền nộp hồ sơ. Người đại diện theo pháp luật của doanh nghiệp KHÔNG phải bên được "
     "ủy quyền. Không có ủy quyền thì BỎ field."},
    {"name": "NguoiNop_NgaySinh", "desc": "Ngày sinh đầy đủ của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy. Chỉ có năm thì bỏ field."},
    {"name": "NguoiNop_GioiTinh", "desc": "Giới tính BÊN ĐƯỢC ỦY QUYỀN: Nam/Nữ theo CCCD hoặc danh xưng Ông/Bà của chính người đó."},
    {"name": "NguoiNop_SoDinhDanh", "desc": "Số CCCD / định danh của BÊN ĐƯỢC ỦY QUYỀN, chỉ chữ số."},
    {"name": "NguoiNop_NgayCap", "desc": "Ngày cấp CCCD của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy, cùng số với NguoiNop_SoDinhDanh."},
    {"name": "NguoiNop_NoiCap", "desc": "Nơi cấp CCCD của BÊN ĐƯỢC ỦY QUYỀN."},
    {"name": "NguoiNop_NoiCuTru", "desc": "Nơi cư trú của BÊN ĐƯỢC ỦY QUYỀN, object {quocGia,tinh,xa,chiTietDuoiXa}."},
    {"name": "NguoiNop_DienThoai", "desc": "Số điện thoại của chính BÊN ĐƯỢC ỦY QUYỀN nếu giấy tờ ghi; không lấy số của nhà "
     "đầu tư."},
    {"name": "NguoiNop_Email", "desc": "Email của BÊN ĐƯỢC ỦY QUYỀN nếu có; không tự tạo."},
    {"name": "DuAn_Ten", "desc": "Tên dự án đầu tư ĐANG ĐƯỢC ĐIỀU CHỈNH, chép nguyên văn: 'Tên dự án' trong Văn bản đề nghị, "
     "Quyết định chấp thuận chủ trương đầu tư ('Tên dự án:'), Báo cáo tình hình, 'Dự án' trên bìa hồ sơ. Trường hợp tách dự "
     "án: tên dự án GỐC trước khi tách. Bỏ dấu chấm cuối, không thêm chữ 'Dự án'."},
    {"name": "DuAn_MaSo", "desc": "Mã số dự án (dãy số, vd 'mã số dự án 3715429806') ghi trên Văn bản đề nghị / Quyết định "
     "chấp thuận chủ trương / Giấy chứng nhận đăng ký đầu tư. Không có thì bỏ field. KHÔNG lấy mã số doanh nghiệp, mã số "
     "thuế, số định danh."},
    {"name": "DuAn_VanBanChapThuan", "desc": "Văn bản pháp lý của dự án đang được điều chỉnh, chép LOẠI + SỐ + NGÀY, không "
     "kèm cơ quan ban hành: đoạn mở đầu Văn bản đề nghị 'được quy định tại …' (vd 'Quyết định chấp thuận chủ trương đầu tư "
     "đồng thời chấp thuận nhà đầu tư số 2156/QĐ-UBND ngày 18/09/2024', 'Giấy chứng nhận đăng ký đầu tư số … ngày …'). Bỏ "
     "phần 'của Ủy ban nhân dân tỉnh … (nay là …)', bỏ mã số dự án."},
    {"name": "DuAn_NoiDungDieuChinh", "desc": "Tóm tắt NỘI DUNG ĐỀ NGHỊ ĐIỀU CHỈNH, một câu tiếng Việt viết thường đầu câu, "
     "các ý cách nhau bằng '; ', không dấu chấm cuối, tối đa khoảng 300 ký tự, chỉ dựa trên Văn bản đề nghị (mục 'NỘI DUNG "
     "ĐIỀU CHỈNH' / 'Nay đề nghị sửa thành', nội dung chuyển nhượng, tách, góp vốn, hợp tác kinh doanh, bản án, tiến độ, cập "
     "nhật địa điểm). Nêu số cũ → số mới khi có (vd 'tăng tổng vốn đầu tư từ 25.000.000.000 đồng lên 31.500.000.000 đồng; "
     "nâng công suất xưởng sản xuất cấu kiện bê tông đúc sẵn từ 3.000 m³/năm lên 6.000 m³/năm'; 'chuyển nhượng một phần dự "
     "án (hạng mục …) cho Công ty …'). Không chép lý do, giải trình, căn cứ pháp lý."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
