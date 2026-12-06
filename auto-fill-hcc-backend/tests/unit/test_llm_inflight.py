import asyncio

import pytest

from app.services.llm import inflight


class _DupKey(Exception):
    pass


class _Coll:
    """Mongo giả đủ cho inflight: insert trùng _id ném DuplicateKeyError, lọc theo _id (+ at)."""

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


@pytest.fixture
def coll(monkeypatch):
    c = _Coll()

    class _Db:
        llm_inflight = c

    monkeypatch.setattr(inflight, "get_db", lambda: _Db())
    monkeypatch.setattr(inflight, "_POLL_S", 0.01)
    return c


def _big(text="x"):
    return [{"role": "user", "content": text * inflight.MIN_CHARS}]


def test_prompt_nho_khong_co_khoa():
    assert inflight.key_of([{"role": "user", "content": "ngắn"}], 0.1, 100, False) is None
    assert inflight.key_of(_big(), 0.1, 100, False) != inflight.key_of(_big(), 0.4, 100, False)


async def test_hai_luot_chong_thoi_gian_chi_goi_llm_mot_lan(coll):
    calls = []
    gate = asyncio.Event()

    async def call():
        calls.append(1)
        await gate.wait()
        return '{"ok": 1}'

    key = inflight.key_of(_big(), 0.1, 100, False)
    first = asyncio.create_task(inflight.run(key, call))
    await asyncio.sleep(0.02)
    second = asyncio.create_task(inflight.run(key, call))
    await asyncio.sleep(0.05)
    gate.set()
    assert await first == await second == '{"ok": 1}'
    assert len(calls) == 1


async def test_luot_den_sau_khi_da_xong_thi_goi_moi(coll):
    answers = iter(['{"hong"', '{"ok": 2}'])
    calls = []

    async def call():
        calls.append(1)
        return next(answers)

    key = inflight.key_of(_big(), 0.1, 100, False)
    assert await inflight.run(key, call) == '{"hong"'
    # Planner hỏi lại với đúng đầu vào khi JSON hỏng: phải nhận câu trả lời mới.
    assert await inflight.run(key, call) == '{"ok": 2}'
    assert len(calls) == 2


async def test_luot_chu_loi_thi_luot_cho_tu_goi(coll):
    gate = asyncio.Event()

    async def failing():
        await gate.wait()
        raise RuntimeError("LLM lỗi")

    async def ok():
        return "tu goi"

    key = inflight.key_of(_big(), 0.1, 100, False)
    first = asyncio.create_task(inflight.run(key, failing))
    await asyncio.sleep(0.02)
    second = asyncio.create_task(inflight.run(key, ok))
    await asyncio.sleep(0.03)
    gate.set()
    with pytest.raises(RuntimeError):
        await first
    assert await second == "tu goi"


async def test_mongo_loi_thi_goi_nhu_cu(monkeypatch):
    def broken():
        raise RuntimeError("chưa kết nối")

    monkeypatch.setattr(inflight, "get_db", broken)

    async def call():
        return "cu"

    assert await inflight.run(inflight.key_of(_big(), 0.1, 100, False), call) == "cu"


async def test_mongo_cham_khong_giu_loi_goi_llm(coll, monkeypatch):
    async def slow_insert(doc):
        await asyncio.sleep(5)

    monkeypatch.setattr(coll, "insert_one", slow_insert)
    monkeypatch.setattr(inflight, "_MONGO_S", 0.05)

    async def call():
        return "cu"

    assert await asyncio.wait_for(inflight.run(inflight.key_of(_big(), 0.1, 100, False), call), 1) == "cu"
