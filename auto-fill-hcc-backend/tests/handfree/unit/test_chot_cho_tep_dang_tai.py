"""Lệnh chốt giấy tờ đến khi tệp vừa chọn còn đang tải → chờ lượt tải ghi xong rồi mới khoá phiên, tệp đó không bị 409
và pipeline không chạy thiếu tệp. Dấu "đang tải" nằm trên document phiên để worker nhận lệnh chốt cũng thấy."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.channels.handfree.documents import router as documents_router
from app.channels.handfree.documents import service
from app.upload_session import store


@pytest.fixture
def phien(monkeypatch):
    """Phiên giả trong bộ nhớ thay Mongo: mark_upload / get / set_complete đọc ghi cùng một dict."""
    sess = {"_id": "HS-1", "files": [], "complete": False, "uploading": []}

    async def fake_mark(sid, token, started):
        if started:
            sess["uploading"].append({"id": token, "at": datetime.now(timezone.utc).replace(tzinfo=None)})
        else:
            sess["uploading"] = [u for u in sess["uploading"] if u["id"] != token]

    async def fake_get(sid):
        return sess

    async def fake_set_complete(sid, value):
        sess["complete"] = value
        return sess

    monkeypatch.setattr(store, "mark_upload", fake_mark)
    monkeypatch.setattr(store, "get", fake_get)
    monkeypatch.setattr(store, "set_complete", fake_set_complete)
    monkeypatch.setattr(store, "_UPLOAD_SETTLE_POLL_S", 0.01)
    monkeypatch.setattr(documents_router, "_session_slots", {})
    return sess


async def test_chot_cho_luot_tai_dang_chay_ghi_xong_roi_moi_khoa(monkeypatch, phien):
    nha = asyncio.Event()

    async def fake_upload(sid, files, doc_key, sess):
        await nha.wait()
        if phien["complete"]:
            raise HTTPException(status_code=409, detail="khoá")
        phien["files"].append({"fid": "f2"})
        return {"accepted": [{"fid": "f2"}]}

    monkeypatch.setattr(documents_router, "_upload_files", fake_upload)
    tai = asyncio.create_task(documents_router._upload_files_limited("HS-1", [], "", phien))
    await asyncio.sleep(0)
    assert len(phien["uploading"]) == 1
    chot = asyncio.create_task(service.complete_session("HS-1"))
    await asyncio.sleep(0.05)
    assert not phien["complete"], "còn lượt tải đang chạy thì chưa khoá phiên"
    nha.set()
    assert (await tai)["accepted"], "tệp đang tải không bị 409"
    await chot
    assert phien["complete"] and phien["files"] == [{"fid": "f2"}]
    assert phien["uploading"] == [], "xong lượt tải thì gỡ dấu"


async def test_dau_cu_cua_worker_chet_khong_giu_chot(phien):
    phien["uploading"] = [{"id": "x", "at": (datetime.now(timezone.utc) - timedelta(minutes=10)).replace(tzinfo=None)}]
    await asyncio.wait_for(service.complete_session("HS-1"), 1)
    assert phien["complete"]


async def test_tai_treo_qua_han_van_chot(phien):
    phien["uploading"] = [{"id": "x", "at": datetime.now(timezone.utc).replace(tzinfo=None)}]
    await asyncio.wait_for(store.wait_uploads_settled("HS-1", timeout_s=0.05), 1)


async def test_khong_co_luot_tai_thi_chot_ngay(phien):
    await asyncio.wait_for(service.complete_session("HS-1"), 1)
    assert phien["complete"]


async def test_phien_da_chot_bao_cach_gui_them():
    sess = {"complete": True, "experience": "handfree", "files": []}
    with pytest.raises(HTTPException) as err:
        await documents_router._upload_files("HS-1", [], "", sess)
    assert err.value.status_code == 409
    assert "Điều chỉnh giấy tờ" in err.value.detail
