"""Facts nguồn cho "Quảng Trị - Đăng ký tài sản gắn liền với thửa đất đã được cấp Giấy chứng nhận hoặc đăng ký thay đổi về
tài sản gắn liền với đất…" (1.013995).

Form Form.io bước 1 CÙNG TEMPLATE với các thủ tục đất đai Quảng Trị (file Mapping_DangKyBienDong_TaiSan_QuangTri,
sheet "TD - Thay đổi TS (thường)" trùng khít tập data[...]: Phần I người nộp, Phần II chủ hồ sơ, noidungyeucaugiaiquyet,
form "Thông tin chi tiết" test1/test2/diaChiThuaDat/test4/test5) nên dùng chung UI_COMP_BY_NAME và bộ facts của đính chính
GCN Quảng Trị (cũng nguồn Đơn đăng ký biến động Mẫu 18), viết lại mô tả theo hồ sơ đăng ký tài sản:
- chủ hồ sơ = người THỨ NHẤT đứng Đơn mục "1. Người sử dụng đất…" ("1.1. Tên"), vợ/chồng = người thứ hai ("1.2. Tên");
- nguồn theo thứ tự của file mapping: CCCD → Đơn → Giấy chứng nhận (dòng tặng cho / chuyển nhượng mới nhất ở "Những thay
  đổi sau khi cấp") → tờ khai lệ phí trước bạ → giấy phép xây dựng / bìa hồ sơ thiết kế → biên lai thuế;
- địa chỉ thửa đất theo địa danh MỚI của tờ khai lệ phí trước bạ mục 1.2 (Giấy chứng nhận, giấy phép xây dựng ghi địa danh
  cũ); giấy phép xây dựng, biên lai thuế lập từ 2012–2013 ghi địa chỉ, phường cũ.
"""

from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.schema import FIELDS as _BASE_FIELDS
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.schema import UI_COMP_BY_NAME  # noqa: F401

