"""Đính kèm Bộ Xây dựng (xóa đăng ký phương tiện thủy, lòng đường vỉa hè, thẩm định BCNCKT, chặt hạ cây xanh, cho thuê
nhà ở xã hội, nhà ở xã hội Tuyên Quang): LLM-first — LLM đã trả other thì luật dò chữ không đè; giấy chưa rõ loại mang
tiêu đề LLM đọc trên giấy (tenGiay), không lấy tên tệp; trùng tên cùng dòng đánh số " 2"."""

import pytest

from app.pipelines.cap_giay_phep_chat_ha_cay_xanh.attach.dinh_kem_khong_tach import planner as cay_xanh
from app.pipelines.cap_phep_long_duong_via_he.attach.dinh_kem_khong_tach import planner as long_duong
from app.pipelines.cho_thue_thue_mua_nha_o_xa_hoi.attach.dinh_kem_khong_tach import planner as cho_thue
from app.pipelines.dang_ky_nha_o_xa_hoi_tuyen_quang.attach.dinh_kem_khong_tach import planner as tuyen_quang
from app.pipelines.tham_dinh_bcnckt.attach.dinh_kem_khong_tach import planner as tham_dinh
from app.pipelines.xoa_dang_ky_phuong_tien_thuy.attach.dinh_kem_khong_tach import planner as xoa_dang_ky

_FILES = [{"name": "scan_01.pdf", "type": "application/pdf"}, {"name": "IMG_02.jpg", "type": "image/jpeg"}]

# (module, chữ OCR khớp luật dò chữ của một dòng riêng, loại dòng đó)
_KEYWORD = [
    (xoa_dang_ky, "ĐƠN ĐỀ NGHỊ XÓA ĐĂNG KÝ PHƯƠNG TIỆN THỦY NỘI ĐỊA", "don_de_nghi"),
    (long_duong, "PHƯƠNG ÁN tổ chức giao thông sử dụng tạm thời lòng đường", "phuong_an"),
    (tham_dinh, "TỜ TRÌNH thẩm định báo cáo nghiên cứu khả thi", "to_trinh"),
    (cay_xanh, "ĐƠN ĐỀ NGHỊ cấp giấy phép chặt hạ, dịch chuyển cây xanh", "don_de_nghi"),
]


@pytest.mark.parametrize("module,text,rule_type", _KEYWORD)
def test_llm_tra_other_khong_bi_do_chu_de_va_mang_tieu_de(module, text, rule_type):
    assert module._rule_doc_type(text) == rule_type
    ocr = [{"name": f["name"], "text": text} for f in _FILES]
    titles = {0: "Giấy xác nhận thử nghiệm", 1: "Giấy xác nhận thử nghiệm"}
    items, _, classified = module.build_plan_items(_FILES, ocr, {0: "other", 1: "other"}, titles)
    assert [i["detectedType"] for i in items] == ["other", "other"]
    assert [i["documentName"] for i in items] == ["Giấy xác nhận thử nghiệm", "Giấy xác nhận thử nghiệm 2"]
    assert all(c["source"] == "llm" for c in classified)


@pytest.mark.parametrize("module,text,rule_type", _KEYWORD)
def test_llm_khong_tra_thi_do_chu_du_phong(module, text, rule_type):
    ocr = [{"name": f["name"], "text": text} for f in _FILES[:1]]
    items, _, classified = module.build_plan_items(_FILES[:1], ocr, {})
    assert items[0]["detectedType"] == rule_type and classified[0]["source"] == "rule"


def test_cho_thue_giay_la_mang_tieu_de_khong_lay_ten_dong():
    items, _, _ = cho_thue.build_plan_items(_FILES, [], {0: "other", 1: "other"},
                                            {0: "Bản cam kết thử nghiệm (bản sao).pdf"})
    assert items[0]["documentName"] == "Bản cam kết thử nghiệm bản sao"
    assert items[1]["documentName"] == "IMG_02"  # không có tiêu đề → tên tệp bỏ đuôi


def test_tuyen_quang_giay_la_va_cccd_mang_ten_rieng():
    files = _FILES + [{"name": "cccd.pdf", "type": "application/pdf"}]
    items, _, _ = tuyen_quang.build_plan_items(files, [], {0: ["other"], 1: ["other"], 2: ["cccd"]},
                                               {0: "Giấy xác nhận thử nghiệm", 1: "Giấy xác nhận thử nghiệm"})
    names = [i["documentName"] for i in items]
    assert names == ["Giấy xác nhận thử nghiệm", "Giấy xác nhận thử nghiệm 2", "Căn cước công dân"]
    assert {i["componentIndex"] for i in items} == {7}
