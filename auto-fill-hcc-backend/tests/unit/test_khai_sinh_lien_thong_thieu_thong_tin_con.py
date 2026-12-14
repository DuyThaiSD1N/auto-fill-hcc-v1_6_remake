"""Khai sinh liên thông: thông tin giấy chứng nhận kết hôn chép trên dòng in sẵn của TỜ KHAI (hồ sơ không kèm giấy
kết hôn thật) vẫn phải điền; giấy kết hôn thật thì thắng tờ khai."""
from app.pipelines.khai_sinh_lien_thong.process.mapper import enrich


def _gcn(values: dict) -> dict:
    out = enrich([{"name": k, "value": v} for k, v in values.items()])
    return {f["name"]: f.get("value") for f in out if f["name"].startswith("GiayCNKH")}


def test_chi_co_dong_to_khai_van_dien_bo_dau_cham():
    out = _gcn({"Tk_GcnKetHon_So": "49...", "Tk_GcnKetHon_QuyenSo": "....", "Tk_GcnKetHon_NgayCap": "24/06/2023",
                "Tk_GcnKetHon_NoiCap": "UBND xã A"})
    assert out == {"GiayCNKHSo": "49", "GiayCNKHNgayCap": "24/06/2023", "GiayCNKHNoiCap": "UBND xã A"}


def test_giay_ket_hon_that_thang_to_khai_to_khai_bu_o_thieu():
    out = _gcn({"GcnKetHon_So": "12", "GcnKetHon_NgayCap": "01/02/2020", "Tk_GcnKetHon_So": "21",
                "Tk_GcnKetHon_NoiCap": "UBND xã B"})
    assert out == {"GiayCNKHSo": "12", "GiayCNKHNgayCap": "01/02/2020", "GiayCNKHNoiCap": "UBND xã B"}


def _by_name(values: dict) -> dict:
    return {f["name"]: f.get("value") for f in enrich([{"name": k, "value": v} for k, v in values.items()])}


def test_me_chi_co_nam_sinh_lay_ngay_day_du_tu_giay_ket_hon_khi_trung_ten():
    out = _by_name({"ThongTinMe_HoTen": "TRẦN THỊ MAI", "ThongTinMe_SoDinhDanh": "001190000001",
                    "ThongTinMe_NgaySinh": "1990", "GcnKetHon_Vo_HoTen": "Trần Thị Mai",
                    "GcnKetHon_Vo_NgaySinh": "07/05/1990", "GcnKetHon_Vo_SoGiayTo": "123456789"})
    assert out["MeNgaySinh"] == "07/05/1990"
    assert out["MeSoGiayTo"] == "001190000001"


def test_bu_thong_tin_me_khi_trung_so_giay_to_khong_ghi_de_nguon_uu_tien():
    out = _by_name({"ThongTinMe_HoTen": "LÊ THU HÀ", "ThongTinMe_SoDinhDanh": "001190000002",
                    "ThongTinMe_DanToc": "Tày", "GcnKetHon_Vo_HoTen": "Lê Thu Hằng",
                    "GcnKetHon_Vo_SoGiayTo": "001190000002", "GcnKetHon_Vo_NgaySinh": "01/02/1991",
                    "GcnKetHon_Vo_DanToc": "Kinh"})
    assert out["MeNgaySinh"] == "01/02/1991"
    assert out["MeMaDanToc"] == "Tày"


def test_khong_bu_khi_ben_vo_tren_giay_ket_hon_la_nguoi_khac():
    out = _by_name({"ThongTinMe_HoTen": "PHẠM THỊ LAN", "ThongTinMe_NgaySinh": "1992",
                    "GcnKetHon_Vo_HoTen": "Đỗ Thị Hoa", "GcnKetHon_Vo_NgaySinh": "03/04/1992"})
    assert out["MeNgaySinh"] == "1992"


def test_nam_sinh_lech_thi_giu_giay_chung_sinh():
    out = _by_name({"ThongTinMe_HoTen": "PHẠM THỊ LAN", "ThongTinMe_NgaySinh": "1992",
                    "GcnKetHon_Vo_HoTen": "Phạm Thị Lan", "GcnKetHon_Vo_NgaySinh": "03/04/1993"})
    assert out["MeNgaySinh"] == "1992"


