"""Kịch bản đầu-cuối của máy trạng thái với agent/backend giả. Cái được kiểm là luồng và các chốt chặn."""
import importlib
import json
import sys
import threading
import time as time_module
from pathlib import Path

import pytest

import claude_runner
import codeguard
import evidence
import orchestrator
import replay
import roles
import scoring
import verify
from claude_runner import AgentError, AgentResult
from orchestrator import Job, Orchestrator

GOOD = {"status": "ok", "response": {"fields": [{"name": "hoTen", "value": "A"}, {"name": "gioiTinh", "value": "Nam"}]}}
BAD = {"status": "ok", "response": {"fields": [{"name": "hoTen", "value": "A"}, {"name": "gioiTinh", "value": ""}]}}
CHECK = {"field": "gioiTinh", "op": "equals", "expected": "Nam", "why": "giấy ghi Nam"}
PLAN = {"summary": "s", "files": ["app/a.py"], "steps": ["x"], "test": "tests/unit/test_a.py"}


def opinion(cause, confidence=90):
    return {"cause": cause, "confidence": confidence, "summary": "s", "evidence": ["e"], "proposal": "p"}


class World:
    """Backend + agent giả. Mỗi kịch bản khai quyết định trọng tài và hành vi agent sửa."""

    def __init__(self, be: Path):
        self.be = be
        self.opinions = {"ocr": opinion("mapper"), "mapper": opinion("mapper"), "form": opinion("mapper")}
        self.decisions = [{"decision": "fix_code", "cause": "mapper", "reason": "r", "plan": PLAN, "acceptance": [CHECK]}]
        self.pre_runs = [BAD] * 5
        self.after_runs = [[GOOD] * 5]
        self.fix_edits = [lambda: self.edit("x = 2\n")]
        self.pipeline_results = []
        self.full_results = []
        self.calls = []
        self.deploys = 0
        self.deploy_ok = True
        self.on_fixer = None
        self.cost = 0.01
        self.extension_results = []
        self.edit_extension = None
        self.edit_kwargs = {}
        self.fixer_prompts = []
        self.replay_numbers = []  # (phase, numbers) mỗi lần gọi replay: None = chạy đủ, list = chỉ chạy lại các lần đó

    def edit(self, text, rel="app/a.py"):
        (self.be / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.be / rel).write_text(text, encoding="utf-8")
        return rel

    def edit_ext(self, text):
        (self.be.parent / "auto-fill-hcc-extension/content/fill.js").write_text(text, encoding="utf-8")
        return "../auto-fill-hcc-extension/content/fill.js"

    def code(self):
        return (self.be / "app/a.py").read_text(encoding="utf-8")

    def ext_code(self):
        return (self.be.parent / "auto-fill-hcc-extension/content/fill.js").read_text(encoding="utf-8")

    def run_agent(self, *, system, prompt, schema, can_edit=False, touched=None, cancel=None, resume=None, edit_extension=False, **rest):
        if can_edit:
            self.edit_extension = edit_extension
            self.edit_kwargs = {"edit_extension": edit_extension, **rest}
            self.fixer_prompts.append(prompt)
            self.calls.append("fixer" if not resume else "fixer-resume")
            if self.on_fixer:
                self.on_fixer()
            edit = self.fix_edits.pop(0) if self.fix_edits else None
            if edit:
                touched.append(str((self.be / edit()).resolve()))
            output = {"summary": "đã sửa", "changedFiles": ["app/a.py"], "testFiles": ["auto-fill-hcc-backend/tests/test_a.py"]}
        elif schema is roles.DECISION_SCHEMA:
            self.calls.append("arbiter")
            output = self.decisions.pop(0) if len(self.decisions) > 1 else self.decisions[0]
        elif schema is roles.REVIEW_SCHEMA:
            self.calls.append("review")
            output = {**opinion("mapper"), "stance": "agree", "rebuttal": "r"}
        else:
            role = next(r for r, spec in roles.ANALYSTS.items() if spec["task"] in system)
            self.calls.append(f"analyst:{role}")
            output = self.opinions[role]
            if isinstance(output, Exception):
                raise output
        return AgentResult(output=output, session_id="sess", cost=self.cost, turns=1)

    def replay(self, case, count, phase, job_dir, credentials, cancel, on_run, numbers=None, gate=None):
        assert credentials["password"] == "mat-khau"
        self.calls.append(f"replay:{phase}")
        self.replay_numbers.append((phase, numbers))
        source = self.pre_runs if phase == "reproduce" else (self.after_runs.pop(0) if len(self.after_runs) > 1 else self.after_runs[0])
        runs = [{"n": i + 1, "ocrFresh": True, **r} for i, r in enumerate(source[:count]) if not numbers or i + 1 in numbers]
        for run in runs:
            on_run(run)
        folder = job_dir / "replay" / phase
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "runs.json").write_text(json.dumps(runs), encoding="utf-8")
        return runs

    def pipeline_tests(self, files, cancel):
        self.calls.append("pipeline-tests")
        return self.pipeline_results.pop(0) if self.pipeline_results else {"ok": True, "files": files, "summary": "1 passed", "output": ""}

    def extension_tests(self, cancel, root=None):
        self.calls.append("extension-tests")
        return self.extension_results.pop(0) if self.extension_results else {"total": 10, "failed": []}

    def full_tests(self, cancel):
        self.calls.append("full-tests")
        return self.full_results.pop(0) if self.full_results else {"bad": [], "failed": 0, "passed": 10, "skipped": 0, "errors": 0}

    def deploy(self, cancel):
        self.deploys += 1
        self.calls.append("deploy")
        return {"ok": self.deploy_ok, "ps": "app Up", "health": '{"ok":true}', "step": None if self.deploy_ok else "build", "output": ""}


@pytest.fixture
def world(tmp_path, monkeypatch):
    be = tmp_path / "repo/auto-fill-hcc-backend"
    (be / "app").mkdir(parents=True)
    (be / "tests").mkdir()
    (be / "app/a.py").write_text("x = 1\n", encoding="utf-8")
    (be / "tests/test_a.py").write_text("def test(): pass\n", encoding="utf-8")
    ext = be.parent / "auto-fill-hcc-extension/content"
    ext.mkdir(parents=True)
    (ext / "fill.js").write_text("const a = 1;\n", encoding="utf-8")
    runs = tmp_path / "runs"
    monkeypatch.setattr(codeguard, "REPO", be.parent)
    monkeypatch.setattr(orchestrator, "RUNS", runs)
    monkeypatch.setattr(orchestrator, "CASES", runs)  # chứng cứ giả không được rơi vào runs/ thật
    monkeypatch.setattr(orchestrator, "REGRESSION_CASES", tmp_path / "regression")
    # Giữ ca hết giờ ngay: kịch bản không ai bấm Chạy lại thì ca đi như trước khi có nút. Kịch bản bấm nút tự đặt lại.
    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 0)
    monkeypatch.setattr(verify, "regression_baseline", lambda cancel: {"results": {}, "total": 0})
    monkeypatch.setattr(verify, "regression_cases", lambda: [])

    def no_regression(self, round_, changes):
        raise orchestrator.regression_case.Skip("test: không dựng ca hồi quy")

    monkeypatch.setattr(Orchestrator, "_build_regression", no_regression)
    world = World(be)
    monkeypatch.setattr(claude_runner, "run_agent", world.run_agent)
    monkeypatch.setattr(replay, "replay", world.replay)
    monkeypatch.setattr(verify, "pipeline_tests", world.pipeline_tests)
    monkeypatch.setattr(verify, "full_tests", world.full_tests)
    monkeypatch.setattr(verify, "baseline", lambda cancel: {"bad": [], "failed": 0, "passed": 10, "skipped": 0, "errors": 0})
    monkeypatch.setattr(verify, "deploy", world.deploy)
    monkeypatch.setattr(verify, "extension_tests", world.extension_tests)
    monkeypatch.setattr(verify, "extension_baseline", lambda cancel, root=None: {"total": 10, "failed": []})
    monkeypatch.setattr(verify, "find_test_files", lambda pipeline, extra: ["tests/test_a.py"])
    monkeypatch.setattr(evidence, "collect", lambda request_id, case_dir: (case_dir.mkdir(parents=True, exist_ok=True), {
        "requestId": request_id, "procedure": "thu-tuc", "label": "Thủ tục", "pipeline": "thu_tuc",
        "account": {"username": "u"}, "caseDir": "runs/x/case", "options": {},
        "storedFiles": [{"name": "a.jpg"}],
        "fields": [{"name": "hoTen", "value": "A"}, {"name": "gioiTinh", "value": ""}],
    })[1])
    return world


REVIEWER = {"verdicts": [], "seen": [], "plans": [], "plans_seen": [], "results": []}


@pytest.fixture(autouse=True)
def reviewer():
    """Người duyệt giả: thấy khung duyệt thì bấm theo REVIEWER["verdicts"], hết danh sách thì đồng ý."""
    REVIEWER["verdicts"] = []
    REVIEWER["seen"] = []
    REVIEWER["plans"] = []  # câu trả lời ở khung duyệt kế hoạch, hết danh sách thì đồng ý
    REVIEWER["plans_seen"] = []
    # Khung xem kết quả chạy kiểm trên cổng thật: hết danh sách thì kết luận như máy chấm cũ (đạt hết, không hồi quy = đạt).
    REVIEWER["results"] = []
    return REVIEWER


def answer_approvals(job):
    def loop():
        answered = None
        deadline = time_module.monotonic() + 30
        planned = None
        while job.data["status"] not in ("done", "failed", "stopped", "handoff") and time_module.monotonic() < deadline:
            plan = job.data.get("planApproval")
            if plan and (plan["round"], plan["revision"]) != planned and not job.decided.is_set():
                planned = (plan["round"], plan["revision"])
                REVIEWER["plans_seen"].append(dict(plan))
                verdict = REVIEWER["plans"].pop(0) if REVIEWER["plans"] else {"decision": "approve", "note": ""}
                if verdict is not None:
                    with job.lock:
                        job.verdict = {"by": "nguoi-duyet", **verdict}
                        job.decided.set()
            pending = job.data.get("approval")
            # Cùng một vòng trên cổng thật có hai khung nối nhau (duyệt bản sửa, xem kết quả) → nhận theo cặp vòng + loại.
            if pending and (pending["round"], pending.get("kind")) != answered and not job.decided.is_set():
                answered = (pending["round"], pending.get("kind"))
                REVIEWER["seen"].append(dict(pending))
                if pending.get("kind") == "result":
                    hint = pending.get("hint") or {}
                    auto = ({"decision": "approve", "note": ""} if hint.get("allPass") and not hint.get("regressions")
                            else {"decision": "retry", "note": "trên cổng vẫn sai"})
                    verdict = REVIEWER["results"].pop(0) if REVIEWER["results"] else auto
                else:
                    verdict = REVIEWER["verdicts"].pop(0) if REVIEWER["verdicts"] else {"decision": "approve", "note": ""}
                if callable(verdict):
                    verdict = verdict(job)
                if verdict is None:  # không bấm gì: để hết giờ hoặc để kịch bản tự bấm Dừng
                    continue
                with job.lock:
                    job.verdict = {"by": "nguoi-duyet", **verdict}
                    job.decided.set()
            time_module.sleep(0.01)

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    return thread


def start(reproduce=True, rounds=3, runs=5):
    job = Job.create(
        request_id="req_test", description="ô giới tính bị trống", created_by="t",
        settings={"runs": runs, "maxRounds": rounds, "reproduce": reproduce, "replayAccount": "u"},
        preview={"label": "Thủ tục"}, warnings=[],
    )
    answer_approvals(job)
    return job, Orchestrator(job, {"username": "u", "password": "mat-khau"})


def test_ca_hoi_dong_ket_luan_ocr_thi_bo_qua_khong_sua(world):
    world.opinions = {r: opinion("ocr") for r in world.opinions}
    world.decisions = [{"decision": "skip_ocr", "cause": "ocr", "reason": "giấy ghi Nam, OCR ra Năm"}]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "skipped_ocr" and job.data["status"] == "done"
    assert job.data["rounds"][0]["debate"]["skipped"] is True
    assert "review" not in world.calls and "fixer" not in world.calls
    assert world.deploys == 0 and world.code() == "x = 1\n"


def test_loi_mapper_hop_sua_kiem_thu_dat(world):
    job, orch = start()
    orch.run()
    data = job.data
    assert data["outcome"] == "fixed", data["error"]
    # Cả hội đồng cùng "mapper" 90%: bỏ vòng phản biện, thẳng tới trọng tài.
    assert "review" not in world.calls and data["rounds"][0]["debate"]["consensus"] is True
    order = ["fixer", "pipeline-tests", "full-tests", "deploy", "replay:round1"]
    assert [c for c in world.calls if c in order] == order
    assert world.code() == "x = 2\n"
    assert data["fix"]["files"][0]["path"] == "auto-fill-hcc-backend/app/a.py" and "+x = 2" in data["fix"]["patch"]
    assert data["rounds"][0]["retest"]["evaluation"]["allPass"]
    assert not (job.dir / "snapshot").exists()


def test_ban_sua_qua_test_phai_cho_duyet_roi_moi_build(world, reviewer):
    def look(job):
        world.calls.append("approval")
        assert world.code() == "x = 2\n" and world.deploys == 0
        assert job.data["stage"] == "approve" and job.data["status"] == "running"
        return {"decision": "approve", "note": ""}

    reviewer["verdicts"] = [look]
    job, orch = start()
    orch.run()
    order = ["fixer", "pipeline-tests", "full-tests", "approval", "deploy", "replay:round1"]
    assert [c for c in world.calls if c in order] == order
    assert job.data["outcome"] == "fixed" and job.data["approval"] is None
    assert reviewer["seen"][0]["files"] == ["auto-fill-hcc-backend/app/a.py"] and reviewer["seen"][0]["canRetry"] is True
    assert job.data["rounds"][0]["approval"]["decision"] == "approve" and job.data["rounds"][0]["approval"]["by"] == "nguoi-duyet"


def test_khong_dong_y_lam_lai_thi_hoi_dong_doc_gop_y(world, reviewer, monkeypatch):
    seen = []
    real = world.run_agent

    def spy(**kwargs):
        seen.append(kwargs["prompt"])
        return real(**kwargs)

    monkeypatch.setattr(claude_runner, "run_agent", spy)
    reviewer["verdicts"] = [{"decision": "retry", "note": "Đừng sửa mapper chung, khoanh theo riêng thủ tục này"}]
    world.fix_edits = [lambda: world.edit("x = 2\n"), lambda: world.edit("x = 3\n")]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed" and world.code() == "x = 3\n"
    # Vòng 1 không được duyệt nên không build lần nào; chỉ build bản của vòng 2.
    assert world.deploys == 1 and "replay:round1" not in world.calls and "replay:round2" in world.calls
    first = job.data["rounds"][0]
    assert first["result"]["ok"] is False and "Người duyệt không đồng ý" in first["result"]["reason"]
    later = [p for p in seen if "<reviewer_note" in p]
    assert later and "khoanh theo riêng thủ tục này" in later[0]


def test_khong_dong_y_dung_thi_hoan_tac_khong_build(world, reviewer):
    reviewer["verdicts"] = [{"decision": "reject", "note": "sai hướng"}]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "not_approved" and job.data["status"] == "done"
    assert "sai hướng" in job.data["report"]["reason"]
    assert world.code() == "x = 1\n" and world.deploys == 0 and job.data["fix"] is None
    assert len(job.data["rounds"]) == 1 and "replay:round1" not in world.calls


def test_vong_cuoi_khong_cho_lam_lai(world, reviewer):
    job, orch = start(rounds=1)
    orch.run()
    assert reviewer["seen"][0]["canRetry"] is False


def test_het_gio_khong_ai_duyet_thi_hoan_tac_va_ket_thuc(world, reviewer, monkeypatch):
    monkeypatch.setattr(orchestrator, "APPROVAL_TIMEOUT_S", 0)
    reviewer["verdicts"] = [lambda job: None]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "not_approved" and "không có ai duyệt" in job.data["report"]["reason"]
    assert world.code() == "x = 1\n" and world.deploys == 0 and job.data["approval"] is None
    assert job.data["rounds"][0]["approval"]["timeout"] is True


def test_dung_khi_dang_cho_duyet_thi_hoan_tac(world, reviewer):
    reviewer["verdicts"] = [lambda job: job.cancel.set()]
    job, orch = start()
    orch.run()
    assert job.data["status"] == "stopped" and job.data["approval"] is None
    assert world.code() == "x = 1\n" and world.deploys == 0


def test_sua_tay_luc_cho_duyet_thi_build_theo_noi_dung_tren_dia(world, reviewer):
    def tweak(job):
        world.edit("x = 5\n")
        return {"decision": "approve", "note": ""}

    reviewer["verdicts"] = [tweak]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed" and world.code() == "x = 5\n"
    fix = job.data["rounds"][0]["fix"]
    assert "+x = 5" in fix["patch"] and "+x = 2" in fix["approvedPatch"] and "+x = 5" in job.data["fix"]["patch"]
    assert any("đã đổi sau lúc duyệt" in w for w in job.data["warnings"])


def test_api_duyet_chan_bam_nham(world, monkeypatch, tmp_path):
    import config
    from fastapi.testclient import TestClient

    # server.py dựng Service ngay lúc import và đọc runs/: trỏ sang thư mục tạm kẻo khôi phục nhầm job thật.
    monkeypatch.setattr(config, "RUNS", tmp_path / "server-runs")
    sys.modules.pop("server", None)
    try:
        server = importlib.import_module("server")
        server.app.dependency_overrides[server.require_operator] = lambda: {"username": "duyet-vien", "role": "super_admin"}
        client = TestClient(server.app)
        job = Job.create(request_id="req_test", description="ô trống", created_by="t", settings={"maxRounds": 3}, preview={}, warnings=[])
        server.service.jobs[job.data["id"]] = job
        url = f"/agent-api/jobs/{job.data['id']}/approval"
        assert client.post(url, json={"round": 1, "decision": "approve"}).status_code == 409  # không chờ duyệt gì
        job.update(approval={"round": 2, "since": "t", "files": [], "canRetry": False, "timeoutMin": 60})
        assert client.post(url, json={"round": 1, "decision": "approve"}).status_code == 409  # bấm trên trang của vòng trước
        assert client.post(url, json={"round": 2, "decision": "retry", "note": "x"}).status_code == 400  # vòng cuối
        assert client.post(url, json={"round": 2, "decision": "lam-bua"}).status_code == 422
        job.data["approval"]["canRetry"] = True
        assert client.post(url, json={"round": 2, "decision": "retry", "note": "   "}).status_code == 400  # làm lại phải có góp ý
        assert not job.decided.is_set()
        response = client.post(url, json={"round": 2, "decision": "retry", "note": " khoanh lại theo thủ tục "})
        assert response.status_code == 200 and job.decided.is_set()
        assert job.verdict == {"decision": "retry", "note": "khoanh lại theo thủ tục", "by": "duyet-vien"}
        assert client.post(url, json={"round": 2, "decision": "approve"}).status_code == 409  # đã bấm rồi
    finally:
        sys.modules.pop("server", None)


_REGISTRY = '''PROCEDURES: list[dict] = [
    {
        "key": "chi-co-dien",
    },
    {
        "key": "chi-co-dinh-kem",
    },
    {
        "key": "goc-lao-cai",
    },
]
_PIPELINE = {
    "chi-co-dien": a_process,
}
_ATTACH_PIPELINE = {
    "chi-co-dinh-kem": b_attach,
}
'''


