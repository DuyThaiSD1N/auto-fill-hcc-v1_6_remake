"""Facts nguồn cho "Quảng Trị - Tách thửa hoặc hợp thửa đất" (1.012784).

Form Form.io bước 1 CÙNG TEMPLATE với giao đất, chuyển mục đích Quảng Trị (file Mapping_TachThua, sheet "Tách thửa -
Mapping" trùng khít tập data[...]: identity*/fullname/birthday/gender/email/phoneNumber/address/province/district,
isOwnerDossier, isCheckPostOfficerQBH, owner*/province1/district1, noidungyeucaugiaiquyet, test1/test2 vợ chồng,
diaChiThuaDat, test4 số tờ, test5 số thửa) nên dùng chung UI_COMP_BY_NAME và bộ facts, viết lại mô tả theo bộ hồ sơ tách
thửa: Đơn đề nghị tách thửa đất, hợp thửa đất (Mẫu số 21), Bản vẽ tách thửa (Mẫu số 22), Giấy chứng nhận, CCCD, Đơn đề
nghị và cam kết.
- nhân thân ưu tiên CCCD → Giấy chứng nhận → Đơn → Bản vẽ → Đơn cam kết (Đơn chỉ ghi "Sinh năm");
- nơi cư trú: tỉnh / phường-xã theo Đơn mục 1.2 (địa danh sau sắp xếp 2025), thôn / số nhà lấy CCCD khi Đơn không ghi;
- thửa đất gốc: số tờ HIỆN TẠI ("141 (31 cũ)" → 141, số cũ để riêng), địa chỉ thửa theo Đơn mục 2.1 (địa danh mới);
- facts riêng để ghép nội dung yêu cầu: hình thức, diện tích + loại đất, GCN, các thửa sau tách, mục 3 lý do, mục 5.
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất đề nghị tách/hợp thửa: mục '1.1. Tên' của Đơn đề nghị tách thửa "
    "đất, hợp thửa đất (Mẫu 21), 'Tên người sử dụng đất' mục II.1.2 Bản vẽ tách thửa, mục 1 Giấy chứng nhận, 'Tôi là' của "
    "Đơn đề nghị và cam kết. Chép theo CCCD của đúng người nếu có (giữ chữ IN HOA như thẻ); bỏ 'Hộ', 'ông', 'bà'. Người "
    "cùng đứng tên sau ('và vợ bà …') là vợ/chồng. Không lấy người lập bản vẽ, đơn vị đo đạc, cán bộ ký Giấy chứng nhận, "
    "bên được ủy quyền, tài khoản đang đăng nhập.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy, theo CCCD (đối chiếu dòng 2 MRZ 'yymmdd'). Đơn, Bản vẽ, "
    "Đơn cam kết chỉ ghi 'Sinh năm' → không đủ, bỏ field nếu không có CCCD.",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — mục 'Giới tính' trên CCCD, danh xưng 'Ông'/'Bà' gắn với chính người "
    "đó trên Giấy chứng nhận, Đơn. Không suy từ tên.",
    "ChuHoSo_SoDinhDanh": "Số CCCD 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Giấy chứng nhận ('CCCD: …'), Đơn mục 1.1 'Giấy tờ "
    "nhân thân/pháp nhân số', Bản vẽ mục II.1.2. KHÔNG lấy số CMND 9 số cũ.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy, mặt sau thẻ ('Ngày, tháng, năm'). KHÔNG lấy ngày cấp Giấy "
    "chứng nhận, ngày làm đơn, ngày xác nhận thay đổi trên Giấy chứng nhận. Mặt sau mờ, không đọc đủ năm thì bỏ field.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ theo chức danh người ký mặt sau thẻ (CCCD gắn chip: 'Cục Cảnh sát quản lý "
    "hành chính về trật tự xã hội'; thẻ căn cước mới: 'Bộ Công an'). KHÔNG lấy cơ quan cấp Giấy chứng nhận.",
    "ChuHoSo_NoiCuTru": "NƠI CƯ TRÚ HIỆN TẠI của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: tinh + xa theo Đơn mục "
    "'1.2. Địa chỉ' (địa danh sau sắp xếp 2025, vd 'Phường Đông Hà, tỉnh Quảng Trị'), rồi Bản vẽ mục II.1.3, Đơn cam kết "
    "'Địa chỉ thường trú'; Đơn không ghi thôn/tổ/số nhà thì chiTietDuoiXa lấy phần thôn/tổ/số nhà ở 'Nơi thường trú' "
    "của CCCD (vd 'Thôn Đông'). CCCD in địa danh CŨ chỉ dùng cho tinh/xa khi Đơn, Bản vẽ không ghi. 'TP. Bắc Ninh' trên Đơn "
    "là tỉnh Bắc Ninh. KHÔNG lấy địa chỉ thửa đất.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ ở Đơn mục '1.3. Điện thoại liên hệ', chỉ chữ số. Để trống / dấu chấm "
    "thì bỏ field.",
    "ChuHoSo_Email": "Email ở Đơn mục 1.3 'Hộp thư điện tử' nếu có địa chỉ thật; trống / dấu chấm thì bỏ field.",
    "VoChong_HoTen": "Họ tên VỢ/CHỒNG cùng đứng tên người sử dụng đất (Giấy chứng nhận 'và vợ/chồng …', Đơn mục 1.1 có hai "
    "người). Giấy chứng nhận 'Sử dụng riêng', chỉ một người thì bỏ field.",
    "VoChong_SoDinhDanh": "Số CCCD 12 số của VỢ/CHỒNG, chỉ chữ số. KHÔNG lấy CMND 9 số cũ.",
    "Don_NoiDungDeNghi": "Đơn mục '2.2. Hợp thửa đất số' hoặc '2.3. Tách đồng thời với hợp thửa đất' chép NGUYÊN VĂN phần sau "
    "dấu ':' khi mục đó có ghi (hồ sơ HỢP thửa). Hồ sơ chỉ tách thửa (2.2, 2.3 để trống) thì bỏ field.",
    "ThuaDat_SoThua": "Số thửa đất GỐC đề nghị tách: Giấy chứng nhận 'Thửa đất số', Đơn mục 2.1 'Tách thửa đất số', Bản vẽ "
    "mục II.1.1 'Thửa số'. Chỉ số gốc (vd '79'), KHÔNG lấy số thửa sau tách ('79-1').",
    "ThuaDat_SoTo": "Số tờ bản đồ HIỆN TẠI của thửa gốc: Đơn mục 2.1 'tờ bản đồ số: 141 (31 cũ)' → '141'; Giấy chứng nhận "
    "mục 'Những thay đổi sau khi cấp' 'tờ bản đồ số 31 nay là tờ bản đồ số 141' → '141'; không có thay đổi thì 'tờ bản đồ "
    "số' trên Giấy chứng nhận. Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT gốc một dòng chữ: Đơn mục 2.1 'Địa chỉ thửa đất' (địa danh sau sắp xếp, vd 'Phường "
    "Đông Hà, tỉnh Quảng Trị'), rồi Bản vẽ mục II.1.1, Giấy chứng nhận mục 'e. Địa chỉ' (địa danh cũ). Chép nguyên văn, "
    "KHÔNG phải nơi cư trú.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "Don_HinhThuc", "desc": "Hình thức đề nghị: 'Tách thửa' nếu Đơn mục 2.1 có ghi (Bản vẽ mục I 'Hình thức tách, "
     "hợp thửa đất: Tách thửa'); 'Hợp thửa' nếu chỉ mục 2.2 có ghi; 'Tách đồng thời với hợp thửa' nếu mục 2.3 có ghi."},
    {"name": "ThuaDat_SoToCu", "desc": "Số tờ bản đồ CŨ khi Đơn ghi kèm '(31 cũ)' hoặc Giấy chứng nhận ghi 'tờ bản đồ số 31 "
     "nay là …' → '31'. Không có thì bỏ field."},
    {"name": "ThuaDat_DienTich", "desc": "Diện tích thửa gốc (m²) theo Đơn mục 2.1 'diện tích', rồi Bản vẽ, Giấy chứng nhận. "
     "Chép số như trên giấy, vd '918.0' hoặc '918,0'."},
    {"name": "ThuaDat_LoaiDat", "desc": "Loại đất thửa gốc theo Đơn mục 2.1 chép NGUYÊN VĂN phần sau 'loại đất:' (vd 'Đất ở đô "
     "thị: 600.0 m², đất trồng cây lâu năm: 318.0 m²'), rồi Bản vẽ mục II.1.1, Giấy chứng nhận."},
    {"name": "GCN_SoPhatHanh", "desc": "Số phát hành (seri) Giấy chứng nhận của thửa gốc: Đơn mục 2.1 'Số GCN', góc dưới trang "
     "1 Giấy chứng nhận. Giữ chữ cái + dấu cách như in (vd 'AA 01234567')."},
    {"name": "GCN_SoVaoSo", "desc": "Số vào sổ cấp Giấy chứng nhận: Đơn mục 2.1 'số vào sổ cấp GCN', cuối trang 2 Giấy chứng "
     "nhận (vd 'CN 123')."},
    {"name": "GCN_CoQuanCap", "desc": "Cơ quan cấp Giấy chứng nhận: Đơn mục 2.1 'Cơ quan cấp GCN', khối ký trang 1 Giấy chứng "
     "nhận (vd 'Chi nhánh văn phòng đăng ký đất đai huyện Cam Lộ'). Chép nguyên văn, không thêm chức danh, tên người ký."},
    {"name": "GCN_NgayCap", "desc": "Ngày cấp Giấy chứng nhận, dd/mm/yyyy: Đơn mục 2.1 'cấp ngày', ngày ký trang 1 Giấy chứng "
     "nhận. KHÔNG lấy ngày làm đơn, ngày xác nhận thay đổi."},
    {"name": "Don_SoThuaSauTach", "desc": "Số thửa sau tách theo Đơn mục 2.1 'thành … thửa', chép như trên giấy (vd '08'). "
     "Không ghi thì bỏ field."},
    {"name": "Don_ThuaSauTach", "desc": "Danh sách các thửa sau tách ở Đơn mục 2.1 (rồi Bản vẽ mục III.1), mỗi thửa 'số hiệu: "
     "diện tích m²' cách nhau '; ', đủ MỌI thửa theo thứ tự (vd '79-1: 121.3 m²; 79-2: 119.0 m²'). Không ghi loại đất "
     "từng thửa. Không có thì bỏ field."},
    {"name": "Don_LyDo", "desc": "Đơn mục '3. Lý do tách, hợp thửa đất' chép NGUYÊN VĂN phần sau dấu ':' (vd 'Tách làm 08 "
     "thửa')."},
    {"name": "Don_DeNghiCapGCN", "desc": "Đơn mục '5. Đề nghị cấp Giấy chứng nhận' chép NGUYÊN VĂN phần sau dấu ':' (vd 'Có "
     "thay đổi người sử dụng đất'), bỏ dòng hướng dẫn in nghiêng trong ngoặc."},
]

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "GCN_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
# Địa chỉ thửa là chữ nguyên văn Đơn mục 2.1, không tách cấp.
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
