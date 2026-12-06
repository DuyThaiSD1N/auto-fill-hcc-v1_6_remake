"""Checklist một ô: phân loại không OCR nên lượt đính kèm từng OCR cả tệp lúc cán bộ bấm. Tệp vừa lưu vào phiên được
đưa vào OCR nền (đúng đường dẫn đã lưu, không phải tệp tạm đã bị đổi tên); checklist nhiều ô thì phân loại đã OCR."""
import io
from unittest.mock import AsyncMock

import pytest
from fastapi import UploadFile

from app.channels.handfree.documents import router as handfree_router
from app.upload_session import store


def _uploads(*names):
    return [UploadFile(file=io.BytesIO(f"noi dung {n}".encode()), filename=n,
                       headers={"content-type": "image/jpeg"}) for n in names]


@pytest.fixture
def upload(monkeypatch, tmp_path):
    sent = []

    async def classify(payloads, required_docs, *_a, **_k):
        return [{"doc_key": required_docs[0]["key"], "side": None, "note": "ok"} for _ in payloads]

    monkeypatch.setattr(handfree_router.settings, "storage_dir", str(tmp_path))
    monkeypatch.setattr(handfree_router.classify, "classify_files", classify)
    monkeypatch.setattr(handfree_router.ocr, "ocr_in_background", lambda files: sent.append(files))
    monkeypatch.setattr(handfree_router, "broadcast", AsyncMock())
    monkeypatch.setattr(handfree_router.audit, "log_uploaded", AsyncMock())

    async def go(required_docs):
        sess = {"_id": "HS-OCR-NEN", "procedure_key": "test", "complete": False, "manual_complete_only": True,
                "required_docs": required_docs, "files": []}
        monkeypatch.setattr(store, "append_files_with_limit",
                            AsyncMock(side_effect=lambda _s, metas, _m: {**sess, "files": metas}))
        await handfree_router.upload_files(sess["_id"], _uploads("a.jpg", "b.pdf"), "", sess)
        return sent
    return go


async def test_mot_o_dua_tep_da_luu_vao_ocr_nen(upload):
    sent = await upload([{"key": "giay_to", "name": "Giấy tờ", "sides": 1}])

    assert len(sent) == 1 and [f["name"] for f in sent[0]] == ["a.jpg", "b.pdf"]
    for f in sent[0]:
        with open(f["path"], "rb") as fh:  # tệp đã lưu vào phiên, còn đọc được sau khi request kết thúc
            assert fh.read() == f"noi dung {f['name']}".encode()


async def test_nhieu_o_khong_ocr_nen_vi_phan_loai_da_ocr(upload):
    sent = await upload([{"key": "cccd", "name": "CCCD", "sides": 2}, {"key": "khac", "name": "Khác", "sides": 1}])

    assert sent == []
