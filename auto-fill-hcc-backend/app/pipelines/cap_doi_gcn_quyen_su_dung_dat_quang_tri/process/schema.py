"""Facts nguồn cho "Quảng Trị - Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất" (1.012783).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file Mapping_CapDoiGCN_DVC_QuangTri, sheet
"Cấp đổi GCN - Quảng Trị" trùng khít tập data[...]: Phần I người nộp, Phần II chủ hồ sơ, noidungyeucaugiaiquyet, eform
test1/test2/diaChiThuaDat/test4/test5) nên dùng chung UI_COMP_BY_NAME và bộ facts của đính chính GCN Quảng Trị (cũng nguồn
Đơn đăng ký biến động Mẫu 18), viết lại mô tả theo hồ sơ cấp đổi:
- chủ hồ sơ = người sử dụng đất ở Đơn mục I; dòng "Tên" có thể ghi kèm số CMND cũ ("Phạm thị Lan CMTND số 125.123.456")
  → chỉ lấy tên; số CCCD / ngày cấp / nơi cấp là của thẻ HIỆN TẠI (mục I "Giấy tờ nhân thân", số mới ở mục II, thẻ CCCD);
- địa chỉ chủ hồ sơ: Đơn mục I "Địa chỉ" (thường để trống) → CCCD "Nơi thường trú" (địa danh cũ, đổi sang địa danh mới);
- vợ/chồng: khối người thứ hai ở Đơn mục I, hoặc Giấy chứng nhận cấp cho hai vợ chồng; trống thì bỏ;
- nội dung yêu cầu = nguyên văn mục II; thửa đất chỉ theo Giấy chứng nhận (Đơn Mẫu 18 không có số tờ / số thửa).
"""

