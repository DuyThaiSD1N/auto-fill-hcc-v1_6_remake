"""Facts nguồn cho "Quảng Trị - Đăng ký đất đai, cấp Giấy chứng nhận lần đầu" (1.013978).

Form Form.io bước 1 CÙNG TEMPLATE với giao đất, chuyển mục đích Quảng Trị (file Mapping_DangKyDatDai_CapGCN_LanDau, sheet
"Mapping form DVC" trùng khít tập data[...]) nên dùng chung UI_COMP_BY_NAME. Khác ở NGUỒN: hồ sơ chính là Đơn đăng ký
đất đai (Mẫu số 19, hay viết tay) + giấy tờ nguồn gốc đất (hợp đồng chuyển nhượng, văn bản khai nhận di sản) + phiếu
đo đạc / trích đo; nội dung yêu cầu ghép từ thửa đất + nguồn gốc.
"""

from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

FIELDS: list[dict] = [
    {
        "name": "ChuHoSo_HoTen",
        "desc": "Họ tên CHỦ HỒ SƠ = người sử dụng đất đứng tên Đơn đăng ký đất đai (mục '1. a) Họ và tên'). Đơn viết tay "
        "khó đọc thì chép theo bản in cùng người: văn bản khai nhận di sản ('Tôi tên là: Bà …'), lời chứng công chứng, "
        "tờ khai thuế ('[04] Người nộp thuế'), phiếu đo đạc. Chép đúng chữ in trên giấy (giữ chữ IN HOA nếu giấy in "
        "hoa), giữ dấu. Không lấy bên chuyển nhượng, người để lại di sản, người từ chối nhận di sản.",
    },
    {"name": "ChuHoSo_NgaySinh", "desc": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy: CCCD, văn bản khai nhận di sản/lời chứng ('Sinh ngày 2/3/1975' -> '02/03/1975'), Đơn ('Năm sinh: 02/03/1975'), tờ khai thuế. Chỉ có năm thì bỏ field."},
    {"name": "ChuHoSo_GioiTinh", "desc": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — CCCD, danh xưng Ông/Bà gắn với chính người đó, vai vợ (Nữ)/chồng (Nam) với người để lại di sản. Không suy từ tên."},
    {"name": "ChuHoSo_SoDinhDanh", "desc": "Số CCCD/căn cước 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD, văn bản khai nhận di sản ('Căn cước công dân số'), Đơn mục 1.b, tờ khai '[07] Số định danh'. KHÔNG lấy CMND cũ 9 số trong hợp đồng chuyển nhượng cũ khi đã có số 12 số."},
    {"name": "ChuHoSo_NgayCap", "desc": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy, cùng số với ChuHoSo_SoDinhDanh. Ưu tiên BẢN IN (văn bản công chứng: '… cấp ngày … tại …', mặt sau CCCD) hơn chữ viết tay trên Đơn — Đơn viết tay hay ghi nhầm năm. KHÔNG lấy ngày ký đơn, ngày công chứng."},
    {"name": "ChuHoSo_NoiCap", "desc": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp. Ưu tiên bản in công chứng / CCCD ('Cục cảnh sát Quản lý hành chính về trật tự xã hội') hơn cách ghi chung trên Đơn ('Bộ Công an')."},
    {"name": "ChuHoSo_NoiCuTru", "desc": "NƠI THƯỜNG TRÚ của CHỦ HỒ SƠ, object {quocGia,tinh,xa,chiTietDuoiXa}: số nhà, đường lấy theo CCCD / văn bản công chứng / Đơn mục 1.c; phường/xã và tỉnh lấy theo địa danh MỚI ghi trên Đơn, tờ khai thuế ('[09] Xã/phường', '[10] Tỉnh'). Giấy cũ ghi phường/xã trước sắp xếp thì vẫn trả tên ghi trên giấy, không tự đoán. KHÔNG lấy địa chỉ thửa đất."},
    {"name": "ChuHoSo_DienThoai", "desc": "Số điện thoại của CHỦ HỒ SƠ, chỉ chữ số: Đơn mục 'Điện thoại liên hệ', tờ khai '[11] Điện thoại', '[04.8] Điện thoại'."},
    {"name": "ChuHoSo_Email", "desc": "Email của CHỦ HỒ SƠ nếu giấy tờ ghi địa chỉ email thật; để trống/dấu chấm thì bỏ field."},
    {"name": "NguoiNop_HoTen", "desc": "Họ tên BÊN ĐƯỢC ỦY QUYỀN thực hiện thủ tục, CHỈ khi hồ sơ có giấy/văn bản ủy quyền cho cá nhân. Không có ủy quyền thì BỎ field."},
    {"name": "NguoiNop_NgaySinh", "desc": "Ngày sinh đầy đủ của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy. Chỉ có năm thì bỏ field."},
    {"name": "NguoiNop_GioiTinh", "desc": "Giới tính BÊN ĐƯỢC ỦY QUYỀN: Nam/Nữ theo danh xưng Ông/Bà hoặc CCCD."},
    {"name": "NguoiNop_SoDinhDanh", "desc": "Số CCCD/căn cước của BÊN ĐƯỢC ỦY QUYỀN, chỉ chữ số."},
    {"name": "NguoiNop_NgayCap", "desc": "Ngày cấp căn cước của BÊN ĐƯỢC ỦY QUYỀN, dd/mm/yyyy, cùng số với NguoiNop_SoDinhDanh."},
    {"name": "NguoiNop_NoiCap", "desc": "Nơi cấp căn cước của BÊN ĐƯỢC ỦY QUYỀN."},
    {"name": "NguoiNop_NoiCuTru", "desc": "NƠI CƯ TRÚ của BÊN ĐƯỢC ỦY QUYỀN, object {quocGia,tinh,xa,chiTietDuoiXa}: 'Thường trú tại' ở mục bên được ủy quyền."},
    {"name": "NguoiNop_DienThoai", "desc": "Số điện thoại của chính BÊN ĐƯỢC ỦY QUYỀN nếu giấy tờ ghi."},
    {"name": "NguoiNop_Email", "desc": "Email của BÊN ĐƯỢC ỦY QUYỀN nếu có."},
    {"name": "VoChong_HoTen", "desc": "Họ tên VỢ/CHỒNG CÒN SỐNG cùng đứng tên người sử dụng đất trên Đơn đăng ký (người thứ 2 ở mục 1, danh sách Mẫu 19a). KHÔNG lấy người đã chết / người để lại di sản, không lấy con, người từ chối nhận di sản. Không có thì bỏ field."},
    {"name": "VoChong_SoDinhDanh", "desc": "Số CCCD của VỢ/CHỒNG ở VoChong_HoTen, chỉ chữ số."},
    {"name": "ThuaDat_SoThua", "desc": "Số thửa đất ĐANG ĐĂNG KÝ: ưu tiên phiếu đo đạc chỉnh lý / mảnh trích đo ('Thửa đất số'), rồi Đơn mục 2.a. Hợp đồng, văn bản khai nhận di sản có thể kê nhiều thửa — chỉ lấy thửa ghi trên Đơn. Chỉ số, vd '12'."},
    {"name": "ThuaDat_SoTo", "desc": "Số tờ bản đồ của thửa đang đăng ký: phiếu đo đạc / mảnh trích đo, rồi Đơn mục 2.2. Chỉ số, vd '5'."},
    {"name": "ThuaDat_DienTich", "desc": "Diện tích thửa đang đăng ký (m²) ghi dạng số như trên giấy, vd '120,5': ưu tiên phiếu đo đạc / mảnh trích đo ('Diện tích sau đo đạc chỉnh lý', 'Tổng diện tích'), rồi Đơn mục 2.c. Không lấy tổng diện tích nhiều thửa trong hợp đồng."},
    {"name": "ThuaDat_LoaiDat", "desc": "Loại đất / mục đích sử dụng của thửa đang đăng ký, ưu tiên ký hiệu trên phiếu đo đạc / mảnh trích đo (vd 'LUK', 'ONT', 'CLN'), rồi Đơn mục 2.d."},
    {"name": "ThuaDat_DiaChi", "desc": "ĐỊA CHỈ THỬA ĐẤT, object {quocGia,tinh,xa,chiTietDuoiXa}, theo địa danh MỚI: Đơn mục 2.b ('TDP …, P. …'), tờ khai thuế (địa chỉ thửa đất); phiếu đo đạc, văn bản khai nhận di sản hay ghi địa danh cũ (thôn, xã, thành phố) — chỉ dùng khi không có nguồn mới. KHÔNG phải nơi thường trú."},
    {"name": "ThuaDat_XaCu", "desc": "Tên xã/phường CŨ (trước sắp xếp) của thửa đất nếu Đơn ghi kèm ('(xã X cũ)') hoặc giấy cũ ghi khác tên phường/xã mới, vd 'xã Phước Hòa'. Không có thì bỏ field."},
    {
        "name": "ThuaDat_NguonGoc",
        "desc": "Nguồn gốc sử dụng đất, một câu ngắn kèm loại giấy và ngày (Đơn mục 2.e, hợp đồng, văn bản khai nhận di sản), "
        "vd 'nhận chuyển nhượng (hợp đồng ngày 01/02/2003) và nhận thừa kế (văn bản khai nhận di sản công chứng ngày "
        "03/04/2024)'. Không ghi họ tên, số CCCD. Không có thì bỏ field.",
    },
]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
