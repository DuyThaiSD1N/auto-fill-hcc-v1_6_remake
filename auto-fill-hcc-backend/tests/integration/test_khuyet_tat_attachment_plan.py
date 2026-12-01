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
                {"index": 3, "docType": "other", "title": "Căn cước công dân"},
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


def test_khuyet_tat_khai_co_tach_giay_to_ca_auto_fill_va_tro_ly():
    from app.channels.handfree.procedure_registry import PROCEDURES as TRO_LY
    from app.procedures.registry import get_procedure

    assert get_procedure("xac-dinh-muc-do-khuyet-tat")["supportsSplitDocuments"] is True
    tro_ly = {p["key"]: p for p in TRO_LY}
    assert tro_ly["xac-dinh-muc-do-khuyet-tat"]["supportsSplitDocuments"] is True
