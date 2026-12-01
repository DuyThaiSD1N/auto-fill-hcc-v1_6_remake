"""Facts nguồn cho "Quảng Trị - Thu hồi Giấy chứng nhận đã cấp lần đầu không đúng quy định" (1.012818).

Form Form.io bước 1 CÙNG TEMPLATE với giao đất, chuyển mục đích Quảng Trị (file Mapping_ThuHoiGCN, sheet "Mapping eform"
trùng khít tập data[...]) nên dùng chung UI_COMP_BY_NAME và bộ facts, viết lại mô tả theo hồ sơ thu hồi:
- chủ hồ sơ = người ký Đơn đề nghị thu hồi (có thể đứng thứ hai trên Giấy chứng nhận), thông tin cá nhân theo CCCD / Đơn;
- vợ/chồng = người còn lại đứng tên mục I Giấy chứng nhận (số CMND 9 số in trên đó vẫn dùng — hồ sơ không có CCCD người
  này);
- thửa đất theo Giấy chứng nhận; địa chỉ thửa chép NGUYÊN VĂN Giấy chứng nhận, kèm phần "nay là …" Đơn ghi thêm;
- nội dung yêu cầu = nguyên văn đoạn đề nghị thu hồi / hủy của Đơn.
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người viết và ký Đơn đề nghị thu hồi / hủy Giấy chứng nhận ('Tôi tên là …', chữ "
    "ký 'Chủ sử dụng đất'). Chép theo CCCD của đúng người nếu có (giữ chữ IN HOA như thẻ), rồi Đơn. Không lấy người đứng "
    "đầu Giấy chứng nhận nếu người đó không ký Đơn, không lấy chủ Giấy chứng nhận bị trùng thửa được nhắc trong Đơn.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, Đơn ('Sinh ngày 2/3/1950' -> '02/03/1950'). "
    "KHÔNG lấy 'Năm sinh' trên Giấy chứng nhận.",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — CCCD, danh xưng 'ông' / 'bà' gắn với chính người đó trên Giấy chứng "
    "nhận. Không suy từ tên.",
    "ChuHoSo_SoDinhDanh": "Số CCCD 12 số HIỆN TẠI của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Đơn ('CC/CCCD số'). KHÔNG lấy số CMND 9 "
    "số cũ in trên Giấy chứng nhận.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD HIỆN TẠI của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: mặt sau CCCD, Đơn "
    "('cấp ngày'). KHÔNG lấy ngày cấp CMND / ngày cấp Giấy chứng nhận.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD HIỆN TẠI của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp (CCCD, Đơn). Không lấy nơi cấp "
    "CMND trên Giấy chứng nhận. Không có thì bỏ field.",
    "ChuHoSo_NoiCuTru": "NƠI THƯỜNG TRÚ HIỆN TẠI của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: CCCD, rồi Đơn ('Địa "
    "chỉ thường trú'). Giữ thôn/tổ trong chiTietDuoiXa. KHÔNG lấy địa chỉ cũ trên Giấy chứng nhận, không lấy địa chỉ thửa.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ nếu Đơn / giấy tờ có ghi, chỉ chữ số.",
    "VoChong_HoTen": "Họ tên người CÒN LẠI cùng đứng tên ở mục 'I. Người sử dụng đất' của Giấy chứng nhận ('Hộ ông …', "
    "'Và bà …') — người KHÔNG phải chủ hồ sơ. Chép đúng chữ trên giấy. Giấy chứng nhận chỉ một người thì bỏ field.",
    "VoChong_SoDinhDanh": "Số giấy tờ của người ở VoChong_HoTen, chỉ chữ số: CCCD của người đó nếu có, không thì số CMND in "
    "trên Giấy chứng nhận ('Số CMND: 060 123 456' -> '060123456').",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN đoạn đề nghị của Đơn — câu bắt đầu bằng '… đề nghị các cấp có thẩm quyền thu "
    "hồi/hủy …' đến hết câu đó (số vào sổ, số phát hành, ngày cấp, diện tích, mục đích). Không tóm tắt, không thêm tên thủ "
    "tục, không chép đoạn cam kết.",
    "ThuaDat_SoThua": "Số thửa đất bị đề nghị thu hồi Giấy chứng nhận: 'Thửa đất số' mục II Giấy chứng nhận / ký hiệu sơ đồ "
    "thửa (vd 'RSX 45/1200' -> '45'), rồi Đơn. Chỉ số.",
    "ThuaDat_SoTo": "Số tờ bản đồ: 'Tờ bản đồ' mục II Giấy chứng nhận, rồi Đơn ('bản đồ: 01'). Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT chép NGUYÊN VĂN mục II Giấy chứng nhận ('Địa chỉ thửa đất: …'), một dòng chữ, giữ "
    "địa danh cũ (thị trấn, huyện, tỉnh cũ). Không có Giấy chứng nhận thì lấy phần địa chỉ đầu của Đơn. KHÔNG phải nơi cư "
    "trú.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "ThuaDat_DiaChiHienNay", "desc": "Địa chỉ thửa đất theo địa danh MỚI mà Đơn ghi thêm sau chữ 'nay là' / 'nay "
     "thuộc' (vd 'thôn 3, xã Hòa Bình, tỉnh Lào Cai'), chép nguyên văn phần sau chữ đó. Không có thì bỏ field."},
]

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
# Địa chỉ thửa là chữ nguyên văn Giấy chứng nhận (địa danh cũ), không tách cấp.
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
