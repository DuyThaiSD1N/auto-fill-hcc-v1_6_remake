"""Cấu hình dịch vụ agent. Chỉ đọc .env của backend, không ghi gì vào thư mục backend."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

AGENTS_DIR = Path(__file__).resolve().parent
ROOT = AGENTS_DIR.parent  # auto-test-hcc/
# Repo người phát triển đang làm (chứa auto-test-hcc, .env của backend local). Agent KHÔNG sửa code ở đây khi bật khu
# làm việc: REPO dưới đây là khu làm việc riêng.
MAIN = ROOT.parent
# Hai bố cục: monorepo (auto-test-hcc/ nằm cạnh auto-fill-hcc-backend/ và 2 extension) hoặc repo backend
# dev-f19/auto-fill-hcc-backend (auto-test-hcc/ nằm ngay trong gốc repo backend, cạnh app/ — nhánh auto-fix, cách cài lên server
# production). Bố cục repo backend không có code 2 extension nên luôn sửa trong khu làm việc (clone riêng 3 repo thật).
BE_REPO_LAYOUT = (MAIN / "app").is_dir() and (MAIN / "compose.prod.yml").is_file()


def _load_env_file(path: Path) -> None:
    """server.env (gitignore) của máy server. Biến đặt sẵn trong môi trường (systemd) được ưu tiên hơn file."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if sep:
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


if os.environ.get("AUTOTEST_NO_ENV_FILE") != "1":
    _load_env_file(ROOT / "server.env")

# Token GitHub của server (đọc 3 repo + đẩy nhánh AUTOTEST_PUSH_BRANCH). Đưa vào git qua biến GIT_CONFIG_* (header HTTP), không
# ghi vào .git/config, URL hay file nào agent đọc được. claude_runner bỏ các biến này khỏi môi trường của agent.
_GITHUB_HEADER_KEY = "http.https://github.com/.extraheader"


def _github_git_auth(token: str) -> None:
    count = int(os.environ.get("GIT_CONFIG_COUNT", "0") or 0)
    if any(os.environ.get(f"GIT_CONFIG_KEY_{i}") == _GITHUB_HEADER_KEY for i in range(count)):
        return  # tiến trình con (orchestrator) đã nhận sẵn từ tiến trình cha
    import base64
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    os.environ[f"GIT_CONFIG_KEY_{count}"] = _GITHUB_HEADER_KEY
    os.environ[f"GIT_CONFIG_VALUE_{count}"] = f"AUTHORIZATION: basic {basic}"
    os.environ["GIT_CONFIG_COUNT"] = str(count + 1)


if os.environ.get("AUTOTEST_GITHUB_TOKEN"):
    _github_git_auth(os.environ["AUTOTEST_GITHUB_TOKEN"])

# Khu làm việc (mặc định trên máy local): mỗi ca agent sửa trong một cây code sạch, đặt đúng tag release đang chạy
# production của 3 repo thật, không đụng thư mục làm việc của người phát triển; build và chạy lại trên backend thử riêng
# (deploy/compose.local.yml, 12025). Server (cách B) giữ kiểu cũ: REPO là bản clone trên server.
_ON_PROD_HOST = bool(os.environ.get("AUTOTEST_SOURCE_MONGO_URI")) and not os.environ.get("AUTOTEST_SOURCE_SSH")
USE_WORKSPACE = os.environ.get("AUTOTEST_WORKSPACE", "0" if _ON_PROD_HOST and not BE_REPO_LAYOUT else "1") == "1"
# Phải nằm NGOÀI mọi repo git: đặt trong repo của người phát triển thì Claude lấy gốc repo đó làm gốc dự án, agent đọc
# chứng cứ / code theo đường dẫn của repo người phát triển (bị chặn, và là code khác production) — lỗi gặp ngày 17/11/2026.
_WORKSPACE_BASE = Path(os.environ.get("AUTOTEST_WORKSPACE_DIR", str(Path.home() / ".autotest-hcc" / "workspace"))).resolve()

