"""Facts nguồn cho "Quảng Trị - Đăng ký, cấp GCN đối với thửa đất có diện tích tăng thêm do thay đổi ranh giới" (1.012781).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file
Mapping_DangKyBienDong_TangDienTich_NhanCQ_MotPhanThua_NhamDacDat_DVC_QuangTri_KV6, sheet "Mapping" trùng khít tập data[...])
nên dùng chung UI_COMP_BY_NAME và bộ facts của giao đất, chuyển mục đích Quảng Trị, viết lại mô tả theo hồ sơ diện tích tăng
thêm (sheet "Chú giải nguồn"):
- chủ hồ sơ = người sử dụng đất đứng tên mục 1 Đơn Mẫu 18 (bên NHẬN chuyển quyền, người đứng tên Giấy chứng nhận thửa gốc);
  thông tin cá nhân CCCD → Đơn → Giấy chứng nhận → Hợp đồng chuyển nhượng (Bên B có ngày sinh, ngày cấp đầy đủ);
- vợ/chồng = người còn lại cùng đứng tên thửa gốc; bên chuyển nhượng (Bên A) và vợ/chồng của bên đó KHÔNG giữ vai nào;
- thửa đất = thửa GỐC đăng ký biến động (Giấy chứng nhận → Mảnh trích đo → Đơn), KHÔNG lấy thửa của bên chuyển nhượng;
  địa chỉ thửa theo địa danh MỚI của Mảnh trích đo / Đơn, Giấy chứng nhận (địa danh cũ) chỉ khi không có;
- nội dung yêu cầu = nguyên văn mục "2. Nội dung biến động" của Đơn Mẫu 18 (đủ các đoạn).
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_KHONG_LAY_NGUOI_KHAC = (
    "KHÔNG lấy bên chuyển nhượng / tặng cho (Bên A) và vợ/chồng của bên đó, chủ thửa liền kề, người ký Biên bản xác định "
    "ranh giới, cán bộ đo đạc, công chứng viên, người ký Giấy chứng nhận / Mảnh trích đo / giấy xác nhận của UBND, tài khoản "
    "đang đăng nhập."
)

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất đứng tên mục '1. Người sử dụng đất …' của Đơn đăng ký biến động "
    "Mẫu số 18 ('a) Tên: Ông …'), là BÊN NHẬN chuyển nhượng (Bên B của hợp đồng) và người đứng tên Giấy chứng nhận của thửa "
    "gốc. Chép theo CCCD của đúng người nếu có, rồi Đơn; giữ chữ IN HOA nếu giấy in hoa, bỏ danh xưng 'Ông'/'Bà' và phần "
    "', sinh năm …'. " + _KHONG_LAY_NGUOI_KHAC,
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, rồi Hợp đồng chuyển nhượng phần Bên B ('sinh ngày "
    "03/12/2003'). Đơn và Giấy chứng nhận chỉ ghi 'sinh năm' → không đủ; chỉ có năm thì bỏ field.",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — CCCD, danh xưng 'Ông' / 'Bà' gắn với chính người đó trên Đơn, Giấy chứng "
    "nhận, hợp đồng. Không suy từ tên.",
    "ChuHoSo_SoDinhDanh": "Số định danh / CCCD 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Đơn mục 1.b ('Căn cước công dân số'), "
    "Giấy chứng nhận mục 1, Hợp đồng phần Bên B ('Căn cước số'). KHÔNG lấy số của Bên A, số phát hành / số vào sổ Giấy chứng "
    "nhận, số công chứng.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: mặt sau CCCD, rồi Hợp đồng "
    "phần Bên B ('… cấp ngày 01/07/2026'). KHÔNG lấy ngày cấp Giấy chứng nhận, ngày công chứng, ngày ký Đơn, ngày đo đạc.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp: cơ quan cấp trên CCCD, Hợp đồng phần Bên B "
    "('do Cục Cảnh sát … cấp'). KHÔNG lấy cơ quan cấp Giấy chứng nhận, Văn phòng công chứng. Không có thì bỏ field.",
    "ChuHoSo_NoiCuTru": "NƠI THƯỜNG TRÚ HIỆN TẠI của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: CCCD ('Nơi cư trú'), "
    "rồi Đơn mục 1.c ('Địa chỉ' — giấy ghi 'A (nay là B)' thì lấy B), Hợp đồng phần Bên B ('Thường trú tại'). Giữ thôn/tổ/số "
    "nhà trong chiTietDuoiXa, bỏ cấp huyện cũ. KHÔNG lấy địa chỉ cũ trên Giấy chứng nhận, KHÔNG lấy địa chỉ thửa đất.",
    "ChuHoSo_DienThoai": "Số điện thoại liên hệ của CHỦ HỒ SƠ (Đơn mục 1.d 'Điện thoại liên hệ'), chỉ chữ số "
    "('0386 203 212' -> '0386203212').",
    "ChuHoSo_Email": "Email của CHỦ HỒ SƠ (Đơn mục 1.d 'Hộp thư điện tử'); 'Không', để trống -> bỏ field.",
    "VoChong_HoTen": "Họ tên người CÒN LẠI cùng đứng tên với chủ hồ sơ ở mục 1 của Đơn ('Ông … và vợ Bà …') hoặc mục 1 Giấy "
    "chứng nhận của THỬA GỐC — người KHÔNG phải chủ hồ sơ. Chủ hồ sơ đứng tên một mình thì bỏ field. KHÔNG lấy vợ/chồng của "
    "bên chuyển nhượng (Bên A ghi 'Và vợ là bà …' trong hợp đồng). " + _KHONG_LAY_NGUOI_KHAC,
    "VoChong_SoDinhDanh": "Số giấy tờ của người ở VoChong_HoTen, chỉ chữ số: CCCD của người đó nếu có, không thì số CMND / CCCD "
    "in trên Đơn / Giấy chứng nhận thửa gốc.",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN toàn bộ mục '2. Nội dung biến động' của Đơn đăng ký biến động Mẫu số 18, ĐỦ mọi "
    "đoạn theo thứ tự (vd 'Nhận chuyển nhượng quyền sử dụng một phần thửa đất số 143 … Đăng ký hợp phần diện tích nhận "
    "chuyển nhượng vào thửa đất số 142 … Có nhu cầu cấp mới Giấy chứng nhận.'), nối các đoạn bằng dấu cách. Không tóm tắt, "
    "không thêm tên thủ tục, không chép mục 3 'Giấy tờ liên quan …', không chép chú thích chân trang, không chép đoạn cam "
    "đoan.",
    "ThuaDat_SoThua": "Số thửa đất GỐC đăng ký biến động (thửa của chủ hồ sơ được tăng diện tích): 'Thửa đất số' mục 2 Giấy "
    "chứng nhận đã cấp của chủ hồ sơ, rồi 'Thửa đất số' trên Mảnh trích đo, rồi Đơn ('hợp … vào thửa đất số 142'). Chỉ số. "
    "KHÔNG lấy số thửa của bên chuyển nhượng (thửa bị tách một phần, vd 143, 143a), thửa liền kề.",
    "ThuaDat_SoTo": "Số tờ bản đồ của thửa gốc đó: 'Tờ bản đồ số' Giấy chứng nhận, rồi Mảnh trích đo, Đơn. Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT GỐC theo địa danh HIỆN NAY, một dòng chữ: 'Địa chỉ' trên Mảnh trích đo bản đồ địa "
    "chính (vd 'Tổ dân phố 5, phường Đồng Hới, tỉnh Quảng Trị'), rồi Đơn mục 2, Biên bản xác định ranh giới. Giấy ghi 'A (nay "
    "là B)' thì lấy B. Chỉ có Giấy chứng nhận thì bỏ field (dùng ThuaDat_DiaChiTrenGcn). KHÔNG phải nơi cư trú, KHÔNG lấy địa "
    "chỉ của Văn phòng công chứng.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "ThuaDat_DiaChiTrenGcn", "desc": "Địa chỉ thửa đất gốc chép NGUYÊN VĂN mục 2 'Địa chỉ' của Giấy chứng nhận đã "
     "cấp cho chủ hồ sơ (giữ địa danh cũ: tổ dân phố, phường, thành phố, tỉnh cũ), một dòng chữ. Không có thì bỏ field."},
]

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
# Địa chỉ thửa là một dòng chữ (địa danh mới của Mảnh trích đo / Đơn, hoặc nguyên văn Giấy chứng nhận), không tách cấp.
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
