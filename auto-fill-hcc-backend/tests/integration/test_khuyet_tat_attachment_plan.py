import json

from app.pipelines.khuyet_tat.attach.dinh_kem_khong_tach import planner as khuyet_tat_attach
from app.process.schemas import FileItem
from app.services import ocr  # planner import ocr cục bộ trong plan()


def _file(name: str) -> FileItem:
    return FileItem(name=name, type="application/pdf", dataUrl="data:application/pdf;base64,AAA", role="doc")


async def test_khuyet_tat_attach_maps_three_fixed_slots_and_cccd_to_related_docs_slot(monkeypatch):
    async def fake_ocr_per_file(files):
        return [
            {"name": "don.pdf", "text": "ĐƠN ĐỀ NGHỊ XÁC ĐỊNH MỨC ĐỘ KHUYẾT TẬT VÀ CẤP GIẤY XÁC NHẬN KHUYẾT TẬT\nMẫu số 01"},
            {"name": "benh-an.pdf", "text": "TÓM TẮT BỆNH ÁN\nBệnh viện đa khoa\nChẩn đoán và điều trị"},
            {"name": "ket-luan.pdf", "text": "KẾT LUẬN CỦA HỘI ĐỒNG GIÁM ĐỊNH Y KHOA\nKhả năng tự phục vụ, suy giảm khả năng lao động"},
            {"name": "cccd.pdf", "text": "CĂN CƯỚC CÔNG DÂN\nSố: 001000000001"},
        ]

    async def fake_chat(messages, max_tokens, enable_thinking):
        return json.dumps({
            "documents": [
                {"index": 0, "docType": "disability_application_form", "title": "Đơn đề nghị xác định mức độ khuyết tật"},
                {"index": 1, "docType": "disability_related_docs", "title": "Tóm tắt bệnh án"},
                {"index": 2, "docType": "medical_assessment_conclusion", "title": "Kết luận giám định y khoa"},
                {"index": 3, "docType": "identity_card", "title": "Căn cước công dân"},
            ]
        }, ensure_ascii=False)

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr_per_file)
    monkeypatch.setattr(khuyet_tat_attach.client, "chat", fake_chat)

    res = await khuyet_tat_attach.plan(
        [_file("don.pdf"), _file("benh-an.pdf"), _file("ket-luan.pdf"), _file("cccd.pdf")],
        {},
        {"procedure": "xac-dinh-muc-do-khuyet-tat"},
    )

    items = res["attachments"]
    assert len(items) == 4
    by_file = {item["fileName"]: item for item in items}
    assert by_file["benh-an.pdf"]["target"] == "fixed-slot"
    assert by_file["benh-an.pdf"]["slotIndex"] == 0
    assert by_file["benh-an.pdf"]["slotKey"] == "disability_related_docs"
    assert by_file["ket-luan.pdf"]["slotIndex"] == 1
    assert by_file["ket-luan.pdf"]["slotKey"] == "medical_assessment_conclusion"
    assert by_file["don.pdf"]["slotIndex"] == 3
    assert by_file["don.pdf"]["slotKey"] == "disability_application_form"
    assert by_file["cccd.pdf"]["slotKey"] == "disability_related_docs"
    assert by_file["cccd.pdf"]["slotIndex"] == 0
    assert by_file["cccd.pdf"]["detectedType"] == "cccd"
    assert by_file["cccd.pdf"]["documentName"] == "Căn cước công dân"
    assert not any("cccd.pdf" in err for err in res["errors"])


async def test_khuyet_tat_attach_rule_fallback_when_llm_fails(monkeypatch):
    async def fake_ocr_per_file(files):
        return [
            {"name": "don.pdf", "text": "ĐƠN ĐỀ NGHỊ XÁC ĐỊNH, XÁC ĐỊNH LẠI MỨC ĐỘ KHUYẾT TẬT\nThông tư số 01/2019/TT-BLĐTBXH"},
            {"name": "ra-vien.pdf", "text": "GIẤY RA VIỆN\nBệnh viện\nChẩn đoán, điều trị"},
        ]

    async def fake_chat(messages, max_tokens, enable_thinking):
        raise RuntimeError("llm down")

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr_per_file)
    monkeypatch.setattr(khuyet_tat_attach.client, "chat", fake_chat)

    res = await khuyet_tat_attach.plan([_file("don.pdf"), _file("ra-vien.pdf")], {}, None)
    by_file = {item["fileName"]: item for item in res["attachments"]}

    assert by_file["don.pdf"]["slotIndex"] == 3
    assert by_file["ra-vien.pdf"]["slotIndex"] == 0
    assert any("attachment_agent" in err for err in res["errors"])


