from __future__ import annotations

import logging
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pymongo import ReturnDocument

from app.archive.client import VaultClient, file_sha256
from app.archive.config import archive_settings
from app.config import settings
from app.db.mongo import get_db
from app.page_snapshots.schemas import PageSnapshotMeta

logger = logging.getLogger("app.page_snapshots")

COLL = "page_snapshots"
COUNT_COLL = "page_snapshot_counts"
DIR = "page_snapshots"

_client: VaultClient | None = None


def _vault() -> VaultClient:
    global _client
    if _client is None:
        _client = VaultClient()
    return _client


def enabled() -> bool:
    # Không có kho thì không nhận: DOM chứa giá trị thật của người dân, không được nằm lại server chính.
    return settings.handfree_page_snapshot_enabled and archive_settings.enabled


def snapshot_dir(snap_id: str) -> Path:
    return Path(settings.storage_dir) / DIR / snap_id


async def take_slot(conv_id: str) -> bool:
    doc = await get_db()[COUNT_COLL].find_one_and_update(
        {"_id": conv_id}, {"$inc": {"n": 1}, "$setOnInsert": {"at": datetime.now(timezone.utc)}},
        upsert=True, return_document=ReturnDocument.AFTER)
    return int((doc or {}).get("n") or 0) <= settings.handfree_page_snapshot_max


def save_frames(snap_id: str, frames: list[bytes]) -> list[Path]:
    root = snapshot_dir(snap_id)
    root.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, data in enumerate(frames):
        path = root / f"frame-{i}.html.gz"
        path.write_bytes(data)
        paths.append(path)
    return paths


def save_screenshot(snap_id: str, data: bytes, ext: str) -> Path:
    path = snapshot_dir(snap_id) / f"screenshot.{ext}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def new_id() -> str:
    return uuid.uuid4().hex


def build_bundle(snap_id: str, conv: dict, user: dict, meta: PageSnapshotMeta, paths: list[Path],
                 screenshot: Path | None = None) -> dict:
    conv_id = str(conv["_id"])
    frames = []
    files = []
    for frame, path in zip(meta.frames, paths):
        sha = file_sha256(path)
        size = path.stat().st_size
        frames.append({**frame.model_dump(), "sha256": sha, "size": size})
        files.append({"sha256": sha, "name": path.name, "size": size, "role": "page_frame",
                      "path": f"{DIR}/{snap_id}/{path.name}"})
    # Ảnh màn hình tab cổng (nếu extension gửi) đi sau các frame: relay() ghép files với paths theo thứ tự.
    if screenshot is not None:
        files.append({"sha256": file_sha256(screenshot), "name": screenshot.name, "size": screenshot.stat().st_size,
                      "role": "screenshot", "path": f"{DIR}/{snap_id}/{screenshot.name}"})
    return {
        "v": 1, "type": "page_snapshot", "id": snap_id,
        "conversation_id": conv_id, "dossier_id": conv_id,
        # Giờ server: đồng hồ máy quầy có máy lệch hàng giờ, kho/viewer xếp hồ sơ theo created_at. Giờ máy quầy vẫn ở snapshot.at.
        "created_at": datetime.now(timezone.utc).isoformat(),
        "experience": "handfree",
        "procedure": conv.get("procedure_key"),
        "unit": {"user_id": str(user.get("id") or ""), "username": user.get("username"), "name": user.get("name")},
        "snapshot": {**meta.model_dump(exclude={"frames", "steplog"}), "frames": frames},
        "steplog": meta.steplog,
        "files": files,
    }


def remove_dir(snap_id: str) -> None:
    shutil.rmtree(snapshot_dir(snap_id), ignore_errors=True)


async def relay(bundle: dict, paths: list[Path]) -> None:
    snap_id = bundle["id"]
    try:
        await _vault().send(bundle, {f["sha256"]: p for f, p in zip(bundle["files"], paths)})
        remove_dir(snap_id)
        return
    except Exception as exc:  # noqa: BLE001
        logger.warning("[page_snapshot] gửi kho %s lỗi, chờ gửi lại: %s %s", snap_id, type(exc).__name__, exc)
    # Archiver gửi lại (app/archive/worker.py::page_snapshots), quá archive_after_minutes thì xoá dù kho chưa nhận.
    await get_db()[COLL].insert_one({"_id": snap_id, "bundle": bundle, "created_at": datetime.now(timezone.utc)})