from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.schema import FIELDS as _BASE_FIELDS
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất đứng ĐẦU ở mục 'I. Người sử dụng đất, chủ sở hữu tài sản gắn "
    "liền với đất' của Đơn đăng ký biến động (Mẫu số 18). Dòng 'Tên' hay ghi kèm số CMND cũ ('Phạm thị Lan CMTND số "
    "125.123.456') → CHỈ lấy họ tên ('Phạm thị Lan'). Chép theo CCCD của đúng người nếu có (giữ chữ IN HOA như thẻ), rồi "
    "Đơn, Giấy chứng nhận; bỏ 'Hộ', 'ông', 'bà'. Không lấy bên được ủy quyền, tài khoản đang đăng nhập.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD ('Ngày sinh'), giấy ủy quyền ('Sinh ngày'). Đơn "
    "Mẫu 18 không có ngày sinh, Giấy chứng nhận chỉ ghi 'năm sinh' → không đủ, bỏ field nếu không có nguồn khác.",
    "ChuHoSo_SoDinhDanh": "Số CCCD/căn cước 12 số HIỆN TẠI của CHỦ HỒ SƠ, chỉ chữ số: thẻ CCCD ('Số / No.', đối chiếu MRZ "
    "mặt sau), Đơn mục I 'Giấy tờ nhân thân/pháp nhân' ('CCCD số: 027159001234'), số MỚI ở mục II ('thay đổi từ số CMTND: "
    "<cũ> thành CCCD: <mới>' → <mới>). KHÔNG lấy số CMND 9 số cũ ghi cạnh tên, ở mục II hay trên Giấy chứng nhận.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD HIỆN TẠI của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: mặt sau thẻ "
    "('Ngày, tháng, năm'), giấy ủy quyền. KHÔNG lấy ngày cấp Giấy chứng nhận ('Giấy chứng nhận số … cấp ngày 21/8/2015' ở "
    "mục IV), ngày cấp CMND cũ, ngày làm đơn.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD HIỆN TẠI của CHỦ HỒ SƠ: thẻ CCCD gắn chip ký 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH "
    "VỀ TRẬT TỰ XÃ HỘI' → 'Cục Cảnh sát quản lý hành chính về trật tự xã hội'; thẻ căn cước mới → 'Bộ Công an'. KHÔNG lấy "
    "cơ quan cấp Giấy chứng nhận, 'Kính gửi' của Đơn.",
    "ChuHoSo_NoiCuTru": "NƠI CƯ TRÚ HIỆN TẠI của CHỦ HỒ SƠ theo địa danh MỚI, object {quocGia,tinh,xa,chiTietDuoiXa}: mục "
    "'Địa chỉ' ở Đơn mục I (lấy phần '(nay là …)' nếu có); Đơn để trống thì 'Nơi thường trú' trên CCCD (địa danh cũ, bỏ cấp "
    "huyện: 'Khu 3, Vũ Ninh, Thành phố Bắc Ninh, Bắc Ninh' → tinh 'Bắc Ninh', xa 'Phường Vũ Ninh', chiTietDuoiXa 'Khu 3'), "
    "rồi địa chỉ người sử dụng đất trên Giấy chứng nhận. KHÔNG lấy địa chỉ thửa đất, 'Kính gửi', địa danh nơi ký đơn "
    "('B.N., ngày …').",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ: Đơn mục I 'Điện thoại liên hệ' ('0.912.345.678' → '0912345678'), "
    "chỉ chữ số. Không ghi thì bỏ field.",
    "ChuHoSo_Email": "Email ở Đơn mục I 'Hộp thư điện tử' nếu có địa chỉ thật; '…' / để trống thì bỏ field.",
    "VoChong_HoTen": "Họ tên VỢ/CHỒNG cùng đứng tên người sử dụng đất: khối người THỨ HAI ở Đơn mục I (dòng 'Tên' thứ hai), "
    "hoặc Giấy chứng nhận cấp cho hai vợ chồng ('Ông A và vợ bà B'). Theo CCCD của người đó nếu có (giữ chữ IN HOA như "
    "thẻ); bỏ 'ông', 'bà'. Khối người thứ hai để trống và Giấy chứng nhận chỉ đứng tên một người thì BỎ field — không suy "
    "vợ/chồng từ CCCD khác trong hồ sơ.",
    "VoChong_SoDinhDanh": "Số CCCD 12 số của đúng người ở VoChong_HoTen, chỉ chữ số (thẻ CCCD, Đơn khối người thứ hai). "
    "KHÔNG lấy CMND 9 số cũ.",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN mục 'II. Nội dung biến động' của Đơn (vd 'có nhu cầu cấp đổi Giấy chứng nhận thay "
    "đổi từ số CMTND: 125 123 456 thành CCCD: 027159001234'; nhiều ý thì giữ dấu '-' đầu mỗi ý). Bỏ dòng chấm chấm trống, "
    "nét gạch chéo. Không tóm tắt, không thêm tên thủ tục.",
    "ThuaDat_SoThua": "Số thửa đất: 'Thửa đất số' trên Giấy chứng nhận, rồi mảnh trích đo. Chỉ số. Đơn Mẫu 18 không ghi thì "
    "bỏ field. KHÔNG lấy số phát hành Giấy chứng nhận ('AD 012345'), số vào sổ.",
    "ThuaDat_SoTo": "Số tờ bản đồ: 'Tờ bản đồ số' trên Giấy chứng nhận, rồi mảnh trích đo. Chỉ số. KHÔNG lấy 'SĐC: Q05-T012' "
    "(quyển/trang sổ địa chính), số phát hành Giấy chứng nhận.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT, object {quocGia,tinh,xa,chiTietDuoiXa}: trang 'Những thay đổi sau khi cấp' của Giấy "
    "chứng nhận ('Đổi tên địa chỉ thửa đất thành …'), rồi mục 'Địa chỉ' thửa đất trang 1 Giấy chứng nhận, mảnh trích đo. Hồ "
    "sơ không có Giấy chứng nhận thì bỏ field — KHÔNG lấy 'Địa chỉ' người sử dụng đất, nơi thường trú trên CCCD.",
}

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _BASE_FIELDS]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
