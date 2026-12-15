"""Mục Giám sát: đo liên tục, cảnh báo sau 2 lần đo lỗi liên tiếp (demo: ngay), chuyển bậc người trực, nhận xử lý."""
import importlib
from datetime import datetime, timedelta, timezone

import pytest

import monitor

OK = {"group": "backend", "name": "Backend trợ lý nhân dân", "host": "be:1", "ok": True, "ms": 50, "slow": False, "detail": ""}
DOWN = {**OK, "ok": False, "detail": "ConnectError"}


class Seq:
    def __init__(self, *samples):
        self.samples = list(samples)

    def __call__(self):
        return self.samples.pop(0)


def sample(*services, host=None, gpu=(), vllm=()):
    return {"services": list(services), "host": host, "gpu": list(gpu), "vllm": list(vllm)}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    sent = []
    monkeypatch.delenv("MONITOR_WEBHOOK_URL", raising=False)
    monkeypatch.setenv("MONITOR_ONCALL", "Minh,Đạt,Thiết")
    monkeypatch.setenv("MONITOR_ESCALATE_MIN", "15")
    monkeypatch.setattr(monitor, "notify", sent.append)
    return sent


def test_canh_bao_sau_hai_lan_do_loi_lien_tiep_roi_tu_dong(tmp_path, _env):
    m = monitor.Monitor(tmp_path / "monitor.json", Seq(sample(DOWN), sample(OK), sample(DOWN), sample(DOWN), sample(OK)))
    m.tick()
    assert m.view()["open"] == [], "một lần lỗi có thể do mạng chập chờn: chưa báo"
    m.tick()
    m.tick()
    assert m.view()["open"] == []
    m.tick()
    alert = m.view()["open"][0]
    assert alert["level"] == "down" and alert["who"] == "Minh" and "không trả lời" in alert["title"]
    assert _env[-1].startswith("[NGHIÊM TRỌNG]") and "Minh" in _env[-1]
    m.tick()
    view = m.view()
    assert view["open"] == [] and view["closed"][0]["closedAt"] and _env[-1].startswith("[Đã hết]")
    # Lưu ra file: khởi động lại dịch vụ vẫn còn lịch sử + cảnh báo
    again = monitor.Monitor(tmp_path / "monitor.json", Seq())
    assert len(again.view()["history"]) == 5 and again.view()["closed"][0]["key"] == alert["key"]


def test_che_do_demo_bao_ngay_va_chuyen_bac_nhanh(tmp_path, _env):
    m = monitor.Monitor(tmp_path / "monitor.json", Seq(sample(DOWN), sample(DOWN), sample(DOWN)))
    m.set_demo(True)
    assert m.view()["intervalS"] == 60 and m.view()["escalateMin"] == 5
    m.tick()
    alert = m.alerts[-1]
    assert alert["demo"] and m.view()["open"][0]["who"] == "Minh"
    alert["openedAt"] = (datetime.now(timezone.utc) - timedelta(minutes=6)).isoformat()
    m.tick()
    assert m.view()["open"][0]["who"] == "Đạt" and _env[-1].startswith("[Chuyển bậc]")
    m.ack(alert["id"], "Đạt")
    alert["openedAt"] = (datetime.now(timezone.utc) - timedelta(minutes=60)).isoformat()
    m.tick()
    assert m.view()["open"][0]["who"] == "Đạt", "đã có người nhận thì không chuyển bậc nữa"
    assert m.view()["open"][0]["ackBy"] == "Đạt"
    with pytest.raises(KeyError):
        m.ack("khong-co", "x")


def test_quy_tac_tai_may_gpu_hang_cho_vllm():
    found = monitor.problems(sample(
        {**OK, "slow": True, "ms": 3500},
        host={"load1": 9, "load5": 20, "cores": 8, "memPct": 95, "diskPct": 50},
        gpu=[{"index": 0, "name": "GPU", "util": 99, "memPct": 97, "temp": 88}],
        vllm=[{"name": "LLM máy chính", "running": 8, "waiting": 12, "cachePct": 90}]))
    assert set(found) == {"svc:backend:be:1", "host:load", "host:memPct", "gpu:0:mem", "gpu:0:temp", "vllm:LLM máy chính"}
    assert found["svc:backend:be:1"]["level"] == "warn" and "3.5 giây" in found["svc:backend:be:1"]["detail"]
    assert monitor.problems(sample(OK, host={"load5": 1, "cores": 8, "memPct": 40, "diskPct": 40})) == {}


def test_doc_metrics_vllm_ca_ban_cu_va_moi():
    text = """# HELP x
vllm:num_requests_running{model_name="m"} 3.0
vllm:num_requests_waiting{model_name="m"} 7.0
vllm:kv_cache_usage_perc{model_name="m"} 0.42
"""
    assert monitor.parse_vllm(text) == {"running": 3.0, "waiting": 7.0, "cachePct": 42.0}
    assert monitor.parse_vllm("vllm:gpu_cache_usage_perc 0.5")["cachePct"] == 50.0
    assert monitor.parse_vllm("không phải metrics") == {}


def test_api_giam_sat(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    server = importlib.import_module("server")
    server.app.dependency_overrides[server.require_operator] = lambda: {"username": "xem", "name": "Minh", "role": "super_admin"}
    fake = monitor.Monitor(tmp_path / "m.json", Seq(sample(DOWN), sample(DOWN)))
    monkeypatch.setattr(server, "MONITOR", fake)
    client = TestClient(server.app)
    try:
        body = client.get("/agent-api/monitor").json()
        assert body["history"] == [] and body["oncall"] == ["Minh", "Đạt", "Thiết"] and not body["demo"]
        assert client.post("/agent-api/monitor/demo", json={"on": True}).json()["demo"] is True
        assert client.post("/agent-api/monitor/demo", json={"on": "co"}).status_code == 422
        fake.tick()
        alert = client.get("/agent-api/monitor").json()["open"][0]
        brief = client.get("/agent-api/monitor", params={"brief": 1}).json()
        assert set(brief) == {"demo", "open", "lastAt", "running"} and brief["open"][0]["id"] == alert["id"]
        acked = client.post(f"/agent-api/monitor/alerts/{alert['id']}/ack").json()
        assert acked["open"][0]["ackBy"] == "Minh"
        assert client.post("/agent-api/monitor/alerts/khong-co/ack").status_code == 404
    finally:
        server.app.dependency_overrides.clear()
