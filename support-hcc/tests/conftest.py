"""Kho giả dựng bằng dữ liệu BỊA (không tên / số giấy tờ thật) theo đúng cấu trúc hcc-vault."""
from __future__ import annotations

import gzip
import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.config import Settings


class FakeVault:
    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(root / "index.sqlite")
        self.db.execute("""CREATE TABLE bundles (id TEXT PRIMARY KEY, type TEXT, request_id TEXT, conversation_id TEXT,
            dossier_id TEXT, user_id TEXT, username TEXT, unit_name TEXT, procedure TEXT, created_at TEXT,
            received_at TEXT, path TEXT, files INTEGER, kinds TEXT, experience TEXT, procedure_label TEXT)""")
        self.db.commit()
        self.n = 0

    def blob(self, data: bytes) -> str:
        sha = hashlib.sha256(data).hexdigest()
        path = self.root / "blobs" / sha[:2] / sha[2:4] / sha
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return sha

    def add(self, bundle: dict, *, minutes_ago: int = 5) -> str:
        self.n += 1
        raw = json.dumps(bundle, ensure_ascii=False).encode("utf-8")
        bid = hashlib.sha256(raw + str(self.n).encode()).hexdigest()
        at = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
        bundle.setdefault("created_at", at.isoformat())
        rel = Path("bundles") / at.strftime("%Y/%m/%d") / f"{bid}.json"
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.root / rel).write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
        unit = bundle.get("unit") or {}
        received = (datetime.now(timezone.utc) + timedelta(microseconds=self.n)).isoformat()
        self.db.execute("INSERT INTO bundles VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (bid, bundle["type"], bundle.get("request_id"), bundle.get("conversation_id"),
                         bundle.get("dossier_id"), unit.get("user_id"), unit.get("username"), unit.get("name"),
                         bundle.get("procedure"), bundle["created_at"], received, str(rel),
                         len(bundle.get("files") or []), None, bundle.get("experience"), bundle.get("procedure_label")))
        self.db.commit()
        return bid


def request_bundle(rid: str, *, unit: str = "Xã Thử Một", procedure: str = "khai-sinh", errors=None,
                   status: str = "ok", error_code=None, not_found=None, kind: str = "autofill",
                   conversation_id=None) -> dict:
    trace = {"_id": f"t-{rid}", "kind": kind, "status": status, "outcome": "error" if status == "error" else "ok",
             "error_code": error_code, "procedure": procedure, "procedure_label": "Đăng ký khai sinh",
             "experience": "handfree" if conversation_id else "autofill"}
    payload = {"_id": f"t-{rid}", "kind": kind, "errors": errors or []}
    if not_found is not None:
        payload["report"] = {"filled": ["a", "b"], "notFound": not_found}
    steps = {"_id": f"{rid}:{kind}", "kind": kind, "outcome": trace["outcome"],
             "spans": [{"i": 1, "n": "llm.extract", "st": "error" if status == "error" else "ok", "a": {}}],
             "llm": [{"n": 1, "purpose": "extract", "tries": [{"target": "llm-a", "ok": status != "error"}]}]}
    return {"v": 1, "type": "request", "request_id": rid, "procedure": procedure, "procedure_label": "Đăng ký khai sinh",
            "dossier_id": conversation_id or f"dos-{rid}", "conversation_id": conversation_id,
            "unit": {"user_id": "u1", "username": "thu1", "name": unit},
            "traces": [payload], "trace_steps": [steps], "public": {"traces": [trace], "trace_steps": []}}


@pytest.fixture
def vault(tmp_path) -> FakeVault:
    return FakeVault(tmp_path / "vault")


@pytest.fixture
def settings(tmp_path, vault) -> Settings:
    s = Settings()
    s.vault_dir = vault.root
    s.state_dir = tmp_path / "state"
    s.health_targets = []
    s.be_url = s.be_user = s.be_password = ""
    s.push_token = "tok-thu"
    s.telegram_token = s.telegram_chat = ""
    s.spike_units = 3
    return s


def gz(text: str) -> bytes:
    return gzip.compress(text.encode("utf-8"))
