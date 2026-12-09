"""Chạy một agent bằng Claude Code headless (claude -p).

Mỗi agent bị giới hạn ngay từ dòng lệnh, không dựa vào lời dặn trong prompt:
- --tools chỉ gồm tool cần thiết: không ai có Bash (nên không chạy được git, docker), không có WebFetch;
- --strict-mcp-config tắt MCP: agent không chạm được Gmail/Drive của người dùng;
- --setting-sources project bỏ allowlist cá nhân trong settings của người dùng;
- dontAsk: thứ gì không được cho phép thì tự bị từ chối.
"""
from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from pathlib import Path

from config import AGENT_BUDGET_USD, DENY_READ_DIRS, MAIN, MAX_SLOTS, REPO, SLOT, SOURCE_UPLOADS, USE_WORKSPACE, slot_workspace
from verify import Stopped

READ_TOOLS = ["Read", "Grep", "Glob"]
# .env có secret; data/ là giấy tờ của mọi người dân, agent chỉ được đọc bản sao của đúng ca này.
_DENY_READ = [
    "Read(**/.env)", "Read(**/.env.*)", "Read(auto-fill-hcc-backend/data/**)", "Read(auto-test-hcc/.profile/**)",
    "Read(auto-test-hcc/server.env)", "Read(~/.ssh/**)", "Read(~/.git-credentials)", "Read(~/.config/gh/**)",
    # Server trolyhoso: Read đọc được cả đường dẫn tuyệt đối ngoài repo → chặn thư mục production (.env, uploads mọi
    # người dân). "//" đầu là đường dẫn tuyệt đối trong luật quyền của Claude Code.
    *(f"Read(//{Path(p).resolve().as_posix().lstrip('/')}/**)" for p in (*DENY_READ_DIRS, SOURCE_UPLOADS) if p),
]


def _absolute_rules(path: Path, tree: bool, tool: str = "Read") -> list[str]:
    """Luật cho đường dẫn tuyệt đối, ghi cả dạng ổ đĩa Windows (C:/…) lẫn dạng POSIX (/c/…) cho chắc."""
    posix = path.resolve().as_posix()
    forms = {posix.lstrip("/")}
    if len(posix) > 2 and posix[1] == ":":
        forms.add(f"{posix[0].lower()}{posix[2:]}")
    return [f"{tool}(//{form}{'/**' if tree else ''})" for form in sorted(forms)]


# Khu làm việc: agent chỉ được thấy code production trong khu làm việc. Repo của người phát triển (code khác production,
# .env, data giấy tờ, runs mọi ca) cấm đọc lẫn sửa — ngày 17/11 trọng tài đọc nhầm mapper ở đây rồi kết luận sai.
_DENY_EDIT_ABS = [*_absolute_rules(MAIN, True, "Edit"), *_absolute_rules(MAIN, True, "Write")] if USE_WORKSPACE else []
if USE_WORKSPACE:
    _DENY_READ.extend(_absolute_rules(MAIN, True))
    # Chạy song song: khu làm việc của luồng khác chứa code đang sửa dở + giấy tờ thật của ca khác → cấm đọc lẫn sửa.
    for _other in range(MAX_SLOTS):
        if _other != SLOT:
            _DENY_READ.extend(_absolute_rules(slot_workspace(_other), True))
            _DENY_EDIT_ABS.extend(_absolute_rules(slot_workspace(_other), True, "Edit"))
            _DENY_EDIT_ABS.extend(_absolute_rules(slot_workspace(_other), True, "Write"))
_BE_SCOPE = ["auto-fill-hcc-backend/app/**", "auto-fill-hcc-backend/tests/**"]
_EXT_SCOPE = ["auto-fill-hcc-extension/**"]
_TROLY_SCOPE = ["tro-ly-nguoi-dan-extension-main/**"]
# Cùng danh sách với codeguard.FORBIDDEN: chặn ở đây là từ chối ngay, codeguard là lớp kiểm lại sau khi sửa.
_DENY_EDIT = [
    "auto-fill-hcc-backend/tests/conftest.py",
    "auto-fill-hcc-extension/api/config.js",
    "auto-fill-hcc-extension/manifest.json",
    "auto-fill-hcc-extension/content/form-snapshot/**",
    "auto-fill-hcc-extension/background/form-snapshot.js",
    "tro-ly-nguoi-dan-extension-main/api/config.js",
    "tro-ly-nguoi-dan-extension-main/manifest.json",
    "tro-ly-nguoi-dan-extension-main/content/form-snapshot/**",
    "tro-ly-nguoi-dan-extension-main/lib/formSnapshotOutbox.js",
]
_KEEP_ENV = {"CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR"}


class AgentError(Exception):
    pass


@dataclass
class AgentResult:
    output: dict
    session_id: str
    cost: float
    turns: int
    denied: list[str] = field(default_factory=list)
    seconds: int = 0  # orchestrator ghi, tính cả lần thử lại


def available() -> str | None:
    return shutil.which("claude")


def _child_env() -> dict:
    """Bỏ biến phiên Claude Code của tiến trình cha, kẻo dịch vụ khởi động từ một phiên khác bị coi là lồng nhau.

    Tắt auto-memory: agent chạy với cwd = repo nên dùng chung thư mục memory ~/.claude/projects/<repo>/memory với
    phiên Claude Code của người dùng, tự ghi ghi nhớ vào đó → codeguard báo "sửa ngoài phạm vi" và dừng job.
    """
    env = {k: v for k, v in os.environ.items() if not ((k.startswith("CLAUDE") or k == "AI_AGENT") and k not in _KEEP_ENV)
           and k != "AUTOTEST_GITHUB_TOKEN" and not k.startswith("GIT_CONFIG_")}
    env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
    return env


