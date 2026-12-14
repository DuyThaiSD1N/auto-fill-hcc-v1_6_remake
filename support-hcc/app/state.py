"""Dữ liệu riêng của web support (``SUPPORT_STATE_DIR/support.sqlite``): tài khoản, phiên, sự cố đã rút từ kho,
kết luận của người trực, lỗi đã biết, báo lỗi đồng bộ từ backend, số liệu hạ tầng, cảnh báo. Kho chỉ đọc, không ghi."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

ROLES = ("admin", "staff")
VERDICTS = ("bug", "notbug", "ocr", "infra", "portal")
GROUP_STATUSES = ("open", "doing", "done")
ISSUE_STATUSES = ("open", "fixed")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT, role TEXT NOT NULL,
    pw TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, created_at TEXT);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, at TEXT, username TEXT, action TEXT, target TEXT);
CREATE TABLE IF NOT EXISTS cursor (name TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY, fp TEXT NOT NULL, at TEXT NOT NULL, source TEXT, kind TEXT, stage TEXT, code TEXT,
    message TEXT, category TEXT, procedure TEXT, procedure_label TEXT, unit_name TEXT, username TEXT,
    request_id TEXT, conversation_id TEXT, dossier_id TEXT, experience TEXT, server TEXT, bundle_id TEXT,
    extra TEXT);
CREATE INDEX IF NOT EXISTS ix_inc_fp ON incidents(fp, at);
CREATE INDEX IF NOT EXISTS ix_inc_at ON incidents(at);
CREATE INDEX IF NOT EXISTS ix_inc_dossier ON incidents(dossier_id);
CREATE INDEX IF NOT EXISTS ix_inc_conv ON incidents(conversation_id);
CREATE INDEX IF NOT EXISTS ix_inc_req ON incidents(request_id);

-- Bản chụp trang (mọi mốc, không chỉ mốc lỗi) để dựng dòng thời gian của một hồ sơ.
CREATE TABLE IF NOT EXISTS snapshots (
    bundle_id TEXT PRIMARY KEY, at TEXT, trigger TEXT, conversation_id TEXT, dossier_id TEXT, procedure TEXT,
    unit_name TEXT, url TEXT, frames INTEGER, screenshot TEXT, bug_report_id TEXT);
CREATE INDEX IF NOT EXISTS ix_snap_conv ON snapshots(conversation_id, at);

CREATE TABLE IF NOT EXISTS verdicts (
    fp TEXT PRIMARY KEY, verdict TEXT, status TEXT NOT NULL DEFAULT 'open', note TEXT, assignee TEXT,
    known_issue_id INTEGER, by_user TEXT, at TEXT);

CREATE TABLE IF NOT EXISTS known_issues (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, match TEXT NOT NULL, procedure TEXT, category TEXT,
    reply TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open', auto_reply INTEGER NOT NULL DEFAULT 0,
    created_by TEXT, created_at TEXT, updated_at TEXT);

CREATE TABLE IF NOT EXISTS bug_reports (
    id TEXT PRIMARY KEY, code TEXT, title TEXT, text TEXT, status TEXT, unit_name TEXT, province TEXT,
    reporter_name TEXT, procedure_label TEXT, dossier_id TEXT, experience TEXT, created_at TEXT, updated_at TEXT,
    note TEXT, image_count INTEGER, category TEXT, known_issue_id INTEGER, suggestion TEXT,
    replied_at TEXT, replied_by TEXT);
CREATE INDEX IF NOT EXISTS ix_bug_created ON bug_reports(created_at);

CREATE TABLE IF NOT EXISTS health (target TEXT, at TEXT, ok INTEGER, ms INTEGER, error TEXT);
CREATE INDEX IF NOT EXISTS ix_health ON health(target, at);
CREATE TABLE IF NOT EXISTS metrics (
    host TEXT, at TEXT, cpu REAL, ram REAL, disk REAL, gpu REAL, gpu_mem REAL, load1 REAL, extra TEXT);
CREATE INDEX IF NOT EXISTS ix_metrics ON metrics(host, at);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY, key TEXT NOT NULL, level TEXT, message TEXT, at TEXT, resolved_at TEXT, notified INTEGER);
CREATE INDEX IF NOT EXISTS ix_alerts_key ON alerts(key, resolved_at);
"""


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
    except ValueError:
        return False
    calc = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 200_000)
    return hmac.compare_digest(calc.hex(), digest)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def rows(cur: sqlite3.Cursor) -> list[dict]:
    return [dict(r) for r in cur.fetchall()]


