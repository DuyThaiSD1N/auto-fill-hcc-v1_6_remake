"""Nhật ký lượt của phiên handfree: ghi đủ diễn biến, kết thúc phiên thì chờ gửi kho chứ không xoá mất."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import mongomock
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.channels.handfree.chat.router as chat_router
from app.archive.config import archive_settings
from app.channels.handfree.chat import turn_log
from app.core.deps import require_auth
from app.core.errors import AppError, app_error_handler

USER = {"id": "u1", "username": "hccx", "name": "UBND X", "role": "commune"}


class _Coll:
    def __init__(self, coll):
        self._c = coll

    async def find_one(self, *a, **kw):
        return self._c.find_one(*a, **kw)

    async def insert_one(self, *a, **kw):
        return self._c.insert_one(*a, **kw)

    async def insert_many(self, *a, **kw):
        return self._c.insert_many(*a, **kw)

    async def replace_one(self, *a, **kw):
        return self._c.replace_one(*a, **kw)

    async def delete_one(self, *a, **kw):
        return self._c.delete_one(*a, **kw)

    async def delete_many(self, *a, **kw):
        return self._c.delete_many(*a, **kw)


class _Db:
    def __init__(self):
        self._raw = mongomock.MongoClient(tz_aware=True).db

    def __getitem__(self, name):
        return _Coll(self._raw[name])

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return _Coll(self._raw[name])


@pytest.fixture()
def db(monkeypatch):
    fake = _Db()
    monkeypatch.setattr(turn_log, "get_db", lambda: fake)
    monkeypatch.setattr("app.db.mongo.get_db", lambda: fake)
    monkeypatch.setattr(chat_router.store, "get_db", lambda: fake)

    async def _noop(*a, **kw):
        return None

    monkeypatch.setattr(chat_router.dossiers_repo, "mark_closed", _noop)
    monkeypatch.setattr(chat_router.resume, "on_close", _noop)
    return fake


def _client():
    app = FastAPI()
    app.add_exception_handler(AppError, app_error_handler)
    app.include_router(chat_router.router)
    app.dependency_overrides[require_auth] = lambda: USER
    return TestClient(app)


def _conv(db, coll="conversations", **extra):
    conv = {"_id": "c1", "state": "attaching", "history": [{"role": "bot", "text": "x"}],
            "auth_user": {"id": "u1", "username": "hccx"}, **extra}
    db._raw[coll].insert_one(conv)
    return conv


def _payload(**kw):
    return {"display_md": "", "chips": [], "cards": [], "actions": [], **kw}


def test_luot_chu_ghi_dau_vao_y_dinh_buoc_va_cau_tra_loi():
    conv = {"_id": "c1", "state": "confirm_procedure", "procedure_key": "ket-hon"}
    doc = turn_log.turn_doc(
        conv, source="voice", message="tôi muốn đăng ký kết hôn", display="", understood="tôi muốn đăng ký kết hôn",
        intent=SimpleNamespace(kind="procedure", value="ket-hon"), state_before="greet",
        payload=_payload(display_md="Thủ tục **Đăng ký kết hôn**", chips=[{"label": "Đúng rồi", "send": "__action:ok"}],
                         cards=[{"kind": "procedure_confirm"}], actions=[{"type": "speak"}]),
        replace_last=False, ms=840, url="https://dichvucong.gov.vn/p/home?token=abc",
        page_context={"wizardStep": 2, "formKind": "eform", "khoi": {"to": "lớn"}})
    assert doc["text"] == "tôi muốn đăng ký kết hôn" and "command" not in doc and "understood" not in doc
    assert doc["intent"] == {"kind": "procedure", "value": "ket-hon"}
    assert (doc["state_before"], doc["state_after"]) == ("greet", "confirm_procedure")
    assert doc["reply"] == {"md": "Thủ tục **Đăng ký kết hôn**", "chips": ["Đúng rồi"], "cards": ["procedure_confirm"],
                            "actions": ["speak"]}
    assert doc["url"] == "dichvucong.gov.vn/p/home", "bỏ query (token) khỏi URL"
    assert doc["page"] == {"wizardStep": 2, "formKind": "eform"}, "chỉ giữ khoá vô hướng"
    assert doc["ms"] == 840 and doc["source"] == "voice"


def test_lenh_may_ghi_vao_command_kem_nhan_chip_va_ban_dich_mong():
    doc = turn_log.turn_doc(
        {"_id": "c1", "state": "s"}, source="chip", message="__action:docs_done", display="Đã đưa đủ giấy tờ",
        understood="", intent=None, state_before="s", payload=_payload(display_md="ok"), replace_last=True, ms=1,
        url="", page_context=None)
    assert doc["command"] == "__action:docs_done" and doc["label"] == "Đã đưa đủ giấy tờ" and "text" not in doc
    assert doc["reply"]["replace_last"] is True and "intent" not in doc and "url" not in doc
    mong = turn_log.turn_doc(
        {"_id": "c1", "state": "s"}, source="text", message="kuv xav", display="", understood="tôi muốn",
        intent=None, state_before="s", payload=_payload(), replace_last=False, ms=1, url="", page_context=None)
    assert mong["understood"] == "tôi muốn"


def test_su_kien_nen_im_lang_khong_doi_buoc_thi_bo():
    def doc(message, state_after="s", **payload):
        return turn_log.turn_doc({"_id": "c1", "state": state_after}, source="system", message=message, display="",
                                 understood="", intent=None, state_before="s", payload=_payload(**payload),
                                 replace_last=False, ms=1, url="", page_context=None)
    assert not turn_log.worth_keeping(doc("__event:page_status"))
    assert turn_log.worth_keeping(doc("__event:page_status", state_after="filling"))
    assert turn_log.worth_keeping(doc("__event:page_status", actions=[{"type": "fill"}]))
    assert turn_log.worth_keeping(doc("__action:next"))


def test_su_kien_sidebar_cat_gon_va_khong_tin_gio_may_lech():
    now_ms = datetime.now(timezone.utc).timestamp() * 1000
    docs = turn_log.client_docs("c1", [
        {"t": now_ms - 3000, "type": "tts_error", "detail": {"msg": "x" * 5000}},
        {"t": now_ms - 30 * 86400 * 1000, "type": "reload"},
        {"type": ""}, "rác",
    ])
    assert [d["type"] for d in docs] == ["tts_error", "reload"]
    assert len(docs[0]["detail"]) == 2000 and docs[0]["detail"].startswith('{"msg"')
    assert abs((docs[1]["at"] - docs[1]["received_at"]).total_seconds()) < 1, "giờ lệch 30 ngày → lấy giờ nhận"
    assert docs[0]["received_at"] - docs[0]["at"] >= timedelta(seconds=2)


def test_xoa_phien_co_kho_thi_chuyen_cho_gui_kho(db, monkeypatch):
    monkeypatch.setattr(archive_settings, "vault_url", "http://vault.test")
    _conv(db)
    db._raw.conversation_turns.insert_one({"conv_id": "c1", "at": datetime.now(timezone.utc), "kind": "turn"})
    res = _client().delete("/api/v1/assistant/conversations/c1?reason=manual")
    assert res.status_code == 200, res.text
    assert db._raw.conversations.count_documents({}) == 0
    ended = db._raw.conversations_ended.find_one({"_id": "c1"})
    assert ended["end_reason"] == "manual" and ended["ended_at"] and ended["history"] == [{"role": "bot", "text": "x"}]
    assert db._raw.conversation_turns.count_documents({"conv_id": "c1"}) == 1, "archiver gửi rồi mới xoá"
    assert _client().get("/api/v1/assistant/conversations/c1").status_code == 404


def test_xoa_phien_khong_co_kho_thi_xoa_han(db, monkeypatch):
    monkeypatch.setattr(archive_settings, "vault_url", "")
    _conv(db)
    db._raw.conversation_turns.insert_one({"conv_id": "c1", "at": datetime.now(timezone.utc), "kind": "turn"})
    assert _client().delete("/api/v1/assistant/conversations/c1").status_code == 200
    assert db._raw.conversations.count_documents({}) == 0
    assert db._raw.conversations_ended.count_documents({}) == 0
    assert db._raw.conversation_turns.count_documents({}) == 0


def test_nhat_ky_sidebar_nhan_ca_phien_vua_ket_thuc(db):
    _conv(db, coll="conversations_ended", ended_at=datetime.now(timezone.utc))
    res = _client().post("/api/v1/assistant/conversations/c1/client-log",
                         json={"events": [{"type": "tts_error", "detail": "mất mạng"}]})
    assert res.json() == {"ok": True, "saved": 1}
    assert db._raw.conversation_turns.find_one({"conv_id": "c1"})["kind"] == "client"


def test_nhat_ky_sidebar_phien_nguoi_khac_bi_chan_phien_mat_thi_bo_qua(db):
    _conv(db, auth_user={"id": "u-khac"})
    res = _client().post("/api/v1/assistant/conversations/c1/client-log", json={"events": [{"type": "x"}]})
    assert res.status_code == 403
    res = _client().post("/api/v1/assistant/conversations/khong-co/client-log", json={"events": [{"type": "x"}]})
    assert res.json() == {"ok": True, "saved": 0}
    assert db._raw.conversation_turns.count_documents({}) == 0


def test_nhat_ky_sidebar_qua_100_su_kien_bi_tu_choi(db):
    _conv(db)
    res = _client().post("/api/v1/assistant/conversations/c1/client-log",
                         json={"events": [{"type": "x"}] * 101})
    assert res.status_code == 422
