import verify

OUT = """....F
=========================== short test summary info ===========================
FAILED tests/unit/test_a.py::test_x - AssertionError: sai
FAILED tests/unit/test_a.py::test_y
ERROR tests/unit/test_b.py
13 failed, 4097 passed, 40 skipped, 6 errors in 65.18s (0:01:05)
"""


def test_parse_pytest():
    parsed = verify.parse_pytest(OUT)
    assert (parsed["failed"], parsed["passed"], parsed["skipped"], parsed["errors"]) == (13, 4097, 40, 6)
    assert parsed["bad"] == ["ERROR tests/unit/test_b.py", "FAILED tests/unit/test_a.py::test_x", "FAILED tests/unit/test_a.py::test_y"]


def test_parse_pytest_toan_xanh():
    parsed = verify.parse_pytest("...\n3 passed in 0.10s\n")
    assert parsed["passed"] == 3 and parsed["failed"] == 0 and parsed["bad"] == []


def test_compare_chi_bat_test_moi_do():
    before = {"bad": ["FAILED a", "ERROR b"], "failed": 1, "passed": 10, "skipped": 0, "errors": 1}
    assert verify.compare(before, {"bad": ["FAILED a", "ERROR b"], "failed": 1, "passed": 11, "skipped": 0, "errors": 1})["ok"]
    result = verify.compare(before, {"bad": ["FAILED a", "FAILED c"], "failed": 2, "passed": 10, "skipped": 0, "errors": 0})
    assert not result["ok"] and result["new"] == ["FAILED c"] and result["fixed"] == ["ERROR b"]


def test_so_test_extension_chi_bat_file_moi_do():
    before = {"total": 5, "failed": ["a.test.js"]}
    same = verify.compare_extension(before, {"total": 5, "failed": ["a.test.js"]})
    assert same["ok"] and same["failedBefore"] == 1
    worse = verify.compare_extension(before, {"total": 5, "failed": ["b.test.js"]})
    assert not worse["ok"] and worse["new"] == ["b.test.js"] and worse["fixed"] == ["a.test.js"]


def test_bo_test_sap_khong_duoc_coi_la_dat():
    before = {"bad": [], "failed": 0, "passed": 10, "skipped": 0, "errors": 0}
    assert not verify.compare(before, {"bad": [], "failed": 0, "passed": 0, "skipped": 0, "errors": 0, "broken": True, "tail": "x"})["ok"]


def _server(monkeypatch, tmp_path, **overrides):
    import config

    values = {
        "SERVER_MODE": True, "SOURCE_MONGO_URI": "mongodb://ro@127.0.0.1:12004/", "SOURCE_UPLOADS": str(tmp_path),
        "TEST_MONGO_URI": "mongodb://127.0.0.1:12014/", "COMPOSE_FILE": str(tmp_path / "compose.server.yml"),
        "BACKEND_URL": "http://127.0.0.1:12015", "AUTH_BACKEND_URL": "http://127.0.0.1:12005",
        # Cố định bố cục: test chạy cả trong monorepo lẫn trong repo backend (nhánh auto-fix).
        "BE_REPO_LAYOUT": False,
    }
    for key, value in {**values, **overrides}.items():
        monkeypatch.setattr(config, key, value)
    return config


def test_server_du_cau_hinh_thi_khong_loi(monkeypatch, tmp_path):
    assert _server(monkeypatch, tmp_path).server_problems() == []


def test_server_khong_duoc_build_bang_compose_prod(monkeypatch, tmp_path):
    """Trên server trolyhoso compose.prod.yml là stack production: thiếu compose.server.yml thì dịch vụ không chạy."""
    config = _server(monkeypatch, tmp_path, COMPOSE_FILE="")
    assert any("AUTOTEST_COMPOSE_FILE" in p for p in config.server_problems())
    config = _server(monkeypatch, tmp_path, COMPOSE_FILE="/opt/autofill-hcc/compose.prod.yml")
    assert any("AUTOTEST_COMPOSE_FILE" in p for p in config.server_problems())
    monkeypatch.setattr(verify, "COMPOSE_FILE", "")
    monkeypatch.setattr(verify, "server_problems", config.server_problems)
    try:
        verify._compose()
    except RuntimeError as reason:
        assert "production" in str(reason)
    else:
        raise AssertionError("phải từ chối build")


def test_server_khong_dung_chung_mongo_va_backend_production(monkeypatch, tmp_path):
    config = _server(monkeypatch, tmp_path, TEST_MONGO_URI="mongodb://ro@127.0.0.1:12004/")
    assert any("AUTOTEST_TEST_MONGO_URI" in p for p in config.server_problems())
    config = _server(monkeypatch, tmp_path, BACKEND_URL="http://127.0.0.1:12005")
    assert any("AUTOTEST_BACKEND" in p for p in config.server_problems())


def test_compose_server_build_dung_file_va_service(monkeypatch, tmp_path):
    monkeypatch.setattr(verify, "COMPOSE_FILE", str(tmp_path / "compose.server.yml"))
    cmd, cwd, service = verify._compose()
    assert cmd[-1].endswith("compose.server.yml") and cwd == tmp_path.resolve() and service == "app"


def test_server_khong_build_bang_compose_local(monkeypatch, tmp_path):
    """compose.local.yml nối mạng autofill_hcc_net và dùng chung Mongo của stack đang chạy: trên server đó là production."""
    config = _server(monkeypatch, tmp_path, COMPOSE_FILE=str(tmp_path / "compose.local.yml"))
    assert any("compose.server.yml" in p for p in config.server_problems())


