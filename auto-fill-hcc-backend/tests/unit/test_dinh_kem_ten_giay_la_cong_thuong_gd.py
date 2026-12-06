"""Bản sao văn bằng (GD) · ATTP Công Thương · Khuyến mại may rủi · Điện mặt trời mái nhà: LLM trả other thì luật dò chữ
không xếp lại tệp; giấy lạ mang tiêu đề LLM đọc trên giấy (bỏ ngoặc/đuôi), trùng tên cùng dòng đánh số; LLM không trả
tệp thì luật dò chữ mới chạy. Dữ liệu giả."""

import pytest

from app.pipelines.cap_ban_sao_van_bang_so_goc.attach.dinh_kem_khong_tach import planner as van_bang
from app.pipelines.cap_gcn_attp_cong_thuong.attach.dinh_kem_khong_tach import planner as attp
from app.pipelines.dang_ky_khuyen_mai_may_rui.attach.dinh_kem_khong_tach import planner as khuyen_mai
from app.pipelines.thong_bao_phat_trien_nguon_dien_mat_troi_mai_nha.attach.dinh_kem_khong_tach import (
    planner as dien_mat_troi,
)

_PDF = "application/pdf"
_TIEU_DE = {1: "Giấy xác nhận (bản sao).pdf", 2: "Giấy xác nhận bản sao"}
# Chữ đủ để luật dò chữ của từng thủ tục xếp tệp vào một dòng có sẵn.
_TU_KHOA = {
    van_bang: "PHIẾU YÊU CẦU CẤP BẢN SAO VĂN BẰNG",
    attp: "GIẤY XÁC NHẬN ĐỦ SỨC KHỎE",
    dien_mat_troi: "TÊN BẢN VẼ/ DRAWING NAME: MẶT BẰNG BỐ TRÍ TẤM PV",
}
_DON = {van_bang: "don_bm04", attp: "don_01a", khuyen_mai: "dang_ky", dien_mat_troi: "thong_bao"}


def _files():
    return [{"name": n, "type": _PDF} for n in ("don.pdf", "la1.pdf", "la2.pdf")]


def _run(module, llm_types, llm_titles=None):
    files = _files()
    if module is khuyen_mai:
        return module.build_plan_items(files, llm_types, llm_titles)
    text = _TU_KHOA[module]
    if module is dien_mat_troi:
        llm = {i: {"docType": t, "bundle": False} for i, t in llm_types.items()}
        return module.build_plan_items(files, {0: "THÔNG BÁO", 1: text, 2: text}, llm, llm_titles)
    ocr = [{"name": "don.pdf", "text": "ĐƠN"}] + [{"name": n, "text": text} for n in ("la1.pdf", "la2.pdf")]
    return module.build_plan_items(files, ocr, llm_types, llm_titles)


_ALL = [van_bang, attp, khuyen_mai, dien_mat_troi]


@pytest.mark.parametrize("module", _ALL, ids=lambda m: m.__name__.split(".")[2])
def test_llm_other_giu_other_ten_theo_tieu_de_danh_so(module):
    items, _, _ = _run(module, {0: _DON[module], 1: "other", 2: "other"}, _TIEU_DE)
    la = [i for i in items if i["fileName"] != "don.pdf"]
    assert sorted(i["fileName"] for i in la) == ["la1.pdf", "la2.pdf"]
    assert {i["detectedType"] for i in la} == {"other"}
    assert len({i["componentName"] for i in la}) == 1
    assert [i["documentName"] for i in la] == ["Giấy xác nhận bản sao", "Giấy xác nhận bản sao 2"]


@pytest.mark.parametrize("module", [van_bang, attp, dien_mat_troi], ids=lambda m: m.__name__.split(".")[2])
def test_llm_im_lang_thi_luat_do_chu_du_phong(module):
    items, _, _ = _run(module, {0: _DON[module]})
    la1 = next(i for i in items if i["fileName"] == "la1.pdf")
    assert la1["detectedType"] != "other"


@pytest.mark.parametrize("module", _ALL, ids=lambda m: m.__name__.split(".")[2])
def test_giay_la_khong_tieu_de_thi_ten_tep_bo_duoi(module):
    items, _, _ = _run(module, {0: _DON[module], 1: "other", 2: "other"})
    names = {i["fileName"]: i["documentName"] for i in items}
    assert names["la1.pdf"] == "la1" and names["la2.pdf"] == "la2"


def test_ten_trung_dai_danh_so_van_trong_45_ky_tu():
    name = attp._numbered("Giấy chứng nhận đủ điều kiện an toàn thực phẩm cơ sở", 2)
    assert len(name) <= 45 and name.endswith(" 2")
