from pymongo.errors import CollectionInvalid, OperationFailure

from app.archive.config import archive_settings
from app.config import settings
from app.db.mongo import get_db


async def _ensure_ttl(db, coll: str, field: str, seconds: int) -> None:
    """Đổi TTL an toàn khi index đã tồn tại với expireAfterSeconds khác."""
    try:
        await db[coll].create_index(field, expireAfterSeconds=seconds)
        return
    except OperationFailure:
        pass
    try:
        await db.command(
            "collMod",
            coll,
            index={"keyPattern": {field: 1}, "expireAfterSeconds": seconds},
        )
    except OperationFailure:
        await db[coll].drop_index(f"{field}_1")
        await db[coll].create_index(field, expireAfterSeconds=seconds)


async def _migrate_legacy_upload_ttl(db) -> None:
    """Backfill ``expires_at`` rồi bỏ TTL cũ theo ``created_at``.

    Phải backfill trước khi drop; nếu không, các session đang sống từ bản cũ không có
    ``expires_at`` sẽ không bao giờ được Mongo TTL dọn nữa.
    """
    try:
        base_date = {"$ifNull": ["$updated_at", {"$ifNull": ["$created_at", "$$NOW"]}]}
        handfree_filter = {
            "expires_at": {"$exists": False},
            "$or": [
                {"conversation_id": {"$exists": True}},
                {"procedure_key": {"$exists": True}},
                {"required_docs": {"$exists": True}},
            ],
        }
        await db.upload_sessions.update_many(
            handfree_filter,
            [{"$set": {"experience": "handfree", "expires_at": {
                "$add": [base_date, settings.upload_session_ttl_hours * 3600 * 1000]
            }}}],
        )
        await db.upload_sessions.update_many(
            {"expires_at": {"$exists": False}},
            [{"$set": {"experience": "autofill", "expires_at": {
                "$add": [base_date, settings.upload_session_ttl_minutes * 60 * 1000]
            }}}],
        )
        indexes = await db.upload_sessions.index_information()
        legacy = indexes.get("created_at_1") or {}
        if "expireAfterSeconds" in legacy:
            await db.upload_sessions.drop_index("created_at_1")
    except OperationFailure:
        # Không làm hỏng startup nếu Mongo managed không cho sửa index; health/deploy sẽ
        # phát hiện TTL cũ qua kiểm tra index sau khi ứng dụng khởi động.
        pass


async def _ensure_compressed_collection(db, name: str) -> None:
    """Tạo collection nén zstd nếu chưa có; đã có / Mongo không cho → giữ nguyên, không lỗi.

    Nén chỉ đặt được lúc TẠO collection, nên phải tạo tường minh trước khi create_index
    (create_index trên collection chưa có sẽ tự tạo với nén mặc định snappy).
    """
    try:
        if name in await db.list_collection_names(filter={"name": name}):
            return
        await db.create_collection(
            name, storageEngine={"wiredTiger": {"configString": "block_compressor=zstd"}}
        )
    except (CollectionInvalid, OperationFailure):
        pass


async def _ensure_capped_collection(db, name: str, size_bytes: int) -> None:
    """Tạo capped collection; đã có mà không capped (lỡ insert trước) thì chuyển sang capped.

    Nhiều worker cùng khởi động sẽ đua tạo → lỗi "đã tồn tại" bỏ qua.
    """
    try:
        if name not in await db.list_collection_names(filter={"name": name}):
            await db.create_collection(name, capped=True, size=size_bytes)
            return
        if not (await db[name].options()).get("capped"):
            await db.command("convertToCapped", name, size=size_bytes)
    except (CollectionInvalid, OperationFailure):
        pass


