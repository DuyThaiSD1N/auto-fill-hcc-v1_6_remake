"""Facts nguồn cho "Quảng Trị - Đăng ký thay đổi biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất"
(1.011442).

Form Form.io bước 1 CÙNG TEMPLATE với giao đất, chuyển mục đích Quảng Trị (file Mapping_DangKyThayDoiBPBD_NguyenDucTho, sheet
"Mapping eform" trùng khít tập data[...]) nên dùng chung UI_COMP_BY_NAME và bộ facts, viết lại mô tả theo hồ sơ thay đổi
thế chấp:
- chủ hồ sơ = BÊN BẢO ĐẢM: người sử dụng đất trên Giấy chứng nhận, bên ủy quyền, người ký ô "BÊN BẢO ĐẢM" của Phiếu 02a —
  KHÔNG phải ngân hàng đứng tên "Người yêu cầu đăng ký" ở Phiếu mục 1 (số điện thoại, mã số thuế ở mục đó là của ngân hàng);
- người nộp = bên được ủy quyền; thông tin người lấy theo CCCD trước giấy ủy quyền viết tay (ngày cấp lệch → theo CCCD);
- nội dung thay đổi theo Phiếu mục 2 (hợp đồng bảo đảm, văn bản căn cứ) + mục 3 (thông tin trước đây / nay sửa lại là);
- địa chỉ thửa chép NGUYÊN VĂN mục "Tại:" của Giấy chứng nhận (địa danh cũ), số tờ giữ cả chữ ("7P").
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = BÊN BẢO ĐẢM: người sử dụng đất đứng tên Giấy chứng nhận ('Hộ ông …', 'Ông/Bà …'), "
    "BÊN ỦY QUYỀN ở giấy ủy quyền, người ký ô 'BÊN BẢO ĐẢM' của Phiếu yêu cầu. Chép theo CCCD của đúng người (giữ chữ IN HOA "
    "như thẻ), bỏ 'Hộ', 'ông', 'bà'. KHÔNG lấy ngân hàng / chi nhánh / phòng giao dịch ở Phiếu mục '1. Người yêu cầu đăng "
    "ký', giám đốc ký Phiếu, bên được ủy quyền, tài khoản đang đăng nhập.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy, theo CCCD ('Ngày sinh / Date of birth', đối chiếu MRZ). "
    "Giấy ủy quyền chỉ ghi 'Năm sinh' → không đủ.",
    "ChuHoSo_SoDinhDanh": "Số CCCD 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD ('Số / No.'), giấy ủy quyền mục 'I. BÊN ỦY QUYỀN – Số "
    "CMND(CCCD)'. KHÔNG lấy mã số thuế / mã chi nhánh ngân hàng ('0100686174-546').",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy: mặt sau CCCD ('Ngày, tháng, năm'), rồi giấy ủy quyền mục I "
    "('cấp ngày'). Hai nguồn lệch → theo CCCD. KHÔNG lấy ngày cấp Giấy chứng nhận, ngày chứng thực.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ: thẻ CCCD gắn chip ký 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT "
    "TỰ XÃ HỘI' → 'Cục Cảnh sát quản lý hành chính về trật tự xã hội'; thẻ căn cước mới → 'Bộ Công an'. Giấy ủy quyền để "
    "trống nơi cấp thì theo CCCD.",
    "ChuHoSo_NoiCuTru": "NƠI THƯỜNG TRÚ của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: 'Nơi thường trú / Place of "
    "residence' trên CCCD của chính người đó ('Thôn Đông Sơn, Lạc Vệ, Tiên Du, Bắc Ninh' → chiTietDuoiXa 'Thôn Đông Sơn', "
    "xa 'Lạc Vệ', tinh 'Bắc Ninh'; bỏ cấp huyện), rồi 'Địa chỉ' bên ủy quyền ở giấy ủy quyền. KHÔNG lấy địa chỉ ngân hàng "
    "ở Phiếu mục 1, địa chỉ thửa đất.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHÍNH bên bảo đảm (cá nhân) nếu giấy tờ ghi: Phiếu mục 1 KHI người yêu cầu đăng "
    "ký là bên bảo đảm, giấy ủy quyền. Số điện thoại / fax của ngân hàng (người yêu cầu là tổ chức tín dụng, bên nhận bảo "
    "đảm) KHÔNG phải của chủ hồ sơ → bỏ field.",
    "ChuHoSo_Email": "Email của CHÍNH bên bảo đảm nếu giấy tờ ghi địa chỉ thật; email ngân hàng không lấy.",
    "NguoiNop_HoTen": "Họ tên BÊN ĐƯỢC ỦY QUYỀN ('II. BÊN ĐƯỢC ỦY QUYỀN – Họ tên'), CHỈ khi hồ sơ có giấy / hợp đồng ủy quyền "
    "cho cá nhân. Chép theo CCCD của người đó (giữ chữ IN HOA như thẻ). Không có ủy quyền thì BỎ field.",
    "NguoiNop_NgaySinh": "Ngày sinh đầy đủ của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy, theo CCCD của người đó. Giấy ủy quyền chỉ ghi "
    "năm → không đủ.",
    "NguoiNop_GioiTinh": "Giới tính BÊN ĐƯỢC ỦY QUYỀN: Nam/Nữ theo CCCD ('Giới tính / Sex') của người đó.",
    "NguoiNop_SoDinhDanh": "Số CCCD 12 số của BÊN ĐƯỢC ỦY QUYỀN, chỉ chữ số: CCCD của người đó, giấy ủy quyền mục II.",
    "NguoiNop_NgayCap": "Ngày cấp CCCD của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy: mặt sau CCCD của người đó ('Ngày, tháng, năm'), "
    "rồi giấy ủy quyền mục II ('cấp ngày'). Hai nguồn lệch (giấy viết tay '20/04/2024', thẻ in '01/04/2024') → theo CCCD.",
    "NguoiNop_NoiCap": "Nơi cấp CCCD của BÊN ĐƯỢC ỦY QUYỀN theo mặt sau thẻ ('CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ "
    "TRẬT TỰ XÃ HỘI' → 'Cục Cảnh sát quản lý hành chính về trật tự xã hội').",
    "NguoiNop_NoiCuTru": "NƠI THƯỜNG TRÚ của BÊN ĐƯỢC ỦY QUYỀN, object {quocGia,tinh,xa,chiTietDuoiXa}, theo 'Nơi thường trú' "
    "trên CCCD của người đó (bỏ cấp huyện). Không có CCCD của người đó thì bỏ field.",
    "NguoiNop_DienThoai": "Số điện thoại của CHÍNH bên được ủy quyền nếu giấy tờ ghi. Số của ngân hàng ở Phiếu yêu cầu KHÔNG "
    "phải của người nộp → bỏ field.",
    "VoChong_HoTen": "Họ tên VỢ/CHỒNG cùng đứng tên Giấy chứng nhận với chủ hồ sơ ('và vợ bà …'). Giấy chứng nhận chỉ ghi "
    "'Hộ ông …' / một người → BỎ field.",
    "VoChong_SoDinhDanh": "Số CCCD của đúng người ở VoChong_HoTen, chỉ chữ số.",
    "Don_NoiDungDeNghi": "Bỏ field (thủ tục này ghép nội dung yêu cầu từ các mục HopDong_*, ThayDoi_* và ThuaDat_*).",
    "ThuaDat_SoThua": "Số thửa đất: cột 'Số thửa' bảng liệt kê / 'Thửa đất số' trên Giấy chứng nhận. Chỉ số, vd '19'.",
    "ThuaDat_SoTo": "Số tờ bản đồ: cột 'Số tờ bản đồ' / 'tờ bản đồ số' trên Giấy chứng nhận, giữ NGUYÊN cả chữ cái đi kèm, "
    "viết liền (vd '7P'). KHÔNG lấy số seri, số vào sổ cấp GCN.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT chép NGUYÊN VĂN mục 'Tại:' / 'Địa chỉ' thửa đất trên Giấy chứng nhận, các dòng nối "
    "bằng ', ' (vd 'Thôn Đông Sơn - Xã Lạc Vệ, Huyện Tiên Sơn, Tỉnh Bắc Ninh'), một dòng chữ, giữ địa danh cũ. Chữ viết tay "
    "OCR đọc lệch một tên thôn / xã ('Xã Lao Vệ') mà CCCD, giấy ủy quyền in đúng tên đó ('Lạc Vệ') thì sửa theo tên in. "
    "KHÔNG phải nơi thường trú, địa chỉ ngân hàng.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "HopDong_BaoDam", "desc": "Hợp đồng bảo đảm (thế chấp) ở Phiếu mục '2. Hợp đồng bảo đảm/ …' — dòng tên hợp "
     "đồng, chép gọn 'Hợp đồng số <số> ngày <dd/mm/yyyy>' (vd 'Hợp đồng số 012 ngày 01/04/2006'); bỏ 'Tên văn bản:' và dấu "
     "chấm cuối. Không có Phiếu thì theo trang 'Những thay đổi sau khi cấp' của Giấy chứng nhận ('theo HĐ số …')."},
    {"name": "ThayDoi_CanCu", "desc": "VĂN BẢN CĂN CỨ đăng ký thay đổi ở Phiếu mục 2 (dòng thứ hai trở đi, KHÔNG phải hợp "
     "đồng bảo đảm gốc), rút gọn '<loại văn bản> số <số hiệu> ngày <dd/mm/yyyy>' (vd 'Quyết định số 1919/QĐ-NHNo-TCNS ngày "
     "27/06/2025', 'Hợp đồng sửa đổi, bổ sung số 12/2026 ngày 01/03/2026'). Số ký hiệu đối chiếu giữa Phiếu và chính văn "
     "bản đó (dấu đè, OCR rớt chữ) — lấy bản đầy đủ hơn. Không có thì bỏ field."},
    {"name": "ThayDoi_Muc", "desc": "Mục bị thay đổi ở Phiếu mục '3. Nội dung yêu cầu đăng ký thay đổi', cụm ngắn chữ thường: "
     "'Thông tin bên nhận thế chấp trước đây: <tên cũ> … Nay sửa lại là: <tên mới>' chỉ khác TÊN → 'tên bên nhận thế chấp'; "
     "khác địa chỉ → 'địa chỉ bên nhận thế chấp'; thông tin bên bảo đảm → 'thông tin bên bảo đảm'; tài sản → 'tài sản bảo "
     "đảm'."},
    {"name": "ThayDoi_Truoc", "desc": "Giá trị TRƯỚC thay đổi ở Phiếu mục 3 ('… trước đây:'): chỉ dòng tên / giá trị chính "
     "(vd 'NGÂN HÀNG NÔNG NGHIỆP VÀ PHÁT TRIỂN NÔNG THÔN VIỆT NAM – CHI NHÁNH THÀNH PHỐ BẮC NINH – PHÒNG GIAO DỊCH CHỢ VÀ'), "
     "giữ chữ IN HOA như Phiếu, bỏ dấu chấm cuối; không chép địa chỉ, điện thoại, số GCN đăng ký hoạt động."},
    {"name": "ThayDoi_Sau", "desc": "Giá trị SAU thay đổi ở Phiếu mục 3 ('Nay sửa lại là:'), cùng cách chép với ThayDoi_Truoc "
     "(vd 'NGÂN HÀNG NÔNG NGHIỆP VÀ PHÁT TRIỂN NÔNG THÔN VIỆT NAM – CHI NHÁNH KINH BẮC BẮC NINH – PHÒNG GIAO DỊCH CHỢ VÀ')."},
    {"name": "ThayDoi_NoiDung", "desc": "CHỈ khi Phiếu mục 3 KHÔNG có cặp 'trước đây' / 'nay sửa lại là': chép gọn nguyên văn "
     "nội dung yêu cầu thay đổi (vd 'Bổ sung tài sản bảo đảm là nhà ở …'). Có cặp trước / sau thì bỏ field."},
    {"name": "NguoiYeuCau_Ten", "desc": "Tên người yêu cầu đăng ký ở Phiếu mục '1. Người yêu cầu đăng ký' ('Họ và tên đầy đủ "
     "đối với cá nhân/tên đầy đủ đối với tổ chức'), nguyên văn, bỏ dấu chấm cuối."},
    {"name": "NguoiYeuCau_DienThoai", "desc": "Số điện thoại ở Phiếu mục 1 (của người yêu cầu đăng ký), chỉ chữ số, vd "
     "'02223830947'."},
    {"name": "UyQuyen_NoiDung", "desc": "Nguyên văn mục 'III. NỘI DUNG ỦY QUYỀN' của giấy ủy quyền (chữ viết tay, phần bị dấu "
     "đè đọc được bao nhiêu chép bấy nhiêu). Không có giấy ủy quyền thì bỏ field."},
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
