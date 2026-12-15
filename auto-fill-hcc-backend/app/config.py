from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: str = "production"
    # Tag phát hành gắn vào image lúc build (Dockerfile ARG APP_VERSION); /healthz trả về để biết
    # prod đang chạy bản nào và để script deploy xác nhận đã lên đúng bản. Build tay → "dev".
    app_version: str = "dev"
    host: str = "0.0.0.0"
    port: int = 8000

    # MongoDB — cấu hình theo thành phần; docker override MONGO_HOST=host.docker.internal.
    mongo_host: str = "localhost"
    mongo_port: int = 27017
    mongo_username: str = ""
    mongo_password: str = ""
    mongo_auth_source: str = "admin"
    mongo_db: str = "autofill_hcc"
    # Nếu set MONGO_URI thì dùng thẳng (bỏ qua các thành phần ở trên).
    mongo_uri: str = ""

    @property
    def mongo_dsn(self) -> str:
        if self.mongo_uri:
            return self.mongo_uri
        if self.mongo_username:
            from urllib.parse import quote_plus

            cred = f"{quote_plus(self.mongo_username)}:{quote_plus(self.mongo_password)}@"
            return (f"mongodb://{cred}{self.mongo_host}:{self.mongo_port}/"
                    f"?authSource={self.mongo_auth_source}")
        return f"mongodb://{self.mongo_host}:{self.mongo_port}"

    # JWT
    jwt_access_secret: str = "change_me"
    jwt_refresh_secret: str = "change_me_too"
    jwt_alg: str = "HS256"
    jwt_access_ttl: int = 3600
    jwt_refresh_ttl: int = 2592000

    # OCR Tiếng Nói vintern-v12 — provider chính; batch nhiều file, tự tách PDF + xoay ảnh.
    ocr_tiengnoi_base_url: str = "https://troly-hcc.tiengnoi.vn"
    ocr_tiengnoi_api_key: str = ""
    ocr_tiengnoi_timeout_ms: int = 120000
    fallback_ocr_tiengnoi_base_url: str = ""
    fallback_ocr_tiengnoi_api_key: str = ""
    # LB ngoài chia sẵn giữa các máy OCR (cùng khoá OCR_TIENGNOI_API_KEY): gọi trước, lỗi mới tới máy chính / phụ.
    ocr_tiengnoi_lb_base_url: str = ""
    ocr_tiengnoi_max_tokens: int = 1500  # classify không cần dày → giảm cho nhanh
    ocr_tiengnoi_fill_max_tokens: int = 4096  # FILL cần text ĐẦY ĐỦ (nhiều trang) → cao hơn classify
    # Bước phân loại đính kèm vẫn dùng Tiếng Nói nhưng cắt ít trang/token để phản hồi nhanh.
    attach_classify_max_pages: int = 2     # OCR tối đa N trang đầu (loại/tên luôn ở trang 1-2)
    attach_classify_char_limit: int = 800  # cắt OCR text đưa vào LLM (tiêu đề/tên ở đầu)
    attach_classify_max_tokens: int = 300  # output classify nhỏ ({"d":[{t,n}]})

    # Cache OCR text theo HASH nội dung file (namespace v2-tiengnoi).
    # Bù cho việc OCR LẠI cùng file ở bước đính kèm sau khi đã OCR lúc fill: đọc 1 query $in cho
    # cả lô, ghi bulk chạy nền. Best-effort — lỗi cache KHÔNG được làm hỏng OCR.
    ocr_cache_enabled: bool = True
    ocr_cache_ttl_hours: int = 12  # TTL tự dọn; hết hạn thì lần sau OCR lại rồi cache lại

    # Ghi thời gian + output từng công đoạn cho web Monitor (app/monitor). "off" = kill-switch tắt
    # hẳn bộ ghi; "summary" = chỉ thời gian (không lưu text OCR/LLM); "full" = đủ.
    trace_detail: Literal["off", "summary", "full"] = "full"
    trace_output_max_chars: int = 20000      # trần mỗi output (text LLM thô, JSON parse…)
    trace_ocr_text_max_chars: int = 200000   # trần text OCR một file trong ocr_texts
    trace_doc_max_bytes: int = 512 * 1024    # trần một document trace_steps
    trace_persist_concurrency: int = 4       # số lượt ghi nền chạy đồng thời
    trace_persist_max_pending: int = 200     # vượt → bỏ phần chi tiết, không xếp hàng chờ

    # LLM (primary — vLLM/Qwen, OpenAI-compatible)
    llm_base_url: str = "https://spark-abf9.tail0f2e98.ts.net:8443"
    llm_model: str = "Qwen/Qwen3.6-35B-A3B"
    llm_timeout_ms: int = 60000
    llm_temperature: float = 0.1
    llm_max_tokens: int = 1800
    # Token Bearer cho cổng vLLM (LB, LLM chính, LLM dự phòng, OCR Qwen); trống → gọi không kèm token như cũ.
    llm_api_key: str = ""
    # LB ngoài chia sẵn giữa các máy LLM: có thì gọi LB trước, LB lỗi mới tới máy chính / phụ (BE tự chia hai máy
    # này, app/services/endpoint_pool.py). Trống → chỉ máy chính / phụ như cũ.
    llm_lb_base_url: str = ""
    # Máy riêng cho OCR Qwen (app/services/ocr_qwen.py) để không tranh lượt với LLM trích xuất; trống → dùng LLM_*.
    ocr_qwen_base_url: str = ""
    ocr_qwen_model: str = ""

    # LLM DỰ PHÒNG cấp 1 — mirror vLLM cùng contract (OpenAI-compatible), thử TRƯỚC khi rơi
    fallback_llm_base_url: str = ""
    fallback_llm_model: str = ""

    # OPENAI_API_KEY = tắt tầng OpenAI.
    openai_api_key: str = ""
    openai_model: str = "gpt-5.4-mini"

    # Bật reasoning (enable_thinking) cho agent map. Mặc định tắt cho nhanh.
    agent_reasoning: bool = False

    # Log chi tiết LLM (lỗi primary, output) để debug. Mặc định tắt.
    llm_debug: bool = False

    # Upload limits
    max_file_size_mb: int = 80
    max_total_payload_mb: int = 100
    # Capability riêng cho URL QR; để trống chỉ dùng JWT refresh secret làm fallback
    # tương thích deployment cũ. Production nên cấu hình secret riêng.
    upload_capability_secret: str = ""
    # Khoá Fernet cho bản mã hoá HAI CHIỀU của mật khẩu tài khoản (để admin xem/xuất lại).
    # Đăng nhập vẫn chỉ so bcrypt. Để trống = không lưu bản mã hoá. Mất khoá = không đọc lại
    # được mật khẩu đã lưu, nhưng đăng nhập không ảnh hưởng.
    password_vault_key: str = ""

    # Storage — nơi lưu file/ảnh của mỗi request.
    storage_dir: str = "data/uploads"

    # Phiên tải ảnh qua QR: URL công khai điện thoại quét (domain BE) + TTL tự dọn phiên.
    mobile_base_url: str = "https://trolyhoso-hcc-admin.vnekyc.vn"
    upload_session_ttl_minutes: int = 30
    upload_session_ttl_hours: int = 24
    review_capability_ttl_seconds: int = 3600

    # Scan tài liệu HOSTED của scanic (Trường) — bộ quét CHÍNH trên trang mobile autofill; scanner
    # local là fallback tự động. Để TRỐNG base = tắt hosted, dùng local (đặt qua env SCANIC_BASE_URL).
    # scanic_enabled=false = kill-switch ép local kể cả khi base đã set (khỏi build lại FE/extension).
    scanic_base_url: str = ""
    # Gốc scanic dự phòng: gốc chính không nạp được widget / mở widget lỗi → thử gốc này trước khi
    # rơi về scanner local. Chỉ có tác dụng khi scanic_base_url đã set.
    scanic_base_url_fallback: str = ""
    scanic_enabled: bool = True

    # Điền đợt 2 (app/second_pass): sau lượt điền đầu, lớp soát chạy nền rồi extension lấy các ô cần ghi lại. Chỉ
    # chạy cho extension khai biết áp bản vá và thủ tục có lớp soát. second_pass_usernames: danh sách username thí
    # điểm cách nhau dấu phẩy, trống = mọi tài khoản. Quá second_pass_max_running lượt đang soát trên một worker
    # thì lượt mới bỏ đợt 2 (không xếp hàng) để không dồn tải lên máy chủ LLM.
    second_pass_enabled: bool = False
    second_pass_usernames: str = ""
    second_pass_timeout_seconds: int = 20
    second_pass_max_running: int = 3

    # Bật dần channel Handfree sau khi staging đã qua test; Auto Fill không phụ thuộc cờ này.
    handfree_enabled: bool = False
    # Sidebar handfree không thao tác quá chừng này phút thì tự kết thúc phiên, về màn bắt đầu. Gửi qua /voice/config
    # để đổi không phải phát hành extension; extension cũ trên chợ không đọc, vẫn 20 phút viết cứng.
    handfree_idle_timeout_minutes: int = 40
    # Bản chụp trang cổng ở các mốc hồ sơ (app/page_snapshots/): extension chỉ chụp khi /voice/config báo bật, nên tắt
    # cờ là dừng ngay không cần phát hành. Chỉ có tác dụng khi có kho (VAULT_URL). Trần số bản chụp mỗi phiên.
    # Mặc định BẬT (14/12/2026, người dùng yêu cầu): luôn ghi HTML từng bước cho Agent tự sửa đọc theo req, thay khối
    # "Theo dõi ca sửa lỗi" trong Cài đặt extension. Tắt: HANDFREE_PAGE_SNAPSHOT_ENABLED=false.
    handfree_page_snapshot_enabled: bool = True
    handfree_page_snapshot_max: int = 200

    # Hệ thống support tự động (KH 12/2026): báo lỗi của xã được tự phân loại + gợi ý câu trả lời (app/bug_reports/triage.py).
    # Tắt: BUG_TRIAGE_ENABLED=false. Độ tin tối thiểu để người gửi thấy câu trả lời tự động (dưới mức này: chờ người xem).
    bug_triage_enabled: bool = True
    bug_triage_min_confidence: float = 0.75
    # Đường dẫn ra trang Review lỗi (web Quản lý nội bộ, xem bản chụp trang cổng của hồ sơ) và web Agent tự sửa, để
    # admin bấm từ chi tiết báo lỗi. Để trống thì không hiện nút. Đặt trong .env, không ghi địa chỉ máy vào code.
    bug_review_viewer_url: str = ""
    bug_agent_web_url: str = ""

    # Rate-limit endpoint chat handfree — theo TÀI KHOẢN (endpoint đã đăng nhập), KHÔNG theo IP để
    # tránh proxy gộp mọi người dùng về 1 IP rồi chặn tập thể. 0 = TẮT hẳn (cao điểm/demo có thể set 0).
    chat_rate_max: int = 120        # số request tối đa / cửa sổ / tài khoản
    chat_rate_window: float = 60.0  # độ dài cửa sổ (giây)

    # Voice chỉ thuộc channel Handfree. Để trống URI/token tương ứng = tắt tính năng trên
    # /api/v1/voice/config; extension Auto Fill không dùng các cấu hình này.
    asr_grpc_uri: str = ""
    asr_grpc_token: str = ""
    asr_rate: int = 16000
    asr_silence_timeout: int = 10
    asr_speech_timeout: float = 1.8
    asr_speech_max: int = 30
    tts_ws_url: str = ""
    tts_api_key: str = ""
    # Giọng MẶC ĐỊNH cho máy quầy chưa chọn gì. Danh mục giọng nằm ở
    # app/channels/handfree/voice/catalog.py, không rải thêm biến env cho từng giọng.
    tts_voice: str = "phuongnhi-north"          # nữ, tiếng Việt
    tts_voice_vi_male: str = ""                 # nam, tiếng Việt — CHƯA có id; trống = không hiện
    tts_resample_rate: int = 16000
    tts_tempo: float = 0.95
    # Số KÝ TỰ máy đọc gom lại trước khi sinh audio, cho từng khúc (giá trị cuối lặp lại cho
    # các khúc sau). Mỗi khúc là một lần tổng hợp riêng nên biên khúc nghe thành một nhịp nghỉ,
    # và biên rơi vào đâu là theo phép ĐẾM KÝ TỰ, không theo cụm từ.
    # Trước đây chốt cứng "20": cứ 20 ký tự một nhịp nghỉ — quầy Kiến Hưng nghe "Giấy tờ cần
    # chứng thực bản / (nghỉ) / sao không giới hạn số lượng".
    # Chọn 250: đo 133 câu trong script_vi thấy trung vị 109 ký tự, p90 175 → 98% câu gọn trong
    # MỘT khúc, tức không còn nhịp nghỉ nào giữa câu.
    # Khúc đầu to KHÔNG làm chậm vì chờ gom chữ: services/tts.js gửi cả câu trong một frame rồi
    # đóng lượt, chữ có đủ ngay. Cái phải đánh đổi là máy tổng hợp trọn câu trước khi phát tiếng
    # đầu — thấy chậm mở miệng thì hạ khúc đầu bằng env, đổi lại sẽ có nhịp nghỉ giữa câu.
    tts_chunk_length_schedule: str = "250,290"
    asr_grpc_uri_hmong: str = ""
    tts_ws_url_hmong: str = ""
    tts_voice_hmong: str = "vuado"              # Anh Dơ (giọng nữ tiếng Mông là "xi" — Cô Xi)

    # CORS
    allowed_extension_ids: str = ""
    # Origin của FE trace (web). Mặc định cho dev Vite. Phân tách bằng dấu phẩy.
    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def tts_chunk_lengths(self) -> list[int]:
        """Lịch gom ký tự gửi máy đọc. Giá trị rác/rỗng → rơi về mặc định an toàn, không để
        cấu hình sai làm lượt đọc câm."""
        values = []
        for part in str(self.tts_chunk_length_schedule or "").split(","):
            part = part.strip()
            if part.isdigit() and int(part) > 0:
                values.append(int(part))
        return values or [250, 290]

    @property
    def allowed_origins(self) -> list[str]:
        ids = [i.strip() for i in self.allowed_extension_ids.split(",") if i.strip()]
        return [f"chrome-extension://{i}" for i in ids]

    @property
    def frontend_origin_list(self) -> list[str]:
        return [o.strip() for o in self.frontend_origins.split(",") if o.strip()]

    @property
    def allow_all_extensions(self) -> bool:
        # Không cấu hình id nào → cho phép mọi extension (chỉ nên dùng ở dev).
        return not self.allowed_origins


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
