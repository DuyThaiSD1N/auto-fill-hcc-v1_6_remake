"""Liên thông khai sinh: nơi sinh theo bản in giấy chứng sinh khi dòng viết tay của tờ khai đọc lệch; quê quán của trẻ không
lấy nơi cư trú của cha; thanh tra tên xã xét nhãn trên cả dòng OCR gốc."""

from app.pipelines._shared.thanh_tra import ten_xa
from app.pipelines.khai_sinh_lien_thong.process.mapper import enrich


def _by_name(values: dict) -> dict:
    return {f["name"]: f.get("value") for f in enrich([{"name": k, "value": v} for k, v in values.items()])}


_SAN_NHI = {"tinh": "Lâm Đồng", "xa": "", "diaChi": "Bệnh viện Sản - Nhi tỉnh Lâm Đồng"}


def test_to_khai_chi_con_so_nha_va_xa_doc_lech_thi_theo_giay_chung_sinh():
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Gcs_NoiSinh": _SAN_NHI, "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "huyen": "Đà Lạt", "xa": "Long Bình", "diaChi": "57 Thành Mẫu"}})
    assert out["NsDiaChi"]["xa"] == "Phường Lang Biang - Đà Lạt"
    assert "Sản - Nhi" in out["NsDiaChi"]["diaChi"]


def test_to_khai_dia_chi_nha_co_xa_doc_duoc_thi_giu_to_khai():
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Gcs_NoiSinh": _SAN_NHI, "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phường Xuân Hương - Đà Lạt", "diaChi": "Số 5 đường A"}})
    assert out["NsDiaChi"]["diaChi"] == "Số 5 đường A"


def test_cung_co_so_thi_so_nha_duong_theo_ban_in():
    gcs = {"tinh": "Lâm Đồng", "xa": "Phường Phan Thiết", "diaChi": "Bệnh viện đa khoa Bình An, 12 Đường Một"}
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Gcs_NoiSinh": gcs, "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phan Thiết", "diaChi": "Bệnh viện Đa khoa Bình An, số 1 số 2 Một"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện đa khoa Bình An"
    # Hai cơ sở khác tên → giữ tờ khai.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Gcs_NoiSinh": gcs, "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phan Thiết", "diaChi": "Bệnh viện Đa khoa Hoà Bình, số 3 Đường Hai"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Đa khoa Hoà Bình"


def test_que_quan_khong_lay_noi_cu_tru_cha():
    residence = {"tinh": "Bắc Ninh", "xa": "Phường Kinh Bắc", "diaChi": "Thôn Một"}
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "ThongTinBo_HoTen": "VŨ VĂN BA", "Tk_NoiCuTruCha": residence,
                    "ThongTinBo_NoiCuTru": residence})
    assert not out.get("QqDiaChi")
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "ThongTinBo_HoTen": "VŨ VĂN BA", "Tk_NoiCuTruCha": residence,
                    "ThongTinBo_QueQuan": {"tinh": "Bắc Ninh", "xa": "Tam Đa", "diaChi": ""}})
    assert out["QqDiaChi"]["xa"] == "Xã Tam Đa"


def test_que_quan_thon_xa_tinh_bi_tach_thanh_xa_huyen_thi_dao_lai():
    # Dòng "Vân Sơn - Lục Nam - Bắc Ninh" (thôn - xã hiện hành - tỉnh) bị LLM đếm từ cuối ra huyen=Lục Nam,
    # xa=Vân Sơn → trước đây trượt bảng 3 khoá và lấy nhầm xã cũ Vân Sơn ở huyện khác.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_QueQuanCon": {
        "tinh": "Bắc Ninh", "huyen": "Lục Nam", "xa": "Vân Sơn", "diaChi": ""}})
    assert out["QqDiaChi"]["xa"] == "Phường Lục Nam"
    assert out["QqDiaChi"]["diaChi"] in ("Vân Sơn", "Thôn Vân Sơn")
    # Chi tiết sẵn có giữ lại, thôn đứng trước.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_QueQuanCon": {
        "tinh": "Bắc Ninh", "huyen": "Lục Nam", "xa": "Vân Sơn", "diaChi": "Số 5"}})
    assert out["QqDiaChi"]["xa"] == "Phường Lục Nam"
    assert out["QqDiaChi"]["diaChi"].endswith("Vân Sơn, Số 5")


