import gzip
import json
from datetime import datetime, timedelta, timezone

import mongomock
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.archive.client import file_sha256
from app.archive.config import archive_settings
from app.channels.handfree.chat import router as chat_router
from app.config import settings
from app.core.deps import require_auth
from app.core.errors import AppError, app_error_handler
from app.page_snapshots import relay
from app.page_snapshots import router as snap_router
from app.page_snapshots.schemas import PageSnapshotMeta

USER = {"id": "u1", "username": "hccx", "name": "Xã X"}
URL = "/api/v1/assistant/conversations/c-1/page-snapshots"


class _Coll:
    def __init__(self, coll):
        self._c = coll

    async def find_one(self, *a, **kw):
        return self._c.find_one(*a, **kw)

    async def insert_one(self, doc):
        return self._c.insert_one(doc)

    async def find_one_and_update(self, *a, **kw):
        return self._c.find_one_and_update(*a, **kw)


class _Db:
    def __init__(self):
        self.raw = mongomock.MongoClient(tz_aware=True).db

    def __getitem__(self, name):
        return _Coll(self.raw[name])


def _meta(**kw):
    base = {"seq": 3, "trigger": "attach", "at": 1_765_600_000_000, "url": "https://dichvucong.gov.vn/p/x",
            "page": {"wizardStep": 4}, "extVersion": "1.21.17", "frames": [{"n": 0, "url": "https://dichvucong.gov.vn/p/x"}],
            "steplog": [{"t": 1, "src": "attach", "action": "upload", "target": "tep.pdf", "result": "http 500"}]}
    return json.dumps({**base, **kw})


def _frame(text="<html><body>trang</body></html>"):
    return ("frame-0.html.gz", gzip.compress(text.encode()), "application/gzip")


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = _Db()
    convs = {"c-1": {"_id": "c-1", "auth_user": {"id": "u1"}, "procedure_key": "chung-thuc-ban-sao"}}

    async def get_conv(cid):
        return convs.get(cid)

    monkeypatch.setattr(snap_router.store, "get", get_conv)
    monkeypatch.setattr(snap_router, "get_db", lambda: db)
    monkeypatch.setattr(relay, "get_db", lambda: db)
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    monkeypatch.setattr(settings, "handfree_page_snapshot_enabled", True)
    monkeypatch.setattr(settings, "handfree_page_snapshot_max", 200)
    monkeypatch.setattr(archive_settings, "vault_url", "http://vault.test")
    sent: list = []

    async def fake_relay(bundle, paths):
        sent.append((bundle, paths))

    monkeypatch.setattr(relay, "relay", fake_relay)
    app = FastAPI()
    app.add_exception_handler(AppError, app_error_handler)
    app.include_router(snap_router.router)
    app.include_router(snap_router.dossier_router)
    app.dependency_overrides[require_auth] = lambda: USER
    return TestClient(app), db, convs, sent, tmp_path


def test_luu_tep_gui_kho_kem_steplog_va_khoa_ho_so(env):
    c, _, _, sent, root = env
    r = c.post(URL, data={"meta": _meta()}, files=[("frame", _frame())])
    assert r.status_code == 200, r.text
    bundle, paths = sent[0]
    assert bundle["type"] == "page_snapshot" and bundle["conversation_id"] == bundle["dossier_id"] == "c-1"
    assert bundle["procedure"] == "chung-thuc-ban-sao" and bundle["unit"]["user_id"] == "u1"
    assert bundle["snapshot"]["trigger"] == "attach" and bundle["steplog"][0]["result"] == "http 500"
    # created_at theo giờ server (đồng hồ máy quầy có thể lệch hàng giờ); giờ máy quầy giữ ở snapshot.at.
    assert abs(datetime.fromisoformat(bundle["created_at"]) - datetime.now(timezone.utc)) < timedelta(minutes=1)
    assert bundle["snapshot"]["at"] == 1_765_600_000_000
    assert paths[0].is_relative_to(root / "page_snapshots" / r.json()["id"])
    sha = file_sha256(paths[0])
    assert bundle["files"][0]["sha256"] == bundle["snapshot"]["frames"][0]["sha256"] == sha
    assert gzip.decompress(paths[0].read_bytes()).startswith(b"<html>")
    # Mốc toast (extension chụp khi cổng hiện thông báo nổi) được nhận như các mốc khác.
    assert c.post(URL, data={"meta": _meta(trigger="toast")}, files=[("frame", _frame())]).status_code == 200
    assert sent[-1][0]["snapshot"]["trigger"] == "toast"
    # Mốc submitted (cổng đã báo nộp thành công) cũng được nhận.
    assert c.post(URL, data={"meta": _meta(trigger="submitted")}, files=[("frame", _frame())]).status_code == 200
    assert sent[-1][0]["snapshot"]["trigger"] == "submitted"


def test_tat_co_hoac_khong_co_kho_thi_khong_nhan(env, monkeypatch):
    c, _, _, sent, _ = env
    monkeypatch.setattr(archive_settings, "vault_url", "")
    assert c.post(URL, data={"meta": _meta()}, files=[("frame", _frame())]).status_code == 403
    monkeypatch.setattr(archive_settings, "vault_url", "http://vault.test")
    monkeypatch.setattr(settings, "handfree_page_snapshot_enabled", False)
    assert c.post(URL, data={"meta": _meta()}, files=[("frame", _frame())]).status_code == 403
    assert sent == []


