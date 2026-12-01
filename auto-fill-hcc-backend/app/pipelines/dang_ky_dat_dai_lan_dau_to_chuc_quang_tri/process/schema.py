"""Facts nguồn cho "Quảng Trị - Đăng ký đất đai, cấp GCN lần đầu đối với tổ chức đang sử dụng đất" (1.012753).

File Mapping_DangKyDatDai_LanDau (4 sheet theo 4 quy trình của cổng):
- Bước 1 Phần I–III: cùng khối người nộp / chủ hồ sơ / thông tin hồ sơ với các thủ tục đất đai Quảng Trị.
- Eform "không phải nộp tiền" (2 quy trình): CÙNG tập ô với 1.013978 Quảng Trị — test1 / test2 (Số CMND / Họ tên người
  cùng sử dụng đất), diaChiThuaDat, test4 (số tờ), test5 (số thửa).
- Eform "phải nộp tiền" (2 quy trình): bố cục Đơn đăng ký biến động — textField (Kính gửi), textField3 (1.1 Tên, in
  hoa), textField4 (1.2 Địa chỉ), textArea1 (3. Nội dung), textArea2 (3.2 Nội dung sau), textField8 (4. Lý do),
  textArea3 (5. Nghĩa vụ tài chính), textArea4 (6. Giấy tờ nộp kèm), checkbox / checkbox1 (có / không có nhu cầu cấp
  GCN mới). Số vào sổ, số phát hành, ngày cấp GCN (textField5–7) và phần ghi của người nhận hồ sơ để trống.
Facts dùng lại bộ của 1.013978 Quảng Trị, sửa mô tả cho Đơn Mẫu 15 + danh sách người sử dụng chung Mẫu 13a, thêm các
mục Đơn cần cho eform "phải nộp tiền".
"""

from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.schema import FIELDS as _LAN_DAU_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME as _QT_UI_COMP