def test_thu_tuc_co_tren_ban_production(monkeypatch, tmp_path):
    (tmp_path / "app/procedures").mkdir(parents=True)
    (tmp_path / "app/procedures/registry.py").write_text(_REGISTRY, encoding="utf-8")
    monkeypatch.setattr(evidence, "_code", lambda: tmp_path)
    assert evidence.procedure_known("chi-co-dien") is True
    assert evidence.procedure_known("chi-co-dien", "attach") is False  # có thủ tục nhưng không có pipeline đính kèm
    assert evidence.procedure_known("chi-co-dinh-kem") is False
    assert evidence.procedure_known("chi-co-dinh-kem", "attach") is True
    assert evidence.procedure_known("chua-len-production") is False  # backend trả UNKNOWN_PROCEDURE
    assert evidence.procedure_known("goc-lao-cai-test") is None  # mục "-test" registry sinh lúc chạy: không kết luận
    monkeypatch.setattr(evidence, "_code", lambda: tmp_path / "khong-co")
    assert evidence.procedure_known("chi-co-dien") is None


def test_api_kiem_tra_truoc_khi_tao_ca_va_etag(world, monkeypatch, tmp_path):
    import config
    from fastapi.testclient import TestClient

    monkeypatch.setattr(config, "RUNS", tmp_path / "server-runs")
    sys.modules.pop("server", None)
    try:
        server = importlib.import_module("server")
        server.app.dependency_overrides[server.require_operator] = lambda: {"username": "xem", "role": "super_admin"}
        client = TestClient(server.app)
        preview = {"requestId": "req_test", "procedure": "chua-len-production", "kind": "autofill", "files": [{"name": "a"}],
                   "missingFiles": [], "account": {}}
        monkeypatch.setattr(server.evidence, "lookup", lambda request_id: dict(preview))
        monkeypatch.setattr(server.evidence, "procedure_known", lambda procedure, kind: procedure != "chua-len-production")
        monkeypatch.setattr(server.claude_runner, "available", lambda: "claude")
        monkeypatch.setattr(server, "docker_ready", lambda: (False, "Cannot connect to the Docker daemon"))
        monkeypatch.setattr(server.verify, "healthz", lambda backend=None: (True, "ok"))

        body = client.get("/agent-api/preflight", params={"requestId": "req_test"}).json()
        status = {c["key"]: c["status"] for c in body["checks"]}
        assert not body["ok"] and status["procedure"] == "bad" and status["docker"] == "bad"
        assert status["files"] == status["backend"] == status["claude"] == status["slots"] == "ok"
        # Tạo ca chạy lại đúng các mục này: chặn trước khi dựng tài khoản chạy lại.
        monkeypatch.setattr(server.service, "shadow_credentials", lambda *a: pytest.fail("không được dựng tài khoản"))
        response = client.post("/agent-api/jobs", json={"requestId": "req_test", "description": "ô giới tính trống"})
        assert response.status_code == 400
        assert "UNKNOWN_PROCEDURE" in response.json()["detail"] and "Docker" in response.json()["detail"]

        preview["procedure"] = "co-tren-production"
        monkeypatch.setattr(server, "docker_ready", lambda: (True, "29.1"))
        monkeypatch.setattr(server.verify, "healthz", lambda backend=None: (False, "ConnectError"))
        body = client.get("/agent-api/preflight", params={"requestId": "req_test"}).json()
        assert not body["ok"] and [c["key"] for c in body["checks"] if c["status"] == "bad"] == ["backend"]
        monkeypatch.setattr(server.verify, "healthz", lambda backend=None: (True, "ok"))
        assert client.get("/agent-api/preflight", params={"requestId": "req_test"}).json()["ok"]
        assert client.get("/agent-api/preflight").json()["ok"]  # chưa nhập req: chỉ kiểm máy
        # Ô trò chuyện hỏi tình trạng hệ thống: đo backend trợ lý nhân dân, OCR, LLM theo .env backend (không đo máy autotest).
        calls = []
        monkeypatch.setattr(server, "backend_env", lambda: {
            "OCR_TIENGNOI_BASE_URL": "http://ocr.test", "OCR_TIENGNOI_API_KEY": "k", "LLM_BASE_URL": "http://llm.test/v1",
            "LLM_LB_BASE_URL": "http://llm.test/v1/", "LLM_MODEL": "m", "LLM_API_KEY": "k2"})
        monkeypatch.setattr(server, "_check_backend", lambda url: calls.append(("be", url)) or "phiên bản dev")
        monkeypatch.setattr(server, "_probe_image", lambda: b"png")
        monkeypatch.setattr(server, "_check_ocr", lambda url, key, image: calls.append(("ocr", url, key)) or "")
        monkeypatch.setattr(server, "_check_llm", lambda url, model, key: calls.append(("llm", url, model, key)) or model)
        status_body = client.get("/agent-api/server-status").json()
        groups = [(s["group"], s["name"]) for s in status_body["services"]]
        assert groups == [("backend", "Backend trợ lý nhân dân"), ("ocr", "OCR máy chính"), ("llm", "LLM cân bằng tải")]
        assert status_body["ok"] and status_body["slow"] == [] and status_body["missing"] == []
        assert ("ocr", "http://ocr.test", "k") in calls and ("llm", "http://llm.test/v1/", "m", "k2") in calls
        monkeypatch.setattr(server, "_check_ocr", lambda url, key, image: (_ for _ in ()).throw(RuntimeError("HTTP 503")))
        monkeypatch.setattr(server, "_SLOW_MS", {"backend": -1, "ocr": 15000, "llm": 10000})
        status_body = client.get("/agent-api/server-status").json()
        assert not status_body["ok"] and "HTTP 503" in status_body["services"][1]["detail"]
        assert status_body["slow"][0].startswith("Backend trợ lý nhân dân")
        monkeypatch.setattr(server, "backend_env", lambda: {})
        assert client.get("/agent-api/server-status").json()["missing"] == ["OCR", "LLM"]
        preview["procedure"] = ""  # req không ghi thủ tục: không đối chiếu, không chặn
        body = client.get("/agent-api/preflight", params={"requestId": "req_test"}).json()
        assert body["ok"] and "procedure" not in {c["key"] for c in body["checks"]}
        preview["procedure"] = "co-tren-production"
        monkeypatch.setattr(server, "_lookup", lambda request_id: (_ for _ in ()).throw(server.HTTPException(404, "Không thấy req_x")))
        body = client.get("/agent-api/preflight", params={"requestId": "req_x"}).json()
        assert body["checks"][0] == {"key": "request", "label": "Mã req", "status": "bad", "detail": "Không thấy req_x"}

        job = Job.create(request_id="req_test", description="ô trống", created_by="t", settings={}, preview={}, warnings=[])
        server.service.jobs[job.data["id"]] = job
        url = f"/agent-api/jobs/{job.data['id']}"
        first = client.get(url)
        tag = first.headers["etag"]
        assert first.status_code == 200 and first.json()["id"] == job.data["id"]
        same = client.get(url, headers={"If-None-Match": f"W/{tag}"})  # nginx gzip đổi ETag thành dạng yếu
        assert same.status_code == 304 and not same.content
        job.log("bước mới")
        changed = client.get(url, headers={"If-None-Match": tag})
        assert changed.status_code == 200 and changed.headers["etag"] != tag
        listing = client.get("/agent-api/jobs")
        assert client.get("/agent-api/jobs", headers={"If-None-Match": listing.headers["etag"]}).status_code == 304

        job.update(status="running", planApproval={"round": 1, "revision": 1, "since": "2026-12-09T08:00:00+00:00", "timeoutMin": 60})
        waiting = client.get("/agent-api/me").json()["waiting"]
        assert waiting[0]["kind"] == "plan" and waiting[0]["deadline"] == "2026-12-09T09:00:00+00:00"
    finally:
        sys.modules.pop("server", None)


def test_moc_buoc_tach_gio_xep_hang_khoi_buoc_dau(world):
    job = Job.create(request_id="req_test", description="ô trống", created_by="t", settings={}, preview={}, warnings=[])
    assert not job.data.get("stageLog")  # đang xếp hàng: chưa tính giờ bước nào
    job.update(status="running")
    job.update(stage="collect")  # cùng bước: không thêm mốc
    job.update(stage="reproduce")
    job.update(status="running", stage="reproduce")
    assert [e["stage"] for e in job.data["stageLog"]] == ["collect", "reproduce"]


def test_api_uoc_tinh_buoc_va_ca_cho_nguoi(world, monkeypatch, tmp_path):
    import config
    from fastapi.testclient import TestClient

    monkeypatch.setattr(config, "RUNS", tmp_path / "server-runs")
    sys.modules.pop("server", None)
    try:
        server = importlib.import_module("server")
        server.app.dependency_overrides[server.require_operator] = lambda: {"username": "xem", "role": "super_admin"}
        client = TestClient(server.app)
        for minutes in (2, 4, 9):  # 3 ca cũ: chạy lại mất 2, 4, 9 phút → trung vị 4 phút; bước duyệt không tính
            old = Job.create(request_id="req_cu", description="ca cũ", created_by="t", settings={}, preview={}, warnings=[])
            old.data["stageLog"] = [{"stage": "reproduce", "at": "2026-12-01T01:00:00+00:00"},
                                    {"stage": "approve", "at": f"2026-12-01T01:{minutes:02d}:00+00:00"},
                                    {"stage": "report", "at": "2026-12-01T03:00:00+00:00"}]
            server.service.jobs[old.data["id"]] = old
        job = Job.create(request_id="req_test", description="ô trống", created_by="t", settings={}, preview={"label": "Khai sinh"},
                         warnings=[])
        job.update(status="running", stage="reproduce")
        server.service.jobs[job.data["id"]] = job
        assert client.get(f"/agent-api/jobs/{job.data['id']}").json()["stageEstimate"] == {"medianS": 240, "samples": 3}
        assert client.get("/agent-api/me").json()["waiting"] == []

        job.update(stage="plan", planApproval={"round": 1, "revision": 0, "since": "2026-12-09T01:00:00+00:00"})
        server._estimates = (0.0, {})
        view = client.get(f"/agent-api/jobs/{job.data['id']}").json()
        assert view["stageEstimate"] is None  # bước chờ người bấm: không đoán
        assert client.get("/agent-api/me").json()["waiting"] == [{
            "id": job.data["id"], "requestId": "req_test", "label": "Khai sinh", "kind": "plan", "since": "2026-12-09T01:00:00+00:00",
            "deadline": None,  # khung chờ không ghi timeoutMin: không có hạn chót để nhắc
        }]
        job.update(planApproval=None, hold={"kind": "pause", "since": "x"})
        assert client.get("/agent-api/me").json()["waiting"] == []  # tạm dừng do chính người bấm: không báo
    finally:
        sys.modules.pop("server", None)


def test_api_tep_goc_va_ocr_tung_lan_chay(world, monkeypatch, tmp_path):
    import config
    from fastapi.testclient import TestClient

    monkeypatch.setattr(config, "RUNS", tmp_path / "server-runs")
    sys.modules.pop("server", None)
    try:
        server = importlib.import_module("server")
        server.app.dependency_overrides[server.require_operator] = lambda: {"username": "xem", "role": "super_admin"}
        monkeypatch.setattr(server, "CASES", tmp_path / "cases")
        monkeypatch.setattr(server.lab, "audit", lambda *a, **k: None)
        monkeypatch.setattr(server, "_run_ocr_refs", lambda rid, kind: [{"name": "b.png", "pages": 1, "cache": "miss"}] if rid == "req_r2" else [])
        client = TestClient(server.app)
        job = Job.create(request_id="req_test", description="ô trống", created_by="t", settings={}, preview={}, warnings=[])
        job.update(case={"files": [{"name": "a.pdf", "size": 3}, {"name": "b.png", "size": 4}]})
        server.service.jobs[job.data["id"]] = job
        case = tmp_path / "cases" / job.data["id"] / "case"
        (case / "files").mkdir(parents=True)
        (case / "files" / "00_a.pdf").write_bytes(b"%PD")
        (case / "files" / "01_b.png").write_bytes(b"\x89PNG")
        (case / "ocr.txt").write_text("===== a.pdf =====\nGIẤY CHỨNG SINH\n\n===== b.png =====\nCCCD", encoding="utf-8")
        replay_dir = tmp_path / "cases" / job.data["id"] / "replay" / "reproduce"
        replay_dir.mkdir(parents=True)
        (replay_dir / "runs.json").write_text(json.dumps([{"n": 2, "requestId": "req_r2"}]), encoding="utf-8")
        (replay_dir / "run2_ocr.txt").write_text("===== a.pdf (vnpt) =====\nlần 2 a\n\n---\n\n===== b.png (vnpt) =====\nlần 2 b", encoding="utf-8")
        base = f"/agent-api/jobs/{job.data['id']}"

        files = client.get(f"{base}/files").json()["files"]
        assert [(f["name"], f["available"], f["type"]) for f in files] == [("a.pdf", True, "application/pdf"), ("b.png", True, "image/png")]
        raw = client.get(f"{base}/files/1")
        assert raw.status_code == 200 and raw.content == b"\x89PNG" and raw.headers["content-disposition"] == "inline"
        assert client.get(f"{base}/files/5").status_code == 404

        original = client.get(f"{base}/runs/original/1/ocr").json()
        assert [f["text"] for f in original["files"]] == ["GIẤY CHỨNG SINH", "CCCD"]
        run2 = client.get(f"{base}/runs/reproduce/2/ocr").json()
        assert run2["requestId"] == "req_r2" and [f["text"] for f in run2["files"]] == ["lần 2 a", "lần 2 b"]
        assert run2["files"][1]["cache"] == "miss" and run2["files"][0]["cache"] is None
        missing = client.get(f"{base}/runs/reproduce/3/ocr").json()
        assert missing["text"] == "" and all(f["text"] is None for f in missing["files"])
        assert client.get(f"{base}/runs/..%2Fx/1/ocr").status_code in (400, 404)

        # Khu làm việc xoá chứng cứ ca cũ khi ca sau bắt đầu: web vẫn xem được nhờ bản giữ ở thư mục job.
        orchestrator.keep_case_files(case, job.dir / "case")
        import shutil  # noqa: PLC0415
        shutil.rmtree(tmp_path / "cases")
        assert [f["available"] for f in client.get(f"{base}/files").json()["files"]] == [True, True]
        assert client.get(f"{base}/files/0").content == b"%PD"
        assert client.get(f"{base}/runs/original/1/ocr").json()["files"][0]["text"] == "GIẤY CHỨNG SINH"
    finally:
        sys.modules.pop("server", None)


def test_tach_ocr_gop_theo_tep():
    sys.modules.pop("server", None)
    from server import split_ocr  # noqa: PLC0415
    assert split_ocr("===== x =====\n1\n\n===== y =====\n2", ["a", "b"]) == ["1", "2"]  # tên lệch: chia theo thứ tự
    assert split_ocr("===== b (p) =====\nB", ["a", "b"]) == [None, "B"]
    assert split_ocr("không có tiêu đề", ["a"]) == [None]


def test_giu_ban_sua_roi_hoan_tac_duoc(world):
    job, orch = start()
    orch.run()
    orchestrator.revert_fix(job)
    assert world.code() == "x = 1\n"
    assert job.data["fix"]["reverted"] and job.data["fix"]["revertedFiles"] == ["auto-fill-hcc-backend/app/a.py"]
    assert world.deploys == 2


def test_code_hien_tai_da_dat_thi_khong_sua(world):
    world.pre_runs = [GOOD] * 5
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "not_reproduced"
    assert "fixer" not in world.calls and world.deploys == 0


def test_loi_thinh_thoang_van_duoc_sua(world):
    world.pre_runs = [GOOD, GOOD, BAD, GOOD, GOOD]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed"
    assert job.data["rounds"][0]["precheck"]["passed"] == 4


def test_khong_chay_lai_truoc_thi_cham_tren_luot_goc(world):
    job, orch = start(reproduce=False)
    orch.run()
    assert job.data["outcome"] == "fixed"
    assert "replay:reproduce" not in world.calls


def test_khong_chay_lai_truoc_thi_tieu_chi_thoi_gian_kiem_tren_luot_goc(world):
    job, orch = start(reproduce=False)
    check = [{"field": scoring.TIME_FIELD, "op": "at_most", "expected": "60"}]
    orch.case = {"fields": [], "timing": {"waitMs": 95_000, "slow": True, "thresholdS": 60}}
    assert not scoring.evaluate(check, orch._precheck_runs())["allPass"]
    orch.case["timing"]["waitMs"] = 30_000
    assert scoring.evaluate(check, orch._precheck_runs())["allPass"]


def test_trot_ca_ba_vong_thi_de_lai_code_vong_cuoi_cho_nguoi_xem(world):
    world.after_runs = [[BAD] * 5]
    seen = []
    world.fix_edits = [lambda: world.edit("x = 2\n"), lambda: (seen.append(world.code()), world.edit("x = 3\n"))[1],
                       lambda: (seen.append(world.code()), world.edit("x = 4\n"))[1]]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "need_human"
    # Mỗi vòng vẫn làm lại từ code gốc; hết vòng thì code của vòng cuối được đặt lại cho người xem.
    assert seen == ["x = 1\n", "x = 1\n"] and world.code() == "x = 4\n"
    assert len(job.data["rounds"]) == 3
    # 3 lần build bản sửa + 1 lần build trả về code gốc; bản để lại không được build.
    assert world.deploys == 4 and job.data["stackDirty"] is False and world.calls[-1] == "deploy"
    fix = job.data["fix"]
    assert fix["unverified"] is True and fix["round"] == 3 and "+x = 4" in fix["patch"]
    assert fix["files"][0]["path"] == "auto-fill-hcc-backend/app/a.py"
    assert job.data["rounds"][2]["result"]["kept"] is True and "kept" not in job.data["rounds"][0]["result"]
    assert "Code của vòng 3 vẫn để trong thư mục làm việc" in job.data["report"]["reason"]


def test_code_de_lai_hoan_tac_duoc(world):
    world.after_runs = [[BAD] * 5]
    job, orch = start(rounds=1)
    orch.run()
    assert world.code() == "x = 2\n"
    orchestrator.revert_fix(job)
    assert world.code() == "x = 1\n" and job.data["fix"]["reverted"]


def test_vong_cuoi_khong_viet_code_thi_de_lai_code_vong_truoc(world):
    world.after_runs = [[BAD] * 5]
    world.decisions = [
        {"decision": "fix_code", "cause": "mapper", "reason": "r", "plan": PLAN, "acceptance": [CHECK]},
        {"decision": "fix_code", "cause": "mapper", "reason": "r", "plan": PLAN, "acceptance": [{**CHECK, "field": "khongTonTai"}]},
    ]
    job, orch = start(rounds=2)
    orch.run()
    assert job.data["outcome"] == "need_human" and world.code() == "x = 2\n" and job.data["fix"]["round"] == 1


def test_code_nguoi_duyet_bac_thi_khong_de_lai(world, reviewer):
    reviewer["verdicts"] = [{"decision": "retry", "note": "sai chỗ"}]
    world.decisions = [
        {"decision": "fix_code", "cause": "mapper", "reason": "r", "plan": PLAN, "acceptance": [CHECK]},
        {"decision": "fix_code", "cause": "mapper", "reason": "r", "plan": PLAN, "acceptance": [{**CHECK, "field": "khongTonTai"}]},
    ]
    job, orch = start(rounds=2)
    orch.run()
    assert job.data["outcome"] == "need_human" and world.code() == "x = 1\n" and job.data["fix"] is None
    assert "Không có code nào để lại" in job.data["report"]["reason"]


def test_patch_lo_du_lieu_that_thi_khong_de_lai(world):
    world.fix_edits = [lambda: world.edit('ma = "req_test"\n')]
    job, orch = start(rounds=1)
    orch.run()
    assert job.data["outcome"] == "need_human" and world.code() == "x = 1\n" and job.data["fix"] is None
    assert any("dữ liệu thật" in w for w in job.data["warnings"])


