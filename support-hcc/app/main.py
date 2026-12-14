"""Web support tự động — Trợ lý nhân dân. Chạy cạnh kho hcc-vault (gắn kho chỉ đọc), trạng thái riêng ở SUPPORT_STATE_DIR.

Chạy: ``uvicorn --factory app.main:build``. Giao diện (web/dist) được phục vụ ở cùng cổng.
"""
from __future__ import annotations

import logging
import re
import urllib.parse
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from app import bugsync, cases, infra
from app.classify import CATEGORIES, normalize
from app.config import Settings, settings as default_settings
from app.scanner import Scanner
from app.state import GROUP_STATUSES, ISSUE_STATUSES, ROLES, VERDICTS, State
from app.vault import Vault

COOKIE = "support_session"
STATIC = Path(__file__).resolve().parent.parent / "static"
_IMAGE_MAGIC = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png", b"RIFF": "image/webp"}
_SCRIPT = re.compile(r"<script\b[^>]*>.*?</script\s*>|<script\b[^>]*/?>", re.I | re.S)
_ON_ATTR = re.compile(r"\s on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I | re.X)
_HEAD = re.compile(r"<head\b[^>]*>", re.I)
_CSP = ('<meta http-equiv="Content-Security-Policy" content="script-src \'none\'; object-src \'none\'; '
        'frame-src \'none\'; form-action \'none\'">')


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class VerdictBody(BaseModel):
    verdict: Literal["bug", "notbug", "ocr", "infra", "portal"] | None = None
    status: Literal["open", "doing", "done"] | None = None
    note: str | None = Field(None, max_length=2000)
    assignee: str | None = Field(None, max_length=100)
    known_issue_id: int | None = None


class IssueBody(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    match: str = Field(min_length=2, max_length=500)
    procedure: str | None = Field(None, max_length=200)
    category: str | None = Field(None, max_length=40)
    reply: str = Field("", max_length=1000)
    status: Literal["open", "fixed"] = "open"
    auto_reply: bool = False


class ReplyBody(BaseModel):
    status: Literal["new", "doing", "done", "ocr", "notbug"]
    note: str = Field("", max_length=1000)


class UserBody(BaseModel):
    username: str = Field(min_length=2, max_length=60, pattern=r"^[A-Za-z0-9_.-]+$")
    name: str = Field("", max_length=100)
    role: Literal["admin", "staff"] = "staff"
    password: str = Field(min_length=8, max_length=200)


class UserPatch(BaseModel):
    name: str | None = Field(None, max_length=100)
    role: Literal["admin", "staff"] | None = None
    active: bool | None = None
    password: str | None = Field(None, min_length=8, max_length=200)


def sanitize_frame(html: str) -> str:
    """Bản chụp đã bỏ script ở extension; gỡ lại lần nữa + chèn CSP. Giao diện còn đặt iframe sandbox không script."""
    html = _SCRIPT.sub("", html)
    html = _ON_ATTR.sub(" ", html)
    m = _HEAD.search(html)
    return html[:m.end()] + _CSP + html[m.end():] if m else _CSP + html


def build(settings: Settings | None = None, *, start_scanner: bool = True) -> FastAPI:
    s = settings or default_settings
    state = State(s.state_dir)
    vault = Vault(s.vault_dir)
    backend = bugsync.Backend(s) if s.bug_sync_enabled else None
    scanner = Scanner(s, state, vault, backend)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if start_scanner:
            scanner.start()
        yield
        scanner.stop()

    app = FastAPI(title="Support tự động — Trợ lý nhân dân", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.support = {"state": state, "vault": vault, "scanner": scanner, "backend": backend, "settings": s}

    def user(request: Request) -> dict:
        found = state.session_user(request.cookies.get(COOKIE))
        if not found:
            raise HTTPException(401, "Chưa đăng nhập")
        return found

    def admin(u: dict = Depends(user)) -> dict:
        if u["role"] != "admin":
            raise HTTPException(403, "Chỉ quản trị viên")
        return u

    @app.get("/healthz")
    def healthz():
        return {"ok": True, "vault": vault.available()}

    # ── đăng nhập ────────────────────────────────────────────────────────────
    @app.post("/api/login")
    def login(body: LoginBody, request: Request, response: Response):
        found = state.check_login(body.username.strip(), body.password)
        if not found:
            state.log(body.username, "login_failed")
            raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
        token = state.open_session(found["id"], s.session_hours)
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=s.session_hours * 3600,
                            secure=request.url.scheme == "https")
        state.log(found["username"], "login")
        return found

    @app.post("/api/logout")
    def logout(request: Request, response: Response):
        state.close_session(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @app.get("/api/me")
    def me(u: dict = Depends(user)):
        return {**u, "bugSync": backend is not None, "healthTargets": len(s.health_targets),
                "vault": vault.available(), "agentWebUrl": s.agent_web_url}

    @app.get("/api/meta")
    def meta(_u: dict = Depends(user)):
        return {"categories": [{"key": c.key, "label": c.label, "isBug": c.is_bug, "hint": c.hint}
                               for c in CATEGORIES.values()],
                "verdicts": VERDICTS, "statuses": GROUP_STATUSES, "issueStatuses": ISSUE_STATUSES, "roles": ROLES,
                "scanner": scanner.status}

    # ── sự cố gom nhóm ───────────────────────────────────────────────────────
    @app.get("/api/groups")
    def list_groups(_u: dict = Depends(user), since: str | None = None, until: str | None = None,
                    category: str | None = None, procedure: str | None = None, q: str | None = Query(None, max_length=200),
                    unit: str | None = None, status: str | None = None, verdict: str | None = None,
                    limit: int = Query(300, ge=1, le=1000)):
        return cases.groups(state, since=since, until=until, category=category, procedure=procedure, q=q, unit=unit,
                            status=status, verdict=verdict, spike_minutes=s.spike_minutes,
                            spike_units=s.spike_units, limit=limit)

    @app.get("/api/groups/{fp}")
    def get_group(fp: str, _u: dict = Depends(user)):
        detail = cases.group_detail(state, fp, spike_minutes=s.spike_minutes, spike_units=s.spike_units)
        if detail is None:
            raise HTTPException(404, "Không có nhóm lỗi này")
        g = detail["group"]
        # Mẫu khớp gợi ý: câu lỗi đã chuẩn hoá, số thay bằng \d+ (match_known so trên chữ đã bỏ dấu, chữ thường).
        detail["suggestedMatch"] = re.escape(normalize(g.get("message"))).replace("\\ ", " ").replace("\\#", r"\d+")[:300]
        return detail

    @app.post("/api/groups/{fp}/verdict")
    def set_verdict(fp: str, body: VerdictBody, u: dict = Depends(user)):
        if cases.group_detail(state, fp, limit=1) is None:
            raise HTTPException(404, "Không có nhóm lỗi này")
        changes = body.model_dump(exclude_unset=True)
        out = state.set_verdict(fp, u["username"], **changes)
        state.log(u["username"], "verdict", f"{fp} {changes}")
        if out.get("status") == "done":
            infra.resolve_alert(state, s, f"spike:{fp}")
        return out

    @app.get("/api/timeline")
    def get_timeline(_u: dict = Depends(user), request_id: str | None = None, conversation_id: str | None = None,
                     dossier_id: str | None = None):
        return cases.timeline(state, vault, request_id=request_id, conversation_id=conversation_id,
                              dossier_id=dossier_id)

    # ── bản chụp trang ───────────────────────────────────────────────────────
    @app.get("/api/snapshots/{bundle_id}")
    def get_snapshot(bundle_id: str, u: dict = Depends(user)):
        detail = cases.snapshot_detail(vault, bundle_id)
        if detail is None:
            raise HTTPException(404, "Không có bản chụp này")
        state.log(u["username"], "view_snapshot", bundle_id)
        return detail

    @app.get("/api/snapshots/{bundle_id}/frames/{n}")
    def get_frame(bundle_id: str, n: int, _u: dict = Depends(user)):
        detail = cases.snapshot_detail(vault, bundle_id)
        frame = next((f for f in (detail or {}).get("frames") or [] if f.get("n") == n), None)
        html = vault.frame_html(frame["sha256"]) if frame and frame.get("sha256") else None
        if html is None:
            raise HTTPException(404, "Không có frame này")
        return HTMLResponse(sanitize_frame(html), headers={
            "Content-Security-Policy": "sandbox; script-src 'none'", "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=600"})

    @app.get("/api/blobs/{bundle_id}/{sha}")
    def get_image(bundle_id: str, sha: str, _u: dict = Depends(user)):
        if not cases.bundle_has_blob(vault, bundle_id, sha):
            raise HTTPException(404, "Không có tệp này")
        path = vault.blob_path(sha)
        if path is None:
            raise HTTPException(404, "Không có tệp này")
        head = path.read_bytes()[:16]
        mime = next((m for magic, m in _IMAGE_MAGIC.items() if head.startswith(magic)), None)
        if mime is None:
            raise HTTPException(415, "Chỉ xem được ảnh")
        return FileResponse(path, media_type=mime, headers={"Cache-Control": "private, max-age=3600"})

    # ── lỗi đã biết ──────────────────────────────────────────────────────────
    def _check_issue(body: IssueBody) -> dict:
        data = body.model_dump()
        if data.get("category") and data["category"] not in CATEGORIES:
            raise HTTPException(400, "Nhóm lỗi không hợp lệ")
        try:
            re.compile(data["match"])
        except re.error as exc:
            raise HTTPException(400, f"Mẫu khớp không phải regex hợp lệ: {exc}") from None
        data["auto_reply"] = 1 if data["auto_reply"] else 0
        data["procedure"] = (data.get("procedure") or "").strip() or None
        data["category"] = data.get("category") or None
        return data

    @app.get("/api/known-issues")
    def list_issues(_u: dict = Depends(user)):
        return state.known_issues()

    @app.post("/api/known-issues")
    def create_issue(body: IssueBody, u: dict = Depends(user)):
        issue_id = state.save_known_issue(_check_issue(body), u["username"])
        state.log(u["username"], "known_issue_create", str(issue_id))
        return {"id": issue_id}

    @app.put("/api/known-issues/{issue_id}")
    def update_issue(issue_id: int, body: IssueBody, u: dict = Depends(user)):
        state.save_known_issue(_check_issue(body), u["username"], issue_id)
        state.log(u["username"], "known_issue_update", str(issue_id))
        return {"id": issue_id}

    @app.delete("/api/known-issues/{issue_id}")
    def delete_issue(issue_id: int, u: dict = Depends(admin)):
        state.delete_known_issue(issue_id)
        state.log(u["username"], "known_issue_delete", str(issue_id))
        return {"ok": True}

    # ── báo lỗi của xã ───────────────────────────────────────────────────────
    @app.get("/api/bug-reports")
    def list_bugs(_u: dict = Depends(user), status: str | None = None, q: str | None = Query(None, max_length=200)):
        items = bugsync.list_local(state, status=status, q=q)
        issues = state.known_issues()
        for item in items:
            item["categoryLabel"] = CATEGORIES.get(item.get("category") or "unknown", CATEGORIES["unknown"]).label
            item["replyStatus"] = bugsync.reply_status(
                item.get("category") or "unknown",
                next((i for i in issues if i["id"] == item.get("known_issue_id")), None))
        return {"items": items, "enabled": backend is not None,
                "lastSync": state.get_cursor("bug_sync_at"), "scanner": scanner.status.get("bugs")}

    def _need_backend() -> bugsync.Backend:
        if backend is None:
            raise HTTPException(409, "Chưa cấu hình SUPPORT_BE_URL / SUPPORT_BE_USER / SUPPORT_BE_PASSWORD")
        return backend

    @app.post("/api/bug-reports/sync")
    def sync_bugs(u: dict = Depends(user)):
        try:
            out = bugsync.sync(state, _need_backend(), s.scan_days)
        except bugsync.BackendError as exc:
            raise HTTPException(502, str(exc)) from None
        state.log(u["username"], "bug_sync", str(out))
        return out

    @app.post("/api/bug-reports/{report_id}/reply")
    def reply_bug(report_id: str, body: ReplyBody, u: dict = Depends(user)):
        try:
            return bugsync.reply(state, _need_backend(), report_id, body.status, body.note, u["username"])
        except bugsync.BackendError as exc:
            raise HTTPException(502, str(exc)) from None

    @app.get("/api/bug-reports/{report_id}/images/{index}")
    def bug_image(report_id: str, index: int, _u: dict = Depends(user)):
        try:
            data, ctype = _need_backend().image(report_id, index)
        except bugsync.BackendError as exc:
            raise HTTPException(502, str(exc)) from None
        return Response(data, media_type=ctype or "image/jpeg", headers={"Cache-Control": "private, max-age=3600"})

    # ── hạ tầng ──────────────────────────────────────────────────────────────
    @app.get("/api/infra")
    def get_infra(_u: dict = Depends(user), hours: int = Query(6, ge=1, le=72)):
        return {**infra.summary(state, s, hours), "scanner": scanner.status}

    @app.post("/api/infra/push")
    async def push(request: Request):
        auth = request.headers.get("authorization", "")
        if not s.push_token or auth != f"Bearer {s.push_token}":
            raise HTTPException(401, "Sai token")
        try:
            payload = await request.json()
            return infra.push_metrics(state, s, payload if isinstance(payload, dict) else {})
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    # ── tài khoản / nhật ký ──────────────────────────────────────────────────
    @app.get("/api/users")
    def list_users(_u: dict = Depends(admin)):
        return state.users()

    @app.post("/api/users")
    def create_user(body: UserBody, u: dict = Depends(admin)):
        if state.find_user(body.username):
            raise HTTPException(409, "Tên đăng nhập đã có")
        out = state.create_user(body.username, body.password, body.role, body.name)
        state.log(u["username"], "user_create", body.username)
        return out

    @app.patch("/api/users/{user_id}")
    def patch_user(user_id: int, body: UserPatch, u: dict = Depends(admin)):
        target = next((x for x in state.users() if x["id"] == user_id), None)
        if target is None:
            raise HTTPException(404, "Không có tài khoản")
        if user_id == u["id"] and (body.active is False or (body.role and body.role != "admin")):
            raise HTTPException(400, "Không tự khoá / tự hạ quyền chính mình")
        state.update_user(user_id, role=body.role, active=body.active, name=body.name)
        if body.password:
            state.set_password(target["username"], body.password)
        state.log(u["username"], "user_update", target["username"])
        return {"ok": True}

    @app.get("/api/audit")
    def audit(_u: dict = Depends(admin)):
        return state.audit()

    # ── giao diện ────────────────────────────────────────────────────────────
    @app.exception_handler(HTTPException)
    async def http_error(_req: Request, exc: HTTPException):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Không có API này")
        target = (STATIC / urllib.parse.unquote(path)).resolve()
        if path and STATIC.resolve() in target.parents and target.is_file():
            return FileResponse(target)
        index = STATIC / "index.html"
        if index.is_file():
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
        return HTMLResponse("<p>Chưa build giao diện (web/dist → static/).</p>")

    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