def test_que_quan_xa_cu_that_cua_huyen_khong_bi_dao():
    from app.pipelines.khai_sinh_lien_thong.process.mapper import _area, _thon_read_as_ward
    from app.pipelines._shared.area_remap import city_province_area, remap_area
    # Xã cũ đã nhập vào chính xã mang tên huyện: không coi là thôn.
    assert _thon_read_as_ward("Bắc Ninh", "Cương Sơn", "Số 5", "Lục Nam") == ("Cương Sơn", "Số 5", "Lục Nam")
    # Tên xã không phải thôn của xã mang tên huyện: giữ nguyên.
    assert _thon_read_as_ward("Bắc Ninh", "Không Có Thôn", "", "Lục Nam") == ("Không Có Thôn", "", "Lục Nam")
    # Địa chỉ 3 cấp thật (phường cũ của thành phố cũ) đi đúng đường cũ.
    value = {"tinh": "Lâm Đồng", "huyen": "Bảo Lộc", "xa": "Phường 2", "diaChi": "Tổ 5"}
    before = city_province_area(remap_area({"tinh": "Lâm Đồng", "xa": "2", "diaChi": "Tổ 5"}, huyen_hint="Bảo Lộc"))
    assert _area(value) == before
    assert _area(value)["diaChi"] == "Tổ 5"


def test_thanh_tra_que_quan_khong_nhan_dong_noi_cu_tru_bi_trich_cat_nhan():
    slot = ten_xa.Slot(ten_xa.HOMETOWN_RE, "QUÊ QUÁN của MẸ")
    value = {"tinh": "Bắc Ninh", "xa": "", "diaChi": ""}
    documents = [{"name": "a.pdf", "text": "Nơi cư trú: Thôn Một, xã Tam Đa, tỉnh Bắc Ninh\nQuê quán: xã Tam Đa, tỉnh Bắc Ninh"}]
    quote = "Thôn Một, xã Tam Đa, tỉnh Bắc Ninh"
    assert not ten_xa._grounded(slot, value, quote, "Xã Tam Đa", ten_xa._source_line(quote, documents))
    quote = "Quê quán: xã Tam Đa, tỉnh Bắc Ninh"
    assert ten_xa._grounded(slot, value, quote, "Xã Tam Đa", ten_xa._source_line(quote, documents))


_TWO_CARDS = """CĂN CƯỚC CÔNG DÂN
Citizen Identity Card
Số / No.: 001190000001
Họ và tên / Full name:
NGUYỄN THỊ MẸ
Quê quán / Place of origin:
Tam Đa, Yên Phong, Bắc Ninh
CĂN CƯỚC CÔNG DÂN
Citizen Identity Card
Số / No.: 001088000002
Họ và tên / Full name:
VŨ VĂN BA
Quê quán / Place of origin:
Đông Phong, Yên Phong, Bắc Ninh"""


