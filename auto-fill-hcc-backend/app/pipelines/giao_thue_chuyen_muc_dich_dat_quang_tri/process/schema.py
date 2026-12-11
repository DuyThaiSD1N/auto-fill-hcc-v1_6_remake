"""Facts nguồn cho "Quảng Trị - Giao đất, cho thuê đất, chuyển mục đích sử dụng đất ... gia hạn sử dụng đất" (1.117088, trước 1.013949).

Form Form.io bước 1 cổng iGate Quảng Trị (file Mapping_ChuyenMucDich_DangKyBienDong, sheet "Mapping eform"):
  Phần I   người nộp     — identityNumber, identityDate, identityAgency, fullname, birthday, ndkethnicId (giữ mặc định),
                           gender, email, phoneNumber, address (chi tiết), province, district (Phường/xã)
  Phần II  chủ hồ sơ     — isOwnerDossier ("Chủ hồ sơ cũng là người nộp hồ sơ"), isCheckPostOfficerQBH ("Người nộp không
                           phải là cán bộ được ủy quyền nộp hồ sơ"), ownerIdentityNumber, ownerIdentityDate,
                           ownerIdentityAgency, ownerFullname, ownerBirthday, ethnicId1 (giữ mặc định), ownerGender,
                           ownerEmail, ownerPhoneNumber, ownerAddress, province1, district1
  Phần III thông tin hồ sơ — noidungyeucaugiaiquyet; ProcedureDossierQuantity, checkCitizen để cổng tự gán
  Phần IV  eform          — test1 (Số CMND vợ/chồng), test2 (Họ tên vợ/chồng), diaChiThuaDat (Địa chỉ chi tiết thửa
                           đất), test4 (Số tờ), test5 (Số thửa)

Vai: chủ hồ sơ = người sử dụng đất đứng đầu (Đơn đề nghị, Đơn đăng ký biến động, Giấy chứng nhận); người đứng tên sau
("và vợ Bà …") là vợ/chồng ở Phần IV. Người nộp = bên được ủy quyền khi hồ sơ có giấy ủy quyền, không thì chính chủ hồ
sơ. Cổng điền sẵn Phần I/II theo TÀI KHOẢN đăng nhập (ngày sinh, CCCD, họ tên của cán bộ) → mapper xoá ô thiếu nguồn.
"""

