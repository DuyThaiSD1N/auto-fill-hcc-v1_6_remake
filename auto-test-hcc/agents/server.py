"""Dịch vụ agent, chạy trên máy host: python auto-test-hcc/agents/server.py

Phải chạy ngoài Docker vì cần claude, repo và docker. Web gọi vào qua nginx của test-fe (/agent-api/).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import mimetypes
import os
import queue
import re
import shutil
import statistics
import secrets
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import uvicorn
from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Request, Response, WebSocket
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, StrictBool, StrictFloat, StrictInt, field_validator

import browser
import claude_runner
import evidence
import lab
import monitor
import remote
import replay
import runner_hub
import verify
import workspace
from config import (
    PUBLISH_WEB,
    AGENTS_DIR, AUTH_BACKEND_URL, BACKEND_URL, DEFAULT_ROUNDS, DEFAULT_RUNS, GIT_REMOTE, HOST, MAX_ROUNDS, MAX_RUNS, PORT, RUNS,
    CASES, ROOT, SERVER_MODE, SLOT, SLOTS, USE_WORKSPACE, VNC_ENABLED, WORKSPACE_PUSH, account_role, roles_split, server_problems,
    backend_env, slot_backend, slot_cases,
)
import orchestrator
from orchestrator import Job, close_handoff, control_dir, now
from typing import Literal

_REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
_AUTH_TTL_S = 30
# Vé xem màn hình bot qua noVNC: cookie HttpOnly, nginx hỏi /agent-api/vnc-check trước khi cho qua /vnc/.
_VNC_COOKIE = "autotest_vnc"
_VNC_TTL_S = 8 * 3600

app = FastAPI(title="auto-test-hcc agents", docs_url=None, redoc_url=None, openapi_url=None)
_auth_cache: dict[str, tuple[float, dict]] = {}
_vnc_tickets: dict[str, float] = {}


def require_operator(authorization: str = Header("")) -> dict:
    """Dịch vụ này đọc giấy tờ thật và sửa được code → chỉ super_admin của backend (AUTH_BACKEND_URL)."""
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Thiếu access token")
    key = hashlib.sha256(authorization.encode()).hexdigest()
    hit = _auth_cache.get(key)
    if hit and time.monotonic() - hit[0] < _AUTH_TTL_S:
        return hit[1]
    try:
        response = httpx.get(f"{AUTH_BACKEND_URL}/auth/me", headers={"Authorization": authorization}, timeout=10)
    except httpx.HTTPError as reason:
        raise HTTPException(503, f"Không gọi được backend: {reason}") from reason
    if response.status_code == 401:
        raise HTTPException(401, "Phiên đăng nhập đã hết hạn")
    if response.status_code != 200:
        raise HTTPException(503, f"Backend trả HTTP {response.status_code} khi kiểm tra tài khoản")
    user = response.json()
    if user.get("role") != "super_admin":
        raise HTTPException(403, "Chỉ tài khoản super_admin mới dùng được web Auto test.")
    _auth_cache[key] = (time.monotonic(), user)
    return user


def role_of(user: dict) -> str:
    """Vai trong Agent tự sửa: 'dev' hoặc 'tester' (config.account_role theo tên đăng nhập)."""
    return account_role(user.get("username"))


def require_dev(user: dict = Depends(require_operator)) -> dict:
    """Cho agent sửa code, duyệt / hoàn tác bản sửa, nhận feedback của tester: chỉ tài khoản dev (bản sửa đạt được đẩy lên
    nhánh GitHub)."""
    if role_of(user) != "dev":
        raise HTTPException(403, "Tài khoản tester không cho agent sửa code: gửi feedback để dev nhận và sửa.")
    return user


_ACTIVE = ("queued", "running")
# Tester đã gửi feedback cho dev: ca nhả luồng, không chạy gì, chờ dev nhận (POST /claim) hoặc đóng.
_HANDOFF = "handoff"
# Tiến trình con không nhận Ctrl+C của cửa sổ dịch vụ, và sống tiếp khi dịch vụ tắt: lần khởi động sau nhận lại (Service._adopt).
_DETACH = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {"start_new_session": True})


def _pid_alive(pid: int) -> bool:
    """Tiến trình chạy ca (python) còn sống. Windows: kiểm cả tên chương trình, vì PID có thể đã được cấp lại cho cái khác."""
    if pid <= 0:
        return False
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
        except PermissionError:
            return True
        except OSError:
            return False
        return True
    import ctypes  # noqa: PLC0415
    from ctypes import wintypes  # noqa: PLC0415

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(0x1000 | 0x100000, False, pid)  # QUERY_LIMITED_INFORMATION | SYNCHRONIZE
    if not handle:
        return False
    try:
        if kernel32.WaitForSingleObject(wintypes.HANDLE(handle), 0) != 0x102:  # khác WAIT_TIMEOUT = đã thoát
            return False
        size = wintypes.DWORD(1024)
        name = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, name, ctypes.byref(size)):
            return True
        return "python" in Path(name.value).name.lower()
    finally:
        kernel32.CloseHandle(wintypes.HANDLE(handle))


def _worker_pid(job: Job) -> int | None:
    """PID tiến trình con còn đang chạy ca này (control/worker.json), None nếu không còn."""
    try:
        pid = int(json.loads((control_dir(job.dir) / "worker.json").read_text(encoding="utf-8")).get("pid") or 0)
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    return pid if _pid_alive(pid) else None


class Service:
    """Chạy song song tối đa SLOTS ca (config.SLOTS, mặc định 3). Mỗi luồng một khu làm việc + một backend thử riêng nên các ca
    không giẫm code / stack Docker của nhau; mỗi ca chạy trong một tiến trình con (orchestrator.child_main, AUTOTEST_SLOT =
    luồng). Ca chạy ở tiến trình con thì chỉ tiến trình đó ghi job.json: server đọc lại file để trả web, gửi lệnh dừng /
    quyết định duyệt xuống runs/<ca>/control/. Tắt dịch vụ không làm chết ca: khởi động lại thì nhận lại tiến trình còn sống."""

    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self.tasks: queue.Queue[tuple[str, str]] = queue.Queue()  # ca mới: luồng nào rảnh trước thì nhận
        # Việc phải làm đúng luồng đang giữ code của ca (hoàn tác bản sửa).
        self.slot_tasks: list[queue.Queue[tuple[str, str]]] = [queue.Queue() for _ in range(SLOTS)]
        self.secrets: dict[str, dict] = {}  # mật khẩu tài khoản chạy lại: chỉ trong RAM, đưa tiến trình con qua stdin
        self.slots: list[str | None] = [None] * SLOTS  # ca đang giữ từng luồng
        self.waiting: list[str] = []  # ca đang xếp hàng, theo thứ tự
        self.attached: set[str] = set()  # ca có tiến trình con đang chạy
        self.sent: dict[str, tuple] = {}  # khung duyệt đã gửi quyết định xuống, chống bấm hai lần
        self.lock = threading.RLock()
        self._stamps: dict[str, int] = {}
        RUNS.mkdir(parents=True, exist_ok=True)
        unfinished = []
        for path in sorted(RUNS.glob("at_*/job.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            # Job "Thêm thủ tục mới" cũ: chức năng đã gỡ (2026-11-09), dữ liệu để nguyên trên đĩa, không nạp lên web.
            if data.get("kind") == "dev":
                continue
            job = Job(data)
            self.jobs[job.data["id"]] = job
            if job.data["status"] in _ACTIVE:
                unfinished.append(job)
        for job in unfinished:
            self._resume(job)
        for slot in range(SLOTS):
            threading.Thread(target=self._worker, args=(slot,), daemon=True, name=f"slot-{slot + 1}").start()

    # ---- luồng chạy ca --------------------------------------------------------------------------------------------------

    @property
    def busy(self) -> str | None:
        """Một ca đang chạy (giữ cho client cũ chỉ biết một luồng)."""
        return next((job_id for job_id in self.slots if job_id), None)

    def running(self) -> list[str]:
        return [job_id for job_id in self.slots if job_id]

    def _resume(self, job: Job) -> None:
        """Ca đang dở khi dịch vụ tắt. Tiến trình con còn sống: nhận lại, giữ luồng tới khi nó xong. Không còn: khôi phục
        (hoàn tác code sửa dở, build lại backend thử) ngay trên luồng của ca."""
        job_id = job.data["id"]
        pid = _worker_pid(job)
        if not pid and job.data["status"] == "queued" and (job.data.get("handoff") or {}).get("claim"):
            # Dev đã nhận feedback nhưng ca còn chờ luồng: mật khẩu chạy lại chỉ nằm trong RAM, trả về chờ dev nhận lại.
            with job.lock:
                job.data["handoff"]["claim"] = None
            job.log("Dịch vụ agent khởi động lại khi ca dev vừa nhận còn chờ luồng: ca trở lại Chờ dev nhận, bấm Nhận feedback lại.",
                    level="warn")
            job.update(status=_HANDOFF, stage=_HANDOFF)
            return
        if not pid and job.data.get("slot") is None and job.data["status"] == "queued":
            # Chưa kịp chạy gì; mật khẩu tài khoản chạy lại chỉ nằm trong RAM của lần chạy trước nên không chạy tiếp được.
            job.update(status="failed", error="Dịch vụ agent khởi động lại khi ca còn xếp hàng: hãy tạo lại ca.")
            return
        slot = int(job.data.get("slot") or 0)
        if slot < SLOTS:
            self.slots[slot] = job_id
        if pid:
            self.attached.add(job_id)
        threading.Thread(target=self._adopt, args=(job, slot, pid), daemon=True, name=f"adopt-{job_id}").start()

    def _adopt(self, job: Job, slot: int, pid: int | None) -> None:
        job_id = job.data["id"]
        try:
            while pid and _pid_alive(pid):
                time.sleep(2)
            with self.lock:
                self.attached.discard(job_id)
            self.refresh(job, force=True)
            if job.data["status"] in _ACTIVE:
                self._run_child(job, "recover", slot)
        except Exception as reason:  # noqa: BLE001
            job.log(f"Khôi phục ca lỗi: {type(reason).__name__}: {reason}", level="error")
        finally:
            with self.lock:
                if slot < SLOTS and self.slots[slot] == job_id:
                    self.slots[slot] = None

    def _next(self, slot: int) -> tuple[str, str]:
        while True:
            if self.slots[slot] is None:
                try:
                    return self.slot_tasks[slot].get_nowait()
                except queue.Empty:
                    pass
                try:
                    return self.tasks.get(timeout=0.5)
                except queue.Empty:
                    continue
            time.sleep(0.5)  # luồng đang được giữ cho ca nhận lại lúc khởi động

    def _worker(self, slot: int) -> None:
        while True:
            kind, job_id = self._next(slot)
            job = self.jobs[job_id]
            starts = kind in ("run", "resume")  # ca mới, hoặc ca dev vừa nhận feedback: luồng nào rảnh cũng chạy được
            with self.lock:
                if job_id in self.waiting:
                    self.waiting.remove(job_id)
                if starts and (job.cancel.is_set() or job.data["status"] != "queued"):
                    self.secrets.pop(job_id, None)
                    continue  # đã dừng lúc còn xếp hàng
                self.slots[slot] = job_id
                # Từ đây lệnh dừng đi qua control/ của tiến trình con (stop_job xét attached trong cùng khoá).
                self._claim(job)
                if starts:
                    job.update(slot=slot)
            try:
                credentials = self.secrets.get(job_id) or {}
                self._run_child(job, kind, slot, {k: credentials[k] for k in ("username", "password") if k in credentials},
                                claimed=True)
            except Exception as reason:  # noqa: BLE001 — luồng không được chết vì một ca
                job.log(f"{type(reason).__name__}: {reason}", level="error")
            finally:
                with self.lock:
                    if starts:
                        self.secrets.pop(job_id, None)
                    self.slots[slot] = None

    def _claim(self, job: Job) -> None:
        folder = control_dir(job.dir)
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True, exist_ok=True)
        self.attached.add(job.data["id"])

    def _run_child(self, job: Job, task: str, slot: int, credentials: dict | None = None, claimed: bool = False) -> None:
        """Chạy một việc của ca trong tiến trình con ở luồng ``slot``, chờ xong. Tiến trình chết giữa chừng thì khôi phục."""
        job_id = job.data["id"]
        if not claimed:
            with self.lock:
                self._claim(job)
        env = {**os.environ, "AUTOTEST_SLOT": str(slot), "PYTHONUTF8": "1"}
        cmd = [sys.executable, "-u", str(AGENTS_DIR / "orchestrator.py"), job_id, task]
        try:
            with (job.dir / "worker.log").open("a", encoding="utf-8") as log:
                log.write(f"\n===== {now()} · {task} · luồng {slot + 1} =====\n")
                log.flush()
                proc = subprocess.Popen(cmd, cwd=AGENTS_DIR, env=env, stdin=subprocess.PIPE, stdout=log,
                                        stderr=subprocess.STDOUT, **_DETACH)
            try:
                proc.stdin.write((json.dumps(credentials or {}) + "\n").encode("utf-8"))
                proc.stdin.close()
            except OSError:
                pass
            code = proc.wait()
        finally:
            with self.lock:
                self.attached.discard(job_id)
        self.refresh(job, force=True)
        if job.data["status"] in _ACTIVE and task in ("run", "resume"):
            # Tiến trình chết giữa chừng (lỗi lạ, bị giết): hoàn tác code sửa dở + build lại backend thử của luồng này.
            self._run_child(job, "recover", slot)
            job.update(error=f"Tiến trình chạy ca dừng bất thường (mã {code}), xem runs/{job_id}/worker.log.")
        elif job.data["status"] in _ACTIVE:
            job.update(status="failed", error=f"Khôi phục ca không xong (mã {code}), xem runs/{job_id}/worker.log.")
        elif task == "revert" and (job.data.get("fix") or {}).get("reverting"):
            with job.lock:
                job.data["fix"]["reverting"] = False
            job.log(f"Hoàn tác dừng giữa chừng (mã {code}), xem runs/{job_id}/worker.log.", level="error")

    # ---- trạng thái cho web ---------------------------------------------------------------------------------------------

    def refresh(self, job: Job, force: bool = False) -> Job:
        """Ca đang chạy ở tiến trình con: đọc lại job.json tiến trình đó ghi (chỉ khi file đổi)."""
        job_id = job.data["id"]
        if not force and job_id not in self.attached:
            return job
        path = job.dir / "job.json"
        # force = tiến trình con vừa thoát: phải đọc được bản cuối (Windows: Defender / trình đọc có thể giữ file một nhịp),
        # đọc hụt mà dùng bản cũ "đang chạy" là khôi phục nhầm một ca đã xong.
        tries = 15 if force else 1
        for attempt in range(tries):
            try:
                stamp = path.stat().st_mtime_ns
                if not force and self._stamps.get(job_id) == stamp:
                    return job
                data = json.loads(path.read_text(encoding="utf-8"))
                break
            except (OSError, ValueError):
                if attempt + 1 == tries:
                    return job  # đang được thay: giữ bản trước, lần thăm dò sau đọc lại
                time.sleep(0.2)
        with job.lock:
            job.data = data
        self._stamps[job_id] = stamp
        return job

    def annotate(self, view: dict) -> dict:
        with self.lock:
            if view.get("id") in self.waiting:
                view["queuePos"] = self.waiting.index(view["id"]) + 1
        return view

    def get(self, job_id: str) -> Job:
        job = self.jobs.get(job_id)
        if not job:
            raise HTTPException(404, "Không tìm thấy job")
        return self.refresh(job)

    def view(self, job: Job) -> dict:
        return self.annotate(job.view())

    def active_for(self, request_id: str) -> Job | None:
        for job in list(self.jobs.values()):
            if job.data.get("requestId") == request_id and self.refresh(job).data["status"] in _ACTIVE:
                return job
        return None

    def active_portal(self) -> Job | None:
        """Ca cổng thật đang chạy / xếp hàng: chỉ có một cửa sổ Chromium (một profile, một cổng CDP) nên mỗi lúc một ca."""
        for job in list(self.jobs.values()):
            if (job.data.get("settings") or {}).get("mode") == "portal" and self.refresh(job).data["status"] in _ACTIVE:
                return job
        return None

    def enqueue(self, job: Job, credentials: dict, task: str = "run") -> None:
        """task: run = ca mới; resume = ca dev vừa nhận feedback, chạy tiếp từ kế hoạch đã gửi dev."""
        job_id = job.data["id"]
        with self.lock:
            self.jobs[job_id] = job
            self.secrets[job_id] = credentials
            self.waiting.append(job_id)
        self.tasks.put((task, job_id))

    def inbox(self) -> int:
        """Số ca tester đã gửi feedback, chưa dev nào nhận."""
        return sum(1 for job in list(self.jobs.values()) if job.data.get("status") == _HANDOFF)

    def shadow_credentials(self, account: dict, slot: int) -> dict:
        """Tài khoản chạy lại tự dựng. Ca khác đang chạy cùng tài khoản thì dùng lại đúng mật khẩu đó: dựng lại là đặt mật khẩu
        mới, ca kia đăng nhập lại lúc chạy kiểm sẽ hỏng."""
        key = str(account.get("username") or "").strip().lower()
        with self.lock:
            for job_id, secret in self.secrets.items():
                job = self.jobs.get(job_id)
                if secret.get("shadowOf") == key and job and job.data["status"] in _ACTIVE:
                    return dict(secret)
        return {**replay.shadow_account(account, slot), "shadowOf": key}

    def send(self, job: Job, name: str, payload: dict) -> None:
        """Gửi lệnh xuống tiến trình con (control/<name>), ghi qua file tạm để nó không đọc phải file viết dở."""
        folder = control_dir(job.dir)
        folder.mkdir(parents=True, exist_ok=True)
        temp = folder / f"{name}.{threading.get_ident()}.tmp"
        temp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        for delay in (0, 0.05, 0.1, 0.2, 0.4, 0.8):
            time.sleep(delay)
            try:
                os.replace(temp, folder / name)
                return
            except PermissionError:
                continue
        temp.unlink(missing_ok=True)
        raise HTTPException(503, "Không gửi được lệnh xuống ca đang chạy, bấm lại sau vài giây.")


# Thời gian ước tính từng bước = trung vị các lần đi qua bước đó ở các ca cũ (job.stageLog). Bỏ các bước chờ người bấm: dài
# ngắn tuỳ người, không đoán được. Cần đủ vài mẫu mới hiện, tính lại mỗi phút.
_WAIT_STAGES = {"plan", "approve", "review", "handoff", "report"}
_ESTIMATE_MIN_SAMPLES = 3
_ESTIMATE_TTL_S = 60
_estimates: tuple[float, dict] = (0.0, {})


def _seconds_between(start: str, end: str) -> float:
    try:
        return (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
    except (TypeError, ValueError):
        return -1


def stage_estimates() -> dict[str, dict]:
    global _estimates
    stamp, cached = _estimates
    if time.monotonic() - stamp < _ESTIMATE_TTL_S:
        return cached
    samples: dict[str, list[float]] = {}
    for job in list(service.jobs.values()):
        log = job.data.get("stageLog") or []
        for current, following in zip(log, log[1:]):
            stage = current.get("stage")
            seconds = _seconds_between(current.get("at"), following.get("at"))
            if stage and stage not in _WAIT_STAGES and seconds > 0:
                samples.setdefault(stage, []).append(seconds)
    result = {stage: {"medianS": int(statistics.median(values)), "samples": len(values)}
              for stage, values in samples.items() if len(values) >= _ESTIMATE_MIN_SAMPLES}
    _estimates = (time.monotonic(), result)
    return result


def _deadline(since: object, minutes: object) -> str | None:
    """Hạn chót của khung chờ (since + timeoutMin), None nếu thiếu số."""
    try:
        return (datetime.fromisoformat(str(since)) + timedelta(minutes=float(minutes))).isoformat()  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def waiting_for_people() -> list[dict]:
    """Ca đang đứng chờ người bấm (duyệt kế hoạch, duyệt bản sửa, lỗi chờ chạy lại): thanh bên hiện số + báo trình duyệt, kẻo quá
    giờ không ai bấm (ca 08/11/2026 hỏng vì "Quá 30 phút không thấy bấm tiếp"). ``deadline``: web nhắc lại khi sắp hết giờ."""
    items = []
    for job in list(service.jobs.values()):
        data = service.refresh(job).data
        if data.get("status") != "running":
            continue
        hold = data.get("hold") or {}
        if hold.get("kind") == "error":
            kind, pending = "hold", hold
        elif data.get("planApproval"):
            kind, pending = "plan", data["planApproval"]
        elif data.get("approval"):
            kind, pending = "approve", data["approval"]
        else:
            continue
        items.append({"id": data["id"], "requestId": data.get("requestId"), "label": (data.get("case") or {}).get("label"),
                      "kind": kind, "since": pending.get("since"), "deadline": _deadline(pending.get("since"), pending.get("timeoutMin"))})
    return sorted(items, key=lambda item: str(item.get("since") or ""))


# ---- kiểm tra trước khi tạo ca -------------------------------------------------------------------------------------------
# Ca hỏng giữa chừng vì thiếu thứ có thể biết ngay lúc tạo (thủ tục không có trong bản production, Docker tắt, không backend thử nào
# sống) tốn 5–10 phút và tiền agent. Web hỏi /preflight khi tra xong mã req; tạo ca chạy lại đúng các mục này, mục "bad" thì chặn.

_DOCKER_TTL_S = 30
_DOCKER_TIMEOUT_S = 15
_MIN_FREE_GB = 5
_docker_state: tuple[float, tuple[bool, str]] = (0.0, (False, ""))
_docker_lock = threading.Lock()


def docker_ready() -> tuple[bool, str]:
    """Docker engine trả lời được không (ca nào cũng build backend thử ngay đầu ca). Nhớ 30 giây: engine treo thì lệnh chờ tới 15 giây."""
    global _docker_state
    with _docker_lock:
        stamp, state = _docker_state
        if stamp and time.monotonic() - stamp < _DOCKER_TTL_S:
            return state
        try:
            proc = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True, encoding="utf-8",
                                  errors="replace", timeout=_DOCKER_TIMEOUT_S)
            text = (proc.stdout if proc.returncode == 0 else proc.stderr or proc.stdout).strip()
            state = (proc.returncode == 0 and bool(text), text[-300:])
        except FileNotFoundError:
            state = (False, "Máy chưa có lệnh docker.")
        except subprocess.TimeoutExpired:
            state = (False, f"docker info quá {_DOCKER_TIMEOUT_S} giây không trả lời (Docker engine treo?).")
        _docker_state = (time.monotonic(), state)
        return state


def _check(key: str, label: str, status: str, detail: str = "") -> dict:
    return {"key": key, "label": label, "status": status, "detail": detail}


def system_checks() -> list[dict]:
    """Các mục của máy chạy dịch vụ, không phụ thuộc req. Không đổi gì (không dựng tài khoản, không build)."""
    backends = list(dict.fromkeys(slot_backend(slot) for slot in range(SLOTS)))
    with ThreadPoolExecutor(max_workers=len(backends) + 1) as pool:
        docker = pool.submit(docker_ready)
        health = {url: pool.submit(verify.healthz, url) for url in backends}
        alive = {url: future.result()[0] for url, future in health.items()}
        docker_ok, docker_detail = docker.result()
    checks = [
        _check("claude", "Lệnh claude", "ok" if claude_runner.available() else "bad",
               "" if claude_runner.available() else "Máy chạy dịch vụ chưa có lệnh claude, hội đồng agent không chạy được."),
    ]
    up = [url for url, ok in alive.items() if ok]
    down = [url for url, ok in alive.items() if not ok]
    if up:
        detail = f"{len(up)}/{len(backends)} backend thử trả healthz"
        if down:
            detail += f" ({', '.join(down)} đang tắt hoặc đang build, ca chạy trên luồng đó sẽ tự build lại)"
        checks.append(_check("backend", "Backend thử", "ok", detail))
    else:
        checks.append(_check("backend", "Backend thử", "bad",
                             f"Không backend thử nào trả healthz ({', '.join(backends)}): cần ít nhất một cái sống để đăng nhập tài "
                             "khoản chạy lại. Bật lại stack backend thử rồi bấm Kiểm tra lại."))
    checks.append(_check("docker", "Docker", "ok" if docker_ok else "bad",
                         f"Docker {docker_detail}" if docker_ok else
                         f"Ca nào cũng build backend thử ngay đầu ca, Docker không chạy thì ca hỏng ở bước đó. {docker_detail}"))
    if not shutil.which("node"):
        checks.append(_check("node", "Node.js", "warn", "Máy chưa có lệnh node: không chạy được test extension khi bản sửa đụng extension."))
    try:
        free_gb = shutil.disk_usage(RUNS).free / 1024 ** 3
        if free_gb < _MIN_FREE_GB:
            checks.append(_check("disk", "Ổ đĩa", "warn", f"Còn {free_gb:.1f} GB trống; build Docker có thể hỏng giữa chừng."))
    except OSError:
        pass
    with service.lock:
        free = SLOTS - len(service.running())
        waiting = len(service.waiting)
    if free > waiting:
        checks.append(_check("slots", "Luồng chạy", "ok", f"Còn {free - waiting}/{SLOTS} luồng rảnh, ca chạy ngay."))
    else:
        checks.append(_check("slots", "Luồng chạy", "warn",
                             f"Đủ {SLOTS} ca đang giữ luồng (ca chờ duyệt vẫn giữ luồng), ca mới xếp hàng thứ {waiting - free + 1}."))
    return checks


def request_checks(preview: dict) -> list[dict]:
    """Các mục của req đã tra được (evidence.lookup)."""
    checks = []
    missing = preview.get("missingFiles") or []
    checks.append(_check("files", "Tệp gốc", "bad" if missing else "ok",
                         f"Thiếu {len(missing)} tệp gốc trên đĩa, không chạy lại được." if missing
                         else f"Đủ {len(preview.get('files') or [])} tệp."))
    procedure = str(preview.get("procedure") or "")
    attach = preview.get("kind") == "attach"
    # Req không ghi thủ tục: không có gì để đối chiếu, để lần chạy lại tự báo như trước.
    known = evidence.procedure_known(procedure, "attach" if attach else "autofill") if procedure else None
    if known is not None:
        what = "pipeline đính kèm" if attach else "pipeline điền"
        checks.append(_check(
            "procedure", "Thủ tục trên bản production", "ok" if known else "bad",
            f"Có {what} cho {procedure}." if known else
            f"Code production trong khu làm việc không có {what} cho {procedure}: mọi lần chạy lại sẽ bị backend thử trả "
            "UNKNOWN_PROCEDURE. Thủ tục chưa lên production thì chưa chạy Agent tự sửa được.",
        ))
    other = service.active_for(str(preview.get("requestId") or ""))
    if other:
        checks.append(_check("active", "Ca cùng req", "bad",
                             f"Req này đang có ca {other.data['id']} chạy hoặc xếp hàng; chờ ca đó xong hoặc dừng nó."))
    return checks


def _blocking(checks: list[dict]) -> list[str]:
    return [f"{c['label']}: {c['detail']}" for c in checks if c["status"] == "bad"]


def _json_reply(data: object, if_none_match: str) -> Response:
    """Trả JSON kèm ETag. Web thăm dò mỗi 2–4 giây gửi lại ETag cũ: ca không đổi thì trả 304 rỗng thay vì cả job.json (tới hàng
    trăm KB với 500 dòng nhật ký), web khỏi dựng lại trang."""
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    tag = f'"{hashlib.sha1(body.encode("utf-8")).hexdigest()[:24]}"'
    headers = {"ETag": tag, "Cache-Control": "no-cache"}
    sent = {part.strip().removeprefix("W/") for part in if_none_match.split(",") if part.strip()}
    if tag in sent:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


def _live_slot() -> tuple[int, str]:
    """Luồng có backend thử đang sống để dựng tài khoản chạy lại + đăng nhập thử (luồng đang build thì tạm tắt). Các luồng
    chung Mongo nên tài khoản dựng ở đâu cũng dùng được ở mọi luồng."""
    for slot in range(SLOTS):
        if verify.healthz(slot_backend(slot))[0]:
            return slot, slot_backend(slot)
    return SLOT, BACKEND_URL


service = Service()


class Applicant(BaseModel):
    """Mốc người nộp cho lượt trợ lý đã hết ngữ cảnh — cùng khoá formContext mà extension gửi."""
    applicantFullname: str = Field("", max_length=200)
    applicantIdentityNumber: str = Field("", max_length=32)
    applicantBirthday: str = Field("", max_length=32)


_OPTION_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,60}$")


class ReplayOverrides(BaseModel):
    submitterMode: Literal["keep", "on", "off"] = "keep"
    splitDocuments: Literal["keep", "on", "off"] = "keep"
    # Khoá options bất kỳ đặt thẳng khi chạy lại (replay.apply_overrides); None = bỏ khoá. Chỉ giá trị đơn.
    options: dict[str, StrictBool | StrictInt | StrictFloat | str | None] = Field(default_factory=dict)

    @field_validator("options")
    @classmethod
    def _check_options(cls, value: dict) -> dict:
        if len(value) > 20:
            raise ValueError("tối đa 20 khoá options")
        for key, item in value.items():
            if not _OPTION_KEY.match(key) or key in replay.OPTION_LOCKED or key in replay._DROP_OPTIONS:
                raise ValueError(f"khoá options không đổi được: {key}")
            if isinstance(item, str) and len(item) > 300:
                raise ValueError(f"giá trị {key} quá dài")
        return value


class JobRequest(BaseModel):
    requestId: str
    description: str = Field(min_length=5, max_length=4000)
    # Để trống: dùng tài khoản đã điền req, dịch vụ tự tạo bản chạy lại trên Mongo của backend thử (replay.shadow_account).
    replayUsername: str = Field("", max_length=200)
    replayPassword: str = Field("", max_length=200)
    runs: int = Field(DEFAULT_RUNS, ge=1, le=MAX_RUNS)
    maxRounds: int = Field(DEFAULT_ROUNDS, ge=1, le=MAX_ROUNDS)
    # Chạy lại trước khi họp: mặc định TẮT từ 14/12/2026 (người dùng chốt: lỗi xem qua nhật ký theo dõi trên Chrome); chỉ chạy kiểm
    # sau khi sửa. Gọi API trực tiếp vẫn bật được.
    reproduce: bool = False
    applicant: Applicant | None = None
    mode: Literal["portal", "api"] = "api"
    # Sửa cho sản phẩm nào: Auto Fill (extension Auto Fill) hay trợ lý hồ sơ (kênh handfree của backend).
    target: Literal["autofill", "troly"] = "autofill"
    # Cổng thật: Chromium chạy trên máy người dùng qua trình chạy bot (runner/bot_runner.py). Trống = trên máy dịch vụ.
    runnerId: str = Field("", max_length=40)
    # Bật / tắt cài đặt khi chạy lại so với lượt gốc (09/12/2026), vd bật "Lấy người nộp theo tờ khai" để agent thêm hỗ trợ cho
    # thủ tục chưa có rồi chấm trên lần chạy lại có bật. "keep" = giữ như lượt gốc.
    replayOverrides: ReplayOverrides | None = None


def _overrides(body: ReplayOverrides | None, kind: str) -> dict:
    """Chỉ giữ cài đặt thật sự đổi; tách giấy tờ chỉ có nghĩa với lượt đính kèm."""
    values = body.model_dump() if body else {}
    if kind != "attach":
        values.pop("splitDocuments", None)
    options = values.pop("options", None) or {}
    out = {k: v for k, v in values.items() if v in ("on", "off")}
    if options:
        out["options"] = options
    return out


def _lookup(request_id: str) -> dict:
    request_id = request_id.strip()
    if not _REQUEST_ID.match(request_id):
        raise HTTPException(400, "Mã req không hợp lệ")
    try:
        return evidence.lookup(request_id)
    except evidence.CaseError as reason:
        raise HTTPException(404, str(reason)) from reason


@app.get("/agent-api/health")
def health() -> dict:
    return {
        "ok": True, "claude": bool(claude_runner.available()), "busy": service.busy, "queued": len(service.waiting),
        # Chạy song song: số luồng (ca chạy cùng lúc tối đa) và các ca đang giữ luồng.
        "slots": SLOTS, "running": service.running(),
        "server": SERVER_MODE, "vnc": VNC_ENABLED, "git": bool(GIT_REMOTE) or (USE_WORKSPACE and WORKSPACE_PUSH),
        "workspace": USE_WORKSPACE, "workspaceOwner": workspace.owner() if USE_WORKSPACE else None,
        "publish": remote.publishing() if PUBLISH_WEB else None,
        # Web 12008 kiểm khoá này trước khi mở Xem lượt / Ca test (bản dịch vụ cũ không có API lab).
        "lab": True,
        # Cổng thật (bật lại 14/12/2026): số trình chạy bot đang nối từ máy người vận hành.
        "runners": runner_hub.connected_count(),
    }


@app.get("/agent-api/me")
def me(user: dict = Depends(require_operator)) -> dict:
    """Vai của tài khoản đang đăng nhập (web ẩn nút theo vai) + số feedback tester gửi chưa dev nào nhận."""
    return {"username": user.get("username"), "name": user.get("name"), "role": role_of(user), "split": roles_split(),
            "inbox": service.inbox(), "waiting": waiting_for_people()}


# ---- trình chạy bot trên máy người dùng (runner_hub.py) ------------------------------------------------------------

@app.on_event("startup")
async def _remember_loop() -> None:
    runner_hub.LOOP = asyncio.get_running_loop()


@app.post("/agent-api/runners")
def create_runner(user: dict = Depends(require_operator)) -> dict:
    """Cấp token cho máy của người vận hành chạy Chromium của bot. Token chỉ hiện một lần, web giữ trong trình duyệt."""
    runner, token = runner_hub.create(user.get("username", ""))
    return {**runner.view(), "token": token}


@app.get("/agent-api/runners/{runner_id}")
def runner_status(runner_id: str, _: dict = Depends(require_operator)) -> dict:
    runner = runner_hub.get(runner_id)
    if not runner:
        raise HTTPException(404, "Không có máy chạy bot này, hoặc token đã hết hạn.")
    return runner.view()


@app.get("/agent-api/runner/script")
def runner_script() -> Response:
    """Script trình chạy, không có gì bí mật: token người dùng tự dán vào lệnh."""
    return FileResponse(ROOT / "runner" / "bot_runner.py", media_type="text/x-python", filename="bot_runner.py")


@app.get("/agent-api/runner/extension")
def runner_extension(token: str = "", if_none_match: str = Header("")) -> Response:
    """Bản extension khu làm việc (đang test, đã trỏ backend thử) cho máy chạy bot. Chỉ trả khi token hợp lệ."""
    if runner_hub.find_by_token(token) is None:
        raise HTTPException(401, "Token không hợp lệ hoặc đã hết hạn.")
    digest, data = runner_hub.ext_bundle()
    if if_none_match and if_none_match == digest:
        return Response(status_code=304, headers={"X-Extension-Hash": digest})
    return Response(data, media_type="application/zip", headers={"X-Extension-Hash": digest})


@app.websocket("/agent-api/runner/ws")
async def runner_control(ws: WebSocket, token: str = "") -> None:
    await runner_hub.control(ws, token)


@app.websocket("/agent-api/runner/stream/{stream_id}")
async def runner_stream(ws: WebSocket, stream_id: str, token: str = "") -> None:
    await runner_hub.stream(ws, stream_id, token)


@app.websocket("/agent-api/runner/backend")
async def runner_backend(ws: WebSocket, token: str = "") -> None:
    await runner_hub.backend(ws, token)


@app.post("/agent-api/vnc-ticket")
def vnc_ticket(_: dict = Depends(require_operator)) -> Response:
    """Cửa sổ bot trên server nằm trong màn hình ảo: cấp vé để trình duyệt của người vận hành mở noVNC."""
    if not VNC_ENABLED:
        raise HTTPException(404, "Máy này không bật màn hình ảo, cửa sổ bot nằm ngay trên máy chạy dịch vụ.")
    now = time.monotonic()
    for key, expires in list(_vnc_tickets.items()):
        if expires < now:
            _vnc_tickets.pop(key, None)
    ticket = secrets.token_urlsafe(32)
    _vnc_tickets[ticket] = now + _VNC_TTL_S
    response = JSONResponse({"url": "/vnc/vnc.html?autoconnect=1&resize=remote&reconnect=1&path=vnc/websockify"})
    response.set_cookie(_VNC_COOKIE, ticket, max_age=_VNC_TTL_S, path="/vnc/", httponly=True, samesite="strict")
    return response


@app.get("/agent-api/vnc-check")
def vnc_check(autotest_vnc: str = Cookie("")) -> Response:
    """nginx auth_request gọi cho mọi request /vnc/: chỉ trả có/không, không lộ gì khác."""
    expires = _vnc_tickets.get(autotest_vnc or "")
    if not VNC_ENABLED or not expires or expires < time.monotonic():
        return Response(status_code=401)
    return Response(status_code=204)


@app.get("/agent-api/requests/{request_id}")
def request_preview(request_id: str, _: dict = Depends(require_operator)) -> dict:
    return _lookup(request_id)


@app.get("/agent-api/preflight")
def preflight(requestId: str = "", _: dict = Depends(require_operator)) -> dict:  # noqa: N803 — tên tham số = query của web
    """Kiểm tra trước khi tạo ca: máy chạy dịch vụ + req (nếu có). ok = không có mục "bad" (tạo ca sẽ bị chặn đúng các mục đó)."""
    checks = system_checks()
    if requestId.strip():
        try:
            checks = request_checks(_lookup(requestId)) + checks
        except HTTPException as reason:
            checks.insert(0, _check("request", "Mã req", "bad", str(reason.detail)))
    return {"ok": not _blocking(checks), "checks": checks, "checkedAt": now()}


# ---- tình trạng hệ thống trợ lý nhân dân (ô trò chuyện của web, 15/12/2026) -----------------------------------------------
# Người vận hành hỏi "server có lag không": đo backend trợ lý nhân dân (production, cũng là backend đăng nhập của web), OCR Tiếng
# Nói và LLM mà backend đó đang dùng (địa chỉ + khoá lấy từ .env backend, trên server là bản chép .env production). OCR gửi một
# ảnh nhỏ, LLM hỏi một câu trả lời một chữ: đo đúng thời gian xử lý thật, không chỉ xem máy còn mở cổng. Không đổi gì.

_SLOW_MS = {"backend": 2000, "ocr": 15000, "llm": 10000}
_PROBE_TIMEOUT_S = {"backend": 10, "ocr": 60, "llm": 45}


def _host(url: str) -> str:
    parsed = httpx.URL(url)
    return f"{parsed.host}:{parsed.port}" if parsed.host and parsed.port else parsed.host or url


def _probe_image() -> bytes:
    """Ảnh PNG nhỏ có chữ để OCR đọc thử."""
    from io import BytesIO

    from PIL import Image, ImageDraw

    image = Image.new("RGB", (360, 80), "white")
    ImageDraw.Draw(image).text((16, 28), "KIEM TRA OCR 2026", fill="black")
    out = BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def _probe(group: str, name: str, url: str, call) -> dict:
    started = time.monotonic()
    try:
        detail = call()
        ok = True
    except Exception as reason:  # noqa: BLE001 — mọi lỗi mạng / HTTP đều là "không trả lời được", ghi lại cho người đọc
        ok, detail = False, f"{type(reason).__name__}: {str(reason)[:160]}"
    ms = round((time.monotonic() - started) * 1000)
    return {"group": group, "name": name, "host": _host(url), "ok": ok, "ms": ms, "detail": detail,
            "slow": ok and ms > _SLOW_MS[group]}


def _check_backend(url: str) -> str:
    response = httpx.get(f"{url.rstrip('/')}/healthz", timeout=_PROBE_TIMEOUT_S["backend"])
    response.raise_for_status()
    version = (response.json() or {}).get("version")
    return f"phiên bản {version}" if version else ""


def _check_ocr(url: str, key: str, image: bytes) -> str:
    response = httpx.post(f"{url.rstrip('/')}/v1/ocr", files=[("files", ("kiem-tra.png", image, "image/png"))],
                          data={"max_tokens": "32"}, headers={"Authorization": f"Bearer {key}"} if key else None,
                          timeout=_PROBE_TIMEOUT_S["ocr"])
    if response.status_code >= 400:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:120]}")
    return ""


def _check_llm(url: str, model: str, key: str) -> str:
    base = url.rstrip("/")
    response = httpx.post(base + ("/chat/completions" if base.endswith("/v1") else "/v1/chat/completions"),
                          json={"model": model, "messages": [{"role": "user", "content": "Chỉ trả lời đúng chữ OK"}],
                                "max_tokens": 8, "temperature": 0, "stream": False,
                                "chat_template_kwargs": {"enable_thinking": False}},
                          headers={"Authorization": f"Bearer {key}"} if key else None, timeout=_PROBE_TIMEOUT_S["llm"],
                          verify=False)
    if response.status_code >= 400:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:120]}")
    choices = response.json().get("choices") or []
    if not choices or not (choices[0].get("message") or {}).get("content"):
        raise RuntimeError("LLM trả nội dung rỗng")
    return model


def _service_targets(env: dict[str, str]) -> list[tuple[str, str, str, object]]:
    """(nhóm, tên, url, hàm đo) theo đúng các máy backend đang cấu hình; trùng địa chỉ thì đo một lần."""
    targets: list[tuple[str, str, str, object]] = [
        ("backend", "Backend trợ lý nhân dân", AUTH_BACKEND_URL, lambda url=AUTH_BACKEND_URL: _check_backend(url))]
    ocr_key, ocr_key_phu = env.get("OCR_TIENGNOI_API_KEY", ""), env.get("FALLBACK_OCR_TIENGNOI_API_KEY", "")
    image: list[bytes] = []

    def ocr(url: str, key: str):
        def call() -> str:
            if not image:
                image.append(_probe_image())
            return _check_ocr(url, key, image[0])
        return call

    for name, key, api_key in (("OCR cân bằng tải", "OCR_TIENGNOI_LB_BASE_URL", ocr_key),
                               ("OCR máy chính", "OCR_TIENGNOI_BASE_URL", ocr_key),
                               ("OCR máy phụ", "FALLBACK_OCR_TIENGNOI_BASE_URL", ocr_key_phu or ocr_key)):
        if env.get(key):
            targets.append(("ocr", name, env[key], ocr(env[key], api_key)))
    llm_key, model = env.get("LLM_API_KEY", ""), env.get("LLM_MODEL", "")
    for name, key, use_model in (("LLM cân bằng tải", "LLM_LB_BASE_URL", model),
                                 ("LLM máy chính", "LLM_BASE_URL", model),
                                 ("LLM máy phụ", "FALLBACK_LLM_BASE_URL", env.get("FALLBACK_LLM_MODEL") or model),
                                 ("OCR Qwen", "OCR_QWEN_BASE_URL", env.get("OCR_QWEN_MODEL") or model)):
        if env.get(key) and use_model:
            targets.append(("llm", name, env[key], lambda url=env[key], m=use_model: _check_llm(url, m, llm_key)))
    seen: set[tuple[str, str]] = set()
    unique = []
    for group, name, url, call in targets:
        if (group, url.rstrip("/")) not in seen:
            seen.add((group, url.rstrip("/")))
            unique.append((group, name, url, call))
    return unique


@app.get("/agent-api/server-status")
def server_status(_: dict = Depends(require_operator)) -> dict:
    """ok = mọi máy đều trả lời; slow = máy trả lời quá ngưỡng (backend 2 giây, OCR 15 giây, LLM 10 giây)."""
    started = time.monotonic()
    env = backend_env()
    targets = _service_targets(env)
    with ThreadPoolExecutor(max_workers=len(targets)) as pool:
        services = list(pool.map(lambda t: _probe(t[0], t[1], t[2], t[3]), targets))
    missing = [label for label, keys in (("OCR", ("OCR_TIENGNOI_LB_BASE_URL", "OCR_TIENGNOI_BASE_URL")),
                                         ("LLM", ("LLM_LB_BASE_URL", "LLM_BASE_URL"))) if not any(env.get(k) for k in keys)]
    slow = [f"{s['name']} trả lời sau {s['ms'] / 1000:.1f} giây." for s in services if s["slow"]]
    return {"ok": all(s["ok"] for s in services), "slow": slow, "services": services, "missing": missing,
            "tookMs": round((time.monotonic() - started) * 1000), "checkedAt": now()}


# ---- giám sát hạ tầng liên tục (monitor.py) ---------------------------------------------------------------------------

def _measure() -> dict:
    """Một lần đo cho mục Giám sát: cùng các máy với "Kiểm tra server" + tải máy + GPU + hàng chờ vLLM."""
    env = backend_env()
    targets = _service_targets(env)
    llm_targets = [(name, url) for group, name, url, _ in targets if group == "llm"]
    with ThreadPoolExecutor(max_workers=len(targets) + len(llm_targets)) as pool:
        services = pool.map(lambda t: _probe(t[0], t[1], t[2], t[3]), targets)
        queues = pool.map(lambda t: monitor.vllm_metrics(t[0], t[1], env.get("LLM_API_KEY", "")), llm_targets)
        services, queues = list(services), [q for q in queues if q]
    # Tải máy chỉ có nghĩa khi backend chạy cùng máy với dịch vụ agent (server autotest); máy khác thì không đo được.
    local = httpx.URL(AUTH_BACKEND_URL).host in ("127.0.0.1", "localhost")
    return {"services": services, "host": monitor.host_metrics() if local else None, "gpu": monitor.gpu_metrics(),
            "vllm": queues}


MONITOR = monitor.Monitor(RUNS / "monitor.json", _measure)


@app.on_event("startup")
async def _start_monitor() -> None:
    # Test không chạy vòng đo nền (gọi mạng thật); máy muốn tắt thì đặt AUTOTEST_MONITOR=0.
    if os.environ.get("AUTOTEST_MONITOR", "1") != "0" and "PYTEST_CURRENT_TEST" not in os.environ:
        MONITOR.start()


class MonitorDemo(BaseModel):
    on: StrictBool


@app.get("/agent-api/monitor")
def monitor_view(brief: int = 0, _: dict = Depends(require_operator)) -> dict:
    """brief=1: chỉ cảnh báo đang mở (băng cảnh báo ở mọi trang tải lại mỗi phút, không kéo cả lịch sử)."""
    view = MONITOR.view()
    if brief:
        return {k: view[k] for k in ("demo", "open", "lastAt", "running")}
    return view


@app.post("/agent-api/monitor/demo")
def monitor_demo(body: MonitorDemo, _: dict = Depends(require_operator)) -> dict:
    """Chế độ demo: đo mỗi phút, mở cảnh báo ngay lần đầu, chuyển bậc người trực nhanh gấp 3."""
    MONITOR.set_demo(body.on)
    return MONITOR.view()


@app.post("/agent-api/monitor/check")
def monitor_check(_: dict = Depends(require_operator)) -> dict:
    MONITOR.check_now()
    return {"ok": True}


@app.post("/agent-api/monitor/alerts/{alert_id}/ack")
def monitor_ack(alert_id: str, user: dict = Depends(require_operator)) -> dict:
    try:
        MONITOR.ack(alert_id, user.get("name") or user.get("username") or "?")
    except KeyError:
        raise HTTPException(status_code=404, detail="Không có cảnh báo này.") from None
    return MONITOR.view()


@app.post("/agent-api/jobs")
def create_job(body: JobRequest, user: dict = Depends(require_operator)) -> dict:
    return _create_job(body, user)


def _create_job(body: JobRequest, user: dict, parent: Job | None = None) -> dict:
    """Tạo ca. ``parent``: ca trước trong cùng hội thoại (sửa tiếp, code cộng dồn bản sửa đạt của các ca trước)."""
    preview = _lookup(body.requestId)
    if preview["missingFiles"]:
        raise HTTPException(400, "Tệp gốc của req không còn trên đĩa nên không chạy lại được.")
    if not claude_runner.available():
        raise HTTPException(503, "Máy chưa có lệnh claude.")
    # Hai ca cùng req chạy song song sẽ xoá cache OCR của nhau (mỗi lần chạy lại phải OCR mới) → chặn.
    other = service.active_for(preview["requestId"])
    if other:
        raise HTTPException(409, f"Req này đang có ca {other.data['id']} chạy hoặc xếp hàng. Chờ ca đó xong (hoặc dừng nó) "
                                 "rồi mới tạo ca mới cho cùng req.")
    # Cùng bộ kiểm tra web đã hiện (/preflight): thủ tục không có trên bản production, Docker tắt, không backend thử nào sống.
    blocking = _blocking(request_checks(preview) + system_checks())
    if blocking:
        raise HTTPException(400, "Chưa tạo ca được. " + " ".join(blocking))
    if body.target == "troly" and body.mode == "portal":
        raise HTTPException(400, "Trợ lý hồ sơ hiện chỉ chạy được ở chế độ Chỉ gọi backend: bot chưa tự lái được luồng trợ lý trên cổng.")
    busy_portal = service.active_portal() if body.mode == "portal" else None
    if busy_portal:
        raise HTTPException(409, f"Ca {busy_portal.data['id']} đang dùng cửa sổ bot trên cổng thật. Chờ ca đó xong (hoặc dừng nó), "
                                 "hoặc tạo ca ở chế độ Chỉ gọi backend.")
    runner = runner_hub.get(body.runnerId) if body.runnerId and body.mode == "portal" else None
    if body.runnerId and body.mode == "portal" and not (runner and runner.connected):
        raise HTTPException(400, "Trình chạy bot trên máy của bạn chưa nối. Chạy lệnh trình chạy trên máy đó rồi tạo ca lại.")
    if body.mode == "portal":
        problem = browser.preflight(remote=runner is not None)
        if problem:
            raise HTTPException(400, problem)
    # Tài khoản chạy lại luôn do dịch vụ dựng sẵn (cùng xã / tỉnh với tài khoản đã điền req), web không hỏi. API vẫn nhận
    # cặp tài khoản + mật khẩu nếu được gửi kèm, cho script cũ.
    username = body.replayUsername.strip()
    if username and not body.replayPassword:
        raise HTTPException(400, "Gửi tài khoản chạy lại thì phải kèm mật khẩu, hoặc bỏ cả hai để dịch vụ tự dựng tài khoản test.")
    try:
        slot, backend = _live_slot()
        credentials = (
            {"username": username, "password": body.replayPassword} if username
            else service.shadow_credentials(preview["account"], slot)
        )
        # Đăng nhập thử ngay: hỏng thì báo liền, đừng để chạy được nửa đường mới hỏng.
        account = replay.login(credentials["username"], credentials["password"], backend)["user"]
    except replay.LoginError as reason:
        raise HTTPException(400, str(reason)) from reason
    # Tài khoản bị đổi tên (Mongo local đã có tên đó của người khác) không còn báo lên ca: người dùng bỏ câu này 14/12/2026.
    warnings = []
    source = preview["account"]
    if (account.get("xa"), account.get("tinh")) != (source.get("xa"), source.get("tinh")):
        warnings.append(
            f"Tài khoản chạy lại {account.get('username')} ({account.get('xa')}, {account.get('tinh')}) khác đơn vị của req "
            f"({source.get('xa')}, {source.get('tinh')}), các ô phụ thuộc xã/tỉnh có thể ra khác lượt gốc."
        )
    applicant = {k: v.strip() for k, v in (body.applicant.model_dump() if body.applicant else {}).items() if v.strip()}
    thread, base = None, []
    if parent is not None:
        try:
            base = orchestrator.thread_base(parent)
            thread = orchestrator.thread_info(parent, base)
        except orchestrator.ThreadError as reason:
            raise HTTPException(409, str(reason)) from reason
        if (parent.data.get("fix") or {}).get("unverified") and not (parent.data["fix"] or {}).get("reverted"):
            warnings.append(f"Code chưa đạt (Cần người xem) của ca {parent.data['id']} không được cộng dồn sang ca này.")
    job = Job.create(
        request_id=preview["requestId"],
        description=body.description.strip(),
        created_by=user.get("username", ""),
        created_role=role_of(user),
        settings={
            "runs": body.runs, "maxRounds": body.maxRounds, "reproduce": body.reproduce,
            "replayAccount": credentials["username"], "replayShadow": not username, "applicant": applicant, "mode": body.mode,
            "target": body.target, "kind": preview.get("kind") or "autofill",
            "replayOverrides": _overrides(body.replayOverrides, preview.get("kind") or "autofill"),
            "runner": runner.id if runner else None, "runnerMachine": runner.info.get("machine") if runner else None,
        },
        preview=preview,
        warnings=warnings,
        thread=thread,
    )
    if base:
        orchestrator.write_thread_base(job.dir, base)
    secret = {k: credentials[k] for k in ("username", "password", "shadowOf", "renamed") if credentials.get(k)}
    service.enqueue(job, secret)
    return service.view(job)


@app.get("/agent-api/jobs")
def list_jobs(_: dict = Depends(require_operator), if_none_match: str = Header("")) -> Response:
    items = []
    for job in list(service.jobs.values()):
        summary = service.refresh(job).summary()
        summary["slot"] = job.data.get("slot")
        items.append(service.annotate(summary))
    return _json_reply({"items": sorted(items, key=lambda item: item["createdAt"], reverse=True), "busy": service.busy,
                        "slots": SLOTS, "running": service.running(), "waiting": len(service.waiting)}, if_none_match)


@app.get("/agent-api/jobs/{job_id}")
def get_job(job_id: str, _: dict = Depends(require_operator), if_none_match: str = Header("")) -> Response:
    job = service.get(job_id)
    view = service.view(job)
    view["stageEstimate"] = stage_estimates().get(view.get("stage"))
    view["threadJobs"] = _thread_jobs(job)
    successor = _successor(job_id)
    view["threadNext"] = successor.data["id"] if successor else None
    return _json_reply(view, if_none_match)


# ---- hội thoại sửa tiếp (14/12/2026): xong một ca thì sửa tiếp req khác ngay trong hội thoại đó, code cộng dồn ----

def _thread_root(job: Job) -> str:
    return (job.data.get("thread") or {}).get("id") or job.data["id"]


def _thread_jobs(job: Job) -> list[dict]:
    """Các ca cùng hội thoại (cả ca này), cũ trước. Một ca lẻ → []."""
    root = _thread_root(job)
    rows = [other for other in list(service.jobs.values()) if _thread_root(other) == root]
    if len(rows) < 2:
        return []
    out = []
    for other in sorted(rows, key=lambda j: j.data["createdAt"]):
        data = other.data
        fix = data.get("fix") or {}
        out.append({
            "id": data["id"], "requestId": data["requestId"], "label": (data.get("case") or {}).get("label"),
            "description": data["description"], "status": data["status"], "outcome": data.get("outcome"),
            "createdAt": data["createdAt"],
            "fixed": bool(fix) and not fix.get("reverted") and not fix.get("reverting") and not fix.get("unverified"),
        })
    return out


def _successor(job_id: str) -> Job | None:
    """Ca sửa tiếp ngay sau ca này trong hội thoại (ca chạy lỗi trước khi dựng khu làm việc thì không tính)."""
    for other in list(service.jobs.values()):
        if (other.data.get("thread") or {}).get("prev") == job_id and not (
                other.data["status"] in ("failed", "stopped") and not other.data.get("workspace")):
            return other
    return None


# Kiểm "đã có ca sau chưa" rồi tạo ca phải liền một mạch (hai lần bấm cùng lúc không đẻ hai ca sau), và không xen với hoàn tác
# ca trước (đọc bản sửa để cộng dồn đúng lúc nó đang bị gỡ).
_THREAD_LOCK = threading.Lock()


def _carried(job: Job) -> bool:
    """Bản sửa của ca đã được cộng dồn sang ca sau (bản sửa đạt, chưa hoàn tác) — ca sau có, nên ca này không gỡ riêng được."""
    fix = job.data.get("fix") or {}
    return bool(fix) and not fix.get("reverted") and not fix.get("unverified")


class NextRequest(BaseModel):
    requestId: str
    description: str = Field(min_length=5, max_length=4000)


@app.post("/agent-api/jobs/{job_id}/next")
def next_job(job_id: str, body: NextRequest, user: dict = Depends(require_operator)) -> dict:
    """Sửa tiếp một req khác trong hội thoại của ca ``job_id``: ca mới giữ số lần chạy kiểm, số vòng, sản phẩm của ca trước (chỉ
    gọi backend; cài đặt chạy lại theo từng req không chép), code cộng dồn bản sửa đạt."""
    with _THREAD_LOCK:
        return _next_job(job_id, body, user)


def _next_job(job_id: str, body: NextRequest, user: dict) -> dict:
    parent = service.get(job_id)
    status = parent.data["status"]
    if status in _ACTIVE or status == _HANDOFF:
        raise HTTPException(409, "Ca này chưa xong: chờ ca kết thúc rồi mới sửa tiếp req khác.")
    fix = parent.data.get("fix") or {}
    if fix.get("reverting"):
        raise HTTPException(409, "Ca này đang hoàn tác bản sửa, chờ xong rồi sửa tiếp.")
    if not USE_WORKSPACE and fix.get("unverified") and not fix.get("reverted"):
        # Kiểu cũ sửa thẳng repo người phát triển, không dọn cây giữa hai ca: code chưa đạt sẽ lọt vào ca sau.
        raise HTTPException(409, "Ca này còn để lại code chưa đạt (Cần người xem) trong repo: hoàn tác trước rồi mới sửa tiếp.")
    successor = _successor(job_id)
    if successor:
        raise HTTPException(409, f"Hội thoại đã sửa tiếp ở ca {successor.data['id']}: mở ca đó để sửa tiếp.")
    settings = parent.data.get("settings") or {}
    request = JobRequest(
        requestId=body.requestId, description=body.description,
        runs=min(max(int(settings.get("runs") or DEFAULT_RUNS), 1), MAX_RUNS),
        maxRounds=min(max(int(settings.get("maxRounds") or DEFAULT_ROUNDS), 1), MAX_ROUNDS),
        reproduce=bool(settings.get("reproduce")), target=settings.get("target") or "autofill", mode="api",
    )
    return _create_job(request, user, parent=parent)


@app.get("/agent-api/jobs/{job_id}/thread-patch")
def thread_patch(job_id: str, _: dict = Depends(require_operator)) -> Response:
    """Patch gộp bản sửa đạt của cả hội thoại tới ca này, so với bản release."""
    try:
        patch = orchestrator.thread_patch(service.get(job_id))
    except orchestrator.ThreadError as reason:
        raise HTTPException(409, str(reason)) from reason
    return Response(patch, media_type="text/plain; charset=utf-8")


@app.get("/agent-api/jobs/{job_id}/runs")
def get_runs(job_id: str, _: dict = Depends(require_operator)) -> dict:
    """Output đầy đủ của các lần chạy lại — nặng nên tách khỏi API thăm dò mỗi 2 giây."""
    job = service.get(job_id)
    phases = []
    for path in sorted((job.dir / "replay").glob("*/runs.json")):
        phases.append({"phase": path.parent.name, "runs": json.loads(path.read_text(encoding="utf-8"))})
    phases.sort(key=lambda item: (item["phase"] != "reproduce", item["phase"]))
    return {"phases": phases}


def _cases(job: Job) -> Path:
    """Thư mục chứng cứ theo luồng đã chạy ca (mỗi luồng song song một khu làm việc)."""
    slot = int(job.data.get("slot") or 0)
    return CASES if slot == SLOT else slot_cases(slot)


def _original_run(job: Job) -> dict | None:
    """Lượt gốc của req dưới dạng một lần chạy, để tab trường so ngay với các lần chạy lại (giống web trace)."""
    case_dir = _cases(job) / job.data["id"] / "case"
    try:
        fields = json.loads((case_dir / "fields.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    response: dict = {"fields": fields, "requestId": job.data["requestId"]}
    plan_file = case_dir / "attach_plan.json"
    if plan_file.is_file():
        try:
            response["attachments"] = json.loads(plan_file.read_text(encoding="utf-8")).get("plan") or []
        except ValueError:
            pass
    return {"n": 1, "status": "ok", "requestId": job.data["requestId"], "response": response, "startedAt": job.data["case"].get("createdAt")}
@app.get("/agent-api/jobs/{job_id}/shots/{phase}/{number}")
def get_shot(job_id: str, phase: str, number: int, _: dict = Depends(require_operator)) -> FileResponse:
    """Ảnh chụp cổng thật sau một lần điền."""
    job = service.get(job_id)
    if not re.fullmatch(r"reproduce|round\d+", phase):
        raise HTTPException(400, "Sai tên lượt")
    path = job.dir / "replay" / phase / f"run{number}.png"
    if not path.is_file():
        raise HTTPException(404, "Không có ảnh")
    return FileResponse(path, media_type="image/png")


@app.get("/agent-api/jobs/{job_id}/steps/{phase}/{number}/{step}")
def get_step_shot(job_id: str, phase: str, number: int, step: int, _: dict = Depends(require_operator)) -> FileResponse:
    """Ảnh chụp cổng ở một bước của một lần chạy trên cổng thật (browser.PortalBot.step)."""
    job = service.get(job_id)
    if not re.fullmatch(r"reproduce|round\d+", phase) or number < 1 or step < 1:
        raise HTTPException(400, "Sai tên lượt / số lần / số bước")
    path = job.dir / "replay" / phase / f"run{number}_step{step}.png"
    if not path.is_file():
        raise HTTPException(404, "Không có ảnh")
    return FileResponse(path, media_type="image/png")


# ---- Theo dõi trên Chrome (14/12/2026) ------------------------------------------------------------------------------------
# Cán bộ tự làm trên Chrome của mình với bản clone trợ lý (tro-ly-nguoi-dan-extension-theo-doi): extension gửi từng bước
# (bản chụp trang + ảnh màn hình) về ca. Mã theo dõi "<mã ca>.<bí mật>" do web cấp; chỉ lưu băm của bí mật. Dữ liệu nằm ở
# runs/<ca>/watch/, tách khỏi job.json (tiến trình con chạy ca ghi đè job.json) nên ca đang chạy hay đã xong đều nhận được.
_WATCH_MAX_STEPS = 2000
_WATCH_META_MAX = 400_000
_WATCH_SHOT_MAX = 2 * 1024 * 1024
_WATCH_FRAME_MAX = 4 * 1024 * 1024
_WATCH_FRAMES = 6
_WATCH_TRIGGERS = {"step", "fill", "attach", "submit", "error", "stuck", "toast", "submitted", "bug_report", "chat"}
_PAGE_KEYS = ("wizardStep", "formKind", "attachmentTarget", "lcStep", "ltStep", "bnTab", "agencyBlock", "loginPage",
              "infoModal", "procedureKey", "procedure", "title")
_watch_lock = threading.Lock()


def _watch_dir(job: Job) -> Path:
    return job.dir / "watch"


def _watch_token(job: Job) -> dict:
    try:
        return json.loads((_watch_dir(job) / "token.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _plain(url: str) -> str:
    """Bỏ query / fragment: link cổng hay mang mã hồ sơ, token."""
    match = re.match(r"^(https?://[^/?#\s]+[^?#\s]*)", str(url or ""))
    return match.group(1)[:500] if match else ""


def _watch_steps(job: Job) -> list[dict]:
    folder = _watch_dir(job)
    steps = []
    for path in sorted(folder.glob("step*.json"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0)):
        try:
            steps.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return steps


@app.post("/agent-api/jobs/{job_id}/watch")
def watch_code(job_id: str, user: dict = Depends(require_operator)) -> dict:
    """Cấp (lại) mã theo dõi cho ca. Cấp lại thì mã cũ hết hiệu lực; các bước đã nhận giữ nguyên."""
    job = service.get(job_id)
    secret = secrets.token_urlsafe(24)
    folder = _watch_dir(job)
    folder.mkdir(parents=True, exist_ok=True)
    token = {"hash": hashlib.sha256(secret.encode()).hexdigest(), "createdAt": datetime.now().isoformat(timespec="seconds"),
             "by": user.get("username") or user.get("email") or ""}
    (folder / "token.json").write_text(json.dumps(token, ensure_ascii=False), encoding="utf-8")
    return {"code": f"{job_id}.{secret}", "createdAt": token["createdAt"]}


@app.get("/agent-api/jobs/{job_id}/watch")
def watch_view(job_id: str, _: dict = Depends(require_operator)) -> dict:
    job = service.get(job_id)
    token = _watch_token(job)
    return {"active": bool(token.get("hash")), "createdAt": token.get("createdAt"), "steps": _watch_steps(job)}


@app.get("/agent-api/jobs/{job_id}/watch/{k}/shot")
def watch_shot(job_id: str, k: int, _: dict = Depends(require_operator)) -> FileResponse:
    job = service.get(job_id)
    path = _watch_dir(job) / f"step{k}.jpg"
    if k < 1 or not path.is_file():
        raise HTTPException(404, "Không có ảnh")
    return FileResponse(path, media_type="image/jpeg")


@app.post("/agent-api/watch/steps")
async def watch_step(request: Request, x_watch_code: str = Header("")) -> dict:
    """Extension bản clone gửi một bước (multipart: meta, conv, screenshot, frame×n). Không cần đăng nhập web: mã theo dõi
    của đúng ca là chìa khoá. Đọc form tay: fastapi cũ không nhận list[UploadFile] khi chỉ có một tệp."""
    job_id, _, secret = x_watch_code.partition(".")
    job = service.jobs.get(job_id) if re.fullmatch(r"[A-Za-z0-9_-]{4,80}", job_id or "") else None
    if job is None:
        raise HTTPException(404, "Không tìm thấy ca")
    token = _watch_token(job)
    if not token.get("hash") or not secret or not secrets.compare_digest(
            hashlib.sha256(secret.encode()).hexdigest(), token["hash"]):
        raise HTTPException(401, "Mã theo dõi không đúng hoặc đã được cấp lại")
    form = await request.form()
    meta = form.get("meta")
    conv = form.get("conv") or ""
    screenshot = form.get("screenshot")
    if not isinstance(meta, str):
        raise HTTPException(422, "Thiếu meta")
    if screenshot is not None and isinstance(screenshot, str):
        screenshot = None
    frame = [item for item in form.getlist("frame") if not isinstance(item, str)]
    if not isinstance(conv, str):
        conv = ""
    if len(meta) > _WATCH_META_MAX:
        raise HTTPException(413, "Nhật ký quá lớn")
    try:
        data = json.loads(meta)
    except ValueError as reason:
        raise HTTPException(422, "meta không phải JSON") from reason
    if not isinstance(data, dict):
        raise HTTPException(422, "meta phải là object")
    shot = await screenshot.read(_WATCH_SHOT_MAX + 1) if screenshot is not None else b""
    if len(shot) > _WATCH_SHOT_MAX:
        raise HTTPException(413, "Ảnh quá lớn")
    if shot and not shot.startswith(b"\xff\xd8\xff"):
        raise HTTPException(422, "Ảnh phải là JPEG")
    frames: list[bytes] = []
    for upload in (frame or [])[:_WATCH_FRAMES]:
        body = await upload.read(_WATCH_FRAME_MAX + 1)
        if len(body) > _WATCH_FRAME_MAX:
            raise HTTPException(413, "DOM quá lớn")
        frames.append(body)
    folder = _watch_dir(job)
    page = data.get("page") if isinstance(data.get("page"), dict) else {}
    steplog = data.get("steplog") if isinstance(data.get("steplog"), list) else []
    with _watch_lock:
        k = len(list(folder.glob("step*.json"))) + 1
        if k > _WATCH_MAX_STEPS:
            raise HTTPException(429, f"Ca đã nhận đủ {_WATCH_MAX_STEPS} bước")
        trigger = str(data.get("trigger") or "")
        step = {
            "k": k,
            "trigger": trigger if trigger in _WATCH_TRIGGERS else "step",
            "at": data.get("at") if isinstance(data.get("at"), (int, float)) else None,
            "receivedAt": datetime.now().isoformat(timespec="seconds"),
            "url": _plain(data.get("url")),
            "page": {key: str(page[key])[:200] for key in _PAGE_KEYS if page.get(key) not in (None, "")},
            "steplog": [{key: (str(item.get(key))[:300] if key != "t" else item.get(key))
                         for key in ("t", "src", "action", "detail", "result", "frame") if item.get(key) not in (None, "")}
                        for item in steplog[-80:] if isinstance(item, dict)],
            "conv": str(conv or "")[:64],
            "extVersion": str(data.get("extVersion") or "")[:32],
            "shot": bool(shot),
            "frames": len(frames),
        }
        folder.mkdir(parents=True, exist_ok=True)
        if shot:
            (folder / f"step{k}.jpg").write_bytes(shot)
        for n, body in enumerate(frames):
            (folder / f"step{k}_frame{n}.html.gz").write_bytes(body)
        (folder / f"step{k}.json").write_text(json.dumps(step, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "k": k}


@app.post("/agent-api/jobs/{job_id}/ready")
def job_ready(job_id: str, _: dict = Depends(require_operator)) -> dict:
    """Người dùng đã đăng nhập và mở tới tờ khai trên cửa sổ bot."""
    job = service.get(job_id)
    if not service.refresh(job).data.get("human"):
        raise HTTPException(409, "Job không chờ thao tác nào")
    if job_id in service.attached:  # ca chạy ở tiến trình con: gửi xuống (orchestrator.watch_control)
        service.send(job, "ready.json", {})
        view = service.view(job)
        view["human"] = None
        return view
    job.ready.set()
    return service.view(job)


# ---- tệp gốc + văn bản OCR từng lần chạy (tab "Tệp & OCR" của màn kết quả) ----------------------------------------------

_PHASE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_OCR_HEADER = re.compile(r"^===== (.+?) =====[ \t]*$", re.M)


def _case_path(job: Job, name: str) -> Path:
    """Tệp / thư mục của ca: trong khu làm việc (ca đang chạy) hoặc bản giữ ở thư mục job (orchestrator.keep_case_files),
    vì khu làm việc xoá chứng cứ ca cũ khi ca sau bắt đầu."""
    live = _cases(job) / job.data["id"] / "case" / name
    return live if live.exists() else job.dir / "case" / name


def _case_files(job: Job) -> list[dict]:
    """Tệp gốc đã chép vào ca (case/files/). Backend lưu tệp dạng "<số thứ tự 2 chữ số>_<tên>" nên khớp theo tiền tố."""
    files_dir = _case_path(job, "files")
    on_disk = sorted(p for p in files_dir.iterdir() if p.is_file()) if files_dir.is_dir() else []
    listed = (job.data.get("case") or {}).get("files") or [{"name": p.name} for p in on_disk]
    out = []
    for index, item in enumerate(listed):
        path = next((p for p in on_disk if p.name.startswith(f"{index:02d}_")), None)
        if path is None and len(on_disk) == len(listed):
            path = on_disk[index]
        out.append({"index": index, "name": str(item.get("name") or (path.name if path else f"tệp {index + 1}")),
                    "size": item.get("size"), "path": path})
    return out


def _file_mime(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


@app.get("/agent-api/jobs/{job_id}/files")
def job_files(job_id: str, _: dict = Depends(require_operator)) -> dict:
    job = service.get(job_id)
    items = []
    for item in _case_files(job):
        path = item.pop("path")
        if path is not None:
            mime = _file_mime(path)
            item.update(available=True, type=mime, size=item.get("size") or path.stat().st_size,
                        sha256=hashlib.sha256(path.read_bytes()).hexdigest(), pages=evidence.page_count(path, mime))
        else:
            item.update(available=False)
        items.append(item)
    return {"files": items}


@app.get("/agent-api/jobs/{job_id}/files/{index}")
def job_file(job_id: str, index: int, user: dict = Depends(require_operator)) -> FileResponse:
    """Tệp gốc để xem trong trang (PDF / ảnh). Là giấy tờ thật của người dân → ghi nhật ký truy cập như màn tái hiện."""
    job = service.get(job_id)
    files = _case_files(job)
    if not 0 <= index < len(files) or files[index]["path"] is None:
        raise HTTPException(404, "Không còn tệp gốc này trong ca")
    path = files[index]["path"]
    lab.audit(user, "xem tệp gốc của ca Agent tự sửa", job.data["requestId"], job=job.data["id"], file=index)
    return FileResponse(path, media_type=_file_mime(path), headers={"Content-Disposition": "inline", "Cache-Control": "private, no-store"})


def split_ocr(text: str, names: list[str]) -> list[str | None]:
    """Tách văn bản OCR gộp ("===== <tên tệp> (<nhà cung cấp>) =====" trước mỗi tệp) về từng tệp, theo thứ tự `names`.
    Không có tiêu đề nào khớp tên thì chia theo thứ tự khi số khúc bằng số tệp; còn lại để None (web hiện bản gộp)."""
    heads = list(_OCR_HEADER.finditer(text or ""))
    chunks = []
    for i, head in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[head.end():end].strip()
        chunks.append((head.group(1).strip(), re.sub(r"\s*\n---\s*$", "", body).strip()))
    out: list[str | None] = [None] * len(names)
    used: set[int] = set()
    for index, name in enumerate(names):
        for k, (header, body) in enumerate(chunks):
            if k not in used and (header == name or header.startswith(f"{name} (")):
                out[index] = body
                used.add(k)
                break
    if not used and chunks and len(chunks) == len(names):
        out = [body for _, body in chunks]
    return out


def _run_ocr_refs(request_id: str | None, kind: str) -> list[dict]:
    """Thông tin OCR từng tệp của lượt chạy lại (số trang, cache, nhà cung cấp…) trong Mongo của backend thử."""
    if not request_id:
        return []
    try:
        doc = replay.database().trace_steps.find_one({"_id": f"{request_id}:{kind}"}, {"ocr": 1})
    except Exception:  # noqa: BLE001 — Mongo thử tắt: vẫn trả văn bản đã ghi ra đĩa
        return []
    return [r for r in (doc or {}).get("ocr") or [] if isinstance(r, dict)]


@app.get("/agent-api/jobs/{job_id}/runs/{phase}/{n}/ocr")
def run_ocr(job_id: str, phase: str, n: int, _: dict = Depends(require_operator)) -> dict:
    """Văn bản OCR của MỘT lần chạy (mỗi lần chạy lại OCR mới nên mỗi lần một bản), tách theo tệp."""
    if not _PHASE.match(phase) or n < 1:
        raise HTTPException(400, "Lần chạy không hợp lệ")
    job = service.get(job_id)
    if phase == "original":
        source, request_id = _case_path(job, "ocr.txt"), job.data["requestId"]
    else:
        # replay.replay ghi vào thư mục job rồi mới chép sang ca (orchestrator), như /runs đang đọc.
        replay_dir = job.dir / "replay" / phase
        if not replay_dir.is_dir():
            replay_dir = _cases(job) / job.data["id"] / "replay" / phase
        source = replay_dir / f"run{n}_ocr.txt"
        try:
            runs = json.loads((replay_dir / "runs.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            runs = []
        request_id = next((r.get("requestId") for r in runs if isinstance(r, dict) and r.get("n") == n), None)
    try:
        text = source.read_text(encoding="utf-8")
    except OSError:
        text = ""
    files = _case_files(job)
    names = [f["name"] for f in files]
    kind = "attach" if (job.data.get("settings") or {}).get("kind") == "attach" else "autofill"
    refs = {str(r.get("name")): r for r in (_run_ocr_refs(request_id, kind) if phase != "original" else [])}
    keep = ("pages", "chars", "cache", "provider", "error", "ms")
    return {
        "phase": phase, "n": n, "requestId": request_id, "text": text,
        "files": [{"index": i, "name": name, "text": body, **{k: refs.get(name, {}).get(k) for k in keep}}
                  for i, (name, body) in enumerate(zip(names, split_ocr(text, names)))],
    }


class Approval(BaseModel):
    round: int = Field(ge=1)
    decision: Literal["approve", "retry", "reject"]
    note: str = Field("", max_length=3000)


@app.post("/agent-api/jobs/{job_id}/approval")
def approve_fix(job_id: str, body: Approval, user: dict = Depends(require_dev)) -> dict:
    """Người vận hành duyệt bản sửa đã qua test. Chỉ sau bước này mã mới build Docker, nạp extension và chạy kiểm."""
    job = service.get(job_id)
    note = body.note.strip()
    with service.lock, job.lock:
        pending = job.data.get("approval")
        # Khoá chống bấm hai lần gồm cả loại khung: trên cổng thật cùng một vòng có khung duyệt bản sửa rồi khung xem kết quả.
        sent = ("approval", pending.get("round"), pending.get("kind")) if pending else None
        if not pending or job.decided.is_set() or (sent and service.sent.get(job_id) == sent):
            raise HTTPException(409, "Job không chờ duyệt bản sửa nào")
        # Bấm trên trang cũ đang hiện patch của vòng trước thì không được duyệt nhầm patch của vòng sau.
        if pending["round"] != body.round:
            raise HTTPException(409, f"Khung duyệt đã sang vòng {pending['round']}: tải lại trang và xem patch mới")
        if body.decision == "retry" and not pending.get("canRetry"):
            raise HTTPException(400, "Đây là vòng cuối, không còn vòng để làm lại: chọn đồng ý hoặc dừng.")
        if body.decision == "retry" and not note:
            raise HTTPException(400, "Làm lại thì cần ghi góp ý để hội đồng biết phải sửa khác đi thế nào.")
        verdict = {"decision": body.decision, "note": note, "by": user.get("username", "")}
        if job_id in service.attached:
            # Ca chạy ở tiến trình con: gửi xuống, tiến trình đó tự kiểm lại đúng khung rồi mới nhận (orchestrator.deliver_verdict).
            service.send(job, "verdict.json", {"kind": "approval", "approvalKind": pending.get("kind"), "round": body.round, **verdict})
            service.sent[job_id] = sent
            view = service.view(job)
            view["approval"] = None
            return view
        job.verdict = verdict
        job.decided.set()
    return service.view(job)


class PlanReview(BaseModel):
    round: int = Field(ge=1)
    revision: int = Field(ge=1)
    # handoff = gửi feedback cho dev (ghi trong note): ca nhả luồng, chờ dev nhận rồi mới sửa code.
    decision: Literal["approve", "retry", "reject", "handoff"]
    note: str = Field("", max_length=3000)


@app.post("/agent-api/jobs/{job_id}/plan")
def review_plan(job_id: str, body: PlanReview, user: dict = Depends(require_operator)) -> dict:
    """Người vận hành duyệt kế hoạch sửa của trọng tài, trước khi agent đụng vào code. Đồng ý cho sửa chỉ dev bấm được;
    tester gửi feedback cho dev (handoff), yêu cầu lập lại hoặc dừng."""
    job = service.get(job_id)
    note = body.note.strip()
    if body.decision == "approve" and role_of(user) != "dev":
        raise HTTPException(403, "Tài khoản tester không cho agent sửa code: bấm Gửi feedback cho dev.")
    if body.decision == "reject" and role_of(user) != "dev" and job.data.get("createdBy") != user.get("username"):
        # Như nút Dừng: tester chỉ kết thúc được ca mình tạo.
        raise HTTPException(403, "Tester chỉ dừng được ca mình tạo: gửi feedback để dev quyết.")
    if body.decision == "handoff" and not note:
        raise HTTPException(400, "Ghi feedback cho dev trước khi gửi: kế hoạch đúng / sai chỗ nào, cần lưu ý gì.")
    with service.lock, job.lock:
        pending = job.data.get("planApproval")
        sent = ("plan", pending.get("round"), pending.get("revision")) if pending else None
        if not pending or job.decided.is_set() or (sent and service.sent.get(job_id) == sent):
            raise HTTPException(409, "Job không chờ duyệt kế hoạch nào")
        # Trang cũ còn hiện kế hoạch trước thì không được duyệt nhầm kế hoạch mới.
        if (pending["round"], pending["revision"]) != (body.round, body.revision):
            raise HTTPException(409, "Kế hoạch đã được lập lại: tải lại trang và đọc kế hoạch mới")
        if body.decision == "retry" and not pending.get("canRevise"):
            raise HTTPException(400, "Đã hết lượt yêu cầu lập lại kế hoạch trong vòng này: chọn đồng ý hoặc dừng.")
        if body.decision == "retry" and not note:
            raise HTTPException(400, "Yêu cầu lập lại thì cần ghi góp ý để trọng tài biết phải đổi kế hoạch thế nào.")
        verdict = {"decision": body.decision, "note": note, "by": user.get("username", "")}
        if job_id in service.attached:
            service.send(job, "verdict.json", {"kind": "plan", "round": body.round, "revision": body.revision, **verdict})
            service.sent[job_id] = sent
            view = service.view(job)
            view["planApproval"] = None
            return view
        job.verdict = verdict
        job.decided.set()
    return service.view(job)


def _require_control(job: Job, user: dict, message: str) -> None:
    """Dừng / tạm dừng / chạy lại: dev bấm mọi ca, tester chỉ ca mình tạo khi dev chưa nhận sửa."""
    if role_of(user) != "dev" and (
        job.data.get("createdBy") != user.get("username") or (job.data.get("handoff") or {}).get("claim")
    ):
        raise HTTPException(403, message)


@app.post("/agent-api/jobs/{job_id}/stop")
def stop_job(job_id: str, user: dict = Depends(require_operator)) -> dict:
    job = service.get(job_id)
    _require_control(job, user, "Tester chỉ dừng được ca mình tạo, khi dev chưa nhận sửa.")
    with service.lock:
        if job.data["status"] not in _ACTIVE:
            raise HTTPException(409, "Job không còn chạy")
        if job_id in service.attached:
            service.send(job, "stop", {"at": now()})  # tiến trình con dừng, hoàn tác, ghi "Đã dừng theo yêu cầu."
            return service.view(job)
        job.cancel.set()
        if job.data["status"] == "queued":
            # Còn xếp hàng, chưa đụng gì: dừng luôn, không chờ tới lượt.
            if job_id in service.waiting:
                service.waiting.remove(job_id)
            service.secrets.pop(job_id, None)
            job.log("Đã dừng khi còn xếp hàng, chưa chạy gì.")
            job.update(status="stopped")
        else:
            job.log("Đang dừng và hoàn tác…")
    return service.view(job)


@app.post("/agent-api/jobs/{job_id}/pause")
def pause_job(job_id: str, user: dict = Depends(require_operator)) -> dict:
    """Tạm dừng ca đang chạy (09/12/2026): tiến trình con dừng ở chỗ an toàn kế tiếp (giữa hai bước, giữa hai cặp lần chạy lại),
    giữ nguyên code đang sửa, backend thử, kết quả đã có, chờ bấm Tiếp tục. Bước đang chạy (agent, build, lần chạy lại) chạy cho
    xong; ca vẫn giữ luồng trong lúc dừng."""
    job = service.get(job_id)
    _require_control(job, user, "Tester chỉ tạm dừng được ca mình tạo, khi dev chưa nhận sửa.")
    by = user.get("username", "")
    with service.lock:
        if job.data["status"] != "running" or job_id not in service.attached:
            raise HTTPException(409, "Ca không chạy nên không có gì để tạm dừng.")
        if job.data.get("hold") or job.data.get("pauseRequest"):
            raise HTTPException(409, "Ca đang tạm dừng hoặc đã có lệnh tạm dừng: tải lại trang.")
        if job.data.get("approval") or job.data.get("planApproval"):
            raise HTTPException(409, "Ca đang chờ duyệt, không có gì chạy để tạm dừng.")
        service.send(job, "pause", {"by": by, "at": now()})
    view = service.view(job)
    view["pauseRequest"] = {"by": by, "at": now()}
    return view


class Resume(BaseModel):
    # holdId: đúng lần giữ ca đang hiện trên trang (bấm trên trang cũ thì bị bỏ). Để trống + continue = huỷ lệnh tạm dừng khi ca
    # chưa kịp dừng.
    holdId: str = Field("", max_length=40)
    action: Literal["retry", "continue"] = "continue"


@app.post("/agent-api/jobs/{job_id}/resume")
def resume_job(job_id: str, body: Resume, user: dict = Depends(require_operator)) -> dict:
    """Ca đang giữ (bước lỗi vì mất mạng, hoặc tạm dừng): bấm Chạy lại bước đó / đi tiếp / Tiếp tục. Tiến trình con tự kiểm lại
    đúng lần giữ rồi mới nhận (orchestrator.deliver_resume)."""
    job = service.get(job_id)
    _require_control(job, user, "Tester chỉ chạy tiếp được ca mình tạo, khi dev chưa nhận sửa.")
    with service.lock:
        if job.data["status"] != "running" or job_id not in service.attached:
            raise HTTPException(409, "Ca không chạy.")
        hold = job.data.get("hold")
        if hold:
            if body.holdId != hold.get("id"):
                raise HTTPException(409, "Ca đã sang lần giữ khác: tải lại trang.")
            if body.action not in {o.get("action") for o in hold.get("options") or []}:
                raise HTTPException(400, "Lần giữ ca này không có lựa chọn đó.")
            if service.sent.get(job_id) == ("hold", hold["id"]):
                raise HTTPException(409, "Đã bấm rồi, chờ ca chạy tiếp.")
        elif body.holdId or body.action != "continue" or not job.data.get("pauseRequest"):
            raise HTTPException(409, "Ca không tạm dừng, không có gì để chạy tiếp.")
        service.send(job, "resume.json", {"holdId": body.holdId, "action": body.action, "by": user.get("username", ""),
                                          "at": now()})
        if hold:
            service.sent[job_id] = ("hold", hold["id"])
    view = service.view(job)
    view["hold"] = None
    view["pauseRequest"] = None
    return view


class Claim(BaseModel):
    # approve = nhận và cho agent sửa theo kế hoạch; retry = nhận, trọng tài lập lại kế hoạch theo góp ý; reject = đóng ca.
    decision: Literal["approve", "retry", "reject"]
    note: str = Field("", max_length=3000)


@app.post("/agent-api/jobs/{job_id}/claim")
def claim_job(job_id: str, body: Claim, user: dict = Depends(require_dev)) -> dict:
    """Dev nhận feedback tester gửi: ca xếp hàng lại và chạy tiếp từ kế hoạch đã gửi (không họp lại), rồi sửa → test → dev duyệt
    bản sửa → build → chạy kiểm như ca thường. Đóng ca thì kết thúc ngay, chưa sửa dòng code nào."""
    job = service.get(job_id)
    note = body.note.strip()
    by = user.get("username", "")
    with service.lock, job.lock:
        handoff = job.data.get("handoff")
        if job.data["status"] != _HANDOFF or not handoff or handoff.get("claim"):
            raise HTTPException(409, "Ca không chờ dev nhận (đã có người nhận hoặc ca đã đóng): tải lại trang.")
        if body.decision == "retry" and not handoff.get("canRevise"):
            raise HTTPException(400, "Đã hết lượt yêu cầu lập lại kế hoạch trong vòng này: chọn nhận để sửa hoặc đóng ca.")
        if body.decision == "retry" and not note:
            raise HTTPException(400, "Yêu cầu lập lại thì cần ghi góp ý để trọng tài biết phải đổi kế hoạch thế nào.")
        if body.decision == "reject":
            close_handoff(job, by, note)
            return service.view(job)
    if not (job.data.get("settings") or {}).get("replayShadow", True):
        raise HTTPException(409, "Ca này chạy lại bằng tài khoản gửi kèm qua API, dịch vụ không giữ mật khẩu: tạo lại ca.")
    other = service.active_for(job.data["requestId"])
    if other:
        raise HTTPException(409, f"Req này đang có ca {other.data['id']} chạy hoặc xếp hàng. Chờ ca đó xong (hoặc dừng nó) rồi nhận.")
    try:
        slot, backend = _live_slot()
        credentials = service.shadow_credentials((job.data.get("case") or {}).get("account") or {}, slot)
        replay.login(credentials["username"], credentials["password"], backend)
    except replay.LoginError as reason:
        raise HTTPException(400, str(reason)) from reason
    with service.lock, job.lock:
        handoff = job.data.get("handoff")
        if job.data["status"] != _HANDOFF or not handoff or handoff.get("claim"):
            raise HTTPException(409, "Ca vừa được người khác nhận: tải lại trang.")
        handoff["claim"] = {"decision": body.decision, "note": note, "by": by, "at": now()}
        job.cancel.clear()
        job.log("Nhận feedback, " + ("cho agent sửa theo kế hoạch" if body.decision == "approve" else "yêu cầu lập lại kế hoạch")
                + (f" · {note}" if note else "") + ". Ca xếp hàng chờ luồng rảnh.", who=by)
        job.update(status="queued", error=None)
        secret = {k: credentials[k] for k in ("username", "password", "shadowOf", "renamed") if credentials.get(k)}
        service.enqueue(job, secret, task="resume")
    return service.view(job)


@app.post("/agent-api/jobs/{job_id}/revert")
def revert_job(job_id: str, _: dict = Depends(require_dev)) -> dict:
    job = service.get(job_id)
    fix = job.data.get("fix")
    if not fix or fix.get("reverted") or fix.get("reverting"):
        raise HTTPException(409, "Không có bản sửa nào để hoàn tác")
    if job_id in service.attached:
        raise HTTPException(409, "Ca vẫn đang chạy, chờ ca xong rồi mới hoàn tác.")
    with _THREAD_LOCK:
        successor = _successor(job_id)
        if successor and _carried(job):
            raise HTTPException(409, f"Bản sửa này đã cộng dồn sang ca {successor.data['id']} (ca sửa tiếp trong hội thoại): gỡ riêng "
                                     "ở đây thì ca sau vẫn mang nó. Không dùng thì đừng gộp: lấy patch của từng ca, hoặc patch gộp "
                                     "rồi bỏ phần của ca này.")
        return _revert_job(job, job_id, fix)


def _revert_job(job: Job, job_id: str, fix: dict) -> dict:
    slot = int(job.data.get("slot") or 0)
    if USE_WORKSPACE and workspace.owner(slot) != job_id:
        raise HTTPException(409, "Khu làm việc đã đặt lại cho ca sau, code của ca này không còn trên máy. Bản sửa vẫn ở nhánh "
                                 "GitHub của ca (nếu đã đẩy) và tệp fix.patch: không gộp nhánh đó là đủ.")
    if slot >= SLOTS:
        raise HTTPException(409, f"Luồng {slot + 1} của ca đã tắt (AUTOTEST_SLOTS={SLOTS}): bật lại luồng đó rồi hoàn tác, hoặc "
                                 "dùng tệp fix.patch của ca.")
    with job.lock:
        fix["reverting"] = True
    job.save()
    service.slot_tasks[slot].put(("revert", job_id))
    return service.view(job)


# ---- Xem lượt + Ca test của web 12008: tái hiện lượt, nội dung đã điền, bộ ca test, lần chạy (agents/lab.py) ----

def _lab_request_id(request_id: str) -> str:
    request_id = request_id.strip()
    if not _REQUEST_ID.match(request_id):
        raise HTTPException(400, "Mã req không hợp lệ")
    return request_id


def _lab(call, *args, status: int = 404):
    try:
        return call(*args)
    except lab.LabError as reason:
        raise HTTPException(status, str(reason)) from reason


@app.get("/agent-api/lab/runs/{request_id}")
def lab_run(request_id: str, user: dict = Depends(require_operator)) -> dict:
    request_id = _lab_request_id(request_id)
    view = _lab(lab.run_view, request_id)
    lab.audit(user, "tái hiện lượt", request_id)
    return view


@app.get("/agent-api/lab/runs/{request_id}/raw")
def lab_raw(request_id: str, user: dict = Depends(require_operator)) -> dict:
    request_id = _lab_request_id(request_id)
    bundle = _lab(lab.raw_bundle, request_id)
    lab.audit(user, "xem / tải gói ghi thô", request_id)
    return bundle


@app.get("/agent-api/lab/recent")
def lab_recent(edited: bool = True, limit: int = 40, _: dict = Depends(require_operator)) -> dict:
    return _lab(lab.recent, edited, max(1, min(limit, 200)), status=503)


class LabCase(BaseModel):
    requestId: str


@app.post("/agent-api/lab/cases")
def lab_create_case(body: LabCase, user: dict = Depends(require_operator)) -> dict:
    return _lab(lab.create_case, _lab_request_id(body.requestId), user, status=422)


@app.delete("/agent-api/lab/cases/{case_id}")
def lab_delete_case(case_id: str, user: dict = Depends(require_operator)) -> dict:
    if not re.match(r"^[A-Z]{1,4}-\d{4}$", case_id):
        raise HTTPException(400, "Chỉ xoá được ca tạo từ lượt thật")
    _lab(lab.delete_case, case_id, user)
    return {"ok": True}


@app.get("/agent-api/lab/suites")
def lab_suites(_: dict = Depends(require_operator)) -> dict:
    return lab.suites()


class LabSuiteRun(BaseModel):
    suite: str = Field(min_length=3, max_length=200)
    target: Literal["dev", "release"] = "dev"
    caseIds: list[str] | None = Field(None, max_length=500)


@app.post("/agent-api/lab/suite-runs")
def lab_start_run(body: LabSuiteRun, user: dict = Depends(require_operator)) -> dict:
    # Bản production của lab là cây backend trong khu làm việc luồng 1: chỉ chặn khi luồng đó đang có ca.
    return _lab(lambda: lab.runner.start(body.suite, body.target, body.caseIds, user, service.slots[0]), status=409)


@app.get("/agent-api/lab/suite-runs")
def lab_runs(_: dict = Depends(require_operator)) -> dict:
    return {"runs": lab.list_runs(), "current": lab.runner.current}


@app.get("/agent-api/lab/suite-runs/{no}")
def lab_run_detail(no: int, _: dict = Depends(require_operator)) -> dict:
    return _lab(lab.get_run, no)


@app.get("/agent-api/lab/config")
def lab_config(_: dict = Depends(require_operator)) -> dict:
    return lab.config_view()


def port_taken(host: str, port: int) -> bool:
    import socket

    try:
        socket.create_connection((host, port), timeout=0.5).close()
        return True
    except OSError:
        return False


def main() -> None:
    # Console Windows mặc định cp1252, in tiếng Việt là văng UnicodeEncodeError ngay lúc khởi động.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    problems = server_problems()
    if problems:
        print("Không khởi động: cấu hình server có thể đụng vào production.\n- " + "\n- ".join(problems))
        sys.exit(2)
    if port_taken("127.0.0.1" if HOST in ("", "0.0.0.0", "::") else HOST, PORT):
        # Kiểm TRƯỚC khi dọn đường hầm: bản đang chạy giữ đường hầm của nó, dọn là cắt web và Mongo nguồn của bản đó.
        print(f"Không khởi động: cổng {PORT} đã có dịch vụ agent khác đang chạy (xem http://{HOST}:{PORT}/agent-api/health). "
              "Muốn chạy code mới thì tắt bản đó trước, khi nó không bận ca nào.")
        sys.exit(3)
    if remote.enabled():
        killed = remote.cleanup_orphans()
        if killed:
            print(f"Đã tắt {killed} đường hầm ssh còn sót của lần chạy trước.", flush=True)
    if PUBLISH_WEB and remote.enabled():
        # Đưa web 12008 lên server qua đường hầm ngược; rớt thì luồng này tự nối lại.
        threading.Thread(target=remote.keep_publishing, daemon=True, name="publish-web").start()
    version = subprocess.run([claude_runner.available() or "claude", "--version"], capture_output=True, text=True).stdout.strip()
    print(f"Dịch vụ agent: http://{HOST}:{PORT} · claude {version} · backend thử {BACKEND_URL}"
          + (f" … {slot_backend(SLOTS - 1)} ({SLOTS} ca chạy cùng lúc)" if SLOTS > 1 else "")
          + (f" · đăng nhập qua {AUTH_BACKEND_URL}" if AUTH_BACKEND_URL != BACKEND_URL else ""))
    try:
        import wsproto  # noqa: F401 — uvicorn 0.29 chưa hợp websockets 14+, wsproto ổn định cho WebSocket của trình chạy bot
        ws_impl = "wsproto"
    except ImportError:
        ws_impl = "auto"
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning", ws=ws_impl)


if __name__ == "__main__":
    main()
