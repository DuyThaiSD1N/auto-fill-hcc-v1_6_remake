"""Giám sát hạ tầng: gọi /healthz các máy chủ, nhận số liệu CPU / RAM / GPU / đĩa do ``agent/report_metrics.py``
đẩy lên, mở / đóng cảnh báo và báo Telegram (nếu cấu hình)."""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta
from typing import Any

from app.config import Settings
from app.state import State, dumps, iso, now, rows

logger = logging.getLogger("support.infra")

_METRIC_FIELDS = ("cpu", "ram", "disk", "gpu", "gpu_mem", "load1")
_HOST_MAX = 64


def _num(value: Any) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) < 1e9 else None


# ── cảnh báo ──────────────────────────────────────────────────────────────────
def _notify(settings: Settings, text: str) -> None:
    if not (settings.telegram_token and settings.telegram_chat):
        return
    body = urllib.parse.urlencode({"chat_id": settings.telegram_chat, "text": text[:3500]}).encode()
    url = f"https://api.telegram.org/bot{settings.telegram_token}/sendMessage"
    try:
        urllib.request.urlopen(urllib.request.Request(url, data=body, method="POST"), timeout=10).read()
    except (urllib.error.URLError, TimeoutError) as exc:
        logger.warning("gửi Telegram lỗi: %s", exc)


def raise_alert(state: State, settings: Settings, key: str, level: str, message: str) -> bool:
    """Mở cảnh báo nếu chưa mở. Trả True khi vừa mở mới."""
    with state.db() as db:
        open_row = db.execute("SELECT id FROM alerts WHERE key=? AND resolved_at IS NULL", (key,)).fetchone()
        if open_row:
            db.execute("UPDATE alerts SET message=? WHERE id=?", (message, open_row["id"]))
            return False
        db.execute("INSERT INTO alerts(key, level, message, at, notified) VALUES(?,?,?,?,0)",
                   (key, level, message, iso()))
    _notify(settings, f"[{level.upper()}] {message}")
    return True


def resolve_alert(state: State, settings: Settings, key: str) -> bool:
    with state.db() as db:
        row = db.execute("SELECT id, message FROM alerts WHERE key=? AND resolved_at IS NULL", (key,)).fetchone()
        if not row:
            return False
        db.execute("UPDATE alerts SET resolved_at=? WHERE id=?", (iso(), row["id"]))
    _notify(settings, f"[ĐÃ ỔN] {row['message']}")
    return True


def alerts(state: State, *, open_only: bool = False, limit: int = 100) -> list[dict]:
    where = "WHERE resolved_at IS NULL" if open_only else ""
    with state.db() as db:
        return rows(db.execute(f"SELECT * FROM alerts {where} ORDER BY at DESC LIMIT ?", (limit,)))


# ── /healthz ──────────────────────────────────────────────────────────────────
def check_target(url: str, timeout: float = 10) -> tuple[bool, int, str | None]:
    started = time.monotonic()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "support-hcc"}),
                                    timeout=timeout) as resp:
            body = resp.read(4096)
            ms = int((time.monotonic() - started) * 1000)
            try:
                ok = json.loads(body or b"{}").get("ok", True) is not False
            except (ValueError, AttributeError):
                ok = True
            return ok, ms, None if ok else "healthz trả ok=false"
    except urllib.error.HTTPError as exc:
        return False, int((time.monotonic() - started) * 1000), f"HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return False, int((time.monotonic() - started) * 1000), str(getattr(exc, "reason", exc))[:200]


def poll_health(state: State, settings: Settings, checker=check_target) -> list[dict]:
    out = []
    for name, url in settings.health_targets:
        ok, ms, error = checker(url)
        with state.db() as db:
            db.execute("INSERT INTO health(target, at, ok, ms, error) VALUES(?,?,?,?,?)",
                       (name, iso(), 1 if ok else 0, ms, error))
            last = rows(db.execute("SELECT ok FROM health WHERE target=? ORDER BY at DESC LIMIT 2", (name,)))
        key = f"health:{name}"
        if len(last) == 2 and not any(r["ok"] for r in last):
            raise_alert(state, settings, key, "critical", f"{name} không trả lời /healthz: {error}")
        elif ok and ms > settings.health_slow_ms:
            raise_alert(state, settings, f"slow:{name}", "warning", f"{name} trả lời chậm {ms} ms")
        if ok:
            resolve_alert(state, settings, key)
            if ms <= settings.health_slow_ms:
                resolve_alert(state, settings, f"slow:{name}")
        out.append({"target": name, "ok": ok, "ms": ms, "error": error})
    return out


