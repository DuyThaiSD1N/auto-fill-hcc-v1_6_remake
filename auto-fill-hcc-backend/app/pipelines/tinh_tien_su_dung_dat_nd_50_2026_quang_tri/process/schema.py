"""Facts nguồn cho "Quảng Trị - Tính hoặc tính lại tiền sử dụng đất theo khoản 2 Điều 12 NĐ 50/2026/NĐ-CP" (1.115148).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file Mapping_TinhLaiTienSDD_D12_ND50, sheet "Tính
lại tiền SDĐ - NĐ50 Đ12": người nộp, chủ hồ sơ owner*/province1/district1, isOwnerDossier, isCheckPostOfficerQBH,
noidungyeucaugiaiquyet) nhưng KHÔNG có khối "Số CMND / Họ tên / thửa đất". Thông tin thửa đất, Giấy chứng nhận chỉ dùng
để ghép ô nội dung yêu cầu. Hồ sơ: Đơn đề nghị tính lại tiền sử dụng đất (hay viết tay) + bản cam kết + Giấy chứng nhận.
"""

from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.schema import FIELDS as _LAN_DAU_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME as _QT_UI

# Chủ hồ sơ / người nộp: dùng nguyên mô tả của đăng ký đất đai lần đầu Quảng Trị (cùng cách đọc người sử dụng đất).
FIELDS: list[dict] = [field for field in _LAN_DAU_FIELDS if field["name"].startswith(("ChuHoSo_", "NguoiNop_"))]
FIELDS += [
    {"name": "Don_TieuDe", "desc": "Tiêu đề in của Đơn, chép nguyên văn (vd 'ĐƠN ĐỀ NGHỊ TÍNH LẠI TIỀN SỬ DỤNG ĐẤT', 'ĐƠN ĐỀ NGHỊ TÍNH TIỀN SỬ DỤNG ĐẤT')."},
    {"name": "Don_HoSoGoc", "desc": "Loại hồ sơ đất đai được đề nghị tính / tính lại tiền, theo câu đề nghị của Đơn hoặc bản cam kết ('… đối với hồ sơ chuyển mục đích sử dụng đất của tôi' -> 'chuyển mục đích sử dụng đất'; 'công nhận quyền sử dụng đất', 'cấp Giấy chứng nhận lần đầu'). Không có thì bỏ field."},
    {"name": "ThuaDat_SoThua", "desc": "Số thửa đất đề nghị tính lại: Giấy chứng nhận ('Thửa đất số'), rồi Đơn, bản cam kết. Chỉ số, vd '12'."},
    {"name": "ThuaDat_SoTo", "desc": "Số tờ bản đồ: Giấy chứng nhận, rồi Đơn. Chỉ số, vd '5'."},
    {"name": "ThuaDat_DienTichDatO", "desc": "Diện tích ĐẤT Ở (m²) đề nghị tính lại, dạng số như trên giấy, vd '150' hoặc '150,5': Đơn mục 'Diện tích đất ở', bản cam kết, mục loại đất của Giấy chứng nhận ('Đất ở tại đô thị 150,0m²'). KHÔNG lấy tổng diện tích thửa."},
    {"name": "ThuaDat_DiaChi", "desc": "ĐỊA CHỈ THỬA ĐẤT, object {quocGia,tinh,xa,chiTietDuoiXa}: mục 'Địa chỉ' của Giấy chứng nhận, 'Địa chỉ thửa đất' trên Đơn. KHÔNG phải nơi thường trú."},
    {"name": "GCN_SoPhatHanh", "desc": "SỐ PHÁT HÀNH (số seri) của Giấy chứng nhận in ở góc dưới bên trái mặt 1: 2 chữ cái + 8 chữ số, giữ dấu cách như in (vd 'AA 01234567'). KHÔNG lấy 'Số vào sổ cấp Giấy chứng nhận' (vd 'CN 1234', 'CS01234') dù Đơn ghi nó vào ô 'Số phát hành'."},
    {"name": "GCN_SoVaoSo", "desc": "'Số vào sổ cấp Giấy chứng nhận' cuối trang sơ đồ (vd 'CN 1234', 'CS01234')."},
    {"name": "GCN_NgayCap", "desc": "Ngày cấp Giấy chứng nhận, dd/mm/yyyy (dòng '<địa danh>, ngày … tháng … năm …' cạnh chữ ký cơ quan cấp, hoặc Đơn 'Ngày cấp' cạnh số GCN)."},
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "GCN_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"

# Form không có khối eform "Số CMND / Họ tên / thửa đất" của đăng ký đất đai.
UI_COMP_BY_NAME = {name: comp for name, comp in _QT_UI.items()
                   if name not in ("data[test1]", "data[test2]", "data[test4]", "data[test5]", "data[diaChiThuaDat]")}
