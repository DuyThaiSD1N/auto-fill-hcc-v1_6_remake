"""Facts nguồn cho "Quảng Trị - Đăng ký tách thửa, hợp thửa đất đồng thời với chuyển quyền sử dụng đất … cho cá nhân"
(1.014365).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file Mapping_TachThua_ChuyenQuyen_NhamDacDat_DVC_QuangTri_KV6,
sheet "Mapping" trùng khít tập data[...]) nên dùng chung UI_COMP_BY_NAME và bộ facts của giao đất, chuyển mục đích Quảng
Trị, viết lại mô tả theo bộ hồ sơ tách thửa + chuyển quyền (thứ tự ưu tiên ① CCCD ② Đơn Mẫu 21 / Bản vẽ Mẫu 22 / Đơn Mẫu 18
③ Giấy chứng nhận / hợp đồng chuyển quyền):
- chủ hồ sơ = người sử dụng đất đề nghị tách / hợp thửa (Đơn Mẫu 21 mục 1, Bên A chuyển quyền của hợp đồng); người đứng
  tên Đơn Mẫu 18 là BÊN NHẬN chuyển quyền — không giữ vai chủ hồ sơ, không vào khối vợ/chồng;
- thửa đất GỐC theo Giấy chứng nhận / Đơn mục 2.1; địa chỉ thửa theo địa danh MỚI của Đơn / Bản vẽ / hợp đồng;
- facts riêng để ghép trích yếu: hình thức, diện tích, số Giấy chứng nhận, các thửa sau tách, hình thức chuyển quyền, thửa
  được chuyển, bên nhận, hợp đồng chuyển quyền.
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_KHONG_LAY_NGUOI_KHAC = (
    "KHÔNG lấy BÊN NHẬN chuyển quyền (người đứng tên Đơn Mẫu 18, Bên B của hợp đồng), chủ thửa liền kề, người lập bản vẽ / "
    "đơn vị đo đạc, công chứng viên, người ký Giấy chứng nhận, tài khoản đang đăng nhập."
)

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất đề nghị tách / hợp thửa: mục '1.1. Tên' của Đơn đề nghị tách thửa "
    "đất, hợp thửa đất (Mẫu số 21), 'Tên người sử dụng đất' mục II.1.2 Bản vẽ (Mẫu số 22), mục 1 Giấy chứng nhận, BÊN "
    "CHUYỂN NHƯỢNG / tặng cho (Bên A) của hợp đồng. Chép theo CCCD của đúng người nếu có, rồi Đơn Mẫu 21; bỏ danh xưng và "
    "phần ', sinh ngày …'. " + _KHONG_LAY_NGUOI_KHAC,
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, Đơn Mẫu 21 ('sinh ngày …'), Bên A của hợp đồng. Giấy "
    "chứng nhận chỉ ghi 'sinh năm' → không đủ.",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — CCCD, danh xưng 'Ông' / 'Bà' gắn với chính người đó trên Đơn Mẫu 21, Giấy "
    "chứng nhận, hợp đồng. Không suy từ tên.",
    "ChuHoSo_SoDinhDanh": "Số định danh / CCCD 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Đơn Mẫu 21 mục 1.2, Bản vẽ mục II.1.2, Giấy "
    "chứng nhận mục 1, Bên A của hợp đồng. KHÔNG lấy số CCCD của bên nhận, số phát hành / số vào sổ Giấy chứng nhận.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: mặt sau CCCD, Bên A của hợp đồng "
    "('cấp ngày …'). KHÔNG lấy ngày cấp CCCD của bên nhận, ngày cấp Giấy chứng nhận, ngày công chứng, ngày ký Đơn.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp: cơ quan cấp in mặt sau CCCD, Bên A của hợp đồng "
    "('nơi cấp: …'), chép như giấy. KHÔNG lấy nơi cấp CCCD của bên nhận, cơ quan cấp Giấy chứng nhận.",
    "ChuHoSo_NoiCuTru": "NƠI THƯỜNG TRÚ HIỆN TẠI của CHỦ HỒ SƠ theo địa danh MỚI, object {quocGia,tinh,xa,chiTietDuoiXa}: CCCD "
    "('Nơi cư trú'), Đơn Mẫu 21 mục '1.3. Địa chỉ', Bên A của hợp đồng ('Nơi thường trú'). Giữ thôn/tổ/số nhà trong "
    "chiTietDuoiXa, bỏ cấp huyện cũ. KHÔNG lấy địa chỉ cũ trên Giấy chứng nhận, địa chỉ bên nhận, địa chỉ thửa đất.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ: Đơn Mẫu 21 mục '1.4. Điện thoại liên hệ', Bên A của hợp đồng; chỉ chữ số "
    "('0386 203 212' -> '0386203212'). KHÔNG lấy số của bên nhận.",
    "ChuHoSo_Email": "Email của CHỦ HỒ SƠ (Đơn Mẫu 21 mục 1.4 'Hộp thư điện tử'); trống / dấu chấm -> bỏ field. KHÔNG lấy email "
    "bên nhận.",
    "VoChong_HoTen": "Họ tên VỢ/CHỒNG cùng đứng tên người sử dụng đất với chủ hồ sơ (Giấy chứng nhận 'và vợ/chồng …', Đơn Mẫu "
    "21 mục 1 có hai người, Bên A của hợp đồng có hai vợ chồng). Chủ hồ sơ đứng tên một mình ('Sử dụng riêng', hợp đồng "
    "ghi 'chưa đăng ký kết hôn', 'tài sản riêng') thì bỏ field. " + _KHONG_LAY_NGUOI_KHAC,
    "VoChong_SoDinhDanh": "Số CCCD 12 số của người ở VoChong_HoTen, chỉ chữ số. KHÔNG lấy số của bên nhận.",
    "Don_NoiDungDeNghi": "Đơn Mẫu 21 mục '2.2. Hợp thửa đất' hoặc '2.3. Tách đồng thời với hợp thửa đất' chép NGUYÊN VĂN phần "
    "sau dấu ':' khi mục đó có ghi nội dung (hồ sơ HỢP thửa). Hồ sơ chỉ tách thửa (2.2, 2.3 'Không đề nghị' / để trống) "
    "thì bỏ field.",
    "ThuaDat_SoThua": "Số thửa đất GỐC đề nghị tách / hợp: Giấy chứng nhận 'Thửa đất số', Đơn Mẫu 21 mục 2.1 'Tách thửa đất số', "
    "Bản vẽ mục II.1.1 'Thửa số', hợp đồng Điều 1. Chỉ số gốc (vd '245'), KHÔNG lấy số thửa sau tách, số thửa liền kề.",
    "ThuaDat_SoTo": "Số tờ bản đồ của thửa gốc: Giấy chứng nhận 'Tờ bản đồ số', Đơn Mẫu 21 mục 2.1, Bản vẽ, hợp đồng. Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT gốc theo địa danh HIỆN NAY, một dòng chữ, chép nguyên văn: Đơn Mẫu 21 mục 2.1 'địa chỉ "
    "thửa đất' (vd 'Thôn Trưng Trắc B, xã Đông Quan, tỉnh Hưng Yên'), rồi Bản vẽ mục II.1.1, hợp đồng Điều 1. Chỉ có Giấy "
    "chứng nhận thì bỏ field (dùng ThuaDat_DiaChiTrenGcn). KHÔNG phải nơi cư trú của người.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "ThuaDat_DiaChiTrenGcn", "desc": "Địa chỉ thửa đất chép NGUYÊN VĂN mục 2 'Địa chỉ' của Giấy chứng nhận (giữ địa "
     "danh cũ: thôn, xã, huyện, tỉnh cũ), một dòng chữ. Không có thì bỏ field."},
    {"name": "Don_HinhThuc", "desc": "Hình thức đề nghị: 'Tách thửa' nếu Đơn Mẫu 21 mục 2.1 có ghi (Bản vẽ mục I 'Tách thửa'); "
     "'Hợp thửa' nếu chỉ mục 2.2 có ghi; 'Tách đồng thời với hợp thửa' nếu mục 2.3 có ghi."},
    {"name": "ThuaDat_DienTich", "desc": "Diện tích thửa GỐC (m²) theo Đơn Mẫu 21 mục 2.1 'diện tích', rồi Giấy chứng nhận, Bản "
     "vẽ. Chép số như trên giấy, vd '320,0'."},
    {"name": "GCN_SoPhatHanh", "desc": "Số phát hành (seri) Giấy chứng nhận của thửa gốc: Giấy chứng nhận ('Số phát hành'), Đơn "
     "Mẫu 18 ('Số phát hành (số seri)'), hợp đồng Điều 1. Giữ chữ cái + dấu cách như in (vd 'AS 05128734')."},
    {"name": "GCN_SoVaoSo", "desc": "Số vào sổ cấp Giấy chứng nhận: Giấy chứng nhận ('Số vào sổ cấp GCN'), Đơn Mẫu 21 mục 2.1, "
     "Đơn Mẫu 18, hợp đồng (vd 'CS.08217')."},
    {"name": "Don_SoThuaSauTach", "desc": "Số thửa sau tách theo Đơn Mẫu 21 mục 2.1 'thành … thửa', chép như trên giấy (vd "
     "'02'). Không ghi thì bỏ field."},
    {"name": "Don_ThuaSauTach", "desc": "Mô tả NGẮN các thửa sau tách theo Đơn Mẫu 21 mục 2.1 (rồi Bản vẽ mục III.1): các thửa "
     "cùng diện tích và loại đất thì 'mỗi thửa <diện tích> m² (<loại đất viết tắt: diện tích>)' (vd 'mỗi thửa 160,0 m² (ONT "
     "100,0 m², CLN 60,0 m²)'); khác nhau thì liệt kê 'thửa thứ nhất 150,0 m² (…), thửa thứ hai 170,0 m² (…)'. Không ghi "
     "kích thước, điểm mốc. Không có thì bỏ field."},
    {"name": "ChuyenQuyen_HinhThuc", "desc": "Hình thức chuyển quyền, chữ thường: 'chuyển nhượng', 'tặng cho', 'thừa kế', 'góp "
     "vốn' hoặc 'chuyển đổi' — theo tên hợp đồng / văn bản chuyển quyền, Đơn Mẫu 18 mục 2 ('Nhận chuyển nhượng …'), Đơn "
     "Mẫu 21 mục 3. Không có chuyển quyền thì bỏ field."},
    {"name": "ChuyenQuyen_ThuaChuyen", "desc": "Phần đất được chuyển quyền, ngắn gọn chữ thường như trên giấy: 'thửa thứ hai' "
     "(Đơn Mẫu 21 mục 2.1 / 3, hợp đồng Điều 1 'thửa đất thứ hai hình thành sau khi tách thửa'), 'thửa thứ nhất', 'toàn bộ "
     "thửa đất sau hợp thửa'. Không rõ thì bỏ field."},
    {"name": "BenNhan_HoTen", "desc": "BÊN NHẬN chuyển quyền kèm danh xưng chữ thường: người đứng tên Đơn Mẫu 18 mục 1, Bên B "
     "(bên nhận chuyển nhượng / được tặng cho) của hợp đồng, người được nêu trong Đơn Mẫu 21 ('chuyển nhượng cho ông …'). "
     "Vd 'ông Phạm Văn Khánh'; nhiều người 'ông A và bà B'. Không ghi năm sinh, số giấy tờ."},
    {"name": "ChuyenQuyen_VanBan", "desc": "Văn bản chuyển quyền: tên hợp đồng / văn bản + số công chứng / chứng thực + ngày, "
     "theo lời chứng của công chứng viên, Đơn Mẫu 18, Đơn Mẫu 21 (vd 'Hợp đồng chuyển nhượng quyền sử dụng đất số công chứng "
     "2486/2026/CCGD ngày 01/12/2026'). Không ghi quyển số, tên văn phòng công chứng. Không có thì bỏ field."},
]

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
# Địa chỉ thửa là một dòng chữ (địa danh mới của Đơn / Bản vẽ / hợp đồng, hoặc nguyên văn Giấy chứng nhận), không tách cấp.
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
