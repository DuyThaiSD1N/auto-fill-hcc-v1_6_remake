"""Compact schema cho "Cấp giấy xác nhận thân nhân của người có công" (1.010833).

LLM trả FACT NGUỒN đọc từ Giấy xác nhận thân nhân Mẫu số 03 (mục 1 = thân nhân đề nghị xác nhận, mục 2 = người có công),
CCCD của thân nhân, giấy chứng nhận người có công (vd Giấy chứng nhận thương binh). Mapper map sang Form.io theo
"Mapping_TTHC_XacNhanThanNhanNCC_BoNoiVu.xlsx": cùng tập data[...] với 1.010828 (Phần I, Phần II, bảng "Hồ sơ kèm theo
gồm") cộng ô "Ghi chú". Prefix Don_* / Person1_* / NguoiNop_* giữ như 1.010828 để dùng lại mapper + neo tài khoản.
"""

from app.pipelines.cap_trich_luc_sao_ho_so_nguoi_co_cong.process.schema import UI_COMP_BY_NAME as _TRICH_LUC_UI
from app.pipelines.cap_trich_luc_sao_ho_so_nguoi_co_cong.process.schema import FIELDS as _TRICH_LUC_FIELDS

_DESC = {
    "Don_HoTen": "Họ và tên THÂN NHÂN — mục '1. Thông tin về thân nhân người có công với cách mạng', dòng 'a) Họ và tên' "
    "của Giấy xác nhận Mẫu số 03 (người ký 'Người đề nghị xác nhận'). KHÔNG lấy người có công ở mục 2.",
    "Don_NgaySinh": "Mục 1 'b) Ngày, tháng, năm sinh' của thân nhân, dd/mm/yyyy.",
    "Don_GioiTinh": "Mục 1 'c) Giới tính' của thân nhân: 'Nam' hoặc 'Nữ'.",
    "Don_SoDinhDanh": "Mục 1 'd) CCCD/CC/Hộ chiếu số' của thân nhân. Chỉ chữ số.",
    "Don_NgayCap": "Ngày cấp ở mục 1.d ('cấp ngày 01 tháng 02 năm 2021' -> '01/02/2021').",
    "Don_NoiCap": "Cơ quan cấp ở mục 1.d ('cơ quan cấp: …'), nguyên văn.",
    "Don_NoiThuongTru": "Mục 1 'đ) Nơi ở hiện tại' của thân nhân, object {quocGia,tinh,xa,chiTietDuoiXa} theo địa danh "
    "HIỆN HÀNH ghi trên giấy. KHÔNG lấy nơi ở của người có công (mục 2.đ).",
    "Don_DienThoai": "Mục 1 'e) Điện thoại liên hệ' của thân nhân, chỉ chữ số. KHÔNG lấy số của người có công (mục 2.e).",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "Don_QuanHe", "desc": "Mục 1 'g) Quan hệ với người có công với cách mạng', nguyên văn (vd 'Con đẻ', 'Vợ')."},
    {"name": "NCC_HoTen", "desc": "Họ và tên NGƯỜI CÓ CÔNG — mục '2. Thông tin về người có công', dòng 'a) Họ và tên', "
     "hoặc 'Họ và tên' trên giấy chứng nhận người có công."},
    {"name": "NCC_GioiTinh", "desc": "Giới tính người có công (mục 2.c hoặc giấy chứng nhận): 'Nam' hoặc 'Nữ'."},
    {"name": "NCC_ThuocDien", "desc": "Mục 2 'g) Thuộc diện người có công với cách mạng', chép NGUYÊN VĂN (vd 'Thương "
     "binh, tỷ lệ tổn thương cơ thể 41% (Giấy chứng nhận thương binh số 01234/TB)')."},
    {"name": "GCN_TenGiay", "desc": "Tên giấy chứng nhận / bằng người có công nộp kèm, theo TIÊU ĐỀ giấy, viết thường trừ "
     "chữ đầu (vd 'Giấy chứng nhận thương binh', 'Giấy chứng nhận bệnh binh', 'Bằng Tổ quốc ghi công', 'Huân chương "
     "kháng chiến'). Không có giấy này trong hồ sơ thì bỏ field."},
    {"name": "GCN_So", "desc": "Số hiệu giấy chứng nhận người có công ('Số: …' đầu giấy), vd '01234/TB'."},
    {"name": "GCN_CoQuanCap", "desc": "Cơ quan cấp giấy chứng nhận người có công (tiêu ngữ trái đầu giấy), viết thường trừ "
     "chữ đầu các từ riêng, vd 'Sở Lao động – Thương binh và Xã hội tỉnh Thái Bình'."},
    {"name": "GCN_NgayCap", "desc": "Ngày ký giấy chứng nhận người có công (dòng '<địa danh>, ngày … tháng … năm …' trên "
     "chữ ký), dd/mm/yyyy. KHÔNG lấy ngày chứng thực bản sao."},
    {"name": "GCN_ChungThuc", "desc": "'có' nếu giấy chứng nhận người có công là bản sao có lời chứng 'Chứng thực bản sao "
     "đúng với bản chính'; không có lời chứng thì 'không'."},
    {"name": "Person1_ChungThuc", "desc": "'có' nếu bản CCCD của thân nhân có lời chứng 'Chứng thực bản sao đúng với bản "
     "chính'; không có thì 'không'."},
]

FIELDS: list[dict] = [
    {**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _TRICH_LUC_FIELDS
    if field["name"] != "Don_TieuDe"
] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("Don_NgaySinh", "Don_NgayCap", "Person1_NgaySinh", "Person1_NgayCap", "NguoiNop_NgaySinh",
              "NguoiNop_NgayCap", "GCN_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("Don_NoiThuongTru", "Person1_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"

MAX_HO_SO_ROWS = 4
UI_COMP_BY_NAME = {**_TRICH_LUC_UI, "data[ghiChu]": "dom-input"}
