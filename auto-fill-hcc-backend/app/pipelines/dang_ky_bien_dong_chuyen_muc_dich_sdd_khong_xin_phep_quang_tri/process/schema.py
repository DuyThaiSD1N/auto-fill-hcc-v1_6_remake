"""Facts nguồn cho "Quảng Trị - Đăng ký biến động chuyển mục đích sử dụng đất không phải xin phép cơ quan nhà nước có thẩm
quyền" (1.013992).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file Mapping_DangKyBienDong_ChuyenMucDich_Mau18, sheet
"ĐK biến động CMĐ - Mẫu 18" trùng khít tập data[...]: Phần I người nộp, Phần II chủ hồ sơ, noidungyeucaugiaiquyet, eform
test1/test2/diaChiThuaDat/test4/test5) nên dùng chung UI_COMP_BY_NAME và tên facts của giao đất, chuyển mục đích Quảng Trị
(1.013949), viết lại mô tả theo file mapping của thủ tục này (hồ sơ mẫu Agribank):
- chủ hồ sơ có thể là TỔ CHỨC: tên pháp nhân + mã số doanh nghiệp theo Đơn mục 1.a / 1.b, trụ sở theo Đơn mục 1.c; ngày
  cấp / nơi cấp chỉ khi có giấy đăng ký doanh nghiệp của ĐÚNG mã số (số ĐKKD cũ ở mục IV Giấy chứng nhận không dùng);
- người nộp = người được giới thiệu trong Giấy giới thiệu ("Trân trọng giới thiệu đồng chí") hoặc bên được ủy quyền cá nhân;
  quyết định ủy quyền nội bộ cho chức danh (Giám đốc chi nhánh) không phải người nộp;
- số tờ / số thửa / địa chỉ thửa theo số MỚI ở trang bổ sung Giấy chứng nhận ("thay đổi từ số thửa 53 tờ bản đồ số 49 thành
  số thửa 112, tờ bản đồ số 114"), địa danh mới (bỏ quận cũ);
- người đứng tên trang 1 Giấy chứng nhận là chủ CŨ đã chuyển nhượng → không phải vợ/chồng, không phải chủ hồ sơ.
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Tên CHỦ HỒ SƠ = người sử dụng đất ở mục '1. … a) Tên' của Đơn đăng ký biến động (Mẫu số 18), cũng là "
    "người sử dụng đất HIỆN TẠI trên Giấy chứng nhận (trang 'Những thay đổi sau khi cấp' / trang bổ sung). TỔ CHỨC (ngân "
    "hàng, công ty, hợp tác xã…): chép đúng tên pháp nhân như Đơn mục 1.a, vd 'Ngân hàng Nông nghiệp và Phát triển Nông "
    "thôn Việt Nam' — không thay bằng tên chi nhánh ở tiêu đề công văn / giấy giới thiệu. Cá nhân: theo CCCD của đúng "
    "người (giữ chữ IN HOA như thẻ), rồi Đơn; bỏ 'ông', 'bà'. KHÔNG lấy người ký Đơn (Giám đốc), người được giới thiệu / "
    "được ủy quyền, người đứng tên trang 1 Giấy chứng nhận đã chuyển nhượng cho người khác, tài khoản đang đăng nhập.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ cá nhân, dd/mm/yyyy, theo CCCD. Chủ hồ sơ là tổ chức, hoặc giấy chỉ "
    "ghi năm sinh → BỎ field.",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ cá nhân: Nam/Nữ theo CCCD hoặc danh xưng Ông/Bà gắn với chính người đó. Tổ "
    "chức → BỎ field. Không suy từ tên.",
    "ChuHoSo_SoDinhDanh": "Số giấy tờ của CHỦ HỒ SƠ ở Đơn mục '1. … b) Giấy tờ nhân thân/pháp nhân', chỉ chữ số. Tổ chức: mã "
    "số doanh nghiệp / số quyết định thành lập (vd '0100686174'); trang bổ sung Giấy chứng nhận ghi 'thay đổi MSDN từ <cũ> "
    "thành <mới>' → số MỚI. KHÔNG lấy mã chi nhánh in trên con dấu ('M.S.C.N: 0100686174-580'), số ĐKKD cũ. Cá nhân: số "
    "CCCD 12 số (CCCD, Đơn), không lấy CMND 9 số cũ trên Giấy chứng nhận.",
    "ChuHoSo_NgayCap": "Ngày cấp của ĐÚNG giấy tờ ở ChuHoSo_SoDinhDanh, dd/mm/yyyy: cá nhân — mặt sau CCCD; tổ chức — Giấy "
    "chứng nhận đăng ký doanh nghiệp mang ĐÚNG mã số đó có trong hồ sơ. Ngày cấp gắn với số đăng ký CŨ (vd mục IV Giấy chứng "
    "nhận 'Giấy chứng nhận ĐKKD số 0106000160 … cấp ngày 04/2/1997') KHÔNG dùng. Không có → BỎ field. KHÔNG lấy ngày ký "
    "Đơn, ngày cấp Giấy chứng nhận.",
    "ChuHoSo_NoiCap": "Nơi cấp của ĐÚNG giấy tờ ở ChuHoSo_SoDinhDanh, cùng nguồn với ngày cấp: cá nhân — CCCD ('Cục Cảnh sát "
    "quản lý hành chính về trật tự xã hội', 'Bộ Công an'); tổ chức — cơ quan cấp giấy đăng ký doanh nghiệp mang ĐÚNG mã số "
    "đó. Cơ quan cấp số đăng ký CŨ ('do Sở Kế hoạch và Đầu tư thành phố Hà Nội cấp' kèm số 0106000160) KHÔNG dùng → BỎ field.",
    "ChuHoSo_NoiCuTru": "Địa chỉ / TRỤ SỞ của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: Đơn mục '1. … c) Địa chỉ' "
    "(vd 'Số 02 Láng Hạ, phường Giảng Võ, thành phố Hà Nội.' → chiTietDuoiXa 'Số 02 Láng Hạ', xa 'Giảng Võ', tinh 'Hà Nội'), "
    "đối chiếu trang bổ sung Giấy chứng nhận ('địa chỉ trụ sở: …'). Cá nhân: 'Nơi thường trú' trên CCCD, rồi Đơn. Địa chỉ "
    "CŨ ở mục IV Giấy chứng nhận ('Nhà số 2, Láng Hạ, Q. Ba Đình') không dùng khi Đơn có địa chỉ mới. KHÔNG lấy địa chỉ thửa "
    "đất, địa chỉ chi nhánh, nơi được cử đến.",
    "ChuHoSo_DienThoai": "Số điện thoại ở Đơn mục '1. … d) Điện thoại liên hệ', chỉ chữ số (bỏ dấu chấm, dấu cách).",
    "ChuHoSo_Email": "Email ở Đơn mục 1.d 'Hộp thư điện tử' khi có địa chỉ thật; '……', để trống → bỏ field.",
    "NguoiNop_HoTen": "Họ tên NGƯỜI ĐI NỘP thay chủ hồ sơ, CHỈ khi hồ sơ có: GIẤY GIỚI THIỆU của tổ chức ('Trân trọng giới "
    "thiệu đồng chí: HÀ VĂN PHÚC' → người được giới thiệu), hoặc giấy / hợp đồng ủy quyền cho một CÁ NHÂN (bên được ủy "
    "quyền). Quyết định ủy quyền NỘI BỘ cho chức danh ('ủy quyền thường xuyên cho … Giám đốc Chi nhánh'), người ký Đơn / giấy "
    "giới thiệu (Giám đốc), Tổng Giám đốc ký quyết định KHÔNG phải người nộp. Không có thì BỎ field. Giữ chữ như trên giấy.",
    "NguoiNop_NgaySinh": "Ngày sinh đầy đủ của NGƯỜI NỘP ở NguoiNop_HoTen, dd/mm/yyyy: 'Sinh ngày' trên giấy giới thiệu / "
    "giấy ủy quyền, CCCD của người đó. Chỉ có năm thì bỏ field.",
    "NguoiNop_GioiTinh": "Giới tính NGƯỜI NỘP: Nam/Nữ theo CCCD của người đó hoặc danh xưng Ông/Bà. 'đồng chí' trên giấy giới "
    "thiệu KHÔNG cho biết giới tính → bỏ field.",
    "NguoiNop_SoDinhDanh": "Số CCCD 12 số của NGƯỜI NỘP, chỉ chữ số: 'Số CCCD' trên giấy giới thiệu / giấy ủy quyền, thẻ CCCD "
    "của người đó.",
    "NguoiNop_NgayCap": "Ngày cấp CCCD của NGƯỜI NỘP, dd/mm/yyyy, cùng dòng với NguoiNop_SoDinhDanh ('Cấp ngày: …' trên giấy "
    "giới thiệu, mặt sau CCCD).",
    "NguoiNop_NoiCap": "Nơi cấp CCCD của NGƯỜI NỘP, cùng dòng với số và ngày cấp ('Nơi cấp: CCSQLHC TTXH' → chép nguyên chữ "
    "viết tắt; mặt sau CCCD).",
    "NguoiNop_NoiCuTru": "NƠI THƯỜNG TRÚ của NGƯỜI NỘP, object {quocGia,tinh,xa,chiTietDuoiXa}: 'Nơi thường trú' trên CCCD "
    "của người đó, 'Địa chỉ' ở mục bên được ủy quyền. Giấy giới thiệu không ghi nơi ở → bỏ field. KHÔNG lấy trụ sở tổ chức, "
    "nơi được cử đến, địa chỉ thửa đất.",
    "NguoiNop_DienThoai": "Số điện thoại của CHÍNH người nộp nếu giấy giới thiệu / ủy quyền ghi; không lấy số ở Đơn mục 1.d.",
    "NguoiNop_Email": "Email của CHÍNH người nộp nếu giấy tờ ghi; không tự tạo.",
    "VoChong_HoTen": "Họ tên VỢ/CHỒNG cùng đứng tên người sử dụng đất với chủ hồ sơ CÁ NHÂN (người thứ hai ở Đơn mục 1, 'và "
    "vợ bà …' trên Giấy chứng nhận). Chủ hồ sơ là tổ chức → BỎ. Người đứng tên trang 1 Giấy chứng nhận đã chuyển nhượng "
    "(mục IV 'Chuyển nhượng cho …') là chủ CŨ, không phải vợ/chồng. Không có thì bỏ field.",
    "VoChong_SoDinhDanh": "Số CCCD 12 số của đúng người ở VoChong_HoTen, chỉ chữ số. KHÔNG lấy CMND của chủ cũ trên Giấy "
    "chứng nhận.",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN mục '2. Nội dung biến động' của Đơn Mẫu 18 (vd '- Chuyển mục đích sử dụng đất từ "
    "Đất ở tại đô thị thành Đất thương mại, dịch vụ.'; nhiều ý thì giữ dấu '-' đầu mỗi ý). Không có Đơn thì nội dung đề "
    "nghị của công văn đề nghị ('Điều chỉnh mục đích sử dụng đất từ … sang …'). Không tóm tắt, không thêm tên thủ tục, "
    "không lấy 'Lý do công tác' của giấy giới thiệu, trích yếu công văn của UBND; bỏ dòng chấm chấm trống.",
    "ThuaDat_SoThua": "Số thửa đất HIỆN TẠI: trang bổ sung / 'Những thay đổi sau khi cấp' của Giấy chứng nhận ghi đổi số hiệu "
    "('Số hiệu thửa đất thay đổi từ số thửa 53 tờ bản đồ số 49 thành số thửa 112, tờ bản đồ số 114' → '112'; số viết tay "
    "sửa cạnh số cũ cũng là số mới), rồi 'Thửa đất số' trên Giấy chứng nhận, công văn đề nghị, Đơn. Chỉ số. KHÔNG lấy số "
    "phát hành ('BE 123456'), số vào sổ cấp GCN ('CH 01234').",
    "ThuaDat_SoTo": "Số tờ bản đồ HIỆN TẠI: cùng câu đổi số hiệu ở trang bổ sung Giấy chứng nhận ('… thành số thửa 112, tờ "
    "bản đồ số 114' → '114'), rồi 'tờ bản đồ số' trên Giấy chứng nhận, công văn đề nghị, Đơn. Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT theo địa danh HIỆN TẠI, object {quocGia,tinh,xa,chiTietDuoiXa}: mục 'Địa chỉ' thửa "
    "đất trên Giấy chứng nhận kết hợp trang thay đổi ('Tên phường thay đổi từ phường An Khê, quận Thanh Khê thành phường An "
    "Khê') → bỏ quận / huyện cũ: '353 Trường Chinh, Phường An Khê, Quận Thanh Khê, Đà Nẵng' → chiTietDuoiXa '353 Trường "
    "Chinh', xa 'An Khê', tinh 'Đà Nẵng'; rồi 'Địa chỉ thửa đất' của công văn đề nghị. KHÔNG phải trụ sở / nơi cư trú.",
}

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
