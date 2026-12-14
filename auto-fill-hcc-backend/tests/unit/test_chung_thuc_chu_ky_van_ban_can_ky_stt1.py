"""Chứng thực chữ ký: STT1 là văn bản người yêu cầu ký (LLM đánh dấu vanBanCanKy), không phải giấy do cơ
quan cấp nộp kèm (Giấy chứng nhận quyền sử dụng đất) dù tệp đó tải lên trước."""

from app.pipelines.chung_thuc_chu_ky.attach import planner
from app.process.schemas import FileItem

TEXTS = [
    "───── Trang 1/2 ─────\nGIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT\n───── Trang 2/2 ─────\nSơ đồ thửa đất",
    "───── Trang 1/1 ─────\nGIẤY ĐỀ NGHỊ VAY VỐN Kính gửi Ủy ban nhân dân xã",
]


def _row(file_index, page_to, detected, can_ky):
    row = {"fileIndex": file_index, "pageFrom": 1, "pageTo": page_to, "detectedType": detected,
           "documentName": detected, "logicalKey": "", "continuesFrom": None, "signerName": "",
           "signerIdentityNumber": "", "relatedIdentityNumbers": [], "identityHolders": []}
    if can_ky is not None:
        row["vanBanCanKy"] = can_ky
    return row


async def _plan(monkeypatch, flags):
    async def fake_ocr(files):
        return [{"name": f["name"], "text": TEXTS[i]} for i, f in enumerate(files)]

    async def fake_preserve(_documents):
        return [_row(0, 2, "Giấy chứng nhận quyền sử dụng đất", flags[0]),
                _row(1, 1, "Giấy đề nghị vay vốn", flags[1])]

    monkeypatch.setattr(planner.ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(planner, "_classify_source_files_with_llm", fake_preserve)
    monkeypatch.setattr(planner, "_pdf_page_count", lambda file: 2 if file["name"] == "a.pdf" else 1)
    files = [FileItem(name=name, type="application/pdf", dataUrl="data:application/pdf;base64,AA==", role="doc")
             for name in ("a.pdf", "b.pdf")]
    result = await planner.plan(files, {})
    return [(item["fileIndex"], item["target"], item["componentIndex"]) for item in result["attachments"]]


async def test_van_ban_can_ky_vao_stt1_du_tai_len_sau(monkeypatch):
    assert await _plan(monkeypatch, (False, True)) == [(1, "existing", 1), (0, "new", None)]


async def test_llm_khong_tra_co_thi_giu_thu_tu_tep(monkeypatch):
    assert await _plan(monkeypatch, (None, None)) == [(0, "existing", 1), (1, "new", None)]
