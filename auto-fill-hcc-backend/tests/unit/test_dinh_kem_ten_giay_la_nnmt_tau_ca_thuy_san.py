"""Tàu cá / khai thác thủy sản (cổng Bộ NN&MT): LLM trả other thì luật dò chữ không xếp lại tệp; giấy lạ mang tiêu
đề LLM đọc trên giấy, trùng tên cùng dòng đánh số; LLM không trả tệp nào thì luật dò chữ mới chạy. Dữ liệu giả."""

import pytest

from app.pipelines.cap_gcn_dang_ky_tau_ca.attach.dinh_kem_khong_tach import planner as dang_ky
from app.pipelines.cap_giay_phep_khai_thac_thuy_san.attach.dinh_kem_khong_tach import planner as khai_thac
from app.pipelines.cap_van_ban_chap_thuan_tau_ca.attach.dinh_kem_khong_tach import planner as chap_thuan

# Chữ khớp luật dò chữ CCCD của cả ba gói.
_TU_KHOA = "CĂN CƯỚC CÔNG DÂN\nSố định danh cá nhân"
_CHINH = {chap_thuan: "to_khai", khai_thac: "don_cap_moi", dang_ky: "to_khai_02a"}
_ids = lambda m: m.__name__.split(".")[2]  # noqa: E731


def _run(module, llm_types, llm_titles=None):
    files = [{"name": n, "type": "application/pdf"} for n in ("chinh.pdf", "la1.pdf", "la2.pdf")]
    ocr = [{"name": "chinh.pdf", "text": "TỜ KHAI"}, {"name": "la1.pdf", "text": _TU_KHOA},
           {"name": "la2.pdf", "text": _TU_KHOA}]
    return module.build_plan_items(files, ocr, llm_types, llm_titles)


@pytest.mark.parametrize("module", [chap_thuan, khai_thac, dang_ky], ids=_ids)
def test_llm_other_giu_other_ten_theo_tieu_de_danh_so(module):
    items, _, _ = _run(module, {0: _CHINH[module], 1: "other", 2: "other"},
                       {1: "Giấy xác nhận (bản sao).pdf", 2: "Giấy xác nhận bản sao"})
    la = [i for i in items if i["fileName"] != "chinh.pdf"]
    assert sorted(i["fileName"] for i in la) == ["la1.pdf", "la2.pdf"]
    assert {i["detectedType"] for i in la} == {"other"}
    assert [i["documentName"] for i in la] == ["Giấy xác nhận bản sao", "Giấy xác nhận bản sao 2"]


@pytest.mark.parametrize("module", [chap_thuan, khai_thac, dang_ky], ids=_ids)
def test_llm_im_lang_thi_luat_do_chu_du_phong(module):
    items, _, classified = _run(module, {})
    la = [c for c in classified if c["fileName"] != "chinh.pdf"]
    assert {c["source"] for c in la} == {"rule"} and {c["docType"] for c in la} == {"cccd"}
    names = [i["documentName"] for i in items if i["fileName"] != "chinh.pdf"]
    assert names == ["Căn cước công dân", "Căn cước công dân 2"]
