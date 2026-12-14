"""Khai sinh liên thông: thông tin giấy chứng nhận kết hôn chép trên dòng in sẵn của TỜ KHAI (hồ sơ không kèm giấy
kết hôn thật) vẫn phải điền; giấy kết hôn thật thì thắng tờ khai."""
import pytest

from app.pipelines.khai_sinh_lien_thong.process.mapper import _QUOC_TICH_ALIASES, _foreign_nationality, enrich
from app.pipelines.khai_sinh_lien_thong.process.schema import QUOC_TICH_QUOC_GIA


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


# ── Trích lục kết hôn (bản sao) thay giấy chứng nhận kết hôn ──
# Số "…/TLKH-BS" và ngày ký dưới quốc hiệu là của bản trích lục; số/ngày đăng ký kết hôn nằm dưới "Đăng ký kết hôn tại".
_OCR_TRICH_LUC = """===== hoso.pdf (tiengnoi) =====
───── Trang 2/3 ─────
TỜ KHAI ĐĂNG KÝ KHAI SINH
Thông tin về Giấy chứng nhận kết hôn của cha, mẹ trẻ (nếu cha, mẹ trẻ đã ĐKKH):
Số: 40..., Quyền số: ..., đăng ký ngày 05 tháng 08 năm 2014 tại Xã A
───── Trang 3/3 ─────
UBND XÃ A
Số:40/2024/TLKH-BS
CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM
Xã A, ngày 20 tháng 09 năm 2024
TRÍCH LỤC KẾT HÔN
(BẢN SAO)
Họ, chữ đệm, tên vợ:
TRẦN THỊ MAI
Giấy tờ tùy thân: Thẻ căn cước số
001190000001, Bộ Công an cấp ngày
01/02/2021
Đăng ký kết hôn tại: Ủy ban nhân dân xã A, tỉnh B
Số: 25/2024 ngày 05 tháng 03 năm 2024
Ghi chú:
Họ, chữ đệm, tên chồng:
NGUYỄN VĂN AN
"""
# LLM bỏ qua trích lục, chỉ trả dòng tờ khai mà OCR đọc sai tháng/năm.
_LLM_CHI_CO_TO_KHAI = {"Tk_GcnKetHon_So": "40", "Tk_GcnKetHon_NgayCap": "05/08/2014", "Tk_GcnKetHon_NoiCap": "Xã A"}


def _gcn_ocr(values: dict, ocr_text: str) -> dict:
    out = enrich([{"name": k, "value": v} for k, v in values.items()], ocr_text=ocr_text)
    return {f["name"]: f.get("value") for f in out if f["name"].startswith("GiayCNKH")}


def test_trich_luc_ket_hon_thang_dong_to_khai_ocr_doc_sai():
    out = _gcn_ocr(_LLM_CHI_CO_TO_KHAI, _OCR_TRICH_LUC)
    assert out == {"GiayCNKHSo": "25/2024", "GiayCNKHNgayCap": "05/03/2024",
                   "GiayCNKHNoiCap": "Ủy ban nhân dân xã A, tỉnh B"}


def test_trich_luc_khong_lay_so_va_ngay_cua_ban_trich_luc():
    # Thiếu dòng "Số: … ngày …" dưới nơi đăng ký → không vớ "40/2024/TLKH-BS" hay ngày ký 20/09/2024; tờ khai bù.
    ocr = _OCR_TRICH_LUC.replace("Số: 25/2024 ngày 05 tháng 03 năm 2024\n", "")
    out = _gcn_ocr(_LLM_CHI_CO_TO_KHAI, ocr)
    assert out == {"GiayCNKHSo": "40", "GiayCNKHNgayCap": "05/08/2014",
                   "GiayCNKHNoiCap": "Ủy ban nhân dân xã A, tỉnh B"}


def test_trich_luc_ngay_dang_ky_viet_so_va_co_quyen_so():
    ocr = _OCR_TRICH_LUC.replace("Số: 25/2024 ngày 05 tháng 03 năm 2024",
                                 "Số: 25/2024, Quyển số: 01/2024, ngày 5/3/2024")
    out = _gcn_ocr({}, ocr)
    assert out == {"GiayCNKHSo": "25/2024", "GiayCNKHQuyenSo": "01/2024", "GiayCNKHNgayCap": "05/03/2024",
                   "GiayCNKHNoiCap": "Ủy ban nhân dân xã A, tỉnh B"}


def test_trich_luc_mau_so_dang_ky_khong_co_dau_hai_cham():
    # Trích lục từ sổ cũ: "Đăng ký kết hôn tại UBND …" / "Số 25/2024 ngày …", số bản trích lục đuôi TLHT.
    ocr = (_OCR_TRICH_LUC.replace("Số:40/2024/TLKH-BS", "Số: 40/2024/TLHT-BS")
           .replace("Đăng ký kết hôn tại: Ủy ban nhân dân xã A, tỉnh B", "Đăng ký kết hôn tại UBND Xã A, Huyện C, Tỉnh B")
           .replace("Số: 25/2024 ngày", "Số 25/2024 ngày"))
    out = _gcn_ocr(_LLM_CHI_CO_TO_KHAI, ocr)
    assert out == {"GiayCNKHSo": "25/2024", "GiayCNKHNgayCap": "05/03/2024",
                   "GiayCNKHNoiCap": "UBND Xã A, Huyện C, Tỉnh B"}
    assert _gcn({"GcnKetHon_So": "40/2024/TLHT-BS", "Tk_GcnKetHon_So": "25"}) == {"GiayCNKHSo": "25"}


def test_trich_luc_khong_vo_so_va_ngay_cap_cccd_cua_khoi_chong_ngay_duoi():
    # OCR hai cột đẩy khối chồng lên ngay dưới nơi đăng ký, dòng "Số … ngày …" bị mất.
    ocr = _OCR_TRICH_LUC.replace(
        "Số: 25/2024 ngày 05 tháng 03 năm 2024",
        "Giấy tờ tùy thân: Thẻ căn cước công dân số 001085000001, Bộ Công an cấp ngày 01/02/2021")
    out = _gcn_ocr(_LLM_CHI_CO_TO_KHAI, ocr)
    assert out == {"GiayCNKHSo": "40", "GiayCNKHNgayCap": "05/08/2014",
                   "GiayCNKHNoiCap": "Ủy ban nhân dân xã A, tỉnh B"}


def test_llm_lay_so_ban_trich_luc_thi_bo_dung_so_to_khai():
    out = _gcn({"GcnKetHon_So": "40/2024/TLKH-BS", "Tk_GcnKetHon_So": "25"})
    assert out == {"GiayCNKHSo": "25"}


def test_khong_co_trich_luc_giu_nguyen_giay_ket_hon_llm_tra():
    out = _gcn_ocr({"GcnKetHon_So": "12", "GcnKetHon_NgayCap": "01/02/2020", **_LLM_CHI_CO_TO_KHAI},
                   _OCR_CHONG_NUOC_NGOAI)
    assert out == {"GiayCNKHSo": "12", "GiayCNKHNgayCap": "01/02/2020", "GiayCNKHNoiCap": "Xã A"}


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


def test_khong_co_cccd_cha_lay_cha_tu_ben_chong_tren_giay_ket_hon():
    out = _by_name({"ThongTinMe_HoTen": "TRẦN THỊ MAI", "ThongTinMe_SoDinhDanh": "001190000001",
                    "GcnKetHon_Vo_HoTen": "TRẦN THỊ MAI", "GcnKetHon_Chong_HoTen": "Nguyễn Văn An",
                    "GcnKetHon_Chong_NgaySinh": "06/02/1985", "GcnKetHon_Chong_SoGiayTo": "33A012345678",
                    "GcnKetHon_Chong_DanToc": "Kinh"})
    assert out["ChaHoTen"] == "NGUYỄN VĂN AN"
    assert out["ChaNgaySinh"] == "06/02/1985"
    assert out["ChaMaDanToc"] == "Kinh"
    # Ô Số định danh chỉ nhận số căn cước 12 chữ số: số chứng minh quân đội (có chữ cái) → để trống.
    assert "ChaSoGiayTo" not in out
    assert out["NycQuanHe"]["chaTen"] == "NGUYỄN VĂN AN"


