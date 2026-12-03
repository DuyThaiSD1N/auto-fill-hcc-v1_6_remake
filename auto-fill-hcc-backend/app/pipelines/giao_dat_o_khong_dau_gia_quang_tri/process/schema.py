"""Facts nguồn cho "Quảng Trị - Giao đất ở có thu tiền sử dụng đất không thông qua đấu giá, không đấu thầu …" (1.013962).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file Mapping_GiaoDat_TaiDinhCu_PhanThiHongPhuong_DongHa,
sheet "Mapping form trực tuyến" trùng khít tập data[...] của giao đất, chuyển mục đích 1.013949) nên dùng chung
UI_COMP_BY_NAME; bộ facts viết lại theo hồ sơ giao đất ở:
- chủ hồ sơ = người đề nghị giao đất (Đơn Mẫu số 01 mục 1.1 "Chủ hộ (cá nhân)"), cũng là người được giao đất trong quyết
  định; vợ/chồng = Đơn mục 1.2 (để trống thì bỏ);
- thửa đất = thửa ĐƯỢC GIAO (Đơn mục 3, trích lục bản đồ, cột "Vị trí lô đất giao" của quyết định) — quyết định bồi
  thường còn ghi thửa BỊ THU HỒI và số thửa theo Giấy chứng nhận cũ, không lấy;
- trích yếu (data[noidungyeucaugiaiquyet]) mapper ghép từ loại giao đất (tái định cư hay không), thửa, khu đất, diện tích,
  loại đất, thời hạn và quyết định căn cứ — Đơn Mẫu 01 không có câu đề nghị viết thành lời.
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = NGƯỜI ĐỀ NGHỊ GIAO ĐẤT: Đơn đề nghị giao đất (Mẫu số 01) mục '1.1 Chủ hộ (cá "
    "nhân)' và chữ ký 'Người làm đơn'; khớp người được giao đất ở quyết định ('Tên người được giao đất'), tên người sử dụng "
    "đất trên trích lục. Chép theo CCCD nếu có, rồi Đơn, quyết định. Không lấy cán bộ ký quyết định, người trích lục, người "
    "đo vẽ, không lấy tài khoản đang đăng nhập.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, Đơn mục 1.1 ('sinh ngày 15 tháng 6 năm 1996' -> "
    "'15/06/1996').",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — CCCD, danh xưng 'Ông' / 'Bà' gắn với chính người đó trên quyết định, "
    "trích lục. Không suy từ tên.",
    "ChuHoSo_SoDinhDanh": "Số CCCD/định danh của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Đơn mục 1.1 ('CCCD số'), quyết định ('(CCCD "
    "…)' sau tên người được giao đất).",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy, CÙNG số với ChuHoSo_SoDinhDanh: Đơn mục 1.1 ('cấp ngày "
    "…'; năm viết tắt 2 số thì viết đủ: '25/6/21' -> '25/06/2021'), mặt sau CCCD. KHÔNG lấy ngày ký Đơn, ngày quyết định.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp (Đơn mục 1.1 'Nơi cấp', kể cả viết tắt "
    "'Cục Cảnh Sát..'; mặt sau CCCD).",
    "ChuHoSo_NoiCuTru": "NƠI THƯỜNG TRÚ của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: Đơn mục 1.1 'Địa chỉ', cột "
    "'Địa chỉ thường trú' của quyết định, CCCD. Giữ tổ dân phố/thôn/số nhà trong chiTietDuoiXa (Đơn viết tắt 'Đg. Hà' mà "
    "quyết định ghi 'Tổ dân phố Đông Hà, phường Đông Hà' thì theo quyết định). KHÔNG lấy địa điểm thửa đất được giao.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ, chỉ chữ số: Đơn mục '2. Thông tin liên hệ (điện thoại, fax, "
    "email...)'.",
    "ChuHoSo_Email": "Email của CHỦ HỒ SƠ nếu Đơn mục 2 có ghi địa chỉ email thật; để trống -> bỏ field.",
    "VoChong_HoTen": "Họ tên VỢ/CHỒNG của người đề nghị: Đơn mục '1.2 Tên vợ (chồng)'. Mục để trống -> bỏ field; không lấy "
    "bố mẹ, người tặng cho đất nhắc trong quyết định.",
    "VoChong_SoDinhDanh": "Số CCCD của VỢ/CHỒNG, chỉ chữ số: Đơn mục 1.2 'CCCD số', thẻ căn cước của người đó. Không có thì "
    "bỏ field.",
    "ThuaDat_SoThua": "Số thửa đất ĐƯỢC GIAO, chỉ số: Đơn mục 3 ('Thửa 315'), trích lục bản đồ mục '1. Thửa đất số', cột "
    "'Vị trí lô đất giao' của quyết định ('Thửa đất số 315 …'), ký hiệu thửa trên bản vẽ (ODT 315/180,5 -> '315'). KHÔNG lấy "
    "cột 'Số thửa' của thửa BỊ THU HỒI, không lấy số thửa 'Theo GCN đã cấp', không lấy số lô.",
    "ThuaDat_SoTo": "Số tờ bản đồ của thửa ĐƯỢC GIAO, chỉ số: Đơn mục 3 ('tờ bản đồ số 47'), trích lục mục 1 'Tờ bản đồ', "
    "'Vị trí lô đất giao' của quyết định, tiêu đề bản vẽ ('Tờ số 47'). KHÔNG lấy số tờ của thửa bị thu hồi hay theo GCN cũ.",
    "ThuaDat_DiaChi": "ĐỊA ĐIỂM THỬA ĐẤT ĐƯỢC GIAO, object {quocGia,tinh,xa,chiTietDuoiXa}: Đơn mục 3 'Địa điểm thửa đất', "
    "trích lục mục 1 ('xã (phường) …, tỉnh …'), 'Vị trí lô đất giao' của quyết định. chiTietDuoiXa chỉ giữ số nhà / đường / "
    "tổ / thôn nếu giấy ghi; KHÔNG đưa số thửa, số tờ, tên khu dân cư vào. KHÔNG phải nơi thường trú.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "GiaoDat_TaiDinhCu", "desc": "'Có' nếu hồ sơ là giao đất ở TÁI ĐỊNH CƯ: quyết định phê duyệt phương án bồi "
     "thường, hỗ trợ, tái định cư / bảng 'phương án bố trí tái định cư' có tên người này được giao lô đất, ghi chú 'Giao đất "
     "tái định cư'. Hồ sơ cán bộ, giáo viên, cá nhân thường trú xin giao đất ở (không có phương án tái định cư) -> bỏ field."},
    {"name": "ThuaDat_KhuDat", "desc": "Tên khu đất / khu dân cư / dự án có thửa đất được giao: 'Vị trí lô đất giao' của "
     "quyết định ('thuộc khu CSHT Khu dân cư số 5'), tiêu đề 'TÊN KHU ĐẤT' của bản vẽ chỉnh lý / cắm mốc. Ưu tiên chữ của "
     "quyết định, bỏ chữ 'thuộc' ở đầu; chỉ có tiêu đề IN HOA thì viết lại theo chữ thường như câu. Không có thì bỏ field."},
    {"name": "ThuaDat_DienTich", "desc": "Diện tích đất đề nghị giao (m²), chỉ con số như giấy ghi ('180,5'): Đơn mục '4. "
     "Diện tích đất' — Đơn hay ghi nhầm sang mục 5 'Diện tích khu vực biển' hoặc mục rừng: thủ tục giao đất ở nên số đó là "
     "diện tích đất; rồi trích lục mục '2. Diện tích', cột 'Diện tích giao đất' của quyết định. KHÔNG lấy diện tích thu hồi."},
    {"name": "ThuaDat_LoaiDat", "desc": "Loại đất được giao: cột 'Loại đất giao' của quyết định ('Đất ở tại đô thị (ODT)'), "
     "Đơn mục '8. Để sử dụng vào mục đích' ('Đất ở'), trích lục 'Loại đất' ('ODT'). Chép đầy đủ nhất có được."},
    {"name": "ThuaDat_ThoiHan", "desc": "Thời hạn sử dụng đất: Đơn mục '10. Thời hạn sử dụng đất' ('lâu dài', '50 năm'). "
     "Không có thì bỏ field."},
    {"name": "QuyetDinh_So", "desc": "Số, ký hiệu QUYẾT ĐỊNH làm căn cứ giao đất (quyết định phê duyệt phương án bồi thường, "
     "hỗ trợ, tái định cư / bố trí tái định cư / giao đất có tên người được giao đất), vd '1250/QĐ-UBND' — bỏ chữ 'Số', bỏ "
     "dấu cách. Không có quyết định thì bỏ field."},
    {"name": "QuyetDinh_Ngay", "desc": "Ngày ban hành của quyết định ở QuyetDinh_So, dd/mm/yyyy (dòng 'Đông Hà, ngày 10 "
     "tháng 10 năm 2026'). KHÔNG lấy ngày sao y, ngày ký Đơn."},
    {"name": "QuyetDinh_CoQuan", "desc": "Người / cơ quan ban hành quyết định ở QuyetDinh_So theo phần ký và tiêu đề ('CHỦ "
     "TỊCH ỦY BAN NHÂN DÂN PHƯỜNG ĐÔNG HÀ' -> 'Chủ tịch UBND phường Đông Hà')."},
]

FIELDS: list[dict] = [
    {**field, "desc": _DESC.get(field["name"], field["desc"])}
    for field in _QT_FIELDS
    if field["name"] != "Don_NoiDungDeNghi"  # Đơn Mẫu 01 chỉ có các mục kê; trích yếu do mapper ghép
] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "QuyetDinh_Ngay"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