class State:
    def __init__(self, state_dir: Path) -> None:
        state_dir.mkdir(parents=True, exist_ok=True)
        self.path = state_dir / "support.sqlite"
        self._lock = threading.Lock()
        with self.db() as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def db(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # ── cursor quét kho ────────────────────────────────────────────────────────
    def get_cursor(self, name: str) -> str | None:
        with self.db() as db:
            row = db.execute("SELECT value FROM cursor WHERE name=?", (name,)).fetchone()
        return row["value"] if row else None

    def set_cursor(self, name: str, value: str) -> None:
        with self.db() as db:
            db.execute("INSERT INTO cursor(name, value) VALUES(?, ?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",
                       (name, value))

    # ── tài khoản ──────────────────────────────────────────────────────────────
    def create_user(self, username: str, password: str, role: str = "staff", name: str = "") -> dict:
        if role not in ROLES:
            raise ValueError(f"vai trò phải là một trong {ROLES}")
        if len(password) < 8:
            raise ValueError("mật khẩu tối thiểu 8 ký tự")
        with self.db() as db:
            db.execute("INSERT INTO users(username, name, role, pw, created_at) VALUES(?,?,?,?,?)",
                       (username.strip(), name.strip(), role, hash_password(password), iso()))
        return self.find_user(username) or {}

    def set_password(self, username: str, password: str) -> None:
        if len(password) < 8:
            raise ValueError("mật khẩu tối thiểu 8 ký tự")
        with self.db() as db:
            cur = db.execute("UPDATE users SET pw=? WHERE username=?", (hash_password(password), username))
            if not cur.rowcount:
                raise ValueError("không có tài khoản này")
            db.execute("DELETE FROM sessions WHERE user_id=(SELECT id FROM users WHERE username=?)", (username,))

    def update_user(self, user_id: int, *, role: str | None = None, active: bool | None = None,
                    name: str | None = None) -> None:
        sets, args = [], []
        if role is not None:
            if role not in ROLES:
                raise ValueError("vai trò không hợp lệ")
            sets.append("role=?"), args.append(role)
        if active is not None:
            sets.append("active=?"), args.append(1 if active else 0)
        if name is not None:
            sets.append("name=?"), args.append(name.strip())
        if not sets:
            return
        with self.db() as db:
            db.execute(f"UPDATE users SET {', '.join(sets)} WHERE id=?", (*args, user_id))
            if active is False:
                db.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))

    def users(self) -> list[dict]:
        with self.db() as db:
            return rows(db.execute("SELECT id, username, name, role, active, created_at FROM users ORDER BY id"))

    def find_user(self, username: str) -> dict | None:
        with self.db() as db:
            row = db.execute("SELECT id, username, name, role, active FROM users WHERE username=?",
                             (username,)).fetchone()
        return dict(row) if row else None

    def check_login(self, username: str, password: str) -> dict | None:
        with self.db() as db:
            row = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if not row or not row["active"] or not verify_password(password, row["pw"]):
            return None
        return {k: row[k] for k in ("id", "username", "name", "role")}

    def open_session(self, user_id: int, hours: int) -> str:
        token = secrets.token_urlsafe(32)
        with self.db() as db:
            db.execute("DELETE FROM sessions WHERE expires_at < ?", (iso(),))
            db.execute("INSERT INTO sessions(token, user_id, expires_at) VALUES(?,?,?)",
                       (_token_hash(token), user_id, iso(now() + timedelta(hours=hours))))
        return token

    def session_user(self, token: str | None) -> dict | None:
        if not token:
            return None
        with self.db() as db:
            row = db.execute(
                "SELECT u.id, u.username, u.name, u.role FROM sessions s JOIN users u ON u.id=s.user_id "
                "WHERE s.token=? AND s.expires_at > ? AND u.active=1", (_token_hash(token), iso())).fetchone()
        return dict(row) if row else None

    def close_session(self, token: str | None) -> None:
        if token:
            with self.db() as db:
                db.execute("DELETE FROM sessions WHERE token=?", (_token_hash(token),))

    def log(self, username: str | None, action: str, target: str = "") -> None:
        with self.db() as db:
            db.execute("INSERT INTO audit(at, username, action, target) VALUES(?,?,?,?)",
                       (iso(), username, action, target[:300]))

    def audit(self, limit: int = 200) -> list[dict]:
        with self.db() as db:
            return rows(db.execute("SELECT at, username, action, target FROM audit ORDER BY id DESC LIMIT ?", (limit,)))

    # ── lỗi đã biết ────────────────────────────────────────────────────────────
    def known_issues(self) -> list[dict]:
        with self.db() as db:
            return rows(db.execute("SELECT * FROM known_issues ORDER BY status, id DESC"))

    def save_known_issue(self, data: dict[str, Any], username: str, issue_id: int | None = None) -> int:
        cols = ("title", "match", "procedure", "category", "reply", "status", "auto_reply")
        values = [data.get(c) for c in cols]
        with self.db() as db:
            if issue_id is None:
                cur = db.execute(
                    f"INSERT INTO known_issues({', '.join(cols)}, created_by, created_at, updated_at) "
                    f"VALUES({', '.join('?' * len(cols))}, ?, ?, ?)", (*values, username, iso(), iso()))
                return int(cur.lastrowid)
            db.execute(f"UPDATE known_issues SET {', '.join(f'{c}=?' for c in cols)}, updated_at=? WHERE id=?",
                       (*values, iso(), issue_id))
            return issue_id

    def delete_known_issue(self, issue_id: int) -> None:
        with self.db() as db:
            db.execute("DELETE FROM known_issues WHERE id=?", (issue_id,))
            db.execute("UPDATE verdicts SET known_issue_id=NULL WHERE known_issue_id=?", (issue_id,))

    # ── kết luận theo nhóm ─────────────────────────────────────────────────────
    def verdict(self, fp: str) -> dict | None:
        with self.db() as db:
            row = db.execute("SELECT * FROM verdicts WHERE fp=?", (fp,)).fetchone()
        return dict(row) if row else None

    def set_verdict(self, fp: str, username: str, **changes: Any) -> dict:
        old = self.verdict(fp) or {"fp": fp, "status": "open"}
        merged = {**old, **{k: v for k, v in changes.items() if v is not None}}
        if "known_issue_id" in changes and changes["known_issue_id"] in (0, ""):
            merged["known_issue_id"] = None
        with self.db() as db:
            db.execute(
                "INSERT INTO verdicts(fp, verdict, status, note, assignee, known_issue_id, by_user, at) "
                "VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(fp) DO UPDATE SET verdict=excluded.verdict, "
                "status=excluded.status, note=excluded.note, assignee=excluded.assignee, "
                "known_issue_id=excluded.known_issue_id, by_user=excluded.by_user, at=excluded.at",
                (fp, merged.get("verdict"), merged.get("status") or "open", merged.get("note"),
                 merged.get("assignee"), merged.get("known_issue_id"), username, iso()))
        return self.verdict(fp) or {}


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def loads(raw: str | None) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None

