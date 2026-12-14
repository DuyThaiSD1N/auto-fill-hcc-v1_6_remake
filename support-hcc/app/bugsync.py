"""Đồng bộ báo lỗi của xã (web thống kê, ``/api/v1/bug-reports`` của backend) và trả lời ngược lại.

Dùng một tài khoản admin của backend (``SUPPORT_BE_USER``). Trả lời = PATCH trạng thái + ``notbugNote`` — người gửi
lỗi thấy ghi chú này trên web thống kê. Chỉ tự gửi khi lỗi đã biết bật ``auto_reply``; còn lại người trực bấm gửi.
"""
from __future__ import annotations

import json
import logging
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta
from typing import Any

from app.classify import CATEGORIES, classify, match_known
from app.config import Settings
from app.state import State, iso, now, rows

logger = logging.getLogger("support.bugsync")

BE_STATUSES = ("new", "doing", "done", "ocr", "notbug")
_COLS = ("id", "code", "title", "text", "status", "unit_name", "province", "reporter_name", "procedure_label",
         "dossier_id", "experience", "created_at", "updated_at", "note", "image_count")


class BackendError(RuntimeError):
    pass


class Backend:
    def __init__(self, settings: Settings) -> None:
        self.s = settings
        self._token: str | None = None
        self._lock = threading.Lock()

    def _call(self, method: str, path: str, body: dict | None = None, *, auth: bool = True,
              raw: bool = False) -> Any:
        url = f"{self.s.be_url}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json", "User-Agent": "support-hcc"}
        if auth:
            headers["Authorization"] = f"Bearer {self._login()}"
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                payload = resp.read()
                return (payload, resp.headers.get("Content-Type")) if raw else json.loads(payload or b"null")
        except urllib.error.HTTPError as exc:
            if exc.code == 401 and auth:
                self._token = None
            raise BackendError(f"{method} {path} → {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise BackendError(f"{method} {path} → {exc}") from None

    def _login(self) -> str:
        with self._lock:
            if self._token:
                return self._token
            body = {"username": self.s.be_user, "password": self.s.be_password, "adminOnly": True}
            last: Exception | None = None
            for path in ("/auth/login", "/api/v1/auth/login"):
                try:
                    data = self._call("POST", path, body, auth=False)
                    self._token = data["accessToken"]
                    return self._token
                except (BackendError, KeyError, TypeError) as exc:
                    last = exc
            raise BackendError(f"đăng nhập backend lỗi: {last}")

    def list_reports(self, date_from: str, page: int) -> dict:
        q = urllib.parse.urlencode({"dateFrom": date_from, "page": page, "pageSize": 200})
        return self._call("GET", f"/api/v1/bug-reports?{q}")

    def patch_report(self, report_id: str, status: str, note: str) -> dict:
        return self._call("PATCH", f"/api/v1/bug-reports/{urllib.parse.quote(report_id)}",
                          {"status": status, "notbugNote": note})

    def image(self, report_id: str, index: int) -> tuple[bytes, str | None]:
        return self._call("GET", f"/api/v1/bug-reports/{urllib.parse.quote(report_id)}/images/{int(index)}", raw=True)


def _row(item: dict) -> dict:
    dossier = item.get("dossier") if isinstance(item.get("dossier"), dict) else {}
    return {
        "id": item.get("id"), "code": item.get("code"), "title": item.get("title"), "text": item.get("text") or "",
        "status": item.get("status"), "unit_name": item.get("unitName"), "province": item.get("province"),
        "reporter_name": item.get("reporterName"), "procedure_label": item.get("procedureLabel"),
        "dossier_id": dossier.get("dossierId") or dossier.get("dossier_id"),
        "experience": dossier.get("experience"), "created_at": item.get("createdAt"),
        "updated_at": item.get("updatedAt"), "note": item.get("notbugNote") or "",
        "image_count": item.get("imageCount") or 0,
    }


def suggest(row: dict, issues: list[dict]) -> tuple[str, dict | None, str]:
    """(nhóm lỗi, lỗi đã biết khớp, câu trả lời gợi ý)."""
    text = f"{row.get('title') or ''} {row.get('text') or ''}"
    category = classify(None, text)
    known = match_known(issues, code=None, message=text, procedure=None, category=None)
    if known:
        category = known.get("category") or category
        return category, known, known.get("reply") or ""
    return category, None, CATEGORIES.get(category, CATEGORIES["unknown"]).hint


def reply_status(category: str, known: dict | None) -> str:
    if known and known.get("status") == "fixed":
        return "done"
    if category == "ocr":
        return "ocr"
    if CATEGORIES.get(category, CATEGORIES["unknown"]).is_bug == "no":
        return "notbug"
    return "doing"


def sync(state: State, backend: Backend, days: int) -> dict:
    date_from = (now() - timedelta(days=days)).date().isoformat()
    issues = state.known_issues()
    fetched, auto = 0, 0
    for page in range(1, 51):
        data = backend.list_reports(date_from, page)
        items = data.get("items") or []
        for item in items:
            row = _row(item)
            if not row["id"]:
                continue
            category, known, suggestion = suggest(row, issues)
            with state.db() as db:
                db.execute(
                    f"INSERT INTO bug_reports({', '.join(_COLS)}, category, known_issue_id, suggestion) "
                    f"VALUES({', '.join('?' * (len(_COLS) + 3))}) ON CONFLICT(id) DO UPDATE SET "
                    + ", ".join(f"{c}=excluded.{c}" for c in (*_COLS[1:], "category", "known_issue_id", "suggestion")),
                    (*[row[c] for c in _COLS], category, known["id"] if known else None, suggestion))
                replied = db.execute("SELECT replied_at FROM bug_reports WHERE id=?", (row["id"],)).fetchone()
            if (known and known.get("auto_reply") and row["status"] == "new" and not row["note"]
                    and not (replied and replied["replied_at"]) and suggestion):
                try:
                    reply(state, backend, row["id"], reply_status(category, known), suggestion, "tự động")
                    auto += 1
                except BackendError as exc:
                    logger.warning("tự trả lời %s lỗi: %s", row.get("code"), exc)
        fetched += len(items)
        if len(items) < 200 or fetched >= int(data.get("total") or 0):
            break
    state.set_cursor("bug_sync_at", iso())
    return {"fetched": fetched, "autoReplied": auto}


def reply(state: State, backend: Backend, report_id: str, status: str, note: str, username: str) -> dict:
    if status not in BE_STATUSES:
        raise ValueError("trạng thái không hợp lệ")
    item = backend.patch_report(report_id, status, note.strip()[:1000])
    row = _row(item) if isinstance(item, dict) else {}
    with state.db() as db:
        db.execute("UPDATE bug_reports SET status=?, note=?, replied_at=?, replied_by=? WHERE id=?",
                   (row.get("status") or status, row.get("note") or note, iso(), username, report_id))
    state.log(username, "bug_reply", f"{report_id} {status}")
    return row


def list_local(state: State, *, status: str | None = None, q: str | None = None, limit: int = 300) -> list[dict]:
    conds, args = ["1=1"], []
    if status:
        conds.append("status=?"), args.append(status)
    if q:
        like = f"%{q.strip()}%"
        conds.append("(code LIKE ? OR title LIKE ? OR text LIKE ? OR unit_name LIKE ? OR procedure_label LIKE ?)")
        args += [like] * 5
    with state.db() as db:
        return rows(db.execute(f"SELECT * FROM bug_reports WHERE {' AND '.join(conds)} "
                               f"ORDER BY created_at DESC LIMIT ?", (*args, limit)))
