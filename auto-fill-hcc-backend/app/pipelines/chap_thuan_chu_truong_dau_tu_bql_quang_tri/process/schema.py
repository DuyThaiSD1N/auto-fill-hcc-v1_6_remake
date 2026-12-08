"""Facts nguồn cho "Quảng Trị - Chấp thuận chủ trương đầu tư thuộc thẩm quyền của Ban quản lý khu công nghiệp, khu chế
xuất, khu công nghệ cao, khu kinh tế" (1.009748).

Form Form.io bước 1 cổng iGate Quảng Trị (file Mapping_ChapThuanChuTruongDauTu_BQLKKT_NhamDacDat_DVC_QuangTri, sheet
"Mapping"): Phần I người nộp + Phần II chủ hồ sơ cùng tên ô với các thủ tục Quảng Trị, Phần III chỉ có
noidungyeucaugiaiquyet (ProcedureDossierQuantity, checkCitizen để cổng tự gán), KHÔNG có eform.

Vai (sheet "Chú giải nguồn", thứ tự ưu tiên ① CCCD ② Văn bản đề nghị Mẫu I.1.1 ③ Đề xuất dự án Mẫu I.1.3 ④ giấy khác):
- chủ hồ sơ = NHÀ ĐẦU TƯ đứng tên Văn bản đề nghị thực hiện dự án đầu tư (cá nhân hoặc doanh nghiệp / tổ chức); hồ sơ do
  cơ quan nhà nước lập (Tờ trình + Đề xuất Mẫu I.1.2, Trường hợp 2 của bộ mẫu) thì chủ hồ sơ là cơ quan trình;
- người nộp = bên được ủy quyền khi có giấy ủy quyền, không thì chính chủ hồ sơ;
- ngân hàng, người ký xác nhận số dư / cam kết tín dụng, người ký văn bản của UBND, người chứng thực không giữ vai nào.
Trích yếu cần thêm nhà đầu tư của dự án và tổng vốn đầu tư (DuAn_NhaDauTu, DuAn_TongVon).
"""

_KHONG_LAY_NGUOI_KHAC = (
    "KHÔNG lấy ngân hàng / người ký giấy xác nhận số dư, cam kết tín dụng; bên chuyển nhượng đất ghi trên Giấy chứng nhận; "
    "người ký văn bản của UBND; người chứng thực bản sao; tài khoản đang đăng nhập."
)

