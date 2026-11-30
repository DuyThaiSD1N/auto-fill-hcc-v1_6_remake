"""Facts nguồn cho "Quảng Trị - Xác nhận tiếp tục sử dụng đất nông nghiệp" (1.013947).

Form Form.io bước 1 CÙNG TEMPLATE với giao đất, chuyển mục đích Quảng Trị (file Mapping_XacNhanThoiHanSDD_NongNghiep_
Mau09, sheet "XN thời hạn SDĐ NN - Q.Trị" trùng khít tập data[...]) nên dùng chung UI_COMP_BY_NAME và bộ facts, viết lại
mô tả theo Đơn xin xác nhận lại thời hạn sử dụng đất nông nghiệp (Mẫu số 09):
- chủ hồ sơ = người đứng đầu mục '1. Người sử dụng đất' ("Hộ ông A-bà B" → A), vợ/chồng = B; nhân thân CCCD → Đơn → GCN;
- địa chỉ chủ hồ sơ theo Đơn mục 2 (địa danh sau sắp xếp 2025) → CCCD → GCN;
- thửa đất theo bảng mục 3.1, địa chỉ thửa chép NGUYÊN VĂN mục 3.7 (địa danh cũ + "(nay là …)");
- facts riêng để ghép nội dung yêu cầu: mục 1 nguyên văn, xứ đồng, diện tích, mục đích, mục 4, số / ngày cấp GCN (mục 3.8).
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất đứng ĐẦU ở mục '1. Người sử dụng đất' của Đơn xin xác nhận lại "
    "thời hạn sử dụng đất nông nghiệp (Mẫu 09) — 'Hộ ông Nguyễn Văn A-bà Trần Thị B' → 'Nguyễn Văn A'; người ký đầu ở "
    "'Người làm đơn'. Chép theo CCCD của đúng người nếu có (giữ chữ IN HOA như thẻ), rồi Đơn, Giấy chứng nhận; bỏ 'Hộ', "
    "'ông', 'bà'. Người đứng sau ('-bà …') là vợ/chồng. Không lấy bên được ủy quyền, chủ tịch UBND xã ký xác nhận, tài "
    "khoản đang đăng nhập.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy, theo CCCD / giấy ủy quyền ('Sinh ngày'). Đơn Mẫu 09 "
    "không ghi ngày sinh; Giấy chứng nhận chỉ ghi 'Năm sinh' → không đủ, bỏ field.",
    "ChuHoSo_SoDinhDanh": "Số CCCD/căn cước 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Đơn mục 1 ('-Ông A CCCD số …'), giấy ủy "
    "quyền. KHÔNG lấy số CMND 9 số cũ in trên Giấy chứng nhận.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh (mặt sau CCCD, giấy ủy quyền). "
    "KHÔNG lấy ngày cấp Giấy chứng nhận, ngày làm đơn, ngày UBND xã xác nhận.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp (mặt sau thẻ căn cước mới ghi 'BỘ CÔNG AN'; "
    "thẻ CCCD gắn chip cũ ghi 'Cục Cảnh sát quản lý hành chính về trật tự xã hội'). KHÔNG lấy cơ quan cấp Giấy chứng nhận.",
    "ChuHoSo_NoiCuTru": "NƠI CƯ TRÚ HIỆN TẠI của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: ưu tiên mục '2. Địa chỉ "
    "liên hệ' của Đơn (địa danh sau sắp xếp 2025, vd 'Thôn Trung Tiến, xã Quang Trung, tp Bắc Ninh' → tinh 'Bắc Ninh', "
    "xa 'Xã Quang Trung', chiTietDuoiXa 'Thôn Trung Tiến'), rồi CCCD, Giấy chứng nhận (địa danh cũ). KHÔNG lấy địa điểm "
    "thửa đất mục 3.7.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ ghi ở Đơn mục '2. Địa chỉ liên hệ (điện thoại, email...)', chỉ chữ số. "
    "Không ghi thì bỏ field.",
    "ChuHoSo_Email": "Email ở Đơn mục 2 nếu có địa chỉ thật; không có thì bỏ field.",
    "VoChong_HoTen": "Họ tên VỢ/CHỒNG cùng đứng tên người sử dụng đất: người thứ hai ở Đơn mục 1 ('-bà Trần Thị B'), người "
    "ký thứ hai ở 'Người làm đơn'. Theo CCCD của người đó nếu có (giữ chữ IN HOA như thẻ), rồi Đơn; bỏ 'ông', 'bà'. Chỉ "
    "một người thì bỏ field.",
    "VoChong_SoDinhDanh": "Số CCCD 12 số của VỢ/CHỒNG, chỉ chữ số: CCCD, Đơn mục 1 ('bà B CCCD số …'). KHÔNG lấy CMND 9 số cũ.",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN mục '4. Nội dung đề nghị xác nhận lại thời hạn sử dụng đất' của Đơn, phần sau dấu "
    "':' (vd 'từ 15/10/2013 đến 15/10/2063'). Không tóm tắt, không thêm tên thủ tục.",
    "ThuaDat_SoThua": "Số thửa: cột 'Ký hiệu thửa' / 'Thửa số' ở bảng mục 3.1 của Đơn, rồi Giấy chứng nhận ('Thửa đất số'). "
    "Giữ nguyên dạng có '/', vd '34/1'.",
    "ThuaDat_SoTo": "Số tờ bản đồ: cột 'Tờ BĐ' ở bảng mục 3.1 của Đơn, rồi Giấy chứng nhận ('Tờ bản đồ số'). Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT chép NGUYÊN VĂN Đơn mục '3.7. Địa điểm thửa đất/khu đất' PHẦN TRƯỚC ngoặc '(nay là "
    "…)' (vd 'Thôn Chung 1, xã Lam Cốt'), một dòng chữ; Đơn không có thì theo mục địa chỉ thửa của Giấy chứng nhận. "
    "KHÔNG phải nơi cư trú.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "ThuaDat_DiaChiHienNay", "desc": "Phần trong ngoặc '(nay là …)' sau địa chỉ thửa ở Đơn mục 3.7, chép nguyên văn "
     "phần sau chữ 'nay là' (vd 'Thôn Trung Tiến, xã Quang Trung, t.p. Bắc Ninh'). Không có thì bỏ field."},
    {"name": "Don_NguoiSuDungDat", "desc": "Chép NGUYÊN VĂN dòng người sử dụng đất ở Đơn mục '1. Người sử dụng đất' (vd 'Hộ "
     "ông Nguyễn Văn A-bà Trần Thị B'), bỏ phần số CCCD và dấu phẩy cuối."},
    {"name": "ThuaDat_XuDong", "desc": "Cột 'Xứ đồng' ở bảng mục 3.1 của Đơn (vd 'Đồng Chùa'). Không có thì bỏ field."},
    {"name": "ThuaDat_DienTich", "desc": "Diện tích thửa (m²): Đơn mục '3.3. Diện tích đất' hoặc cột 'Diện tích' bảng 3.1, rồi "
     "Giấy chứng nhận. Dạng số như trên giấy, vd '288' hoặc '288,5'."},
    {"name": "ThuaDat_MucDich", "desc": "Đơn mục '3.4. Mục đích sử dụng đất' chép nguyên văn (vd 'Nông nghiệp', 'Đất trồng lúa')."},
    {"name": "GCN_SoPhatHanh", "desc": "Số phát hành (số seri) Giấy chứng nhận: Đơn mục 3.8 ('Số phát hành: AK 646164'), bìa "
     "Giấy chứng nhận. Giữ chữ cái + dấu cách như in."},
    {"name": "GCN_SoVaoSo", "desc": "Số vào sổ cấp Giấy chứng nhận: Đơn mục 3.8 ('Số vào sổ: 03375'), Giấy chứng nhận."},
    {"name": "GCN_NgayCap", "desc": "Ngày cấp Giấy chứng nhận, dd/mm/yyyy: Đơn mục 3.8 ('Ngày cấp: 16/10/2006'), Giấy chứng "
     "nhận. KHÔNG lấy ngày làm đơn, ngày UBND xã xác nhận."},
]

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "GCN_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
# Địa chỉ thửa là chữ nguyên văn Đơn mục 3.7 (địa danh cũ), không tách cấp.
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
