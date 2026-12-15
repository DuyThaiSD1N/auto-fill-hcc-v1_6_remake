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
from app.page_snapshots.schemas import MAX_FRAME_BYTES, MAX_FRAMES, MAX_META_BYTES, PageSnapshotMeta

router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])
# Auto Fill không có hội thoại: khoá theo mã hồ sơ extension tự sinh (options.dossierId), hồ sơ có sau lượt Điền/Đính đầu.
dossier_router = APIRouter(prefix="/api/v1/dossiers", tags=["dossiers"])

_GZIP_MAGIC = b"\x1f\x8b"


@router.post("/conversations/{conv_id}/page-snapshots")
async def create_page_snapshot(conv_id: str, background: BackgroundTasks, meta: str = Form(...),
                               frame: list[UploadFile] = File(default=[]), user: dict = Depends(require_auth)):
    if not relay.enabled():
        raise AppError("PAGE_SNAPSHOT_DISABLED", "Chưa bật lưu bản chụp trang", 403)
    # Nhận cả phiên vừa kết thúc mà archiver chưa gửi kho: bản chụp lúc nộp có thể tới sau lệnh xoá phiên.
    conv = await store.get(conv_id)
    if conv is None:
        conv = await get_db()[turn_log.ENDED_COLL].find_one({"_id": conv_id}, {"auth_user": 1, "procedure_key": 1})
    if conv is None:
        raise AppError("CONVERSATION_NOT_FOUND", "Phiên không tồn tại hoặc đã hết hạn", 404)
    access.ensure_conversation_owner(conv, user)
    return await _accept(conv_id, {**conv, "_id": conv_id}, user, meta, frame, background, "handfree")


@dossier_router.post("/{dossier_id}/page-snapshots")
async def create_dossier_page_snapshot(dossier_id: str, background: BackgroundTasks, meta: str = Form(...),
                                       frame: list[UploadFile] = File(default=[]), user: dict = Depends(require_auth)):
    if not relay.enabled():
        raise AppError("PAGE_SNAPSHOT_DISABLED", "Chưa bật lưu bản chụp trang", 403)
    # Mã hồ sơ do client sinh → chỉ nhận hồ sơ đã có và thuộc đúng tài khoản gửi.
    doc = await get_db()["dossiers"].find_one({"_id": dossier_id, "user_id": str(user.get("id") or "")},
                                             {"procedure": 1})
    if doc is None:
        raise AppError("DOSSIER_NOT_FOUND", "Hồ sơ không tồn tại", 404)
    return await _accept(dossier_id, {"_id": dossier_id, "procedure_key": doc.get("procedure")}, user, meta, frame,
                         background, "autofill")


async def _accept(key: str, owner: dict, user: dict, meta: str, frame: list[UploadFile],
                  background: BackgroundTasks, experience: str) -> dict:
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
    if not await relay.take_slot(key):
        raise AppError("PAGE_SNAPSHOT_LIMIT", "Đã đủ số bản chụp của phiên", 429)
    snap_id = relay.new_id()
    paths = relay.save_frames(snap_id, blobs)
    background.add_task(relay.relay, relay.build_bundle(snap_id, owner, user, parsed, paths, experience=experience),
                        paths)
    return {"ok": True, "id": snap_id}
