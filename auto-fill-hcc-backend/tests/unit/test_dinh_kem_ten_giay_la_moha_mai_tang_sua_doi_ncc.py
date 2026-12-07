"""Đính kèm MOHA (mai táng phí dân công hỏa tuyến, sửa đổi thông tin hồ sơ người có công): luật dò chữ chỉ dự phòng
khi LLM không trả tệp; giấy lạ mang tiêu đề LLM đọc trên giấy (đã làm sạch, ≤45 ký tự); trùng tên cùng ô đánh số."""

from app.pipelines.mai_tang_dan_cong.attach.dinh_kem_khong_tach import planner as mai_tang
from app.pipelines.sua_doi_thong_tin_ho_so_nguoi_co_cong.attach.dinh_kem_khong_tach import planner as sua_doi

_KHAI_TU = "TRÍCH LỤC KHAI TỬ\nSố: 01/TLKT\nđã chết vào lúc"
_CCCD = "CĂN CƯỚC CÔNG DÂN\nSố định danh cá nhân"


def _files(n: int) -> list[dict]:
    return [{"name": f"f{i}.pdf", "type": "application/pdf"} for i in range(n)]


def test_mai_tang_llm_other_khong_bi_do_chu_de_va_mang_tieu_de():
    ocr = [{"name": "f0.pdf", "text": _KHAI_TU}, {"name": "f1.pdf", "text": _CCCD}]
    items, _, classified = mai_tang.build_plan_items(
        _files(2), ocr, {0: "other", 1: "cccd"}, {0: "Giấy xác nhận (bản sao) của UBND xã.pdf"})
    assert [i["slotIndex"] for i in items] == [0, 0]
    assert [i["documentName"] for i in items] == ["Giấy xác nhận bản sao của UBND xã", "Căn cước công dân"]
    assert [c["source"] for c in classified] == ["llm", "llm"]


def test_mai_tang_llm_im_lang_thi_do_chu_du_phong_va_trung_ten_danh_so():
    ocr = [{"name": "f0.pdf", "text": _KHAI_TU}, {"name": "f1.pdf", "text": _KHAI_TU}, {"name": "f2.pdf", "text": ""}]
    items, _, _ = mai_tang.build_plan_items(_files(3), ocr, {})
    assert [i["slotIndex"] for i in items] == [1, 1, 0]
    assert [i["documentName"] for i in items] == ["Trích lục khai tử", "Trích lục khai tử 2", "f2"]


def test_sua_doi_ncc_llm_other_giu_other_giay_nguon_ten_co_dinh():
    ocr = [{"name": "f0.pdf", "text": "ĐƠN ĐỀ NGHỊ Mẫu số 26 sửa đổi bổ sung"}, {"name": "f1.pdf", "text": _CCCD},
           {"name": "f2.pdf", "text": "GIẤY KHAI SINH"}]
    items, _, _ = sua_doi.build_plan_items(
        _files(3), ocr, {0: "other", 1: "cccd", 2: "giay_khai_sinh"}, {0: "Giấy xác nhận thông tin cư trú"})
    assert [(i["slotKey"], i["documentName"]) for i in items] == [
        ("don_mau_26", "Giấy xác nhận thông tin cư trú"),
        ("cccd", "Căn cước công dân"),
        ("don_mau_26", "Giấy khai sinh"),
    ]


def test_sua_doi_ncc_llm_im_lang_dung_do_chu_hai_cccd_danh_so():
    ocr = [{"name": "f0.pdf", "text": _CCCD}, {"name": "f1.pdf", "text": _CCCD}]
    items, _, classified = sua_doi.build_plan_items(_files(2), ocr, {})
    assert [i["documentName"] for i in items] == ["Căn cước công dân", "Căn cước công dân 2"]
    assert [c["source"] for c in classified] == ["rule", "rule"]
