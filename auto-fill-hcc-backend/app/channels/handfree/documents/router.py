"""API phiên giấy tờ và giao diện mobile dành riêng cho channel Handfree.

API mới dùng namespace ``/api/v1/assistant/document-sessions``; giao diện điện thoại ở
``/m/handfree/{sid}``. File và quota vẫn dùng chung store với Auto Fill, còn phân loại
theo checklist thủ tục chỉ chạy trong router Handfree này.
"""
import asyncio
import base64
import io
import json
import secrets
import socket
import time

import qrcode
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.core.deps import require_auth
from app.core.errors import AppError
from app.services import heic, ocr
from app.monitor import persist as monitor_persist
from app.monitor import recorder as mon
from app.traces import repo as traces_repo
from app.channels.handfree.chat.access import get_owned_conversation
from app.channels.handfree.procedure_registry import get_procedure
from app.upload_session import audit, classify, store
from app.upload_session.access import (
    create_upload_capability,
    ensure_upload_session_experience,
    require_upload_session_access,
    upload_session_experience,
)
from app.channels.handfree.documents.mobile_page import render_mobile_page
from app.upload_session.streaming import (
    FileLimitExceeded,
    SessionLimitExceeded,
    copy_upload_to_staging,
)
from app.upload_session.ws import broadcast

router = APIRouter(
    prefix="/api/v1/assistant/document-sessions",
    tags=["assistant-document-session"],
)
mobile_router = APIRouter(tags=["assistant-document-mobile"])

