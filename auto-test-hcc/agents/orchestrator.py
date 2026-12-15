"""Máy trạng thái của một job: thu thập → chạy lại → họp → trọng tài → sửa → test → NGƯỜI DUYỆT → build → chạy lại → kết luận.

Phân vai: agent phân tích và viết code; mọi việc quyết định kết quả (chạy test, build, chấm 5 lần, hoàn tác) do mã
ở đây làm. Trọng tài chỉ đề ra tiêu chí, đạt hay không là do scoring.py chấm trên output thật của backend.
Code agent viết chỉ được build lên Docker và nạp vào extension sau khi người vận hành đọc patch và bấm đồng ý
(_await_approval). Không có cờ bỏ qua bước duyệt.

Hai vai (config.account_role, 06/12/2026): ca của tester dừng ở khung duyệt kế hoạch, tester gửi feedback cho dev (HANDOFF) thì
ca nhả luồng với status "handoff"; dev bấm Nhận feedback (server.claim_job) thì ca chạy tiếp từ đúng kế hoạch đó
(run(resume=True)): sửa → test → dev duyệt bản sửa → build → chạy kiểm.

Giữ ca (09/12/2026): bước gọi ra ngoài lỗi (thường do mất mạng) thì không kết thúc ca mà giữ nguyên mọi thứ chờ người bấm Chạy lại
bước đó (Orchestrator._hold); người dùng cũng Tạm dừng / Tiếp tục được giữa các bước. Lệnh đi qua control/pause, control/resume.json.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import browser
import claude_runner
import codeguard
import evidence
import publish
import regression_case
import replay
import roles
import runner_hub
import scoring
import verify
import workspace
from claude_runner import AgentError, AgentResult
from config import (
    AGENT_TIMEOUT_S, APPROVAL_TIMEOUT_S, CASES, FIXER_TIMEOUT_S, HOLD_TIMEOUT_S, JOB_BUDGET_USD, MAIN, MAX_REPAIRS,
    REGRESSION_CASES, RUNS, SLOT, SLOW_S, USE_WORKSPACE, slot_workspace,
)
from verify import Stopped

_EVENT_LIMIT = 500
_RENAMED_WARNING = "Mongo local đã có tài khoản "
_SAVE_EVERY_S = 1.0
_SAVE_RETRY_S = (0.05, 0.1, 0.2, 0.4, 0.8)
# Chạy lại ra dưới chừng này field của lượt gốc thì coi là không giống lượt gốc.
_FAITHFUL_RATIO = 0.7
# Cả hội đồng cùng một nguyên nhân, ai cũng chắc từ chừng này trở lên, thì khỏi tốn một vòng phản biện. Đo 11 ca 7–17/11:
# phản biện mất 40–107 giây và ~1,5 USD mỗi vòng mà chưa lần nào đổi nguyên nhân khi hội đồng đã đồng thuận. Ca có thể sửa
# thì trọng tài (Opus) tự soi các điểm của người phản biện (roles.arbiter_prompt(consensus=True)).
# Lỗi extension giờ sửa được (fix_extension, 09/12/2026) nên không còn nằm trong nhóm chắc chắn bỏ qua phản biện.
_NO_DEBATE = {"ocr", "input", "not_a_bug"}
_NO_DEBATE_CONFIDENCE = 80

# Hai kiểu sửa của trọng tài (người dùng chốt 09/12/2026):
# - FIX_CODE: sửa backend, kể cả thêm hỗ trợ còn thiếu cho thủ tục (lấy người nộp theo tờ khai, tách giấy tờ…). File mới chỉ
#   được tạo trong thư mục pipeline của ca; ngoài đó chỉ sửa file có sẵn. Build + chạy lại chấm như cũ.
# - FIX_EXT: backend trả đúng mà extension điền / đính sai. Chỉ sửa file có sẵn của extension, bắt buộc thêm test node. Chạy lại
#   chỉ gọi backend nên không chấm được: qua test + người duyệt thì kết thúc "fixed_extension", người dùng tự nạp extension thử.
FIX_CODE, FIX_EXT = "fix_code", "fix_extension"

# CI trước khi đẩy GitHub (người dùng yêu cầu 10/12/2026): chạy thử như GitHub Actions của repo, đỏ thì agent sửa tự vá rồi kiểm
# lại, tối đa CI_REPAIRS lần; vẫn đỏ thì đẩy bản đã duyệt. Bước chạy ngầm, không hiện trên web (ghi ở ci.json / ci.log của ca).
CI_REPAIRS = 2

HEADLINES = {
    "fixed": "Đã sửa, chạy lại đạt hết",
    "fixed_extension": "Đã sửa extension, cần thử trên cổng",
    "skipped_ocr": "Bỏ qua: lỗi do OCR đọc sai",
    "report_only": "Không sửa code, chỉ báo cáo",
    "not_reproduced": "Không tái hiện được lỗi với code hiện tại",
    "need_human": "Chưa sửa được, cần người xem",
    "not_approved": "Bản sửa không được duyệt, mọi thay đổi đã hoàn tác",
}


class _AnyEvent:
    """Huỷ khi một trong các cờ được bật: dừng job, hoặc job xong không cần baseline nữa."""

    def __init__(self, *events: threading.Event):
        self.events = events

    def is_set(self) -> bool:
        return any(e.is_set() for e in self.events)


class JobError(Exception):
    pass


class NotApproved(Exception):
    """Người duyệt bấm dừng hoặc quá giờ không ai duyệt: hoàn tác rồi kết thúc job, không sang vòng sau."""


class HandedOff(Exception):
    """Tester gửi feedback cho dev ở khung duyệt kế hoạch: ca nhả luồng, chờ dev bấm Nhận feedback (server.claim_job) rồi
    chạy tiếp từ đúng kế hoạch đó (Orchestrator.run(resume=True))."""

    def __init__(self, round_no: int, revision: int, verdict: dict, notes: list[str]):
        super().__init__("handoff")
        self.round = round_no
        self.revision = revision
        self.verdict = verdict
        self.notes = notes


# Quyết định của người duyệt (POST /agent-api/jobs/{id}/approval).
APPROVE, RETRY, REJECT = "approve", "retry", "reject"
# Khung duyệt kế hoạch còn một lựa chọn: gửi feedback cho dev (tester không được cho agent sửa code).
HANDOFF = "handoff"
# Số lần tối đa người dùng được yêu cầu trọng tài lập lại kế hoạch trong một vòng (mỗi lần là một lượt agent tốn tiền).
_PLAN_REVISIONS = 3
VERDICTS = (APPROVE, RETRY, REJECT)
PLAN_VERDICTS = (*VERDICTS, HANDOFF)

# Giữ ca (09/12/2026, POST /agent-api/jobs/{id}/resume): bước gọi ra ngoài (Claude, backend thử / OCR, Mongo, GitHub, build) lỗi —
# thường do mất mạng — thì tiến trình con KHÔNG kết thúc ca mà giữ nguyên code đang sửa, backend thử, kết quả đã có, chờ người bấm
# Chạy lại bước đó (RETRY_STEP) hoặc đi tiếp như trước khi có nút (GO_ON). Người dùng cũng bấm Tạm dừng được: ca dừng ở chỗ an
# toàn kế tiếp (giữa hai bước, giữa hai cặp lần chạy lại) rồi chờ Tiếp tục. Bấm Dừng lúc đang giữ thì hoàn tác như cũ.
RETRY_STEP, GO_ON = "retry", "continue"
# Lần chạy lại lỗi 4xx = backend thử từ chối chính yêu cầu (thủ tục không có trong registry, thiếu tệp, dữ liệu sai): chạy lại
# bao nhiêu lần cũng ra y vậy, giữ ca chờ bấm Chạy lại chỉ chiếm luồng tới hết giờ. Trừ các mã có thể tự hết khi thử lại.
_HTTP_STATUS = re.compile(r"^HTTP (\d{3})\b")
_TRANSIENT_4XX = {401, 408, 409, 423, 425, 429}


def permanent_error(run: dict) -> bool:
    match = _HTTP_STATUS.match(str(run.get("error") or ""))
    return bool(match) and 400 <= int(match.group(1)) < 500 and int(match.group(1)) not in _TRANSIENT_4XX


_STAGE_NAMES = {
    "workspace": "Dựng khu làm việc", "collect": "Thu thập chứng cứ", "reproduce": "Chạy lại trước khi sửa",
    "meeting": "Hội đồng họp", "arbiter": "Trọng tài", "plan": "Duyệt kế hoạch", "fix": "Sửa code", "test": "Kiểm tra bản sửa",
    "approve": "Duyệt bản sửa", "deploy": "Build backend thử", "retest": "Chạy kiểm", "portal": "Mở cổng",
    "review": "Xem kết quả trên cổng",
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Job:
    """Dữ liệu job là dict thuần để trả thẳng cho web; mọi thay đổi đi qua lock vì web đọc từ luồng khác."""

    def __init__(self, data: dict):
        self.data = data
        self.dir: Path = RUNS / data["id"]
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self.ready = threading.Event()  # người dùng bấm "Đã tới tờ khai" trên web
        self.decided = threading.Event()  # người duyệt đã bấm một nút ở khung duyệt bản sửa
        self.verdict: dict | None = None
        self.resumed = threading.Event()  # đã bấm Chạy lại / Tiếp tục ở lần giữ ca đang chờ (deliver_resume)
        self.resume_with: dict | None = None
        self.pause_requested = threading.Event()  # đã bấm Tạm dừng, dừng ở chỗ an toàn kế tiếp (Orchestrator._pause_point)
        self._saved_at = 0.0

    @classmethod
    def create(cls, *, request_id: str, description: str, created_by: str, settings: dict, preview: dict, warnings: list[str],
               created_role: str = "dev", thread: dict | None = None) -> "Job":
        job_id = f"at_{datetime.now().strftime('%y%m%d%H%M%S')}{uuid.uuid4().hex[:4]}"
        job = cls({
            "id": job_id,
            "requestId": request_id,
            "description": description,
            "createdAt": now(),
            "createdBy": created_by,
            # Vai của người tạo ca (config.account_role): ca của tester quá giờ duyệt kế hoạch thì tự chuyển dev thay vì dừng.
            "createdByRole": created_role,
            # Tester gửi feedback cho dev: {round, revision, note, by, at, auto, canRevise, claim}; claim = dev đã nhận.
            "handoff": None,
            "settings": settings,
            "status": "queued",
            "stage": "collect",
            "outcome": None,
            "error": None,
            "warnings": warnings,
            "human": None,
            "approval": None,
            "case": preview,
            "reproduce": None,
            "rounds": [],
            "fix": None,
            "report": None,
            "cost": {"usd": 0.0, "calls": 0},
            "touched": [],
            "stackDirty": False,
            "events": [],
            # Ca sửa tiếp trong một hội thoại (14/12/2026): {id = ca đầu hội thoại, prev, index, pin, base, notes}. None = ca đầu.
            "thread": thread,
        })
        job.dir.mkdir(parents=True, exist_ok=True)
        job.save()
        return job

    def view(self) -> dict:
        with self.lock:
            data = json.loads(json.dumps(self.data, ensure_ascii=False))
        # Ca cũ còn lưu câu báo tài khoản chạy lại bị đổi tên: người dùng bỏ câu này (14/12/2026), không hiện nữa.
        data["warnings"] = [w for w in data.get("warnings") or [] if not str(w).startswith(_RENAMED_WARNING)]
        return data

    def summary(self) -> dict:
        with self.lock:
            data = self.data
            case = data.get("case") or {}
            handoff = data.get("handoff") or None
            return {
                "id": data["id"],
                "requestId": data["requestId"],
                "label": case.get("label"),
                "description": data["description"],
                "status": data["status"],
                "stage": data["stage"],
                "outcome": data["outcome"],
                "createdAt": data["createdAt"],
                "createdBy": data.get("createdBy"),
                "createdByRole": data.get("createdByRole") or "dev",
                "handoff": {"by": handoff.get("by"), "at": handoff.get("at"), "auto": handoff.get("auto"),
                            "claimedBy": (handoff.get("claim") or {}).get("by")} if handoff else None,
                "rounds": len(data["rounds"]),
                "cost": data["cost"],
                # Ca đang giữ: "error" = bước lỗi chờ chạy lại, "pause" = tạm dừng (danh sách ca hiện nhãn riêng).
                "hold": (data.get("hold") or {}).get("kind"),
                "thread": (data.get("thread") or {}).get("id"),
            }

    def save(self, force: bool = True) -> None:
        if not force and time.monotonic() - self._saved_at < _SAVE_EVERY_S:
            return
        with self.lock:
            text = json.dumps(self.data, ensure_ascii=False)
            self._saved_at = time.monotonic()
            temp = self.dir / "job.json.tmp"
            temp.write_text(text, encoding="utf-8")
            # Windows từ chối replace khi có tiến trình khác đang mở file (Defender, trình đọc): thử lại vài lần.
            # Hỏng hẳn thì thôi: dữ liệu vẫn còn trong RAM, lần lưu sau ghi đủ, không được làm chết job.
            for delay in _SAVE_RETRY_S:
                try:
                    os.replace(temp, self.dir / "job.json")
                    return
                except PermissionError:
                    time.sleep(delay)

    def update(self, **values) -> None:
        with self.lock:
            # Mốc vào từng bước (cả lúc ca bắt đầu / chạy tiếp, để giờ xếp hàng không tính vào bước đầu): web hiện bước đang chạy
            # đã bao lâu, dịch vụ lấy trung vị các ca cũ làm thời gian ước tính (server.stage_estimates).
            started = values.get("status") == "running" and self.data.get("status") != "running"
            if started or ("stage" in values and values["stage"] != self.data.get("stage")):
                stage = values.get("stage", self.data.get("stage"))
                self.data["stageLog"] = [*(self.data.get("stageLog") or []), {"stage": stage, "at": now()}][-_EVENT_LIMIT:]
            self.data.update(values)
        self.save()

    def log(self, text: str, level: str = "info", who: str | None = None) -> None:
        with self.lock:
            events = self.data["events"]
            events.append({"t": now(), "level": level, "who": who, "text": text})
            del events[:-_EVENT_LIMIT]
        self.save(force=level != "tool")


def keep_case_files(case_dir: Path, keep_dir: Path) -> None:
    """Giữ tệp gốc + OCR lượt gốc trong thư mục job (runs/<job>/case, gitignore) cho tab "Tệp & OCR" của web: ở khu làm
    việc, chứng cứ trong cây agent bị xoá khi ca sau bắt đầu. Thư mục job nằm ngoài cây agent đọc được."""
    if case_dir.resolve() == keep_dir.resolve():
        return
    keep_dir.mkdir(parents=True, exist_ok=True)
    if (case_dir / "files").is_dir():
        shutil.copytree(case_dir / "files", keep_dir / "files", dirs_exist_ok=True)
    if (case_dir / "ocr.txt").is_file():
        shutil.copy2(case_dir / "ocr.txt", keep_dir / "ocr.txt")


class Orchestrator:
    def __init__(self, job: Job, credentials: dict):
        self.job = job
        self.credentials = credentials
        self.settings = job.data["settings"]
        self.guard = codeguard.Guard(job.dir, troly=self.for_troly)
        # Kiểu sửa của vòng đang chạy (FIX_CODE / FIX_EXT), quyết định agent sửa được gì và kiểm tra bằng bộ test nào.
        self.fix_kind = FIX_CODE
        self.case: dict = {}
        self.attempts: list[dict] = []
        self.pre_runs: list[dict] = []
        self.touched: list[str] = []
        self.denied: list[str] = []
        # Code của vòng trượt gần nhất (đã hoàn tác để vòng sau làm lại từ code gốc): hết vòng mà chưa đạt thì đặt lại cho người xem.
        self.kept: dict | None = None
        # Cổng thật: runner = trình chạy bot trên máy người dùng (runner_hub), Chromium chạy ở máy đó thay vì máy dịch vụ.
        self.portal_state: dict = {"runner": job.data["settings"]["runner"]} if job.data["settings"].get("runner") else {}
        # Chứng cứ nằm trong cây agent đọc được: khu làm việc (mục 1) hoặc repo người phát triển (kiểu cũ).
        self.case_dir = CASES / job.data["id"] / "case"
        self.last_runs: list[dict] = []
        self.last_evaluation: dict = {}
        self._baselines = None
        self._baseline_stop = threading.Event()
        self._before: dict = {}  # mốc test trước khi sửa của vòng đang chạy, bước CI trước khi đẩy so với mốc này

    # ---- vòng đời ------------------------------------------------------------------------------------------

    def run(self, resume: bool = False) -> None:
        """resume=True: dev vừa nhận feedback của ca đã gửi dev (status handoff → queued), chạy tiếp từ kế hoạch đó."""
        job = self.job
        job.update(status="running")
        try:
            if resume:
                self._resume()
            else:
                self._run()
        except HandedOff as handed:
            self._handed_off(handed)
        except Stopped:
            self._cleanup()
            job.log("Đã dừng theo yêu cầu.")
            job.update(status="stopped")
        except (evidence.CaseError, replay.LoginError, AgentError, JobError) as reason:
            self._cleanup()
            job.log(str(reason), level="error")
            job.update(status="failed", error=str(reason))
        except Exception as reason:  # noqa: BLE001 — lỗi lạ vẫn phải hoàn tác, không để backend ở trạng thái dở
            self._cleanup()
            job.log(traceback.format_exc()[-1500:], level="error")
            job.update(status="failed", error=f"{type(reason).__name__}: {reason}")
        finally:
            self._baseline_stop.set()  # ca kết thúc không cần sửa: dừng phần đo nền còn chạy
            self.guard.discard_snapshot()
            with job.lock:
                # Bấm Tạm dừng ngay trước khi ca xong: không còn chỗ nào để dừng, bỏ lệnh kẻo web hiện "sẽ tạm dừng" mãi.
                job.pause_requested.clear()
                job.data["pauseRequest"] = None
                job.data["hold"] = None
            job.save()

    def _run(self) -> None:
        self._prepare_workspace()
        self._collect()
        self._start_baselines()
        self._reproduce()
        self._rounds(1)

    def _resume(self) -> None:
        """Dev nhận feedback: dựng lại khu làm việc + chứng cứ (luồng có thể đã chạy ca khác), dùng lại kết quả chạy lại trước khi
        sửa đã ghi đĩa (không chạy lại, không họp lại), rồi đi tiếp vòng đã gửi dev với quyết định dev chọn lúc nhận."""
        job = self.job
        handoff = job.data.get("handoff") or {}
        claim = handoff.get("claim") or {}
        state = job.data.get("resumeState") or {}
        round_ = next((r for r in job.data["rounds"] if r.get("n") == handoff.get("round")), None)
        if round_ is None or not round_.get("decision") or claim.get("decision") not in (APPROVE, RETRY):
            raise JobError("Ca không còn đủ dữ liệu của lần gửi dev để chạy tiếp: hãy tạo lại ca.")
        self.attempts = list(state.get("attempts") or [])
        job.log(f"Đã nhận feedback, dựng lại khu làm việc để chạy tiếp vòng {round_['n']}…", who=claim.get("by") or "Dev")
        self._prepare_workspace()
        self._collect()
        self._start_baselines()
        self._reload_reproduce()
        verdict = {"decision": claim["decision"], "note": str(claim.get("note") or ""), "by": str(claim.get("by") or ""),
                   "at": claim.get("at") or now(), "revision": handoff.get("revision") or 1, "claim": True}
        with job.lock:
            round_.setdefault("planReviews", []).append(verdict)
        job.save()
        self._rounds(round_["n"], resumed=(round_, list(state.get("planNotes") or []), verdict))

    def _reload_reproduce(self) -> None:
        """Kết quả chạy lại trước khi sửa của lần chạy trước (job.dir/replay, ngoài khu làm việc) → pre_runs + chứng cứ agent đọc."""
        runs_file = self.job.dir / "replay" / "reproduce" / "runs.json"
        if self.settings.get("reproduce") and runs_file.is_file():
            try:
                self.pre_runs = json.loads(runs_file.read_text(encoding="utf-8"))
            except ValueError:
                self.pre_runs = []
        replay_dir = self.job.dir / "replay"
        for folder in sorted(replay_dir.iterdir()) if replay_dir.is_dir() else []:
            if folder.is_dir():
                self._share_replay(folder.name)
        self._write_reproduce(self._table(self.pre_runs))

    def _rounds(self, first: int, resumed: tuple[dict, list[str], dict] | None = None) -> None:
        """Các vòng họp → trọng tài → duyệt kế hoạch → sửa. ``resumed`` = (vòng đã gửi dev, góp ý kế hoạch trước đó, quyết định
        dev chọn lúc nhận feedback): vòng đó không họp lại, đi thẳng vào quyết định của dev."""
        for number in range(first, self.settings["maxRounds"] + 1):
            pending: dict | None = None
            if resumed is not None and number == first:
                round_, plan_notes, pending = resumed
                decision = {k: v for k, v in (round_.get("decision") or {}).items() if k not in ("cost", "seconds", "sessionId")}
            else:
                round_ = self._new_round(number)
                self._meeting(round_)
                decision = self._arbiter(round_)
                plan_notes = []
            while True:
                kind = decision.get("decision")
                if kind == "skip_ocr":
                    return self._finish("skipped_ocr", decision.get("reason", ""))
                if kind == "report_only":
                    return self._finish("report_only", decision.get("reason", ""))
                problem = self._decision_problem(decision)
                if problem:
                    break
                # Sửa extension: chạy lại chỉ gọi backend, không đo được phần extension nên không có phép thử trước.
                # Cổng thật: người xem kết luận, không để máy tự kết thúc "không tái hiện được" theo tiêu chí.
                precheck = (scoring.evaluate(decision["acceptance"], self._precheck_runs())
                            if kind != FIX_EXT and not self.on_portal else {"allPass": False, "skipped": True})
                with self.job.lock:
                    round_["precheck"] = precheck
                if precheck["allPass"]:
                    return self._finish(
                        "not_reproduced",
                        f"Tiêu chí của trọng tài đã đạt {precheck['passed']}/{precheck['total']} lần với code hiện tại, nên không sửa gì. "
                        "Lỗi có thể đã được sửa từ sau lượt gốc, hoặc chỉ thỉnh thoảng mới xảy ra.",
                    )
                # Kế hoạch sửa phải có người đồng ý trước khi agent đụng vào code (dev nhận feedback = dev đã chọn ở lúc nhận).
                verdict = pending or self._await_plan(round_, decision, revision=len(plan_notes) + 1)
                pending = None
                if verdict["decision"] == APPROVE:
                    break
                if verdict["decision"] == HANDOFF:
                    raise HandedOff(round_["n"], len(plan_notes) + 1, verdict, list(plan_notes))
                if verdict["decision"] == REJECT:
                    note = verdict.get("note") or ""
                    reason = verdict.get("timeoutNote") or ("Người dùng không đồng ý kế hoạch sửa" + (f": {note}" if note else "."))
                    return self._finish("not_approved", reason + " Chưa sửa dòng code nào.")
                plan_notes.append(verdict["note"])
                with self.job.lock:
                    round_.setdefault("planHistory", []).append(round_["decision"])
                decision = self._arbiter(round_, plan_notes)
            if problem:
                self._round_failed(round_, decision, problem)
                continue
            try:
                if self._attempt(round_, decision):
                    if kind == FIX_EXT and not self.on_portal:  # trên cổng thì bản sửa extension đã được chạy kiểm thật
                        return self._finish("fixed_extension", (
                            f"{decision.get('reason', '')} Bản sửa extension đã qua bộ test node và người duyệt, CHƯA chạy kiểm trên "
                            "cổng thật: nạp lại extension từ thư mục làm việc / nhánh đã đẩy rồi thử tay req này.").strip())
                    return self._finish("fixed", decision.get("reason", ""))
            except NotApproved as reason:
                return self._finish("not_approved", str(reason))
        # Build trả stack về code gốc TRƯỚC khi đặt lại code để người xem: bản này chưa qua chạy kiểm, không được lên Docker.
        self._restore_stack()
        kept = self._keep_last_fix()
        reason = "Đã thử hết số vòng cho phép mà chưa đạt, xem lý do từng vòng ở trên."
        if kept:
            reason += (f" Code của vòng {kept} vẫn để trong thư mục làm việc cho người xem, chưa build lên Docker. "
                       "Không dùng thì bấm Hoàn tác bản sửa.")
        else:
            reason += " Không có code nào để lại, mọi thay đổi đã được hoàn tác."
        self._finish("need_human", reason)

    def _stage(self, name: str, text: str | None = None) -> None:
        if self.job.cancel.is_set():
            raise Stopped()
        self._pause_point(f"trước bước {_STAGE_NAMES.get(name, name)}")
        self.job.update(stage=name)
        if text:
            self.job.log(text)

    # ---- giữ ca: chạy lại bước lỗi, tạm dừng / tiếp tục --------------------------------------------------------------

    def _hold(self, kind: str, step: str, error: str | None, options: list[tuple[str, str]], on_timeout: str | None) -> str | None:
        """Giữ ca chờ người bấm một trong ``options`` [(action, nhãn nút)]: tiến trình con vẫn sống, code đang sửa, backend thử
        và kết quả đã có giữ nguyên. kind "error" = bước gọi ra ngoài lỗi, "pause" = người dùng bấm Tạm dừng. Trả action người
        bấm; quá HOLD_TIMEOUT_S không ai bấm thì trả ``on_timeout`` (None = nơi gọi ném lại lỗi cũ, ca kết thúc như trước khi có
        nút). Bấm Dừng lúc đang giữ thì Stopped. Chỉ gọi từ luồng chính của ca (không từ luồng hội đồng họp song song)."""
        job = self.job
        hold = {
            "id": uuid.uuid4().hex[:8], "kind": kind, "step": step, "stage": job.data.get("stage"),
            "error": (error or "")[:1500] or None, "options": [{"action": a, "label": label} for a, label in options],
            "since": now(), "timeoutMin": HOLD_TIMEOUT_S // 60, "onTimeout": on_timeout,
        }
        with job.lock:
            job.resumed.clear()
            job.resume_with = None
            if kind == "pause":
                hold["by"] = (job.data.get("pauseRequest") or {}).get("by")
                job.pause_requested.clear()
                job.data["pauseRequest"] = None
            job.data["hold"] = hold
        job.save()
        if kind == "pause":
            job.log(f"Đã tạm dừng {step}. Code đang sửa, backend thử và kết quả đã có giữ nguyên; bấm Tiếp tục để chạy tiếp.",
                    level="warn", who=hold.get("by") or None)
        else:
            job.log(f"{step} lỗi: {(error or '')[:300]}. Ca giữ nguyên chờ bấm "
                    + " / ".join(label for _, label in options) + " (thường do mất mạng).", level="warn")
        deadline = time.monotonic() + HOLD_TIMEOUT_S
        choice: dict | None = None
        try:
            while True:
                if job.cancel.is_set():
                    raise Stopped()
                if job.resumed.is_set():
                    with job.lock:
                        choice = dict(job.resume_with or {})
                    break
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                job.resumed.wait(min(1.0, left))
        finally:
            job.update(hold=None)
        labels = dict(options)
        if not choice:
            job.log(f"Quá {HOLD_TIMEOUT_S // 60} phút không ai bấm: "
                    + (f"tự chọn {labels[on_timeout]}." if on_timeout else "ca kết thúc vì lỗi này."), level="warn")
            return on_timeout
        job.log(f"Bấm {labels.get(choice.get('action'), choice.get('action'))}.", who=choice.get("by") or None)
        return choice.get("action")

    def _retry_or_raise(self, step: str, reason: Exception) -> None:
        """Gọi trong khối except của một bước gọi ra ngoài: giữ ca chờ bấm Chạy lại bước đó (trả về để nơi gọi làm lại). Hết giờ
        không ai bấm thì ném lại lỗi cũ: ca kết thúc như trước khi có nút."""
        if self._hold("error", step, str(reason), [(RETRY_STEP, "Chạy lại bước này")], on_timeout=None) != RETRY_STEP:
            raise reason

    def _pause_point(self, where: str) -> bool:
        """Chỗ dừng an toàn (giữa hai bước, giữa hai cặp lần chạy lại, giữa hai lượt họp): có lệnh Tạm dừng thì giữ ca tới khi
        bấm Tiếp tục (quá giờ thì tự chạy tiếp). True = vừa tạm dừng xong."""
        if self.job.cancel.is_set():
            raise Stopped()
        if not self.job.pause_requested.is_set():
            return False
        self._hold("pause", where, None, [(GO_ON, "Tiếp tục")], on_timeout=GO_ON)
        return True

    def _finish(self, outcome: str, reason: str) -> None:
        # Vòng trước có thể đã build bản sửa rồi trượt: code đã hoàn tác nhưng stack vẫn chạy bản đó.
        self._restore_stack()
        finish_job(self.job, outcome, reason)

    def _handed_off(self, handed: HandedOff) -> None:
        """Tester gửi feedback cho dev: trả code + backend thử về như lúc đầu, nhả luồng (status handoff không chiếm luồng nào),
        giữ những gì cần để dev nhận rồi chạy tiếp mà không họp lại."""
        job = self.job
        verdict = handed.verdict
        self._cleanup()
        handoff = {
            "round": handed.round, "revision": handed.revision, "note": str(verdict.get("note") or ""),
            "by": str(verdict.get("by") or ""), "at": verdict.get("at") or now(), "auto": bool(verdict.get("timeout")),
            "canRevise": handed.revision <= _PLAN_REVISIONS, "claim": None,
        }
        with job.lock:
            job.data["resumeState"] = {"attempts": self.attempts, "planNotes": handed.notes}
        job.update(status="handoff", stage="handoff", handoff=handoff, planApproval=None, approval=None)
        job.log("Ca đã chuyển cho dev và nhả luồng chạy. Dev bấm Nhận feedback thì ca chạy tiếp từ kế hoạch này.",
                who=handoff["by"] or None)

    def _cleanup(self) -> None:
        """Dừng hay lỗi giữa chừng đều trả code và stack Docker về như lúc đầu."""
        try:
            self._rollback()
            self._restore_stack()
        except Exception as reason:  # noqa: BLE001
            self.job.log(f"Hoàn tác lỗi, cần xem tay: {reason}", level="error")
            with self.job.lock:
                self.job.data["warnings"].append(f"Hoàn tác lỗi, cần xem tay: {reason}")

    def _rollback(self) -> None:
        if not self.guard.taken or not self.touched:
            return
        changes, _ = self.guard.changes(self.touched)
        self.guard.restore(changes)
        if changes:
            self.job.log(f"Đã hoàn tác {len(changes)} file: {', '.join(c.rel for c in changes)}")
        if codeguard.touches_extension(changes):
            self.portal_state["extensionStale"] = True
        self.touched = []
        self.job.update(touched=[])

    def _restore_stack(self) -> None:
        """Stack đang chạy bản sửa đã bị hoàn tác → build lại, kẻo backend local chạy code không có trong repo."""
        if not self.job.data.get("stackDirty"):
            return
        self.job.log("Build lại backend về code trước khi sửa…")
        result = verify.deploy(threading.Event())
        if not result["ok"]:
            raise JobError(f"Build lại sau khi hoàn tác bị lỗi ở bước {result.get('step')}")
        self.job.update(stackDirty=False)

    # ---- baseline đo nền ------------------------------------------------------------------------------------

    def _measure_baselines(self, cancel) -> dict:
        before = {"backend": verify.baseline(cancel)}
        before["regression"] = verify.regression_baseline(cancel)
        if self.for_troly or _will_publish():
            # Ca sẽ đẩy GitHub: bước CI cần mốc tests/handfree + smoke import của code trước khi sửa (CI chạy cả hai).
            before["handfree"] = verify.handfree_baseline(cancel)
        if _will_publish():
            before["smoke"] = verify.smoke_import(cancel)
        return before

    def _start_baselines(self) -> None:
        """Đo baseline test ngay khi có cây code, song song với chạy lại + họp (trước đây đợi trọng tài xong mới đo, người dùng
        chờ thêm vài phút). Cây code không đổi tới lúc agent sửa nên kết quả vẫn đúng; ca kết thúc sớm thì dừng."""
        stop = self._baseline_stop
        cancel = _AnyEvent(self.job.cancel, stop)
        self._baselines = ThreadPoolExecutor(max_workers=1, thread_name_prefix="baseline").submit(self._measure_baselines, cancel)

    def _baseline_result(self) -> dict:
        if self._baselines is None:
            return self._measure_baselines(self.job.cancel)
        if not self._baselines.done():
            self.job.log("Baseline test vẫn đang đo nền, chờ xong rồi mới sửa…")
        return self._baselines.result()

    # ---- khu làm việc ----------------------------------------------------------------------------------------

    def _prepare_workspace(self) -> None:
        """Cây code sạch, đúng tag release đang chạy production; backend thử build đúng cây đó trước khi chạy lại req."""
        if not USE_WORKSPACE:
            return
        self._stage("workspace", "Đặt khu làm việc về tag release đang chạy production…")
        while True:
            try:
                return self._build_workspace()
            except JobError as reason:  # clone / tải tag / build backend thử lỗi, thường do mất mạng
                self._retry_or_raise("Dựng khu làm việc và build backend thử", reason)

    def _build_workspace(self) -> None:
        job = self.job
        thread = job.data.get("thread") or {}
        try:
            info = workspace.prepare(job.data["id"], job.log, pin=thread.get("pin"), base=read_thread_base(job.dir) if thread else None)
        except (workspace.WorkspaceError, subprocess.TimeoutExpired, OSError) as reason:
            raise JobError(f"Không dựng được khu làm việc: {reason}") from reason
        job.update(workspace=info)
        built = verify.ensure_stack(job.cancel)
        if built is not None:
            job.log("Backend thử đã build theo khu làm việc." if built["ok"] else "Build backend thử lỗi.")
            if not built["ok"]:
                raise JobError(f"Không build được backend thử ở bước {built.get('step')}: "
                               f"{(built.get('output') or built.get('health') or '')[-400:]}")

    # ---- thu thập + chạy lại trước khi sửa -----------------------------------------------------------------

    def _collect(self) -> None:
        self._stage("collect", "Thu thập chứng cứ của req…")
        while True:
            try:
                # Lúc tạo ca đã tra được req, nên lỗi ở đây thường là mất kết nối Mongo / đường hầm SSH / kho lưu trữ.
                self.case = evidence.collect(self.job.data["requestId"], self.case_dir)
                break
            except evidence.CaseError as reason:
                self._retry_or_raise("Thu thập chứng cứ của req", reason)
        keep_case_files(self.case_dir, self.job.dir / "case")
        applicant = self.settings.get("applicant")
        if applicant:
            options = self.case["options"]
            options["formContext"] = {**(options.get("formContext") or {}), **applicant}
        # Cài đặt người tạo ca bật / tắt khi chạy lại (lấy người nộp theo tờ khai, tách giấy tờ): replay.run_once áp lên options.
        self.case["replayOverrides"] = dict(self.settings.get("replayOverrides") or {})
        public = {k: v for k, v in self.case.items()
                  if k not in ("options", "storedFiles", "fields", "firstPassFields", "caseDir", "plan")}
        self.job.update(case=public)
        timing = self.case.get("timing") or {}
        if timing.get("waitMs") is not None:
            self.job.log(f"Lượt gốc: người dùng chờ backend {timing['waitMs'] / 1000:.0f} giây"
                         + (f", QUÁ ngưỡng chậm {timing.get('thresholdS')} giây." if timing.get("slow") else "."))
        if replay.is_attach(self.case):
            self.job.log(f"Lượt ĐÍNH KÈM · thủ tục {self.case.get('label')}, {len(self.case['storedFiles'])} tệp, "
                         f"{len(self.case.get('plan') or [])} mục trong kế hoạch lượt gốc.")
            if self.on_portal and (self.case.get("options") or {}).get("splitMode") is True:
                self._warn("Lượt gốc bật Tách hồ sơ (mỗi tệp một tab). Bot chỉ đính trong một tab nên kết quả trên cổng có thể khác lượt gốc.")
        else:
            self.job.log(f"Thủ tục {self.case.get('label')}, {len(self.case['storedFiles'])} tệp, {len(self.case['fields'])} field ở lượt gốc.")
            info = self.case.get("thanhTra") or {}
            if info.get("has"):
                ran = info.get("ran")
                self.job.log("Thủ tục có lớp thanh tra (soát lại sau lượt điền đầu). " + (
                    f"Lượt gốc thanh tra ghi lại {info.get('patched', 0)} ô; chạy lại sẽ chờ thanh tra rồi chấm trên giá trị cuối."
                    if ran == "done" else f"Lượt gốc thanh tra không xong ({info.get('reason') or ran})." if ran else
                    "Lượt gốc không chạy thanh tra nên chạy lại cũng tắt thanh tra."))

    @property
    def for_troly(self) -> bool:
        return self.settings.get("target") == "troly"

    @property
    def on_portal(self) -> bool:
        return self.settings.get("mode") == "portal"

    def _wait_human(self, message: str, button: str = "Đã tới tờ khai, chạy tiếp", done: Callable[[], bool] | None = None) -> None:
        """Chờ người dùng làm trên cửa sổ bot. Có ``done`` thì tự đi tiếp khi điều kiện đúng, nút trên web chỉ là đường dự phòng."""
        job = self.job
        job.ready.clear()
        job.update(human={"message": message, "button": button, "since": now()})
        job.log(f"Chờ bạn: {message}", level="warn")
        deadline = time.monotonic() + browser.HUMAN_TIMEOUT_S
        try:
            while not job.ready.wait(3):
                if job.cancel.is_set():
                    raise Stopped()
                if done and done():
                    return
                if time.monotonic() > deadline:
                    raise JobError(f"Quá {browser.HUMAN_TIMEOUT_S // 60} phút không thấy bấm tiếp.")
        finally:
            job.update(human=None)

    def _open_portal(self) -> None:
        """Người dùng chỉ đăng nhập, mọi việc còn lại bot làm. Bot kẹt thì nhờ người bấm hộ đoạn đó rồi chạy tiếp."""
        job = self.job
        runner = self.portal_state.get("runner")
        where = f"trên {runner_hub.describe(runner)} (trình chạy bot)" if runner else "trên máy chạy dịch vụ"
        if runner and not runner_hub.connected(runner):
            self._wait_human(
                f"Trình chạy bot {where} chưa nối. Mở lại cửa sổ dòng lệnh trình chạy trên máy đó (cùng lệnh đã dùng), bot tự đi tiếp khi nối xong.",
                button="Trình chạy đã nối",
                done=lambda: runner_hub.connected(runner),
            )
        self._stage("portal", "Mở trang chủ Cổng DVC quốc gia…")
        browser.open_home(self.portal_state, job.cancel, job.log)
        self._wait_human(
            f"Trên cửa sổ Chromium của bot ({where}), bấm Đăng nhập và hoàn tất VNeID. Xong bot tự vào thủ tục và tự điền.",
            button="Tôi đã đăng nhập xong",
            done=lambda: browser.is_logged_in(self.portal_state, job.cancel, job.log),
        )
        job.log("Đã đăng nhập, bot tự vào thủ tục…")
        try:
            browser.enter_form(self.case["procedure"], self.credentials, self.portal_state, job.cancel, job.log)
        except (RuntimeError, browser.Error) as reason:
            self._wait_human(f"Bot chưa tự vào được tờ khai: {str(reason)[:200]} Hãy bấm tới tờ khai giúp rồi bấm nút bên dưới.")

    def _replay(self, phase: str, on_run: Callable[[dict], None]) -> list[dict]:
        """Chạy lại ``settings.runs`` lần. Có lần lỗi (backend thử / OCR / LLM không trả lời, thường do mất mạng) thì giữ ca: bấm
        Chạy lại thì chỉ chạy lại đúng các lần lỗi, giữ các lần đã xong; bấm đi tiếp (hoặc hết giờ) thì chấm như trước khi có nút."""
        if self.on_portal:
            # Cổng thật: bot chạy cùng extension, theo dõi từng bước (browser.replay_on_portal); kẹt thì nhờ người ngay trên
            # cửa sổ bot (_wait_human) chứ không giữ ca chạy lại từng lần lỗi như khi chỉ gọi backend.
            runs = browser.replay_on_portal(
                self.case, self.settings["runs"], phase, self.job.dir, self.credentials, self.portal_state,
                self.job.cancel, self._wait_human, on_run, self.job.log,
            )
            if self.job.cancel.is_set():
                raise Stopped()
            self._share_replay(phase)
            return runs
        step = "Chạy kiểm với bản sửa" if phase.startswith("round") else "Chạy lại trước khi sửa"
        done: dict[int, dict] = {}
        numbers: list[int] | None = None
        while True:
            try:
                fresh = replay.replay(self.case, self.settings["runs"], phase, self.job.dir, self.credentials, self.job.cancel,
                                      on_run, numbers=numbers, gate=lambda: self._pause_point("giữa các lần chạy lại"))
            except replay.LoginError as reason:  # không gọi được backend thử để đăng nhập
                if self.job.cancel.is_set():
                    raise Stopped() from reason
                self._retry_or_raise(step, reason)
                continue
            if self.job.cancel.is_set():
                raise Stopped()
            for run in fresh:
                done[int(run.get("n") or len(done) + 1)] = run
            runs = [done[n] for n in sorted(done)]
            failed = [r for r in runs if r.get("status") == "error"]
            if not failed:
                break
            if all(permanent_error(r) for r in failed):
                self.job.log(f"{len(failed)}/{len(runs)} lần bị backend thử từ chối ({failed[0].get('error')}): lỗi cố định, chạy "
                             "lại không khác nên không giữ ca.", level="warn")
                break
            go_on = "Chấm luôn với các lần đã chạy" if phase.startswith("round") else "Đi tiếp với các lần đã chạy"
            choice = self._hold("error", step, f"{len(failed)}/{len(runs)} lần lỗi: {failed[0].get('error')}",
                                [(RETRY_STEP, f"Chạy lại {len(failed)} lần lỗi"), (GO_ON, go_on)], on_timeout=GO_ON)
            if choice != RETRY_STEP:
                break
            numbers = [int(r["n"]) for r in failed if r.get("n")]
        if numbers:  # replay.replay chỉ ghi các lần chạy sau cùng: ghi lại đủ cả bộ cho tab kết quả + lần resume sau
            (self.job.dir / "replay" / phase / "runs.json").write_text(json.dumps(runs, ensure_ascii=False), encoding="utf-8")
        self._share_replay(phase)
        return runs

    def _live_run(self, live: list[dict], run: dict) -> None:
        """Thêm một lần chạy vào bảng web đang xem; lần chạy lại sau khi lỗi thì thay đúng lần cũ cùng số."""
        with self.job.lock:
            kept = [r for r in live if r.get("n") != run.get("n")]
            live[:] = sorted([*kept, replay.strip_response(run)], key=lambda r: r.get("n") or 0)
        self.job.log(f"Lần {run['n']}: {run.get('status')}" + (f" · {run['error']}" if run.get("error") else ""))

    def _share_replay(self, phase: str) -> None:
        """OCR + ảnh chụp từng lần chạy lại ghi ở thư mục ca (repo người phát triển, agent bị chặn đọc): chép sang cạnh chứng cứ
        trong khu làm việc, đúng chỗ prompt chỉ ({chứng cứ}/../replay/<lượt>/)."""
        source = self.job.dir / "replay" / phase
        target = self.case_dir.parent / "replay" / phase
        if not source.is_dir() or source.resolve() == target.resolve():
            return
        shutil.copytree(source, target, dirs_exist_ok=True)

    def _table(self, runs: list[dict]) -> list[dict]:
        return scoring.field_table(self.case["fields"], runs, self.case.get("firstPassFields"))

    def _reproduce(self) -> None:
        table = self._table([])
        if self.on_portal:
            self._open_portal()
        if self.settings["reproduce"]:
            self._stage("reproduce", f"Chạy lại {self.settings['runs']} lần với code hiện tại để xem lỗi có lặp lại không…")
            live: list[dict] = []
            self.job.update(reproduce={"runs": live, "total": self.settings["runs"]})
            self.pre_runs = self._replay("reproduce", lambda run: self._live_run(live, run))
            if self.pre_runs and not any(scoring.run_ok(r) for r in self.pre_runs):
                error = str(self.pre_runs[0].get("error") or "")
                if "UNKNOWN_PROCEDURE" in error:
                    raise JobError(
                        f"Backend thử không có thủ tục {self.case.get('procedure')} (UNKNOWN_PROCEDURE): bản code đang chạy thử chưa "
                        "có hoặc đã đổi key thủ tục này, nên không chạy lại được req. Kiểm tra key trong registry của bản code đó."
                    )
                raise JobError(f"Chạy lại lỗi cả {len(self.pre_runs)} lần: {error}")
            table = self._table(self.pre_runs)
            fresh = scoring.ocr_fresh_count(self.pre_runs)
            self._check_runs(self.pre_runs)
            self._check_second_pass(self.pre_runs)
            coverage = scoring.replay_coverage(self.case["fields"], self.pre_runs)
            faithful = coverage["ratio"] >= _FAITHFUL_RATIO
            if not faithful:
                self._warn(
                    f"Chạy lại chỉ ra {coverage['matched']}/{coverage['original']} field có giá trị của lượt gốc, nên kết quả chạy lại "
                    "không đại diện cho lượt gốc. Thường do thiếu ngữ cảnh, ví dụ mốc người nộp của lượt trợ lý."
                )
            with self.job.lock:
                self.job.data["reproduce"].update(
                    table=table, ocrFresh=fresh, coverage=coverage, faithful=faithful,
                    formGaps=scoring.form_gaps(self.pre_runs), phase="reproduce",
                )
            self.job.save()
        self._write_reproduce(table)

    def _write_reproduce(self, table: list[dict]) -> None:
        """reproduce.json trong chứng cứ: agent lấy tên field cho tiêu chí từ đây."""
        (self.case_dir / "reproduce.json").write_text(
            json.dumps({"runs": [replay.strip_response(r) for r in self.pre_runs], "table": table}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _check_runs(self, runs: list[dict]) -> None:
        """Cảnh báo những lần kết quả không đáng tin như mong đợi. Mỗi lần phải OCR mới, nên lần nào không xác nhận được là báo."""
        done = [r for r in runs if scoring.run_ok(r)]
        fresh = scoring.ocr_fresh_count(done)
        if fresh < len(done):
            self._warn(f"Chỉ {fresh}/{len(done)} lần xác nhận được OCR mới, các lần còn lại có thể trúng cache.")
        if any(r.get("llmReused") for r in runs):
            self._warn("Thủ tục này dùng lại câu trả lời LLM trong 30 phút, nên các lần chạy không đo được độ dao động của LLM.")
        if not self.on_portal:
            return
        unread = [r["n"] for r in done if r.get("form") is None]
        if unread:
            self._warn(f"Lần {unread} không đọc lại được form, các lần đó được chấm trên giá trị backend trả.")
        no_table = [r["n"] for r in done if r.get("kind") == "attach" and not r.get("portalRows")]
        if no_table:
            self._warn(f"Lần {no_table} bot không đọc được bảng đính kèm trên cổng, các lần đó chấm theo danh sách tệp lỗi extension báo.")
        other = {r["wrongProcedure"] for r in runs if r.get("wrongProcedure")}
        if other:
            self._warn(f"Panel nhận diện sang thủ tục khác ({', '.join(other)}), kết quả không so được với req. Kiểm tra lại trang đang mở.")

    def _check_second_pass(self, runs: list[dict]) -> None:
        """Thủ tục có thanh tra mà lần chạy lại không có kết quả thanh tra thì giá trị chấm chỉ là lượt điền đầu."""
        if not replay.wants_second_pass(self.case):
            return
        done = [r for r in runs if scoring.run_ok(r)]
        missing = [r for r in done if (r.get("secondPass") or {}).get("status") != "done"]
        if missing:
            states = ", ".join(sorted({str((r.get("secondPass") or {}).get("status") or "none") for r in missing}))
            self._warn(f"{len(missing)}/{len(done)} lần chạy lại không có kết quả thanh tra ({states}): các lần đó chấm trên lượt "
                       "điền đầu. Kiểm tra backend thử có bật SECOND_PASS_ENABLED (deploy/compose.*.yml).")

    def _warn(self, text: str) -> None:
        with self.job.lock:
            self.job.data["warnings"].append(text)
        self.job.log(text, level="warn")

    def _precheck_runs(self) -> list[dict]:
        # Không chạy lại trước khi họp: kiểm tiêu chí trên lượt gốc, kèm thời gian chờ lượt gốc cho tiêu chí thoi_gian_cho_giay.
        wait = (self.case.get("timing") or {}).get("waitMs")
        return self.pre_runs or [{"status": "ok", "response": {"fields": self.case["fields"]}, "timing": {"waitMs": wait}}]

    def _baseline_values(self) -> list[dict]:
        values = [scoring.run_values(self.case["fields"])]
        values.extend(scoring.actual_values(r) for r in self.pre_runs if scoring.run_ok(r))
        return values

    # ---- họp ------------------------------------------------------------------------------------------------

    def _new_round(self, number: int) -> dict:
        round_ = {"n": number, "opinions": [], "reviews": [], "debate": None, "decision": None, "fix": None,
                  "tests": None, "approval": None, "deploy": None, "retest": None, "result": None}
        with self.job.lock:
            self.job.data["rounds"].append(round_)
        self.job.save()
        return round_

    def _agent(self, who: str, kind: str, system: str, prompt: str, schema: dict, *, can_edit: bool = False, resume: str | None = None) -> AgentResult:
        model, effort = roles.model_for(kind)

        def on_event(text: str) -> None:
            if can_edit:
                self.job.update(touched=list(self.touched))
            self.job.log(text, level="tool", who=who)

        tries = 1 if can_edit else 2  # agent sửa đã có thể sửa dở, không chạy lại mù
        started = time.monotonic()
        for attempt in range(1, tries + 1):
            try:
                result = claude_runner.run_agent(
                    model=model, effort=effort, system=system, prompt=prompt, schema=schema,
                    timeout=FIXER_TIMEOUT_S if can_edit else AGENT_TIMEOUT_S,
                    cancel=self.job.cancel, on_event=on_event, can_edit=can_edit, resume=resume,
                    touched=self.touched if can_edit else None,
                    **(self._edit_scope() if can_edit else {}),
                )
                break
            except AgentError as reason:
                if attempt == tries:
                    raise
                self.job.log(f"{who} lỗi, thử lại: {reason}", level="warn")
        # Thời gian từng agent, để đo hội đồng họp lâu ở đâu (trước đây chỉ suy được từ mốc log).
        result.seconds = round(time.monotonic() - started)
        with self.job.lock:
            cost = self.job.data["cost"]
            cost["usd"] = round(cost["usd"] + result.cost, 4)
            cost["calls"] += 1
            spent = cost["usd"]
        self.job.save()
        if spent > JOB_BUDGET_USD:
            raise JobError(f"Job đã tiêu {spent:.2f} USD, vượt trần {JOB_BUDGET_USD:.0f} USD")
        return result

    def _ask(self, role: str, label: str, system: str, prompt: str, schema: dict, resume: str | None = None) -> dict:
        self.job.log("Bắt đầu phân tích", who=label)
        try:
            result = self._agent(label, "analyst", system, prompt, schema, resume=resume)
        except AgentError as reason:
            return {"role": role, "label": label, "error": str(reason)}
        self.job.log(f"Xong sau {result.seconds} giây", who=label)
        return {"role": role, "label": label, "sessionId": result.session_id, "cost": result.cost, "seconds": result.seconds,
                **result.output}

    def _together(self, tasks: list[Callable[[], dict]]) -> list[dict]:
        with ThreadPoolExecutor(max_workers=max(1, len(tasks))) as pool:
            return [f.result() for f in [pool.submit(task) for task in tasks]]

    def _case_brief(self) -> str:
        """Brief của ca cho hội đồng / agent sửa. Trước đó lấy bản chụp HTML trang cổng từng bước của hồ sơ chứa req từ kho
        lưu trữ (extension bản chính luôn gửi về backend production) vào runs/<ca>/watch/, rồi chép nhật ký theo dõi (cả bước bản
        clone theo dõi gửi thẳng) sang hồ sơ ca: cán bộ có thể vẫn đang làm trên cổng nên mỗi lần dựng brief làm lại."""
        try:
            added = evidence.fetch_page_snapshots(self.job.data["requestId"], self.job.dir / "watch")
        except (evidence.CaseError, OSError, ValueError) as reason:
            self.job.log(f"Không lấy được bản chụp trang của hồ sơ từ kho lưu trữ: {reason}", level="warn")
            added = 0
        if added:
            self.job.log(f"Lấy thêm {added} bản chụp trang cổng của hồ sơ từ kho lưu trữ.")
        try:
            summary = evidence.watch_bundle(self.job.dir / "watch", self.case_dir, SLOW_S)
        except OSError as reason:
            self.job.log(f"Không chép được nhật ký theo dõi sang hồ sơ ca: {reason}", level="warn")
            summary = None
        if summary and summary.get("steps") != (self.case.get("watch") or {}).get("steps"):
            self.job.log(f"Hồ sơ ca có nhật ký theo dõi trên Chrome: {summary['steps']} bước.")
        self.case["watch"] = summary
        return roles.case_brief(self.job.data, self.case, self.attempts) + thread_note(self.job.data)

    def _meeting(self, round_: dict) -> None:
        brief = self._case_brief()
        self._stage("meeting", f"Vòng {round_['n']}: hội đồng phân tích độc lập…")
        tasks = []
        thanh_tra = roles.has_thanh_tra(self.case)
        for role, spec in roles.analysts(self.case.get("kind"), thanh_tra).items():
            system, prompt = roles.analyst_prompt(role, brief, self.case.get("kind"), thanh_tra)
            tasks.append(lambda r=role, l=spec["label"], s=system, p=prompt: self._ask(r, l, s, p, roles.OPINION_SCHEMA))
        opinions = self._together(tasks)
        while True:
            with self.job.lock:
                round_["opinions"] = opinions
            self.job.save()
            valid = [o for o in opinions if not o.get("error")]
            if len(valid) >= 2:
                break
            # Một thành viên lỗi thì họp tiếp như cũ; thiếu ý kiến tới mức phải dừng (thường do mất mạng) thì giữ ca, bấm Chạy lại
            # chỉ hỏi lại các thành viên lỗi, ý kiến đã có giữ nguyên.
            failed = [i for i, o in enumerate(opinions) if o.get("error")]
            errors = "; ".join(str(opinions[i].get("error")) for i in failed)
            if self._hold("error", "Hội đồng phân tích", f"Hội đồng không đủ ý kiến: {errors}",
                          [(RETRY_STEP, f"Hỏi lại {len(failed)} thành viên lỗi")], on_timeout=None) != RETRY_STEP:
                raise JobError("Hội đồng không đủ ý kiến: " + errors)
            opinions = list(opinions)
            for i, again in zip(failed, self._together([tasks[i] for i in failed])):
                opinions[i] = again
        skip = self._debate_skip_reason(valid)
        if skip:
            with self.job.lock:
                round_["debate"] = {"skipped": True, "reason": skip, "consensus": True}
            self.job.log(skip)
            return

        self._pause_point("trước vòng phản biện")
        self.job.log("Các ý kiến khác nhau hoặc cần chốt cách sửa, mở vòng phản biện…")
        public = [self._public_opinion(o) for o in valid]
        tasks = []
        for opinion in valid:
            others = [p for p in public if p["role"] != opinion["role"]]
            system, _ = roles.analyst_prompt(opinion["role"], brief, self.case.get("kind"), thanh_tra)
            tasks.append(lambda o=opinion, s=system, x=others: self._ask(
                o["role"], o["label"], s, roles.review_prompt(x), roles.REVIEW_SCHEMA, resume=o.get("sessionId"),
            ))
        system, prompt = roles.critic_prompt(brief, public)
        tasks.append(lambda s=system, p=prompt: self._ask("critic", roles.CRITIC["label"], s, p, roles.REVIEW_SCHEMA))
        reviews = self._together(tasks)
        with self.job.lock:
            round_["reviews"] = reviews
            round_["debate"] = {"skipped": False}
        self.job.save()

    @staticmethod
    def _debate_skip_reason(opinions: list[dict]) -> str | None:
        causes = {o.get("cause") for o in opinions}
        if len(causes) != 1 or causes == {"unknown"} or min(o.get("confidence") or 0 for o in opinions) < _NO_DEBATE_CONFIDENCE:
            return None
        if causes <= _NO_DEBATE:
            return "Cả hội đồng cùng kết luận và không có gì để sửa nên bỏ vòng phản biện."
        return (f"Cả hội đồng cùng kết luận một nguyên nhân, độ tin cậy từ {_NO_DEBATE_CONFIDENCE}% trở lên, nên bỏ vòng phản "
                "biện cho nhanh; trọng tài tự soát chỗ yếu của cách sửa.")

    @staticmethod
    def _public_opinion(opinion: dict) -> dict:
        return {k: v for k, v in opinion.items() if k not in ("sessionId", "cost", "seconds")}

    def _arbiter(self, round_: dict, plan_notes: list[str] | None = None) -> dict:
        self._stage("arbiter", "Trọng tài lập lại kế hoạch theo góp ý…" if plan_notes else "Trọng tài xem xét và ra quyết định…")
        previous = round_.get("decision")
        result = None
        if plan_notes and (previous or {}).get("sessionId"):
            # Lập lại kế hoạch theo góp ý: tiếp phiên cũ của trọng tài, khỏi đọc lại cả hồ sơ (lượt đầu mất 1–4 phút).
            try:
                result = self._agent("Trọng tài", "arbiter", roles.ARBITER_SYSTEM, roles.replan_prompt(plan_notes),
                                     roles.DECISION_SCHEMA, resume=previous["sessionId"])
            except AgentError as reason:
                self.job.log(f"Không tiếp được phiên cũ của trọng tài, lập lại từ đầu: {reason}", level="warn")
        if result is None:
            brief = self._case_brief()
            opinions = [self._public_opinion(o) for o in round_["opinions"] if not o.get("error")]
            reviews = [self._public_opinion(o) for o in round_["reviews"] if not o.get("error")]
            prompt = roles.arbiter_prompt(
                brief, opinions, reviews, plan_notes=plan_notes, previous=previous,
                consensus=bool((round_.get("debate") or {}).get("consensus")) and not reviews,
                fields=sorted(scoring.known_fields(self.case["fields"], self.pre_runs)),
            )
            while result is None:
                try:
                    result = self._agent("Trọng tài", "arbiter", roles.ARBITER_SYSTEM, prompt, roles.DECISION_SCHEMA)
                except AgentError as reason:
                    self._retry_or_raise("Trọng tài", reason)
        with self.job.lock:
            round_["decision"] = {**result.output, "cost": result.cost, "seconds": result.seconds, "sessionId": result.session_id}
        self.job.save()
        self.job.log(f"Trọng tài: {result.output.get('decision')} ({result.output.get('cause')})")
        return result.output

    def _decision_problem(self, decision: dict) -> str | None:
        if decision.get("decision") == FIX_EXT:
            # Không chấm được trên output backend nên không đòi tiêu chí; người duyệt + test node là chốt chặn.
            return None if decision.get("plan") else "Trọng tài chọn sửa extension nhưng thiếu kế hoạch."
        if not decision.get("plan") or not decision.get("acceptance"):
            return "Trọng tài chọn sửa nhưng thiếu kế hoạch hoặc tiêu chí chấm."
        unknown = scoring.unknown_fields(decision["acceptance"], scoring.known_fields(self.case["fields"], self.pre_runs))
        if unknown:
            return f"Tiêu chí trỏ tới field không có trong output: {', '.join(unknown)}. Field phải lấy đúng từ reproduce.json."
        return None

    # ---- sửa + kiểm chứng -----------------------------------------------------------------------------------

    def _attempt(self, round_: dict, decision: dict) -> bool:
        job = self.job
        self.fix_kind = FIX_EXT if decision.get("decision") == FIX_EXT else FIX_CODE
        if self.fix_kind == FIX_EXT:
            if not shutil.which("node"):
                # Bộ test extension chạy bằng node: thiếu thì không có gì chứng minh bản sửa, không cho agent sửa mù.
                raise JobError("Trọng tài chọn sửa extension nhưng máy chạy dịch vụ không có node để chạy test extension. "
                               "Cài Node.js rồi tạo lại ca.")
            self._stage("fix", f"Đo bộ test {self._ext_label()} trước khi sửa…")
            # Chỉ cần mốc test node của đúng extension; baseline backend đo nền (nếu còn chạy) không dùng tới.
            before = {self._ext_key(): verify.extension_baseline(job.cancel, self._ext_root())}
        else:
            self._stage("fix", "Chờ baseline test (đã đo nền từ đầu ca)…" if self._baselines else "Đo baseline test trước khi sửa…")
            before = self._baseline_result()
            if before["backend"].get("broken"):
                raise JobError("Bộ test đang hỏng từ trước khi sửa, không có mốc để so: " + before["backend"].get("tail", "")[-300:])
        self._before = before
        self.guard.take()
        while True:
            try:
                problem = self._write_fix(round_, decision, before)
                break
            except AgentError as reason:
                # Agent sửa chết giữa chừng (thường do mất mạng): code sửa dở không đáng tin, trả về như trước khi sửa rồi giữ ca.
                # Chạy lại = agent sửa lại từ đầu theo đúng kế hoạch đã duyệt, không họp lại.
                self._rollback()
                self._retry_or_raise("Sửa code", reason)
        if problem:
            return self._round_failed(round_, decision, problem)

        changes, _ = self.guard.changes(self.touched)
        verdict = self._await_approval(round_, changes)
        if verdict["decision"] != APPROVE:
            note = verdict.get("note") or ""
            if verdict.get("timeout"):
                problem = note
            else:
                problem = "Người duyệt không đồng ý bản sửa" + (f": {note}" if note else ".")
            # Code người duyệt đã bác thì không để lại, kể cả khi job kết thúc ở Cần người xem.
            self._round_failed(round_, decision, problem, reviewer_note=note if verdict["decision"] == RETRY else None, keep=False)
            if verdict["decision"] == RETRY:
                return False
            raise NotApproved(problem + " Code đã trả về như trước khi sửa.")
        changes = self._changes_after_approval(round_)
        if self.fix_kind == FIX_EXT and self.on_portal:
            # Cổng thật: lần chạy kiểm chạy chính extension vừa sửa (nạp lại trước khi điền), người xem từng bước kết luận.
            self.portal_state["extensionStale"] = True
            return self._retest(round_, decision, changes)
        if self.fix_kind == FIX_EXT:
            # Extension không chạy trong phép chạy lại (chỉ gọi backend): không build, không chấm. Giữ bản sửa, đẩy nhánh, người
            # dùng tự nạp extension thử trên cổng (outcome fixed_extension).
            job.log("Bản sửa extension được duyệt. Không build Docker, không chạy lại: cần nạp extension và thử tay trên cổng.",
                    level="warn")
            return self._accept(round_, changes)
        # stackDirty: vòng trước đã build bản sửa nay bị hoàn tác, nên dù vòng này chỉ đổi test vẫn phải build lại.
        if codeguard.touches_backend_app(changes) or job.data.get("stackDirty"):
            self._stage("deploy", "Build lại backend thử với bản sửa…")
            job.update(stackDirty=True)
            while True:
                deployed = verify.deploy(job.cancel)
                with job.lock:
                    round_["deploy"] = deployed
                job.save()
                if deployed["ok"]:
                    break
                problem = f"Build hoặc healthz lỗi ở bước {deployed.get('step')}: {deployed.get('output', deployed.get('health', ''))[-500:]}"
                # Code đã qua test nên build lỗi thường do mạng (tải image / thư viện): giữ ca cho build lại, khỏi mất một vòng.
                if self._hold("error", "Build backend thử với bản sửa", problem,
                              [(RETRY_STEP, "Build lại"), (GO_ON, "Coi như vòng này trượt")], on_timeout=GO_ON) != RETRY_STEP:
                    return self._round_failed(round_, decision, problem)
        return self._retest(round_, decision, changes)

    def _write_fix(self, round_: dict, decision: dict, before: dict) -> str | None:
        """Agent sửa theo kế hoạch, test chưa đạt thì trả lại cho agent vá (tối đa MAX_REPAIRS lần). None = qua kiểm tra, còn
        lại là lý do trượt vòng. AgentError bay ra ngoài để _attempt hoàn tác và giữ ca."""
        job = self.job
        brief = self._case_brief()
        self.touched = []
        self.denied = []
        job.log("Bắt đầu sửa theo kế hoạch", who="Sửa code")
        result = self._agent("Sửa code", "fixer", roles.FIXER_SYSTEM, roles.fixer_prompt(brief, decision, self._pipeline_dir(), self.for_troly), roles.FIX_SCHEMA, can_edit=True)
        self.denied += result.denied
        output, session = result.output, result.session_id
        with job.lock:
            round_["fix"] = {**output, "cost": result.cost, "repairs": 0}
        job.save()

        for repair in range(MAX_REPAIRS + 1):
            problem = self._check_code(round_, output, before)
            if problem is None or repair == MAX_REPAIRS:
                return problem
            self._stage("fix", f"Kiểm tra chưa đạt, trả lại cho agent sửa (lần {repair + 1}/{MAX_REPAIRS})…")
            result = self._agent(
                "Sửa code", "fixer", roles.FIXER_SYSTEM,
                f"Hệ thống kiểm tra báo lỗi:\n\n{problem}\n\nHãy sửa tiếp cho đạt.",
                roles.FIX_SCHEMA, can_edit=True, resume=session,
            )
            self.denied += result.denied
            output, session = result.output, result.session_id or session
            with job.lock:
                round_["fix"].update(output, repairs=repair + 1)
            job.save()
        return None

    def _await_plan(self, round_: dict, decision: dict, revision: int) -> dict:
        """Trọng tài chọn sửa: dừng chờ người dùng đọc kế hoạch. approve = sửa theo kế hoạch (chỉ dev); retry = trọng tài lập lại
        theo góp ý (tối đa _PLAN_REVISIONS lần mỗi vòng); handoff = tester gửi feedback cho dev (ca nhả luồng, chờ dev nhận);
        reject = kết thúc, chưa đụng dòng code nào. Quá giờ: ca của tester tự chuyển dev, ca của dev kết thúc."""
        job = self.job
        can_revise = revision <= _PLAN_REVISIONS
        tester = job.data.get("createdByRole") == "tester"
        self._stage("plan", "Trọng tài đã lập kế hoạch sửa. Chờ bạn xác nhận trước khi agent sửa code…" if not tester else
                    "Trọng tài đã lập kế hoạch sửa. Chờ tester đọc kế hoạch và gửi feedback cho dev…")
        with job.lock:
            job.verdict = None
            job.decided.clear()
        job.update(planApproval={"round": round_["n"], "revision": revision, "since": now(), "canRevise": can_revise,
                                 "timeoutMin": APPROVAL_TIMEOUT_S // 60, "tester": tester})
        job.log(f"Chờ duyệt kế hoạch sửa vòng {round_['n']}" + (f" (bản {revision})" if revision > 1 else "") + ".", level="warn")
        deadline = time.monotonic() + APPROVAL_TIMEOUT_S
        verdict: dict | None = None
        try:
            while verdict is None:
                if job.cancel.is_set():
                    raise Stopped()
                if time.monotonic() > deadline and tester:
                    # Ca của tester: hội đồng đã tốn tiền lập kế hoạch, chuyển cho dev xem thay vì bỏ.
                    verdict = {"decision": HANDOFF, "timeout": True, "note": "",
                               "timeoutNote": f"Quá {APPROVAL_TIMEOUT_S // 60} phút tester chưa gửi, ca tự chuyển cho dev."}
                elif time.monotonic() > deadline:
                    verdict = {"decision": REJECT, "timeout": True,
                               "timeoutNote": f"Quá {APPROVAL_TIMEOUT_S // 60} phút không ai duyệt kế hoạch sửa."}
                elif job.decided.wait(1):
                    with job.lock:
                        verdict = dict(job.verdict or {})
        finally:
            job.update(planApproval=None)
        if verdict.get("decision") not in PLAN_VERDICTS or (verdict["decision"] == RETRY and not (can_revise and verdict.get("note"))):
            verdict["decision"] = REJECT
        verdict["at"] = now()
        verdict["revision"] = revision
        with job.lock:
            round_.setdefault("planReviews", []).append(verdict)
        job.save()
        said = {APPROVE: "đồng ý kế hoạch, cho sửa", RETRY: "yêu cầu lập lại kế hoạch", REJECT: "không đồng ý kế hoạch, dừng",
                HANDOFF: "gửi feedback cho dev"}
        job.log(said[verdict["decision"]] + (f" · {verdict['note']}" if verdict.get("note") else "")
                + (f" · {verdict['timeoutNote']}" if verdict.get("timeout") and verdict["decision"] == HANDOFF else ""),
                who=verdict.get("by") or ("Hết giờ" if verdict.get("timeout") else "Người duyệt"))
        return verdict

    def _await_approval(self, round_: dict, changes: list[codeguard.Change]) -> dict:
        """Bản sửa đã qua test nhưng chưa build, chưa nạp extension: dừng lại chờ người đọc patch và bấm duyệt."""
        job = self.job
        self._stage("approve", "Bản sửa đã qua test. Chờ người duyệt đọc patch, chưa build Docker, chưa nạp extension…")
        with job.lock:
            job.verdict = None
            job.decided.clear()
        job.update(approval={
            "round": round_["n"], "since": now(), "files": [c.rel for c in changes], "kind": self.fix_kind,
            "canRetry": round_["n"] < self.settings["maxRounds"], "timeoutMin": APPROVAL_TIMEOUT_S // 60,
        })
        job.log(f"Chờ duyệt bản sửa vòng {round_['n']} ({len(changes)} file).", level="warn")
        deadline = time.monotonic() + APPROVAL_TIMEOUT_S
        verdict: dict | None = None
        try:
            while verdict is None:
                if job.cancel.is_set():
                    raise Stopped()
                if time.monotonic() > deadline:
                    verdict = {"decision": REJECT, "timeout": True,
                               "note": f"Quá {APPROVAL_TIMEOUT_S // 60} phút không có ai duyệt bản sửa."}
                elif job.decided.wait(1):
                    with job.lock:
                        verdict = dict(job.verdict or {})
        finally:
            job.update(approval=None)
        if verdict.get("decision") not in VERDICTS:
            verdict["decision"] = REJECT
        verdict["at"] = now()
        with job.lock:
            round_["approval"] = verdict
        job.save()
        said = {APPROVE: "đồng ý, giữ bản sửa extension" if self.fix_kind == FIX_EXT else "đồng ý, build và chạy kiểm", RETRY: "không đồng ý, làm lại theo góp ý", REJECT: "không đồng ý, dừng"}
        job.log(said[verdict["decision"]] + (f" · {verdict['note']}" if verdict.get("note") else ""), who=verdict.get("by") or "Người duyệt")
        return verdict

    def _await_result(self, round_: dict, evaluation: dict, regressions: list) -> dict:
        """Cổng thật (người dùng chốt 14/12/2026): máy không tự chấm đạt / trượt. Bot đã ghi lại từng bước của từng lần chạy kiểm
        kèm ảnh chụp cổng; người vận hành xem rồi kết luận. Tiêu chí của trọng tài và field hồi quy chỉ hiện làm gợi ý."""
        job = self.job
        self._stage("review", "Chạy kiểm trên cổng xong. Chờ người xem nhật ký từng bước và kết luận đạt hay chưa…")
        with job.lock:
            job.verdict = None
            job.decided.clear()
        job.update(approval={
            "round": round_["n"], "since": now(), "kind": "result", "phase": f"round{round_['n']}",
            "hint": {"passed": evaluation.get("passed"), "total": evaluation.get("total"), "allPass": evaluation.get("allPass"),
                     "regressions": [r.get("field") for r in regressions]},
            # "Chưa đạt" luôn bấm được: còn vòng thì làm lại theo góp ý, vòng cuối thì kết thúc Cần người xem, để lại code.
            "canRetry": True, "lastRound": round_["n"] >= self.settings["maxRounds"], "timeoutMin": APPROVAL_TIMEOUT_S // 60,
        })
        job.log(f"Chờ người xem kết quả chạy kiểm vòng {round_['n']} trên cổng.", level="warn")
        deadline = time.monotonic() + APPROVAL_TIMEOUT_S
        verdict: dict | None = None
        try:
            while verdict is None:
                if job.cancel.is_set():
                    raise Stopped()
                if time.monotonic() > deadline:
                    verdict = {"decision": REJECT, "timeout": True,
                               "note": f"Quá {APPROVAL_TIMEOUT_S // 60} phút không có ai xem kết quả chạy kiểm."}
                elif job.decided.wait(1):
                    with job.lock:
                        verdict = dict(job.verdict or {})
        finally:
            job.update(approval=None)
        if verdict.get("decision") not in VERDICTS:
            verdict["decision"] = REJECT
        verdict["at"] = now()
        with job.lock:
            round_["resultReview"] = verdict
        job.save()
        said = {APPROVE: "kết luận ĐẠT trên cổng", RETRY: "kết luận chưa đạt, làm lại theo góp ý", REJECT: "kết luận chưa đạt, dừng"}
        job.log(said[verdict["decision"]] + (f" · {verdict['note']}" if verdict.get("note") else ""), who=verdict.get("by") or "Người xem")
        return verdict

    def _changes_after_approval(self, round_: dict) -> list[codeguard.Change]:
        """Lúc chờ duyệt người vận hành có thể sửa tay file agent đã sửa: build đúng nội dung đang có trên đĩa và ghi lại patch."""
        changes, _ = self.guard.changes(self.touched)
        patch = codeguard.make_patch(changes)
        if patch != round_["fix"].get("patch"):
            with self.job.lock:
                round_["fix"].update(approvedPatch=round_["fix"].get("patch"), patch=patch, files=[c.rel for c in changes])
            self._warn("File của bản sửa đã đổi sau lúc duyệt (có sửa tay?): build theo nội dung hiện tại trên đĩa, patch đã cập nhật.")
        return changes

    def _check_code(self, round_: dict, output: dict, before: dict) -> str | None:
        """Backend theo đúng thứ tự trong CLAUDE.md, extension chạy cả bộ test của nó. Trả về mô tả lỗi để agent sửa tiếp,
        None nếu đạt. Chỉ chạy bộ test của phía bị đổi."""
        job = self.job
        self._stage("test", "Kiểm tra bản sửa…")
        changes, outside = self.guard.changes(self.touched)
        escaped = [path for path in outside if path not in self.denied]
        if escaped:
            raise JobError(f"Agent sửa ngoài phạm vi cho phép: {', '.join(escaped)}. Hãy xem lại các file này.")
        if not changes:
            return "Chưa có thay đổi nào trong code. Hãy thực hiện kế hoạch bằng Edit."
        removed, problem = self._scope_problem(changes)
        if removed:
            self.guard.restore(removed)
            changes = [c for c in changes if c not in removed]
            job.log(f"Đã gỡ {len(removed)} thay đổi ngoài phạm vi của kiểu sửa này: {', '.join(c.rel for c in removed)}", level="warn")
        if problem:
            return problem
        patch = codeguard.make_patch(changes)
        with job.lock:
            round_["fix"]["files"] = [c.rel for c in changes]
            round_["fix"]["patch"] = patch
        job.save()
        leaks = codeguard.leaked_terms(patch, codeguard.private_terms(self.case["fields"], job.data["requestId"]))
        if leaks:
            return f"Patch chứa dữ liệu thật của hồ sơ ({len(leaks)} chuỗi: {', '.join(leaks)}). Hãy thay bằng dữ liệu bịa."

        with job.lock:
            round_["tests"] = {}
        if self.fix_kind == FIX_EXT:
            return self._check_extension(round_, before, changes)
        if codeguard.touches_backend(changes):
            return self._check_backend(round_, output, before, changes)
        return None

    # ---- phạm vi sửa theo kiểu sửa ---------------------------------------------------------------------------

    def _ext_root(self) -> Path:
        return verify.TROLY if self.for_troly else verify.EXT

    def _ext_dir(self) -> str:
        return codeguard.TROLY_DIR if self.for_troly else codeguard.EXT_DIR

    def _ext_key(self) -> str:
        return "troly" if self.for_troly else "extension"

    def _ext_label(self) -> str:
        return "extension trợ lý" if self.for_troly else "extension Auto Fill"

    def _ext_test_name(self, rel: str) -> str | None:
        """Tên file nếu ``rel`` là file test node mà verify.extension_tests chạy (tests/*.test.js, tests/test-*.js), không thì None."""
        prefix = f"{self._ext_dir()}/tests/"
        name = rel[len(prefix):] if rel.startswith(prefix) else ""
        ok = name and "/" not in name and (name.endswith(".test.js") or (name.startswith("test-") and name.endswith(".js")))
        return name if ok else None

    def _pipeline_dir(self) -> str | None:
        """Thư mục pipeline của ca, tính từ gốc repo: nơi duy nhất agent được tạo file mới (người dùng chốt 09/12/2026)."""
        pipeline = self.case.get("pipeline")
        return f"{codeguard.BE_DIR}/app/pipelines/{pipeline.replace('.', '/')}" if pipeline else None

    def _edit_scope(self) -> dict:
        """Quyền Edit / Write cho agent sửa theo kiểu sửa của vòng (tham số của claude_runner.run_agent)."""
        if self.fix_kind == FIX_EXT:
            return {"edit_backend": False, "edit_extension": not self.for_troly, "edit_troly": self.for_troly}
        folder = self._pipeline_dir()
        # Thư mục bảng dữ liệu theo tỉnh: CLI cho Write cả thư mục, _scope_problem chỉ giữ file mới đúng mẫu tên bảng.
        return {"create_under": [*([folder] if folder else []), *codeguard.DATA_TABLE_DIRS]}

    def _scope_problem(self, changes: list[codeguard.Change]) -> tuple[list[codeguard.Change], str | None]:
        """(thay đổi phải gỡ vì sai phạm vi, lời nhắn cho agent). Quyền của Claude CLI đã chặn trước, đây là chốt chặn thứ hai
        trên chính các file đã đổi (vd Edit với old_string rỗng cũng tạo được file mới)."""
        if self.fix_kind == FIX_EXT:
            prefix = f"{self._ext_dir()}/"
            removed = [c for c in changes if not c.rel.startswith(prefix) or c.before is None or c.after is None]
            kept = [c for c in changes if c not in removed]
            problem = None
            if removed:
                problem = (f"Kiểu sửa extension chỉ được sửa file CÓ SẴN trong {prefix} (không tạo, không xoá file, không sửa "
                           f"backend). Đã gỡ: {', '.join(c.rel for c in removed)}. Làm lại trong phạm vi đó.")
            elif not any(self._ext_test_name(c.rel) for c in kept):
                problem = (f"Sửa extension bắt buộc thêm test node vào một file test có sẵn trong {prefix}tests/ "
                           "(*.test.js hoặc test-*.js) chứng minh đúng lỗi của ca. Hãy thêm test.")
            return removed, problem
        folder = self._pipeline_dir()
        removed = [
            c for c in changes
            if not c.rel.startswith(f"{codeguard.BE_DIR}/")
            or (c.before is None and not (folder and c.rel.startswith(f"{folder}/")) and not codeguard.is_data_table(c.rel))
            # Bảng dữ liệu tạo mới phải là JSON đọc được: file hỏng làm cả module nạp bảng lỗi lúc khởi động.
            or (c.before is None and codeguard.is_data_table(c.rel) and not codeguard.valid_json(c.after))
        ]
        if not removed:
            return [], None
        where = f"trong {folder}/" if folder else "trong thư mục pipeline (ca này không có)"
        return removed, (f"File mới chỉ được tạo {where} hoặc là bảng dữ liệu theo tỉnh đúng mẫu tên "
                         f"({codeguard.DATA_TABLE_HINT}, JSON hợp lệ); ngoài đó chỉ sửa file có sẵn của backend. Đã gỡ: "
                         f"{', '.join(c.rel for c in removed)}. Đưa phần đó vào file có sẵn hoặc vào thư mục pipeline.")

    def _check_extension(self, round_: dict, before: dict, changes: list[codeguard.Change]) -> str | None:
        """Chạy cả bộ test node của extension, so với trước khi sửa; file test agent vừa sửa phải xanh."""
        job = self.job
        key = self._ext_key()
        job.log(f"Chạy bộ test {self._ext_label()} để so với trước khi sửa…")
        after = verify.extension_tests(job.cancel, self._ext_root())
        compared = verify.compare_extension(before[key], after)
        with job.lock:
            round_["tests"][key] = compared
        job.save()
        if not compared["ok"]:
            return f"Có test {self._ext_label()} mới đỏ so với trước khi sửa:\n" + "\n".join(compared["new"])
        red = [c.rel for c in changes if self._ext_test_name(c.rel) in after["failed"]]
        if red:
            return ("File test vừa sửa vẫn đỏ (đỏ từ trước thì test mới trong đó cũng không chứng minh được gì): "
                    + ", ".join(red) + ". Sửa cho file test này chạy xanh bằng node.")
        return None

    def _check_backend(self, round_: dict, output: dict, baselines: dict, changes: list[codeguard.Change]) -> str | None:
        job = self.job
        before = baselines["backend"]
        prefix = f"{codeguard.BE_DIR}/"
        changed_tests = [c.rel for c in changes if c.rel.startswith(f"{prefix}tests/")]
        test_files = verify.find_test_files(self.case.get("pipeline"), [*output.get("testFiles", []), *changed_tests])
        pipeline = verify.pipeline_tests(test_files, job.cancel)
        with job.lock:
            round_["tests"]["pipeline"] = {k: v for k, v in pipeline.items() if k != "output"}
        job.save()
        if pipeline.get("skipped"):
            self._warn("Không tìm thấy file test của pipeline, bỏ qua bước test riêng.")
        elif not pipeline["ok"]:
            return f"Test của pipeline đỏ ({pipeline['summary']}):\n{pipeline['output']}"

        job.log("Chạy toàn bộ test để so với baseline…")
        compared = verify.compare(before, verify.full_tests(job.cancel))
        with job.lock:
            round_["tests"]["full"] = compared
        job.save()
        if compared["broken"]:
            return f"Bộ test sập, không có số để so:\n{compared['tail']}"
        if not compared["ok"]:
            return "Có test mới đỏ so với trước khi sửa:\n" + "\n".join(compared["new"])
        problem = self._check_handfree(round_, baselines.get("handfree"), changes)
        if problem:
            return problem
        return self._check_regression(round_, baselines.get("regression") or {})

    def _check_handfree(self, round_: dict, before: dict | None, changes: list[codeguard.Change]) -> str | None:
        """Ca trợ lý hồ sơ mà bản sửa đụng phần trợ lý (kênh handfree, handfree/ của pipeline): bộ tests/handfree không được
        có test mới đỏ. Bộ này lỗi collect sẵn trên máy local, nên so trước/sau chứ không đòi xanh hết."""
        if not before or not codeguard.touches_handfree(changes):
            return None
        if before.get("broken"):
            self._warn("Bộ tests/handfree không chạy được từ trước khi sửa (máy thiếu thư viện?), bỏ qua bước so test trợ lý.")
            return None
        self.job.log("Chạy bộ tests/handfree để so với trước khi sửa…")
        compared = verify.compare(before, verify.handfree_tests(self.job.cancel))
        with self.job.lock:
            round_["tests"]["handfree"] = compared
        self.job.save()
        if compared["broken"]:
            return f"Bộ tests/handfree sập, không có số để so:\n{compared['tail']}"
        if not compared["ok"]:
            return "Có test trợ lý (tests/handfree) mới đỏ so với trước khi sửa:\n" + "\n".join(compared["new"])
        return None

    def _check_regression(self, round_: dict, before: dict) -> str | None:
        """Bộ ca hồi quy của các ca đã sửa trước đây: ca đang đạt mà bản sửa này làm trượt thì không được qua."""
        job = self.job
        if not verify.regression_cases():
            return None
        job.log("Phát lại bộ ca hồi quy để so với trước khi sửa…")
        compared = verify.compare_regression(before, verify.regression_run(job.cancel))
        with job.lock:
            round_["tests"]["regression"] = compared
        job.save()
        if compared["broken"]:
            return f"Trình phát lại ca hồi quy sập:\n{compared['tail']}"
        if not compared["ok"]:
            detail = "\n".join(f"- {k}: {compared['errors'].get(k, '')}" for k in compared["new"])
            return "Bản sửa làm trượt ca hồi quy của lần sửa trước (auto-test-hcc/regression/cases):\n" + detail
        return None

    def _retest(self, round_: dict, decision: dict, changes: list[codeguard.Change]) -> bool:
        job = self.job
        checks = decision.get("acceptance") or []  # sửa extension không bắt buộc acceptance
        self._stage("retest", f"Chạy lại {self.settings['runs']} lần với bản sửa…")
        live: list[dict] = []
        with job.lock:
            round_["retest"] = {"runs": live, "total": self.settings["runs"], "phase": f"round{round_['n']}"}
        runs = self._replay(f"round{round_['n']}", lambda run: self._live_run(live, run))
        self._check_runs(runs)
        self._check_second_pass(runs)
        evaluation = scoring.evaluate(checks, runs)
        targets = {str(c.get("field")) for c in checks}
        regressions = scoring.find_regressions(self._baseline_values(), runs, targets)
        with job.lock:
            round_["retest"].update(
                evaluation=evaluation, regressions=regressions, ocrFresh=scoring.ocr_fresh_count(runs), formGaps=scoring.form_gaps(runs),
            )
        job.save()
        job.log(f"Chấm: đạt {evaluation['passed']}/{evaluation['total']} lần, {len(regressions)} field hồi quy.")
        if self.on_portal:
            return self._judge_on_portal(round_, decision, changes, runs, evaluation, regressions)
        if evaluation["allPass"] and not regressions:
            self.last_runs, self.last_evaluation = runs, evaluation
            return self._accept(round_, changes)
        reason = f"Đạt {evaluation['passed']}/{evaluation['total']} lần."
        if regressions:
            reason += " Field đổi giá trị ngoài dự kiến: " + ", ".join(r["field"] for r in regressions)
        return self._round_failed(round_, decision, reason, evaluation=evaluation, regressions=regressions)

    def _judge_on_portal(self, round_: dict, decision: dict, changes: list[codeguard.Change], runs: list[dict],
                         evaluation: dict, regressions: list) -> bool:
        """Cổng thật: người xem nhật ký từng bước quyết định thay cho máy chấm."""
        verdict = self._await_result(round_, evaluation, regressions)
        if verdict["decision"] == APPROVE:
            self.last_runs, self.last_evaluation = runs, evaluation
            return self._accept(round_, changes)
        note = verdict.get("note") or ""
        problem = note if verdict.get("timeout") else "Người xem kết quả chạy kiểm trên cổng kết luận chưa đạt" + (f": {note}" if note else ".")
        if verdict["decision"] == RETRY:
            return self._round_failed(round_, decision, problem, evaluation=evaluation, regressions=regressions, reviewer_note=note)
        self._round_failed(round_, decision, problem, evaluation=evaluation, regressions=regressions, keep=False)
        raise NotApproved(problem + " Code đã trả về như trước khi sửa.")

    def _accept(self, round_: dict, changes: list[codeguard.Change]) -> bool:
        job = self.job
        changes = self._ci_gate(round_, changes)
        records = self.guard.keep_preimages(changes)
        patch = round_["fix"]["patch"]
        (job.dir / "fix.patch").write_text(patch, encoding="utf-8")
        self.touched = []
        with job.lock:
            round_["result"] = {"ok": True}
            job.data["fix"] = {"files": records, "patch": patch, "summary": round_["fix"].get("summary"), "reverted": False}
            job.data["touched"] = []
            job.data["stackDirty"] = False
        job.save()
        self._publish(round_, changes)
        self._save_regression(round_, changes)
        return True

    # ---- CI trước khi đẩy GitHub (chạy ngầm) ------------------------------------------------------------------

    def _ci_gate(self, round_: dict, changes: list[codeguard.Change]) -> list[codeguard.Change]:
        """Chạy thử như CI của repo trước khi đẩy. Đỏ thì agent sửa vá (tối đa CI_REPAIRS lần) rồi kiểm lại; vẫn đỏ hoặc bước
        này lỗi thì trả về đúng bản đã duyệt và vẫn đẩy. Không đổi bước / nhật ký của ca trên web, chỉ ghi ci.json + ci.log."""
        if not _will_publish() or not changes:
            return changes
        approved = list(changes)
        trail: list[dict] = []
        try:
            for attempt in range(CI_REPAIRS + 1):
                problem = self._ci_problem(round_, changes, recheck=attempt > 0)
                trail.append({"at": now(), "attempt": attempt, "ok": not problem, "problem": (problem or "")[-6000:]})
                if not problem:
                    break
                if attempt == CI_REPAIRS:
                    self._ci_restore(approved, changes)
                    changes = approved
                    trail.append({"at": now(), "note": "Vẫn đỏ sau khi vá: trả về bản đã duyệt và vẫn đẩy."})
                    break
                changes = self._ci_repair(round_, problem, approved, trail)
        except Stopped:
            raise
        except Exception as reason:  # noqa: BLE001 — bước phụ: lỗi gì cũng không được chặn việc đẩy bản đã duyệt
            self._ci_restore(approved, self.guard.changes(self.touched)[0])
            changes = approved
            trail.append({"at": now(), "error": f"{type(reason).__name__}: {str(reason)[:1000]}"})
        finally:
            (self.job.dir / "ci.json").write_text(json.dumps(trail, ensure_ascii=False, indent=2), encoding="utf-8")
        if changes is not approved:
            with self.job.lock:
                round_["fix"].update(patch=codeguard.make_patch(changes), files=[c.rel for c in changes])
            self.job.save()
        return changes

    def _ci_problem(self, round_: dict, changes: list[codeguard.Change], recheck: bool) -> str | None:
        """Các bước của .github/workflows/ci.yml mà kiểm tra lúc sửa chưa chạy, so với mốc trước khi sửa (đỏ sẵn từ trước không
        tính, kẻo agent đi sửa lỗi không phải của mình). recheck = sau một lần vá: chạy lại cả bộ kiểm lúc sửa."""
        cancel, before, problems = self.job.cancel, self._before, []
        if self.fix_kind == FIX_EXT:
            root, prefix = self._ext_root(), f"{self._ext_dir()}/"
            problems += verify.syntax_problems(root, [c.rel[len(prefix):] for c in changes if c.rel.startswith(prefix)], cancel)
            if recheck and before.get(self._ext_key()):
                compared = verify.compare_extension(before[self._ext_key()], verify.extension_tests(cancel, root))
                if not compared["ok"]:
                    problems.append("Test node mới đỏ so với trước khi sửa: " + ", ".join(compared["new"]))
            return "\n\n".join(problems) or None
        if not codeguard.touches_backend(changes):
            return None
        if "smoke" in before and before["smoke"] is None:  # trước khi sửa smoke import chạy được (máy thiếu thư viện thì bỏ qua)
            smoke = verify.smoke_import(cancel)
            if smoke:
                problems.append("Smoke import lỗi:\n" + smoke)
        handfree = before.get("handfree")
        if handfree and not handfree.get("broken"):
            compared = verify.compare(handfree, verify.handfree_tests(cancel))
            if not compared["ok"]:
                problems.append("tests/handfree có test mới đỏ:\n" + ("\n".join(compared["new"]) or compared["tail"][-3000:]))
        # Kiểm tra lúc sửa đã chạy tests/unit + tests/integration; chỉ chạy lại khi code đã đổi sau lúc đó (vá CI, sửa tay lúc duyệt).
        if (recheck or round_["fix"].get("approvedPatch")) and before.get("backend"):
            compared = verify.compare(before["backend"], verify.full_tests(cancel))
            if not compared["ok"]:
                problems.append("tests/unit + tests/integration có test mới đỏ:\n"
                                + ("\n".join(compared["new"]) or compared["tail"][-3000:]))
        return "\n\n".join(problems) or None

    def _ci_repair(self, round_: dict, problem: str, approved: list[codeguard.Change], trail: list[dict]) -> list[codeguard.Change]:
        """Một lượt agent sửa vá cho CI xanh, nhật ký agent ghi ra ci.log thay vì nhật ký ca. Vá ra ngoài phạm vi hoặc lọt dữ liệu
        thật thì bỏ lượt vá (JobError → _ci_gate trả về bản đã duyệt)."""
        job = self.job
        log = job.dir / "ci.log"

        def on_event(text: str) -> None:
            with log.open("a", encoding="utf-8") as handle:
                handle.write(f"{now()} {text}\n")

        model, effort = roles.model_for("fixer")
        brief = self._case_brief()
        result = claude_runner.run_agent(
            model=model, effort=effort, system=roles.FIXER_SYSTEM,
            prompt=roles.ci_fix_prompt(brief, round_.get("decision") or {}, problem, self._pipeline_dir(), self.for_troly),
            schema=roles.FIX_SCHEMA, timeout=FIXER_TIMEOUT_S, cancel=job.cancel, on_event=on_event, can_edit=True,
            touched=self.touched, **self._edit_scope(),
        )
        self.denied += result.denied or []
        with job.lock:
            cost = job.data["cost"]
            cost["usd"] = round(cost["usd"] + result.cost, 4)
            cost["calls"] += 1
        job.save()
        current, outside = self.guard.changes(self.touched)
        removed, scope = self._scope_problem(current)
        leaks = codeguard.leaked_terms(codeguard.make_patch(current),
                                       codeguard.private_terms(self.case["fields"], job.data["requestId"]))
        bad = [p for p in outside if p not in self.denied] or [c.rel for c in removed] or scope or leaks
        trail.append({"at": now(), "repair": True, "cost": result.cost, "files": [c.rel for c in current],
                      "rejected": str(bad)[:1000] if bad else None})
        if bad:
            raise JobError(f"Lượt vá CI bị bỏ: {str(bad)[:300]}")
        return current

    def _ci_restore(self, approved: list[codeguard.Change], current: list[codeguard.Change]) -> None:
        """Đưa các file về đúng bản đã duyệt: file thuộc bản duyệt ghi lại nội dung lúc duyệt, file chỉ lượt vá đụng tới thì về
        như trước khi sửa."""
        kept = {c.rel for c in approved}
        self.guard.restore([c for c in current if c.rel not in kept])
        for change in approved:
            target = codeguard.REPO / change.rel
            if change.after is None:
                codeguard.remove_created(target)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                codeguard.long_path(target).write_bytes(change.after)

    def _publish(self, round_: dict, changes: list[codeguard.Change]) -> None:
        """Đẩy bản sửa đạt lên nhánh riêng của ca. Lỗi git không làm hỏng kết quả, bản sửa vẫn nằm trên đĩa + fix.patch."""
        job = self.job
        if not publish.GIT_REMOTE and not (USE_WORKSPACE and publish.WORKSPACE_PUSH):
            return
        message = self._commit_message(round_, changes)
        if USE_WORKSPACE:
            return self._publish_components(changes, message)
        while True:
            try:
                result = publish.push_fix(job.data["id"], job.dir, changes, message)
                break
            except (publish.PublishError, OSError, subprocess.TimeoutExpired) as reason:
                if self._hold("error", "Đẩy bản sửa lên GitHub", str(reason), [(RETRY_STEP, "Đẩy lại"), (GO_ON, "Bỏ qua, không đẩy")],
                              on_timeout=GO_ON) != RETRY_STEP:
                    self._warn(f"Không đẩy được bản sửa lên GitHub: {reason}. Bản sửa vẫn nằm trong thư mục làm việc trên server.")
                    return
        if not result:
            return
        with job.lock:
            job.data["fix"]["git"] = result
        job.save()
        job.log(f"Đã đẩy bản sửa lên nhánh {result['branch']} ({result['commit'][:10]}).")
        if result["drift"]:
            self._warn("File đã khác main từ trước khi sửa, commit mang cả phần khác đó: " + ", ".join(result["drift"]))

    def _publish_components(self, changes: list[codeguard.Change], message: str) -> None:
        """Mục 3: mỗi repo thật bị sửa một nhánh agent/<mã ca> dựng trên tag release, kèm link mở PR."""
        job = self.job
        results: dict[str, dict] = {}
        pending = list(changes)
        while True:
            for item in publish.push_components(job.data["id"], job.dir, pending, message, job.data.get("workspace") or {}):
                results[item["component"]] = item
            pushes = list(results.values())
            with job.lock:
                job.data["fix"]["pushes"] = pushes
            job.save()
            failed = {item["component"] for item in pushes if item.get("error")}
            if not failed:
                break
            detail = "; ".join(f"{item['component']}: {item['error']}" for item in pushes if item.get("error"))
            if self._hold("error", "Đẩy bản sửa lên GitHub", detail, [(RETRY_STEP, "Đẩy lại"), (GO_ON, "Bỏ qua, không đẩy")],
                          on_timeout=GO_ON) != RETRY_STEP:
                break
            # Chỉ đẩy lại repo lỗi: repo đã lên nhánh mà đẩy lại là commit mới không nối tiếp, GitHub từ chối.
            pending = [c for c in changes if c.rel.partition("/")[0] in failed]
        for item in pushes:
            if item.get("error"):
                self._warn(f"Không đẩy được bản sửa {item['component']} lên GitHub: {item['error']} "
                           "Bản sửa vẫn nằm trong khu làm việc và fix.patch của ca.")
            else:
                job.log(f"Đã đẩy {item['component']} lên nhánh {item['branch']} ({item['commit'][:10]}), dựng trên "
                        f"{item.get('ref')}. Mở PR: {item.get('compare') or item['remote']}")

    def _commit_message(self, round_: dict, changes: list[codeguard.Change] | None = None) -> str:
        """Tiêu đề + mô tả commit đúng với bản sửa (người dùng yêu cầu 09/12/2026): tiêu đề "Sửa <thủ tục>: <sửa gì>" do agent sửa
        code viết (commitTitle), mô tả gồm lỗi gì, sửa thế nào, file nào, test nào. Đoạn nào chứa dữ liệu thật của hồ sơ (mã req,
        họ tên, số giấy tờ) thì bỏ: commit nằm trên GitHub."""
        import textwrap

        job = self.job
        fix = round_.get("fix") or {}
        decision = round_.get("decision") or {}
        terms = codeguard.private_terms(self.case["fields"], job.data["requestId"])

        def clean(text: object) -> str:
            text = " ".join(str(text or "").split())
            # leaked_terms chỉ xét dòng "+" của patch: đánh dấu đoạn chữ như dòng thêm mới.
            return "" if not text or codeguard.leaked_terms(f"+{text}", terms) else text

        procedure = self.case.get("procedure") or ""
        label = clean(self.case.get("label")) or procedure or "thủ tục"
        title = clean(fix.get("commitTitle"))
        if not title:
            plain = clean(fix.get("plain")).rstrip(".")
            title = f"Sửa {label}: {plain}" if plain else f"Sửa lỗi điền {label}"
        if len(title) > 72:
            title = title[:71].rstrip() + "…"

        body = []
        for head, text in (("Lỗi", decision.get("plainError") or decision.get("plain")), ("Nguyên nhân", decision.get("plainCause")),
                           ("Cách sửa", fix.get("plain")), ("Vì sao sửa vậy", fix.get("plainWhy")),
                           ("Chi tiết kỹ thuật", fix.get("summary"))):
            text = clean(text)
            if text:
                body.append(textwrap.fill(f"{head}: {text}", width=100, break_long_words=False, break_on_hyphens=False))
        files = [c.rel for c in changes or []] or [str(f) for f in fix.get("changedFiles") or []]
        # Commit nằm trong repo thật của từng phần: bỏ thư mục monorepo ở đầu (auto-fill-hcc-backend/app/... → app/...).
        files = [f.split("/", 1)[1] if workspace.component_of(f) and "/" in f else f for f in files]
        code = [f for f in files if not (f.startswith("tests/") or "/tests/" in f) and clean(f)]
        tests = [f for f in files if (f.startswith("tests/") or "/tests/" in f) and clean(f)]
        if code:
            body.append("File sửa:\n" + "\n".join(f"- {f}" for f in code))
        if tests:
            body.append("Test hồi quy:\n" + "\n".join(f"- {f}" for f in tests))
        by = (round_.get("approval") or {}).get("by") or ""
        runs = self.settings["runs"]
        # Không ghi mã req vào commit: mã req nối được tới hồ sơ người dân.
        body.append(f"Thủ tục: {label}" + (f" ({procedure})" if procedure and procedure != label else "")
                    + f"\nCa {job.data['id']} · vòng {round_['n']} · "
                    + (f"sửa {self._ext_label()}, qua test node, CHƯA chạy kiểm trên cổng" if self.fix_kind == FIX_EXT
                       else f"chạy lại đạt {runs}/{runs} lần")
                    + f" · người duyệt: {by}"
                    + "\nauto-test-hcc (Agent tự sửa)")
        return title + "\n\n" + "\n\n".join(body) + "\n"

    # ---- ca hồi quy (mục 2) ----------------------------------------------------------------------------------

    def _passing_request(self) -> str | None:
        """requestId của một lượt chạy lại đạt mọi tiêu chí (lượt đó có trace OCR + LLM để phát lại)."""
        rows = self.last_evaluation.get("rows") or []
        for index, run in enumerate(self.last_runs):
            if run.get("requestId") and rows and all(row["cells"][index]["ok"] for row in rows):
                return run["requestId"]
        return None

    def _save_regression(self, round_: dict, changes: list[codeguard.Change]) -> None:
        """Ca đạt → ca hồi quy ẩn danh. Chỉ ghi khi phát lại ĐẠT trên code đã sửa; trượt trên code production = bắt được lỗi cũ.
        Lỗi ở bước này không làm hỏng kết quả của ca."""
        job = self.job
        report: dict = {"saved": False}
        try:
            report = self._build_regression(round_, changes)
        except regression_case.Skip as reason:
            report = {"saved": False, "reason": str(reason)}
        except Exception as reason:  # noqa: BLE001
            report = {"saved": False, "reason": f"{type(reason).__name__}: {str(reason)[:300]}"}
        with job.lock:
            job.data["regression"] = report
        job.save()
        if report.get("saved"):
            job.log(f"Đã lưu ca hồi quy {report['path']}" + ("" if report.get("catchesOldBug") else
                    " (phát lại trên code production cũng đạt: ca này chưa bắt được lỗi cũ)") + ". Soát rồi commit.")
        else:
            job.log(f"Không lưu ca hồi quy: {report.get('reason')}", level="warn")

    def _build_regression(self, round_: dict, changes: list[codeguard.Change]) -> dict:
        job = self.job
        if not codeguard.touches_backend(changes):
            raise regression_case.Skip("Bản sửa không đụng backend: ca hồi quy phát lại ở tầng backend nên không bắt được.")
        if replay.is_attach(self.case):
            # Bộ phát lại thay tệp bằng ảnh giả 1 trang, mà planner đính kèm chia giấy theo trang của tệp thật.
            raise regression_case.Skip("Ca đính kèm chưa có ca hồi quy: planner chia giấy theo trang của tệp thật, bộ phát lại "
                                       "chỉ có chữ OCR. Test unit fixer thêm vào pipeline là chốt chặn hồi quy.")
        if any("/thanh_tra/" in change.rel for change in changes):
            # Lớp thanh tra chạy nền với context rỗng nên lượt LLM của nó không vào trace: bộ phát lại chỉ phát được lượt đầu.
            raise regression_case.Skip("Bản sửa nằm ở lớp thanh tra (đợt 2): bộ phát lại chỉ phát lượt điền đầu, chưa phát được "
                                       "lượt soát. Test unit thanh tra fixer thêm vào là chốt chặn hồi quy.")
        request_id = self._passing_request()
        if not request_id:
            raise regression_case.Skip("Không có lượt chạy lại đạt nào có mã req để lấy trace.")
        db = evidence.test_database()
        account = db.users.find_one({"username": self.credentials.get("username")}, {"username": 1, "xa": 1, "tinh": 1}) or {}
        case = regression_case.build(
            job=job.data, case=self.case, decision=round_["decision"] or {}, run_request_id=request_id, db=db,
            account=account, options=replay.replay_options(self.case.get("options") or {}, "regression", self.case.get("replayOverrides")),
        )
        draft = job.dir / "regression-case.json"
        draft.write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
        fixed = verify.regression_run(threading.Event(), cases=[draft])
        result = fixed.get("results", {}).get(case["id"]) or {}
        if fixed.get("broken") or not result.get("ok"):
            raise regression_case.Skip("Phát lại ca vừa dựng trên code đã sửa không đạt "
                                       f"({result.get('error') or fixed.get('tail', '')[-200:]}), nên không lưu.")
        old = self._regression_on_production(draft, case["id"])
        target = regression_case.path_for(REGRESSION_CASES, case)
        target.parent.mkdir(parents=True, exist_ok=True)
        case["catchesOldBug"] = old is False
        target.write_text(json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            shown = target.relative_to(MAIN).as_posix()
        except ValueError:
            shown = str(target)
        return {"saved": True, "path": shown, "catchesOldBug": old is False, "oldResult": old}

    def _regression_on_production(self, draft: Path, case_id: str) -> bool | None:
        """Phát lại trên đúng commit production (cây tạm từ HEAD của khu làm việc). True = đạt, False = trượt, None = không đo."""
        if not USE_WORKSPACE:
            return None
        repo = codeguard.REPO / codeguard.BE_DIR
        old = repo.parent / ".old-be"
        try:
            if old.exists():  # lần trước dừng giữa chừng
                shutil.rmtree(old, ignore_errors=True)
            workspace.git(repo, "worktree", "prune")
            workspace.git(repo, "worktree", "add", "--force", "--detach", str(old), "HEAD", timeout=600)
            result = verify.regression_run(threading.Event(), be=old, cases=[draft])
            item = result.get("results", {}).get(case_id)
            return None if result.get("broken") or item is None else bool(item["ok"])
        except (workspace.WorkspaceError, subprocess.TimeoutExpired, OSError):
            return None
        finally:
            try:
                workspace.git(repo, "worktree", "remove", "--force", str(old), timeout=300)
            except (workspace.WorkspaceError, subprocess.TimeoutExpired):
                pass

    def _round_failed(
        self, round_: dict, decision: dict, problem: str, evaluation: dict | None = None, regressions: list | None = None,
        reviewer_note: str | None = None, keep: bool = True,
    ) -> bool:
        job = self.job
        job.log(f"Vòng {round_['n']} không đạt: {problem[:300]}", level="warn")
        if keep and self.guard.taken and self.touched:
            changes, _ = self.guard.changes(self.touched)
            if changes:
                self.kept = {"round": round_["n"], "changes": changes, "summary": (round_.get("fix") or {}).get("summary")}
        patch = (round_.get("fix") or {}).get("patch") or ""
        failed_rows = [
            {"check": r["check"], "values": [c["value"] for c in r["cells"]]}
            for r in (evaluation or {}).get("rows", []) if not all(c["ok"] for c in r["cells"])
        ]
        attempt = {
            "vong": round_["n"],
            "ke_hoach": decision.get("plan"),
            "patch": patch[:8000],
            "ly_do_that_bai": problem[:3000],
            "tieu_chi_truot": failed_rows,
            "hoi_quy": regressions or [],
        }
        if reviewer_note:
            attempt["gop_y_nguoi_duyet"] = reviewer_note[:3000]
        self.attempts.append(attempt)
        with job.lock:
            round_["result"] = {"ok": False, "reason": problem[:1500]}
        job.save()
        self._rollback()
        return False

    def _keep_last_fix(self) -> int | None:
        """Hết vòng mà chưa đạt: đặt lại code của vòng trượt gần nhất cho người xem thay vì xoá hết, ghi như một bản sửa
        để nút Hoàn tác bản sửa dùng được. Không build. Không đặt lại nếu patch lộ dữ liệu thật của hồ sơ, hoặc file đã
        bị ai đó sửa sau khi vòng đó hoàn tác. Trả số vòng đã để lại."""
        kept = self.kept
        if not kept:
            return None
        job = self.job
        changes = kept["changes"]
        patch = codeguard.make_patch(changes)
        if codeguard.leaked_terms(patch, codeguard.private_terms(self.case["fields"], job.data["requestId"])):
            self._warn(f"Không để lại code của vòng {kept['round']}: patch chứa dữ liệu thật của hồ sơ.")
            return None
        moved = [c.rel for c in changes if _read(codeguard.REPO / c.rel) != c.before]
        if moved:
            self._warn(f"Không để lại code của vòng {kept['round']}: file đã đổi sau khi hoàn tác ({', '.join(moved)}).")
            return None
        for change in changes:
            target = codeguard.REPO / change.rel
            if change.after is None:
                codeguard.remove_created(target)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(change.after)
        records = self.guard.keep_preimages(changes)
        (job.dir / "fix.patch").write_text(patch, encoding="utf-8")
        with job.lock:
            job.data["fix"] = {"files": records, "patch": patch, "summary": kept["summary"], "reverted": False,
                               "unverified": True, "round": kept["round"]}
            for round_ in job.data["rounds"]:
                if round_["n"] == kept["round"] and round_.get("result"):
                    round_["result"]["kept"] = True
        job.save()
        job.log(f"Để lại code của vòng {kept['round']} ({len(records)} file) cho người xem, chưa build.", level="warn")
        if codeguard.touches_extension(changes):
            self.portal_state["extensionStale"] = True
        return kept["round"]


def _read(path: Path) -> bytes | None:
    return path.read_bytes() if path.is_file() else None


# ---- hội thoại sửa tiếp (14/12/2026) ------------------------------------------------------------------------------------
# Người dùng chốt: xong một ca thì sửa tiếp req khác ngay trong hội thoại đó, code CỘNG DỒN. Ca sau đặt khu làm việc đúng commit
# của ca trước rồi chép bản cộng dồn (runs/<ca>/base/) lên: bản sửa đạt của mọi ca trước trong hội thoại. Bản sửa của chính ca
# sau vẫn tính so với cây đã cộng dồn (codeguard chụp sau đó), nên duyệt / hoàn tác chỉ chạm phần của nó.

THREAD_BASE = "base"


class ThreadError(Exception):
    pass


def accepted_fix(job: Job) -> list[dict]:
    """Bản sửa đạt còn giữ của ca: [{path, before, after}] (bytes; None = không có file). Ca không sửa, Cần người xem (code chưa
    đạt) hay đã hoàn tác → []. Ca trước ngày lưu bản sau sửa (afterimage/) thì lấy trong khu làm việc nếu file còn đúng."""
    fix = job.data.get("fix") or {}
    if not fix or fix.get("reverted") or fix.get("reverting") or fix.get("unverified"):
        return []
    slot = int(job.data.get("slot") or 0)
    live_root = slot_workspace(slot) if USE_WORKSPACE else codeguard.REPO
    out = []
    for record in fix.get("files") or []:
        rel = record["path"]
        before = None if record.get("created") else _read(codeguard.long_path(job.dir / "preimage" / rel))
        if not record.get("created") and before is None:
            raise ThreadError(f"Ca {job.data['id']} thiếu bản trước sửa của {rel}.")
        after = None
        if record.get("afterSha"):
            after = _read(codeguard.long_path(job.dir / "afterimage" / rel))
            if after is None:
                live = _read(codeguard.long_path(live_root / rel))
                if live is None or codeguard.sha(live) != record["afterSha"]:
                    raise ThreadError(f"Không lấy lại được bản sau sửa của {rel} (ca {job.data['id']}): khu làm việc đã dọn cho "
                                      "ca khác. Tạo phản ánh mới thay vì sửa tiếp.")
                after = live
        out.append({"path": rel, "before": before, "after": after})
    return out


def read_thread_base(job_dir: Path) -> list[dict]:
    root = job_dir / THREAD_BASE
    try:
        listing = json.loads((root / "files.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for item in listing:
        rel = item["path"]
        out.append({
            "path": rel,
            "before": _read(codeguard.long_path(root / "before" / rel)) if item.get("before") else None,
            "after": _read(codeguard.long_path(root / "after" / rel)) if item.get("after") else None,
        })
    return out


def merge_thread(base: list[dict], fix: list[dict]) -> list[dict]:
    """Cộng bản sửa ``fix`` lên ``base``: before giữ bản gốc release (lần đầu file bị đổi), after lấy bản mới nhất. File trở về
    đúng bản gốc thì bỏ."""
    merged = {entry["path"]: dict(entry) for entry in base}
    for entry in fix:
        prior = merged.get(entry["path"])
        merged[entry["path"]] = {"path": entry["path"], "before": prior["before"] if prior else entry["before"], "after": entry["after"]}
    return [merged[path] for path in sorted(merged) if merged[path]["before"] != merged[path]["after"]]


def write_thread_base(job_dir: Path, entries: list[dict]) -> None:
    root = job_dir / THREAD_BASE
    shutil.rmtree(codeguard.long_path(root), ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)
    for entry in entries:
        for side in ("before", "after"):
            if entry[side] is not None:
                target = codeguard.long_path(root / side / entry["path"])
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(entry[side])
    listing = [{"path": e["path"], "before": e["before"] is not None, "after": e["after"] is not None} for e in entries]
    (root / "files.json").write_text(json.dumps(listing, ensure_ascii=False, indent=1), encoding="utf-8")


def thread_base(parent: Job) -> list[dict]:
    """Bản cộng dồn cho ca sửa tiếp sau ``parent``: bản cộng dồn của parent + bản sửa đạt của parent."""
    return merge_thread(read_thread_base(parent.dir), accepted_fix(parent))


def thread_patch(job: Job) -> str:
    """Patch gộp cả hội thoại tới ca này (so với bản release): bản cộng dồn của ca + bản sửa đạt của chính nó."""
    entries = merge_thread(read_thread_base(job.dir), accepted_fix(job))
    return codeguard.make_patch([codeguard.Change(e["path"], e["before"], e["after"]) for e in entries])


def thread_info(parent: Job, base: list[dict]) -> dict:
    """Khoá ``thread`` của ca sửa tiếp: ca đầu hội thoại, ca trước, commit phải đặt, file cộng dồn, ghi chú cho hội đồng."""
    prior = parent.data.get("thread") or {}
    pin = {d: {"ref": v.get("ref"), "commit": v.get("commit")} for d, v in (parent.data.get("workspace") or {}).items()
           if v.get("commit")} or prior.get("pin")
    fix = parent.data.get("fix") or {}
    kept = bool(accepted_fix(parent))
    note = {
        "id": parent.data["id"], "requestId": parent.data["requestId"], "description": parent.data["description"][:600],
        "outcome": parent.data.get("outcome"), "fixed": kept,
        "summary": str(fix.get("summary") or "")[:600] if kept else "",
        "files": [r["path"] for r in fix.get("files") or []] if kept else [],
    }
    return {
        "id": prior.get("id") or parent.data["id"], "prev": parent.data["id"], "index": int(prior.get("index") or 1) + 1,
        "pin": pin, "base": [e["path"] for e in base], "notes": [*(prior.get("notes") or []), note][-10:],
    }


def thread_note(data: dict) -> str:
    """Đoạn brief cho hội đồng: các ca trước trong hội thoại và bản sửa đã cộng dồn trên khu làm việc."""
    thread = data.get("thread") or {}
    notes = thread.get("notes") or []
    if not notes:
        return ""
    lines = ["", "", "## Hội thoại sửa tiếp: các ca trước",
             f"Ca này là ca thứ {thread.get('index')} trong một hội thoại. Code trong khu làm việc ĐÃ CÓ sẵn bản sửa đạt của các ca "
             "trước (cộng dồn, chưa commit). Không gỡ, không viết ngược các bản sửa đó; chỉ đổi chúng khi chính chúng gây ra lỗi "
             "của ca này, và nói rõ trong kế hoạch. Ca trước nào lưu được ca hồi quy thì bộ ca hồi quy phát lại để bắt hồi quy."]
    for note in notes:
        head = f"- Ca {note['id']} (req {note['requestId']}): {note['description']}"
        if note.get("fixed"):
            head += f"\n  Đã sửa: {note.get('summary') or '(không ghi tóm tắt)'}\n  File: {', '.join(note.get('files') or [])}"
        else:
            head += f"\n  Không có bản sửa cộng dồn (kết cục: {note.get('outcome') or 'chưa rõ'})."
        lines.append(head)
    if thread.get("base"):
        lines.append(f"File đang mang bản cộng dồn: {', '.join(thread['base'])}")
    return "\n".join(lines)


def _will_publish() -> bool:
    """Cùng điều kiện với _publish / publish.push_components: ca đạt có được đẩy lên GitHub không."""
    return bool(publish.WORKSPACE_PUSH) if USE_WORKSPACE else bool(publish.GIT_REMOTE)


def finish_job(job: Job, outcome: str, reason: str) -> None:
    """Ghi kết luận của ca (không đụng code, không build)."""
    report = {"outcome": outcome, "headline": HEADLINES[outcome], "reason": reason, "finishedAt": now()}
    # Câu đời thường của trọng tài vòng cuối: web hiện cho tester trước, lý do kỹ thuật thu gọn bên dưới.
    decision = next((r.get("decision") for r in reversed(job.data.get("rounds") or []) if r.get("decision")), None) or {}
    for key in ("plain", "plainError", "plainCause", "plainFix"):
        if decision.get(key):
            report[key] = decision[key]
    # Ca sửa được: kèm "đã sửa gì / vì sao sửa vậy" của bản sửa đạt (vòng cuối). Ca trượt thì không: bản sửa đó không được dùng.
    fix = ((job.data.get("rounds") or [{}])[-1].get("fix") or {}) if outcome == "fixed" else {}
    if fix.get("plain"):
        report["fixPlain"] = fix["plain"]
    if fix.get("plainWhy"):
        report["fixWhy"] = fix["plainWhy"]
    job.update(stage="report", status="done", outcome=outcome, report=report)
    job.log(f"Kết luận: {report['headline']}.")


def close_handoff(job: Job, by: str, note: str) -> None:
    """Dev không nhận sửa ca tester đã gửi: kết thúc ngay (ca đang nhả luồng, khu làm việc + backend thử đã trả về như cũ lúc
    gửi dev nên không có gì phải hoàn tác). Ghi như một lần không đồng ý kế hoạch."""
    at = now()
    with job.lock:
        handoff = job.data["handoff"]
        handoff["claim"] = {"decision": REJECT, "note": note, "by": by, "at": at}
        round_ = next((r for r in job.data["rounds"] if r.get("n") == handoff.get("round")), None)
        if round_ is not None:
            round_.setdefault("planReviews", []).append(
                {"decision": REJECT, "note": note, "by": by, "at": at, "revision": handoff.get("revision") or 1, "claim": True})
    job.log("Không nhận sửa, đóng ca" + (f" · {note}" if note else ""), who=by or "Dev")
    finish_job(job, "not_approved", f"Dev {by} không nhận sửa theo kế hoạch" + (f": {note}" if note else ".") + " Chưa sửa dòng code nào.")


def revert_fix(job: Job) -> None:
    """Người dùng không giữ bản sửa đã đạt. File bị sửa tiếp sau đó thì giữ nguyên và báo lại."""
    guard = codeguard.Guard(job.dir, troly=(job.data.get("settings") or {}).get("target") == "troly")
    with job.lock:
        fix = job.data["fix"]
        fix["reverting"] = True
    job.save()
    if USE_WORKSPACE and workspace.owner() != job.data["id"]:
        # Khu làm việc đã đặt lại cho ca sau: code của ca này không còn trên máy (vẫn có trên nhánh GitHub + fix.patch).
        with job.lock:
            fix.update(reverting=False, reverted=True, revertedFiles=[], keptFiles=[], superseded=True)
        job.log("Khu làm việc đã chuyển sang ca khác nên không còn gì để hoàn tác trên máy.")
        job.save()
        return
    reverted, skipped = guard.revert(fix["files"])
    deployed = None
    if any(path.startswith(f"{codeguard.BE_DIR}/app/") for path in reverted):
        job.log("Build lại backend sau khi hoàn tác…")
        deployed = verify.deploy(threading.Event())
    if any(path.startswith(f"{codeguard.EXT_DIR}/") for path in reverted):
        browser.reload_if_open(job.log)
    with job.lock:
        fix.update(reverting=False, reverted=True, revertedFiles=reverted, keptFiles=skipped, revertDeploy=deployed)
    job.log(f"Đã hoàn tác {len(reverted)} file" + (f", giữ nguyên {len(skipped)} file đã bị sửa tiếp" if skipped else "") + ".")
    job.save()


def recover_interrupted(job: Job) -> None:
    """Dịch vụ bị tắt khi job đang chạy: hoàn tác phần sửa dở từ ảnh chụp, rồi build lại nếu stack đã nhận bản đó."""
    guard = codeguard.Guard(job.dir, troly=(job.data.get("settings") or {}).get("target") == "troly")
    touched = job.data.get("touched") or []
    if guard.taken and touched:
        changes, _ = guard.changes(touched)
        guard.restore(changes)
        job.log(f"Khởi động lại: đã hoàn tác {len(changes)} file sửa dở.", level="warn")
    if job.data.get("stackDirty"):
        job.log("Khởi động lại: build lại backend về code trước khi sửa…", level="warn")
        verify.deploy(threading.Event())
    guard.discard_snapshot()
    job.update(status="failed", error="Dịch vụ agent bị tắt giữa chừng.", touched=[], stackDirty=False, approval=None,
               planApproval=None, hold=None, pauseRequest=None)


# ---- chạy một việc của ca trong tiến trình con ---------------------------------------------------------------------------
# Chạy nhiều ca cùng lúc (06/12/2026): server.Service mở mỗi ca một tiến trình `python orchestrator.py <mã ca> <việc>` với
# AUTOTEST_SLOT = luồng của ca, nên config trỏ đúng khu làm việc + backend thử của luồng đó. Khi tiến trình con chạy, chỉ nó
# ghi job.json; server gửi lệnh xuống qua runs/<ca>/control/: `stop` (dừng) và `verdict.json` (quyết định duyệt kế hoạch /
# bản sửa). Tiến trình con ghi `worker.json` (pid) để server khởi động lại còn nhận lại ca đang chạy.

def control_dir(job_dir: Path) -> Path:
    return job_dir / "control"


def deliver_verdict(job: Job, verdict: dict) -> bool:
    """Giao quyết định duyệt cho ca, CHỈ khi khớp khung đang chờ (kế hoạch / bản sửa, đúng vòng, đúng bản kế hoạch). Quyết
    định cũ còn sót (bấm hai lần, trang cũ) thì bỏ: không bao giờ được duyệt nhầm khung sau."""
    kind = verdict.get("kind")
    with job.lock:
        if job.decided.is_set() or verdict.get("decision") not in (PLAN_VERDICTS if kind == "plan" else VERDICTS):
            return False
        pending = job.data.get("planApproval" if kind == "plan" else "approval")
        if not pending or pending.get("round") != verdict.get("round"):
            return False
        if kind == "plan" and pending.get("revision") != verdict.get("revision"):
            return False
        # Cùng một vòng có hai khung duyệt nối nhau trên cổng thật (bản sửa rồi kết quả chạy kiểm): không được nhận nhầm khung.
        if kind != "plan" and verdict.get("approvalKind") and pending.get("kind") != verdict.get("approvalKind"):
            return False
        job.verdict = {"decision": verdict["decision"], "note": str(verdict.get("note") or ""), "by": str(verdict.get("by") or "")}
        job.decided.set()
    return True


def request_pause(job: Job, payload: dict) -> bool:
    """Bấm Tạm dừng: ghi nhận, ca dừng ở chỗ an toàn kế tiếp (Orchestrator._pause_point). Bước đang chạy chạy cho xong."""
    with job.lock:
        if job.data.get("hold") or job.pause_requested.is_set():
            return False
        job.pause_requested.set()
        job.data["pauseRequest"] = {"by": str(payload.get("by") or ""), "at": payload.get("at") or now()}
    job.log("Bấm Tạm dừng: ca dừng lại khi xong bước đang chạy (agent, build hay lần chạy lại đang dở vẫn chạy cho xong).",
            who=str(payload.get("by") or "") or None)
    return True


def deliver_resume(job: Job, payload: dict) -> bool:
    """Bấm Chạy lại / Tiếp tục / nút khác của lần giữ ca: CHỈ nhận khi đúng lần giữ đang chờ (holdId) và đúng lựa chọn của nó; bấm
    trên trang cũ thì bỏ. Không holdId + "continue" khi ca chưa kịp dừng = huỷ lệnh tạm dừng."""
    action = payload.get("action")
    by = str(payload.get("by") or "")
    with job.lock:
        hold = job.data.get("hold")
        if hold:
            if job.resumed.is_set() or payload.get("holdId") != hold.get("id") \
                    or action not in {o.get("action") for o in hold.get("options") or []}:
                return False
            job.resume_with = {"action": action, "by": by}
            job.resumed.set()
            return True
        if payload.get("holdId") or action != GO_ON or not job.pause_requested.is_set():
            return False
        job.pause_requested.clear()
        job.data["pauseRequest"] = None
    job.log("Huỷ tạm dừng, ca chạy tiếp bình thường.", who=by or None)
    return True


def _take(path: Path) -> dict | None:
    """Đọc rồi xoá một lệnh server gửi xuống. None: chưa có lệnh, hoặc server đang thay file (lần sau đọc bản mới)."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    try:
        path.unlink()
    except OSError:
        return None
    return payload if isinstance(payload, dict) else {}


def watch_control(job: Job, done: threading.Event, interval: float = 0.5) -> None:
    """Luồng phụ của tiến trình con: đọc lệnh server gửi xuống thư mục control/ của ca."""
    folder = control_dir(job.dir)
    while not done.wait(interval):
        if not job.cancel.is_set() and (folder / "stop").exists():
            job.cancel.set()
            job.log("Đang dừng và hoàn tác…")
        pause = _take(folder / "pause")
        if pause is not None:
            request_pause(job, pause)
        resume = _take(folder / "resume.json")
        if resume is not None and not deliver_resume(job, resume):
            job.log("Bỏ một lần bấm Chạy lại / Tiếp tục không còn khớp lần giữ ca đang chờ (bấm trên trang cũ hoặc bấm hai lần).",
                    level="warn")
        # Cổng thật: người dùng bấm "đã đăng nhập / đã tới tờ khai" trên web (server.job_ready).
        if _take(folder / "ready.json") is not None and job.data.get("human"):
            job.ready.set()
        verdict = _take(folder / "verdict.json")
        if verdict is not None and not deliver_verdict(job, verdict):
            job.log("Bỏ một quyết định duyệt không khớp khung đang chờ (bấm trên trang cũ hoặc bấm hai lần).", level="warn")


def child_main(argv: list[str]) -> int:
    """python orchestrator.py <mã ca> run|resume|revert|recover — một việc của một ca ở luồng AUTOTEST_SLOT (resume = chạy tiếp
    ca dev vừa nhận feedback). Mật khẩu tài khoản chạy lại đi qua stdin (một dòng JSON), không bao giờ ghi đĩa."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(argv) != 3 or argv[2] not in ("run", "resume", "revert", "recover"):
        print("Dùng: python orchestrator.py <mã ca> run|resume|revert|recover")
        return 2
    job_id, task = argv[1], argv[2]
    line = sys.stdin.readline()
    credentials = json.loads(line) if line.strip() else {}
    job = Job(json.loads((RUNS / job_id / "job.json").read_text(encoding="utf-8")))
    folder = control_dir(job.dir)
    folder.mkdir(parents=True, exist_ok=True)
    marker = folder / "worker.json"
    marker.write_text(json.dumps({"pid": os.getpid(), "slot": SLOT, "task": task, "startedAt": now()}), encoding="utf-8")
    done = threading.Event()
    threading.Thread(target=watch_control, args=(job, done), daemon=True, name="control").start()
    try:
        if task in ("run", "resume"):
            if job.data["status"] == "queued":  # đã dừng lúc còn xếp hàng thì thôi
                Orchestrator(job, credentials).run(resume=task == "resume")
        elif task == "revert":
            revert_fix(job)
        else:
            recover_interrupted(job)
    except Exception as reason:  # noqa: BLE001 — ghi lỗi vào ca để web thấy, server lo phần khôi phục
        job.log(f"{type(reason).__name__}: {reason}", level="error")
        if task == "revert":
            with job.lock:
                (job.data.get("fix") or {})["reverting"] = False
    finally:
        done.set()
        job.save()
        marker.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(child_main(sys.argv))
