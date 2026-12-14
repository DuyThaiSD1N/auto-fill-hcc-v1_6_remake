"""Rút sự cố (incident) và bản chụp trang từ một gói kho.

Nguồn:
- gói ``request`` / ``request_meta``: trace / trace_steps của một lượt điền / đính lỗi (status / outcome error,
  error_code, errors, span lỗi, gọi LLM / OCR lỗi) và ô extension không tìm thấy (``report.notFound``);
- gói ``conversation``: sự kiện sidebar trợ lý gửi về có loại ``*_error`` (turns kind=client);
- gói ``page_snapshot``: mốc ``error`` / ``stuck`` / ``bug_report``, kèm mọi mốc để dựng dòng thời gian.
Không giữ giá trị ô hay chữ OCR: chỉ mã lỗi, câu lỗi (cắt ngắn), tên ô.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from app.classify import classify, fingerprint

_MSG_MAX = 400
_COLLS = ("traces", "trace_steps", "process_requests")
_PAGE_INCIDENT_TRIGGERS = {"error", "stuck", "bug_report"}


def _s(value: Any, n: int = _MSG_MAX) -> str:
    return str(value if value is not None else "").strip()[:n]


def _merged(bundle: dict, coll: str) -> list[dict]:
    """Ghép phần không nhạy cảm (public) với phần còn lại theo _id, như viewer dựng lượt."""
    public = bundle.get("public") if isinstance(bundle.get("public"), dict) else {}
    pubs = {str(d.get("_id")): d for d in public.get(coll) or [] if isinstance(d, dict)}
    pays = {str(d.get("_id")): d for d in bundle.get(coll) or [] if isinstance(d, dict)}
    return [{**(pubs.get(i) or {}), **(pays.get(i) or {})} for i in dict.fromkeys([*pubs, *pays])]


def _kind_of(doc: dict, coll: str) -> str:
    if doc.get("kind"):
        return str(doc["kind"])
    if coll == "trace_steps" and ":" in str(doc.get("_id") or ""):
        return str(doc["_id"]).rsplit(":", 1)[1]
    return "autofill"


def _base(row: dict, bundle: dict) -> dict:
    unit = bundle.get("unit") if isinstance(bundle.get("unit"), dict) else {}
    return {
        "bundle_id": row.get("id"),
        "procedure": bundle.get("procedure") or row.get("procedure"),
        "procedure_label": bundle.get("procedure_label"),
        "unit_name": unit.get("name") or row.get("unit_name"),
        "username": unit.get("username") or row.get("username"),
        "request_id": bundle.get("request_id") or row.get("request_id"),
        "conversation_id": bundle.get("conversation_id") or row.get("conversation_id"),
        "dossier_id": bundle.get("dossier_id") or row.get("dossier_id"),
        "experience": bundle.get("experience"),
    }


def norm_at(value: Any) -> str:
    """Mọi mốc giờ về ISO UTC có múi giờ (Mongo trả giờ không múi = UTC) để so chuỗi / cửa sổ thời gian đúng."""
    raw = str(value or "").strip()
    if not raw:
        return datetime.now(timezone.utc).isoformat()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return raw[:40]
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _finish(inc: dict) -> dict:
    inc["at"] = norm_at(inc.get("at"))
    inc["category"] = classify(inc.get("code"), inc.get("message"), inc.get("kind"))
    inc["fp"] = fingerprint(kind=inc.get("kind"), code=inc.get("code"), message=inc.get("message"),
                            category=inc["category"], procedure=inc.get("procedure"))
    return inc


def _step_errors(steps: dict) -> tuple[list[str], str | None, str | None]:
    """(câu lỗi, tên bước lỗi đầu tiên, máy lỗi: đích LLM / nhà cung cấp OCR)."""
    errors = [_s(e) for e in steps.get("errors") or [] if e]
    stage = server = None
    for span in steps.get("spans") or []:
        if isinstance(span, dict) and span.get("st") == "error":
            stage = stage or _s(span.get("n"), 80)
            err = (span.get("a") or {}).get("error") if isinstance(span.get("a"), dict) else None
            if err:
                errors.append(_s(err))
    for call in steps.get("llm") or []:
        if not isinstance(call, dict):
            continue
        if call.get("error"):
            errors.append(_s(f"LLM {call.get('purpose') or ''}: {call['error']}"))
            server = server or _s(call.get("target"), 120)
        for t in call.get("tries") or []:
            if isinstance(t, dict) and t.get("ok") is False:
                server = server or _s(t.get("target"), 120)
    for ref in steps.get("ocr") or []:
        if isinstance(ref, dict) and ref.get("error"):
            errors.append(_s(f"OCR: {ref['error']}"))
            server = server or _s(ref.get("provider"), 120)
    return errors, stage, server


def from_request(row: dict, bundle: dict) -> list[dict]:
    base = _base(row, bundle)
    traces = {_kind_of(d, "traces"): d for d in _merged(bundle, "traces")}
    steps = {_kind_of(d, "trace_steps"): d for d in _merged(bundle, "trace_steps")}
    out = []
    # Gói lượt và gói request_meta gửi bù cùng một lượt → khoá theo mã lượt để không đếm hai lần.
    rid = base["request_id"] or row.get("id")
    for kind in dict.fromkeys([*traces, *steps]):
        trace = traces.get(kind) or {}
        step = steps.get(kind) or {}
        at = _s(trace.get("created_at") or step.get("created_at") or bundle.get("created_at"), 40)
        label = trace.get("procedure_label") or base["procedure_label"]
        common = {**base, "procedure_label": label, "at": at, "source": "trace",
                  "experience": trace.get("experience") or step.get("experience") or base["experience"]}
        errors = [_s(e) for e in trace.get("errors") or [] if e]
        step_errs, stage, server = _step_errors(step)
        errors += [e for e in step_errs if e not in errors]
        failed = (trace.get("status") == "error" or trace.get("outcome") == "error" or step.get("outcome") == "error"
                  or bool(trace.get("error_code")))
        if failed or errors:
            stats = trace.get("stats") if isinstance(trace.get("stats"), dict) else {}
            out.append(_finish({
                **common, "id": f"req:{rid}:{kind}", "kind": f"trace:{kind}", "stage": stage,
                "code": _s(trace.get("error_code"), 80) or None,
                "message": errors[0] if errors else _s(trace.get("error_code") or "Lượt lỗi không ghi câu lỗi"),
                "server": server or _s(trace.get("ocr_provider"), 120) or None,
                "extra": {"errors": errors[:8], "outcome": trace.get("outcome") or step.get("outcome"),
                          "latency": {k: stats.get(k) for k in ("ocr_latency_ms", "llm_latency_ms", "total_latency_ms")
                                      if stats.get(k) is not None}},
            }))
        report = trace.get("report") if isinstance(trace.get("report"), dict) else None
        missing = [_s(n, 80) for n in (report or {}).get("notFound") or [] if n]
        if missing:
            names = sorted(set(missing))
            out.append(_finish({
                **common, "id": f"req:{rid}:{kind}:notfound", "kind": "fill:notfound", "stage": "fill",
                "code": "NOT_FOUND", "message": "Extension không thấy ô trên trang: " + ", ".join(names[:8]),
                "server": None,
                "extra": {"notFound": names[:40], "filled": len((report or {}).get("filled") or [])},
            }))
    return out


def from_conversation(row: dict, bundle: dict) -> list[dict]:
    base = _base(row, bundle)
    conv_id = base["conversation_id"] or _s(bundle.get("id"), 80)
    base.update(conversation_id=conv_id, dossier_id=base["dossier_id"] or conv_id, experience="handfree")
    out, seen = [], set()
    for turn in bundle.get("turns") or []:
        if not isinstance(turn, dict) or turn.get("kind") != "client" or "error" not in str(turn.get("type") or ""):
            continue
        key = (turn.get("type"), _s(turn.get("detail"), 120))
        if key in seen:
            continue
        seen.add(key)
        out.append(_finish({
            **base, "id": f"conv:{conv_id}:" + hashlib.sha1(repr(key).encode("utf-8")).hexdigest()[:12], "at": _s(turn.get("at") or bundle.get("created_at"), 40),
            "source": "client", "kind": f"client:{turn.get('type')}", "stage": _s(turn.get("source"), 40) or None,
            "code": _s(turn.get("type"), 80), "message": _s(turn.get("detail")) or _s(turn.get("type")),
            "server": None, "procedure": turn.get("procedure") or base["procedure"],
            "extra": {"url": _host_path(turn.get("url"))},
        }))
    return out


def _host_path(url: Any) -> str:
    try:
        u = urlparse(str(url or ""))
        return f"{u.netloc}{u.path}"[:200]
    except ValueError:
        return ""


def _page_message(snapshot: dict, steplog: list) -> str:
    for step in reversed(steplog or []):
        if isinstance(step, dict) and (step.get("level") == "error" or step.get("src") == "toast"):
            return _s(step.get("detail"))
    page = snapshot.get("page") if isinstance(snapshot.get("page"), dict) else {}
    where = _host_path(snapshot.get("url") or page.get("url"))
    step = page.get("wizardStep") or page.get("formKind") or page.get("lcStep") or ""
    return f"{where} {step}".strip()


def snapshot_row(row: dict, bundle: dict) -> dict:
    snap = bundle.get("snapshot") if isinstance(bundle.get("snapshot"), dict) else {}
    shots = [f for f in bundle.get("files") or [] if isinstance(f, dict) and f.get("role") == "screenshot"]
    unit = bundle.get("unit") if isinstance(bundle.get("unit"), dict) else {}
    return {
        "bundle_id": row.get("id"), "at": norm_at(bundle.get("created_at")) if bundle.get("created_at") else _ms_iso(snap.get("at")),
        "trigger": snap.get("trigger"), "conversation_id": bundle.get("conversation_id"),
        "dossier_id": bundle.get("dossier_id"), "procedure": bundle.get("procedure"),
        "unit_name": unit.get("name") or row.get("unit_name"), "url": _host_path(snap.get("url")),
        "frames": len(snap.get("frames") or []), "screenshot": shots[0]["sha256"] if shots else None,
        "bug_report_id": snap.get("bugReportId") or None,
    }


def _ms_iso(ms: Any) -> str:
    """Giờ máy quầy (ms) → ISO. Máy quầy có máy lệch hàng giờ nên chỉ dùng khi gói thiếu giờ server (created_at)."""
    if not ms:
        return ""
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def from_page_snapshot(row: dict, bundle: dict) -> list[dict]:
    snap = bundle.get("snapshot") if isinstance(bundle.get("snapshot"), dict) else {}
    trigger = snap.get("trigger")
    if trigger not in _PAGE_INCIDENT_TRIGGERS:
        return []
    base = _base(row, bundle)
    message = _page_message(snap, bundle.get("steplog") or [])
    if trigger == "stuck":
        message = f"stuck {message}"
    return [_finish({
        **base, "id": f"page:{bundle.get('id') or row.get('id')}", "at": _s(bundle.get("created_at"), 40), "source": "page",
        "kind": f"page:{trigger}", "stage": trigger, "code": trigger.upper(), "message": message or trigger,
        "server": None,
        "extra": {"url": _host_path(snap.get("url")), "extVersion": snap.get("extVersion"),
                  "bugReportId": snap.get("bugReportId") or None},
    })]


def extract(row: dict, bundle: dict) -> tuple[list[dict], dict | None]:
    """(sự cố, bản chụp trang hoặc None) của một gói."""
    kind = row.get("type")
    if kind in ("request", "request_meta"):
        return from_request(row, bundle), None
    if kind == "conversation":
        return from_conversation(row, bundle), None
    if kind == "page_snapshot":
        return from_page_snapshot(row, bundle), snapshot_row(row, bundle)
    return [], None
