import pytest

from app.config import settings
from app.monitor import recorder as mon
from app.services import ocr, ocr_cache

DATA_URL = "data:image/png;base64,QUJDREVG"
DATA_URL_2 = "data:image/png;base64,WFlaWFla"


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    token = mon._current.set(None)
    monkeypatch.setattr(settings, "ocr_cache_enabled", True)
    monkeypatch.setattr(ocr_cache, "put_many_bg", lambda items: None)

    async def no_cache(keys):
        return {}

    monkeypatch.setattr(ocr_cache, "get_many", no_cache)
    yield
    mon._current.reset(token)


async def test_tep_trung_trong_mot_luot_chi_ocr_mot_lan(monkeypatch):
    sent = []

    async def fake_uncached(files, classify=False):
        sent.append([f["name"] for f in files])
        return [{"name": f["name"], "type": f.get("type"), "text": f"chữ {f['dataUrl'][-4:]}", "provider": "tiengnoi"}
                for f in files]

    monkeypatch.setattr(ocr, "_ocr_per_file_uncached", fake_uncached)
    rec = mon.start("attach", "autofill")
    out = await ocr.ocr_per_file([
        {"name": "a.pdf", "type": "image/png", "dataUrl": DATA_URL},
        {"name": "b.pdf", "type": "image/png", "dataUrl": DATA_URL_2},
        {"name": "a-lan-2.pdf", "type": "image/png", "dataUrl": DATA_URL},
    ])

    assert sent == [["a.pdf", "b.pdf"]]
    assert [o["name"] for o in out] == ["a.pdf", "b.pdf", "a-lan-2.pdf"]
    assert out[2]["text"] == out[0]["text"]
    assert [(f["cache"], f["reason"]) for f in rec.ocr_files] == [
        ("miss", "not_found"), ("miss", "not_found"), ("hit", "dup_in_request")]
    assert rec.summary()["n"]["ocr_miss"] == 2