# ── số liệu máy ───────────────────────────────────────────────────────────────
def push_metrics(state: State, settings: Settings, payload: dict) -> dict:
    host = str(payload.get("host") or "").strip()[:_HOST_MAX]
    if not host:
        raise ValueError("thiếu host")
    values = {f: _num(payload.get(f)) for f in _METRIC_FIELDS}
    gpus = payload.get("gpus") if isinstance(payload.get("gpus"), list) else []
    extra = {"gpus": [{k: g.get(k) for k in ("index", "name", "util", "mem", "mem_used_mb", "mem_total_mb", "temp")}
                      for g in gpus[:16] if isinstance(g, dict)],
             "containers": [c for c in (payload.get("containers") or [])[:40] if isinstance(c, dict)],
             "label": str(payload.get("label") or "")[:80]}
    with state.db() as db:
        db.execute(f"INSERT INTO metrics(host, at, {', '.join(_METRIC_FIELDS)}, extra) VALUES(?,?,?,?,?,?,?,?,?)",
                   (host, iso(), *[values[f] for f in _METRIC_FIELDS], dumps(extra)))
    limits = {"cpu": settings.cpu_max, "ram": settings.ram_max, "disk": settings.disk_max,
              "gpu": settings.gpu_max, "gpu_mem": settings.gpu_mem_max}
    names = {"cpu": "CPU", "ram": "RAM", "disk": "Ổ đĩa", "gpu": "GPU", "gpu_mem": "Bộ nhớ GPU"}
    for field, limit in limits.items():
        v = values.get(field)
        key = f"metric:{host}:{field}"
        if v is not None and v >= limit:
            raise_alert(state, settings, key, "warning", f"{host}: {names[field]} {v:.0f}% (ngưỡng {limit:.0f}%)")
        elif v is not None:
            resolve_alert(state, settings, key)
    stopped = [c.get("name") for c in extra["containers"] if str(c.get("state") or "").lower() not in ("", "running")]
    key = f"containers:{host}"
    if stopped:
        raise_alert(state, settings, key, "critical", f"{host}: container không chạy: {', '.join(map(str, stopped))}")
    else:
        resolve_alert(state, settings, key)
    resolve_alert(state, settings, f"stale:{host}")
    return {"ok": True}


def check_stale(state: State, settings: Settings) -> None:
    cutoff = iso(now() - timedelta(seconds=settings.metrics_stale))
    with state.db() as db:
        hosts = rows(db.execute("SELECT host, MAX(at) AS at FROM metrics WHERE at >= ? GROUP BY host",
                                (iso(now() - timedelta(days=1)),)))
    for h in hosts:
        if h["at"] < cutoff:
            raise_alert(state, settings, f"stale:{h['host']}", "critical",
                        f"{h['host']}: không gửi số liệu từ {h['at'][:19].replace('T', ' ')} UTC")


def prune(state: State, keep_days: int) -> None:
    cutoff = iso(now() - timedelta(days=keep_days))
    with state.db() as db:
        db.execute("DELETE FROM health WHERE at < ?", (cutoff,))
        db.execute("DELETE FROM metrics WHERE at < ?", (cutoff,))
        db.execute("DELETE FROM alerts WHERE resolved_at IS NOT NULL AND resolved_at < ?", (cutoff,))


def summary(state: State, settings: Settings, hours: int = 6) -> dict:
    since = iso(now() - timedelta(hours=hours))
    with state.db() as db:
        health = rows(db.execute("SELECT target, at, ok, ms, error FROM health WHERE at >= ? ORDER BY at", (since,)))
        metrics = rows(db.execute("SELECT * FROM metrics WHERE at >= ? ORDER BY at", (since,)))
    targets = []
    for name, url in settings.health_targets:
        points = [h for h in health if h["target"] == name]
        last = points[-1] if points else None
        ok_n = sum(1 for p in points if p["ok"])
        targets.append({"name": name, "url": url, "last": last, "uptime": round(100 * ok_n / len(points), 1)
                        if points else None, "points": [{"at": p["at"], "ok": p["ok"], "ms": p["ms"]}
                                                       for p in points[-120:]]})
    hosts: dict[str, dict] = {}
    for m in metrics:
        extra = json.loads(m.get("extra") or "{}")
        h = hosts.setdefault(m["host"], {"host": m["host"], "points": []})
        h["last"] = {**{k: m[k] for k in ("at", *_METRIC_FIELDS)}, **extra}
        h["points"].append({k: m[k] for k in ("at", "cpu", "ram", "gpu", "gpu_mem")})
    for h in hosts.values():
        h["points"] = h["points"][-120:]
        h["stale"] = h["last"]["at"] < iso(now() - timedelta(seconds=settings.metrics_stale))
    return {"targets": targets, "hosts": sorted(hosts.values(), key=lambda h: h["host"]),
            "alerts": alerts(state, open_only=True), "recentAlerts": alerts(state, limit=30)}