def test_thanh_tra_que_quan_cha_doc_dong_que_quan_ngay_sau_so_cua_cha():
    from app.pipelines.khai_sinh_lien_thong.thanh_tra import dia_chi, trang
    pages = trang.pages([{"name": "cccd.pdf", "text": _TWO_CARDS}])
    values = {"ThongTinBo_SoDinhDanh": "001088000002", "ThongTinMe_QueQuan": {"tinh": "Bắc Ninh", "xa": "Tam Đa"}}
    area, quote, _ = dia_chi.hometown_fix(values, pages)
    assert (area["xa"], area["huyen"], area["tinh"]) == ("Đông Phong", "Yên Phong", "Bắc Ninh")
    assert quote == "Đông Phong, Yên Phong, Bắc Ninh"
    # Số của cha đứng trước thẻ mẹ: gặp số thẻ kế tiếp thì dừng, không lấy quê quán của mẹ.
    swapped = _TWO_CARDS.replace("001190000001", "X").replace("001088000002", "001190000001").replace("X", "001088000002")
    values["ThongTinBo_SoDinhDanh"] = "001088000002"
    pages = trang.pages([{"name": "cccd.pdf", "text": swapped.replace("Quê quán / Place of origin:\nTam Đa", "Nơi ở:\nTam Đa")}])
    assert dia_chi.hometown_fix(values, pages) is None
    # Đã có nguồn quê quán của cha / tờ khai → không đề xuất.
    pages = trang.pages([{"name": "cccd.pdf", "text": _TWO_CARDS}])
    assert dia_chi.hometown_fix({**values, "ThongTinBo_QueQuan": {"tinh": "Bắc Ninh", "xa": "Tam Đa"}}, pages) is None
    assert dia_chi.hometown_fix({**values, "Tk_QueQuanCon": {"tinh": "Bắc Ninh", "xa": "Tam Đa"}}, pages) is None


def test_ten_chi_nhanh_viet_tay_doc_lech_van_la_mot_co_so_theo_ban_in():
    # Tờ khai ngăn tên cơ sở với số nhà bằng " - " và đọc lệch đuôi tên chi nhánh / tên đường.
    gcs = {"tinh": "Lâm Đồng", "xa": "Phường Phan Thiết", "diaChi": "Bệnh viện đa khoa Bình An - Phúc Trường Minh, số 8 đường Một"}
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Gcs_NoiSinh": gcs, "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phan Thiết", "diaChi": "Bệnh viện Đa khoa Bình An - Phúc Trinh - Số 8 Đường Mội"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện đa khoa Bình An - Phúc Trường Minh"
    # Khác loại cơ sở (Sản Nhi vs Đa khoa) cùng tên địa danh → vẫn giữ tờ khai.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Gcs_NoiSinh": gcs, "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phan Thiết", "diaChi": "Bệnh viện Sản Nhi Bình An, số 8 đường Hai"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Sản Nhi Bình An"

def test_chi_tiet_noi_sinh_chi_ghi_ten_co_so_y_te():
    # req_955f277a249d (07/12/2026): chi tiết chỉ ghi tên cơ sở, không kèm số nhà / đường / phường / tỉnh.
    gcs = {"tinh": "Hà Nội", "xa": "Từ Liêm",
           "diaChi": "Bệnh viện đa khoa Hồng Ngọc - Phúc Trường Minh, số 8 đường Châu Văn Liêm"}
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Gcs_NoiSinh": gcs, "Tk_NoiSinh": {
        "tinh": "Hà Nội", "xa": "Từ Liêm",
        "diaChi": "Bệnh viện Đa khoa Hồng Ngọc - Phúc Trinh - Số 8 Đường Châu Văn Kiếm"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện đa khoa Hồng Ngọc - Phúc Trường Minh"
    assert out["NsDiaChi"]["xa"] == "Phường Từ Liêm"
    # Cắt "- Số …" và đuôi địa danh hành chính khi bảng không có cơ sở.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phan Thiết", "diaChi": "Bệnh viện Đa khoa Bình An - Số 8 Đường Một - phường Phan Thiết"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Đa khoa Bình An"
    # "số 2" thuộc tên cơ sở (không có tên đường sau) → giữ.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phan Thiết", "diaChi": "Bệnh viện Đa khoa Bình An số 2"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Đa khoa Bình An số 2"
    # Sinh ở nhà → giữ nguyên địa chỉ.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phường Xuân Hương - Đà Lạt", "diaChi": "Số 5 đường A"}})
    assert out["NsDiaChi"]["diaChi"] == "Số 5 đường A"