FIELDS: list[dict] = [
    {
        "name": "ChuHoSo_HoTen",
        "desc": "Họ tên CHỦ HỒ SƠ = người sử dụng đất/người đề nghị đứng ĐẦU: mục '1. Người đề nghị …' của Đơn đề nghị "
        "giao đất/cho thuê đất/chuyển mục đích sử dụng đất, mục 'I. Người sử dụng đất' của Đơn đăng ký biến động, "
        "mục 1 Giấy chứng nhận. Người đứng sau ('và vợ Bà …', 'Và chồng …') KHÔNG phải chủ hồ sơ. Tờ khai thuế ghi gộp "
        "'A + B' thì chỉ lấy A. Không lấy bên được ủy quyền, không lấy tài khoản đang đăng nhập.",
    },
    {"name": "ChuHoSo_NgaySinh", "desc": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD của đúng người, rồi tờ khai thuế mục '[05] Ngày, tháng, năm sinh' ('02.03.1975' -> '02/03/1975'). Đơn chỉ ghi 'Sinh năm' -> không đủ, bỏ field nếu không có nguồn khác."},
    {"name": "ChuHoSo_GioiTinh", "desc": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — mục 'Giới tính' trên CCCD, danh xưng Ông/Bà gắn với chính người đó, vai chồng (Nam)/vợ (Nữ). Không suy từ tên."},
    {"name": "ChuHoSo_SoDinhDanh", "desc": "Số CCCD/định danh của CHỦ HỒ SƠ, chỉ chữ số (bỏ dấu cách, dấu chấm). Nguồn: CCCD, Đơn ('CCCD số'), Giấy chứng nhận, trích lục bản đồ, tờ khai thuế '[07] Số định danh cá nhân' — dòng của đúng người."},
    {"name": "ChuHoSo_NgayCap", "desc": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy, CÙNG số với ChuHoSo_SoDinhDanh: Đơn ('Ngày cấp: …' ngay sau số CCCD), mặt sau CCCD. KHÔNG lấy ngày cấp Giấy chứng nhận, ngày ký đơn."},
    {"name": "ChuHoSo_NoiCap", "desc": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp (vd 'Cục Cảnh sát QLHC về TTXH', 'Bộ Công an'). KHÔNG lấy cơ quan cấp Giấy chứng nhận."},
    {"name": "ChuHoSo_NoiCuTru", "desc": "NƠI CƯ TRÚ hiện tại của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: mục 'Địa chỉ/trụ sở chính' của Đơn đề nghị, 'Địa chỉ' mục I Đơn đăng ký biến động, '[08] Địa chỉ cư trú' tờ khai thuế; CCCD (thường in địa danh CŨ) chỉ dùng khi không có nguồn trên. Giữ tổ/thôn/số nhà trong chiTietDuoiXa. KHÔNG lấy địa điểm thửa đất."},
    {"name": "ChuHoSo_DienThoai", "desc": "Số điện thoại liên hệ của CHỦ HỒ SƠ, chỉ chữ số: Đơn mục 'Thông tin liên hệ (điện thoại …)', 'Điện thoại liên hệ', tờ khai thuế '[10] Điện thoại'."},
    {"name": "ChuHoSo_Email", "desc": "Email của CHỦ HỒ SƠ nếu giấy tờ có ghi địa chỉ email thật; 'Không', để trống -> bỏ field."},
    {"name": "NguoiNop_HoTen", "desc": "Họ tên BÊN ĐƯỢC ỦY QUYỀN ('NGƯỜI ĐƯỢC ỦY QUYỀN', 'Bên B', 'tôi ủy quyền cho: Ông/Bà …'), CHỈ khi hồ sơ có giấy/văn bản ủy quyền cho cá nhân. Không có ủy quyền thì BỎ field."},
    {"name": "NguoiNop_NgaySinh", "desc": "Ngày sinh đầy đủ của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy (giấy ủy quyền, lời chứng thực, CCCD). Chỉ có năm thì bỏ field."},
    {"name": "NguoiNop_GioiTinh", "desc": "Giới tính BÊN ĐƯỢC ỦY QUYỀN: Nam/Nữ theo danh xưng Ông/Bà gắn với chính người đó hoặc CCCD."},
    {"name": "NguoiNop_SoDinhDanh", "desc": "Số CCCD/căn cước của BÊN ĐƯỢC ỦY QUYỀN, chỉ chữ số."},
    {"name": "NguoiNop_NgayCap", "desc": "Ngày cấp căn cước của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy, cùng số với NguoiNop_SoDinhDanh."},
    {"name": "NguoiNop_NoiCap", "desc": "Nơi cấp căn cước của BÊN ĐƯỢC ỦY QUYỀN ('Nơi cấp', 'do … cấp')."},
    {"name": "NguoiNop_NoiCuTru", "desc": "NƠI CƯ TRÚ của BÊN ĐƯỢC ỦY QUYỀN, object {quocGia,tinh,xa,chiTietDuoiXa}: 'Thường trú tại'/'Địa chỉ' ở mục bên được ủy quyền, rồi CCCD của người đó."},
    {"name": "NguoiNop_DienThoai", "desc": "Số điện thoại của chính BÊN ĐƯỢC ỦY QUYỀN nếu giấy tờ ghi; không lấy số của bên ủy quyền."},
    {"name": "NguoiNop_Email", "desc": "Email của BÊN ĐƯỢC ỦY QUYỀN nếu có; không tự tạo."},
    {"name": "VoChong_HoTen", "desc": "Họ tên VỢ/CHỒNG cùng đứng tên với chủ hồ sơ ('và vợ Bà …' trên Đơn đăng ký biến động, 'Và vợ: Bà …' trên Giấy chứng nhận, người thứ 2 ở bảng '[14] Thông tin người sử dụng đất' của tờ khai thuế). Không có thì bỏ field."},
    {"name": "VoChong_SoDinhDanh", "desc": "Số CCCD/căn cước của VỢ/CHỒNG, chỉ chữ số (Giấy chứng nhận 'CC:', Đơn 'CC số', thẻ căn cước của người đó)."},
    {
        "name": "Don_NoiDungDeNghi",
        "desc": "Nội dung yêu cầu, chép NGUYÊN VĂN: ưu tiên mục 'II. Nội dung biến động' của Đơn đăng ký biến động (vd "
        "'Chuyển mục đích sử dụng đất tại thửa đất số 12, tờ bản đồ số 5, diện tích: 40 m2 đất trồng cây lâu năm "
        "sang đất ở tại đô thị'); không có thì mục 'Nội dung đề nghị …'/'Diện tích và mục đích sử dụng đất đề nghị "
        "chuyển' của Đơn đề nghị, kèm số thửa, số tờ nếu Đơn có. KHÔNG lấy diện tích hiện trạng, KHÔNG thay bằng tên "
        "thủ tục, bỏ dấu chấm chấm trống.",
    },
    {"name": "ThuaDat_SoThua", "desc": "Số thửa đất: 'Thửa đất số' trên Giấy chứng nhận, rồi trích lục bản đồ, Đơn, tờ khai thuế. Chỉ số, vd '12'."},
    {"name": "ThuaDat_SoTo", "desc": "Số tờ bản đồ: 'tờ bản đồ số' trên Giấy chứng nhận, rồi trích lục bản đồ, Đơn, tờ khai thuế. Chỉ số, vd '5'."},
    {"name": "ThuaDat_DiaChi", "desc": "ĐỊA CHỈ THỬA ĐẤT, object {quocGia,tinh,xa,chiTietDuoiXa}: mục 'Địa chỉ' thửa đất trên Giấy chứng nhận, 'Địa điểm thửa đất' trên Đơn, '[16] Địa chỉ thửa đất' tờ khai thuế. KHÔNG phải nơi cư trú (dù hay trùng)."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru", "ThuaDat_DiaChi"):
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
    # Phần III — thông tin hồ sơ
    "data[noidungyeucaugiaiquyet]": "dom-input",
    # Phần IV — eform: "Thông tin vợ(chồng)", địa chỉ + số tờ, số thửa
    "data[test1]": "dom-input",
    "data[test2]": "dom-input",
    "data[diaChiThuaDat]": "dom-input",
    "data[test4]": "dom-input",
    "data[test5]": "dom-input",
}
