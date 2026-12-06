"""Phân loại chỉ OCR trang đầu của PDF dài, phần còn lại OCR nền vào cache; lượt điền đến sau chờ nền thay vì
OCR lại cả tệp — kể cả khi hai lượt ở hai tiến trình khác nhau (dấu nằm ở Mongo)."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.services import ocr, ocr_cache, ocr_inflight, ocr_tiengnoi


class _Cursor:
    def __init__(self, docs):
        self._docs = docs

    async def to_list(self, length=None):
        return self._docs


class _Coll:
    def __init__(self):
        self.docs = {}

    def _match(self, flt):
        doc = self.docs.get(flt["_id"])
        if doc is None or any(doc.get(k) != v for k, v in flt.items() if k != "_id"):
            return None
        return doc

    async def insert_one(self, doc):
        from pymongo.errors import DuplicateKeyError
        if doc["_id"] in self.docs:
            raise DuplicateKeyError("dup")
        self.docs[doc["_id"]] = dict(doc)

    async def find_one(self, flt):
        doc = self._match(flt)
        return dict(doc) if doc else None

    async def replace_one(self, flt, doc, upsert=False):
        self.docs[flt["_id"]] = {"_id": flt["_id"], **doc}

    async def update_one(self, flt, update):
        doc = self._match(flt)
        if doc:
            doc.update(update["$set"])

    async def delete_one(self, flt):
        if self._match(flt):
            del self.docs[flt["_id"]]

    def find(self, flt, _proj=None):
        return _Cursor([dict(d) for k, d in self.docs.items() if k in flt["_id"]["$in"]])


@pytest.fixture
def env(monkeypatch):
    coll = _Coll()
    cache: dict[str, dict] = {}
    calls = {"range": [], "full": []}
    gate = {"rest": asyncio.Event()}
    gate["rest"].set()

    class _Db:
        ocr_inflight = coll

    monkeypatch.setattr(ocr.settings, "ocr_cache_enabled", True)
    monkeypatch.setattr(ocr_inflight, "get_db", lambda: _Db())
    monkeypatch.setattr(ocr_inflight, "_POLL_S", 0.01)
    monkeypatch.setattr(ocr, "_cache_key", lambda item: "k:" + item["name"])

    async def get_many(keys):
        return {k: dict(cache[k]) for k in keys if k in cache}

    async def put_many(items):
        for key, text, provider, max_tokens in items:
            cache[key] = {"text": text, "provider": provider, "max_tokens": max_tokens}

    monkeypatch.setattr(ocr_cache, "get_many", get_many)
    monkeypatch.setattr(ocr_cache, "put_many", put_many)
    monkeypatch.setattr(ocr_cache, "put_many_bg", lambda items: None)
    monkeypatch.setattr(ocr_tiengnoi, "pdf_page_count", lambda f: f["pages"])

    async def page_range(f, first, last, _max_tokens):
        calls["range"].append((f["name"], first, last))
        if first > 0:
            await gate["rest"].wait()
        bad = f.get("bad_pages") or set()
        return [{"ok": i not in bad, "text": f"chu trang {i + 1}"} for i in range(first, last + 1)]

    async def full(files, *, classify):
        calls["full"].append([f["name"] for f in files])
        return [{"name": f["name"], "type": f.get("type"), "text": f"ca tep {f['name']}", "provider": "tiengnoi"}
                for f in files]

    monkeypatch.setattr(ocr_tiengnoi, "ocr_page_range", page_range)
    monkeypatch.setattr(ocr, "_run_uncached", full)
    return {"coll": coll, "cache": cache, "calls": calls, "gate": gate}


async def _drain():
    await asyncio.gather(*list(ocr._bg_tasks))


def _pdf(name, pages, **extra):
    return {"name": name, "type": "application/pdf", "pages": pages, **extra}


async def test_pdf_dai_chi_ocr_3_trang_dau_roi_nen_ghi_ca_tep_vao_cache(env):
    out = await ocr.ocr_per_file([_pdf("a", 10)], head_pages=3)

    text = out[0]["text"]
    assert "Trang 1/10" in text and "Trang 3/10" in text and "Trang 4/10" not in text
    assert env["calls"]["full"] == []
    await _drain()
    assert env["calls"]["range"] == [("a", 0, 2), ("a", 3, 9)]  # nền không đọc lại 3 trang đầu
    cached = env["cache"]["k:a"]["text"]
    assert "chu trang 1" in cached and "Trang 10/10" in cached and "chu trang 10" in cached
    assert env["coll"].docs == {}  # xong thì xoá dấu


async def test_tep_ngan_va_anh_ocr_ca_tep_nhu_cu(env):
    out = await ocr.ocr_per_file([_pdf("ngan", 3), {"name": "anh", "type": "image/jpeg", "pages": 1}],
                                 head_pages=3)

    assert [o["text"] for o in out] == ["ca tep ngan", "ca tep anh"]
    assert env["calls"]["range"] == []


async def test_luot_dien_den_khi_nen_chua_xong_cho_cache_khong_ocr_lai(env):
    env["gate"]["rest"].clear()
    await ocr.ocr_per_file([_pdf("a", 10)], head_pages=3)

    fill = asyncio.create_task(ocr.ocr_per_file([_pdf("a", 10)]))
    await asyncio.sleep(0.05)
    assert not fill.done()  # đang chờ nền
    env["gate"]["rest"].set()
    out = await fill

    assert "chu trang 10" in out[0]["text"]
    assert env["calls"]["full"] == []
    await _drain()


async def test_dau_ngung_nhip_thi_luot_dien_tu_ocr(env):
    old = datetime.now(timezone.utc) - timedelta(seconds=ocr_inflight._STALE_S + 5)
    env["coll"].docs["k:a"] = {"_id": "k:a", "at": old, "beat": old}

    out = await ocr.ocr_per_file([_pdf("a", 10)])

    assert out[0]["text"] == "ca tep a"
    assert env["calls"]["full"] == [["a"]]


async def test_nen_thieu_trang_khong_ghi_cache_va_luot_dien_tu_ocr(env):
    await ocr.ocr_per_file([_pdf("a", 10, bad_pages={7})], head_pages=3)
    await _drain()

    assert "k:a" not in env["cache"] and env["coll"].docs == {}
    out = await ocr.ocr_per_file([_pdf("a", 10)])
    assert out[0]["text"] == "ca tep a"


async def test_mongo_loi_van_tra_trang_dau_va_khong_chay_nen(env, monkeypatch):
    def broken():
        raise RuntimeError("chưa kết nối")

    monkeypatch.setattr(ocr_inflight, "get_db", broken)
    out = await ocr.ocr_per_file([_pdf("a", 10)], head_pages=3)

    assert "Trang 1/10" in out[0]["text"]
    assert not ocr._bg_tasks and env["calls"]["range"] == [("a", 0, 2)]
    fill = await ocr.ocr_per_file([_pdf("a", 10)])
    assert fill[0]["text"] == "ca tep a"


async def test_ocr_page_range_cat_dung_khoang_trang_cua_pdf(monkeypatch):
    import base64

    import fitz

    doc = fitz.open()
    for i in range(12):
        doc.new_page().insert_text((72, 72), f"page {i + 1}")
    raw = doc.tobytes()
    doc.close()
    sent = []

    async def post_groups(decoded, groups, _max_tokens, *, include_tokens, pages):
        out = []
        for (_name, data, _mime), count in zip(decoded, pages):
            part = fitz.open(stream=data, filetype="pdf")
            texts = [part[i].get_text().strip() for i in range(part.page_count)]
            part.close()
            sent.append(texts)
            out.append({"pages": [{"ok": True, "text": t} for t in texts]})
        return out

    monkeypatch.setattr(ocr_tiengnoi, "_post_groups", post_groups)
    f = {"name": "a.pdf", "type": "application/pdf",
         "dataUrl": "data:application/pdf;base64," + base64.b64encode(raw).decode()}

    assert ocr_tiengnoi.pdf_page_count(f) == 12
    head = await ocr_tiengnoi.ocr_page_range(f, 0, 2, None)
    rest = await ocr_tiengnoi.ocr_page_range(f, 3, 11, None)

    assert [p["text"] for p in head] == ["page 1", "page 2", "page 3"]
    assert [p["text"] for p in rest] == [f"page {i}" for i in range(4, 13)]
    assert len(sent) > 2  # khoảng dài vẫn cắt phần gửi song song
    joined = ocr_tiengnoi.join_pages(head + rest, 12)
    assert joined.count("Trang ") == 12 and "Trang 12/12 ─────\npage 12" in joined


async def test_nhan_tep_ocr_nen_ca_tep_luot_sau_trung_cache(env):
    ocr.ocr_in_background([_pdf("a", 10), {"name": "anh", "type": "image/jpeg", "pages": 1}])
    await _drain()

    assert env["calls"]["full"] == [["a", "anh"]]
    assert env["coll"].docs == {}
    out = await ocr.ocr_per_file([_pdf("a", 10)])
    assert out[0]["text"] == "ca tep a" and len(env["calls"]["full"]) == 1


async def test_luot_dinh_kem_den_khi_ocr_nen_dang_chay_thi_cho_khong_ocr_lai(env, monkeypatch):
    gate = asyncio.Event()
    calls = []

    async def slow_full(files, *, classify):
        calls.append([f["name"] for f in files])
        await gate.wait()
        return [{"name": f["name"], "text": f"ca tep {f['name']}", "provider": "tiengnoi"} for f in files]

    monkeypatch.setattr(ocr, "_run_uncached", slow_full)
    ocr.ocr_in_background([_pdf("a", 10)])
    await asyncio.sleep(0.02)
    attach = asyncio.create_task(ocr.ocr_per_file([_pdf("a", 10)]))
    await asyncio.sleep(0.05)
    assert not attach.done()  # đang chờ nền
    gate.set()
    out = await attach

    assert out[0]["text"] == "ca tep a" and calls == [["a"]]
    await _drain()


async def test_tep_da_co_cache_hoac_ocr_nen_loi_thi_khong_ghi_va_khong_giu_dau(env, monkeypatch):
    env["cache"]["k:co"] = {"text": "da co", "provider": "tiengnoi",
                            "max_tokens": ocr.settings.ocr_tiengnoi_fill_max_tokens}

    async def broken(files, *, classify):
        return [{"name": f["name"], "text": "", "error": "OCR lỗi"} for f in files]

    monkeypatch.setattr(ocr, "_run_uncached", broken)
    ocr.ocr_in_background([_pdf("co", 1), _pdf("loi", 1)])
    await _drain()

    assert "k:loi" not in env["cache"] and env["coll"].docs == {}
