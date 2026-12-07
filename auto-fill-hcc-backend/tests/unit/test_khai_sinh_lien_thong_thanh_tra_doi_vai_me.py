"""Liên thông khai sinh: thanh tra định danh — thẻ gán làm mẹ là của người lớn hơn thẻ nữ kia cả thế hệ (bà của trẻ),
hồ sơ không có giấy chứng sinh / tờ khai → đề xuất đổi vai trọn cụm. Dữ liệu giả."""
from app.pipelines.khai_sinh_lien_thong.thanh_tra import dinh_danh, trang

_GRAND = "001160000001"  # nữ, sinh 1960
_MOM = "001300000002"    # nữ, sinh 2000
_CARDS = f"""CĂN CƯỚC
Số định danh cá nhân / Personal identification number:
{_GRAND}
Họ, chữ đệm và tên khai sinh / Full name:
NGUYỄN THỊ BÀ
IDVNM0001234567{_GRAND}<<1
6003154F9912315VNM<<<<<<<<<<<<6
NGUYEN<<THI<BA<<<<<<<<<<<<<<<
CĂN CƯỚC
Số định danh cá nhân / Personal identification number:
{_MOM}
Họ, chữ đệm và tên khai sinh / Full name:
TRẦN THỊ MẸ
IDVNM0007654321{_MOM}<<1
0002015F4002013VNM<<<<<<<<<<<<2
TRAN<<THI<ME<<<<<<<<<<<<<<<"""
_VALUES = {"ThongTinMe_HoTen": "NGUYỄN THỊ BÀ", "ThongTinMe_SoDinhDanh": _GRAND, "ThongTinMe_NgaySinh": "15/03/1960",
           "NguoiKhac_HoTen": "TRẦN THỊ MẸ", "NguoiKhac_SoDinhDanh": _MOM, "NguoiKhac_GioiTinh": "Nữ"}


def _swap(values, text=_CARDS):
    docs = [{"name": "cccd.pdf", "text": text}]
    return dinh_danh.mother_swap_finding(values, docs, trang.pages(docs))


def test_ba_bi_gan_lam_me_thi_de_xuat_doi_vai_tron_cum():
    found = _swap(_VALUES)
    assert found.unit.key == "me.doi_vai"
    assert (found.values["ThongTinMe_HoTen"], found.values["ThongTinMe_SoDinhDanh"], found.values["ThongTinMe_NgaySinh"]) == (
        "TRẦN THỊ MẸ", _MOM, "01/02/2000")
    assert (found.values["NguoiKhac_HoTen"], found.values["NguoiKhac_SoDinhDanh"]) == ("NGUYỄN THỊ BÀ", _GRAND)


def test_khong_doi_vai_khi_co_giay_khac_chi_ra_me_hoac_chua_qua_tuoi_sinh_con():
    assert _swap({**_VALUES, "GcnKetHon_Vo_HoTen": "Nguyễn Thị Bà"}) is None
    assert _swap(_VALUES, "GIẤY CHỨNG SINH\nHọ và tên mẹ: TRẦN THỊ MẸ\n───── Trang 2/2 ─────\n" + _CARDS) is None
    # Mẹ 48 tuổi, người khác 18 tuổi (chị của trẻ): chưa quá tuổi sinh con → giữ.
    assert _swap({**_VALUES, "ThongTinMe_NgaySinh": "15/03/1978", "Gcs_NgaySinhCon": "01/01/2026",
                  "NguoiKhac_SoDinhDanh": "001308000002"}) is None