def test_ten_benh_vien_in_hoa_viet_lai_theo_quy_tac():
    out = _by_name({"Gcs_HoTenCon": "VŨ AN", "Gcs_NoiSinh": {
        "tinh": "Bắc Ninh", "diaChi": "BỆNH VIỆN SẢN - NHI BẮC NINH SỐ 2 TỈNH BẮC NINH"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Sản - Nhi Bắc Ninh số 2"


def test_ten_benh_vien_tuyen_tinh_in_hoa_giu_ten_tinh():
    out = _by_name({"Gcs_HoTenCon": "VŨ AN", "Gcs_NoiSinh": {
        "tinh": "Lai Châu", "xa": "Tân Phong", "diaChi": "BỆNH VIỆN ĐA KHOA TỈNH LAI CHÂU"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện đa khoa tỉnh Lai Châu"


def test_ten_benh_vien_da_viet_thuong_giu_nguyen():
    out = _by_name({"Gcs_HoTenCon": "VŨ AN", "Gcs_NoiSinh": {
        "tinh": "Hà Nội", "xa": "Hai Bà Trưng", "diaChi": "Bệnh viện Phụ sản Hà Nội"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Phụ sản Hà Nội"


def test_me_khong_co_noi_cu_tru_lay_dong_thuong_tru_tren_giay_chung_sinh():
    out = _by_name({"ThongTinMe_HoTen": "TRẦN THỊ MAI", "Gcs_NoiThuongTruMe": {
        "tinh": "Bắc Ninh", "xa": "Phường Kinh Bắc", "diaChi": "Thôn A"}})
    assert out["MeDiaChi"]["diaChi"] == "Thôn A"
    assert out["MeDiaChi"]["tinh"] == "Bắc Ninh"


def test_noi_cu_tru_me_van_uu_tien_nguon_khac_truoc_giay_chung_sinh():
    out = _by_name({"ThongTinMe_HoTen": "TRẦN THỊ MAI",
                    "ThongTinMe_NoiCuTru": {"tinh": "Bắc Ninh", "xa": "Phường Kinh Bắc", "diaChi": "Thôn B"},
                    "Gcs_NoiThuongTruMe": {"tinh": "Bắc Ninh", "xa": "Phường Kinh Bắc", "diaChi": "Thôn A"}})
    assert out["MeDiaChi"]["diaChi"] == "Thôn B"


def test_ten_phuong_ngan_ocr_sai_dau_van_sua_ve_danh_muc():
    out = _by_name({"ThongTinBo_HoTen": "NGUYỄN VĂN AN", "Tk_NoiCuTruCha": {
        "tinh": "Hồ Chí Minh", "xa": "Bản Cờ", "diaChi": "12 Đường A"}})
    assert out["ChaDiaChi"]["xa"] == "Phường Bàn Cờ"


def test_ten_phuong_ngan_lech_mot_chu_khong_doan():
    out = _by_name({"ThongTinBo_HoTen": "NGUYỄN VĂN AN", "Tk_NoiCuTruCha": {
        "tinh": "Hồ Chí Minh", "xa": "Bàn Lờ", "diaChi": "12 Đường A"}})
    assert out["ChaDiaChi"]["xa"] == "Bàn Lờ"


def test_phuong_so_trung_nhieu_huyen_dung_khoa_huyen_de_chon_xa():
    # "Phường 1" cũ có ở cả Bảo Lộc lẫn Đà Lạt (Lâm Đồng): thiếu cấp huyện thì remap để trống xã, có thì chọn đúng.
    out = _by_name({"ThongTinBo_HoTen": "NGUYỄN VĂN AN", "Tk_NoiCuTruCha": {
        "tinh": "Lâm Đồng", "huyen": "Bảo Lộc", "xa": "Phường 1", "diaChi": "Tổ 5"}})
    assert out["ChaDiaChi"] == {"tinh": "Lâm Đồng", "xa": "Phường 1 Bảo Lộc", "diaChi": "Tổ 5"}
    out = _by_name({"ThongTinMe_HoTen": "TRẦN THỊ MAI", "Tk_NoiCuTruMe": {
        "tinh": "Lâm Đồng", "huyen": "Đà Lạt", "xa": "1", "diaChi": "Số 2 Đường A"}})
    assert out["MeDiaChi"]["xa"] == "Phường Xuân Hương - Đà Lạt"
    assert "huyen" not in out["MeDiaChi"]


def test_noi_de_nghi_dktt_ct01_chi_dien_chi_tiet():
    out = _by_name({"Ct01_ChuHoHoTen": "LÊ VĂN CHỦ", "Ct01_NoiDeNghiDktt": {
        "tinh": "Tỉnh C", "xa": "Phường B", "diaChi": "12 Đường A"}})
    assert out["DkttDiaChi"] == {"diaChi": "12 Đường A"}


def test_noi_de_nghi_dktt_cat_phan_phuong_xa_bi_dinh_vao_chi_tiet():
    out = _by_name({"Ct01_NoiDeNghiDktt": {
        "xa": "Phường B", "diaChi": "Đăng ký thường trú tại 12 Đường A, phường B, tỉnh C"}})
    assert out["DkttDiaChi"] == {"diaChi": "12 Đường A"}
    out = _by_name({"Ct01_NoiDeNghiDktt": {"xa": "B", "diaChi": "12 Đường A phường B"}})
    assert out["DkttDiaChi"] == {"diaChi": "12 Đường A"}


def test_khong_co_noi_de_nghi_dktt_thi_khong_phat_o():
    out = _by_name({"Ct01_ChuHoHoTen": "LÊ VĂN CHỦ", "Ct01_NoiDeNghiDktt": {"tinh": "Tỉnh C", "xa": "Phường B"}})
    assert "DkttDiaChi" not in out


# ── Người mục 1 tờ CT01 dưới 6 tuổi = người được khai sinh ──
def _ngay(days_ago: int) -> str:
    from datetime import date, timedelta
    return (date.today() - timedelta(days=days_ago)).strftime("%d/%m/%Y")


def test_ct01_tre_duoi_6_tuoi_la_nguoi_duoc_khai_sinh_khi_chung_sinh_chua_dat_ten():
    out = _by_name({
        "Gcs_HoTenCon": "CHƯA ĐẶT TÊN", "Gcs_GioiTinhCon": "Nữ", "Gcs_NgaySinhCon": _ngay(30),
        "ThongTinMe_HoTen": "Trần Thị Mẹ", "ThongTinBo_HoTen": "Nguyễn Văn Bố",
        "Ct01_HoTen": "Nguyễn Thị Bé", "Ct01_NgaySinh": _ngay(30), "Ct01_GioiTinh": "Nữ",
        "Ct01_ChuHoHoTen": "Lê Thị Chủ",
    })
    assert (out["Ho"], out["ChuDem"], out["Ten"]) == ("NGUYỄN", "THỊ", "BÉ")
    assert out["DkttChuHo"] == "LÊ THỊ CHỦ"


def test_ct01_tre_duoi_6_tuoi_bu_ca_ngay_sinh_gioi_tinh_khi_khong_co_giay_chung_sinh():
    out = _by_name({"ThongTinMe_HoTen": "Trần Thị Mẹ",
                    "Ct01_HoTen": "Nguyễn Văn Bé", "Ct01_NgaySinh": _ngay(400).replace("/", "-"),
                    "Ct01_GioiTinh": "Nam"})
    assert (out["Ho"], out["ChuDem"], out["Ten"]) == ("NGUYỄN", "VĂN", "BÉ")
    assert out["NgaySinh"] == _ngay(400) and out["GioiTinh"] == "Nam"


def test_ct01_ten_thang_ten_du_dinh_tren_giay_chung_sinh_nhung_thua_to_khai():
    base = {"Gcs_HoTenCon": "Nguyễn Văn Dự", "Ct01_HoTen": "Nguyễn Văn Chốt", "Ct01_NgaySinh": _ngay(10)}
    assert _by_name(base)["Ten"] == "CHỐT"
    assert _by_name({**base, "Tk_HoTenCon": "Nguyễn Văn Khai"})["Ten"] == "KHAI"


def test_ct01_nguoi_tu_6_tuoi_tro_len_khong_phai_tre_khai_sinh():
    out = _by_name({"Gcs_GioiTinhCon": "Nữ", "Ct01_HoTen": "Trần Thị Mẹ", "Ct01_NgaySinh": "23/06/2000"})
    assert "Ten" not in out
    # Vừa tròn 6 tuổi cũng không tính.
    from datetime import date
    today = date.today()
    sixth = (today.replace(year=today.year - 6) if (today.month, today.day) != (2, 29)
             else today.replace(year=today.year - 6, day=28))
    out = _by_name({"Gcs_GioiTinhCon": "Nữ", "Ct01_HoTen": "Nguyễn Văn Lớn",
                    "Ct01_NgaySinh": sixth.strftime("%d/%m/%Y")})
    assert "Ten" not in out


def test_ct01_khong_co_ngay_sinh_hoac_ten_trung_nguoi_lon_thi_khong_lay():
    assert "Ten" not in _by_name({"Gcs_GioiTinhCon": "Nữ", "Ct01_HoTen": "Nguyễn Văn Bé"})
    for adult in ({"ThongTinMe_HoTen": "Trần Thị Mẹ"}, {"ThongTinBo_HoTen": "Trần Thị Mẹ"},
                  {"Ct01_ChuHoHoTen": "Trần Thị Mẹ"}):
        out = _by_name({**adult, "Gcs_GioiTinhCon": "Nữ", "Ct01_HoTen": "Trần Thị Mẹ", "Ct01_NgaySinh": _ngay(5)})
        assert "Ten" not in out


# ── Giám hộ trên thẻ BHYT = mẹ theo tài khoản ──
def test_phuong_nha_trang_giam_ho_tren_the_bhyt_la_me():
    from app.pipelines.khai_sinh_lien_thong.process import mapper

    nha_trang = {"tinh": "Tỉnh Khánh Hòa", "xa": "Phường Nha Trang"}
    options = mapper.with_account_process_options({}, nha_trang, mapper.PROCEDURE_KEY)
    assert options[mapper.NHA_TRANG_BHYT_OPTION] is True
    out = enrich([{"name": "ThongTinMe_HoTen", "value": "Trần Thị Mẹ"}], options)
    giam_ho = next(f for f in out if f["name"] == "NguoiGiamHo")
    assert giam_ho["value"] == "Thông tin mẹ" and giam_ho.get("default") is True
    assert "CskcbbdMa" not in {f["name"] for f in out}  # nơi KCB để cán bộ tự chọn


def test_bhyt_me_chi_bat_dung_phuong_nha_trang():
    from app.pipelines.khai_sinh_lien_thong.process import mapper

    for user in ({"tinh": "Tỉnh Khánh Hòa", "xa": "Phường Nam Nha Trang"},
                 {"tinh": "Tỉnh Khánh Hòa", "xa": "Phường Tây Nha Trang"},
                 {"tinh": "Tỉnh Lai Châu", "xa": "Phường Đoàn Kết"}, None):
        options = mapper.with_account_process_options({}, user, mapper.PROCEDURE_KEY)
        assert mapper.NHA_TRANG_BHYT_OPTION not in options
        assert _by_name_opts(options)["NguoiGiamHo"] == "Thông tin mẹ"  # mặc định chung
    # Client tự gửi cờ cũng bị server gỡ; thủ tục khác không bật.
    assert mapper.NHA_TRANG_BHYT_OPTION not in mapper.with_account_process_options(
        {mapper.NHA_TRANG_BHYT_OPTION: True}, {"tinh": "Tỉnh Lai Châu", "xa": "Phường Đoàn Kết"}, mapper.PROCEDURE_KEY)
    assert mapper.NHA_TRANG_BHYT_OPTION not in mapper.with_account_process_options(
        {}, {"tinh": "Tỉnh Khánh Hòa", "xa": "Phường Nha Trang"}, "khai-tu")


def test_phuong_bac_nha_trang_bo_mac_dinh_giam_ho_tren_the_bhyt():
    from app.pipelines.khai_sinh_lien_thong.process import mapper

    bac_nha_trang = {"tinh": "Tỉnh Khánh Hòa", "xa": "Phường Bắc Nha Trang"}
    options = mapper.with_account_process_options({}, bac_nha_trang, mapper.PROCEDURE_KEY)
    assert options[mapper.BAC_NHA_TRANG_NO_GUARDIAN_OPTION] is True
    assert mapper.NHA_TRANG_BHYT_OPTION not in options
    assert "NguoiGiamHo" not in _by_name_opts(options)  # cán bộ tự chọn
    # Phường khác vẫn giữ mặc định chung; client tự gửi cờ bị server gỡ; thủ tục khác không bật.
    for user in ({"tinh": "Tỉnh Khánh Hòa", "xa": "Phường Nam Nha Trang"},
                 {"tinh": "Tỉnh Khánh Hòa", "xa": "Phường Nha Trang"}, None):
        options = mapper.with_account_process_options(
            {mapper.BAC_NHA_TRANG_NO_GUARDIAN_OPTION: True}, user, mapper.PROCEDURE_KEY)
        assert mapper.BAC_NHA_TRANG_NO_GUARDIAN_OPTION not in options
        assert _by_name_opts(options)["NguoiGiamHo"] == "Thông tin mẹ"
    assert mapper.BAC_NHA_TRANG_NO_GUARDIAN_OPTION not in mapper.with_account_process_options(
        {}, bac_nha_trang, "khai-tu")


def _by_name_opts(options: dict) -> dict:
    return {f["name"]: f.get("value") for f in enrich([{"name": "ThongTinMe_HoTen", "value": "Trần Thị Mẹ"}], options)}


# ── Khối "Thông tin người yêu cầu": BE gửi mọi người trong giấy tờ, extension chọn theo CCCD/tên ──
def _nyc(values: dict) -> list[dict]:
    return (_by_name(values).get("NycBuThieu") or {}).get("nguoi") or []


_CHA_ME = {
    "ThongTinBo_HoTen": "Trần Văn Bố", "ThongTinBo_SoDinhDanh": "001090000011",
    "ThongTinBo_NgayCapCccd": "5/4/2021", "ThongTinBo_NoiCuTru": {"tinh": "Tỉnh C", "xa": "Xã B", "diaChi": "Thôn A"},
    "ThongTinMe_HoTen": "Lê Thị Mẹ", "ThongTinMe_SoDinhDanh": "001190000022",
    "ThongTinMe_NgayCapCccd": "02/08/2024", "ThongTinMe_NoiCapCccd": "BỘ CÔNG AN / MINISTRY OF PUBLIC SECURITY",
}


def test_cha_va_me_deu_la_ung_vien_nguoi_yeu_cau():
    people = {p["vaiTro"]: p for p in _nyc(_CHA_ME)}
    assert people["cha"]["cccd"] == "001090000011"
    assert people["cha"]["ten"] == "TRẦN VĂN BỐ"
    assert people["cha"]["gioiTinh"] == "Nam"
    assert people["cha"]["ngayCap"] == "05/04/2021"
    # Không in nơi cấp: CCCD 12 số cấp trước 01/7/2024 → Cục Cảnh sát.
    assert people["cha"]["noiCap"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert people["cha"]["noiCuTru"]["diaChi"] == "Thôn A"
    assert people["cha"]["loaiCuTru"] == "Thường trú" and people["cha"]["quocGia"] == "Việt Nam"
    assert people["me"]["gioiTinh"] == "Nữ"
    assert people["me"]["noiCap"] == "Bộ Công an"
    assert "noiCuTru" not in people["me"] and "loaiCuTru" not in people["me"]


def test_nguoi_thu_ba_tren_cccd_la_ung_vien_rieng():
    people = _nyc({**_CHA_ME, "NguoiKhac_HoTen": "Phạm Văn Ông", "NguoiKhac_SoDinhDanh": "001060000033",
                   "NguoiKhac_GioiTinh": "Nam", "NguoiKhac_NoiCuTru": {"tinh": "Tỉnh C", "xa": "Xã D"}})
    khac = next(p for p in people if p["vaiTro"] == "khac")
    assert khac["cccd"] == "001060000033" and khac["gioiTinh"] == "Nam"
    assert khac["noiCuTru"]["tinh"] == "Tỉnh C"
    assert "ngayCap" not in khac and "noiCap" not in khac  # chỉ có mặt trước: không suy nơi cấp


def test_to_khai_gop_vao_cha_khi_trung_so_dinh_danh_noi_cu_tru_to_khai_thang():
    people = _nyc({**_CHA_ME, "Tk_NguoiYeuCau_HoTen": "Trần Văn Bố", "Tk_NguoiYeuCau_SoGiayTo": "001090000011",
                   "Tk_NguoiYeuCau_NgayCap": "01/01/2020",
                   "Tk_NguoiYeuCau_NoiCuTru": {"tinh": "Tỉnh C", "xa": "Xã E", "diaChi": "Xóm 2"}})
    assert [p["vaiTro"] for p in people] == ["cha", "me"]
    cha = people[0]
    assert cha["ngayCap"] == "05/04/2021"  # ngày in trên thẻ thắng chữ viết tay
    assert cha["noiCuTru"]["diaChi"] == "Xóm 2"


def test_to_khai_gop_vao_me_theo_ten_khi_khong_ghi_so():
    people = _nyc({**_CHA_ME, "Tk_NguoiYeuCau_HoTen": "LE THI ME",
                   "Tk_NguoiYeuCau_NoiCuTru": {"tinh": "Tỉnh C", "xa": "Xã B", "diaChi": "Thôn A"}})
    me = next(p for p in people if p["vaiTro"] == "me")
    assert me["noiCuTru"]["diaChi"] == "Thôn A"
    assert len(people) == 2


def test_to_khai_cung_ten_khac_so_la_nguoi_khac():
    people = _nyc({**_CHA_ME, "Tk_NguoiYeuCau_HoTen": "Trần Văn Bố", "Tk_NguoiYeuCau_SoGiayTo": "001090000099",
                   "Tk_NguoiYeuCau_NoiCuTru": {"tinh": "Tỉnh C", "xa": "Xã F"}})
    assert [p["vaiTro"] for p in people] == ["cha", "me", "toKhai"]


def test_cmnd_9_so_khong_suy_noi_cap():
    people = _nyc({"NguoiKhac_HoTen": "Đỗ Văn Ông", "NguoiKhac_SoDinhDanh": "123456789",
                   "NguoiKhac_NgayCapCccd": "01/01/2015"})
    assert people[0]["ngayCap"] == "01/01/2015" and "noiCap" not in people[0]


def test_khong_co_gi_de_bu_thi_khong_phat_o():
    assert _nyc({"ThongTinBo_HoTen": "Trần Văn Bố"}) == [
        {"vaiTro": "cha", "ten": "TRẦN VĂN BỐ", "gioiTinh": "Nam"}
    ]
    assert "NycBuThieu" not in _by_name({"Gcs_HoTenCon": "TRẦN AN"})


# LLM hay bỏ sót thẻ người thứ ba → mapper đọc thẳng mặt trước/mặt sau thẻ trong văn bản OCR.
_OCR_THE = """===== CCCD cha.pdf =====
CĂN CƯỚC CÔNG DÂN
Số / No.: 001090000011
Họ và tên / Full name:
TRẦN VĂN BỐ
Giới tính / Sex: Nam Quốc tịch / Nationality: Việt Nam
Nơi thường trú / Place of residence: Thôn A
Xã B, Huyện K, Tỉnh C
Có giá trị đến: 01/01/2040
───── Trang 2/2 ─────
Ngày, tháng, năm / Date, month, year: 3/2/2022
CỤC TRƯỞNG CỤC CẢNH SÁT
IDVNM0900000111001090000011<<4

===== anh_nguoi_nop.jpg =====
CĂN CƯỚC CÔNG DÂN
Số / No: 001204000044
Họ và tên / Full name:
PHẠM VĂN ÔNG
Giới tính / Sex: Nam Quốc tịch / Nationality: Việt Nam
Nơi thường trú / Place of residence: Tổ 5
Phường D, Quận E, Tỉnh C
Có giá trị đến: 01/01/2045

===== CT01.pdf =====
9. Số định danh cá nhân của chủ hộ: 001090000011
"""


def test_doc_the_nguoi_thu_ba_tu_ocr_khi_llm_bo_sot():
    out = enrich([{"name": "ThongTinBo_HoTen", "value": "Trần Văn Bố"},
                  {"name": "ThongTinBo_SoDinhDanh", "value": "001090000011"}], ocr_text=_OCR_THE)
    people = {p["vaiTro"]: p for p in next(f for f in out if f["name"] == "NycBuThieu")["value"]["nguoi"]}
    assert set(people) == {"cha", "khac"}
    # Cha: LLM không trả ngày cấp → bù từ mặt sau thẻ (ghép theo số định danh trong dòng MRZ).
    assert people["cha"]["ngayCap"] == "03/02/2022"
    assert people["cha"]["noiCap"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    khac = people["khac"]
    assert khac["cccd"] == "001204000044" and khac["ten"] == "PHẠM VĂN ÔNG" and khac["gioiTinh"] == "Nam"
    assert khac["noiCuTru"]["tinh"] == "Tỉnh C"
    assert khac["noiCuTru"]["diaChi"] == "Tổ 5"
    assert "ngayCap" not in khac  # chỉ có mặt trước


def test_so_dinh_danh_tren_giay_khac_khong_thanh_the():
    from app.pipelines.khai_sinh_lien_thong.process.mapper import _cards_from_ocr
    assert [c["cccd"] for c in _cards_from_ocr(_OCR_THE)] == ["001090000011", "001204000044"]


# ── Quê quán con: giấy không có gì của cha → theo quê quán mẹ (viền vàng) ──
def test_que_quan_con_theo_me_khi_khong_co_nguon_cua_cha():
    out = enrich([{"name": "ThongTinMe_HoTen", "value": "Trần Thị Mẹ"},
                  {"name": "ThongTinMe_QueQuan", "value": {"tinh": "Bắc Ninh", "xa": "Kinh Bắc", "diaChi": ""}}], {})
    qq = next(f for f in out if f["name"] == "QqDiaChi")
    assert qq["value"]["tinh"] == "Bắc Ninh" and qq.get("default") is True
    out = enrich([{"name": "ThongTinMe_HoTen", "value": "Trần Thị Mẹ"},
                  {"name": "ThongTinMe_QueQuan", "value": {"tinh": "Bắc Ninh", "xa": "Kinh Bắc", "diaChi": ""}},
                  {"name": "ThongTinBo_HoTen", "value": "Lê Văn Cha"},
                  {"name": "ThongTinBo_QueQuan", "value": {"tinh": "Lai Châu", "xa": "Bình Lư", "diaChi": ""}}], {})
    qq = next(f for f in out if f["name"] == "QqDiaChi")
    assert qq["value"]["tinh"] == "Lai Châu" and not qq.get("default")


# ── Phường Lâm Viên (Lâm Đồng): quê quán con theo cha, kể cả khi trẻ sinh ở Lâm Đồng ──
_SINH_LAM_DONG = [
    {"name": "Gcs_NoiSinh", "value": {"tinh": "Lâm Đồng", "xa": "Xuân Hương", "diaChi": "Bệnh viện A"}},
    {"name": "ThongTinMe_HoTen", "value": "Trần Thị Mẹ"},
    {"name": "ThongTinMe_QueQuan", "value": {"tinh": "Hải Phòng"}},
    {"name": "ThongTinBo_HoTen", "value": "Lê Văn Cha"},
    {"name": "ThongTinBo_QueQuan", "value": {"tinh": "Lai Châu", "xa": "Bình Lư", "diaChi": ""}},
]


def _que_quan(options: dict) -> dict:
    return next(f for f in enrich([dict(f) for f in _SINH_LAM_DONG], options) if f["name"] == "QqDiaChi")


def test_phuong_lam_vien_que_quan_con_theo_cha_du_sinh_o_lam_dong():
    from app.pipelines.khai_sinh_lien_thong.process import mapper

    for xa in ("Phường Lâm Viên", "Phường Lâm Viên - Đà Lạt"):
        options = mapper.with_account_process_options({}, {"tinh": "Tỉnh Lâm Đồng", "xa": xa}, mapper.PROCEDURE_KEY)
        assert options[mapper.LAM_VIEN_HOMETOWN_FATHER_OPTION] is True
        qq = _que_quan(options)
        assert qq["value"]["tinh"] == "Lai Châu" and not qq.get("default")
    # Phường Đà Lạt khác / tỉnh khác giữ quy định cũ: sinh ở Lâm Đồng → quê quán mẹ.
    for user in ({"tinh": "Tỉnh Lâm Đồng", "xa": "Phường Xuân Hương - Đà Lạt"},
                 {"tinh": "Tỉnh Khánh Hòa", "xa": "Phường Nha Trang"}, None):
        options = mapper.with_account_process_options(
            {mapper.LAM_VIEN_HOMETOWN_FATHER_OPTION: True}, user, mapper.PROCEDURE_KEY)
        assert mapper.LAM_VIEN_HOMETOWN_FATHER_OPTION not in options
        assert _que_quan(options)["value"]["tinh"] == "Hải Phòng"
    assert mapper.LAM_VIEN_HOMETOWN_FATHER_OPTION not in mapper.with_account_process_options(
        {}, {"tinh": "Tỉnh Lâm Đồng", "xa": "Phường Lâm Viên"}, "khai-tu")


def test_phuong_lam_vien_cha_khong_co_que_quan_van_theo_me_vien_vang():
    from app.pipelines.khai_sinh_lien_thong.process import mapper

    options = {mapper.LAM_VIEN_HOMETOWN_FATHER_OPTION: True}
    out = enrich([dict(f) for f in _SINH_LAM_DONG if f["name"] != "ThongTinBo_QueQuan"], options)
    qq = next(f for f in out if f["name"] == "QqDiaChi")
    assert qq["value"]["tinh"] == "Hải Phòng" and qq.get("default") is True


# ── Tên con trên giấy chứng sinh chưa đặt tên ──
def test_ten_con_chua_dat_khong_dien():
    for name in ("BÉ GÁI", "Bé trai", "CON BÀ TRẦN THỊ MẸ", "TE1700000000000"):
        assert "Ten" not in _by_name({"Gcs_HoTenCon": name, "ThongTinMe_HoTen": "Trần Thị Mẹ"})


# ── Quan hệ của trẻ với chủ hộ (CT01, chủ hộ không phải cha / mẹ) ──
def test_quan_he_voi_chu_ho_theo_nhan_cua_form():
    def relation(raw):
        return _by_name({"Ct01_ChuHoHoTen": "Lê Văn Ông", "Ct01_ChuHoSoDinhDanh": "001050000001",
                         "Ct01_QuanHeVoiChuHo": raw}).get("DkttMaQuanHe")
    assert relation("Con") == "Con đẻ"
    assert relation("Ông nội") == "Cháu nội"  # ghi vai của chủ hộ → vai của trẻ
    assert relation("Bà ngoại") == "Cháu ngoại"
    assert relation("cháu cố") == "Chắt"
    assert relation("Cháu") == "Cháu"  # không đoán nội / ngoại
    assert relation("Chủ hộ") is None


def test_ten_co_so_in_hoa_kem_dia_chi_chi_doi_kieu_chu_cum_in_hoa():
    from app.pipelines.khai_sinh_lien_thong.process.mapper import _facility_name_case
    assert _facility_name_case("BỆNH VIỆN ĐA KHOA AN BÌNH, 12 Đường Số 3") == "Bệnh viện đa khoa An Bình, 12 Đường Số 3"
    assert _facility_name_case("BỆNH VIỆN ĐA KHOA AN BÌNH, 12 ĐƯỜNG SỐ 3") == "Bệnh viện đa khoa An Bình, 12 Đường số 3"


# ── Chủ hộ CT01 bị OCR chép tên trẻ (mục 1) sang mục 7 → lấy lại ở khối chữ ký "Ý KIẾN CỦA CHỦ HỘ" ──
_CT01_KY_LE_HOA = """===== CT01.pdf =====
7. Họ, chữ đệm và tên chủ hộ: Lê MINH AN
8. Mối quan hệ với chủ hộ: cháu nội
9. Số định danh cá nhân của chủ hộ: 051054000123
Ý KIẾN CỦA CHỦ HỘ(3) Ý KIẾN CỦA CHỦ SỞ HỮU CHỖ Ở HỢP PHÁP(4) Ý KIẾN CỦA CHA HOẶC MẸ HOẶC NGƯỜI GIÁM HỘ(5) NGƯỜI KÊ KHAI(6)
Hòa Lê Hòa Hà Thị Mai Lê Văn Tùng
Lê Hoà Lê Hoà Hà Thị Mai Lê Văn Tùng
(7) Họ và tên: .... (7) Họ và tên: ....
"""
_CT01_CHU_HO_LA_TRE = {
    "Tk_HoTenCon": "LÊ MINH AN", "Ct01_HoTen": "LÊ MINH AN", "Ct01_NgaySinh": "03/11/2026",
    "Ct01_ChuHoHoTen": "Lê MINH AN", "Ct01_ChuHoSoDinhDanh": "051054000123", "Ct01_QuanHeVoiChuHo": "cháu nội",
    "ThongTinBo_HoTen": "Lê Văn Tùng", "ThongTinBo_SoDinhDanh": "051097000456",
    "ThongTinMe_HoTen": "Hà Thị Mai", "ThongTinMe_SoDinhDanh": "051300000789",
    "Tk_NguoiYeuCau_HoTen": "Lê Văn Tùng",
}


def _dktt(values: dict, ocr_text: str) -> dict:
    out = enrich([{"name": k, "value": v} for k, v in values.items()], {}, ocr_text=ocr_text)
    return {f["name"]: f.get("value") for f in out if f["name"].startswith("Dktt")}


def test_chu_ho_trung_ten_tre_lay_lai_o_khoi_chu_ky():
    out = _dktt(_CT01_CHU_HO_LA_TRE, _CT01_KY_LE_HOA)  # req_4442c8e9daf3
    assert out["DkttChuHo"] == "LÊ HÒA"
    assert out["DkttChuhoSoGiayTo"] == "051054000123"
    assert out["DkttMaQuanHe"] == "Cháu nội"


def test_chu_ho_trung_ten_tre_khong_co_khoi_chu_ky_de_trong():
    out = _dktt(_CT01_CHU_HO_LA_TRE, "")
    assert "DkttChuHo" not in out  # không điền tên trẻ vào ô chủ hộ
    assert out["DkttChuhoSoGiayTo"] == "051054000123"


def test_chu_ho_trung_ten_tre_khoi_chu_ky_chi_ghi_mot_lan_de_trong():
    # Tên lạ chỉ một lần trong khối (không có chữ ký tắt / cột chủ sở hữu xác nhận) → không đoán.
    ocr = "Ý KIẾN CỦA CHỦ HỘ(3)\nLÂM ĐỒNG, ngày 30 tháng 11 năm 2026\nTrần Văn Lạ\n"
    assert "DkttChuHo" not in _dktt(_CT01_CHU_HO_LA_TRE, ocr)


def test_chu_ho_chu_ky_tat_va_ho_ten():
    ocr = "Ý KIẾN CỦA CHỦ HỘ(4)\nĐồng ý\nSáu\nNguyễn Kim Sáu\n"
    assert _dktt(_CT01_CHU_HO_LA_TRE, ocr)["DkttChuHo"] == "NGUYỄN KIM SÁU"


def test_chu_ho_khac_ten_tre_giu_nguyen():
    out = _dktt({**_CT01_CHU_HO_LA_TRE, "Ct01_ChuHoHoTen": "Lê Văn Ông"}, _CT01_KY_LE_HOA)
    assert out["DkttChuHo"] == "LÊ VĂN ÔNG"
