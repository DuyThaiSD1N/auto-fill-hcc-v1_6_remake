"""Facts nguồn cho "Quảng Trị - Đính chính Giấy chứng nhận đã cấp" (1.012790).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file Mapping_DinhChinhGCN_BacNinh, sheet
"Đính chính GCN - Mapping" trùng khít tập data[...]: Phần I người nộp, Phần II chủ hồ sơ, noidungyeucaugiaiquyet, eform
test1/test2/diaChiThuaDat/test4/test5) nên dùng chung UI_COMP_BY_NAME và bộ facts của đính chính GCN lần đầu Quảng Trị
(1.012796), viết lại mô tả theo file mapping của thủ tục này:
- thứ tự nguồn thông tin người: ƯT1 CCCD → ƯT2 Đơn Mẫu 18 → ƯT3 Giấy chứng nhận (giấy bị đính chính, có thể còn số CMND
  cũ / thông tin cũ);
- nơi cư trú theo CCCD (chữ in; "Khu Châm Khê" trên thẻ thắng "Khu Chầm Khê" viết tay), địa danh cũ đổi sang địa danh mới;
- mặt sau CCCD mờ không đọc được ngày cấp thì bỏ (file mapping ghi giá trị MÔ PHỎNG — pipeline không bịa);
- nội dung yêu cầu = nguyên văn mục II của Đơn; thửa đất chỉ theo Giấy chứng nhận (mẫu mới: mục 2.a, 2.e).
"""