def test_vong_sau_duoc_biet_lan_truoc_that_bai_vi_sao(world, monkeypatch):
    seen = []
    real = world.run_agent

    def spy(**kwargs):
        seen.append(kwargs["prompt"])
        return real(**kwargs)

    monkeypatch.setattr(claude_runner, "run_agent", spy)
    world.after_runs = [[BAD] * 5, [GOOD] * 5]
    world.fix_edits = [lambda: world.edit("x = 2\n"), lambda: world.edit("x = 3\n")]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed" and world.code() == "x = 3\n"
    later = [p for p in seen if "đã THẤT BẠI" in p]
    assert later and "x = 2" in later[0] and "Đạt 0/5" in later[0]


def test_ban_sua_vong_truoc_khong_chong_len_vong_sau(world):
    world.after_runs = [[BAD] * 5, [GOOD] * 5]
    seen = []
    world.fix_edits = [lambda: world.edit("x = 2\n"), lambda: (seen.append(world.code()), world.edit("x = 3\n"))[1]]
    job, orch = start()
    orch.run()
    assert seen == ["x = 1\n"]


def test_vong_sau_ket_luan_khong_sua_thi_stack_duoc_tra_ve(world):
    world.after_runs = [[BAD] * 5]
    world.decisions = [
        {"decision": "fix_code", "cause": "mapper", "reason": "r", "plan": PLAN, "acceptance": [CHECK]},
        {"decision": "report_only", "cause": "extension", "reason": "lỗi ở extension"},
    ]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "report_only"
    assert world.code() == "x = 1\n" and job.data["stackDirty"] is False
    assert world.deploys == 2


def test_vong_sau_chi_doi_test_van_phai_build_lai(world):
    world.after_runs = [[BAD] * 5, [GOOD] * 5]
    world.fix_edits = [lambda: world.edit("x = 2\n"), lambda: world.edit("def test(): assert 1\n", "tests/test_a.py")]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed"
    assert world.deploys == 2


def test_test_pipeline_do_thi_khong_build_va_tra_lai_agent(world):
    world.pipeline_results = [{"ok": False, "files": [], "summary": "1 failed", "output": "AssertionError"}]
    world.fix_edits = [lambda: world.edit("x = 2\n"), lambda: world.edit("x = 3\n")]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed"
    assert world.calls.index("fixer-resume") < world.calls.index("deploy")
    assert job.data["rounds"][0]["fix"]["repairs"] == 1


def test_test_moi_do_so_voi_baseline_thi_tra_lai_agent(world):
    world.full_results = [{"bad": ["FAILED tests/x"], "failed": 1, "passed": 9, "skipped": 0, "errors": 0}]
    job, orch = start()
    orch.run()
    assert "fixer-resume" in world.calls and job.data["outcome"] == "fixed"


def test_vuot_so_lan_va_thi_truot_vong_khong_build(world):
    world.pipeline_results = [{"ok": False, "files": [], "summary": "1 failed", "output": "x"}] * 3
    job, orch = start(rounds=1)
    orch.run()
    assert job.data["outcome"] == "need_human"
    # Test đỏ nên chưa từng build; code vẫn để lại cho người xem.
    assert world.deploys == 0 and world.code() == "x = 2\n" and job.data["fix"]["unverified"] is True


def test_patch_chua_du_lieu_that_bi_tra_lai(world):
    world.fix_edits = [lambda: world.edit('ma = "req_test"\n'), lambda: world.edit("x = 2\n")]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed" and "fixer-resume" in world.calls
    assert "req_test" not in world.code()


def test_agent_khong_sua_gi_bi_nhac(world):
    world.fix_edits = [None, lambda: world.edit("x = 2\n")]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed" and "fixer-resume" in world.calls


def test_hoi_quy_field_khac_lam_truot_vong(world):
    drifted = {"status": "ok", "response": {"fields": [{"name": "hoTen", "value": "B"}, {"name": "gioiTinh", "value": "Nam"}]}}
    world.after_runs = [[drifted] * 5]
    job, orch = start(rounds=1)
    orch.run()
    assert job.data["outcome"] == "need_human"
    assert job.data["rounds"][0]["retest"]["regressions"][0]["field"] == "hoTen"
    assert world.code() == "x = 2\n" and job.data["fix"]["unverified"] is True


def test_build_loi_thi_truot_vong_va_hoan_tac(world):
    world.deploy_ok = False
    job, orch = start(rounds=1)
    orch.run()
    assert world.code() == "x = 1\n"
    assert job.data["status"] == "failed" and "Build lại sau khi hoàn tác" in job.data["warnings"][0]


def test_tieu_chi_tro_field_khong_co_thi_khong_sua(world):
    bad = {**CHECK, "field": "khongTonTai"}
    world.decisions = [{"decision": "fix_code", "cause": "mapper", "reason": "r", "plan": PLAN, "acceptance": [bad]}]
    job, orch = start(rounds=1)
    orch.run()
    assert job.data["outcome"] == "need_human" and "fixer" not in world.calls


def test_dung_giua_luc_sua_thi_hoan_tac(world):
    job, orch = start()

    def stop_midway():
        world.edit("x = 9\n")
        orch.touched.append(str(world.be / "app/a.py"))
        job.cancel.set()
        raise verify.Stopped()

    world.on_fixer = stop_midway
    orch.run()
    assert job.data["status"] == "stopped" and world.code() == "x = 1\n"
    assert world.deploys == 0


def test_agent_sua_chet_giua_chung_thi_hoan_tac(world):
    job, orch = start()

    def crash():
        world.edit("x = 9\n")
        orch.touched.append(str(world.be / "app/a.py"))
        raise AgentError("hết hạn mức")

    world.on_fixer = crash
    orch.run()
    assert job.data["status"] == "failed" and "hết hạn mức" in job.data["error"]
    assert world.code() == "x = 1\n"


def test_mot_thanh_vien_loi_van_hop_tiep(world):
    world.opinions["form"] = AgentError("lỗi mạng")
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed"
    assert job.data["rounds"][0]["opinions"][2]["error"]


def test_hoi_dong_khong_du_y_kien_thi_dung(world):
    world.opinions["form"] = AgentError("x")
    world.opinions["ocr"] = AgentError("y")
    job, orch = start()
    orch.run()
    assert job.data["status"] == "failed" and "không đủ ý kiến" in job.data["error"]


# ---- tốc độ họp ------------------------------------------------------------------------------------------------------

def _spy_prompts(world, monkeypatch):
    seen = []
    real = world.run_agent

    def spy(**kwargs):
        seen.append(kwargs)
        return real(**kwargs)

    monkeypatch.setattr(claude_runner, "run_agent", spy)
    return seen


def test_y_kien_khac_nhau_thi_van_mo_vong_phan_bien(world):
    world.opinions["form"] = opinion("llm")
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    # 3 thành viên + người phản biện, rồi mới tới trọng tài.
    assert world.calls.count("review") == 4 and world.calls.index("arbiter") > world.calls.index("review")
    assert job.data["rounds"][0]["debate"] == {"skipped": False}


def test_dong_thuan_nhung_co_nguoi_khong_chac_thi_van_phan_bien(world):
    world.opinions["ocr"] = opinion("mapper", confidence=70)
    job, orch = start()
    orch.run()
    assert world.calls.count("review") == 4


def test_dong_thuan_bo_phan_bien_thi_trong_tai_tu_soat_va_biet_khoa_field(world, monkeypatch):
    seen = _spy_prompts(world, monkeypatch)
    job, orch = start()
    orch.run()
    arbiter = next(k["prompt"] for k in seen if k["schema"] is roles.DECISION_SCHEMA)
    assert "Không có vòng phản biện" in arbiter and "_shared" in arbiter
    # Khoá field hợp lệ có sẵn trong prompt, trọng tài khỏi mở reproduce.json để tra.
    assert "Khoá field dùng được trong acceptance" in arbiter and "gioiTinh" in arbiter and "hoTen" in arbiter


def test_co_phan_bien_thi_trong_tai_khong_nhan_danh_sach_tu_soat(world, monkeypatch):
    world.opinions["form"] = opinion("llm")
    seen = _spy_prompts(world, monkeypatch)
    job, orch = start()
    orch.run()
    arbiter = next(k["prompt"] for k in seen if k["schema"] is roles.DECISION_SCHEMA)
    assert "## Phản biện" in arbiter and "Không có vòng phản biện" not in arbiter


def test_ghi_thoi_gian_tung_agent_nhung_khong_dua_cho_agent_khac(world, monkeypatch):
    world.opinions["form"] = opinion("llm")
    seen = _spy_prompts(world, monkeypatch)
    job, orch = start()
    orch.run()
    round_ = job.data["rounds"][0]
    assert all("seconds" in o for o in round_["opinions"] + round_["reviews"])
    assert "seconds" in round_["decision"]
    assert any(e["text"].startswith("Xong sau") for e in job.data["events"])
    later = [k["prompt"] for k in seen if k["schema"] in (roles.REVIEW_SCHEMA, roles.DECISION_SCHEMA)]
    assert later and not any('"seconds"' in p or '"sessionId"' in p for p in later)


def test_phan_bien_khong_bat_chep_lai_bang_chung():
    assert set(roles.REVIEW_SCHEMA["required"]) == {"cause", "confidence", "summary", "stance", "rebuttal"}
    assert "Không đọc lại cả hồ sơ" in roles.CRITIC["task"]


def test_lap_lai_ke_hoach_tiep_phien_cu_cua_trong_tai(world, reviewer, monkeypatch):
    revised = {**world.decisions[0], "plan": {**PLAN, "summary": "khoanh riêng thủ tục"}}
    world.decisions = [world.decisions[0], revised]
    reviewer["plans"] = [{"decision": "retry", "note": "khoanh riêng thủ tục này"}, {"decision": "approve", "note": ""}]
    seen = _spy_prompts(world, monkeypatch)
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    arbiter = [k for k in seen if k["schema"] is roles.DECISION_SCHEMA]
    assert arbiter[0].get("resume") is None and arbiter[1]["resume"] == "sess"
    # Phiên cũ đã có hồ sơ: lượt lập lại chỉ gửi góp ý, không gửi lại cả brief.
    assert "khoanh riêng thủ tục này" in arbiter[1]["prompt"] and "# Ca lỗi" not in arbiter[1]["prompt"]


def test_khong_tiep_duoc_phien_trong_tai_thi_lap_lai_tu_dau(world, reviewer, monkeypatch):
    reviewer["plans"] = [{"decision": "retry", "note": "khoanh riêng thủ tục này"}, {"decision": "approve", "note": ""}]
    seen = _spy_prompts(world, monkeypatch)
    real = claude_runner.run_agent

    def flaky(**kwargs):
        if kwargs.get("schema") is roles.DECISION_SCHEMA and kwargs.get("resume"):
            seen.append(kwargs)
            raise AgentError("phiên đã hết hạn")
        return real(**kwargs)

    monkeypatch.setattr(claude_runner, "run_agent", flaky)
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    fresh = [k for k in seen if k["schema"] is roles.DECISION_SCHEMA and not k.get("resume")]
    assert len(fresh) == 2 and "# Ca lỗi" in fresh[1]["prompt"] and "plan_note" in fresh[1]["prompt"]
    assert any("Không tiếp được phiên cũ của trọng tài" in e["text"] for e in job.data["events"])


def test_vuot_tran_chi_phi_thi_dung_va_hoan_tac(world, monkeypatch):
    monkeypatch.setattr(orchestrator, "JOB_BUDGET_USD", 0.05)
    world.cost = 0.02
    job, orch = start()
    orch.run()
    assert job.data["status"] == "failed" and "vượt trần" in job.data["error"]
    assert world.code() == "x = 1\n"


def test_chay_lai_loi_ca_nam_lan_thi_dung_som(world):
    world.pre_runs = [{"status": "error", "error": "HTTP 500"}] * 5
    job, orch = start()
    orch.run()
    assert job.data["status"] == "failed" and "HTTP 500" in job.data["error"]
    assert not any(c.startswith("analyst") for c in world.calls)


def test_chay_lai_bi_tu_choi_4xx_thi_khong_giu_ca_va_bao_ro_thu_tuc(world, monkeypatch):
    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 30)
    body = '{"error":"UNKNOWN_PROCEDURE","message":"Thủ tục không hợp lệ: thu-tuc","code":400}'
    world.pre_runs = [{"status": "error", "error": f"HTTP 400: {body}"}] * 5
    job, orch = start()
    seen = bam_khi_giu(job, ["retry"])
    orch.run()
    assert seen == [] and job.data["status"] == "failed"
    assert "Backend thử không có thủ tục thu-tuc" in job.data["error"]
    assert not any(c.startswith("analyst") for c in world.calls)


def test_loi_co_dinh_chi_tinh_4xx_khong_tu_het():
    assert orchestrator.permanent_error({"error": "HTTP 400: {}"})
    assert orchestrator.permanent_error({"error": "HTTP 422: thiếu tệp"})
    for error in ("HTTP 500", "HTTP 401: token", "HTTP 429: chậm lại", "ReadTimeout", "", None):
        assert not orchestrator.permanent_error({"error": error})


def test_chay_lai_khac_luot_goc_thi_canh_bao_va_bao_hoi_dong(world, monkeypatch):
    seen = []
    real = world.run_agent

    def spy(**kwargs):
        seen.append(kwargs["prompt"])
        return real(**kwargs)

    monkeypatch.setattr(claude_runner, "run_agent", spy)
    world.pre_runs = [{"status": "partial", "response": {"fields": [{"name": "x", "value": True}]}}] * 5
    world.decisions = [{"decision": "report_only", "cause": "unknown", "reason": "chưa kiểm chứng được"}]
    job, orch = start()
    orch.run()
    assert job.data["reproduce"]["faithful"] is False
    assert any("không đại diện" in w for w in job.data["warnings"])
    assert "CẢNH BÁO về dữ liệu chạy lại" in seen[0]


def test_moc_nguoi_nop_vao_form_context(world):
    job = Job.create(
        request_id="req_test", description="ô sai", created_by="t",
        settings={"runs": 1, "maxRounds": 1, "reproduce": False, "replayAccount": "u", "applicant": {"applicantFullname": "A"}},
        preview={}, warnings=[],
    )
    orch = Orchestrator(job, {"username": "u", "password": "mat-khau"})
    orch._collect()
    assert orch.case["options"]["formContext"] == {"applicantFullname": "A"}


def test_luu_job_loi_tam_thoi_khong_lam_chet_job(world, monkeypatch):
    real = orchestrator.os.replace
    state = {"fails": 0}

    def flaky(src, dst):
        state["fails"] += 1
        if state["fails"] % 3:
            raise PermissionError(5, "Access is denied")
        return real(src, dst)

    monkeypatch.setattr(orchestrator.os, "replace", flaky)
    monkeypatch.setattr(orchestrator, "_SAVE_RETRY_S", (0, 0, 0))
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed"


def test_luu_job_hong_han_van_chay_tiep(world, monkeypatch):
    def deny(src, dst):
        raise PermissionError(5, "Access is denied")

    monkeypatch.setattr(orchestrator.os, "replace", deny)
    monkeypatch.setattr(orchestrator, "_SAVE_RETRY_S", (0,))
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed"


def portal_job(monkeypatch, world, on_wait=None, logged_in=lambda: False, enter_error=None):
    """Job chạy trên cổng với trình duyệt giả: người dùng bấm tiếp ngay khi web hiện yêu cầu."""
    calls = []
    job = Job.create(
        request_id="req_test", description="ô giới tính bị trống", created_by="t",
        settings={"runs": 5, "maxRounds": 1, "reproduce": True, "replayAccount": "u", "mode": "portal"},
        preview={"label": "Thủ tục"}, warnings=[],
    )

    def open_home(state, cancel, log):
        calls.append("open")

    def enter(procedure, credentials, state, cancel, log):
        calls.append("enter")
        if enter_error:
            raise RuntimeError(enter_error)
        state["formFields"] = 9

    def replay_on_portal(case, count, phase, job_dir, credentials, state, cancel, wait_human, on_run, log):
        calls.append(f"portal:{phase}")
        return world.replay(case, count, phase, job_dir, credentials, cancel, on_run)

    monkeypatch.setattr(orchestrator.browser, "open_home", open_home)
    monkeypatch.setattr(orchestrator.browser, "enter_form", enter)
    monkeypatch.setattr(orchestrator.browser, "is_logged_in", lambda state, cancel, log: logged_in())
    monkeypatch.setattr(orchestrator.browser, "replay_on_portal", replay_on_portal)

    def press_ready():
        # Nhận theo câu nhắc: hai lần chờ có thể nối sát nhau, không kịp thấy khoảng trống ở giữa.
        answered = None
        while job.data["status"] not in ("done", "failed", "stopped"):
            human = job.data.get("human")
            if human and human["since"] != answered:
                answered = human["since"]
                calls.append("human")
                if on_wait:
                    on_wait(job)
                else:
                    job.ready.set()
            time_module.sleep(0.01)

    threading.Thread(target=press_ready, daemon=True).start()
    answer_approvals(job)
    return job, Orchestrator(job, {"username": "u", "password": "mat-khau"}), calls


def test_tren_cong_cho_nguoi_dang_nhap_roi_moi_chay(world, monkeypatch):
    job, orch, calls = portal_job(monkeypatch, world)
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert calls[:4] == ["open", "human", "enter", "portal:reproduce"] and "portal:round1" in calls
    assert job.data["human"] is None


def test_dang_nhap_xong_bot_tu_di_tiep_khong_can_bam_gi(world, monkeypatch):
    # on_wait không bấm nút: bot phải tự nhận ra đã đăng nhập.
    job, orch, calls = portal_job(monkeypatch, world, on_wait=lambda j: None, logged_in=lambda: True)
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert "enter" in calls and job.data["human"] is None


def test_bot_ket_khi_vao_to_khai_thi_nho_nguoi_roi_chay_tiep(world, monkeypatch):
    seen = []

    def press(job):
        seen.append(job.data["human"]["button"])
        job.ready.set()

    job, orch, calls = portal_job(monkeypatch, world, on_wait=press, enter_error="Cổng dừng ở bước Thông tin chủ hồ sơ.")
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert seen == ["Tôi đã đăng nhập xong", "Đã tới tờ khai, chạy tiếp"]
    assert calls.index("portal:reproduce") > calls.index("enter")


def test_dung_khi_dang_cho_nguoi_thi_thoat_ngay(world, monkeypatch):
    job, orch, calls = portal_job(monkeypatch, world, on_wait=lambda j: j.cancel.set())
    orch.run()
    assert job.data["status"] == "stopped" and job.data["human"] is None
    assert "portal:reproduce" not in calls


def test_het_gio_cho_nguoi_thi_bao_loi(world, monkeypatch):
    monkeypatch.setattr(orchestrator.browser, "HUMAN_TIMEOUT_S", 0)
    job, orch, _ = portal_job(monkeypatch, world, on_wait=lambda j: None)
    orch.run()
    assert job.data["status"] == "failed" and "không thấy bấm tiếp" in job.data["error"]


def test_tren_cong_be_dung_ma_form_trong_thi_khong_duoc_coi_la_dat(world, monkeypatch):
    fields = [{"name": "hoTen", "value": "A"}, {"name": "gioiTinh", "value": "Nam"}]
    world.pre_runs = [{"status": "ok", "response": {"fields": fields}, "form": {"hoTen": "A", "gioiTinh": ""}}] * 5
    world.after_runs = [[{"status": "ok", "response": {"fields": fields}, "form": {"hoTen": "A", "gioiTinh": ""}}] * 5]
    job, orch, _ = portal_job(monkeypatch, world)
    orch.run()
    assert job.data["outcome"] == "need_human"
    assert job.data["reproduce"]["formGaps"][0]["field"] == "gioiTinh"
    assert world.code() == "x = 2\n"


def _portal_ext(world, monkeypatch, **kwargs):
    """Ca cổng thật mà trọng tài chọn sửa extension (fix_extension)."""
    both, _ = ext_world(world)
    world.fix_edits = [both]
    job, orch, calls = portal_job(monkeypatch, world, **kwargs)
    world.on_fixer = lambda: orch.touched.append(str((world.be.parent / "auto-fill-hcc-extension/content/fill.js").resolve()))
    return job, orch, calls