# Chạy nhiều ca cùng lúc (người dùng yêu cầu 06/12/2026): mỗi LUỒNG có khu làm việc + backend thử riêng, nên các ca không
# giẫm code / stack Docker của nhau. Luồng 0 giữ nguyên đường dẫn và cổng cũ (~/.autotest-hcc/workspace, 12025); luồng k
# (k ≥ 1) dùng workspace-<k+1>, cổng 12025+k, project compose auto-test-hcc-be-<k+1>. server.Service chạy mỗi ca trong một
# tiến trình con đặt AUTOTEST_SLOT = số luồng, mọi hằng bên dưới tự đổi theo luồng đó.
SLOT = max(0, int(os.environ.get("AUTOTEST_SLOT", "0") or 0))
# Trần cứng số luồng: cổng backend thử 12025..12029.
MAX_SLOTS = 5


def slot_tag(slot: int) -> str:
    """Hậu tố tên của luồng: "" cho luồng 0 (giữ tên cũ), "-2", "-3"… cho các luồng thêm."""
    return "" if slot <= 0 else f"-{slot + 1}"


def slot_workspace(slot: int) -> Path:
    return _WORKSPACE_BASE if slot <= 0 else _WORKSPACE_BASE.with_name(f"{_WORKSPACE_BASE.name}{slot_tag(slot)}")


SLOT_TAG = slot_tag(SLOT)
WORKSPACE = slot_workspace(SLOT)
REPO = WORKSPACE if USE_WORKSPACE else MAIN
BE = REPO / "auto-fill-hcc-backend"
# Backend local của người phát triển: chỉ đọc .env (Mongo, OCR, LLM) để backend thử dùng chung cấu hình. Bố cục repo backend:
# chính gốc repo (cách cài cũ từ nhánh auto-fix của repo backend, .env chép từ production).
MAIN_BE = MAIN if BE_REPO_LAYOUT else MAIN / "auto-fill-hcc-backend"
RUNS = ROOT / "runs"
# Chứng cứ của ca phải nằm trong cây agent đọc được (cwd = REPO). Máy cũ: trùng RUNS.
CASES = REPO / "auto-test-hcc" / "runs"
# Bộ ca hồi quy (mục 2): ẩn danh, commit được, chạy được trong CI bằng regression/run.py.
REGRESSION = ROOT / "regression"
REGRESSION_CASES = Path(os.environ.get("AUTOTEST_REGRESSION_CASES", str(REGRESSION / "cases")))

# 3 repo thật. tags = mẫu tag release (mới nhất theo số phiên bản = đang chạy production); ref = ép một ref khác
# (vd origin/main); base = nhánh để mở PR cho nhánh agent/<mã ca>.
COMPONENTS = [
    {
        "dir": "auto-fill-hcc-backend",
        "url": os.environ.get("AUTOTEST_BE_GIT_URL", "https://github.com/dev-f19/auto-fill-hcc-backend.git"),
        "tags": os.environ.get("AUTOTEST_BE_TAGS", "v20*"),
        "ref": os.environ.get("AUTOTEST_BE_REF", ""),
        "base": os.environ.get("AUTOTEST_BE_BASE", "main"),
    },
    {
        "dir": "auto-fill-hcc-extension",
        "url": os.environ.get("AUTOTEST_EXT_GIT_URL", "https://github.com/dev-f19/auto-fill-hcc-extension.git"),
        "tags": os.environ.get("AUTOTEST_EXT_TAGS", "autofill-v*"),
        "ref": os.environ.get("AUTOTEST_EXT_REF", ""),
        "base": os.environ.get("AUTOTEST_EXT_BASE", "main"),
    },
    {
        "dir": "tro-ly-nguoi-dan-extension-main",
        "url": os.environ.get("AUTOTEST_TROLY_GIT_URL", "https://github.com/dev-f19/tro-ly-nguoi-dan-extension.git"),
        "tags": os.environ.get("AUTOTEST_TROLY_TAGS", "handfree-v*"),
        "ref": os.environ.get("AUTOTEST_TROLY_REF", ""),
        "base": os.environ.get("AUTOTEST_TROLY_BASE", "main"),
    },
]
# Khu làm việc: bản sửa đạt → nhánh agent/<mã ca> trên đúng repo thật của phần bị sửa (mục 3). 0 = không push.
WORKSPACE_PUSH = os.environ.get("AUTOTEST_WORKSPACE_PUSH", "1") == "1"
# Đặt (vd auto-fix, người dùng chốt 08/12/2026) thì bản sửa đạt là commit NỐI TIẾP lên nhánh này của repo bị sửa (không force),
# thay cho nhánh agent/<mã ca>; nên đặt kèm AUTOTEST_*_REF=origin/<nhánh> để ca sau dựng trên bản sửa của ca trước.
# `publish.py sync` (timer autotest-sync) ghép nhánh base (main) vào nhánh này. Không bao giờ được trùng nhánh base.
PUSH_BRANCH = os.environ.get("AUTOTEST_PUSH_BRANCH", "").strip()
SUPPORT = AGENTS_DIR / "support"
EXT = REPO / "auto-fill-hcc-extension"
TROLY = REPO / "tro-ly-nguoi-dan-extension-main"
# Profile Chromium của bot: giữ phiên VNeID qua các lần chạy, đã gitignore, agent bị chặn đọc.
PROFILE = ROOT / ".profile"
CDP_PORT = int(os.environ.get("AUTOTEST_CDP_PORT", "9339"))

