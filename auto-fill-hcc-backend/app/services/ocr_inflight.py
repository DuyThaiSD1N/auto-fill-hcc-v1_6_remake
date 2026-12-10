"""Dấu "tệp này đang OCR nền" dùng chung giữa các tiến trình BE (collection Mongo `ocr_inflight`).

Phân loại tệp handfree chỉ OCR vài trang đầu rồi trả kết quả ngay; phần còn lại của tệp OCR ở nền để vào cache.
Lượt điền / đính kèm đến khi nền chưa xong (thường ở tiến trình khác) thấy dấu thì chờ cache thay vì OCR lại cả tệp.

- Khoá = khoá cache OCR (hash nội dung tệp) → ghép đúng tệp dù tên khác, không bao giờ ghép nhầm.
- Lượt nền ghi nhịp tim mỗi ``_BEAT_S``: tiến trình chết giữa chừng (deploy, restart) thì dấu ngừng nhịp, lượt chờ
  tự OCR sau ``_STALE_S`` thay vì chờ tới hạn.
- Mongo lỗi / chậm → coi như không có dấu (OCR như cũ), không giữ lượt nào.
"""
import asyncio
import logging
import time
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from app.db.mongo import get_db
from app.monitor import recorder as mon
from app.services import ocr_cache

logger = logging.getLogger(__name__)

_BEAT_S = 10
_STALE_S = 25
_POLL_S = 1.0
_MONGO_S = 2
# Lượt nền dài nhất: tệp trăm trang cắt phần gửi song song + một lần gửi lại phần lỗi, mỗi lần tới trần OCR.
_MAX_WAIT_S = 300


def _q(coro):
    return asyncio.wait_for(coro, _MONGO_S)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _alive(doc: dict, now: datetime) -> bool:
    beat = doc.get("beat")
    if beat is None:
        return False
    if beat.tzinfo is None:
        beat = beat.replace(tzinfo=timezone.utc)
    return (now - beat).total_seconds() <= _STALE_S


async def claim(key: str) -> datetime | None:
    """Giữ dấu cho ``key`` → mốc ``at`` của dấu (dùng khi nhịp / xoá); None = đang có lượt khác chạy hoặc Mongo lỗi."""
    from pymongo.errors import DuplicateKeyError

    at = _now()
    try:
        coll = get_db().ocr_inflight
        await _q(coll.insert_one({"_id": key, "at": at, "beat": at}))
        return at
    except DuplicateKeyError:
        pass
    except Exception as e:  # noqa: BLE001
        logger.warning("ocr_inflight lỗi (bỏ OCR nền): %s", e)
        return None
    try:
        doc = await _q(coll.find_one({"_id": key}))
        if doc is not None and _alive(doc, at):
            return None
        # Dấu của tiến trình đã chết: chiếm lại.
        await _q(coll.replace_one({"_id": key}, {"at": at, "beat": at}, upsert=True))
        return at
    except Exception as e:  # noqa: BLE001
        logger.warning("ocr_inflight lỗi (bỏ OCR nền): %s", e)
        return None


async def keep_alive(key: str, at: datetime) -> None:
    """Ghi nhịp tim tới khi bị huỷ."""
    coll = get_db().ocr_inflight
    while True:
        await asyncio.sleep(_BEAT_S)
        try:
            await _q(coll.update_one({"_id": key, "at": at}, {"$set": {"beat": _now()}}))
        except Exception as e:  # noqa: BLE001
            logger.warning("ocr_inflight nhịp tim lỗi: %s", e)


async def release(key: str, at: datetime) -> None:
    try:
        await _q(get_db().ocr_inflight.delete_one({"_id": key, "at": at}))
    except Exception as e:  # noqa: BLE001 — TTL index dọn nốt
        logger.warning("ocr_inflight xoá dấu lỗi: %s", e)


async def _alive_keys(keys: set[str]) -> set[str]:
    now = _now()
    cursor = get_db().ocr_inflight.find({"_id": {"$in": sorted(keys)}}, {"beat": 1})
    docs = await _q(cursor.to_list(length=None))
    return {d["_id"] for d in docs if _alive(d, now)}