def test_tren_cong_sua_extension_duoc_chay_kiem_roi_nguoi_xem_ket_luan(world, monkeypatch, reviewer):
    seen = {}
    # Backend giả không đổi (không build) nên máy chấm vẫn trượt; người xem thấy trên cổng đã đúng thì kết luận đạt.
    reviewer["results"] = [{"decision": "approve", "note": ""}]
    job, orch, calls = _portal_ext(world, monkeypatch)
    real = orchestrator.browser.replay_on_portal

    def spy(case, count, phase, job_dir, credentials, state, *rest):
        seen[phase] = state.get("extensionStale")
        return real(case, count, phase, job_dir, credentials, state, *rest)

    monkeypatch.setattr(orchestrator.browser, "replay_on_portal", spy)
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    # Không build backend; lần chạy kiểm trên cổng nạp lại extension vừa sửa trước khi điền.
    assert world.deploys == 0 and seen == {"reproduce": None, "round1": True}
    assert [p.get("kind") for p in reviewer["seen"]] == ["fix_extension", "result"]
    assert job.data["rounds"][0]["resultReview"]["decision"] == "approve"
    assert _ext_file(world, "content/fill.js") == "const a = 2;\n"


def test_tren_cong_ban_sua_extension_chua_duyet_thi_khong_chay_kiem(world, monkeypatch, reviewer):
    stale = []
    reviewer["verdicts"] = [lambda job: (stale.append(orch.portal_state.get("extensionStale")), {"decision": "reject", "note": ""})[1]]
    job, orch, calls = _portal_ext(world, monkeypatch)
    orch.run()
    assert stale == [None] and job.data["outcome"] == "not_approved"
    assert "portal:round1" not in calls and _ext_file(world, "content/fill.js") == "const a = 1;\n"


def test_tren_cong_nguoi_xem_quyet_thay_may_cham(world, monkeypatch, reviewer):
    # Máy chấm cho đạt hết, nhưng người xem nhật ký từng bước thấy trên cổng vẫn sai → chưa đạt; hết vòng thì để lại code.
    reviewer["results"] = [{"decision": "retry", "note": "ô giới tính vẫn trống trên cổng"}]
    job, orch, calls = portal_job(monkeypatch, world)
    orch.run()
    assert job.data["outcome"] == "need_human"
    assert job.data["rounds"][0]["retest"]["evaluation"]["allPass"] is True
    assert job.data["rounds"][0]["resultReview"]["note"] == "ô giới tính vẫn trống trên cổng"
    assert world.code() == "x = 2\n"


def test_tren_cong_nguoi_xem_cho_dat_du_may_cham_truot(world, monkeypatch, reviewer):
    world.after_runs = [[BAD] * 5]
    reviewer["results"] = [{"decision": "approve", "note": ""}]
    job, orch, calls = portal_job(monkeypatch, world)
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert job.data["rounds"][0]["retest"]["evaluation"]["allPass"] is False


def test_tren_cong_khong_tu_ket_luan_khong_tai_hien(world, monkeypatch):
    # Chạy lại trước khi sửa đã đạt tiêu chí: chỉ gọi backend thì kết thúc "không tái hiện", trên cổng thì để người xem quyết.
    world.pre_runs = [GOOD] * 5
    job, orch, calls = portal_job(monkeypatch, world)
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert job.data["rounds"][0]["precheck"].get("skipped") is True


def test_tren_cong_nguoi_xem_dung_thi_hoan_tac(world, monkeypatch, reviewer):
    reviewer["results"] = [{"decision": "reject", "note": "sai hẳn"}]
    job, orch, calls = portal_job(monkeypatch, world)
    orch.run()
    assert job.data["outcome"] == "not_approved"
    assert world.code() == "x = 1\n"


def test_chi_goi_backend_thi_agent_khong_duoc_sua_extension(world):
    job, orch = start()
    orch.run()
    assert world.edit_extension is False
    assert "extension-tests" not in world.calls


def test_chay_kiem_khong_xac_nhan_duoc_ocr_moi_thi_canh_bao(world):
    stale = {"status": "ok", "response": GOOD["response"], "ocrFresh": False}
    job, orch = start()
    orch._check_runs([{**GOOD, "n": 1, "ocrFresh": True}, {**stale, "n": 2}])
    assert any("1/2 lần xác nhận được OCR mới" in w for w in job.data["warnings"])


def test_khoi_dong_lai_hoan_tac_phan_sua_do(world):
    job, orch = start()
    orch.guard.take()
    world.edit("x = 9\n")
    job.update(status="running", touched=[str(world.be / "app/a.py")], stackDirty=True)
    orchestrator.recover_interrupted(Job(json.loads((job.dir / "job.json").read_text(encoding="utf-8"))))
    assert world.code() == "x = 1\n" and world.deploys == 1


def test_mat_khau_khong_bao_gio_xuong_dia(world):
    job, orch = start()
    orch.run()
    leaked = [p for p in job.dir.rglob("*") if p.is_file() and b"mat-khau" in p.read_bytes()]
    assert leaked == []


def test_khong_co_luong_chan_khi_doc_trong_luc_chay(world):
    job, orch = start()
    stop = threading.Event()

    def reader():
        while not stop.is_set():
            job.view()

    thread = threading.Thread(target=reader)
    thread.start()
    orch.run()
    stop.set()
    thread.join()
    assert job.data["outcome"] == "fixed"


def troly_job(world, monkeypatch, handfree_runs):
    """Ca trợ lý hồ sơ: bản sửa đụng app/channels/handfree/."""
    (world.be / "app/channels/handfree").mkdir(parents=True, exist_ok=True)
    (world.be / "app/channels/handfree/x.py").write_text("y = 1\n", encoding="utf-8")
    world.fix_edits = [lambda: world.edit("y = 2\n", "app/channels/handfree/x.py")]
    monkeypatch.setattr(verify, "handfree_baseline", lambda cancel: {"bad": ["FAILED cu"], "failed": 1, "passed": 9, "skipped": 0, "errors": 0})

    def handfree_tests(cancel):
        world.calls.append("handfree-tests")
        return handfree_runs.pop(0)

    monkeypatch.setattr(verify, "handfree_tests", handfree_tests)
    job, orch = start()
    with job.lock:
        job.data["settings"]["target"] = "troly"
    return job, orch


def test_ca_tro_ly_sua_phan_handfree_thi_chay_test_handfree(world, monkeypatch):
    ok = {"bad": ["FAILED cu"], "failed": 1, "passed": 10, "skipped": 0, "errors": 0}
    job, orch = troly_job(world, monkeypatch, [ok])
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert "handfree-tests" in world.calls
    assert job.data["rounds"][0]["tests"]["handfree"]["ok"] is True


def test_ca_tro_ly_test_handfree_moi_do_thi_tra_lai_agent(world, monkeypatch):
    bad = {"bad": ["FAILED cu", "FAILED moi"], "failed": 2, "passed": 9, "skipped": 0, "errors": 0}
    ok = {"bad": ["FAILED cu"], "failed": 1, "passed": 10, "skipped": 0, "errors": 0}
    world.fix_edits = None  # đặt trong troly_job
    job, orch = troly_job(world, monkeypatch, [bad, ok])
    world.fix_edits.append(lambda: world.edit("y = 3\n", "app/channels/handfree/x.py"))
    orch.run()
    assert world.calls.count("handfree-tests") == 2 and "fixer-resume" in world.calls
    assert job.data["outcome"] == "fixed", job.data["error"]


def test_ca_auto_fill_khong_chay_test_handfree(world, monkeypatch):
    monkeypatch.setattr(verify, "handfree_baseline", lambda cancel: (_ for _ in ()).throw(AssertionError("không được đo")))
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed" and "handfree-tests" not in world.calls


# ---- CI trước khi đẩy GitHub (10/12/2026): đỏ thì agent tự vá rồi kiểm lại, vẫn đỏ thì đẩy bản đã duyệt; chạy ngầm --------------

_HF_OK = {"bad": [], "failed": 0, "passed": 5, "skipped": 0, "errors": 0}
_HF_RED = {"bad": ["FAILED tests/handfree/unit/test_flow_profiles.py::test_dem"], "failed": 1, "passed": 4, "skipped": 0, "errors": 0}


def _ca_se_day(world, monkeypatch, handfree_after):
    import publish  # noqa: PLC0415

    pushed = []
    monkeypatch.setattr(publish, "GIT_REMOTE", "https://example.invalid/repo.git")
    monkeypatch.setattr(publish, "push_fix", lambda job_id, job_dir, changes, message: (
        pushed.append(sorted((c.rel, c.after.replace(b"\r\n", b"\n")) for c in changes)) or {"branch": "agent/x", "commit": "c" * 40, "drift": []}))
    monkeypatch.setattr(verify, "smoke_import", lambda cancel: None)
    monkeypatch.setattr(verify, "handfree_baseline", lambda cancel: _HF_OK)
    monkeypatch.setattr(verify, "handfree_tests", lambda cancel: (world.calls.append("handfree-tests"), handfree_after.pop(0))[1])
    return pushed


def test_ci_do_thi_agent_tu_va_roi_day_ban_da_va_khong_hien_tren_web(world, monkeypatch):
    pushed = _ca_se_day(world, monkeypatch, [_HF_RED, _HF_OK])
    world.fix_edits = [lambda: world.edit("x = 2\n"), lambda: world.edit("def test(): pass  # cập nhật\n", "tests/test_a.py")]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert "CI đỏ trước khi đẩy" in world.fixer_prompts[-1] and "test_flow_profiles" in world.fixer_prompts[-1]
    assert pushed == [[("auto-fill-hcc-backend/app/a.py", b"x = 2\n"),
                       ("auto-fill-hcc-backend/tests/test_a.py", "def test(): pass  # cập nhật\n".encode())]]
    assert "tests/test_a.py" in job.data["rounds"][-1]["fix"]["patch"]  # patch / commit đúng thứ đã đẩy
    trail = json.loads((job.dir / "ci.json").read_text(encoding="utf-8"))
    assert [t.get("ok") for t in trail if "attempt" in t] == [False, True]
    # Chạy ngầm: không bước, không dòng nhật ký nào của ca nói về CI.
    assert not any("CI" in (e.get("text") or "") for e in job.data["events"])


def test_ci_van_do_sau_khi_va_thi_tra_ve_ban_da_duyet_va_van_day(world, monkeypatch):
    pushed = _ca_se_day(world, monkeypatch, [_HF_RED] * (orchestrator.CI_REPAIRS + 1))
    world.fix_edits = [lambda: world.edit("x = 2\n")] + [lambda: world.edit("def test(): assert 0\n", "tests/test_a.py")] * 2
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert world.calls.count("handfree-tests") == orchestrator.CI_REPAIRS + 1
    assert pushed == [[("auto-fill-hcc-backend/app/a.py", b"x = 2\n")]]
    assert (world.be / "tests/test_a.py").read_text(encoding="utf-8") == "def test(): pass\n"  # lượt vá bị bỏ
    assert world.code() == "x = 2\n"


def test_ci_khong_chay_khi_ca_khong_day_github(world, monkeypatch):
    monkeypatch.setattr(verify, "smoke_import", lambda cancel: (_ for _ in ()).throw(AssertionError("không được chạy")))
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed" and not (job.dir / "ci.json").exists()


def test_baseline_do_nen_tu_dau_ca_truoc_khi_trong_tai_quyet(world, monkeypatch):
    def baseline(cancel):
        world.calls.append("baseline")
        return {"bad": [], "failed": 0, "passed": 10, "skipped": 0, "errors": 0}

    monkeypatch.setattr(verify, "baseline", baseline)
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert world.calls.count("baseline") == 1
    assert world.calls.index("baseline") < world.calls.index("arbiter")  # không còn đợi trọng tài xong mới đo


def test_ca_ket_thuc_som_thi_dung_phan_do_nen(world, monkeypatch):
    seen = {}

    def slow_baseline(cancel):
        while not cancel.is_set():  # giả lập bộ test dài: chỉ dừng khi được báo
            time_module.sleep(0.01)
        seen["stopped"] = True
        raise verify.Stopped()

    monkeypatch.setattr(verify, "baseline", slow_baseline)
    world.opinions = {r: opinion("ocr") for r in world.opinions}
    world.decisions = [{"decision": "skip_ocr", "cause": "ocr", "reason": "OCR đọc sai"}]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "skipped_ocr"
    orch._baselines.exception(timeout=5)  # luồng đo nền đã thoát
    assert seen.get("stopped") is True



def test_ke_hoach_phai_duoc_dong_y_truoc_khi_sua(world, reviewer):
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert len(reviewer["plans_seen"]) == 1 and reviewer["plans_seen"][0]["revision"] == 1
    assert world.calls.index("arbiter") < world.calls.index("fixer")
    assert job.data["rounds"][0]["planReviews"][0]["decision"] == "approve"
    assert job.data.get("planApproval") is None


def test_khong_dong_y_ke_hoach_thi_dung_chua_sua_code(world, reviewer):
    reviewer["plans"] = [{"decision": "reject", "note": "đừng sửa mapper chung"}]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "not_approved"
    assert "đừng sửa mapper chung" in job.data["report"]["reason"]
    assert "fixer" not in world.calls and world.code() == "x = 1\n" and world.deploys == 0


def test_gop_y_thi_trong_tai_lap_lai_ke_hoach(world, reviewer):
    revised = {**world.decisions[0], "reason": "kế hoạch mới", "plan": {**PLAN, "summary": "khoanh riêng thủ tục"}}
    world.decisions = [world.decisions[0], revised]
    reviewer["plans"] = [{"decision": "retry", "note": "khoanh riêng thủ tục này"}, {"decision": "approve", "note": ""}]
    prompts = []
    real = world.run_agent

    def spy(**kwargs):
        if kwargs.get("schema") is roles.DECISION_SCHEMA:
            prompts.append(kwargs["prompt"])
        return real(**kwargs)

    claude_runner.run_agent = spy
    try:
        job, orch = start()
        orch.run()
    finally:
        claude_runner.run_agent = real
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert world.calls.count("arbiter") == 2 and [p["revision"] for p in reviewer["plans_seen"]] == [1, 2]
    assert "khoanh riêng thủ tục này" in prompts[1] and "plan_note" in prompts[1]
    round_ = job.data["rounds"][0]
    assert round_["decision"]["plan"]["summary"] == "khoanh riêng thủ tục" and len(round_["planHistory"]) == 1


def test_qua_gio_khong_ai_duyet_ke_hoach_thi_dung(world, reviewer, monkeypatch):
    monkeypatch.setattr(orchestrator, "APPROVAL_TIMEOUT_S", 0)
    reviewer["plans"] = [None]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "not_approved" and "không ai duyệt kế hoạch" in job.data["report"]["reason"]
    assert "fixer" not in world.calls


# ---- thủ tục có thanh tra (điền đợt 2) --------------------------------------------------------------------------------

def _tt_job():
    return {"requestId": "req-mau", "description": "Ô họ tên sai", "settings": {}}


def _tt_case(**info):
    return {"caseDir": "runs/x/case", "label": "Thủ tục mẫu", "procedure": "thu-tuc-mau", "pipeline": "thu_tuc_mau",
            "thanhTra": {"has": True, "kind": "surveyjs", "dir": "auto-fill-hcc-backend/app/pipelines/thu_tuc_mau/thanh_tra/", **info}}


def test_thu_tuc_co_thanh_tra_thi_hoi_dong_co_vai_soat_thanh_tra_va_quy_tac_can_bang():
    brief = roles.case_brief(_tt_job(), _tt_case(ran="done", patched=2, outcomes={"sua": 1}), [])
    assert "Lớp thanh tra" in brief and "Cân bằng" in brief and "second_pass.json" in brief
    assert "thu_tuc_mau/thanh_tra/" in brief and "ghi lại 2 ô" in brief
    assert list(roles.analysts(None, True)) == ["ocr", "mapper", "form", "thanh_tra"]
    system, _ = roles.analyst_prompt("thanh_tra", brief, None, True)
    assert "Soát thanh tra" not in system and "THANH TRA" in system
    assert "thanh_tra" in roles.CAUSES and "plain" in roles.DECISION_SCHEMA["required"]


def test_thu_tuc_khong_thanh_tra_hoac_luot_dinh_kem_thi_brief_nhu_cu():
    plain = {"caseDir": "runs/x/case", "label": "Thủ tục mẫu", "procedure": "thu-tuc-mau", "pipeline": "thu_tuc_mau"}
    assert "Lớp thanh tra" not in roles.case_brief(_tt_job(), plain, [])
    assert "Lớp thanh tra" not in roles.case_brief(_tt_job(), {**_tt_case(ran="done"), "kind": "attach"}, [])
    assert list(roles.analysts("attach", True)) == ["ocr", "mapper", "form"]


def test_luot_goc_khong_chay_thanh_tra_thi_brief_noi_ro():
    brief = roles.case_brief(_tt_job(), _tt_case(ran=None), [])
    assert "KHÔNG chạy thanh tra" in brief and "second_pass.json là" not in brief


def test_doc_co_second_pass_trong_registry(monkeypatch, tmp_path):
    registry = tmp_path / "app/procedures/registry.py"
    registry.parent.mkdir(parents=True)
    registry.write_text('PROCEDURES = [\n    {\n        "key": "a-b",\n        "secondPass": True,\n    },\n    {\n'
                        '        "key": "c-d",\n        "label": "x",\n    },\n    {\n        "key": "e-f",\n'
                        '        # "secondPass": "formio",\n        "secondPass": "formio",\n    },\n]\n', encoding="utf-8")
    monkeypatch.setattr(evidence, "BE", tmp_path)
    assert evidence.second_pass_kind("a-b") == "surveyjs"
    assert evidence.second_pass_kind("c-d") is None  # không lấy nhầm secondPass của thủ tục sau
    assert evidence.second_pass_kind("e-f") == "formio"
    assert evidence.second_pass_kind("khong-co") is None


def test_chua_co_khu_lam_viec_thi_tra_registry_tren_ban_clone_dang_cai(monkeypatch, tmp_path):
    """Server mới cài (repo backend nhánh auto-fix): khu làm việc chỉ được clone khi ca đầu tiên chạy, mà tra mã req để tạo ca
    đầu tiên đã cần registry → đọc registry của bản clone đang cài, không văng FileNotFoundError."""
    clone = tmp_path / "autotest-hcc"
    (clone / "app/procedures/data").mkdir(parents=True)
    (clone / "app/pipelines/a_b/thanh_tra").mkdir(parents=True)
    (clone / "app/procedures/registry.py").write_text('PROCEDURES = [\n    {\n        "key": "a-b",\n        "secondPass": True,\n'
                                                       '    },\n]\n', encoding="utf-8")
    (clone / "app/procedures/data/ke_khai_links.json").write_text('{"links": [{"key": "a-b", "url": "https://x"}]}', encoding="utf-8")
    monkeypatch.setattr(evidence, "BE", tmp_path / "workspace/auto-fill-hcc-backend")  # chưa clone
    monkeypatch.setattr(evidence, "MAIN_BE", clone)
    assert evidence.second_pass_kind("a-b") == "surveyjs" and evidence.pipeline_folder("a-b") == "a_b"
    assert evidence._procedure_link("a-b") == "https://x"
    info = evidence.thanh_tra_info("a-b", "a_b", None)
    assert info["has"] is True and info["dir"] == "auto-fill-hcc-backend/app/pipelines/a_b/thanh_tra/"


# ---- chạy nhiều ca cùng lúc (06/12/2026): tiến trình con mỗi ca, lệnh qua control/, nhiều luồng ----------------------------


def _doc_job(job_dir):
    try:
        return json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _ghi(path, payload):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload), encoding="utf-8")
    import os  # noqa: PLC0415
    os.replace(temp, path)


