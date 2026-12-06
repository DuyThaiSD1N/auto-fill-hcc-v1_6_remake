"""Gộp lời gọi LLM prompt LỚN trùng hệt đang chạy ở request khác (collection Mongo `llm_inflight`).

Cùng một hồ sơ gửi hai lần sát nhau (bấm lại, hai tab, handfree phân loại lại) → hai lượt gửi đúng một prompt hàng
trăm nghìn token, chiếm LLM gấp đôi đúng lúc nặng nhất. Lượt đến sau chờ lượt đang chạy rồi dùng chung câu trả lời.

- Chỉ prompt từ ``MIN_CHARS`` ký tự: lời gọi thường không thêm truy vấn Mongo nào.
- Chỉ gộp lời gọi CHẠY CHỒNG thời gian. Lời gọi bắt đầu sau khi lượt trước đã xong luôn gọi mới — planner hỏi lại
  với đúng đầu vào khi JSON hỏng phải nhận câu trả lời mới, không nhận lại câu hỏng.
- Khoá qua Mongo để bắt cả hai request rơi vào hai worker khác nhau. Mongo lỗi / lượt chủ lỗi / chờ quá lâu → tự gọi
  LLM như cũ.
"""
import asyncio
import hashlib
import json
import logging
import time
from datetime import datetime, timezone

from app.config import settings
from app.db.mongo import get_db
from app.monitor import recorder as mon

logger = logging.getLogger(__name__)

MIN_CHARS = 40_000
_POLL_S = 1.5
# Lượt chủ chạy tối đa: LB + chính + phụ, mỗi máy tới timeout 60 s (riêng vài bước 120 s) → quá mốc này coi lượt chủ
# đã chết, tự gọi.
_WAIT_S = 300
# Mongo chậm / chết không được giữ lời gọi LLM: mỗi truy vấn khoá tối đa 2 s rồi coi như lỗi (gọi như cũ).
_MONGO_S = 2


def _q(coro):
    return asyncio.wait_for(coro, _MONGO_S)


def key_of(messages: list[dict], temperature, max_tokens, enable_thinking) -> str | None:
    if sum(len(str(m.get("content") or "")) for m in messages) < MIN_CHARS:
        return None
    payload = json.dumps([settings.llm_model, messages, temperature, max_tokens, enable_thinking],
                         ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value


async def _claim(coll, key: str, started: datetime) -> bool | None:
    """True = mình gọi LLM; False = đang có lượt khác chạy, chờ; None = Mongo lỗi."""
    from pymongo.errors import DuplicateKeyError

    try:
        await _q(coll.insert_one({"_id": key, "at": started, "raw": None, "done_at": None}))
        return True
    except DuplicateKeyError:
        pass
    except Exception as e:  # noqa: BLE001
        logger.warning("llm_inflight lỗi (gọi như cũ): %s", e)
        return None
    try:
        doc = await _q(coll.find_one({"_id": key}))
        at = _aware((doc or {}).get("at"))
        if doc is None or doc.get("done_at") is not None or at is None \
                or (started - at).total_seconds() > _WAIT_S:
            # Lượt trước đã xong (hoặc chết): lượt này là lượt mới, tự gọi và giữ khoá cho lượt chồng sau.
            await _q(coll.replace_one({"_id": key}, {"at": started, "raw": None, "done_at": None}, upsert=True))
            return True
        return False
    except Exception as e:  # noqa: BLE001
        logger.warning("llm_inflight lỗi (gọi như cũ): %s", e)
        return None


_DROP_AFTER_S = 30
_bg_tasks: set[asyncio.Task] = set()


def _drop_later(coll, key: str, started: datetime) -> None:
    """Câu trả lời mang dữ liệu người dân: lượt chờ đọc trong vòng một nhịp hỏi (1,5 s) → xoá sau 30 s, TTL index
    (app/db/indexes.py) dọn nốt nếu tiến trình chết giữa chừng."""
    async def drop():
        await asyncio.sleep(_DROP_AFTER_S)
        try:
            await coll.delete_one({"_id": key, "at": started})
        except Exception:  # noqa: BLE001
            pass

    task = asyncio.create_task(drop())
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)


async def run(key: str | None, call):
    if key is None:
        return await call()
    try:
        coll = get_db().llm_inflight
    except Exception:  # noqa: BLE001 — chưa kết nối Mongo (script, test) → gọi như cũ
        return await call()
    started = _now()
    owner = await _claim(coll, key, started)
    if owner is None:
        return await call()
    if owner:
        try:
            raw = await call()
        except BaseException:
            try:
                await _q(coll.delete_one({"_id": key, "at": started}))
            except Exception:  # noqa: BLE001
                pass
            raise
        try:
            await _q(coll.update_one({"_id": key, "at": started}, {"$set": {"raw": raw, "done_at": _now()}}))
            _drop_later(coll, key, started)
        except Exception as e:  # noqa: BLE001
            logger.warning("llm_inflight lỗi ghi kết quả (bỏ qua): %s", e)
        return raw
    deadline = time.monotonic() + _WAIT_S
    with mon.span("llm.inflight_wait"):
        while time.monotonic() < deadline:
            await asyncio.sleep(_POLL_S)
            try:
                doc = await _q(coll.find_one({"_id": key}))
            except Exception:  # noqa: BLE001
                break
            if doc is None:
                break  # lượt chủ lỗi → tự gọi
            done_at = _aware(doc.get("done_at"))
            if done_at is not None:
                if doc.get("raw") is not None and done_at >= started:
                    mon.flag("llm_inflight_shared")
                    return doc["raw"]
                break
    return await call()