def _kill(proc: subprocess.Popen) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.kill()


def _brief(block: dict) -> str:
    args = block.get("input") or {}
    target = args.get("file_path") or args.get("pattern") or args.get("path") or ""
    return f"{block.get('name')} {str(target).replace(str(REPO), '').lstrip(chr(92) + '/')}".strip()[:200]


def run_agent(
    *,
    model: str,
    effort: str,
    system: str,
    prompt: str,
    schema: dict,
    timeout: int,
    cancel: threading.Event,
    on_event: Callable[[str], None],
    can_edit: bool = False,
    edit_extension: bool = False,
    resume: str | None = None,
    touched: list[str] | None = None,
    edit_troly: bool = False,
    create_under: list[str] | None = None,
    edit_backend: bool = True,
) -> AgentResult:
    """``touched`` nhận đường dẫn ngay khi agent Edit / Write, để dù agent chết giữa chừng vẫn biết file nào phải hoàn tác.

    Mặc định agent chỉ có Edit, không có Write: không tạo được file mới. ``create_under`` (thư mục tính từ gốc repo, người dùng
    chốt 09/12/2026: chỉ thư mục pipeline của ca) thì có thêm Write nhưng chỉ trong các thư mục đó, vd thêm attach/dinh_kem_tach/
    khi thủ tục chưa hỗ trợ tách giấy tờ. ``edit_troly``: cho sửa extension trợ lý. ``edit_backend=False``: vòng sửa extension
    (orchestrator FIX_EXT) không được đụng backend.
    """
    claude = available()
    if not claude:
        raise AgentError("Không tìm thấy lệnh claude trên máy")
    write_dirs = [d.strip("/") for d in create_under or [] if d.strip("/")] if can_edit else []
    tools = [*READ_TOOLS, "Edit", *(["Write"] if write_dirs else [])] if can_edit else READ_TOOLS
    paths = [*(_BE_SCOPE if edit_backend else []), *(_EXT_SCOPE if edit_extension else []), *(_TROLY_SCOPE if edit_troly else [])]
    allowed = ([*READ_TOOLS, *(f"Edit({path})" for path in paths), *(f"Write({d}/**)" for d in write_dirs)]
               if can_edit else READ_TOOLS)
    denied = ([*_DENY_READ, *(f"Edit({path})" for path in _DENY_EDIT), *(f"Write({path})" for path in _DENY_EDIT), *_DENY_EDIT_ABS]
              if can_edit else _DENY_READ)
    cmd = [
        claude, "-p",
        "--model", model,
        "--effort", effort,
        "--output-format", "stream-json", "--verbose",
        "--tools", ",".join(tools),
        "--allowed-tools", " ".join(allowed),
        "--disallowed-tools", " ".join(denied),
        "--permission-mode", "dontAsk",
        "--permission-prompts", "none",
        "--strict-mcp-config",
        "--setting-sources", "project",
        "--disable-slash-commands",
        "--max-budget-usd", str(AGENT_BUDGET_USD),
        "--json-schema", json.dumps(schema, ensure_ascii=False),
        "--append-system-prompt", system,
    ]
    if resume:
        cmd += ["--resume", resume]

    proc = subprocess.Popen(
        cmd, cwd=REPO, env=_child_env(),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )
    lines: queue.Queue[str | None] = queue.Queue()

    def pump() -> None:
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=pump, daemon=True).start()
    try:
        proc.stdin.write(prompt)
        proc.stdin.close()
    except OSError:
        pass  # tiến trình chết sớm: lý do nằm trong stdout, xử lý ở dưới

    deadline = time.monotonic() + timeout
    tail: list[str] = []
    result: dict | None = None
    while True:
        if cancel.is_set():
            _kill(proc)
            raise Stopped()
        if time.monotonic() > deadline:
            _kill(proc)
            raise AgentError(f"Agent quá thời gian {timeout // 60} phút")
        try:
            line = lines.get(timeout=0.5)
        except queue.Empty:
            continue
        if line is None:
            break
        try:
            event = json.loads(line)
        except ValueError:
            tail = [*tail[-4:], line.strip()[:300]]
            continue
        if event.get("type") == "assistant":
            for block in (event.get("message") or {}).get("content") or []:
                if block.get("type") == "tool_use" and block.get("name") != "StructuredOutput":
                    if touched is not None and block.get("name") in ("Edit", "Write") and (block.get("input") or {}).get("file_path"):
                        touched.append(block["input"]["file_path"])
                    on_event(_brief(block))
        elif event.get("type") == "result":
            result = event

    proc.wait(timeout=30)
    if result is None:
        raise AgentError("Agent dừng mà không có kết quả: " + " | ".join(tail)[:500])
    if result.get("is_error") or not isinstance(result.get("structured_output"), dict):
        reason = result.get("result") or result.get("subtype") or result.get("api_error_status") or "không rõ"
        raise AgentError(f"Agent không trả được kết quả: {str(reason)[:500]}")
    return AgentResult(
        output=result["structured_output"],
        session_id=str(result.get("session_id") or ""),
        cost=float(result.get("total_cost_usd") or 0),
        turns=int(result.get("num_turns") or 0),
        denied=[str((d.get("tool_input") or {}).get("file_path") or d.get("tool_name")) for d in result.get("permission_denials") or []],
    )