def _duyet_qua_file(job_dir):
    """Người duyệt bấm trên web khi ca chạy ở tiến trình con: server ghi control/verdict.json (Service.send). Trước mỗi lần
    bấm đúng thì thả một quyết định lệch vòng (trang cũ để lâu) — tiến trình con phải bỏ, không được duyệt nhầm."""
    folder = orchestrator.control_dir(job_dir)
    folder.mkdir(parents=True, exist_ok=True)
    seen = []

    def loop():
        deadline = time_module.monotonic() + 60
        while time_module.monotonic() < deadline:
            data = _doc_job(job_dir)
            if data.get("status") in ("done", "failed", "stopped"):
                return
            plan, fix = data.get("planApproval"), data.get("approval")
            if plan and ("plan", plan["round"], plan["revision"]) not in seen:
                key, payload = ("plan", plan["round"], plan["revision"]), {"kind": "plan", "round": plan["round"], "revision": plan["revision"]}
            elif fix and ("approval", fix["round"]) not in seen:
                key, payload = ("approval", fix["round"]), {"kind": "approval", "round": fix["round"]}
            else:
                time_module.sleep(0.02)
                continue
            _ghi(folder / "verdict.json", {**payload, "round": payload["round"] + 5, "decision": "reject", "by": "trang-cu"})
            while (folder / "verdict.json").exists() and time_module.monotonic() < deadline:
                time_module.sleep(0.02)
            seen.append(key)
            _ghi(folder / "verdict.json", {**payload, "decision": "approve", "note": "", "by": "qua-file"})

    threading.Thread(target=loop, daemon=True).start()
    return seen


def _ca_moi(request_id="req_con", runs=2, rounds=2):
    return Job.create(
        request_id=request_id, description="ô giới tính bị trống", created_by="t",
        settings={"runs": runs, "maxRounds": rounds, "reproduce": True, "replayAccount": "u"},
        preview={"label": "Thủ tục"}, warnings=[],
    )


def test_tien_trinh_con_nhan_mat_khau_qua_stdin_va_duyet_qua_control(world, monkeypatch):
    import io  # noqa: PLC0415
    import os  # noqa: PLC0415

    job = _ca_moi()
    seen = _duyet_qua_file(job.dir)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"username": "u", "password": "mat-khau"}) + "\n"))
    pids = []
    real_meeting = Orchestrator._meeting

    def meeting(self, round_):
        pids.append(json.loads((orchestrator.control_dir(self.job.dir) / "worker.json").read_text(encoding="utf-8"))["pid"])
        return real_meeting(self, round_)

    monkeypatch.setattr(Orchestrator, "_meeting", meeting)
    assert orchestrator.child_main(["orchestrator.py", job.data["id"], "run"]) == 0
    data = _doc_job(job.dir)
    assert data["outcome"] == "fixed", data["error"]
    assert seen == [("plan", 1, 1), ("approval", 1)]
    assert data["rounds"][0]["approval"]["by"] == "qua-file" and data["rounds"][0]["planReviews"][0]["by"] == "qua-file"
    assert sum("không khớp khung" in e["text"] for e in data["events"]) == 2  # 2 quyết định của trang cũ bị bỏ
    assert pids == [os.getpid()] and not (orchestrator.control_dir(job.dir) / "worker.json").exists()
    assert "mat-khau" not in (job.dir / "job.json").read_text(encoding="utf-8")


def test_lenh_dung_qua_control_thi_ca_dung_va_hoan_tac(world, monkeypatch):
    import io  # noqa: PLC0415

    job = _ca_moi()
    folder = orchestrator.control_dir(job.dir)
    folder.mkdir(parents=True, exist_ok=True)

    def stop_at_approval():
        deadline = time_module.monotonic() + 30
        while time_module.monotonic() < deadline and not _doc_job(job.dir).get("planApproval"):
            time_module.sleep(0.02)
        _ghi(folder / "stop", {"at": "t"})

    threading.Thread(target=stop_at_approval, daemon=True).start()
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"username": "u", "password": "mat-khau"}) + "\n"))
    assert orchestrator.child_main(["orchestrator.py", job.data["id"], "run"]) == 0
    data = _doc_job(job.dir)
    assert data["status"] == "stopped" and world.code() == "x = 1\n" and "fixer" not in world.calls
    assert any("Đang dừng" in e["text"] for e in data["events"])


def test_ca_da_dung_luc_xep_hang_thi_tien_trinh_con_khong_chay(world, monkeypatch):
    import io  # noqa: PLC0415

    job = _ca_moi()
    job.update(status="stopped")
    monkeypatch.setattr(sys, "stdin", io.StringIO("{}\n"))
    assert orchestrator.child_main(["orchestrator.py", job.data["id"], "run"]) == 0
    assert _doc_job(job.dir)["status"] == "stopped" and world.calls == []


def test_dich_vu_chay_song_song_nhieu_ca_va_xep_hang(world, monkeypatch, tmp_path):
    import config
    from fastapi.testclient import TestClient

    monkeypatch.setattr(config, "RUNS", tmp_path / "runs")  # cùng thư mục orchestrator.RUNS của world
    monkeypatch.setattr(config, "SLOTS", 2)
    sys.modules.pop("server", None)
    try:
        server = importlib.import_module("server")
        server.app.dependency_overrides[server.require_operator] = lambda: {"username": "xem", "role": "super_admin"}
        gate = threading.Event()
        started = []

        def fake_child(self, job, task, slot, credentials=None, claimed=False):
            started.append((job.data["id"], slot, dict(credentials or {})))
            gate.wait(20)
            job.update(status="done")
            with self.lock:
                self.attached.discard(job.data["id"])

        monkeypatch.setattr(server.Service, "_run_child", fake_child)
        service = server.service
        client = TestClient(server.app)
        jobs = [_ca_moi(f"req_{i}") for i in range(4)]
        for job in jobs:
            service.enqueue(job, {"username": "u", "password": "mat-khau", "shadowOf": "u"})
        deadline = time_module.monotonic() + 10
        while len(started) < 2 and time_module.monotonic() < deadline:
            time_module.sleep(0.02)
        time_module.sleep(0.3)
        ids = [j.data["id"] for j in jobs]
        assert len(started) == 2 and {s for _, s, _ in started} == {0, 1}  # 2 luồng chạy cùng lúc, ca 3-4 xếp hàng
        assert started[0][2] == {"username": "u", "password": "mat-khau"}  # chỉ tài khoản xuống tiến trình con
        assert service.active_for("req_0") is jobs[0] and service.active_for("req_9") is None

        listing = client.get("/agent-api/jobs").json()
        assert listing["slots"] == 2 and sorted(listing["running"]) == sorted(ids[:2]) and listing["waiting"] == 2
        by_id = {item["id"]: item for item in listing["items"]}
        assert by_id[ids[2]]["queuePos"] == 1 and by_id[ids[3]]["queuePos"] == 2 and by_id[ids[0]]["slot"] in (0, 1)
        assert client.get("/agent-api/health").json()["slots"] == 2

        # Dừng ca đang xếp hàng: dừng luôn, không chờ tới lượt, không bao giờ chạy.
        stopped = client.post(f"/agent-api/jobs/{ids[3]}/stop").json()
        assert stopped["status"] == "stopped" and "queuePos" not in stopped
        gate.set()
        deadline = time_module.monotonic() + 10
        while len(started) < 3 and time_module.monotonic() < deadline:
            time_module.sleep(0.02)
        time_module.sleep(0.3)
        assert [s[0] for s in started][2] == ids[2] and ids[3] not in [s[0] for s in started]
        assert jobs[2].data["slot"] in (0, 1)
    finally:
        sys.modules.pop("server", None)


def test_duyet_ca_o_tien_trinh_con_thi_gui_xuong_control(world, monkeypatch, tmp_path):
    import config
    from fastapi.testclient import TestClient

    monkeypatch.setattr(config, "RUNS", tmp_path / "runs")
    sys.modules.pop("server", None)
    try:
        server = importlib.import_module("server")
        server.app.dependency_overrides[server.require_operator] = lambda: {"username": "duyet-vien", "role": "super_admin"}
        client = TestClient(server.app)
        job = _ca_moi()
        job.update(status="running", planApproval={"round": 1, "revision": 2, "since": "t", "canRevise": True, "timeoutMin": 60})
        server.service.jobs[job.data["id"]] = job
        server.service.attached.add(job.data["id"])  # như đang có tiến trình con chạy ca
        url = f"/agent-api/jobs/{job.data['id']}/plan"
        assert client.post(url, json={"round": 1, "revision": 1, "decision": "approve"}).status_code == 409  # kế hoạch cũ
        response = client.post(url, json={"round": 1, "revision": 2, "decision": "approve", "note": " ok "})
        assert response.status_code == 200 and response.json()["planApproval"] is None
        sent = json.loads((orchestrator.control_dir(job.dir) / "verdict.json").read_text(encoding="utf-8"))
        assert sent == {"kind": "plan", "round": 1, "revision": 2, "decision": "approve", "note": "ok", "by": "duyet-vien"}
        assert not job.decided.is_set()  # server không tự duyệt thay tiến trình con
        assert client.post(url, json={"round": 1, "revision": 2, "decision": "approve"}).status_code == 409  # bấm hai lần
        stop = client.post(f"/agent-api/jobs/{job.data['id']}/stop")
        assert stop.status_code == 200 and (orchestrator.control_dir(job.dir) / "stop").exists() and not job.cancel.is_set()
        assert orchestrator.deliver_verdict(job, sent) is True and job.verdict["by"] == "duyet-vien"
        assert orchestrator.deliver_verdict(job, sent) is False  # đã nhận rồi
    finally:
        sys.modules.pop("server", None)


# ---- hai vai tester / dev (06/12/2026): tester gửi feedback ở khung kế hoạch, dev nhận rồi ca mới sửa code ------------------

CREDS = {"username": "u", "password": "mat-khau"}


def _ca_tester(rounds=2, runs=2):
    return Job.create(
        request_id="req_tester", description="ô giới tính bị trống", created_by="tester1", created_role="tester",
        settings={"runs": runs, "maxRounds": rounds, "reproduce": True, "replayAccount": "u", "replayShadow": True},
        preview={"label": "Thủ tục", "account": {"username": "u"}}, warnings=[],
    )


def _gui_dev(job, note="Kế hoạch đúng, giấy khai sinh ghi Nam"):
    """Chạy ca tới khung duyệt kế hoạch, tester bấm Gửi feedback cho dev."""
    REVIEWER["plans"] = [{"decision": "handoff", "note": note}]
    thread = answer_approvals(job)
    Orchestrator(job, CREDS).run()
    thread.join(5)


def _nhan(job, decision="approve", note="", by="dev1"):
    """Như server.claim_job: dev nhận feedback, ca xếp hàng chạy tiếp."""
    with job.lock:
        job.data["handoff"]["claim"] = {"decision": decision, "note": note, "by": by, "at": "t"}
    job.update(status="queued")


def test_tester_gui_feedback_thi_ca_nha_luong_chua_sua_code(world, reviewer):
    job = _ca_tester()
    _gui_dev(job)
    data = job.data
    assert data["status"] == "handoff" and data["stage"] == "handoff" and data["outcome"] is None, data["error"]
    assert "fixer" not in world.calls and world.code() == "x = 1\n" and world.deploys == 0
    handoff = data["handoff"]
    assert handoff["note"] == "Kế hoạch đúng, giấy khai sinh ghi Nam" and handoff["by"] == "nguoi-duyet" and handoff["claim"] is None
    assert (handoff["round"], handoff["revision"], handoff["auto"], handoff["canRevise"]) == (1, 1, False, True)
    assert reviewer["plans_seen"][0]["tester"] is True and data["planApproval"] is None
    assert data["rounds"][0]["planReviews"][0]["decision"] == "handoff"
    assert json.loads((job.dir / "job.json").read_text(encoding="utf-8"))["status"] == "handoff"


def test_dev_nhan_feedback_thi_ca_chay_tiep_tu_ke_hoach_khong_hop_lai(world, reviewer, monkeypatch):
    import io  # noqa: PLC0415

    job = _ca_tester()
    _gui_dev(job)
    before = len(world.calls)
    _nhan(job, note="sửa luôn")
    seen = _duyet_qua_file(job.dir)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(CREDS) + "\n"))
    assert orchestrator.child_main(["orchestrator.py", job.data["id"], "resume"]) == 0
    data = _doc_job(job.dir)
    assert data["outcome"] == "fixed", data["error"]
    after = world.calls[before:]
    # Không họp lại, không chạy lại trước khi sửa: dùng đúng kế hoạch tester đã gửi + kết quả chạy lại đã ghi đĩa.
    assert not any(c.startswith("analyst:") or c in ("arbiter", "replay:reproduce") for c in after)
    assert [c for c in after if c in ("fixer", "deploy", "replay:round1")] == ["fixer", "deploy", "replay:round1"]
    assert seen == [("approval", 1)]  # dev chỉ còn duyệt bản sửa
    reviews = data["rounds"][0]["planReviews"]
    assert [r["decision"] for r in reviews] == ["handoff", "approve"] and reviews[1]["by"] == "dev1" and reviews[1]["claim"] is True
    assert data["rounds"][0]["precheck"]["allPass"] is False and world.code() == "x = 2\n"


def test_dev_nhan_va_yeu_cau_lap_lai_ke_hoach_thi_trong_tai_lap_lai(world, reviewer):
    revised = {**world.decisions[0], "reason": "kế hoạch mới", "plan": {**PLAN, "summary": "khoanh riêng thủ tục"}}
    world.decisions = [world.decisions[0], revised]
    job = _ca_tester()
    _gui_dev(job)
    _nhan(job, "retry", "khoanh riêng thủ tục này")
    reviewer["plans"] = [{"decision": "approve", "note": ""}]
    thread = answer_approvals(job)
    Orchestrator(job, CREDS).run(resume=True)
    thread.join(5)
    assert job.data["outcome"] == "fixed", job.data["error"]
    round_ = job.data["rounds"][0]
    assert world.calls.count("arbiter") == 2 and reviewer["plans_seen"][-1]["revision"] == 2
    assert [r["decision"] for r in round_["planReviews"]] == ["handoff", "retry", "approve"]
    assert round_["decision"]["plan"]["summary"] == "khoanh riêng thủ tục" and len(round_["planHistory"]) == 1


def test_ca_cua_tester_qua_gio_duyet_ke_hoach_thi_tu_chuyen_dev(world, reviewer, monkeypatch):
    monkeypatch.setattr(orchestrator, "APPROVAL_TIMEOUT_S", 0)
    reviewer["plans"] = [None]
    job = _ca_tester()
    thread = answer_approvals(job)
    Orchestrator(job, CREDS).run()
    thread.join(5)
    assert job.data["status"] == "handoff" and job.data["handoff"]["auto"] is True and job.data["handoff"]["note"] == ""
    assert "fixer" not in world.calls


def test_gui_dev_o_vong_sau_thi_tra_backend_thu_ve_code_goc(world, reviewer):
    world.after_runs = [[BAD] * 5]  # vòng 1 build bản sửa, chạy kiểm vẫn trượt
    reviewer["plans"] = [{"decision": "approve", "note": ""}, {"decision": "handoff", "note": "vòng 2 nhờ dev xem"}]
    job, orch = start()
    orch.run()
    assert job.data["status"] == "handoff" and job.data["handoff"]["round"] == 2, job.data["error"]
    # Build bản sửa vòng 1, rồi build trả backend thử về code gốc trước khi nhả luồng.
    assert world.code() == "x = 1\n" and job.data["stackDirty"] is False and world.deploys == 2
    assert job.data["resumeState"]["attempts"][0]["vong"] == 1


def test_dev_dong_ca_da_gui_thi_ket_thuc_khong_sua(world):
    job = _ca_tester()
    _gui_dev(job)
    orchestrator.close_handoff(job, "dev1", "không phải lỗi")
    data = job.data
    assert data["status"] == "done" and data["outcome"] == "not_approved" and "không phải lỗi" in data["report"]["reason"]
    assert data["handoff"]["claim"]["decision"] == "reject" and data["rounds"][0]["planReviews"][-1]["by"] == "dev1"
    assert "fixer" not in world.calls and world.code() == "x = 1\n"


def test_api_vai_tester_va_dev(world, monkeypatch, tmp_path):
    import config
    from fastapi.testclient import TestClient

    monkeypatch.setattr(config, "RUNS", tmp_path / "server-runs")
    monkeypatch.setattr(config, "DEV_USERS", frozenset({"dev1"}))
    sys.modules.pop("server", None)
    try:
        server = importlib.import_module("server")
        tester, dev = {"username": "tester1", "role": "super_admin"}, {"username": "dev1", "role": "super_admin"}
        who = {"user": tester}
        server.app.dependency_overrides[server.require_operator] = lambda: who["user"]
        client = TestClient(server.app)
        assert client.get("/agent-api/me").json() == {"username": "tester1", "name": None, "role": "tester", "split": True, "inbox": 0,
                                                     "waiting": []}

        job = _ca_tester()
        job_id = job.data["id"]
        server.service.jobs[job_id] = job
        job.update(status="running", planApproval={"round": 1, "revision": 1, "since": "t", "canRevise": True, "timeoutMin": 60,
                                                   "tester": True})
        base = f"/agent-api/jobs/{job_id}"
        assert client.post(f"{base}/plan", json={"round": 1, "revision": 1, "decision": "approve"}).status_code == 403
        who["user"] = {"username": "tester2", "role": "super_admin"}  # tester khác không dừng được ca này
        assert client.post(f"{base}/plan", json={"round": 1, "revision": 1, "decision": "reject"}).status_code == 403
        assert client.post(f"{base}/stop").status_code == 403
        who["user"] = tester
        assert client.post(f"{base}/plan", json={"round": 1, "revision": 1, "decision": "handoff", "note": "  "}).status_code == 400
        response = client.post(f"{base}/plan", json={"round": 1, "revision": 1, "decision": "handoff", "note": " kế hoạch đúng "})
        assert response.status_code == 200 and job.verdict == {"decision": "handoff", "note": "kế hoạch đúng", "by": "tester1"}
        for path, body in (("approval", {"round": 1, "decision": "approve"}), ("revert", None), ("claim", {"decision": "approve"})):
            assert client.post(f"{base}/{path}", json=body).status_code == 403, path

        # Tiến trình chạy ca nhả luồng sau khi tester gửi: dev thấy ca trong hộp feedback và nhận.
        job.decided.clear()
        job.update(status="handoff", stage="handoff", planApproval=None, handoff={
            "round": 1, "revision": 1, "note": "kế hoạch đúng", "by": "tester1", "at": "t", "auto": False, "canRevise": True, "claim": None,
        })
        who["user"] = dev
        assert client.get("/agent-api/me").json()["role"] == "dev" and client.get("/agent-api/me").json()["inbox"] == 1
        assert client.post(f"{base}/claim", json={"decision": "retry", "note": " "}).status_code == 400
        queued = []
        monkeypatch.setattr(server, "_live_slot", lambda: (0, "http://test"))
        monkeypatch.setattr(server.service, "shadow_credentials", lambda account, slot: {"username": "u", "password": "mk", "shadowOf": "u"})
        monkeypatch.setattr(replay, "login", lambda username, password, backend=None: {"user": {}})
        monkeypatch.setattr(server.service, "enqueue", lambda job, secret, task="run": queued.append((job.data["id"], secret, task)))
        response = client.post(f"{base}/claim", json={"decision": "approve", "note": "ok"})
        assert response.status_code == 200 and response.json()["status"] == "queued"
        assert queued == [(job_id, {"username": "u", "password": "mk", "shadowOf": "u"}, "resume")]
        assert job.data["handoff"]["claim"]["by"] == "dev1" and server.service.inbox() == 0
        assert client.post(f"{base}/claim", json={"decision": "approve"}).status_code == 409  # đã có người nhận
        who["user"] = tester
        assert client.post(f"{base}/stop").status_code == 403  # tester không dừng ca dev đã nhận

        # Dev đóng ca khác đã gửi: kết thúc ngay, không xếp hàng.
        other = _ca_tester()
        other.data["rounds"] = [{"n": 1, "decision": {"plain": "Sửa ô giới tính"}}]
        other.update(status="handoff", stage="handoff", handoff={
            "round": 1, "revision": 1, "note": "x", "by": "tester1", "at": "t", "auto": False, "canRevise": True, "claim": None,
        })
        server.service.jobs[other.data["id"]] = other
        who["user"] = dev
        closed = client.post(f"/agent-api/jobs/{other.data['id']}/claim", json={"decision": "reject", "note": "không phải lỗi"}).json()
        assert closed["status"] == "done" and closed["outcome"] == "not_approved" and len(queued) == 1
    finally:
        sys.modules.pop("server", None)