def test_so_cmnd_9_so_tren_giay_ket_hon_khong_dien_vao_so_dinh_danh():
    out = _by_name({"GcnKetHon_Chong_HoTen": "Nguyễn Văn An", "GcnKetHon_Chong_SoGiayTo": "123 456 789"})
    assert "ChaSoGiayTo" not in out
    # Model trả số 12 chữ số dạng NUMBER (rơi số 0 đầu) → bù lại.
    out = _by_name({"ThongTinBo_HoTen": "Nguyễn Văn An", "ThongTinBo_SoDinhDanh": "1085000001"})
    assert "ChaSoGiayTo" not in out
    out = _by_name({"ThongTinBo_HoTen": "Nguyễn Văn An", "ThongTinBo_SoDinhDanh": "12085000001"})
    assert out["ChaSoGiayTo"] == "012085000001"


def test_da_co_so_dinh_danh_cha_khong_bi_so_tren_giay_ket_hon_de():
    out = _by_name({"ThongTinBo_HoTen": "NGUYỄN VĂN AN", "ThongTinBo_SoDinhDanh": "001085000001",
                    "GcnKetHon_Chong_HoTen": "Nguyễn Văn An", "GcnKetHon_Chong_SoGiayTo": "33A012345678"})
    assert out["ChaSoGiayTo"] == "001085000001"


def test_khong_co_thong_tin_me_lay_me_tu_ben_vo_tren_giay_ket_hon():
    out = _by_name({"ThongTinBo_HoTen": "NGUYỄN VĂN AN", "GcnKetHon_Chong_HoTen": "NGUYỄN VĂN AN",
                    "GcnKetHon_Vo_HoTen": "Trần Thị Mai", "GcnKetHon_Vo_NgaySinh": "07/05/1990",
                    "GcnKetHon_Vo_SoGiayTo": "001190000001"})
    assert (out["MeHo"], out["MeChuDem"], out["MeTen"]) == ("TRẦN", "THỊ", "MAI")
    assert out["MeNgaySinh"] == "07/05/1990"
    assert out["MeSoGiayTo"] == "001190000001"


def test_cha_da_co_tu_nguon_khac_ma_khac_ten_thi_khong_lay_ben_chong():
    out = _by_name({"ThongTinBo_HoTen": "LÊ VĂN BÌNH", "GcnKetHon_Chong_HoTen": "Nguyễn Văn An",
                    "GcnKetHon_Chong_NgaySinh": "06/02/1985"})
    assert out["ChaHoTen"] == "LÊ VĂN BÌNH"
    assert "ChaNgaySinh" not in out


# ── Cha/mẹ là người nước ngoài ──
# OCR giấy kết hôn hai cột: mỗi dòng gộp cả hai bên, cột đầu là vợ.
_OCR_CHONG_NUOC_NGOAI = """===== Kết hôn.pdf (tiengnoi) =====
Số: 12/2026
GIẤY CHỨNG NHẬN KẾT HÔN
Họ, chữ đệm, tên vợ: Họ, chữ đệm, tên chồng:
TRẦN THỊ MAI TRAN JOHN
Ngày, tháng, năm sinh: 07/05/1990 Ngày, tháng, năm sinh: 06/02/1985
Dân tộc: Kinh Dân tộc: Kinh
Quốc tịch: Việt Nam Quốc tịch: Canada
Nơi cư trú: 1 Đường A, phường B, tỉnh C Nơi cư trú: Unit 9, 100 Sample Road, Toronto, Ontario, Ca-na-đa (Canadian)
Giấy tờ tùy thân: Thẻ căn cước công dân số 001190000001, Cục CS QLHC về trật tự xã hội cấp ngày 01/02/2021 Giấy tờ tùy thân: Hộ chiếu số X1234567, Cơ quan có thẩm quyền của Canada cấp ngày 03/04/2025
Nơi đăng ký kết hôn: Ủy ban nhân dân phường B, tỉnh C
"""
_LLM_BO_SOT_QUOC_TICH = {"ThongTinMe_HoTen": "Trần Thị Mai", "ThongTinMe_SoDinhDanh": "001190000001",
                         "ThongTinMe_DanToc": "Kinh", "ThongTinMe_NoiCuTru": {"tinh": "Khánh Hòa", "xa": "Nha Trang"},
                         "GcnKetHon_So": "12/2026", "GcnKetHon_Vo_HoTen": "TRẦN THỊ MAI",
                         "GcnKetHon_Vo_SoGiayTo": "001190000001", "GcnKetHon_Chong_HoTen": "TRAN JOHN",
                         "GcnKetHon_Chong_NgaySinh": "06/02/1985", "GcnKetHon_Chong_SoGiayTo": "X1234567",
                         "GcnKetHon_Chong_DanToc": "Kinh"}


def _enrich_ocr(values: dict, ocr_text: str) -> list[dict]:
    return enrich([{"name": k, "value": v} for k, v in values.items()], ocr_text=ocr_text)


def _values(fields: list[dict]) -> dict:
    return {f["name"]: f.get("value") for f in fields}


def test_llm_bo_sot_quoc_tich_van_doc_duoc_cha_nguoi_nuoc_ngoai_tu_ocr_giay_ket_hon():
    out = _values(_enrich_ocr(_LLM_BO_SOT_QUOC_TICH, _OCR_CHONG_NUOC_NGOAI))
    assert out["ChaMaQuocTich"] == "Ca-na-đa (Canadian)"
    assert out["ChaMaDanToc"] == "Khác"
    assert out["ChaDantocKhac"] == "Ca-na-đa (Canadian)"
    assert (out["ChaHo"], out["ChaTen"]) == ("TRAN", "JOHN")
    assert out["ChaHoChieuSo"] == "X1234567"
    assert out["ChaHoChieuNgayCap"] == "03/04/2025"
    assert out["ChaHoChieuNoiCap"] == "Cơ quan có thẩm quyền của Canada"
    # Ô Quốc gia bị cổng khoá nên tên nước nằm lại trong địa chỉ.
    assert out["ChaDiaChi"] == {"diaChi": "Unit 9, 100 Sample Road, Toronto, Ontario, Ca-na-đa (Canadian)"}
    # Mẹ vẫn là người Việt.
    assert out["MeMaQuocTich"] == "Việt Nam"
    assert out["MeMaDanToc"] == "Kinh"
    assert out["MeSoGiayTo"] == "001190000001"
    assert "MeHoChieuSo" not in out


def test_cha_nuoc_ngoai_khong_gui_o_cong_go_hoac_khoa():
    out = _values(_enrich_ocr(_LLM_BO_SOT_QUOC_TICH, _OCR_CHONG_NUOC_NGOAI))
    # Cổng gỡ ô Số định danh; xoá trắng và khoá Loại cư trú, Quốc gia → gửi chỉ ra "không điền được".
    assert not {"ChaSoGiayTo", "ChaLoaiCuTru", "ChaMaQuocGia"} & set(out)


def test_cha_nuoc_ngoai_quoc_tich_phai_dien_truoc_cac_o_con_lai():
    names = [f["name"] for f in _enrich_ocr(_LLM_BO_SOT_QUOC_TICH, _OCR_CHONG_NUOC_NGOAI)]
    assert names.index("ChaMaQuocTich") < names.index("ChaMaDanToc") < names.index("ChaDantocKhac")
    for later in ("ChaHo", "ChaHoChieuSo", "ChaHoChieuNgayCap", "ChaHoChieuNoiCap", "ChaDiaChi"):
        assert names.index("ChaMaQuocTich") < names.index(later)


def test_cac_o_ho_chieu_di_duong_dien_thuong_dung_loai_o():
    fields = {f["name"]: f for f in _enrich_ocr(_LLM_BO_SOT_QUOC_TICH, _OCR_CHONG_NUOC_NGOAI)}
    assert fields["ChaHoChieuSo"]["comp"] == "text"
    assert fields["ChaHoChieuNgayCap"]["comp"] == "date"
    assert fields["ChaHoChieuNoiCap"]["comp"] == "text"


def test_llm_tra_quoc_tich_va_ho_chieu_thi_ocr_khong_de():
    out = _values(_enrich_ocr({**_LLM_BO_SOT_QUOC_TICH, "ThongTinBo_QuocTich": "Ca-na-đa",
                               "ThongTinBo_NgayCapHoChieu": "05/06/2024", "ThongTinBo_NoiCapHoChieu": "Cơ quan B"},
                              _OCR_CHONG_NUOC_NGOAI))
    assert out["ChaHoChieuSo"] == "X1234567"
    assert out["ChaHoChieuNgayCap"] == "05/06/2024"
    assert out["ChaHoChieuNoiCap"] == "Cơ quan B"