def test_chi_chu_phien_va_nhan_ca_phien_vua_ket_thuc(env):
    c, db, convs, sent, _ = env
    convs["c-1"]["auth_user"] = {"id": "u2"}
    assert c.post(URL, data={"meta": _meta()}, files=[("frame", _frame())]).status_code == 403
    convs.clear()
    assert c.post(URL, data={"meta": _meta()}, files=[("frame", _frame())]).status_code == 404
    db.raw.conversations_ended.insert_one({"_id": "c-1", "auth_user": {"id": "u1"}, "procedure_key": "p"})
    assert c.post(URL, data={"meta": _meta()}, files=[("frame", _frame())]).status_code == 200
    assert sent[0][0]["procedure"] == "p"


def test_tu_choi_frame_sai(env, monkeypatch):
    c, _, _, sent, _ = env
    assert c.post(URL, data={"meta": _meta()}, files=[]).status_code == 422
    assert c.post(URL, data={"meta": _meta()},
                  files=[("frame", ("a.html", b"<html>", "text/html"))]).status_code == 422
    monkeypatch.setattr(snap_router, "MAX_FRAME_BYTES", 10)
    assert c.post(URL, data={"meta": _meta()}, files=[("frame", _frame())]).status_code == 413
    assert c.post(URL, data={"meta": _meta(trigger="la")}, files=[("frame", _frame())]).status_code == 422
    assert sent == []


def test_tran_ban_chup_moi_phien(env, monkeypatch):
    c, _, _, sent, _ = env
    monkeypatch.setattr(settings, "handfree_page_snapshot_max", 2)
    codes = [c.post(URL, data={"meta": _meta(seq=i)}, files=[("frame", _frame(str(i)))]).status_code
             for i in range(3)]
    assert codes == [200, 200, 429] and len(sent) == 2


def test_auto_fill_khoa_theo_ho_so_cua_dung_tai_khoan(env, monkeypatch):
    c, db, _, sent, _ = env
    url = "/api/v1/dossiers/d-9/page-snapshots"
    # Hồ sơ chưa có (chưa Điền/Đính lượt nào) hoặc của tài khoản khác → không nhận.
    assert c.post(url, data={"meta": _meta()}, files=[("frame", _frame())]).status_code == 404
    db.raw.dossiers.insert_one({"_id": "d-9", "user_id": "u2", "procedure": "p"})
    assert c.post(url, data={"meta": _meta()}, files=[("frame", _frame())]).status_code == 404
    db.raw.dossiers.update_one({"_id": "d-9"}, {"$set": {"user_id": "u1"}})
    r = c.post(url, data={"meta": _meta(trigger="submitted")}, files=[("frame", _frame())])
    assert r.status_code == 200, r.text
    bundle = sent[-1][0]
    assert bundle["dossier_id"] == "d-9" and bundle["conversation_id"] is None
    assert bundle["experience"] == "autofill" and bundle["procedure"] == "p"
    assert bundle["snapshot"]["trigger"] == "submitted" and bundle["unit"]["user_id"] == "u1"
    assert c.post(url, data={"meta": _meta()}, files=[]).status_code == 422
    monkeypatch.setattr(settings, "handfree_page_snapshot_max", 2)
    assert c.post(url, data={"meta": _meta()}, files=[("frame", _frame())]).status_code == 200
    assert c.post(url, data={"meta": _meta()}, files=[("frame", _frame())]).status_code == 429
    monkeypatch.setattr(settings, "handfree_page_snapshot_enabled", False)
    assert c.post(url, data={"meta": _meta()}, files=[("frame", _frame())]).status_code == 403


class _Vault:
    def __init__(self, fail=False):
        self.fail, self.got = fail, []

    async def send(self, bundle, files):
        if self.fail:
            raise ConnectionError("kho không phản hồi")
        self.got.append((bundle, {s: p.read_bytes() for s, p in files.items()}))
        return "id"


async def test_relay_gui_xong_xoa_tep_loi_thi_giu_cho_archiver(tmp_path, monkeypatch):
    db = _Db()
    monkeypatch.setattr(relay, "get_db", lambda: db)
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    meta = PageSnapshotMeta.model_validate(json.loads(_meta()))
    conv = {"_id": "c-1", "procedure_key": "p"}
    for fail in (False, True):
        vault = _Vault(fail)
        monkeypatch.setattr(relay, "_client", vault)
        sid = relay.new_id()
        paths = relay.save_frames(sid, [gzip.compress(b"x")])
        await relay.relay(relay.build_bundle(sid, conv, USER, meta, paths), paths)
        if fail:
            assert relay.snapshot_dir(sid).is_dir()
            assert db.raw.page_snapshots.find_one({"_id": sid})["bundle"]["id"] == sid
        else:
            assert not relay.snapshot_dir(sid).exists() and len(vault.got[0][1]) == 1


def test_capability_va_co_voice_config(monkeypatch):
    assert chat_router._clean_client_capabilities({"supportsPageSnapshot": True})["supportsPageSnapshot"] is True
    assert chat_router._clean_client_capabilities({})["supportsPageSnapshot"] is False
    monkeypatch.setattr(settings, "handfree_page_snapshot_enabled", True)
    monkeypatch.setattr(archive_settings, "vault_url", "")
    assert relay.enabled() is False
    monkeypatch.setattr(archive_settings, "vault_url", "http://vault.test")
    assert relay.enabled() is True
    # Auto Fill đọc cờ từ /procedures (popup gọi ngay khi mở panel).
    import inspect
    from app.procedures import router as procedures_router
    assert '"pageSnapshot": {"enabled": page_snapshots.enabled()' in inspect.getsource(procedures_router)