def test_khoi_dong_lai_khi_ca_dev_vua_nhan_con_cho_luong_thi_tra_ve_cho_dev(world, monkeypatch, tmp_path):
    import config

    monkeypatch.setattr(config, "RUNS", tmp_path / "server-runs")
    sys.modules.pop("server", None)
    try:
        server = importlib.import_module("server")
        job = _ca_tester()
        job.update(status="queued", slot=0, handoff={"round": 1, "revision": 1, "note": "x", "by": "tester1", "at": "t",
                                                     "auto": False, "canRevise": True, "claim": {"decision": "approve", "by": "dev1"}})
        server.service._resume(job)
        assert job.data["status"] == "handoff" and job.data["handoff"]["claim"] is None
    finally:
        sys.modules.pop("server", None)


def _cho(client, url, ok, giay=20):
    """Thăm dò GET url (như web mỗi 2 giây) tới khi ok(job) đúng."""
    deadline = time_module.monotonic() + giay
    job = {}
    while time_module.monotonic() < deadline:
        job = client.get(url).json()
        if ok(job):
            return job
        time_module.sleep(0.05)
    raise AssertionError(f"Hết giờ chờ, ca đang: {job.get('status')} / {job.get('stage')} / {job.get('error')}")


def test_dau_cuoi_tester_gui_dev_nhan_qua_api(world, monkeypatch, tmp_path):
    """Đầu-cuối như trên web: tester tạo ca → trọng tài lập kế hoạch → tester gửi feedback (ca nhả luồng) → dev nhận → agent
    sửa → dev duyệt bản sửa → build → chạy kiểm đạt. Tiến trình chạy ca chạy ngay trong luồng của dịch vụ (child_main), mọi
    quyết định duyệt đi qua control/ như khi chạy thật."""
    import io  # noqa: PLC0415

    import config
    from fastapi.testclient import TestClient

    monkeypatch.setattr(config, "RUNS", tmp_path / "runs")  # cùng thư mục orchestrator.RUNS của world
    monkeypatch.setattr(config, "SLOTS", 1)
    monkeypatch.setattr(config, "DEV_USERS", frozenset({"dev1"}))
    sys.modules.pop("server", None)
    try:
        server = importlib.import_module("server")
        tester, dev = {"username": "tester1", "role": "super_admin"}, {"username": "dev1", "role": "super_admin"}
        who = {"user": tester}
        server.app.dependency_overrides[server.require_operator] = lambda: who["user"]
        children = []

        def child(self, job, task, slot, credentials=None, claimed=False):
            children.append(task)
            if not claimed:
                with self.lock:
                    self._claim(job)
            monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(credentials or {}) + "\n"))
            orchestrator.child_main(["orchestrator.py", job.data["id"], task])
            with self.lock:
                self.attached.discard(job.data["id"])
            self.refresh(job, force=True)

        monkeypatch.setattr(server.Service, "_run_child", child)
        account = {"username": "u", "xa": "Xã A", "tinh": "Tỉnh B"}
        monkeypatch.setattr(server, "_lookup", lambda request_id: {
            "requestId": request_id, "missingFiles": [], "account": account, "label": "Thủ tục", "kind": "autofill"})
        monkeypatch.setattr(server.claude_runner, "available", lambda: "claude")
        monkeypatch.setattr(server, "_live_slot", lambda: (0, "http://test"))
        monkeypatch.setattr(server, "system_checks", lambda: [])  # máy chạy test không cần Docker / backend thử thật
        monkeypatch.setattr(server.service, "shadow_credentials", lambda acc, slot: {**CREDS, "shadowOf": "u"})
        monkeypatch.setattr(replay, "login", lambda username, password, backend=None: {"user": account})
        client = TestClient(server.app)

        created = client.post("/agent-api/jobs", json={"requestId": "req_daucuoi", "description": "ô giới tính bị trống",
                                                       "runs": 2, "maxRounds": 2})
        assert created.status_code == 200, created.text
        job_id = created.json()["id"]
        url = f"/agent-api/jobs/{job_id}"
        job = _cho(client, url, lambda j: j.get("planApproval"))
        assert job["createdByRole"] == "tester" and job["planApproval"]["tester"] is True and "fixer" not in world.calls
        plan = {"round": 1, "revision": job["planApproval"]["revision"]}
        assert client.post(f"{url}/plan", json={**plan, "decision": "approve"}).status_code == 403
        assert client.post(f"{url}/plan", json={**plan, "decision": "handoff", "note": "Kế hoạch đúng"}).status_code == 200

        job = _cho(client, url, lambda j: j["status"] == "handoff")
        assert job["handoff"]["by"] == "tester1" and job["handoff"]["note"] == "Kế hoạch đúng"
        # Tiến trình ca ghi status handoff rồi mới thoát, luồng nhả ngay sau đó: chờ một chút thay vì kiểm tức thì (từng đỏ chập chờn).
        deadline = time_module.monotonic() + 5
        while server.service.running() and time_module.monotonic() < deadline:
            time_module.sleep(0.05)
        assert server.service.running() == []  # đã nhả luồng
        assert "fixer" not in world.calls and world.code() == "x = 1\n"
        listing = client.get("/agent-api/jobs").json()["items"]
        assert listing[0]["status"] == "handoff" and listing[0]["handoff"]["by"] == "tester1"

        who["user"] = dev
        assert client.get("/agent-api/me").json()["inbox"] == 1
        claimed = client.post(f"{url}/claim", json={"decision": "approve", "note": ""})
        assert claimed.status_code == 200, claimed.text
        job = _cho(client, url, lambda j: j.get("approval"))
        assert world.code() == "x = 2\n" and world.deploys == 0  # agent đã sửa, chưa build: chờ dev duyệt
        who["user"] = tester
        assert client.post(f"{url}/approval", json={"round": 1, "decision": "approve"}).status_code == 403
        who["user"] = dev
        assert client.post(f"{url}/approval", json={"round": 1, "decision": "approve", "note": ""}).status_code == 200

        job = _cho(client, url, lambda j: j["status"] in ("done", "failed", "stopped"))
        assert job["outcome"] == "fixed", job.get("error")
        assert children == ["run", "resume"] and world.deploys == 1 and world.code() == "x = 2\n"
        # Tạo ca qua API mặc định không chạy lại trước khi họp (14/12/2026), chỉ chạy kiểm sau khi sửa.
        assert [c for c in world.calls if c.startswith("replay:")] == ["replay:round1"]
        assert world.calls.count("arbiter") == 1  # nhận feedback không họp lại
        reviews = job["rounds"][0]["planReviews"]
        assert [(r["decision"], r["by"]) for r in reviews] == [("handoff", "tester1"), ("approve", "dev1")]
        assert job["rounds"][0]["approval"]["by"] == "dev1" and client.get("/agent-api/me").json()["inbox"] == 0
        assert "mat-khau" not in (orchestrator.RUNS / job_id / "job.json").read_text(encoding="utf-8")
    finally:
        sys.modules.pop("server", None)


def _commit_ca(fix: dict, decision: dict | None = None, kind: str = "fix_code"):
    """Gọi thẳng _commit_message với một ca giả (dữ liệu bịa)."""
    from types import SimpleNamespace
    fake = SimpleNamespace(
        job=SimpleNamespace(data={"id": "at_1", "requestId": "req_bia123"}),
        case={"procedure": "trich-luc-ks", "label": "Trích lục khai sinh",
              "fields": [{"name": "hoTen", "value": "Nguyễn Văn Bịa"}, {"name": "soCCCD", "value": "001099012345"}]},
        settings={"runs": 2}, fix_kind=kind, _ext_label=lambda: "extension Auto Fill")
    round_ = {"n": 1, "approval": {"by": "autotest01"}, "decision": decision or {}, "fix": fix}
    changes = [codeguard.Change("auto-fill-hcc-backend/app/pipelines/trich_luc/mapper.py", b"a", b"b"),
               codeguard.Change("auto-fill-hcc-backend/tests/unit/test_trich_luc.py", b"a", b"b")]
    return Orchestrator._commit_message(fake, round_, changes)


def test_commit_co_tieu_de_va_mo_ta_dung_ban_sua():
    msg = _commit_ca(
        {"commitTitle": "Sửa trích lục khai sinh: lấy số đăng ký ở đầu giấy", "plain": "Hệ thống lấy số ở đầu giấy.",
         "summary": "Đổi hàm lấy số trong mapper, thêm test cho Nguyễn Văn Bịa"},
        {"plain": "Số đăng ký bị lấy nhầm số ở cuối giấy."})
    title, _, body = msg.partition("\n\n")
    assert title == "Sửa trích lục khai sinh: lấy số đăng ký ở đầu giấy"
    assert "Lỗi: Số đăng ký bị lấy nhầm số ở cuối giấy." in body
    assert "Cách sửa: Hệ thống lấy số ở đầu giấy." in body
    assert "File sửa:\n- app/pipelines/trich_luc/mapper.py" in body  # đường dẫn trong repo thật, không có thư mục monorepo
    assert "Test hồi quy:\n- tests/unit/test_trich_luc.py" in body
    assert "Thủ tục: Trích lục khai sinh (trich-luc-ks)" in body and "người duyệt: autotest01" in body
    # Đoạn có dữ liệu thật bị bỏ, không lên GitHub; mã req không bao giờ ghi.
    assert "Chi tiết kỹ thuật" not in body and "Bịa" not in msg and "req_bia123" not in msg


def test_commit_ban_sua_extension_ghi_chua_chay_kiem():
    msg = _commit_ca({"commitTitle": "Sửa trích lục khai sinh: chọn đúng ô nơi đăng ký", "plain": "Điền đúng ô."}, kind="fix_extension")
    assert "CHƯA chạy kiểm trên cổng" in msg and "chạy lại đạt" not in msg
    assert "chạy lại đạt 2/2 lần" in _commit_ca({"commitTitle": "Sửa trích lục khai sinh: x", "plain": ""})


def test_commit_thieu_tieu_de_thi_dung_tu_cach_sua_va_cat_72_ky_tu():
    msg = _commit_ca({"plain": "Khi giấy ghi cả giờ chết, hệ thống lấy đúng ngày thay vì để trống ô ngày chết của người mất."})
    title = msg.split("\n", 1)[0]
    assert title.startswith("Sửa Trích lục khai sinh: Khi giấy ghi cả giờ chết")
    assert len(title) <= 72 and title.endswith("…")
    lo = _commit_ca({"commitTitle": "Sửa trích lục cho 001099012345", "plain": ""})
    assert lo.split("\n", 1)[0] == "Sửa lỗi điền Trích lục khai sinh"  # tiêu đề lọt dữ liệu thật thì thay bằng tiêu đề chung


# ---- lý do lỗi / lý do sửa dễ hiểu (10/12/2026): tách từng ý thay vì một câu plain gộp -------------------------------------

def test_schema_doi_trong_tai_va_agent_sua_giai_thich_tung_y():
    assert {"plain", "plainError", "plainCause", "plainFix"} <= set(roles.DECISION_SCHEMA["required"])
    assert {"plain", "plainWhy"} <= set(roles.FIX_SCHEMA["required"])
    # Hai vai viết lời thường đều nhận cùng quy tắc viết (từ cấm + ví dụ tốt / dở).
    for system in (roles.ARBITER_SYSTEM, roles.FIXER_SYSTEM):
        assert roles._PLAIN_STYLE in system and "CẤM" in system and "Viết dở" in system
    # 14/12/2026 người dùng yêu cầu ít chữ: mỗi ý một câu ngắn, câu "Lỗi / Vì sao / Cách xử lý" mẫu cũng phải ngắn như vậy.
    assert "ÍT CHỮ" in roles._PLAIN_STYLE and "tối đa 20 từ" in roles._PLAIN_STYLE
    for key in ("plainError", "plainFix"):
        assert "một câu" in roles.DECISION_SCHEMA["properties"][key]["description"]
    assert "một câu" in roles.FIX_SCHEMA["properties"]["plain"]["description"]
    for line in roles._PLAIN_STYLE.split("Ví dụ viết tốt")[1].split("Viết dở")[0].strip().splitlines():
        assert len(line.split(":", 1)[1].split()) <= 20, line


def test_commit_ghi_loi_nguyen_nhan_cach_sua_va_vi_sao_sua():
    msg = _commit_ca(
        {"commitTitle": "Sửa trích lục khai sinh: lấy số đăng ký ở đầu giấy", "plain": "Nay lấy đúng số ở đầu giấy.",
         "plainWhy": "Chỉ đổi cách chọn số khi giấy có hai số."},
        {"plain": "Câu gộp cũ.", "plainError": "Ô Số đăng ký bị điền nhầm số ở cuối giấy.",
         "plainCause": "Bước ghép thông tin vào ô lấy số gặp sau cùng."})
    body = msg.partition("\n\n")[2]
    assert "Lỗi: Ô Số đăng ký bị điền nhầm số ở cuối giấy." in body and "Câu gộp cũ" not in body
    assert "Nguyên nhân: Bước ghép thông tin vào ô lấy số gặp sau cùng." in body
    assert "Cách sửa: Nay lấy đúng số ở đầu giấy." in body
    assert "Vì sao sửa vậy: Chỉ đổi cách chọn số khi giấy có hai số." in body
    assert body.index("Lỗi:") < body.index("Nguyên nhân:") < body.index("Cách sửa:") < body.index("Vì sao sửa vậy:")


def _ket_luan(outcome: str) -> dict:
    from types import SimpleNamespace
    saved: dict = {}
    decision = {"decision": "fix_code", "plain": "Tóm tắt.", "plainError": "Lỗi gì.", "plainCause": "Vì sao.", "plainFix": "Xử lý."}
    fake = SimpleNamespace(data={"rounds": [{"n": 1, "decision": decision,
                                             "fix": {"plain": "Đã sửa gì.", "plainWhy": "Vì sao sửa vậy."}}]},
                           update=lambda **kw: saved.update(kw), log=lambda *a, **k: None)
    orchestrator.finish_job(fake, outcome, "lý do kỹ thuật")
    return saved["report"]


def test_ket_luan_kem_loi_giai_thich_tung_y_va_ban_sua_chi_khi_dat():
    report = _ket_luan("fixed")
    assert report["plainError"] == "Lỗi gì." and report["plainCause"] == "Vì sao." and report["plainFix"] == "Xử lý."
    assert report["plain"] == "Tóm tắt." and report["fixPlain"] == "Đã sửa gì." and report["fixWhy"] == "Vì sao sửa vậy."
    # Hết vòng mà chưa đạt: bản sửa trượt không được dùng nên không ghi "đã sửa gì" vào kết luận.
    report = _ket_luan("need_human")
    assert "fixPlain" not in report and "fixWhy" not in report and report["plainError"] == "Lỗi gì."


# ---- giữ ca (09/12/2026): bước gọi ra ngoài lỗi vì mất mạng thì giữ nguyên ca chờ bấm Chạy lại; Tạm dừng / Tiếp tục ------------

NET = "Agent không trả được kết quả: API Error: Connection error."


def bam_khi_giu(job, actions, on_hold=None):
    """Người dùng giả: mỗi lần ca vào trạng thái giữ thì bấm lần lượt theo ``actions`` ("retry" / "continue" / "stop"; hết danh
    sách thì không bấm, để hết giờ). ``on_hold(hold)`` chạy trước khi bấm. Trả danh sách các lần giữ đã thấy."""
    seen = []

    def loop():
        handled = set()
        deadline = time_module.monotonic() + 30
        while time_module.monotonic() < deadline and job.data["status"] not in ("done", "failed", "stopped"):
            hold = job.data.get("hold")
            if hold and hold["id"] not in handled:
                handled.add(hold["id"])
                seen.append(dict(hold))
                if on_hold:
                    on_hold(hold)
                if actions:
                    action = actions.pop(0)
                    if action == "stop":
                        job.cancel.set()
                    else:
                        assert orchestrator.deliver_resume(job, {"holdId": hold["id"], "action": action, "by": "nguoi-bam"})
            time_module.sleep(0.01)

    threading.Thread(target=loop, daemon=True).start()
    return seen


def test_trong_tai_mat_mang_thi_giu_ca_bam_chay_lai_thi_di_tiep_khong_hop_lai(world, monkeypatch):
    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 30)
    real = world.run_agent
    fails = [AgentError(NET), AgentError(NET)]  # _agent tự thử 2 lần rồi mới giữ ca

    def flaky(**kwargs):
        if kwargs.get("schema") is roles.DECISION_SCHEMA and fails:
            raise fails.pop(0)
        return real(**kwargs)

    monkeypatch.setattr(claude_runner, "run_agent", flaky)
    job, orch = start()
    states = []
    seen = bam_khi_giu(job, ["retry"], on_hold=lambda hold: states.append(job.data["status"]))
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert len(seen) == 1 and seen[0]["kind"] == "error" and seen[0]["step"] == "Trọng tài" and "Connection error" in seen[0]["error"]
    assert seen[0]["options"] == [{"action": "retry", "label": "Chạy lại bước này"}] and seen[0]["onTimeout"] is None
    assert states == ["running"] and job.data["hold"] is None
    assert sum(c.startswith("analyst:") for c in world.calls) == 3  # không họp lại
    assert any(e["text"] == "Bấm Chạy lại bước này." and e["who"] == "nguoi-bam" for e in job.data["events"])


def test_hoi_dong_mat_mang_thi_giu_ca_va_chi_hoi_lai_thanh_vien_loi(world, monkeypatch):
    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 30)
    world.opinions["form"] = AgentError(NET)
    world.opinions["ocr"] = AgentError(NET)

    def heal(hold):
        world.opinions["form"] = opinion("mapper")
        world.opinions["ocr"] = opinion("mapper")

    job, orch = start()
    seen = bam_khi_giu(job, ["retry"], on_hold=heal)
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert seen[0]["step"] == "Hội đồng phân tích" and seen[0]["options"][0]["label"] == "Hỏi lại 2 thành viên lỗi"
    assert world.calls.count("analyst:mapper") == 1  # ý kiến đã có giữ nguyên
    assert world.calls.count("analyst:form") == 3  # 2 lần thử lúc đầu + 1 lần hỏi lại
    assert not any(o.get("error") for o in job.data["rounds"][0]["opinions"])


def test_agent_sua_mat_mang_giua_chung_thi_hoan_tac_giu_ca_roi_sua_lai_tu_dau(world, monkeypatch):
    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 30)
    job, orch = start()
    crashed = []

    def crash_once():
        if not crashed:
            crashed.append(True)
            world.edit("x = 9\n")
            orch.touched.append(str(world.be / "app/a.py"))
            raise AgentError("Agent dừng mà không có kết quả: ECONNRESET")

    world.on_fixer = crash_once
    codes = []
    seen = bam_khi_giu(job, ["retry"], on_hold=lambda hold: codes.append(world.code()))
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert seen[0]["step"] == "Sửa code" and codes == ["x = 1\n"]  # lúc giữ ca code sửa dở đã được hoàn tác
    assert world.calls.count("fixer") == 2 and world.code() == "x = 2\n"
    assert world.calls.count("arbiter") == 1 and len(reviewer_plans_seen()) == 1  # không lập lại, không duyệt lại kế hoạch


