"""Schema nguồn lượt khối "Thông tin trong trường hợp được ủy quyền" (doiTuongKhac*) của 1.115148 Bắc Ninh.

Thủ tục chỉ đính kèm; khối ủy quyền = CHỦ HỒ SƠ = người sử dụng đất đứng mục I "THÔNG TIN NGƯỜI SỬ DỤNG ĐẤT (NGƯỜI ĐỀ
NGHỊ)" của Văn bản đề nghị tính / tính lại tiền sử dụng đất (bên A của Giấy ủy quyền nếu có). Tên field nguồn trùng bộ
ChuHoSo_* của 1.115460 / 1.115443 → dùng chung ``enrich_authorized`` / ``authorized_subject``.
"""

FIELDS: list[dict] = [
    {"name": "ChuHoSo_HoTen",
     "desc": 'Họ tên CHỦ HỒ SƠ = người đề nghị ở mục I.1 "Họ và tên" của Văn bản đề nghị; có Giấy ủy quyền thì là BÊN ỦY '
             'QUYỀN (bên A). Chỉ họ tên, không kèm Ông/Bà. TUYỆT ĐỐI KHÔNG lấy bên ĐƯỢC ủy quyền (bên B).'},
    {"name": "ChuHoSo_GioiTinh", "desc": '"Nam"/"Nữ" của chủ hồ sơ, CHỈ khi giấy tờ ghi rõ (mục I.1 "Giới tính", CCCD, '
             'giấy ủy quyền). Không rõ → bỏ.'},
    {"name": "ChuHoSo_SoDinhDanh", "desc": "Số định danh cá nhân / CCCD của chủ hồ sơ (mục I.3), chỉ chữ số."},
    {"name": "ChuHoSo_NgaySinh", "desc": "Ngày sinh chủ hồ sơ (mục I.2 hoặc CCCD), dd/mm/yyyy. Chỉ có năm → bỏ."},
    {"name": "ChuHoSo_NgayCap", "desc": "Ngày cấp CCCD của chủ hồ sơ (mục I.3 \"Ngày cấp\" hoặc mặt sau CCCD), "
        "dd/mm/yyyy. Bỏ nếu không có."},
    {"name": "ChuHoSo_NoiCap",
     "desc": 'Nơi cấp CCCD của chủ hồ sơ ("Cục Cảnh sát QLHC về TTXH" → "Cục Cảnh sát quản lý hành chính về trật tự xã '
             'hội"; thẻ căn cước mới "BỘ CÔNG AN" → "Bộ Công an"). Bỏ nếu không có.'},
    {"name": "ChuHoSo_ThuongTru",
     "desc": "Địa chỉ của chủ hồ sơ (mục I.6 'Địa chỉ liên hệ', không có thì I.5 'Nơi thường trú'), object "
             "{quocGia,tinh,xa,chiTietDuoiXa} theo TÊN HÀNH CHÍNH HIỆN HÀNH: tinh=tỉnh/thành, xa=phường/xã, "
             "chiTietDuoiXa=thôn/tổ dân phố/số nhà. Giấy tờ ghi địa giới cũ kèm 'nay thuộc/nay là …' thì lấy phần 'nay'."},
    {"name": "ChuHoSo_DienThoai", "desc": "SĐT chủ hồ sơ (mục I.7 'Điện thoại'). Chỉ chữ số."},
    {"name": "ChuHoSo_Email", "desc": "Email chủ hồ sơ (mục I.7 'Email') nếu ghi rõ; trống → bỏ."},
]
ALLOWED = {f["name"] for f in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
COMPACT_COMP_BY_NAME["ChuHoSo_ThuongTru"] = "x-select-area"