_DESC = {
    "ChuHoSo_HoTen": "Họ tên CHỦ HỒ SƠ = người THỨ NHẤT đứng Đơn đăng ký biến động mục '1. Người sử dụng đất, chủ sở hữu "
    "tài sản gắn liền với đất…' (dòng '1.1. Tên'). Nguồn: CCCD của đúng người → Đơn → Giấy chứng nhận: người NHẬN ở dòng "
    "tặng cho/chuyển nhượng MỚI NHẤT của 'Những thay đổi sau khi cấp Giấy chứng nhận' (không có dòng đó thì mục 'I. Người "
    "sử dụng đất…') → tờ khai lệ phí trước bạ [04] (tên ĐẦU TIÊN) → giấy phép xây dựng '1. Cấp cho'. Chỉ HỌ TÊN (bỏ 'Ông/"
    "Bà', số CCCD viết liền sau), giữ chữ IN HOA như Đơn / thẻ. Người ở mục I Giấy chứng nhận khi đã có dòng tặng cho là "
    "CHỦ CŨ, không dùng.",
    "ChuHoSo_NgaySinh": "Ngày sinh đầy đủ của CHỦ HỒ SƠ, dd/mm/yyyy, CHỈ theo thẻ CCCD của đúng người hoặc giấy ghi đủ 'sinh "
    "ngày …'. Đơn, tờ khai, giấy phép xây dựng không ghi ngày sinh; KHÔNG suy năm từ số CCCD, không bịa 01/01 → bỏ field.",
    "ChuHoSo_GioiTinh": "Giới tính CHỦ HỒ SƠ: Nam/Nữ — CCCD, danh xưng 'Ông/Bà' gắn với chính người đó (Giấy chứng nhận 'Tặng "
    "cho Ông …', bìa hồ sơ thiết kế 'ÔNG: …').",
    "ChuHoSo_SoDinhDanh": "Số CCCD/căn cước 12 số của CHỦ HỒ SƠ, chỉ chữ số: CCCD → Đơn '1.1. … Số CCCD' → Giấy chứng nhận "
    "dòng thay đổi ('Tặng cho Ông …, CCCD: …') → tờ khai [06] (số ĐẦU TIÊN khi ghi hai số). KHÔNG lấy CMND 9 số của chủ cũ "
    "ở mục I Giấy chứng nhận, mã số thuế ở biên lai.",
    "ChuHoSo_NgayCap": "Ngày cấp CCCD của CHỦ HỒ SƠ, dd/mm/yyyy: thẻ CCCD (mặt sau) → cụm 'cấp ngày …' ngay sau số CCCD của "
    "CHÍNH người này trên Đơn ('… do Cục Cảnh sát … cấp ngày 10/4/2021'). KHÔNG lấy ngày cấp Giấy chứng nhận, giấy phép xây "
    "dựng, ngày lập đơn, ngày xác nhận thay đổi.",
    "ChuHoSo_NoiCap": "Nơi cấp CCCD của CHỦ HỒ SƠ, cùng dòng với số và ngày cấp ('do Cục Cảnh sát Quản lý hành chính về trật "
    "tự xã hội cấp'); thẻ CCCD gắn chip ký 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI' → 'Cục Cảnh sát "
    "quản lý hành chính về trật tự xã hội'. KHÔNG lấy cơ quan cấp Giấy chứng nhận, 'Kính gửi'.",
    "ChuHoSo_NoiCuTru": "NƠI CƯ TRÚ HIỆN TẠI của CHỦ HỒ SƠ theo địa danh MỚI, object {quocGia,tinh,xa,chiTietDuoiXa}: CCCD → "
    "Đơn 'Địa chỉ thường trú' → Giấy chứng nhận 'cùng trú tại' ở dòng thay đổi mới nhất → tờ khai [07]. Phường cũ trên thẻ "
    "đổi sang phường mới theo Đơn ('Phước Long, Nha Trang' → 'Phường Nam Nha Trang'). KHÔNG lấy địa chỉ thửa đất ('Lô 77 "
    "khu tập thể …'), địa chỉ trên giấy phép xây dựng / biên lai thuế cũ.",
    "ChuHoSo_DienThoai": "Số điện thoại của CHỦ HỒ SƠ: Đơn '1.3. Điện thoại liên hệ' → tờ khai [10]. Chỉ chữ số. KHÔNG lấy "
    "số trên giấy phép xây dựng, biên lai thuế.",
    "ChuHoSo_Email": "Email ở Đơn '1.3. Hộp thư điện tử' / tờ khai [12] nếu có địa chỉ thật; để trống thì bỏ field.",
    "VoChong_HoTen": "Họ tên người THỨ HAI cùng đứng tên: Đơn '1.2. Tên', Giấy chứng nhận dòng thay đổi ('và Bà …'), tờ khai "
    "[04] (tên thứ hai). Theo CCCD của người đó nếu có (giữ chữ IN HOA như Đơn); bỏ 'Ông/Bà'. Một người đứng tên thì bỏ "
    "field.",
    "VoChong_SoDinhDanh": "Số CCCD 12 số của đúng người ở VoChong_HoTen, chỉ chữ số: CCCD, Đơn '1.2. … Số CCCD', Giấy chứng "
    "nhận dòng thay đổi, tờ khai [06] (số THỨ HAI).",
    "Don_NoiDungDeNghi": "Chép NGUYÊN VĂN câu nội dung ở mục '3. Nội dung biến động' của Đơn (vd 'Bổ sung tài sản gắn liền với "
    "đất.'), KHÔNG chép các dòng gạch đầu dòng liệt kê giấy tờ nộp kèm ('- Giấy chứng nhận đã cấp; Giấy phép xây dựng số "
    "…', '- Căn cước công dân (bản sao)'), dừng trước 'Cam đoan…'. Mục để trống thì bỏ field.",
    "ThuaDat_SoThua": "Số thửa: Giấy chứng nhận 'a) Thửa đất số' / trang bổ sung 'Thửa đất số' → tờ khai '1.1. Thửa đất số'. "
    "Chỉ số. KHÔNG lấy số hiệu đỉnh thửa, số lô ('lô 77'), số phát hành Giấy chứng nhận.",
    "ThuaDat_SoTo": "Số tờ bản đồ: Giấy chứng nhận 'tờ bản đồ số' / trang bổ sung → tờ khai '1.1. … Tờ bản đồ số'. Chỉ số in "
    "trên giấy; chữ viết tay ghi thêm bên cạnh ('→ 99 Nam') không lấy khi tờ khai vẫn ghi số in.",
    "ThuaDat_DiaChi": "ĐỊA CHỈ THỬA ĐẤT theo địa danh MỚI, object {quocGia,tinh,xa,chiTietDuoiXa}: tờ khai lệ phí trước bạ "
    "'1.2. Địa chỉ thửa đất' (+ 1.2.2 Phường/xã, 1.2.4 Tỉnh) → Giấy chứng nhận 'b) Địa chỉ' thửa đất (địa danh cũ, đổi sang "
    "phường mới) → giấy phép xây dựng 'Vị trí xây dựng'. KHÔNG lấy nơi thường trú của người.",
}

FIELDS: list[dict] = [{**field, "desc": _DESC.get(field["name"], field["desc"])} for field in _BASE_FIELDS]

ALLOWED = {field["name"] for field in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("ChuHoSo_NgaySinh", "ChuHoSo_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("ChuHoSo_NoiCuTru", "NguoiNop_NoiCuTru", "ThuaDat_DiaChi"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"
