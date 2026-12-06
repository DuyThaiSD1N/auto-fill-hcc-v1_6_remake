"""VHTTDL (trò chơi điện tử, xuất bản tài liệu, quảng cáo băng rôn, di tích cấp mới/cấp lại, biểu diễn): giấy lạ
mang tiêu đề LLM đọc trên giấy, trùng tên cùng dòng đánh số; LLM trả other thì luật dò chữ không xếp lại tệp; CCCD
được đính, không bỏ sót. Dữ liệu giả."""

import pytest

from app.pipelines.cap_chung_chi_hanh_nghe_bao_quan_tu_bo_phuc_hoi_di_tich.attach.dinh_kem_khong_tach import (
    planner as di_tich,
)
from app.pipelines.cap_gcn_diem_tro_choi_dien_tu.attach.dinh_kem_khong_tach import planner as tro_choi
from app.pipelines.cap_giay_phep_xuat_ban_tai_lieu_khong_kinh_doanh.attach.dinh_kem_khong_tach import (
    planner as xuat_ban,
)
from app.pipelines.cap_lai_chung_chi_hanh_nghe_bao_quan_tu_bo_phuc_hoi_di_tich.attach.dinh_kem_khong_tach import (
    planner as di_tich_cap_lai,
)
from app.pipelines.thong_bao_san_pham_quang_cao_bang_ron.attach.dinh_kem_khong_tach import planner as quang_cao
from app.pipelines.to_chuc_bieu_dien_nghe_thuat.attach.dinh_kem_khong_tach import planner as bieu_dien

_NAMES = ["la1.pdf", "la2.pdf"]
_TITLES = {0: "Giấy xác nhận (bản sao).pdf", 1: "Giấy xác nhận bản sao"}
_EXPECTED = ["Giấy xác nhận bản sao", "Giấy xác nhận bản sao 2"]


def _files():
    return [{"name": n} for n in _NAMES]


@pytest.mark.parametrize("module", [quang_cao, di_tich, di_tich_cap_lai], ids=lambda m: m.__name__.split(".")[2])
def test_llm_other_ten_theo_tieu_de_danh_so(module):
    items, _, _ = module.build_plan_items(_files(), {0: "other", 1: "other"}, _TITLES)
    assert [i["fileName"] for i in items] == _NAMES
    assert [i["documentName"] for i in items] == _EXPECTED


def test_xuat_ban_llm_other_ten_theo_tieu_de_danh_so():
    items, _, _ = xuat_ban.build_plan_items(_files(), {0: ("other", []), 1: ("other", [])}, _TITLES)
    assert [i["documentName"] for i in items] == _EXPECTED


def test_bieu_dien_llm_other_ten_theo_tieu_de_danh_so():
    items, _, _ = bieu_dien.build_plan_items(_files(), {0: "other", 1: "other"}, None, _TITLES)
    assert [i["documentName"] for i in items] == _EXPECTED


_GIAY_HKD = "GIẤY CHỨNG NHẬN ĐĂNG KÝ HỘ KINH DOANH\nMã số hộ kinh doanh: 0000"


def _tro_choi(llm_types):
    files = [{"name": "la.pdf"}]
    return tro_choi.build_plan_items(files, [{"name": "la.pdf", "text": _GIAY_HKD}], llm_types)


def test_tro_choi_llm_other_thi_luat_do_chu_khong_de():
    items, _, _ = _tro_choi({0: {"type": "other", "documentName": "Giấy xác nhận (bản sao)"}})
    assert items[0]["detectedType"] == "other"
    assert items[0]["documentName"] == "Giấy xác nhận bản sao"


def test_tro_choi_llm_im_lang_thi_luat_do_chu_du_phong():
    items, _, _ = _tro_choi({})
    assert items[0]["detectedType"] == "business_registration"


@pytest.mark.parametrize("module", [di_tich, di_tich_cap_lai], ids=lambda m: m.__name__.split(".")[2])
def test_cccd_duoc_dinh_khong_bo_sot(module):
    items, _, classified = module.build_plan_items([{"name": "cccd.jpg"}], {0: "cccd"})
    assert [(i["fileName"], i["documentName"]) for i in items] == [("cccd.jpg", "Căn cước công dân")]
    assert not any(c.get("target") == "skip" for c in classified)


def test_bieu_dien_cccd_duoc_dinh_khong_bo_sot():
    items, _, _ = bieu_dien.build_plan_items([{"name": "cccd.jpg"}], {0: "cccd"})
    assert [(i["fileName"], i["documentName"]) for i in items] == [("cccd.jpg", "Căn cước công dân")]