# Fallback checklist khi thủ tục chưa khai requiredDocs trong registry.
_GENERIC_DOCS = [{"key": "giay_to", "name": "Giấy tờ theo hướng dẫn", "icon": "📄", "sides": 3}]
def _lan_ip() -> str:
    """IP LAN của máy chạy BE — dev không cần domain: điện thoại cùng wifi quét là vào."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "localhost"


def mobile_base() -> str:
    if settings.mobile_base_url:
        return settings.mobile_base_url.rstrip("/")
    return f"http://{_lan_ip()}:{settings.port}"


def _qr_png_base64(url: str) -> str:
    img = qrcode.make(url, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def mobile_session_url(sid: str) -> str:
    # Fragment không được browser gửi trong HTTP request/referrer, tránh capability lọt vào
    # Nginx access log. JavaScript mobile lấy token rồi gửi qua X-Upload-Token.
    token = create_upload_capability(sid)
    return f"{mobile_base()}/m/handfree/{sid}#token={token}"


class CreateSessionRequest(BaseModel):
    conversation_id: str
    procedure_key: str


@router.post("")
async def create_session(req: CreateSessionRequest, user: dict = Depends(require_auth)):
    conv = await get_owned_conversation(req.conversation_id, user)
    proc = get_procedure(req.procedure_key)
    if not proc:
        raise HTTPException(status_code=404, detail=f"Không có thủ tục '{req.procedure_key}'.")
    conversation_procedure = str(conv.get("procedure_key") or "").strip()
    if conversation_procedure and conversation_procedure != req.procedure_key:
        raise AppError(
            "CONVERSATION_PROCEDURE_MISMATCH",
            "Thủ tục của phiên giấy tờ không khớp cuộc trò chuyện",
            409,
        )
    docs = proc.get("requiredDocs") or _GENERIC_DOCS
    sess = store.new_session(
        req.conversation_id, req.procedure_key, docs, owner_user_id=str(user.get("id") or "")
    )
    await store.save(sess)
    url = mobile_session_url(sess["_id"])
    return {
        "session_id": sess["_id"],
        "mobile_url": url,
        "qr_png_base64": _qr_png_base64(url),
        "required_docs": docs,
        "progress": store.progress(sess),
    }


@router.get("/{sid}")
async def get_session(
    sid: str,
    response: Response,
    sess: dict = Depends(require_upload_session_access),
):
    ensure_upload_session_experience(sess, "handfree")
    # Safari/WebView có thể cache GET cùng URL rồi trả progress cũ sau khi POST upload đã xong.
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return {
        "session_id": sid,
        "procedure_key": sess["procedure_key"],
        "required_docs": sess["required_docs"],
        "files": [{k: f.get(k) for k in ("fid", "doc_key", "side", "name", "note")} for f in sess["files"]],
        "progress": store.progress(sess),
    }


@router.get("/{sid}/files/{fid}")
async def get_file(
    sid: str,
    fid: str,
    sess: dict = Depends(require_upload_session_access),
):
    ensure_upload_session_experience(sess, "handfree")
    meta = next((f for f in sess.get("files", []) if f["fid"] == fid), None)
    raw = store.read_file_bytes(sid, fid) if meta else None
    if raw is None:
        raise HTTPException(status_code=404, detail="File không tồn tại.")
    return Response(content=raw, media_type=meta.get("type") or "image/jpeg")


# Mỗi lượt tải chạy OCR + LLM phân loại ngay trong request. Client gửi dồn hàng trăm tệp vào MỘT phiên (máy quét thấy
# cả thư mục đổi mtime, mỗi tệp một request song song) từng đè sập OCR dùng chung của mọi đơn vị. Giới hạn theo phiên,
# trong từng worker: tối đa _SESSION_PARALLEL lượt chạy cùng lúc, hàng chờ quá _SESSION_MAX_PENDING thì từ chối ngay
# (chưa OCR). Lô tệp chọn tay đi chung một request nên không chạm ngưỡng.
_SESSION_PARALLEL = 3
_SESSION_MAX_PENDING = 30
_session_slots: dict[str, dict] = {}
# Hiện nguyên văn ở sidebar ("Chưa tải được tệp: …") lẫn trang điện thoại → nói cách gửi thêm, không chỉ báo lỗi.
_SESSION_LOCKED = ("Hồ sơ đã chốt giấy tờ nên chưa nhận thêm tệp. Muốn gửi thêm, cán bộ bấm "
                   "🗂️ Điều chỉnh giấy tờ trên trợ lý rồi gửi lại ạ.")


def _upload_source(request: Request | None) -> str | None:
    """Nguồn lượt tải (không mang dữ liệu người dân): sidebar extension, hay trang web (điện thoại quét QR / máy tính)."""
    if request is None:
        return None
    if (request.headers.get("origin") or "").startswith("chrome-extension://"):
        return "extension"
    agent = (request.headers.get("user-agent") or "").lower()
    return "web-mobile" if any(k in agent for k in ("android", "iphone", "ipad", "mobile")) else "web-desktop"


# Số đo phía máy gửi (sidebar ở quầy / trang điện thoại), đo bằng đồng hồ của chính máy đó nên không lệch giờ với
# máy chủ: nén từng tệp, chờ agent máy quét, thời gian từ lúc có tệp tới lúc gửi, cấu hình máy. Đoạn này máy chủ
# không tự đo được (xảy ra trước khi request tới).
_SCAN_TIMING_NUMBERS = ("so_trang", "cho_lam_net_ms", "nen_ghep_ms", "nen_ms", "truoc_gui_ms", "lan_gui",
                        "cho_agent_ms", "lay_tep_ms", "tu_luc_co_tep_ms", "cpu", "ram_mb", "trang_bo_nen")
_SCAN_TIMING_FILE_NUMBERS = ("nen_ms", "kb_goc", "kb_nen", "bo_nen")
_SCAN_TIMING_MAX_FILES = 20


def _so_do(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 3_600_000


def _scan_timing(raw: str) -> dict | None:
    """Số đo phía máy gửi của một lượt tải (nén, chờ agent, cấu hình máy): chỉ giữ số và nhãn trong danh sách."""
    if not raw or not isinstance(raw, str):
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    out = {key: int(value) for key, value in data.items() if key in _SCAN_TIMING_NUMBERS and _so_do(value)}
    if data.get("bo_quet") in ("scanic", "local"):
        out["bo_quet"] = data["bo_quet"]
    if data.get("nguon") in ("scan", "picker", "drop", "camera", "thu_vien", "pdf"):
        out["nguon"] = data["nguon"]
    files = data.get("tep")
    if isinstance(files, list):
        tep = [{k: int(v) for k, v in f.items() if k in _SCAN_TIMING_FILE_NUMBERS and _so_do(v)}
               for f in files[:_SCAN_TIMING_MAX_FILES] if isinstance(f, dict)]
        if any(tep):
            out["tep"] = tep
    return out or None


@router.post("/{sid}/files")
async def upload_files(
    sid: str,
    files: list[UploadFile] = File(...),
    doc_key: str = Form(default=""),
    sess: dict = Depends(require_upload_session_access),
    request: Request = None,
    scan_timing: str = Form(default=""),
):
    # Trace PHÂN LOẠI (web Monitor): OCR thật của handfree nằm ở đây — bước điền sau đó chỉ trúng
    # cache. Chỉ ghi trace_steps (kind=classify), không ghi traces để không lẫn cách đếm hồ sơ.
    handler_start = time.perf_counter()
    rec = mon.start("classify", "handfree", fresh=True, upload_session_id=sid, steps_only=True,
                    conversation_id=sess.get("conversation_id"),
                    dossier_id=sess.get("conversation_id"),
                    procedure=sess.get("procedure_key"), user_id=sess.get("owner_user_id"),
                    files=len(files), hint_doc_key=doc_key or None, upload_source=_upload_source(request),
                    session_complete=bool(sess.get("complete")), scan_timing=_scan_timing(scan_timing))
    request_id = traces_repo.new_request_id() if rec is not None else None
    if rec is not None:
        rec.meta["request_id"] = request_id
        rec.add_span("pre.request", rec.origin, handler_start)
    try:
        response = await _upload_files_limited(sid, files, doc_key, sess)
    except Exception as exc:
        if rec is not None:
            rec.set_outcome("error")
            kind = " ".join(str(v) for v in (type(exc).__name__, getattr(exc, "status_code", None)) if v)
            rec.meta["error_kind"] = kind
            rec.error(f"{kind}: {getattr(exc, 'detail', exc)}")
            rec.mark_wait_end()
            monitor_persist.schedule(rec, request_id)
        raise
    if rec is not None:
        rec.output("response", response)
        rec.mark_wait_end()
        monitor_persist.schedule(rec, request_id)
    return response


async def _upload_files_limited(sid: str, files: list[UploadFile], doc_key: str, sess: dict) -> dict:
    slot = _session_slots.setdefault(sid, {"sem": asyncio.Semaphore(_SESSION_PARALLEL), "pending": 0})
    if slot["pending"] >= _SESSION_MAX_PENDING:
        raise HTTPException(status_code=429, detail="Đang xử lý quá nhiều tệp của phiên này, thử lại sau ít phút.")
    slot["pending"] += 1
    token = secrets.token_hex(8)
    await store.mark_upload(sid, token, started=True)
    try:
        waited = slot["sem"].locked()
        async with slot["sem"]:
            # Lượt phải xếp hàng: phiên có thể đã chốt / đã đầy dung lượng trong lúc chờ → đọc lại để chặn TRƯỚC khi
            # OCR, không phải OCR xong mới bị từ chối ở bước ghi.
            if waited:
                sess = await store.get(sid) or sess
            return await _upload_files(sid, files, doc_key, sess)
    finally:
        await store.mark_upload(sid, token, started=False)
        slot["pending"] -= 1
        if slot["pending"] <= 0:
            _session_slots.pop(sid, None)


async def _upload_files(sid: str, files: list[UploadFile], doc_key: str, sess: dict) -> dict:
    ensure_upload_session_experience(sess, "handfree")
    if sess.get("complete"):
        raise HTTPException(status_code=409, detail=_SESSION_LOCKED)

    max_bytes = settings.max_file_size_mb * 1024 * 1024
    max_total_bytes = settings.max_total_payload_mb * 1024 * 1024
    existing_bytes = store.total_file_bytes(sess)
    incoming_bytes = 0
    payloads: list[dict] = []
    staged: list[dict] = []
    committed_file_ids: list[str] = []
    metadata_persisted = False
    try:
        taken_names = {str(f.get("name") or "") for f in sess.get("files", [])}
        with mon.span("pre.receive", files=len(files)):
            for uf in files:
                filename = uf.filename or "anh.jpg"
                staged_path = store.new_staged_file_path(sid)
                remaining_total = max_total_bytes - existing_bytes - incoming_bytes
                if remaining_total < 0:
                    raise HTTPException(
                        status_code=413,
                        detail=(f"Tổng dung lượng giấy tờ trong phiên vượt "
                                f"{settings.max_total_payload_mb}MB."),
                    )
                try:
                    size = await run_in_threadpool(
                        copy_upload_to_staging,
                        uf.file,
                        staged_path,
                        max_bytes,
                        remaining_total,
                    )
                except FileLimitExceeded as exc:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Tệp {filename} vượt {settings.max_file_size_mb}MB.",
                    ) from exc
                except SessionLimitExceeded as exc:
                    raise HTTPException(
                        status_code=413,
                        detail=(f"Tổng dung lượng giấy tờ trong phiên vượt "
                                f"{settings.max_total_payload_mb}MB."),
                    ) from exc
                incoming_bytes += size
                # Ảnh HEIC (iPhone) cổng không nhận → đổi JPG ngay tại đây để OCR/đính kèm chỉ thấy JPG.
                filename, content_type, size = await run_in_threadpool(
                    heic.convert_file_if_heic, staged_path, filename, uf.content_type or "image/jpeg", size)
                filename = store.unique_file_name(filename, taken_names)
                taken_names.add(filename)
                item = {"path": staged_path, "size": size}
                staged.append(item)
                payloads.append({
                    "name": filename,
                    "type": content_type,
                    # Chỉ là đường dẫn nội bộ do server tạo, không nhận từ request của người dùng.
                    "path": str(staged_path),
                })

        # Bọc cả bước phân loại: OCR + LLM từng file tự tách thành bước riêng; phần còn lại là
        # luật gán giấy vào ô (theo LLM hay theo từ khoá dự phòng).
        async with mon.span("post.route", files=len(payloads)):
            results = await classify.classify_files(
                payloads,
                sess["required_docs"],
                sess["files"],
                hint_doc_key=doc_key or None,
                procedure_key=sess.get("procedure_key") or "",
                # Mốc chủ hồ sơ đọc từ cổng (họ tên + số định danh). Endpoint này không thấy hội
                # thoại nên mốc được gắn sẵn lên phiên lúc tạo/đồng bộ.
                context={"owner": sess.get("owner_hint") or {}},
            )
        mon.output("classified", results)
        accepted, metas, saved = [], [], []
        for payload, staged_item, res in zip(payloads, staged, results):
            fid = store.new_file_id(payload["name"])
            saved.append({**payload, "path": str(store.commit_staged_file(sid, staged_item["path"], fid))})
            committed_file_ids.append(fid)
            meta = {"fid": fid, "doc_key": res["doc_key"], "side": res["side"],
                    "name": payload["name"], "type": payload["type"],
                    "size": staged_item["size"], "note": res["note"]}
            metas.append(meta)
            # `name` để sidebar ĐỐI CHIẾU khi ghép fid với đúng tệp đang cầm trên tay (cache
            # bytes tại chỗ, khỏi tải ngược từ máy chủ). Ghép nhầm = đính NHẦM giấy tờ, nên
            # không được tin mỗi thứ tự mảng.
            accepted.append({**{k: meta[k] for k in ("fid", "doc_key", "side", "note", "name")}})

        # Quota được kiểm tra LẠI ngay trong thao tác $push nguyên tử. Hai request đồng thời có
        # thể cùng vượt qua kiểm tra snapshot, nhưng chỉ request còn nằm trong 100MB được ghi.
        with mon.span("persist.db"):
            updated = await store.append_files_with_limit(sid, metas, max_total_bytes)
        if not updated:
            current = await store.get(sid)
            if current and current.get("complete"):
                raise HTTPException(status_code=409, detail=_SESSION_LOCKED)
            raise HTTPException(
                status_code=413,
                detail=f"Tổng dung lượng giấy tờ trong phiên vượt {settings.max_total_payload_mb}MB.",
            )
        metadata_persisted = True
        # Checklist một ô: phân loại không OCR, lượt đính kèm / điền phải OCR cả tệp lúc cán bộ bấm. OCR nền ngay từ
        # khi nhận để lượt đó trúng cache (hoặc chờ nền đang chạy) — tệp nào cũng sẽ phải OCR, chỉ là OCR sớm hơn.
        if len(sess["required_docs"]) == 1:
            ocr.ocr_in_background(saved)
        sess = updated
    finally:
        # File tạm chưa commit luôn phải biến mất. File đã commit chỉ được giữ khi metadata Mongo
        # đã ghi thành công; nếu không GET/điền sau này không thể tham chiếu và nó thành file rác.
        for staged_item in staged:
            store.delete_staged_file(staged_item["path"])
        if not metadata_persisted:
            for fid in committed_file_ids:
                store.delete_file_bytes(sid, fid)
    prog = store.progress(sess)
    # Tự chốt CHỈ khi đủ bắt buộc VÀ thủ tục không có slot tuỳ chọn — tự chốt sớm
    # sẽ khoá phiên trong lúc người dân còn đang thêm tờ khai/cam đoan.
    if (store.is_enough(sess)
            and not store.has_optional_slots(sess)
            and not sess.get("manual_complete_only")
            and not sess.get("complete")):
        sess = await store.set_complete(sid, True) or sess
        prog = store.progress(sess)
    # Cùng nhật ký phiên với Auto Fill: hai kênh khác mobile page nhưng chung một bài toán
    # "gửi lên được mà máy tính chưa lấy về".
    await audit.log_uploaded(sid, names=[str(m["name"]) for m in metas],
                             nbytes=sum(int(i.get("size") or 0) for i in staged),
                             received=len(updated.get("files", [])))
    await broadcast(sid, {"type": "progress", **prog})
    if sess.get("complete"):
        await broadcast(sid, {"type": "complete", **prog})
    return {"accepted": accepted, "progress": prog}


@router.delete("/{sid}/files/{fid}")
async def delete_file(
    sid: str,
    fid: str,
    sess: dict = Depends(require_upload_session_access),
):
    ensure_upload_session_experience(sess, "handfree")
    store.delete_file_bytes(sid, fid)
    # $pull nguyên tử + mở lại phiên (không ghi đè cả doc → không nuốt file đang upload).
    sess = await store.pull_file(sid, fid) or sess
    await broadcast(sid, {"type": "progress", **store.progress(sess)})
    return {"ok": True}


@router.post("/{sid}/complete")
async def force_complete(
    sid: str,
    sess: dict = Depends(require_upload_session_access),
):
    """Nút 'Dừng & gửi tất cả' — người dân chốt dù checklist chưa đủ (thiếu thì bot hỏi tiếp)."""
    ensure_upload_session_experience(sess, "handfree")
    await store.wait_uploads_settled(sid)
    sess = await store.get(sid) or sess
    # GUARD chống race: nút này hay chạy ĐUA với /files còn đang upload (mạng/máy chậm). Nếu
    # chốt lúc phiên CHƯA có file nào → broadcast complete → BE xử lý phiên rỗng → "0 file, thử
    # lại lần 2 mới được". Chưa có ảnh thì KHÔNG chốt, KHÔNG broadcast — báo mobile chờ upload xong.
    if not sess.get("files"):
        return {"ok": False, "detail": "Chưa nhận được tệp nào — công dân chờ gửi xong rồi bấm lại nhé.",
                "progress": store.progress(sess)}
    sess = await store.set_complete(sid, True) or sess
    prog = store.progress(sess)
    await broadcast(sid, {"type": "complete", **prog})
    return {"ok": True, "progress": prog}


@mobile_router.get("/m/handfree/{sid}")
async def mobile_page(sid: str):
    sess = await store.get(sid)
    if not sess or upload_session_experience(sess) != "handfree":
        return Response(content="<h3>Phiên đã hết hạn. Công dân quét lại mã QR mới trên máy tính nhé.</h3>",
                        media_type="text/html; charset=utf-8", status_code=404,
                        headers={"Cache-Control": "no-store, max-age=0"})
    return Response(content=render_mobile_page(sid), media_type="text/html; charset=utf-8",
                    headers={"Cache-Control": "no-store, max-age=0"})
