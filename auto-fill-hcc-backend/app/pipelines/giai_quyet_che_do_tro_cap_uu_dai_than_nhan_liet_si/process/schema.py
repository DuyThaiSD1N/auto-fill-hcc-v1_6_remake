"""Compact schema cho "Giải quyết chế độ trợ cấp ưu đãi đối với thân nhân liệt sĩ" (1.010801).

LLM trả FACT NGUỒN đọc từ Bản khai tình hình thân nhân liệt sĩ (Mẫu số 05: người khai, liệt sĩ, bảng thân nhân), CCCD của
người khai, Bằng "Tổ quốc ghi công", văn bản đồng thuận, giấy khai sinh, giấy xác nhận của cơ sở giáo dục, giấy xác nhận
khuyết tật, giấy xác nhận thu nhập Mẫu 47. Mapper map sang Form.io theo "Mapping_TTHC_CheDoThanNhanLietSi_BoNoiVu.xlsx":
- Form.io #1 cùng tập data[...] với 1.010828 (Phần I, Phần II, bảng "Hồ sơ kèm theo gồm") cộng "Ghi chú"; prefix Don_* /
  Person1_* / NguoiNop_* giữ như 1.010828 để dùng lại mapper + neo tài khoản (Don_* = người khai Mẫu 05).
- Form.io #2 eForm Mẫu 05: người khai dùng LẠI tên ô của Phần I (fullname, birthday, gender, identityNumber,
  identityDate, province, address, phoneNumber) → ``occurrence`` 1; ô riêng: identityAgency (chọn), village (quê quán),
  province1/village1/address1 (thường trú), moiQH, liệt sĩ fullname1/ngayHS/province2/village2/address2/soBang/
  quyetDinhSo/ngayCap, bảng dataGrid[i][hoVaTen, ngayNSinh, soCCCD, moiQHdt, nttt, hoanCanh].
"""

from app.pipelines.cap_trich_luc_sao_ho_so_nguoi_co_cong.process.schema import UI_COMP_BY_NAME as _TRICH_LUC_UI
from app.pipelines.cap_trich_luc_sao_ho_so_nguoi_co_cong.process.schema import FIELDS as _TRICH_LUC_FIELDS

