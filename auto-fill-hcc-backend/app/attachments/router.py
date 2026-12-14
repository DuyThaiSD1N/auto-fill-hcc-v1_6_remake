import functools
import logging
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app.attachments import llm_pages, wallet_pick
from app.attachments.schemas import (
    AttachmentPlanReq,
    AttachmentPlanResp,
    ClientAttachmentTraceReq,
    ClientAttachmentTraceResp,
)
from app.config import settings
from app.core.deps import require_auth
from app.core.errors import AppError
from app.dossiers import repo as dossiers_repo
from app.dossiers.options import dossier_id_from_options
from app.monitor import persist as monitor_persist
from app.monitor import recorder as mon
from app.process import requests_repo
from app.pipelines.chung_thuc_ban_sao.attach.stt1_virtual import (
    apply_account_certification_type,
    apply_stt1_virtual_copy,
    with_rename_files_option,
)
from app.pipelines.khai_sinh_lien_thong.attach.planner import with_khai_sinh_attach_options
from app.pipelines.cap_giay_phep_xay_dung.attach.dinh_kem_khong_tach.planner import (
    with_account_attach_options as with_gpxd_attach_options,
)
from app.pipelines.xac_nhan_tthn_dvc_moi.attach.nghia_hung import with_account_attach_options
from app.pipelines._shared.lao_cai_tach_giay_to import always_split, plan_with_split
from app.pipelines._shared.lao_cai_tach_giay_to import with_account_attach_options as with_cam_duong_attach_options
from app.procedures.registry import attach_off_for_account, get_attach_pipeline, get_procedure
from app.services import ocr
from app.storage.files import save_request_files
from app.traces import repo as traces_repo
from app.traces.applicant import resolve_applicant_name
from app.traces.metadata import build_attach_trace_metadata
from app.upload_session.store import unique_file_name

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/attachments", tags=["attachments"])

