"""Facts nguồn cho "Quảng Trị - Cấp đổi Giấy chứng nhận …" do đo đạc lại, ranh giới không đổi (1.117058).

Form Form.io bước 1 (file Mapping_CapDoiGCN_DoDacLai_Mau16_NhamDacDat_DVC_QuangTri_KV6, sheet "Mapping") cùng bộ ô Phần I
người nộp / Phần II chủ hồ sơ / noidungyeucaugiaiquyet với các thủ tục đất đai Quảng Trị nhưng KHÔNG có khối eform vợ/chồng
+ thửa đất (data[test1] / [test2] / [diaChiThuaDat] / [test4] / [test5]) → UI_COMP_BY_NAME bỏ các ô đó, facts bỏ VoChong_*
và ThuaDat_DiaChi. Giữ số tờ / số thửa chỉ để ghép nội dung yêu cầu khi Đơn thiếu mục II.

Thứ tự ưu tiên của file mapping: ① CCCD ② Đơn Mẫu 16 (+ Bảng 16a) ③ Giấy chứng nhận ④ mảnh trích đo. Giấy chứng nhận đã cấp
ghi địa chỉ người sử dụng đất theo địa danh CŨ (vd "huyện Đông Hưng, tỉnh Thái Bình") → chỉ đối chiếu, nơi cư trú lấy CCCD /
Đơn. Đơn, Giấy chứng nhận, mảnh trích đo chỉ ghi "sinh năm" → ngày sinh chỉ lấy CCCD.
"""

from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.schema import FIELDS as _BASE_FIELDS
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.schema import UI_COMP_BY_NAME as _BASE_UI

# Ô eform vợ/chồng + thửa đất của các thủ tục đất đai Quảng Trị khác — form 1.117058 không có.
EFORM_KHONG_CO = ("data[test1]", "data[test2]", "data[diaChiThuaDat]", "data[test4]", "data[test5]")
UI_COMP_BY_NAME = {name: comp for name, comp in _BASE_UI.items() if name not in EFORM_KHONG_CO}

_BO_FACTS = {"VoChong_HoTen", "VoChong_SoDinhDanh", "ThuaDat_DiaChi"}

_KHONG_LAY = (
    "KHÔNG lấy người đo vẽ / kiểm tra / giám đốc ký mảnh trích đo, người ký Giấy chứng nhận, chủ thửa liền kề, tài khoản "
    "dịch vụ công đang đăng nhập."
)

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất ở mục 'I. Người sử dụng đất, chủ sở hữu tài sản gắn liền với đất' "
    "của Đơn đăng ký biến động Mẫu số 16 ('Tên: NHÂM ĐẮC ĐẠT, sinh năm 2003' → chỉ lấy họ tên), cũng là người đứng tên Giấy "
    "chứng nhận ('Ông: …'), mảnh trích đo ('Người sử dụng đất'), dòng 1 Bảng 16a. Chép theo CCCD của đúng người nếu có "
    "(giữ chữ IN HOA như giấy), rồi Đơn, Giấy chứng nhận; bỏ danh xưng và phần ', sinh năm …'. " + _KHONG_LAY,
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD ('Ngày, tháng, năm sinh'), giấy ủy quyền ('Sinh "
    "ngày'). Đơn Mẫu 16, Bảng 16a, Giấy chứng nhận, mảnh trích đo chỉ ghi 'sinh năm' → không đủ; chỉ có năm thì bỏ field.",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — CCCD ('Giới tính'), danh xưng 'Ông' / 'Bà' trước tên trên Giấy chứng "
    "nhận. Không suy từ tên.",
    "ChuHoSo_SoDinhDanh": "Số định danh / CCCD 12 số HIỆN TẠI của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Đơn mục I 'Giấy tờ nhân "
    "thân/pháp nhân' ('Số định danh cá nhân 034203010212'), Bảng 16a, Giấy chứng nhận ('Căn cước công dân số'), mảnh trích "
    "đo. KHÔNG lấy số seri / số vào sổ / mã Giấy chứng nhận, số mảnh trích đo.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD HIỆN TẠI của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: mặt sau CCCD ('Ngày, "
    "tháng, năm cấp / Date of issue'), giấy ủy quyền. KHÔNG lấy ngày hết hạn thẻ, ngày cấp Giấy chứng nhận, ngày lập mảnh "
    "trích đo, ngày ký Đơn. Không có CCCD thì bỏ field.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp: cơ quan cấp in trên CCCD (thẻ căn cước mẫu "
    "2024 in 'BỘ CÔNG AN' → 'Bộ Công an'; thẻ CCCD gắn chip ký 'Cục Cảnh sát quản lý hành chính về trật tự xã hội'). KHÔNG "
    "lấy cơ quan cấp Giấy chứng nhận, 'Kính gửi' của Đơn. Không có thì bỏ field.",
    "ChuHoSo_NoiCuTru": "NƠI CƯ TRÚ HIỆN TẠI của CHỦ HỒ SƠ theo địa danh MỚI, object {quocGia,tinh,xa,chiTietDuoiXa}: CCCD "
    "('Nơi cư trú'), rồi Đơn mục I 'Địa chỉ' / Bảng 16a 'Địa chỉ' ('Thôn Trưng Trắc B, xã Đông Quan, tỉnh Hưng Yên' → tinh "
    "'Hưng Yên', xa 'Xã Đông Quan', chiTietDuoiXa 'Thôn Trưng Trắc B'). Bỏ cấp huyện cũ. KHÔNG lấy địa chỉ người sử dụng "
    "đất trên Giấy chứng nhận (địa danh CŨ, vd '…, huyện Đông Hưng, tỉnh Thái Bình') khi CCCD / Đơn có địa chỉ; KHÔNG lấy "
    "địa chỉ thửa đất, 'Kính gửi', nơi ký đơn.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ: Đơn mục I 'Điện thoại liên hệ (nếu có)', chỉ chữ số ('0386 203 212' → "
    "'0386203212'). Không ghi thì bỏ field.",
    "ChuHoSo_Email": "Email ở Đơn mục I 'Hộp thư điện tử (nếu có)' nếu có địa chỉ thật; '…' / để trống thì bỏ field.",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN toàn bộ mục 'II. Nội dung biến động' của Đơn đăng ký biến động Mẫu số 16, ĐỦ mọi "
    "đoạn theo thứ tự (vd 'Đề nghị cấp đổi Giấy chứng nhận do có nhu cầu đo đạc xác định lại kích thước các cạnh, diện tích "
    "thửa đất số 142, tờ bản đồ số 28, … Ranh giới thửa đất không thay đổi; diện tích theo Giấy chứng nhận 150,0 m², theo "
    "Mảnh trích đo số 171/TĐ-2026 ngày 02/12/2026 là 151,4 m².' + 'Có nhu cầu cấp mới Giấy chứng nhận.'), nối các đoạn bằng "
    "dấu cách. Không tóm tắt, không thêm tên thủ tục, không chép mục III, IV, đoạn cam đoan, hướng dẫn kê khai.",
    "ThuaDat_SoThua": "Số thửa đất: 'Thửa đất số' trên Giấy chứng nhận, rồi mảnh trích đo, Đơn mục II ('thửa đất số …'). "
    "Chỉ số. KHÔNG lấy số thửa liền kề, số seri Giấy chứng nhận.",
    "ThuaDat_SoTo": "Số tờ bản đồ của thửa đó: 'Tờ bản đồ số' trên Giấy chứng nhận, rồi mảnh trích đo, Đơn. Chỉ số.",
}

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])}
                      for field in _BASE_FIELDS if field["name"] not in _BO_FACTS]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