async def test_khuyet_tat_tach_giay_vao_dung_o(monkeypatch):
    """Bật "Tách giấy tờ" → PDF gộp (Đơn 2 trang + bệnh án + kết luận GĐYK) chia theo trang, mỗi giấy vào đúng ô,
    không sót trang; tắt tách đính nguyên tệp; LLM chia giấy lỗi quay về không tách."""
    from app.pipelines.khuyet_tat.attach import plan
    from tests.integration.test_an_toan_thuc_pham_attachment_plan import kiem_ba_ca_tach

    theo_giay = await kiem_ba_ca_tach(monkeypatch, plan, khuyet_tat_attach, {
        "A": "disability_application_form",
        "B": "disability_related_docs",
        "C": "medical_assessment_conclusion",
    })
    assert {m: (i["slotKey"], i["slotIndex"]) for m, i in theo_giay.items()} == {
        "A": ("disability_application_form", 3),
        "B": ("disability_related_docs", 0),
        "C": ("medical_assessment_conclusion", 1),
    }
    assert all(i["target"] == "fixed-slot" for i in theo_giay.values())
    # Đơn đã nhận ra giữ tên chuẩn của ô; giấy khác mang tên giấy của bước chia trang.
    assert theo_giay["A"]["documentName"] == "Đơn đề nghị xác định mức độ khuyết tật"
    assert theo_giay["B"]["documentName"] != theo_giay["C"]["documentName"]
    assert "Giấy tờ liên quan" not in theo_giay["B"]["documentName"]


def _muc(slot_key: str, pages: list[int]) -> dict:
    slot = khuyet_tat_attach._SLOT_BY_KEY[slot_key]
    return {"fileIndex": 0, "fileName": "ho so_0002 (1).pdf", "documentName": slot["documentName"],
            "componentName": slot["slotName"], "target": "fixed-slot", "needsAddComponent": False,
            "detectedType": slot["detectedType"], "slotKey": slot_key, "slotIndex": slot["slotIndex"],
            "slotName": slot["slotName"], "sourceSegments": [{"fileIndex": 0, "pageIndexes": pages}]}


def test_khuyet_tat_tach_moi_giay_mang_ten_rieng_req_3a66de465bf7():
    """req_3a66de465bf7: một PDF 25 trang = Đơn + 9 giấy y tế. Planner không tách gọi mọi giấy y tế là "Giấy tờ liên
    quan đến khuyết tật" → 9 tệp cắt cùng tên. Mỗi giấy phải mang tên của bước chia trang (viết thường kiểu câu, bỏ mục
    "B.", trùng tên đánh số), Đơn giữ tên chuẩn."""
    from app.pipelines.khuyet_tat.attach.dinh_kem_tach.planner import dat_ten_giay_da_cat

    giay = [
        ("ĐƠN ĐỀ NGHỊ XÁC ĐỊNH, XÁC ĐỊNH LẠI MỨC ĐỘ KHUYẾT TẬT", [1, 2, 3]),
        ("KẾT QUẢ XÉT NGHIỆM", [4, 5]), ("KẾT QUẢ XÉT NGHIỆM", [6, 7]), ("KẾT QUẢ XÉT NGHIỆM", [8, 9]),
        ("BỆNH ÁN UNG BƯỚU", [10, 11, 12, 13]), ("PHIẾU KẾT QUẢ CHỤP XQUANG", [14, 15]),
        ("PHIẾU KẾT QUẢ CHỤP XQUANG", [16, 17]), ("PHIẾU KẾT QUẢ NỘI SOI", [18, 19]),
        ("PHIẾU KẾT QUẢ CHỤP XQUANG", [20, 21, 22, 23, 24]), ("B. TỔNG KẾT BỆNH ÁN", [25]),
    ]
    result = {
        "attachments": [_muc("disability_application_form", [0, 1, 2])]
        + [_muc("disability_related_docs", [p - 1 for p in pages]) for _, pages in giay[1:]],
        "extracted": {"tachGiayTo": [{"fileName": "ho so_0002 (1).pdf", "name": name, "pages": pages}
                                     for name, pages in giay]},
    }
    names = [i["documentName"] for i in dat_ten_giay_da_cat(result)["attachments"]]
    assert names == [
        "Đơn đề nghị xác định mức độ khuyết tật",
        "Kết quả xét nghiệm", "Kết quả xét nghiệm 2", "Kết quả xét nghiệm 3",
        "Bệnh án ung bướu", "Phiếu kết quả chụp X-quang", "Phiếu kết quả chụp X-quang 2", "Phiếu kết quả nội soi",
        "Phiếu kết quả chụp X-quang 3", "Tổng kết bệnh án",
    ]
    # Ô không đổi: chỉ tên tệp cắt đổi.
    assert [i["slotIndex"] for i in result["attachments"]] == [3] + [0] * 9


