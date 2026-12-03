"""Facts nguồn cho "Quảng Trị - Thu hồi Giấy chứng nhận đã cấp không đúng quy định" (1.012791).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file
Mapping_ThuHoiGCN_KienNghi_NhamDacDat_DVC_QuangTri_KV6, sheet "Mapping eform" trùng khít tập data[...]) nên dùng chung
UI_COMP_BY_NAME và bộ facts của giao đất, chuyển mục đích Quảng Trị, viết lại mô tả theo hồ sơ thu hồi:
- chủ hồ sơ = NGƯỜI KIẾN NGHỊ ký Văn bản kiến nghị (người sử dụng đất đứng tên Giấy chứng nhận); thông tin cá nhân theo
  thứ tự CCCD → Văn bản kiến nghị → Giấy chứng nhận (sheet "Ma trận đa nguồn");
- vợ/chồng = người còn lại đứng tên mục 1 Giấy chứng nhận; chủ thửa liền kề, người ký biên bản ranh giới, cán bộ đo đạc
  không giữ vai nào;
- thửa đất (số thửa, số tờ) theo Giấy chứng nhận → Văn bản kiến nghị → Mảnh trích đo; địa chỉ thửa theo địa danh MỚI của
  Văn bản kiến nghị / Mảnh trích đo, Giấy chứng nhận (địa danh cũ) chỉ khi không có;
- nội dung yêu cầu = nguyên văn mục "Đề nghị cơ quan có thẩm quyền" của Văn bản kiến nghị.
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_KHONG_LAY_NGUOI_KHAC = (
    "KHÔNG lấy chủ thửa liền kề / chủ Giấy chứng nhận bị chồng lấn được nhắc trong văn bản, người ký Biên bản xác định ranh "
    "giới, cán bộ đo đạc, người ký Giấy chứng nhận / Mảnh trích đo, tài khoản đang đăng nhập."
)

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = NGƯỜI KIẾN NGHỊ, người viết và ký Văn bản kiến nghị / Đơn đề nghị thu hồi Giấy "
    "chứng nhận (mục 'Thông tin người kiến nghị' — 'Họ và tên', chữ ký 'Người kiến nghị'), là người sử dụng đất đứng tên "
    "trên Giấy chứng nhận. Chép theo CCCD của đúng người nếu có, rồi Văn bản kiến nghị; giữ chữ IN HOA nếu giấy in hoa. "
    + _KHONG_LAY_NGUOI_KHAC,
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, rồi Văn bản kiến nghị — nhãn 'Năm sinh' / 'Sinh "
    "ngày' mà ghi ĐỦ ngày, tháng, năm ('Năm sinh: 03/12/2003') thì lấy; chỉ có năm thì bỏ field. KHÔNG lấy 'sinh năm' trên "
    "Giấy chứng nhận.",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — CCCD, mục 'Giới tính' của Văn bản kiến nghị, danh xưng 'Ông' / 'Bà' "
    "gắn với chính người đó trên Giấy chứng nhận. Không suy từ tên.",
    "ChuHoSo_SoDinhDanh": "Số định danh / CCCD 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Văn bản kiến nghị ('Số định danh cá "
    "nhân / CCCD'), rồi Giấy chứng nhận / Mảnh trích đo ('Căn cước công dân số', 'CCCD') của đúng người. KHÔNG lấy số CMND "
    "9 số cũ.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: mặt sau CCCD, Văn bản kiến "
    "nghị ('Ngày cấp'). KHÔNG lấy ngày cấp Giấy chứng nhận, ngày ký văn bản, ngày đo đạc, ngày lập biên bản.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp: cơ quan cấp trên CCCD, 'Nơi cấp' của Văn "
    "bản kiến nghị. KHÔNG lấy cơ quan cấp Giấy chứng nhận. Không có thì bỏ field.",
    "ChuHoSo_NoiCuTru": "NƠI THƯỜNG TRÚ HIỆN TẠI của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: CCCD ('Nơi cư trú'), "
    "rồi Văn bản kiến nghị ('Địa chỉ thường trú / nơi ở hiện tại'). Giữ thôn/tổ/số nhà trong chiTietDuoiXa. KHÔNG lấy địa "
    "chỉ thường trú cũ trên Giấy chứng nhận (địa danh trước sắp xếp, còn cấp huyện), KHÔNG lấy địa chỉ thửa đất.",
    "ChuHoSo_DienThoai": "Số điện thoại liên hệ của CHỦ HỒ SƠ ('Số điện thoại liên hệ' trên Văn bản kiến nghị), chỉ chữ số "
    "('0386 203 212' -> '0386203212').",
    "ChuHoSo_Email": "Email của CHỦ HỒ SƠ nếu Văn bản kiến nghị ghi địa chỉ email thật; 'Không', để trống -> bỏ field.",
    "VoChong_HoTen": "Họ tên người CÒN LẠI cùng đứng tên ở mục '1. Người sử dụng đất' của Giấy chứng nhận ('Ông … và vợ Bà "
    "…') — người KHÔNG phải chủ hồ sơ. Chép đúng chữ trên giấy. Giấy chứng nhận chỉ một người thì bỏ field. "
    + _KHONG_LAY_NGUOI_KHAC,
    "VoChong_SoDinhDanh": "Số giấy tờ của người ở VoChong_HoTen, chỉ chữ số: CCCD của người đó nếu có, không thì số CMND / "
    "CCCD in trên Giấy chứng nhận ('Số CMND: 060 123 456' -> '060123456').",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN đoạn đề nghị của Văn bản kiến nghị — mục 'Đề nghị cơ quan có thẩm quyền' (vd 'Xem "
    "xét, kiểm tra, xác minh và thực hiện thu hồi Giấy chứng nhận số phát hành … và cấp lại Giấy chứng nhận …') đến hết "
    "đoạn đó, gồm số phát hành, số vào sổ, diện tích, thửa, tờ. Văn bản không có mục riêng thì chép câu '… đề nghị … thu "
    "hồi / hủy … Giấy chứng nhận …'. Không tóm tắt, không thêm tên thủ tục, không chép mục 'Nội dung kiến nghị và căn cứ', "
    "không chép đoạn cam đoan.",
    "ThuaDat_SoThua": "Số thửa đất của Giấy chứng nhận bị đề nghị thu hồi: 'Thửa đất số' mục 2 Giấy chứng nhận, rồi Văn bản "
    "kiến nghị mục 2, Mảnh trích đo. Chỉ số. KHÔNG lấy số thửa liền kề / thửa bị chồng lấn / thửa giáp ranh.",
    "ThuaDat_SoTo": "Số tờ bản đồ của thửa đó: 'Tờ bản đồ số' Giấy chứng nhận, rồi Văn bản kiến nghị, Mảnh trích đo ('Tờ bản "
    "đồ địa chính số'). Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT theo địa danh HIỆN NAY, một dòng chữ: 'Địa chỉ thửa đất' mục 2 Văn bản kiến nghị "
    "(chỉ phần địa chỉ, BỎ phần trong ngoặc '(địa chỉ ghi trên Giấy chứng nhận: …)'), rồi 'Địa chỉ' trên Mảnh trích đo / "
    "Biên bản xác định ranh giới. Giấy ghi 'A (nay là B)' thì lấy B. Chỉ có Giấy chứng nhận thì bỏ field (dùng "
    "ThuaDat_DiaChiTrenGcn). KHÔNG phải nơi cư trú.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "ThuaDat_DiaChiTrenGcn", "desc": "Địa chỉ thửa đất chép NGUYÊN VĂN mục 2 c) 'Địa chỉ' của Giấy chứng nhận (giữ "
     "địa danh cũ: tổ dân phố, phường, thành phố, tỉnh cũ), một dòng chữ. Không có Giấy chứng nhận thì bỏ field."},
]

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
# Địa chỉ thửa là một dòng chữ (địa danh mới của Văn bản kiến nghị, hoặc nguyên văn Giấy chứng nhận), không tách cấp.
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