def test_me_nguoi_nuoc_ngoai_cu_tru_tai_viet_nam_giu_dia_chi_viet_nam():
    out = _by_name({"ThongTinMe_HoTen": "KIM MINA", "ThongTinMe_SoDinhDanh": "M12345678",
                    "ThongTinMe_QuocTich": "Hàn Quốc", "ThongTinMe_NgayCapHoChieu": "1/2/2024",
                    "ThongTinMe_NoiCuTru": {"tinh": "Khánh Hòa", "xa": "Nha Trang", "diaChi": "Số 1"},
                    "ThongTinMe_NoiCuTruNuocNgoai": "Số 1, phường Nha Trang, tỉnh Khánh Hòa"})
    assert out["MeMaQuocTich"] == "Hàn Quốc (South Korean)"
    assert out["MeDantocKhac"] == "Hàn Quốc (South Korean)"
    assert out["MeHoChieuSo"] == "M12345678"
    assert out["MeHoChieuNgayCap"] == "01/02/2024"
    assert "MeSoGiayTo" not in out and "MeLoaiCuTru" not in out and "MeMaQuocGia" not in out
    assert out["MeDiaChi"]["xa"].endswith("Nha Trang")


def test_nguoi_nuoc_ngoai_khong_co_dia_chi_thi_khong_gui_dia_chi():
    out = _by_name({"ThongTinBo_HoTen": "JOHN SMITH", "ThongTinBo_QuocTich": "Hoa Kỳ"})
    assert out["ChaMaQuocTich"] == "Hoa Kỳ (American)"
    assert "ChaDiaChi" not in out


def test_dia_chi_nuoc_ngoai_khong_ghi_ten_nuoc_giu_nguyen_dong():
    out = _by_name({"ThongTinBo_HoTen": "JOHN SMITH", "ThongTinBo_QuocTich": "Mỹ",
                    "ThongTinBo_NoiCuTruNuocNgoai": "12 Main Street, Houston, Texas"})
    assert out["ChaDiaChi"] == {"diaChi": "12 Main Street, Houston, Texas"}


def test_ben_chong_tren_giay_ket_hon_la_nguoi_khac_thi_khong_nhan_quoc_tich():
    out = _values(_enrich_ocr({"ThongTinBo_HoTen": "LÊ VĂN BÌNH", "ThongTinBo_SoDinhDanh": "001085000009",
                               "GcnKetHon_Chong_HoTen": "TRAN JOHN", "GcnKetHon_Chong_SoGiayTo": "X1234567"},
                              _OCR_CHONG_NUOC_NGOAI))
    assert out["ChaMaQuocTich"] == "Việt Nam"
    assert out["ChaSoGiayTo"] == "001085000009"
    assert "ChaHoChieuSo" not in out


def test_giay_ket_hon_cot_chong_dung_truoc_khong_gan_nham_ben():
    ocr = _OCR_CHONG_NUOC_NGOAI.replace("tên vợ: Họ, chữ đệm, tên chồng:", "tên chồng: Họ, chữ đệm, tên vợ:")
    out = _values(_enrich_ocr({"ThongTinBo_HoTen": "TRAN JOHN", "GcnKetHon_Chong_HoTen": "TRAN JOHN",
                               "ThongTinMe_HoTen": "TRẦN THỊ MAI", "GcnKetHon_Vo_HoTen": "TRẦN THỊ MAI"}, ocr))
    assert out["ChaMaQuocTich"] == "Việt Nam"
    assert out["MeMaQuocTich"] == "Ca-na-đa (Canadian)"


def test_nguoi_viet_hai_ben_khong_doi_gi():
    ocr = _OCR_CHONG_NUOC_NGOAI.replace("Quốc tịch: Canada", "Quốc tịch: Việt Nam")
    out = _values(_enrich_ocr({"ThongTinBo_HoTen": "TRAN JOHN", "GcnKetHon_Chong_HoTen": "TRAN JOHN",
                               "ThongTinBo_DanToc": "Kinh"}, ocr))
    assert out["ChaMaQuocTich"] == "Việt Nam"
    assert out["ChaMaDanToc"] == "Kinh"
    assert out["ChaLoaiCuTru"] == "Thường trú" and out["ChaMaQuocGia"] == "Việt Nam"
    assert "ChaHoChieuSo" not in out and "ChaDantocKhac" not in out


def test_dan_toc_con_theo_me_khi_cha_nguoi_nuoc_ngoai():
    out = _by_name({"Gcs_NgaySinhCon": "01/01/2026", "Tk_HoTenCon": "TRAN AN", "ThongTinBo_HoTen": "TRAN JOHN",
                    "ThongTinBo_QuocTich": "Canada", "ThongTinBo_DanToc": "Canada",
                    "ThongTinMe_HoTen": "LÒ THỊ MAI", "ThongTinMe_DanToc": "Thái"})
    assert out["MaDanToc"] == "Thái"


def test_que_quan_con_theo_me_khi_cha_nguoi_nuoc_ngoai():
    out = _by_name({"ThongTinBo_HoTen": "TRAN JOHN", "ThongTinBo_QuocTich": "Canada",
                    "Tk_NoiCuTruCha": {"tinh": "Ontario", "xa": "Toronto"},
                    "ThongTinMe_HoTen": "TRẦN THỊ MAI", "ThongTinMe_QueQuan": {"tinh": "Khánh Hòa"}})
    assert out["QqDiaChi"]["tinh"] == "Khánh Hòa"
    khong_co_que_me = _by_name({"ThongTinBo_HoTen": "TRAN JOHN", "ThongTinBo_QuocTich": "Canada",
                                "Tk_NoiCuTruCha": {"tinh": "Ontario", "xa": "Toronto"},
                                "ThongTinMe_HoTen": "TRẦN THỊ MAI"})
    assert "QqDiaChi" not in khong_co_que_me


@pytest.mark.parametrize("raw,quoc_tich,quoc_gia", [
    ("Canada", "Ca-na-đa (Canadian)", "Canađa"),
    ("Ca-na-đa (Canadian)", "Ca-na-đa (Canadian)", "Canađa"),
    ("Canadian", "Ca-na-đa (Canadian)", "Canađa"),
    ("Hoa Kỳ", "Hoa Kỳ (American)", "Hợp chủng quốc Hoa Kỳ"),
    ("USA", "Hoa Kỳ (American)", "Hợp chủng quốc Hoa Kỳ"),
    ("Hợp chủng quốc Hoa Kỳ", "Hoa Kỳ (American)", "Hợp chủng quốc Hoa Kỳ"),
    ("Hàn Quốc", "Hàn Quốc (South Korean)", "Cộng hòa Hàn Quốc"),
    ("Cộng hòa Pháp", "Pháp (French)", "Cộng hòa Pháp"),
    ("Úc", "Ô-xtrây-li-a (Australian)", "Ôxtrâylia"),
    ("Đài Loan", "Trung Quốc (Đài Loan)", "ĐàI Loan, một tỉnh của Trung Quốc"),
    ("Trung Quốc", "Trung Quốc", "Cộng hòa nhân dân Trung Hoa"),
    ("Chinese", "Trung Quốc", "Cộng hòa nhân dân Trung Hoa"),
    ("Nhật Bản", "Nhật Bản (Japanese)", "Nhật"),
    ("Germany", "Đức (German)", "Cộng hòa Liên bang Đức"),
])
def test_ten_nuoc_quy_ve_dung_nhan_hai_o_cua_cong(raw, quoc_tich, quoc_gia):
    assert _foreign_nationality(raw) == quoc_tich
    assert QUOC_TICH_QUOC_GIA[quoc_tich] == quoc_gia


@pytest.mark.parametrize("raw", ["", None, "Việt Nam", "VIỆT NAM", "Vietnam", "Vietnamese", "Việt Nam."])
def test_nguoi_viet_khong_tinh_la_nguoi_nuoc_ngoai(raw):
    assert _foreign_nationality(raw) == ""


def test_nuoc_khong_co_trong_danh_muc_giu_chu_tren_giay():
    assert _foreign_nationality("Wakanda") == "Wakanda"


def test_alias_quoc_tich_tro_dung_nhan_co_trong_danh_muc():
    assert set(_QUOC_TICH_ALIASES.values()) <= set(QUOC_TICH_QUOC_GIA)


def test_benh_vien_co_trong_bang_lay_xa_theo_bang_de_xa_ocr_doc_sai():
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phường Can Lư",
        "diaChi": "Bệnh viện đa khoa tỉnh Lâm Đồng Số 01 Phạm Ngọc Thạch"}})
    assert out["NsDiaChi"]["xa"] == "Phường Cam Ly - Đà Lạt"
    assert out["NsDiaChi"]["tinh"] == "Lâm Đồng"


