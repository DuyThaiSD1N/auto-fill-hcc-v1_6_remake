"""Compact schema cho "Giải quyết chế độ hỗ trợ để theo học đến trình độ đại học…" (1.010821).

LLM trả FACT NGUỒN đọc từ Đơn đề nghị (Mẫu số 20 NĐ 131/2021, hoặc Đơn đề nghị chi trả tiền miễn, giảm học phí Phụ lục IV
NĐ 238/2025), Phiếu cung cấp thông tin nhận chế độ, Giấy xác nhận của cơ sở giáo dục (Mẫu số 41 / Phụ lục V), Xác nhận thông
tin về cư trú (CT07), CCCD, quyết định / danh sách của trường. Mapper map sang Form.io theo
"Mapping_Kit_Phi_Hai_Ho_tro_hoc_DH_Bo_Noi_vu.xlsx":
- Form.io #1 cùng tập data[...] với 1.010828 (Phần I, Phần II, bảng "Hồ sơ kèm theo gồm") cộng "Ghi chú"; prefix Don_* /
  Person1_* / NguoiNop_* giữ như 1.010828 để dùng lại mapper + neo tài khoản (Don_* = người làm đơn = chủ hồ sơ).
- Form.io #2 eForm Mẫu 20: người có công dùng LẠI tên ô Phần I (fullname, birthday, gender, identityNumber, identityDate)
  → ``occurrence`` 1, ô riêng identityAgency / textField (SĐT) / la / tyLeTonThuong / soHoSo / noiQuanLy; người đề nghị
  fullname1 … la1, quê quán dùng LẠI province / district / address (``occurrence`` 1), thường trú province1 / district1 /
  address1; hình thức nhận trucTiep / quaTK; bảng dataGrid[i][textField1, birthday1, textField3, textArea, textField4].
"""

from app.pipelines.cap_trich_luc_sao_ho_so_nguoi_co_cong.process.schema import UI_COMP_BY_NAME as _TRICH_LUC_UI
from app.pipelines.cap_trich_luc_sao_ho_so_nguoi_co_cong.process.schema import FIELDS as _TRICH_LUC_FIELDS

