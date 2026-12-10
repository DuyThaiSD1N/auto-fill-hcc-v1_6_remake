"""Báo cáo hằng ngày trên web thống kê: quyền theo vai trò, 1 báo cáo/ngày, sửa trong ngày, lọc, đơn vị chưa gửi, Excel."""
import io
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.core.deps import require_dashboard
from app.core.errors import AppError, app_error_handler
from app.daily_reports import repo, rules
from app.daily_reports import router as daily_router
from app.users import tdp_rollup
from tests.unit.test_bug_reports import ADMIN, PROVINCE, TDP, WARD_A, WARD_B, WARD_C, _Db, _scope

TODAY = "2026-11-13"


@pytest.fixture()
def as_user(monkeypatch):
    fake = _Db()
    for module in (repo, tdp_rollup):
        monkeypatch.setattr(module, "get_db", lambda: fake)

    async def _links():
        return {"ut": {"parentId": "ua", "parentName": WARD_A["name"]}}

    async def _resolve(user):
        return _scope(user)

    monkeypatch.setattr(tdp_rollup, "load_tdp_parents", _links)
    monkeypatch.setattr(daily_router, "resolve_dashboard_scope", _resolve)
    monkeypatch.setattr(rules, "today_vn", lambda now=None: TODAY)
    # Tài khoản có phát sinh hồ sơ (mỗi tài khoản 1 hồ sơ Auto Fill trong bất kỳ khoảng nào được hỏi).
    active = {"ua", "ub", "uc", "ul", "ua2"}

    async def _daily(user_ids, date_from, date_to, experience):
        return [{"userId": u, "date": TODAY, "count": 1} for u in user_ids if u in active and experience == "autofill"]

    monkeypatch.setattr(daily_router.cutover, "daily_dossier_counts", _daily)
    current = {"user": WARD_A}
    app = FastAPI()
    app.add_exception_handler(AppError, app_error_handler)
    app.include_router(daily_router.router)
    app.dependency_overrides[require_dashboard] = lambda: current["user"]
    client = TestClient(app)

    def _switch(user):
        current["user"] = user
        return client

    _switch.db = fake
    _switch.active = active
    return _switch


def _send(client, tl=10, tt=12, good="Thuận lợi", bad=""):
    return client.put("/api/v1/daily-reports/today",
                      json={"assistantCount": tl, "actualCount": tt, "advantages": good, "difficulties": bad})


def _seed(db, user, day, tl, tt, unit_id=None, province="Tỉnh T"):
    at = datetime(2026, 11, 1, 9, tzinfo=timezone.utc)
    db.raw.daily_reports.insert_one({
        "user_id": user["_id"], "unit_id": unit_id or user["_id"], "unit_name": user.get("xa"), "province": province,
        "date": day, "assistant_count": tl, "actual_count": tt, "advantages": "", "difficulties": "",
        "created_at": at, "updated_at": at, "log": [],
    })


def test_ngay_bao_cao_theo_gio_viet_nam():
    assert rules.today_vn(datetime(2026, 11, 12, 17, 30, tzinfo=timezone.utc)) == "2026-11-13"


def test_don_vi_gui_roi_sua_trong_ngay_khong_tao_ban_thu_hai(as_user):
    client = as_user(WARD_A)
    assert client.get("/api/v1/daily-reports/today").json() == {
        "date": TODAY, "today": TODAY, "report": None, "systemAssistantCount": 1}
    first = _send(client).json()
    # Số trên Trợ lý lấy từ hệ thống (fixture: 1 hồ sơ), bỏ qua số web gửi (10).
    assert first["date"] == TODAY and first["assistantCount"] == 1 and first["editable"] is True
    assert first["updatedAt"] is None
    second = _send(client, tl=11, tt=11, bad="Mạng chậm").json()
    assert second["id"] == first["id"] and second["difficulties"] == "Mạng chậm"
    assert as_user.db.raw.daily_reports.count_documents({}) == 1
    log = as_user.db.raw.daily_reports.find_one({})["log"]
    assert [e["action"] for e in log] == ["create", "update"]
    assert client.get("/api/v1/daily-reports/summary").json()["sentToday"] is True


def test_kiem_so_lieu(as_user):
    client = as_user(WARD_A)
    assert _send(client, tt=-1).status_code == 400
    assert _send(client, tl=1, tt=1, good="x" * (rules.MAX_TEXT + 1)).status_code == 400
    assert _send(client, tt=rules.MAX_COUNT + 1).status_code == 400
    assert as_user.db.raw.daily_reports.count_documents({}) == 0


def test_bao_cao_cu_sua_duoc_va_chi_thay_cua_minh(as_user):
    _seed(as_user.db, WARD_A, "2026-11-12", 5, 6)
    _seed(as_user.db, WARD_B, "2026-11-12", 7, 7)
    body = as_user(WARD_A).get("/api/v1/daily-reports").json()
    assert body["access"] == "reporter" and body["total"] == 1
    assert body["items"][0]["editable"] is True
    assert "missingToday" not in body