# Chỉ nghe 127.0.0.1: dịch vụ này sửa được code, không được lộ ra mạng LAN. Web vào qua nginx của test-fe.
HOST = "127.0.0.1"
PORT = int(os.environ.get("AUTOTEST_PORT", "12009"))
# Backend chạy code đang sửa: chạy lại 5 lần, healthz sau build. Dùng 127.0.0.1, không dùng localhost: [::1]:12005 có
# thể treo do wslrelay. Trên server đây là backend thử (compose.server.yml), KHÔNG phải backend production.
# Khu làm việc: backend thử 12025 build từ khu làm việc (12015 là stack toàn trình); 12005 của người phát triển giữ nguyên.
# Luồng k chạy song song: 12025+k.
_TEST_PORT_BASE = 12025


def slot_port(slot: int) -> int:
    return _TEST_PORT_BASE + max(0, slot)


_TEST_PORT = str(slot_port(SLOT)) if USE_WORKSPACE else "12005"
BACKEND_URL = os.environ.get("AUTOTEST_BACKEND", f"http://127.0.0.1:{_TEST_PORT}").rstrip("/")
# Backend kiểm tài khoản super_admin của web. Server: backend production (trolyhoso). Máy local: backend 12005 của người
# phát triển (cùng Mongo với backend thử nên cùng tài khoản).
AUTH_BACKEND_URL = os.environ.get("AUTOTEST_AUTH_BACKEND", "http://127.0.0.1:12005").rstrip("/")
# Extension trong cửa sổ bot phải trỏ đúng backend chạy code đang sửa (đối chiếu với api/config.js).
EXTENSION_BACKEND = os.environ.get("AUTOTEST_EXTENSION_BACKEND", f"http://localhost:{_TEST_PORT}").rstrip("/")

# Nguồn req: Mongo + thư mục upload của backend thật. Để trống = Mongo local đọc theo .env của backend (máy local).
# Trên server trolyhoso: Mongo production qua tài khoản CHỈ ĐỌC, uploads production chỉ đọc.
SOURCE_MONGO_URI = os.environ.get("AUTOTEST_SOURCE_MONGO_URI", "")
SOURCE_DB = os.environ.get("AUTOTEST_SOURCE_DB", "")
SOURCE_UPLOADS = os.environ.get("AUTOTEST_SOURCE_UPLOADS", "")
# Thư mục agent không được Read dù ngoài repo (vd thư mục deploy production chứa .env + data), cách nhau dấu phẩy.
DENY_READ_DIRS = [p.strip() for p in os.environ.get("AUTOTEST_DENY_READ_DIRS", "").split(",") if p.strip()]
# Mongo của backend chạy thử: xoá cache OCR, đọc trace của lượt chạy lại. Trống = trùng nguồn (máy local).
TEST_MONGO_URI = os.environ.get("AUTOTEST_TEST_MONGO_URI", "")
TEST_DB = os.environ.get("AUTOTEST_TEST_DB", "")
# Build backend thử. Trống = compose.prod.yml của backend (máy local). Trên server bắt buộc là compose.server.yml,
# vì compose.prod.yml trên server trolyhoso sẽ build đè backend production.
COMPOSE_FILE = os.environ.get("AUTOTEST_COMPOSE_FILE", str(ROOT / "deploy" / "compose.local.yml") if USE_WORKSPACE else "")
# compose.local.yml và compose.server.yml đều đặt tên service `autotest-app`; chỉ compose.prod.yml (máy local cũ) là `app`.
COMPOSE_SERVICE = os.environ.get("AUTOTEST_COMPOSE_SERVICE", "autotest-app" if USE_WORKSPACE or _ON_PROD_HOST else "app")


