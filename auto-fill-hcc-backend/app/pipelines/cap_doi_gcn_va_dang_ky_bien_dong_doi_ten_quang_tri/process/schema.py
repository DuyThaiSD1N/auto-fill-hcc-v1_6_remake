"""Facts nguồn cho "Quảng Trị - Đăng ký cấp đổi GCN và đăng ký biến động đổi tên hoặc thay đổi thông tin về người sử
dụng đất" (1.014366).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file
Mapping_DangKyBienDong_ThayDoiThongTin_NhamDacDat_DVC_QuangTri_KV6, sheet "Mapping" trùng khít tập data[...]) nên dùng chung
UI_COMP_BY_NAME và bộ facts của giao đất, chuyển mục đích Quảng Trị, viết lại mô tả theo hồ sơ thay đổi thông tin (thứ tự ưu
tiên ① CCCD ② giấy xác nhận thông tin về cư trú CT07 ③ Đơn Mẫu 18 ④ Giấy chứng nhận ⑤ mảnh trích đo ⑥ Đơn Mẫu 16 ⑦ Phiếu
01a):
- chủ hồ sơ = người sử dụng đất đứng tên mục 1 Đơn Mẫu 18; địa chỉ theo địa danh MỚI (CCCD, CT07, phần chính của Đơn —
  phần "(trên Giấy chứng nhận đã cấp ghi: …)" là địa chỉ CŨ, chính là nội dung biến động, không lấy);
- thửa đất theo Giấy chứng nhận; địa chỉ thửa theo địa danh MỚI của mảnh trích đo / Đơn ("Tổ dân phố 5 (phường Nam Lý cũ),
  phường Đồng Hới, tỉnh Quảng Trị"), Giấy chứng nhận (địa danh cũ) chỉ khi không có;
- nội dung yêu cầu = nguyên văn mục "2. Nội dung biến động" của Đơn Mẫu 18 (đủ các ý "- …" và câu "Có nhu cầu cấp mới Giấy
  chứng nhận"); Phiếu 01a chỉ ghi tóm tắt thì không dùng.
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_KHONG_LAY_NGUOI_KHAC = (
    "KHÔNG lấy chủ hộ trên giấy xác nhận cư trú (nếu khác người đứng tên Đơn), chủ thửa liền kề, người đo vẽ / kiểm tra, cán "
    "bộ công an hay cán bộ ký chứng thực, người ký Giấy chứng nhận, tài khoản đang đăng nhập."
)

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất đứng tên mục '1. Người sử dụng đất, chủ sở hữu tài sản …' của Đơn "
    "đăng ký biến động Mẫu số 18 ('a) Tên: Ông …'), cũng là người đứng tên Giấy chứng nhận. Chép theo CCCD của đúng người "
    "nếu có, rồi giấy xác nhận cư trú, Đơn; giữ chữ IN HOA nếu giấy in hoa, bỏ danh xưng và phần ', năm sinh …'. "
    + _KHONG_LAY_NGUOI_KHAC,
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, giấy xác nhận thông tin về cư trú ('2. Ngày, tháng, "
    "năm sinh'). Đơn, Giấy chứng nhận, mảnh trích đo chỉ ghi 'năm sinh' → không đủ; chỉ có năm thì bỏ field.",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — CCCD, giấy xác nhận cư trú ('3. Giới tính'), danh xưng 'Ông' / 'Bà' gắn "
    "với chính người đó. Không suy từ tên.",
    "ChuHoSo_SoDinhDanh": "Số định danh / CCCD 12 số HIỆN TẠI của CHỦ HỒ SƠ, chỉ chữ số: CCCD, giấy xác nhận cư trú ('4. Số "
    "định danh cá nhân'), Đơn mục 1.b, Giấy chứng nhận mục 1, mảnh trích đo. Đơn đổi số CMND/CCCD ('từ … thành …') thì lấy số "
    "MỚI. KHÔNG lấy số định danh của chủ hộ, số phát hành / số vào sổ Giấy chứng nhận, số chứng thực.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD HIỆN TẠI của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: mặt sau CCCD ('Ngày, "
    "tháng, năm cấp / Date of issue'), Phiếu yêu cầu ('cấp ngày …'). KHÔNG lấy ngày hết hạn thẻ, ngày chứng thực bản sao, "
    "ngày cấp Giấy chứng nhận, ngày giấy xác nhận cư trú, ngày ký Đơn.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp: cơ quan cấp in trên CCCD (thẻ căn cước mẫu 2024 "
    "in 'BỘ CÔNG AN' → 'Bộ Công an'), Phiếu yêu cầu ('… tại Bộ Công an'). KHÔNG lấy UBND xã chứng thực bản sao, Công an xã ký "
    "giấy xác nhận cư trú, cơ quan cấp Giấy chứng nhận. Không có thì bỏ field.",
    "ChuHoSo_NoiCuTru": "NƠI THƯỜNG TRÚ HIỆN TẠI của CHỦ HỒ SƠ theo địa danh MỚI, object {quocGia,tinh,xa,chiTietDuoiXa}: CCCD "
    "('Nơi cư trú'), giấy xác nhận cư trú ('9. Nơi thường trú'), rồi Đơn mục 1.c ('Địa chỉ' — lấy phần CHÍNH trước ngoặc; "
    "'A (trên Giấy chứng nhận đã cấp ghi: B)' → A; 'A (nay là B)' → B). Giữ thôn/tổ/số nhà trong chiTietDuoiXa, bỏ cấp huyện "
    "cũ. KHÔNG lấy địa chỉ cũ trên Giấy chứng nhận / ghi chú 'trước ngày 01/7/2025', KHÔNG lấy địa chỉ thửa đất.",
    "ChuHoSo_DienThoai": "Số điện thoại liên hệ của CHỦ HỒ SƠ (Đơn mục 1.d 'Điện thoại liên hệ', Phiếu yêu cầu), chỉ chữ số "
    "('0386 203 212' -> '0386203212').",
    "ChuHoSo_Email": "Email của CHỦ HỒ SƠ (Đơn mục 1.d 'Hộp thư điện tử', Phiếu yêu cầu); 'Không', để trống -> bỏ field.",
    "VoChong_HoTen": "Họ tên người CÒN LẠI cùng đứng tên với chủ hồ sơ ở mục 1 Đơn ('Ông … và vợ Bà …') hoặc mục 1 Giấy chứng "
    "nhận / Bảng 16a ghi 'là vợ/chồng' — người KHÔNG phải chủ hồ sơ. Chủ hồ sơ đứng tên một mình (sử dụng riêng) thì bỏ "
    "field. " + _KHONG_LAY_NGUOI_KHAC,
    "VoChong_SoDinhDanh": "Số giấy tờ của người ở VoChong_HoTen, chỉ chữ số: CCCD của người đó nếu có, không thì số in trên Đơn "
    "/ Giấy chứng nhận.",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN toàn bộ mục '2. Nội dung biến động' của Đơn đăng ký biến động Mẫu số 18, ĐỦ mọi đoạn "
    "theo thứ tự, giữ dấu '-' đầu mỗi ý và ngoặc kép (vd 'Đăng ký thay đổi thông tin người sử dụng đất … cụ thể: - Địa chỉ "
    "thường trú của người sử dụng đất: từ \"…\" thành \"…\" do sắp xếp đơn vị hành chính; - Diện tích thửa đất: từ … thành … "
    "Có nhu cầu cấp mới Giấy chứng nhận.'), nối các đoạn bằng dấu cách. Không tóm tắt, không thêm tên thủ tục, không chép "
    "mục 3, chú thích, đoạn cam đoan; KHÔNG lấy 'Mục đích' của Phiếu yêu cầu.",
    "ThuaDat_SoThua": "Số thửa đất: 'Thửa đất số' mục 2 Giấy chứng nhận, rồi mảnh trích đo, Đơn ('thửa đất số …'). Chỉ số. "
    "KHÔNG lấy số thửa liền kề, số mảnh trích đo.",
    "ThuaDat_SoTo": "Số tờ bản đồ của thửa đó: 'Tờ bản đồ số' Giấy chứng nhận, rồi mảnh trích đo, Đơn. Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT theo địa danh HIỆN NAY, một dòng chữ, chép nguyên văn: 'Địa chỉ' của MẢNH TRÍCH ĐO (vd "
    "'Tổ dân phố 5 (phường Nam Lý cũ), phường Đồng Hới, tỉnh Quảng Trị'), rồi Đơn mục 2 ('địa chỉ: A (trên Giấy chứng nhận "
    "ghi: B)' → A). Chỉ có Giấy chứng nhận thì bỏ field (dùng ThuaDat_DiaChiTrenGcn). KHÔNG phải nơi cư trú của người.",
}

_EXTRA_FIELDS: list[dict] = [
    {"name": "ThuaDat_DiaChiTrenGcn", "desc": "Địa chỉ thửa đất chép NGUYÊN VĂN mục 2 'Địa chỉ' của Giấy chứng nhận (giữ địa "
     "danh cũ: tổ dân phố, phường, thành phố, tỉnh cũ), một dòng chữ. Không có thì bỏ field."},
]

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _QT_FIELDS] + _EXTRA_FIELDS

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
# Địa chỉ thửa là một dòng chữ (địa danh mới của mảnh trích đo / Đơn, hoặc nguyên văn Giấy chứng nhận), không tách cấp.
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