def test_gui_bu_ngay_truoc_khong_gui_ngay_toi(as_user):
    """Quên gửi thì chọn ngày đã qua để gửi bù / sửa; không có ngày tương lai. Không gửi ngày = hôm nay (web cũ)."""
    client = as_user(WARD_A)
    assert client.get("/api/v1/daily-reports/today", params={"date": "2026-11-10"}).json() == {
        "date": "2026-11-10", "today": TODAY, "report": None, "systemAssistantCount": 1}
    late = client.put("/api/v1/daily-reports/today", json={"date": "2026-11-10", "assistantCount": 3, "actualCount": 4,
                                                           "advantages": "", "difficulties": ""}).json()
    assert late["date"] == "2026-11-10" and late["editable"] is True
    assert client.get("/api/v1/daily-reports/today", params={"date": "2026-11-10"}).json()["report"]["id"] == late["id"]
    assert as_user.db.raw.daily_reports.find_one({"date": "2026-11-10"})["log"][0]["late"] is True
    # Hôm nay vẫn chưa gửi: báo cáo bù không tính là báo cáo hôm nay.
    assert client.get("/api/v1/daily-reports/summary").json()["sentToday"] is False
    future = client.put("/api/v1/daily-reports/today", json={"date": "2026-11-14", "assistantCount": 1, "actualCount": 1})
    assert future.status_code == 400
    assert client.get("/api/v1/daily-reports/today", params={"date": "14/11/2026"}).status_code == 400
    assert _send(client).json()["date"] == TODAY


def test_tinh_khong_gui_duoc_va_chi_xem_don_vi_trong_tinh(as_user):
    _seed(as_user.db, WARD_A, TODAY, 5, 6)
    _seed(as_user.db, WARD_C, TODAY, 9, 9, province="Tỉnh K")
    client = as_user(PROVINCE)
    assert _send(client).status_code == 403
    body = client.get("/api/v1/daily-reports").json()
    assert [i["unitId"] for i in body["items"]] == ["ua"]
    assert body["todayUnitCount"] == 2 and [u["unitId"] for u in body["missingToday"]] == ["ub"]
    assert body["unitCount"] == 2 and {u["unitId"] for u in body["activeUnits"]} == {"ua", "ub"}
    assert body["totals"] == {"reports": 1, "assistant": 5, "actual": 6, "units": 1, "firstDate": TODAY}
    assert client.get("/api/v1/daily-reports", params={"unit": "uc"}).status_code == 403


def test_to_dan_pho_gan_vao_xa_cha(as_user):
    _send(as_user(TDP))
    body = as_user(PROVINCE).get("/api/v1/daily-reports").json()
    assert body["items"][0]["unitId"] == "ua"


def test_admin_loc_ngay_tinh_don_vi(as_user):
    _seed(as_user.db, WARD_A, "2026-11-10", 1, 2)
    _seed(as_user.db, WARD_A, "2026-11-12", 3, 4)
    _seed(as_user.db, WARD_C, "2026-11-12", 5, 5, province="Tỉnh K")
    client = as_user(ADMIN)
    body = client.get("/api/v1/daily-reports", params={"dateFrom": "2026-11-11", "dateTo": "2026-11-12"}).json()
    assert body["total"] == 2 and body["byDay"] == [{"date": "2026-11-12", "reports": 2, "assistant": 8, "actual": 9}]
    assert client.get("/api/v1/daily-reports", params={"unit": "uc"}).json()["total"] == 1
    assert client.get("/api/v1/daily-reports", params={"unit": "ua,uc"}).json()["total"] == 3
    assert client.get("/api/v1/daily-reports", params={"dateFrom": "13/11/2026"}).status_code == 400
    assert _send(client).status_code == 403


def test_xuat_excel(as_user):
    _seed(as_user.db, WARD_A, "2026-11-12", 3, 4)
    res = as_user(PROVINCE).get("/api/v1/daily-reports/export")
    assert res.status_code == 200
    wb = load_workbook(io.BytesIO(res.content))
    assert wb.sheetnames == ["Báo cáo", "Theo đơn vị"]
    row = [c.value for c in wb["Báo cáo"][2]]
    assert row[1] == "12/11/2026" and row[6:9] == [3, 4, 1]
    units = {r[1]: r for r in wb["Theo đơn vị"].iter_rows(min_row=2, values_only=True)}
    assert units["Phường Bắc Giang"][2:] == (1, 3, 4, 1, 75)
    own = load_workbook(io.BytesIO(as_user(WARD_A).get("/api/v1/daily-reports/export").content))
    assert own.sheetnames == ["Báo cáo"]