def slot_project(slot: int) -> str:
    """Project compose của backend thử luồng ``slot`` ("" = tên khai trong file compose, luồng 0)."""
    return "" if slot <= 0 else f"auto-test-hcc-be{slot_tag(slot)}"
# Nguồn req trên máy khác (trolysoao) đọc từ máy local qua SSH: user@host + khoá bị giới hạn (remote.py). Khi đặt,
# AUTOTEST_SOURCE_MONGO_URI trỏ đầu local của đường hầm (cổng thứ nhất của AUTOTEST_SOURCE_TUNNEL).
SOURCE_SSH = os.environ.get("AUTOTEST_SOURCE_SSH", "")
SOURCE_SSH_KEY = os.environ.get("AUTOTEST_SOURCE_SSH_KEY", "")
SOURCE_TUNNEL = os.environ.get("AUTOTEST_SOURCE_TUNNEL", "12024:127.0.0.1:12004")
# Đưa web 12008 của máy này lên server qua đường hầm ngược (ssh -R, cùng khoá): "<cổng loopback server>:<host>:<cổng local>",
# vd 12018:127.0.0.1:12008. Trên server một container socat mở cổng đó ra IP Tailscale của server (HUONG-DAN-SERVER.md mục A).
PUBLISH_WEB = os.environ.get("AUTOTEST_PUBLISH_WEB", "")
# Kho lưu trữ "Quản lý nội bộ" (archive.py): đọc req mà backend production đã xoá sau ~30 phút. Trên server production dùng
# tài khoản dịch vụ riêng do đơn vị cấp (chỉ đọc). Chỉ đặt trong server.env (gitignore), không bao giờ ghi vào code / tài liệu.
ARCHIVE_URL = os.environ.get("AUTOTEST_ARCHIVE_URL", "")
ARCHIVE_USER = os.environ.get("AUTOTEST_ARCHIVE_USER", "")
ARCHIVE_PASSWORD = os.environ.get("AUTOTEST_ARCHIVE_PASSWORD", "")
# Chế độ server = dịch vụ chạy NGAY TRÊN máy production (uploads trên đĩa). Đọc từ xa qua SSH thì vẫn là máy local.
SERVER_MODE = bool(SOURCE_MONGO_URI) and not SOURCE_SSH

# Số ca chạy cùng lúc (mặc định 3, đặt AUTOTEST_SLOTS trong server.env). Chỉ máy local có khu làm việc mới chạy song song:
# kiểu cũ sửa thẳng repo người phát triển (một cây code), server production build compose.server.yml có Mongo thử riêng
# của một project, và AUTOTEST_BACKEND ép một backend thử cố định → một luồng.
_PARALLEL_OK = USE_WORKSPACE and not SERVER_MODE and not os.environ.get("AUTOTEST_BACKEND")
SLOTS = max(1, min(int(os.environ.get("AUTOTEST_SLOTS", "3") or 3), MAX_SLOTS)) if _PARALLEL_OK else 1


def slot_cases(slot: int) -> Path:
    """Thư mục chứng cứ các ca của luồng ``slot`` (CASES của tiến trình con chạy luồng đó)."""
    return (slot_workspace(slot) if USE_WORKSPACE else MAIN) / "auto-test-hcc" / "runs"