_DESC = {
    "Don_HoTen": "Họ và tên NGƯỜI LÀM ĐƠN (người ký 'Người làm đơn' / 'Người đề nghị' cuối Đơn). Đơn Mẫu 20: người đề nghị "
    "ở mục 2 nếu mục 2 có khai, không thì người có công ở mục 1. Đơn đề nghị chi trả tiền miễn, giảm học phí (Phụ lục IV) "
    "hoặc đơn khác do người học đứng tên: dòng 'Họ và tên' của người học.",
    "Don_NgaySinh": "Ngày sinh người làm đơn trên Đơn, dd/mm/yyyy.",
    "Don_GioiTinh": "Giới tính người làm đơn trên Đơn: 'Nam' hoặc 'Nữ'. Đơn không ghi thì bỏ.",
    "Don_SoDinhDanh": "Số CCCD/CMND/căn cước của người làm đơn trên Đơn. Chỉ chữ số.",
    "Don_NgayCap": "'Ngày cấp' CCCD của người làm đơn ghi trên Đơn, dd/mm/yyyy.",
    "Don_NoiCap": "'Nơi cấp' CCCD của người làm đơn ghi trên Đơn, nguyên văn.",
    "Don_NoiThuongTru": "Nơi thường trú của người làm đơn ghi trên Đơn (kể cả dòng 'Nơi thường trú (sau sáp nhập)'), object "
    "{quocGia,tinh,xa,chiTietDuoiXa} theo địa danh HIỆN HÀNH ghi trên giấy.",
    "Don_DienThoai": "Số điện thoại của người làm đơn: Đơn, không có thì 'Số điện thoại liên hệ' trên Phiếu cung cấp thông "
    "tin nhận chế độ, rồi cột 'Số ĐT' của danh sách kèm quyết định. Chỉ chữ số.",
    "Person1_HoTen": "Họ, chữ đệm và tên trên CCCD / thẻ căn cước CỦA NGƯỜI LÀM ĐƠN (cùng họ tên / số với Đơn).",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "Don_QueQuan", "desc": "Quê quán của người làm đơn, object {quocGia,tinh,xa,chiTietDuoiXa}: dòng 'Quê quán' "
     "của Xác nhận thông tin về cư trú (CT07) hoặc của Đơn, theo địa danh HIỆN HÀNH. Giấy chỉ ghi tới tỉnh thì xa ''."},
    {"name": "CuTru_NoiThuongTru", "desc": "Dòng '8. Nơi thường trú' trên XÁC NHẬN THÔNG TIN VỀ CƯ TRÚ (Mẫu CT07) của người "
     "làm đơn, object {quocGia,tinh,xa,chiTietDuoiXa} (vd 'LÔ 20 Ô DC 13 ĐƯỜNG 15A, Phường Nam Nha Trang, Tỉnh Khánh Hòa' → "
     "chiTietDuoiXa 'Lô 20 Ô DC 13 Đường 15A'). KHÔNG lấy 'Nơi tạm trú', 'Nơi ở hiện tại'. Không có CT07 thì bỏ."},
    {"name": "Don_DoiTuong", "desc": "Dòng 'Thuộc đối tượng' của Đơn / Phiếu cung cấp thông tin, nguyên văn (vd 'Người tốt "
     "nghiệp Trung học Cơ sở học tiếp lên trình độ Trung cấp theo quy định tại Khoản 12 Điều 15 của Nghị định số "
     "238/2025/NĐ-CP')."},
    # Mẫu 20 — 1. Thông tin về người có công.
    {"name": "NCC_HoTen", "desc": "Họ và tên NGƯỜI CÓ CÔNG ở mục '1. Thông tin về người có công' của Đơn Mẫu 20 (hoặc trên "
     "giấy chứng nhận / quyết định người có công). Hồ sơ không có người có công (đơn miễn, giảm học phí NĐ 238) thì bỏ."},
    {"name": "NCC_NgaySinh", "desc": "Ngày sinh người có công, dd/mm/yyyy."},
    {"name": "NCC_GioiTinh", "desc": "Giới tính người có công: 'Nam' hoặc 'Nữ'."},
    {"name": "NCC_SoDinhDanh", "desc": "Số CCCD/CMND người có công. Chỉ chữ số."},
    {"name": "NCC_NgayCap", "desc": "Ngày cấp CCCD người có công, dd/mm/yyyy."},
    {"name": "NCC_NoiCap", "desc": "Nơi cấp CCCD người có công, nguyên văn."},
    {"name": "NCC_DienThoai", "desc": "Số điện thoại người có công ở mục 1 Đơn Mẫu 20. Chỉ chữ số."},
    {"name": "NCC_LoaiDoiTuong", "desc": "Dòng 'Loại đối tượng người có công' (vd 'Thương binh', 'Bệnh binh', 'Người hoạt "
     "động kháng chiến bị nhiễm chất độc hóa học'), nguyên văn, KHÔNG kèm tỷ lệ."},
    {"name": "NCC_TyLeTonThuong", "desc": "Tỷ lệ tổn thương cơ thể của người có công nếu có (vd '41%')."},
    {"name": "NCC_SoHoSo", "desc": "Dòng 'Số hồ sơ' của người có công, nguyên văn."},
    {"name": "NCC_NoiQuanLy", "desc": "Dòng 'Nơi đang quản lý hồ sơ, chi trả trợ cấp', nguyên văn."},
    # Mẫu 20 — 2. Thông tin về người đề nghị (chỉ khai khi người có công đã hy sinh / từ trần).
    {"name": "DeNghi_HoTen", "desc": "Họ và tên ở mục '2. Thông tin về người đề nghị' của Đơn Mẫu 20. Mục 2 để trống hoặc "
     "không có Mẫu 20 thì bỏ toàn bộ DeNghi_*."},
    {"name": "DeNghi_NgaySinh", "desc": "Ngày sinh người đề nghị (mục 2 Mẫu 20), dd/mm/yyyy."},
    {"name": "DeNghi_GioiTinh", "desc": "Giới tính người đề nghị (mục 2 Mẫu 20): 'Nam' hoặc 'Nữ'."},
    {"name": "DeNghi_SoDinhDanh", "desc": "Số CCCD/CMND người đề nghị (mục 2 Mẫu 20). Chỉ chữ số."},
    {"name": "DeNghi_NgayCap", "desc": "Ngày cấp CCCD người đề nghị, dd/mm/yyyy."},
    {"name": "DeNghi_NoiCap", "desc": "Nơi cấp CCCD người đề nghị, nguyên văn."},
    {"name": "DeNghi_DienThoai", "desc": "Số điện thoại người đề nghị (mục 2 Mẫu 20). Chỉ chữ số."},
    {"name": "DeNghi_QuanHe", "desc": "Dòng 'Quan hệ với người có công' của người đề nghị, nguyên văn (vd 'Con đẻ')."},
    {"name": "DeNghi_QueQuan", "desc": "Quê quán người đề nghị (mục 2 Mẫu 20), object {quocGia,tinh,xa,chiTietDuoiXa}."},
    {"name": "DeNghi_NoiThuongTru", "desc": "Nơi thường trú người đề nghị (mục 2 Mẫu 20), object {quocGia,tinh,xa,"
     "chiTietDuoiXa}."},
    # Mẫu 20 — bảng "Đề nghị giải quyết chế độ ưu đãi trong giáo dục đào tạo đối với".
    {"name": "HocSinh", "desc": "Bảng 'Đề nghị giải quyết chế độ ưu đãi trong giáo dục đào tạo đối với' của Đơn Mẫu 20, MỌI "
     "dòng theo STT, mỗi item {hoTen, ngaySinh, soGiayTo, noiThuongTru, quanHe} chép NGUYÊN VĂN từng ô (soGiayTo = cột "
     "'CCCD/CMND/GKS', quanHe = 'Quan hệ với người có công'). Hồ sơ không có bảng này (đơn miễn, giảm học phí NĐ 238) thì "
     "bỏ — mapper tự lấy người học."},
    # Hình thức nhận + tài khoản (Phiếu cung cấp thông tin / Mẫu 20 / danh sách kèm quyết định).
    {"name": "NhanTroCap", "desc": "Hình thức nhận trợ cấp được TÍCH trên Đơn Mẫu 20: 'Trực tiếp' hoặc 'Tài khoản'. Không "
     "có ô tích thì bỏ."},
    {"name": "TK_So", "desc": "Số tài khoản nhận tiền ('Số tài khoản người nhận' trên Phiếu cung cấp thông tin, cột 'Số TK' "
     "của danh sách, hoặc trên Mẫu 20). Chỉ chữ số."},
    {"name": "TK_NganHang", "desc": "Ngân hàng của tài khoản nhận tiền, kèm chi nhánh nếu có (vd 'Vietcombank chi nhánh Nha "
     "Trang')."},
    {"name": "TK_ChuTaiKhoan", "desc": "Tên chủ tài khoản nhận tiền, ưu tiên Phiếu cung cấp thông tin, giữ nguyên chữ."},
    # Giấy xác nhận của cơ sở giáo dục (Mẫu 41 / Phụ lục V NĐ 238), quyết định của trường.
    {"name": "Hoc_Truong", "desc": "Tên cơ sở giáo dục người học đang theo học, viết như câu thường (vd 'Trường Cao đẳng "
     "Việt Mỹ'): 'Kính gửi' của Đơn, 'Trường' trên Phiếu, Giấy xác nhận."},
    {"name": "Hoc_Nganh", "desc": "Ngành học trên Giấy xác nhận / Phiếu (vd 'Công nghệ thông tin (UDPM)')."},
    {"name": "Hoc_TrinhDo", "desc": "Trình độ / hệ đào tạo (vd 'Trung cấp', 'Cao đẳng', 'Đại học')."},
    {"name": "Hoc_KhoaHoc", "desc": "Khóa học (vd '2025 - 2027')."},
    {"name": "Hoc_HocKy", "desc": "Học kỳ trên Giấy xác nhận (vd 'HK1')."},
    {"name": "Hoc_NamHoc", "desc": "Năm học trên Giấy xác nhận (vd '2026-2027')."},
    {"name": "QD_So", "desc": "Số quyết định phê duyệt danh sách hưởng chế độ của trường (vd '298/2026/QĐ-CĐVM-DVSV')."},
    {"name": "QD_Ngay", "desc": "Ngày ký quyết định đó, dd/mm/yyyy ('ngày 02 tháng 10 năm 2026' → '02/10/2026')."},
    {"name": "HoSo_GiayTo", "desc": "Danh sách MỌI giấy tờ có thật trong hồ sơ tải lên (thấy chính trang giấy đó), theo thứ "
     "tự xuất hiện, mỗi item {ten, loaiBan}: ten = tên giấy + số hiệu nếu có (vd 'Đơn đề nghị chi trả tiền miễn, giảm học "
     "phí (Phụ lục IV NĐ 238/2025/NĐ-CP)', 'Quyết định số 298/2026/QĐ-CĐVM-DVSV và danh sách kèm theo', 'Xác nhận thông "
     "tin về cư trú (CT07) số 002160/XN', 'Thẻ Căn cước'); loaiBan 'Bản sao chứng thực' nếu có lời chứng 'Chứng thực bản "
     "sao đúng với bản chính', 'Bản sao' nếu chỉ đóng dấu 'BẢN SAO', còn lại 'Bản chính'. Giấy lặp lại (hai bản sao cùng "
     "một bằng) chỉ ghi một lần; trang trắng không tính."},
]

