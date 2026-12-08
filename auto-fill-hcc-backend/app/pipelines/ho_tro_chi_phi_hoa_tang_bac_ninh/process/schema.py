"""Schema nguồn cho đơn hỗ trợ chi phí hỏa táng và khối người ủy quyền (chủ hồ sơ)."""

FIELDS: list[dict] = [
    {"name": "Don_KinhGui", "desc": "Cơ quan ở dòng Kính gửi của Đơn đề nghị hỗ trợ kinh phí hỏa táng."},
    {"name": "NguoiChet_HoTen", "desc": "Họ tên NGƯỜI CHẾT tại mục I của Đơn; không lấy người làm đơn/người được ủy quyền."},
    {"name": "NguoiChet_NgaySinh", "desc": "Ngày sinh người chết, dd/mm/yyyy."},
    {"name": "NguoiChet_GioiTinh", "desc": "Giới tính người chết, chỉ trả Nam hoặc Nữ khi hồ sơ ghi rõ."},
    {"name": "NguoiChet_DanToc", "desc": "Dân tộc của người chết tại mục I."},
    {"name": "NguoiChet_SoDinhDanh", "desc": "Số CCCD/định danh của người chết, chỉ giữ chữ số."},
    {"name": "NguoiChet_NgayCap", "desc": "Ngày cấp CCCD của người chết, dd/mm/yyyy; không lấy ngày cấp trích lục khai tử."},
    {"name": "NguoiChet_NoiCap", "desc": "Nơi cấp CCCD của người chết."},
    {"name": "NguoiChet_DiaChiThuongTru", "desc": "Nguyên văn địa chỉ thường trú của người chết để điền vào một ô textarea; không rút gọn."},
    {"name": "NguoiChet_NgayChet", "desc": "Ngày chết theo giấy báo tử/trích lục khai tử, dd/mm/yyyy."},
    {"name": "KhaiTu_So", "desc": "Số giấy báo tử hoặc số trích lục khai tử của người chết; giữ nguyên toàn bộ mã và hậu tố như /TLKT nếu có."},
    {"name": "KhaiTu_CoQuanCap", "desc": "Cơ quan cấp giấy báo tử/trích lục khai tử."},
    {"name": "KhaiTu_NgayCap", "desc": "Ngày cấp giấy báo tử/trích lục khai tử, dd/mm/yyyy; không lấy ngày đăng ký khai tử nếu khác."},
    {"name": "HoaTang_ThoiGian", "desc": "Thời gian hỏa táng. Ưu tiên ngày hỏa táng / ngày đưa tang IN trên hợp đồng dịch vụ "
                                         "hỏa táng; không có hợp đồng thì theo Đơn. Viết dd/mm/yyyy, có giờ phút rõ thì "
                                         "'HH:mm dd/mm/yyyy'; không chép cụm giờ đọc dở (số giờ đứng trơ trước chữ 'ngày')."},
    {"name": "HoaTang_DiaDiem", "desc": "Tên và/hoặc địa chỉ cơ sở thực hiện hỏa táng. Hồ sơ có hợp đồng / hoá đơn dịch vụ hỏa "
                                        "táng thì lấy đúng tên in trên đó (dòng địa điểm hỏa táng hoặc tên đơn vị cung cấp "
                                        "dịch vụ): Đơn viết tay hay bị đọc sai tên riêng."},
    {"name": "NguoiDungRa_HoTen", "desc": "Họ tên CHỦ HỘ/NGƯỜI ĐẠI DIỆN đứng ra thực hiện hỏa táng ở mục II của Đơn (có CCCD cùng số thì theo chữ in trên CCCD); không lấy người chết."},
    {"name": "NguoiDungRa_NgaySinh", "desc": "Ngày sinh người đứng ra hỏa táng, dd/mm/yyyy."},
    {"name": "NguoiDungRa_SoDinhDanh", "desc": "Số CCCD/định danh của người đứng ra hỏa táng, chỉ giữ chữ số."},
    {"name": "NguoiDungRa_NgayCap", "desc": "Ngày cấp CCCD của người đứng ra hỏa táng, dd/mm/yyyy."},
    {"name": "NguoiDungRa_NoiCap", "desc": "Nơi cấp CCCD của người đứng ra hỏa táng."},
    {"name": "NguoiDungRa_DiaChiThuongTru", "desc": "Nguyên văn địa chỉ thường trú của người đứng ra hỏa táng để điền vào một ô textarea."},
    {"name": "NguoiDungRa_SoDienThoai", "desc": "Số điện thoại của người đứng ra hỏa táng."},
    {"name": "NguoiDungRa_SoTaiKhoan", "desc": "Số tài khoản nhận hỗ trợ của người đứng ra hỏa táng/người được chỉ định trong Đơn."},
    {"name": "NguoiDungRa_NganHang", "desc": "Tên ngân hàng mở tài khoản nhận hỗ trợ."},
    {"name": "NguoiDungRa_QuanHeVoiNguoiChet", "desc": "Quan hệ của người đứng ra hỏa táng với người chết, ví dụ con, con dâu; giữ theo hồ sơ."},
    {"name": "Don_CoQuanDeNghi", "desc": "Tên UBND xã/phường ở câu 'Trân trọng đề nghị ... hỗ trợ'."},
    {"name": "Don_NgayLap", "desc": "Ngày lập/ký Đơn đề nghị hỗ trợ kinh phí hỏa táng, dd/mm/yyyy."},
    {
        "name": "UyQuyen_CoBienBan",
        "desc": "Boolean true CHỈ khi hồ sơ có tài liệu độc lập mang tiêu đề/nội dung Biên bản hoặc Văn bản ủy quyền; không suy từ việc người làm đơn khác người chết.",
    },
    {"name": "NguoiUyQuyen_HoTen", "desc": "Họ tên BÊN ỦY QUYỀN (chủ hồ sơ) trong Biên bản/Văn bản ủy quyền; nhiều người cùng ủy quyền thì lấy người đứng đầu danh sách bên ủy quyền; không lấy bên được ủy quyền (người đi nộp thay)."},
    {"name": "NguoiUyQuyen_NgaySinh", "desc": "Ngày sinh bên ủy quyền, dd/mm/yyyy — chỉ khi giấy ghi rõ là ngày sinh của chính người này (dòng 'sinh ngày', cột ngày sinh, CCCD đúng người). Ngày cấp CCCD, ngày lập/ký biên bản hay ngày sinh của bên được ủy quyền không phải ngày sinh bên ủy quyền; không có thì bỏ trống."},
    {"name": "NguoiUyQuyen_GioiTinh", "desc": "Giới tính bên ủy quyền, chỉ Nam hoặc Nữ khi giấy tờ ghi rõ giới tính của chính người này; không suy từ họ tên, không có thì bỏ trống."},
    {"name": "NguoiUyQuyen_SoDinhDanh", "desc": "Số CCCD/định danh của bên ủy quyền, chỉ giữ chữ số."},
    {"name": "NguoiUyQuyen_NgayCap", "desc": "Ngày cấp CCCD của bên ủy quyền, dd/mm/yyyy."},
    {"name": "NguoiUyQuyen_NoiCap", "desc": "Nơi cấp CCCD của bên ủy quyền theo cột/dòng nơi cấp của Biên bản ủy quyền (ghi tắt 'QLHC về TTXH' là Cục Cảnh sát QLHC về TTXH); không có thì theo CCCD đúng người. Cơ quan CHỨNG THỰC bản sao (Trung tâm Phục vụ hành chính công, UBND xã/phường ký 'chứng thực bản sao') không phải nơi cấp."},
    {
        "name": "NguoiUyQuyen_ThuongTru",
        "desc": "Địa chỉ của bên ủy quyền, object {quocGia,tinh,xa,chiTietDuoiXa}; ưu tiên Biên bản ủy quyền rồi CCCD đúng người.",
    },
    {"name": "NguoiUyQuyen_DiaChiThuongTru", "desc": "Chuỗi địa chỉ đầy đủ của bên ủy quyền để điền một ô textarea: nơi cư trú ghi "
                                                     "trong Biên bản ủy quyền (KHÔNG thay bằng nơi thường trú in trên CCCD — thẻ có thể cũ); biên bản chỉ ghi thôn/tổ dân phố thì nối thêm "
                                                     "xã/phường, tỉnh theo CCCD cùng số (không có thì theo nơi lập biên bản)."},
    {"name": "NguoiUyQuyen_NoiCuTruBienBan", "desc": "Chép NGUYÊN VĂN ô 'Nơi cư trú' của dòng bên ủy quyền (người đứng đầu) "
                                                     "trong Biên bản ủy quyền, vd 'TDP Phúc Sơn'; không thêm bớt, không lấy từ "
                                                     "CCCD; biên bản không ghi thì bỏ trống."},
    {"name": "NguoiUyQuyen_QuanHeVoiNguoiChet", "desc": "Mối quan hệ của bên ủy quyền với người chết ghi trong Biên bản ủy quyền "
                                                        "(vd Con gái, Con trai, Vợ); không có thì bỏ trống."},
    {"name": "NguoiUyQuyen_Email", "desc": "Email của bên ủy quyền nếu hồ sơ ghi rõ; không tự tạo."},
    {"name": "NguoiUyQuyen_SoDienThoai", "desc": "Số điện thoại của bên ủy quyền nếu hồ sơ ghi rõ cạnh chính người này; số của bên được ủy quyền hay cơ sở dịch vụ không phải của bên ủy quyền, không có thì bỏ trống."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in (
    "NguoiChet_NgaySinh",
    "NguoiChet_NgayCap",
    "NguoiChet_NgayChet",
    "KhaiTu_NgayCap",
    "NguoiDungRa_NgaySinh",
    "NguoiDungRa_NgayCap",
    "Don_NgayLap",
    "NguoiUyQuyen_NgaySinh",
    "NguoiUyQuyen_NgayCap",
):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
COMPACT_COMP_BY_NAME["NguoiUyQuyen_ThuongTru"] = "x-select-area"
