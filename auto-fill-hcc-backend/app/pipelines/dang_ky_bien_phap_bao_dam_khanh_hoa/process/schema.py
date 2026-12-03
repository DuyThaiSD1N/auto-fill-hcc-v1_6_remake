"""Facts nguồn cho "Khánh Hòa - Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất" (1.011441).

Form Form.io bước 1 CÙNG TEMPLATE ba khối (người nộp / chủ hồ sơ / thửa đất) với các thủ tục đất đai Khánh Hòa (file
Mapping_DangKyBienPhapBaoDam_QSDD_DVC_KhanhHoa, sheet "Cá nhân" trùng khít tập data[...]) nên dùng chung
UI_COMP_BY_NAME; bộ facts chép từ đăng ký tài sản Khánh Hòa (1.013995) rồi viết lại mô tả theo hồ sơ đăng ký thế chấp:
chủ hồ sơ = bên bảo đảm đứng đầu Phiếu yêu cầu Mẫu 01a, người thứ hai của bên bảo đảm (form không có khối vợ/chồng) chỉ
vào nội dung yêu cầu; thêm Giấy chứng nhận, hợp đồng thế chấp, bên nhận bảo đảm để ghép nội dung yêu cầu.

Nguồn theo thứ tự ưu tiên của file mapping: CCCD → Phiếu yêu cầu 01a → hợp đồng thế chấp → lời chứng công chứng → biên bản
xác định giá trị tài sản bảo đảm → Giấy chứng nhận. Bẫy chính: trụ sở ngân hàng cũng ghi "Thửa đất số …, Tờ bản đồ số …";
số điện thoại ngân hàng (mục 4.3); Phiếu / hợp đồng chỉ ghi năm sinh (ngày sinh đủ ở lời chứng); địa chỉ thửa ghi địa danh
cũ kèm "(Nay là …)".
"""

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.schema import UI_COMP_BY_NAME  # noqa: F401

