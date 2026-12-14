"""Luồng nền: quét kho, đồng bộ báo lỗi, gọi /healthz, kiểm máy mất liên lạc, báo nhóm lỗi tăng vọt, dọn dữ liệu cũ."""
from __future__ import annotations

import logging
import threading
import time

from app import bugsync, cases, infra
from app.config import Settings
from app.state import State
from app.vault import Vault

logger = logging.getLogger("support.scanner")


class Scanner:
    def __init__(self, settings: Settings, state: State, vault: Vault, backend: bugsync.Backend | None) -> None:
        self.s, self.state, self.vault, self.backend = settings, state, vault, backend
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last: dict[str, float] = {}
        self.status: dict[str, dict] = {}

    def _due(self, name: str, every: int) -> bool:
        t = time.monotonic()
        if t - self._last.get(name, 0) >= every:
            self._last[name] = t
            return True
        return False

    def _run(self, name: str, fn) -> None:
        started = time.monotonic()
        try:
            result = fn()
            self.status[name] = {"ok": True, "at": time.time(), "ms": int((time.monotonic() - started) * 1000),
                                 "result": result}
        except Exception as exc:  # noqa: BLE001 — luồng nền không được chết vì một lần lỗi.
            logger.warning("%s lỗi: %s", name, exc)
            self.status[name] = {"ok": False, "at": time.time(), "error": str(exc)[:300]}

    def spikes(self) -> int:
        fps = cases.spike_fps(self.state, self.s.spike_minutes, self.s.spike_units)
        for fp in fps:
            detail = cases.group_detail(self.state, fp, limit=1)
            if detail and detail["group"]["status"] != "done":
                g = detail["group"]
                infra.raise_alert(self.state, self.s, f"spike:{fp}", "warning",
                                  f"Lỗi lặp ở nhiều đơn vị ({g['categoryLabel']}): {g['message'][:160]}")
        with self.state.db() as db:
            open_keys = [r["key"] for r in db.execute("SELECT key FROM alerts WHERE key LIKE 'spike:%' "
                                                     "AND resolved_at IS NULL")]
        for key in open_keys:
            if key.split(":", 1)[1] not in fps:
                infra.resolve_alert(self.state, self.s, key)
        return len(fps)

    def tick(self) -> None:
        if self._due("ingest", self.s.scan_interval):
            self._run("ingest", lambda: cases.ingest(self.state, self.vault, self.s.scan_days))
            self._run("spikes", self.spikes)
        if self.backend and self._due("bugs", self.s.bug_sync_interval):
            self._run("bugs", lambda: bugsync.sync(self.state, self.backend, self.s.scan_days))
        if self.s.health_targets and self._due("health", self.s.health_interval):
            self._run("health", lambda: infra.poll_health(self.state, self.s))
        if self._due("stale", 60):
            self._run("stale", lambda: infra.check_stale(self.state, self.s))
        if self._due("prune", 3600):
            self._run("prune", lambda: infra.prune(self.state, self.s.keep_days))

    def start(self) -> None:
        if self._thread:
            return

        def loop() -> None:
            while not self._stop.is_set():
                self.tick()
                self._stop.wait(5)

        self._thread = threading.Thread(target=loop, name="support-scanner", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
