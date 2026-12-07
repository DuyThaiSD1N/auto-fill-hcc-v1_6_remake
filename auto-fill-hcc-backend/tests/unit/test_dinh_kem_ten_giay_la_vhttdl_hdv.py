"""Họ thủ tục thẻ hướng dẫn viên du lịch (Bộ VHTTDL): giấy lạ mang tiêu đề LLM đọc trên giấy (bỏ ngoặc, đuôi tệp,
≤45 ký tự), trùng tên cùng dòng đánh số, LLM không đọc được tiêu đề → tên gốc tệp bỏ đuôi; không bỏ sót tệp.
Dữ liệu giả."""

import pytest

from app.pipelines.cap_doi_the_huong_dan_vien_du_lich_da_nang.attach.dinh_kem_khong_tach import planner as cap_doi
from app.pipelines.cap_giay_chung_nhan_khoa_cap_nhat_kien_thuc_huong_dan_vien_du_lich.attach.dinh_kem_khong_tach import (
    planner as khoa_cap_nhat,
)
from app.pipelines.cap_lai_the_huong_dan_vien_du_lich_da_nang.attach.dinh_kem_tach import planner as cap_lai
from app.pipelines.cap_the_huong_dan_vien_du_lich_noi_dia.attach.dinh_kem_khong_tach import planner as noi_dia
from app.pipelines.cap_the_huong_dan_vien_du_lich_quoc_te.attach.dinh_kem_khong_tach import planner as quoc_te
from app.pipelines.cap_the_huong_dan_vien_du_lich_tai_diem_da_nang.attach.dinh_kem_khong_tach import planner as tai_diem

_DON = {
    noi_dia: "don_de_nghi", quoc_te: "don_de_nghi", tai_diem: "don_de_nghi",
    cap_doi: "don_cap_doi", cap_lai: "don_cap_lai", khoa_cap_nhat: "don_dang_ky",
}
_MODULES = list(_DON)


def _files():
    return [{"name": n, "type": "application/pdf"} for n in ("don.pdf", "la1.pdf", "la2.pdf", "la3 (1).pdf")]


def _run(module, titles):
    types = {0: _DON[module], 1: "other", 2: "other", 3: "other"}
    if module is khoa_cap_nhat:
        return module.build_plan_items(_files(), types, None, titles)
    tuples = {i: (t, []) for i, t in types.items()}
    if module is cap_lai:
        return module.build_plan_items(_files(), tuples, None, titles)
    return module.build_plan_items(_files(), tuples, titles)


@pytest.mark.parametrize("module", _MODULES, ids=lambda m: m.__name__.split(".")[2])
def test_giay_la_ten_theo_tieu_de_danh_so_khong_bo_sot(module):
    items, _, _ = _run(module, {1: "Giấy xác nhận (bản sao).pdf", 2: "Giấy xác nhận bản sao"})
    la = {i["fileName"]: i["documentName"] for i in items if i["fileName"] != "don.pdf"}
    assert sorted(la) == ["la1.pdf", "la2.pdf", "la3 (1).pdf"]
    assert sorted([la["la1.pdf"], la["la2.pdf"]]) == ["Giấy xác nhận bản sao", "Giấy xác nhận bản sao 2"]
    # Không đọc được tiêu đề → tên gốc tệp, bỏ đuôi và ngoặc.
    assert la["la3 (1).pdf"] == "la3 1"


@pytest.mark.parametrize("module", _MODULES, ids=lambda m: m.__name__.split(".")[2])
def test_tieu_de_dai_cat_o_ranh_gioi_chu(module):
    title = "Giấy xác nhận quá trình công tác tại doanh nghiệp lữ hành quốc tế"
    items, _, _ = _run(module, {1: title})
    name = next(i["documentName"] for i in items if i["fileName"] == "la1.pdf")
    assert len(name) <= 45 and title.startswith(name) and not name.endswith(" ")
    assert title[len(name)] == " "


@pytest.mark.parametrize("module", _MODULES, ids=lambda m: m.__name__.split(".")[2])
def test_ten_moi_muc_khong_ngoac_khong_duoi_tep(module):
    items, _, _ = _run(module, {})
    for i in items:
        name = i["documentName"]
        assert len(name) <= 45 and not any(c in name for c in "()[]{}/."), name