FIELDS: list[dict] = [
    {**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _TRICH_LUC_FIELDS
    if field["name"] != "Don_TieuDe"
] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("Don_NgaySinh", "Don_NgayCap", "Person1_NgaySinh", "Person1_NgayCap", "NguoiNop_NgaySinh",
              "NguoiNop_NgayCap", "NCC_NgaySinh", "NCC_NgayCap", "DeNghi_NgaySinh", "DeNghi_NgayCap", "QD_Ngay"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
AREA_FACTS = ("Don_NoiThuongTru", "Person1_NoiCuTru", "NguoiNop_NoiCuTru", "Don_QueQuan", "CuTru_NoiThuongTru",
              "DeNghi_QueQuan", "DeNghi_NoiThuongTru")
for _name in AREA_FACTS:
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
for _name in ("HocSinh", "HoSo_GiayTo"):
    COMPACT_COMP_BY_NAME[_name] = "x-array"

MAX_HO_SO_ROWS = 12
MAX_HOC_SINH = 10

# Ô eForm Mẫu 20 trùng tên ô Phần I → Phần I occurrence 0, eForm occurrence 1 (người có công: fullname … identityDate;
# quê quán người đề nghị: province / district / address).
SHARED_NAMES = ("data[fullname]", "data[birthday]", "data[gender]", "data[identityNumber]", "data[identityDate]",
                "data[province]", "data[district]", "data[address]")

UI_COMP_BY_NAME = {
    **_TRICH_LUC_UI,
    "data[ghiChu]": "dom-input",
    # eForm Mẫu 20 — 1. Thông tin về người có công (ô riêng; ô trùng tên Phần I đã có ở trên).
    "data[identityAgency]": "dom-select",
    "data[textField]": "dom-input",       # Điện thoại.
    "data[la]": "dom-input",              # textarea "Loại đối tượng người có công".
    "data[tyLeTonThuong]": "dom-input",
    "data[soHoSo]": "dom-input",
    "data[noiQuanLy]": "dom-input",
    # Thông tin về người đề nghị.
    "data[fullname1]": "dom-input",
    "data[birthday1]": "dom-date",
    "data[gender1]": "dom-select",
    "data[identityNumber1]": "dom-input",
    "data[identityDate1]": "dom-date",
    "data[identityAgency1]": "dom-select",
    "data[phoneNumber1]": "dom-input",
    "data[la1]": "dom-input",             # textarea "Quan hệ với người có công".
    "data[province1]": "dom-select",      # Nơi thường trú – Tỉnh/Thành phố.
    "data[district1]": "dom-select",
    "data[address1]": "dom-input",
    # 2. Hình thức nhận trợ cấp ưu đãi.
    "data[trucTiep]": "dom-checkbox",
    "data[quaTK]": "dom-checkbox",
}
for _i in range(MAX_HO_SO_ROWS):
    UI_COMP_BY_NAME[f"data[hoSoDinhKem][{_i}][textField1]"] = "dom-input"
    UI_COMP_BY_NAME[f"data[hoSoDinhKem][{_i}][textField2]"] = "dom-input"
# Đề nghị giải quyết chế độ ưu đãi trong giáo dục đào tạo đối với (datagrid; FE tự bấm "Thêm dòng" theo chỉ số lớn nhất).
for _i in range(MAX_HOC_SINH):
    UI_COMP_BY_NAME[f"data[dataGrid][{_i}][textField1]"] = "dom-input"
    UI_COMP_BY_NAME[f"data[dataGrid][{_i}][birthday1]"] = "dom-date"
    UI_COMP_BY_NAME[f"data[dataGrid][{_i}][textField3]"] = "dom-input"
    UI_COMP_BY_NAME[f"data[dataGrid][{_i}][textArea]"] = "dom-input"
    UI_COMP_BY_NAME[f"data[dataGrid][{_i}][textField4]"] = "dom-input"
