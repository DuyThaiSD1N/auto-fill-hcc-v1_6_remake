"""Nạp sự cố từ kho vào support.sqlite và truy vấn theo nhóm (dấu vân tay)."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from app import signals
from app.classify import CATEGORIES, match_known
from app.state import State, dumps, iso, loads, now, rows
from app.vault import Vault

logger = logging.getLogger("support.cases")

CURSOR = "vault_received_at"
_INC_COLS = ("id", "fp", "at", "source", "kind", "stage", "code", "message", "category", "procedure",
             "procedure_label", "unit_name", "username", "request_id", "conversation_id", "dossier_id",
             "experience", "server", "bundle_id", "extra")
_SNAP_COLS = ("bundle_id", "at", "trigger", "conversation_id", "dossier_id", "procedure", "unit_name", "url",
              "frames", "screenshot", "bug_report_id")


def ingest(state: State, vault: Vault, scan_days: int, batch: int = 500, max_batches: int = 40) -> int:
    """Đọc gói mới từ kho (theo received_at). Trả số sự cố đã ghi."""
    written = 0
    since = iso(now() - timedelta(days=scan_days))
    for _ in range(max_batches):
        cursor = state.get_cursor(CURSOR)
        batch_rows = vault.new_rows(cursor, since, batch)
        if not batch_rows:
            break
        incidents, snaps = [], []
        for row in batch_rows:
            bundle = vault.load(row)
            if bundle is None:
                continue
            try:
                found, snap = signals.extract(row, bundle)
            except Exception as exc:  # noqa: BLE001 — một gói hỏng không được chặn cả hàng.
                logger.warning("rút sự cố gói %s lỗi: %s", row.get("id"), exc)
                continue
            incidents.extend(found)
            if snap:
                snaps.append(snap)
        with state.db() as db:
            db.executemany(
                f"INSERT OR REPLACE INTO incidents({', '.join(_INC_COLS)}) VALUES({', '.join('?' * len(_INC_COLS))})",
                [tuple(dumps(i.get(c)) if c == "extra" else i.get(c) for c in _INC_COLS) for i in incidents])
            db.executemany(
                f"INSERT OR REPLACE INTO snapshots({', '.join(_SNAP_COLS)}) VALUES({', '.join('?' * len(_SNAP_COLS))})",
                [tuple(s.get(c) for c in _SNAP_COLS) for s in snaps])
        state.set_cursor(CURSOR, batch_rows[-1]["received_at"])
        written += len(incidents)
        if len(batch_rows) < batch:
            break
    return written


def _where(*, since: str | None, until: str | None, category: str | None, procedure: str | None,
           q: str | None, unit: str | None) -> tuple[str, list]:
    conds, args = ["1=1"], []
    if since:
        conds.append("i.at >= ?"), args.append(since)
    if until:
        conds.append("i.at < ?"), args.append(until)
    if category:
        conds.append("i.category = ?"), args.append(category)
    if procedure:
        conds.append("i.procedure = ?"), args.append(procedure)
    if unit:
        conds.append("i.unit_name = ?"), args.append(unit)
    if q:
        like = f"%{q.strip()}%"
        conds.append("(i.message LIKE ? OR i.code LIKE ? OR i.procedure_label LIKE ? OR i.unit_name LIKE ? "
                     "OR i.request_id = ? OR i.conversation_id = ? OR i.dossier_id = ?)")
        args += [like, like, like, like, q.strip(), q.strip(), q.strip()]
    return " AND ".join(conds), args


def _decorate(group: dict, issues: list[dict], spike: set[str]) -> dict:
    cat = CATEGORIES.get(group.get("category") or "unknown", CATEGORIES["unknown"])
    known = None
    if group.get("known_issue_id"):
        known = next((i for i in issues if i["id"] == group["known_issue_id"]), None)
    if known is None:
        known = match_known(issues, code=group.get("code"), message=group.get("message"),
                            procedure=group.get("procedure"), category=group.get("category"))
    group.update({
        "categoryLabel": cat.label, "isBug": cat.is_bug, "hint": cat.hint, "spike": group["fp"] in spike,
        "knownIssue": {"id": known["id"], "title": known["title"], "status": known["status"],
                       "reply": known["reply"]} if known else None,
    })
    return group


def spike_fps(state: State, minutes: int, units: int) -> set[str]:
    with state.db() as db:
        cur = db.execute("SELECT fp FROM incidents WHERE at >= ? GROUP BY fp HAVING COUNT(DISTINCT unit_name) >= ?",
                         (iso(now() - timedelta(minutes=minutes)), units))
        return {r["fp"] for r in cur.fetchall()}


def groups(state: State, *, since: str | None = None, until: str | None = None, category: str | None = None,
           procedure: str | None = None, q: str | None = None, unit: str | None = None,
           status: str | None = None, verdict: str | None = None, spike_minutes: int = 30, spike_units: int = 3,
           limit: int = 300) -> dict:
    where, args = _where(since=since, until=until, category=category, procedure=procedure, q=q, unit=unit)
    having, hargs = [], []
    if status == "open":
        having.append("COALESCE(v.status, 'open') != 'done'")
    elif status:
        having.append("COALESCE(v.status, 'open') = ?"), hargs.append(status)
    if verdict == "none":
        having.append("v.verdict IS NULL")
    elif verdict:
        having.append("v.verdict = ?"), hargs.append(verdict)
    sql = (
        "SELECT i.fp, COUNT(*) AS count, COUNT(DISTINCT i.unit_name) AS units, MIN(i.at) AS first_at, "
        "MAX(i.at) AS last_at, MAX(i.kind) AS kind, MAX(i.code) AS code, MAX(i.category) AS category, "
        "MAX(i.message) AS message, MAX(i.procedure) AS procedure, MAX(i.procedure_label) AS procedure_label, "
        "COUNT(DISTINCT i.procedure) AS procedures, GROUP_CONCAT(DISTINCT i.server) AS servers, "
        "MAX(i.experience) AS experience, v.verdict, COALESCE(v.status, 'open') AS status, v.assignee, v.note, "
        "v.known_issue_id, v.by_user, v.at AS verdict_at "
        f"FROM incidents i LEFT JOIN verdicts v ON v.fp = i.fp WHERE {where} GROUP BY i.fp "
        + (f"HAVING {' AND '.join(having)} " if having else "")
        + "ORDER BY last_at DESC LIMIT ?")
    with state.db() as db:
        items = rows(db.execute(sql, (*args, *hargs, limit)))
        by_cat = rows(db.execute(f"SELECT i.category AS key, COUNT(DISTINCT i.fp) AS groups, COUNT(*) AS n "
                                 f"FROM incidents i WHERE {where} GROUP BY i.category ORDER BY n DESC", args))
        total = db.execute(f"SELECT COUNT(*) AS n FROM incidents i WHERE {where}", args).fetchone()["n"]
    issues = state.known_issues()
    spike = spike_fps(state, spike_minutes, spike_units)
    for item in items:
        _decorate(item, issues, spike)
    for row in by_cat:
        row["label"] = CATEGORIES.get(row["key"] or "unknown", CATEGORIES["unknown"]).label
    auto = sum(1 for i in items if i["knownIssue"] or i["isBug"] == "no" or i["verdict"])
    return {"items": items, "categories": by_cat, "incidents": total, "groups": len(items),
            "autoHandled": auto}


def group_detail(state: State, fp: str, limit: int = 200, spike_minutes: int = 30, spike_units: int = 3) -> dict | None:
    with state.db() as db:
        incidents = rows(db.execute("SELECT * FROM incidents WHERE fp=? ORDER BY at DESC LIMIT ?", (fp, limit)))
        if not incidents:
            return None
        units = rows(db.execute("SELECT unit_name AS name, COUNT(*) AS n, MAX(at) AS last_at FROM incidents "
                                "WHERE fp=? GROUP BY unit_name ORDER BY n DESC", (fp,)))
        procs = rows(db.execute("SELECT procedure AS key, MAX(procedure_label) AS label, COUNT(*) AS n "
                                "FROM incidents WHERE fp=? GROUP BY procedure ORDER BY n DESC", (fp,)))
        count = db.execute("SELECT COUNT(*) AS n FROM incidents WHERE fp=?", (fp,)).fetchone()["n"]
    for inc in incidents:
        inc["extra"] = loads(inc.get("extra")) or {}
    head = incidents[0]
    verdict = state.verdict(fp) or {}
    group = {"fp": fp, "count": count, "kind": head["kind"], "code": head["code"], "message": head["message"],
             "category": head["category"], "procedure": head["procedure"], "procedure_label": head["procedure_label"],
             "verdict": verdict.get("verdict"), "status": verdict.get("status") or "open",
             "assignee": verdict.get("assignee"), "note": verdict.get("note"),
             "known_issue_id": verdict.get("known_issue_id"), "by_user": verdict.get("by_user"),
             "verdict_at": verdict.get("at"), "first_at": min(i["at"] for i in incidents),
             "last_at": max(i["at"] for i in incidents)}
    _decorate(group, state.known_issues(), spike_fps(state, spike_minutes, spike_units))
    return {"group": group, "incidents": incidents, "units": units, "procedures": procs}


def timeline(state: State, vault: Vault, *, request_id: str | None = None, conversation_id: str | None = None,
             dossier_id: str | None = None) -> dict:
    """Mọi thứ biết về một hồ sơ / phiên / lượt: sự cố, bản chụp trang, báo lỗi của xã, các gói trong kho."""
    ids = {"request_id": request_id, "conversation_id": conversation_id, "dossier_id": dossier_id}
    conds, args = [], []
    for col, val in ids.items():
        if val:
            conds.append(f"{col}=?"), args.append(val)
    if not conds:
        return {"incidents": [], "snapshots": [], "bugReports": [], "bundles": []}
    where = " OR ".join(conds)
    # Hồ sơ trợ lý: dossier_id = conversation_id; lượt điền mang cả hai → nối thêm theo mã còn lại.
    with state.db() as db:
        incidents = rows(db.execute(f"SELECT * FROM incidents WHERE {where} ORDER BY at", args))
        more = {i["conversation_id"] for i in incidents if i.get("conversation_id")} | \
               {i["dossier_id"] for i in incidents if i.get("dossier_id")}
        snap_ids = list(more | {v for v in (conversation_id, dossier_id) if v})
        snaps = rows(db.execute(
            f"SELECT * FROM snapshots WHERE conversation_id IN ({','.join('?' * len(snap_ids))}) "
            f"OR dossier_id IN ({','.join('?' * len(snap_ids))}) ORDER BY at", (*snap_ids, *snap_ids))) \
            if snap_ids else []
        dossier_keys = list(more | {v for v in ids.values() if v})
        bugs = rows(db.execute(f"SELECT * FROM bug_reports WHERE dossier_id IN ({','.join('?' * len(dossier_keys))}) "
                               f"ORDER BY created_at", dossier_keys)) if dossier_keys else []
    for inc in incidents:
        inc["extra"] = loads(inc.get("extra")) or {}
    bundles = [{k: b.get(k) for k in ("id", "type", "request_id", "conversation_id", "dossier_id", "created_at",
                                      "procedure", "unit_name")}
               for b in vault.by_ids(**ids)]
    return {"incidents": incidents, "snapshots": snaps, "bugReports": bugs, "bundles": bundles}


def snapshot_detail(vault: Vault, bundle_id: str) -> dict[str, Any] | None:
    row = vault.row(bundle_id)
    if not row or row.get("type") != "page_snapshot":
        return None
    bundle = vault.load(row) or {}
    snap = bundle.get("snapshot") if isinstance(bundle.get("snapshot"), dict) else {}
    files = [f for f in bundle.get("files") or [] if isinstance(f, dict)]
    return {
        "id": bundle_id, "createdAt": bundle.get("created_at"), "procedure": bundle.get("procedure"),
        "conversationId": bundle.get("conversation_id"),
        "unit": (bundle.get("unit") or {}).get("name"),
        "trigger": snap.get("trigger"), "url": snap.get("url"), "page": snap.get("page") or {},
        "extVersion": snap.get("extVersion"), "kiosk": snap.get("kiosk"),
        "frames": [{"n": f.get("n"), "url": f.get("url"), "truncated": f.get("truncated"), "sha256": f.get("sha256"),
                    "size": f.get("size")} for f in snap.get("frames") or [] if isinstance(f, dict)],
        "screenshots": [f["sha256"] for f in files if f.get("role") == "screenshot" and f.get("sha256")],
        "steplog": bundle.get("steplog") or [],
    }


def bundle_has_blob(vault: Vault, bundle_id: str, sha: str) -> bool:
    row = vault.row(bundle_id)
    bundle = vault.load(row) if row else None
    return bool(bundle) and any(isinstance(f, dict) and f.get("sha256") == sha for f in bundle.get("files") or [])