def reviewer_plans_seen():
    return REVIEWER["plans_seen"]


def test_chay_kiem_co_lan_loi_mang_thi_chi_chay_lai_dung_cac_lan_loi(world, monkeypatch):
    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 30)
    err = {"status": "error", "error": "ConnectError: [Errno 11001] getaddrinfo failed"}
    world.after_runs = [[GOOD, err, GOOD, err, GOOD], [GOOD] * 5]
    job, orch = start()
    seen = bam_khi_giu(job, ["retry"])
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert [n for phase, n in world.replay_numbers if phase == "round1"] == [None, [2, 4]]
    assert seen[0]["step"] == "Chạy kiểm với bản sửa" and seen[0]["error"].startswith("2/5 lần lỗi: ConnectError")
    assert seen[0]["options"] == [{"action": "retry", "label": "Chạy lại 2 lần lỗi"},
                                  {"action": "continue", "label": "Chấm luôn với các lần đã chạy"}]
    assert seen[0]["onTimeout"] == "continue"
    live = job.data["rounds"][0]["retest"]
    assert [r["n"] for r in live["runs"]] == [1, 2, 3, 4, 5] and all(r["status"] == "ok" for r in live["runs"])
    saved = json.loads((job.dir / "replay/round1/runs.json").read_text(encoding="utf-8"))
    assert [r["n"] for r in saved] == [1, 2, 3, 4, 5] and all(r["status"] == "ok" for r in saved)  # đủ cả bộ, không chỉ 2 lần


def test_chay_kiem_loi_ma_chon_cham_luon_thi_truot_vong_nhu_truoc(world, monkeypatch):
    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 30)
    world.after_runs = [[GOOD, {"status": "error", "error": "HTTP 500"}, GOOD, GOOD, GOOD]]
    job, orch = start(rounds=1)
    seen = bam_khi_giu(job, ["continue"])
    orch.run()
    assert len(seen) == 1 and job.data["outcome"] == "need_human"
    assert [n for phase, n in world.replay_numbers if phase == "round1"] == [None]


def test_build_loi_thi_giu_ca_build_lai_khong_mat_vong(world, monkeypatch):
    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 30)
    world.deploy_ok = False
    job, orch = start(rounds=1)
    seen = bam_khi_giu(job, ["retry"], on_hold=lambda hold: setattr(world, "deploy_ok", True))
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert world.deploys == 2 and seen[0]["step"] == "Build backend thử với bản sửa"
    assert [o["label"] for o in seen[0]["options"]] == ["Build lại", "Coi như vòng này trượt"]


def test_dung_luc_dang_giu_ca_thi_hoan_tac_nhu_cu(world, monkeypatch):
    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 30)
    world.after_runs = [[{"status": "error", "error": "ReadTimeout"}] * 5]
    job, orch = start()
    seen = bam_khi_giu(job, ["stop"])
    orch.run()
    assert len(seen) == 1 and job.data["status"] == "stopped" and job.data["hold"] is None
    assert world.code() == "x = 1\n" and world.deploys == 2  # build bản sửa, rồi build trả backend thử về code gốc


def test_khong_ai_bam_chay_lai_thi_het_gio_ket_thuc_nhu_truoc(world, monkeypatch):
    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 0)
    job, orch = start()

    def crash():
        raise AgentError(NET)

    world.on_fixer = crash
    orch.run()
    assert job.data["status"] == "failed" and "Connection error" in job.data["error"]
    assert any("không ai bấm" in e["text"] and "kết thúc" in e["text"] for e in job.data["events"])


def test_tam_dung_thi_dung_o_buoc_ke_tiep_roi_tiep_tuc(world, monkeypatch):
    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 30)
    real_meeting = Orchestrator._meeting

    def meeting(self, round_):
        assert orchestrator.request_pause(self.job, {"by": "nguoi-dung", "at": "t"})
        assert not orchestrator.request_pause(self.job, {"by": "khac", "at": "t"})  # bấm hai lần
        assert self.job.data["pauseRequest"]["by"] == "nguoi-dung"
        return real_meeting(self, round_)

    monkeypatch.setattr(Orchestrator, "_meeting", meeting)
    job, orch = start()
    calls_at_pause = []
    seen = bam_khi_giu(job, ["continue"], on_hold=lambda hold: calls_at_pause.append(list(world.calls)))
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert seen[0]["kind"] == "pause" and seen[0]["step"] == "trước bước Hội đồng họp" and seen[0]["by"] == "nguoi-dung"
    assert seen[0]["options"] == [{"action": "continue", "label": "Tiếp tục"}] and seen[0]["onTimeout"] == "continue"
    assert not any(c.startswith("analyst:") for c in calls_at_pause[0]) and job.data["pauseRequest"] is None


def test_tam_dung_qua_gio_thi_tu_chay_tiep(world, monkeypatch):
    real_meeting = Orchestrator._meeting

    def meeting(self, round_):
        orchestrator.request_pause(self.job, {"by": "nguoi-dung"})
        return real_meeting(self, round_)

    monkeypatch.setattr(Orchestrator, "_meeting", meeting)
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert any("tự chọn Tiếp tục" in e["text"] for e in job.data["events"])


def test_huy_tam_dung_truoc_khi_ca_kip_dung(world, monkeypatch):
    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 30)
    real_meeting = Orchestrator._meeting

    def meeting(self, round_):
        orchestrator.request_pause(self.job, {"by": "nguoi-dung"})
        assert not orchestrator.deliver_resume(self.job, {"holdId": "x", "action": "continue"})  # chưa có lần giữ nào
        assert orchestrator.deliver_resume(self.job, {"action": "continue", "by": "nguoi-dung"})
        return real_meeting(self, round_)

    monkeypatch.setattr(Orchestrator, "_meeting", meeting)
    job, orch = start()
    seen = bam_khi_giu(job, [])
    orch.run()
    assert job.data["outcome"] == "fixed" and seen == [] and job.data["pauseRequest"] is None


def test_bam_chay_lai_tren_trang_cu_hoac_bam_hai_lan_thi_bo():
    job = Job({"id": "at_x", "hold": {"id": "h1", "options": [{"action": "retry", "label": "Chạy lại bước này"}]},
               "events": [], "status": "running"})
    assert not orchestrator.deliver_resume(job, {"holdId": "h0", "action": "retry"})  # lần giữ cũ
    assert not orchestrator.deliver_resume(job, {"holdId": "h1", "action": "continue"})  # lần giữ này không có lựa chọn đó
    assert orchestrator.deliver_resume(job, {"holdId": "h1", "action": "retry", "by": "a"})
    assert not orchestrator.deliver_resume(job, {"holdId": "h1", "action": "retry", "by": "b"})  # bấm hai lần
    assert job.resume_with == {"action": "retry", "by": "a"}
    job.data["hold"] = None
    assert not orchestrator.deliver_resume(job, {"action": "continue"})  # không tạm dừng gì


def test_day_github_loi_thi_giu_ca_va_chi_day_lai_repo_loi(world, monkeypatch):
    import publish  # noqa: PLC0415

    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 30)
    job, orch = start()
    job.data.update(status="running", fix={"files": [], "patch": "", "reverted": False})
    calls = []

    def fake_push(job_id, job_dir, changes, message, info):
        calls.append(sorted(c.rel for c in changes))
        out = []
        for component in sorted({c.rel.partition("/")[0] for c in changes}):
            item = {"component": component, "branch": "agent/x", "remote": "r", "base": "main", "files": []}
            if component == "auto-fill-hcc-backend" and len(calls) == 1:
                item["error"] = "Could not resolve host: github.com"
            else:
                item.update(commit="c" * 40, compare="https://example.invalid/compare")
            out.append(item)
        return out

    monkeypatch.setattr(publish, "push_components", fake_push)
    seen = bam_khi_giu(job, ["retry"])
    changes = [codeguard.Change("auto-fill-hcc-backend/app/a.py", b"a", b"b"),
               codeguard.Change("auto-fill-hcc-extension/content/fill.js", b"a", b"b")]
    try:
        orch._publish_components(changes, "Sửa thủ tục: x")
    finally:
        job.data["status"] = "done"
    assert calls == [["auto-fill-hcc-backend/app/a.py", "auto-fill-hcc-extension/content/fill.js"], ["auto-fill-hcc-backend/app/a.py"]]
    assert seen[0]["step"] == "Đẩy bản sửa lên GitHub" and "github.com" in seen[0]["error"]
    pushes = job.data["fix"]["pushes"]
    assert len(pushes) == 2 and not any(p.get("error") for p in pushes)


def test_tam_dung_va_chay_tiep_qua_control_o_tien_trinh_con(world, monkeypatch):
    import io  # noqa: PLC0415

    monkeypatch.setattr(orchestrator, "HOLD_TIMEOUT_S", 30)
    job = _ca_moi()
    _duyet_qua_file(job.dir)
    folder = orchestrator.control_dir(job.dir)
    folder.mkdir(parents=True, exist_ok=True)
    real_meeting = Orchestrator._meeting

    def meeting(self, round_):
        _ghi(folder / "pause", {"by": "nguoi-dung", "at": "t"})  # web bấm Tạm dừng lúc hội đồng đang họp
        deadline = time_module.monotonic() + 10
        while not self.job.pause_requested.is_set() and time_module.monotonic() < deadline:
            time_module.sleep(0.02)
        return real_meeting(self, round_)

    def operator():
        deadline = time_module.monotonic() + 30
        hold = None
        while time_module.monotonic() < deadline and not hold:
            hold = _doc_job(job.dir).get("hold")
            time_module.sleep(0.02)
        _ghi(folder / "resume.json", {"holdId": "trang-cu", "action": "continue", "by": "trang-cu"})
        while (folder / "resume.json").exists() and time_module.monotonic() < deadline:
            time_module.sleep(0.02)
        _ghi(folder / "resume.json", {"holdId": hold["id"], "action": "continue", "by": "nguoi-dung"})

    monkeypatch.setattr(Orchestrator, "_meeting", meeting)
    threading.Thread(target=operator, daemon=True).start()
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"username": "u", "password": "mat-khau"}) + "\n"))
    assert orchestrator.child_main(["orchestrator.py", job.data["id"], "run"]) == 0
    data = _doc_job(job.dir)
    assert data["outcome"] == "fixed", data["error"]
    texts = [e["text"] for e in data["events"]]
    assert any(t.startswith("Đã tạm dừng trước bước Hội đồng họp") for t in texts)
    assert sum("không còn khớp lần giữ ca" in t for t in texts) == 1  # lần bấm của trang cũ bị bỏ
    assert data["hold"] is None and data["pauseRequest"] is None


def test_api_tam_dung_va_chay_lai_gui_xuong_control(world, monkeypatch, tmp_path):
    import config
    from fastapi.testclient import TestClient

    monkeypatch.setattr(config, "RUNS", tmp_path / "runs")
    sys.modules.pop("server", None)
    try:
        server = importlib.import_module("server")
        server.app.dependency_overrides[server.require_operator] = lambda: {"username": "nguoi-dung", "role": "super_admin"}
        client = TestClient(server.app)
        job = _ca_moi()
        job.update(status="running")
        job_id = job.data["id"]
        server.service.jobs[job_id] = job
        url = f"/agent-api/jobs/{job_id}"
        folder = orchestrator.control_dir(job.dir)
        assert client.post(f"{url}/pause").status_code == 409  # chưa có tiến trình con chạy ca
        server.service.attached.add(job_id)
        response = client.post(f"{url}/pause")
        assert response.status_code == 200 and response.json()["pauseRequest"]["by"] == "nguoi-dung"
        assert json.loads((folder / "pause").read_text(encoding="utf-8"))["by"] == "nguoi-dung"
        job.update(pauseRequest={"by": "nguoi-dung", "at": "t"})  # tiến trình con đã nhận
        assert client.post(f"{url}/pause").status_code == 409  # đã có lệnh tạm dừng
        assert client.post(f"{url}/resume", json={"action": "retry"}).status_code == 409  # huỷ tạm dừng chỉ có "continue"
        response = client.post(f"{url}/resume", json={"action": "continue"})
        assert response.status_code == 200 and response.json()["pauseRequest"] is None
        assert json.loads((folder / "resume.json").read_text(encoding="utf-8"))["holdId"] == ""

        options = [{"action": "retry", "label": "Chạy lại bước này"}]
        job.update(pauseRequest=None, hold={"id": "h1", "kind": "error", "step": "Trọng tài", "options": options})
        assert client.post(f"{url}/resume", json={"holdId": "h0", "action": "retry"}).status_code == 409  # trang cũ
        assert client.post(f"{url}/resume", json={"holdId": "h1", "action": "continue"}).status_code == 400
        response = client.post(f"{url}/resume", json={"holdId": "h1", "action": "retry"})
        assert response.status_code == 200 and response.json()["hold"] is None
        sent = json.loads((folder / "resume.json").read_text(encoding="utf-8"))
        assert {k: sent[k] for k in ("holdId", "action", "by")} == {"holdId": "h1", "action": "retry", "by": "nguoi-dung"}
        assert client.post(f"{url}/resume", json={"holdId": "h1", "action": "retry"}).status_code == 409  # bấm hai lần
        assert client.post(f"{url}/pause").status_code == 409  # đang giữ ca

        job.update(hold=None, approval={"round": 1, "since": "t", "files": [], "canRetry": True, "timeoutMin": 60})
        assert client.post(f"{url}/pause").status_code == 409  # đang chờ duyệt, không có gì chạy
    finally:
        sys.modules.pop("server", None)


# ---- sửa mở rộng (09/12/2026): thêm hỗ trợ cho thủ tục, sửa extension có gắn nhãn chưa kiểm, file mới chỉ trong pipeline --------

EXT_PLAN = {"summary": "s", "files": ["auto-fill-hcc-extension/content/fill.js"], "steps": ["x"], "test": "tests/fill.test.js"}


def ext_world(world):
    """Ca trọng tài chọn sửa extension: agent sửa fill.js + thêm test vào file test node có sẵn."""
    tests = world.be.parent / "auto-fill-hcc-extension/tests"
    tests.mkdir(parents=True, exist_ok=True)
    (tests / "fill.test.js").write_text("// test\n", encoding="utf-8")
    world.decisions = [{"decision": "fix_extension", "cause": "extension", "reason": "ô không nhận giá trị", "plan": EXT_PLAN}]

    def both():
        world.edit("const a = 2;\n", "../auto-fill-hcc-extension/content/fill.js")
        return world.edit("// test mới\n", "../auto-fill-hcc-extension/tests/fill.test.js")

    def fill_only():
        return world.edit("const a = 2;\n", "../auto-fill-hcc-extension/content/fill.js")

    return both, fill_only


def _ext_file(world, rel):
    return (world.be.parent / "auto-fill-hcc-extension" / rel).read_text(encoding="utf-8")


def test_sua_extension_qua_test_node_va_duyet_thi_ket_thuc_chua_chay_kiem(world, reviewer):
    both, _ = ext_world(world)
    world.fix_edits = [both]
    # agent ghi cả hai file, touched chỉ nhận file trả về → thêm file kia bằng on_fixer
    job, orch = start()
    world.on_fixer = lambda: orch.touched.append(str((world.be.parent / "auto-fill-hcc-extension/content/fill.js").resolve()))
    orch.run()
    data = job.data
    assert data["outcome"] == "fixed_extension", data["error"]
    assert data["report"]["headline"] == orchestrator.HEADLINES["fixed_extension"]
    assert "CHƯA chạy kiểm trên cổng" in data["report"]["reason"]
    # Không precheck chấm trên output, không build, không chạy lại sau sửa: chỉ test node + người duyệt.
    assert world.deploys == 0 and "replay:round1" not in world.calls and "full-tests" not in world.calls
    order = ["fixer", "extension-tests"]
    assert [c for c in world.calls if c in order] == order
    assert reviewer["seen"][0]["kind"] == "fix_extension"
    assert world.edit_kwargs["edit_backend"] is False and world.edit_kwargs["edit_extension"] is True
    assert "Phạm vi được sửa: EXTENSION" in world.fixer_prompts[0]
    assert _ext_file(world, "content/fill.js") == "const a = 2;\n"  # bản sửa giữ lại cho người dùng nạp extension
    assert {f["path"] for f in data["fix"]["files"]} == {
        "auto-fill-hcc-extension/content/fill.js", "auto-fill-hcc-extension/tests/fill.test.js"}
    assert data["rounds"][0]["tests"]["extension"]["ok"] is True


def test_sua_extension_khong_them_test_node_thi_tra_lai_agent(world):
    both, fill_only = ext_world(world)
    world.fix_edits = [fill_only, lambda: world.edit("// test mới\n", "../auto-fill-hcc-extension/tests/fill.test.js")]
    job, orch = start()
    orch.run()
    assert "fixer-resume" in world.calls
    assert job.data["outcome"] == "fixed_extension", job.data["error"]


def test_sua_extension_ma_dung_backend_thi_go_ra(world):
    ext_world(world)
    world.fix_edits = [lambda: world.edit("x = 5\n"), lambda: world.edit("// test mới\n", "../auto-fill-hcc-extension/tests/fill.test.js")]
    job, orch = start()
    orch.run()
    assert world.code() == "x = 1\n"  # thay đổi backend trong vòng sửa extension bị gỡ ngay
    assert any("ngoài phạm vi" in e["text"] for e in job.data["events"])
    assert job.data["outcome"] == "fixed_extension", job.data["error"]
    assert all(not f["path"].startswith("auto-fill-hcc-backend/") for f in job.data["fix"]["files"])


def test_sua_extension_file_test_do_thi_tra_lai_agent(world):
    both, _ = ext_world(world)
    world.fix_edits = [both, lambda: world.edit("// test sửa\n", "../auto-fill-hcc-extension/tests/fill.test.js")]
    world.extension_results = [{"total": 10, "failed": ["fill.test.js"]}, {"total": 10, "failed": []}]
    job, orch = start()
    orch.run()
    assert world.calls.count("extension-tests") == 2 and "fixer-resume" in world.calls
    assert job.data["outcome"] == "fixed_extension", job.data["error"]


def test_sua_backend_duoc_tao_file_moi_trong_thu_muc_pipeline(world):
    world.fix_edits = [lambda: world.edit("TACH = True\n", "app/pipelines/thu_tuc/attach/dinh_kem_tach/planner.py")]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert world.edit_kwargs["create_under"] == ["auto-fill-hcc-backend/app/pipelines/thu_tuc", *codeguard.DATA_TABLE_DIRS]
    assert "edit_backend" not in world.edit_kwargs  # vòng sửa backend giữ quyền mặc định
    assert (world.be / "app/pipelines/thu_tuc/attach/dinh_kem_tach/planner.py").is_file()
    assert job.data["fix"]["files"][0]["created"] is True
    assert "auto-fill-hcc-backend/app/pipelines/thu_tuc/" in world.fixer_prompts[0]


def test_sua_backend_tao_file_moi_ngoai_pipeline_bi_go(world):
    world.fix_edits = [lambda: world.edit("y = 1\n", "app/moi.py"), lambda: world.edit("x = 2\n")]
    job, orch = start()
    orch.run()
    assert not (world.be / "app/moi.py").exists()
    assert "fixer-resume" in world.calls
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert [f["path"] for f in job.data["fix"]["files"]] == ["auto-fill-hcc-backend/app/a.py"]


def test_sua_backend_duoc_tao_bang_du_lieu_tinh_moi(world):
    world.fix_edits = [lambda: world.edit('[{"ten": "Bệnh viện Thử", "xa": "Xã Thử"}]\n',
                                          "app/pipelines/_shared/data_bv/bv_tinh_thu.json"), lambda: world.edit("x = 2\n")]
    job, orch = start()
    orch.run()
    assert job.data["outcome"] == "fixed", job.data["error"]
    assert (world.be / "app/pipelines/_shared/data_bv/bv_tinh_thu.json").is_file()
    assert "bv_<tỉnh>.json" in world.fixer_prompts[0]


