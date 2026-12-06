"""Họ thủ tục hội / người có công / nội quy lao động (gốc ``chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh``) — chế độ không
tách: LLM trả other thì giữ other (rule OCR không đè), giấy chưa rõ loại mang tiêu đề LLM đọc trên giấy, đã làm sạch."""

import asyncio
import base64
import json

import fitz

from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach import planner as hoi_planner
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach.planner import ten_giay_la
from app.process.schemas import FileItem


def _pdf(name: str) -> FileItem:
    doc = fitz.open()
    doc.new_page()
    data = base64.b64encode(doc.tobytes()).decode()
    doc.close()
    return FileItem(name=name, type="application/pdf", role="doc", dataUrl=f"data:application/pdf;base64,{data}")


def _plan(monkeypatch, answer: list[dict]):
    async def fake_ocr(files):
        # Chữ OCR mang tiêu đề "ĐỀ ÁN" — rule dò chữ sẽ nhận là Đề án nếu được chạy.
        return [{"name": f["name"], "text": "ĐỀ ÁN thử nghiệm\nPHẦN I. Nội dung"} for f in files]

    async def fake_chat(messages, **_kwargs):
        return json.dumps({"documents": answer})

    monkeypatch.setattr("app.services.ocr.ocr_per_file", fake_ocr)
    monkeypatch.setattr("app.services.llm.client.chat", fake_chat)
    return asyncio.run(hoi_planner.plan([_pdf("scan_0001.pdf"), _pdf("scan_0002.pdf")], {}))


def test_llm_tra_other_giu_other_mang_tieu_de_llm(monkeypatch):
    out = _plan(monkeypatch, [
        {"index": 0, "docTypes": ["other"], "tenGiay": "Giấy xác nhận thử nghiệm"},
        {"index": 1, "docTypes": ["other"], "tenGiay": "Giấy xác nhận thử nghiệm"},
    ])
    items = sorted(out["attachments"], key=lambda a: a["fileIndex"])
    assert [a["detectedType"] for a in items] == ["other", "other"], "rule dò chữ không được đè LLM"
    assert [a["componentIndex"] for a in items] == [2, 2]
    assert [a["documentName"] for a in items] == ["Giấy xác nhận thử nghiệm", "Giấy xác nhận thử nghiệm 2"]


def test_llm_sot_tep_thi_rule_du_phong(monkeypatch):
    out = _plan(monkeypatch, [{"index": 0, "docTypes": ["other"], "tenGiay": ""}])
    by_file = {a["fileIndex"]: a for a in out["attachments"]}
    assert by_file[0]["detectedType"] == "other"
    assert by_file[1]["detectedType"] == "de_an" and by_file[1]["componentIndex"] == 3


def test_ten_giay_la_lam_sach():
    title = "Bản sao (công chứng) giấy xác nhận số 12/UB.ND có nội dung dài quá bốn lăm ký tự.pdf"
    name = ten_giay_la("scan_0001.pdf", title)
    assert len(name) <= 45 and not any(c in name for c in "()[]/.")
    assert ten_giay_la("Giay xac nhan.pdf", "") == "Giay xac nhan"
    assert ten_giay_la("", "") == "Giấy tờ kèm theo"