def test_chua_bao_cao_gop_tai_khoan_cung_xa_va_bo_tai_khoan_khoa(as_user, monkeypatch):
    """Xã có 2 tài khoản: một tài khoản gửi là xã đã báo cáo. Tài khoản tạm khoá không bị nhắc."""
    twin = {**_scope(WARD_A)["self"], "unitId": "ua2"}
    locked = {"unitId": "ul", "name": "HCC Xã Khoá", "xa": "Xã Khoá", "tinh": "Tỉnh T", "role": "commune",
              "accessDisabled": True}

    async def _resolve(user):
        scope = _scope(user)
        return {**scope, "units": scope["units"] + [twin, locked]} if user is PROVINCE else scope

    monkeypatch.setattr(daily_router, "resolve_dashboard_scope", _resolve)
    _send(as_user(WARD_A))
    client = as_user(PROVINCE)
    body = client.get("/api/v1/daily-reports").json()
    assert body["todayUnitCount"] == 2, "Bắc Giang (2 tài khoản) + Phú Bình; bỏ tài khoản khoá"
    assert [u["unitIds"] for u in body["missingToday"]] == [["ub"]]


def test_chi_nhac_don_vi_co_ho_so_hom_nay(as_user):
    """Phú Bình không có hồ sơ → không phải báo cáo, không vào danh sách lẫn mẫu số. Đơn vị không có hồ sơ
    mà vẫn gửi thì vẫn tính đã báo cáo (mẫu số không bị nhỏ hơn số đã gửi)."""
    as_user.active.discard("ub")
    as_user.active.discard("ua")
    _send(as_user(WARD_A), tl=0, tt=0)
    body = as_user(PROVINCE).get("/api/v1/daily-reports", params={"dateFrom": TODAY, "dateTo": TODAY}).json()
    assert body["missingToday"] == [] and body["todayUnitCount"] == 1
    assert [u["unitId"] for u in body["activeUnits"]] == ["ua"] and body["unitCount"] == 1



def test_loc_mot_ngay_da_qua_thi_chua_bao_cao_theo_ngay_do(as_user):
    """Lọc "Hôm qua": thẻ chưa báo cáo xét báo cáo của hôm qua, không phải hôm nay; khoảng nhiều ngày vẫn xét hôm nay."""
    yesterday = "2026-11-12"
    _seed(as_user.db, WARD_A, yesterday, 3, 4)
    client = as_user(PROVINCE)
    body = client.get("/api/v1/daily-reports", params={"dateFrom": yesterday, "dateTo": yesterday}).json()
    assert body["missingDay"] == yesterday
    assert body["todayUnitCount"] == 2 and [u["unitId"] for u in body["missingToday"]] == ["ub"]
    wide = client.get("/api/v1/daily-reports", params={"dateFrom": "2026-11-07", "dateTo": TODAY}).json()
    assert wide["missingDay"] == TODAY and {u["unitId"] for u in wide["missingToday"]} == {"ua", "ub"}


def test_so_tren_tro_ly_lay_tu_he_thong_khong_theo_so_go(as_user):
    """Web không gửi số Trợ lý (bản mới) hay gửi số bất kỳ (bản cũ) đều lưu số hệ thống lúc gửi; gửi lại thì lấy số mới."""
    client = as_user(WARD_A)
    first = client.put("/api/v1/daily-reports/today", json={"actualCount": 4}).json()
    assert first["assistantCount"] == 1 and first["actualCount"] == 4
    as_user.active.discard("ua")
    assert client.get("/api/v1/daily-reports/today").json()["systemAssistantCount"] == 0
    assert _send(client, tl=99, tt=4).json()["assistantCount"] == 0


def test_sap_xep_theo_ty_le(as_user):
    """Tỷ lệ = Trợ lý / thực tế; thực tế 0 (không có tỷ lệ) luôn cuối, cả hai chiều. Mặc định vẫn theo ngày."""
    _seed(as_user.db, WARD_A, "2026-11-12", 9, 10)
    _seed(as_user.db, WARD_B, "2026-11-12", 5, 10)
    _seed(as_user.db, WARD_A, "2026-11-11", 3, 0)
    _seed(as_user.db, WARD_B, "2026-11-13", 7, 7)
    client = as_user(PROVINCE)

    def order(sort=None):
        items = client.get("/api/v1/daily-reports", params={"sort": sort} if sort else {}).json()["items"]
        return [(i["assistantCount"], i["actualCount"]) for i in items]

    assert order("rate_asc") == [(5, 10), (9, 10), (7, 7), (3, 0)]
    assert order("rate_desc") == [(7, 7), (9, 10), (5, 10), (3, 0)]
    assert order() == [(7, 7), (9, 10), (5, 10), (3, 0)]
    assert client.get("/api/v1/daily-reports", params={"sort": "abc"}).status_code == 422
