"""Facts nguồn cho "Quảng Trị - Đăng ký biến động chuyển nhượng, thừa kế, tặng cho QSDĐ" (1.013831).

Form Form.io bước 1 CÙNG TEMPLATE với giao đất, chuyển mục đích Quảng Trị (file Mapping_DangKyBienDong_ChuyenNhuong, sheet
"Mapping DKBD chuyển nhượng" trùng khít tập data[...]) nên dùng chung UI_COMP_BY_NAME và bộ facts, viết lại mô tả theo hồ
sơ biến động: chủ hồ sơ = bên nhận chuyển quyền (Đơn mục 1.1), vợ/chồng = Đơn mục 1.4, người nộp = bên được ủy quyền,
nội dung yêu cầu = nguyên văn mục 2 Đơn, thửa đất theo Giấy chứng nhận + địa danh mới ở hợp đồng ('Nay là …').
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = BÊN NHẬN chuyển nhượng / tặng cho / thừa kế đứng đầu mục '1.1 Tên' của Đơn đăng ký "
    "biến động (= 'BÊN NHẬN CHUYỂN NHƯỢNG (BÊN B): Ông …' của hợp đồng, '[04] Người nộp thuế' tờ khai lệ phí trước bạ). "
    "KHÔNG lấy bên chuyển nhượng, người đứng tên trên Giấy chứng nhận cũ, bên được ủy quyền.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, tờ khai lệ phí trước bạ '[05]', tờ khai TNCN "
    "'[11.4]'. Hợp đồng / giấy ủy quyền chỉ ghi 'Sinh năm' → không đủ.",
    "ChuHoSo_SoDinhDanh": "Số CCCD/căn cước 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD, hợp đồng (Bên B 'Căn cước số'), giấy ủy "
    "quyền, Đơn mục 1.2, tờ khai '[07]'.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: CCCD, hợp đồng / giấy ủy "
    "quyền ('do Bộ Công an cấp ngày …').",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp ('do Bộ Công an cấp' -> 'Bộ Công an').",
    "ChuHoSo_NoiCuTru": "NƠI THƯỜNG TRÚ của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: CCCD, hợp đồng / giấy ủy "
    "quyền ('Nơi thường trú' của Bên B), Đơn mục 1.3, tờ khai '[08]–[10]'. Lấy địa danh HIỆN HÀNH (tỉnh mới) khi nguồn "
    "lệch. KHÔNG lấy địa chỉ thửa đất.",
    "ChuHoSo_DienThoai": "Số điện thoại liên hệ trên Đơn mục '1.7 Điện thoại liên hệ', rồi tờ khai lệ phí trước bạ '[11]'. "
    "Chỉ chữ số.",
    "NguoiNop_HoTen": "Họ tên BÊN ĐƯỢC ỦY QUYỀN ('Bằng giấy này chúng tôi ủy quyền cho: Ông …'), CHỈ khi hồ sơ có giấy ủy "
    "quyền. Không có thì BỎ field.",
    "NguoiNop_NgaySinh": "Ngày sinh đầy đủ của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy (CCCD). Giấy ủy quyền chỉ ghi 'Sinh năm' → bỏ.",
    "NguoiNop_DienThoai": "Số điện thoại ghi riêng cho BÊN ĐƯỢC ỦY QUYỀN (CCCD, giấy ủy quyền). Không lấy số mục 1.7 Đơn.",
    "VoChong_HoTen": "Họ tên người thứ hai bên nhận chuyển quyền — Đơn mục '1.4 Tên' = 'Và vợ là bà …' / 'Và chồng là ông "
    "…' của Bên B hợp đồng. KHÔNG lấy vợ/chồng bên chuyển nhượng. Không có thì bỏ field.",
    "VoChong_SoDinhDanh": "Số CCCD 12 số của người ở VoChong_HoTen (Đơn mục 1.5, hợp đồng, giấy ủy quyền), chỉ chữ số.",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN mục '2. Nội dung biến động' của Đơn đăng ký biến động ĐẦU TIÊN (giữ gạch đầu dòng "
    "'-', vd '- Nhận chuyển nhượng quyền sử dụng đất số: … - Tôi có nhu cầu …'). Không tóm tắt, không gộp Đơn thửa khác.",
    "ThuaDat_SoThua": "Số thửa của thửa ghi trên Đơn đầu tiên: 'Thửa đất số' trên Giấy chứng nhận của thửa đó, rồi hợp "
    "đồng, tờ khai. Giữ số 0 đầu như trên giấy ('01').",
    "ThuaDat_SoTo": "Số tờ bản đồ của thửa đó: Giấy chứng nhận ('tờ bản đồ số'), hợp đồng, tờ khai. Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT theo địa danh HIỆN HÀNH, object {quocGia,tinh,xa,chiTietDuoiXa}: hợp đồng ('(Nay là "
    "Thôn …, xã …, tỉnh …)'), tờ khai lệ phí trước bạ mục 1.2, tờ khai TNCN '[20.3]–[20.5]'; Giấy chứng nhận cũ (thôn, "
    "xã, huyện, tỉnh trước sắp xếp) chỉ dùng khi không có nguồn mới. KHÔNG phải nơi cư trú.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "ThuaDat_ThuaKhac", "desc": "Hồ sơ có NHIỀU thửa (nhiều Đơn / Giấy chứng nhận): liệt kê các thửa CÒN LẠI dạng "
     "'thửa <số> tờ <số> (GCN <số phát hành>)', nối '; '. Chỉ một thửa thì bỏ field."},
]

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