def test_ten_co_so_theo_bang_chi_khi_giay_ghi_tat():
    from app.pipelines._shared.hospital_lookup import hospital_name
    # Giấy ghi tắt → tên đầy đủ trong bảng.
    assert hospital_name("BV Hoàn Mỹ - TP Đà Lạt", "Lâm Đồng") == "Bệnh viện Đa khoa Hoàn Mỹ Đà Lạt"
    # Giấy ghi đúng tên (khác dấu câu) → giữ chữ trên giấy.
    assert hospital_name("Bệnh viện Sản - Nhi Bắc Ninh số 2", "Bắc Ninh") == "Bệnh viện Sản - Nhi Bắc Ninh số 2"
    # Giấy ghi thêm tên chi nhánh bảng không có → không thay bằng tên bảng ngắn hơn.
    assert hospital_name("Bệnh viện Đa khoa Hồng Ngọc - Chi nhánh Mới", "Hà Nội") is None


def test_benh_vien_bo_sung_ha_noi_quang_tri_07_12_2026():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    assert lookup_hospital("Bệnh viện Đa khoa TTH Quảng Bình, 99 Điện Biên Phủ", "Quảng Trị")["xa"] == "Phường Đồng Hới"
    assert lookup_hospital("BV TTH Quảng Bình", "Quảng Bình")["xa"] == "Phường Đồng Hới"
    assert lookup_hospital("Nhà hộ sinh A, 36 Ngô Quyền", "Hà Nội")["xa"] == "Phường Cửa Nam"
    assert lookup_hospital("Nhà hộ sinh quận Đống Đa", "Hà Nội")["xa"] == "Phường Văn Miếu - Quốc Tử Giám"
    assert lookup_hospital("PKĐK khu vực Tri Thủy", "Hà Nội")["xa"] == "Xã Đại Xuyên"
    # "Nhà hộ sinh" trơn không đủ để biết cơ sở nào.
    assert lookup_hospital("Nhà hộ sinh", "Hà Nội") is None


def test_benh_vien_sai_chinh_ta_ten_van_tra_dung_xa():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    assert lookup_hospital("Bệnh viện Đa khoa TTH Quảng Binh", "Quảng Trị")["xa"] == "Phường Đồng Hới"
    assert lookup_hospital("Nhà hô sinh quận Đống Đa", "Hà Nội")["xa"] == "Phường Văn Miếu - Quốc Tử Giám"


def test_chi_tiet_cu_tru_cha_me_chi_giu_phan_duoi_xa():
    out = _by_name({
        "Tk_HoTenCon": "VŨ AN",
        "ThongTinBo_HoTen": "VŨ VĂN BA",
        "ThongTinMe_HoTen": "NGUYỄN THỊ MẸ",
        "Tk_NoiCuTruCha": {
            "tinh": "Hà Nội",
            "xa": "Phường Cửa Nam",
            "diaChi": "Số 12 đường A, phường Cửa Nam, thành phố Hà Nội",
        },
        "Tk_NoiCuTruMe": {
            "tinh": "Hà Nội",
            "xa": "Phường Cửa Nam",
            "diaChi": "Thôn Hòa Bình xã Cửa Nam tỉnh Hà Nội",
        },
    })
    assert out["ChaDiaChi"]["diaChi"] == "Số 12 đường A"
    assert out["MeDiaChi"]["diaChi"] == "Thôn Hòa Bình"


