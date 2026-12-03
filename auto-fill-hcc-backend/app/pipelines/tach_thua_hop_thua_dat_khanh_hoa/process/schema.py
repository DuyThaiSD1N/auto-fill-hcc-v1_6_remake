"""Facts nguồn cho "Khánh Hòa - Tách thửa hoặc hợp thửa đất" (1.012784).

Form Form.io bước 1 CÙNG TEMPLATE ba khối với các thủ tục đất đai Khánh Hòa (file
Mapping_TachThua_KhanhHoa, sheet "Mapping form DVC" trùng khít tập data[...]: fullname/phoneNumber/
birthday/email/identity*/province/village/address/noidungyeucaugiaiquyet, chonDoiTuong/owner*/province1/village1,
diaChiThuaDat/SoThuaDat/SoToBanDo/province2/nation2/village2) nên dùng chung UI_COMP_BY_NAME. Bộ facts người / thửa đất
lấy của đăng ký tài sản Khánh Hòa (1.013995), viết lại mô tả theo bộ hồ sơ tách thửa: Đơn đề nghị tách thửa đất, hợp thửa
đất (Mẫu số 21), Giấy chứng nhận đã cấp, Bản vẽ tách thửa đất (Mẫu số 22, bản Khánh Hòa có thể in "MẪU 5"), CCCD.

Nguồn theo thứ tự của file mapping: CCCD → Giấy chứng nhận → Đơn → Bản vẽ. Bẫy chính: Đơn có thể để trống diện tích thửa
gốc ("diện tích: m²"); Đơn mục I.1.a ghi họ tên + ngày sinh + số CCCD liền một dòng; Giấy chứng nhận có "ngày cấp" của
chính Giấy chứng nhận (không phải ngày cấp CCCD); Bản vẽ có số tờ / số thửa của thửa LIỀN KỀ ("Tờ 43", thửa 314, 316)
và số thửa tạm sau tách ("315-1"); nơi cư trú (Đơn mục I.1.c) khác phường với thửa đất.
"""

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.schema import UI_COMP_BY_NAME  # noqa: F401
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa.process.schema import FIELDS as _TAI_SAN_FIELDS