async def wait_cached(keys: list[str], usable: Callable[[dict], bool]) -> dict[str, dict]:
    """Chờ các tệp đang OCR nền → {key: bản cache dùng được}. Tệp không có dấu, nền lỗi, ngừng nhịp hay quá
    ``_MAX_WAIT_S`` thì không có trong kết quả (người gọi tự OCR)."""
    keys = [k for k in dict.fromkeys(keys) if k]
    if not keys:
        return {}
    try:
        pending = await _alive_keys(set(keys))
    except Exception as e:  # noqa: BLE001
        logger.warning("ocr_inflight lỗi (OCR như cũ): %s", e)
        return {}
    if not pending:
        return {}
    got: dict[str, dict] = {}
    deadline = time.monotonic() + _MAX_WAIT_S
    with mon.span("ocr.wait_bg", files=len(pending)) as span:
        while pending and time.monotonic() < deadline:
            await asyncio.sleep(_POLL_S)
            try:
                # Đọc dấu TRƯỚC cache: lượt nền ghi cache rồi mới xoá dấu, nên dấu đã mất thì cache đọc sau chắc có.
                alive = await _alive_keys(pending)
            except Exception as e:  # noqa: BLE001
                logger.warning("ocr_inflight lỗi khi chờ (OCR như cũ): %s", e)
                alive = set()
            cached = await ocr_cache.get_many(sorted(pending))
            for key, value in cached.items():
                if usable(value):
                    got[key] = value
            pending = alive - set(got)
        span.attrs["got"] = len(got)
    if got:
        mon.flag("ocr_wait_bg")
    return got


# Lượt phân loại lúc nhận tệp đang OCR (cán bộ chờ "Đã nhận" mới quét tờ tiếp) — collection `ocr_classifying`.
# Máy OCR xếp hàng chung cho mọi request: OCR nền (phần còn lại của tệp, OCR cả tệp lúc nhận) gửi lúc đó làm lượt
# phân loại chậm theo → nền chờ hết lượt phân loại rồi mới gửi. Dấu tự hết hạn sau trần OCR + biên (tiến trình chết
# giữa chừng không giữ nền mãi); nền chờ tối đa _YIELD_MAX_S rồi vẫn chạy để lượt điền không chờ vô hạn.
_CLASSIFY_MAX_S = 150
_YIELD_MAX_S = 60


@asynccontextmanager
async def classifying():
    mark = uuid.uuid4().hex
    now = _now()
    coll = None
    try:
        coll = get_db().ocr_classifying
        await _q(coll.insert_one({"_id": mark, "at": now, "until": now + timedelta(seconds=_CLASSIFY_MAX_S)}))
    except Exception as e:  # noqa: BLE001 — không có dấu thì nền chạy như cũ
        logger.warning("ocr_classifying lỗi (nền không nhường): %s", e)
        coll = None
    try:
        yield
    finally:
        if coll is not None:
            try:
                await _q(coll.delete_one({"_id": mark}))
            except Exception as e:  # noqa: BLE001 — dấu tự hết hạn theo until
                logger.warning("ocr_classifying xoá dấu lỗi: %s", e)


async def yield_to_classify() -> None:
    """Chờ tới khi không còn lượt phân loại nào đang OCR (tối đa ``_YIELD_MAX_S``); Mongo lỗi → không chờ."""
    deadline = time.monotonic() + _YIELD_MAX_S
    started = time.monotonic()
    while True:
        try:
            busy = await _q(get_db().ocr_classifying.count_documents({"until": {"$gt": _now()}}, limit=1))
        except Exception as e:  # noqa: BLE001
            logger.warning("ocr_classifying lỗi (nền không nhường): %s", e)
            return
        if not busy or time.monotonic() >= deadline:
            break
        await asyncio.sleep(_POLL_S)
    waited = time.monotonic() - started
    if waited >= 1:
        logger.info("OCR nền nhường lượt phân loại %.0f s", waited)