_ALLOWED_TYPES = {
    "image/jpeg",
    "image/png",
    "image/jpg",
    "application/pdf",
    "application/xml",
    "text/xml",
    "audio/mpeg",
    "audio/mp3",
    "audio/wav",
    "video/mp4",
    "video/quicktime",
    # DOCX: đính nguyên file (luồng attach không OCR docx → xếp "other", tạo thành phần hồ sơ mới).
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _data_url_bytes(data_url: str) -> int:
    if "," in data_url:
        b64 = data_url.split(",", 1)[1]
    else:
        b64 = data_url
    return (len(b64) * 3) // 4


async def _save_attach_trace(
    body: AttachmentPlanReq, proc: dict, options: dict, result: dict, user: dict,
    total_bytes: int, request_id: str,
) -> None:
    """Lưu file xuống disk + bản ghi request + trace cho thủ tục đính kèm (attach-only).

    request_id do handler sinh & trả về FE (nút "Mã hỗ trợ") → dùng ĐÚNG id đó khi lưu trace.
    Best-effort: mọi lỗi ở đây không được làm hỏng response đính kèm.
    """
    created_at = datetime.now(timezone.utc)
    files_meta: list[dict] = []
    rec = mon.current()
    try:
        # Lưu file + bản ghi process_requests để trace detail xem được nội dung file (qua /traces/{id}/files).
        with mon.span("persist.files", files=len(body.files)):
            files_meta = save_request_files(request_id, created_at, body.files)
        with mon.span("persist.db"):
            await requests_repo.create_request(
                request_id=request_id, created_at=created_at, user_id=user["id"],
                procedure=body.procedure, options=options, files_meta=files_meta,
            )
    except Exception as e:  # noqa: BLE001
        logger.warning("Lưu file/bản ghi request đính kèm thất bại (%s): %s", request_id, e)

    plan = result.get("attachments") or []
    applicant_name = resolve_applicant_name(options, result)
    # Lựa chọn "tách hồ sơ" popup gửi trong options (chỉ chứng thực bản sao/chữ ký có ô tick);
    # chỉ nhận bool thật để trace phân biệt được với "không rõ" (None — extension cũ).
    split = options.get("splitMode")
    split_value = split if isinstance(split, bool) else None
    trace_files_meta = files_meta or [
        {"name": f.name, "type": f.type, "role": f.role, "sha256": None}
        for f in body.files
    ]
    attachments, dossier_ids = build_attach_trace_metadata(
        request_id=request_id,
        session_id=str(options.get("sessionId") or options.get("requestId") or "").strip() or None,
        procedure=body.procedure,
        split=split_value is True,
        plan=plan,
        files_meta=trace_files_meta,
    )
    if not attachments:
        attachments = [
            {"name": f.name, "role": f.role, "sha256": None, "uses": 1}
            for f in body.files
        ]
    with mon.span("persist.db"):
        await traces_repo.create_trace(
            request_id=request_id, user_id=user["id"],
            username=user.get("username"), name=user.get("name"),
            applicant_name=applicant_name, attachments=attachments,
            split=split_value, stats_version=2, dossier_ids=dossier_ids,
            kind="attach",  # bước đính kèm — phân biệt với autofill trên màn trace
            stats=result.get("stats"), total_bytes=total_bytes,
            procedure=body.procedure, procedure_label=proc.get("label"),
            ocr_provider=ocr.resolved_label(),
            ocr_text=result.get("ocr_text", "") or monitor_persist.recorded_ocr_text(rec),
            # Lưu kế hoạch đính kèm để xem chi tiết (file → tài liệu → ô/component đích).
            llm_output={"attachments": plan, "extracted": result.get("extracted")},
            fields_count=len(plan), status="done",
            created_at=created_at,
            dossier_id=dossier_id_from_options(options),
            timing=monitor_persist.timing(rec),
            outcome=rec.outcome if rec is not None else None,
            errors=result.get("errors") or None,
            # Cài đặt "Tách giấy tờ" lúc đính (extension chỉ gửi khi thủ tục khai supportsSplitDocuments).
            split_documents=options.get("splitDocuments"),
        )
        # Mốc BẮT ĐẦU hồ sơ Auto Fill = lượt process/đính kèm ĐẦU TIÊN. Đường này là DUY NHẤT với
        # thủ tục attach-only (chứng thực bản sao/chữ ký) — nhóm nhiều lượt nhất mà không hề gọi
        # /process, nên thiếu chỗ này là mất hẳn nhóm đó khỏi thống kê.
        dossier_id = dossier_id_from_options(options)
        if dossier_id:
            await dossiers_repo.upsert_started(
                dossier_id=dossier_id, user_id=str(user.get("id") or ""),
                username=user.get("username"), name=user.get("name"),
                procedure=body.procedure, procedure_label=proc.get("label"),
                province=user.get("tinh"), ward=user.get("xa"),
                started_at=created_at, experience="autofill", applicant_name=applicant_name,
            )



@router.post("/plan", response_model=AttachmentPlanResp)
async def plan_attachments(body: AttachmentPlanReq, user: dict = Depends(require_auth)):
    handler_start = time.perf_counter()
    rec = mon.start(
        "attach", "autofill", procedure=body.procedure, user_id=user.get("id"),
        username=user.get("username"), name=user.get("name"), files=len(body.files),
        dossier_id=dossier_id_from_options(body.options),
    )
    # Nhận + parse body + xác thực (chạy trước handler) — v2 bọc v1 thì v2 đã tự ghi phần này.
    if rec is not None and not any(sp.name == "pre.request" for sp in rec.spans):
        rec.add_span("pre.request", rec.origin, handler_start)
    async with mon.span("pre.prepare"):
        proc, options, session, total_bytes = await _prepare_attach(body, user)

    # Thủ tục đã migrate sang app/pipelines/<thủ tục>/attach → dispatch qua registry.
    attach_fn = get_attach_pipeline(body.procedure)
    if attach_fn and always_split(options):
        # Phường Cam Đường: thủ tục đất đai Lào Cai luôn tách giấy tờ trong tệp gộp rồi mới phân loại.
        attach_fn = functools.partial(plan_with_split, attach_fn)
    if attach_fn:
        # Mã hỗ trợ: sinh 1 request_id cho lượt đính kèm, trả về FE để cán bộ copy khi báo lỗi.
        request_id = traces_repo.new_request_id()
        if rec is not None:
            rec.meta["request_id"] = request_id
            rec.count("bytes", total_bytes)
        try:
            # Bọc cả planner: OCR/LLM bên trong tự tách thành bước riêng; phần còn lại của span này
            # là luật hậu xử lý của planner (gộp CCCD, tách trang, bỏ trang trắng, gán ô…).
            async with mon.span("post.plan", procedure=body.procedure):
                with llm_pages.scope(attach_fn, options):
                    result = await attach_fn(body.files, options, session=session)
        except Exception as e:
            # Không ghi traces (giữ cách đếm cũ) — chỉ trace_steps outcome=error; ném lại y như cũ.
            if rec is not None:
                rec.set_outcome("error")
                rec.meta["steps_only"] = True  # lượt hỏng không ghi traces
                rec.meta["error_kind"] = str(getattr(e, "code", type(e).__name__))[:80]
                rec.error(f"{getattr(e, 'code', type(e).__name__)}: {e}")
                rec.mark_wait_end()
                monitor_persist.schedule(rec, request_id)
            raise
        # Hotfix theo tài khoản (Chứng thực bản sao, Đà Nẵng/Hải Châu): chèn directive file ảo STT1.
        # Gate ở đây vì router mới có `user` (tinh/xa); no-op với mọi thủ tục/tài khoản khác.
        with mon.span("post.stt1"):
            result = apply_stt1_virtual_copy(result, user, body.procedure)
            # Phường Lương Tài (Bắc Ninh): cột "Loại chứng thực" luôn chọn Chứng thực điện tử — cờ trên từng mục.
            result = apply_account_certification_type(result, user, body.procedure)
        # Tệp cán bộ lấy từ Ví cá nhân (bản extension có nguồn "Cổng DVC"): đính bằng nút "Chọn" của ví. Bản cũ không
        # gửi walletFiles → kế hoạch giữ nguyên.
        wallet_of = wallet_pick.from_options(options, len(body.files))
        if wallet_of:
            for index, entry in wallet_of.items():
                entry["fileName"] = body.files[index].name
            result["attachments"] = wallet_pick.apply_wallet_picks(result.get("attachments") or [], wallet_of)
        result["requestId"] = request_id
        if rec is not None:
            for err in result.get("errors") or []:
                rec.error(err)
            if result.get("errors"):
                rec.set_outcome("partial")
            # T4 = kế hoạch sau luật của planner; T5 = đúng JSON trả FE (response_model lược
            # key nội bộ) — dựng lúc ghi nền để không tốn CPU trên đường chính.
            rec.output("plan", result.get("attachments"))
            rec.output("extracted", result.get("extracted"))
            # replaceFiles / pageFields mang cả tệp (base64, cỡ MB) → không ghi vào trace; kích thước đã có ở
            # extracted.shrunk.
            rec.output("response", lambda r=result: AttachmentPlanResp.model_validate(r).model_dump(
                mode="json", exclude={"replaceFiles", "pageFields"}))
        # Mỗi lượt đính kèm là một hành động riêng trên hồ sơ. Lưu trace kind="attach"
        # cho cả attach-only và thủ tục có hasAttachmentStep để màn trace đối chiếu được.
        await _save_attach_trace(body, proc, options, result, user, total_bytes, request_id)
        if rec is not None:
            rec.mark_wait_end()
            monitor_persist.schedule(rec, request_id)
        return result

    raise AppError("UNSUPPORTED_ATTACHMENT_PROCEDURE", f"Chưa hỗ trợ plan đính kèm cho {body.procedure}", 400)


async def _prepare_attach(body: AttachmentPlanReq, user: dict):
    """Kiểm tra đầu vào + option theo tài khoản + tra session; trả (proc, options, session, bytes)."""
    proc = get_procedure(body.procedure)
    if not proc or (proc.get("mode") != "attach" and not proc.get("hasAttachmentStep")):
        raise AppError("UNKNOWN_ATTACHMENT_PROCEDURE", f"Thủ tục đính kèm không hợp lệ: {body.procedure}", 400)
    if attach_off_for_account(body.procedure, user):
        # registry.ATTACH_OFF_BY_WARD: phường của tài khoản không dùng đính kèm tự động cho thủ tục này.
        raise AppError("ATTACH_OFF_FOR_ACCOUNT",
                       "Tài khoản này không dùng chức năng đính kèm tự động cho thủ tục này, cán bộ tự đính kèm trên "
                       "trang.", 400)
    if not body.files:
        raise AppError("NO_FILES", "Không có file nào", 400)

    max_file = settings.max_file_size_mb * 1024 * 1024
    max_total = settings.max_total_payload_mb * 1024 * 1024
    total_bytes = 0
    for f in body.files:
        # Chấp nhận theo mime HOẶC đuôi .docx (một số máy trả mime docx rỗng/octet-stream).
        if f.type not in _ALLOWED_TYPES and not (f.name or "").lower().endswith(".docx"):
            raise AppError("BAD_FILE_TYPE", f"Loại file không hỗ trợ: {f.type}", 400)
        size = _data_url_bytes(f.dataUrl)
        if size > max_file:
            raise AppError("FILE_TOO_LARGE", f"File {f.name} vượt quá {settings.max_file_size_mb}MB", 413)
        total_bytes += size
    if total_bytes > max_total:
        raise AppError("PAYLOAD_TOO_LARGE", f"Tổng payload vượt quá {settings.max_total_payload_mb}MB", 413)
    # Planner tra OCR THEO TÊN tệp: tệp chọn từ máy trùng tên ảnh điện thoại thì nhận chung chữ OCR →
    # phân loại sai giấy. Extension ghép kế hoạch với tệp theo fileIndex nên đổi tên ở đây an toàn.
    taken_names: set[str] = set()
    for f in body.files:
        f.name = unique_file_name(f.name or "", taken_names)
        taken_names.add(f.name)

    # Cấu hình theo tài khoản (xã Nghĩa Hưng bỏ Tờ khai TTHN, phường Đông Hà chỉ đính ủy quyền TTHN,
    # phường Nghĩa Lộ bỏ Tờ khai khai sinh, phường Song Liễu chỉ đính Giấy chứng sinh + tờ khai cư trú)
    # do server đặt từ `user`, không nhận từ client.
    options = with_account_attach_options(body.options, user, body.procedure)
    options = with_khai_sinh_attach_options(options, user, body.procedure)
    options = with_gpxd_attach_options(options, user, body.procedure)
    options = with_cam_duong_attach_options(options, user, body.procedure)
    options = with_rename_files_option(options, user, body.procedure)

    session = None
    session_id = str(options.get("sessionId") or options.get("requestId") or "").strip()
    if session_id:
        session = await requests_repo.get_request_by_request_id(session_id, user_id=user["id"])
        if not session:
            raise AppError("SESSION_NOT_FOUND", f"Không tìm thấy session: {session_id}", 404)
        if session.get("procedure") != body.procedure:
            raise AppError("SESSION_PROCEDURE_MISMATCH", "Session không thuộc thủ tục đang chọn", 400)

    return proc, options, session, total_bytes


@router.post("/client-trace", response_model=ClientAttachmentTraceResp)
async def create_client_attachment_trace(
    body: ClientAttachmentTraceReq,
    user: dict = Depends(require_auth),
) -> dict:
    """Sinh mã hỗ trợ cho case FE tự đính, không nhận/lưu binary hay dataUrl.

    Chỉ thủ tục khai báo ``clientAttachmentCase`` trong registry mới được gọi endpoint
    này. Guard đó giữ luồng metadata-only cô lập, tránh một thủ tục OCR vô tình bỏ qua
    pipeline phân loại tài liệu ở backend.
    """
    handler_start = time.perf_counter()
    # Không OCR/LLM (extension tự đính) → timeline chỉ có nhận request + ghi DB; cờ client_attach
    # để dashboard tách khỏi lượt đính kèm có xử lý ở backend.
    rec = mon.start("attach", "autofill", procedure=body.procedure, user_id=user.get("id"),
                    username=user.get("username"), name=user.get("name"), files=len(body.files),
                    dossier_id=dossier_id_from_options(body.options or {}))
    if rec is not None:
        rec.add_span("pre.request", rec.origin, handler_start)
        rec.flag("client_attach")
    proc = get_procedure(body.procedure)
    # `legacyClientAttachmentCase`: thủ tục đã chuyển sang gửi tệp lên BE, vẫn nhận panel còn danh mục cũ.
    client_case = (proc.get("clientAttachmentCase") or proc.get("legacyClientAttachmentCase")) if proc else None
    if not proc or not isinstance(client_case, dict):
        raise AppError(
            "UNKNOWN_CLIENT_ATTACHMENT_PROCEDURE",
            f"Thủ tục không hỗ trợ đính kèm cục bộ: {body.procedure}",
            400,
        )
    if not body.files:
        raise AppError("NO_FILES", "Không có metadata file nào", 400)
    if len(body.attachments) != len(body.files):
        raise AppError(
            "CLIENT_ATTACHMENT_PLAN_MISMATCH",
            "Số kế hoạch đính kèm phải bằng số file",
            400,
        )

    component_name = str(client_case.get("componentName") or "").strip()
    component_index = int(client_case.get("componentIndex") or 0)
    plan = [item.model_dump(mode="json") for item in body.attachments]
    seen_indexes: set[int] = set()
    for item in plan:
        file_index = item.get("fileIndex")
        if not isinstance(file_index, int) or not 0 <= file_index < len(body.files):
            raise AppError("BAD_CLIENT_ATTACHMENT_INDEX", "Chỉ số file trong kế hoạch không hợp lệ", 400)
        if file_index in seen_indexes:
            raise AppError("DUPLICATE_CLIENT_ATTACHMENT_INDEX", "Một file bị khai báo đính kèm nhiều lần", 400)
        seen_indexes.add(file_index)
        if (
            item.get("componentName") != component_name
            or item.get("componentIndex") != component_index
            or item.get("target") != "existing"
            or item.get("needsAddComponent") is not False
        ):
            raise AppError(
                "CLIENT_ATTACHMENT_TARGET_MISMATCH",
                "Kế hoạch đính kèm không đúng thành phần hồ sơ đã cấu hình",
                400,
            )

    request_id = traces_repo.new_request_id()
    created_at = datetime.now(timezone.utc)
    options = body.options or {}
    # CTV cho chọn: tách (mỗi file 1 hồ sơ/tab) hoặc gộp 1 tab. Extension gửi lựa chọn ở
    # options.splitMode; bản extension cũ không gửi thì trước đây luôn tách → mặc định tách.
    # Ghi sai cờ này là gộp 4 tệp vào 1 hồ sơ vẫn bị thống kê đếm thành 4.
    client_split = options.get("splitMode")
    split = (client_case.get("type") == "single-row-local-split"
             and (client_split if isinstance(client_split, bool) else True))
    files_meta = [
        {
            "name": item.name,
            "type": item.type,
            "role": item.role,
            "size": item.size,
            "sha256": None,
        }
        for item in body.files
    ]
    attachments, dossier_ids = build_attach_trace_metadata(
        request_id=request_id,
        session_id=str(options.get("sessionId") or options.get("requestId") or "").strip() or None,
        procedure=body.procedure,
        split=split,
        plan=plan,
        files_meta=files_meta,
    )
    applicant_name = resolve_applicant_name(options, {"attachments": plan})
    if rec is not None:
        rec.meta["request_id"] = request_id
        rec.output("plan", plan)
    with mon.span("persist.db"):
        await _save_client_attach_trace(
            request_id=request_id, created_at=created_at, user=user, proc=proc, body=body,
            options=options, plan=plan, attachments=attachments, split=split,
            dossier_ids=dossier_ids, client_case=client_case, applicant_name=applicant_name,
            rec=rec,
        )
    if rec is not None:
        rec.output("response", {"requestId": request_id})
        rec.mark_wait_end()
        monitor_persist.schedule(rec, request_id)
    return {"requestId": request_id}


async def _save_client_attach_trace(*, request_id, created_at, user, proc, body, options, plan,
                                    attachments, split, dossier_ids, client_case,
                                    applicant_name, rec) -> None:
    await traces_repo.create_trace(
        request_id=request_id,
        user_id=user["id"],
        username=user.get("username"),
        name=user.get("name"),
        applicant_name=applicant_name,
        attachments=attachments,
        split=split,
        stats_version=2,
        dossier_ids=dossier_ids,
        kind="attach",
        stats={"ocr_latency_ms": 0, "llm_latency_ms": 0, "total_latency_ms": 0},
        total_bytes=sum(item.size for item in body.files),
        procedure=body.procedure,
        procedure_label=proc.get("label"),
        ocr_provider=None,
        ocr_text="",
        llm_output={
            "attachments": plan,
            "extracted": {
                "documents": [item.name for item in body.files],
                "clientAttachmentCase": client_case.get("type"),
            },
        },
        fields_count=len(plan),
        status="done",
        created_at=created_at,
        dossier_id=dossier_id_from_options(options),
        timing=monitor_persist.timing(rec),
        outcome=rec.outcome if rec is not None else None,
    )
    # Đính kèm phía client (không qua planner) vẫn là một lượt làm việc trên hồ sơ đó →
    # cũng phải chấm mốc, nếu không hồ sơ tách-tab sẽ không có started_at.
    dossier_id = dossier_id_from_options(options)
    if dossier_id:
        await dossiers_repo.upsert_started(
            dossier_id=dossier_id, user_id=str(user.get("id") or ""),
            username=user.get("username"), name=user.get("name"),
            procedure=body.procedure, procedure_label=proc.get("label"),
            province=user.get("tinh"), ward=user.get("xa"),
            started_at=created_at, experience="autofill", applicant_name=applicant_name,
        )