async def ensure_indexes() -> None:
    db = get_db()
    # Kênh sự kiện WS giữa các worker uvicorn (app/upload_session/ws.py).
    from app.upload_session.ws import EVENTS_CAPPED_BYTES, EVENTS_COLLECTION

    await _ensure_capped_collection(db, EVENTS_COLLECTION, EVENTS_CAPPED_BYTES)
    await db.users.create_index("username", unique=True)
    # Phiếu đánh giá Mẫu 01 (app/citizen_survey): báo cáo lọc theo tài khoản + thời gian.
    await db.citizen_surveys.create_index([("form", 1), ("user_id", 1), ("created_at", 1)])
    await db.citizen_surveys.create_index([("form", 1), ("created_at", 1)])
    await db.refresh_tokens.create_index("token_hash")
    await db.refresh_tokens.create_index("user_id")
    # TTL: tự xoá refresh token hết hạn.
    await db.refresh_tokens.create_index("expires_at", expireAfterSeconds=0)
    await db.audit_logs.create_index([("user_id", 1), ("created_at", -1)])
    await db.audit_logs.create_index([("procedure", 1), ("created_at", -1)])
    await db.audit_logs.create_index([("experience", 1), ("created_at", -1)])
    await db.process_requests.create_index([("user_id", 1), ("created_at", -1)])
    await db.process_requests.create_index("request_id")
    await db.process_requests.create_index([("procedure", 1), ("created_at", -1)])
    await db.process_requests.create_index([("experience", 1), ("request_id", 1)])
    # Trace màn theo dõi /process.
    await db.traces.create_index([("created_at", -1)])
    await db.traces.create_index([("user_id", 1), ("created_at", -1)])
    await db.traces.create_index([("procedure", 1), ("created_at", -1)])
    await db.traces.create_index([("experience", 1), ("created_at", -1)])
    await db.traces.create_index([("experience", 1), ("user_id", 1), ("created_at", -1)])
    # Tra trace theo "mã hỗ trợ" (request_id) cán bộ copy từ extension khi báo lỗi.
    await db.traces.create_index("request_id")
    # Thống kê v2: dossier_ids là multikey; hash nằm trên từng attachment. Hai index này
    # phục vụ đối soát/tra cứu riêng, còn lọc dashboard dùng procedure + created_at ở trên.
    await db.traces.create_index("dossier_ids")
    # Khóa hồ sơ dùng chung 2 kênh (= dossiers._id) — tra mọi lượt điền/đính kèm của 1 hồ sơ.
    await db.traces.create_index("dossier_id")
    await db.traces.create_index("attachments.sha256")
    # Chi tiết công đoạn cho web Monitor (app/monitor): _id = "<request_id>:<kind>", text OCR
    # theo sha256 file. Nặng nên nén zstd; CHƯA đặt TTL — bật sau bằng _ensure_ttl theo created_at.
    await _ensure_compressed_collection(db, "trace_steps")
    await _ensure_compressed_collection(db, "ocr_texts")
    await db.trace_steps.create_index("request_id")
    await db.trace_steps.create_index([("created_at", -1)])
    # Lượt lỗi chỉ nằm ở trace_steps (không ghi vào traces để khỏi lệch cách đếm hồ sơ cũ).
    await db.trace_steps.create_index([("outcome", 1), ("created_at", -1)])
    await db.trace_steps.create_index([("steps_only", 1), ("created_at", -1)])
    await db.trace_steps.create_index("meta.dossier_id")
    await db.ocr_texts.create_index([("created_at", -1)])
    # Cache OCR (_id = hash nội dung, tra bằng index primary). TTL tự dọn text OCR cũ.
    await _ensure_ttl(db, "ocr_cache", "created_at",
                      archive_settings.cap_ttl(settings.ocr_cache_ttl_hours * 3600))
    # Mỗi channel có vòng đời khác nhau nên document tự mang expires_at; TTL index dùng 0.
    await _migrate_legacy_upload_ttl(db)
    archive_grace = 15 * 60
    await _ensure_ttl(db, "upload_sessions", "expires_at",
                      archive_grace if archive_settings.enabled else 0)
    # Hội thoại Handfree gia hạn theo mỗi lượt chat.
    await _ensure_ttl(db, "conversations", "updated_at",
                      archive_settings.archive_after_minutes * 60 + archive_grace
                      if archive_settings.enabled else 24 * 3600)
    # Nhật ký lượt + phiên đã kết thúc chờ gửi kho (chat/turn_log.py): archiver gửi rồi xoá; TTL chỉ là lưới khi
    # archiver ngừng. Không trượt theo lượt chat nên đặt đủ dài cho phiên dài nhất.
    await db.conversation_turns.create_index([("conv_id", 1), ("at", 1)])
    await _ensure_ttl(db, "conversation_turns", "at", 24 * 3600)
    await _ensure_ttl(db, "conversations_ended", "ended_at", 24 * 3600)
    await _ensure_ttl(db, "form_snapshots", "created_at",
                      archive_settings.archive_after_minutes * 60 + archive_grace)
    # Bản chụp trang chờ gửi lại kho (app/page_snapshots/): archiver gửi rồi xoá cả tệp; TTL chỉ là lưới, tệp sót thì
    # bước thư mục mồ côi của archiver dọn. Bộ đếm trần bản chụp mỗi phiên sống đủ dài hơn phiên dài nhất.
    await _ensure_ttl(db, "page_snapshots", "created_at",
                      archive_settings.archive_after_minutes * 60 + archive_grace)
    await _ensure_ttl(db, "page_snapshot_counts", "at", 24 * 3600)
    # Kết quả đọc ngầm đơn ở bước tài khoản Bắc Ninh (chat/pipeline_runner.run_bac_ninh_prefill): xoá khi dùng; bản bỏ
    # dở mang giá trị trường → dọn cùng hạn với form_snapshots.
    await _ensure_ttl(db, "bac_ninh_prefill", "at", archive_settings.archive_after_minutes * 60 + archive_grace)
    # Câu trả lời LLM để lượt khác cùng prompt dùng lại (compact_agent/runner.py) — runner chỉ đọc bản dưới 30 phút.
    await _ensure_ttl(db, "llm_reuse", "at", 30 * 60)
    # Khoá gộp lời gọi LLM prompt lớn đang chạy (services/llm/inflight.py): bản ghi tự xoá 30 s sau khi xong; TTL dọn
    # bản sót khi tiến trình chết giữa chừng.
    await _ensure_ttl(db, "llm_inflight", "at", 15 * 60)
    # Dấu "tệp đang OCR nền" (services/ocr_inflight.py): lượt nền xoá khi xong; TTL dọn dấu sót khi tiến trình chết.
    await _ensure_ttl(db, "ocr_inflight", "at", 15 * 60)
    # Dấu "lượt phân loại đang OCR" (services/ocr_inflight.py::classifying): xoá khi xong; TTL dọn dấu sót.
    await _ensure_ttl(db, "ocr_classifying", "at", 15 * 60)
    # Kết quả điền đợt 2 chờ extension lấy: mang giá trị trường của người dân nên chỉ giữ ngắn.
    await _ensure_ttl(db, "second_pass", "at", 30 * 60)
    # Hồ sơ handfree đang làm dở chờ khôi phục (chat/resume/store.py): bản ghi tự mang expires_at.
    await _ensure_ttl(db, "dossier_resume", "expires_at", 0)
    await db.dossier_resume.create_index([("user_id", 1), ("procedure_key", 1), ("last_activity_at", -1)])
    await db.dossier_resume.create_index("upload_session_id")
    await db.dossier_resume.create_index("steps.declaration.request_id")
    # Nhịp tim tác vụ nền handfree: tác vụ chết giữa chừng (BE khởi động lại) để lại bản ghi → tự dọn sau 1 ngày.
    await _ensure_ttl(db, "pipeline_heartbeats", "at", 24 * 3600)
    # Nhật ký đăng nhập / làm mới token (app/auth/audit.py) — tra "vì sao bị đá ra", giữ 30 ngày.
    await _ensure_ttl(db, "auth_events", "at", 30 * 24 * 3600)
    await db.auth_events.create_index([("user_id", 1), ("at", -1)])
    # Vòng đời hồ sơ Handfree (_id = conversation_id) — KHÔNG TTL: conversations tự xoá sau
    # 24h, mốc bắt đầu/nộp phải sống lâu hơn thế thì báo cáo mới dùng được.
    await db.dossiers.create_index([("user_id", 1), ("started_at", -1)])
    await db.dossiers.create_index([("procedure", 1), ("started_at", -1)])
    # Lọc nhanh "hồ sơ đã nộp" (submit_clicked_at tồn tại) theo thời gian.
    await db.dossiers.create_index([("submit_clicked_at", -1)])
    # Cách đếm hồ sơ từ 15/9/2026 (app/stats/cutover.py) quét theo đúng ba khóa này: nguồn
    # kênh, tập đơn vị trong phạm vi tài khoản, rồi mốc nộp.
    await db.dossiers.create_index([("experience", 1), ("user_id", 1), ("submit_clicked_at", -1)])
    # Nhật ký phiên tải ảnh QR (_id = sid) — KHÔNG TTL. `upload_sessions` tự xoá sau 30 phút
    # (Auto Fill) / 24h (Handfree); nhật ký phải sống lâu hơn thì mới điều tra được ca
    # "điện thoại báo đã gửi mà máy tính không thấy".
    await db.upload_session_logs.create_index([("user_id", 1), ("created_at", -1)])
    await db.upload_session_logs.create_index([("experience", 1), ("created_at", -1)])
    # Lọc nhanh phiên có gửi lên mà máy tính chưa lấy hết.
    await db.upload_session_logs.create_index([("delivered", 1), ("received", 1)])
    # Bằng chứng chấp thuận PDPL — KHÔNG TTL (phải giữ lâu dài để đối soát).
    pending = {"archive_pending": True}
    for coll in ("traces", "trace_steps", "process_requests"):
        await db[coll].create_index([("created_at", 1)], partialFilterExpression=pending,
                                    name="archive_pending_created_at")
    for coll in ("dossiers", "upload_session_logs"):
        await db[coll].create_index([("updated_at", 1)], partialFilterExpression=pending,
                                    name="archive_pending_updated_at")
    await db.trace_steps.create_index("ocr.sha256")
    await db.consent_logs.create_index("log_id")
    await db.consent_logs.create_index([("user_id", 1), ("created_at", -1)])
    await db.consent_logs.create_index([("experience", 1), ("created_at", -1)])
    # Báo lỗi trên web thống kê: mỗi vai trò lọc theo một khóa (người gửi / đơn vị / tỉnh / trạng thái).
    await db.bug_reports.create_index("code", unique=True)
    await db.bug_reports.create_index([("user_id", 1), ("created_at", -1)])
    await db.bug_reports.create_index([("unit_id", 1), ("created_at", -1)])
    await db.bug_reports.create_index([("province", 1), ("created_at", -1)])
    await db.bug_reports.create_index([("status", 1), ("created_at", -1)])
    # Báo cáo hằng ngày: mỗi tài khoản đơn vị 1 báo cáo/ngày; tỉnh lọc theo đơn vị, admin theo tỉnh.
    await db.daily_reports.create_index([("user_id", 1), ("date", 1)], unique=True)
    await db.daily_reports.create_index([("unit_id", 1), ("date", -1)])
    await db.daily_reports.create_index([("province", 1), ("date", -1)])
    await db.daily_reports.create_index([("date", -1)])
    await db.work_minutes.create_index([("unit_id", 1), ("period_to", -1)])
    # API key đối tác: tra theo sha256 của key.
    await db.api_keys.create_index("key_hash", unique=True)