_DESC_OVERRIDES = {
    "ChuHoSo_HoTen": "Họ tên / tên tổ chức của CHỦ HỒ SƠ = người sử dụng đất đứng tên mục '1. a) Họ và tên' của Đơn đăng "
    "ký đất đai. Cá nhân: chép đúng chữ in trên CCCD của chính người đó (giữ chữ IN HOA), giữ dấu. Tổ chức: tên tổ chức "
    "đầy đủ như trên Đơn / giấy chứng nhận đăng ký doanh nghiệp. Không lấy người trong danh sách người sử dụng chung, bên "
    "chuyển nhượng cũ, người được ủy quyền.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ cá nhân, dd/mm/yyyy, theo CCCD ('Ngày, tháng, năm sinh'). Tổ chức "
    "hoặc chỉ có năm thì bỏ field.",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ cá nhân: Nam/Nữ theo CCCD ('Giới tính / Sex') hoặc danh xưng Ông/Bà của chính "
    "người đó. Tổ chức thì bỏ field. Không suy từ tên.",
    "ChuHoSo_SoDinhDanh": "Số CCCD 12 số của CHỦ HỒ SƠ cá nhân (CCCD, Đơn mục '1. b) Giấy tờ nhân thân/pháp nhân'), chỉ "
    "chữ số. Tổ chức: mã số doanh nghiệp / số quyết định thành lập ghi ở mục 1.b. KHÔNG lấy số CMND cũ 9 số.",
    "ChuHoSo_NgayCap": "Ngày cấp giấy tờ ở ChuHoSo_SoDinhDanh, dd/mm/yyyy: mặt sau CCCD ('Ngày, tháng, năm cấp'), Đơn mục "
    "1.b ('ngày cấp: …'). KHÔNG lấy ngày ký đơn, ngày hết hạn.",
    "ChuHoSo_NoiCap": "Nơi cấp giấy tờ ở ChuHoSo_SoDinhDanh, cùng dòng với số và ngày cấp: CCCD ('BỘ CÔNG AN', 'Cục Cảnh "
    "sát QLHC về TTXH'), Đơn mục 1.b ('nơi cấp: …').",
    "ChuHoSo_NoiCuTru": "Địa chỉ / trụ sở của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}, theo Đơn mục '1. c) Địa "
    "chỉ' (địa danh hiện hành); CCCD ('Nơi cư trú', thường in xã/huyện cũ) chỉ để đối chiếu thôn/bản, số nhà. Đơn ghi "
    "'(Nay thuộc <thôn mới>, xã …)' thì chiTietDuoiXa = '<thôn trên Đơn> (Nay thuộc <thôn mới>)'. KHÔNG lấy địa chỉ "
    "thửa đất.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ, chỉ chữ số: Đơn mục '1. d) Điện thoại liên hệ'.",
    "ChuHoSo_Email": "Email của CHỦ HỒ SƠ nếu Đơn ghi địa chỉ email thật ở mục 1.d; để trống/dấu chấm thì bỏ field.",
    "NguoiNop_HoTen": "Họ tên BÊN ĐƯỢC ỦY QUYỀN / người đại diện nộp hồ sơ, CHỈ khi hồ sơ có văn bản ủy quyền hoặc văn bản "
    "về việc đại diện cho cá nhân đó. Không có thì BỎ field.",
    "VoChong_HoTen": "Họ tên người CÙNG SỬ DỤNG ĐẤT với chủ hồ sơ: vợ/chồng cùng đứng tên trên Đơn, hoặc người đầu tiên "
    "trong 'Danh sách những người sử dụng chung thửa đất, sở hữu chung tài sản gắn liền với đất' (Mẫu số 13a/15a) kèm "
    "theo Đơn. Chép theo CCCD của chính người đó (giữ chữ IN HOA). Không có thì bỏ field.",
    "VoChong_SoDinhDanh": "Số CCCD 12 số của người ở VoChong_HoTen (CCCD của người đó, cột 'Số' của danh sách người sử "
    "dụng chung), chỉ chữ số.",
    "ThuaDat_SoThua": "Số thửa đất đăng ký: Đơn mục '2. a) Thửa đất số', đối chiếu mảnh trích đo nếu có. Chỉ số, vd '12'.",
    "ThuaDat_SoTo": "Số tờ bản đồ của thửa đăng ký: Đơn mục 2.a ('Tờ bản đồ số'), mảnh trích đo. Chỉ số, vd '5'.",
    "ThuaDat_DienTich": "Tổng diện tích thửa đăng ký (m²) ghi dạng số như trên giấy, vd '120,5': Đơn mục '2. c) Diện "
    "tích', mảnh trích đo.",
    "ThuaDat_LoaiDat": "Mục đích sử dụng của thửa đăng ký, giữ cả ký hiệu và tên nếu Đơn ghi (Đơn mục '2. d) Sử dụng vào "
    "mục đích'), vd 'ONT (đất ở tại nông thôn)'. Không kèm thời điểm.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT, object {quocGia,tinh,xa,chiTietDuoiXa}, theo Đơn mục '2. b) Địa chỉ' (địa danh "
    "hiện hành; '(Nay thuộc <thôn mới>)' giữ trong chiTietDuoiXa như nơi cư trú). KHÔNG phải nơi cư trú của chủ hồ sơ.",
    "ThuaDat_NguonGoc": "Nguồn gốc sử dụng đất, chép gọn theo Đơn mục '2. e) Nguồn gốc sử dụng đất', vd 'nhận chuyển "
    "nhượng năm 2010 của hộ sử dụng từ năm 2000'. Không ghi họ tên, số CCCD. Không có thì bỏ field.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "Don_KinhGui", "desc": "Các cơ quan ở dòng 'Kính gửi' của Đơn, nối bằng '; ' theo thứ tự trên giấy, bỏ gạch "
     "đầu dòng, vd 'UBND xã Hòa Bình; Phòng Kinh tế xã Hòa Bình'."},
    {"name": "Don_DeNghi", "desc": "Danh sách các đề nghị ĐƯỢC ĐÁNH DẤU (☑/☒/x) ở mục '4. Đề nghị của người sử dụng đất' "
     "của Đơn, mỗi mục một phần tử, chép nguyên văn bỏ chữ cái đầu và ô vuông, vd ['Đề nghị cấp Giấy chứng nhận']. "
     "'d) Đề nghị khác' chỉ lấy khi có nội dung viết thêm. Không có ô nào đánh dấu thì bỏ field."},
    {"name": "Don_GiayToKem", "desc": "Nội dung mục '5. Những giấy tờ nộp kèm theo' của Đơn, giữ số thứ tự, bỏ dòng chấm "
     "trống, nối bằng '; ', vd '(1) 02 bản căn cước công dân phô tô'."},
    {"name": "ThuaDat_SuDungChung", "desc": "Diện tích sử dụng chung (m²) ở Đơn mục 2.c ('sử dụng chung: … m²'), dạng số "
     "như trên giấy, vd '120,5'. Không ghi thì bỏ field."},
    {"name": "ThuaDat_SuDungRieng", "desc": "Diện tích sử dụng riêng (m²) ở Đơn mục 2.c ('sử dụng riêng: … m²'), dạng số "
     "như trên giấy, kể cả '0'. Không ghi thì bỏ field."},
    {"name": "ThuaDat_ThoiDiemSuDung", "desc": "Thời điểm bắt đầu sử dụng đất ở Đơn mục 2.d ('từ thời điểm: …'), vd 'Năm "
     "2002'."},
    {"name": "ThuaDat_ThoiHan", "desc": "Thời hạn đề nghị được sử dụng đất ở Đơn mục '2. đ)', vd 'Lâu dài'."},
]

FIELDS: list[dict] = [
    {**field, "desc": _DESC_OVERRIDES.get(field["name"], field["desc"])} for field in _LAN_DAU_FIELDS
] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"

UI_COMP_BY_NAME = {
    **_QT_UI_COMP,
    # Eform "phải nộp tiền" (bố cục Đơn đăng ký biến động) — ô chữ, ô nhiều dòng và hai ô tích.
    "data[textField]": "dom-input",  # Kính gửi
    "data[textField3]": "dom-input",  # 1.1. Tên (viết chữ in hoa)
    "data[textField4]": "dom-input",  # 1.2. Địa chỉ
    "data[textArea1]": "dom-input",  # 3. Nội dung biến động về
    "data[textArea2]": "dom-input",  # 3.2. Nội dung sau khi biến động
    "data[textField8]": "dom-input",  # 4. Lý do biến động
    "data[textArea3]": "dom-input",  # 5. Tình hình thực hiện nghĩa vụ tài chính
    "data[textArea4]": "dom-input",  # 6. Giấy tờ liên quan nộp kèm theo đơn
    "data[checkbox]": "dom-checkbox",  # có nhu cầu cấp GCN mới
    "data[checkbox1]": "dom-checkbox",  # không có nhu cầu cấp GCN mới
}