from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.schema import FIELDS as _BASE_FIELDS
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất đứng ĐẦU ở mục 'I. Người sử dụng đất, chủ sở hữu tài sản gắn "
    "liền với đất' của Đơn đăng ký biến động (Mẫu số 18) — cũng là người đứng tên ở mục 1 Giấy chứng nhận ('Ông VŨ VĂN "
    "NAM'). Chép theo CCCD của đúng người (giữ chữ IN HOA như thẻ), rồi Đơn, Giấy chứng nhận; bỏ 'Hộ', 'ông', 'bà'. Dòng "
    "'Tên' ghi kèm số CMND/CCCD thì CHỈ lấy họ tên. Không lấy bên được ủy quyền, tài khoản đang đăng nhập.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD ('Ngày sinh / Date of birth', đối chiếu MRZ mặt "
    "sau), giấy ủy quyền ('Sinh ngày'). Đơn Mẫu 18 và Giấy chứng nhận không ghi ngày sinh đầy đủ → bỏ field nếu không có "
    "nguồn khác.",
    "ChuHoSo_SoDinhDanh": "Số CCCD/căn cước 12 số HIỆN TẠI của CHỦ HỒ SƠ, chỉ chữ số: thẻ CCCD ('Số / No.', đối chiếu MRZ "
    "'IDVNM…' mặt sau), Đơn mục I 'Giấy tờ nhân thân/pháp nhân', mục 1 Giấy chứng nhận ('CCCD: …'). Đơn đề nghị đổi số "
    "('thay đổi từ số CMND <cũ> thành CCCD <mới>') → số MỚI. KHÔNG lấy số CMND 9 số cũ.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD HIỆN TẠI của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: mặt sau thẻ "
    "('Ngày, tháng, năm / Date, month, year'), giấy ủy quyền. Mặt sau scan mờ, không đọc chắc đủ ngày-tháng-năm → BỎ field, "
    "không đoán. KHÔNG lấy ngày cấp Giấy chứng nhận ('ngày 26 tháng 01 năm 2026'), ngày làm đơn, ngày hết hạn thẻ.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD HIỆN TẠI của CHỦ HỒ SƠ: thẻ CCCD gắn chip ký 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH "
    "VỀ TRẬT TỰ XÃ HỘI' (thẻ không in nhãn 'Nơi cấp', xác định qua chức danh người ký) → 'Cục Cảnh sát quản lý hành chính "
    "về trật tự xã hội'; thẻ căn cước mới → 'Bộ Công an'. KHÔNG lấy cơ quan cấp Giấy chứng nhận, 'Kính gửi' của Đơn.",
    "ChuHoSo_NoiCuTru": "NƠI CƯ TRÚ của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: ưu tiên 'Nơi thường trú / Place "
    "of residence' (hoặc 'Nơi cư trú') trên CCCD — chữ in, chép chiTietDuoiXa ĐÚNG theo thẻ ('Khu Châm Khê, Phong Khê, "
    "Thành phố Bắc Ninh, Bắc Ninh' → chiTietDuoiXa 'Khu Châm Khê', xa 'Phong Khê', tinh 'Bắc Ninh'; bỏ cấp huyện cũ); Đơn "
    "mục I ghi tên phường/xã MỚI sau sắp xếp ('phường Võ Cường') thì xa lấy tên mới đó. Không có CCCD thì mục 'Địa chỉ' của "
    "Đơn. KHÔNG lấy địa chỉ THỬA ĐẤT (mục 2.e Giấy chứng nhận), 'Kính gửi', địa danh nơi ký đơn.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ: Đơn mục I 'Điện thoại liên hệ', chỉ chữ số (bỏ dấu chấm, dấu cách). "
    "Không ghi thì bỏ field.",
    "ChuHoSo_Email": "Email ở Đơn mục I 'Hộp thư điện tử' khi có địa chỉ thật (chữ viết tay: bỏ dấu chấm chen giữa các ký "
    "tự trước '@', viết thường: 'V.V.N.1.2.3.4.5@Gmail.com' → 'vvn12345@gmail.com'). '…' / để trống thì bỏ field.",
    "VoChong_HoTen": "Họ tên VỢ/CHỒNG cùng đứng tên người sử dụng đất: khối người THỨ HAI ở Đơn mục I, hoặc Giấy chứng nhận "
    "cấp cho hai vợ chồng ('Ông A và vợ bà B'). Theo CCCD của người đó nếu có (giữ chữ IN HOA như thẻ); bỏ 'ông', 'bà'. "
    "Khối người thứ hai để trống và Giấy chứng nhận chỉ đứng tên một người ('Hình thức sử dụng: Sử dụng riêng') thì BỎ "
    "field — không suy vợ/chồng từ CCCD khác trong hồ sơ.",
    "VoChong_SoDinhDanh": "Số CCCD 12 số của đúng người ở VoChong_HoTen, chỉ chữ số (thẻ CCCD, Đơn khối người thứ hai, "
    "Giấy chứng nhận). KHÔNG lấy CMND 9 số cũ.",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN mục 'II. Nội dung biến động' của Đơn (vd 'Đính chính nguồn gốc sử dụng đất do sai "
    "thông tin trên mã quét'; 'đính chính số CMND … thành số CCCD …'; nhiều ý thì giữ dấu '-' đầu mỗi ý). Bỏ dòng chấm "
    "chấm trống, nét gạch chéo. Không tóm tắt, không thêm tên thủ tục.",
    "ThuaDat_SoThua": "Số thửa đất: 'Thửa đất số' trên Giấy chứng nhận (mẫu mới mục '2. … a) Thửa đất số', mẫu cũ mục II), "
    "rồi mảnh trích đo, Đơn. Chỉ số. KHÔNG lấy số phát hành ('AA 01234567'), số vào sổ cấp GCN ('CN 1234').",
    "ThuaDat_SoTo": "Số tờ bản đồ: 'tờ bản đồ số' trên Giấy chứng nhận, rồi mảnh trích đo, Đơn. Chỉ số. KHÔNG lấy số phát "
    "hành, số vào sổ, 'SĐC: Q05-T012'.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT, object {quocGia,tinh,xa,chiTietDuoiXa}: trang 'Những thay đổi sau khi cấp' của Giấy "
    "chứng nhận ('Đổi tên địa chỉ thửa đất thành …'), rồi mục 'Địa chỉ' thửa đất (mẫu mới mục 2.e: 'phường Võ Cường, tỉnh "
    "Bắc Ninh.'). Giấy chứng nhận chỉ ghi phường/xã + tỉnh thì chiTietDuoiXa để trống. Hồ sơ không có Giấy chứng nhận thì "
    "bỏ field — KHÔNG lấy nơi thường trú trên CCCD, 'Địa chỉ' người sử dụng đất ở Đơn.",
}

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _BASE_FIELDS]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