_DESC = {
    "Don_HoTen": "Họ và tên NGƯỜI KHAI — dòng 'Họ và tên' đầu Bản khai tình hình thân nhân liệt sĩ (Mẫu số 05), người ký "
    "'Người khai'. KHÔNG lấy liệt sĩ, KHÔNG lấy thân nhân khác trong bảng.",
    "Don_NgaySinh": "Dòng 'Ngày tháng năm sinh' của người khai trên Mẫu 05, dd/mm/yyyy.",
    "Don_GioiTinh": "Dòng 'Nam/Nữ' của người khai trên Mẫu 05: 'Nam' hoặc 'Nữ'.",
    "Don_SoDinhDanh": "Dòng 'CCCD/CMND số' của người khai trên Mẫu 05. Chỉ chữ số.",
    "Don_NgayCap": "'Ngày cấp' cùng dòng CCCD của người khai trên Mẫu 05, dd/mm/yyyy.",
    "Don_NoiCap": "'Nơi cấp' cùng dòng CCCD của người khai trên Mẫu 05, nguyên văn (vd 'Cục Cảnh sát QLHC về TTXH').",
    "Don_NoiThuongTru": "Dòng 'Nơi thường trú' của người khai trên Mẫu 05, object {quocGia,tinh,xa,chiTietDuoiXa} theo địa "
    "danh HIỆN HÀNH ghi trên giấy (vd 'Thôn Đông, xã Mẫu, tỉnh Mẫu' → chiTietDuoiXa 'Thôn Đông').",
    "Don_DienThoai": "Dòng 'Số điện thoại' của người khai trên Mẫu 05, chỉ chữ số.",
    "Person1_HoTen": "Họ, chữ đệm và tên trên CCCD / thẻ căn cước CỦA NGƯỜI KHAI (cùng họ tên / số với Mẫu 05).",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "Don_QueQuan", "desc": "Dòng 'Quê quán' của người khai trên Mẫu 05 theo địa danh MỚI, object {quocGia,tinh,"
     "xa,chiTietDuoiXa}: 'xã A, huyện B, tỉnh C (nay là xã D, tỉnh E)' → tinh 'E', xa 'Xã D'."},
    {"name": "Don_QueQuanCu", "desc": "Phần địa danh CŨ của dòng 'Quê quán' người khai, chép nguyên văn phần trước '(nay là "
     "…)' (vd 'xã A, huyện B, tỉnh C'). Quê quán không ghi '(nay là …)' thì bỏ field."},
    {"name": "Don_QuanHe", "desc": "Dòng 'Mối quan hệ với liệt sĩ' của người khai trên Mẫu 05, nguyên văn (vd 'Con đẻ')."},
    {"name": "LietSi_HoTen", "desc": "Họ và tên LIỆT SĨ: Bằng 'Tổ quốc ghi công' ('Liệt sĩ: …'), rồi dòng 'Họ và tên liệt "
     "sĩ' của Mẫu 05. Giữ chữ in hoa như trên giấy."},
    {"name": "LietSi_NgayHySinh", "desc": "Ngày hy sinh của liệt sĩ, dd/mm/yyyy ('hy sinh ngày 05 tháng 9 năm 2024' → "
     "'05/09/2024'): Bằng 'Tổ quốc ghi công', Mẫu 05."},
    {"name": "LietSi_QueQuan", "desc": "Quê quán / nguyên quán của LIỆT SĨ theo địa danh MỚI, object {quocGia,tinh,xa,"
     "chiTietDuoiXa}: Bằng 'Tổ quốc ghi công' ('Nguyên quán'), dòng 'Quê quán' dưới tên liệt sĩ ở Mẫu 05."},
    {"name": "LietSi_QueQuanCu", "desc": "Địa danh CŨ của quê quán liệt sĩ khi Mẫu 05 ghi '(trước đây: …)' hoặc '(nay là "
     "…)', chép nguyên văn phần địa danh cũ (vd 'xã A, huyện B, tỉnh C'). Không có thì bỏ field."},
    {"name": "LietSi_SoBang", "desc": "Số Bằng 'Tổ quốc ghi công' ('Bằng số: …'), giữ nguyên chữ số 0 đầu (vd '01234')."},
    {"name": "LietSi_SoQuyetDinh", "desc": "Số Quyết định cấp Bằng, đủ ký hiệu (vd '1234/QĐ-TTg')."},
    {"name": "LietSi_NgayQuyetDinh", "desc": "Ngày của Quyết định cấp Bằng 'Tổ quốc ghi công', dd/mm/yyyy ('Theo Quyết định "
     "số … ngày 15 tháng 10 năm 2026'). KHÔNG lấy ngày chứng thực bản sao, ngày hy sinh."},
    {"name": "ThanNhan", "desc": "Bảng 'Liệt sĩ có những thân nhân sau' của Mẫu 05, MỌI dòng theo đúng thứ tự STT (kể cả "
     "dòng sang trang sau). Mỗi item {hoTen, ngaySinh, soGiayTo, moiQuanHe, noiThuongTru, hoanCanh}, chép NGUYÊN VĂN từng "
     "ô: ngaySinh như trên giấy ('1949' hoặc '20/07/1955'); soGiayTo cột 'Số CCCD/CMND/GKS' ('Không có', 'GKS số 25, "
     "quyển 01/2012'); noiThuongTru cả khi ghi 'Đã chết tháng 5/1982'; hoanCanh cột 'Hoàn cảnh hiện tại'. Bỏ dòng trống."},
    {"name": "HoSo_GiayTo", "desc": "Danh sách giấy tờ CÓ THẬT trong hồ sơ tải lên (thấy chính trang giấy đó), theo thứ tự "
     "xuất hiện, mỗi item {ten, loaiBan}: ten = tên giấy + số hiệu + người liên quan (vd 'Văn bản đồng thuận về việc xác "
     "định người có công nuôi liệt sĩ Trần Văn A', 'Bản sao chứng thực Giấy khai sinh số 25, quyển số 01/2012 – Lê Thị "
     "B', 'Giấy xác nhận khuyết tật số hiệu 11635.000123 – Lê Văn C', 'Giấy xác nhận thu nhập (Mẫu số 47) số 12/GXN-UBND "
     "– Lê Văn C'); loaiBan 'Bản sao chứng thực' nếu có lời chứng 'Chứng thực bản sao đúng với bản chính', còn lại 'Bản "
     "chính'. Không liệt kê Bản khai Mẫu 05, Bằng 'Tổ quốc ghi công', CCCD (mapper tự thêm)."},
    {"name": "Bang_ChungThuc", "desc": "'có' nếu Bằng 'Tổ quốc ghi công' là bản sao có lời chứng 'Chứng thực bản sao đúng "
     "với bản chính'; không có lời chứng thì 'không'. Không có Bằng trong hồ sơ thì bỏ field."},
]

