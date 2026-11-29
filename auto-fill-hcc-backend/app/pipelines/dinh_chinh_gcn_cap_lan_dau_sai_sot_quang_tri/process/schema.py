"""Facts nguồn cho "Quảng Trị - Đính chính Giấy chứng nhận đã cấp lần đầu có sai sót" (1.012796).

Form Form.io bước 1 CÙNG TEMPLATE với giao đất, chuyển mục đích Quảng Trị (file Mapping_DinhChinhGCN, sheet "Mapping
eform" trùng khít tập data[...]) nên dùng chung UI_COMP_BY_NAME và bộ facts, chỉ viết lại mô tả các facts mà hồ sơ đính
chính đọc khác: thông tin người lấy theo CCCD (Giấy chứng nhận còn ghi CMND cũ / tên sai), vợ/chồng lấy TÊN ĐÚNG (tên
sai trên Giấy chứng nhận chính là nội dung đề nghị đính chính), nội dung yêu cầu chép nguyên mục "Nội dung biến động".
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất đứng ĐẦU ở mục 'I. Người sử dụng đất' của Đơn đăng ký biến động "
    "(người viết đơn đầu tiên). Chép theo CCCD của đúng người nếu có (giữ chữ IN HOA như thẻ), rồi Đơn. Người đứng sau "
    "('và bà …') là vợ/chồng, KHÔNG phải chủ hồ sơ. Không lấy bên được ủy quyền, không lấy tài khoản đang đăng nhập.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, giấy ủy quyền ('Sinh ngày'), giấy chứng nhận kết "
    "hôn. Đơn, Giấy chứng nhận chỉ ghi 'Sinh năm' → không đủ.",
    "ChuHoSo_SoDinhDanh": "Số CCCD/căn cước 12 số HIỆN TẠI của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Đơn ('Căn cước số'), giấy ủy "
    "quyền. KHÔNG lấy số CMND 9 số cũ in trên Giấy chứng nhận.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD HIỆN TẠI của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: mặt sau CCCD, Đơn "
    "('Cấp ngày'), giấy ủy quyền. Giấy tờ cũ (giấy kết hôn) ghi ngày cấp thẻ trước khi đổi → không dùng khi CCCD/Đơn có "
    "ngày khác. KHÔNG lấy ngày cấp CMND trên Giấy chứng nhận.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD HIỆN TẠI của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp (mặt sau thẻ căn cước mới ghi "
    "'BỘ CÔNG AN'; thẻ CCCD gắn chip cũ ghi 'Cục Cảnh sát quản lý hành chính về trật tự xã hội').",
    "ChuHoSo_NoiCuTru": "NƠI CƯ TRÚ của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: ưu tiên 'Nơi cư trú' trên CCCD "
    "của chính người đó (mặt sau thẻ căn cước), rồi mục 'Địa chỉ' của Đơn, giấy ủy quyền ('Cùng nơi thường trú'). Giữ tổ "
    "dân phố/thôn trong chiTietDuoiXa. KHÔNG lấy địa chỉ thửa đất, không lấy địa chỉ cũ trên Giấy chứng nhận.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ: Đơn mục 'Điện thoại liên hệ', chỉ chữ số.",
    "VoChong_HoTen": "Họ tên VỢ/CHỒNG cùng đứng tên người sử dụng đất (người thứ 2 ở mục I của Đơn: 'và bà …'), theo TÊN "
    "ĐÚNG trên CCCD / Đơn (giữ chữ IN HOA như thẻ). Giấy chứng nhận đang ghi tên SAI (đó là nội dung đề nghị đính chính) "
    "→ KHÔNG lấy tên trên Giấy chứng nhận. Không có thì bỏ field.",
    "VoChong_SoDinhDanh": "Số CCCD 12 số của VỢ/CHỒNG, chỉ chữ số (CCCD, Đơn, giấy ủy quyền). KHÔNG lấy CMND 9 số cũ trên "
    "Giấy chứng nhận.",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN mục 'II. Nội dung biến động' của Đơn đăng ký biến động (mọi gạch đầu dòng, giữ "
    "dấu '-' đầu mỗi ý, vd '-Đính chính chữ hộ: từ … thành … - Đính chính tên đệm của bà …: Từ … thành …'). Không tóm "
    "tắt, không thêm tên thủ tục.",
    "ThuaDat_SoThua": "Số thửa đất: 'Thửa đất số' trên Giấy chứng nhận, rồi Đơn / đơn cam kết. Chỉ số.",
    "ThuaDat_SoTo": "Số tờ bản đồ: 'Tờ bản đồ số' trên Giấy chứng nhận, rồi Đơn / đơn cam kết. Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT theo địa danh HIỆN TẠI, object {quocGia,tinh,xa,chiTietDuoiXa}: trang 'Những thay "
    "đổi sau khi cấp' của Giấy chứng nhận ('Đổi tên địa chỉ thửa đất thành …'), đơn cam kết ('Địa chỉ thửa đất'), rồi mục "
    "'Địa chỉ thửa đất' trang 1 Giấy chứng nhận (địa danh cũ). KHÔNG phải nơi cư trú.",
}

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
