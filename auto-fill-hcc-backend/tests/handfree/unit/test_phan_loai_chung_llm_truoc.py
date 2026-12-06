"""Thủ tục chưa có bộ phân loại riêng: LLM chọn ô theo tên ô checklist cho mọi tệp có chữ; bộ từ khoá và dòng công
dân chọn chỉ là dự phòng khi LLM không trả được ô."""
import json

import pytest

from app.channels.handfree.procedure_registry import get_procedure
from app.upload_session import classify, llm_classifier

PROCEDURE = "khai-sinh-dang-ky"


@pytest.fixture
def run(monkeypatch):
    def setup(texts: list[str], answers: dict[str, str]):
        async def fake_ocr(files, **_kwargs):
            return [{"name": f["name"], "text": t} for f, t in zip(files, texts)]

        async def fake_chat(messages, **_kwargs):
            text = json.loads(messages[1]["content"])["ocrText"]
            return json.dumps({"doc_key": next(v for k, v in answers.items() if k in text)})

        monkeypatch.setattr(classify.ocr, "ocr_per_file", fake_ocr)
        monkeypatch.setattr(llm_classifier.client, "chat", fake_chat)

        async def go(hint=None):
            files = [{"name": f"f{i}.jpg", "type": "image/jpeg"} for i in range(len(texts))]
            return await classify.classify_files(files, get_procedure(PROCEDURE)["requiredDocs"], [],
                                                 hint_doc_key=hint, procedure_key=PROCEDURE)
        return go
    return setup


async def test_llm_thang_tu_khoa(run):
    go = run(["GIẤY CHỨNG SINH số 12"], {"CHỨNG SINH": "khac"})
    out = await go()
    assert out[0]["doc_key"] == "khac" and out[0]["note"] == "LLM theo tên ô checklist"


async def test_llm_thang_dong_cong_dan_chon(run):
    go = run(["GIẤY CHỨNG NHẬN KẾT HÔN"], {"KẾT HÔN": "ket_hon_cha_me"})
    out = await go(hint="chung_sinh")
    assert out[0]["doc_key"] == "ket_hon_cha_me"


async def test_llm_khong_tra_o_thi_tu_khoa_du_phong(run):
    go = run(["GIẤY CHỨNG SINH số 12"], {"CHỨNG SINH": "unknown"})
    out = await go()
    assert out[0]["doc_key"] == "chung_sinh"


async def test_cccd_mat_sau_llm_unknown_di_theo_mat_truoc(run):
    go = run(["CĂN CƯỚC CÔNG DÂN Họ và tên Giới tính: Nữ", "Đặc điểm nhận dạng IDVNM"],
             {"Giới tính": "cccd_me", "IDVNM": "unknown"})
    out = await go()
    assert [(o["doc_key"], o["side"]) for o in out] == [("cccd_me", "front"), ("cccd_me", "back")]
