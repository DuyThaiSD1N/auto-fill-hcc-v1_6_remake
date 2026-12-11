"""Compact schema cho "Giải quyết chế độ mai táng phí đối với thanh niên xung phong thời kỳ chống Pháp" (2.002308) — cổng
Bộ Nội vụ (Form.io).

Hồ sơ hai trường hợp, mỗi hồ sơ chỉ MỘT bản khai:
- TH a: Bản khai Mẫu số 03 Thông tư 21/2026/TT-BNV (thanh niên xung phong ĐANG hưởng BHYT theo QĐ 170/2008/QĐ-TTg, có
  dòng "Số thẻ bảo hiểm y tế") + bản sao trích lục khai tử / giấy chứng tử.
- TH b: Bản khai Mẫu số 04 (KHÔNG hưởng BHYT, có đơn vị TNXP + giấy tờ công nhận) + bản sao giấy tờ xác nhận là thanh niên
  xung phong (giấy chứng nhận của Tỉnh đoàn Mẫu 05, thẻ đội viên…) + bản sao trích lục khai tử.
Có thể kèm CCCD người nhận trợ cấp, giấy tiếp nhận hồ sơ và hẹn trả kết quả (phát sinh sau khi nộp, chỉ để đối chiếu).

Ba người:
- ChuHoSo_* : CÁ NHÂN NHẬN TRỢ CẤP MAI TÁNG (còn sống) = chủ hồ sơ = khối "Thông tin cá nhân/tổ chức nhận trợ cấp".
- TNXP_*    : THANH NIÊN XUNG PHONG ĐÃ CHẾT.
- NguoiNop_*: người nộp = tài khoản đăng nhập, chỉ khi khác chủ hồ sơ và có CCCD khớp tài khoản.
"""

_AREA = ("object {quocGia,tinh,huyen,xa,chiTietDuoiXa}; huyen = quận/huyện CŨ nếu giấy có ghi (để đổi sang xã mới), "
         "chiTietDuoiXa = số nhà / thôn / xóm / tổ")