@pytest.mark.parametrize("rel, text", [
    ("app/pipelines/_shared/data/thon_tinh_thu.json", "{hỏng\n"),  # đúng tên nhưng JSON hỏng
    ("app/pipelines/_shared/data/bang_khac.json", "[]\n"),  # JSON đúng nhưng không phải mẫu tên bảng tự nạp
])
def test_bang_du_lieu_sai_ten_hoac_hong_json_bi_go(world, rel, text):
    world.fix_edits = [lambda: world.edit(text, rel), lambda: world.edit("x = 2\n")]
    job, orch = start()
    orch.run()
    assert not (world.be / rel).exists()
    assert "fixer-resume" in world.calls
    assert job.data["outcome"] == "fixed", job.data["error"]


def test_cai_dat_khi_chay_lai_vao_ca_va_vao_brief(world):
    job, orch = start()
    with job.lock:
        job.data["settings"]["replayOverrides"] = {"submitterMode": "on"}
    orch._collect()
    assert orch.case["replayOverrides"] == {"submitterMode": "on"}
    brief = roles.case_brief(job.data, orch.case, [])
    assert "Lấy người nộp theo tờ khai: lượt gốc tắt, lần chạy lại BẬT (người tạo ca đổi)" in brief
    assert "Tách giấy tờ" not in brief.split("## Cài đặt khi chạy lại")[1]  # lượt điền: không nói tới tách giấy


def test_ban_tat_cai_dat_khi_chay_lai():
    owner = replay.SUBMITTER_OWNER
    assert replay.apply_overrides({"submitterMode": owner}, {"submitterMode": "off"}) == {}
    assert replay.apply_overrides({}, {"submitterMode": "on"}) == {"submitterMode": owner}
    assert replay.apply_overrides({"splitDocuments": True}, {"splitDocuments": "off"}) == {"splitDocuments": False}
    assert replay.apply_overrides({"a": 1}, None) == {"a": 1}
    assert replay.replay_options({"dossierId": "d"}, "t", {"splitDocuments": "on"}) == {"splitDocuments": True, "labRun": "t"}
    assert replay.setting_state({"splitDocuments": "true"}, "splitDocuments") is False  # chỉ boolean True mới là bật


def test_dat_khoa_options_bat_ky_khi_chay_lai():
    over = {"options": {"agencyLevel": "so", "quyTrinh": None, "dossierId": "x", "labRun": "y"}}
    got = replay.replay_options({"quyTrinh": "a", "dossierId": "d", "keep": 1}, "t", over)
    assert got == {"keep": 1, "agencyLevel": "so", "labRun": "t"}  # dossierId / labRun không đổi được qua options


def test_server_kiem_khoa_options():
    import server
    from pydantic import ValidationError
    ok = server.ReplayOverrides(options={"agencyLevel": "so", "supportsX": True})
    assert server._overrides(ok, "autofill") == {"options": {"agencyLevel": "so", "supportsX": True}}
    assert server._overrides(server.ReplayOverrides(), "autofill") == {}
    for bad in ({"dossierId": "x"}, {"labRun": "x"}, {"co dau cach": 1}, {"a": {"b": 1}}):
        with pytest.raises(ValidationError):
            server.ReplayOverrides(options=bad)


def test_brief_ghi_khoa_options_da_dat(world):
    job, orch = start()
    with job.lock:
        job.data["settings"]["replayOverrides"] = {"options": {"agencyLevel": "so"}}
    orch._collect()
    brief = roles.case_brief(job.data, orch.case, [])
    assert 'options.agencyLevel: lượt gốc "(không có)", lần chạy lại "so" (người tạo ca đặt)' in brief


def test_trong_tai_biet_sua_extension_va_thieu_ho_tro():
    assert "fix_extension" in roles.DECISION_SCHEMA["properties"]["decision"]["enum"]
    assert "feature" in roles.CAUSES
    assert "owner_as_submitter" in roles.ARBITER_SYSTEM and "supportsSplitDocuments" in roles.ARBITER_SYSTEM
    assert "Lỗi cần NGƯỜI DÙNG xử lý thì KHÔNG sửa code" in roles.ARBITER_SYSTEM
    assert "owner_as_submitter" in roles.ANALYSTS["mapper"]["task"]
    assert "supportsSplitDocuments" in roles.ANALYSTS_ATTACH["mapper"]["task"]


def _cli_args(monkeypatch, **kwargs):
    """Lệnh claude mà run_agent dựng ra (không chạy thật): {cờ: giá trị}."""
    seen = {}

    def popen(cmd, **_):
        seen["cmd"] = cmd
        raise RuntimeError("dừng ở đây")

    monkeypatch.setattr(claude_runner, "available", lambda: "claude")
    monkeypatch.setattr(claude_runner.subprocess, "Popen", popen)
    with pytest.raises(RuntimeError):
        claude_runner.run_agent(model="m", effort="high", system="s", prompt="p", schema={}, timeout=1,
                                cancel=threading.Event(), on_event=lambda _: None, can_edit=True, touched=[], **kwargs)
    cmd = seen["cmd"]
    return {flag: cmd[cmd.index(flag) + 1] for flag in ("--tools", "--allowed-tools", "--disallowed-tools")}


def test_quyen_tao_file_chi_trong_thu_muc_pipeline(monkeypatch):
    args = _cli_args(monkeypatch, create_under=["auto-fill-hcc-backend/app/pipelines/thu_tuc"])
    assert args["--tools"].split(",")[-1] == "Write"
    assert "Write(auto-fill-hcc-backend/app/pipelines/thu_tuc/**)" in args["--allowed-tools"].split(" ")
    assert not any(a.startswith("Write(") and "thu_tuc" not in a for a in args["--allowed-tools"].split(" "))
    assert "Write(auto-fill-hcc-backend/tests/conftest.py)" in args["--disallowed-tools"]
    plain = _cli_args(monkeypatch)
    assert "Write" not in plain["--tools"].split(",") and "Write(" not in plain["--allowed-tools"]


def test_quyen_vong_sua_extension_khong_co_backend(monkeypatch):
    args = _cli_args(monkeypatch, edit_backend=False, edit_extension=True)
    allowed = args["--allowed-tools"].split(" ")
    assert "Edit(auto-fill-hcc-extension/**)" in allowed
    assert not any("auto-fill-hcc-backend" in a for a in allowed) and "Write" not in args["--tools"].split(",")


def test_api_chi_giu_cai_dat_thuc_su_doi():
    sys.modules.pop("server", None)
    server = importlib.import_module("server")
    body = server.ReplayOverrides(submitterMode="on", splitDocuments="off")
    assert server._overrides(body, "autofill") == {"submitterMode": "on"}  # tách giấy chỉ có nghĩa với lượt đính kèm
    assert server._overrides(body, "attach") == {"submitterMode": "on", "splitDocuments": "off"}
    assert server._overrides(server.ReplayOverrides(), "attach") == {} and server._overrides(None, "attach") == {}
    with pytest.raises(Exception):
        server.ReplayOverrides(submitterMode="bat")
    sys.modules.pop("server", None)


# ---- hội thoại sửa tiếp (14/12/2026): xong một ca thì sửa tiếp req khác trong hội thoại đó, code cộng dồn ----

def _fake_fix(job, rel, before, after):
    """Ghi bản sửa đạt giả cho ca (như _accept): preimage + afterimage + khoá fix."""
    records = codeguard.Guard(job.dir).keep_preimages([codeguard.Change(rel, before, after)])
    job.update(status="done", outcome="fixed", fix={"files": records, "patch": "p", "summary": "sửa x", "reverted": False})


def test_hoi_thoai_sua_tiep_cong_don_ban_sua(world):
    job, orch = start()
    orch.run()
    rel = "auto-fill-hcc-backend/app/a.py"
    after = (world.be / "app/a.py").read_bytes()  # Windows: write_text ghi CRLF
    assert after.startswith(b"x = 2") and (job.dir / "afterimage" / rel).read_bytes() == after
    [entry] = orchestrator.accepted_fix(job)
    assert entry["path"] == rel and entry["before"].startswith(b"x = 1") and entry["after"] == after

    base = orchestrator.thread_base(job)
    info = orchestrator.thread_info(job, base)
    assert info["id"] == info["prev"] == job.data["id"] and info["index"] == 2 and info["base"] == [rel]
    second = Job.create(request_id="req_hai", description="ô ngày cấp trống", created_by="t", settings={}, preview={},
                        warnings=[], thread=info)
    orchestrator.write_thread_base(second.dir, base)
    assert orchestrator.read_thread_base(second.dir) == base
    assert second.summary()["thread"] == job.data["id"]
    note = orchestrator.thread_note(second.data)
    assert "ca thứ 2" in note and job.data["id"] in note and "Đã sửa" in note and rel in note

    # Ca thứ hai sửa tiếp trên bản cộng dồn + tạo file mới: patch gộp tính từ bản release.
    _fake_fix(second, rel, b"x = 2\n", b"x = 3\n")
    records = codeguard.Guard(second.dir).keep_preimages([codeguard.Change("auto-fill-hcc-backend/app/b.py", None, b"y = 1\n")])
    second.data["fix"]["files"] += records
    patch = orchestrator.thread_patch(second)
    assert "-x = 1" in patch and "+x = 3\n" in patch and "+y = 1\n" in patch and "x = 2" not in patch

    # Ca thứ ba: cộng dồn mang theo cả hai ca, ghi chú giữ thứ tự; ca thứ ba trả file về bản gốc thì patch gộp bỏ file đó.
    third_info = orchestrator.thread_info(second, orchestrator.thread_base(second))
    assert third_info["id"] == job.data["id"] and third_info["index"] == 3
    assert [n["id"] for n in third_info["notes"]] == [job.data["id"], second.data["id"]]
    third = Job.create(request_id="req_ba", description="x", created_by="t", settings={}, preview={}, warnings=[], thread=third_info)
    orchestrator.write_thread_base(third.dir, orchestrator.thread_base(second))
    _fake_fix(third, rel, b"x = 3\n", entry["before"])
    patch = orchestrator.thread_patch(third)
    assert "a.py" not in patch and "+y = 1\n" in patch

    # Ca chỉ để lại code chưa đạt (Cần người xem) hay đã hoàn tác thì không cộng dồn.
    third.data["fix"]["unverified"] = True
    assert orchestrator.accepted_fix(third) == []
    third.data["fix"] = {**third.data["fix"], "unverified": False, "reverted": True}
    assert orchestrator.accepted_fix(third) == []


def test_ap_ban_cong_don_len_khu_lam_viec(tmp_path):
    import workspace

    root = tmp_path / "ws"
    (root / "be/app").mkdir(parents=True)
    (root / "be/app/cu.py").write_text("cu\n", encoding="utf-8")
    done = workspace.apply_base([
        {"path": "be/app/a.py", "after": b"x = 2\n"},
        {"path": "be/app/moi/b.py", "after": b"y\n"},
        {"path": "be/app/cu.py", "after": None},
    ], root=root)
    assert done == ["be/app/a.py", "be/app/moi/b.py", "be/app/cu.py"]
    assert (root / "be/app/a.py").read_bytes() == b"x = 2\n" and (root / "be/app/moi/b.py").read_bytes() == b"y\n"
    assert not (root / "be/app/cu.py").exists()


def test_api_sua_tiep_trong_hoi_thoai(world, monkeypatch, tmp_path):
    import config
    from fastapi.testclient import TestClient

    monkeypatch.setattr(config, "RUNS", tmp_path / "server-runs")
    sys.modules.pop("server", None)
    try:
        server = importlib.import_module("server")
        server.app.dependency_overrides[server.require_operator] = lambda: {"username": "xem", "role": "super_admin"}
        server.app.dependency_overrides[server.require_dev] = lambda: {"username": "xem", "role": "super_admin"}
        client = TestClient(server.app)
        preview = {"requestId": "req_hai", "procedure": "", "kind": "autofill", "files": [{"name": "a"}], "missingFiles": [],
                   "account": {"username": "u"}}
        monkeypatch.setattr(server.evidence, "lookup", lambda request_id: {**preview, "requestId": request_id})
        monkeypatch.setattr(server.claude_runner, "available", lambda: "claude")
        monkeypatch.setattr(server, "docker_ready", lambda: (True, "29.1"))
        monkeypatch.setattr(server.verify, "healthz", lambda backend=None: (True, "ok"))
        monkeypatch.setattr(server.service, "shadow_credentials", lambda *a: {"username": "u", "password": "p"})
        monkeypatch.setattr(server.replay, "login", lambda *a: {"user": {"username": "u"}})
        queued = []
        monkeypatch.setattr(server.service, "enqueue", lambda job, secret, task="run": (
            server.service.jobs.__setitem__(job.data["id"], job), queued.append(job.data["id"])))

        parent = Job.create(request_id="req_mot", description="ô giới tính trống", created_by="t",
                            settings={"runs": 3, "maxRounds": 2, "reproduce": False, "target": "autofill"}, preview={}, warnings=[])
        server.service.jobs[parent.data["id"]] = parent
        url = f"/agent-api/jobs/{parent.data['id']}/next"
        body = {"requestId": "req_hai", "description": "ô ngày cấp trống"}
        assert client.post(url, json=body).status_code == 409  # ca còn xếp hàng: chưa sửa tiếp được

        rel = "auto-fill-hcc-backend/app/a.py"
        _fake_fix(parent, rel, b"x = 1\n", b"x = 2\n")
        parent.update(workspace={"auto-fill-hcc-backend": {"ref": "v1", "commit": "abc123", "url": "u", "base": "main"}})
        created = client.post(url, json=body)
        assert created.status_code == 200, created.text
        child = created.json()
        assert child["thread"]["id"] == child["thread"]["prev"] == parent.data["id"] and child["thread"]["base"] == [rel]
        assert child["thread"]["pin"] == {"auto-fill-hcc-backend": {"ref": "v1", "commit": "abc123"}}
        assert child["settings"]["runs"] == 3 and child["settings"]["maxRounds"] == 2 and queued == [child["id"]]
        assert orchestrator.read_thread_base(server.service.jobs[child["id"]].dir)[0]["after"] == b"x = 2\n"

        # Đã có ca sau: không sửa tiếp lần nữa ở ca trước, không hoàn tác ca trước; ca trước / sau thấy nhau.
        assert client.post(url, json=body).status_code == 409
        assert client.post(f"/agent-api/jobs/{parent.data['id']}/revert").status_code == 409
        view = client.get(f"/agent-api/jobs/{parent.data['id']}").json()
        assert view["threadNext"] == child["id"] and [j["id"] for j in view["threadJobs"]] == [parent.data["id"], child["id"]]
        listing = client.get("/agent-api/jobs").json()["items"]
        assert {item["id"]: item["thread"] for item in listing}[child["id"]] == parent.data["id"]
        patch = client.get(f"/agent-api/jobs/{child['id']}/thread-patch")
        assert patch.status_code == 200 and "-x = 1\n+x = 2\n" in patch.text

        # Kiểu cũ (sửa thẳng repo, không dọn cây giữa hai ca): ca còn code chưa đạt thì phải hoàn tác trước khi sửa tiếp.
        left = Job.create(request_id="req_ba", description="ô trống", created_by="t", settings={}, preview={}, warnings=[])
        server.service.jobs[left.data["id"]] = left
        _fake_fix(left, rel, b"x = 1\n", b"x = 9\n")
        left.data["fix"]["unverified"] = True
        response = client.post(f"/agent-api/jobs/{left.data['id']}/next", json=body)
        assert response.status_code == 409 and "chưa đạt" in response.json()["detail"]
    finally:
        sys.modules.pop("server", None)


def test_commit_cuc_bo_ban_cong_don_de_ban_sua_ca_sau_chi_mang_phan_cua_no(tmp_path):
    import subprocess
    import workspace

    repo = tmp_path / "ws/be"
    (repo / "app").mkdir(parents=True)
    (repo / "app/a.py").write_bytes(b"x = 1\n")
    (repo / "app/cu.py").write_bytes(b"cu\n")
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=repo, check=True,
                                    capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "release")
    release = git("rev-parse", "HEAD")
    entries = [{"path": "be/app/a.py", "after": b"x = 2\n"}, {"path": "be/app/cu.py", "after": None},
               {"path": "be/app/moi.py", "after": b"y\n"}, {"path": "khong-co-repo/z.py", "after": b"z\n"}]
    workspace.apply_base(entries, root=tmp_path / "ws")
    done = workspace.commit_base([e["path"] for e in entries], root=tmp_path / "ws")
    assert list(done) == ["be"] and done["be"] == git("rev-parse", "HEAD") != release
    assert git("status", "--porcelain") == ""  # bản cộng dồn nằm trong HEAD: diff của ca sau chỉ là phần của nó
    assert sorted(git("diff", "--name-only", release, "HEAD").splitlines()) == ["app/a.py", "app/cu.py", "app/moi.py"]
    assert workspace.commit_base(["be/app/a.py"], root=tmp_path / "ws") == {}  # không có gì mới thì không commit rỗng


def test_ca_sua_tiep_day_noi_tiep_nhanh_auto_fix_khong_xung_dot_voi_ban_sua_ca_truoc(tmp_path):
    """Server đẩy bản sửa đạt lên nhánh auto-fix (gộp 3 phía). Ca sau sửa ngay dòng kề bản sửa của ca trước: nhờ commit cục bộ
    bản cộng dồn, commit của ca sau chỉ mang phần của nó nên gộp sạch."""
    import subprocess
    import publish
    import workspace

    def git(cwd, *a):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false", *a], cwd=cwd,
                              check=True, capture_output=True, text=True).stdout.strip()

    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    seed.mkdir()
    git(seed, "init", "-q", "-b", "main")
    (seed / "a.py").write_bytes(b"a = 1\nb = 1\nc = 1\n")
    git(seed, "add", "-A")
    git(seed, "commit", "-q", "-m", "release")
    git(tmp_path, "clone", "-q", "--bare", str(seed), str(origin))
    git(origin, "branch", "auto-fix", "main")
    ws = tmp_path / "ws"
    ws.mkdir()
    repo = ws / "be"
    git(ws, "clone", "-q", str(origin), "be")
    c0 = git(repo, "rev-parse", "HEAD")
    rel = "be/a.py"

    # Ca 1: a = 2, đẩy lên auto-fix.
    first = codeguard.Change("a.py", b"a = 1\nb = 1\nc = 1\n", b"a = 2\nb = 1\nc = 1\n")
    commit, parent, _ = publish._commit(repo, [("a.py", first)], "ca 1", tmp_path / "idx1")
    publish._push_onto(repo, commit, parent, "auto-fix", "main", "ca 1")

    # Ca 2 (sửa tiếp): đặt lại C0, chép + commit bản cộng dồn, sửa b ngay dưới dòng ca 1 vừa sửa.
    git(repo, "checkout", "-q", "--detach", "--force", c0)
    workspace.apply_base([{"path": rel, "after": first.after}], root=ws)
    workspace.commit_base([rel], root=ws)
    second = codeguard.Change("a.py", first.after, b"a = 2\nb = 2\nc = 1\n")
    commit, parent, drift = publish._commit(repo, [("a.py", second)], "ca 2", tmp_path / "idx2")
    assert drift == []  # bản cộng dồn đã nằm trong HEAD: không báo "mang theo phần khác"
    pushed = publish._push_onto(repo, commit, parent, "auto-fix", "main", "ca 2")
    assert git(origin, "show", f"{pushed}:a.py") == "a = 2\nb = 2\nc = 1"
    # Commit trên auto-fix chỉ mang phần của ca 2.
    changed = [line for line in git(origin, "diff", f"{pushed}~1", pushed, "--", "a.py").splitlines()
               if line[:1] in "+-" and line[:3] not in ("+++", "---")]
    assert changed == ["-b = 1", "+b = 2"]