FIELDS: list[dict] = [
    {
        "name": "ChuHoSo_LoaiChuThe",
        "desc": '"Tổ chức" nếu bên bảo đảm đứng đầu là công ty/doanh nghiệp/HTX/cơ quan; "Cá nhân" nếu là người (kể cả vợ '
        "chồng cùng là bên bảo đảm). Ngân hàng là bên NHẬN bảo đảm, không xét ở đây.",
    },
    {
        "name": "ChuHoSo_HoTen",
        "desc": "Họ tên CHỦ HỒ SƠ = BÊN BẢO ĐẢM (bên thế chấp) đứng ĐẦU: người thứ nhất mục '3. Bên bảo đảm' của Phiếu yêu "
        "cầu Mẫu 01a, 'BÊN THẾ CHẤP (BÊN B)' hợp đồng, 'Ông …' trong lời chứng, mục 1 Giấy chứng nhận. Nguồn: CCCD của đúng "
        "người -> Phiếu -> hợp đồng -> lời chứng -> biên bản định giá -> Giấy chứng nhận. Chỉ HỌ TÊN (bỏ 'Ông/Bà'), giữ "
        "chữ IN HOA nếu giấy in hoa, GIỮ NGUYÊN DẤU. KHÔNG lấy ngân hàng, giám đốc ký hợp đồng, công chứng viên, người tiếp "
        "nhận hồ sơ, cán bộ ký Giấy chứng nhận.",
    },
    {
        "name": "ChuHoSo_NgaySinh",
        "desc": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: thẻ CCCD của đúng người -> lời chứng công chứng ('Sinh ngày: "
        "10/03/1985' cạnh tên người đó). Phiếu / hợp đồng / biên bản chỉ ghi 'Năm sinh' -> không đủ, không bịa 01/01.",
    },
    {
        "name": "ChuHoSo_SoDinhDanh",
        "desc": "Số CCCD/căn cước 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD -> Phiếu mục 3 ('Căn cước công dân số') -> hợp đồng "
        "('Căn cước số') -> lời chứng ('CC số: 0240 8500 1234' -> '024085001234') -> 'CCCD:' cạnh tên ở Giấy chứng nhận.",
    },
    {
        "name": "ChuHoSo_NgayCap",
        "desc": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy: thẻ CCCD (mặt sau) -> lời chứng ('CC số … cấp ngày 01/03/2025'). "
        "KHÔNG lấy ngày cấp Giấy chứng nhận, ngày ký hợp đồng, ngày cấp giấy đăng ký kinh doanh của ngân hàng.",
    },
    {
        "name": "ChuHoSo_NoiCap",
        "desc": "Cơ quan cấp CCCD của CHỦ HỒ SƠ: thẻ CCCD -> Phiếu mục 3 ('Cơ quan cấp Bộ Công an') -> hợp đồng / biên bản "
        "('do Bộ Công an cấp'). Đi CÙNG đúng số CCCD của người này.",
    },
    {
        "name": "ChuHoSo_DiaChi",
        "desc": "Nơi THƯỜNG TRÚ hiện tại của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}, địa danh HIỆN HÀNH ('thành phố "
        "Bắc Ninh' trên giấy là tỉnh Bắc Ninh): CCCD -> Phiếu mục 1 / mục 3 ('Địa chỉ để cơ quan đăng ký liên hệ') -> hợp đồng "
        "('Nơi thường trú') -> lời chứng ('Cùng thường trú') -> biên bản. KHÔNG lấy địa chỉ thửa đất, địa chỉ ngân hàng, văn "
        "phòng công chứng.",
    },
    {
        "name": "ChuHoSo_DienThoai",
        "desc": "Số điện thoại của bên bảo đảm, chỉ chữ số: Phiếu mục 1 / mục 3 ('Số điện thoại') -> hợp đồng Bên B -> biên "
        "bản. Bỏ dấu chấm cuối câu. KHÔNG lấy số điện thoại ngân hàng (Phiếu mục 4.3, 'Điện thoại' của Bên A).",
    },
    {"name": "ChuHoSo_Email", "desc": "Email của CHỦ HỒ SƠ nếu giấy ghi. Trống thì bỏ."},
    {
        "name": "VoChong_HoTen",
        "desc": "Họ tên người THỨ HAI của bên bảo đảm ('Và vợ: Bà …' Giấy chứng nhận, người thứ hai mục 3 Phiếu, Bên B hợp "
        "đồng). Chép theo CCCD / Phiếu (giữ chữ IN HOA), bỏ 'Ông/Bà'. Bên bảo đảm chỉ một người thì bỏ field.",
    },
    {"name": "VoChong_SoDinhDanh", "desc": "Số CCCD 12 số của người ở VoChong_HoTen, chỉ chữ số."},
    {
        "name": "NguoiNop_HoTen",
        "desc": "Họ tên NGƯỜI NỘP. CHỈ khi hồ sơ có giấy ủy quyền / văn bản đại diện cho một CÁ NHÂN làm thủ tục: họ tên BÊN "
        "ĐƯỢC ỦY QUYỀN in trên văn bản đó. Không có thì chép y hệt ChuHoSo_HoTen (người thứ hai của bên bảo đảm, giám đốc "
        "ngân hàng KHÔNG phải người nộp).",
    },
    {"name": "NguoiNop_NgaySinh", "desc": "Ngày sinh đầy đủ của NGƯỜI NỘP, dd/mm/yyyy. Tự nộp thì giống chủ hồ sơ."},
    {"name": "NguoiNop_SoDinhDanh", "desc": "Số CCCD/định danh của NGƯỜI NỘP, chỉ chữ số."},
    {"name": "NguoiNop_NgayCap", "desc": "Ngày cấp CCCD của NGƯỜI NỘP, dd/mm/yyyy."},
    {"name": "NguoiNop_NoiCap", "desc": "Cơ quan cấp CCCD của NGƯỜI NỘP, đi cùng đúng số và ngày cấp."},
    {
        "name": "NguoiNop_DiaChi",
        "desc": "Nơi THƯỜNG TRÚ của NGƯỜI NỘP, object {quocGia,tinh,xa,chiTietDuoiXa}. Tự nộp thì chép nguyên ChuHoSo_DiaChi.",
    },
    {
        "name": "NguoiNop_DienThoai",
        "desc": "Số điện thoại của chính NGƯỜI NỘP, chỉ chữ số. Có ủy quyền: không lấy số của chủ hồ sơ, của ngân hàng.",
    },
    {"name": "NguoiNop_Email", "desc": "Email của chính NGƯỜI NỘP nếu có."},
    {
        "name": "ThuaDat_DiaChi",
        "desc": "ĐỊA CHỈ THỬA ĐẤT của tài sản bảo đảm theo địa danh HIỆN HÀNH, object {quocGia,tinh,xa,chiTietDuoiXa}: phần "
        "'(Nay là …)' sau địa chỉ thửa ở Phiếu mục 5.1 '(ii) Địa chỉ thửa đất' / hợp đồng Điều 1 / biên bản định giá ('Nay "
        "là thôn Bắc, xã Tân Yên, thành phố Bắc Ninh' -> tinh='Bắc Ninh', xa='Xã Tân Yên', chiTietDuoiXa='thôn Lăng "
        "Cao'). Không có phần 'Nay là' thì lấy địa chỉ thửa trên Phiếu / Giấy chứng nhận đổi sang xã, tỉnh hiện hành. KHÔNG "
        "lấy nơi cư trú của người, địa chỉ trụ sở ngân hàng.",
    },
    {
        "name": "ThuaDat_DiaChiDayDu",
        "desc": "Địa chỉ thửa đất của tài sản bảo đảm dạng chữ, chép NGUYÊN VĂN Phiếu mục 5.1 '(ii) Địa chỉ thửa đất' (rồi hợp "
        "đồng Điều 1, biên bản định giá, Giấy chứng nhận 'e. Địa chỉ'), GIỮ CẢ phần trong ngoặc '(Nay là …)' trên một dòng, "
        "vd 'Thôn Nam, xã An Hà, huyện Tân Yên, tỉnh Bắc Giang (Nay là thôn Bắc, xã Tân Yên, thành phố Bắc Ninh)'.",
    },
    {
        "name": "ThuaDat_SoThua",
        "desc": "Số thửa của TÀI SẢN BẢO ĐẢM: Giấy chứng nhận 'a. Thửa đất số', Phiếu mục 5.1 '(i) Thửa đất số', hợp đồng "
        "Điều 1, biên bản định giá. Chỉ lấy số. KHÔNG lấy số thửa trong địa chỉ trụ sở ngân hàng.",
    },
    {
        "name": "ThuaDat_SoTo",
        "desc": "Số tờ bản đồ của tài sản bảo đảm (Giấy chứng nhận, Phiếu mục 5.1, hợp đồng). Chỉ lấy số. KHÔNG lấy tờ bản đồ "
        "trụ sở ngân hàng.",
    },
    {"name": "GCN_SoPhatHanh", "desc": "Số phát hành (seri) Giấy chứng nhận của tài sản bảo đảm, vd 'AA 01234567'."},
    {"name": "GCN_SoVaoSo", "desc": "Số vào sổ cấp Giấy chứng nhận nguyên văn, vd 'CN 1234- SĐC: Q01-T01'."},
    {
        "name": "HopDong_So",
        "desc": "Số hợp đồng thế chấp / hợp đồng bảo đảm (Phiếu mục 2, đầu hợp đồng 'Số: …', lời chứng), vd '12AB/HĐTC'.",
    },
    {
        "name": "HopDong_Ngay",
        "desc": "Ngày ký / công chứng hợp đồng thế chấp, dd/mm/yyyy: lời chứng ('Số: 12AB/HĐTC ngày 27/11/2026', 'Hôm nay, "
        "ngày 27 tháng 11 năm 2026') -> đầu hợp đồng ('Hôm nay, ngày …'). Phiếu để trống ngày thì lấy nguồn khác.",
    },
    {
        "name": "BenNhanBaoDam",
        "desc": "BÊN NHẬN BẢO ĐẢM (ngân hàng) viết ĐẦY ĐỦ theo Phiếu mục 4.1 / hợp đồng 'BÊN NHẬN THẾ CHẤP', viết thường trừ "
        "chữ đầu các từ riêng, nối chi nhánh và phòng giao dịch bằng ' - ', vd 'Ngân hàng Nông nghiệp và Phát triển Nông "
        "thôn Việt Nam (Agribank) Chi nhánh Bắc Giang - Phòng giao dịch Mẫu'. Không ghi họ tên giám đốc.",
    },
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "HopDong_Ngay"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_DiaChi", "NguoiNop_DiaChi", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