FIELDS: list[dict] = [
    {"name": "MauBanKhai", "desc": "Mẫu bản khai trong hồ sơ: \"03\" (Mẫu số 03 — có dòng \"Số thẻ bảo hiểm y tế\", TNXP "
        "đang hưởng BHYT theo QĐ 170) hoặc \"04\" (Mẫu số 04 — có đơn vị thanh niên xung phong và giấy tờ công nhận, "
        "không có BHYT). Đọc số mẫu in ở đầu bản khai."},

    # --- Cá nhân nhận trợ cấp mai táng (chủ hồ sơ) ---
    {"name": "ChuHoSo_HoTen", "desc": "Họ tên cá nhân nhận trợ cấp mai táng (dòng \"Họ tên cá nhân (hoặc tên tổ chức) nhận "
        "trợ cấp mai táng\" của bản khai; đối chiếu CCCD đúng người). KHÔNG lấy thanh niên xung phong đã chết, KHÔNG lấy "
        "cán bộ ký xác nhận / cán bộ tiếp nhận."},
    {"name": "ChuHoSo_NgaySinh", "desc": "Ngày sinh người nhận trợ cấp, dd/mm/yyyy. Ưu tiên CCCD đúng người, rồi bản khai."},
    {"name": "ChuHoSo_GioiTinh", "desc": 'Giới tính người nhận trợ cấp: "Nam" hoặc "Nữ" (CCCD; giấy tiếp nhận ghi "Ông" → '
        '"Nam", "Bà" → "Nữ").'},
    {"name": "ChuHoSo_SoDinhDanh", "desc": "Số định danh cá nhân người nhận trợ cấp (CCCD, bản khai), chỉ chữ số — bản "
        "khai in từng chữ số trong ô riêng, ghép lại đủ 12 số."},
    {"name": "ChuHoSo_NgayCap", "desc": "Ngày cấp CCCD người nhận trợ cấp, dd/mm/yyyy (mặt sau CCCD đúng người)."},
    {"name": "ChuHoSo_NoiCap", "desc": "Nơi cấp CCCD người nhận trợ cấp (chức danh / cơ quan ký mặt sau CCCD). \"Cục trưởng "
        "Cục Cảnh sát QLHC về TTXH\" → \"Cục Cảnh sát quản lý hành chính về trật tự xã hội\"."},
    {"name": "ChuHoSo_NoiThuongTru", "desc": f"Nơi cư trú / thường trú người nhận trợ cấp: CCCD đúng người; không có CCCD "
        f"thì dòng \"Địa chỉ\" của giấy tiếp nhận hồ sơ NẾU giấy đó tiếp nhận hồ sơ của chính người này, {_AREA}. KHÔNG "
        "lấy nơi cư trú của thanh niên xung phong đã chết."},
    {"name": "ChuHoSo_DienThoai", "desc": "Số điện thoại người nhận trợ cấp (giấy tiếp nhận hồ sơ của chính người này, "
        "hoặc ghi trên bản khai), chỉ chữ số."},
    {"name": "ChuHoSo_QuanHe", "desc": "Quan hệ với thanh niên xung phong, NGẮN GỌN (vd \"Con đẻ\", \"Vợ\", \"Cháu nội\"): "
        "dòng \"Quan hệ với thanh niên xung phong\" của bản khai, rồi \"Quan hệ với người chết\" trên trích lục khai tử. "
        "Bỏ phần giải thích trong ngoặc."},
    {"name": "ToChucNhan_Ten", "desc": "Tên TỔ CHỨC nhận trợ cấp — CHỈ khi dòng người nhận trợ cấp của bản khai ghi một tổ "
        "chức (UBND, hội, cơ quan…), không phải cá nhân."},

    # --- Người nộp thay ---
    {"name": "NguoiNop_HoTen", "desc": "Họ tên người nộp — CHỈ trả theo nguoi_nop_context (thẻ CCCD khớp tài khoản)."},
    {"name": "NguoiNop_SoDinhDanh", "desc": "Số CCCD người nộp, từ đúng thẻ khớp tài khoản."},
    {"name": "NguoiNop_NgaySinh", "desc": "Ngày sinh người nộp, dd/mm/yyyy, từ đúng thẻ khớp tài khoản."},
    {"name": "NguoiNop_GioiTinh", "desc": 'Giới tính người nộp "Nam"/"Nữ", từ đúng thẻ khớp tài khoản.'},
    {"name": "NguoiNop_NgayCap", "desc": "Ngày cấp CCCD người nộp, dd/mm/yyyy."},
    {"name": "NguoiNop_NoiCap", "desc": "Nơi cấp CCCD người nộp."},
    {"name": "NguoiNop_NoiCuTru", "desc": f"Nơi thường trú người nộp trên thẻ khớp tài khoản, {_AREA}."},

    # --- Thanh niên xung phong đã chết ---
    {"name": "TNXP_HoTen", "desc": "Họ và tên thanh niên xung phong đã chết (trích lục khai tử \"Họ, chữ đệm, tên\" → dòng "
        "\"Họ và tên thanh niên xung phong\" bản khai → giấy chứng nhận TNXP \"Ông (bà)\")."},
    {"name": "TNXP_NgaySinh", "desc": "Ngày sinh thanh niên xung phong, dd/mm/yyyy (trích lục → bản khai → giấy chứng nhận)."},
    {"name": "TNXP_SoDinhDanh", "desc": "Số định danh cá nhân / CMND của thanh niên xung phong (trích lục, bản khai), chỉ "
        "chữ số — bản khai in từng chữ số trong ô riêng, ghép lại."},
    {"name": "TNXP_NgayCapGiayTo", "desc": "Ngày cấp CCCD / CMND của thanh niên xung phong, dd/mm/yyyy — CHỈ khi hồ sơ có "
        "thẻ / dòng giấy tờ tùy thân ghi ngày cấp của chính người này."},
    {"name": "TNXP_NoiCapGiayTo", "desc": "Nơi cấp CCCD / CMND của thanh niên xung phong — CHỈ khi giấy ghi rõ."},
    {"name": "TNXP_NgayChet", "desc": "Ngày chết, dd/mm/yyyy — ưu tiên \"Đã chết vào lúc … ngày … tháng … năm\" trên trích "
        "lục khai tử, rồi dòng \"Chết ngày … tháng … năm\" của bản khai."},
    {"name": "TNXP_SoGiayChungTu", "desc": "Số của trích lục khai tử / giấy chứng tử (góc trái trích lục, hoặc \"Theo Giấy "
        "chứng tử số\" của bản khai), vd \"215/TLKT\". KHÔNG phải số chứng thực bản sao, KHÔNG phải quyển số."},
    {"name": "TNXP_NgayCapGiayChungTu", "desc": "Ngày cấp trích lục / giấy chứng tử (ngày đăng ký / ngày ký trích lục, hoặc "
        "\"Theo Giấy chứng tử số …, ngày … tháng … năm\" của bản khai), dd/mm/yyyy. KHÔNG lấy ngày chứng thực bản sao, "
        "KHÔNG lấy ngày chết."},
    {"name": "TNXP_NoiCapGiayChungTu", "desc": "Ủy ban nhân dân cấp xã cấp giấy chứng tử / trích lục, viết đầy đủ (vd "
        "\"Ủy ban nhân dân xã X, tỉnh Y\"): tên cơ quan góc trái trích lục, hoặc \"của Ủy ban nhân dân cấp xã: …\" của "
        "bản khai (thêm \"Ủy ban nhân dân xã\" / \"phường\" trước tên nếu bản khai chỉ ghi tên)."},
    {"name": "TNXP_SoTheBHYT", "desc": "Số thẻ bảo hiểm y tế của thanh niên xung phong — CHỈ Mẫu số 03 (dòng \"Số thẻ bảo "
        "hiểm y tế\"), viết liền không dấu cách (vd \"CK2190000000001\")."},
    {"name": "TNXP_TinhCapBHYT", "desc": "Tỉnh / thành phố của Bảo hiểm y tế cấp thẻ (\"do Giám đốc Bảo hiểm y tế tỉnh … "
        "cấp\") — CHỈ Mẫu số 03, chỉ tên tỉnh (vd \"Tỉnh Thái Nguyên\")."},
    {"name": "TNXP_NgayCapBHYT", "desc": "Ngày cấp thẻ BHYT (\"cấp ngày … tháng … năm\") — CHỈ Mẫu số 03, dd/mm/yyyy."},

    {"name": "HoSoDinhKem", "desc": "Danh sách thành phần hồ sơ THỰC CÓ, mỗi item {tenGiayTo, loaiBan}; tenGiayTo kèm số, "
        "ngày, cơ quan nếu đọc được (vd \"Trích lục khai tử số 10/TLKT ngày 05/02/2026 của UBND xã X\", \"Giấy chứng nhận "
        "là thanh niên xung phong hoàn thành nhiệm vụ … số …/GCN-TĐTN ngày … của Tỉnh đoàn …\"); bản chứng thực / photo "
        "ghi \"Bản sao\". Không liệt kê CCCD, không liệt kê giấy tiếp nhận hồ sơ và hẹn trả kết quả."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "TNXP_NgaySinh",
              "TNXP_NgayCapGiayTo", "TNXP_NgayChet", "TNXP_NgayCapGiayChungTu", "TNXP_NgayCapBHYT"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiThuongTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
COMPACT_COMP_BY_NAME["HoSoDinhKem"] = "x-array"

UI_COMP_BY_NAME: dict[str, str] = {
    # Phần I — người nộp. data[fullname] / [birthday] / [identityNumber] / [identityDate] trùng key khối người nhận trợ
    # cấp của eForm, data[province] trùng ô "Do BHYT Tỉnh/thành phố" → khối Người nộp luôn occurrence 0.
    "data[isOwnerDossierCheck]": "dom-checkbox",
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
    # Phần II — chủ hồ sơ = cá nhân nhận trợ cấp mai táng.
    "data[chonDoiTuong1]": "dom-select",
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
    "data[ownerNation]": "dom-select",
    "data[ghiChu]": "dom-input",
    # Phần III — thanh niên xung phong đã chết (ô riêng); "Do BHYT Tỉnh/thành phố" = data[province] occurrence 1.
    "data[HoTenTNXP]": "dom-input",
    "data[NgaySinhTNXP]": "dom-date",
    "data[LoaiGiayToTNXP]": "dom-select",
    "data[SoGiayToTNXP]": "dom-input",
    "data[NgayCapTNXP]": "dom-date",
    "data[NoiCapTNXP]": "dom-select",
    "data[NgayChetTNXP]": "dom-date",
    "data[gktSo]": "dom-input",
    "data[gktNgay]": "dom-date",
    "data[gktCoQuanCap]": "dom-input",
    "data[bhytSo]": "dom-input",
    "data[bhytNgayCap]": "dom-date",
    # Phần IV — cá nhân nhận trợ cấp (= chủ hồ sơ): fullname / birthday / identityNumber / identityDate occurrence 1.
    "data[LoaiGiayToNTC]": "dom-select",
    "data[identityAgency]": "dom-select",
    "data[QuanHe]": "dom-input",
}

# Datagrid "Hồ sơ kèm theo gồm" (FE tự bấm "Thêm dòng" theo chỉ số lớn nhất).
MAX_HO_SO_ROWS = 8
for _i in range(MAX_HO_SO_ROWS):
    UI_COMP_BY_NAME[f"data[hoSoDinhKem][{_i}][textField1]"] = "dom-input"
    UI_COMP_BY_NAME[f"data[hoSoDinhKem][{_i}][textField2]"] = "dom-input"
