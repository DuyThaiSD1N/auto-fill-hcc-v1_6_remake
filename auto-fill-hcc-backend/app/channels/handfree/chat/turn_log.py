"""Nhật ký từng lượt của phiên handfree (Mongo `conversation_turns`).

`conversations.history` chỉ giữ chữ hiện trên khung chat để dựng lại sidebar (tối đa 200 dòng, bị
`replace_last` sửa tại chỗ, không có lệnh máy / ý định / thời gian). Nhật ký này giữ đủ diễn biến để
xem lại phiên: đầu vào, ý định, bước trước → sau, câu trả lời, lệnh gửi extension, thời gian xử lý,
cùng sự kiện chỉ phía extension thấy (`client`). Nội dung có dữ liệu người dân → chỉ archiver đọc
(gửi kho Spark rồi xoá, `app/archive/worker.py`); web quản trị / Monitor không trả collection này.
Ghi lỗi không được làm hỏng lượt chat.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from urllib.parse import urlsplit

from app.db.mongo import get_db

logger = logging.getLogger(__name__)

COLL = "conversation_turns"
ENDED_COLL = "conversations_ended"

MAX_CLIENT_EVENTS = 100
_DETAIL_CHARS = 2000


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _cut(value: object, limit: int) -> str:
    return str(value or "")[:limit]


def _page(page_context: dict | None) -> dict:
    # Chỉ khoá vô hướng ngắn (bước, loại form, tên thủ tục) — page_context có thể mang cả khối DOM.
    out: dict = {}
    for key, value in (page_context or {}).items():
        if len(out) >= 30:
            break
        if isinstance(value, bool) or isinstance(value, (int, float)):
            out[str(key)[:40]] = value
        elif isinstance(value, str) and value:
            out[str(key)[:40]] = value[:200]
    return out


def _url(url: str) -> str:
    parts = urlsplit(url or "")
    return f"{parts.netloc}{parts.path}"[:300] if parts.netloc else ""


def turn_doc(conv: dict, *, source: str, message: str, display: str, understood: str, intent,
             state_before: str, payload: dict, replace_last: bool, ms: int, url: str,
             page_context: dict | None) -> dict:
    machine = message.startswith("__")
    doc = {
        "conv_id": str(conv["_id"]),
        "at": _now(),
        "kind": "turn",
        "source": _cut(source, 20),
        "state_before": _cut(state_before, 60),
        "state_after": _cut(conv.get("state"), 60),
        "procedure": conv.get("procedure_key") or None,
        "ms": int(ms),
        "reply": {
            "md": _cut(payload.get("display_md"), 4000),
            "chips": [_cut(c.get("label"), 120) for c in payload.get("chips") or [] if isinstance(c, dict)][:20],
            "cards": [_cut(c.get("kind"), 60) for c in payload.get("cards") or [] if isinstance(c, dict)][:10],
            "actions": [_cut(a.get("type"), 60) for a in payload.get("actions") or [] if isinstance(a, dict)][:20],
        },
    }
    if replace_last:
        doc["reply"]["replace_last"] = True
    if machine:
        doc["command"] = _cut(message, 500)
    elif message:
        doc["text"] = _cut(message, 2000)
    if display:
        doc["label"] = _cut(display, 300)
    if understood and understood != message:
        doc["understood"] = _cut(understood, 2000)
    if intent is not None:
        doc["intent"] = {"kind": _cut(getattr(intent, "kind", ""), 40), "value": _cut(getattr(intent, "value", ""), 80)}
    if _url(url):
        doc["url"] = _url(url)
    page = _page(page_context)
    if page:
        doc["page"] = page
    return doc


def worth_keeping(doc: dict) -> bool:
    """Sự kiện nền của watcher (page_status…) mà bot im lặng, không đổi bước → không ghi: lặp hàng chục lần mỗi
    phiên, không thêm gì khi xem lại."""
    reply = doc.get("reply") or {}
    silent = not (reply.get("md") or reply.get("chips") or reply.get("cards") or reply.get("actions"))
    return not (str(doc.get("command") or "").startswith("__event:") and silent
                and doc.get("state_before") == doc.get("state_after"))


async def record_turn(conv: dict, **kwargs) -> None:
    try:
        doc = turn_doc(conv, **kwargs)
        if worth_keeping(doc):
            await get_db()[COLL].insert_one(doc)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[turn_log] ghi lượt %s lỗi: %s", conv.get("_id"), exc)


def client_docs(conv_id: str, events: list) -> list[dict]:
    now = _now()
    out = []
    for item in events[:MAX_CLIENT_EVENTS]:
        if not isinstance(item, dict) or not item.get("type"):
            continue
        at = now
        t = item.get("t")
        if isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0:
            try:
                at = datetime.fromtimestamp(t / 1000, tz=timezone.utc)
            except (OverflowError, OSError, ValueError):
                at = now
        # Giờ máy quầy lệch quá xa thì dùng giờ nhận — tránh lượt nhảy lung tung trên dòng thời gian.
        if abs((at - now).total_seconds()) > 6 * 3600:
            at = now
        detail = item.get("detail")
        if detail is not None and not isinstance(detail, str):
            detail = json.dumps(detail, ensure_ascii=False, default=str)
        doc = {"conv_id": conv_id, "at": at, "received_at": now, "kind": "client", "type": _cut(item["type"], 40)}
        if detail:
            doc["detail"] = _cut(detail, _DETAIL_CHARS)
        out.append(doc)
    return out


async def record_client_events(conv_id: str, events: list) -> int:
    docs = client_docs(conv_id, events)
    if docs:
        await get_db()[COLL].insert_many(docs)
    return len(docs)


async def end_conversation(conv: dict, reason: str) -> None:
    """Kết thúc phiên: chuyển sang `conversations_ended` để archiver gửi kho (kèm nhật ký lượt) rồi xoá.

    Phiên rời `conversations` ngay nên mọi API đọc phiên trả 404 như trước — sidebar không dựng lại được.
    """
    db = get_db()
    ended = {**conv, "ended_at": _now(), "end_reason": _cut(reason, 40)}
    await db[ENDED_COLL].replace_one({"_id": conv["_id"]}, ended, upsert=True)


async def discard(conv_id: str) -> None:
    await get_db()[COLL].delete_many({"conv_id": conv_id})