def test_khuyet_tat_tach_giay_chua_ro_loai_va_cccd_cung_mang_ten_giay():
    """Giấy chưa rõ loại (planner gọi theo tên tệp cắt "…_trang_4.pdf") và hai CCCD cùng tên → tên giấy của bước chia
    trang, CCCD trùng đánh số theo thứ tự; LLM chép mã "blank_page" vào tên (chạy lại req_3a66de465bf7 từng ra 4 tệp
    "blank_page") và mục đính cả tệp (không cắt) giữ tên planner."""
    from app.pipelines.khuyet_tat.attach.dinh_kem_tach.planner import dat_ten_giay_da_cat

    la = _muc("disability_application_form", [3])
    la.update(documentName="bo_trang_4.pdf", detectedType="other")
    cccd = [_muc("disability_related_docs", [p]) for p in (4, 5)]
    for item in cccd:
        item.update(documentName="Căn cước công dân", detectedType="cccd")
    ma_loai = _muc("disability_related_docs", [6])
    ca_tep = {**_muc("disability_related_docs", [0]), "fileIndex": 1, "fileName": "anh.jpg"}
    ca_tep.pop("sourceSegments")
    result = {
        "attachments": [la, *cccd, ma_loai, ca_tep],
        "extracted": {"tachGiayTo": [
            {"fileName": "ho so_0002 (1).pdf", "name": "GIẤY CAM KẾT", "pages": [4]},
            {"fileName": "ho so_0002 (1).pdf", "name": "CĂN CƯỚC CÔNG DÂN", "pages": [5]},
            {"fileName": "ho so_0002 (1).pdf", "name": "CĂN CƯỚC CÔNG DÂN", "pages": [6]},
            {"fileName": "ho so_0002 (1).pdf", "name": "blank_page", "pages": [7]},
            {"fileName": "anh.jpg", "name": "ẢNH", "pages": "cả tệp"},
        ]},
    }
    names = [i["documentName"] for i in dat_ten_giay_da_cat(result)["attachments"]]
    assert names == ["Giấy cam kết", "Căn cước công dân", "Căn cước công dân 2", "Giấy tờ liên quan đến khuyết tật",
                     "Giấy tờ liên quan đến khuyết tật"]


def test_ten_giay_de_doc():
    from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import ten_giay_de_doc

    assert ten_giay_de_doc("B. TỔNG KẾT BỆNH ÁN") == "Tổng kết bệnh án"  # dấu chấm làm extension cắt tên còn "B"
    assert ten_giay_de_doc("II/ PHIẾU KHÁM BỆNH") == "Phiếu khám bệnh"
    assert ten_giay_de_doc("CĂN CƯỚC CÔNG DÂN") == "Căn cước công dân"
    assert ten_giay_de_doc("THẺ BHYT") == "Thẻ BHYT"
    assert ten_giay_de_doc("BẢN SAO CCCD") == "Bản sao CCCD"
    assert ten_giay_de_doc("PHIẾU KẾT QUẢ KỸ THUẬT X-QUANG") == "Phiếu kết quả kỹ thuật X-quang"
    assert ten_giay_de_doc("BIÊN BẢN GIÁM ĐỊNH SỐ 12/GĐYK") == "Biên bản giám định số 12 GĐYK"
    assert ten_giay_de_doc("Giấy ra viện") == "Giấy ra viện"  # LLM đã viết thường thì giữ
    assert ten_giay_de_doc("  ") == ""
    dai = ten_giay_de_doc("ĐƠN ĐỀ NGHỊ XÁC ĐỊNH, XÁC ĐỊNH LẠI MỨC ĐỘ KHUYẾT TẬT VÀ CẤP GIẤY XÁC NHẬN KHUYẾT TẬT")
    # Cổng BYT cắt / từ chối tên từ 50 ký tự tính cả ".pdf" → ≤45, cắt ở ranh giới chữ.
    assert len(dai) <= 45 and dai == "Đơn đề nghị xác định, xác định lại mức độ"


def test_khuyet_tat_khai_co_tach_giay_to_ca_auto_fill_va_tro_ly():
    from app.channels.handfree.procedure_registry import PROCEDURES as TRO_LY
    from app.procedures.registry import get_procedure

    assert get_procedure("xac-dinh-muc-do-khuyet-tat")["supportsSplitDocuments"] is True
    tro_ly = {p["key"]: p for p in TRO_LY}
    assert tro_ly["xac-dinh-muc-do-khuyet-tat"]["supportsSplitDocuments"] is True