def slot_backend(slot: int) -> str:
    """Backend thử của luồng ``slot``; luồng của chính tiến trình này thì theo BACKEND_URL (có thể đặt tay)."""
    return BACKEND_URL if slot == SLOT or not USE_WORKSPACE else f"http://127.0.0.1:{slot_port(slot)}"

def _names(value: str) -> frozenset[str]:
    return frozenset(name.strip().lower() for name in value.split(",") if name.strip())


# Hai loại tài khoản của Agent tự sửa (người dùng yêu cầu 06/12/2026). Tester: tạo ca (mã req + lỗi + số lần chạy / vòng sửa),
# đọc kế hoạch của trọng tài rồi gửi feedback cho dev; không cho agent sửa code, không duyệt bản sửa (tester thường không có
# GitHub để đẩy nhánh). Dev: mọi quyền của tester, nhận feedback rồi cho agent sửa code, duyệt, build, hoàn tác. Đăng nhập vẫn là
# tài khoản super_admin của backend; dịch vụ phân vai theo tên đăng nhập trong hai biến dưới (cách nhau dấu phẩy, đặt trong
# server.env). Đặt AUTOTEST_DEVS thì ai không có tên là tester; chỉ đặt AUTOTEST_TESTERS thì ai không có tên là dev; không đặt
# biến nào thì ai cũng là dev, như trước khi chia vai.
DEV_USERS = _names(os.environ.get("AUTOTEST_DEVS", ""))
TESTER_USERS = _names(os.environ.get("AUTOTEST_TESTERS", ""))


def account_role(username: str | None) -> str:
    """'dev' hoặc 'tester' của một tài khoản đăng nhập web."""
    name = (username or "").strip().lower()
    if name in DEV_USERS:
        return "dev"
    if name in TESTER_USERS or DEV_USERS:
        return "tester"
    return "dev"


def roles_split() -> bool:
    """Máy này có chia vai tester / dev không (có đặt một trong hai biến)."""
    return bool(DEV_USERS or TESTER_USERS)


# Bản sửa đạt: commit vào nhánh <tiền tố><mã ca> rồi push lên remote này. Trống = không commit (máy local).
GIT_REMOTE = os.environ.get("AUTOTEST_GIT_REMOTE", "")
GIT_BRANCH_PREFIX = os.environ.get("AUTOTEST_GIT_BRANCH_PREFIX", "agent/")
# noVNC của màn hình ảo cửa sổ bot (server không có màn hình). Trống = cửa sổ nằm trên máy đang chạy dịch vụ.
VNC_ENABLED = os.environ.get("AUTOTEST_VNC", "") == "1"


def server_problems() -> list[str]:
    """Cấu hình khiến dịch vụ đụng vào production (server) hoặc vào backend của người phát triển (khu làm việc).
    Có lỗi thì không khởi động."""
    if USE_WORKSPACE and not SERVER_MODE:
        problems = []
        if not COMPOSE_FILE or Path(COMPOSE_FILE).name == "compose.prod.yml":
            problems.append("Khu làm việc phải build bằng deploy/compose.local.yml: compose.prod.yml là stack 12005 của người phát triển.")
        if BACKEND_URL == AUTH_BACKEND_URL:
            problems.append("AUTOTEST_BACKEND (backend thử) đang trùng backend 12005 của người phát triển.")
        return problems
    if not SERVER_MODE:
        return []
    problems = []
    if BE_REPO_LAYOUT and not USE_WORKSPACE:
        problems.append("auto-test-hcc nằm trong repo backend (không có code extension): phải bật khu làm việc, bỏ AUTOTEST_WORKSPACE=0.")
    if not COMPOSE_FILE or Path(COMPOSE_FILE).name == "compose.prod.yml":
        problems.append("Thiếu AUTOTEST_COMPOSE_FILE trỏ compose.server.yml: build bằng compose.prod.yml là đè backend production.")
    elif Path(COMPOSE_FILE).name == "compose.local.yml":
        problems.append("Server phải build bằng deploy/compose.server.yml: compose.local.yml nối mạng autofill_hcc_net và dùng chung "
                        "Mongo của stack production.")
    if not TEST_MONGO_URI or TEST_MONGO_URI == SOURCE_MONGO_URI:
        problems.append("AUTOTEST_TEST_MONGO_URI phải là Mongo của backend thử, khác Mongo production.")
    if BACKEND_URL == AUTH_BACKEND_URL:
        problems.append("AUTOTEST_BACKEND (backend thử) đang trùng AUTOTEST_AUTH_BACKEND (production).")
    if not SOURCE_UPLOADS or not Path(SOURCE_UPLOADS).is_dir():
        problems.append(f"AUTOTEST_SOURCE_UPLOADS không phải thư mục: {SOURCE_UPLOADS!r}")
    return problems

