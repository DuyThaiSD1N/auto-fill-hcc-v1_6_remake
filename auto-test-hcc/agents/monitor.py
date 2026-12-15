"""Giám sát hạ tầng liên tục cho hệ thống support (mục "Giám sát" của web 12008).

Mỗi 5 phút (chế độ demo: mỗi phút) đo lại các máy mà nút "Kiểm tra server" đang đo — backend trợ lý nhân dân, OCR, LLM —
cộng tải máy chủ (load, RAM, ổ đĩa: chỉ khi backend chạy cùng máy với dịch vụ agent), GPU (nvidia-smi nếu có) và hàng chờ
vLLM (`/metrics` của các máy LLM). Lưu 288 lần đo gần nhất (một ngày ở nhịp 5 phút) vào runs/monitor.json.

Cảnh báo: một vấn đề lặp lại 2 lần đo liên tiếp mới mở cảnh báo (demo: ngay lần đầu) để không báo nhầm vì mạng chập chờn.
Cảnh báo mở mà chưa ai nhận thì chuyển bậc theo danh sách người trực (`MONITOR_ONCALL`, mặc định Minh → Đạt → Thiết), mỗi
bậc `MONITOR_ESCALATE_MIN` phút (demo: chia 3). Có `MONITOR_WEBHOOK_URL` thì gửi tin JSON {"text": …} mỗi lần mở / chuyển
bậc / hết lỗi (Slack, Google Chat, cầu nối Telegram…). Không ghi địa chỉ máy hay token vào code.

Không đổi gì trên các máy được đo: chỉ đọc.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import httpx

logger = logging.getLogger(__name__)

HISTORY = 288
INTERVAL_S = 300
DEMO_INTERVAL_S = 60
STREAK = 2
CLOSED_KEEP = 50
LOAD_PER_CORE = 1.5
MEM_PCT = 90
DISK_PCT = 90
GPU_MEM_PCT = 95
GPU_TEMP_C = 85
VLLM_WAITING = 5

_METRIC = re.compile(r"^(vllm:[a-z_]+)(?:\{[^}]*\})?\s+([0-9.eE+-]+)$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _minutes_since(iso: str) -> float:
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds() / 60
    except (TypeError, ValueError):
        return 0.0


def oncall() -> list[str]:
    raw = os.environ.get("MONITOR_ONCALL", "Minh,Đạt,Thiết")
    return [name.strip() for name in raw.split(",") if name.strip()]


def escalate_minutes(demo: bool) -> float:
    try:
        step = float(os.environ.get("MONITOR_ESCALATE_MIN", "15"))
    except ValueError:
        step = 15.0
    return max(1.0, step / 3 if demo else step)


# ---- số liệu máy ------------------------------------------------------------------------------------------------------

def host_metrics() -> dict | None:
    """Tải máy đang chạy dịch vụ agent (Linux). Windows / máy không có /proc thì None."""
    if not hasattr(os, "getloadavg"):
        return None
    try:
        load1, load5, _ = os.getloadavg()
    except OSError:
        return None
    cores = os.cpu_count() or 1
    mem_pct = None
    try:
        info = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, _, value = line.partition(":")
            info[key] = int(value.split()[0])
        if info.get("MemTotal"):
            mem_pct = round(100 * (1 - info.get("MemAvailable", 0) / info["MemTotal"]), 1)
    except (OSError, ValueError):
        pass
    disk = shutil.disk_usage("/")
    return {"load1": round(load1, 2), "load5": round(load5, 2), "cores": cores, "memPct": mem_pct,
            "diskPct": round(100 * disk.used / disk.total, 1) if disk.total else None}


def gpu_metrics() -> list[dict]:
    if not shutil.which("nvidia-smi"):
        return []
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    gpus = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != 6:
            continue
        try:
            used, total = float(parts[3]), float(parts[4])
            gpus.append({"index": int(parts[0]), "name": parts[1], "util": float(parts[2]),
                         "memPct": round(100 * used / total, 1) if total else None, "temp": float(parts[5])})
        except ValueError:
            continue
    return gpus


def parse_vllm(text: str) -> dict:
    """Các số đáng xem của `/metrics` vLLM: đang chạy, đang chờ, KV cache (bản cũ gọi gpu_cache)."""
    values: dict[str, float] = {}
    for line in text.splitlines():
        m = _METRIC.match(line.strip())
        if m:
            values[m.group(1)] = values.get(m.group(1), 0.0) + float(m.group(2))
    if not values:
        return {}
    cache = values.get("vllm:kv_cache_usage_perc", values.get("vllm:gpu_cache_usage_perc"))
    return {"running": values.get("vllm:num_requests_running"), "waiting": values.get("vllm:num_requests_waiting"),
            "cachePct": round(cache * 100, 1) if cache is not None else None}


def vllm_metrics(name: str, url: str, key: str = "") -> dict | None:
    base = re.sub(r"/v1/?$", "", url.rstrip("/"))
    try:
        response = httpx.get(f"{base}/metrics", timeout=5, verify=False,
                             headers={"Authorization": f"Bearer {key}"} if key else None)
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None
    found = parse_vllm(response.text)
    return {"name": name, **found} if found else None


# ---- quy tắc cảnh báo ---------------------------------------------------------------------------------------------------

def problems(sample: dict) -> dict[str, dict]:
    """Các vấn đề của một lần đo: khoá ổn định → {level: down/warn, title, detail}."""
    found: dict[str, dict] = {}
    for s in sample.get("services") or []:
        key = f"svc:{s['group']}:{s['host']}"
        if not s.get("ok"):
            found[key] = {"level": "down", "group": s["group"], "title": f"{s['name']} không trả lời",
                          "detail": s.get("detail") or ""}
        elif s.get("slow"):
            found[key] = {"level": "warn", "group": s["group"], "title": f"{s['name']} chậm",
                          "detail": f"Trả lời sau {s['ms'] / 1000:.1f} giây."}
    host = sample.get("host") or {}
    if host.get("load5") is not None and host["load5"] > LOAD_PER_CORE * host.get("cores", 1):
        found["host:load"] = {"level": "warn", "group": "may", "title": "Máy chủ quá tải CPU",
                              "detail": f"Load 5 phút {host['load5']} trên {host['cores']} nhân."}
    for k, limit, label in (("memPct", MEM_PCT, "RAM"), ("diskPct", DISK_PCT, "Ổ đĩa")):
        if host.get(k) is not None and host[k] >= limit:
            found[f"host:{k}"] = {"level": "warn", "group": "may", "title": f"{label} máy chủ gần đầy",
                                  "detail": f"Đã dùng {host[k]}%."}
    for g in sample.get("gpu") or []:
        if g.get("memPct") is not None and g["memPct"] >= GPU_MEM_PCT:
            found[f"gpu:{g['index']}:mem"] = {"level": "warn", "group": "gpu", "title": f"GPU {g['index']} đầy bộ nhớ",
                                              "detail": f"{g['name']}: {g['memPct']}%."}
        if g.get("temp") is not None and g["temp"] >= GPU_TEMP_C:
            found[f"gpu:{g['index']}:temp"] = {"level": "warn", "group": "gpu", "title": f"GPU {g['index']} quá nóng",
                                               "detail": f"{g['name']}: {g['temp']:.0f}°C."}
    for v in sample.get("vllm") or []:
        if (v.get("waiting") or 0) >= VLLM_WAITING:
            found[f"vllm:{v['name']}"] = {"level": "warn", "group": "llm", "title": f"{v['name']} dồn hàng chờ",
                                          "detail": f"{v['waiting']:.0f} yêu cầu đang chờ, {v.get('running') or 0:.0f} đang chạy."}
    return found


class Monitor:
    def __init__(self, path: Path, measure: Callable[[], dict]) -> None:
        """measure() trả một lần đo {services, host, gpu, vllm}; tách ra để test không gọi mạng."""
        self.path = path
        self.measure = measure
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self.demo = False
        self.history: deque = deque(maxlen=HISTORY)
        self.alerts: list[dict] = []
        self.streak: dict[str, int] = {}
        self.last_error = ""
        self._load()

    # -- lưu / nạp
    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.demo = bool(data.get("demo"))
        self.history.extend(data.get("history") or [])
        self.alerts = [a for a in data.get("alerts") or [] if isinstance(a, dict)]
        self.streak = {k: int(v) for k, v in (data.get("streak") or {}).items()}

    def _save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps({"demo": self.demo, "history": list(self.history), "alerts": self.alerts,
                                       "streak": self.streak}, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            logger.exception("monitor: không ghi được %s", self.path)

    @property
    def interval(self) -> int:
        return DEMO_INTERVAL_S if self.demo else INTERVAL_S

    # -- vòng đo
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="monitor", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while True:
            try:
                self.tick()
            except Exception as reason:  # noqa: BLE001 — luồng nền không được chết
                self.last_error = f"{type(reason).__name__}: {reason}"[:300]
                logger.exception("monitor: lần đo lỗi")
            self._wake.wait(self.interval)
            self._wake.clear()

    def check_now(self) -> None:
        """Nút "Đo ngay": đo trong luồng nền, không giữ request."""
        if self._thread and self._thread.is_alive():
            self._wake.set()
        else:
            threading.Thread(target=self.tick, name="monitor-once", daemon=True).start()

    def tick(self) -> dict:
        sample = {"at": _now(), **self.measure()}
        with self._lock:
            self.history.append(sample)
            notes = self._evaluate(problems(sample))
            self.last_error = ""
            self._save()
        for text in notes:
            notify(text)
        return sample

    def _evaluate(self, found: dict[str, dict]) -> list[str]:
        """Cập nhật chuỗi lặp + cảnh báo; trả các câu cần gửi đi."""
        notes: list[str] = []
        need = 1 if self.demo else STREAK
        for key in list(self.streak):
            if key not in found:
                del self.streak[key]
        for key, issue in found.items():
            self.streak[key] = self.streak.get(key, 0) + 1
            alert = self._open(key)
            if alert:
                alert.update(level=issue["level"], title=issue["title"], detail=issue["detail"], lastAt=_now())
            elif self.streak[key] >= need:
                alert = {"id": f"{int(time.time() * 1000)}-{len(self.alerts)}", "key": key, "group": issue["group"],
                         "level": issue["level"], "title": issue["title"], "detail": issue["detail"],
                         "openedAt": _now(), "lastAt": _now(), "closedAt": None, "ackBy": None, "ackAt": None,
                         "step": 0, "demo": self.demo}
                self.alerts.append(alert)
                notes.append(f"[{'NGHIÊM TRỌNG' if issue['level'] == 'down' else 'Cảnh báo'}] {issue['title']}. "
                             f"{issue['detail']} Người trực: {self._who(alert)}.")
        for alert in self.alerts:
            if alert["closedAt"]:
                continue
            if alert["key"] not in found:
                alert["closedAt"] = _now()
                notes.append(f"[Đã hết] {alert['title']}.")
                continue
            if not alert["ackBy"]:
                step = min(len(oncall()) - 1, int(_minutes_since(alert["openedAt"]) // escalate_minutes(self.demo)))
                if step > alert["step"]:
                    alert["step"] = step
                    notes.append(f"[Chuyển bậc] {alert['title']} chưa ai nhận sau "
                                 f"{_minutes_since(alert['openedAt']):.0f} phút. Chuyển cho {self._who(alert)}.")
        open_ = [a for a in self.alerts if not a["closedAt"]]
        closed = [a for a in self.alerts if a["closedAt"]][-CLOSED_KEEP:]
        self.alerts = closed + open_
        return notes

    def _open(self, key: str) -> dict | None:
        return next((a for a in self.alerts if a["key"] == key and not a["closedAt"]), None)

    @staticmethod
    def _who(alert: dict) -> str:
        people = oncall()
        return people[min(alert.get("step", 0), len(people) - 1)] if people else "chưa cấu hình"

    # -- thao tác của người
    def set_demo(self, on: bool) -> None:
        with self._lock:
            self.demo = on
            self._save()
        self._wake.set()  # nhịp đo mới có hiệu lực ngay

    def ack(self, alert_id: str, by: str) -> dict:
        with self._lock:
            alert = next((a for a in self.alerts if a["id"] == alert_id), None)
            if alert is None:
                raise KeyError(alert_id)
            if not alert["ackBy"]:
                alert["ackBy"], alert["ackAt"] = by, _now()
                self._save()
        notify(f"[Đã nhận] {by} nhận xử lý: {alert['title']}.")
        return alert

    def view(self) -> dict:
        with self._lock:
            history = list(self.history)
            alerts = [{**a, "who": self._who(a)} for a in self.alerts]
        return {"demo": self.demo, "intervalS": self.interval, "lastAt": history[-1]["at"] if history else None,
                "latest": history[-1] if history else None, "history": history,
                "open": [a for a in alerts if not a["closedAt"]][::-1],
                "closed": [a for a in alerts if a["closedAt"]][::-1][:20],
                "oncall": oncall(), "escalateMin": escalate_minutes(self.demo),
                "webhook": bool(os.environ.get("MONITOR_WEBHOOK_URL")), "running": bool(self._thread and self._thread.is_alive()),
                "error": self.last_error}


def notify(text: str) -> None:
    url = os.environ.get("MONITOR_WEBHOOK_URL", "").strip()
    if not url:
        logger.info("monitor: %s", text)
        return
    try:
        httpx.post(url, json={"text": f"Trợ lý nhân dân · {text}"}, timeout=10)
    except httpx.HTTPError:
        logger.warning("monitor: không gửi được tin cảnh báo")
