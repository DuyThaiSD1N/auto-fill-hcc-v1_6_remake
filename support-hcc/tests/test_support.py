from __future__ import annotations

from fastapi.testclient import TestClient

from app import bugsync, cases, infra
from app.classify import classify, fingerprint, match_known, normalize
from app.main import build, sanitize_frame
from app.state import State
from app.vault import Vault
from tests.conftest import gz, request_bundle


# ── phân loại / dấu vân tay ──────────────────────────────────────────────────
def test_phan_loai_theo_quy_tac():
    assert classify(None, "ReadTimeout khi gọi LLM") == "infra"
    assert classify("TOKEN_EXPIRED", "") == "session"
    assert classify(None, "Failed to fetch") == "network"
    assert classify(None, "Ảnh mờ, không đọc được chữ") == "ocr"
    assert classify(None, "Không tìm thấy nút Tiếp tục") == "portal"
    assert classify(None, "TypeError: Cannot read properties of null") == "extension"
    assert classify(None, "câu gì đó lạ") == "unknown"
    assert classify("NOT_FOUND", "Extension không thấy ô trên trang: x", "fill:notfound") == "fill"
    assert classify("STUCK", "stuck dichvucong.gov.vn/abc", "page:stuck") == "stuck"


def test_dau_van_tay_bo_so_va_ma():
    a = normalize("Lượt req_ab12cd lỗi 504 sau 30123 ms tại https://ocr.local:8180/x")
    b = normalize("Lượt req_ff99zz lỗi 504 sau 999 ms tại https://ocr.local:8180/y")
    assert a == b
    f1 = fingerprint(kind="trace:autofill", code=None, message="LLM timeout 31s", category="infra", procedure="a")
    f2 = fingerprint(kind="trace:autofill", code=None, message="LLM timeout 45s", category="infra", procedure="b")
    assert f1 == f2  # lỗi hạ tầng gom chung mọi thủ tục
    g1 = fingerprint(kind="trace:autofill", code=None, message="KeyError x", category="pipeline", procedure="a")
    g2 = fingerprint(kind="trace:autofill", code=None, message="KeyError x", category="pipeline", procedure="b")
    assert g1 != g2


def test_khop_loi_da_biet():
    issues = [{"id": 1, "match": r"khong thay nut tiep tuc", "procedure": "khai-sinh", "category": None},
              {"id": 2, "match": r"timeout", "procedure": None, "category": None}]
    assert match_known(issues, code=None, message="Không thấy nút Tiếp tục", procedure="khai-sinh")["id"] == 1
    assert match_known(issues, code=None, message="Không thấy nút Tiếp tục", procedure="khai-tu") is None
    assert match_known(issues, code=None, message="LLM timeout", procedure="x")["id"] == 2
    broken = [{"id": 3, "match": "(((", "procedure": None, "category": None}]
    assert match_known(broken, code=None, message="a ((( b", procedure=None)["id"] == 3


