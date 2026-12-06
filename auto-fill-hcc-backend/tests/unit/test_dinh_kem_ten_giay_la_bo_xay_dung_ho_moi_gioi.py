"""Họ planner môi giới BĐS / liên vận / diện tích nhà ở (Bộ Xây dựng): LLM trả other thì giữ other (rule tiêu đề chỉ
cho tệp LLM không trả gì), giấy chưa rõ loại mang tiêu đề LLM đọc trên giấy (``tenGiay`` / ``documentName``), tên ≤45
ký tự kể cả hậu tố số khi trùng."""

from app.pipelines.cap_giay_phep_lien_van_viet_lao_campuchia.attach.dinh_kem_khong_tach import planner as lien_van
from app.pipelines.cap_moi_chung_chi_hanh_nghe_moi_gioi_bat_dong_san.attach.dinh_kem_khong_tach import (
    planner as moi_gioi,
)
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.attach.dinh_kem_tach.planner import (
    _unique_name,
)
from app.pipelines.gia_han_luu_hanh_phuong_tien_lao.attach.dinh_kem_khong_tach import planner as gia_han
from app.pipelines.xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru.attach import planner as dien_tich

_FILES = [{"name": "scan_0001.pdf", "type": "application/pdf"}, {"name": "IMG_2034.jpg", "type": "image/jpeg"}]
# Chữ có tiêu đề CCCD: rule dò chữ sẽ nhận là CCCD nếu được chạy.
_CCCD_TEXT = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM CĂN CƯỚC CÔNG DÂN Số định danh cá nhân Họ, chữ đệm và tên"


def test_unique_name_trung_ten_dai_van_khong_qua_45_ky_tu():
    used: set[str] = set()
    base = "Giấy xác nhận thử nghiệm có nội dung dài gần chạm giới hạn"[:45]
    names = [_unique_name(base, used, "Giấy tờ kèm theo") for _ in range(3)]
    assert len(set(names)) == 3
    assert all(len(n) <= 45 for n in names), names
    assert names[1].endswith(" 2") and names[2].endswith(" 3")


def test_moi_gioi_llm_tra_other_giu_other_va_mang_tieu_de_llm():
    items, classified, _ = moi_gioi.build_plan_items(
        _FILES, {0: _CCCD_TEXT, 1: _CCCD_TEXT}, {0: ["other"], 1: ["other"]},
        {0: "Giấy xác nhận thử nghiệm", 1: "Giấy xác nhận thử nghiệm"})
    assert [i["detectedType"] for i in items] == ["other", "other"]
    assert {i["componentIndex"] for i in items} == {3}
    assert [i["documentName"] for i in items] == ["Giấy xác nhận thử nghiệm", "Giấy xác nhận thử nghiệm 2"]
    assert all(c["source"] == "llm" for c in classified)


def test_moi_gioi_llm_khong_tra_tep_thi_rule_tieu_de_du_phong():
    items, classified, _ = moi_gioi.build_plan_items(_FILES[:1], {0: _CCCD_TEXT}, {})
    assert items[0]["detectedType"] == "cccd" and classified[0]["source"] == "rule"


def test_moi_gioi_ten_tep_chung_chung_khong_muon_ten_don():
    items, _, _ = moi_gioi.build_plan_items(_FILES[:1], {0: "nội dung"}, {0: ["other"]}, {})
    assert items[0]["documentName"] != moi_gioi._ROWS[3]["documentName"]


def test_gia_han_giay_chua_ro_mang_tieu_de_llm():
    items, _, _ = gia_han.build_plan_items(_FILES, {0: ["other"], 1: ["other"]},
                                           {0: "Biên bản kiểm tra (thử nghiệm) số 1/2026", 1: ""})
    assert items[0]["documentName"] == "Biên bản kiểm tra thử nghiệm số 1 2026"
    assert items[1]["documentName"] == "IMG_2034"


def test_lien_van_giay_chua_ro_mang_tieu_de_cccd_ten_chuan():
    items, _, _ = lien_van.build_plan_items(_FILES, {0: ["other"], 1: ["cccd"]}, None,
                                            {0: "Giấy xác nhận thử nghiệm", 1: "Thẻ căn cước"})
    by = {i["fileIndex"]: i["documentName"] for i in items}
    assert by == {0: "Giấy xác nhận thử nghiệm", 1: "Căn cước công dân"}


def test_dien_tich_tat_tach_giay_chua_ro_mang_tieu_de_llm_khong_do_chu_de():
    files = [{"name": "scan_0001.pdf", "type": "application/pdf"}]
    segments = [{"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "type": "other",
                 "documentName": "Giấy xác nhận thử nghiệm"}]
    items, _, _ = dien_tich.build_plan_items(files, segments, {0: {"pageCount": 1}}, {0: {1: _CCCD_TEXT}},
                                             split=False)
    assert items[0]["detectedType"] == "other"
    assert items[0]["documentName"] == "Giấy xác nhận thử nghiệm"