# req_461400d8ee18 (07/12/2026): OCR thật của văn bản đồng ý (trang 3) — người thân (ông ngoại) đi đăng ký.
_OCR_VAN_BAN_DONG_Y = """VĂN BẢN ĐỒNG Ý CHO NGƯỜI THÂN
ĐI ĐĂNG KÝ KHAI SINH
Chúng tôi gồm có:
Họ tên chồng: LÊ VĂN HÙNG Ngày sinh: 15/03/1990
Số CCCD: 046091000001 cấp ngày: 10/05/2021 nơi cấp: CTCCS QLHC VTTXH
Thường trú tại: P.1203, tổ 21 N, phường Sơn Trà, thành phố Đà Nẵng
Họ tên vợ: NGUYỄN THỊ HOA Ngày sinh: 12/02/1992
Số CCCD: 068192000002 cấp ngày: 18/06/2021 nơi cấp: CTCCS QLHC VTTXH
Thường trú tại: 38 đường Yersin, phường Xuân Hương - Đà Lạt, tỉnh Lâm Đồng
Đồng cho ông/bà nội/người của bé là ông/bà:
Họ tên: NGUYỄN VĂN TÁM Ngày sinh: 01/01/1965
Địa chỉ tại: 38 đường Yersin, phường Xuân Hương - Đà Lạt, tỉnh Lâm Đồng
Nơi sinh: Bệnh viện Từ Dũ, 284 Cống Quỳnh, p.Bến Thành, TP.HCM"""

# Giá trị LLM trả cho req_461400d8ee18: tờ khai viết tay OCR "Từ Biên", dòng nơi sinh vỡ nên xã lấy nhầm
# "Phường Thuận An" của dòng quê quán; số nhà mẹ "38" đọc thành "8".
_REQ_4614 = [
    {"name": "Tk_HoTenCon", "value": "LÊ THỊ AN"},
    {"name": "ThongTinBo_HoTen", "value": "LÊ VĂN HÙNG"},
    {"name": "ThongTinBo_SoDinhDanh", "value": "046091000001"},
    {"name": "ThongTinMe_HoTen", "value": "NGUYỄN THỊ HOA"},
    {"name": "ThongTinMe_SoDinhDanh", "value": "068192000002"},
    {"name": "Gcs_NoiSinh", "value": {"tinh": "TP. Hồ Chí Minh", "xa": "", "diaChi": "Bệnh viện Từ Dũ, 284 Cổng Quỳnh"}},
    {"name": "Gcs_NoiThuongTruMe", "value": {"tinh": "Tỉnh Lâm Đồng", "xa": "Phường Xuân Hương", "diaChi": "38 Yersin"}},
    {"name": "Tk_NoiSinh", "value": {"tinh": "Thành phố Hồ Chí Minh", "xa": "Phường Thuận An",
                                     "diaChi": "Bệnh Viện Từ Biên, 284 Cống Quỳnh"}},
    {"name": "Tk_QueQuanCon", "value": {"tinh": "Thành phố Huế", "xa": "Phường Thuận An"}},
    {"name": "Tk_NoiCuTruCha", "value": {"tinh": "Thành phố Đà Nẵng", "xa": "Phường Sơn Trà",
                                         "diaChi": "P 1B03 Tổ 21 N"}},
    {"name": "Tk_NoiCuTruMe", "value": {"tinh": "Lâm Đồng", "xa": "Phường Xuân Hương", "diaChi": "8 Yersin"}},
]


def _fields(values, ocr_text=""):
    return {f["name"]: f["value"] for f in enrich([dict(v) for v in values], ocr_text=ocr_text)}


def test_req_4614_noi_sinh_theo_giay_chung_sinh_va_cu_tru_theo_van_ban_dong_y():
    fields = _fields(_REQ_4614, _OCR_VAN_BAN_DONG_Y)
    # Tờ khai "Từ Biên" không có trong bảng, giấy chứng sinh "Từ Dũ" có → tên theo bản in, xã theo bảng bệnh viện.
    assert fields["NsDiaChi"]["xa"] == "Phường Bến Thành"
    assert fields["NsDiaChi"]["tinh"] == "Hồ Chí Minh"
    assert fields["NsDiaChi"]["diaChi"] == "Bệnh viện Từ Dũ"
    # Văn bản đồng ý do cha mẹ ghi, cùng xã với tờ khai → chi tiết theo văn bản.
    assert fields["ChaDiaChi"]["diaChi"] == "P.1203, tổ 21 N"
    assert fields["MeDiaChi"]["diaChi"] == "38 đường Yersin"


