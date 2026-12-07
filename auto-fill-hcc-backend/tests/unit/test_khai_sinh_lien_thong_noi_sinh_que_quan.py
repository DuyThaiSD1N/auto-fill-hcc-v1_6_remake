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
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện đa khoa Bình An, 12 Đường Một"
    # Hai cơ sở khác tên → giữ tờ khai.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Gcs_NoiSinh": gcs, "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phan Thiết", "diaChi": "Bệnh viện Đa khoa Hoà Bình, số 3 Đường Hai"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Đa khoa Hoà Bình, số 3 Đường Hai"


def test_que_quan_khong_lay_noi_cu_tru_cha():
    residence = {"tinh": "Bắc Ninh", "xa": "Phường Kinh Bắc", "diaChi": "Thôn Một"}
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "ThongTinBo_HoTen": "VŨ VĂN BA", "Tk_NoiCuTruCha": residence,
                    "ThongTinBo_NoiCuTru": residence})
    assert not out.get("QqDiaChi")
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "ThongTinBo_HoTen": "VŨ VĂN BA", "Tk_NoiCuTruCha": residence,
                    "ThongTinBo_QueQuan": {"tinh": "Bắc Ninh", "xa": "Tam Đa", "diaChi": ""}})
    assert out["QqDiaChi"]["xa"] == "Xã Tam Đa"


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
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện đa khoa Bình An - Phúc Trường Minh, số 8 đường Một"
    # Khác loại cơ sở (Sản Nhi vs Đa khoa) cùng tên địa danh → vẫn giữ tờ khai.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Gcs_NoiSinh": gcs, "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phan Thiết", "diaChi": "Bệnh viện Sản Nhi Bình An, số 8 đường Hai"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Sản Nhi Bình An, số 8 đường Hai"
