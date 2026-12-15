"""Khảo sát ví giấy tờ DVCQG: endpoint nhận gói → gửi kho (không nằm server chính). Dữ liệu GIẢ."""
import mongomock
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.archive.config import archive_settings
from app.core.deps import require_auth
from app.core.errors import AppError, app_error_handler
from app.wallet_survey import router as ws_router

USER = {"id": "u1", "username": "hccx", "name": "Xã X"}
URL = "/api/v1/assistant/wallet-survey"


class _Coll:
    def __init__(self, coll):
        self._c = coll

    async def insert_one(self, doc):
        return self._c.insert_one(doc)


class _Db:
    def __init__(self):
        self.raw = mongomock.MongoClient(tz_aware=True).db

    def __getitem__(self, name):
        return _Coll(self.raw[name])


def _payload(**kw):
    base = {
        "v": 1, "source": "dvcqg", "ext": "handfree", "ext_version": "1.9.9",
        "citizen_id": "000000000001", "collected_at": 1_765_600_000_000,
        "profile": {"profile": {"name": "NGUOI GIA DINH"}},
        "dossiers": [{"row": {"id": "d1"}, "detail": {"miniFormJson": "{}"}}],
        "edocuments": [{"id": "e1"}],
        "timings": {"total_ms": 700, "dossier_count": 1},
        "rac_khong_mong_muon": "x",  # khoá lạ phải bị loại
    }
    return {**base, **kw}


@pytest.fixture()
def env(monkeypatch):
    db = _Db()
    sent: list = []

    async def fake_send(bundle, files):
        sent.append((bundle, files))
        return bundle["id"]

    monkeypatch.setattr(archive_settings, "vault_url", "http://vault.test")
    monkeypatch.setattr(ws_router, "get_db", lambda: db)
    monkeypatch.setattr(ws_router.VaultClient, "send", lambda self, bundle, files: fake_send(bundle, files))
    app = FastAPI()
    app.add_exception_handler(AppError, app_error_handler)
    app.include_router(ws_router.router)
    app.dependency_overrides[require_auth] = lambda: USER
    return TestClient(app), db, sent


def test_gui_kho_dong_goi_dung_va_loc_khoa_la(env):
    c, _, sent = env
    r = c.post(URL, json=_payload())
    assert r.status_code == 200, r.text
    bundle, files = sent[0]
    assert bundle["type"] == "citizen_wallet" and files == {}
    assert bundle["unit"] == {"user_id": "u1", "username": "hccx", "name": "Xã X"}
    w = bundle["wallet"]
    assert w["citizen_id"] == "000000000001" and w["ext"] == "handfree"
    assert w["dossiers"][0]["row"]["id"] == "d1" and w["edocuments"][0]["id"] == "e1"
    assert "rac_khong_mong_muon" not in w  # chỉ giữ whitelist


def test_tat_kho_thi_khong_nhan(env, monkeypatch):
    c, _, sent = env
    monkeypatch.setattr(archive_settings, "vault_url", "")
    assert c.post(URL, json=_payload()).status_code == 403
    assert sent == []


def test_thieu_citizen_id_hoac_khong_phai_json(env):
    c, _, sent = env
    assert c.post(URL, json=_payload(citizen_id="")).status_code == 422
    assert c.post(URL, content=b"khong-phai-json",
                  headers={"content-type": "application/json"}).status_code == 422
    assert sent == []


def test_kho_loi_thi_giu_tam_cho_archiver(env, monkeypatch):
    c, db, sent = env

    async def boom(self, bundle, files):
        raise RuntimeError("vault down")

    monkeypatch.setattr(ws_router.VaultClient, "send", boom)
    r = c.post(URL, json=_payload())
    assert r.status_code == 200 and r.json().get("queued") is True
    assert db.raw["citizen_wallets"].count_documents({}) == 1
    assert sent == []