def test_khong_co_van_ban_dong_y_so_nha_me_theo_giay_chung_sinh_in():
    fields = _fields(_REQ_4614)
    # "8 Yersin" (tờ khai) và "38 Yersin" (giấy chứng sinh in) cùng xã, cùng đường → theo bản in.
    assert fields["MeDiaChi"]["diaChi"] == "38 Yersin"
    assert fields["ChaDiaChi"]["diaChi"] == "P 1B03 Tổ 21 N"
    # Khác tên đường (chuyển nhà trong xã) → giữ tờ khai.
    values = [v if v["name"] != "Tk_NoiCuTruMe" else {**v, "value": {
        "tinh": "Lâm Đồng", "xa": "Phường Xuân Hương", "diaChi": "12 Trần Phú"}} for v in _REQ_4614]
    assert _fields(values)["MeDiaChi"]["diaChi"] == "12 Trần Phú"


def test_van_ban_dong_y_khac_xa_hoac_khac_nguoi_thi_giu_to_khai():
    # Văn bản ghi xã khác tờ khai → giữ tờ khai.
    ocr = _OCR_VAN_BAN_DONG_Y.replace("phường Sơn Trà, thành phố Đà Nẵng", "phường Hải Châu, thành phố Đà Nẵng")
    assert _fields(_REQ_4614, ocr)["ChaDiaChi"]["diaChi"] == "P 1B03 Tổ 21 N"
    # Họ tên trên văn bản không phải cha của hồ sơ → bỏ qua văn bản.
    ocr = _OCR_VAN_BAN_DONG_Y.replace("Họ tên chồng: LÊ VĂN HÙNG", "Họ tên chồng: NGUYỄN VĂN KHÁC")
    assert _fields(_REQ_4614, ocr)["ChaDiaChi"]["diaChi"] == "P 1B03 Tổ 21 N"
    # Dòng "Địa chỉ tại" của người được ủy quyền không bị lấy làm nơi cư trú mẹ khi khối vợ không có dòng thường trú.
    ocr = _OCR_VAN_BAN_DONG_Y.replace(
        "Thường trú tại: 38 đường Yersin, phường Xuân Hương - Đà Lạt, tỉnh Lâm Đồng\n", "")
    assert _fields(_REQ_4614, ocr)["MeDiaChi"]["diaChi"] == "38 Yersin"


def test_chi_tiet_cu_tru_khong_cat_so_phong_hay_ten_duong_tinh_lo():
    out = _by_name({
        "Tk_HoTenCon": "VŨ AN", "ThongTinBo_HoTen": "VŨ VĂN BA", "ThongTinMe_HoTen": "NGUYỄN THỊ MẸ",
        "Tk_NoiCuTruCha": {"tinh": "Đà Nẵng", "xa": "Phường Sơn Trà", "diaChi": "Tổ 5, P.302 nhà A, phường Sơn Trà"},
        "Tk_NoiCuTruMe": {"tinh": "Lâm Đồng", "xa": "Phường Xuân Hương", "diaChi": "Số 12 đường Tỉnh lộ 10"},
    })
    assert out["ChaDiaChi"]["diaChi"] == "Tổ 5, P.302 nhà A"
    assert out["MeDiaChi"]["diaChi"] == "Số 12 đường Tỉnh lộ 10"