_DESC = {
    "ChuHoSo_LoaiChuThe": '"Tổ chức" nếu người sử dụng đất đứng Đơn là công ty/doanh nghiệp/HTX/cơ quan; "Cá nhân" nếu là '
    "người (danh xưng 'Ông'/'Bà' trên Giấy chứng nhận, Đơn ghi họ tên + ngày sinh + CCCD).",
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất đề nghị tách/hợp thửa: Đơn đề nghị tách thửa đất, hợp thửa đất "
    "(Mẫu số 21) mục 'I.1. Người sử dụng đất' – 'a) Tên' (chỉ phần HỌ TÊN, bỏ ngày sinh và 'CCCD …' viết liền phía sau), "
    "người viết đơn; mục 1 Giấy chứng nhận; 'Tên người sử dụng đất' mục II Bản vẽ tách thửa. Chép theo CCCD của đúng người "
    "nếu có (giữ chữ IN HOA như thẻ / Đơn), bỏ 'Ông', 'Bà', 'Hộ'. KHÔNG lấy người đo vẽ, người kiểm tra, giám đốc chi nhánh "
    "văn phòng đăng ký đất đai ký Giấy chứng nhận / duyệt Bản vẽ, tài khoản đang đăng nhập.",
    "ChuHoSo_NguoiCungSuDung": "Họ tên NGƯỜI THỨ HAI trở đi cùng đứng tên người sử dụng đất (Giấy chứng nhận 'và vợ/chồng "
    "…', Đơn mục I.1.a ghi hai người), nối bằng '; '. Một người thì bỏ field.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: thẻ CCCD ('Ngày sinh / Date of birth'), rồi Đơn mục "
    "I.1.a (ngày sinh viết ngay sau họ tên, vd 'LÊ VĂN BÌNH, 12/05/1975, CCCD …' → 12/05/1975). Giấy chứng nhận / Bản vẽ "
    "không ghi ngày sinh. Chỉ có năm sinh thì bỏ field, không bịa 01/01.",
    "ChuHoSo_SoDinhDanh": "Số CCCD 12 số của CHỦ HỒ SƠ, chỉ chữ số: thẻ CCCD → Đơn mục I.1.a 'CCCD …' → 'CCCD:' cạnh tên ở "
    "mục 1 Giấy chứng nhận → 'CCCD số' Bản vẽ. KHÔNG lấy số CMND cũ 9 số, số phát hành / số vào sổ Giấy chứng nhận.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy: CHỈ mặt sau thẻ CCCD ('Ngày, tháng, năm / Date, month, "
    "year'). TUYỆT ĐỐI không lấy ngày cấp Giấy chứng nhận ('ngày cấp GCN', 'Khánh Hòa, ngày … tháng …'), ngày làm Đơn, ngày "
    "duyệt Bản vẽ. Không có thẻ CCCD thì bỏ field.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ theo chức danh người ký mặt sau thẻ: 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH "
    "CHÍNH VỀ TRẬT TỰ XÃ HỘI' → 'Cục Cảnh sát quản lý hành chính về trật tự xã hội'; thẻ căn cước mới → 'Bộ Công an'. "
    "KHÔNG lấy cơ quan cấp Giấy chứng nhận (chi nhánh văn phòng đăng ký đất đai). Không có thẻ CCCD thì bỏ field.",
    "ChuHoSo_DiaChi": "NƠI CƯ TRÚ HIỆN TẠI của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}, địa danh HIỆN HÀNH: Đơn "
    "mục 'I.1.c) Địa chỉ' ('12 Lê Lợi, phường Nha Trang, tỉnh Khánh Hòa' → tinh='Khánh Hòa', xa='Phường Nha "
    "Trang', chiTietDuoiXa='12 Lê Lợi'), rồi 'Nơi thường trú' trên CCCD (bỏ cấp huyện), rồi 'Địa chỉ thường trú' "
    "Bản vẽ. KHÔNG lấy địa chỉ thửa đất (thường khác phường với nơi ở).",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ: Đơn mục 'I.1.d) Điện thoại liên hệ', chỉ chữ số. Để trống / dấu chấm "
    "thì bỏ field.",
    "ChuHoSo_Email": "Email ở Đơn mục I.1.d 'Hộp thư điện tử' nếu có địa chỉ thật; trống / dấu chấm thì bỏ field.",
    "NguoiNop_HoTen": "Họ tên NGƯỜI NỘP. Có văn bản ủy quyền cho CÁ NHÂN làm thủ tục: họ tên BÊN ĐƯỢC ỦY QUYỀN in trên văn bản "
    "đó. Không có ủy quyền thì chép y hệt ChuHoSo_HoTen (người cùng đứng tên KHÔNG phải người nộp).",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT GỐC, object {quocGia,tinh,xa,chiTietDuoiXa}, xa là phường/xã HIỆN HÀNH: Giấy chứng "
    "nhận mục '2. e. Địa chỉ' ('tổ dân phố 3, phường Nam Nha Trang, tỉnh Khánh Hòa' → tinh='Khánh Hòa', xa='Phường Nam Nha "
    "Trang', chiTietDuoiXa='tổ dân phố 3'), rồi Đơn mục 2.a 'địa chỉ thửa đất', Bản vẽ mục II.1 'Địa chỉ thửa đất'. KHÔNG "
    "lấy nơi cư trú của người.",
    "ThuaDat_DiaChiDayDu": "Địa chỉ thửa đất gốc dạng chữ một dòng, chép NGUYÊN VĂN Giấy chứng nhận mục '2. e. Địa chỉ' (bỏ "
    "dấu chấm cuối, vd 'tổ dân phố 3, phường Nam Nha Trang, tỉnh Khánh Hòa'), rồi Đơn mục 2.a, Bản vẽ mục II.1.",
    "ThuaDat_SoThua": "Số thửa đất GỐC đề nghị tách: Giấy chứng nhận '2. a. Thửa đất số' → Đơn mục 2.a 'Tách thửa đất số' → "
    "Bản vẽ mục II.1 'Thửa đất số'. Chỉ số gốc (vd '315'); KHÔNG lấy số thửa tạm sau tách ('315-1'), số thửa liền kề trong "
    "sơ đồ ('314', '316').",
    "ThuaDat_SoTo": "Số tờ bản đồ của thửa gốc: Giấy chứng nhận 'tờ bản đồ số' → Đơn mục 2.a → Bản vẽ mục II.1. Chỉ số. KHÔNG "
    "lấy 'Tờ 43' ghi cạnh thửa liền kề trong sơ đồ.",
}

# Đơn tách thửa không có mục "Nội dung biến động" — nội dung yêu cầu ghép từ các facts riêng bên dưới.
_DROP = {"Don_NoiDungBienDong"}

