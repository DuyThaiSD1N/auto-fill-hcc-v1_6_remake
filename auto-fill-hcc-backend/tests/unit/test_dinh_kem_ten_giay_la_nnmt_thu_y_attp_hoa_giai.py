"""Giấy chưa rõ loại mang tên theo tiêu đề LLM đọc trên giấy (tenGiay), cắt ≤45, không ngoặc/đuôi tệp; trùng tên
trong cùng dòng đánh số; LLM đã trả other thì keyword không đè."""
from app.pipelines.cap_gcn_attp_nong_lam_thuy_san.attach.dinh_kem_khong_tach import planner as attp
from app.pipelines.cap_lai_CCHN_thu_y.attach.dinh_kem_khong_tach import planner as cap_lai
from app.pipelines.gia_han_chung_chi_hanh_nghe_thu_y.attach.dinh_kem_khong_tach import planner as gia_han
from app.pipelines.hoa_giai_tranh_chap_dat_dai.attach.dinh_kem_khong_tach import planner as hoa_giai


def _files(*names):
    return [{"name": n, "type": "application/pdf"} for n in names]


def _ok(name):
    return len(name) <= 45 and not any(c in name for c in "()[]{}./")


def test_thu_y_ten_theo_tieu_de_llm_va_danh_so_trung_ten():
    titles = {1: "Giấy xác nhận (bản sao).pdf", 2: "Giấy xác nhận (bản sao)", 3: ""}
    for mod, don in ((cap_lai, "don_cap_lai"), (gia_han, "don_gia_han")):
        llm = {0: don, 1: "other", 2: "other", 3: "other"}
        items, _, _ = mod.build_plan_items(_files("a.pdf", "b.pdf", "c.pdf", "giay_khac.pdf"), [], llm, titles)
        by = {i["fileIndex"]: i["documentName"] for i in items}
        assert [by[1], by[2], by[3]] == ["Giấy xác nhận bản sao", "Giấy xác nhận bản sao 2", "giay_khac"]
        assert all(_ok(name) for name in by.values())


def test_thu_y_llm_tra_other_thi_keyword_khong_de():
    ocr = [{"name": "b.pdf", "text": "CHỨNG CHỈ HÀNH NGHỀ THÚ Y số ..."}]
    items, _, _ = cap_lai.build_plan_items(_files("a.pdf", "b.pdf"), ocr, {0: "don_cap_lai", 1: "other"})
    assert {i["fileIndex"]: i["detectedType"] for i in items}[1] == "other"


def test_attp_giay_la_ten_theo_tieu_de_llm():
    files = _files("don.pdf", "x.pdf")
    ocr = [{"name": "don.pdf", "text": ""}, {"name": "x.pdf", "text": ""}]
    items, _, _ = attp.build_plan_items(files, ocr, {0: "don_de_nghi", 1: "other"}, {1: "Sơ yếu lý lịch"})
    other = next(i for i in items if i["fileIndex"] == 1)
    assert other["documentName"] == "Sơ yếu lý lịch" and other["componentName"] == items[0]["componentName"]


def test_hoa_giai_ten_theo_tieu_de_llm_khong_bo_sot():
    llm = {0: ["don_yeu_cau_hoa_giai"], 1: ["giay_to_su_dung_dat"], 2: ["giay_to_su_dung_dat"]}
    titles = {0: "Đơn đề nghị", 1: "Hợp đồng chuyển nhượng quyền sử dụng đất (bản sao)", 2: ""}
    items, _, _ = hoa_giai.build_plan_items(_files("don.pdf", "hd.pdf", "scan_2.pdf"), llm, {}, titles)
    names = [i["documentName"] for i in items]
    assert sorted(i["fileIndex"] for i in items) == [0, 1, 2]
    assert names[0] == "Đơn yêu cầu hòa giải tranh chấp đất đai"
    assert names[1].startswith("Hợp đồng chuyển nhượng") and names[2] == "scan 2"
    assert all(_ok(name) for name in names)