FIELDS: list[dict] = [
    {**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _TRICH_LUC_FIELDS
    if field["name"] != "Don_TieuDe"
] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("Don_NgaySinh", "Don_NgayCap", "Person1_NgaySinh", "Person1_NgayCap", "NguoiNop_NgaySinh",
              "NguoiNop_NgayCap", "LietSi_NgayHySinh", "LietSi_NgayQuyetDinh"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("Don_NoiThuongTru", "Person1_NoiCuTru", "NguoiNop_NoiCuTru", "Don_QueQuan", "LietSi_QueQuan"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
for _name in ("ThanNhan", "HoSo_GiayTo"):
    COMPACT_COMP_BY_NAME[_name] = "x-array"

MAX_HO_SO_ROWS = 10
MAX_THAN_NHAN = 15

# Ô người khai eForm Mẫu 05 trùng tên ô Phần I → Phần I occurrence 0, eForm occurrence 1.
SHARED_NAMES = ("data[fullname]", "data[birthday]", "data[gender]", "data[identityNumber]", "data[identityDate]",
                "data[province]", "data[address]", "data[phoneNumber]")

UI_COMP_BY_NAME = {
    **_TRICH_LUC_UI,
    "data[ghiChu]": "dom-input",
    # eForm Mẫu 05 — 1. Thông tin người khai (ô riêng; ô trùng tên Phần I đã có ở trên).
    "data[identityAgency]": "dom-select",
    "data[village]": "dom-select",       # Quê quán – Phường/xã.
    "data[province1]": "dom-select",     # Nơi thường trú – Tỉnh/thành phố.
    "data[village1]": "dom-select",
    "data[address1]": "dom-input",
    "data[moiQH]": "dom-input",
    # 2. Thông tin về liệt sĩ.
    "data[fullname1]": "dom-input",
    "data[ngayHS]": "dom-date",
    "data[province2]": "dom-select",
    "data[village2]": "dom-select",
    "data[address2]": "dom-input",
    "data[soBang]": "dom-input",
    "data[quyetDinhSo]": "dom-input",
    "data[ngayCap]": "dom-date",
}
for _i in range(MAX_HO_SO_ROWS):
    UI_COMP_BY_NAME[f"data[hoSoDinhKem][{_i}][textField1]"] = "dom-input"
    UI_COMP_BY_NAME[f"data[hoSoDinhKem][{_i}][textField2]"] = "dom-input"
# 3. Liệt sĩ có những thân nhân sau (datagrid; FE tự bấm "Thêm dòng" theo chỉ số lớn nhất).
for _i in range(MAX_THAN_NHAN):
    UI_COMP_BY_NAME[f"data[dataGrid][{_i}][hoVaTen]"] = "dom-input"
    UI_COMP_BY_NAME[f"data[dataGrid][{_i}][ngayNSinh]"] = "dom-date"
    UI_COMP_BY_NAME[f"data[dataGrid][{_i}][soCCCD]"] = "dom-input"
    UI_COMP_BY_NAME[f"data[dataGrid][{_i}][moiQHdt]"] = "dom-input"
    UI_COMP_BY_NAME[f"data[dataGrid][{_i}][nttt]"] = "dom-input"
    UI_COMP_BY_NAME[f"data[dataGrid][{_i}][hoanCanh]"] = "dom-input"