FIELDS: list[dict] = [
    {"name": "ChuHoSo_HoTen", "desc": "Tên CHỦ HỒ SƠ = NHÀ ĐẦU TƯ đề nghị thực hiện dự án: mục 'I. THÔNG TIN VỀ NHÀ ĐẦU TƯ' của "
     "Văn bản đề nghị thực hiện dự án đầu tư (Mẫu I.1.1) — 'Họ tên' của nhà đầu tư cá nhân, hoặc 'Tên doanh nghiệp/tổ chức' "
     "khi nhà đầu tư là doanh nghiệp, tổ chức (ô ghi 'Không áp dụng' thì bỏ qua ô đó); rồi mục 'I.1 Nhà đầu tư' của Đề "
     "xuất dự án (Mẫu I.1.3), CCCD của đúng người. Hồ sơ do CƠ QUAN NHÀ NƯỚC lập (Tờ trình đề nghị chấp thuận chủ trương "
     "đầu tư, Đề xuất Mẫu I.1.2 do UBND ký) thì lấy tên cơ quan trình ('Ủy ban nhân dân phường …'), KHÔNG lấy nhà đầu tư "
     "dự kiến. Chép đúng chữ trên giấy. " + _KHONG_LAY_NGUOI_KHAC},
    {"name": "ChuHoSo_NgaySinh", "desc": "Ngày sinh đầy đủ của NHÀ ĐẦU TƯ CÁ NHÂN, dd/mm/yyyy: CCCD, rồi Văn bản đề nghị "
     "mục I.1 'Ngày sinh'. Giấy chứng nhận chỉ ghi 'sinh năm' → không đủ. Nhà đầu tư là tổ chức / cơ quan thì bỏ field."},
    {"name": "ChuHoSo_GioiTinh", "desc": "Giới tính NHÀ ĐẦU TƯ CÁ NHÂN: Nam/Nữ — CCCD, Văn bản đề nghị mục I.1 'Giới tính', "
     "danh xưng 'Ông' / 'Bà' gắn với chính người đó. Không suy từ tên. Tổ chức thì bỏ field."},
    {"name": "ChuHoSo_SoDinhDanh", "desc": "Số giấy tờ của CHỦ HỒ SƠ, chỉ chữ số: nhà đầu tư cá nhân → số định danh / CCCD "
     "12 số (CCCD, 'Mã số định danh cá nhân' mục I.1 Văn bản đề nghị, Đề xuất dự án); nhà đầu tư là doanh nghiệp / tổ chức "
     "→ mã số doanh nghiệp / số Giấy chứng nhận đăng ký doanh nghiệp / số Quyết định thành lập ('Tài liệu về tư cách pháp "
     "lý của tổ chức số'). Cơ quan nhà nước lập hồ sơ thì bỏ field. KHÔNG lấy số tài khoản ngân hàng, số phát hành Giấy "
     "chứng nhận, số văn bản."},
    {"name": "ChuHoSo_NgayCap", "desc": "Ngày cấp của số ở ChuHoSo_SoDinhDanh, dd/mm/yyyy: mặt sau CCCD ('Ngày, tháng, năm "
     "cấp'), Giấy xác nhận số dư ('số định danh cá nhân …, cấp ngày …'); tổ chức → 'ngày cấp' của tài liệu tư cách pháp "
     "lý. KHÔNG lấy ngày ký văn bản, ngày chứng thực, ngày cấp Giấy chứng nhận quyền sử dụng đất, ngày hết hạn."},
    {"name": "ChuHoSo_NoiCap", "desc": "Nơi cấp của số đó: cơ quan cấp in trên CCCD (dòng 'BỘ CÔNG AN – Cục Cảnh sát …' dù "
     "không có nhãn), 'Nơi cấp'; tổ chức → 'Cơ quan cấp' tài liệu tư cách pháp lý. KHÔNG lấy nơi chứng thực bản sao, cơ "
     "quan cấp Giấy chứng nhận quyền sử dụng đất. Không có thì bỏ field."},
    {"name": "ChuHoSo_NoiCuTru", "desc": "Địa chỉ của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: nhà đầu tư cá nhân → "
     "'Nơi cư trú' trên CCCD, rồi 'Địa chỉ liên hệ' mục I.1 Văn bản đề nghị / Đề xuất dự án; tổ chức → 'Địa chỉ trụ sở'; cơ "
     "quan nhà nước → bỏ field. Địa danh sau sắp xếp 01/7/2025 (bỏ cấp huyện), giữ thôn / tổ / số nhà trong chiTietDuoiXa. "
     "KHÔNG lấy địa điểm thực hiện dự án, địa chỉ thửa đất, địa chỉ ngân hàng."},
    {"name": "ChuHoSo_DienThoai", "desc": "Số điện thoại của CHỦ HỒ SƠ, chỉ chữ số ('0386 203 212' -> '0386203212'): 'Điện "
     "thoại' mục I.1 Văn bản đề nghị, rồi Đề xuất dự án mục I.1. Không lấy số của ngân hàng, cơ quan."},
    {"name": "ChuHoSo_Email", "desc": "Email của CHỦ HỒ SƠ: 'Email' mục I.1 Văn bản đề nghị, rồi Đề xuất dự án. Ô ghi '…', "
     "'Không áp dụng' → bỏ field."},
    {"name": "NguoiNop_HoTen", "desc": "Họ tên BÊN ĐƯỢC ỦY QUYỀN nộp hồ sơ ('Bên được ủy quyền', 'tôi ủy quyền cho: Ông/Bà …'), "
     "CHỈ khi hồ sơ có giấy / văn bản ủy quyền. Người đại diện theo pháp luật của doanh nghiệp KHÔNG phải bên được ủy "
     "quyền. Không có ủy quyền thì BỎ field."},
    {"name": "NguoiNop_NgaySinh", "desc": "Ngày sinh đầy đủ của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy. Chỉ có năm thì bỏ field."},
    {"name": "NguoiNop_GioiTinh", "desc": "Giới tính BÊN ĐƯỢC ỦY QUYỀN: Nam/Nữ theo CCCD hoặc danh xưng Ông/Bà của chính người đó."},
    {"name": "NguoiNop_SoDinhDanh", "desc": "Số CCCD / định danh của BÊN ĐƯỢC ỦY QUYỀN, chỉ chữ số."},
    {"name": "NguoiNop_NgayCap", "desc": "Ngày cấp CCCD của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy, cùng số với NguoiNop_SoDinhDanh."},
    {"name": "NguoiNop_NoiCap", "desc": "Nơi cấp CCCD của BÊN ĐƯỢC ỦY QUYỀN."},
    {"name": "NguoiNop_NoiCuTru", "desc": "Nơi cư trú của BÊN ĐƯỢC ỦY QUYỀN, object {quocGia,tinh,xa,chiTietDuoiXa}."},
    {"name": "NguoiNop_DienThoai", "desc": "Số điện thoại của chính BÊN ĐƯỢC ỦY QUYỀN nếu giấy tờ ghi; không lấy số của nhà "
     "đầu tư."},
    {"name": "NguoiNop_Email", "desc": "Email của BÊN ĐƯỢC ỦY QUYỀN nếu có; không tự tạo."},
    {"name": "DuAn_Ten", "desc": "Tên dự án đầu tư, chép nguyên văn: 'Tên dự án' mục III.1.a Văn bản đề nghị, mục II.1.a Đề "
     "xuất dự án (Mẫu I.1.3), mục 1 Đề xuất Mẫu I.1.2 / Tờ trình, 'Dự án:' trên bìa. Bỏ dấu chấm cuối, không thêm chữ 'Dự "
     "án'."},
    {"name": "DuAn_DiaDiem", "desc": "Địa điểm thực hiện dự án, chép nguyên văn một dòng: 'Địa điểm thực hiện dự án' mục "
     "III.1.b Văn bản đề nghị, mục II.1.b Đề xuất dự án, mục 3 Đề xuất Mẫu I.1.2 (vd 'Thửa đất số 215, 216, 217, tờ bản đồ "
     "địa chính số 12, Tổ dân phố Đức Thị, phường Đồng Sơn, tỉnh Quảng Trị'), giữ cả phần ngoặc nếu có. KHÔNG phải địa chỉ "
     "của nhà đầu tư."},
    {"name": "DuAn_TongVon", "desc": "Tổng vốn đầu tư của dự án, chỉ số tiền bằng đồng như in trên giấy, kèm chữ 'đồng' (vd "
     "'18.000.000.000 đồng'): 'Tổng vốn đầu tư' mục III.4 Văn bản đề nghị, Đề xuất dự án, Tờ trình. Bỏ phần quy đổi USD, "
     "phần bằng chữ, cơ cấu vốn."},
    {"name": "DuAn_NhaDauTu", "desc": "Tên NHÀ ĐẦU TƯ thực hiện dự án, chép đúng chữ trên giấy (giữ IN HOA nếu giấy in hoa): "
     "nhà đầu tư đứng tên Văn bản đề nghị; hồ sơ do cơ quan nhà nước lập thì nhà đầu tư được đề xuất chấp thuận trong Tờ "
     "trình / Đề xuất Mẫu I.1.2 ('chấp thuận nhà đầu tư NHÂM ĐẮC ĐẠT'). Hồ sơ lựa chọn nhà đầu tư qua đấu giá / đấu thầu, "
     "chưa có nhà đầu tư thì bỏ field."},
    {"name": "DuAn_DongThoiChapThuanNhaDauTu", "desc": "'có' nếu hồ sơ đề nghị 'chấp thuận chủ trương đầu tư ĐỒNG THỜI chấp "
     "thuận nhà đầu tư' (mục 'Hình thức lựa chọn nhà đầu tư' của Đề xuất dự án, Tờ trình, Văn bản đề nghị ghi cụm này); "
     "'không' nếu hồ sơ ghi lựa chọn nhà đầu tư qua đấu giá / đấu thầu hoặc không nhắc chấp thuận nhà đầu tư. Không rõ thì "
     "bỏ field."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"

UI_COMP_BY_NAME = {
    # Phần I — người nộp
    "data[identityNumber]": "dom-input",
    "data[identityDate]": "dom-date",
    "data[identityAgency]": "dom-select",
    "data[fullname]": "dom-input",
    "data[birthday]": "dom-date",
    "data[gender]": "dom-select",
    "data[email]": "dom-input",
    "data[phoneNumber]": "dom-input",
    "data[address]": "dom-input",  # "Số nhà, đường phố, tổ/thôn/ấp"
    "data[province]": "dom-select",
    "data[district]": "dom-select",  # nhãn "Phường/xã"
    # Phần II — chủ hồ sơ
    "data[isOwnerDossier]": "dom-checkbox",
    "data[isCheckPostOfficerQBH]": "dom-checkbox",
    "data[ownerIdentityNumber]": "dom-input",
    "data[ownerIdentityDate]": "dom-date",
    "data[ownerIdentityAgency]": "dom-select",
    "data[ownerFullname]": "dom-input",
    "data[ownerBirthday]": "dom-date",
    "data[ownerGender]": "dom-select",
    "data[ownerEmail]": "dom-input",
    "data[ownerPhoneNumber]": "dom-input",
    "data[ownerAddress]": "dom-input",
    "data[province1]": "dom-select",
    "data[district1]": "dom-select",
    # Phần III — thông tin hồ sơ: "Nội dung giải quyết (Trích yếu hồ sơ)"
    "data[noidungyeucaugiaiquyet]": "dom-input",
}
