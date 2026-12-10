"""OCR nền nhường máy OCR cho lượt phân loại lúc nhận tệp (dấu ở Mongo, dùng chung giữa các tiến trình BE)."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.services import ocr, ocr_cache, ocr_inflight, ocr_tiengnoi


class _Coll:
    def __init__(self, fail: bool = False):
        self.docs: dict[str, dict] = {}
        self.fail = fail

    async def insert_one(self, doc):
        if self.fail:
            raise RuntimeError("mongo")
        self.docs[doc["_id"]] = dict(doc)

    async def delete_one(self, flt):
        self.docs.pop(flt["_id"], None)

    async def count_documents(self, flt, limit=0):
        if self.fail:
            raise RuntimeError("mongo")
        floor = flt["until"]["$gt"]
        return sum(1 for d in self.docs.values() if d["until"] > floor)


@pytest.fixture
def coll(monkeypatch):
    c = _Coll()

    class _Db:
        ocr_classifying = c

    monkeypatch.setattr(ocr_inflight, "get_db", lambda: _Db())
    monkeypatch.setattr(ocr_inflight, "_POLL_S", 0.01)
    return c


async def test_khong_co_luot_phan_loai_thi_khong_cho(coll):
    await asyncio.wait_for(ocr_inflight.yield_to_classify(), 0.5)


async def test_nen_cho_toi_khi_luot_phan_loai_xong(coll):
    order: list[str] = []

    async def classify():
        async with ocr_inflight.classifying():
            await asyncio.sleep(0.1)
            order.append("phan_loai_xong")

    async def background():
        await asyncio.sleep(0.02)
        await ocr_inflight.yield_to_classify()
        order.append("nen_chay")

    await asyncio.gather(classify(), background())
    assert order == ["phan_loai_xong", "nen_chay"]
    assert coll.docs == {}


async def test_dau_het_han_thi_khong_cho(coll):
    past = datetime.now(timezone.utc) - timedelta(seconds=1)
    coll.docs["sot"] = {"_id": "sot", "at": past, "until": past}
    await asyncio.wait_for(ocr_inflight.yield_to_classify(), 0.5)


async def test_cho_toi_da_tran_roi_van_chay(coll, monkeypatch):
    monkeypatch.setattr(ocr_inflight, "_YIELD_MAX_S", 0.05)
    future = datetime.now(timezone.utc) + timedelta(seconds=60)
    coll.docs["dai"] = {"_id": "dai", "at": future, "until": future}
    await asyncio.wait_for(ocr_inflight.yield_to_classify(), 0.5)


async def test_mongo_loi_thi_phan_loai_van_chay_va_nen_khong_cho(coll):
    coll.fail = True
    ran = False
    async with ocr_inflight.classifying():
        ran = True
    assert ran
    await asyncio.wait_for(ocr_inflight.yield_to_classify(), 0.5)


async def test_luot_phan_loai_giu_dau_trong_luc_ocr(coll, monkeypatch):
    seen: list[int] = []
    monkeypatch.setattr(ocr.settings, "ocr_cache_enabled", True)
    monkeypatch.setattr(ocr, "_cache_key", lambda item: "k:" + item["name"])

    async def get_many(keys):
        return {}

    async def run_uncached(files, classify=False):
        seen.append(len(coll.docs))
        return [{"name": f["name"], "text": "noi dung", "provider": "tiengnoi"} for f in files]

    monkeypatch.setattr(ocr_cache, "get_many", get_many)
    monkeypatch.setattr(ocr_cache, "put_many_bg", lambda items: None)
    monkeypatch.setattr(ocr_tiengnoi, "pdf_page_count", lambda item: 1)
    monkeypatch.setattr(ocr, "_run_uncached", run_uncached)

    await ocr._ocr_per_file([{"name": "a.pdf"}], classify=True, head_pages=2)
    assert seen == [1]
    assert coll.docs == {}

    seen.clear()
    await ocr._ocr_per_file([{"name": "b.pdf"}], classify=False)
    assert seen == [0]


def test_nen_giu_tep_trong_ram_khi_tep_tam_bi_xoa(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr_tiengnoi.settings, "storage_dir", str(tmp_path))
    folder = tmp_path / "upload_sessions" / "phien"
    folder.mkdir(parents=True)
    staged = folder / "tam.pdf"
    staged.write_bytes(b"%PDF-1.4 noi dung")
    item = ocr._in_memory({"name": "a.pdf", "type": "application/pdf", "path": str(staged)})
    staged.unlink()
    name, raw, mime = ocr_tiengnoi._decode_data_url(item)
    assert (name, raw, mime) == ("a.pdf", b"%PDF-1.4 noi dung", "application/pdf")

    data_item = {"name": "b.pdf", "dataUrl": "data:application/pdf;base64,QQ=="}
    assert ocr._in_memory(data_item) is data_item
