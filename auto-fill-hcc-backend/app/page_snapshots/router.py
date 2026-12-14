"""Bản chụp trang cổng (DOM từng frame + nhật ký engine) ở các mốc của hồ sơ handfree — để tái hiện lỗi điền/đính.

Không lưu ở server chính: ghi đĩa tạm, gửi thẳng sang kho Spark rồi xoá; kho không nhận thì giữ trong `page_snapshots`
cho archiver gửi lại và xoá trong `archive_after_minutes`. Không API quản trị/Monitor nào đọc collection hay thư mục này.
"""
import json

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from pydantic import ValidationError

from app.channels.handfree.chat import access, store, turn_log
from app.core.deps import require_auth
from app.core.errors import AppError
from app.db.mongo import get_db
from app.page_snapshots import relay
from app.config import settings
from app.page_snapshots.schemas import (
    MAX_FRAME_BYTES,
    MAX_FRAMES,
    MAX_META_BYTES,
    MAX_SCREENSHOT_BYTES,
    PageSnapshotMeta,
)

router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])

_GZIP_MAGIC = b"\x1f\x8b"
# Ảnh màn hình chỉ nhận JPEG / PNG, nhận diện theo byte đầu (không tin tên tệp / content-type của client).
_IMAGE_EXT = {b"\xff\xd8\xff": "jpg", b"\x89PNG\r\n\x1a\n": "png"}


async def _read_screenshot(up: UploadFile | None) -> tuple[bytes, str] | None:
    if up is None:
        return None
    data = await up.read(MAX_SCREENSHOT_BYTES + 1)
    if not data:
        return None
    if len(data) > MAX_SCREENSHOT_BYTES:
        raise AppError("PAGE_SNAPSHOT_TOO_LARGE", "Ảnh màn hình quá lớn", 413)
    ext = next((e for magic, e in _IMAGE_EXT.items() if data.startswith(magic)), None)
    if ext is None:
        raise AppError("PAGE_SNAPSHOT_INVALID", "Ảnh màn hình phải là JPEG hoặc PNG", 422)
    return data, ext


@router.post("/conversations/{conv_id}/page-snapshots")
async def create_page_snapshot(conv_id: str, background: BackgroundTasks, meta: str = Form(...),
                               frame: list[UploadFile] = File(default=[]),
                               screenshot: UploadFile | None = File(default=None),
                               user: dict = Depends(require_auth)):
    if not relay.enabled():
        raise AppError("PAGE_SNAPSHOT_DISABLED", "Chưa bật lưu bản chụp trang", 403)
    # Nhận cả phiên vừa kết thúc mà archiver chưa gửi kho: bản chụp lúc nộp có thể tới sau lệnh xoá phiên.
    conv = await store.get(conv_id)
    if conv is None:
        conv = await get_db()[turn_log.ENDED_COLL].find_one({"_id": conv_id}, {"auth_user": 1, "procedure_key": 1})
    if conv is None:
        raise AppError("CONVERSATION_NOT_FOUND", "Phiên không tồn tại hoặc đã hết hạn", 404)
    access.ensure_conversation_owner(conv, user)
    if len(meta.encode("utf-8")) > MAX_META_BYTES:
        raise AppError("PAGE_SNAPSHOT_TOO_LARGE", "Thông tin bản chụp quá lớn", 413)
    try:
        parsed = PageSnapshotMeta.model_validate(json.loads(meta))
    except (ValueError, ValidationError) as exc:
        raise AppError("PAGE_SNAPSHOT_INVALID", f"Bản chụp không hợp lệ: {str(exc)[:200]}", 422) from None
    if len(frame) > MAX_FRAMES or len(frame) != len(parsed.frames):
        raise AppError("PAGE_SNAPSHOT_INVALID", "Số frame không khớp thông tin bản chụp", 422)
    blobs = []
    for up in frame:
        data = await up.read(MAX_FRAME_BYTES + 1)
        if len(data) > MAX_FRAME_BYTES:
            raise AppError("PAGE_SNAPSHOT_TOO_LARGE", "Frame quá lớn", 413)
        if not data.startswith(_GZIP_MAGIC):
            raise AppError("PAGE_SNAPSHOT_INVALID", "Frame phải nén gzip", 422)
        blobs.append(data)
    shot = await _read_screenshot(screenshot)
    # BE tắt riêng ảnh (cờ handfree_page_snapshot_screenshot) mà extension còn gửi theo cấu hình cũ → bỏ ảnh, giữ DOM.
    if not settings.handfree_page_snapshot_screenshot:
        shot = None
    if not await relay.take_slot(conv_id):
        raise AppError("PAGE_SNAPSHOT_LIMIT", "Đã đủ số bản chụp của phiên", 429)
    snap_id = relay.new_id()
    paths = relay.save_frames(snap_id, blobs)
    shot_path = relay.save_screenshot(snap_id, *shot) if shot else None
    bundle = relay.build_bundle(snap_id, {**conv, "_id": conv_id}, user, parsed, paths, screenshot=shot_path)
    background.add_task(relay.relay, bundle, paths + ([shot_path] if shot_path else []))
    return {"ok": True, "id": snap_id}
