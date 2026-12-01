"""Thanh tra cải chính: chữ viết tay trên tờ khai OCR đọc lệch mà giấy in / thẻ căn cước / dòng "Kính gửi" ghi đúng."""

from app.pipelines._shared.thanh_tra.ho_so import Case
from app.pipelines.cai_chinh_dvc_moi.thanh_tra import dinh_danh, giay_to, noi_dung

_HO_TEN = next(unit for unit in dinh_danh.UNITS if unit.key == "ho_ten")
_CONTEXT = ("<nguoi_thay_doi>\nHọ tên: Trần Mi Thị An\nSố định danh: 001300000001\nNgày sinh: 01-02-2010\n"
            "</nguoi_thay_doi>\n<nguoi_nop>\nHọ tên: Trần Văn Bố\n</nguoi_nop>")
# Thẻ căn cước giả của người cha: ngày in 02/07/1970 khớp vùng MRZ.
_CARD = ("CĂN CƯỚC CÔNG DÂN\nSố / No.: 001070000002\nHọ và tên / Full name:\nTRẦN VĂN BỐ\n"
         "Ngày sinh / Date of birth: 02/07/1970\nIDVNM0700000020001070000002<<1\n7007020M3007022VNM<<<<<<<<<<<<0\n"
         "TRAN<<VAN<BO<<<<<<<<<<<<<<<<\n")


def _case(documents, **values):
    return Case([{"name": f"{i}.pdf", "text": t} for i, t in enumerate(documents)], _CONTEXT,
                {"NguoiThayDoi_HoTen": "Trần Mi Thị An", **values}, {})


def test_chu_dem_doc_lech_ma_noi_dung_khong_sua_ten_thi_cho_doi_chu():
    case = _case([], NoiDung="Cải chính họ tên của người mẹ từ Lê Thị Mít thành Lê Thị Mai")
    assert dinh_danh.check(_HO_TEN, {"NguoiThayDoi_HoTen": "TRẦN MINH THỊ AN"}, case) == ""


def test_noi_dung_sua_chinh_chu_do_hoac_khac_ten_thi_van_chan():
    case = _case([], NoiDung="Cải chính chữ đệm từ Mi thành Minh")
    assert dinh_danh.check(_HO_TEN, {"NguoiThayDoi_HoTen": "TRẦN MINH THỊ AN"}, case)
    case = _case([], NoiDung="Cải chính họ tên của người mẹ từ Lê Thị Mít thành Lê Thị Mai")
    assert dinh_danh.check(_HO_TEN, {"NguoiThayDoi_HoTen": "TRẦN MI THỊ ANH"}, case)
    assert dinh_danh.check(_HO_TEN, {"NguoiThayDoi_HoTen": "TRẦN MINH THỊ AN"}, _case([]))


def test_trang_co_so_dinh_danh_hoac_ngay_sinh_cung_la_nguon():
    case = _case(["Tôi tên là: Trần Minh Thị An\nCCCD số 001300000001", "Họ và tên: TRẦN MINH THỊ AN\nNgày sinh 01 . 2 . 2010",
                  "Họ và tên: TRẦN VĂN CÔ\nNgày sinh 05.06.2008"])
    assert [index for index, _ in dinh_danh._pages(case)] == [1, 2]


def _registered(value, receiving="UBND phường Xuân Trường – Đà Lạt"):
    return _case([f"Kính gửi: (1) {receiving}\nĐã đăng ký (5) Khai sinh\ntại: {value}"],
                 HoSo_NoiDangKy=value)


def test_ten_xa_noi_dang_ky_doc_lech_thi_theo_dong_kinh_gui():
    fix = giay_to._ward_fix(_registered("UBND xã Xuân Mường - TP Đà Lạt Tỉnh Lâm Đồng"))
    assert fix.values == {"HoSo_NoiDangKy": "UBND xã Xuân Trường - TP Đà Lạt Tỉnh Lâm Đồng"}
    assert fix.backed


def test_ten_xa_co_that_hoac_khong_gan_dong_kinh_gui_thi_giu():
    assert giay_to._ward_fix(_registered("UBND xã Xuân Thọ - TP Đà Lạt Tỉnh Lâm Đồng")) is None
    assert giay_to._ward_fix(_registered("UBND xã Xuân Mường - TP Đà Lạt Tỉnh Lâm Đồng",
                                         receiving="UBND phường Lâm Viên – Đà Lạt")) is None


_TO_KHAI = ("Nội dung: (6) Cải chính năm sinh của người cha từ không thành 02-07-1976\n"
            "(Lý do): Và của người mẹ từ không thành 03-04-1975\nLý do: sai sót khi khai\n")


def test_muc_viet_tran_xuong_dong_ly_do_ma_a_bo_thi_b_co_can_cu():
    case = _case([_TO_KHAI, _CARD])
    ours = "Cải chính năm sinh của người cha từ không thành 02-07-1976"
    theirs = ours + "; Cải chính năm sinh của người mẹ từ không thành 03-04-1975"
    assert any("Lý do" in fault for fault in noi_dung.faults(noi_dung.UNITS[0], ours, theirs, case))


def test_mot_dong_ly_do_duy_nhat_co_tu_sang_la_ly_do_that():
    case = _case(["Nội dung: Thay đổi họ từ Lê thành Trần\nLý do: cha mẹ thống nhất đổi họ con từ họ mẹ sang họ cha\n"])
    assert noi_dung._overflow_lines(case) == []


def test_nam_sinh_viet_tay_lech_the_can_cuoc_thi_theo_the():
    case = _case([_TO_KHAI, _CARD])
    fixed, quote, doc, _ = noi_dung._card_year_fix("Cải chính năm sinh của người cha từ không thành 02-07-1976", case)
    assert fixed == "Cải chính năm sinh của người cha từ không thành 02-07-1970"
    assert quote == "Ngày sinh / Date of birth: 02/07/1970" and doc == 2


def test_nam_sinh_khop_the_hoac_chu_the_khong_trong_phan_vai_thi_giu():
    case = _case([_TO_KHAI, _CARD])
    assert noi_dung._card_year_fix("Cải chính năm sinh của người cha từ không thành 02-07-1970", case) is None
    assert noi_dung._card_year_fix("Cải chính họ của người cha từ 02-07-1976 thành Lê", case) is None
    stranger = Case(case.documents, "<nguoi_thay_doi>\nHọ tên: Trần Mi Thị An\n</nguoi_thay_doi>", case.values, {})
    assert noi_dung._card_year_fix("Cải chính năm sinh của người cha từ không thành 02-07-1976", stranger) is None