# ── nạp kho → nhóm ───────────────────────────────────────────────────────────
def _fill(vault):
    for i, unit in enumerate(("Xã Thử Một", "Xã Thử Hai", "Phường Thử Ba")):
        vault.add(request_bundle(f"req_a{i}", unit=unit, status="error", errors=[f"LLM timeout sau {30 + i}s"]))
    vault.add(request_bundle("req_ok", status="ok"))
    vault.add(request_bundle("req_nf", not_found=["nksHoTen", "nksNgaySinh"]))
    frame = vault.blob(gz('<!DOCTYPE html><html><head><title>t</title></head><body onload="x()">'
                          '<script>alert(1)</script><input value="Thử"></body></html>'))
    shot = vault.blob(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
    vault.add({"v": 1, "type": "page_snapshot", "id": "snap1", "conversation_id": "conv1", "dossier_id": "conv1",
               "procedure": "khai-sinh", "experience": "handfree", "unit": {"name": "Xã Thử Một"},
               "snapshot": {"seq": 3, "trigger": "error", "at": 1765700000000, "url": "https://dichvucong.gov.vn/p/x",
                            "page": {"wizardStep": 2}, "extVersion": "1.22.3",
                            "frames": [{"n": 0, "url": "https://dichvucong.gov.vn/p/x", "sha256": frame, "size": 10}]},
               "steplog": [{"t": 1, "src": "console", "level": "error", "detail": "Không tìm thấy ô nksHoTen"}],
               "files": [{"sha256": frame, "role": "page_frame"}, {"sha256": shot, "role": "screenshot"}]})
    vault.add({"v": 1, "type": "conversation", "id": "conv1", "conversation_id": "conv1", "procedure": "khai-sinh",
               "unit": {"name": "Xã Thử Một"},
               "turns": [{"kind": "client", "type": "js_error", "detail": "TypeError: a is undefined", "at": "x"},
                         {"kind": "client", "type": "js_error", "detail": "TypeError: a is undefined", "at": "y"},
                         {"kind": "turn", "text": "xin chào"}]})
    return frame, shot


def test_nap_kho_gom_nhom_va_dot_bien(settings, vault):
    _fill(vault)
    state, v = State(settings.state_dir), Vault(settings.vault_dir)
    written = cases.ingest(state, v, scan_days=3)
    assert written == 3 + 1 + 1 + 1  # 3 timeout, 1 notFound, 1 bản chụp lỗi, 1 lỗi JS (trùng bỏ)
    assert cases.ingest(state, v, scan_days=3) == 0  # quét tiếp không đọc lại gói cũ
    out = cases.groups(state)
    infra_group = next(g for g in out["items"] if g["category"] == "infra")
    assert infra_group["count"] == 3 and infra_group["units"] == 3
    assert infra_group["spike"] is True  # 3 đơn vị trong 30 phút
    assert infra_group["servers"] == "llm-a"
    assert {g["category"] for g in out["items"]} == {"infra", "fill", "portal", "extension"}


def test_ket_luan_va_loc(settings, vault):
    _fill(vault)
    state = State(settings.state_dir)
    cases.ingest(state, Vault(settings.vault_dir), scan_days=3)
    fp = next(g["fp"] for g in cases.groups(state)["items"] if g["category"] == "infra")
    state.set_verdict(fp, "nv1", verdict="infra", status="done", note="máy LLM quá tải")
    assert all(g["fp"] != fp for g in cases.groups(state, status="open")["items"])
    assert [g["fp"] for g in cases.groups(state, verdict="infra")["items"]] == [fp]
    detail = cases.group_detail(state, fp)
    assert detail["group"]["verdict"] == "infra" and len(detail["units"]) == 3


def test_dong_thoi_gian_ho_so(settings, vault):
    _fill(vault)
    state, v = State(settings.state_dir), Vault(settings.vault_dir)
    cases.ingest(state, v, scan_days=3)
    tl = cases.timeline(state, v, conversation_id="conv1")
    assert len(tl["snapshots"]) == 1 and tl["snapshots"][0]["screenshot"]
    assert {i["kind"] for i in tl["incidents"]} == {"page:error", "client:js_error"}


# ── API ──────────────────────────────────────────────────────────────────────
def _client(settings):
    app = build(settings, start_scanner=False)
    st = app.state.support["state"]
    st.create_user("quantri", "matkhau-thu-1", "admin", "Quản trị thử")
    st.create_user("nhanvien", "matkhau-thu-2", "staff")
    return TestClient(app), app


def _login(client, user="quantri", pw="matkhau-thu-1"):
    r = client.post("/api/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text


def test_api_can_dang_nhap_va_quyen(settings):
    client, _ = _client(settings)
    assert client.get("/api/groups").status_code == 401
    assert client.post("/api/login", json={"username": "quantri", "password": "sai"}).status_code == 401
    _login(client, "nhanvien", "matkhau-thu-2")
    assert client.get("/api/groups").status_code == 200
    assert client.get("/api/users").status_code == 403


def test_api_ban_chup_khong_chay_script(settings, vault):
    frame, shot = _fill(vault)
    client, app = _client(settings)
    cases.ingest(app.state.support["state"], app.state.support["vault"], 3)
    _login(client)
    snap_bundle = next(r["bundle_id"] for r in cases.timeline(app.state.support["state"], app.state.support["vault"],
                                                               conversation_id="conv1")["snapshots"])
    detail = client.get(f"/api/snapshots/{snap_bundle}").json()
    assert detail["trigger"] == "error" and detail["screenshots"] == [shot]
    html = client.get(f"/api/snapshots/{snap_bundle}/frames/0")
    assert html.status_code == 200
    assert "<script>" not in html.text and "onload" not in html.text and 'value="Thử"' in html.text
    assert "script-src 'none'" in html.headers["content-security-policy"]
    assert client.get(f"/api/blobs/{snap_bundle}/{shot}").headers["content-type"] == "image/png"
    # Tệp không thuộc gói → không trả
    assert client.get(f"/api/blobs/{snap_bundle}/{'0' * 64}").status_code == 404


def test_sanitize_frame_chen_csp():
    out = sanitize_frame("<html><head></head><body><img src=x onerror=alert(1)><script src=a.js></script></body></html>")
    assert "onerror" not in out and "<script" not in out and "Content-Security-Policy" in out


def test_api_loi_da_biet_gan_vao_nhom(settings, vault):
    _fill(vault)
    client, app = _client(settings)
    cases.ingest(app.state.support["state"], app.state.support["vault"], 3)
    _login(client)
    assert client.post("/api/known-issues", json={"title": "LLM quá tải", "match": "(((x"}).status_code == 400
    r = client.post("/api/known-issues", json={"title": "LLM quá tải giờ cao điểm", "match": r"llm timeout",
                                               "reply": "Máy chủ đang quá tải, vui lòng thử lại sau 1 phút."})
    assert r.status_code == 200
    groups = client.get("/api/groups").json()
    infra_group = next(g for g in groups["items"] if g["category"] == "infra")
    assert infra_group["knownIssue"]["title"] == "LLM quá tải giờ cao điểm"
    detail = client.get(f"/api/groups/{infra_group['fp']}").json()
    assert detail["suggestedMatch"].startswith("llm timeout")
    r = client.post(f"/api/groups/{infra_group['fp']}/verdict", json={"verdict": "infra", "status": "doing"})
    assert r.json()["status"] == "doing"


class FakeBackend:
    def __init__(self, items):
        self.items, self.patched = items, []

    def list_reports(self, date_from, page):
        return {"items": self.items if page == 1 else [], "total": len(self.items)}

    def patch_report(self, report_id, status, note):
        self.patched.append((report_id, status, note))
        item = next(i for i in self.items if i["id"] == report_id)
        return {**item, "status": status, "notbugNote": note}


def test_dong_bo_bao_loi_va_tu_tra_loi(settings):
    state = State(settings.state_dir)
    state.save_known_issue({"title": "Phiên VNeID hết hạn", "match": "dang nhap lai", "procedure": None,
                            "category": "session", "reply": "Anh/chị đăng nhập lại VNeID rồi làm tiếp.",
                            "status": "open", "auto_reply": 1}, "nv1")
    items = [{"id": "b1", "code": "XA-1", "title": "Bắt đăng nhập lại liên tục", "text": "", "status": "new",
              "createdAt": "2026-12-14T01:00:00Z", "dossier": {"dossierId": "conv1"}},
             {"id": "b2", "code": "XA-2", "title": "Ô ngày sinh điền sai", "text": "", "status": "new",
              "createdAt": "2026-12-14T02:00:00Z"}]
    backend = FakeBackend(items)
    out = bugsync.sync(state, backend, days=3)
    assert out == {"fetched": 2, "autoReplied": 1}
    assert backend.patched == [("b1", "notbug", "Anh/chị đăng nhập lại VNeID rồi làm tiếp.")]
    rows = {r["id"]: r for r in bugsync.list_local(state)}
    assert rows["b1"]["replied_by"] == "tự động" and rows["b1"]["dossier_id"] == "conv1"
    assert rows["b2"]["replied_at"] is None and rows["b2"]["suggestion"]
    bugsync.sync(state, backend, days=3)  # đồng bộ lại không trả lời lần hai
    assert len(backend.patched) == 1


def test_ha_tang_canh_bao_va_dong(settings):
    state = State(settings.state_dir)
    infra.push_metrics(state, settings, {"host": "may-thu", "cpu": 97, "ram": 40, "gpu": 50,
                                         "containers": [{"name": "app", "state": "running"}]})
    assert [a["key"] for a in infra.alerts(state, open_only=True)] == ["metric:may-thu:cpu"]
    infra.push_metrics(state, settings, {"host": "may-thu", "cpu": 20, "ram": 40,
                                         "containers": [{"name": "app", "state": "exited"}]})
    assert [a["key"] for a in infra.alerts(state, open_only=True)] == ["containers:may-thu"]
    settings.health_targets = [("be", "http://x/healthz")]
    infra.poll_health(state, settings, checker=lambda url: (False, 10, "refused"))
    assert not any(a["key"] == "health:be" for a in infra.alerts(state, open_only=True))  # lần lỗi đầu chưa báo
    infra.poll_health(state, settings, checker=lambda url: (False, 10, "refused"))
    assert any(a["key"] == "health:be" for a in infra.alerts(state, open_only=True))
    infra.poll_health(state, settings, checker=lambda url: (True, 50, None))
    assert not any(a["key"] == "health:be" for a in infra.alerts(state, open_only=True))
    summary = infra.summary(state, settings)
    assert summary["hosts"][0]["host"] == "may-thu" and summary["targets"][0]["uptime"] is not None


def test_api_day_so_lieu_can_token(settings):
    client, _ = _client(settings)
    assert client.post("/api/infra/push", json={"host": "a"}).status_code == 401
    r = client.post("/api/infra/push", json={"host": "a", "cpu": 10}, headers={"Authorization": "Bearer tok-thu"})
    assert r.status_code == 200
