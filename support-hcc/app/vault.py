"""Đọc kho hcc-vault (index.sqlite + bundles/ + blobs/) ở chế độ CHỈ ĐỌC. Cấu trúc kho: hcc-vault/README.md."""
from __future__ import annotations

import gzip
import io
import json
import re
import sqlite3
from pathlib import Path

SHA_RE = re.compile(r"^[0-9a-f]{64}$")
# Loại gói có thể mang dấu hiệu lỗi hoặc bản chụp trang. Gói khác (ocr_text, orphan_*…) không cần đọc.
SCAN_TYPES = ("request", "request_meta", "conversation", "page_snapshot", "dossier")
MAX_FRAME_HTML = 8 * 1024 * 1024


class Vault:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _db(self) -> sqlite3.Connection | None:
        path = self.root / "index.sqlite"
        if not path.is_file():
            return None
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    def available(self) -> bool:
        return (self.root / "index.sqlite").is_file()

    def new_rows(self, after: str | None, since: str, limit: int = 500) -> list[dict]:
        """Gói nhận sau ``after`` (received_at, tăng dần). Lần đầu (after=None) bắt đầu từ ``since``."""
        db = self._db()
        if db is None:
            return []
        marks = ",".join("?" * len(SCAN_TYPES))
        try:
            cur = db.execute(
                f"SELECT id, type, request_id, conversation_id, dossier_id, user_id, username, unit_name, procedure, "
                f"created_at, received_at, path FROM bundles WHERE type IN ({marks}) AND received_at > ? "
                f"ORDER BY received_at, id LIMIT ?", (*SCAN_TYPES, after or since, limit))
            return [dict(r) for r in cur.fetchall()]
        finally:
            db.close()

    def row(self, bundle_id: str) -> dict | None:
        db = self._db()
        if db is None:
            return None
        try:
            r = db.execute("SELECT * FROM bundles WHERE id=?", (bundle_id,)).fetchone()
            return dict(r) if r else None
        finally:
            db.close()

    def by_ids(self, *, request_id: str | None = None, conversation_id: str | None = None,
               dossier_id: str | None = None, types: tuple[str, ...] = SCAN_TYPES) -> list[dict]:
        conds, args = [], []
        for col, val in (("request_id", request_id), ("conversation_id", conversation_id),
                         ("dossier_id", dossier_id)):
            if val:
                conds.append(f"{col}=?")
                args.append(val)
        db = self._db()
        if db is None or not conds:
            return []
        marks = ",".join("?" * len(types))
        try:
            cur = db.execute(f"SELECT * FROM bundles WHERE ({' OR '.join(conds)}) AND type IN ({marks}) "
                             f"ORDER BY created_at LIMIT 300", (*args, *types))
            return [dict(r) for r in cur.fetchall()]
        finally:
            db.close()

    def load(self, row: dict) -> dict | None:
        rel = row.get("path")
        if not rel:
            return None
        path = (self.root / rel).resolve()
        if self.root.resolve() not in path.parents or not path.is_file():
            return None
        try:
            data = json.loads(path.read_bytes())
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    def blob_path(self, sha: str) -> Path | None:
        if not SHA_RE.match(sha or ""):
            return None
        path = self.root / "blobs" / sha[:2] / sha[2:4] / sha
        return path if path.is_file() else None

    def frame_html(self, sha: str) -> str | None:
        path = self.blob_path(sha)
        if path is None:
            return None
        raw = path.read_bytes()
        if raw[:2] == b"\x1f\x8b":
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as fh:
                raw = fh.read(MAX_FRAME_HTML)
        return raw[:MAX_FRAME_HTML].decode("utf-8", errors="replace")
