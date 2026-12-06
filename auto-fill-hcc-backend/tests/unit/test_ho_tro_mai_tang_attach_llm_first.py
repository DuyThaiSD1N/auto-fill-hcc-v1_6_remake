"""Đính kèm mai táng bảo trợ xã hội (ho-tro-mai-tang, ho-tro-mai-tang-1116910): LLM quyết định loại giấy, luật dò chữ chỉ
dự phòng khi LLM không trả lời cho file đó — không bao giờ đè LLM."""
from app.pipelines.ho_tro_mai_tang.attach.dinh_kem_khong_tach.planner import build_plan_items


def _plan(texts, llm_slots):
    files = [{"name": f"f{i}.pdf"} for i in range(len(texts))]
    ocr = [{"name": f"f{i}.pdf", "text": t} for i, t in enumerate(texts)]
    return build_plan_items(files, ocr, llm_slots)


def test_quyet_dinh_co_dong_so_can_cuoc_van_dinh_theo_llm():
    items, _ = _plan(["QUYẾT ĐỊNH về việc dừng hưởng chế độ. Ông A, Căn cước công dân số 0000"],
                     {0: "quyet_dinh_thoi_huong"})
    assert [i["detectedType"] for i in items] == ["Quyết định thôi hưởng trợ cấp"]


def test_trich_luc_khai_tu_co_mau_so_04_vao_dong_chung_tu_theo_llm():
    items, _ = _plan(["Mẫu số 04 TRÍCH LỤC KHAI TỬ (Bản sao)"], {0: "giay_chung_tu"})
    assert [i["detectedType"] for i in items] == ["Giấy chứng tử, trích lục khai tử"]


def test_llm_noi_giay_khac_thi_dinh_chung_o_to_khai_khong_canh_bao():
    items, warnings = _plan(["CĂN CƯỚC CÔNG DÂN"], {0: ""})
    # LLM không trả tiêu đề → tên tệp bỏ đuôi; mọi tệp cùng một dòng nên không cảnh báo.
    assert [(i["slotKey"], i["documentName"], i["detectedType"]) for i in items] == [
        ("to_khai_mai_tang", "f0", "other")
    ]
    assert warnings == []


def test_giay_ngoai_3_loai_lay_tieu_de_llm():
    files = [{"name": "scan_0001_trang_5-6.pdf"}]
    items, _ = build_plan_items(files, [{"name": "scan_0001_trang_5-6.pdf", "text": "GIẤY ỦY QUYỀN"}],
                                {0: ""}, {0: "Giấy ủy quyền"})
    assert items[0]["documentName"] == "Giấy ủy quyền" and items[0]["slotIndex"] == 0


def test_giay_la_va_cccd_deu_co_item_o_to_khai():
    items, warnings = _plan(["GIẤY XÁC NHẬN", "CĂN CƯỚC CÔNG DÂN Số 001000000001", "Văn bản không rõ"],
                            {0: "", 1: ""})
    assert [(i["fileIndex"], i["slotIndex"], i["target"]) for i in items] == [
        (0, 0, "fixed-slot"), (1, 0, "fixed-slot"), (2, 0, "fixed-slot")
    ]
    assert warnings == []


def test_llm_khong_tra_loi_thi_moi_dung_luat_du_phong():
    items, _ = _plan(["TRÍCH LỤC KHAI TỬ"], {})
    assert [i["detectedType"] for i in items] == ["Giấy chứng tử, trích lục khai tử"]


def test_cong_chi_con_dong_to_khai_moi_tep_dinh_dong_do_giu_ten_theo_loai():
    items, warnings = _plan(["TỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ MAI TÁNG", "TRÍCH LỤC KHAI TỬ", "QUYẾT ĐỊNH thôi hưởng"],
                            {0: "to_khai_mai_tang", 1: "giay_chung_tu", 2: "quyet_dinh_thoi_huong"})
    assert {(i["slotKey"], i["slotIndex"], i["componentName"], i["target"]) for i in items} == {
        ("to_khai_mai_tang", 0, "Tờ khai đề nghị hỗ trợ chi phí mai táng (Mẫu số 04)", "fixed-slot")}
    assert [i["documentName"] for i in items] == [
        "Tờ khai đề nghị hỗ trợ chi phí mai táng", "Giấy chứng tử, trích lục khai tử", "Quyết định thôi hưởng trợ cấp"]
    assert warnings == []