_EXTRA_FIELDS: list[dict] = [
    {"name": "Don_HinhThuc", "desc": "Hình thức đề nghị: 'Tách thửa' nếu Đơn mục 2.a 'Tách thửa đất số …' có ghi (Bản vẽ mục "
     "I 'Hình thức tách, hợp thửa đất: Tách thửa'); 'Hợp thửa' nếu chỉ mục 2.b có ghi; 'Tách đồng thời với hợp thửa' nếu "
     "mục 2.c có ghi."},
    {"name": "Don_NoiDungDeNghi", "desc": "Chép NGUYÊN VĂN phần ĐÃ GHI của Đơn mục '2. Đề nghị tách thửa đất, hợp thửa đất' — "
     "chỉ tiểu mục có nội dung (a) Tách thửa / b) Hợp thửa / c) Tách đồng thời với hợp thửa), giữ nhãn in sẵn và dấu câu như "
     "Đơn, vd 'Tách thửa đất số 315, tờ bản đồ số: 42, diện tích: m²; loại đất: ODT + CLN; địa chỉ thửa đất: Tổ dân phố 3, "
     "phường Nam Nha Trang, tỉnh Khánh Hòa; Giấy chứng nhận: số vào sổ cấp GCN: CN01234 ngày cấp GCN: 05/03/2025, thành 02 "
     "thửa: Thửa thứ nhất: diện tích: 300,0 m²; loại đất: ODT+CLN; Thửa thứ hai: diện tích: 212,4 m²; loại đất: ODT+CLN'. Ô "
     "Đơn để trống (chỉ có dấu chấm) thì GIỮ TRỐNG như Đơn ('diện tích: m²'), KHÔNG điền số từ giấy khác. Bỏ dấu chấm lửng, "
     "dòng hướng dẫn in nghiêng trong ngoặc ('(Liệt kê các thửa đất tách thửa)'); nối dòng bị ngắt do khổ giấy bằng dấu "
     "cách. Không chép mục 1, 3, 4, 5."},
    {"name": "ThuaDat_DienTich", "desc": "Diện tích thửa đất GỐC (m²): Giấy chứng nhận '2. b. Diện tích' → Đơn mục 2.a 'diện "
     "tích' → Bản vẽ mục II.1 / 'Tổng diện tích thửa đất'. Chép số như trên giấy, vd '512,4'. KHÔNG lấy diện tích từng loại "
     "đất, phần sử dụng riêng / chung, diện tích các thửa sau tách."},
    {"name": "ThuaDat_LoaiDat", "desc": "Loại đất thửa gốc: Đơn mục 2.a chép NGUYÊN VĂN phần sau 'loại đất:' (vd 'ODT + "
     "CLN'), rồi Giấy chứng nhận '2. c. Loại đất' (vd 'Đất ở tại đô thị 519,5m²; Đất trồng cây lâu năm 255,1m²')."},
    {"name": "GCN_SoVaoSo", "desc": "Số vào sổ cấp Giấy chứng nhận: Đơn mục 2.a 'số vào sổ cấp GCN', cuối trang 2 Giấy chứng "
     "nhận 'Số vào sổ cấp Giấy chứng nhận' (vd 'CN01234'), Bản vẽ mục II.1."},
    {"name": "GCN_NgayCap", "desc": "Ngày cấp Giấy chứng nhận, dd/mm/yyyy: Đơn mục 2.a 'ngày cấp GCN', ngày ký trang 1 Giấy "
     "chứng nhận ('Khánh Hòa, ngày 05 tháng 3 năm 2025'), Bản vẽ 'ngày cấp'. KHÔNG lấy ngày làm Đơn, ngày duyệt Bản vẽ."},
    {"name": "Don_SoThuaSauTach", "desc": "Số thửa sau tách theo Đơn mục 2.a 'thành … thửa', chép như trên giấy (vd '02'). "
     "Không ghi thì bỏ field."},
    {"name": "Don_ThuaSauTach", "desc": "Các thửa sau tách theo Đơn mục 2.a (rồi Bản vẽ mục III), mỗi thửa '<thứ tự hoặc số "
     "thửa tạm>: <diện tích> m²' cách nhau '; ', đủ MỌI thửa theo thứ tự (vd 'Thửa thứ nhất: 300,0 m²; Thửa thứ hai: 212,4 "
     "m²'). Không có thì bỏ field."},
    {"name": "Don_LyDo", "desc": "Đơn mục '3. Lý do tách, hợp thửa đất' chép NGUYÊN VĂN phần sau dấu ':'. Mục để trống / chỉ "
     "dấu chấm thì bỏ field."},
    {"name": "Don_DeNghiCapGCN", "desc": "Đơn mục '5. Đề nghị cấp Giấy chứng nhận' chép NGUYÊN VĂN phần sau dấu ':' (vd 'in "
     "mới GCN'), bỏ dòng hướng dẫn in nghiêng trong ngoặc. Để trống thì bỏ field."},
]

FIELDS: list[dict] = [
    {**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _TAI_SAN_FIELDS if field["name"] not in _DROP
] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "GCN_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_DiaChi", "NguoiNop_DiaChi", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