def test_bang_benh_vien_tp_ho_chi_minh_07_12_2026():
    # Bảng TP.HCM mới (gồm Bình Dương, Bà Rịa - Vũng Tàu cũ), phường/xã theo danh mục sau 01/7/2025.
    import json
    from pathlib import Path

    from app.pipelines._shared.area_remap import is_current_area
    from app.pipelines._shared.hospital_lookup import lookup_hospital

    path = Path(__file__).parents[2] / "app/pipelines/_shared/data_bv/bv_tp_ho_chi_minh.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    assert len(rows) > 300
    assert [r["ten"] for r in rows if not is_current_area("Hồ Chí Minh", r["xa"])] == []
    for row in rows:
        assert lookup_hospital(row["ten"], "Hồ Chí Minh")["xa"] == row["xa"], row["ten"]
    assert lookup_hospital("BV Hùng Vương", "TP.HCM")["xa"] == "Phường Chợ Lớn"
    assert lookup_hospital("BV Nhân Dân 115, 527 Sư Vạn Hạnh", "Hồ Chí Minh")["xa"] == "Phường Hòa Hưng"
    assert lookup_hospital("Bệnh viện Đa khoa Bình Dương", "Hồ Chí Minh")["xa"] == "Phường Phú Lợi"
    assert lookup_hospital("BVĐK Bà Rịa", "Hồ Chí Minh")["xa"] == "Phường Tam Long"
    # Cùng tên, khác tỉnh: lọc theo tỉnh.
    assert lookup_hospital("Bệnh viện Mỹ Đức", "Hồ Chí Minh")["xa"] == "Phường Tân Bình"
    assert lookup_hospital("Bệnh viện Mỹ Đức", "Hà Nội")["xa"] == "Xã Mỹ Đức"
    # Tên chung không có trong bảng không được khớp nhầm vào cơ sở khác.
    assert lookup_hospital("Bệnh viện Mắt Sài Gòn", "Hồ Chí Minh") is None
    assert lookup_hospital("Bệnh viện Sài Gòn ITO Phú Nhuận", "Hồ Chí Minh") is None


def test_noi_sinh_bo_khoa_phong_va_ten_tat_theo_ten_day_du_trong_bang():
    # Giấy chứng sinh ghi "Tại: Khoa Sản- <tên cơ sở rút gọn>": nơi sinh là cơ sở, tên theo bảng bệnh viện.
    for dia in ("Khoa Sản- Bệnh viện đa khoa Lâm Đồng", "Bệnh viện Đa khoa Lâm Đồng, Khoa Sản"):
        out = _by_name({"Tk_HoTenCon": "VŨ AN", "Gcs_NoiSinh": {"tinh": "Lâm Đồng", "xa": "", "diaChi": dia}})
        assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Đa khoa tỉnh Lâm Đồng"
    # "Phòng khám …" là tên cơ sở, không bỏ.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Gcs_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phường Xuân Hương - Đà Lạt", "diaChi": "Phòng khám đa khoa An Phúc"}})
    assert out["NsDiaChi"]["diaChi"] == "Phòng khám đa khoa An Phúc"


def test_ngay_dang_ky_ket_hon_trung_ngay_sinh_hoac_chua_du_tuoi_thi_bo_trong():
    base = {"Tk_HoTenCon": "VŨ AN", "GcnKetHon_So": "12/2020", "GcnKetHon_Vo_NgaySinh": "05/06/1998",
            "GcnKetHon_Chong_NgaySinh": "07/08/1995", "Gcs_NgaySinhCon": "09/10/2026"}
    # OCR chép lặp dòng ngày sinh vào chỗ dòng ngày đăng ký → không điền ngày sinh làm ngày đăng ký.
    for wrong in ("05/06/1998", "09/10/2026", "01/01/2010"):
        assert not _by_name({**base, "GcnKetHon_NgayCap": wrong}).get("GiayCNKHNgayCap")
    assert _by_name({**base, "GcnKetHon_NgayCap": "21/10/2025"})["GiayCNKHNgayCap"] == "21/10/2025"
    # Nguồn trên sai thì dòng người dân chép trên tờ khai bù.
    out = _by_name({**base, "GcnKetHon_NgayCap": "05/06/1998", "Tk_GcnKetHon_NgayCap": "21/10/2025"})
    assert out["GiayCNKHNgayCap"] == "21/10/2025"