def test_repo_backend_tren_server_phai_bat_khu_lam_viec(monkeypatch, tmp_path):
    """Cài từ repo backend (nhánh auto-fix) thì không có code extension: tắt khu làm việc là agent sửa nhầm chỗ."""
    config = _server(monkeypatch, tmp_path, BE_REPO_LAYOUT=True, USE_WORKSPACE=False)
    assert any("khu làm việc" in p for p in config.server_problems())
    config = _server(monkeypatch, tmp_path, BE_REPO_LAYOUT=True, USE_WORKSPACE=True)
    assert config.server_problems() == []


def test_bien_compose_chi_truyen_khi_build_bang_file_rieng(monkeypatch, tmp_path):
    monkeypatch.setattr(verify, "COMPOSE_FILE", "")
    assert verify._compose_env() is None
    monkeypatch.setattr(verify, "COMPOSE_FILE", str(tmp_path / "compose.server.yml"))
    monkeypatch.setattr(verify, "BE", tmp_path / "workspace" / "auto-fill-hcc-backend")
    monkeypatch.setattr(verify, "MAIN_BE", tmp_path / "clone")
    env = verify._compose_env()
    assert env["AUTOTEST_BE_DIR"].endswith("auto-fill-hcc-backend")
    assert env["AUTOTEST_MAIN_ENV"] == str(tmp_path / "clone" / ".env")
    assert env["AUTOTEST_DATA_DIR"].endswith("_backend_data")



def test_moi_luong_song_song_mot_khu_lam_viec_va_backend_thu_rieng(tmp_path):
    """AUTOTEST_SLOT = 2 (luồng 3): khu làm việc, cổng, project compose, tag image, file đánh dấu riêng; agent bị chặn đọc
    khu làm việc của luồng khác. Chạy ở tiến trình riêng vì config đọc biến môi trường lúc import."""
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path

    agents = Path(__file__).resolve().parents[1]
    probe = (
        "import json, config, verify, claude_runner, workspace\n"
        "cmd, cwd, service = verify._compose()\n"
        "env = verify._compose_env()\n"
        "zero = verify._compose(0)[0]\n"
        "print(json.dumps({'ws': str(config.WORKSPACE), 'be': config.BACKEND_URL, 'ext': config.EXTENSION_BACKEND,"
        " 'cases': str(config.CASES), 'slots': config.SLOTS, 'cmd': cmd, 'zero': zero, 'port': env['AUTOTEST_TEST_PORT'],"
        " 'tag': env['AUTOTEST_IMAGE_TAG'], 'data': env['AUTOTEST_DATA_DIR'], 'mark': verify._STACK_MARK.name,"
        " 'deny': claude_runner._DENY_READ, 'other': str(config.slot_cases(0)), 'back0': config.slot_backend(0)}))\n"
    )
    base = tmp_path / "ws"
    env = {**os.environ, "AUTOTEST_NO_ENV_FILE": "1", "AUTOTEST_WORKSPACE": "1", "AUTOTEST_SLOT": "2",
           "AUTOTEST_WORKSPACE_DIR": str(base), "AUTOTEST_SLOTS": "4", "PYTHONUTF8": "1"}
    for key in ("AUTOTEST_BACKEND", "AUTOTEST_SOURCE_MONGO_URI", "AUTOTEST_COMPOSE_FILE", "AUTOTEST_EXTENSION_BACKEND"):
        env.pop(key, None)
    out = subprocess.run([sys.executable, "-c", probe], cwd=agents, env=env, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout.strip().splitlines()[-1])
    assert Path(got["ws"]) == base.with_name("ws-3").resolve() and Path(got["cases"]) == base.with_name("ws-3").resolve() / "auto-test-hcc/runs"
    assert got["be"] == "http://127.0.0.1:12027" and got["ext"] == "http://localhost:12027" and got["slots"] == 4
    assert got["cmd"][-2:] == ["-p", "auto-test-hcc-be-3"] and "-p" not in got["zero"]  # luồng 1 giữ project cũ
    assert (got["port"], got["tag"], got["mark"]) == ("12027", "autotest-3", "_stack-3.json")
    assert got["data"].endswith("_backend_data-3") and got["back0"] == "http://127.0.0.1:12025"
    assert Path(got["other"]) == base.resolve() / "auto-test-hcc/runs"
    deny = " ".join(got["deny"])
    assert "/ws/**" in deny and "/ws-2/**" in deny and "/ws-3/**" not in deny  # cấm luồng khác, không cấm chính mình


def test_backend_thu_chet_luc_khoi_dong_bao_dong_loi_trong_log(monkeypatch):
    """Healthz trượt vì app chết lúc khởi động (thiếu thư viện): ca báo đúng dòng lỗi trong log container, không để người
    xem tưởng mất mạng như câu "Server disconnected" của healthz."""
    log = ("app-1  |     from cryptography.fernet import Fernet\n"
           "app-1  | ModuleNotFoundError: No module named 'cryptography'\n")
    calls = []

    def fake_run(cmd, cwd, timeout, cancel, env=None):
        calls.append(cmd)
        return 0, log if "logs" in cmd else ""

    clock = iter([0, 0, 200])
    monkeypatch.setattr(verify, "run", fake_run)
    monkeypatch.setattr(verify, "healthz", lambda backend=None: (False, "RemoteProtocolError: Server disconnected"))
    monkeypatch.setattr(verify.time, "monotonic", lambda: next(clock, 200))
    monkeypatch.setattr(verify.time, "sleep", lambda _s: None)
    result = verify.deploy(verify.threading.Event())
    assert not result["ok"] and result["step"] == "healthz"
    assert result["health"].startswith("ModuleNotFoundError: No module named 'cryptography'")
    assert any("logs" in cmd for cmd in calls)
    assert verify.crash_line("INFO:     Application startup complete.") == ""
