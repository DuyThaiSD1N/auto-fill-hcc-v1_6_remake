"""Nhật ký sự kiện hồ sơ (`dossiers.events`): đánh giá rút gọn, lựa chọn đăng xuất, kết quả xóa phiên từng cổng."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.deps import require_auth
from app.dossiers import repo
from app.dossiers.router import router as dossiers_router


class _Coll:
    def __init__(self, doc):
        self.doc = doc
        self.updates = []

    async def find_one(self, query, _projection=None):
        if self.doc is None or any(self.doc.get(k) != v for k, v in query.items()):
            return None
        return self.doc

    async def update_one(self, query, update):
        self.updates.append((query, update))
        if self.doc is not None and all(self.doc.get(k) == v for k, v in query.items()):
            self.doc.update(update.get("$set", {}))
            for key, value in update.get("$push", {}).items():
                self.doc.setdefault(key, []).append(value)


class _Db:
    def __init__(self, doc):
        self.dossiers = _Coll(doc)


@pytest.fixture()
def db(monkeypatch):
    fake = _Db({"_id": "d1", "user_id": "u1"})
    monkeypatch.setattr(repo, "get_db", lambda: fake)
    return fake


async def test_danh_gia_chi_ghi_su_kien_khi_doi_muc(db):
    await repo.save_rating(dossier_id="d1", level=4)
    await repo.save_rating(dossier_id="d1", level=4, reasons=["Nhanh"], note="tốt")  # bước 2 cùng mức
    await repo.save_rating(dossier_id="d1", level=5)
    events = db.dossiers.doc["events"]
    assert [(e["type"], e["level"]) for e in events] == [("rating", 4), ("rating", 5)]
    assert "reasons" not in events[0] and db.dossiers.doc["rating"]["level"] == 5


async def test_bo_qua_danh_gia_la_mot_su_kien(db):
    await repo.save_rating(dossier_id="d1", level=None, skipped=True)
    assert db.dossiers.doc["events"][0]["skipped"] is True


async def test_ho_so_chua_co_thi_khong_ghi(db):
    db.dossiers.doc = None
    await repo.save_rating(dossier_id="d1", level=3)
    assert db.dossiers.updates == []


async def test_loai_su_kien_la_bi_bo_qua(db):
    await repo.add_event("d1", "xoa_ho_so")
    assert "events" not in db.dossiers.doc


@pytest.fixture()
def client(monkeypatch):
    calls = []

    async def fake_add_event(dossier_id, event_type, data=None, *, owner_user_id=None):
        calls.append((dossier_id, event_type, data, owner_user_id))

    import app.dossiers.router as module
    monkeypatch.setattr(module.dossiers_repo, "add_event", fake_add_event)
    app = FastAPI()
    app.include_router(dossiers_router)
    app.dependency_overrides[require_auth] = lambda: {"id": "u1"}
    return TestClient(app), calls


def test_ket_qua_xoa_phien_tung_cong_tu_tinh_ok(client):
    c, calls = client
    body = {"dossierId": "d1", "type": "logout_result", "portals": [
        {"host": "dichvucong.gov.vn", "found": 5, "removed": 5, "left": 0},
        {"host": "DichVuCong.BacNinh.gov.vn", "found": 7, "removed": 6, "left": 1},
    ]}
    assert c.post("/api/v1/dossiers/event", json=body).status_code == 200
    (dossier_id, event_type, data, owner) = calls[0]
    assert (dossier_id, event_type, owner) == ("d1", "logout_result", "u1")
    assert [(p["host"], p["ok"]) for p in data["portals"]] == [
        ("dichvucong.gov.vn", True), ("dichvucong.bacninh.gov.vn", False)]


def test_logout_result_luu_ten_cookie_con_sot_khong_gia_tri(client):
    c, calls = client
    body = {"dossierId": "d1", "type": "logout_result", "portals": [
        {"host": "dichvucong.gov.vn", "found": 3, "removed": 3, "left": 2, "leftNames": [" SESSION ", "", "x" * 200]},
        {"host": "moj.gov.vn", "found": 1, "removed": 1, "left": 0},  # extension cũ: không có leftNames
    ]}
    assert c.post("/api/v1/dossiers/event", json=body).status_code == 200
    portals = calls[0][2]["portals"]
    assert portals[0]["leftNames"] == ["SESSION", "x" * 80]
    assert portals[1]["leftNames"] == []


def test_logout_result_ghi_mien_giu_lai_vi_tab_khac_dang_dang_nhap(client):
    c, calls = client
    body = {"dossierId": "d1", "type": "logout_result", "portals": [
        {"host": "moh.gov.vn", "found": 2, "removed": 2, "left": 0},
        {"host": "dancuquocgia.gov.vn", "keptReason": "login_url"},
    ]}
    assert c.post("/api/v1/dossiers/event", json=body).status_code == 200
    portals = calls[0][2]["portals"]
    assert "kept" not in portals[0], "miền đã xóa bình thường không gắn kept (extension cũ không gửi)"
    assert portals[1]["kept"] == "login_url"


def test_het_2_phut_va_loai_la(client):
    c, calls = client
    assert c.post("/api/v1/dossiers/event", json={"dossierId": "d1", "type": "logout_timeout"}).status_code == 200
    assert calls[0][1:3] == ("logout_timeout", {})
    assert c.post("/api/v1/dossiers/event", json={"dossierId": "d1", "type": "logout_choice"}).status_code == 422


# ── Giữ nhịp mở hồ sơ trên cổng (hàng chờ tách hồ sơ chứng thực) ──────────────────────────────────────────────────
from datetime import datetime, timedelta, timezone  # noqa: E402

from pymongo.errors import DuplicateKeyError  # noqa: E402

T0 = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)


def _ap(doc, now):
    """Áp một lần xin lượt lên doc giả (như $set + $push opens)."""
    result, fields = repo.pace_decide_acquire(doc, now)
    if fields:
        doc.update(fields)
        doc.setdefault("opens", []).append(now)
    return result


def _kick(doc, now, **kw):
    result, fields = repo.pace_decide_kick(doc, now, **kw)
    if fields:
        log = fields.pop("_kick")
        doc.update(fields)
        doc.setdefault("kicks", []).append(log)
    return result


def test_hai_ho_so_dau_mo_ngay_ho_so_thu_ba_cho_du_khoang_cach():
    doc = {}
    assert _ap(doc, T0)["ok"] is True
    assert _ap(doc, T0 + timedelta(seconds=1))["ok"] is True, "cho dồn PACE_BURST hồ sơ liền"
    third = _ap(doc, T0 + timedelta(seconds=2))
    assert third["ok"] is False and third["reason"] == "gap"
    assert 40_000 <= third["waitMs"] <= 45_000
    # Chờ đúng số được báo thì lần xin lại được cấp.
    assert _ap(doc, T0 + timedelta(seconds=2, milliseconds=third["waitMs"]))["ok"] is True


def test_mo_sat_nhip_10_lan_khong_bi_da_thi_rut_khoang_cach_10_phan_tram():
    doc = {}
    now = T0
    for _ in range(repo.PACE_DENSE_STEP + 1):
        r = _ap(doc, now)
        if not r["ok"]:
            now += timedelta(milliseconds=r["waitMs"])
            r = _ap(doc, now)
        assert r["ok"] is True
    assert doc["gap_s"] == 40.5


def test_may_ranh_mo_thua_thi_khong_rut_khoang_cach():
    doc = {}
    for i in range(repo.PACE_DENSE_STEP * 2):
        assert _ap(doc, T0 + timedelta(minutes=10 * i))["ok"] is True
    assert doc["gap_s"] == repo.PACE_GAP_START_S


def test_bi_da_thi_nhan_doi_khoang_cach_tam_dung_va_ghi_nhat_ky():
    doc = {}
    _ap(doc, T0)
    _ap(doc, T0 + timedelta(seconds=1))
    now = T0 + timedelta(seconds=50)
    r = _kick(doc, now, ordinal=3)
    assert r["strikes"] == 1 and r["waitMs"] == 3 * 60_000 and doc["gap_s"] == 90
    assert doc["kicks"][0]["opened_10m"] == 2 and doc["kicks"][0]["ordinal"] == 3
    paused = _ap(doc, now + timedelta(minutes=1))
    assert paused["ok"] is False and paused["reason"] == "paused" and paused["waitMs"] == 2 * 60_000
    # Hết tạm dừng là mở được ngay một hồ sơ, hồ sơ sau đi theo khoảng cách mới.
    assert _ap(doc, now + timedelta(minutes=3))["ok"] is True
    nxt = _ap(doc, now + timedelta(minutes=3, seconds=1))
    assert nxt["ok"] is True, "còn một lượt dồn"
    assert _ap(doc, now + timedelta(minutes=3, seconds=2))["waitMs"] > 80_000


def test_bao_da_trung_trong_90_giay_chi_tinh_mot_lan_bi_lien_tiep_thi_dung_lau_dan():
    doc = {}
    _kick(doc, T0)
    dup = _kick(doc, T0 + timedelta(seconds=30))
    assert dup["duplicate"] is True and doc["strikes"] == 1 and len(doc["kicks"]) == 1
    second = _kick(doc, T0 + timedelta(minutes=10))
    assert second["strikes"] == 2 and second["waitMs"] == 6 * 60_000 and doc["gap_s"] == 180
    third = _kick(doc, T0 + timedelta(minutes=20))
    fourth = _kick(doc, T0 + timedelta(minutes=30))
    assert third["waitMs"] == fourth["waitMs"] == 12 * 60_000
    assert doc["gap_s"] == repo.PACE_GAP_MAX_S, "khoảng cách có trần"
    # Yên quá một giờ thì đếm lại từ đầu.
    assert _kick(doc, T0 + timedelta(hours=2))["strikes"] == 1


class _PaceColl:
    def __init__(self):
        self.docs = {}
        self.conflicts = 0  # số lần update_one giả vờ thua tranh chấp

    async def find_one(self, query):
        doc = self.docs.get(query["_id"])
        return dict(doc) if doc else None

    async def insert_one(self, doc):
        if doc["_id"] in self.docs:
            raise DuplicateKeyError("dup")
        self.docs[doc["_id"]] = dict(doc)

    async def update_one(self, query, update):
        class _Res:
            matched_count = 0
        doc = self.docs.get(query["_id"])
        if self.conflicts:
            self.conflicts -= 1
            doc["v"] += 1  # một request khác vừa ghi trước
            return _Res()
        if doc is None or doc.get("v") != query["v"]:
            return _Res()
        doc.update(update.get("$set", {}))
        for key, inc in update.get("$inc", {}).items():
            doc[key] = doc.get(key, 0) + inc
        for key, spec in update.get("$push", {}).items():
            doc[key] = (doc.get(key, []) + spec["$each"])[spec["$slice"]:]
        res = _Res()
        res.matched_count = 1
        return res


@pytest.fixture()
def pace_db(monkeypatch):
    class _Db:
        portal_pace = _PaceColl()
    fake = _Db()
    monkeypatch.setattr(repo, "get_db", lambda: fake)
    return fake.portal_pace


async def test_pace_acquire_tao_ban_ghi_theo_may_va_cong(pace_db):
    r = await repo.pace_acquire("may-quay-01", "dichvucongnganhtuphap.moj.gov.vn", user_id="u1", ip="1.2.3.4")
    assert r["ok"] is True
    doc = pace_db.docs["may-quay-01|dichvucongnganhtuphap.moj.gov.vn"]
    assert doc["v"] == 1 and doc["user_id"] == "u1" and doc["ip"] == "1.2.3.4" and len(doc["opens"]) == 1
    # Máy khác, cùng cổng: nhịp riêng.
    await repo.pace_acquire("may-quay-02", "dichvucongnganhtuphap.moj.gov.vn")
    assert len(pace_db.docs) == 2


async def test_pace_thua_tranh_chap_thi_doc_lai_roi_ghi(pace_db):
    await repo.pace_acquire("may-quay-01", "moj.gov.vn")
    pace_db.conflicts = 1
    r = await repo.pace_acquire("may-quay-01", "moj.gov.vn")
    assert r["ok"] is True and len(pace_db.docs["may-quay-01|moj.gov.vn"]["opens"]) == 2


async def test_pace_kicked_ghi_nhat_ky_kem_ip(pace_db):
    await repo.pace_acquire("may-quay-01", "moj.gov.vn")
    r = await repo.pace_kicked("may-quay-01", "moj.gov.vn", user_id="u1", ip="1.2.3.4", ordinal=4)
    assert r["strikes"] == 1 and r["waitMs"] == 3 * 60_000
    kick = pace_db.docs["may-quay-01|moj.gov.vn"]["kicks"][0]
    assert kick["ip"] == "1.2.3.4" and kick["ordinal"] == 4 and kick["opened_10m"] == 1


def test_api_giu_nhip_loi_mongo_thi_cho_chay(monkeypatch):
    import app.dossiers.router as module

    async def boom(*a, **kw):
        raise RuntimeError("mongo down")
    monkeypatch.setattr(module.dossiers_repo, "pace_acquire", boom)
    app = FastAPI()
    app.include_router(dossiers_router)
    app.dependency_overrides[require_auth] = lambda: {"id": "u1"}
    c = TestClient(app)
    res = c.post("/api/v1/dossiers/pace/acquire", json={"clientId": "may-quay-01", "host": "moj.gov.vn"})
    assert res.status_code == 200 and res.json()["ok"] is True and res.json()["waitMs"] == 0
    assert c.post("/api/v1/dossiers/pace/acquire", json={"clientId": "x", "host": "moj.gov.vn"}).status_code == 422
    assert c.post("/api/v1/dossiers/pace/kicked",
                  json={"clientId": "may-quay-01", "host": "moj.gov.vn/../x"}).status_code == 422
