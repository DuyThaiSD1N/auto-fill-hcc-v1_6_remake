"""Facts nguồn cho "Quảng Trị - Đăng ký cấp đổi GCN và đăng ký tài sản gắn liền với thửa đất đã được cấp GCN" (1.014367).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file
Mapping_DangKyTaiSan_BoSungNhaO_NhamDacDat_DVC_QuangTri_KV6, sheet "Mapping" trùng khít tập data[...]) nên dùng chung
UI_COMP_BY_NAME và bộ facts của giao đất, chuyển mục đích Quảng Trị, viết lại mô tả theo hồ sơ bổ sung tài sản (thứ tự ưu
tiên ① CCCD ② Đơn Mẫu 18 ③ Giấy chứng nhận ④ giấy phép xây dựng ⑤ sơ đồ nhà ở ⑥ Đơn Mẫu 16 ⑦ Phiếu 01a):
- chủ hồ sơ = người sử dụng đất, chủ sở hữu tài sản đứng tên mục 1 Đơn Mẫu 18 / Giấy chứng nhận;
- thửa đất theo Giấy chứng nhận; địa chỉ thửa theo địa danh MỚI của sơ đồ nhà ở / giấy phép xây dựng ("Tổ dân phố 5 (phường
  Nam Lý cũ), phường Đồng Hới, tỉnh Quảng Trị"), Giấy chứng nhận (địa danh cũ) chỉ khi không có;
- nội dung yêu cầu = nguyên văn mục "2. Nội dung biến động" của Đơn Mẫu 18 (Phiếu 01a, Đơn Mẫu 16 kèm theo có nội dung khác
  thì không dùng).
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import FIELDS as _QT_FIELDS
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_KHONG_LAY_NGUOI_KHAC = (
    "KHÔNG lấy chủ thửa liền kề, đơn vị / người thiết kế, người đo vẽ, người ký giấy phép xây dựng / sơ đồ nhà ở / Giấy chứng "
    "nhận, người ở Phiếu yêu cầu hay Đơn Mẫu 16 kèm theo nếu khác người đứng mục 1 Đơn Mẫu 18, tài khoản đang đăng nhập."
)

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người sử dụng đất, chủ sở hữu tài sản đứng tên mục '1. Người sử dụng đất, chủ sở hữu "
    "tài sản …' của Đơn đăng ký biến động Mẫu số 18 ('a) Tên: Ông …'), cũng là người đứng tên Giấy chứng nhận và chủ đầu tư "
    "trên giấy phép xây dựng. Chép theo CCCD của đúng người nếu có, rồi Đơn; giữ chữ IN HOA nếu giấy in hoa, bỏ danh xưng và "
    "phần ', sinh năm …'. " + _KHONG_LAY_NGUOI_KHAC,
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD. Đơn, Giấy chứng nhận, Đơn Mẫu 16 chỉ ghi 'sinh năm' → "
    "không đủ; chỉ có năm thì bỏ field.",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — CCCD, danh xưng 'Ông' / 'Bà' gắn với chính người đó. Không suy từ tên.",
    "ChuHoSo_SoDinhDanh": "Số định danh / CCCD 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD, Đơn mục 1.b, Giấy chứng nhận mục 1, giấy "
    "phép xây dựng ('Căn cước công dân số'), sơ đồ nhà ở. KHÔNG lấy số phát hành / số vào sổ Giấy chứng nhận, số giấy phép.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh: mặt sau CCCD. KHÔNG lấy ngày "
    "cấp Giấy chứng nhận, ngày cấp giấy phép xây dựng, ngày lập sơ đồ, ngày ký Đơn.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp: cơ quan cấp in trên CCCD (thẻ căn cước mẫu 2024 "
    "in 'Bộ Công an'). KHÔNG lấy cơ quan cấp Giấy chứng nhận / giấy phép xây dựng. Không có thì bỏ field.",
    "ChuHoSo_NoiCuTru": "NƠI THƯỜNG TRÚ HIỆN TẠI của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: CCCD ('Nơi cư trú'), "
    "rồi Đơn mục 1.c ('Địa chỉ' — giấy ghi 'A (nay là B)' thì lấy B), giấy phép xây dựng ('Địa chỉ'). Giữ thôn/tổ/số nhà "
    "trong chiTietDuoiXa, bỏ cấp huyện cũ. KHÔNG lấy địa chỉ cũ trên Giấy chứng nhận, KHÔNG lấy địa chỉ thửa đất.",
    "ChuHoSo_DienThoai": "Số điện thoại liên hệ của CHỦ HỒ SƠ (Đơn mục 1.d 'Điện thoại liên hệ'), chỉ chữ số "
    "('0386 203 212' -> '0386203212').",
    "ChuHoSo_Email": "Email của CHỦ HỒ SƠ (Đơn mục 1.d 'Hộp thư điện tử'); 'Không', để trống -> bỏ field.",
    "VoChong_HoTen": "Họ tên người CÒN LẠI cùng đứng tên với chủ hồ sơ ở mục 1 Đơn ('Ông … và vợ Bà …') hoặc mục 1 Giấy chứng "
    "nhận — người KHÔNG phải chủ hồ sơ. Chủ hồ sơ đứng tên một mình (sử dụng riêng) thì bỏ field. " + _KHONG_LAY_NGUOI_KHAC,
    "VoChong_SoDinhDanh": "Số giấy tờ của người ở VoChong_HoTen, chỉ chữ số: CCCD của người đó nếu có, không thì số in trên Đơn "
    "/ Giấy chứng nhận.",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN toàn bộ mục '2. Nội dung biến động' của Đơn đăng ký biến động Mẫu số 18, ĐỦ mọi đoạn "
    "theo thứ tự (vd 'Đăng ký bổ sung quyền sở hữu tài sản gắn liền với đất (nhà ở riêng lẻ) vào Giấy chứng nhận đã cấp … "
    "Tài sản đề nghị chứng nhận: nhà ở riêng lẻ 03 tầng … Có nhu cầu cấp mới Giấy chứng nhận.'), nối các đoạn bằng dấu cách. "
    "Không tóm tắt, không thêm tên thủ tục, không chép mục 3, chú thích, đoạn cam đoan; KHÔNG lấy nội dung của Phiếu yêu cầu, "
    "Đơn Mẫu 16 kèm theo.",
    "ThuaDat_SoThua": "Số thửa đất: 'Thửa đất số' mục 2 Giấy chứng nhận, rồi Đơn, giấy phép xây dựng ('Vị trí xây dựng: thửa "
    "đất số …'), sơ đồ nhà ở. Chỉ số. KHÔNG lấy số thửa liền kề.",
    "ThuaDat_SoTo": "Số tờ bản đồ của thửa đó: 'Tờ bản đồ số' Giấy chứng nhận, rồi Đơn, giấy phép xây dựng, sơ đồ nhà ở. Chỉ số.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT theo địa danh HIỆN NAY, một dòng chữ, chép nguyên văn: dòng 'Thửa đất' của SƠ ĐỒ NHÀ Ở "
    "(phần địa chỉ sau diện tích / loại đất, vd 'TDP 5 (phường Nam Lý cũ), phường Đồng Hới, tỉnh Quảng Trị'), rồi 'Vị trí xây "
    "dựng' của giấy phép xây dựng (bỏ phần 'thửa đất số …, tờ bản đồ số …'), rồi Đơn ('địa chỉ: A (nay là B)' → ghép phần tổ / "
    "thôn của A với B). Chỉ có Giấy chứng nhận thì bỏ field (dùng ThuaDat_DiaChiTrenGcn). KHÔNG phải nơi cư trú.",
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
# Địa chỉ thửa là một dòng chữ (địa danh mới của sơ đồ nhà ở / giấy phép, hoặc nguyên văn Giấy chứng nhận), không tách cấp.
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