def test_to_khai_ocr_sai_ten_benh_vien_lay_noi_sinh_theo_giay_chung_sinh():
    # Ảnh 13/11: tờ khai viết tay OCR ra "Sắt nhị … thanh mưu" → bảng không nhận ra, ô Phường/Xã trống.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Tỉnh Lâm Đồng", "xa": "", "diaChi": "Bệnh viện Sắt nhị Tỉnh Lâm Đồng, số 57 thanh mưu"},
        "Gcs_NoiSinh": {"tinh": "Lâm Đồng", "diaChi": "BỆNH VIỆN SẢN NHI LÂM ĐỒNG"}})
    assert out["NsDiaChi"]["xa"] == "Phường Lang Biang - Đà Lạt"
    # Tờ khai có ghi địa chỉ (dù OCR sai) → chi tiết ghi đủ "… số 57 Thánh Mẫu".
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Sản Nhi tỉnh Lâm Đồng số 57 Thánh Mẫu"


def test_to_khai_ocr_chen_chu_nhi_giu_so_nha_cua_to_khai():
    # 27/11: OCR tờ khai chèn "Nhi" vào tên BV Đa khoa tỉnh → lấy tên theo giấy chứng sinh, không nhận nhầm sang
    # BV Sản Nhi. Từ 07/12/2026 ô Chi tiết chỉ ghi tên cơ sở (bỏ "số 01 Phạm Ngọc Thạch").
    tk = {"tinh": "Lâm Đồng", "xa": "Cam Ly",
          "diaChi": "Bệnh Viện Nhi Tỉnh Đa Khoa Lâm Đồng, số 01 Phạm Ngọc Thạch"}
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": tk,
                    "Gcs_NoiSinh": {"tinh": "Lâm Đồng", "diaChi": "Bệnh viện đa khoa tỉnh Lâm Đồng"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện đa khoa tỉnh Lâm Đồng"
    assert out["NsDiaChi"]["xa"] == "Phường Cam Ly - Đà Lạt"
    # Giấy chứng sinh in hoa → tên viết lại.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": tk,
                    "Gcs_NoiSinh": {"tinh": "Lâm Đồng", "diaChi": "BỆNH VIỆN ĐA KHOA TỈNH LÂM ĐỒNG"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện đa khoa tỉnh Lâm Đồng"
    # Không có giấy chứng sinh → giữ tờ khai, không đổi thành "Bệnh viện Sản Nhi … số 57 Thánh Mẫu".
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": tk})
    assert "Sản Nhi" not in out["NsDiaChi"]["diaChi"]
    assert out["NsDiaChi"]["diaChi"] == "Bệnh Viện Nhi Tỉnh Đa Khoa Lâm Đồng"
    # Tờ khai chỉ có tên (không số nhà) → giữ nguyên tên theo giấy chứng sinh.
    out = _by_name({"Tk_HoTenCon": "VŨ AN",
                    "Tk_NoiSinh": {"tinh": "Lâm Đồng", "xa": "", "diaChi": "Bệnh Viện Tỉnh Đa Khoa Lâm Đồng"},
                    "Gcs_NoiSinh": {"tinh": "Lâm Đồng", "diaChi": "Bệnh viện đa khoa tỉnh Lâm Đồng"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện đa khoa tỉnh Lâm Đồng"


def test_san_nhi_lam_dong_co_dia_chi_ghi_co_dinh_57_thanh_mau():
    # Phường Xuân Hương 16/11: OCR đọc đuôi thành "Số 57 phòng Long Biang Đà Lạt".
    for dia in (
        "Bệnh Viện Sản nhi tỉnh Lâm Đồng Số 57 phòng Long Biang Đà Lạt",
        "Bệnh viện Sản Nhi Lâm Đồng, số 57 Thánh Mẫu",
        "BỆNH VIỆN SẢN NHI LÂM ĐỒNG - 57 THÁNH MẪU, P. LANG BIANG",
        "Bệnh viện Nhi Lâm Đồng 57 Thánh Mẫu",
    ):
        out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {"tinh": "Tỉnh Lâm Đồng", "xa": "", "diaChi": dia}})
        assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Sản Nhi tỉnh Lâm Đồng số 57 Thánh Mẫu", dia
        assert out["NsDiaChi"]["xa"] == "Phường Lang Biang - Đà Lạt", dia
    # Chỉ có tên, không địa chỉ → chỉ tên (tên tắt theo tên đầy đủ của bảng), không tự thêm địa chỉ.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Tỉnh Lâm Đồng", "xa": "", "diaChi": "Bệnh viện Sản Nhi Lâm Đồng"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Sản - Nhi tỉnh Lâm Đồng"
    # Bệnh viện khác của Lâm Đồng có số nhà → không thành Sản Nhi; chi tiết chỉ ghi tên cơ sở.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "", "diaChi": "Bệnh viện đa khoa tỉnh Lâm Đồng Số 01 Phạm Ngọc Thạch"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện đa khoa tỉnh Lâm Đồng"


def test_to_khai_noi_sinh_khong_phai_co_so_y_te_hoac_khac_tinh_giu_to_khai():
    gcs = {"tinh": "Lâm Đồng", "diaChi": "Bệnh viện Sản Nhi Lâm Đồng"}
    # Sinh ở nhà: tờ khai ghi địa chỉ, không phải cơ sở y tế.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "Phường Xuân Hương - Đà Lạt", "diaChi": "Số 5 đường A"}, "Gcs_NoiSinh": gcs})
    assert out["NsDiaChi"]["diaChi"] == "Số 5 đường A"
    # Tờ khai ghi cơ sở ở tỉnh khác giấy chứng sinh.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Hà Nội", "xa": "Phường Hai Bà Trưng", "diaChi": "Bệnh viện Phụ sản Hà Nội"}, "Gcs_NoiSinh": gcs})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Phụ sản Hà Nội"
    # Giấy chứng sinh cũng không nhận ra → giữ tờ khai.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Lâm Đồng", "xa": "", "diaChi": "Bệnh viện Sắt nhị"},
        "Gcs_NoiSinh": {"tinh": "Lâm Đồng", "diaChi": "Bệnh viện Sắt nhị"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Sắt nhị"


def test_cung_co_so_y_te_lay_dia_chi_in_tren_giay_chung_sinh():
    # Hồ sơ thật: BV An Phước không có trong bảng, OCR tờ khai viết tay đọc sai số nhà / đường.
    out = _by_name({"Tk_HoTenCon": "VŨ AN",
                    "Tk_NoiSinh": {"tinh": "Lâm Đồng", "xa": "Phan Thiết",
                                   "diaChi": "Bệnh viện Đa khoa An Phước, số 26 số 25 Phú"},
                    "Gcs_NoiSinh": {"tinh": "Lâm Đồng", "xa": "Phan Thiết",
                                    "diaChi": "Bệnh viện đa khoa An Phước, 235 Trần Phú"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện đa khoa An Phước"
    assert "Phan Thiết" in out["NsDiaChi"]["xa"]
    # Giấy chứng sinh không có số nhà / đường; chi tiết vẫn chỉ ghi tên cơ sở.
    out = _by_name({"Tk_HoTenCon": "VŨ AN",
                    "Tk_NoiSinh": {"tinh": "Lâm Đồng", "xa": "Phan Thiết",
                                   "diaChi": "Bệnh viện Đa khoa An Phước, 235 Trần Phú"},
                    "Gcs_NoiSinh": {"tinh": "Lâm Đồng", "diaChi": "Bệnh viện đa khoa An Phước"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Đa khoa An Phước"
    # Tờ khai ghi cơ sở khác (có trong bảng) → giữ tờ khai.
    out = _by_name({"Tk_HoTenCon": "VŨ AN",
                    "Tk_NoiSinh": {"tinh": "Lâm Đồng", "xa": "",
                                   "diaChi": "Bệnh viện đa khoa tỉnh Lâm Đồng, số 01 Phạm Ngọc Thạch"},
                    "Gcs_NoiSinh": {"tinh": "Lâm Đồng", "xa": "Phan Thiết",
                                    "diaChi": "Bệnh viện đa khoa An Phước, 235 Trần Phú"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện đa khoa tỉnh Lâm Đồng"


def test_benh_vien_ten_cu_the_hon_thang_ten_goc():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    assert lookup_hospital("Bệnh viện Sản Nhi Bắc Ninh số 2, đường X")["xa"] == "Phường Võ Cường"
    assert lookup_hospital("BV Đa khoa Anh Quất cơ sở 2")["xa"] == "Phường Tiền Phong"


def test_ten_chung_chung_khong_khop_benh_vien_nao():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    assert lookup_hospital("Bệnh viện đa khoa tỉnh") is None


def test_benh_vien_ninh_thuan_cu_ra_xa_moi_cua_khanh_hoa():
    # Giấy trước 1/7/2025 ghi tỉnh Ninh Thuận, OCR đọc sai xã → xã theo bảng bv_khanh_hoa.json.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Ninh Thuận", "xa": "Phường Văn Hai", "diaChi": "Bệnh viện Đa khoa tỉnh Ninh Thuận"}})
    assert out["NsDiaChi"]["xa"] == "Phường Ninh Chử"
    assert out["NsDiaChi"]["tinh"] == "Khánh Hòa"


def test_benh_vien_da_khoa_tinh_khanh_hoa_dien_ten_hien_hanh():
    # Bệnh viện Đa khoa tỉnh Khánh Hòa nay là Bệnh viện Đa khoa Khánh Hòa: giấy ghi tên cũ → điền tên mới.
    from app.pipelines._shared.hospital_lookup import full_hospital_name, hospital_area, hospital_name
    for written in ("Bệnh viện Đa khoa tỉnh Khánh Hòa", "BVĐK tỉnh Khánh Hòa", "BỆNH VIỆN ĐA KHOA TỈNH KHÁNH HÒA"):
        out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {"tinh": "Khánh Hòa", "xa": "", "diaChi": written}})
        assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Đa khoa Khánh Hòa"
        assert out["NsDiaChi"]["xa"] == "Phường Nha Trang"
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Khánh Hòa", "xa": "", "diaChi": "Bệnh viện Đa khoa Khánh Hòa"}})
    assert out["NsDiaChi"]["diaChi"] == "Bệnh viện Đa khoa Khánh Hòa"
    assert full_hospital_name("Bệnh viện Đa khoa Khánh Hòa", "Khánh Hòa") is None
    assert hospital_name("Bệnh viện đa khoa tỉnh Khánh Hòa", "Khánh Hòa") == "Bệnh viện Đa khoa Khánh Hòa"
    # Các pipeline khai sinh khác qua hospital_area: đổi tên, giữ số nhà / đường.
    area = hospital_area({"tinh": "Khánh Hòa", "xa": "", "diaChi": "Bệnh viện đa khoa tỉnh Khánh Hòa, 19 Yersin"})
    assert area["diaChi"] == "Bệnh viện Đa khoa Khánh Hòa, 19 Yersin"
    # Tên cơ sở khác không đổi.
    assert hospital_area({"tinh": "Khánh Hòa", "xa": "", "diaChi": "Bệnh viện Da liễu tỉnh Khánh Hòa"})[
        "diaChi"] == "Bệnh viện Da liễu tỉnh Khánh Hòa"


def test_benh_vien_khanh_hoa_ten_cu_ten_moi_va_viet_tat():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    assert lookup_hospital("Bệnh viện đa khoa tỉnh Khánh Hòa, 19 Yersin")["xa"] == "Phường Nha Trang"
    assert lookup_hospital("Bệnh viện Đa khoa Khánh Hoà")["xa"] == "Phường Nha Trang"
    assert lookup_hospital("BVĐKKV Ninh Hòa")["xa"] == "Phường Ninh Hòa"
    assert lookup_hospital("Bệnh viện Đa khoa Ninh Thuận cơ sở 2")["xa"] == "Phường Đô Vinh"
    # TTYT cấp huyện thành TTYT khu vực từ 1/7/2025; TTYT Ninh Hòa ở Ninh Diêm, khác xã với BVĐKKV Ninh Hòa.
    assert lookup_hospital("Trung tâm Y tế huyện Cam Lâm")["xa"] == "Xã Cam Lâm"
    assert lookup_hospital("TTYTKV Cam Lâm")["xa"] == "Xã Cam Lâm"
    assert lookup_hospital("TTYT TX Ninh Hòa")["xa"] == "Phường Đông Ninh Hòa"
    assert lookup_hospital("TTYT TP Phan Rang Tháp Chàm")["xa"] == "Phường Phan Rang"
    assert lookup_hospital("Bệnh viện Ninh Hòa", "Khánh Hòa") is None
    # Lô 10 đường 19/5, KDC Vĩnh Điềm Trung — phường Vĩnh Hiệp cũ, nay là Phường Tây Nha Trang.
    assert lookup_hospital("Bệnh viện Đa khoa Sài Gòn Nha Trang")["xa"] == "Phường Tây Nha Trang"
    assert lookup_hospital("BVĐK Sài Gòn - Nha Trang", "Khánh Hòa")["xa"] == "Phường Tây Nha Trang"
    assert lookup_hospital("Bệnh viện Sài Gòn Nha Trang", "Khánh Hòa")["xa"] == "Phường Tây Nha Trang"


def test_bang_benh_vien_khanh_hoa_khong_keo_benh_vien_tinh_khac():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    # Từ 07/12/2026 có bảng TP.HCM: ra bệnh viện TP.HCM, không phải dòng của Khánh Hòa.
    assert lookup_hospital("Bệnh viện Đa khoa Sài Gòn", "Thành phố Hồ Chí Minh")["xa"] == "Phường Bến Thành"
    assert lookup_hospital("Bệnh viện Đa khoa Tâm Trí", "Tỉnh Đồng Tháp") is None
    # Hàm Thuận Bắc (Bình Thuận cũ) lấy theo bv_lam_dong.json, không phải một dòng Khánh Hòa.
    assert lookup_hospital("Trung tâm Y tế huyện Hàm Thuận Bắc", "Tỉnh Lâm Đồng")["tinh"] == "Tỉnh Lâm Đồng"


def test_bang_benh_vien_khanh_hoa_chi_dung_xa_hien_hanh():
    import json
    from pathlib import Path

    from app.pipelines._shared.area_remap import is_current_area
    import app.pipelines._shared.hospital_lookup as hl
    rows = json.loads((Path(hl.__file__).parent / "data_bv" / "bv_khanh_hoa.json").read_text(encoding="utf-8"))
    assert [r["ten"] for r in rows if not is_current_area(r["tinh"], r["xa"])] == []


def test_benh_vien_bac_ninh_ten_cu_ten_moi_ca_hai_tinh_cu():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    # Ảnh 12/11: tỉnh "Thành phố Bắc Ninh", chi tiết "Bệnh viện đa khoa Yên Phong" mà ô xã để trống.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Thành phố Bắc Ninh", "xa": "", "diaChi": "Bệnh viện đa khoa Yên Phong"}})
    assert out["NsDiaChi"]["xa"] == "Phường Yên Phong"
    # Ba đời tên tuyến huyện: BVĐK huyện (trước 2018) → TTYT huyện → BVĐK (từ 1/1/2026).
    assert lookup_hospital("BVĐK huyện Yên Phong")["xa"] == "Phường Yên Phong"
    assert lookup_hospital("TTYT huyện Tiên Du")["xa"] == "Xã Liên Bão"
    assert lookup_hospital("Trung tâm Y tế thị xã Từ Sơn")["xa"] == "Phường Đồng Nguyên"
    assert lookup_hospital("TTYT huyện Lục Ngạn")["xa"] == "Phường Chũ"
    # Tuyến tỉnh: tên trước 1/7/2025 và tên "số 1" (Bắc Giang cũ) / "số 2" (Bắc Ninh cũ).
    assert lookup_hospital("Bệnh viện đa khoa tỉnh Bắc Ninh")["xa"] == "Phường Võ Cường"
    assert lookup_hospital("BVĐK tỉnh Bắc Giang")["xa"] == "Phường Bắc Giang"
    assert lookup_hospital("Bệnh viện Sản Nhi Bắc Ninh")["xa"] == "Phường Võ Cường"
    assert lookup_hospital("Bệnh viện Sản Nhi Bắc Ninh số 1")["xa"] == "Phường Bắc Giang"
    assert lookup_hospital("BV Phổi Bắc Ninh số 1")["xa"] == "Phường Đa Mai"


def test_bang_benh_vien_bac_ninh_chi_dung_xa_hien_hanh():
    import json
    from pathlib import Path

    from app.pipelines._shared.area_remap import is_current_area
    import app.pipelines._shared.hospital_lookup as hl
    rows = json.loads((Path(hl.__file__).parent / "data_bv" / "bv_bac_ninh.json").read_text(encoding="utf-8"))
    assert [r["ten"] for r in rows if not is_current_area(r["tinh"], r["xa"])] == []


def test_benh_vien_quang_tri_ca_hai_tinh_cu_va_ba_doi_ten():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Quảng Trị", "xa": "Phường Đông Lường", "diaChi": "Bệnh viện Đa khoa tỉnh Quảng Trị, 266 Hùng Vương"}})
    assert out["NsDiaChi"]["xa"] == "Phường Nam Đông Hà"
    assert lookup_hospital("Bệnh viện Hữu nghị Việt Nam Cu Ba Đồng Hới")["xa"] == "Phường Đồng Hới"
    assert lookup_hospital("BV đa khoa huyện Bố Trạch")["xa"] == "Xã Hoàn Lão"
    # TTYT huyện → TTYT khu vực (7/2025) → BVĐKKV (QĐ 936/QĐ-UBND 19/3/2026).
    assert lookup_hospital("TTYT huyện Hải Lăng")["xa"] == "Xã Diên Sanh"
    assert lookup_hospital("TTYTKV Thạch Hãn")["xa"] == "Phường Quảng Trị"
    assert lookup_hospital("BVĐKKV Đakrông")["xa"] == "Xã Hướng Hiệp"
    assert lookup_hospital("TTYT huyện Triệu Phong")["xa"] == "Xã Triệu Phong"
    assert lookup_hospital("TTYT huyện Triệu Phong cơ sở 2")["xa"] == "Xã Nam Cửa Việt"
    # Huyện Quảng Ninh (Quảng Bình cũ) không được kéo BVĐK tỉnh Quảng Ninh về.
    assert lookup_hospital("Bệnh viện Đa khoa Quảng Ninh", "Tỉnh Quảng Ninh") is None


def test_benh_vien_dong_nai_ca_hai_tinh_cu_va_ten_de_nham():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Đồng Nai", "xa": "", "diaChi": "Bệnh viện Đa khoa Đồng Nai"}})
    assert out["NsDiaChi"]["xa"] == "Phường Tam Hiệp"
    assert lookup_hospital("BVĐK Thống Nhất Đồng Nai")["xa"] == "Phường Long Bình"
    # TTYT Thống Nhất ở Bàu Hàm 2 (Dầu Giây); BVĐKKV và TTYT KV Long Khánh là hai nơi.
    assert lookup_hospital("TTYT huyện Thống Nhất")["xa"] == "Phường Dầu Giây"
    assert lookup_hospital("BVĐKKV Long Khánh")["xa"] == "Phường Bình Lộc"
    assert lookup_hospital("TTYT KV Long Khánh")["xa"] == "Phường Long Khánh"
    assert lookup_hospital("Bệnh viện đa khoa tỉnh Bình Phước")["xa"] == "Phường Đồng Xoài"
    assert lookup_hospital("TTYT huyện Bù Gia Mập")["xa"] == "Xã Phú Nghĩa"
    # Từ 07/12/2026 có bảng TP.HCM: ra bệnh viện TP.HCM, không kéo Thống Nhất Đồng Nai về.
    assert lookup_hospital("Bệnh viện Thống Nhất", "Thành phố Hồ Chí Minh")["xa"] == "Phường Tân Sơn Nhất"
    assert lookup_hospital("Bệnh viện Nhi đồng 1", "Thành phố Hồ Chí Minh")["xa"] == "Phường Vườn Lài"
    assert lookup_hospital("Trung tâm Y tế quận Tân Phú", "Thành phố Hồ Chí Minh") is None


def test_bang_benh_vien_quang_tri_dong_nai_chi_dung_xa_hien_hanh():
    import json
    from pathlib import Path

    from app.pipelines._shared.area_remap import is_current_area
    import app.pipelines._shared.hospital_lookup as hl
    for name in ("bv_quang_tri.json", "bv_dong_nai.json", "bv_ha_noi.json"):
        rows = json.loads((Path(hl.__file__).parent / "data_bv" / name).read_text(encoding="utf-8"))
        assert [r["ten"] for r in rows if not is_current_area(r["tinh"], r["xa"])] == []


def test_benh_vien_lam_dong_ca_ba_tinh_cu_va_ten_viet_tat():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    # Tờ khai ghi tên bệnh viện kèm số nhà, không có chữ "tỉnh" (trước đây không tra ra).
    assert lookup_hospital("Bệnh viện Sản Nhi Lâm Đồng, số 57 Thánh Mẫu")["xa"] == "Phường Lang Biang - Đà Lạt"
    assert lookup_hospital("Bệnh viện Nhi Lâm Đồng")["xa"] == "Phường Lang Biang - Đà Lạt"
    assert lookup_hospital("Bệnh viện Đa khoa Lâm Đồng, số 01 Phạm Ngọc Thạch")["xa"] == "Phường Cam Ly - Đà Lạt"
    assert lookup_hospital("Bệnh viện 2 Lâm Đồng")["xa"] == "Phường B'Lao"
    # Lâm Đồng cũ: TTYT huyện → TTYT khu vực (7/2025).
    assert lookup_hospital("TTYT TP Đà Lạt")["xa"] == "Phường Xuân Hương - Đà Lạt"
    assert lookup_hospital("TTYT TP Bảo Lộc")["xa"] == "Phường 1 Bảo Lộc"
    assert lookup_hospital("TTYT huyện Lâm Hà")["xa"] == "Xã Đinh Văn Lâm Hà"
    assert lookup_hospital("TTYTKV Lạc Dương")["xa"] == "Phường Lang Biang - Đà Lạt"
    # Đắk Nông cũ: TTYT Đắk Mil nay ở Thuận An (TT Đắk Mil cũ là Xã Đức Lập), Krông Nô ở Nam Đà.
    assert lookup_hospital("TTYT huyện Đắk Mil")["xa"] == "Xã Thuận An"
    assert lookup_hospital("TTYTKV Krông Nô")["xa"] == "Xã Nam Đà"
    assert lookup_hospital("TTYT Đăk Rlấp")["xa"] == "Xã Kiến Đức"
    assert lookup_hospital("Bệnh viện đa khoa tỉnh Đắk Nông")["xa"] == "Phường Đông Gia Nghĩa"
    # Bình Thuận cũ.
    assert lookup_hospital("Bệnh viện đa khoa tỉnh Bình Thuận")["xa"] == "Phường Bình Thuận"
    assert lookup_hospital("BVĐKKV phía Nam Bình Thuận")["xa"] == "Xã Đức Linh"
    assert lookup_hospital("TTYT huyện Hàm Thuận Bắc")["xa"] == "Xã Hàm Thuận"
    assert lookup_hospital("TTYT Quân dân y Phú Quý")["xa"] == "Đặc khu Phú Quý"
    # Huyện Bảo Lâm có cả ở Cao Bằng (bảng Cao Bằng từ 14/12/2026); "Bệnh viện Đà Lạt" không rõ bệnh viện nào.
    assert lookup_hospital("Trung tâm Y tế huyện Bảo Lâm", "Tỉnh Cao Bằng")["tinh"] == "Tỉnh Cao Bằng"
    assert lookup_hospital("Bệnh viện Đà Lạt") is None


def test_bang_benh_vien_lam_dong_chi_dung_xa_hien_hanh():
    import json
    from pathlib import Path

    from app.pipelines._shared.area_remap import is_current_area
    import app.pipelines._shared.hospital_lookup as hl
    rows = json.loads((Path(hl.__file__).parent / "data_bv" / "bv_lam_dong.json").read_text(encoding="utf-8"))
    assert [r["ten"] for r in rows if not is_current_area(r["tinh"], r["xa"])] == []


def test_benh_vien_khong_co_trong_bang_giu_xa_cua_giay():
    # Thanh Hóa chưa có bảng (Hải Phòng có bảng từ 11/12/2026).
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Thanh Hóa", "xa": "Phường Hạc Thành", "diaChi": "Bệnh viện Phụ sản Thanh Hóa"}})
    assert out["NsDiaChi"]["xa"] == "Phường Hạc Thành"


def test_benh_vien_ha_noi_lay_phuong_theo_dia_chi_moi():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    # 929 La Thành (Ngọc Khánh cũ bị chia) nay là Phường Láng; tờ khai OCR ghi xã khác → xã theo bảng.
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Hà Nội", "xa": "Phường Hai Bà Trưng", "diaChi": "Bệnh viện Phụ sản Hà Nội"}})
    assert out["NsDiaChi"]["xa"] == "Phường Láng"
    # Phường cũ bị chia mà cờ "chinh" của remap trỏ nơi khác: bảng ghi theo địa chỉ mới thật.
    assert lookup_hospital("Bệnh viện Thanh Nhàn")["xa"] == "Phường Hai Bà Trưng"
    assert lookup_hospital("BV Hữu nghị Việt Đức, 40 Tràng Thi")["xa"] == "Phường Hoàn Kiếm"
    assert lookup_hospital("Bệnh viện Phụ sản Trung ương")["xa"] == "Phường Cửa Nam"
    assert lookup_hospital("Bệnh viện Phụ sản TW cơ sở 2")["xa"] == "Xã Kiều Phú"
    assert lookup_hospital("Bệnh viện Hồng Ngọc")["xa"] == "Phường Ba Đình"
    assert lookup_hospital("Bệnh viện Đa khoa Hồng Ngọc - Phúc Trường Minh")["xa"] == "Phường Từ Liêm"
    assert lookup_hospital("Bệnh viện 19-8")["xa"] == lookup_hospital("Bệnh viện 198")["xa"] == "Phường Từ Liêm"
    # Tên cũ thời Hà Tây; bệnh viện huyện trước và sau QĐ 4318/QĐ-UBND (bỏ chữ "huyện" từ 19/8/2025).
    assert lookup_hospital("Bệnh viện đa khoa tỉnh Hà Tây")["xa"] == "Phường Hà Đông"
    assert lookup_hospital("BVĐK huyện Mê Linh")["xa"] == "Xã Yên Lãng"
    assert lookup_hospital("Bệnh viện Đa khoa Ba Vì")["xa"] == "Xã Vật Lại"
    assert lookup_hospital("Bệnh viện huyện Chương Mỹ")["xa"] == "Phường Chương Mỹ"
    assert lookup_hospital("Bệnh viện Vân Đình")["xa"] == "Xã Vân Đình"


def test_ten_benh_vien_trung_tinh_khac_lay_theo_tinh_cua_giay():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    # "Bệnh viện Đa khoa Bắc Thăng Long" có ở Lục Ngạn (Bắc Giang cũ) lẫn Đông Anh (Hà Nội).
    assert lookup_hospital("Bệnh viện Đa khoa Bắc Thăng Long", "Thành phố Hà Nội")["xa"] == "Xã Thư Lâm"
    assert lookup_hospital("Bệnh viện Đa khoa Bắc Thăng Long", "Tỉnh Bắc Giang")["xa"] == "Phường Chũ"
    # Cu Ba: tỉnh cũ Quảng Bình quy về Quảng Trị.
    assert lookup_hospital("Bệnh viện Hữu nghị Việt Nam Cu Ba", "Hà Nội")["xa"] == "Phường Cửa Nam"
    assert lookup_hospital("Bệnh viện Hữu nghị Việt Nam Cu Ba", "Quảng Bình")["xa"] == "Phường Đồng Hới"
    # Biết tỉnh mà tỉnh đó không có bệnh viện tên ấy → không kéo bệnh viện Hà Nội về.
    assert lookup_hospital("Bệnh viện Xây dựng Việt Trì", "Tỉnh Gia Lai") is None
    # Từ 14/12/2026 có bảng Phú Thọ: BV Xây dựng Việt Trì là cơ sở 2 BVĐK tỉnh, không kéo bản Hà Nội về.
    assert lookup_hospital("Bệnh viện Xây dựng Việt Trì", "Tỉnh Phú Thọ")["xa"] == "Phường Thanh Miếu"
    # Từ 07/12/2026 có bảng TP.HCM: Bưu điện cơ sở TP.HCM, không kéo Bưu điện Hà Nội về.
    assert lookup_hospital("Bệnh viện Bưu điện", "Thành phố Hồ Chí Minh")["xa"] == "Phường Hòa Hưng"
    assert lookup_hospital("Bệnh viện Phụ sản", "Tỉnh Thanh Hóa") is None


def test_benh_vien_hai_phong_ca_hai_tinh_cu():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    out = _by_name({"Tk_HoTenCon": "VŨ AN", "Tk_NoiSinh": {
        "tinh": "Hải Phòng", "xa": "Phường Lê Chân", "diaChi": "Bệnh viện Phụ sản Hải Phòng"}})
    assert out["NsDiaChi"]["xa"] == "Phường Hồng Bàng"
    assert lookup_hospital("Bệnh viện Phụ sản", "Thành phố Hải Phòng")["xa"] == "Phường Hồng Bàng"
    # Bệnh viện Trẻ em nay là Bệnh viện Nhi Hải Phòng (Kiến An); Bệnh viện Kiến An ở Phù Liễn.
    assert lookup_hospital("Bệnh viện Trẻ em Hải Phòng")["xa"] == "Phường Kiến An"
    assert lookup_hospital("Bệnh viện Kiến An")["xa"] == "Phường Phù Liễn"
    assert lookup_hospital("TTYT quận Kiến An")["xa"] == "Phường Kiến An"
    assert lookup_hospital("BV Hữu nghị Việt Tiệp cơ sở 2")["xa"] == "Phường An Hải"
    assert lookup_hospital("Trung tâm Y tế Dương Kinh")["xa"] == "Phường Hưng Đạo"
    assert lookup_hospital("BVĐK huyện Vĩnh Bảo")["xa"] == "Xã Vĩnh Bảo"
    # Hải Dương cũ: tỉnh cũ quy về Hải Phòng; TTYT huyện không nằm ở xã cùng tên huyện.
    assert lookup_hospital("BVĐK tỉnh Hải Dương", "Tỉnh Hải Dương")["xa"] == "Phường Lê Thanh Nghị"
    assert lookup_hospital("Bệnh viện Phụ sản Hải Dương")["xa"] == "Phường Lê Thanh Nghị"
    assert lookup_hospital("TTYT huyện Cẩm Giàng")["xa"] == "Xã Mao Điền"
    assert lookup_hospital("Trung tâm Y tế huyện Bình Giang")["xa"] == "Xã Đường An"
    assert lookup_hospital("TTYT TX Kinh Môn")["xa"] == "Phường Kinh Môn"
    # Huyện An Lão cũng có ở Bình Định cũ (nay Gia Lai).
    assert lookup_hospital("Trung tâm Y tế huyện An Lão", "Bình Định") is None


def test_benh_vien_lao_cai_ca_hai_tinh_cu_va_ten_so():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    # Từ 1/7/2025: BVĐK tỉnh Yên Bái = số 1, tỉnh Lào Cai = số 2, KV Nghĩa Lộ = số 3, Sa Pa = số 4.
    assert lookup_hospital("Bệnh viện Đa khoa tỉnh Yên Bái")["xa"] == "Phường Âu Lâu"
    assert lookup_hospital("Bệnh viện Đa khoa tỉnh Yên Bái cơ sở 2")["xa"] == "Phường Yên Bái"
    assert lookup_hospital("Bệnh viện đa khoa tỉnh Lào Cai")["xa"] == "Phường Cam Đường"
    assert lookup_hospital("BVĐKKV Nghĩa Lộ")["xa"] == "Phường Nghĩa Lộ"
    assert lookup_hospital("BVĐK thị xã Sa Pa")["xa"] == "Phường Sa Pa"
    assert lookup_hospital("BV Sản Nhi Yên Bái")["xa"] == "Phường Yên Bái"
    # Tên có "Cam Đường" nhưng trụ sở ở 393A Điện Biên.
    assert lookup_hospital("Bệnh viện Đa khoa khu vực Lào Cai")["xa"] == "Phường Lào Cai"
    # TTYT huyện không nằm ở xã cùng tên huyện.
    assert lookup_hospital("TTYT huyện Văn Chấn", "Yên Bái")["xa"] == "Xã Thượng Bằng La"
    assert lookup_hospital("Trung tâm Y tế huyện Yên Bình")["xa"] == "Phường Văn Phú"
    assert lookup_hospital("TTYTKV Trạm Tấu")["xa"] == "Xã Hạnh Phúc"
    assert lookup_hospital("Bệnh viện đa khoa huyện Văn Bàn", "Lào Cai")["xa"] == "Xã Văn Bàn"
    # BVĐK Quốc tế Bắc Hà ở Hà Nội: tên trơn không đoán.
    assert lookup_hospital("BV Bắc Hà") is None


def test_benh_vien_quang_ninh_ten_cu_va_sap_xep_2025():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    assert lookup_hospital("Bệnh viện đa khoa tỉnh Quảng Ninh, phố Tuệ Tĩnh", "Quảng Ninh")["xa"] == "Phường Hồng Gai"
    # BVĐK Hạ Long (cơ sở 2 BVĐK tỉnh từ 11/2025) ở Hoành Bồ; BV Bãi Cháy ở Giếng Đáy cũ.
    assert lookup_hospital("BVĐK Hạ Long")["xa"] == "Phường Hoành Bồ"
    assert lookup_hospital("Bệnh viện Đa khoa tỉnh Quảng Ninh - Cơ sở 2")["xa"] == "Phường Hoành Bồ"
    assert lookup_hospital("BV Bãi Cháy")["xa"] == "Phường Việt Hưng"
    assert lookup_hospital("Bệnh viện Sản Nhi", "Quảng Ninh")["xa"] == "Phường Tuần Châu"
    assert lookup_hospital("BV Lao và Phổi Quảng Ninh")["xa"] == "Phường Cao Xanh"
    assert lookup_hospital("BVĐK KV Cẩm Phả")["xa"] == "Phường Cửa Ông"
    assert lookup_hospital("BVĐK Cẩm Phả")["xa"] == "Phường Cẩm Phả"
    assert lookup_hospital("BV Thụy Điển Uông Bí")["xa"] == "Phường Uông Bí"
    # 13 TTYT gộp thành 5 BVĐKKV (01/11/2025): TTYT cũ thành cơ sở của BVĐKKV.
    assert lookup_hospital("TTYT huyện Hải Hà")["xa"] == "Xã Quảng Hà"
    assert lookup_hospital("TTYT TP Móng Cái")["xa"] == "Phường Móng Cái 2"
    assert lookup_hospital("BVĐKKV Tiên Yên cơ sở 2")["xa"] == "Xã Ba Chẽ"
    assert lookup_hospital("TTYT huyện Cô Tô")["xa"] == "Đặc khu Cô Tô"


def test_bang_benh_vien_hai_phong_lao_cai_quang_ninh_chi_dung_xa_hien_hanh():
    import json
    from pathlib import Path

    from app.pipelines._shared.area_remap import is_current_area
    import app.pipelines._shared.hospital_lookup as hl
    for name in ("bv_hai_phong.json", "bv_lao_cai.json", "bv_quang_ninh.json"):
        rows = json.loads((Path(hl.__file__).parent / "data_bv" / name).read_text(encoding="utf-8"))
        assert [r["ten"] for r in rows if not is_current_area(r["tinh"], r["xa"])] == []


_BV_MIEN_BAC_2026_12_14 = ("bv_tuyen_quang.json", "bv_cao_bang.json", "bv_lang_son.json", "bv_thai_nguyen.json",
                           "bv_lai_chau.json", "bv_dien_bien.json", "bv_son_la.json", "bv_phu_tho.json",
                           "bv_ninh_binh.json", "bv_hung_yen.json")


def test_bang_benh_vien_mien_bac_chi_dung_xa_hien_hanh():
    import json
    from pathlib import Path

    from app.pipelines._shared.area_remap import is_current_area
    import app.pipelines._shared.hospital_lookup as hl
    for name in _BV_MIEN_BAC_2026_12_14:
        rows = json.loads((Path(hl.__file__).parent / "data_bv" / name).read_text(encoding="utf-8"))
        assert rows
        assert [r["ten"] for r in rows if not is_current_area(r["tinh"], r["xa"])] == []


def test_benh_vien_mien_bac_tinh_cu_va_ttyt_khong_o_xa_cung_ten_huyen():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    # Tuyên Quang (gồm Hà Giang cũ): tỉnh cũ trên giấy quy về Tuyên Quang.
    assert lookup_hospital("Bệnh viện Đa khoa Hà Giang", "Hà Giang")["xa"] == "Phường Hà Giang 2"
    assert lookup_hospital("Bệnh viện Đa khoa khu vực Yên Sơn")["xa"] == "Phường An Tường"
    assert lookup_hospital("Bệnh viện Đa khoa khu vực Xín Mần")["xa"] == "Xã Pà Vầy Sủ"
    assert lookup_hospital("Trung tâm Y tế huyện Thạch An", "Cao Bằng")["xa"] == "Xã Đông Khê"
    assert lookup_hospital("Trung tâm Y tế khu vực Văn Lãng")["xa"] == "Xã Na Sầm"
    # Thái Nguyên (gồm Bắc Kạn cũ): BV C ở Sông Công, Gang Thép ở Trung Thành cũ (nay Tích Lương).
    assert lookup_hospital("Bệnh viện C Thái Nguyên")["xa"] == "Phường Sông Công"
    assert lookup_hospital("Bệnh viện Gang Thép")["xa"] == "Phường Tích Lương"
    assert lookup_hospital("Bệnh viện Bạch Thông", "Bắc Kạn")["xa"] == "Xã Phủ Thông"
    # Lai Châu / Điện Biên / Sơn La.
    assert lookup_hospital("Trung tâm Y tế huyện Mường Tè")["xa"] == "Xã Bum Tở"
    assert lookup_hospital("Bệnh viện Đa khoa tỉnh Điện Biên")["xa"] == "Phường Mường Thanh"
    assert lookup_hospital("TTYT huyện Mường Chà", "Điện Biên")["xa"] == "Xã Na Sang"
    assert lookup_hospital("Bệnh viện Phổi tỉnh Sơn La")["xa"] == "Xã Mai Sơn"
    # Phú Thọ (gồm Vĩnh Phúc, Hòa Bình cũ).
    assert lookup_hospital("Bệnh viện Sản Nhi tỉnh Phú Thọ")["xa"] == "Phường Nông Trang"
    assert lookup_hospital("Trung tâm Y tế huyện Bình Xuyên", "Vĩnh Phúc")["xa"] == "Xã Bình Nguyên"
    assert lookup_hospital("Bệnh viện Quân y 109")["xa"] == "Phường Vĩnh Yên"
    # "Bệnh viện Xây dựng" có ở cả Hà Nội lẫn Việt Trì: tỉnh trên giấy quyết định.
    assert lookup_hospital("Bệnh viện Xây dựng", "Phú Thọ")["xa"] == "Phường Thanh Miếu"
    assert lookup_hospital("Bệnh viện Xây dựng", "Hà Nội")["tinh"] == "Thành phố Hà Nội"
    # Tam Dương (Vĩnh Phúc cũ) và Tam Đường (Lai Châu) bỏ dấu trùng nhau: tỉnh trên giấy tách được.
    assert lookup_hospital("Trung tâm Y tế huyện Tam Dương", "Vĩnh Phúc")["tinh"] == "Tỉnh Phú Thọ"
    assert lookup_hospital("Trung tâm Y tế huyện Tam Đường", "Lai Châu")["xa"] == "Xã Bình Lư"


def test_benh_vien_ninh_binh_hung_yen_ca_tinh_cu_sap_nhap():
    from app.pipelines._shared.hospital_lookup import lookup_hospital
    # Ninh Bình (gồm Nam Định, Hà Nam cũ): BVĐK Nam Định chuyển về Mỹ Trung từ 28/7/2025.
    assert lookup_hospital("Bệnh viện Đa khoa tỉnh Nam Định", "Nam Định")["xa"] == "Phường Thiên Trường"
    assert lookup_hospital("Bệnh viện Công an tỉnh Ninh Bình")["xa"] == "Phường Hoa Lư"
    assert lookup_hospital("Bệnh viện Lao tỉnh Hà Nam")["xa"] == "Phường Phủ Lý"
    assert lookup_hospital("Trung tâm Y tế huyện Vụ Bản", "Nam Định")["xa"] == "Xã Minh Tân"
    assert lookup_hospital("Trung tâm Y tế huyện Xuân Trường", "Nam Định")["xa"] == "Xã Xuân Hồng"
    assert lookup_hospital("Bệnh viện Bạch Mai cơ sở 2", "Hà Nam")["xa"] == "Phường Liêm Tuyền"
    # Không có tỉnh: "Bạch Mai" / "Việt Đức" trơn vẫn là bản Hà Nội.
    assert lookup_hospital("Bệnh viện Bạch Mai")["tinh"] == "Thành phố Hà Nội"
    assert lookup_hospital("Bệnh viện Việt Đức")["tinh"] == "Thành phố Hà Nội"
    # Hưng Yên (gồm Thái Bình cũ): trụ sở theo QĐ chức năng nhiệm vụ 9/2025.
    assert lookup_hospital("Bệnh viện Đa khoa tỉnh Thái Bình")["xa"] == "Phường Trần Hưng Đạo"
    assert lookup_hospital("Bệnh viện Sản - Nhi Hưng Yên")["xa"] == "Xã Hiệp Cường"
    assert lookup_hospital("Bệnh viện Đa khoa Phụ Dực")["xa"] == "Xã Phụ Dực"
    assert lookup_hospital("Trung tâm Y tế huyện Phù Cừ", "Hưng Yên")["xa"] == "Xã Đoàn Đào"
    assert lookup_hospital("Trung tâm Y tế thị xã Mỹ Hào")["xa"] == "Phường Đường Hào"
    # "BVĐK huyện Hưng Hà" là bệnh viện huyện của Thái Bình cũ, không phải bệnh viện tư Hưng Hà ở Sơn Nam.
    assert lookup_hospital("Bệnh viện Đa khoa huyện Hưng Hà", "Thái Bình")["xa"] == "Xã Hưng Hà"