MODEL_ANALYST = os.environ.get("AUTOTEST_MODEL_ANALYST", "sonnet")
MODEL_ARBITER = os.environ.get("AUTOTEST_MODEL_ARBITER", "opus")
MODEL_FIXER = os.environ.get("AUTOTEST_MODEL_FIXER", "opus")

AGENT_TIMEOUT_S = 15 * 60
FIXER_TIMEOUT_S = 25 * 60
AGENT_BUDGET_USD = float(os.environ.get("AUTOTEST_AGENT_BUDGET_USD", "6"))
# Trần cả job: chạm trần thì dừng và hoàn tác, tránh vòng lặp đốt tiền khi agent không hội tụ.
JOB_BUDGET_USD = float(os.environ.get("AUTOTEST_JOB_BUDGET_USD", "30"))

# Mặc định 2 lần chạy, 2 vòng sửa (người dùng chốt 06/12/2026, trước đây 5 lần / 3 vòng); web vẫn cho chọn tới trần.
DEFAULT_RUNS = 2
MAX_RUNS = 5
DEFAULT_ROUNDS = 2
MAX_ROUNDS = 3
# Số lần agent sửa được phép vá lại khi test đỏ, trong cùng một vòng.
MAX_REPAIRS = 2
# Bản sửa qua test xong phải có người bấm duyệt mới được build/nạp extension. Quá giờ không ai duyệt thì hoàn tác và
# kết thúc: mỗi ca chờ duyệt giữ chỗ một luồng (khu làm việc + backend thử), không được giữ mãi.
APPROVAL_TIMEOUT_S = int(os.environ.get("AUTOTEST_APPROVAL_TIMEOUT_MIN", "60")) * 60
# Giữ ca (09/12/2026): bước gọi ra ngoài lỗi (mất mạng) hoặc người dùng bấm Tạm dừng thì tiến trình con giữ nguyên mọi thứ chờ
# người bấm Chạy lại / Tiếp tục. Ca đang giữ vẫn chiếm một luồng nên cũng có hạn: quá giờ thì làm như trước khi có nút
# (bước lỗi thì kết thúc / đi tiếp như cũ, tạm dừng thì tự chạy tiếp).
HOLD_TIMEOUT_S = int(os.environ.get("AUTOTEST_HOLD_TIMEOUT_MIN", "120")) * 60
# Số lượt gọi /api/v2/process cùng lúc, giống web Kiểm thử: đủ nhanh mà không dồn tải OCR/LLM.
REPLAY_CONCURRENCY = 2
REPLAY_TIMEOUT_S = 300
# Ngưỡng "chậm" (người dùng chốt 14/12/2026): một lượt điền / đính kèm bắt người dùng chờ backend quá 60 giây là chậm.
# Đo trên thời gian chờ backend ghi ở trace_steps.timing.wait (không gồm phần extension gõ / tải tệp lên cổng).
SLOW_S = int(os.environ.get("AUTOTEST_SLOW_S", "60"))


@lru_cache(maxsize=1)
def backend_env() -> dict[str, str]:
    env: dict[str, str] = {}
    path = MAIN_BE / ".env"  # khu làm việc không có .env: luôn đọc .env của backend local
    if not path.is_file():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if sep:
            env[key.strip()] = value.strip().strip('"').strip("'")
    return env
