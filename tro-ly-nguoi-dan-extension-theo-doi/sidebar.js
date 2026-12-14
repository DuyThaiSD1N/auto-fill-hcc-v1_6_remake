// sidebar.js — UI chat "Trợ lý nhân dân" (Bước 3: hội thoại server-driven thật).
// Vòng lặp: ask(message, source) → BE trả {display_md, tts_text, chips, cards, actions, progress}
// → render + THI HÀNH actions. FE không quyết flow — chips[0] luôn là bước tốt nhất do BE chọn.
(() => {
  "use strict";

  // ── Ngữ cảnh nhúng: content.js nạp sidebar.html?embedded=1&tabId=<id> ──
  const params = new URLSearchParams(location.search);
  const TAB_ID = params.get("tabId") || "";
  // embedded=0 → đang chạy trong KHUNG BÊN của trình duyệt, không có iframe cha.
  // Ba nút thu gọn/đóng gửi lệnh lên window.parent nên vô nghĩa ở đó (xem panelMode).
  const EMBEDDED = params.get("embedded") !== "0";
  const START_FRESH_ON_DVC_HOME = params.get("fresh") === "dvc-home";
  const DVC_HOME_URL = "https://dichvucong.gov.vn/";
  // Kiosk tự phục vụ: app kiosk (WebView) không cài được extension, agent chèn nguyên văn extension qua proxy cục bộ kèm
  // lớp giả chrome.* mang runtime.id cố định "tlnd-kiosk" (scan-bridge kioskproxy/web/runtime.js). Theo cách code ĐANG
  // chạy chứ không theo chế độ cán bộ chọn trên agent: máy để chế độ kiosk mà Chrome có extension thật thì proxy không
  // chèn, extension thật chạy → vẫn là máy cán bộ.
  const KIOSK = (() => { try { return chrome.runtime.id === "tlnd-kiosk"; } catch (_) { return false; } })();

  const $messages = document.getElementById("messages");
  // Nhãn phiên bản đọc từ manifest (bản cũ ghi cứng "v1.2 · 01/09/2026").
  try {
    const v = chrome.runtime.getManifest().version;
    const $rm = document.getElementById("release-meta");
    if ($rm && v) {
      const ngay = $rm.dataset.ngay || ""; // dd/mm/yyyy, ghi tay trong sidebar.html
      const [d, m, y] = ngay.split("/");
      $rm.textContent = ngay ? `v${v} · ${ngay}` : `v${v}`;
      $rm.setAttribute("aria-label", ngay
        ? `Phiên bản ${v}, phát hành ngày ${Number(d)} tháng ${Number(m)} năm ${y}`
        : `Phiên bản ${v}`);
      // Cùng nhãn ở các chỗ Figma đặt sẵn: chân màn đăng nhập và dưới tiêu đề Cài đặt.
      const $lv = document.getElementById("login-ver");
      if ($lv) $lv.textContent = $rm.textContent;
      const $sv = document.getElementById("settings-ver");
      if ($sv) $sv.textContent = `Phiên bản: ${$rm.textContent}`;
      const $av = document.getElementById("acc-ver"); // chân popover tài khoản (Figma)
      if ($av) $av.textContent = `Phiên bản: ${$rm.textContent}`;
    }
  } catch (_) { /* context mất — để trống còn hơn ghi sai */ }
  const $status = document.getElementById("status");
  const $form = document.getElementById("chat-form");
  const $input = document.getElementById("chat-input");
  // Ô nhập nhiều dòng cao theo nội dung (tối đa ~5 dòng rồi cuộn trong ô). Gọi lại sau mỗi lần code tự ghi chữ vào ô
  // (giọng nói đang nghe, gửi xong xoá) — gán .value không bắn sự kiện input.
  function vuaOnhap() {
    if (!$input) return;
    // Đo ở bố cục một hàng: chữ đã tràn sang dòng 2 thì chuyển sang hai hàng (chữ cả ngang, nút ảnh/mic xuống dưới).
    // Luôn quyết định theo bố cục một hàng để không bật/tắt qua lại khi chiều ngang ô chữ đổi.
    const $box = $input.closest(".inp-box");
    $box?.classList.remove("nhieu-dong");
    $input.style.height = "auto";
    if ($box && $input.value && $input.scrollHeight > 40) {
      $box.classList.add("nhieu-dong");
      $input.style.height = "auto";
    }
    // Tối đa 3 dòng (3×22 + đệm 16), dài hơn thì cuộn trong ô.
    $input.style.height = `${Math.min($input.scrollHeight, 82)}px`;
    $input.style.overflowY = $input.scrollHeight > 82 ? "auto" : "hidden";
  }
  const $subtitle = document.querySelector(".bot-h .s");
  const $startScreen = document.getElementById("start-screen");
  const $startBtn = document.getElementById("start-btn");

  const api = new window.TlndApiClient();
  // Bản chụp trang cổng ở các mốc hồ sơ (lib/pageSnapshot.js); getter đọc trễ vì voiceCfg/lastState khai báo phía dưới.
  const pageSnapshot = window.tlndCreatePageSnapshot({
    api,
    sendToContent,
    getState: () => lastState,
    getConfig: () => voiceCfg,
    extVersion: (() => { try { return chrome.runtime.getManifest().version; } catch (_) { return ""; } })(),
    kiosk: KIOSK,
    screen: pageSnapshotScreen(),
    // Bản clone theo dõi ca sửa: theo-doi/theo-doi.js.
    watch: window.tlndTheoDoi || null,
  });
  if (window.tlndTheoDoi) {
    let watchWasOn = window.tlndTheoDoi.active();
    window.tlndTheoDoi.onChange((v) => {
      // Vừa bật theo dõi: chụp ngay trang đang mở làm bước đầu.
      if (v.active && !watchWasOn) pageSnapshot.capture("step");
      watchWasOn = v.active;
    });
    document.addEventListener("DOMContentLoaded", () => window.tlndTheoDoi.bindSettings());
    if (document.readyState !== "loading") window.tlndTheoDoi.bindSettings();
  }
  // Ảnh màn hình tab cổng cho bản chụp: chỉ đọc tab của sidebar này (TAB_ID) và chụp tab đang hiện của cửa sổ đó — lib
  // tự kiểm tab cổng có đang hiện không. Kiosk (lớp giả chrome.*) hoặc trình duyệt thiếu API thì không chụp ảnh.
  // Chụp cần quyền activeTab của tab (cán bộ bấm biểu tượng extension) — thiếu thì Chrome báo lỗi, lib bỏ ảnh.
  function pageSnapshotScreen() {
    try {
      if (KIOSK || !Number(TAB_ID) || typeof chrome.tabs?.captureVisibleTab !== "function"
        || typeof chrome.tabs?.get !== "function") return null;
    } catch (_) { return null; }
    return {
      getTab: () => new Promise((resolve) => {
        try {
          chrome.tabs.get(Number(TAB_ID), (tab) => {
            void chrome.runtime.lastError;
            // Sidebar nhúng trong tab cổng bị ẩn = tab nằm nền hoặc cửa sổ thu nhỏ → không chụp.
            resolve(tab ? { ...tab, hidden: document.visibilityState === "hidden" } : null);
          });
        } catch (_) { resolve(null); }
      }),
      capture: (windowId, quality) => new Promise((resolve) => {
        try {
          chrome.tabs.captureVisibleTab(windowId, { format: "jpeg", quality }, (dataUrl) => {
            void chrome.runtime.lastError;
            resolve(typeof dataUrl === "string" ? dataUrl : null);
          });
        } catch (_) { resolve(null); }
      }),
    };
  }
  // Upload session chứa giấy tờ công dân nên mọi request từ extension phải mang Bearer.
  // Trang mobile dùng capability riêng nhúng trong QR, không đi qua helper này.
  const uploadSessionFetch = (url, init) => window.tlndAuth.authFetch(url, init);

  // Nhật ký phía sidebar: những gì BE không thấy qua /chat (lỗi mạng, lỗi giọng nói, cảnh báo hiện trên thanh
  // trạng thái, tải lại sidebar, lỗi JS) — gom theo phiên, gửi mỗi 10 giây và ngay trước khi kết thúc phiên.
  // Best-effort: gửi lỗi thì bỏ, không thử lại, không chặn luồng.
  const CLIENT_LOG_BATCH = 100;
  const CLIENT_LOG_DELAY_MS = 10000;
  let clientLogQueue = [];
  let clientLogTimer = null;
  let clientLogLast = { key: "", at: 0 };
  function clientLog(type, detail) {
    const conv = api.conversationId;
    if (!conv) return;
    // Vòng thử lại đặt cùng một cảnh báo liên tục → chỉ ghi một lần trong 5 giây.
    const key = `${type}|${typeof detail === "string" ? detail : JSON.stringify(detail ?? "")}`.slice(0, 500);
    if (key === clientLogLast.key && Date.now() - clientLogLast.at < 5000) return;
    clientLogLast = { key, at: Date.now() };
    clientLogQueue.push({ conv, event: { t: Date.now(), type, ...(detail === undefined ? {} : { detail }) } });
    if (clientLogQueue.length > 3 * CLIENT_LOG_BATCH) clientLogQueue = clientLogQueue.slice(-3 * CLIENT_LOG_BATCH);
    if (!clientLogTimer) clientLogTimer = setTimeout(() => { void flushClientLog(); }, CLIENT_LOG_DELAY_MS);
  }
  async function flushClientLog() {
    if (clientLogTimer) { clearTimeout(clientLogTimer); clientLogTimer = null; }
    const pending = clientLogQueue;
    clientLogQueue = [];
    const byConv = new Map();
    pending.forEach(({ conv, event }) => byConv.set(conv, [...(byConv.get(conv) || []), event]));
    for (const [conv, events] of byConv) {
      for (let i = 0; i < events.length; i += CLIENT_LOG_BATCH) {
        try { await api.sendClientLog(conv, events.slice(i, i + CLIENT_LOG_BATCH)); } catch (_) { /* best-effort */ }
      }
    }
  }
  window.addEventListener("error", (e) => {
    clientLog("js_error", { message: String(e?.message || "").slice(0, 300), at: `${e?.filename || ""}:${e?.lineno || ""}` });
  });
  window.addEventListener("unhandledrejection", (e) => {
    clientLog("js_error", { message: String(e?.reason?.message || e?.reason || "").slice(0, 300), kind: "promise" });
  });
  const UPLOAD_TIMEOUT_MS = 5 * 60 * 1000;
  const JOURNEY_KEY = "tlnd_journey"; // { [tabId]: {conversation_id, ts} } — sống qua đổi origin
  const COMPLETION_LOGOUT_KEY_PREFIX = "tlnd_completion_logout:";
  const COMPLETION_LOGOUT_STORAGE_KEY = TAB_ID ? `${COMPLETION_LOGOUT_KEY_PREFIX}${TAB_ID}` : "";
  const ACTIVE_SPLIT_KEY = "tlnd_active_split_by_tab";
  const SPLIT_STAGE_KEY = "tro_ly_split_attach_queue_stage";
  // phiên tự kết thúc giữa chừng là mất cả hồ sơ đang làm dở.
  // Mốc tự kết thúc phiên khi không thao tác: BE gửi idleTimeoutMinutes qua /voice/config để đổi không phải phát hành
  // extension; chưa nhận được (chưa đăng nhập, BE cũ) thì dùng mặc định này.
  let IDLE_TIMEOUT_MS = 40 * 60 * 1000;
  const IDLE_WARNING_MS = 30 * 1000;
  const IDLE_WARNING_TEXT = "⏳ Phiên sẽ tự kết thúc sau 30 giây nếu công dân không thao tác.";
  const ATTACH_SPLIT_DOCUMENTS_KEY = "tlnd_attach_split_documents";
  let attachSplitDocuments = false;
  // Cách đính kèm chứng thực (merge = 1 hồ sơ, split = mỗi tài liệu 1 hồ sơ) — chọn sẵn ở
  // màn Cài đặt thay cho câu hỏi giữa luồng; BE cũ không đọc key này thì vẫn hỏi chip như cũ.
  const ATTACH_MODE_KEY = "tlnd_attach_mode";
  let attachMode = "merge";
  // Ưu tiên Scan tại quầy: bật → bước tải giấy tự vào Scan (bỏ hỏi QR/Scan). Mặc định tắt.
  const PREFER_SCAN_KEY = "tlnd_prefer_scan";
  let preferScan = false;
  // Cài đặt THEO TÀI KHOẢN lưu ở BE; bản sao ở storage cho content/attach-core.js đọc lúc đính kèm
  // (khoá phải trùng chữ với ACCOUNT_SETTINGS_KEY bên đó). Thiếu bản sao = đổi tên (hành vi cũ).
  const ACCOUNT_SETTINGS_KEY = "tlnd_account_settings";
  let renameAttachmentFiles = true;
  // "Lấy người nộp theo tờ khai" — chỉ BE dùng (đọc từ tài khoản khi chạy pipeline), extension chỉ bật/tắt.
  let submitterFromDeclaration = false;
  // "Dùng lại giấy tờ trong Ví cá nhân" (chứng thực bản sao) — BE đọc từ tài khoản lúc tới bước Thành phần hồ sơ.
  let reuseWalletDocuments = false;
  // "Phiếu đánh giá Mẫu 01" sau khi nộp — chỉ tài khoản Ninh Bình (BE báo citizenSurveyMau01Available).
  let citizenSurveyMau01 = false;
  let citizenSurveyMau01Available = false;
  // "Đánh giá hồ sơ trên dịch vụ công" — chỉ tài khoản Bắc Ninh (BE báo dvcRatingAssistAvailable).
  let dvcRatingAssist = false;
  let dvcRatingAssistAvailable = false;
  let accountSettingsLoaded = false;
  // Cỡ chữ theo tài khoản: phóng CẢ khung bằng zoom (bố cục tự co theo bề rộng còn lại, như phóng to trang).
  // 0.9–1.3 (BE chặn cùng khoảng): nhỏ hơn thì chữ phụ 10.5px còn dưới 10px; lớn hơn thì khung 400px chỉ còn
  // chưa tới 310px — các khối rộng ~310px (nút màn bắt đầu, thẻ QR) bị vỡ.
  const FONT_SCALE_MIN = 0.9;
  const FONT_SCALE_MAX = 1.3;
  let fontScale = 1;
  let fontScalePending = null; // cỡ vừa thả tay, đang lưu — thanh trượt giữ nguyên chỗ, không nhảy về cỡ cũ
  const clampFontScale = (value) => {
    const n = Number(value);
    if (!Number.isFinite(n)) return 1;
    return Math.round(Math.min(FONT_SCALE_MAX, Math.max(FONT_SCALE_MIN, n)) * 20) / 20;
  };
  // Khung bên của Chrome cho người dùng kéo hẹp tới mức tối thiểu của trình duyệt (~320px) và extension không đặt được
  // bề rộng tối thiểu → hẹp hơn 400px thì thu nhỏ đều cả khung theo tỉ lệ (bố cục giữ nguyên như ở 400px) thay vì để
  // các khối vỡ dòng. Khung đẩy trang luôn rộng 400px nên tỉ lệ = 1.
  const KHUNG_CHUAN_PX = 400;
  const tiLeVuaBeRong = () => Math.min(1, (window.innerWidth || KHUNG_CHUAN_PX) / KHUNG_CHUAN_PX);
  // Khung phải cao đúng cửa sổ khi phóng: px trong vùng zoom bị nhân theo tỉ lệ nên chia lại; vh thì tuỳ bản Chrome có
  // nhân hay không nên không dùng. Cỡ 100% giữ 100dvh như cũ.
  function fitAppHeight() {
    const root = document.documentElement;
    const zoom = fontScale * tiLeVuaBeRong();
    root.style.setProperty("--ui-scale", String(zoom));
    if (zoom === 1) root.style.removeProperty("--app-h");
    else root.style.setProperty("--app-h", `${window.innerHeight / zoom}px`);
  }
  function applyFontScale(value) {
    fontScale = clampFontScale(value);
    // Cỡ lớn: vài hàng nút ngang được phép xuống dòng (sidebar.css, html[data-ui-scale="lg"]).
    document.documentElement.dataset.uiScale = fontScale >= 1.15 ? "lg" : "";
    fitAppHeight();
  }
  window.addEventListener("resize", fitAppHeight);
  fitAppHeight(); // mở khung bên đang hẹp sẵn → thu nhỏ ngay, không chờ lần kéo đầu tiên
  // Áp ngay bản sao lần trước để khung không nháy cỡ 100% rồi mới phóng khi BE trả cài đặt.
  chrome.storage.local.get([ACCOUNT_SETTINGS_KEY], (res) => {
    if (!chrome.runtime.lastError && res?.[ACCOUNT_SETTINGS_KEY]?.fontScale != null) {
      applyFontScale(res[ACCOUNT_SETTINGS_KEY].fontScale);
    }
  });
  // Reply đang render có phải LIVE (không phải khôi phục phiên noTts) — để renderDocOptions chỉ
  // TỰ chọn Scan khi là lượt thật, khôi phục phiên thì không tự bấm lại.
  let renderingLiveReply = true;
  const CLIENT_CAPABILITIES = Object.freeze({
    // Đang chạy trên kiosk (xem KIOSK): BE chỉ chào, không đưa danh sách / tìm thủ tục — thủ tục chọn trên app kiosk.
    kioskRuntime: KIOSK,
    attachmentEngineVersion: 2,
    supportsSourceSegments: true,
    supportsAttachmentContext: true,
    supportsPageBoundDocsComplete: true,
    supportsAttachActionLease: true,
    // Scan tại quầy tự chốt sau đợt chọn tệp — BE chỉ bật pick_files.auto_run (+ câu "em tự
    // xử lý luôn") khi client khai cờ này; extension cũ không khai → BE giữ luồng bấm tay.
    supportsScanAutoRun: true,
    // Biết tải lại trang cổng theo lệnh reload_page (VNeID lỗi không hiện mã QR).
    supportsPageReload: true,
    // Hiểu card "rating" (đánh giá trải nghiệm trước đăng xuất). BE chỉ chèn bước đánh giá khi
    // client khai cờ này; extension cũ không khai → BE ra thẳng 2 nút đăng xuất như trước.
    supportsRating: true,
    // Dựng được card phiếu đánh giá Mẫu 01 (tài khoản Ninh Bình bật cài đặt). Thiếu cờ → BE gửi phiếu nhanh 5 mức.
    supportsSurveyMau01: true,
    // Quét / bấm đánh giá hồ sơ trên trang "Dịch vụ công của tôi" của Cổng DVC quốc gia (content/dvc-rating.js). Thiếu cờ
    // → BE không đưa nút "Đánh giá hồ sơ trên dịch vụ công".
    supportsDvcRating: true,
    // Cú bấm nộp mang mã tab + báo tab tách bị đóng: BE đếm đủ hồ sơ tách rồi mới mời đánh giá.
    // Thiếu cờ → BE mời ngay khi tab gốc nộp xong như cũ.
    supportsSplitSubmitTabs: true,
    // Đa tab cho thủ tục ngoài danh sách chép cứng khi lệnh attach_plan mang splitTabs (cờ registry BE).
    supportsRegistrySplitTabs: true,
    // Hiểu nút chuyển bước / gửi hồ sơ do BE điều phối (guided_click_next, guided_submit) và
    // biết đọc giá trị ô chủ hồ sơ trước khi chuyển bước. BE chỉ bật luồng dẫn từng bước cho
    // client khai cờ này; bản trên chợ không khai → giữ nguyên câu "công dân tự bấm nút trang".
    supportsGuidedSteps: true,
    // Biết quét giấy tờ NGAY ở bước chủ hồ sơ để tự điền (và phân biệt được bảng đính kèm
    // văn bản ủy quyền với bảng thành phần hồ sơ). BE chỉ bật luồng quét sớm cho client khai
    // cờ này; bản trên chợ không khai → giữ nguyên thứ tự bước cũ.
    supportsOwnerScan: true,
    // Biết tick "Lưu thông tin mới sửa đổi vào Thông tin định danh" ở bước chủ hồ sơ rồi bấm Xác nhận hộp thoại ghi đè
    // (portal-dvc.js::saveOwnerProfile). BE chỉ hiện nút lưu khi thấy cờ này.
    supportsSaveOwnerProfile: true,
    // Biết tích ô cam kết cuối trang theo id (lệnh tick_commit → content.js::tickCommitBox, cổng DVC Bộ Công an).
    // BE chỉ hiện nút cam "Tôi xin chịu trách nhiệm…" khi thấy cờ này.
    supportsTickCommit: true,
    // Biết thêm từng người lưu trú qua modal "Thêm mới người lưu trú" (comp bca-guest-list → fill-core.js::
    // fillBcaGuestList, cổng DVC Bộ Công an). Thiếu cờ → BE báo Thông báo lưu trú cần cập nhật Trợ lý.
    supportsBcaGuestList: true,
    // Có engine trang Đăng ký thường trú (ô cơ quan theo cặp id cboRECEIVE_ADDR_*_ID, bảng thành viên comp bca-rows).
    // Thiếu cờ → BE báo thủ tục cần cập nhật Trợ lý.
    supportsBcaThuongTru: true,
    // Biết chụp trang cổng ở các mốc hồ sơ gửi BE (lib/pageSnapshot.js) — chỉ chụp khi /voice/config bật.
    supportsPageSnapshot: true,
    // Biết chọn ô "Trường hợp" sau bước cơ quan (lệnh bca_select_case → content.js::selectBcaCase, xóa đăng ký tạm trú).
    // Thiếu cờ → BE dặn công dân chọn tay.
    supportsBcaCase: true,
    // Có engine trang Cấp đổi thẻ căn cước (cơ quan Công an tỉnh cboORGTinh → xã cboORGXa → địa chỉ trạm cboDiaChiTram,
    // option "Công an …"). Thiếu cờ → BE báo thủ tục cần cập nhật Trợ lý.
    supportsBcaCanCuoc: true,
    // Cổng DVC Bộ Công an dichvucong.bocongan.gov.vn (đăng ký xe lần đầu): trang "chọn trường hợp hồ sơ" không tính là
    // form kê khai, ô Tỉnh/Xã nhận kết quả (CongDan__fsTinhNhanKQ/XaNhanKQ) điền theo cascade. Thiếu cờ → BE báo thủ tục
    // cần cập nhật Trợ lý.
    supportsBcaDangKyXe: true,
    // Cổng DVC Bộ Công an dichvucong.bocongan.gov.vn (đăng ký mẫu con dấu): ô Tỉnh → Phường/xã của địa chỉ cơ quan
    // (CongDan__fs_BCAQueQuanMaTinh / _BCAQueQuanMaPX) điền theo cascade (fill-core isAreaSelectName). Thiếu cờ → BE báo
    // thủ tục cần cập nhật Trợ lý.
    supportsBcaConDau: true,
    // Cổng DVC Bộ Công an dichvucong.bocongan.gov.vn (cấp hộ chiếu phổ thông 1.001456): ô Tỉnh → Phường/xã thường trú /
    // tạm trú (_BCAQueQuanMaQH / _BCANoiOHienTaiMaQH) điền theo cascade, ô ngày sinh cha/mẹ chọn định dạng "Năm" trước khi
    // gõ (fill-core pickStandardDateFormat). Thiếu cờ → BE báo thủ tục cần cập nhật Trợ lý.
    supportsBcaHoChieu: true,
    // Cổng DVC Bộ Công an dichvucong.bocongan.gov.vn (cấp thị thực cho người nước ngoài 1.001194): ô Tỉnh → Phường/xã của
    // ba nhóm địa chỉ (_BCATinhTamTru / _BCATinhThuongTru / _BCATinhTamTruBaoLanh → _BCAXa…) điền theo cascade (fill-core
    // isAreaSelectName). Thiếu cờ → BE báo thủ tục cần cập nhật Trợ lý.
    supportsBcaThiThuc: true,
    // eForm Nth cổng DVC Bộ Công an: trang xác nhận thông tin nộp — nút Nộp hồ sơ của trợ lý (lệnh bca_nth_submit →
    // content/portal-dvc.js bcaNthSubmit soát Mã xác nhận + ô chịu trách nhiệm rồi bấm "Nộp hồ sơ" của cổng).
    supportsBcaNthSubmit: true,
    // Cổng DVC Bộ Công an (dancuquocgia): sau khi điền tô ô xanh / cam / đỏ, vòng "Bổ sung các thông tin còn thiếu" và nút
    // Nộp hồ sơ (lệnh bca_submit → content/bca/field-review.js). Thiếu cờ → BE giữ luồng cũ (công dân tự soát, tự nộp).
    supportsBcaFlow: true,
    // eForm Nth cổng DVC Bộ Công an dichvucong.bocongan.gov.vn (hộ chiếu, mẫu con dấu, thị thực, thẻ tạm trú): content/bca/
    // field-review.js tô ô + vòng "Bổ sung các thông tin còn thiếu" trên host này (bootstrap-select). Thiếu cờ → BE giữ
    // luồng cũ (nút "Đồng ý và tiếp tục" hiện ngay sau khi đính kèm).
    supportsBcaNthReview: true,
    // eForm Nth Bộ Công an: bước "Đính kèm giấy tờ" gắn ô tải ảnh đầu trang kê khai (mục kế hoạch target "bca-photo", ảnh
    // JPEG tải từ phiên theo photoFid → lệnh bcaPagePhotos của content/fill-core.js) — đăng ký xe nhập khẩu 1.013066.
    supportsBcaPagePhotos: true,
    // Cổng DVC Bộ Công an dichvucong.bocongan.gov.vn (đăng ký xe): trang "Chọn trường hợp hồ sơ" (Loại xe…) dẫn như trang 1
    // của Lai Châu — content/laichau/portal.js chạy thêm host này, tự dò ô chọn. Thiếu cờ → công dân tự chọn như cũ.
    supportsBcaCaseStep: true,
    // Biết tự bấm "Khai tờ khai" ở đúng dòng bảng Thành phần hồ sơ (lệnh open_eform → guided-steps.js) rồi tự gửi lệnh
    // điền khi tờ khai mở ra. Thiếu cờ → BE bảo công dân tự bấm như cũ.
    supportsOpenEform: true,
    // Màn chào thứ tự mới: chọn thủ tục trước, chọn nơi làm thủ tục ở lượt xác nhận.
    // BE chỉ đổi thứ tự cho client khai cờ này; bản trên chợ giữ nguyên màn chào cũ.
    supportsProcedureFirst: true,
    // Gửi tên thủ tục (đầu thanh bước) + bước theo nút đi tiếp của wizard tư pháp trong page_context → BE đi tiếp từ hồ
    // sơ công dân đã mở sẵn thay vì mở lại trang thủ tục. Thiếu cờ → BE mở trang như cũ.
    supportsPageResume: true,
    // Đi tiếp hồ sơ mở sẵn trên cổng iGate Bộ Y tế: tên thủ tục ở h2 trang kê khai + trang chọn trường hợp (MaTTHC).
    supportsPageResumeIgate: true,
    // Hộp thoại chọn trường hợp: ô Trường hợp hiện sau khi chọn đơn vị → engine dừng trước Đồng ý, BE hỏi rồi chọn.
    supportsMaeProcessReread: true,
    // Có engine gạt công tắc "cách nhận kết quả" (portal-dvc.js::selectResultMethod). BE chỉ
    // chọn sẵn hộ khi thấy cờ này; thiếu cờ → giữ câu hướng dẫn ba cách để công dân tự gạt.
    supportsResultMethod: true,
    // Điền đợt 2: lệnh fill_fields có secondPass.requestId thì điền xong hỏi BE kết quả soát rồi ghi lại các ô
    // BE sửa (applySecondPass). Thiếu cờ → BE không chạy lớp soát.
    supportsSecondPass: true,
    // Ghi lại được ô đợt 2 trên form cũ (x-*, content/fill-legacy.js::patchFormLegacy). Thủ tục form cũ chỉ chạy
    // lớp soát khi có cờ này.
    supportsSecondPassLegacy: true,
    // Ghi lại được ô đợt 2 trên form Angular (cổng liên thông, content/fill-angular.js::patchFormAngular). Thủ tục form
    // Angular chỉ chạy lớp soát khi có cờ này.
    supportsSecondPassAngular: true,
    // Ghi lại được ô đợt 2 trên form Form.io (data[...], content/fill-core.js::patchFormStandard). Thủ tục form Form.io
    // chỉ chạy lớp soát khi có cờ này.
    supportsSecondPassFormio: true,
    // Ghi lại được ô đợt 2 trên form Liferay cổng Bắc Ninh (content/fill-bacninh.js::patchFormBacNinh). Thủ tục cổng Bắc
    // Ninh chỉ chạy lớp soát khi có cờ này.
    supportsSecondPassBacNinh: true,
    // Ghi lại được ô địa chỉ gộp SurveyJS ở đợt 2 (content/surveyjs-main.js::patchValues → setArea). Thiếu cờ → bản vá
    // của BE bỏ ô địa chỉ.
    supportsSecondPassArea: true,
    // Báo trạng thái khối người yêu cầu trên tờ khai (page_context.taiKhoan, accountAnchorState). Thủ tục tư pháp form cũ
    // chờ cổng đổ xong dữ liệu tài khoản rồi BE mới chạy lượt trích ở bước Kê khai. Thiếu cờ → BE chạy ngay như cũ.
    supportsAccountAnchorWait: true,
    // Cổng iGate Bộ Y tế: bấm "Tiếp tục" sang bước "Hình thức nhận kết quả" (guided-steps.js) và chọn ô
    // receivingKind (portal-mae.js::selectReceivingKind). Thiếu cờ → BE giữ câu "tự bấm Nộp hồ sơ".
    supportsIgateResultStep: true,
    // Hộp thoại cổng bộ chọn cơ quan ở CẤP XÃ (radio "Phường/Xã"). Thiếu cờ → BE dặn công dân
    // chọn tay thay vì bắn lệnh cho engine cũ gạt nhầm sang "Sở/Ban ngành".
    supportsMaeWardAgency: true,
    // Bấm "Nộp trực tuyến" ở đúng thẻ theo chữ BE gửi (portal-dvc.js::clickNopTrucTuyenByCard).
    // Thiếu cờ → BE dặn công dân chọn tay thay vì để engine cũ bấm thẻ đầu (cấp Sở).
    supportsAgencyCard: true,
    // Gạt "Sở" xong chọn đúng cơ quan theo tên BE gửi (soAgency, portal-dvc.js::pickSoAgency) thay vì giữ Sở cổng
    // điền sẵn. Thiếu cờ → BE dặn công dân chọn tay.
    supportsSoAgency: true,
    // Thẻ "Nơi làm thủ tục" vẽ nút gạt "Phường/Xã | Sở" (card.agencySoToggle, vd đất đai Quảng Trị) và gửi
    // __action:set_agency_level. Thiếu cờ → BE không gửi nút gạt, chọn cơ quan như cũ.
    supportsAgencySoToggle: true,
    // Chặng cổng tỉnh của thủ tục đặc thù (vd Quảng Ninh): bấm "Nộp hồ sơ" đúng dòng bảng thủ tục
    // (portal-dvc.js::pickProvinceRow) + chọn cơ quan theo tên ở mọi ô modal Thông tin chung. Thiếu cờ → BE dặn chọn tay.
    supportsProvincePortal: true,
    // Biết sửa TẠI CHỖ bong bóng bot gần nhất (d.replace_last) — chỉnh nơi làm/đối tượng trên card
    // xác nhận thủ tục thì câu hỏi đổi theo ngay trong bong bóng cũ, không đẻ bong bóng mới.
    supportsReplaceLast: true,
    // Biết mở tab "Tạo giấy ủy quyền" (authorization-letter.html) từ mục Giấy tờ soạn tại quầy.
    // Thiếu cờ → BE không gửi mục này trên màn chọn thủ tục.
    supportsAuthorizationLetter: true,
    // Trang chủ theo Figma: BE gắn 5 thủ tục hay dùng thay vì 8. Thiếu cờ → 8 ô như cũ.
    supportsHomeFigma: true,
    // Có engine trang nộp một trang của Cổng DVC quốc gia (content/fill-surveyjs.js +
    // content/tu-phap-moi.js). Thiếu cờ → BE báo cần cập nhật cho 4 thủ tục hộ tịch đã sang trang mới.
    supportsTuPhapMoi: true,
    // Trang hộ tịch mới: điền xong tự đính kèm, nộp ở bước nào cũng sang phần sau nộp.
    supportsTpmAutoFlow: true,
    // Công dân chọn một nút bằng lời → BE nhờ bấm hộ đúng nút đó (press_chip) hoặc báo nhóm nút đã
    // dùng (chip_used). Thiếu cờ → BE chạy thẳng lệnh của nút như trước.
    supportsVoiceChips: true,
    // Đọc được danh sách lựa chọn của hộp thoại "Chọn trường hợp giải quyết" (cổng Bộ Xây dựng,
    // content/portal-mae.js), vẽ thẻ mae_dialog_choice và chọn đúng nhãn công dân đã chốt
    // (agencyExact/processExact). Thiếu cờ → BE giữ đường variants khai sẵn.
    supportsMaeDialogChoice: true,
    // Tô ô tờ khai eForm theo 3 màu và dẫn công dân bổ sung từng ô trống (content/field-review.js,
    // action field_review_*). Thiếu cờ → BE giữ nguyên báo cáo điền như trước.
    supportsFieldReview: true,
    // Cùng vòng bổ sung ô trên form SurveyJS của trang nộp một trang (content/field-review-surveyjs.js).
    supportsFieldReviewSurvey: true,
    // Vòng bổ sung ô eForm điền được ô ghi chữ đi kèm lựa chọn "Khác" (apply.extra, content/field-review.js) — vd quan
    // hệ với người được xác nhận. Thiếu cờ → BE hỏi ô đó như ô chọn thường.
    supportsFieldReviewOtherText: true,
    // Vòng bổ sung ô eForm đi vào từng ô con của khối chứa thông tin một người (BE khai `nested`, vd khối mẹ nuôi / cha
    // nuôi), dropdown không tên điền theo khối + nhãn. Thiếu cờ → BE không bật vòng bổ sung cho thủ tục có khối này.
    supportsFieldReviewNested: true,
    // Trang nộp một trang, luồng bản 2: thẻ tiến trình nhiều bước (action pipeline_steps), tắt chú giải màu cũ
    // (noLegend), báo BE mỗi khi số ô trống đổi lúc công dân tự gõ trên cổng (__event:field_review_status).
    supportsFlowV2: true,
    // Sửa tự do ô bất kỳ trên form SurveyJS bằng lời / gõ ("sửa ô ngày sinh của người chồng là …"): bộ đọc
    // content/field-review-surveyjs.js nhận noAutoFocus (đọc / điền tờ khai mà không tự đưa con trỏ tới ô trống kế tiếp).
    // Thiếu cờ → BE không mở lượt sửa tự do.
    supportsFieldFreeEdit: true,
    // Cùng việc đó trên tờ khai eForm cũ (tư pháp form cũ: khai sinh / kết hôn / khai tử…): content/field-review.js nhận
    // noAutoFocus. Thiếu cờ → BE không mở lượt sửa tự do trên eForm (bản cũ tự nhảy con trỏ sang ô trống kế tiếp).
    supportsFieldFreeEditEform: true,
    // Cùng việc đó trên tờ khai Form.io cổng iGate các Bộ (Bộ Y tế…): content/bxd/field-review-formio.js nhận noAutoFocus,
    // catalog kèm ô cổng khoá (locked). Thiếu cờ → BE không mở lượt sửa tự do trên Form.io.
    supportsFieldFreeEditFormio: true,
    // Cổng liên thông: dẫn đủ 6 bước (báo lienThongStep, bổ sung ô trên form Angular — content/field-review-angular.js,
    // bấm chuyển bước / quay lại, chọn cách nhận kết quả từng giấy tờ, bấm Hoàn thành — content/lien-thong.js).
    // Thiếu cờ → BE giữ luồng cũ (công dân tự bấm "Chuyển bước tiếp theo").
    supportsLienThongFlow: true,
    // Liên thông khai tử: điền bước chọn cơ quan (CqdkktDiaChi + ô đối tượng mai táng phí chọn nhiều giá trị), ô cam
    // đoan IsCamdoan ở bước nhận kết quả. Thiếu cờ → BE giữ luồng cũ cho khai tử (chọn tay bước 1).
    supportsLienThongKhaiTu: true,
    // Cổng Bắc Ninh: biết mở khối "Thông tin trong trường hợp được ủy quyền" (tick ô bổ sung + chọn loại
    // đối tượng theo ô đánh dấu bn-doi-tuong-khac) rồi điền doiTuongKhac*. Thiếu cờ → BE không gửi khối này.
    supportsBacNinhAuthorizedPerson: true,
    // Cổng Bộ Xây dựng (dvc.moc.gov.vn): nút / lệnh nói chuyển bước của wizard 4 bước, bổ sung ô trên tờ khai Form.io
    // (content/bxd/field-review-formio.js), chọn hình thức nhận kết quả, bấm Nộp hồ sơ (content/bxd/portal.js).
    // Thiếu cờ → BE giữ luồng cũ (công dân tự bấm "Tiếp tục" / "Nộp hồ sơ").
    supportsBxdFlow: true,
    // Luồng 4 bước trên cổng NN&MT (dichvucongnnmt.mae.gov.vn): content/bxd/portal.js + field-review-formio.js
    // đã chạy trên host này (bản cũ khai supportsBxdFlow nhưng chưa chạy ở đây).
    supportsBxdFlowMae: true,
    // Luồng 4 bước trên cổng Bộ Công Thương (dichvucong-tthc.moit.gov.vn): content.js báo bước đang mở, content/bxd
    // chạy trên host này (bản cũ không báo bước, không chạy ở đây).
    supportsBxdFlowMoit: true,
    // Cổng tỉnh Tuyên Quang (dichvucong.tuyenquang.gov.vn, nền iGate): content.js đọc hộp thoại "Chọn trường hợp giải
    // quyết" + bước stepper trên host này, content/bxd chạy ở đây (bản cũ không) → BE mới bật luồng 4 bước.
    supportsBxdFlowTuyenQuang: true,
    // Cổng tỉnh Khánh Hòa (dichvucong.khanhhoa.gov.vn, nền iGate): content.js đọc trang nps/apply "Chọn trường hợp giải
    // quyết" + bước stepper trên host này, content/bxd chạy ở đây (bản cũ không) → BE mới bật luồng 4 bước.
    supportsBxdFlowKhanhHoa: true,
    // Cổng tỉnh Lâm Đồng (dichvucong.lamdong.gov.vn, nền iGate): content.js đọc hộp thoại chọn trường hợp + bước stepper
    // trên host này, content/bxd chạy ở đây (bản cũ không) → BE mới bật luồng 4 bước.
    supportsBxdFlowLamDong: true,
    // Cổng tỉnh Ninh Bình (dichvucong.ninhbinh.gov.vn, nền iGate như Lâm Đồng): content.js đọc hộp thoại chọn trường hợp +
    // bước stepper trên host này, content/bxd chạy ở đây (bản cũ không) → BE mới bật luồng 4 bước.
    supportsBxdFlowNinhBinh: true,
    // Cổng tỉnh Quảng Trị (dichvucong.quangtri.gov.vn, nền iGate như Ninh Bình): content.js đọc hộp thoại chọn trường hợp
    // + bước stepper trên host này, content/bxd chạy ở đây (bản cũ không) → BE mới bật luồng 4 bước.
    supportsBxdFlowQuangTri: true,
    // Cổng Bắc Ninh (trang nộp hồ sơ 4 tab cùng trang): báo tab đang mở (bnTab), chuyển tab bằng hàm của cổng
    // (content/bacninh/tabs-main.js), điền khối người ủy quyền ở tab đầu, bổ sung ô (content/bacninh/field-review.js),
    // chọn nơi nhận kết quả, bấm Nộp hồ sơ (content/bacninh/tab-flow.js). Thiếu cờ → BE giữ luồng cũ.
    supportsBacNinhTabFlow: true,
    // Cổng Lai Châu (mỗi bước một trang "Bước N - …"): báo bước (lcStep), bấm "Đồng ý và tiếp tục", ở bước Lệ phí hồ sơ
    // đọc / chọn hình thức nhận kết quả + mức lệ phí, lấy địa chỉ người nộp (content/laichau/portal.js). Thiếu cờ → BE
    // giữ câu "tự bấm nộp" cũ.
    supportsLaiChauFeeStep: true,
    // Trang nộp một trang của cổng Bộ VHTTDL (form liz): bổ sung ô (content/liz/field-review.js), tích ô cam kết, gạt
    // ô VNPost + điền người nhận, bấm Lưu và nộp hồ sơ (content/liz/one-page.js). Thiếu cờ → BE giữ luồng chung.
    supportsLizFlow: true,
    // Cổng Bộ VHTTDL: chặng ô cam kết riêng — nút cam "Tích ô cam kết" (action liz_commit_tick: trợ lý tích ô), theo dõi
    // ô công dân tự tích (liz_commit_watch / liz_commit_check) → __action:liz_commit_report; nút nộp không tích hộ
    // (commitSelf). Thiếu cờ → BE giữ nút Tiếp tục.
    supportsLizCommitSelf: true,
    // Thành lập hộ kinh doanh bằng hỏi đáp: thẻ đồng ý có nút "không có tờ khai, giấy tờ" (card.no_docs_label), trang chủ
    // hộ bấm "Sao chép thông tin đăng ký tài khoản" khi BE gửi __copyAccount, điền trang Thông tin về thành viên, lưu khối
    // Thông tin Ủy quyền (content/procedures/business-registration.js). Thiếu cờ → BE giữ luồng tải tờ khai.
    supportsHkdTroLy: true,
    // Luồng hộ kinh doanh: biết gọi "Kiểm tra trùng tên" của cổng và báo hkd_name_checked.
    supportsHkdCheckName: true,
    // Luồng hộ kinh doanh: lưu đủ khối thì bấm "Chuẩn bị" (Khối dữ liệu → Chuẩn bị), báo hkd_prepared (lỗi / xong).
    supportsHkdPrepare: true,
    // Luồng hộ kinh doanh: nút "Nộp hồ sơ" — bấm nút Nộp trên Trang xác nhận (cổng tự hỏi xác nhận).
    supportsHkdSubmit: true,
    // Nút "Tải tờ khai bản giấy (docx)": biết lệnh download_file + gửi nhân thân chủ hộ đọc lại sau khi sao chép.
    supportsHkdDeclarationDocx: true,
    // Thay đổi nội dung hộ kinh doanh: nút "Đính kèm bổ sung" sau khi xong — lệnh attach_business_documents chỉ chạy máy
    // đính kèm HkdOnline trên hồ sơ đang mở với các tệp mới (attachBusinessDocuments ở business-registration-adapter.js).
    supportsBusinessAttachMore: true,
    // Thành lập công ty trên Cổng đăng ký doanh nghiệp qua mạng (dangkyquamang): máy điền content/procedures/
    // enterprise-registration.js, prepare_business_registration mang enterpriseFlow (loại hình) để tự đi wizard.
    // Thiếu cờ → BE không hiện 3 thủ tục thành lập công ty.
    supportsEnterpriseFlow: true,
    // Hộ kinh doanh bản Cổng DVC quốc gia (trang nộp một trang SurveyJS): hkd_fill / hkd_focus điền và trỏ câu hỏi
    // SurveyJS (content/business-registration-adapter.js) → BE mở lối "không có tờ khai" cho thủ tục này.
    supportsHkdTroLyDvcqg: true,
    // Bản DVCQG: lệnh hkd_fill có report → báo lại __event:hkd_filled (mã ngành cổng không có trong danh mục) để trợ lý
    // nói với công dân và hỏi ngành thay thế.
    supportsHkdNganhCheck: true,
    // Báo kết quả đính kèm theo từng tệp (attach_report.files: tên gốc, tên đổi, hồ sơ số mấy, nhóm lý do) và vẽ thẻ
    // attach_files (nút xem tệp đã đính, khung tệp lỗi, bảng danh sách). Thiếu cờ → BE giữ câu báo cũ.
    supportsAttachFileReport: true,
    // Bước Thành phần hồ sơ chứng thực bản sao: đọc Ví cá nhân của cổng (wallet_list / wallet_read, thẻ wallet_docs).
    supportsWalletReuse: true,
    // Ví cá nhân: đọc thêm tab "Tài liệu được cấp"; giấy lấy từ ví đính bằng nút "Chọn" của ví (walletPick trong kế hoạch).
    supportsWalletPick: true,
    // Thẻ ví vẽ danh sách giấy chưa ký số bị ẩn (card.hidden) ở cuối mỗi mục.
    supportsWalletHiddenList: true,
    // Wizard tư pháp: bấm nút "Quay lại" của cổng (guided_click_back) và đếm lại ô tờ khai khi lùi về Kê khai
    // (step_back_scan) để BE điền lại / mời bổ sung. Thiếu cờ → BE không theo khi trang lùi bước.
    supportsStepBack: true,
    // Cổng nháy toast cảnh báo / lỗi khi công dân tự bấm (content/guided-steps.js bắt) → gửi portal_alert để BE nói
    // lại. Thiếu cờ → BE bỏ qua sự kiện.
    supportsPortalAlert: true,
    // Khôi phục hồ sơ đang làm dở sau khi phiên bị gián đoạn (tắt máy, cổng văng ra): BE gợi ý khi chọn lại đúng
    // thủ tục, rồi đưa lại giấy tờ + dữ liệu từng bước bằng các lệnh sẵn có. Thiếu cờ → BE giữ luồng làm mới.
    supportsResume: true,
  });

  // Icon Vuesax xuất từ Figma (path đã nét hoá → tô bằng fill), cùng bộ với icon header/thanh nút trong sidebar.html.

  const VX_ICON = {

    "document-text": '<svg class="vx" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path transform="translate(2 2)" d="M20.75 8C20.75 7.58579 20.4142 7.25 20 7.25C19.5858 7.25 19.25 7.58579 19.25 8L20 8L20.75 8ZM12 0.75C12.4142 0.75 12.75 0.414214 12.75 0C12.75 -0.414214 12.4142 -0.75 12 -0.75L12 0L12 0.75ZM20 8L19.25 8L19.25 13L20 13L20.75 13L20.75 8L20 8ZM20 13L19.25 13C19.25 15.426 18.7602 16.9291 17.8447 17.8447C16.9291 18.7602 15.426 19.25 13 19.25L13 20L13 20.75C15.574 20.75 17.5709 20.2398 18.9053 18.9053C20.2398 17.5709 20.75 15.574 20.75 13L20 13ZM13 20L13 19.25L7 19.25L7 20L7 20.75L13 20.75L13 20ZM7 20L7 19.25C4.57397 19.25 3.07086 18.7602 2.15533 17.8447C1.2398 16.9291 0.75 15.426 0.75 13L0 13L-0.75 13C-0.75 15.574 -0.239799 17.5709 1.09467 18.9053C2.42914 20.2398 4.42603 20.75 7 20.75L7 20ZM0 13L0.75 13L0.75 7L0 7L-0.75 7L-0.75 13L0 13ZM0 7L0.75 7C0.75 4.57397 1.2398 3.07086 2.15533 2.15533C3.07086 1.2398 4.57397 0.75 7 0.75L7 0L7 -0.75C4.42603 -0.75 2.42914 -0.239799 1.09467 1.09467C-0.239799 2.42914 -0.75 4.42603 -0.75 7L0 7ZM7 0L7 0.75L12 0.75L12 0L12 -0.75L7 -0.75L7 0Z"/><path transform="translate(14 2)" d="M8 8L8 8.75C8.30335 8.75 8.57682 8.56727 8.69291 8.28701C8.809 8.00676 8.74483 7.68417 8.53033 7.46967L8 8ZM0 0L0.53033 -0.53033C0.315832 -0.744829 -0.00675678 -0.808995 -0.287013 -0.69291C-0.567268 -0.576824 -0.75 -0.303347 -0.75 1.17757e-16L0 0ZM8 8L8 7.25L4 7.25L4 8L4 8.75L8 8.75L8 8ZM4 8L4 7.25C2.54155 7.25 1.80791 6.99725 1.40533 6.59467C1.00275 6.19209 0.75 5.45845 0.75 4L0 4L-0.75 4C-0.75 5.54155 -0.502751 6.80791 0.34467 7.65533C1.19209 8.50275 2.45845 8.75 4 8.75L4 8ZM0 4L0.75 4L0.75 0L0 0L-0.75 0L-0.75 4L0 4ZM0 0L-0.53033 0.53033L7.46967 8.53033L8 8L8.53033 7.46967L0.53033 -0.53033L0 0Z"/><path transform="translate(7 13)" d="M0 -0.75C-0.414214 -0.75 -0.75 -0.414214 -0.75 0C-0.75 0.414214 -0.414214 0.75 0 0.75L0 0L0 -0.75ZM6 0.75C6.41421 0.75 6.75 0.414214 6.75 0C6.75 -0.414214 6.41421 -0.75 6 -0.75L6 0L6 0.75ZM0 0L0 0.75L6 0.75L6 0L6 -0.75L0 -0.75L0 0Z"/><path transform="translate(7 17)" d="M0 -0.75C-0.414214 -0.75 -0.75 -0.414214 -0.75 0C-0.75 0.414214 -0.414214 0.75 0 0.75L0 0L0 -0.75ZM4 0.75C4.41421 0.75 4.75 0.414214 4.75 0C4.75 -0.414214 4.41421 -0.75 4 -0.75L4 0L4 0.75ZM0 0L0 0.75L4 0.75L4 0L4 -0.75L0 -0.75L0 0Z"/></svg>',

    "arrow-right": '<svg class="vx" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path transform="translate(5.94 2.72)" d="M-0.53033 10.0297C-0.823223 10.3226 -0.823223 10.7974 -0.53033 11.0903C-0.237437 11.3832 0.237437 11.3832 0.53033 11.0903L0 10.56L-0.53033 10.0297ZM0.53033 -0.53033C0.237437 -0.823223 -0.237437 -0.823223 -0.53033 -0.53033C-0.823223 -0.237437 -0.823223 0.237437 -0.53033 0.53033L0 0L0.53033 -0.53033ZM0 10.56L0.53033 11.0903L4.877 6.74366L4.34667 6.21333L3.81634 5.683L-0.53033 10.0297L0 10.56ZM4.34667 6.21333L4.877 6.74366C5.68322 5.93744 5.68322 4.62256 4.877 3.81634L4.34667 4.34667L3.81634 4.877C4.03678 5.09744 4.03678 5.46256 3.81634 5.683L4.34667 6.21333ZM4.34667 4.34667L4.877 3.81634L0.53033 -0.53033L0 0L-0.53033 0.53033L3.81634 4.877L4.34667 4.34667Z"/></svg>',

    "microphone-2-bold": '<svg class="vx" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path transform="translate(4.18 9.11)" d="M14.94 0.0100002C14.55 0.0100002 14.24 0.32 14.24 0.71L14.24 2.29C14.24 5.83 11.36 8.71 7.82 8.71C4.28 8.71 1.4 5.83 1.4 2.29L1.4 0.700001C1.4 0.310001 1.09 0 0.7 0C0.31 0 0 0.310001 0 0.700001L0 2.28C0 6.35 3.13 9.7 7.12 10.06L7.12 12.19C7.12 12.58 7.43 12.89 7.82 12.89C8.21 12.89 8.52 12.58 8.52 12.19L8.52 10.06C12.5 9.71 15.64 6.35 15.64 2.28L15.64 0.700001C15.63 0.320001 15.32 0.0100002 14.94 0.0100002Z"/><path transform="translate(7.58 2)" d="M4.42 0C1.98 0 0 1.98 0 4.42L0 9.54C0 11.98 1.98 13.96 4.42 13.96C6.86 13.96 8.84 11.98 8.84 9.54L8.84 4.42C8.84 1.98 6.86 0 4.42 0ZM5.73 6.95C5.66 7.21 5.43 7.38 5.17 7.38C5.12 7.38 5.07 7.37 5.02 7.36C4.63 7.25 4.22 7.25 3.83 7.36C3.51 7.45 3.2 7.26 3.12 6.95C3.03 6.64 3.22 6.32 3.53 6.24C4.12 6.08 4.74 6.08 5.33 6.24C5.63 6.32 5.81 6.64 5.73 6.95ZM6.26 5.01C6.17 5.25 5.95 5.39 5.71 5.39C5.64 5.39 5.58 5.38 5.51 5.36C4.81 5.1 4.03 5.1 3.33 5.36C3.03 5.47 2.69 5.31 2.58 5.01C2.47 4.71 2.63 4.37 2.93 4.27C3.89 3.92 4.95 3.92 5.91 4.27C6.21 4.38 6.37 4.71 6.26 5.01Z"/></svg>',

  };
  // Icon thủ tục theo Figma (bộ Vuesax nét, màu #2DAEA9). BE gửi tên qua item.iconVx; tên lạ hoặc BE
  // cũ không gửi → giữ emoji item.icon.
  const ICON_THU_TUC = {
    "shield-security": '<svg class="tt-ic" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M10.49 2.23 5.5 4.11c-1.15.43-2.09 1.79-2.09 3.01v7.43c0 1.18.78 2.73 1.73 3.44l4.3 3.21c1.41 1.06 3.73 1.06 5.14 0l4.3-3.21c.95-.71 1.73-2.26 1.73-3.44V7.12c0-1.23-.94-2.59-2.09-3.02l-4.99-1.87c-.85-.31-2.21-.31-3.04 0Z" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M12 12.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM12 12.5v3" stroke="currentColor" stroke-width="1.5" stroke-miterlimit="10" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "profile-add": '<svg class="tt-ic" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M18.5 19.5h-4M16.5 21.5v-4M12.16 10.87c-.1-.01-.22-.01-.33 0a4.42 4.42 0 0 1-4.27-4.43A4.428 4.428 0 0 1 11.99 2c2.45 0 4.44 1.99 4.44 4.44 0 2.4-1.9 4.35-4.27 4.43ZM11.99 21.81c-1.82 0-3.63-.46-5.01-1.38-2.42-1.62-2.42-4.26 0-5.87 2.75-1.84 7.26-1.84 10.01 0" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "lovely": '<svg class="tt-ic" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path opacity=".4" d="M19.86 8.092c0 .15 0 .3-.01.44-1.53-.57-3.33-.22-4.53.86a4.43 4.43 0 0 0-2.98-1.14c-2.46 0-4.46 2.01-4.46 4.49 0 2.83 1.42 4.9 2.78 6.24-.11-.01-.2-.03-.28-.06C7.79 18.032 2 14.352 2 8.092c0-2.76 2.22-4.99 4.96-4.99 1.63 0 3.07.78 3.97 1.99a4.957 4.957 0 0 1 3.97-1.99c2.74 0 4.96 2.23 4.96 4.99Z" fill="currentColor"/><path d="M18 9.59c-1.07 0-2.04.52-2.64 1.32-.6-.8-1.56-1.32-2.64-1.32-1.82 0-3.3 1.48-3.3 3.32 0 .71.11 1.36.31 1.96.94 2.97 3.83 4.74 5.26 5.23.2.07.53.07.74 0 1.43-.49 4.32-2.26 5.26-5.23.2-.61.31-1.26.31-1.96 0-1.84-1.48-3.32-3.3-3.32Z" fill="currentColor"/></svg>',
    "document-copy": '<svg class="tt-ic" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M17 13.4v3c0 4-1.6 5.6-5.6 5.6H7.6c-4 0-5.6-1.6-5.6-5.6v-3.8C2 8.6 3.6 7 7.6 7h3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M17 13.4h-3.2c-2.4 0-3.2-.8-3.2-3.2V7l6.4 6.4ZM11.6 2h4M7 5c0-1.66 1.34-3 3-3h2.62M22 8v6.19c0 1.55-1.26 2.81-2.81 2.81M22 8h-3c-2.25 0-3-.75-3-3V2l6 6Z" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "profile-tick": '<svg class="tt-ic" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m14.44 19.05 1.52 1.52L19 17.53M12.16 10.87c-.1-.01-.22-.01-.33 0a4.42 4.42 0 0 1-4.27-4.43A4.428 4.428 0 0 1 11.99 2c2.45 0 4.44 1.99 4.44 4.44 0 2.4-1.9 4.35-4.27 4.43ZM11.99 21.81c-1.82 0-3.63-.46-5.01-1.38-2.42-1.62-2.42-4.26 0-5.87 2.75-1.84 7.26-1.84 10.01 0" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "user-edit": '<svg class="tt-ic" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 12a5 5 0 1 0 0-10 5 5 0 0 0 0 10Z" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/><path d="m19.21 15.74-3.54 3.54c-.14.14-.27.4-.3.59l-.19 1.35c-.07.49.27.83.76.76l1.35-.19c.19-.03.46-.16.59-.3l3.54-3.54c.61-.61.9-1.32 0-2.22-.89-.89-1.6-.6-2.21.01Z" stroke="currentColor" stroke-width="1.5" stroke-miterlimit="10" stroke-linecap="round" stroke-linejoin="round"/><path d="M18.7 16.25c.3 1.08 1.14 1.92 2.22 2.22" stroke="currentColor" stroke-width="1.5" stroke-miterlimit="10" stroke-linecap="round" stroke-linejoin="round"/><path d="M3.41 22c0-3.87 3.85-7 8.59-7 1.04 0 2.04.15 2.97.43" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "shop": '<svg class="tt-ic" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M3.01 11.22v4.49C3.01 20.2 4.81 22 9.3 22h5.39c4.49 0 6.29-1.8 6.29-6.29v-4.49" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M12 12c1.83 0 3.18-1.49 3-3.32L14.34 2H9.67L9 8.68C8.82 10.51 10.17 12 12 12Z" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M18.31 12c2.02 0 3.5-1.64 3.3-3.65l-.28-2.75C20.97 3 19.97 2 17.35 2H14.3l.7 7.01c.17 1.65 1.66 2.99 3.31 2.99ZM5.64 12c1.65 0 3.14-1.34 3.3-2.99l.22-2.21.48-4.8H6.59C3.97 2 2.97 3 2.61 5.6l-.27 2.75C2.14 10.36 3.62 12 5.64 12ZM12 17c-1.67 0-2.5.83-2.5 2.5V22h5v-2.5c0-1.67-.83-2.5-2.5-2.5Z" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  };
  // Ô thủ tục (lưới hay dùng + danh sách Tất cả thủ tục): icon Figma theo tên BE gửi, không có thì emoji.
  const bieuTuongThuTuc = (it) => (Object.hasOwn(ICON_THU_TUC, it.iconVx || "")
    ? ICON_THU_TUC[it.iconVx] : window.escapeHtml(it.icon || "📄"));

  const UI_IMG = (file, width, height, className) => `<img class="${className}"
    src="${chrome.runtime.getURL(`assets/ui/${file}`)}" width="${width}" height="${height}" alt="" aria-hidden="true"
    draggable="false">`;
  document.getElementById("bot-avatar").innerHTML = UI_IMG("robot-nho.png", 32, 42, "brand-icon-header");
  document.getElementById("start-avatar").innerHTML = UI_IMG("robot.png", 96, 126, "brand-icon-start");

  // ── Render cơ bản ──
  function addBubble(role, html) {
    const el = document.createElement("div");
    el.className = `msg ${role}`;
    el.innerHTML = html;
    $messages.appendChild(el);
    $messages.scrollTop = $messages.scrollHeight;
    return el;
  }
  // voice=true: câu nhận từ giọng nói → 🎙 + chữ nghiêng, cán bộ thấy máy nghe ra chữ gì.
  const addUserText = (t, hm, voice = false) => {
    const el = addBubble("user", window.escapeHtml(t)
      + (hm ? `<span class="u-hm">${window.escapeHtml(hm)}</span>` : ""));
    if (voice) el.classList.add("voice");
    return el;
  };
  // Tông màu card suy từ emoji mở đầu (✅ mốc xong / ⚠️ cảnh báo / ℹ️ giải thích) —
  // tất định theo text nên khôi phục phiên render y hệt, BE không cần đổi hợp đồng.
  function botTone(md) {
    const s = String(md || "").replace(/^[\s*_#>]+/, "");
    if (/^(✅|🎉)/.test(s)) return " ok";
    if (/^(⚠️|⚠|❗|🚫|⛔)/.test(s)) return " warn";
    if (/^(ℹ️|ℹ|💡|📌)/.test(s)) return " info";
    return "";
  }
  const addBotMd = (md) => addBubble("bot" + botTone(md), window.renderMarkdown(md));
  // Trang chủ theo Figma: màn chọn thủ tục là nội dung DUY NHẤT của khung chat (đầu phiên) → header, thanh nút và
  // robot chào nằm liền trên một mảng nền xanh (.home-bg). Có thêm bất kỳ tin nào là về giao diện chat thường.
  // Theo dõi chính khung tin nhắn nên mọi đường thêm/xoá (bong bóng, thẻ, khôi phục phiên, làm lại) đều được tính.
  function syncHomeMode() {
    const first = $messages.firstElementChild;
    // Màn "Danh sách thủ tục" đang mở thì header về dạng thường (Figma: không nền elip, không thanh nút).
    document.body.classList.toggle("home-mode", !document.body.classList.contains("svc-sheet-mode")
      && $messages.children.length === 1 && !!first && first.classList.contains("svc-block"));
  }
  new MutationObserver(syncHomeMode).observe($messages, { childList: true });
  // Hàng nút đè lên mép trên vùng tin nhắn ở khung chat (sidebar.css): đo chiều cao thật (cỡ chữ lớn, nút song ngữ Mông
  // cao hơn) để vùng tin nhắn kéo lên/đệm đúng chừng đó.
  const $tbar = document.querySelector(".tbar");
  if ($tbar && window.ResizeObserver) {
    new ResizeObserver(() => {
      if ($tbar.offsetHeight) document.documentElement.style.setProperty("--tbar-h", `${$tbar.offsetHeight}px`);
    }).observe($tbar);
  }
  function addNode(el) {
    $messages.appendChild(el);
    $messages.scrollTop = $messages.scrollHeight;
  }
  function showProcedurePicker() {
    // Màn chọn thủ tục giữa khung chat: cuộn XUỐNG ĐÁY để người dân thấy đủ lưới ô + nút "NÓI" + thanh "Xem tất cả".
    // Trang chủ (màn chọn thủ tục là nội dung duy nhất): giữ ĐẦU khung — khung thấp hơn nội dung (laptop 13–14") mà cuộn
    // xuống đáy thì lời chào của robot bị đẩy khuất sau nền và thanh nút; phần cuối (thẻ lối vào) cuộn xuống vẫn thấy.
    requestAnimationFrame(() => {
      $messages.scrollTop = document.body.classList.contains("home-mode") ? 0 : $messages.scrollHeight;
    });
  }
  function setStatus(msg, isErr) {
    if (!msg) { $status.hidden = true; return; }
    if (isErr) clientLog("status_error", String(msg).slice(0, 500));
    $status.hidden = false;
    $status.textContent = msg;
    $status.classList.toggle("err", !!isErr);
  }
  let $typing = null;
  function showTyping() {
    hideTyping();
    $typing = document.createElement("div");
    $typing.className = "msg bot typing";
    $typing.innerHTML = "<i></i><i></i><i></i>";
    addNode($typing);
  }
  function hideTyping() { $typing?.remove(); $typing = null; }

  // ── Journey: con trỏ phiên sống qua đổi trang/origin (docs/03a §1) ──
  // Mọi lượt ghi journey trong CÙNG sidebar phải nối đuôi nhau. Nếu saveJourney chạy nền
  // đồng thời với clearJourney, callback get cũ có thể ghi ngược phiên vừa xóa trở lại.
  let journeyWriteChain = Promise.resolve();
  function mutateJourney(mutator) {
    if (!TAB_ID) return Promise.resolve();
    const run = () => new Promise((resolve) => {
      chrome.storage.local.get([JOURNEY_KEY], (res) => {
        const j = res?.[JOURNEY_KEY] || {};
        mutator(j);
        chrome.storage.local.set({ [JOURNEY_KEY]: j }, () => {
          void chrome.runtime.lastError;
          resolve();
        });
      });
    });
    journeyWriteChain = journeyWriteChain.then(run, run);
    return journeyWriteChain;
  }

  function saveJourney({ touch = false } = {}) {
    const conversationId = api.conversationId;
    if (!TAB_ID || !conversationId) return Promise.resolve();
    return mutateJourney((j) => {
      const now = Date.now();
      // keep_open: sang origin khác content.js tự dựng lại sidebar (docs/07 §2.1).
      j[TAB_ID] = {
        ...(j[TAB_ID] || {}),
        conversation_id: conversationId,
        ts: now,
        keep_open: true,
        last_activity_at: touch ? now : (j[TAB_ID]?.last_activity_at || lastActivityAt || now),
      };
    });
  }
  async function loadJourney() {
    await journeyWriteChain.catch(() => {});
    return new Promise((resolve) => {
      if (!TAB_ID) return resolve(null);
      chrome.storage.local.get([JOURNEY_KEY], (res) => {
        if (chrome.runtime.lastError) return resolve(null);
        resolve(res?.[JOURNEY_KEY]?.[TAB_ID] || null);
      });
    });
  }

  function clearJourney() {
    return mutateJourney((j) => { delete j[TAB_ID]; });
  }

  function readCompletionLogoutState() {
    return new Promise((resolve) => {
      if (!COMPLETION_LOGOUT_STORAGE_KEY) return resolve(null);
      chrome.storage.local.get([COMPLETION_LOGOUT_STORAGE_KEY], (res) => {
        if (chrome.runtime.lastError) return resolve(null);
        resolve(res?.[COMPLETION_LOGOUT_STORAGE_KEY] || null);
      });
    });
  }

  async function writeCompletionLogoutState(value) {
    await new Promise((resolve) => {
      if (!COMPLETION_LOGOUT_STORAGE_KEY) return resolve();
      const done = () => { void chrome.runtime.lastError; resolve(); };
      if (value) chrome.storage.local.set({ [COMPLETION_LOGOUT_STORAGE_KEY]: value }, done);
      else chrome.storage.local.remove([COMPLETION_LOGOUT_STORAGE_KEY], done);
    });
    if (!value) {
      // Dọn khóa lồng của bản extension cũ để reload giữa lúc chuyển phiên không thể
      // khôi phục nhầm bộ đếm đã được hủy.
      await mutateJourney((journeys) => {
        const current = journeys[TAB_ID];
        if (!current?.completion_logout) return;
        const next = { ...current };
        delete next.completion_logout;
        journeys[TAB_ID] = next;
      });
    }
  }

  // ── Hết phiên sau 20 phút không có hoạt động thật ──
  // Activity từ trang cổng được content.js ghi cùng last_activity_at; sidebar đọc lại mỗi nhịp.
  let sessionActive = false;
  let lastActivityAt = 0;
  let lastActivityWriteAt = 0;
  let idleTimer = null;
  let idleWarningShown = false;
  let endingSession = false;

  function persistActivity(now) {
    if (!TAB_ID || !api.conversationId || now - lastActivityWriteAt < 3000) return;
    lastActivityWriteAt = now;
    saveJourney({ touch: true });
  }

  function markActivity() {
    if (!sessionActive) return;
    const now = Date.now();
    lastActivityAt = now;
    persistActivity(now);
    if (idleWarningShown) {
      idleWarningShown = false;
      if ($status.textContent === IDLE_WARNING_TEXT) setStatus("");
    }
  }

  function stopIdleTracking() {
    sessionActive = false;
    if (idleTimer) { clearInterval(idleTimer); idleTimer = null; }
    idleWarningShown = false;
    if ($status.textContent === IDLE_WARNING_TEXT) setStatus("");
  }

  function startIdleTracking(at = Date.now()) {
    sessionActive = true;
    lastActivityAt = Number(at) || Date.now();
    if (idleTimer) clearInterval(idleTimer);
    idleTimer = setInterval(async () => {
      if (!sessionActive || endingSession || busy) return;
      const journey = await loadJourney();
      const storedAt = Number(journey?.last_activity_at || 0);
      if (storedAt > lastActivityAt) lastActivityAt = storedAt;
      const idleFor = Date.now() - lastActivityAt;
      if (idleFor >= IDLE_TIMEOUT_MS) {
        await returnToStart("idle");
      } else if (idleFor >= IDLE_TIMEOUT_MS - IDLE_WARNING_MS && !idleWarningShown) {
        idleWarningShown = true;
        setStatus(IDLE_WARNING_TEXT);
      } else if (idleFor < IDLE_TIMEOUT_MS - IDLE_WARNING_MS && idleWarningShown) {
        idleWarningShown = false;
        if ($status.textContent === IDLE_WARNING_TEXT) setStatus("");
      }
    }, 5000);
  }

  for (const eventName of ["pointerdown", "keydown", "input", "change"]) {
    document.addEventListener(eventName, (event) => {
      if (event.isTrusted) markActivity();
    }, { passive: true });
  }

  // ── Gửi lệnh xuống content script của tab chứa sidebar ──
  // Lệnh THAO TÁC trên trang (điền, chọn, bấm, đính, chuyển trang). Rảnh tay tắt mic trong lúc trợ lý đang
  // thao tác — công dân nói đè giữa lúc trang đổi thì câu nói lạc lượt. Lệnh chỉ đọc trang không tính.
  const PAGE_WORK_ACTIONS = new Set([
    "fillFields", "patchFields", "fillOwnerFields", "selectAgency", "fillAgencyByPlan", "confirmInfoModal", "fillMaeAgency",
    "pickProvinceRow", "bcaTthcSubmit", "bcaNthSubmit",
    "fieldReviewNext", "guidedClickNext", "guidedSubmit", "selectResultMethod", "attachAuthorizationFile",
    "attachFilesByPlan", "listWalletDocuments", "declarationPreview", "declarationConfirm", "navigate", "fillBcaAgency", "tickCommitBox", "bcaSubmit",
    "prepareBusinessRegistration", "startBusinessRegistration", "attachBusinessDocuments", "bnShowTab", "bnAgency", "bnResult", "bnSubmit", "bnAccountSave",
  ]);
  let pageWorkInFlight = 0;
  let pageWorkEndedAt = 0;
  function sendToContent(payload) {
    const work = PAGE_WORK_ACTIONS.has(payload?.action);
    if (work) {
      pageWorkInFlight += 1;
      pauseMic();
    }
    return new Promise((resolve) => {
      const id = Number(TAB_ID);
      if (!id) return resolve(null);
      try {
        chrome.tabs.sendMessage(id, payload, (res) => {
          void chrome.runtime.lastError;
          if (work) pageSnapshot.logAction(payload, res);
          resolve(res ?? null);
        });
      } catch (_) { resolve(null); }
    }).finally(() => {
      if (!work) return;
      pageWorkInFlight = Math.max(0, pageWorkInFlight - 1);
      pageWorkEndedAt = Date.now();
    });
  }

  // Lệnh điền gửi ngay lúc cổng vừa chuyển sang bước kê khai: eForm chưa dựng xong thì không frame nào nhận ra form
  // (content script im lặng) → kênh đóng, trả null; hoặc khung form có rồi mà các ô chưa render → 0 ô, không lỗi.
  // Báo thẳng kết quả đó thì cán bộ thấy form gần như trống. Điền lại cùng bộ ô là an toàn (như nút "Điền lại
  // thông tin") → chờ cổng dựng xong rồi gửi lại: chưa frame nào trả lời thì thử tới hết danh sách chờ (lượt thử khi
  // form chưa có trả null ngay, không tốn gì); có form mà 0 ô thì thử lại MỘT lần.
  const FILL_RETRY_DELAYS_MS = [800, 1500, 2500, 4000];
  async function sendFillWithRetry(payload) {
    let res = await sendToContent(payload);
    for (let attempt = 0; attempt < FILL_RETRY_DELAYS_MS.length; attempt++) {
      const noFrame = !res;
      const nothingFilled = !!res && !res.error && !(res.filled > 0) && !(res.errors || []).length;
      if (!noFrame && !(nothingFilled && attempt === 0)) break;
      console.warn("[TLND] Điền chưa vào ô nào, chờ cổng dựng form rồi thử lại:", { attempt: attempt + 1, res });
      await new Promise((r) => setTimeout(r, FILL_RETRY_DELAYS_MS[attempt]));
      res = await sendToContent(payload);
    }
    return res;
  }

  // ── Mốc "công dân bấm Gửi hồ sơ" ──
  // Luật nhận diện nút do BE gửi (action arm_submit_watch, nguồn registry.PORTAL_SUBMIT).
  // Cache lại vì chuyển trang sẽ dựng lại content script và mất luật; boot sau đó nạp lại
  // ngay, không phải chờ hết một hồ sơ mới có.
  const SUBMIT_RULES_KEY = "tlnd_submit_rules";

  async function armSubmitWatch(rules) {
    if (!rules || typeof rules !== "object") return;
    try { await chrome.storage.local.set({ [SUBMIT_RULES_KEY]: rules }); } catch (_) {}
    await sendToContent({ action: "setSubmitRules", rules });
  }

  async function restoreSubmitWatch() {
    try {
      const res = await chrome.storage.local.get([SUBMIT_RULES_KEY]);
      const rules = res?.[SUBMIT_RULES_KEY];
      if (rules) await sendToContent({ action: "setSubmitRules", rules });
    } catch (_) {}
  }

  // Content script bắn cú bấm về ĐÂY. Dùng chrome.runtime (không phải postMessage): trang web
  // không gửi được runtime message vào extension nên số liệu không bị trang giả mạo.
  chrome.runtime.onMessage.addListener((msg, sender) => {
    if (msg?.__tlnd === "pageToast") {
      // Toast mới trên trang cổng của tab này (mọi frame) → chụp trang (lib/pageSnapshot.js).
      if (String(sender?.tab?.id || "") === String(TAB_ID)) pageSnapshot.onToast(msg.text);
      return;
    }
    let fromThisDossier = false;
    let clickTabId = Number(TAB_ID) || 0;
    if (msg?.__tlnd === "splitTabClosedRelay") {
      // Tab tách bị đóng: chưa bấm nộp thì BE trừ hồ sơ đó khỏi số phải nộp trước khi mời đánh giá.
      if (String(msg.originTabId || "") !== String(TAB_ID) || !api.conversationId) return;
      void ask(`__event:split_tab_closed:${JSON.stringify({ tab_id: Number(msg.splitTabId) || 0 })}`, "system");
      return;
    }
    if (msg?.__tlnd === "submitClicked") {
      // Cú bấm ngay trên tab của sidebar này.
      fromThisDossier = String(sender?.tab?.id || "") === String(TAB_ID);
    } else if (msg?.__tlnd === "submitClickedRelay") {
      clickTabId = Number(msg.splitTabId) || 0;
      // Cú bấm ở tab TÁCH (chứng thực nhiều hồ sơ) — background chuyển tiếp về đây vì tab tách
      // không có sidebar mang phiên trò chuyện. Mỗi lần là MỘT hồ sơ riêng trên cổng; BE ghi
      // thành sự kiện nộp riêng nên đếm đủ số hồ sơ thay vì chỉ tab đầu.
      fromThisDossier = String(msg.originTabId || "") === String(TAB_ID);
    }
    if (!fromThisDossier) return;                                 // tab khác → kệ
    if (!api.conversationId) return;                              // chưa có hồ sơ nào để chấm
    void ask(`__event:submit_clicked:${JSON.stringify({
      host: String(msg.host || ""), ref: String(msg.ref || ""),
      // Cùng cú bấm background đã gửi thẳng lên BE — mã này để BE không ghi hai lần.
      click_id: String(msg.clickId || ""),
      // Giờ bấm thật: BE phân biệt cú bấm của tab tách với mốc dò chữ của tab gốc.
      clicked_at: Number(msg.clickedAt) || undefined,
      // Giờ máy lúc gửi: BE lấy quãng bấm→gửi (cùng đồng hồ máy) để bù đồng hồ máy quầy lệch.
      sent_at: Date.now(),
      // Đếm hồ sơ tách theo TAB: một tab bấm lại nhiều lần vẫn là một hồ sơ.
      tab_id: clickTabId,
    })}`, "system");
  });

  // Cổng trả lỗi khi đính kèm, engine đang hoãn tệp để thử lại → nói cho công dân biết đang chờ gì,
  // không thì họ tưởng máy treo. Câu cục bộ (không qua BE) vì phải báo NGAY giữa lượt đính kèm.
  // Chặn lặp 30s: chứng thực tách N tab mỗi tab tự báo một lần, không được đọc N lần liền.
  const ATTACH_RETRY_TEXT = "Dạ dịch vụ công đang lỗi, công dân chờ chút tôi đính kèm lại ạ.";
  let attachRetrySaidAt = 0;
  chrome.runtime.onMessage.addListener((msg, sender) => {
    let mine = false;
    if (msg?.__tlnd === "attachRetrying") mine = String(sender?.tab?.id || "") === String(TAB_ID);
    else if (msg?.__tlnd === "attachRetryingRelay") mine = String(msg.originTabId || "") === String(TAB_ID);
    if (!mine || Date.now() - attachRetrySaidAt < 30000) return;
    attachRetrySaidAt = Date.now();
    // Chế độ Mông: đọc bản Mông BE gửi (voice/config localSpeech); BE cũ chưa có thì im — không đọc câu tiếng Việt.
    const hm = voiceLang === "hmong" && _hmongAllowed();
    const speech = String(voiceCfg?.localSpeech?.[hm ? "hmong" : "vi"]?.attachRetry || (hm ? "" : ATTACH_RETRY_TEXT));
    addBotMd(`⚠️ ${ATTACH_RETRY_TEXT}${hm && speech ? `\n\n*${speech}*` : ""}`);
    setStatus("📎 Dịch vụ công đang lỗi — đang đính kèm lại…");
    if (voiceCfg.tts && !ttsMuted && speech) window.__hccTTS?.speak?.(speech, hm ? "hmong" : "vi", () => {});
  });

  // Công dân tự gõ trên form SurveyJS: content/field-review-surveyjs.js đếm lại ô (đã tô lại màu) và báo số mới.
  // BE chỉ lên tiếng khi ô bắt buộc vừa về 0 (hiện nút đi tiếp), còn lại im lặng.
  chrome.runtime.onMessage.addListener((msg, sender) => {
    if (msg?.__tlnd !== "fieldReviewStats" || String(sender?.tab?.id || "") !== String(TAB_ID)) return;
    if (!msg.stats || typeof msg.stats !== "object") return;
    ask(`__event:field_review_status:${JSON.stringify({ stats: msg.stats })}`, "system");
  });

  // Lời cổng nháy ở toast (content/guided-steps.js): BE nói lại cho công dân thấy / nghe — toast hay nằm dưới khung này.
  chrome.runtime.onMessage.addListener((msg, sender) => {
    if (msg?.__tlnd !== "portalAlert" || String(sender?.tab?.id || "") !== String(TAB_ID)) return;
    const text = String(msg.text || "").trim().slice(0, 200);
    if (!text) return;
    ask(`__event:portal_alert:${JSON.stringify({ text })}`, "system");
  });

  // Cổng liz: công dân vừa tích / bỏ tích ô cam kết trên trang (content/liz/one-page.js đang theo dõi ô) → BE báo bước
  // nộp + hiện nút Lưu và nộp hồ sơ (hoặc rút nút khi bỏ tích).
  chrome.runtime.onMessage.addListener((msg, sender) => {
    if (msg?.__tlnd !== "lizCommitChanged" || String(sender?.tab?.id || "") !== String(TAB_ID)) return;
    ask(`__action:liz_commit_report:${JSON.stringify({ source: "change", checked: !!msg.checked, found: true })}`,
      "system");
  });

  // Cổng Bộ Công an: công dân tự tích / bỏ tích ô cam kết trên trang (content/bca/field-review.js theo dõi ô) → BE hiện
  // nút Nộp hồ sơ (hoặc nút tích lại khi bỏ tích).
  chrome.runtime.onMessage.addListener((msg, sender) => {
    if (msg?.__tlnd !== "bcaCommitChanged" || String(sender?.tab?.id || "") !== String(TAB_ID)) return;
    ask(`__event:commit_result:${JSON.stringify({ ok: !!msg.checked, source: "page" })}`, "system");
  });

  // Trang "Chọn trường hợp hồ sơ" tự dò ô (cổng Bộ Công an): ô trên trang đổi sau lượt đọc (cổng tải chậm, công dân tự chọn)
  // → content/laichau/portal.js báo, BE đọc lại và hiện thẻ chọn đúng các ô đang có.
  chrome.runtime.onMessage.addListener((msg, sender) => {
    if (msg?.__tlnd !== "lcCaseChanged" || String(sender?.tab?.id || "") !== String(TAB_ID)) return;
    ask("__action:lc_case_changed", "system");
  });

  function sendToBackground(payload) {
    return new Promise((resolve) => {
      try {
        chrome.runtime.sendMessage(payload, (response) => {
          void chrome.runtime.lastError;
          resolve(response ?? null);
        });
      } catch (_) { resolve(null); }
    });
  }

  chrome.runtime.onMessage.addListener((message, sender) => {
    if (message?.action !== "citizenManualLogoutDetected") return;
    if (Number(sender?.tab?.id) !== Number(TAB_ID)) return;
    void resolveCompletionLogout("manual_logout_click", { notify: true });
  });

  function readActiveSplit() {
    return new Promise((resolve) => {
      if (!TAB_ID) return resolve(null);
      chrome.storage.local.get([ACTIVE_SPLIT_KEY], (res) => {
        if (chrome.runtime.lastError) return resolve(null);
        resolve(res?.[ACTIVE_SPLIT_KEY]?.[TAB_ID] || null);
      });
    });
  }

  function writeActiveSplit(value) {
    return new Promise((resolve) => {
      if (!TAB_ID) return resolve();
      chrome.storage.local.get([ACTIVE_SPLIT_KEY], (res) => {
        const map = res?.[ACTIVE_SPLIT_KEY] || {};
        if (value) map[TAB_ID] = value;
        else delete map[TAB_ID];
        chrome.storage.local.set({ [ACTIVE_SPLIT_KEY]: map }, () => resolve());
      });
    });
  }

  // ── Vòng hội thoại trung tâm ──
  // busy: chống double-submit khi GÕ; chip/card VÀ sự kiện hệ thống đến giữa lượt thì
  // XẾP HÀNG chạy sau — nuốt im lặng là mất thao tác của người dùng.
  let busy = false;
  let pendingReturnReason = "";
  let pendingReturnProcedure = "";
  const pendingQueue = [];
  // Trợ lý hộ kinh doanh: thao tác trên trang (mở khối, trỏ ô, điền ô vừa trả lời) chạy nối đuôi ở nền, KHÔNG giữ
  // busy — chọn tỉnh/xã chờ cổng nạp danh sách, sao chép tài khoản reload cả trang; giữ busy thì câu công dân gõ ngay
  // sau câu hỏi bị submitText bỏ qua. Lưu khối chờ chuỗi này xong mới chạy máy điền.
  let hkdChain = Promise.resolve();
  // File BE dựng theo hội thoại (vd tờ khai bản giấy .docx): tải bằng phiên đăng nhập rồi lưu về máy.
  async function downloadBackendFile(path, filename) {
    try {
      const res = await window.tlndAuth.authFetch(`${BASE_URL}${path}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    } catch (e) {
      addBotMd(`⚠️ Chưa tải được file (${String(e?.message || e)}). Công dân bấm lại nút tải giúp tôi ạ.`);
    }
  }
  // BE khởi động lại (deploy, vài giây tới vài chục giây): lệnh hệ thống / cú bấm nút gửi đúng lúc đó mà bỏ luôn
  // là hội thoại đứng im (BE không biết đã điền / đã đính xong). Thử lại tới khi BE lên lại, tối đa 90 giây. Câu
  // gõ / nói tự do không thử lại — công dân nói lại được. Hết hạn mà chưa vào được: nút "Thử lại".
  const ASK_RETRY_MAX_MS = 90000;
  const isTransientAskError = (e) => [502, 503, 504].includes(e?.status) || (!e?.status && e?.name !== "AbortError");
  async function apiAskRetrying(message, opts, source) {
    const retry = source === "system" || source === "chip";
    const deadline = Date.now() + ASK_RETRY_MAX_MS;
    let attempt = 0;
    for (;;) {
      try {
        const data = await api.ask(message, opts);
        if (attempt) setStatus("");
        return data;
      } catch (e) {
        if (!retry || !isTransientAskError(e) || Date.now() >= deadline) throw e;
        attempt += 1;
        setStatus("⚠️ Máy chủ đang khởi động lại, tôi đang thử lại…", true);
        await new Promise((resolve) => setTimeout(resolve, Math.min(1000 * 2 ** (attempt - 1), 5000)));
      }
    }
  }

  async function ask(message, source = "text", displayText = "", uiOptions = {}) {
    const userInitiated = source === "text" || source === "voice" || source === "chip";
    if (userInitiated) markActivity();
    // Cán bộ chốt sang đính kèm từ sidebar thay vì nút trên cổng → chụp form lúc này (content/form-snapshot).
    if (message === "__action:confirm_review") void sendToContent({ action: "formSnapshotCapture", trigger: "chip:confirm_review" });
    pageSnapshot.onAsk(message);
    if (busy) {
      if (source === "system" || source === "chip") {
        // Trả Promise chỉ resolve sau khi lượt xếp hàng THỰC SỰ gọi xong backend. Queue tách hồ sơ
        // dựa vào đây để chưa xóa recovery marker trước khi attach_report được ghi nhận.
        return await new Promise((resolve) => pendingQueue.push([
          message, source, displayText, uiOptions, resolve,
        ]));
      }
      return;
    }
    // Chọn nơi làm thủ tục/đối tượng chỉ cập nhật cấu hình tại chỗ. Nếu dùng render chung,
    // bubble "đang trả lời" sẽ ép danh sách thủ tục dài cuộn xuống cuối dù backend trả im lặng.
    const preserveScroll = uiOptions?.preserveScroll === true;
    const preservedScrollTop = preserveScroll ? $messages.scrollTop : null;
    const restorePreservedScroll = () => {
      if (preservedScrollTop === null) return;
      $messages.scrollTop = preservedScrollTop;
    };
    busy = true;
    if (!preserveScroll) showTyping();
    try {
      // Form context và cấu trúc bảng đính kèm là hai hợp đồng độc lập. Luôn gửi capability
      // để backend không phát sourceSegments cho extension cũ chưa có engine tách trang.
      const [formResult, attachmentResult, pageResult, declarationResult] = await Promise.all([
        sendToContent({ action: "collectFormContext" }),
        sendToContent({ action: "collectAttachmentContext" }),
        sendToContent({ action: "getPageContext" }),
        sendToContent({ action: "getDeclarationContext" }),
      ]);
      const effectivePageResult = {
        ...(pageResult || {}),
        ...(declarationResult?.ok ? declarationResult : {}),
        taiKhoan: accountAnchorState(formResult),
      };
      const clientContext = {
        url: attachmentResult?.url || effectivePageResult?.url || "",
        detected_procedure: lastReplyData?.procedure_key || undefined,
        // Gửi cùng chính câu lệnh của công dân để backend không dùng docs_target cũ trong
        // khoảng giữa hai nhịp watcher khi SPA vừa chuyển Kê khai → Thành phần hồ sơ.
        page_context: {
          ...docsCompletePagePayload(effectivePageResult),
          // attachmentTarget một mình có thể chỉ là nút "Chọn tệp" ngoài bảng hồ sơ.
          // Số dòng lấy từ collectAttachmentContext là bằng chứng cấu trúc mạnh hơn.
          attachmentComponentCount: Array.isArray(
            attachmentResult?.attachmentContext?.components
          ) ? attachmentResult.attachmentContext.components.length : 0,
          // Nhận ra hồ sơ mở sẵn (BE chat/page_resume.py): tên thủ tục trên trang + bước theo nút đi tiếp đang hiện.
          procedureTitle: String(effectivePageResult?.procedureTitle || "").slice(0, 400),
          wizardButtonStep: Number(effectivePageResult?.wizardButtonStep) || 0,
          ...(kioskBoQuaHoSoMoSan ? { skipResume: true } : {}),
        },
        form_context: formResult?.formContext || {},
        attachment_context: attachmentResult?.attachmentContext || {},
        // Đây là tùy chọn tách giấy tờ BÊN TRONG một file, độc lập với splitMode của
        // hai thủ tục chứng thực (splitMode mở nhiều hồ sơ/tab).
        attachment_preferences: { splitDocuments: attachSplitDocuments, attachMode },
        capabilities: CLIENT_CAPABILITIES,
      };
      kioskBoQuaHoSoMoSan = false;
      if (clientContext.page_context.attachmentTarget
          || clientContext.page_context.attachmentComponentCount > 0) {
        // Các chip sửa Kê khai thuộc bubble cũ nhưng chat là append-only. Khi DOM xác nhận
        // đã sang Thành phần hồ sơ, gỡ chúng để không chạy nhầm pipeline kê khai.
        hideStaleDeclarationActions();
      }
      // Phiên MỚI (Bắt đầu / Trò chuyện mới / về trang chủ) sinh ra với đúng ngôn ngữ đang
      // chọn → câu chào đầu tiên đã là tiếng Mông, không phải chào tiếng Việt rồi mới đổi.
      const preferredLang = (voiceLang === "hmong" && _hmongAllowed()) ? "hmong" : "";
      const data = await apiAskRetrying(message, { source, displayText, clientContext, preferredLang }, source);
      hideTyping();
      await saveJourney({ touch: userInitiated });
      renderReply(data);
      restorePreservedScroll();
      await runActions(data.actions || []);
      return data;
    } catch (e) {
      hideTyping();
      console.warn("[TLND] gọi trợ lý lỗi:", e);
      clientLog("ask_error", { message: String(message || "").slice(0, 300), source, status: e?.status || 0,
        error: String(e?.message || e || "").slice(0, 300) });
      setStatus(`⚠️ Trợ lý chưa trả lời được: ${viError(e)}`, true);
      setTimeout(() => setStatus(""), 5000);
      if ((source === "system" || source === "chip") && isTransientAskError(e)) {
        addBotMd("⚠️ Máy chủ chưa phản hồi, tôi chưa làm tiếp được. Bấm **Thử lại** khi máy chủ đã chạy lại ạ.");
        renderChips([{ label: "🔁 Thử lại", send: message, solid: true }]);
      }
    } finally {
      restorePreservedScroll();
      if (preserveScroll) requestAnimationFrame(restorePreservedScroll);
      busy = false;
      if (pendingReturnReason) {
        const reason = pendingReturnReason;
        const procedureKey = pendingReturnProcedure;
        pendingReturnReason = "";
        pendingReturnProcedure = "";
        returnToStart(reason, { procedureKey });
        return;
      }
      if (pendingQueue.length) {
        const [m, s, dt, queuedUiOptions, resolve] = pendingQueue.shift();
        ask(m, s, dt, queuedUiOptions).then(resolve);
      }
    }
  }

  let lastState = "";
  const DOCS_DONE_STATES = new Set(["filling", "reviewing", "attaching", "choosing_attach_mode", "done"]);
  let lastReplyData = null; // reply gần nhất — dùng để đọc lại câu chào khi bật rảnh tay ở màn chào
  let replyTtsInFlight = 0;
  let completionReturnTimer = null;
  let completionLogoutMonitor = null;
  let completionLogoutState = null;
  // Dấu tài khoản (băm) của công dân vừa xong — lượt dọn phiên dùng để nhận ra tab khác đã là tài khoản người sau.
  let endedCitizenPrincipal = "";
  let completionLogoutGeneration = 0;
  let chatBootStarted = false;
  let chatBootFinished = false;
  // Tài khoản quầy mà khung chat đang hiện (phiên + danh sách thủ tục đã lọc theo tỉnh của nó).
  let chatAccountId = "";
  function currentAccountId() {
    const u = window.tlndAuth?.user;
    return String(u?.id || u?.username || "");
  }

  function completionChoiceButtons() {
    return Array.from(document.querySelectorAll(".chips.logout-choice .chip"));
  }

  function setCompletionChoiceDisabled(disabled) {
    completionChoiceButtons().forEach((button) => { button.disabled = !!disabled; });
  }

  async function completionPrincipalFingerprint(principal) {
    const raw = String(principal?.cccd || principal?.name || "")
      .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
      .replace(/Đ/g, "D").replace(/đ/g, "d").replace(/\s+/g, " ").trim().toUpperCase();
    if (!raw || !globalThis.crypto?.subtle) return "";
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(raw));
    return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
  }

  function stopCompletionLogoutRuntime() {
    completionLogoutGeneration += 1;
    if (completionReturnTimer) { clearTimeout(completionReturnTimer); completionReturnTimer = null; }
    if (completionLogoutMonitor) { clearInterval(completionLogoutMonitor); completionLogoutMonitor = null; }
    anHopDangXuat();
  }

  // Hộp đếm ngược 30 giây cuối trước khi tự đăng xuất (chữ do BE gửi trong action await_logout_choice.warning).
  // Hiện cả lúc card đánh giá còn mở: câu hỏi đăng xuất chỉ ra sau khi đánh giá xong, bỏ qua đánh giá thì
  // cán bộ không hề biết đồng hồ đang chạy. "Đã hiểu" chỉ đóng hộp, đồng hồ chạy tiếp.
  let hopDangXuatHen = null;
  let hopDangXuatDem = null;
  function anHopDangXuat() {
    if (hopDangXuatHen) { clearTimeout(hopDangXuatHen); hopDangXuatHen = null; }
    if (hopDangXuatDem) { clearInterval(hopDangXuatDem); hopDangXuatDem = null; }
    const scrim = document.getElementById("dx-scrim");
    if (scrim) scrim.hidden = true;
  }
  function nutHaiDong(button, vi, hm) {
    button.textContent = vi;
    if (hm) { const sm = document.createElement("small"); sm.textContent = hm; button.appendChild(sm); }
  }
  function hienHopDangXuat(state, generation) {
    const w = state?.warning;
    const scrim = document.getElementById("dx-scrim");
    if (!w || !scrim || state.hopDaDong) return;
    const $so = document.getElementById("dx-so");
    const $chu = document.getElementById("dx-chu");
    const $mong = document.getElementById("dx-chu-mong");
    const conLai = () => Math.max(0, Math.ceil((Number(state.deadline) - Date.now()) / 1000));
    const ve = () => {
      const giay = conLai();
      $so.textContent = String(giay);
      $chu.textContent = String(w.text || "").replace("{s}", String(giay));
    };
    ve();
    $mong.textContent = String(w.textHmong || "");
    $mong.hidden = !w.textHmong;
    const $ok = document.getElementById("dx-da-hieu");
    const $stay = document.getElementById("dx-o-lai");
    nutHaiDong($ok, w.ok || "Đã hiểu", w.okHmong);
    nutHaiDong($stay, w.stay || "Không đăng xuất, nộp thêm hồ sơ", w.stayHmong);
    $ok.disabled = false;
    $stay.disabled = false;
    $ok.onclick = () => {
      if (completionLogoutState) completionLogoutState.hopDaDong = true;
      anHopDangXuat();
    };
    $stay.onclick = () => {
      $ok.disabled = true;
      $stay.disabled = true;
      const label = w.stay || "Không đăng xuất, nộp thêm hồ sơ";
      void (async () => {
        await claimCompletionChoice();
        setCompletionChoiceDisabled(true);
        addUserText(label, w.stayHmong);
        const data = await ask("__action:continue_dossiers", "chip", label);
        if (!(data?.actions || []).some((action) => action.type === "continue_dossiers")) {
          await resumeCompletionChoice();
        }
      })();
    };
    scrim.hidden = false;
    hopDangXuatDem = setInterval(() => {
      if (generation !== completionLogoutGeneration) { anHopDangXuat(); return; }
      ve();
    }, 1000);
    const hm = !!w.textHmong;
    const speech = String((hm ? w.ttsHmong : w.tts) || "");
    if (voiceCfg.tts && !ttsMuted && speech && conLai() >= 20) {
      stopReplyTts();
      window.__hccTTS?.speak?.(speech, hm ? "hmong" : "vi", () => {});
    }
    $ok.focus();
  }

  // Lý do kết thúc chờ đăng xuất → loại sự kiện ghi vào nhật ký hồ sơ (chọn qua nút/giọng nói đã ghi ở BE).
  const COMPLETION_LOGOUT_EVENT = {
    timeout: "logout_timeout",
    manual_logout: "logout_manual",
    portal_session_changed: "logout_manual",
  };

  async function resolveCompletionLogout(reason, { notify = false } = {}) {
    if (!completionLogoutState) return;
    const eventType = COMPLETION_LOGOUT_EVENT[reason];
    if (eventType) void api.reportDossierEvent(completionLogoutState.conversationId, eventType);
    endedCitizenPrincipal = String(completionLogoutState.principal || "");
    stopCompletionLogoutRuntime();
    completionLogoutState = null;
    await writeCompletionLogoutState(null);
    if (notify) {
      setCompletionChoiceDisabled(true);
      setStatus("Đã phát hiện công dân đăng xuất thủ công — tôi đã hủy bộ đếm tự động đăng xuất.");
      setTimeout(() => setStatus(""), 5000);
    }
    console.info("[TLND] kết thúc chờ đăng xuất", { reason });
  }

  async function completionContextChanged(ctx, state, { countLoggedOut = false } = {}) {
    if (!ctx?.ok) return false; // Mất kết nối DOM không được tự suy ra đã logout.
    if (ctx.loginPage) return true;
    const currentPrincipal = await completionPrincipalFingerprint(ctx.principal);
    if (state.principal && currentPrincipal && state.principal !== currentPrincipal) return true;
    if (state.startedLoggedIn && !ctx.loggedIn && !ctx.submitted) {
      state.loggedOutChecks = countLoggedOut ? Number(state.loggedOutChecks || 0) + 1 : 2;
      return state.loggedOutChecks >= 2;
    }
    state.loggedOutChecks = 0;
    return false;
  }

  function armCompletionLogout(state) {
    stopCompletionLogoutRuntime();
    completionLogoutState = { ...state, phase: "pending", loggedOutChecks: 0 };
    const generation = completionLogoutGeneration;
    const remainingMs = Math.max(0, Number(completionLogoutState.deadline) - Date.now());
    completionReturnTimer = setTimeout(async () => {
      completionReturnTimer = null;
      if (generation !== completionLogoutGeneration || completionLogoutState?.phase !== "pending") return;
      const ctx = await readPageContext();
      if (generation !== completionLogoutGeneration || completionLogoutState?.phase !== "pending") return;
      if (await completionContextChanged(ctx, completionLogoutState)) {
        await resolveCompletionLogout("portal_session_changed", { notify: true });
        return;
      }
      // Deadline chỉ được phép xóa đúng phiên vẫn còn hiệu lực tại thời điểm kiểm tra cuối.
      await resolveCompletionLogout("timeout");
      await returnToStart("completed");
    }, remainingMs);

    const warning = completionLogoutState.warning;
    if (warning) {
      const truocMs = Math.max(0, Number(warning.before_ms) || 30000);
      hopDangXuatHen = setTimeout(() => {
        hopDangXuatHen = null;
        if (generation !== completionLogoutGeneration || completionLogoutState?.phase !== "pending") return;
        hienHopDangXuat(completionLogoutState, generation);
      }, Math.max(0, remainingMs - truocMs));
    }

    completionLogoutMonitor = setInterval(async () => {
      if (generation !== completionLogoutGeneration || completionLogoutState?.phase !== "pending") return;
      const ctx = await readPageContext();
      if (generation !== completionLogoutGeneration || completionLogoutState?.phase !== "pending") return;
      if (await completionContextChanged(ctx, completionLogoutState, { countLoggedOut: true })) {
        await resolveCompletionLogout("manual_logout", { notify: true });
      }
    }, 2500);
  }

  async function beginCompletionLogoutWait(delayMs, restored = null, warning = null) {
    const ctx = restored ? null : await readPageContext();
    const deadline = Number(restored?.deadline) || (Date.now() + delayMs);
    const state = {
      deadline,
      conversationId: restored?.conversationId || api.conversationId || "",
      principal: restored?.principal || await completionPrincipalFingerprint(ctx?.principal),
      startedLoggedIn: restored ? restored.startedLoggedIn === true : ctx?.loggedIn === true,
      phase: "pending",
      warning: restored?.warning || warning || null,
    };
    submittedReported = true;
    if (watcherTimer) { clearInterval(watcherTimer); watcherTimer = null; }
    stopIdleTracking();
    handsfree = false;
    rememberHandsfree(false);
    $hfBtn?.classList.remove("active");
    stopVoice?.();
    await writeCompletionLogoutState(state);
    armCompletionLogout(state);
  }

  async function claimCompletionChoice() {
    if (completionLogoutState?.phase !== "pending") return false;
    const state = { ...completionLogoutState, phase: "deciding" };
    stopCompletionLogoutRuntime();
    completionLogoutState = state;
    await writeCompletionLogoutState(state);
    return true;
  }

  async function resumeCompletionChoice() {
    if (!completionLogoutState || completionLogoutState.phase !== "deciding") return;
    const state = { ...completionLogoutState, phase: "pending" };
    await writeCompletionLogoutState(state);
    armCompletionLogout(state);
    setCompletionChoiceDisabled(false);
  }
  async function waitForChatBoot(timeoutMs = 10000) {
    const deadline = Date.now() + timeoutMs;
    while (!chatBootFinished && Date.now() < deadline) {
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    return chatBootFinished && !!api.conversationId;
  }
  function stopReplyTts() {
    replyTtsInFlight = 0;
    window.__hccTTS?.stop?.();
  }
  function setProgress(p) {
    if (!p?.label) return;
    // Chế độ tiếng Mông: nối nhãn bước tiếng Mông sau nhãn Việt (BE gắn labelHmong).
    const hm = p.labelHmong ? ` · ${p.labelHmong}` : "";
    $subtitle.textContent = `Bước ${p.step}/${p.total} · ${p.label}${hm}`;
  }
  // Hướng dẫn bằng video/tài liệu trước câu xác nhận thủ tục: hiện QR + link ngay dưới tin công
  // dân (lời giới thiệu chỉ hiển thị, không đọc), câu "Dạ, công dân làm…" + card nơi làm vẽ và đọc
  // ngay bên dưới. Link + ảnh QR do BE gửi trong action "procedure_guide" (bảng link nằm ở BE).
  function huongDanAction(d) {
    return (d.actions || []).find((a) => a.type === "procedure_guide" && a.url && a.qr_png_base64);
  }
  // Thủ tục đã hiện QR ở lượt xác nhận này: công dân nói gì đó thì BE hỏi lại câu xác nhận — không có
  // cờ này QR sẽ hiện lặp. Rời bước xác nhận / về đầu thì xoá.
  let huongDanDaHien = "";
  function canHuongDanQr(d) {
    return !d.replace_last && d.state === "confirm_procedure"
      && !!huongDanAction(d) && huongDanDaHien !== d.procedure_key
      && (d.cards || []).some((c) => c.kind === "location_picker");
  }
  function hienHuongDanQr(d) {
    huongDanDaHien = d.procedure_key;
    const hd = huongDanAction(d);
    const el = document.createElement("div");
    el.className = "qr-card guide-qr";
    el.innerHTML = `
      <div class="guide-qr-t">${window.escapeHtml(String(hd.intro || ""))
    .replace("“Mở hướng dẫn”", "<mark>“Mở hướng dẫn”</mark>").replace("quét mã QR", "<b>quét mã QR</b>")}</div>
      <img class="qr-img" alt="Mã QR xem hướng dẫn"
        src="data:image/png;base64,${window.escapeHtml(String(hd.qr_png_base64))}">
      <div class="guide-qr-actions">
        <a class="guide-qr-link" href="${window.escapeHtml(hd.url)}" target="_blank"
          rel="noopener noreferrer">Mở hướng dẫn</a>
      </div>`;
    addNode(el);
    // Bấm "Mở hướng dẫn" = công dân xem video ở tab khác → cắt câu đang đọc, kẻo đè tiếng video.
    el.querySelector(".guide-qr-link")?.addEventListener("click", () => {
      markActivity();
      stopReplyTts();
    });
    renderReply(d, { sauHuongDan: true });
  }

  function renderReply(d, opts) {
    // Đã rời màn chọn thủ tục (lượt không kèm thẻ chọn thủ tục, state khác greet) → gỡ lời chào + danh sách khỏi khung
    // chat cho gọn; "Chọn thủ tục khác" thì BE gửi lại thẻ và màn chọn hiện lại. Chạy trước mọi nhánh return sớm.
    if (d.state && d.state !== "greet" && !(d.cards || []).some((c) => c.kind === "service_list")) {
      $messages.querySelectorAll(".svc-block").forEach((n) => n.remove());
    }
    // Lượt LIVE vừa chốt thủ tục có hướng dẫn → QR trước, câu xác nhận vẽ sau (hienHuongDanQr).
    if (!opts?.noTts && !opts?.sauHuongDan && canHuongDanQr(d)) {
      lastReplyData = d;
      hienHuongDanQr(d);
      return;
    }
    if (d.state && d.state !== "confirm_procedure") huongDanDaHien = "";
    lastReplyData = d;
    renderingLiveReply = !opts?.noTts; // khôi phục phiên (noTts) → renderDocOptions không tự chọn Scan
    if (d.lang) syncLangUI(d.lang); // BE là nguồn sự thật về chế độ tiếng Mông
    maybeRestoreHmongLang(d); // phiên MỚI (lang=vi) + máy đã lưu tiếng Mông → khôi phục im lặng
    const prevState = lastState;
    if (d.state) { lastState = d.state; schedulePageWatcher(); }
    // Đã vào chặng làm việc (đã chốt thủ tục) → nối máy quét ở quầy để sẵn sàng bắt tệp. Gọi
    // lại nhiều lần không mở kết nối trùng (connectScanAgent tự canh). Bước chọn/đăng nhập/kết
    // thúc thì không cần theo dõi máy quét.
    if (["guide_login", "ask_doc_method", "qr_waiting", "collecting_docs"].includes(lastState)) {
      connectScanAgent();
    }
    const hasLogoutChoice = (d.chips || []).some((chip) => [
      "__action:logout_citizen", "__action:continue_dossiers",
    ].includes(chip.send));
    const duplicateLogoutChoice = hasLogoutChoice && !!document.querySelector(".chips.logout-choice");
    // Đọc action NGAY ở đây (không chờ runActions chạy sau renderReply) — gỡ sau khi đã dựng
    // lời hỏi mới thì xoá luôn cả cái vừa dựng. Cùng chỗ với collapse_after_tts bên dưới.
    if ((d.actions || []).some((a) => a.type === "drop_stale_ask" && a.tag === "doc_method")) {
      dropStaleDocMethodAsk();
    }
    // Sửa tại chỗ câu xác nhận thủ tục: card nơi làm đã hiện đúng lựa chọn công dân vừa bấm, chỉ
    // còn câu hỏi phải đổi theo. Không vẽ thêm bong bóng/card/chip, không đọc lại. Không tìm thấy
    // bong bóng cũ (vd vừa dựng lại phiên) thì rơi xuống vẽ bình thường.
    if (d.replace_last && d.display_md) {
      const cu = [...$messages.querySelectorAll('.msg.bot[data-ask="confirm-procedure"]')].pop();
      if (cu) {
        cu.className = "msg bot" + botTone(d.display_md);
        cu.innerHTML = window.renderMarkdown(d.display_md);
        gonTenThuTucTrongBong(cu, d.procedure_title);
        return;
      }
    }
    // Lượt chào (BE gắn greeting vào thẻ chọn thủ tục): câu chào ngắn đã nằm ở bong bóng cạnh robot → không vẽ thêm
    // bong bóng chat; câu đầy đủ vẫn đọc qua tts_text. Lượt khác kèm thẻ (chưa nhận ra thủ tục…) vẫn có bong bóng.
    // Kiosk: thẻ chào không có danh sách thủ tục nhưng vẫn là lượt chào.
    const greetCard = (d.cards || []).some((c) => c.kind === "service_list" && c.greeting
      && ((c.items || []).length || c.kiosk));
    // Bong bóng phụ đứng TRƯỚC câu chính (vd "✓ Đã điền…" rồi mới tới câu hỏi ô kế tiếp) — hai việc khác nhau
    // nên tách hai bong bóng; lời đọc vẫn nằm chung trong d.tts_text.
    if (!duplicateLogoutChoice) {
      (d.actions || []).filter((a) => a.type === "lead_message" && a.md).forEach((a) => addBotMd(String(a.md)));
    }
    const $botBubble = (d.display_md && !duplicateLogoutChoice && !greetCard) ? addBotMd(d.display_md) : null;
    // Kết quả đính kèm theo từng tệp: nút xem + khung tệp lỗi phải đứng sát câu "Đã đính kèm x/y tệp", trước câu
    // bước tiếp theo.
    if (!duplicateLogoutChoice) (d.cards || []).filter((c) => c.kind === "attach_files").forEach(renderAttachFiles);
    // Bong bóng phụ đứng SAU câu chính, trước nút (vd báo điền xong → số ô trống → bước tiếp theo).
    if (!duplicateLogoutChoice) {
      (d.actions || []).filter((a) => a.type === "trail_message" && a.md).forEach((a) => addBotMd(String(a.md)));
    }
    // Đánh dấu câu xác nhận thủ tục (đi liền card chọn nơi) để lượt chỉnh nơi làm sửa đúng nó.
    if ($botBubble && d.state === "confirm_procedure"
        && (d.cards || []).some((c) => c.kind === "location_picker")) {
      $botBubble.dataset.ask = "confirm-procedure";
    }
    // Tên thủ tục dài trong câu (in đậm) gọn 2 dòng + "Xem thêm"; lời đọc vẫn đủ tên.
    gonTenThuTucTrongBong($botBubble, d.procedure_title);
    // Bong bóng mở đầu lời hỏi cách cung cấp giấy tờ đi liền với thẻ QR/Scan → gỡ thì gỡ cả cặp.
    if ($botBubble && (d.cards || []).some((c) => c.kind === "doc_options")) {
      $botBubble.dataset.ask = "doc-method";
    }
    // ĐỌC XONG câu này thì THU GỌN panel (kịch bản đăng nhập trên trang SSO → lộ mã QR để quét).
    // Chỉ áp cho reply LIVE (không phải khôi phục phiên noTts, kẻo mở lại tay bị auto-thu-gọn).
    const collapseAfter = !opts?.noTts && (d.actions || []).some((a) => a.type === "collapse_after_tts");
    // Câu hỏi cần công dân trả lời ngay (vd hỏi từng ô còn trống): đọc xong tự mở mic MỘT lượt,
    // kể cả khi không bật Rảnh tay. Riêng màn chọn thủ tục (câu chào): chỉ mở mic khi đang Rảnh tay — bấm
    // "Bắt đầu làm thủ tục" là chọn bằng tay; bắt đầu bằng giọng nói thì Rảnh tay đã bật nên mic vẫn mở.
    if (!opts?.noTts) updateHkdBusy(d);
    const listenAfter = !opts?.noTts && (d.actions || []).some((a) => a.type === "listen_after_tts")
      && !(d.state === "greet" && !handsfree);
    const willSpeak = !duplicateLogoutChoice && !!d.tts_text && voiceCfg.tts && !ttsMuted;
    // noTts: render lại reply CŨ khi khôi phục phiên — không đọc lại câu đã đọc rồi.
    if (opts?.noTts) { /* bỏ đọc */ }
    else if (!duplicateLogoutChoice && d.tts_text && voiceCfg.tts) {
      // Mặc định chuyển bước là CẮT câu cũ, để bot không đọc hướng dẫn đã hết hiệu lực.
      // Hai trường hợp xếp hàng thay vì cắt:
      //   1. fill_report đến ngay sau action điền form — nó là phần tiếp nối của fields_ready,
      //      cắt là mất vế "Xong rồi ạ...".
      //   2. Quầy mà BE bật finishSentenceBeforeNext (Lai Châu): công dân nghe qua lời dịch
      //      tiếng Mông, mất nửa câu là mất hẳn ý.
      // Ngắt lời bằng micro (barge-in) thì VẪN cắt ở cả hai — người nói được ưu tiên.
      // Báo điền xong có bong bóng phụ (vòng bổ sung ô trống) cũng là phần nối tiếp của câu "đang điền".
      const fillTail = (d.actions || []).some((a) => a.type === "trail_message");
      // Thẻ tiến trình nhiều bước: các khung (kết quả điền → kết quả đính kèm → kết luận) nối tiếp nhau trong
      // cùng một lượt xử lý, khung sau tới khi câu trước còn đang đọc.
      const stepsTail = (d.actions || []).some((a) => a.type === "pipeline_steps");
      const queueThisReply = replyTtsInFlight > 0
        && ((prevState === "filling" && (d.state === "reviewing" || fillTail))
          || stepsTail
          || voiceCfg?.finishSentenceBeforeNext === true);
      if (!queueThisReply) stopReplyTts();
      else console.debug("[TLND] xếp TTS sau câu đang đọc, không cắt ngang");
      // Mic đang mở (rảnh tay) mà bot sắp đọc → tắt mic trước, không thì mic thu luôn tiếng loa của bot.
      // Đọc xong onDone / ensureMic mở lại.
      if (handsfree || listenAfter) pauseMic();
      replyTtsInFlight += 1;
      // Rảnh tay: đọc xong tự mở mic nghe lượt kế (docs/03a §5). onDone KHÔNG bắn khi bị ngắt lời.
      window.__hccTTS?.speak?.(d.tts_text, d.tts_lang || "vi", () => {
        replyTtsInFlight = Math.max(0, replyTtsInFlight - 1);
        if (collapseAfter && willSpeak) minimizePanel(); // đọc THẬT xong → thu gọn (mute thì onDone bắn ngay, bỏ qua)
        // Nếu còn câu nối tiếp trong hàng đợi thì chưa mở mic, tránh ASR barge-in cắt câu sau.
        if ((handsfree || listenAfter) && !completionReturnTimer && replyTtsInFlight === 0) listenWhenQuiet();
      });
    } else if (handsfree || listenAfter) {
      // Lượt không có lời đọc (tts tắt, hoặc lượt hệ thống im lặng giữa lúc câu trước còn đang đọc).
      listenWhenQuiet();
    }
    // Không đọc (tts tắt/mute) mà vẫn cần thu gọn → cho ~7s đọc chữ rồi thu gọn.
    if (collapseAfter && !willSpeak) setTimeout(minimizePanel, 7000);
    if (!duplicateLogoutChoice) (d.cards || []).forEach(renderCard);
    if (!duplicateLogoutChoice && d.chips?.length) renderChips(d.chips);
    setProgress(d.progress);
    // Khôi phục phiên (noTts) không dựng card tiến trình — không có WS để chốt nó.
    if (!opts?.noTts) updatePipeFromState(prevState, d);
  }

  // Đang "bấm hộ" một nút theo lời nói (press_chip): câu nói đã hiện thành bong bóng → cú bấm này
  // không thêm bong bóng nhãn nút nữa.
  let chipPressByVoice = false;

  // Màu nút theo nghĩa do BE gắn (chip.tone); tên lạ thì bỏ qua, nút giữ màu thường.
  const CHIP_TONES = new Set(["skip", "back", "stop", "reload"]);
  const CHIP_ICONS = { "__action:new_procedure": "document-text" };
  function renderChips(chips) {
    // Ẩn nút hoàn thành thủ công còn sót trong last_reply của phiên cũ. Luồng mới chỉ
    // kết thúc khi watcher đọc được xác nhận nộp thành công từ chính cổng dịch vụ công.
    chips = chips.filter((c) => c.send !== "__action:finish_procedure");
    // Nút "Kiểm tra lại trang hiện tại" đã bỏ khỏi UI (yêu cầu 22/09/2026). Lọc ở FE chứ
    // không gỡ ở backend: backend còn phải phục vụ bản extension cũ trên chợ đang dùng nút
    // này. Cơ chế verify_portal_state vẫn sống, chỉ không còn nút cho công dân bấm.
    chips = chips.filter((c) => c.send !== "__event:sso_success");
    if (!chips.length) return;
    // Chỉ được có MỘT nút chuyển bước sống trên màn hình. Nút cũ có thể còn sót do khôi phục
    // phiên dựng lại last_reply, hoặc do hai tab cùng phiên cùng báo trạng thái trang — bấm
    // nhầm nút của bước trước là đẩy cổng đi sai bước.
    if (chips.some((c) => c.cta)) {
      document.querySelectorAll(".chip.cta").forEach((el) => el.remove());
    }
    const wrap = document.createElement("div");
    const isLogoutChoice = chips.some((c) => [
      "__action:logout_citizen", "__action:continue_dossiers",
    ].includes(c.send));
    wrap.className = "chips" + (isLogoutChoice ? " logout-choice" : "");
    chips.forEach((c) => {
      const b = document.createElement("button");
      b.type = "button";
      // cta: nút chuyển bước/gửi hồ sơ — to tràn ngang, nổi bật vì đây là việc DUY NHẤT
      // công dân cần làm ở bước đó.
      b.className = "chip" + (c.solid ? " solid" : "") + (c.cta ? " cta" : "")
        + (CHIP_TONES.has(c.tone) ? ` tone-${c.tone}` : "");
      b.dataset.send = c.send || "";
      b.dataset.renderState = lastState || "";
      b.textContent = c.label;
      // Icon đứng trước nhãn theo Figma (vd "Chọn thủ tục khác"): bọc nhãn + dòng Mông vào một cột bên phải icon.
      const chipIcon = CHIP_ICONS[c.send];
      if (chipIcon) {
        b.classList.add("has-ic");
        b.innerHTML = `${VX_ICON[chipIcon]}<span class="chip-tx">${window.escapeHtml(c.label)}</span>`;
      }
      if (c.labelHmong) { // chế độ tiếng Mông: dòng nghiêng nhỏ dưới nhãn Việt
        const hm = document.createElement("span");
        hm.className = "chip-hm";
        hm.textContent = c.labelHmong;
        (b.querySelector(".chip-tx") || b).appendChild(hm);
      }
      // "Đã đưa đủ giấy tờ, xử lý đi": khoá đến khi nhận ≥1 tệp (renderDocProgress mở khoá).
      // Tránh bấm chốt xử lý lúc chưa tải gì lên (nút hiện sẵn ngay khi vừa chọn cách tải).
      if (c.send === "__action:docs_done") {
        $docsDoneChip = b;
        if (!docsReceived) {
          b.disabled = true;
          b.title = "Công dân tải giấy tờ lên trước, tôi mới xử lý được ạ";
        }
      }
      b.addEventListener("click", () => {
        // "Chọn thêm tệp từ máy": mở hộp chọn tệp NGAY trong cú bấm (Chrome chỉ cho mở hộp chọn tệp
        // khi còn trong thao tác người dùng — đợi BE trả lời rồi mới mở là hay bị chặn). Không qua BE:
        // lệnh pick_files của BE bỏ qua hộp chọn khi đã nối máy quét, nên trước đây bấm nút này
        // không có tác dụng gì. Nút dùng lại được nhiều lần → không khoá nhóm chip.
        if (c.send === "__action:pick_files_again" && uploadSid && $fileInput) {
          $fileInput.click();
          return;
        }
        const byVoice = chipPressByVoice;
        chipPressByVoice = false;
        // 1 nhóm chip chỉ bấm 1 lần — disable cả nhóm rồi gửi.
        wrap.querySelectorAll("button").forEach((x) => (x.disabled = true));
        // Nút chốt giấy tờ được chuyển sang holder riêng dưới checklist; vẫn khoá cả
        // chính nó lẫn nhóm nút phụ ban đầu để không bấm đổi cách gửi khi đang xử lý.
        b.closest(".chips")?.querySelectorAll("button").forEach((x) => (x.disabled = true));
        // Chọn/Làm thủ tục khác → xóa phiên thật rồi mở ngay danh sách thủ tục.
        if (c.send === "__action:new_procedure") { changeProcedure(); return; }
        if (!byVoice) addUserText(c.label, c.labelHmong);
        if (["__action:logout_citizen", "__action:continue_dossiers"].includes(c.send)) {
          void (async () => {
            await claimCompletionChoice();
            const data = await ask(c.send, "chip", c.label);
            const expectedAction = c.send === "__action:logout_citizen"
              ? "logout_citizen" : "continue_dossiers";
            if (!(data?.actions || []).some((action) => action.type === expectedAction)) {
              await resumeCompletionChoice();
            }
          })();
          return;
        }
        if (c.send === "__action:docs_done" || c.send === "__event:docs_complete") {
          void submitDocsComplete(c.send, "chip", c.label);
          return;
        }
        // Nút chuyển bước: đọc giá trị các ô bắt buộc NGAY trên trang rồi mới gửi, để backend
        // chặn trước và gọi đúng tên ô còn thiếu thay vì để cổng nháy toast rồi thôi.
        if (c.send === "__action:guided_next") {
          void (async () => {
            const payload = { phase: c.phase || "" };
            if (c.collect === "ownerFields") {
              const res = await sendToContent({
                action: "readOwnerFields", fields: c.fields || [],
              });
              payload.ownerFields = res?.values || {};
            }
            await ask(`__action:guided_next:${JSON.stringify(payload)}`, "chip", c.label);
          })();
          return;
        }
        ask(c.send, "chip", c.label);
      });
      wrap.appendChild(b);
    });
    addNode(wrap);
    placeDocsDoneAfterProgress();
  }

  // Trang nhảy sang bước khác trong lúc trợ lý còn chờ giấy tờ → BE hỏi lại với checklist của
  // bước mới. Lời hỏi cũ phải BIẾN MẤT chứ không chỉ nằm lại phía trên: checklist của nó sai
  // bước (còn ô căn cước chủ hồ sơ) và hai thẻ QR/Scan giống hệt nhau đều bấm được.
  // BE xoá bong bóng đó khỏi lịch sử ở cùng lượt, nên khôi phục phiên cũng không thấy lại.
  function dropStaleDocMethodAsk() {
    document.querySelectorAll('[data-ask="doc-method"]').forEach((el) => el.remove());
  }

  function hideStaleDeclarationActions() {
    document.querySelectorAll([
      '.chip[data-send="__action:refill"]',
      '.chip[data-send="__action:add_documents"]',
    ].join(",")).forEach((button) => {
      // Nút Điều chỉnh được render sau khi đính xong là action hợp lệ của state done,
      // không phải chip Kê khai bị lưu lại trong lịch sử chat.
      if (button.dataset.send === "__action:add_documents"
          && button.dataset.renderState === "done") return;
      const wrap = button.closest(".chips");
      button.remove();
      if (wrap && !wrap.querySelector("button")) wrap.remove();
    });
  }

  // ── Page watcher (docs/07 §2.2): tự nhận đăng-nhập-xong / nộp-thành-công — bỏ chip tay ──
  let watcherTimer = null;
  let watcherTicks = 0;
  let watcherPageStatusInFlight = false;
  let fallbackChipShown = false;
  let infoModalTries = 0;
  let submittedReported = false;

  // Báo BE trạng thái trang (__event:page_status) — BE nhìn tín hiệu THẬT để quyết bước
  // tiếp (chọn cơ quan / xác nhận modal / nhắc điền chủ hồ sơ / vào kê khai), sidebar
  // không tự suy diễn. Trang React render dần → chờ đến khi có tín hiệu có nghĩa mới gửi.
  const pageSignal = (c) => !!(c && (
    c.formKind || c.declarationTarget || c.agencyBlock || c.loginPage || c.vneidLoginCodePrompt
      || c.vneidDataSharingPrompt || c.vneidPasscodePrompt
      || c.infoModal || c.wizardStep || c.attachmentTarget || c.businessHost
      || c.maeAgencyBlock || c.lienThongHome || c.bcaAgencyBlock
      || c.provinceRows || c.provinceLoginDialog || c.bcaTthcPage || c.bcaConfirmPage
  ));
  let lastVneidSidebarDebugSignature = "";
  // Khối người yêu cầu trên tờ khai đã có dữ liệu tài khoản chưa — mốc để BE biết ai đang đăng nhập khi phân vai.
  // "" = không có frame tờ khai; "co" = đọc được họ tên / số; "cho" = tờ khai đã hiện mà cổng chưa đổ dữ liệu (cổng
  // nạp mục này sau khi dựng form); "khong" = chờ quá ACCOUNT_ANCHOR_WAIT_MS (tờ khai không có mục người yêu cầu).
  const ACCOUNT_ANCHOR_WAIT_MS = 10000;
  let accountAnchorSince = 0;
  function accountAnchorState(formResult) {
    const ctx = formResult?.formContext;
    if (!ctx) { accountAnchorSince = 0; return ""; }
    if (String(ctx.applicantFullname || "").trim() || String(ctx.applicantIdentityNumber || "").trim()) {
      accountAnchorSince = 0;
      return "co";
    }
    if (!accountAnchorSince) accountAnchorSince = Date.now();
    return Date.now() - accountAnchorSince >= ACCOUNT_ANCHOR_WAIT_MS ? "khong" : "cho";
  }

  async function readPageContext() {
    const [ctx, form] = await Promise.all([
      readPageContextRaw(),
      sendToContent({ action: "collectFormContext" }),
    ]);
    if (ctx && typeof ctx === "object") ctx.taiKhoan = accountAnchorState(form);
    return ctx;
  }

  async function readPageContextRaw() {
    const [page, modal, business, declaration] = await Promise.all([
      sendToContent({ action: "getPageContext" }),
      sendToContent({ action: "getVneidModalContext" }),
      sendToContent({ action: "getBusinessRuntimeContext" }),
      sendToContent({ action: "getDeclarationContext" }),
    ]);
    const merged = {
      ...(page || {}),
      ...(business?.ok ? business : {}),
      ...(declaration?.ok ? declaration : {}),
    };
    if (modal?.ok) {
      const signature = modal.vneidLoginCodePrompt ? "login-code"
        : modal.vneidDataSharingPrompt ? "data-sharing"
          : modal.vneidPasscodePrompt ? "passcode" : "";
      if (signature && signature !== lastVneidSidebarDebugSignature) {
        console.info("[TLND-VNeID][sidebar] received-modal-context", {
          modal: signature,
          state: lastState,
          conversationId: api.conversationId || null,
        });
        lastVneidSidebarDebugSignature = signature;
      }
      return { ...merged, ...modal, ok: true };
    }
    if (lastVneidSidebarDebugSignature) {
      console.info("[TLND-VNeID][sidebar] modal-closed", {
        previous: lastVneidSidebarDebugSignature,
        state: lastState,
      });
      lastVneidSidebarDebugSignature = "";
    }
    return business?.ok ? { ...merged, ok: true } : page;
  }

  function docsCompletePagePayload(ctx) {
    return {
      // Backend phân biệt context vừa đọc thất bại với lệnh giọng nói dùng target đã lưu.
      pageContextCaptured: !!ctx?.ok,
      wizardStep: Number(ctx?.wizardStep) || 0,
      // Lệnh nói "bước tiếp theo" ở cổng Bắc Ninh đi theo tab đang mở.
      bnTab: Number(ctx?.bnTab) || 0,
      // Cổng Lai Châu: bước của trang (tiêu đề "Bước N - …") cho lệnh nói "bước tiếp theo".
      lcStep: Number(ctx?.lcStep) || 0,
      // Cổng liên thông: bước trên thanh bước — BE nhận ra hồ sơ mở sẵn (mã thủ tục ở URL #/ke-khai/<mã>).
      lienThongStep: Number(ctx?.lienThongStep) || 0,
      formKind: String(ctx?.formKind || ""),
      declarationTarget: !!ctx?.declarationTarget,
      attachmentTarget: !!ctx?.attachmentTarget,
      // Cổng DVC Bộ Công an: trang có khối "Cơ quan thực hiện" chính là trang kê khai (form + cơ quan cùng trang).
      bcaAgencyBlock: !!ctx?.bcaAgencyBlock,
      // eForm Nth cổng Bộ Công an: form kê khai đang hiện (bảng đính kèm dựng sẵn ẩn cùng DOM) → BE điền trước.
      bcaKeKhaiForm: !!ctx?.bcaKeKhaiForm,
      businessHost: !!ctx?.businessHost,
      businessStage: String(ctx?.businessStage || ""),
      // Hộ kinh doanh: loại hồ sơ đọc trên trang (thành lập / thay đổi / chấm dứt / tạm ngừng / cấp lại) — BE nhận ra hồ
      // sơ mở sẵn theo đó (URL HkdOnline không mang thủ tục).
      businessProcedureHint: String(ctx?.businessProcedureHint || ""),
      taiKhoan: String(ctx?.taiKhoan || ""),
    };
  }

  async function submitDocsComplete(command, source = "system", displayText = "") {
    // Chốt khi đợt tệp vừa chọn còn đang tải / phân loại → BE khoá phiên giữa chừng, đợt đó bị từ chối và bị bỏ
    // sót khi điền / đính. Chờ hết đợt đang tải (tối đa bằng thời gian chờ một lượt tải) rồi mới gửi lệnh chốt.
    // Tệp máy quét còn đang lấy từ agent / băm (chưa vào uploadFilesToSession) cũng tính là đang tải.
    const pending = () => uploadsInFlight > 0 || scanUploadingRel.size > 0;
    if (pending()) {
      setStatus("⏳ Chờ tải và phân loại xong giấy tờ vừa đưa rồi tôi xử lý ạ…");
      const deadline = Date.now() + UPLOAD_TIMEOUT_MS;
      while (pending() && Date.now() < deadline) {
        await new Promise((r) => setTimeout(r, 300));
      }
      setStatus("");
    }
    const ctx = await readPageContext();
    const payload = docsCompletePagePayload(ctx);
    return ask(`${command}:${JSON.stringify(payload)}`, source, displayText);
  }
  // Mở từng ô của hộp thoại để đọc lựa chọn là thao tác CÓ HIỆN trên màn hình → nhớ kết quả theo
  // URL một lúc, các lần gửi page_status kế tiếp (thử lại, kiểm tra tay) không mở ô lần nữa.
  let maeDialogRead = { url: "", at: 0, data: null };
  async function readMaeDialogOptions(url) {
    if (maeDialogRead.data && maeDialogRead.url === url && Date.now() - maeDialogRead.at < 15000) {
      return maeDialogRead.data;
    }
    const res = await sendToContent({ action: "readMaeDialogOptions" });
    const data = res?.ok && (res.level || res.agency || res.branch || res.process)
      ? { level: res.level || null, agency: res.agency || null, branch: res.branch || null, process: res.process || null }
      : null;
    maeDialogRead = { url, at: Date.now(), data };
    return data;
  }

  // Bước chủ hồ sơ: cổng đổ dữ liệu tài khoản (ngày cấp, nơi cấp, SĐT, địa chỉ) vào ô SAU khi trang hiện — đọc
  // ngay lúc trang vừa mở thấy ô trống / chưa có ô nào, BE tưởng còn thiếu và xin giấy tờ luôn. Còn thiếu thì
  // đọc lại tới khi số ô đứng yên hai nhịp liền (tối đa ~6 giây) rồi mới báo.
  async function settleOwnerForm(c) {
    const ready = (form) => Number(form?.required) > 0 && Number(form?.missing) === 0;
    let prev = JSON.stringify(c.ownerForm);
    let still = 0;
    for (let i = 0; i < 8 && !ready(c.ownerForm); i++) {
      await new Promise((r) => setTimeout(r, 700));
      const next = await readPageContext();
      if (!next?.ok || next.wizardStep !== 1 || !next.ownerForm) break;
      const sig = JSON.stringify(next.ownerForm);
      c = { ...c, ownerForm: next.ownerForm };
      still = sig === prev && Number(next.ownerForm.required) > 0 ? still + 1 : 0;
      prev = sig;
      if (still >= 2) break;
    }
    return c;
  }

  // selectAgency tự bấm "Nộp trực tuyến" → cổng điều hướng hẳn sang trang kê khai / đăng nhập, content
  // script của trang chọn cơ quan bị huỷ trước khi kịp trả lời → sidebar nhận null dù đã chọn xong.
  // Đọc lại trang: còn khối cơ quan (hoặc mãi không thấy gì) = lỗi thật; đã sang bước khác = xong.
  async function agencyPageMovedOn() {
    for (let i = 0; i < 10; i++) {
      const c = await readPageContext();
      if (c?.ok && pageSignal(c)) return !c.agencyBlock;
      await new Promise((r) => setTimeout(r, 800));
    }
    return false;
  }

  async function sendPageStatus(pre) {
    let c = pre || null;
    for (let i = 0; !c && i < 12; i++) {
      const got = await readPageContext();
      if (got?.ok && pageSignal(got)) { c = got; break; }
      c = null;
      await new Promise((r) => setTimeout(r, 900));
      if (i === 11) c = got; // hết kiên nhẫn → gửi trạng thái cuối (BE im lặng nếu không có gì)
    }
    if (!c?.ok) return;
    // Stepper có thể ở top-frame nhưng khối "Thông tin định danh" nằm trong frame con.
    // Hỏi riêng toàn tab; portal-dvc chỉ trả lời từ frame thật sự chứa khối này.
    if (c.wizardStep === 1 && !c.ownerContext) {
      const owner = await sendToContent({ action: "getOwnerContext" });
      if (owner?.ok && owner.ownerContext) c.ownerContext = owner.ownerContext;
    }
    if (c.wizardStep === 1 && c.ownerForm) c = await settleOwnerForm(c);
    const pageStatus = {
      loggedIn: !!c.loggedIn, formKind: c.formKind || "",
      declarationTarget: !!c.declarationTarget,
      agencyBlock: !!c.agencyBlock, loginPage: !!c.loginPage,
      vneidLoginCodePrompt: !!c.vneidLoginCodePrompt,
      vneidDataSharingPrompt: !!c.vneidDataSharingPrompt,
      vneidPasscodePrompt: !!c.vneidPasscodePrompt,
      loginQrMissing: !!c.loginQrMissing,
      infoModal: !!c.infoModal, wizardStep: c.wizardStep || 0,
      attachmentTarget: !!c.attachmentTarget,
      // Cổng Bắc Ninh: tab đang mở của trang nộp hồ sơ 4 tab (0 = không phải trang đó).
      bnTab: Number(c.bnTab) || 0,
      // Cổng Lai Châu: bước của trang nộp hồ sơ (tiêu đề "Bước N - …", 0 = không phải trang đó).
      lcStep: Number(c.lcStep) || 0,
      bnAgency: String(c.bnAgency || ""),
      bnAccountForm: !!c.bnAccountForm,
      // Trang "chọn nơi và loại" của cổng Bộ NN&MT — BE phát lệnh fill_mae_agency.
      maeAgencyBlock: !!c.maeAgencyBlock,
      // Trang chủ cổng liên thông (đăng nhập xong bị đưa về đây) — BE mở lại link kê khai của thủ tục.
      lienThongHome: !!c.lienThongHome,
      // Khối người yêu cầu trên tờ khai đã có dữ liệu tài khoản chưa (accountAnchorState).
      taiKhoan: String(c.taiKhoan || ""),
      // Khối "Cơ quan thực hiện" của cổng Bộ Công an và đã chọn đủ Tỉnh + Xã chưa.
      bcaAgencyBlock: !!c.bcaAgencyBlock,
      bcaAgencyDone: !!c.bcaAgencyDone,
      // Trang thủ tục của cổng Bộ Công an (sau "Nộp trực tuyến" DVCQG) + mã MaTTHC trên URL — BE bấm "Nộp hồ sơ" bên đó.
      bcaTthcPage: !!c.bcaTthcPage,
      bcaTthcCode: String(c.bcaTthcCode || ""),
      // eForm Nth cổng Bộ Công an: form kê khai đang hiện → BE chưa đính kèm (chờ điền xong, sang trang đính kèm).
      bcaKeKhaiForm: !!c.bcaKeKhaiForm,
      // eForm Nth cổng Bộ Công an: trang xác nhận thông tin nộp (Mã xác nhận + ô chịu trách nhiệm + Nộp hồ sơ).
      bcaConfirmPage: !!c.bcaConfirmPage,
      // Cổng tỉnh (/nop-ho-so): số nút "Nộp hồ sơ" trên bảng thủ tục + dialog "Đăng nhập bằng VNeID" riêng của cổng tỉnh.
      provinceRows: Number(c.provinceRows) || 0,
      provinceLoginDialog: !!c.provinceLoginDialog,
      businessHost: !!c.businessHost,
      businessStage: c.businessStage || "",
      businessPageKey: c.businessPageKey || "",
      businessProcedureHint: c.businessProcedureHint || "",
      businessActive: !!c.businessActive,
      businessResult: c.businessResult || null,
      // Chủ thể dữ liệu VNeID content đọc từ cổng — BE lưu vào conv, ghi biên bản consent.
      principal: c.principal || null,
      // Định danh ở chính khối "Thông tin chủ hồ sơ" — backend dùng để chọn đúng người.
      ownerContext: c.ownerContext || null,
      // Số ô bắt buộc / số ô còn trống ở bước chủ hồ sơ — backend quyết định có xin giấy tờ
      // ngay tại bước này không. Nhánh ủy quyền luôn còn trống 4 ô nên tự rơi vào vế "cần quét".
      ownerForm: c.ownerForm || null,
      // Bảng đính kèm văn bản ủy quyền NGAY ở bước chủ hồ sơ — không phải thành phần hồ sơ.
      authorizationBlock: !!c.authorizationBlock,
      // Chỉ có khi công dân chủ động bấm kiểm tra lại. Backend dùng cờ này để trả lời
      // rõ đang còn ở đăng nhập hay chưa tới hồ sơ, thay vì im lặng như watcher nền.
      manualCheck: !!c.manualCheck,
    };
    // Hộp thoại "Chọn trường hợp giải quyết": gửi kèm danh sách nơi xử lý + trường hợp đọc từ
    // cổng để BE hỏi công dân. KHÔNG nằm trong chữ ký trang của watcher (tránh gửi lặp).
    if (c.maeAgencyBlock && CLIENT_CAPABILITIES.supportsMaeDialogChoice) {
      const dialogOptions = await readMaeDialogOptions(c.url || "");
      if (dialogOptions) pageStatus.maeDialogOptions = dialogOptions;
    }
    const hasVneidModal = pageStatus.vneidLoginCodePrompt
      || pageStatus.vneidDataSharingPrompt || pageStatus.vneidPasscodePrompt;
    if (hasVneidModal) {
      console.info("[TLND-VNeID][sidebar] send-page-status", {
        state: lastState,
        loginCode: pageStatus.vneidLoginCodePrompt,
        dataSharing: pageStatus.vneidDataSharingPrompt,
        passcode: pageStatus.vneidPasscodePrompt,
      });
    }
    const reply = await ask(`__event:page_status:${JSON.stringify(pageStatus)}`, "system");
    if (hasVneidModal) {
      console.info("[TLND-VNeID][sidebar] backend-reply", JSON.stringify({
        received: !!reply,
        state: reply?.state || lastState,
        hasGuide: !!reply?.display_md,
        actions: (reply?.actions || []).map((action) => action.type),
      }));
    }
  }

  async function verifyPortalState() {
    let ctx = null;
    try {
      ctx = await readPageContext();
    } catch (error) {
      console.warn("[TLND] Không đọc được trạng thái trang khi công dân yêu cầu kiểm tra", error);
    }
    // Không đọc được content script cũng là "chưa xác minh được", tuyệt đối không được
    // suy ra đã đăng nhập. Gửi context rỗng để backend trả lời rõ thay vì nút bấm im lặng.
    await sendPageStatus({ ...(ctx?.ok ? ctx : { ok: true }), manualCheck: true });
  }

  // ── Luồng dẫn từng bước: bấm hộ nút của cổng ──
  // Hai hàm này CHẠY NGOÀI lượt ask() (runActions gọi qua setTimeout 0). Gọi ask() từ trong
  // runActions là tự khoá: cờ busy của lượt ngoài chưa tắt nên lượt mới chỉ xếp hàng chờ.
  const GUIDED_NEXT_BLOCKED_MS = 3600;
  const GUIDED_NEXT_WAIT_MS = 15000;
  async function runGuidedNext(phase, expect, ownerFields = null) {
    setStatus("Đang chuyển bước trên trang…");
    // Khôi phục hồ sơ dở: BE nhờ đọc các ô chủ hồ sơ (bản cán bộ đã sửa tay) NGAY trước khi bấm — sang bước sau là
    // form không còn để đọc.
    const owner = ownerFields ? await sendToContent({ action: "readOwnerFields", fields: ownerFields }) : null;
    // Bấm và dò song song: engine content còn rình toast vài giây, chờ nó xong mới dò thì
    // trường hợp THÀNH CÔNG (đa số) cũng phải chờ đủ chừng ấy.
    const press = sendToContent({ action: "guidedClickNext" });
    // Bấm xong chưa chắc đã qua bước (cổng có thể chặn im lặng) → đối chiếu số bước thật
    // trên thanh bước, dùng chính bộ đọc mà watcher trang đang dùng.
    let wizardStep = 0;
    let moved = !expect;
    let res = null;
    press.then((r) => { res = r || {}; }, () => { res = {}; });
    // Cổng nháy lời chặn / nút bị khoá → thôi chờ sau nhịp cũ (~3,6 giây). Không có lời chặn mà trang còn
    // quay tải (máy chủ cổng chậm) thì chờ tiếp tới GUIDED_NEXT_WAIT_MS mới kết luận chưa qua bước.
    const started = Date.now();
    while (!moved) {
      await new Promise((r) => setTimeout(r, 300));
      const ctx = await sendToContent({ action: "getPageContext" });
      wizardStep = Number(ctx?.wizardStep) || 0;
      if (wizardStep === expect) { moved = true; break; }
      const elapsed = Date.now() - started;
      const blocked = !!res && (!!res.message || res.clicked === false);
      if ((blocked && elapsed >= GUIDED_NEXT_BLOCKED_MS) || elapsed >= GUIDED_NEXT_WAIT_MS) break;
    }
    if (!moved && !res) res = await press; // chỉ cần lời cổng báo khi KHÔNG qua được bước
    setStatus("");
    await ask(`__action:guided_step_report:${JSON.stringify({
      phase, ok: moved, message: res?.message || "", wizardStep,
      ...(owner ? { ownerFields: owner.values || {} } : {}),
    })}`, "system");
    // Sang bước chủ hồ sơ → thành phần hồ sơ: đẩy trạng thái trang lên NGAY để bot hỏi cách
    // gửi giấy tờ liền, thay vì chờ tới nhịp watcher kế tiếp (3,5 giây).
    if (moved && (phase === "owner" || phase === "field_review_owner")) await verifyPortalState();
  }

  // Bấm nút "Quay lại" của cổng. Trang lùi bước thì watcher báo page_status như khi công dân tự bấm → BE lùi state theo.
  async function runGuidedBack() {
    setStatus("Đang quay lại bước trước…");
    const res = await sendToContent({ action: "guidedClickBack" });
    setStatus("");
    if (!res?.clicked) await ask("__event:step_back_failed", "system");
  }

  // Lùi về Kê khai: tờ khai nằm trong iframe cổng dựng lại mất vài giây (dữ liệu đổ vào sau khung) → chờ có tờ khai,
  // đếm 2 lần cách nhau để lấy số ô sau khi cổng đổ xong, rồi báo BE (trống → BE điền lại, còn → mời bổ sung).
  const STEP_BACK_SCAN_WAIT_MS = 20000;
  async function runStepBackScan(a) {
    const mark = () => sendToContent({ ...(a.fieldReview || {}), action: "fieldReviewMark" });
    const started = Date.now();
    let marked = null;
    while (!marked?.stats && Date.now() - started < STEP_BACK_SCAN_WAIT_MS) {
      await new Promise((r) => setTimeout(r, 1000));
      marked = await mark();
    }
    if (marked?.stats) {
      await new Promise((r) => setTimeout(r, 2000));
      marked = (await mark()) || marked;
    }
    await ask(`__event:step_back_form:${JSON.stringify({ stats: marked?.stats || null })}`, "system");
  }

  // Tờ khai trong bảng Thành phần hồ sơ: bấm "Khai tờ khai" ở đúng dòng, chờ ĐÚNG mẫu đó mở ra (cổng dựng tờ khai mất
  // vài giây) rồi gửi lệnh điền như công dân bấm "Điền tờ khai". Không mở được → báo BE để quay về hướng dẫn bấm tay.
  const OPEN_EFORM_WAIT_MS = 20000;
  async function runOpenEform(a) {
    setStatus("📝 Đang mở tờ khai…");
    const res = await sendToContent({ action: "openDeclarationEform", row: a.row, label: a.label || "" });
    let opened = false;
    if (res?.clicked) {
      const deadline = Date.now() + OPEN_EFORM_WAIT_MS;
      while (!opened && Date.now() < deadline) {
        await new Promise((r) => setTimeout(r, 500));
        const form = await sendToContent({ action: "collectFormContext" });
        opened = form?.formContext?.formVariant === a.variant;
      }
    }
    setStatus("");
    // fill:false = chỉ mở sẵn lúc vừa tới bước (trước khi xin phép / nhận giấy): mở xong để đó, không mở được cũng im —
    // nhận đủ giấy tờ BE tự mở lại rồi mới điền.
    if (a.fill === false) return;
    if (opened) await ask("__action:fill_eform", "system");
    else await ask(`__event:eform_open_failed:${JSON.stringify({ clicked: !!res?.clicked })}`, "system");
  }

  // Giấy ủy quyền đính vào ô RIÊNG ở bước chủ hồ sơ, ngay sau khi điền xong hai khối.
  // Chạy ngoài lượt ask() như hai hàm dưới — xem chú thích ở trên.
  async function runAttachAuthorizationDoc(a) {
    setStatus("📎 Đang đính kèm giấy ủy quyền…");
    let res = null;
    let error = "";
    try {
      const raw = await fetchSessionFilesAsPayload(a.session_id || uploadSid);
      const file = (raw || []).find((f) => f.name === String(a.fileName || ""));
      // Không lấy đại tệp khác khi không khớp tên: đính nhầm giấy vào ô ủy quyền còn tệ hơn
      // để trống, vì cán bộ nhìn thấy ô đã có tệp thì không kiểm lại nữa.
      if (!file) error = "không thấy tệp giấy ủy quyền trong phiên";
      else res = await sendToContent({ action: "attachAuthorizationFile", file });
    } catch (e) {
      error = String(e?.message || e);
    }
    setStatus("");
    await ask(`__action:authorization_attach_report:${JSON.stringify({
      ok: !!res?.ok,
      error: error || res?.error || (res ? "" : "trang chưa có dòng giấy ủy quyền"),
    })}`, "system");
  }

  // ── Ví cá nhân của cổng (chứng thực bản sao; BE chat/wallet_reuse.py) ──
  // wallet_list: content mở hộp thoại ví để TRANG tự gọi API danh sách (cần token của cổng), trả tên + mã tệp.
  async function runWalletList(a) {
    setStatus("🔎 Đang xem Ví cá nhân trên cổng…");
    let res = null;
    try {
      res = await sendToContent({ action: "listWalletDocuments", limit: a.limit, tabs: a.tabs });
    } catch (e) {
      res = { ok: false, error: String(e?.message || e) };
    }
    setStatus("");
    await ask(`__event:wallet_list:${JSON.stringify({
      ok: !!res?.ok,
      origin: String(res?.origin || ""),
      total: Number(res?.total) || 0,
      items: res?.ok && Array.isArray(res.items) ? res.items : [],
      error: res?.error || (res ? "" : "trang chưa có dòng hồ sơ để mở ví"),
    })}`, "system");
  }

  // ── Đánh giá hồ sơ trên Cổng DVC quốc gia (tài khoản Bắc Ninh — BE chat/dvc_rating.py, content/dvc-rating.js) ──
  // Mở trang "Dịch vụ công của tôi" là đổi trang → khung sidebar dựng lại. Dấu "đang quét" lưu theo tab để sidebar mới
  // (khôi phục phiên) quét tiếp. Chưa đăng nhập thì báo BE một lần; đăng nhập xong cổng đưa sang trang khác của Cổng DVC
  // thì tự mở lại danh sách (tối đa DVC_RATING_MAX_NAVS lần). BE kết thúc lượt đánh giá (dvc_rating_end) thì bỏ dấu.
  const DVC_RATING_PENDING_KEY = `tlnd_dvc_rating_pending_${TAB_ID}`;
  const DVC_RATING_TTL_MS = 15 * 60 * 1000;
  const DVC_RATING_MAX_NAVS = 3;
  let dvcRatingView = null;
  let dvcRatingChain = Promise.resolve();

  function readDvcRatingPending() {
    return new Promise((resolve) => {
      chrome.storage.local.get([DVC_RATING_PENDING_KEY], (r) => {
        void chrome.runtime.lastError;
        resolve(r?.[DVC_RATING_PENDING_KEY] || null);
      });
    });
  }

  function writeDvcRatingPending(value) {
    return new Promise((resolve) => {
      const done = () => { void chrome.runtime.lastError; resolve(); };
      if (value) chrome.storage.local.set({ [DVC_RATING_PENDING_KEY]: value }, done);
      else chrome.storage.local.remove([DVC_RATING_PENDING_KEY], done);
    });
  }

  function reportDvcRatingScan(result) {
    setTimeout(() => { void ask(`__event:dvc_rating_scanned:${JSON.stringify(result)}`, "system"); }, 0);
  }

  async function dvcRatingScanHere(pending) {
    setStatus("🔎 Đang kiểm tra hồ sơ trên Cổng dịch vụ công…");
    const res = await sendToContent({ action: "dvcRatingScan" }).catch(() => null);
    setStatus("");
    if (res?.ok) {
      await writeDvcRatingPending(null);
      reportDvcRatingScan({ ok: true, items: Array.isArray(res.items) ? res.items : [], drafts: Number(res.drafts) || 0 });
      return;
    }
    const ctx = await readPageContext().catch(() => null);
    const login = !!ctx?.loginPage || ctx?.loggedIn === false;
    if (login && pending) await writeDvcRatingPending({ ...pending, loginTold: true });
    reportDvcRatingScan({ ok: false, reason: login ? "login" : String(res?.reason || res?.error || "no_response").slice(0, 40) });
  }

  // Lệnh dvc_rating_scan: đang ở trang danh sách thì quét luôn, không thì mở trang (sidebar mới quét tiếp ở boot).
  async function runDvcRatingScan(a) {
    // Đồng hồ tự đăng xuất (nếu đang chạy) dừng hẳn trong lúc đánh giá; xong BE gửi lại 2 nút đăng xuất / làm tiếp kèm
    // đồng hồ. Khối nút cũ thôi là "khối đăng xuất" để khối mới hiện được (renderReply bỏ khối trùng).
    await resolveCompletionLogout("dvc_rating");
    document.querySelectorAll(".chips.logout-choice").forEach((wrap) => {
      wrap.classList.remove("logout-choice");
      wrap.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    });
    const url = String(a.url || "");
    const pending = { conversationId: api.conversationId || "", url, at: Date.now(), navs: 0, loginTold: false };
    const probe = await sendToContent({ action: "dvcRatingProbe" }).catch(() => null);
    if (probe?.listPage) { await dvcRatingScanHere(pending); return; }
    if (!/^https:\/\/dichvucong\.gov\.vn\//.test(url)) { reportDvcRatingScan({ ok: false, reason: "bad_url" }); return; }
    await writeDvcRatingPending({ ...pending, navs: 1 });
    await saveJourney();
    setStatus("Đang mở Dịch vụ công của tôi…");
    const nav = await sendToContent({ action: "navigate", url });
    if (!nav?.ok) {
      await writeDvcRatingPending(null);
      setStatus("");
      reportDvcRatingScan({ ok: false, reason: "navigate" });
    }
  }

  // Sidebar dựng lại sau khi đổi trang (khôi phục phiên): còn dấu "đang quét" của đúng hội thoại thì quét tiếp.
  async function resumeDvcRatingScan() {
    const pending = await readDvcRatingPending();
    if (!pending) return;
    if (pending.conversationId !== (api.conversationId || "") || Date.now() - Number(pending.at || 0) > DVC_RATING_TTL_MS) {
      await writeDvcRatingPending(null);
      return;
    }
    const probe = await sendToContent({ action: "dvcRatingProbe" }).catch(() => null);
    if (probe?.listPage) { await dvcRatingScanHere(pending); return; }
    const ctx = await readPageContext().catch(() => null);
    if (probe && ctx?.loggedIn === true && !ctx?.loginPage && Number(pending.navs || 0) < DVC_RATING_MAX_NAVS) {
      await writeDvcRatingPending({ ...pending, navs: Number(pending.navs || 0) + 1 });
      await saveJourney();
      await sendToContent({ action: "navigate", url: pending.url });
      return;
    }
    if (!pending.loginTold) {
      await writeDvcRatingPending({ ...pending, loginTold: true });
      reportDvcRatingScan({ ok: false, reason: "login" });
    }
  }

  const dvcFmt = (tpl, vars) => String(tpl || "").replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? ""));

  function setDvcRatingItem(view, no, state, level = "") {
    view.state.set(no, state);
    const row = Array.from(view.el.querySelectorAll(".dvcr-item")).find((r) => r.dataset.no === no);
    if (row) {
      const label = view.levelLabel(level);
      const note = row.querySelector(".dvcr-state");
      row.querySelectorAll(".dvcr-rb").forEach((b) => { b.disabled = state === "busy" || state === "rated" || view.closed; });
      row.querySelector(".dvcr-btns").hidden = state === "rated";
      row.classList.toggle("rated", state === "rated");
      note.hidden = state === "open";
      note.className = `dvcr-state ${state}${state === "rated" ? ` dvcr-${level}` : ""}`;
      note.textContent = state === "busy" ? dvcFmt(view.card.busyLabel, { level: label })
        : state === "rated" ? dvcFmt(view.card.ratedLabel, { level: label })
          : state === "failed" ? view.card.failedLabel || "" : "";
    }
    const all = view.state.size;
    const left = Array.from(view.state.values()).filter((s) => s !== "rated").length;
    const cnt = view.el.querySelector(".dvcr-cnt");
    if (cnt) {
      cnt.textContent = left ? dvcFmt(view.card.countLeft, { left, all }) : dvcFmt(view.card.countDone, { all });
      cnt.classList.toggle("ok", !left);
    }
  }

  // Bấm mức cho một hồ sơ: trợ lý bấm trên trang theo hàng đợi (mỗi lần một hộp xác nhận), báo kết quả về BE.
  function enqueueDvcRating(view, no, level) {
    if (!view || view.closed || !["open", "failed"].includes(view.state.get(no))) return;
    setDvcRatingItem(view, no, "busy", level);
    dvcRatingChain = dvcRatingChain.then(async () => {
      if (view.closed) return;
      markActivity();
      const res = await sendToContent({ action: "dvcRatingClick", no, level }).catch(() => null);
      const ok = !!res?.ok;
      setDvcRatingItem(view, no, ok ? "rated" : "failed", level);
      const report = { no, level, ok, ...(ok ? {} : { error: String(res?.error || "no_response").slice(0, 60) }) };
      setTimeout(() => { void ask(`__event:dvc_rating_result:${JSON.stringify(report)}`, "system"); }, 0);
    });
  }

  function closeDvcRatingView() {
    if (!dvcRatingView) return;
    dvcRatingView.closed = true;
    dvcRatingView.el.querySelectorAll("button").forEach((b) => { if (!b.classList.contains("dvcr-see")) b.disabled = true; });
  }

  // Thẻ hồ sơ chưa đánh giá (mockup "Đánh giá trên Cổng DVC"). Chữ trên thẻ do BE gửi (vi.DVC_RATING_CARD).
  function renderDvcRatingCard(card) {
    const esc = window.escapeHtml;
    const levels = Array.isArray(card.levels) ? card.levels : [];
    const items = (Array.isArray(card.items) ? card.items : []).filter((it) => it && it.no);
    closeDvcRatingView(); // thẻ cũ (khôi phục phiên / quét lại) thôi nhận lệnh
    const el = document.createElement("div");
    el.className = "dvcr-card";
    el.innerHTML = `
      <div class="dvcr-head"><div class="dvcr-tag">${esc(card.title || "")}</div><span class="dvcr-cnt"></span></div>
      <div class="dvcr-sub">${esc(card.sub || "")}</div>
      ${items.map((it, i) => `
        <div class="dvcr-item" data-no="${esc(it.no)}">
          <div class="dvcr-top"><span class="dvcr-n">${i + 1}</span><div class="dvcr-nm">
            <b>${esc(it.name || it.code || "")}</b>
            ${it.status ? `<small><span class="dvcr-st">${esc(it.status)}</span></small>` : ""}
            <small>${esc(dvcFmt(card.nosLabel, { no: it.no }))}</small>
            <small>${esc([it.unit, it.date ? dvcFmt(card.submittedLabel, { date: it.date }) : ""].filter(Boolean).join(" · "))}</small>
          </div></div>
          <div class="dvcr-btns">${levels.map((l) => `
            <button type="button" class="dvcr-rb dvcr-${esc(l.value)}" data-lv="${esc(l.value)}">${esc(l.label)}</button>`).join("")}
          </div>
          <div class="dvcr-state" hidden></div>
          <button type="button" class="dvcr-see">${esc(card.seeLabel || "")}</button>
        </div>`).join("")}
      ${card.drafts ? `<div class="dvcr-info">${esc(dvcFmt(card.draftNote, { drafts: card.drafts }))}</div>` : ""}
      <div class="dvcr-foot">
        ${items.length > 1 ? `<button type="button" class="dvcr-pill dvcr-pri" data-all="1">${esc(card.allLabel || "")}</button>` : ""}
        <button type="button" class="dvcr-pill" data-later="1">${esc(card.laterLabel || "")}</button>
      </div>`;
    addNode(el);
    const view = {
      el, card, closed: false,
      state: new Map(items.map((it) => [it.no, "open"])),
      names: new Map(items.map((it) => [it.no, it.name || it.code || ""])),
      levelLabel: (v) => levels.find((l) => l.value === v)?.label || v,
    };
    dvcRatingView = view;
    items.forEach((it) => setDvcRatingItem(view, it.no, "open"));
    el.addEventListener("click", (e) => {
      const btn = e.target.closest("button");
      if (!btn || btn.disabled) return;
      markActivity();
      const row = btn.closest(".dvcr-item");
      if (btn.classList.contains("dvcr-see") && row) {
        void sendToContent({ action: "dvcRatingShow", no: row.dataset.no });
        return;
      }
      if (view.closed) return;
      if (btn.classList.contains("dvcr-rb") && row) {
        const level = btn.dataset.lv;
        addUserText(dvcFmt(card.pickedUser, { level: view.levelLabel(level), name: view.names.get(row.dataset.no) }));
        enqueueDvcRating(view, row.dataset.no, level);
        return;
      }
      if (btn.dataset.all) {
        btn.disabled = true;
        const label = dvcFmt(card.allUser, { level: view.levelLabel(card.allLevel) });
        addUserText(label);
        void ask(`__action:dvc_rating_all:${JSON.stringify({ level: card.allLevel || "rat" })}`, "chip", label);
        return;
      }
      if (btn.dataset.later) {
        closeDvcRatingView();
        addUserText(card.laterLabel || "");
        void ask("__action:dvc_rating_later", "chip", card.laterLabel || "");
      }
    });
  }

  const WALLET_EXT_BY_TYPE = { "application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png" };
  function walletFileName(item, type) {
    const name = String(item?.name || "tai-lieu").replace(/[\\/:*?"<>|]+/g, " ").trim() || "tai-lieu";
    return /\.[a-z0-9]{2,5}$/i.test(name) ? name : name + (WALLET_EXT_BY_TYPE[type] || ".pdf");
  }

  // wallet_read: tải từng tệp (đường tải của cổng không cần token) rồi gửi vào phiên TẠM của ví — không phải phiên
  // giấy tờ hồ sơ, để giấy công dân chưa chọn không lẫn vào hồ sơ. Từng tệp một: một tệp hỏng không kéo cả lượt.
  async function runWalletRead(a) {
    const sid = String(a.session_id || "");
    const origin = String(a.origin || "");
    const path = String(a.downloadPath || "");
    const items = Array.isArray(a.items) ? a.items : [];
    const usable = !!sid && /^https:\/\/[a-z0-9.-]+\.gov\.vn$/i.test(origin) && path.startsWith("/") && path.includes("{uri}");
    const files = [];
    let failed = 0;
    for (const [index, item] of items.entries()) {
      if (!usable) { failed = items.length; break; }
      setStatus(`📥 Đang tải giấy tờ trong Ví cá nhân ${index + 1}/${items.length}…`);
      try {
        const res = await fetch(origin + path.replace("{uri}", encodeURIComponent(String(item?.uri || ""))),
          { credentials: "omit" });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const blob = await res.blob();
        const type = blob.type || "application/pdf";
        const name = walletFileName(item, type);
        const fd = new FormData();
        fd.append("files", new File([blob], name, { type }), name);
        const up = await uploadSessionFetch(`${BASE_URL}/api/v1/upload-sessions/${encodeURIComponent(sid)}/files`,
          { method: "POST", body: fd, timeoutMs: UPLOAD_TIMEOUT_MS });
        const data = await up.json().catch(() => null);
        if (!up.ok) throw new Error(data?.detail || `HTTP ${up.status}`);
        const fid = data?.accepted?.[0]?.fid;
        if (fid) files.push({ id: String(item?.id || ""), fid });
        else failed += 1;
      } catch (e) {
        failed += 1;
        console.warn("[TLND] Không tải được tệp trong Ví cá nhân:", e);
      }
    }
    setStatus("");
    await ask(`__event:wallet_uploaded:${JSON.stringify({ ok: files.length > 0, files, failed })}`, "system");
  }

  async function previewWalletFile(sid, fid) {
    try {
      const res = await uploadSessionFetch(
        `${BASE_URL}/api/v1/upload-sessions/${encodeURIComponent(sid)}/files/${encodeURIComponent(fid)}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const url = URL.createObjectURL(await res.blob());
      window.open(url, "_blank", "noopener");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      console.warn("[TLND] Không mở được tệp xem trước:", e);
      setStatus("⚠️ Chưa mở được tệp để xem, công dân thử lại ạ.", true);
    }
  }

  // Xem giấy trong ví ở khung xem trước TRÊN TRANG (cùng khung với tệp đã nhận), fid dạng "vi:<uri>": nội dung tải thẳng
  // từ cổng (đường tải không cần token), không qua BE.
  const WALLET_ORIGIN_RE = /^https:\/\/[a-z0-9.-]+\.gov\.vn$/i;
  // giuViTri: chỉ đổi trạng thái chọn (bấm trên thẻ) — khung giữ tệp đang xem, không nhảy về tệp đã mở lúc đầu.
  async function openWalletPreview({ giuViTri = false } = {}) {
    const ctx = walletPreview;
    if (!ctx?.entries.length) return;
    previewDangMo = true;
    previewGhim = true;
    await sendToContent({
      action: "tlndPreviewOpen",
      ghim: true,
      tieuDe: ctx.title,
      bieuTuong: "📂",
      tep: ctx.tep(),
      chiSo: ctx.index,
      giuViTri,
    });
  }

  function taiDuLieuPreviewVi(fid) {
    if (!previewDuLieu.has(fid)) {
      const card = walletPreview?.card || {};
      const origin = String(card.origin || "");
      const path = String(card.downloadPath || "");
      const p = (async () => {
        if (!WALLET_ORIGIN_RE.test(origin) || !path.startsWith("/") || !path.includes("{uri}")) {
          throw new Error("Không mở được tệp trong Ví cá nhân.");
        }
        const res = await fetch(origin + path.replace("{uri}", encodeURIComponent(fid.slice(3))), { credentials: "omit" });
        if (!res.ok) throw new Error(`Không tải được tệp từ Cổng (HTTP ${res.status}).`);
        const blob = await res.blob();
        return { mime: blob.type || "", dataUrl: await blobToDataUrl(blob) };
      })();
      p.catch(() => previewDuLieu.delete(fid));
      previewDuLieu.set(fid, p);
    }
    return previewDuLieu.get(fid);
  }

  function walletSizeText(bytes) {
    const n = Number(bytes) || 0;
    if (!n) return "";
    return n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(2)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`;
  }

  // Thẻ wallet_docs: danh sách đánh số giấy tờ đọc được từ ví. Tick chọn ngay trên thẻ (không hỏi BE từng lần);
  // nói số thì BE vẽ lại thẻ mới với lựa chọn đã cập nhật → thẻ cũ khoá lại.
  // Bản BE gửi `tab` cho từng giấy (supportsWalletPick): hai mục bấm để đổi như hộp thoại ví của cổng — "Tài liệu tải
  // lên" / "Tài liệu được cấp"; số thứ tự liền qua hai mục để câu nói "chọn số 12" vẫn đúng.
  const WALLET_TABS = [
    { key: "uploaded", icon: "📤", label: "Tài liệu tải lên" },
    { key: "issued", icon: "🏛️", label: "Tài liệu được cấp" },
  ];
  // Thẻ ví đang mở trong khung xem trước trên trang (nút chọn ở thanh dưới khung đổi lựa chọn của thẻ này).
  let walletPreview = null;

  function renderWalletDocs(card) {
    document.querySelectorAll(".wallet-card").forEach((el) => {
      el.classList.add("used");
      el.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    });
    const entries = Array.isArray(card.entries) ? card.entries : [];
    const picked = new Set(entries.filter((e) => e.picked).map((e) => Number(e.no)));
    const stats = card.stats || {};
    const tabbed = entries.some((e) => e.tab);
    const tabOf = (e) => (e.tab === "issued" ? "issued" : "uploaded");
    let activeTab = !tabbed || entries.some((e) => tabOf(e) === "uploaded") ? "uploaded" : "issued";
    const inTab = (tab) => entries.filter((e) => !tabbed || tabOf(e) === tab);
    // BE chỉ đưa lên giấy đã ký số; giấy chưa ký số (tên gốc) để ẩn ở cuối mục, chỉ xem tên, không chọn được.
    const hiddenDocs = Array.isArray(card.hidden) ? card.hidden : [];
    const hiddenIn = (tab) => hiddenDocs.filter((h) => !tabbed || (h?.tab === "issued" ? "issued" : "uploaded") === tab);
    const wrap = document.createElement("div");
    wrap.className = "wallet-card";
    const head = document.createElement("div");
    head.className = "wallet-head";
    const title = document.createElement("div");
    title.className = "wallet-title";
    title.textContent = tabbed ? "📂 Giấy tờ trên Cổng DVC" : "📂 Giấy tờ trong Ví cá nhân";
    const count = document.createElement("span");
    count.className = "wallet-count";
    count.textContent = `${entries.length} giấy tờ`;
    title.appendChild(count);
    const sub = document.createElement("div");
    sub.className = "wallet-sub";
    sub.textContent = tabbed ? "Ví cá nhân · bấm mục bên dưới để đổi · mới nhất ở trên" : [
      card.origin ? "Tên gốc trên Cổng" : `Đọc ${Number(stats.read) || 0} tệp`,
      stats.merged ? `gộp ${stats.merged} trang lẻ` : "",
      stats.duplicates ? `bỏ ${stats.duplicates} bản trùng` : "",
      stats.blank ? `bỏ ${stats.blank} tệp trắng` : "",
      stats.renamed ? `đặt lại ${stats.renamed} tên` : "",
    ].filter(Boolean).join(" · ") + " · mới nhất ở trên";
    head.append(title, sub);

    const tabs = document.createElement("div");
    tabs.className = "wallet-tabs";
    tabs.setAttribute("role", "tablist");
    tabs.hidden = !tabbed;
    const tabButtons = WALLET_TABS.map((t) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "wallet-tab";
      b.setAttribute("role", "tab");
      b.dataset.tab = t.key;
      const tabEntries = inTab(t.key);
      const nos = tabEntries.map((e) => Number(e.no));
      const top = document.createElement("span");
      top.className = "wallet-tab-name";
      top.textContent = `${t.icon} ${t.label}`;
      const bottom = document.createElement("span");
      bottom.className = "wallet-tab-sub";
      const badge = document.createElement("b");
      badge.textContent = String(tabEntries.length);
      bottom.append(badge, nos.length ? ` số ${Math.min(...nos)}–${Math.max(...nos)}` : " Không có kết quả");
      b.append(top, bottom);
      b.addEventListener("click", () => {
        if (activeTab === t.key) return;
        markActivity();
        activeTab = t.key;
        refresh();
      });
      return b;
    });
    tabs.append(...tabButtons);
    const note = document.createElement("div");
    note.className = "wallet-note";
    note.textContent = "Bản điện tử do cơ quan cấp cho công dân ở các hồ sơ trước.";
    const empty = document.createElement("div");
    empty.className = "wallet-empty";
    empty.textContent = "Cổng báo “Không có kết quả” ở mục này.";
    const hiddenBox = document.createElement("details");
    hiddenBox.className = "wallet-hidden";
    const hiddenSum = document.createElement("summary");
    const hiddenList = document.createElement("ul");
    const hiddenHint = document.createElement("p");
    hiddenHint.textContent = "Giấy tờ chưa ký số không dùng lại được. Cần thì công dân đưa bản chính để chụp hoặc scan ạ.";
    hiddenBox.append(hiddenSum, hiddenList, hiddenHint);

    const list = document.createElement("div");
    list.className = "wallet-list";
    const go = document.createElement("button");
    go.type = "button";
    go.className = "wallet-go";
    const all = document.createElement("button");
    all.type = "button";
    all.className = "wallet-all";
    const counter = document.createElement("span");
    counter.className = "wallet-hint";
    const metaText = (entry) => [
      entry.date ? String(entry.date).slice(0, 10).split("-").reverse().join("/") : "",
      walletSizeText(entry.size),
    ].filter(Boolean).join(" · ");
    const previewTep = (tabEntries) => tabEntries.map((e) => ({
      fid: `vi:${e.uri}`,
      name: String(e.name || ""),
      meta: ["📂 Cổng DVC", tabbed ? WALLET_TABS.find((t) => t.key === tabOf(e)).label : "Ví cá nhân", metaText(e)]
        .filter(Boolean).join(" · "),
      ...(wrap.classList.contains("used") ? {} : { chon: picked.has(Number(e.no)) }),
    }));
    const openPreview = (entry) => {
      const tabEntries = inTab(tabbed ? tabOf(entry) : "uploaded").filter((e) => e.uri);
      const index = Math.max(0, tabEntries.findIndex((e) => Number(e.no) === Number(entry.no)));
      walletPreview = {
        card,
        title: tabbed ? `Giấy tờ trên Cổng DVC · ${WALLET_TABS.find((t) => t.key === tabOf(entry)).label}`
          : "Giấy tờ trong Ví cá nhân",
        entries: tabEntries,
        index,
        toggle: (no) => {
          if (wrap.classList.contains("used")) return;
          if (picked.has(no)) picked.delete(no); else picked.add(no);
          refresh();
        },
        tep: () => previewTep(tabEntries),
      };
      void openWalletPreview();
    };
    const refresh = () => {
      const tabEntries = inTab(activeTab);
      const shown = new Set(tabEntries.map((e) => Number(e.no)));
      list.querySelectorAll(".wallet-item").forEach((row) => {
        const no = Number(row.dataset.no);
        const on = picked.has(no);
        row.hidden = !shown.has(no);
        row.classList.toggle("on", on);
        row.querySelector(".wallet-row")?.setAttribute("aria-checked", on ? "true" : "false");
      });
      tabButtons.forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === activeTab ? "true" : "false"));
      note.hidden = !tabbed || activeTab !== "issued" || !tabEntries.length;
      empty.hidden = !tabbed || tabEntries.length > 0;
      const tabHidden = hiddenIn(activeTab);
      empty.textContent = tabHidden.length ? "Mục này chưa có giấy tờ nào đã ký số."
        : "Cổng báo “Không có kết quả” ở mục này.";
      hiddenBox.hidden = !tabHidden.length;
      hiddenSum.textContent = `🔒 ${tabHidden.length} giấy tờ chưa ký số ở mục này`;
      hiddenList.replaceChildren(...tabHidden.map((h) => {
        const li = document.createElement("li");
        li.textContent = String(h?.name || "");
        return li;
      }));
      const allOn = tabEntries.length > 0 && tabEntries.every((e) => picked.has(Number(e.no)));
      all.disabled = !tabEntries.length || wrap.classList.contains("used");
      all.textContent = tabbed ? (allOn ? "☑ Bỏ chọn mục này" : "☐ Chọn tất cả mục này")
        : (allOn ? "Bỏ chọn tất cả" : "Chọn tất cả");
      counter.textContent = tabbed ? `Đã chọn ${picked.size}/${entries.length}` : "Bấm để chọn · nói “chọn số 2 và 4”";
      go.textContent = picked.size ? `Dùng ${picked.size} giấy đã chọn` : "Chưa chọn giấy nào";
      go.disabled = !picked.size || wrap.classList.contains("used");
    };
    for (const entry of entries) {
      const no = Number(entry.no);
      const item = document.createElement("div");
      item.className = "wallet-item";
      item.dataset.no = String(no);
      const row = document.createElement("button");
      row.type = "button";
      row.className = "wallet-row";
      row.setAttribute("role", "checkbox");
      const box = document.createElement("span");
      box.className = "wallet-box";
      box.textContent = "✓";
      const num = document.createElement("span");
      num.className = "wallet-no";
      num.textContent = String(no);
      const txt = document.createElement("span");
      txt.className = "wallet-txt";
      const name = document.createElement("span");
      name.className = "wallet-name";
      name.textContent = String(entry.name || "");
      const meta = document.createElement("span");
      meta.className = "wallet-meta";
      const files = Array.isArray(entry.files) ? entry.files : [];
      meta.textContent = [metaText(entry), files.length > 1 ? `gộp ${files.length} tệp` : ""].filter(Boolean).join(" · ");
      const tags = document.createElement("span");
      tags.className = "wallet-tags";
      if (entry.signed) tags.insertAdjacentHTML("beforeend", '<i class="wallet-tag signed">✍️ ĐÃ KÝ SỐ</i>');
      if (entry.inDossier) tags.insertAdjacentHTML("beforeend", '<i class="wallet-tag dup">ĐÃ CÓ TRONG HỒ SƠ</i>');
      if (entry.renamed) tags.insertAdjacentHTML("beforeend", '<i class="wallet-tag fix">ĐẶT LẠI TÊN</i>');
      txt.append(name, tags, meta);
      if (entry.renamed && files.length) {
        const orig = document.createElement("span");
        orig.className = "wallet-orig";
        orig.textContent = `Gốc: ${files[0]}${files.length > 1 ? ` +${files.length - 1} tệp` : ""}`;
        orig.title = files.join(", ");
        txt.appendChild(orig);
      }
      row.append(box, num, txt);
      row.addEventListener("click", () => {
        if (wrap.classList.contains("used")) return;
        markActivity();
        if (picked.has(no)) picked.delete(no); else picked.add(no);
        refresh();
        if (walletPreview?.card === card && previewDangMo) void openWalletPreview({ giuViTri: true });
      });
      item.appendChild(row);
      const fid = Array.isArray(entry.fids) ? entry.fids[0] : "";
      const remote = !!(entry.uri && card.origin && card.downloadPath);
      if (remote || (fid && card.session_id)) {
        const eye = document.createElement("button");
        eye.type = "button";
        eye.className = "wallet-eye";
        eye.title = "Xem giấy tờ";
        eye.setAttribute("aria-label", `Xem giấy tờ số ${no}`);
        eye.textContent = "👁";
        eye.addEventListener("click", () => {
          markActivity();
          if (remote) openPreview(entry);
          else void previewWalletFile(card.session_id, fid);
        });
        item.appendChild(eye);
      }
      list.appendChild(item);
    }
    all.addEventListener("click", () => {
      if (wrap.classList.contains("used")) return;
      const tabEntries = inTab(activeTab);
      const allOn = tabEntries.every((e) => picked.has(Number(e.no)));
      tabEntries.forEach((e) => (allOn ? picked.delete(Number(e.no)) : picked.add(Number(e.no))));
      refresh();
      if (walletPreview?.card === card && previewDangMo) void openWalletPreview({ giuViTri: true });
    });
    go.addEventListener("click", () => {
      if (!picked.size || wrap.classList.contains("used")) return;
      const label = go.textContent;
      wrap.classList.add("used");
      wrap.querySelectorAll("button").forEach((b) => { b.disabled = true; });
      if (walletPreview?.card === card) dongPreviewTuSidebar();
      addUserText(label);
      ask(`${card.pickSend || "__action:wallet_pick"}:${JSON.stringify({ picked: [...picked].sort((x, y) => x - y) })}`,
        "chip", label);
    });
    const tools = document.createElement("div");
    tools.className = "wallet-tools";
    tools.append(all, counter);
    const foot = document.createElement("div");
    foot.className = "wallet-foot";
    foot.appendChild(go);
    wrap.append(head, tabs, tools, note, empty, list, hiddenBox, foot);
    refresh();
    addNode(wrap);
  }

  // Bước chủ hồ sơ: tick "Lưu thông tin mới sửa đổi vào Thông tin định danh" + Xác nhận hộp thoại ghi đè, rồi báo BE.
  async function runSaveOwnerProfile() {
    setStatus("💾 Đang lưu vào Thông tin định danh…");
    let res = null;
    try {
      res = await sendToContent({ action: "saveOwnerProfile" });
    } catch (e) {
      res = { ok: false, error: String(e?.message || e) };
    }
    setStatus("");
    await ask(`__action:save_owner_profile_report:${JSON.stringify({
      ok: !!res?.ok,
      error: res?.error || (res ? "" : "không thấy ô Lưu thông tin trên trang"),
    })}`, "system");
  }

  // Kê khai eForm tư pháp (vòng bổ sung ô): bấm "Xem trước" rồi báo BE. Cổng không mở bản xem trước khi còn ô
  // bắt buộc trống — lúc đó chấm đỏ hiện trong tờ khai, tô lại để BE biết còn mấy ô đỏ.
  // Trợ lý đang tự bấm Xem trước → tín hiệu "bản xem trước vừa mở" của trang là của cú bấm này, không báo trùng.
  let previewByAssistant = false;
  let previewSeenWhileAssistant = false;
  async function runDeclarationPreview(required) {
    previewByAssistant = true;
    previewSeenWhileAssistant = false;
    try {
      setStatus("Đang mở xem trước tờ khai…");
      const res = await sendToContent({ action: "declarationPreview" });
      let stats = null;
      if (!res?.opened) {
        await new Promise((r) => setTimeout(r, 400)); // chấm đỏ của cổng hiện sau cú bấm một nhịp
        const marked = await sendToContent({ action: "fieldReviewMark", required });
        stats = marked?.stats || null;
      }
      setStatus("");
      await ask(`__action:field_review_preview_report:${JSON.stringify({
        opened: !!res?.opened, message: res?.message || "", stats,
      })}`, "system");
      // Cổng mở bản xem trước MUỘN, sau lúc trợ lý đã báo chưa mở được → báo lại là đã mở.
      if (!res?.opened && previewSeenWhileAssistant) reportPreviewSeen();
    } finally {
      previewByAssistant = false;
    }
  }
  function reportPreviewSeen() {
    void ask(`__action:field_review_preview_report:${JSON.stringify({ opened: true, source: "page" })}`, "system");
  }
  // Công dân TỰ bấm "Xem trước" trên trang (hoặc bản xem trước mở muộn) → trợ lý cũng nhận ra và sang bước
  // Xác nhận. Chỉ ở bước tờ khai; BE tự im nếu đã ở bước xem trước/xác nhận hoặc không có vòng bổ sung ô.
  chrome.runtime.onMessage.addListener((message, sender) => {
    if (message?.action !== "declarationPreviewSeen") return;
    if (Number(sender?.tab?.id) !== Number(TAB_ID)) return;
    if (previewByAssistant) { previewSeenWhileAssistant = true; return; }
    if (!["reviewing", "attaching"].includes(lastState)) return;
    markActivity();
    reportPreviewSeen();
  });

  // Bấm "Xác nhận" trong bản xem trước rồi đối chiếu thanh bước: sang Thành phần hồ sơ thật mới báo được.
  async function runDeclarationConfirm(expect) {
    setStatus("Đang xác nhận tờ khai…");
    const res = await sendToContent({ action: "declarationConfirm" });
    let moved = false;
    for (let i = 0; i < 20 && res?.clicked && !moved; i++) {
      await new Promise((r) => setTimeout(r, 300));
      const ctx = await sendToContent({ action: "getPageContext" });
      moved = !expect || Number(ctx?.wizardStep) === expect;
    }
    setStatus("");
    await ask(`__action:field_review_confirm_report:${JSON.stringify({
      ok: moved, noPreview: !!res?.noPreview, message: res?.message || "",
    })}`, "system");
    if (moved) await verifyPortalState(); // đẩy trạng thái trang lên ngay để bước đính kèm chạy liền
  }

  async function runGuidedSubmit(a) {
    setStatus("Đang gửi hồ sơ…");
    const before = await sendToContent({ action: "getPageContext" });
    // Cổng liz: nhãn ô cam kết để engine tích lại trước khi bấm (nút nộp của cổng chỉ mở sau khi tích); commitSelf =
    // công dân tự tích → engine chỉ soát, chưa tích thì không bấm.
    const res = await sendToContent({
      action: "guidedSubmit", commitLabel: a?.commitLabel || "", commitSelf: !!a?.commitSelf,
    });
    // Trang chuyển đi trong lúc chờ phản hồi → khung chứa nút bị huỷ, kênh đóng, không có câu trả lời. Đó là cú bấm đã
    // ăn (cổng đang sang trang kết quả), không phải bấm hụt; trang vẫn đứng yên mới là không có nút để bấm.
    const moved = !res && !!before?.url && (await sendToContent({ action: "getPageContext" }))?.url !== before.url;
    setStatus("");
    // Nộp được hay không do chính cổng trả lời (màn xác nhận / event submitted). Ở đây chỉ
    // báo cú bấm có ăn không: không bấm được, hoặc cổng nháy toast báo thiếu.
    await ask(`__action:guided_submit_report:${JSON.stringify({
      ok: (!!res?.clicked && !res?.message) || moved, message: res?.message || "",
      // Trang nộp một trang soát ô bắt buộc trước khi bấm: thiếu thì không bấm, trả danh sách ô.
      missing: Array.isArray(res?.missing) ? res.missing : [],
      ...(typeof res?.commit === "boolean" ? { commit: res.commit } : {}),
    })}`, "system");
  }

  // Cổng liz, chặng ô cam kết: "watch" = BE vừa dặn tích → theo dõi ô, chỉ báo khi ô đã tích sẵn; "manual" = công dân
  // nói "tích rồi" → luôn báo trạng thái ô.
  async function runLizCommitWatch(a, source) {
    const res = await sendToContent({ action: "lizCommitWatch", commitLabel: a.commitLabel || "" });
    if (source === "watch" && !res?.checked) return;
    await ask(`__action:liz_commit_report:${JSON.stringify({
      source, checked: !!res?.checked, found: !!res?.found,
    })}`, "system");
  }

  // Công dân bấm nút cam "Tích ô cam kết" → trợ lý tích ô trên trang rồi báo BE (hiện nút Lưu và nộp hồ sơ).
  async function runLizCommitTick(a) {
    setStatus("Đang tích ô cam kết…");
    const res = await sendToContent({ action: "lizCommitTick", commitLabel: a.commitLabel || "" });
    setStatus("");
    await ask(`__action:liz_commit_report:${JSON.stringify({
      source: "tick", checked: !!res?.checked, found: !!res?.found,
    })}`, "system");
  }

  // Gạt công tắc "cách nhận kết quả" trên trang rồi báo BE. Ô phụ mọc ra sau khi bật (địa chỉ,
  // người nhận…) thì engine đọc dấu * của chính cổng và trả về đây. Riêng trang nộp một trang của cổng
  // DVC mới, engine điền khối người nhận theo người yêu cầu trên tờ khai trước khi soi ô trống.
  async function runSelectResultMethod(a) {
    setStatus("Đang chọn cách nhận kết quả…");
    const res = await sendToContent({
      action: "selectResultMethod", label: a.label || "", allLabels: a.allLabels || [],
      needsInput: !!a.needsInput,
      // Cổng liz: tích ô cam kết + trạng thái cần có của ô VNPost (không có = engine không đụng ô đó).
      commitLabel: a.commitLabel || "",
      ...(typeof a.postOffice === "boolean" ? { postOffice: a.postOffice } : {}),
      // Cổng liz, câu hỏi VNPost sau ô cam kết: tích ô rồi để công dân tự điền khối người nhận (không điền hộ).
      ...(a.fillRecipient === false ? { fillRecipient: false } : {}),
    });
    setStatus("");
    await ask(`__action:result_method_report:${JSON.stringify({
      method: a.method || "",
      ok: !!res?.ok,
      // Trang nộp một trang của cổng DVC mới: ô người nhận đã điền theo người yêu cầu trên tờ khai.
      filled: Array.isArray(res?.filled) ? res.filled : [],
      missing: Array.isArray(res?.missing) ? res.missing : [],
      error: res?.error || "",
      ...(typeof res?.commit === "boolean" ? { commit: res.commit } : {}),
    })}`, "system");
  }

  // ── Cổng liên thông (6 bước): bấm chuyển bước / quay lại, đọc + đổi cách nhận kết quả, bấm Hoàn thành ──
  // Chạy NGOÀI lượt ask() (runActions gọi qua setTimeout 0) như runGuidedNext.
  // Bước đã báo BE gần nhất của cổng dẫn từng bước (liên thông: lienThongStep; Bộ Xây dựng: wizardStep).
  let lastFamilyStep = 0;
  async function runLienThongMove(a) {
    const expect = Number(a.expect) || 0;
    setStatus(a.back ? "Đang quay lại bước trước…" : "Đang chuyển bước trên trang…");
    const press = sendToContent({ action: "lienThongMove", back: !!a.back });
    let step = 0;
    let moved = false;
    for (let i = 0; i < 16 && !moved; i++) {
      await new Promise((r) => setTimeout(r, 300));
      const ctx = await sendToContent({ action: "getPageContext" });
      step = Number(ctx?.lienThongStep) || 0;
      moved = !!expect && step === expect;
    }
    const res = moved ? null : await press; // chỉ cần lời cổng báo khi KHÔNG qua được bước
    // Cổng chặn ở Kê khai thì tô vàng ô bắt buộc còn trống → tô lại theo 3 màu, đếm cho BE mời bổ sung.
    let stats = null;
    if (!moved && a.fieldReview) {
      const marked = await sendToContent({ ...a.fieldReview, action: "fieldReviewMark" });
      stats = marked?.stats || null;
    }
    if (moved) lastFamilyStep = step; // trợ lý đã nói câu của bước mới → watcher không báo lại
    setStatus("");
    await ask(`__action:lt_step_report:${JSON.stringify({
      ok: moved, expect, step, back: !!a.back, message: res?.message || "", stats,
    })}`, "system");
  }

  async function runLienThongResult(a) {
    const set = a.type === "lien_thong_result_set";
    setStatus(set ? "Đang đổi cách nhận kết quả…" : "Đang đọc cách nhận kết quả…");
    const res = await sendToContent(set
      ? { action: "lienThongResultSet", name: a.name, value: a.value, groups: a.groups || [] }
      : { action: "lienThongResultScan", groups: a.groups || [] });
    setStatus("");
    const report = { groups: res?.groups || [], missing: res?.missing || [] };
    if (set) report.changed = { name: a.name, value: a.value, ok: !!res?.ok };
    await ask(`__action:lt_result_report:${JSON.stringify(report)}`, "system");
  }

  async function runLienThongSubmit() {
    setStatus("Đang nộp hồ sơ…");
    const res = await sendToContent({ action: "lienThongSubmit" });
    setStatus("");
    await ask(`__action:lt_submit_report:${JSON.stringify({
      clicked: !!res?.clicked, missing: res?.missing || [], message: res?.message || res?.error || "",
    })}`, "system");
  }

  // ── Cổng Bộ Xây dựng (wizard 4 bước): bấm Tiếp tục, đọc + đổi hình thức nhận kết quả, bấm Nộp hồ sơ ──
  // Chạy NGOÀI lượt ask() như runGuidedNext. Bước đang mở = wizardStep (content.js đọc mat-step-header).
  async function runBxdMove(a) {
    const expect = Number(a.expect) || 0;
    setStatus("Đang chuyển bước trên trang…");
    const press = sendToContent({ action: "bxdMove" });
    let step = 0;
    let moved = false;
    for (let i = 0; i < 16 && !moved; i++) {
      await new Promise((r) => setTimeout(r, 300));
      const ctx = await sendToContent({ action: "getPageContext" });
      step = Number(ctx?.wizardStep) || 0;
      moved = !!expect && step === expect;
    }
    const res = moved ? null : await press;
    // Form.io chặn ở Thông tin hồ sơ thì báo lỗi dưới từng ô → tô lại theo 3 màu, đếm cho BE mời bổ sung.
    let stats = null;
    if (!moved && a.fieldReview) {
      const marked = await sendToContent({ ...a.fieldReview, action: "fieldReviewMark" });
      stats = marked?.stats || null;
    }
    if (moved) lastFamilyStep = step; // trợ lý đã nói câu của bước mới → watcher không báo lại
    setStatus("");
    await ask(`__action:bxd_step_report:${JSON.stringify({
      ok: moved, expect, step, message: res?.message || "", stats,
    })}`, "system");
  }

  async function runBxdResult(a) {
    const set = a.type === "bxd_result_set";
    setStatus(set ? "Đang đổi hình thức nhận kết quả…" : "Đang đọc hình thức nhận kết quả…");
    const res = await sendToContent(set
      ? { action: "bxdResultSet", name: a.name, value: a.value, groups: a.groups || [] }
      : { action: "bxdResultScan", groups: a.groups || [] });
    setStatus("");
    const report = { groups: res?.groups || [], missing: res?.missing || [] };
    if (set) report.changed = { name: a.name, value: a.value, ok: !!res?.ok };
    await ask(`__action:bxd_result_report:${JSON.stringify(report)}`, "system");
  }

  // ── Cổng Lai Châu (mỗi bước một trang): bước Lệ phí hồ sơ + nút "Đồng ý và tiếp tục" ──
  async function runLcResult(a) {
    const set = a.type === "lc_result_set";
    setStatus(set ? "Đang chọn trên trang…" : "Đang đọc các ô chọn trên trang…");
    const res = await sendToContent(set
      ? { action: "lcResultSet", name: a.name, value: a.value, groups: a.groups || [] }
      // prepare:false = chỉ đọc lại (vd sau khi cổng chặn "Đồng ý và tiếp tục"), không làm sẵn gì thêm.
      : { action: "lcResultScan", groups: a.groups || [], ...(a.prepare === false ? { prepare: false } : {}),
        // presets: ô trợ lý tự chọn trước (vd cơ quan giải quyết theo tỉnh công dân chọn lúc đầu — hộ chiếu 1.001456).
        ...(Array.isArray(a.presets) && a.presets.length ? { presets: a.presets } : {}) });
    setStatus("");
    const report = { groups: res?.groups || [], missing: res?.missing || [], prepared: res?.prepared || [] };
    if (set) report.changed = { name: a.name, value: a.value, ok: !!res?.ok };
    await ask(`__action:lc_result_report:${JSON.stringify(report)}`, "system");
  }

  // Bấm hợp lệ thì cổng tải trang mới (sidebar tải lại theo, watcher báo bước mới) → chỉ báo BE khi bị chặn.
  async function runLcNext() {
    setStatus("Đang bấm Đồng ý và tiếp tục…");
    const res = await sendToContent({ action: "lcNext" });
    setStatus("");
    if (res?.clicked && !res?.message) return;
    await ask(`__action:lc_step_report:${JSON.stringify({
      clicked: !!res?.clicked, message: res?.message || res?.error || "",
    })}`, "system");
  }

  // ── Cổng DVC Bộ Công an: nút Nộp hồ sơ — soát ô bắt buộc + ô cam kết rồi bấm nút nộp của trang (content/bca/field-review.js)
  async function runBcaSubmit(a) {
    setStatus("Đang nộp hồ sơ…");
    const res = await sendToContent({ ...a, action: "bcaSubmit" });
    setStatus("");
    await ask(`__action:bca_submit_report:${JSON.stringify({
      clicked: !!res?.clicked, stage: res?.stage || "", button: res?.button || "", confirm: !!res?.confirm,
      missing: res?.missing || [], stats: res?.stats || null, message: res?.message || res?.error || "",
      // Trang không trả lời lệnh (content/bca/field-review.js chưa nạp vào tab) → BE nhắc Tải lại extension + F5.
      noEngine: !res,
    })}`, "system");
  }

  async function runBxdSubmit() {
    setStatus("Đang nộp hồ sơ…");
    const res = await sendToContent({ action: "bxdSubmit" });
    setStatus("");
    await ask(`__action:bxd_submit_report:${JSON.stringify({
      clicked: !!res?.clicked, missing: res?.missing || [], message: res?.message || res?.error || "",
      // Ô bắt buộc còn trống ở bước nhận kết quả (Quảng Trị chọn bưu chính: Tỉnh/TP) — BE nêu tên ô.
      fields: res?.fields || [],
      // Bấm được mà trang không sang bước: moved=false + các ô cổng tô đỏ (BE bản cũ bỏ qua hai khoá này).
      ...(typeof res?.moved === "boolean" ? { moved: res.moved, invalid: res?.invalid || [] } : {}),
    })}`, "system");
  }

  // ── Cổng Bắc Ninh (4 tab cùng trang): chuyển tab, đọc / chọn nơi nhận kết quả, bấm Nộp hồ sơ ──
  // Chạy NGOÀI lượt ask() như runBxdMove. Tab đang mở = bnTab (content/bacninh/tab-flow.js).
  async function runBnTab(a) {
    const expect = Number(a.expect) || 0;
    setStatus("Đang chuyển phần trên trang…");
    await sendToContent({ action: "bnShowTab", tab: a.tab || "" });
    let tab = 0;
    for (let i = 0; i < 10 && tab !== expect; i++) {
      const ctx = await sendToContent({ action: "getPageContext" });
      tab = Number(ctx?.bnTab) || 0;
      if (tab !== expect) await new Promise((r) => setTimeout(r, 300));
    }
    const ok = !!expect && tab === expect;
    if (ok) lastFamilyStep = tab; // trợ lý đã nói câu của tab mới → watcher không báo lại
    setStatus("");
    await ask(`__action:bn_tab_report:${JSON.stringify({ ok, expect, tab })}`, "system");
  }

  async function runBnAgency(a) {
    setStatus(a.value ? "Đang chọn cơ quan tiếp nhận…" : "Đang đọc danh sách cơ quan tiếp nhận…");
    const res = await sendToContent({ action: "bnAgency", value: a.value || "" });
    setStatus("");
    const report = { selected: res?.selected || "", options: res?.options || [] };
    if (a.value) report.changed = { value: a.value, ok: !!res?.ok };
    await ask(`__action:bn_agency_report:${JSON.stringify(report)}`, "system");
  }

  async function runBnAccountSave() {
    setStatus("Đang lưu thông tin tài khoản…");
    const res = await sendToContent({ action: "bnAccountSave" });
    setStatus("");
    // null = trang đã chuyển đi sau khi bấm Lưu (content script của trang cũ mất) → coi như lưu được.
    await ask(`__action:bn_account_report:${JSON.stringify({
      clicked: res ? !!res.clicked : true, message: res?.message || "", gone: !res,
    })}`, "system");
  }

  async function runBnResult(a) {
    const set = !!a.value || Array.isArray(a.postal);
    setStatus(set ? "Đang chọn nơi nhận kết quả…" : "Đang đọc nơi nhận kết quả…");
    const res = await sendToContent({
      action: "bnResult", value: a.value || "", point: a.point || "", postal: Array.isArray(a.postal) ? a.postal : null,
    });
    setStatus("");
    const report = {
      checked: res?.checked || "", options: res?.options || [], point: res?.point || "", points: res?.points || [],
      postal: res?.postal || [],
    };
    if (set) {
      report.changed = Array.isArray(a.postal) ? { postal: a.postal, ok: !!res?.ok }
        : { value: a.value, point: a.point || "", ok: !!res?.ok };
    }
    await ask(`__action:bn_result_report:${JSON.stringify(report)}`, "system");
  }

  async function runBnSubmit() {
    setStatus("Đang nộp hồ sơ…");
    const res = await sendToContent({ action: "bnSubmit" });
    setStatus("");
    await ask(`__action:bn_submit_report:${JSON.stringify({
      clicked: !!res?.clicked, message: res?.message || res?.error || "", missing: res?.missing || "",
      checked: res?.checked || "", options: res?.options || [], point: res?.point || "", points: res?.points || [],
      postal: res?.postal || [],
    })}`, "system");
  }

  let lastPageSig = "";
  // Bước wizard đã báo BE lúc state done (result_step_watch) — chỉ báo lại khi số bước đổi.
  let doneWizardStep = 0;
  const WATCH_STATES = [
    "guide_login", "ask_doc_method", "qr_waiting", "collecting_docs",
    "owner_waiting_next", "attaching", "done", "filling",
    // Đang hỏi nơi xử lý / trường hợp: công dân tự bấm Đồng ý trên cổng thì BE phải biết.
    "choose_mae_dialog",
  ];
  // Sau khi trợ lý điền chủ hồ sơ, công dân có thể tự gõ nốt ô còn trống trên trang thay vì trả lời: số ô còn trống
  // đổi thì báo BE để BE tự thấy đủ và đưa nút sang bước tiếp. Chỉ ở owner_waiting_next — các state khác giữ chữ ký cũ.
  const ownerFormSig = (ctx) => (lastState === "owner_waiting_next" && ctx.wizardStep === 1 && ctx.ownerForm
    ? `${Number(ctx.ownerForm.required) || 0}/${Number(ctx.ownerForm.missing) || 0}` : "");
  const isWatchedState = () => WATCH_STATES.includes(lastState)
    && (lastState !== "filling" || lastReplyData?.procedure_key === "dang-ky-kinh-doanh");
  // Màn danh sách thủ tục: công dân có thể tự mở hồ sơ trên cổng sau khi đã bấm Bắt đầu. Hồ sơ trên trang đổi (tên thủ
  // tục + bước của wizard tư pháp, hoặc trang nộp một trang) thì báo BE (chat/page_resume.py) để mời đi tiếp từ bước đó; BE tự đọc page_context của lượt, im lặng nếu không
  // phải hồ sơ đi tiếp được.
  let resumeProbeTimer = null;
  let resumeProbeSig = "";
  function scheduleResumeProbe() {
    if (lastState !== "greet") {
      if (resumeProbeTimer) { clearInterval(resumeProbeTimer); resumeProbeTimer = null; }
      return;
    }
    if (resumeProbeTimer) return;
    resumeProbeTimer = setInterval(async () => {
      if (lastState !== "greet") { clearInterval(resumeProbeTimer); resumeProbeTimer = null; return; }
      if (busy) return;
      const c = await sendToContent({ action: "getPageContext" });
      const sig = resumeSig(c);
      if (sig === resumeProbeSig || lastState !== "greet" || busy) return;
      resumeProbeSig = sig;
      if (sig) void ask("__event:page_resume_probe", "system");
    }, 3000);
  }
  // Chữ ký hồ sơ đang mở trên trang (rỗng = không phải hồ sơ đi tiếp được). Kiosk bấm "Trò chuyện mới" ghi chữ ký trang
  // hiện tại để lời chào kế tiếp không mời lại đúng hồ sơ vừa bỏ (tải lại trang thì sidebar dựng mới, mời lại như thường).
  function resumeSig(c) {
    const step = Number(c?.wizardStep) || 0;
    const wizard = c?.procedureTitle && step && Number(c.wizardButtonStep) === step ? `${c.procedureTitle}|${step}` : "";
    // Trang nộp một trang (tư pháp mới): URL nop-ho-so mang formalityId + form SurveyJS đã dựng.
    const onePage = c?.formKind === "surveyjs" && /[?&]formalityId=/.test(String(c?.url || "")) ? String(c.url) : "";
    // Cổng iGate (Bộ Y tế): trang kê khai (tên ở h2 + thanh bước) hoặc trang chọn trường hợp (URL mang MaTTHC).
    const url = String(c?.url || "");
    const igate = c?.procedureTitle && step && /\/padsvc\/apply-online\//.test(url) ? `${c.procedureTitle}|${step}`
      : (/\/nps\/apply\?(?:.*&)?MaTTHC=/.test(url) ? url : "");
    // Cổng Bộ VHTTDL: trang nộp một trang mang MaTTHC + form liz đã dựng. Cổng Lai Châu: bước 2–3 có tiêu đề mang mã TTHC.
    const ownPortal = c?.formKind === "liz" && /^https:\/\/dichvucong\.bvhttdl\.gov\.vn\/nop-ho-so\?(?:.*&)?MaTTHC=/.test(url)
      ? url : (c?.procedureTitle && Number(c?.lcStep) >= 2 ? `${c.procedureTitle}|lc${c.lcStep}` : "");
    const lienThong = /^https:\/\/lienthong\.dichvucong\.gov\.vn\/#\/ke-khai\/[0-9.]+/.test(url) && Number(c?.lienThongStep) > 0
      ? `${url}|${c.lienThongStep}` : "";
    // Cổng DVC Bộ Công an: trang chọn trường hợp (URL mang mã nội bộ) hoặc trang nhập thông tin (tiêu đề mang mã TTHC).
    const bca = /^https:\/\/dichvucong\.bocongan\.gov\.vn\//.test(url)
      ? (/\/chon-truong-hop-ho-so\?(?:.*&)?ma-thu-tuc-public=/.test(url) ? url
        : (c?.bcaKeKhaiForm && c?.procedureTitle ? `${c.procedureTitle}|bca` : ""))
      : "";
    // Cổng cư trú / căn cước Bộ Công an: hồ sơ một trang /portal/p/home/<trang>.html (tham số TT phân biệt thủ tục).
    const cuTru = c?.bcaAgencyBlock && /^https:\/\/dichvucong\.dancuquocgia\.gov\.vn\/portal\/p\/home\/[\w-]+\.html/.test(url)
      ? url : "";
    // Cổng Bắc Ninh: trang nộp 4 tab cùng trang, URL mang maThuTucHanhChinh + tab đang mở.
    const bacNinh = Number(c?.bnTab) > 0 && /[?&]_org_bn_hoso_noptructuyen_maThuTucHanhChinh=/.test(url)
      ? `${url}|${c.bnTab}` : "";
    // Hộ kinh doanh HkdOnline: đang trong hồ sơ (trang Khối dữ liệu) và đọc được loại hồ sơ.
    const hkd = c?.businessHost && ["main", "main-root"].includes(c?.businessStage) && c?.businessProcedureHint
      ? `${c.businessProcedureHint}|${c.businessStage}|${url}` : "";
    const sig = wizard || onePage || igate || ownPortal || lienThong || bca || cuTru || bacNinh || hkd;
    return sig;
  }
  function schedulePageWatcher() {
    scheduleResumeProbe();
    if (!isWatchedState()) {
      if (watcherTimer) { clearInterval(watcherTimer); watcherTimer = null; }
      return;
    }
    if (watcherTimer) return; // đang chạy
    watcherTicks = 0;
    watcherTimer = setInterval(async () => {
      watcherTicks += 1;
      // Không tự hết hạn watcher theo từng chặng. Công dân có thể cần nhiều phút để đăng
      // nhập, chụp giấy tờ, rà soát chủ hồ sơ/kê khai hoặc nộp hồ sơ; nếu dừng sau 60 nhịp
      // thì lần chuyển trang sau đó sẽ bị bỏ lỡ. Vòng đời chung đã được chặn bởi idle timeout,
      // đổi phiên và returnToStart nên không cần thêm một timeout cục bộ dễ làm đứt luồng.
      if (!isWatchedState()) {
        clearInterval(watcherTimer); watcherTimer = null; return;
      }
      if (lastState !== "done") doneWizardStep = 0;
      const ctx = await readPageContext();
      if (!ctx?.ok) return;
      loginPageNow = !!ctx.loginPage;
      // Trang SPA đổi bước không reload → theo dõi CHỮ KÝ tín hiệu, đổi mới báo BE
      // (loggedIn không tính: trang chi tiết cũng có user-dropdown khi đã đăng nhập).
      const businessResultSig = ctx.businessResult
        ? `${ctx.businessResult.createdAt || 0}:${ctx.businessResult.ok ? 1 : 0}` : "";
      const sig = `${ctx.formKind}|${ctx.wizardStep || 0}|${ctx.lienThongStep || 0}|${ctx.declarationTarget ? 1 : 0}|${ctx.infoModal ? 1 : 0}|${ctx.agencyBlock ? 1 : 0}|${ctx.attachmentTarget ? 1 : 0}|${ctx.vneidLoginCodePrompt ? 1 : 0}|${ctx.vneidDataSharingPrompt ? 1 : 0}|${ctx.vneidPasscodePrompt ? 1 : 0}|${ctx.businessStage || ""}|${ctx.businessPageKey || ""}|${ctx.businessActive ? 1 : 0}|${businessResultSig}|${ctx.maeAgencyBlock ? 1 : 0}|${ctx.bcaAgencyBlock ? 1 : 0}|${ctx.bcaAgencyDone ? 1 : 0}|${ctx.bcaKeKhaiForm ? 1 : 0}|${ctx.loginQrMissing ? 1 : 0}|${ownerFormSig(ctx)}|${ctx.bnAgency || ""}|${ctx.bnAccountForm ? 1 : 0}|${ctx.provinceRows || 0}|${ctx.provinceLoginDialog ? 1 : 0}|${ctx.taiKhoan || ""}|${ctx.lienThongHome ? 1 : 0}`;
      const watchesDocsTarget = ["ask_doc_method", "qr_waiting", "collecting_docs"].includes(lastState);
      // Trong bước đính kèm, probe lại định kỳ kể cả chữ ký DOM không đổi. Đây là đường
      // phục hồi bền nếu attach_ready/pipeline_error bị mất lúc WebSocket rớt.
      const attachRecoveryProbe = lastState === "attaching"
        && (ctx.wizardStep === 3 || ctx.attachmentTarget)
        && watcherTicks % 5 === 0;
      // Cổng liên thông / Bộ Xây dựng: đổi bước (công dân tự bấm trên trang) thì báo ở MỌI state đang theo dõi — trợ lý
      // dẫn tiếp từ bước mới (xem lại tờ khai, nhận kết quả…), kể cả khi đã đính kèm xong (state done).
      const familyStep = lastReplyData?.lien_thong ? Number(ctx.lienThongStep) || 0
        : lastReplyData?.bxd ? Number(ctx.wizardStep) || 0
          : lastReplyData?.lai_chau ? Number(ctx.lcStep) || 0
            : lastReplyData?.bac_ninh ? Number(ctx.bnTab) || 0 : 0;
      const stepMoved = !!familyStep && familyStep !== lastFamilyStep;
      if (stepMoved && !watcherPageStatusInFlight) {
        lastFamilyStep = familyStep;
        lastPageSig = sig;
        watcherPageStatusInFlight = true;
        try {
          await sendPageStatus(ctx);
        } finally {
          watcherPageStatusInFlight = false;
        }
      } else if ((lastState === "guide_login" || watchesDocsTarget
          || lastState === "owner_waiting_next" || lastState === "attaching"
          || (lastState === "filling" && ctx.businessHost))
          && pageSignal(ctx) && (sig !== lastPageSig || attachRecoveryProbe)
          && !watcherPageStatusInFlight) {
        lastPageSig = sig;
        watcherPageStatusInFlight = true;
        // QR guide đã thu gọn panel nhưng giữ iframe sống. Khi một trong ba modal xác thực
        // xuất hiện, đánh thức đúng iframe/conversation cũ trước khi phát câu hướng dẫn.
        if (lastState === "guide_login" && (
          ctx.vneidLoginCodePrompt || ctx.vneidDataSharingPrompt || ctx.vneidPasscodePrompt
          || ctx.loginQrMissing
        )) restorePanel();
        try {
          await sendPageStatus(ctx);
        } finally {
          watcherPageStatusInFlight = false;
        }
      } else if (lastState === "guide_login" && watcherTicks >= 17 && !fallbackChipShown) {
        // ~60s chưa tự nhận ra → tự đọc lại DOM một lần thay vì hiện nút cho công dân bấm
        // (nút "Kiểm tra lại trang hiện tại" đã bỏ khỏi UI, yêu cầu 22/09/2026).
        fallbackChipShown = true;
        void verifyPortalState();
      } else if (!submittedReported && (
        (lastState === "done" && (ctx.submitted || ctx.submittedToast))
        // Toast "Gửi hồ sơ thành công" là lưới đỡ khi cú bấm nộp lọt: BE báo được nhận ở mọi bước
        // (submit_anywhere) thì báo luôn, không chờ tới bước cuối. Cổng khác vẫn như cũ.
        || (ctx.submittedToast && lastReplyData?.submit_anywhere)
      )) {
        // Chốt TRƯỚC khi gọi BE: trang thành công giữ nguyên text rất lâu; nếu để reply
        // state=done khởi động watcher lại thì cùng hồ sơ sẽ sinh nhiều card hoàn tất.
        submittedReported = true;
        clearInterval(watcherTimer); watcherTimer = null;
        if (ctx.submittedToast) void sendToContent({ action: "ackSubmitToast" });
        ask(`__event:submitted:${JSON.stringify({ tab_id: Number(TAB_ID) || 0 })}`, "system");
      } else if (lastState === "done" && lastReplyData?.result_step_watch && ctx.wizardStep
          && ctx.wizardStep !== doneWizardStep && !watcherPageStatusInFlight) {
        // Đính kèm xong (state done) mà công dân TỰ bấm chuyển bước trên cổng (không qua nút của trợ lý)
        // → báo BE để vẫn dẫn bước nhận kết quả. Xét SAU nhánh nộp thành công: màn đã nộp cũng đổi bước.
        doneWizardStep = ctx.wizardStep;
        watcherPageStatusInFlight = true;
        try {
          await sendPageStatus(ctx);
        } finally {
          watcherPageStatusInFlight = false;
        }
      }
    }, 3500);
  }

  // ── Thẻ kết quả đính kèm theo từng tệp (attach_files, supportsAttachFileReport) ──
  // Câu chữ do BE gửi trong thẻ; extension chỉ ghép "Hồ sơ N — tên gốc (tên đổi) — lý do". Tên tệp đặt bằng
  // textContent: tên do công dân đặt có thể chứa ký tự markdown/HTML.
  function attachFileLine(card, f, { withReason = true } = {}) {
    const dossier = f?.dossier ? `${card.dossierLabel || "Hồ sơ"} ${f.dossier} — ` : "";
    const renamed = f?.renamed ? ` (${f.renamed})` : "";
    const reason = withReason && f?.reason ? ` — ${f.reason}` : "";
    return `${dossier}${f?.name || ""}${renamed}${reason}`;
  }

  function attachFilesButton(label, onClick) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "attach-files-btn";
    btn.textContent = label;
    btn.addEventListener("click", () => onClick(btn));
    return btn;
  }

  let attachListScrim = null;
  let attachListReturnFocus = null;
  function closeAttachFileList() {
    if (!attachListScrim) return;
    attachListScrim.remove();
    attachListScrim = null;
    if (attachListReturnFocus?.isConnected) attachListReturnFocus.focus();
    attachListReturnFocus = null;
  }

  // Dùng lại khuôn bảng "Giấy tờ đã nhận" (file-list-*) nhưng là bảng riêng: bảng kia gắn với phiên tải tệp.
  function openAttachFileList(card, items, failed, trigger) {
    closeAttachFileList();
    attachListReturnFocus = trigger || document.activeElement;
    const scrim = document.createElement("div");
    scrim.className = "file-list-scrim attach-list-scrim";
    const dialog = document.createElement("section");
    dialog.className = "file-list-dialog";
    dialog.setAttribute("role", "dialog");
    dialog.setAttribute("aria-modal", "true");
    dialog.tabIndex = -1;
    const head = document.createElement("header");
    head.className = "file-list-head";
    const heading = document.createElement("div");
    heading.className = "file-list-heading";
    const icon = document.createElement("span");
    icon.className = "file-list-icon" + (failed ? " err" : "");
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = failed ? "❗" : "✅";
    const titles = document.createElement("div");
    const h2 = document.createElement("h2");
    h2.textContent = (failed ? card.failedListTitle : card.attachedListTitle) || "";
    const summary = document.createElement("p");
    summary.textContent = `${items.length} ${card.countUnit || "tệp"}`;
    titles.append(h2, summary);
    heading.append(icon, titles);
    const close = document.createElement("button");
    close.type = "button";
    close.className = "file-list-close";
    close.setAttribute("aria-label", "Đóng danh sách tệp");
    close.textContent = "✕";
    close.addEventListener("click", closeAttachFileList);
    head.append(heading, close);
    const body = document.createElement("div");
    body.className = "file-list-body";
    for (const f of items) {
      const row = document.createElement("div");
      row.className = "file-list-row attach-list-row";
      const kind = document.createElement("span");
      kind.className = "file-kind";
      kind.setAttribute("aria-hidden", "true");
      kind.textContent = failed ? "❗" : "📄";
      const text = document.createElement("div");
      text.className = "attach-list-text";
      const name = document.createElement("div");
      name.className = "file-list-name";
      name.textContent = attachFileLine(card, f, { withReason: false });
      text.appendChild(name);
      if (failed && f?.reason) {
        const reason = document.createElement("div");
        reason.className = "attach-list-reason";
        reason.textContent = f.reason;
        text.appendChild(reason);
      }
      row.append(kind, text);
      body.appendChild(row);
    }
    dialog.append(head, body);
    scrim.appendChild(dialog);
    scrim.addEventListener("click", (event) => { if (event.target === scrim) closeAttachFileList(); });
    scrim.addEventListener("keydown", (event) => { if (event.key === "Escape") closeAttachFileList(); });
    document.body.appendChild(scrim);
    attachListScrim = scrim;
    dialog.focus();
  }

  // Box 1 là bong bóng chính của lượt (BE); thẻ thêm nút xem tệp đã đính ngay dưới nó, rồi box 2 liệt kê tệp lỗi.
  function renderAttachFiles(card) {
    const attached = Array.isArray(card.attached) ? card.attached : [];
    const failed = Array.isArray(card.failed) ? card.failed : [];
    const max = Number(card.maxLines) || 5;
    if (attached.length && card.viewAttachedLabel) {
      const row = document.createElement("div");
      row.className = "attach-files-actions";
      row.appendChild(attachFilesButton(`${card.viewAttachedLabel} (${attached.length})`,
        (btn) => openAttachFileList(card, attached, false, btn)));
      addNode(row);
    }
    if (!failed.length) return;
    const box = document.createElement("div");
    box.className = "msg bot err attach-files-failed";
    const title = document.createElement("div");
    title.className = "attach-files-title";
    title.textContent = card.failedTitle || "";
    const list = document.createElement("ul");
    list.className = "attach-files-list";
    for (const f of failed.slice(0, max)) {
      const li = document.createElement("li");
      li.textContent = attachFileLine(card, f);
      list.appendChild(li);
    }
    box.append(title, list);
    if (failed.length > max && card.viewAllLabel) {
      box.appendChild(attachFilesButton(`${card.viewAllLabel} (${failed.length})`,
        (btn) => openAttachFileList(card, failed, true, btn)));
    }
    if (card.failedHint) {
      const hint = document.createElement("div");
      hint.className = "attach-files-hint";
      hint.innerHTML = window.renderMarkdown(String(card.failedHint));
      box.appendChild(hint);
    }
    addNode(box);
  }

  // ── Cards (docs/03 §2.1) ──
  function renderCard(card) {
    if (card.kind === "attach_files") return; // vẽ ngay sau bong bóng chính trong renderReply
    if (card.kind === "service_list") return renderServiceList(card);
    if (card.kind === "location_picker") return renderLocationPicker(card);
    if (card.kind === "doc_options") return renderDocOptions(card);
    if (card.kind === "result_methods") return renderResultMethods(card);
    if (card.kind === "lt_result_groups") return renderLtResultGroups(card);
    if (card.kind === "mae_dialog_choice") return renderMaeDialogChoice(card);
    // Contract cũ từng xin SĐT sau khi nộp hồ sơ. Đã ngừng hoàn toàn; bỏ qua cả card
    // còn sót trong last_reply của phiên được tạo trước khi extension cập nhật.
    if (card.kind === "phone_form") return;
    if (card.kind === "consent_form") return renderConsentForm(card);
    if (card.kind === "rating") return renderRatingCard(card);
    if (card.kind === "survey_mau01") return renderSurveyMau01Card(card);
    if (card.kind === "wallet_docs") return renderWalletDocs(card);
    if (card.kind === "dvc_rating") return renderDvcRatingCard(card);
    console.warn("[TLND] card chưa hỗ trợ:", card.kind);
  }

  // Card đánh giá trải nghiệm (mockup 5) — hiện sau khi nộp thành công, TRƯỚC 2 nút đăng xuất.
  // 2 bước làm TRỌN trong card: chọn 1/5 mức → hiện chip lý do (nhánh theo mức) + ô ý kiến +
  // nút NÓI (ASR). Gửi/Bỏ qua → 1 action về BE. Ẩn danh, không bắt buộc.
  const RATING_FACE_COLOR = { 5: "#12a06a", 4: "#5da76a", 3: "#c2941f", 2: "#c4702f", 1: "#bd3b2e" };
  function ratingFaceSvg(v) {
    const c = RATING_FACE_COLOR[v] || "#12a06a";
    const mouth = v === 5
      ? `<path d="M17 37 Q32 59 47 37 Z" fill="${c}"/>`
      : `<path d="${{ 4: "M21 41 Q32 51 43 41", 3: "M22 44 L42 44", 2: "M22 48 Q32 41 42 48", 1: "M19 51 Q32 37 45 51" }[v]}" stroke="${c}" stroke-width="3.8" stroke-linecap="round" fill="none"/>`;
    const eye = v === 5
      ? `<path d="M17 29 Q22.5 23 28 29 M36 29 Q41.5 23 47 29" stroke="${c}" stroke-width="3.4" stroke-linecap="round" fill="none"/>`
      : v <= 2
        ? `<path d="M18 26 L27 30 M46 26 L37 30" stroke="${c}" stroke-width="3.4" stroke-linecap="round" fill="none"/>`
        : `<circle cx="22.5" cy="28" r="3.6" fill="${c}"/><circle cx="41.5" cy="28" r="3.6" fill="${c}"/>`;
    return `<svg viewBox="0 0 64 64" aria-hidden="true">${eye}${mouth}</svg>`;
  }
  function renderRatingCard(card) {
    const scale = card.scale || [];
    const goodThreshold = card.goodThreshold || 4;
    const esc = window.escapeHtml;
    let level = null;
    const reasons = new Set();
    let note = "";
    let capturing = false;
    let thanked = false;
    let curReasons = [];

    const el = document.createElement("div");
    el.className = "rating-card";
    addNode(el);

    const syncNote = () => { const ta = el.querySelector(".rating-note"); if (ta) note = ta.value; };
    const stopCapture = () => {
      if (!capturing) return;
      capturing = false; ratingNoteSink = null;
      try { stopVoice(); } catch (_) { /* bỏ qua */ }
    };
    const finish = (action, label) => {
      stopCapture();
      // Đổi NGAY TRONG card sang trạng thái "cảm ơn" (không đẻ bong bóng echo/cảm ơn) rồi mới
      // gửi action. Card vẫn là 1 khối tự morph.
      thanked = true;
      draw();
      ask(action, "chip", label);
    };

    // Sau mỗi lần card ĐỔI nội dung, đưa phần mới vào tầm nhìn (cuộn xuống đáy khung chat) —
    // card nằm cuối trong lúc đánh giá nên cuộn đáy là thấy đúng nút vừa hiện.
    const scrollDown = () => requestAnimationFrame(() => {
      $messages.scrollTop = $messages.scrollHeight;
    });

    function draw() {
      // Trạng thái cuối: cảm ơn — thay TOÀN BỘ nội dung (thang mức đã biến mất).
      if (thanked) {
        el.innerHTML = `<div class="rating-thanks">
          <span class="rating-thanks-face">${ratingFaceSvg(level || 5)}</span>
          <div class="rating-thanks-tt">${esc(card.thanks || "Cảm ơn công dân đã đánh giá!")}</div>
          <div class="rating-thanks-sub">${esc(card.thanksSub || "")}</div></div>`;
        scrollDown();
        return;
      }
      // BƯỚC 1 — chọn mức (thái độ). Chưa chọn thì CHỈ hiện thang mức.
      if (level == null) {
        el.innerHTML = `
          <div class="rating-title">${esc(card.title || "")}</div>
          <div class="rating-sub">${esc(card.subtitle || "")}</div>
          <div class="rating-scale">
            ${scale.map((m) => `
              <button type="button" class="rating-opt" data-lv="${m.value}" style="--rc:${RATING_FACE_COLOR[m.value] || "#12a06a"}">
                <span class="rating-face">${ratingFaceSvg(m.value)}</span>
                <span class="rating-nm">${esc(m.label)}</span>
                <span class="rating-chk">✓</span></button>`).join("")}
          </div>
          <div class="rating-privacy">🔒 ${esc(card.privacy || "")}</div>
          <div class="rating-actions">
            <button type="button" class="rating-skip" data-skip="1">${esc(card.skipLabel || "Bỏ qua")}</button>
          </div>`;
        scrollDown();
        return;
      }
      // BƯỚC 2 — lý do. Thang mức BIẾN MẤT, chỉ còn tóm tắt mức đã chọn (+ Chọn lại) và phần lý do.
      const good = level >= goodThreshold;
      curReasons = good ? (card.reasonsGood || []) : (card.reasonsBad || []);
      const showMic = !!(voiceCfg && voiceCfg.asr);
      const picked = scale.find((s) => s.value === level);
      el.innerHTML = `
        <div class="rating-picked" style="--rc:${RATING_FACE_COLOR[level] || "#12a06a"}">
          <span class="rating-face">${ratingFaceSvg(level)}</span>
          <span class="rating-picked-nm">${esc(picked ? picked.label : "")}</span>
          <button type="button" class="rating-change" data-change="1">Chọn lại</button>
        </div>
        <div class="rating-reason-h">${esc(good ? (card.reasonPromptGood || "") : (card.reasonPromptBad || ""))}</div>
        <div class="rating-sub">${esc(card.reasonHint || "")}</div>
        <div class="rating-chips">
          ${curReasons.map((t, k) => `<button type="button" class="rating-chip${reasons.has(t) ? " sel" : ""}" data-rs="${k}">
            <span class="rating-bx">${reasons.has(t) ? "✓" : ""}</span><span>${esc(t)}</span></button>`).join("")}
        </div>
        <textarea class="rating-note" rows="2" placeholder="${esc(card.notePlaceholder || "")}">${esc(note)}</textarea>
        ${showMic ? `<button type="button" class="rating-mic${capturing ? " on" : ""}" data-mic="1">🎤 ${esc(capturing ? "Đang nghe… bấm để dừng" : (card.voiceHint || "Nói ý kiến"))}</button>` : ""}
        <div class="rating-privacy">🔒 ${esc(card.privacy || "")}</div>
        <div class="rating-actions">
          <button type="button" class="rating-skip" data-skip="1">${esc(card.skipLabel || "Bỏ qua")}</button>
          <button type="button" class="rating-submit" data-submit="1">${esc(card.submitLabel || "Gửi")} ➤</button>
        </div>`;
      scrollDown();
    }

    function toggleMic() {
      if (!voiceCfg || !voiceCfg.asr) return;
      if (capturing) { stopCapture(); draw(); return; }
      syncNote();
      capturing = true;
      ratingNoteSink = (text, isFinal) => {
        const ta = el.querySelector(".rating-note");
        if (!ta) return;
        if (isFinal) {
          note = (note ? `${note} ` : "") + text;
          ta.value = note;
          capturing = false; ratingNoteSink = null; draw();
        } else {
          ta.value = (note ? `${note} ` : "") + text; // xem trước phần đang nghe
        }
      };
      draw();
      startVoice();
    }

    // Chốt đánh giá đầy đủ (mức + lý do + ý kiến) — dùng cho cả nút Gửi và Bỏ-qua-ở-bước-2.
    const submitRating = () => {
      syncNote();
      const label = scale.find((s) => s.value === level)?.label || "Đã đánh giá";
      finish(`__action:rate:${JSON.stringify({ level, reasons: [...reasons], note: note.trim() })}`, `Đánh giá: ${label}`);
    };

    el.addEventListener("click", (e) => {
      const opt = e.target.closest("[data-lv]");
      if (opt) {
        level = Number(opt.getAttribute("data-lv")); reasons.clear(); draw();
        // LOG mức NGAY (bước 1), chạy nền — dù công dân bỏ dở bước 2 thì mức vẫn được ghi.
        // Gọi thẳng api.ask (không qua ask() UI) để không nháy typing / không kéo cuộn.
        void api.ask(`__action:rate_level:${JSON.stringify({ level })}`, {
          source: "chip", clientContext: { capabilities: CLIENT_CAPABILITIES },
        }).catch(() => {});
        return;
      }
      if (e.target.closest("[data-change]")) { // Chọn lại → về BƯỚC 1 (thang mức)
        stopCapture(); syncNote(); level = null; reasons.clear(); draw(); return;
      }
      const chip = e.target.closest("[data-rs]");
      if (chip) { const t = curReasons[Number(chip.getAttribute("data-rs"))]; if (t) { reasons.has(t) ? reasons.delete(t) : reasons.add(t); draw(); } return; }
      if (e.target.closest("[data-mic]")) { toggleMic(); return; }
      if (e.target.closest("[data-skip]")) {
        // Bước 2 (đã chọn mức) → Bỏ qua = chốt GIỮ mức, không lý do. Bước 1 → bỏ qua hẳn.
        if (level == null) finish("__action:rate_skip", "Bỏ qua đánh giá");
        else submitRating();
        return;
      }
      if (e.target.closest("[data-submit]")) submitRating();
    });
    el.addEventListener("input", (e) => { if (e.target.classList.contains("rating-note")) note = e.target.value; });

    draw();
  }

  // Card phiếu đánh giá Mẫu 01 (người dân) — tài khoản Ninh Bình bật "Phiếu đánh giá Mẫu 01" trong Cài đặt.
  // Thay phiếu nhanh 5 mức, cùng chỗ (sau nộp thành công, trước 2 nút đăng xuất). Câu chữ 100% server-driven
  // (app/citizen_survey/form.py); đơn vị và thủ tục BE tự lấy theo tài khoản + hồ sơ vừa nộp, không hỏi trên phiếu.
  // Gửi → `__action:survey_mau01:{json}`; Bỏ qua → `__action:rate_skip` (dùng chung phiếu nhanh).
  let surveyMau01Seq = 0;
  function renderSurveyMau01Card(card) {
    const esc = window.escapeHtml;
    const uid = `sm01-${++surveyMau01Seq}`;
    const levels = card.levels || [];
    const items = card.items || [];
    const na = new Set(card.na || []);
    const cols = levels.length + (na.size ? 1 : 0);
    const meta = card.meta || [];
    const more = card.more || [];
    const notUsed = card.notUsedLabel || "Không sử dụng";
    let thanked = false;

    const el = document.createElement("div");
    el.className = "rating-card sm01";
    addNode(el);

    const nameOf = (k) => `${uid}-${k}`;
    const optsHtml = (q) => `<div class="sm01-opts">${(q.o || []).map((o, i) => `
      <label class="sm01-opt"><input type="${q.multi ? "checkbox" : "radio"}" name="${nameOf(q.k)}" value="${esc(o)}"><span>${esc((q.show || [])[i] || o)}</span></label>`).join("")}</div>`;
    const lead = (q) => (q.n ? `<span class="sm01-num">${esc(String(q.n))}</span>` : "");
    const fieldHtml = (q) => {
      const hint = q.hint ? `<small>${esc(q.hint)}</small>` : "";
      if (q.type === "area") {
        return `<div class="sm01-q" data-q="${esc(q.k)}"><label class="sm01-lb" for="${nameOf(q.k)}">${lead(q)}<span>${esc(q.l)}</span></label>
          <textarea class="rating-note" id="${nameOf(q.k)}" rows="2" maxlength="2000" placeholder="${esc(card.notePlaceholder || "")}"></textarea></div>`;
      }
      // Ô chữ một dòng (vd "Họ và tên người đánh giá"). `q.required` (BE bật cho họ tên từ 03/12/2026): có dấu *,
      // để trống thì tô đỏ và không gửi như các dòng hài lòng.
      if (q.type === "text") {
        const req = q.required ? ` <b class="sm01-req">*</b>` : "";
        return `<div class="sm01-q" data-q="${esc(q.k)}"><label class="sm01-lb" for="${nameOf(q.k)}">${lead(q)}<span>${esc(q.l)}${req}${hint}</span></label>
          <input type="text" class="rating-note sm01-text" id="${nameOf(q.k)}" maxlength="100" autocomplete="off"${q.required ? ` aria-required="true"` : ""} placeholder="${esc(q.placeholder || "")}"></div>`;
      }
      return `<div class="sm01-q" data-q="${esc(q.k)}" role="${q.multi ? "group" : "radiogroup"}" aria-labelledby="${nameOf(q.k)}-l">
        <div class="sm01-lb" id="${nameOf(q.k)}-l">${lead(q)}<span>${esc(q.l)}${hint}</span></div>${optsHtml(q)}</div>`;
    };
    const box = (value, label) => `<label class="sm01-fc"><input type="radio" name="__N__" value="${value}" aria-label="${esc(label)}"><span class="sm01-box"></span><em>${esc(label)}</em></label>`;
    const rowHtml = (text, i) => {
      const k = `r${i + 1}`;
      const boxes = levels.map((l, j) => box(j + 1, l));
      if (na.has(i)) boxes.push(box(0, notUsed));
      else if (cols > levels.length) boxes.push("<span></span>");
      return `<div class="sm01-row" data-q="${k}" role="radiogroup" aria-labelledby="${nameOf(k)}-l">
        <div class="sm01-mt" id="${nameOf(k)}-l"><span class="sm01-num">${i + 1}</span><span>${esc(text)} <b class="sm01-req">*</b></span></div>
        <div class="sm01-grid" style="--n:${cols}">${boxes.join("").split("__N__").join(nameOf(k))}</div></div>`;
    };

    el.innerHTML = `
      <div class="rating-title">${esc(card.title || "")}</div>
      <div class="rating-sub">${esc(card.subtitle || "")}</div>
      <div class="sm01-sec">${meta.map(fieldHtml).join("")}</div>
      <div class="sm01-h">${esc(card.rateTitle || "")} <span>${esc(card.rateHint || "")}</span></div>
      <div class="sm01-sec">${items.map(rowHtml).join("")}</div>
      <div class="sm01-h">${esc(card.moreTitle || "")}</div>
      <div class="sm01-sec">${more.map(fieldHtml).join("")}</div>
      <div class="sm01-prog" aria-live="polite"></div>
      <div class="sm01-err" role="alert"></div>
      <div class="rating-privacy">🔒 ${esc(card.privacy || "")}</div>
      <div class="rating-actions">
        <button type="button" class="rating-skip" data-skip="1">${esc(card.skipLabel || "Bỏ qua")}</button>
        <button type="button" class="rating-submit" data-submit="1">${esc(card.submitLabel || "Gửi")} ➤</button>
      </div>`;

    const picked = (k) => [...el.querySelectorAll(`input[name="${nameOf(k)}"]:checked`)].map((x) => x.value);
    const collect = () => {
      const out = { r: {} };
      const missing = [];
      for (const q of [...meta, ...more]) {
        if (q.type === "area" || q.type === "text") {
          out[q.k] = (el.querySelector(`#${nameOf(q.k)}`)?.value || "").trim();
          if (q.required && !out[q.k]) missing.push(q.k);
          continue;
        }
        const v = picked(q.k);
        out[q.k] = q.multi ? v : (v[0] || "");
      }
      items.forEach((_, i) => {
        const k = `r${i + 1}`;
        const v = picked(k)[0];
        if (v === undefined) missing.push(k); else out.r[k] = Number(v);
      });
      return { out, missing };
    };
    const progress = () => {
      const { missing } = collect();
      const $p = el.querySelector(".sm01-prog");
      if ($p) $p.innerHTML = missing.length ? `Còn <b>${missing.length}</b> mục cần điền / chọn` : "<b>Đã đủ</b> — mời bấm Gửi đánh giá";
    };
    const finish = (action, label) => {
      // Đổi NGAY trong card sang lời cảm ơn rồi mới gửi (như phiếu nhanh: một khối tự đổi, không bong bóng echo).
      thanked = true;
      el.innerHTML = `<div class="rating-thanks">
        <span class="rating-thanks-face">${ratingFaceSvg(5)}</span>
        <div class="rating-thanks-tt">${esc(card.thanks || "Trân trọng cảm ơn Ông/Bà!")}</div>
        <div class="rating-thanks-sub">${esc(card.thanksSub || "")}</div></div>`;
      requestAnimationFrame(() => { $messages.scrollTop = $messages.scrollHeight; });
      ask(action, "chip", label);
    };

    el.addEventListener("change", (e) => {
      if (thanked) return;
      e.target.closest(".sm01-miss")?.classList.remove("sm01-miss");
      progress();
    });
    // Ô chữ: "change" chỉ bắn khi rời ô → theo dõi từng phím để bỏ tô đỏ / cập nhật số mục còn thiếu ngay.
    el.addEventListener("input", (e) => {
      if (thanked || !e.target.classList.contains("sm01-text")) return;
      if (e.target.value.trim()) e.target.closest(".sm01-miss")?.classList.remove("sm01-miss");
      progress();
    });
    el.addEventListener("click", (e) => {
      if (thanked) return;
      if (e.target.closest("[data-skip]")) { finish("__action:rate_skip", "Bỏ qua đánh giá"); return; }
      if (!e.target.closest("[data-submit]")) return;
      const { out, missing } = collect();
      el.querySelectorAll(".sm01-miss").forEach((x) => x.classList.remove("sm01-miss"));
      const $err = el.querySelector(".sm01-err");
      if (missing.length) {
        if ($err) $err.textContent = String(card.missingText || "Còn {n} mục chưa chọn.").replace("{n}", String(missing.length));
        const rows = missing.map((k) => el.querySelector(`[data-q="${k}"]`)).filter(Boolean);
        rows.forEach((x) => x.classList.add("sm01-miss"));
        rows[0]?.scrollIntoView({ behavior: "smooth", block: "center" });
        return;
      }
      if ($err) $err.textContent = "";
      finish(`__action:survey_mau01:${JSON.stringify(out)}`, "Gửi phiếu đánh giá");
    });

    progress();
    requestAnimationFrame(() => { $messages.scrollTop = $messages.scrollHeight; });
  }

  // Card xin phép xử lý dữ liệu cá nhân (Luật 91/2025) — chữ nghĩa 100% server-driven,
  // FE chỉ dựng checkbox + nút. Tích đủ 2 ô mới mở nút Đồng ý; toàn văn luật nằm trong
  // khối mở rộng (sidebar 400px không dùng modal).
  function renderConsentForm(card) {
    const el = document.createElement("div");
    el.className = "consent-card";
    // Chế độ tiếng Mông: BE gắn card.hmong (bản HỖ TRỢ HIỂU — tiếng Việt vẫn là bản pháp lý
    // chính, toàn văn Điều 4 giữ tiếng Việt). Dòng Mông nghiêng dưới từng phần.
    const hm = card.hmong || null;
    const hmDiv = (text, cls = "c-hm") => (hm && text
      ? `<div class="${cls}">${window.escapeHtml(text)}</div>` : "");
    const docs = (card.documents || []).map((d) => `
      <div class="cdoc"><span class="ci">${window.escapeHtml(d.icon || "📄")}</span>
        <span class="cn">${window.escapeHtml(d.name)}${hm && d.nameHmong
          ? `<i class="cn-hm">${window.escapeHtml(d.nameHmong)}</i>` : ""}</span>${d.sides === 2 ? '<span class="ctag">2 mặt</span>' : ""}</div>`).join("");
    const checks = (card.checks || []).map((t, i) => `
      <label class="ccheck"><input type="checkbox" data-i="${i}" checked>
        <span>${window.escapeHtml(t)}${hm?.checks?.[i]
          ? `<i class="cn-hm">${window.escapeHtml(hm.checks[i])}</i>` : ""}</span></label>`).join("");
    el.innerHTML = `
      <span class="cbadge">🔒 Xác nhận trên Trợ lý nhân dân</span>
      <div class="ctitle">Cho phép tôi đọc giấy tờ và tự động điền biểu mẫu</div>
      ${hmDiv(hm?.title, "ctitle-hm")}
      <div class="ctext">${window.renderMarkdown(card.intro_md || "")}${hmDiv(hm?.intro_md)}</div>
      <div class="cdocs-box">
        <div class="clist-t">📋 Giấy tờ tôi sẽ đọc — ${window.escapeHtml(card.procedure || "thủ tục này")}${hm?.docs_title
          ? ` <i class="cn-hm">${window.escapeHtml(hm.docs_title)}</i>` : ""}</div>
        <div class="cdocs">${docs}</div>
      </div>
      <!-- Phạm vi + mục đích: nội dung giữ nguyên (ô tích 1 dẫn chiếu "phạm vi, mục đích nêu trên"), chỉ thu gọn
           như khối Điều 4 cho thẻ đỡ dài; công dân bấm là mở ra đọc đủ. -->
      <details class="clegal cinfo"><summary>Phạm vi, mục đích xử lý dữ liệu</summary>
        <div class="clegal-b">
          <div class="cscope">${window.renderMarkdown(card.scope_md || "")}${hmDiv(hm?.scope_md)}</div>
          <div class="cpurpose">${window.renderMarkdown(card.purpose_md || "")}${hmDiv(hm?.purpose_md)}</div>
        </div></details>
      <details class="clegal"><summary>Quyền, nghĩa vụ của chủ thể dữ liệu (Điều 4, Luật 91/2025/QH15)${hm?.legal_title
        ? ` <i class="cn-hm">${window.escapeHtml(hm.legal_title)}</i>` : ""}</summary>
        <div class="clegal-b"><div class="claw">${window.renderMarkdown(card.legal_md || "")}</div></div></details>
      <button type="button" class="chip callall">✓ Chọn tất cả${hm?.select_all
        ? ` · ${window.escapeHtml(hm.select_all)}` : ""}</button>
      ${checks}
      <div class="cactions">
        <button type="button" class="chip cdecline">${window.escapeHtml(card.decline_label || "Không đồng ý · Tự nhập")}${hm?.decline_label
          ? `<span class="chip-hm">${window.escapeHtml(hm.decline_label)}</span>` : ""}</button>
        <button type="button" class="chip solid caccept" disabled>${window.escapeHtml(card.accept_label || "Đồng ý và tự động điền")}${hm?.accept_label
          ? `<span class="chip-hm">${window.escapeHtml(hm.accept_label)}</span>` : ""}</button>
        ${card.no_docs_label ? `<button type="button" class="chip cnodocs" disabled>${window.escapeHtml(card.no_docs_label)}</button>` : ""}
      </div>
      <div class="cver">Sự đồng ý được ghi nhật ký, công dân rút lại được bất cứ lúc nào.${hmDiv(hm?.ver_note)}</div>`;
    const boxes = [...el.querySelectorAll('input[type="checkbox"]')];
    const $accept = el.querySelector(".caccept");
    const $noDocs = el.querySelector(".cnodocs");
    // Nút "không có tờ khai" cũng là đồng ý xử lý dữ liệu (công dân sẽ khai thông tin bằng lời) → cùng điều kiện tích ô.
    const sync = () => {
      $accept.disabled = !boxes.every((b) => b.checked);
      if ($noDocs) $noDocs.disabled = $accept.disabled;
    };
    boxes.forEach((b) => b.addEventListener("change", sync));
    // Hai ô cam kết tích sẵn để công dân chỉ cần bấm "Đồng ý"; vẫn bỏ tích được (nút Đồng ý khoá lại).
    // Báo `prechecked` để biên bản ghi đúng là ô được tích sẵn, không phải công dân tự tích.
    sync();
    el.querySelector(".callall").addEventListener("click", () => {
      boxes.forEach((b) => { b.checked = true; });
      sync();
    });
    const finish = (accepted, label, labelHmong, noDocs = false) => {
      el.querySelectorAll("button, input").forEach((x) => { x.disabled = true; });
      addUserText(label, labelHmong);
      ask(`__action:consent:${JSON.stringify({
        accepted, checks: boxes.map((b) => b.checked), prechecked: true, ...(noDocs ? { noDocs: true } : {}),
      })}`, "chip", label);
    };
    const viLabel = (btn, fallback) => btn.childNodes[0]?.textContent?.trim() || fallback;
    $accept.addEventListener("click", () => finish(true, viLabel($accept, "Đồng ý và tự động điền"),
      card.hmong?.accept_label));
    if ($noDocs) $noDocs.addEventListener("click", () => finish(true, card.no_docs_label, null, true));
    const $decline = el.querySelector(".cdecline");
    $decline.addEventListener("click", () => finish(false, viLabel($decline, "Không đồng ý · Tự nhập"),
      card.hmong?.decline_label));
    addNode(el);
  }

  // Công dân trả lời thẻ xin phép BẰNG LỜI: thẻ đổi theo (đồng ý → tích đủ ô) và khoá lại, kèm dòng
  // ghi nhận, để không còn nút bấm được ở một câu hỏi đã trả lời xong.
  function markConsentVerbal(accepted) {
    const el = [...document.querySelectorAll(".consent-card")].pop();
    if (!el || el.dataset.answered) return;
    el.dataset.answered = "1";
    if (accepted) el.querySelectorAll('input[type="checkbox"]').forEach((b) => { b.checked = true; });
    el.querySelectorAll("button, input").forEach((x) => { x.disabled = true; });
    const note = document.createElement("div");
    note.className = "cverbal";
    note.textContent = accepted ? "🎙 Công dân đã đồng ý bằng lời nói" : "🎙 Công dân đã từ chối bằng lời nói";
    el.querySelector(".cactions")?.after(note);
  }

  // Bỏ dấu để lọc tìm kiếm (khớp cả khi gõ không dấu). Dùng chung cho sheet "tất cả thủ tục".
  function foldVi(s) {
    return String(s || "").replace(/Đ/g, "D").replace(/đ/g, "d")
      .normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  }

  // Tên thủ tục dài (vd xã khai tên đầy đủ cho thủ tục đất đai): gọn 2 dòng + nút "Xem thêm" mở rộng / "Thu gọn".
  // Đo ở khung hình sau (danh sách vẽ lúc màn còn ẩn): tên vừa 2 dòng thì bỏ lớp gọn, không thêm nút. Nút nằm trong
  // dòng/bong bóng nên chặn lan sự kiện — bấm "Xem thêm" không chọn thủ tục.
  function thuGonTen(nameEl) {
    if (!nameEl) return;
    nameEl.classList.add("ten-gon");
    requestAnimationFrame(() => {
      if (!nameEl.isConnected || nameEl.scrollHeight <= nameEl.clientHeight + 1) {
        nameEl.classList.remove("ten-gon");
        return;
      }
      const nut = document.createElement("span");
      nut.className = "ten-xem-them";
      nut.setAttribute("role", "button");
      nut.tabIndex = 0;
      nut.textContent = "Xem thêm";
      const doi = (e) => {
        e.preventDefault();
        e.stopPropagation();
        const mo = nameEl.classList.toggle("ten-mo");
        nut.textContent = mo ? "Thu gọn" : "Xem thêm";
      };
      nut.addEventListener("click", doi);
      nut.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") doi(e); });
      nameEl.after(nut);
    });
  }

  // Bong bóng trợ lý: chữ đậm trùng tên thủ tục BE gửi (d.procedure_title) → gọn 2 dòng + "Xem thêm". Chỉ đúng tên thủ
  // tục, chữ đậm khác (giấy tờ, cảnh báo) giữ nguyên; lời đọc (tts_text) vẫn đủ tên.
  function gonTenThuTucTrongBong(bubble, title) {
    const ten = String(title || "").trim();
    if (!bubble || !ten) return;
    bubble.querySelectorAll("strong, b").forEach((node) => {
      if (node.textContent.trim() === ten) thuGonTen(node);
    });
  }
  // Bong bóng người dùng chỉ chứa tên thủ tục (bấm chọn / dựng lại phiên): bọc tên vào span riêng để gọn 2 dòng (dòng
  // tiếng Mông giữ nguyên).
  function gonTenNguoiDung(el, title) {
    if (!el || !title) return;
    const ten = document.createElement("span");
    ten.className = "u-tn";
    ten.textContent = title;
    el.firstChild?.replaceWith(ten);
    thuGonTen(ten);
  }

  // Chọn 1 thủ tục — dùng chung cho ô (tile) và dòng trong sheet.
  function pickProcedure(it) {
    gonTenNguoiDung(addUserText(it.title, it.titleHmong), it.title);
    ask(`__action:pick_procedure:${JSON.stringify({ key: it.key })}`, "chip", it.title);
  }

  // ── Dịch vụ ghim THEO MÁY ──
  // Lưu ở chrome.storage.local (KHÔNG storage.sync): một tài khoản dùng ở nhiều quầy, mỗi máy ghim khác nhau. Chỉ lưu
  // key thủ tục; tên/mã/biểu tượng lấy từ danh sách BE gửi nên key không có trong danh sách của tài khoản đang đăng nhập
  // (máy đổi sang tài khoản tỉnh khác) thì ẩn chứ không xoá. Bản sao danh sách thủ tục gần nhất lưu kèm để mở bảng
  // ghim từ màn chờ (chưa có phiên, chưa có thẻ danh sách) vẫn tìm được thủ tục.
  const MACHINE_PINS_KEY = "tlnd_machine_pins";
  const MACHINE_PIN_CATALOG_KEY = "tlnd_machine_pin_catalog";
  const PIN_MAX = 8;
  let machinePins = { on: false, name: "", field: "", pins: [] };
  let pinCatalog = { items: [], categories: [] };
  let homeServiceList = null; // { box, items, categories, hmongMode } của màn chọn thủ tục đang hiện

  function cleanMachinePins(v) {
    const pins = Array.isArray(v?.pins) ? v.pins.filter((k) => typeof k === "string" && k) : [];
    return {
      on: v?.on === true,
      name: String(v?.name || "").slice(0, 60),
      field: typeof v?.field === "string" ? v.field.slice(0, 40) : "",
      pins: [...new Set(pins)].slice(0, PIN_MAX),
    };
  }
  function saveMachinePins() {
    try {
      chrome.storage.local.set({ [MACHINE_PINS_KEY]: machinePins }, () => void chrome.runtime.lastError);
    } catch (_) { /* storage lỗi: giữ trong bộ nhớ phiên này */ }
  }
  // categories: 6 loại quầy BE gửi kèm thẻ (mỗi thủ tục có `category`); BE cũ không gửi → bảng ghim không lọc lĩnh vực.
  function rememberPinCatalog(items, categories) {
    pinCatalog = {
      items: items.map((it) => ({
        key: it.key, title: it.title, subtitle: it.subtitle || "", label: it.label || "", code: it.code || "",
        icon: it.icon || "", iconVx: it.iconVx || "", category: it.category || "",
      })),
      categories: Array.isArray(categories) ? categories.filter((c) => c?.id && c?.label) : [],
    };
    try {
      chrome.storage.local.set({ [MACHINE_PIN_CATALOG_KEY]: pinCatalog }, () => void chrome.runtime.lastError);
    } catch (_) { /* không lưu được bản sao: bảng ghim vẫn dùng danh sách trong bộ nhớ */ }
    if (!$pinsScreen?.hidden) renderPinsScreen();
  }
  // Thủ tục đã ghim còn có trong danh sách của tài khoản, đúng thứ tự cán bộ xếp.
  function pinnedItems(items) {
    const byKey = new Map((items || []).map((it) => [it.key, it]));
    return machinePins.pins.map((k) => byKey.get(k)).filter(Boolean);
  }

  // Cấu hình ghim đổi (bảng ghim, công tắc, nạp xong từ storage) → vẽ lại màn chọn thủ tục nếu nó còn trên màn.
  function refreshHomePins() {
    if (homeServiceList?.box?.isConnected) fillHomeServiceList();
  }
  function fillHomeServiceList() {
    if (!homeServiceList) return;
    const { box, items: all, hmongMode } = homeServiceList;
    box.innerHTML = "";
    const pinned = machinePins.on ? pinnedItems(all) : [];
    // Chế độ tiếng Mông: khung ghim chưa có chữ Mông → máy chưa ghim gì thì giữ các thủ tục hay dùng như cũ.
    if (machinePins.on && (pinned.length || !hmongMode)) {
      box.appendChild(renderPinBox(pinned, hmongMode));
      return;
    }
    // Ô hay dùng: theo frequentOrder BE trả; nếu BE cũ chưa gắn frequent → lấy tối đa 8 đầu.
    let tiles = all.filter((it) => it.frequent)
      .sort((a, b) => (a.frequentOrder ?? 99) - (b.frequentOrder ?? 99));
    if (!tiles.length) tiles = all.slice(0, 8);
    const ask = document.createElement("div");
    ask.className = "svc-ask";
    ask.textContent = "Bạn có thể hỏi tôi:";
    if (!hmongMode) box.appendChild(ask);
    box.appendChild(renderServiceTiles(tiles));
  }
  function renderServiceTiles(tiles, { numbered = false, showCode = false } = {}) {
    const grid = document.createElement("div");
    grid.className = "svc-grid";
    tiles.forEach((it, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = numbered ? "tl tl-pin" : "tl";
      // Chế độ tiếng Mông: BE gắn titleHmong → dòng nghiêng dưới tên tiếng Việt (mockup).
      const hmongLine = it.titleHmong
        ? `<span class="tl-hm">${window.escapeHtml(it.titleHmong)}</span>` : "";
      const no = numbered ? `<span class="tl-no" aria-hidden="true">${i + 1}</span>` : "";
      const code = showCode && it.code ? `<span class="tl-cd">Mã ${window.escapeHtml(it.code)}</span>` : "";
      b.innerHTML = `${no}<span class="tl-ic">${bieuTuongThuTuc(it)}</span>
        <span class="tl-tx"><span class="tl-tn">${window.escapeHtml(it.title)}</span>${hmongLine}${code}</span>`;
      b.addEventListener("click", () => pickProcedure(it));
      grid.appendChild(b);
    });
    return grid;
  }
  function renderPinBox(pinned, hmongMode) {
    const box = document.createElement("div");
    box.className = "pin-box";
    if (!hmongMode) {
      const head = document.createElement("div");
      head.className = "pin-head";
      const name = machinePins.name
        ? `<span class="pin-name">${window.escapeHtml(machinePins.name)}</span>` : "";
      head.innerHTML = `<div class="pin-head-tx"><span class="pin-tt">Dịch vụ ghim của máy này</span>${name}</div>`;
      const edit = document.createElement("button");
      edit.type = "button";
      edit.className = "pin-edit";
      edit.textContent = "Sửa ghim";
      edit.addEventListener("click", () => openPinsScreen({ backToChat: true }));
      head.appendChild(edit);
      box.appendChild(head);
    }
    if (pinned.length) {
      box.appendChild(renderServiceTiles(pinned, { numbered: true, showCode: !hmongMode }));
      return box;
    }
    const empty = document.createElement("div");
    empty.className = "pin-empty";
    empty.innerHTML = `<b>Máy này chưa ghim dịch vụ nào.</b>
      <span>Ghim tối đa ${PIN_MAX} thủ tục quầy hay làm. Trong lúc chưa ghim, công dân gõ hoặc nói tên, mã thủ tục.</span>`;
    const go = document.createElement("button");
    go.type = "button";
    go.className = "pin-empty-go";
    go.textContent = "＋ Ghim dịch vụ cho máy này";
    go.addEventListener("click", () => openPinsScreen({ backToChat: true }));
    empty.appendChild(go);
    box.appendChild(empty);
    return box;
  }

  // Màn chọn thủ tục (thiết kế Figma "Trang chủ"): lời chào + robot, các thủ tục "hay dùng" dạng dòng, nút NÓI,
  // hai thẻ "Danh sách thủ tục" (mở màn danh sách có ô tìm kiếm) và "Giấy tờ soạn tại quầy". BE gắn
  // frequent/frequentOrder; phần cấu hình (số ô, khóa tỉnh) nằm ở registry BE nên đổi về sau KHÔNG phải phát hành
  // lại extension.
  let openListAfterPicker = false;
  // Kiosk: dòng nhắc bấm nút Trang chủ của app kiosk chỉ hiện ở lời chào ngay sau "Trò chuyện mới".
  let kioskNhacTrangChu = false;
  // Kiosk: lượt chào ngay sau "Trò chuyện mới" báo BE bỏ qua hồ sơ đang mở trên trang (page_context.skipResume).
  let kioskBoQuaHoSoMoSan = false;
  function renderKioskGreeting(card) {
    openListAfterPicker = false;
    const el = document.createElement("div");
    el.className = "svc-block";
    const hero = document.createElement("div");
    hero.className = "svc-hero";
    const hmongMode = voiceLang === "hmong" && _hmongAllowed();
    const say = !hmongMode
      ? `<div class="svc-hero-say"><b>Xin chào công dân!</b>
      <span>Hôm nay tôi có thể giúp gì cho bạn?</span></div>`
      : (card.greetingHmong ? `<div class="svc-hero-say"><b>Xin chào công dân!</b>
      <span class="svc-hero-hm">${window.escapeHtml(card.greetingHmong)}</span></div>` : "");
    hero.innerHTML = `${say}${UI_IMG("robot.png", 76, 100, "svc-hero-bot")}`;
    el.appendChild(hero);
    if (kioskNhacTrangChu && card.kioskHint) {
      const hint = document.createElement("div");
      hint.className = "svc-kiosk-hint";
      hint.innerHTML = window.renderMarkdown(String(card.kioskHint));
      el.appendChild(hint);
    }
    kioskNhacTrangChu = false;
    addNode(el);
  }
  function renderServiceList(card) {
    if (card.kiosk) { renderKioskGreeting(card); return; }
    const all = card.items || [];
    if (!all.length) return;
    rememberPinCatalog(all, card.categories);

    const el = document.createElement("div");
    el.className = "svc-block";

    // Câu chào theo Figma. Chế độ tiếng Mông: dòng 2 chưa có bản dịch → chỉ "Xin chào" kèm câu Mông BE gửi
    // (greetingHmong); BE cũ không gửi thì chỉ giữ robot, không hiện chữ Việt trơn.
    const hero = document.createElement("div");
    hero.className = "svc-hero";
    const hmongMode = voiceLang === "hmong" && _hmongAllowed();
    const say = !hmongMode
      ? `<div class="svc-hero-say"><b>Xin chào công dân!</b>
      <span>Hôm nay tôi có thể giúp gì cho bạn?</span></div>`
      : (card.greetingHmong ? `<div class="svc-hero-say"><b>Xin chào công dân!</b>
      <span class="svc-hero-hm">${window.escapeHtml(card.greetingHmong)}</span></div>` : "");
    hero.innerHTML = `${say}${UI_IMG("robot.png", 76, 100, "svc-hero-bot")}`;
    el.appendChild(hero);

    // Khối thủ tục (hay dùng hoặc dịch vụ ghim của máy) vẽ trong một ô riêng: đổi cấu hình ghim / nạp xong cấu hình từ
    // storage thì vẽ lại đúng ô này, không dựng lại cả màn.
    const list = document.createElement("div");
    list.className = "svc-list";
    homeServiceList = { box: list, items: all, categories: pinCatalog.categories, hmongMode };
    fillHomeServiceList();
    el.appendChild(list);

    // Nút NÓI to, hiện ngay bước chọn thủ tục cho người dân dễ thấy (mockup). Bấm = chọn nói cả phiên: bật rảnh tay
    // rồi mở nghe ngay (không đọc lại câu chào như nút Rảnh tay). Đang nghe thì giữ nguyên, không tắt mic.
    // Server tắt ASR → để nút mic footer tự báo toast.
    const voiceBtn = document.createElement("button");
    voiceBtn.type = "button";
    voiceBtn.className = "svc-voice";
    voiceBtn.innerHTML = `${VX_ICON["microphone-2-bold"].replace('class="vx"', 'class="vx svc-voice-ic"')}
      <span class="svc-voice-tx">Hoặc bấm vào đây rồi nói tên thủ tục</span>`;
    voiceBtn.addEventListener("click", () => {
      if (voiceCfg.asr && !handsfree) setHandsfree(true, { listen: false });
      if (!voiceListening) $micBtn?.click();
    });
    el.appendChild(voiceBtn);

    const cards = document.createElement("div");
    cards.className = "svc-cards";
    const navCard = (title, sub, onOpen) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "svc-card";
      b.innerHTML = `<span class="svc-card-tt">${window.escapeHtml(title)}</span>
        <span class="svc-card-ss">${window.escapeHtml(sub)}</span>
        <span class="svc-card-go">Xem tất cả${VX_ICON["arrow-right"]}</span>`;
      b.addEventListener("click", onOpen);
      return b;
    };
    cards.appendChild(navCard("Danh sách thủ tục", `Có ${all.length} thủ tục`, () => openServiceSheet(all)));
    const tools = renderCounterTools(card.counterTools);
    if (tools) {
      // Thẻ chỉ là lối vào: bấm thì mở danh sách công cụ ngay dưới hai thẻ (mỗi công cụ mở tab riêng).
      tools.hidden = true;
      const section = card.counterTools || {};
      cards.appendChild(navCard(section.title || "Giấy tờ soạn tại quầy", section.note || "", () => {
        tools.hidden = !tools.hidden;
        if (!tools.hidden) tools.scrollIntoView({ block: "nearest", behavior: "smooth" });
      }));
    }
    el.appendChild(cards);
    if (tools) el.appendChild(tools);
    const rating = renderDvcRatingEntry(card.dvcRating);
    if (rating) el.appendChild(rating);
    addNode(el);
    // "Chọn thủ tục khác" giữa phiên: vào thẳng màn danh sách đầy đủ thay vì dừng ở các thủ tục hay dùng.
    if (openListAfterPicker) {
      openListAfterPicker = false;
      openServiceSheet(all);
    }
  }

  // Đánh giá hồ sơ trên Cổng DVC (tài khoản Bắc Ninh bật cài đặt) — BE chỉ gửi card.dvcRating khi extension khai
  // supportsDvcRating; bấm là mở luồng đánh giá không kèm thủ tục.
  function renderDvcRatingEntry(entry) {
    if (!entry?.send) return null;
    const b = document.createElement("button");
    b.type = "button";
    b.className = "ctool svc-rating";
    b.innerHTML = `<span class="ctool-ic">${window.escapeHtml(entry.icon || "⭐")}</span>
      <span class="ctool-tx"><span class="ctool-tn">${window.escapeHtml(entry.title || "")}</span>
        <span class="ctool-ss">${window.escapeHtml(entry.subtitle || "")}</span></span>
      <span class="ctool-ch">›</span>`;
    b.addEventListener("click", () => {
      addUserText(entry.title || "");
      void ask(entry.send, "chip", entry.title || "");
    });
    return b;
  }

  // Giấy tờ soạn tại quầy (không phải thủ tục DVC) — BE chỉ gửi khi extension khai
  // supportsAuthorizationLetter. Bấm là mở TAB RIÊNG: form + bản xem trước A4 không vừa khung 400px.
  // Danh sách theo tỉnh tài khoản do BE quyết (Bắc Ninh có thêm "Uỷ quyền lĩnh lương" Mẫu 13-HSB).
  const COUNTER_TOOL_PAGES = {
    "giay-uy-quyen": "authorization-letter.html",
    "uy-quyen-linh-luong": "uy-quyen-linh-luong.html",
  };
  function renderCounterTools(section) {
    const items = (section?.items || []).filter((it) => COUNTER_TOOL_PAGES[it.key]);
    if (!items.length) return null;
    const box = document.createElement("div");
    box.className = "ctools";
    box.innerHTML = `<div class="ctools-hd"><span class="ctools-tt">${window.escapeHtml(section.title || "")}</span>
      <span class="ctools-note">${window.escapeHtml(section.note || "")}</span></div>`;
    items.forEach((it) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "ctool";
      const badge = it.badge ? `<span class="ctool-badge">${window.escapeHtml(it.badge)}</span>` : "";
      b.innerHTML = `<span class="ctool-ic">${window.escapeHtml(it.icon || "📝")}</span>
        <span class="ctool-tx"><span class="ctool-tn">${window.escapeHtml(it.title)}${badge}</span>
          <span class="ctool-ss">${window.escapeHtml(it.subtitle || "")}</span></span>
        <span class="ctool-ch">›</span>`;
      b.addEventListener("click", () => openCounterTool(it.key, it.title));
      box.appendChild(b);
    });
    return box;
  }
  function openCounterTool(key, title) {
    // Tab hiện đúng tên nút tài khoản thấy (vd Bắc Ninh: "Uỷ quyền làm thủ tục hành chính").
    const query = title ? `?title=${encodeURIComponent(title)}` : "";
    const url = chrome.runtime.getURL(COUNTER_TOOL_PAGES[key]) + query;
    try {
      chrome.tabs.create({ url }, () => { if (chrome.runtime.lastError) window.open(url, "_blank"); });
    } catch (_) { window.open(url, "_blank"); }
  }

  // ── Sheet "Tất cả thủ tục" (singleton trong sidebar.html) ──
  let serviceSheetItems = [];
  let serviceSheetWired = false;
  function ensureServiceSheetWired() {
    if (serviceSheetWired) return;
    serviceSheetWired = true;
    const scrim = document.getElementById("svc-sheet-scrim");
    const closeBtn = document.getElementById("svc-sheet-close");
    const input = document.getElementById("svc-search-input");
    if (!scrim) return;
    const clearBtn = document.getElementById("svc-search-clear");
    closeBtn?.addEventListener("click", closeServiceSheet);
    input?.addEventListener("input", () => {
      if (clearBtn) clearBtn.hidden = !input.value;
      renderServiceSheetList(input.value);
    });
    clearBtn?.addEventListener("click", () => {
      input.value = "";
      clearBtn.hidden = true;
      renderServiceSheetList("");
      input.focus();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !scrim.hidden) closeServiceSheet();
    });
  }
  function openServiceSheet(items) {
    ensureServiceSheetWired();
    const scrim = document.getElementById("svc-sheet-scrim");
    const input = document.getElementById("svc-search-input");
    if (!scrim) return;
    serviceSheetItems = items || [];
    if (input) input.value = "";
    const clearBtn = document.getElementById("svc-search-clear");
    if (clearBtn) clearBtn.hidden = true;
    const count = document.getElementById("svc-sheet-count");
    if (count) count.textContent = `${serviceSheetItems.length} thủ tục`;
    // Màn danh sách phủ phần dưới header (header vẫn hiện như mọi màn khác của thiết kế), bỏ thanh nút Âm thanh/Trò
    // chuyện mới theo Figma — đổi lớp trước khi đo đáy header.
    document.body.classList.add("svc-sheet-mode");
    syncHomeMode();
    const head = document.querySelector(".bot-h");
    scrim.style.top = head ? `${Math.round(head.getBoundingClientRect().bottom)}px` : "";
    renderServiceSheetList("");
    scrim.hidden = false;
    requestAnimationFrame(() => input?.focus());
  }
  function closeServiceSheet() {
    const scrim = document.getElementById("svc-sheet-scrim");
    if (scrim) scrim.hidden = true;
    document.body.classList.remove("svc-sheet-mode");
    syncHomeMode();
  }
  function renderServiceSheetList(query) {
    const list = document.getElementById("svc-slist");
    if (!list) return;
    const ql = foldVi(query).trim();
    // Gõ vài từ không liền nhau trong tên ("đăng ký đất đai lần đầu" ↔ "Đăng ký đất đai, …, lần đầu") vẫn ra: dòng nào
    // có ĐỦ mọi từ (tên ngắn + mô tả + tên đầy đủ) là khớp.
    const words = ql.split(/\s+/).filter(Boolean);
    const hasAllWords = (it) => {
      const text = [it.title, it.subtitle, it.label].map(foldVi).join(" ");
      return words.every((w) => text.includes(w));
    };
    const subset = serviceSheetItems.filter((it) => !ql || foldVi(it.title).includes(ql)
      || foldVi(it.subtitle).includes(ql) || foldVi(it.label).includes(ql)
      || codeMatches(it.code, query) || hasAllWords(it));
    list.innerHTML = "";
    if (!subset.length) {
      const none = document.createElement("div");
      none.className = "snone";
      none.innerHTML = `${UI_IMG("khong-tim-thay.png", 160, 160, "snone-img")}
        <p>Không tìm thấy thủ tục phù hợp.<br>Công dân thử từ khoá khác nhé.</p>`;
      list.appendChild(none);
      return;
    }
    subset.forEach((it) => {
      const row = document.createElement("button");
      row.type = "button";
      row.className = "srow";
      const hmongLine = it.titleHmong
        ? `<span class="srow-hm">${window.escapeHtml(it.titleHmong)}</span>` : "";
      const sub = it.subtitle
        ? `<span class="srow-sd">${window.escapeHtml(it.subtitle)}</span>` : "";
      const code = it.code
        ? `<span class="srow-cd">Mã ${codeMatches(it.code, query)
          ? `<mark>${window.escapeHtml(it.code)}</mark>` : window.escapeHtml(it.code)}</span>` : "";
      row.innerHTML = `<span class="srow-ic">${bieuTuongThuTuc(it)}</span>
        <span class="srow-tx"><span class="srow-tn">${highlightMatch(it.title, query)}</span>${hmongLine}${code}${sub}</span>
        <svg class="srow-ch" viewBox="0 0 24 24" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg>`;
      row.addEventListener("click", () => { closeServiceSheet(); pickProcedure(it); });
      list.appendChild(row);
      thuGonTen(row.querySelector(".srow-tn"));
    });
  }
  // Tìm theo MÃ TTHC (vd "1.013225"): chỉ xét khi ô tìm kiếm toàn chữ số/dấu chấm và có từ 3 chữ
  // số — gõ đủ mã, bỏ "1.", hay chỉ vài số cuối ("13225") đều ra. Gõ chữ thì không đụng tới mã.
  function codeMatches(code, query) {
    const q = String(query || "").trim();
    if (!code || !/^[\d.\s]+$/.test(q)) return false;
    const digits = q.replace(/\D/g, "");
    if (digits.length < 3) return false;
    return String(code).includes(q.replace(/\s/g, "")) || String(code).replace(/\D/g, "").includes(digits);
  }

  // Tô vàng đoạn khớp khi gõ CÓ dấu (khớp trực tiếp); gõ không dấu vẫn lọc ra nhưng không tô
  // (map vị trí qua bỏ dấu dễ lệch) — an toàn hơn là tô sai.
  function highlightMatch(title, query) {
    const q = String(query || "").trim();
    const esc = window.escapeHtml(title);
    if (!q) return esc;
    const i = title.toLowerCase().indexOf(q.toLowerCase());
    if (i < 0) return esc;
    const a = window.escapeHtml(title.slice(0, i));
    const b = window.escapeHtml(title.slice(i, i + q.length));
    const c = window.escapeHtml(title.slice(i + q.length));
    return `${a}<mark>${b}</mark>${c}`;
  }

  // Combobox tìm kiếm cho danh sách dài (34 tỉnh / cả trăm xã): gõ để lọc (không dấu vẫn
  // khớp), danh sách cao ~6 dòng cuộn được — select trần sổ full rất dài và vướng mắt.
  function makeSearchSelect({ placeholder, onPick }) {
    const wrap = document.createElement("div");
    wrap.className = "ssel";
    const input = document.createElement("input");
    input.type = "text";
    input.placeholder = placeholder;
    input.autocomplete = "off";
    input.spellcheck = false;
    const list = document.createElement("div");
    list.className = "ssel-list";
    list.hidden = true;
    let options = [];
    let value = "";
    const fold = (s) => String(s || "").replace(/Đ/g, "D").replace(/đ/g, "d")
      .normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
    function render(q) {
      const ql = fold(q).trim();
      list.innerHTML = "";
      // o.keywords: chữ tìm thêm (vd tên các xã của một chi nhánh VPĐK) — gõ tên xã cũng ra văn phòng.
      const subset = options.filter((o) => !ql || fold(`${o.label} ${o.keywords || ""}`).includes(ql));
      if (!subset.length) {
        const d = document.createElement("div");
        d.className = "ssel-empty";
        d.textContent = "Không tìm thấy";
        list.appendChild(d);
        return;
      }
      subset.forEach((o) => {
        const it = document.createElement("div");
        it.className = "ssel-item" + (o.label === value ? " on" : "");
        it.textContent = o.label;
        if (o.sub) { // dòng phụ (tiếng Mông ở chế độ song ngữ / các xã của chi nhánh VPĐK) — chỉ hiển thị
          const sub = document.createElement("div");
          sub.className = "ssel-sub";
          sub.textContent = o.sub;
          it.appendChild(sub);
        }
        it.__opt = o;
        // mousedown + preventDefault: chọn TRƯỚC khi input blur kịp đóng danh sách.
        it.addEventListener("mousedown", (e) => { e.preventDefault(); pick(o); });
        list.appendChild(it);
      });
    }
    function pick(o) {
      value = o.label;
      input.value = o.label;
      list.hidden = true;
      input.blur();
      onPick(o);
    }
    // Ô cuối card (Đối tượng thực hiện) nằm sát đáy khung chat → danh sách mở xuống bị cắt
    // mất, công dân không thấy lựa chọn nào. Đo chỗ trống thật rồi mới quyết mở lên hay xuống.
    function placeList() {
      const room = window.innerHeight - input.getBoundingClientRect().bottom;
      list.classList.toggle("up", room < 240);
    }
    const open = () => { list.hidden = false; placeList(); };
    input.addEventListener("focus", () => { input.select(); render(""); open(); });
    input.addEventListener("input", () => { render(input.value); open(); });
    // Blur không chọn gì → trả lại giá trị đang chọn (chữ đang gõ chỉ là bộ lọc).
    input.addEventListener("blur", () => { list.hidden = true; input.value = value; });
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        const first = list.querySelector(".ssel-item");
        if (first && !list.hidden) pick(first.__opt);
      } else if (e.key === "Escape") input.blur();
    });
    wrap.append(input, list);
    return {
      el: wrap,
      setOptions(next) { options = next || []; },
      setValue(v) { value = v || ""; input.value = value; },
      setDisabled(d) { input.disabled = !!d; },
      get value() { return value; },
    };
  }

  function renderLocationPicker(card) {
    const el = document.createElement("div");
    el.className = "loc";
    const cur = card.current || {};
    // Chế độ tiếng Mông: BE gắn card.hmong (nhãn + subject_options) → nhãn song ngữ.
    const hm = card.hmong || null;
    const label = (viText, hmText) => `${window.escapeHtml(viText)}${
      hm && hmText ? ` <i class="lb-hm">· ${window.escapeHtml(hmText)}</i>` : ""}`;
    el.innerHTML = `<div class="loc-t">📍 ${label("Nơi làm thủ tục", hm?.title)}</div>`;
    const provinces = card.provinces || [];
    const subjectConfig = card.executionSubject || {};
    const subjectOptions = Array.isArray(subjectConfig.options) ? subjectConfig.options : [];
    let provSlug = "";

    const provRow = document.createElement("div");
    provRow.className = "sel";
    provRow.innerHTML = `<span>${label("Tỉnh/Thành phố", hm?.province)}</span>`;
    const wardRow = document.createElement("div");
    wardRow.className = "sel";
    wardRow.innerHTML = `<span>${label("Phường/Xã", hm?.ward)}</span>`;
    const subjectRow = document.createElement("div");
    subjectRow.className = "sel";
    subjectRow.innerHTML = `<span>${label("Đối tượng thực hiện", hm?.subject)}</span>`;

    const wardBox = makeSearchSelect({
      placeholder: "Gõ để tìm xã/phường…",
      onPick: (o) => {
        if (!provSlug) return;
        ask(`__action:set_location:${JSON.stringify({ province_slug: provSlug, ward: o.label })}`,
          "chip", `Chọn nơi làm thủ tục: ${o.label}, ${provBox.value}`, { preserveScroll: true });
      },
    });
    const provBox = makeSearchSelect({
      placeholder: "Gõ để tìm tỉnh/thành…",
      onPick: (o) => { provSlug = o.slug; wardBox.setValue(""); loadWards(); },
    });
    const subjectBox = makeSearchSelect({
      placeholder: "Chọn đối tượng thực hiện…",
      onPick: (o) => {
        ask(`__action:set_execution_subject:${JSON.stringify({ key: o.key })}`,
          "chip", `Đối tượng thực hiện: ${o.label}`, { preserveScroll: true });
      },
    });
    provBox.setOptions(provinces.map((p) => ({ label: p.text, slug: p.slug })));
    subjectBox.setOptions(subjectOptions.map((option) => ({
      key: option.key,
      label: option.label,
      // Dòng phụ tiếng Mông trong dropdown (input vẫn giữ nhãn tiếng Việt khi chọn).
      sub: hm?.subject_options?.[option.key] || "",
    })));
    provRow.appendChild(provBox.el);
    wardRow.appendChild(wardBox.el);
    // Thủ tục cấp tỉnh có lựa chọn "Phường/ Xã | Văn phòng đất đai" (BE card.agencySoToggle, vd đất đai Quảng Trị, tài khoản
    // cấp xã; chữ ô thứ hai ở soText, BE cũ chưa gửi thì "Sở") — hai ô tròn: tích ô thứ hai thì ô Phường/Xã thay bằng tên
    // văn phòng (chọn trong list); trên cổng bot gạt "Sở", ô thứ hai giữ Sở NN&MT, rồi bấm thẻ của văn phòng đã chọn.
    const soToggle = card.agencySoToggle || null;
    if (soToggle) {
      let level = soToggle.current === "xa" ? "xa" : "so";
      const radios = document.createElement("div");
      radios.className = "lvl-radio";
      radios.setAttribute("role", "radiogroup");
      radios.setAttribute("aria-label", "Cơ quan thực hiện");
      const name = `lvl-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      const soText = soToggle.soText || "Sở";
      radios.innerHTML = [["xa", "Phường/ Xã"], ["so", soText]].map(([value, text]) =>
        `<label><input type="radio" name="${name}" value="${value}"><span>${window.escapeHtml(text)}</span></label>`).join("");
      // BE gửi danh sách văn phòng (soToggle.options, người dùng chốt 03/12/2026) → ô CHỌN văn phòng, mặc định chi nhánh
      // của xã đang chọn (wardOffice), chọn văn phòng khác thì BE bấm thẻ của văn phòng đó trên cổng. BE cũ → ô chỉ đọc.
      const offices = Array.isArray(soToggle.options) ? soToggle.options.filter((o) => o && o.name) : [];
      let soBox;
      if (offices.length) {
        const officeBox = makeSearchSelect({
          placeholder: "Gõ tên văn phòng hoặc phường/xã…",
          onPick: (o) => {
            ask(`__action:set_agency_level:${JSON.stringify({ level: "so", office: o.label })}`, "chip",
              `Nộp tại: ${o.label}`, { preserveScroll: true });
          },
        });
        officeBox.setOptions(offices.map((o) => {
          const wards = Array.isArray(o.wards) ? o.wards.join(", ") : "";
          return { label: o.name, sub: wards, keywords: wards };
        }));
        officeBox.setValue(soToggle.office || soToggle.wardOffice || "");
        soBox = officeBox.el;
      } else {
        soBox = document.createElement("div");
        soBox.className = "so-box";
        soBox.textContent = soToggle.soLabel || soText;
      }
      const soHint = document.createElement("div");
      soHint.className = "so-hint";
      const apply = () => {
        radios.querySelectorAll("input").forEach((input) => { input.checked = input.value === level; });
        wardBox.el.hidden = level === "so";
        soBox.hidden = level !== "so";
        // Ô xã được điền giá trị hiện tại SAU đoạn này (cur.ward) → lấy cả hai.
        const wardNow = wardBox.value || cur.ward || "";
        // Có list: chỉ nhắc khi đang để mặc định theo xã; chọn văn phòng khác thì thôi.
        const byWard = !offices.length || !soToggle.office || soToggle.office === soToggle.wardOffice;
        soHint.hidden = level !== "so" || !wardNow || !byWard;
        soHint.textContent = wardNow
          ? (offices.length ? `Mặc định theo ${wardNow}, có thể chọn văn phòng khác` : `Nộp tại chi nhánh phụ trách ${wardNow}`)
          : "";
      };
      radios.addEventListener("change", (e) => {
        const picked = e.target?.value;
        if (!picked || picked === level) return;
        level = picked;
        apply();
        ask(`__action:set_agency_level:${JSON.stringify({ level })}`, "chip",
          level === "so" ? `Nộp tại: ${soToggle.office || soToggle.soLabel || soText}` : "Nộp tại: Phường/Xã",
          { preserveScroll: true });
      });
      wardRow.querySelector("span").replaceWith(radios);
      wardRow.append(soBox, soHint);
      apply();
    }
    subjectRow.appendChild(subjectBox.el);
    el.append(provRow, wardRow);
    if (subjectOptions.length) el.append(subjectRow);
    addNode(el);

    async function loadWards() {
      wardBox.setOptions([]);
      wardBox.setDisabled(true);
      const data = await api.getWards(provSlug);
      const names = (data?.communes || [])
        .map((w) => (typeof w === "string" ? w : (w?.text || w?.name || "")))
        .filter(Boolean);
      wardBox.setOptions(names.map((n) => ({ label: n })));
      wardBox.setDisabled(false);
    }

    // Nơi hiện tại của phiên (acc gắn tỉnh/xã hoặc đã chọn trước đó) → hiện sẵn, vẫn đổi được.
    const curProv = provinces.find((p) => p.text === cur.province);
    if (curProv) {
      provSlug = curProv.slug;
      provBox.setValue(curProv.text);
      wardBox.setValue(cur.ward || "");
      loadWards();
    } else {
      wardBox.setDisabled(true); // chọn tỉnh trước rồi mới có danh sách xã
    }
    const currentSubject = subjectOptions.find((option) => option.key === subjectConfig.current)
      || subjectOptions[0];
    subjectBox.setValue(currentSubject?.label || "");
  }

  const DOC_OPTIONS = {
    qr: { icon: "📱", title: "Chụp bằng điện thoại (quét QR)", desc: "Quét mã QR, chụp hoặc chọn ảnh giấy tờ ngay trên điện thoại — nhanh nhất." },
    scan: { icon: "🖨️", title: "Scan tại quầy", desc: "Đặt giấy tờ bản cứng lên máy quét tại quầy." },
    profile: { icon: "📁", title: "Lấy dữ liệu đã lưu", desc: "Đã từng làm và lưu hồ sơ → không cần cung cấp lại." },
  };
  function renderDocOptions(card) {
    const options = card.options || [];
    // Cài đặt "Ưu tiên Scan tại quầy": lượt LIVE + có option scan → TỰ chọn Scan, bỏ câu hỏi.
    // Khôi phục phiên (noTts) thì KHÔNG tự bấm (tránh lặp lệnh).
    if (preferScan && renderingLiveReply && options.includes("scan")) {
      const el = document.createElement("div");
      el.className = "doc-auto-scan";
      const hasQr = options.includes("qr");
      el.innerHTML = `<span>⚙️ Theo cài đặt, tôi dùng <b>Scan tại quầy</b> ạ.</span>${
        hasQr ? '<button type="button" class="doc-auto-qr" data-qr="1">📱 Đổi sang chụp điện thoại (QR)</button>' : ""}`;
      if (hasQr) el.querySelector("[data-qr]")?.addEventListener("click", () => {
        addUserText("Đổi sang chụp điện thoại (QR)");
        ask(`__action:doc_method:${JSON.stringify({ value: "qr" })}`, "chip", "Chụp bằng điện thoại (quét QR)");
      });
      el.dataset.ask = "doc-method";
      addNode(el);
      renderScanGuideCard();
      ask(`__action:doc_method:${JSON.stringify({ value: "scan" })}`, "chip", "Scan tại quầy");
      return;
    }
    options.forEach((key) => {
      const meta = DOC_OPTIONS[key];
      if (!meta) return;
      // Chế độ tiếng Mông: BE gắn card.hmong[key] → dòng nghiêng dưới tên lựa chọn.
      const hmTitle = card.hmong?.[key]?.title || "";
      const hmLine = hmTitle ? `<div class="ot-hm">${window.escapeHtml(hmTitle)}</div>` : "";
      const el = document.createElement("div");
      el.className = "opt";
      // Mốc để gỡ khi trang sang bước khác mà trợ lý hỏi lại (xem dropStaleDocMethodAsk).
      el.dataset.ask = "doc-method";
      el.innerHTML = `<div class="oi">${meta.icon}</div><div>
        <div class="ot">${window.escapeHtml(meta.title)}</div>${hmLine}
        <div class="od">${window.escapeHtml(meta.desc)}</div></div>`;
      el.addEventListener("click", () => {
        addUserText(meta.title, hmTitle);
        // Chọn Scan tại quầy → dựng thẻ hướng dẫn (ảnh + lời) NGAY, TRƯỚC khi BE trả checklist/nút
        // → thẻ nằm TRÊN, danh sách giấy tờ + nút "Đã đưa đủ" nằm DƯỚI CÙNG.
        if (key === "scan") renderScanGuideCard();
        ask(`__action:doc_method:${JSON.stringify({ value: key })}`, "chip", meta.title);
      });
      addNode(el);
    });
  }

  // ── Card "cách nhận kết quả" (bước 4) ──
  // Trợ lý đã gạt sẵn một công tắc trên trang; thẻ ở đây chỉ phản chiếu lựa chọn đó và cho đổi.
  // Mỗi lượt BE trả lại card với `selected` mới → gỡ card cũ, không để hai bộ thẻ chồng nhau
  // rồi công dân bấm nhầm cái đã cũ.
  function renderResultMethods(card) {
    document.querySelectorAll(".result-methods").forEach((el) => el.remove());
    const wrap = document.createElement("div");
    wrap.className = "result-methods";
    (card.options || []).forEach((opt) => {
      const el = document.createElement("div");
      el.className = "opt" + (opt.key === card.selected ? " picked" : "");
      el.innerHTML = `<div class="oi">${window.escapeHtml(opt.icon || "")}</div><div>
        <div class="ot">${window.escapeHtml(opt.label || "")}</div>
        <div class="od">${window.escapeHtml(opt.desc || "")}</div></div>`;
      el.addEventListener("click", () => {
        if (opt.key === card.selected) return; // đang chọn rồi, bấm lại không gạt lại cho rối
        addUserText(opt.label || "");
        ask(String(opt.send || ""), "chip", opt.label || "");
      });
      wrap.appendChild(el);
    });
    addNode(wrap);
  }

  // Cổng liên thông, bước nhận kết quả: mỗi giấy tờ một dòng (tên + các lựa chọn bấm qua lại); dòng cổng đặt sẵn chỉ
  // hiện giá trị. Bấm một lựa chọn → BE nhờ engine đổi đúng ô đó rồi vẽ lại thẻ theo trang.
  function renderLtResultGroups(card) {
    document.querySelectorAll(".lt-result-groups").forEach((el) => el.remove());
    const rows = (card.rows || []).filter((row) => row && row.name);
    if (!rows.length) return;
    const wrap = document.createElement("div");
    wrap.className = "lt-result-groups";
    rows.forEach((row) => {
      const line = document.createElement("div");
      line.className = "ltr-row";
      const name = document.createElement("div");
      name.className = "ltr-name";
      name.textContent = row.label || "";
      line.appendChild(name);
      const opts = document.createElement("div");
      opts.className = "ltr-opts";
      if (row.fixed || !(row.options || []).length) {
        const fixed = document.createElement("div");
        fixed.className = "ltr-fixed";
        fixed.textContent = [row.value, row.place].filter(Boolean).join(" — ");
        opts.appendChild(fixed);
      } else {
        (row.options || []).forEach((opt) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "ltr-opt" + (opt.selected ? " picked" : "");
          btn.textContent = opt.label || "";
          btn.setAttribute("aria-pressed", opt.selected ? "true" : "false");
          btn.addEventListener("click", () => {
            // Dòng chọn nhiều (ô tích nhận thông báo SMS / Zalo / Gmail, Quảng Trị): bấm lại ô đã tích là bỏ tích.
            if (opt.selected && !row.multi) return;
            opts.querySelectorAll("button").forEach((b) => { b.disabled = true; });
            addUserText(`${row.label || ""}: ${opt.label || ""}`);
            ask(String(opt.send || ""), "chip", opt.label || "");
          });
          opts.appendChild(btn);
        });
      }
      line.appendChild(opts);
      wrap.appendChild(line);
    });
    addNode(wrap);
  }

  // Hộp thoại "Chọn trường hợp giải quyết" (cổng Bộ Xây dựng): mỗi nhóm (Nơi xử lý / Trường hợp
  // – thời gian) là một danh sách chọn một; nhãn đúng chữ đọc từ cổng. Chọn xong bấm "Xác nhận"
  // → gửi chỉ số đã chọn của từng nhóm, BE gửi lại nhãn nguyên văn để engine chọn trên cổng.
  function renderMaeDialogChoice(card) {
    document.querySelectorAll(".mae-dialog-choice").forEach((el) => el.remove());
    const groups = (card.groups || []).filter((g) => Array.isArray(g.options) && g.options.length);
    if (!groups.length) return;
    const wrap = document.createElement("div");
    wrap.className = "result-methods mae-dialog-choice";
    const picks = {};
    groups.forEach((group) => {
      picks[group.key] = Number.isInteger(group.selected) ? group.selected : 0;
      const title = document.createElement("div");
      title.className = "mdc-title";
      title.textContent = group.label || "";
      wrap.appendChild(title);
      const rows = group.options.map((opt, index) => {
        const el = document.createElement("div");
        el.className = "opt" + (index === picks[group.key] ? " picked" : "");
        el.innerHTML = `<div>
          <div class="ot">${window.escapeHtml(opt.label || "")}</div>
          <div class="od">${window.escapeHtml(opt.desc || "")}</div></div>`;
        el.addEventListener("click", () => {
          picks[group.key] = index;
          rows.forEach((row, i) => row.classList.toggle("picked", i === index));
        });
        wrap.appendChild(el);
        return el;
      });
    });
    const submit = document.createElement("button");
    submit.className = "chip solid";
    submit.textContent = card.submitLabel || "Xác nhận";
    submit.addEventListener("click", () => {
      wrap.querySelectorAll(".opt, button").forEach((el) => {
        el.style.pointerEvents = "none";
        if (el.tagName === "BUTTON") el.disabled = true;
      });
      const summary = groups.map((g) => g.options[picks[g.key]]?.label || "").filter(Boolean).join(" · ");
      addUserText(summary);
      ask(`__action:set_mae_dialog:${JSON.stringify(picks)}`, "chip", summary);
    });
    wrap.appendChild(submit);
    addNode(wrap);
  }

  // ── Card tiến trình xử lý giấy tờ (thường 30–90s) ──
  // Chặng chủ hồ sơ vẫn diễn giải 4 bước; chặng điền tờ khai chỉ hiện một dòng gọn.
  const PIPE_STAGES = [
    { from: 0, label: "Kiểm tra ảnh đã nhận", hm: "Xyuas cov duab" },
    { from: 3, label: "Đọc chữ trên giấy tờ (OCR)", hm: "Nyeem ntawv (OCR)" },
    { from: 22, label: "Bóc tách và đối chiếu thông tin", hm: "Muab thiab piv cov ntaub ntawv" },
    { from: 45, label: "Chuẩn bị điền biểu mẫu", hm: "Npaj sau daim foos" },
  ];
  let $pipe = null;
  let pipeTimer = null;
  let pipeT0 = 0;
  let pipeFinished = false;

  function renderPipeSteps(elapsed, doneAll) {
    $pipe?.querySelectorAll(".pipe-step").forEach((row, i) => {
      const started = elapsed >= PIPE_STAGES[i].from;
      const ended = doneAll || (i + 1 < PIPE_STAGES.length && elapsed >= PIPE_STAGES[i + 1].from);
      row.className = "pipe-step" + (ended ? " done" : started ? " active" : "");
      row.querySelector(".pic").textContent = ended ? "✓" : String(i + 1);
      row.querySelector(".ps").innerHTML = !ended && started ? '<span class="pipe-spin"></span>' : "";
    });
  }

  function showPipelineCard(label, detailed = false) {
    if ($pipe && !pipeFinished) return; // đang chạy rồi — không dựng card thứ 2
    pipeFinished = false;
    pipeT0 = Date.now();
    $pipe = document.createElement("div");
    $pipe.className = "pipe-card";
    $pipe.dataset.label = label;
    $pipe.dataset.detailed = detailed ? "1" : "0";
    $pipe.innerHTML = `
      <div class="pipe-h">🤖 ${window.escapeHtml(label)}</div>
      <div class="prog"><i style="width:4%"></i></div>
      ${detailed ? PIPE_STAGES.map((stage, i) => `
        <div class="pipe-step"><span class="pic">${i + 1}</span>
          <span class="pl">${stage.label}${voiceLang === "hmong" && stage.hm
            ? `<i class="pl-hm">${stage.hm}</i>` : ""}</span><span class="ps"></span></div>`).join("") : ""}`;
    addNode($pipe);
    if (detailed) renderPipeSteps(0, false);
    clearInterval(pipeTimer);
    pipeTimer = setInterval(() => {
      const t = (Date.now() - pipeT0) / 1000;
      const bar = $pipe?.querySelector(".prog i");
      // Tiệm cận 94% — không bao giờ "đầy" trước khi có mốc thật.
      if (bar) bar.style.width = `${Math.min(94, Math.round(100 * (1 - Math.exp(-t / 30))))}%`;
      if (detailed) renderPipeSteps(t, false);
    }, 1000);
  }

  function pipeStop() { clearInterval(pipeTimer); pipeTimer = null; pipeFinished = true; }
  function pipeDone() {
    if (!$pipe || pipeFinished) return;
    pipeStop();
    const detailed = $pipe.dataset.detailed === "1";
    if (detailed) renderPipeSteps(Infinity, true);
    const bar = $pipe.querySelector(".prog i");
    if (bar) bar.style.width = "100%";
    $pipe.classList.add("done");
    $pipe.querySelector(".pipe-h").textContent = detailed
      ? "✅ Đã đọc xong giấy tờ"
      : `✅ ${$pipe.dataset.label || "Đã xử lý xong"}`;
    $messages.scrollTop = $messages.scrollHeight;
  }
  function pipeFail() {
    if (!$pipe || pipeFinished) return;
    pipeStop();
    $pipe.classList.add("err");
    $pipe.querySelector(".pipe-h").textContent = "⚠️ Xử lý giấy tờ chưa xong được";
  }

  // ── Thẻ tiến trình nhiều bước do BE điều khiển (trang nộp một trang, luồng bản 2) ──
  // Action pipeline_steps: có `steps` = dựng thẻ mới; không có = cập nhật thẻ đang hiện (bước `active` đang chạy,
  // các bước trước đã xong; `done` = xong hết; `failed` = bước đang chạy lỗi). Bước đổi theo mốc thật (dữ liệu về,
  // điền xong, đính xong); giữa hai mốc thanh chỉ nhích dần về gần mốc kế, không tự đầy.
  let $steps = null;
  let stepsTimer = null;
  let stepsWidth = 0;

  function stepsBarTo(width) {
    stepsWidth = Math.max(stepsWidth, width);
    const bar = $steps?.querySelector(".steps-bar > i");
    if (bar) bar.style.width = `${stepsWidth.toFixed(1)}%`;
  }

  function renderStepsCard(a) {
    if (Array.isArray(a.steps) && a.steps.length) {
      clearInterval(stepsTimer);
      stepsWidth = 0;
      $steps = document.createElement("div");
      $steps.className = "steps-card";
      $steps.innerHTML = `
        <div class="steps-h"><span class="steps-orb" aria-hidden="true"></span>
          <span class="steps-title"></span><span class="steps-count"></span></div>
        <div class="steps-bar" aria-hidden="true"><i></i></div>
        <ol class="steps-list">${a.steps.map((label) => `
          <li class="steps-item"><span class="steps-ic"></span>
            <span class="steps-label">${window.escapeHtml(String(label))}</span></li>`).join("")}</ol>`;
      addNode($steps);
    }
    if (!$steps) return;
    const items = [...$steps.querySelectorAll(".steps-item")];
    const total = items.length;
    const done = a.done === true;
    const failed = !done && a.failed === true;
    const active = Math.min(Math.max(0, Number(a.active) || 0), total - 1);
    items.forEach((li, i) => {
      const state = done || i < active ? "done" : i === active ? (failed ? "failed" : "active") : "todo";
      if (li.dataset.state === state) return;
      li.dataset.state = state;
      li.querySelector(".steps-ic").textContent = state === "done" ? "✓" : state === "failed" ? "!" : String(i + 1);
    });
    $steps.dataset.state = done ? "done" : failed ? "failed" : "running";
    $steps.querySelector(".steps-orb").hidden = done || failed;
    $steps.querySelector(".steps-title").textContent = done ? `✅ Đã hoàn thành ${total} bước`
      : failed ? "⚠️ Còn bước chưa xong" : "Đang xử lý hồ sơ";
    $steps.querySelector(".steps-count").textContent = done || failed ? "" : `Bước ${active + 1}/${total}`;
    clearInterval(stepsTimer);
    if (done) {
      stepsBarTo(100);
    } else {
      stepsBarTo((100 * active) / total + 3);
      if (!failed) {
        const ceiling = (100 * (active + 1)) / total - 4;
        stepsTimer = setInterval(() => stepsBarTo(stepsWidth + Math.max(0.05, (ceiling - stepsWidth) * 0.04)), 500);
      }
    }
    $messages.scrollTop = $messages.scrollHeight;
  }

  function failStepsCard() {
    if (!$steps || $steps.dataset.state !== "running") return;
    const items = [...$steps.querySelectorAll(".steps-item")];
    const active = Math.max(0, items.findIndex((li) => li.dataset.state === "active"));
    renderStepsCard({ active, failed: true });
  }

  // BE vào owner_filling/filling = pipeline bắt đầu chạy. Chỉ dựng card chờ khi phản hồi
  // chưa có action điền tức thời; áp dụng cả lần xử lý đầu và lần điền lại thông tin.
  function updatePipeFromState(prev, d) {
    const st = d.state || prev;
    if (st === "collecting_docs" || st === "qr_waiting") failStepsCard();
    // Luồng có thẻ nhiều bước (BE gửi pipeline_steps): không dựng thêm card một dòng.
    if ((d.actions || []).some((a) => a.type === "pipeline_steps")) return;
    // Trợ lý hộ kinh doanh đi từng khối (hkd_*): hỏi đáp tại chỗ, không có pha "đang bóc tách" để chờ.
    if ((d.actions || []).some((a) => String(a.type || "").startsWith("hkd_") || a.hkd === true)) return;
    const willFill = (d.actions || []).some((a) =>
      a.type === "fill_fields" || a.type === "fill_owner_fields");
    if ((st === "owner_filling" || st === "filling") && prev !== st && !willFill) {
      if (st === "owner_filling") {
        showPipelineCard("Tôi đang đọc và bóc tách giấy tờ — công dân chờ tôi chút ạ…", true);
      } else {
        showPipelineCard("Bóc tách thông tin và điền biểu mẫu", false);
      }
    }
    else if ($pipe && !pipeFinished) {
      if (willFill || st === "owner_waiting_next" || st === "reviewing" || st === "attaching" || st === "done") pipeDone();
      else if (st === "collecting_docs" || st === "qr_waiting") pipeFail();
    }
  }

  // Chú giải màu ô sau khi điền: xanh = đọc từ giấy tờ, vàng = giá trị mặc định
  // (khớp viền vàng trên form), đỏ = chưa tìm thấy ô. Đếm từ chính payload fill.
  function renderFillLegend(fields, res) {
    const filled = res?.filled || 0;
    if (!filled) return;
    const yellow = Math.min((fields || []).filter((f) => f && f.default).length, filled);
    const red = (res?.notFound || []).length;
    const el = document.createElement("div");
    el.className = "legend";
    el.innerHTML = `
      <span><i class="dot g"></i>${filled - yellow} ô đọc từ giấy tờ</span>
      <span><i class="dot y"></i>${yellow} ô mặc định — kiểm tra lại</span>
      ${red ? `<span><i class="dot r"></i>${red} ô chưa điền được</span>` : ""}`;
    addNode(el);
  }

  // ── Phiên tải giấy tờ qua QR (Bước 5 — docs/05) ──
  let uploadWs = null;
  let uploadWsGeneration = 0;
  let uploadWsReconnectTimer = null;
  let $docProgress = null;
  let uploadSid = null; // phiên đang mở — dùng cho nhánh "Scan tại quầy" (upload từ máy tính)
  // Cổng cho nút "Đã đưa đủ giấy tờ, xử lý đi": chỉ mở khi phiên đã nhận ≥1 tệp.
  let docsReceived = false;
  // Mic tạm nghỉ ở bước gửi giấy tờ (xem micHeld): số tệp phiên đã nhận, lúc số đó đổi lần cuối, số đợt đang tải.
  let docsCount = 0;
  let docsChangedAt = 0;
  let uploadsInFlight = 0;
  // Trang đăng nhập SSO/VNeID đang hiện (watcher đọc ctx.loginPage); null = chưa đọc được trang lần nào.
  let loginPageNow = null;
  const DOCS_SETTLE_MS = 5000;
  // Công dân tự bấm nút mic → phiên nghe đó không bị micHeld tắt ngang.
  let micByHand = false;
  // Phiên scan tại quầy được BE cho phép TỰ CHỐT sau mỗi đợt chọn tệp (pick_files.auto_run):
  // đợt tệp đã phân loại xong ngay trong request /files → gửi docs_complete như bấm nút
  // "Đã đưa đủ", khỏi bắt công dân bấm tay. QR / lượt Điều chỉnh giấy tờ: rỗng = chốt tay.
  let uploadAutoRunSid = "";
  let $docsDoneChip = null;
  const $fileListScrim = document.getElementById("file-list-scrim");
  const $fileListDialog = document.getElementById("file-list-dialog");
  const $fileListTitle = document.getElementById("file-list-title");
  const $fileListSummary = document.getElementById("file-list-summary");
  const $fileListIcon = document.getElementById("file-list-icon");
  const $fileListBody = document.getElementById("file-list-body");
  const $fileListError = document.getElementById("file-list-error");
  const $fileListClose = document.getElementById("file-list-close");
  let uploadSessionFiles = [];
  let uploadSessionProgress = null;
  let activeFileGroup = null; // {docKey, name, icon, unknown}
  let fileListReturnFocus = null;
  let fileListLoadSeq = 0;
  const deletingFileIds = new Set();
  // rel trên đĩa ↔ fid trên phiên cho tệp từ máy quét. Xem lib/scanDongBo.js: chuyển file vào thư
  // mục con bắn CẶP removed+added; bản cũ xoá theo TÊN nên để lại hai bản hoặc xoá nhầm tệp trùng
  // tên của công dân.
  const scanDongBo = window.TLNDScanDongBo ? window.TLNDScanDongBo.tao() : null;
  // Xem trước: nội dung lấy từ BE, chỉ tệp ĐANG XEM (xem preview.js). fid -> Promise<{mime,dataUrl}>.
  const previewDuLieu = new Map();
  let previewDangMo = false;
  let previewGhim = false;          // khung đang GHIM (mở bằng nhấn) hay chỉ xem tạm lúc rê chuột
  let previewHenHien = null;
  const PREVIEW_TRE_MS = 350;        // rê lướt qua danh sách thì không nháy khung liên tục

  // Rê chuột lên dòng tệp trong sheet → xem tạm (giống autofill). Đang ghim thì không đổi khung.
  function batDauRePreview(nhom, chiSo) {
    if (previewGhim) return;
    if (previewHenHien) clearTimeout(previewHenHien);
    previewHenHien = setTimeout(() => {
      previewHenHien = null;
      void moPreviewNhom(nhom, chiSo, { ghim: false });
    }, PREVIEW_TRE_MS);
  }
  function ketThucRePreview() {
    if (previewHenHien) { clearTimeout(previewHenHien); previewHenHien = null; }
    // Chỉ XIN ẩn: content.js biết con trỏ có đang ở trên khung không (rê sang để cuộn thì giữ).
    if (previewDangMo && !previewGhim) void sendToContent({ action: "tlndPreviewHide" });
  }

  // ── Tên tệp đã sửa (theo phiên) ──
  // BE không có API đổi tên tệp trong phiên → giữ tên mới ở đây và áp vào MỌI chỗ tên đó đi ra:
  // danh sách, khung xem trước, và payload đính kèm lên cổng (fetchSessionFilesAsPayload).
  const KHOA_TEN_SUA = "tlnd_ten_tep_sua"; // { [sid]: { luc, ten: { [fid]: name } } }
  let tenSuaTheoFid = new Map();
  function tenHienThi(file) {
    return tenSuaTheoFid.get(file?.fid) || file?.name || "";
  }
  async function napTenSua(sid) {
    try {
      const res = await chrome.storage.local.get(KHOA_TEN_SUA);
      if (sid !== uploadSid) return;
      const m = res?.[KHOA_TEN_SUA]?.[sid]?.ten;
      if (!m || typeof m !== "object") return;
      for (const [fid, ten] of Object.entries(m)) {
        if (typeof ten === "string" && ten && !tenSuaTheoFid.has(fid)) tenSuaTheoFid.set(fid, ten);
      }
      if (activeFileGroup) renderUploadFileList();
    } catch (_) { /* mất tên đã sửa chỉ làm hiện lại tên gốc */ }
  }
  async function luuTenSua() {
    const sid = uploadSid;
    if (!sid) return;
    try {
      const res = await chrome.storage.local.get(KHOA_TEN_SUA);
      const m = res?.[KHOA_TEN_SUA] || {};
      const gio = Date.now();
      for (const k of Object.keys(m)) if (gio - Number(m[k]?.luc || 0) > 24 * 60 * 60 * 1000) delete m[k];
      m[sid] = { luc: gio, ten: Object.fromEntries(tenSuaTheoFid) };
      await chrome.storage.local.set({ [KHOA_TEN_SUA]: m });
    } catch (_) { /* ignore */ }
  }

  // ── Sổ sách tệp quét: sống qua lần dựng lại iframe ──
  // Ở chế độ đẩy trang, iframe sidebar bị dựng lại MỖI LẦN chuyển trang. Sổ rel→fid chỉ nằm trong bộ
  // nhớ thì sau một lần điều hướng, file.removed không tìm được fid để gỡ → trùng bản quay lại. Cùng
  // lý do, watermark và bộ nhớ "đã gỡ tay" cũng phải xuống storage (autofill cũng làm vậy).
  const KHOA_SO_SACH_SCAN = "tlnd_scan_so_sach";                     // { [sid]: { luc, tep } }
  const KHOA_WATERMARK_SCAN = `tlnd_scan_watermark_${TAB_ID || "khong-tab"}`;
  const KHOA_DA_GO_SCAN = "tlnd_scan_da_go";                         // [{ hash, rel, luc }]
  const SCAN_DA_GO_MAX = 200;
  const SCAN_TTL_MS = 24 * 60 * 60 * 1000;
  let scanDaGo = new Map();            // hash -> { rel, luc }: nội dung đã bị GỠ TAY
  let scanAgentHelpers = null;         // { listFiles, fetchBlob, renameFile, caps } từ onConnected
  let scanAgentCaps = [];
  let scanDoiSoatSid = "";             // mỗi phiên chỉ đối soát một lần
  const scanDangDoiTen = new Set();    // rel cũ/mới của lần đổi tên do CHÍNH mình — bỏ qua cặp event

  async function napSoSachScan(sid) {
    if (!scanDongBo || !sid) return;
    try {
      const res = await chrome.storage.local.get(KHOA_SO_SACH_SCAN);
      if (sid !== uploadSid) return;
      scanDongBo.nap(res?.[KHOA_SO_SACH_SCAN]?.[sid]?.tep);
    } catch (_) { /* mất sổ chỉ làm mất khả năng gỡ tệp đã chuyển đi */ }
  }
  async function luuSoSachScan() {
    const sid = uploadSid;
    if (!scanDongBo || !sid) return;
    try {
      const res = await chrome.storage.local.get(KHOA_SO_SACH_SCAN);
      const m = res?.[KHOA_SO_SACH_SCAN] || {};
      const gio = Date.now();
      for (const k of Object.keys(m)) if (gio - Number(m[k]?.luc || 0) > SCAN_TTL_MS) delete m[k];
      m[sid] = { luc: gio, tep: scanDongBo.xuat() };
      await chrome.storage.local.set({ [KHOA_SO_SACH_SCAN]: m });
    } catch (_) { /* ignore */ }
  }
  async function napWatermarkScan() {
    try {
      const res = await chrome.storage.local.get(KHOA_WATERMARK_SCAN);
      const ms = Number(res?.[KHOA_WATERMARK_SCAN] || 0);
      if (Number.isFinite(ms) && ms > scanWatermarkMs) scanWatermarkMs = ms;
    } catch (_) { /* ignore */ }
  }
  async function napDaGoScan() {
    try {
      const res = await chrome.storage.local.get(KHOA_DA_GO_SCAN);
      const ds = Array.isArray(res?.[KHOA_DA_GO_SCAN]) ? res[KHOA_DA_GO_SCAN] : [];
      const gio = Date.now();
      for (const e of ds) {
        if (e && typeof e.hash === "string" && gio - Number(e.luc || 0) < SCAN_TTL_MS && !scanDaGo.has(e.hash)) {
          scanDaGo.set(e.hash, { rel: e.rel || null, luc: Number(e.luc) || gio });
        }
      }
    } catch (_) { /* mất bộ nhớ này chỉ làm mất phép chặn, không làm hỏng gì */ }
  }
  function luuDaGoScan() {
    try {
      const ds = [...scanDaGo.entries()]
        .map(([hash, v]) => ({ hash, rel: v.rel, luc: v.luc }))
        .sort((a, b) => b.luc - a.luc)
        .slice(0, SCAN_DA_GO_MAX);
      scanDaGo = new Map(ds.map((e) => [e.hash, { rel: e.rel, luc: e.luc }]));
      void chrome.storage.local.set({ [KHOA_DA_GO_SCAN]: ds });
    } catch (_) { /* ignore */ }
  }
  // Gỡ tay là một QUYẾT ĐỊNH: nhớ theo NỘI DUNG để lô gom / đối soát sau không tự đưa lại.
  function ghiNhanDaGo(hash, rel) {
    if (!hash) return;
    scanDaGo.set(hash, { rel: rel || null, luc: Date.now() });
    luuDaGoScan();
  }

  async function sha256Hex(blob) {
    const digest = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
    return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
  }

  // Tính năng "gom lô tệp quét có sẵn trong thư mục" ĐÃ GỠ (chốt nghiệp vụ 23/09/2026).
  // Nó đọc /v1/files rồi ĐOÁN tệp nào thuộc công dân đang ngồi đây theo khoảng cách thời gian;
  // đoán không chắc thì hiện danh sách cho cán bộ chọn tay. Nay chỉ nhận tệp máy quét bắn ra
  // trong lúc phiên đang mở (event file.added) — quét ra tệp nào nhận tệp đó, không đoán.

  // Đối soát MỘT LẦN mỗi phiên: tệp đã tải lên (sổ rel→fid) với trạng thái THẬT trên đĩa — bắt đúng ca
  // "bị xoá/ghi đè trong lúc Trợ lý đóng", thứ SSE sống không thấy được.
  async function doiSoatTepQuet() {
    const sid = uploadSid;
    if (!sid || !scanAgentHelpers || !scanDongBo || scanDoiSoatSid === sid) return;
    const ds = scanDongBo.danhSach();
    if (!ds.length) return;
    scanDoiSoatSid = sid;
    let trenDia;
    try {
      trenDia = await scanAgentHelpers.listFiles();
    } catch (_) {
      scanDoiSoatSid = "";
      return;
    }
    // Chốt chặn XOÁ OAN: listFiles() trả {files: []} KHÔNG kèm folder khi request hỏng (chưa chọn
    // thư mục, ổ mạng rớt…). Tin danh sách rỗng đó là gỡ sạch giấy tờ của công dân.
    if (typeof trenDia?.folder !== "string" || sid !== uploadSid) { scanDoiSoatSid = ""; return; }
    const con = new Set((trenDia.files || []).map((f) => f?.rel).filter(Boolean));
    for (const muc of ds) {
      if (sid !== uploadSid || uploadSessionProgress?.complete) return;
      if (!con.has(muc.rel)) {
        const fid = scanDongBo.daXoa(muc.rel);
        if (fid) await deleteUploadSessionFile({ fid, name: scanBaseName(muc.rel) });
        continue;
      }
      // Còn trên đĩa: onScanFile tự so hash — trùng thì bỏ qua, khác thì tải bản mới rồi gỡ bản cũ.
      await onScanFile({ rel: muc.rel }, () => scanAgentHelpers.fetchBlob(muc.rel));
    }
    void luuSoSachScan();
  }

  // Tính năng "dùng lại hồ sơ trước" ĐÃ GỠ (chốt nghiệp vụ 23/09/2026). Nó cất tham chiếu giấy tờ
  // của công dân vừa xong (tlnd_ho_so_truoc_<tab>) để mời dùng lại. Gỡ code thôi thì các khoá đó
  // nằm lại trên máy quầy mãi, vì TTL 30 phút chỉ chạy khi còn code đọc nó — dọn một lần lúc dựng.
  void (async () => {
    try {
      const all = await chrome.storage.local.get(null);
      const keys = Object.keys(all || {}).filter((k) => k.startsWith("tlnd_ho_so_truoc_"));
      if (keys.length) await chrome.storage.local.remove(keys);
    } catch (_) { /* không chặn khởi động */ }
  })();

  // ── Sửa tên tệp ngay trong danh sách ──
  // Tệp từ máy quét: đổi luôn tên trên đĩa qua agent (caps "rename") — giống autofill mục 4.13.
  function batDauSuaTen(file, nameEl) {
    if (nameEl.parentElement?.querySelector(".file-list-rename-input")) return;
    const o = document.createElement("input");
    o.type = "text";
    o.className = "file-list-rename-input";
    o.value = tenHienThi(file);
    o.setAttribute("aria-label", "Tên tệp mới");
    let xong = false;
    const huy = () => { if (!xong) { xong = true; renderUploadFileList(); } };
    o.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        if (!xong) { xong = true; void ketThucSuaTen(file, o.value); }
      } else if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation(); // Esc chỉ huỷ sửa tên, không đóng luôn danh sách
        huy();
      }
    });
    o.addEventListener("blur", huy); // bấm ra ngoài = huỷ, không tự lưu (tránh sửa nhầm mà không hay)
    nameEl.replaceWith(o);
    o.focus();
    const cham = o.value.lastIndexOf(".");
    o.setSelectionRange(0, cham > 0 ? cham : o.value.length);
  }

  async function ketThucSuaTen(file, tenNhap) {
    const ten = String(tenNhap || "").trim();
    if (!ten || ten === tenHienThi(file)) { renderUploadFileList(); return; }
    const goc = scanDongBo?.timTheoFid(file.fid);
    if (goc) {
      if (!scanAgentHelpers?.renameFile) {
        setStatus("⚠️ Chưa kết nối được máy quét nên chưa đổi tên tệp trên đĩa được.", true);
        renderUploadFileList();
        return;
      }
      const relCu = goc.rel;
      let relMoi = relCu;
      scanDangDoiTen.add(relCu);
      try {
        const res = await scanAgentHelpers.renameFile(relCu, ten);
        relMoi = res?.rel || relCu.replace(/[^/]*$/, ten);
        scanDangDoiTen.add(relMoi); // chặn luôn cặp removed+added do chính lần đổi tên này sinh ra
        scanDongBo.doiRel(relCu, relMoi);
        void luuSoSachScan();
      } catch (e) {
        const msg = e?.code === "NAME_EXISTS"
          ? `Trong thư mục quét đã có tệp tên "${ten}" rồi — đặt tên khác ạ.`
          : e?.code === "BAD_NAME"
            ? "Tên không hợp lệ: phải là tên tệp trần và giữ đuôi .pdf."
            : `Không đổi tên được tệp trên máy: ${viError(e, "tệp đang mở ở chương trình khác hoặc máy quét chưa sẵn sàng.")}`;
        console.warn("[TLND] Đổi tên tệp máy quét lỗi:", relCu, e);
        setStatus(`⚠️ ${msg}`, true);
        renderUploadFileList();
        return;
      } finally {
        // Nới sau một nhịp để cặp event do chính lần đổi tên này sinh ra kịp đi qua.
        setTimeout(() => { scanDangDoiTen.delete(relCu); scanDangDoiTen.delete(relMoi); }, 5000);
      }
    }
    tenSuaTheoFid.set(file.fid, ten);
    void luuTenSua();
    renderUploadFileList();
    showToast(goc ? `✎ Đã đổi tên thành "${ten}" (cả trên đĩa).` : `✎ Đã đổi tên thành "${ten}".`);
  }

  // ── Kéo-thả tệp vào Trợ lý ──
  // Lối vào thủ công SONG SONG với nút 📷 chọn tệp — đi đúng một đường tải lên (uploadFilesToSession).
  // Nghe trên document CỦA CHÍNH sidebar (iframe đẩy trang hoặc khung bên), không nghe trên trang
  // cổng: nghe ở trang là preventDefault luôn ô tải tệp của chính cổng dịch vụ công.
  // Khác autofill: không cần tầng content.js — khung đẩy trang của handfree là iframe phủ kín, không
  // có tiêu đề/viền thuộc trang gốc mà con trỏ phải đi qua.
  const $dropOverlay = document.getElementById("drop-overlay");
  if ($dropOverlay) {
    let doSau = 0; // dragenter/dragleave lồng nhau khi rê qua phần tử con — đếm thay vì bật/tắt
    const laKeoTep = (e) => Array.from(e.dataTransfer?.types || []).includes("Files");
    const hienLop = () => {
      $dropOverlay.hidden = false;
      requestAnimationFrame(() => $dropOverlay.classList.add("hien"));
    };
    const anLop = () => {
      doSau = 0;
      $dropOverlay.classList.remove("hien");
      setTimeout(() => { if (!$dropOverlay.classList.contains("hien")) $dropOverlay.hidden = true; }, 150);
    };
    document.getElementById("drop-overlay-close")?.addEventListener("click", anLop);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$dropOverlay.hidden) anLop(); });
    document.addEventListener("dragenter", (e) => {
      if (!laKeoTep(e)) return;
      e.preventDefault();
      doSau += 1;
      hienLop();
    });
    document.addEventListener("dragover", (e) => { if (laKeoTep(e)) e.preventDefault(); });
    document.addEventListener("dragleave", (e) => {
      if (!laKeoTep(e)) return;
      doSau = Math.max(0, doSau - 1);
      if (!doSau) anLop();
    });
    document.addEventListener("drop", (e) => {
      if (!laKeoTep(e)) return;
      e.preventDefault();
      anLop();
      const ds = [...(e.dataTransfer?.files || [])];
      if (!ds.length) return;
      markActivity();
      if (!uploadSid || uploadSessionProgress?.complete) {
        setStatus("⚠️ Chưa tới bước tải giấy tờ — chọn thủ tục và cách nộp giấy tờ trước rồi kéo tệp vào ạ.", true);
        setTimeout(() => setStatus(""), 5000);
        return;
      }
      void uploadFilesToSession(ds, { source: "drop" });
    });
  }

  function updateDocsDoneChipLabel(label, labelHmong) {
    if (!$docsDoneChip || !label) return;
    $docsDoneChip.textContent = label;
    if (labelHmong) { // giữ dòng Mông khi BE đổi nhãn nút chốt giấy tờ theo bước
      const hm = document.createElement("span");
      hm.className = "chip-hm";
      hm.textContent = labelHmong;
      $docsDoneChip.appendChild(hm);
    }
    $docsDoneChip.setAttribute("aria-label", label);
  }

  function uploadFileIcon(name) {
    const ext = String(name || "").split(".").pop().toLowerCase();
    if (["jpg", "jpeg", "png", "webp", "heic", "gif"].includes(ext)) return "🖼️";
    if (ext === "pdf") return "📄";
    if (["doc", "docx"].includes(ext)) return "📝";
    if (["xls", "xlsx"].includes(ext)) return "📊";
    return "📎";
  }

  function filesInGroup(group) {
    if (!group) return [];
    return uploadSessionFiles.filter((file) => group.unknown
      ? !file.doc_key
      : file.doc_key === group.docKey);
  }

  function filesInActiveGroup() {
    return filesInGroup(activeFileGroup);
  }

  // ── Xem trước giấy tờ: khung nổi TRÊN TRANG do content.js dựng ──
  async function moPreviewNhom(group, chiSo = 0, { ghim = true } = {}) {
    if (!uploadSid || !group) return;
    markActivity();
    let tep = filesInGroup(group);
    // Doc-row dựng từ progress (WS) có thể tới trước danh sách tệp (REST) → nạp rồi thử lại.
    if (!tep.length) {
      try { await loadUploadSessionFiles(); } catch (_) { /* báo ngay dưới */ }
      tep = filesInGroup(group);
    }
    if (!tep.length) {
      setStatus("⚠️ Chưa tải được danh sách tệp để xem trước.", true);
      return;
    }
    previewDangMo = true;
    previewGhim = ghim;
    await sendToContent({
      action: "tlndPreviewOpen",
      ghim,
      tieuDe: group.name || "Giấy tờ",
      bieuTuong: group.icon || "📄",
      tep: tep.map((f) => ({ fid: f.fid, name: tenHienThi(f) })),
      chiSo: Math.max(0, Math.min(Number(chiSo) || 0, tep.length - 1)),
    });
  }

  function taiDuLieuPreview(fid) {
    if (!previewDuLieu.has(fid)) {
      const sid = uploadSid;
      const p = (async () => {
        const res = await uploadSessionFetch(
          `${BASE_URL}/api/v1/upload-sessions/${encodeURIComponent(sid)}/files/${encodeURIComponent(fid)}`);
        if (!res.ok) throw new Error(`Không tải được tệp (HTTP ${res.status}).`);
        const blob = await res.blob();
        return { mime: blob.type || "", dataUrl: await blobToDataUrl(blob) };
      })();
      // Lỗi thì không giữ trong bộ nhớ — lần xem sau thử lại, không kẹt lỗi cũ.
      p.catch(() => previewDuLieu.delete(fid));
      previewDuLieu.set(fid, p);
    }
    return previewDuLieu.get(fid);
  }

  function dongPreviewTuSidebar() {
    if (previewHenHien) { clearTimeout(previewHenHien); previewHenHien = null; }
    if (!previewDangMo) return;
    previewDangMo = false;
    previewGhim = false;
    void sendToContent({ action: "tlndPreviewClose" });
  }

  chrome.runtime.onMessage.addListener((msg, sender) => {
    if (Number(sender?.tab?.id) !== Number(TAB_ID)) return; // tab khác → kệ
    if (msg?.action === "tlndPreviewCan") {
      const fid = String(msg.fid || "");
      const wallet = fid.startsWith("vi:");
      if (!fid || (!wallet && !uploadSid)) return;
      (wallet ? taiDuLieuPreviewVi(fid) : taiDuLieuPreview(fid))
        .then((d) => sendToContent({ action: "tlndPreviewData", fid, ...d }))
        .catch((e) => sendToContent({ action: "tlndPreviewData", fid, loi: e?.message || "Không tải được tệp." }));
    } else if (msg?.action === "tlndPreviewDaDong") {
      previewDangMo = false;
      previewGhim = false;
    } else if (msg?.action === "tlndPreviewChon" && walletPreview) {
      // Nút "Chọn giấy tờ này" ở thanh dưới khung xem trước → đổi lựa chọn trên thẻ ví, vẽ lại thanh dưới.
      const fid = String(msg.fid || "");
      const index = walletPreview.entries.findIndex((e) => `vi:${e.uri}` === fid);
      if (index < 0) return;
      walletPreview.index = index;
      walletPreview.toggle(Number(walletPreview.entries[index].no));
      void openWalletPreview();
    }
  });

  // Bấm ra ngoài khung xem trước — kể cả chỗ khác TRONG Trợ lý — là đóng. Trừ bấm vào doc-row /
  // dòng tệp: đó là mở hoặc chuyển xem trước. Capture để nút nào tự chặn lan truyền cũng không nuốt.
  document.addEventListener("pointerdown", (e) => {
    if (!previewDangMo || e.target.closest?.(".doc-row.co-xem, .file-list-name.co-xem, .wallet-eye, .wallet-row")) return;
    dongPreviewTuSidebar();
  }, true);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") dongPreviewTuSidebar();
  });
  // Con trỏ TRONG Trợ lý nhưng ngoài dòng tệp → bằng chứng đã rời khung xem tạm (khi con trỏ nằm trên
  // khung, sidebar không nhận được mousemove nào). Xem choChuotRoiDi trong content.js.
  let lucBaoChuotORaNgoai = 0;
  document.addEventListener("mousemove", (e) => {
    if (!previewDangMo || previewGhim || e.target.closest?.(".file-list-row")) return;
    const gio = Date.now();
    if (gio - lucBaoChuotORaNgoai < 150) return; // mousemove bắn liên tục — gom bớt
    lucBaoChuotORaNgoai = gio;
    void sendToContent({ action: "tlndPreviewChuotOSidebar" });
  }, { capture: true, passive: true });

  function setFileListError(message = "") {
    if (!$fileListError) return;
    $fileListError.hidden = !message;
    $fileListError.textContent = message;
  }

  function renderUploadFileList({ loading = false } = {}) {
    if (!$fileListBody || !activeFileGroup) return;
    const files = filesInActiveGroup();
    const locked = !!uploadSessionProgress?.complete;
    $fileListTitle.textContent = activeFileGroup.name;
    $fileListIcon.textContent = activeFileGroup.icon || (activeFileGroup.unknown ? "⚠️" : "📄");
    $fileListSummary.textContent = loading
      ? "Đang tải danh sách…"
      : locked
        ? `${files.length} tệp đã nhận · Hồ sơ đang được xử lý`
        : `${files.length} tệp đã nhận`;
    $fileListBody.replaceChildren();
    if (loading) {
      const state = document.createElement("div");
      state.className = "file-list-loading";
      state.textContent = "Đang tải danh sách tệp…";
      $fileListBody.appendChild(state);
      return;
    }
    if (!files.length) {
      const state = document.createElement("div");
      state.className = "file-list-empty";
      state.textContent = "Chưa có tệp nào trong mục này.";
      $fileListBody.appendChild(state);
      return;
    }
    files.forEach((file) => {
      const row = document.createElement("div");
      row.className = `file-list-row${deletingFileIds.has(file.fid) ? " deleting" : ""}`;

      const icon = document.createElement("span");
      icon.className = "file-kind";
      icon.setAttribute("aria-hidden", "true");
      icon.textContent = uploadFileIcon(file.name);

      const name = document.createElement("span");
      name.className = "file-list-name";
      name.textContent = tenHienThi(file) || "Tệp không có tên";
      name.title = `Xem trước ${tenHienThi(file) || "tệp không có tên"}`;
      name.classList.add("co-xem");
      name.setAttribute("role", "button");
      name.tabIndex = 0;
      const nhom = activeFileGroup;
      const chiSo = files.indexOf(file);
      const moXem = () => void moPreviewNhom(nhom, chiSo);
      row.addEventListener("mouseenter", () => batDauRePreview(nhom, chiSo));
      row.addEventListener("mouseleave", ketThucRePreview);
      name.addEventListener("click", moXem);
      name.addEventListener("keydown", (e) => {
        if (e.key !== "Enter" && e.key !== " ") return;
        e.preventDefault();
        moXem();
      });

      row.append(icon, name);
      if (locked) {
        const lock = document.createElement("span");
        lock.className = "file-list-lock";
        lock.textContent = "Đã chốt";
        row.appendChild(lock);
      } else {
        const goc = scanDongBo?.timTheoFid(file.fid);
        // Tệp máy quét: chỉ sửa được khi agent khai caps "rename" (agent bản cũ trả 404 cho route đó).
        if (!goc || scanAgentCaps.includes("rename")) {
          const sua = document.createElement("button");
          sua.className = "file-list-rename";
          sua.type = "button";
          sua.textContent = "✎";
          sua.title = goc ? "Sửa tên tệp (đổi luôn tên trên đĩa trong thư mục quét)" : "Sửa tên tệp";
          sua.setAttribute("aria-label", `Sửa tên tệp ${tenHienThi(file) || ""}`);
          sua.addEventListener("click", () => batDauSuaTen(file, name));
          row.appendChild(sua);
        }
        const remove = document.createElement("button");
        remove.className = "file-list-delete";
        remove.type = "button";
        remove.textContent = "✕";
        remove.title = `Xóa ${file.name || "tệp"}`;
        remove.setAttribute("aria-label", `Xóa tệp ${file.name || "không có tên"}`);
        remove.disabled = deletingFileIds.has(file.fid);
        remove.addEventListener("click", () => void deleteUploadSessionFile(file, { thuCong: true }));
        row.appendChild(remove);
      }
      $fileListBody.appendChild(row);
    });
  }

  function closeUploadFileList({ restoreFocus = true } = {}) {
    if (!$fileListScrim || $fileListScrim.hidden) return;
    $fileListScrim.hidden = true;
    activeFileGroup = null;
    setFileListError();
    if (restoreFocus && fileListReturnFocus?.isConnected) fileListReturnFocus.focus();
    fileListReturnFocus = null;
  }

  async function loadUploadSessionFiles({ showLoading = false } = {}) {
    const sid = uploadSid;
    if (!sid) return null;
    const seq = ++fileListLoadSeq;
    if (showLoading && activeFileGroup) renderUploadFileList({ loading: true });
    const res = await uploadSessionFetch(`${BASE_URL}/api/v1/upload-sessions/${encodeURIComponent(sid)}`);
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(data?.detail || `Không đọc được danh sách tệp (HTTP ${res.status}).`);
    if (sid !== uploadSid || seq !== fileListLoadSeq) return null;
    uploadSessionFiles = Array.isArray(data?.files) ? data.files : [];
    uploadSessionProgress = data?.progress || uploadSessionProgress;
    if (data?.progress) renderDocProgress(data.progress, { preserveScroll: true });
    if (activeFileGroup) renderUploadFileList();
    return data;
  }

  async function openUploadFileList(group, trigger) {
    if (!$fileListScrim || !uploadSid) return;
    activeFileGroup = group;
    fileListReturnFocus = trigger || document.activeElement;
    setFileListError();
    $fileListScrim.hidden = false;
    renderUploadFileList({ loading: true });
    $fileListDialog?.focus();
    try {
      await loadUploadSessionFiles();
    } catch (error) {
      if (activeFileGroup) {
        renderUploadFileList();
        setFileListError(error?.message || "Không tải được danh sách tệp.");
      }
    }
  }

  async function deleteUploadSessionFile(file, { thuCong = false } = {}) {
    const sid = uploadSid;
    if (!sid || !file?.fid || uploadSessionProgress?.complete || deletingFileIds.has(file.fid)) return;
    deletingFileIds.add(file.fid);
    setFileListError();
    renderUploadFileList();
    try {
      const res = await uploadSessionFetch(`${BASE_URL}/api/v1/upload-sessions/${encodeURIComponent(sid)}/files/${encodeURIComponent(file.fid)}`,
        { method: "DELETE" });
      const data = await res.json().catch(() => null);
      if (!res.ok) throw new Error(data?.detail || `Không xóa được tệp (HTTP ${res.status}).`);
      if (sid !== uploadSid) return;
      uploadSessionFiles = uploadSessionFiles.filter((item) => item.fid !== file.fid);
      if (thuCong) {
        // Gỡ TAY tệp từ máy quét → nhớ nội dung, lô gom / đối soát sau không tự đưa lại.
        const goc = scanDongBo?.timTheoFid(file.fid);
        if (goc?.hash) ghiNhanDaGo(goc.hash, goc.rel);
      }
      scanDongBo?.quenFid(file.fid);
      void luuSoSachScan();
      previewDuLieu.delete(file.fid);
      renderUploadFileList();
      await loadUploadSessionFiles();
    } catch (error) {
      if (sid === uploadSid && activeFileGroup) {
        setFileListError(error?.message || "Không xóa được tệp. Công dân thử lại giúp tôi ạ.");
      }
    } finally {
      deletingFileIds.delete(file.fid);
      if (sid === uploadSid && activeFileGroup) renderUploadFileList();
    }
  }

  function resetUploadFileListState() {
    fileListLoadSeq += 1;
    closeUploadFileList({ restoreFocus: false });
    uploadSessionFiles = [];
    uploadSessionProgress = null;
    deletingFileIds.clear();
    scanDongBo?.datLai();
    previewDuLieu.clear();
    dongPreviewTuSidebar(); // không để giấy của công dân trước treo trên màn hình
    tenSuaTheoFid = new Map();
    scanDoiSoatSid = "";
  }

  function setUploadSession(sid) {
    if (uploadSid !== sid) resetUploadFileListState();
    uploadSid = sid;
    // Sổ rel→fid + tên đã sửa của phiên này sống qua lần dựng lại iframe. Nạp xong MỚI đối soát,
    // để lượt đối soát nhìn đúng những tệp đã có.
    void napTenSua(sid);
    void napSoSachScan(sid).then(() => doiSoatTepQuet());
    // Khi sidebar được dựng lại giữa phiên, WS không phát lại tiến trình cũ. Đọc snapshot
    // ngay để checklist và nút xem file vẫn khôi phục đủ, không chờ công dân tải thêm tệp.
    return loadUploadSessionFiles().catch((error) => {
      console.warn("[TLND] Không khôi phục được danh sách tệp upload session", error?.message || error);
      return null;
    });
  }

  $fileListClose?.addEventListener("click", () => closeUploadFileList());
  $fileListScrim?.addEventListener("click", (event) => {
    if (event.target === $fileListScrim) closeUploadFileList();
  });
  document.addEventListener("keydown", (event) => {
    if ($fileListScrim?.hidden) return;
    if (event.key === "Escape") {
      closeUploadFileList();
      return;
    }
    if (event.key !== "Tab") return;
    const focusable = [...$fileListDialog.querySelectorAll("button:not(:disabled)")];
    if (!focusable.length) {
      event.preventDefault();
      $fileListDialog.focus();
      return;
    }
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });

  function placeDocsDoneAfterProgress() {
    const progress = document.getElementById("doc-progress-card");
    if (!progress || !$docsDoneChip) return;

    let holder = document.getElementById("docs-done-actions");
    if (!holder) {
      holder = document.createElement("div");
      holder.id = "docs-done-actions";
      holder.className = "chips docs-done-actions";
    }
    const oldWrap = $docsDoneChip.parentElement;
    // Progress WS có thể tới trước hoặc sau reply chứa chips. Khi nút còn nằm trong
    // nhóm gốc, neo checklist ngay sau nhóm nút phụ để thứ tự luôn là: phụ → giấy tờ → chốt.
    if (oldWrap && oldWrap !== holder && oldWrap.classList.contains("chips")) {
      oldWrap.insertAdjacentElement("afterend", progress);
    }
    // replaceChildren bảo đảm chỉ còn một CTA mới nhất khi QR/Scan render reply lại.
    if (holder.firstElementChild !== $docsDoneChip) holder.replaceChildren($docsDoneChip);
    progress.insertAdjacentElement("afterend", holder);
    if (oldWrap && oldWrap !== holder && oldWrap.classList.contains("chips") && !oldWrap.children.length) {
      oldWrap.remove();
    }
  }

  // Nhánh SCAN: chọn tệp từ máy tính → upload thẳng vào phiên (cùng endpoint với mobile).
  const $fileInput = document.getElementById("file-input");
  // Tải MỘT đợt tệp lên upload session — DÙNG CHUNG cho: chọn tệp tay (#file-input) và máy quét
  // tự động (scan-bridge, source="scan"). Chỉ chặng truyền/lưu; phân loại OCR/LLM chạy ở chặng
  // xử lý sau khi bấm "Đã đưa đủ".
  async function uploadFilesToSession(files, { source = "picker" } = {}) {
    files = [...(files || [])];
    if (!files.length || !uploadSid) return null;
    markActivity();
    const totalBytes = files.reduce((sum, file) => sum + Number(file.size || 0), 0);
    const uploadStartedAt = performance.now();
    setStatus(`⏳ Đang tải ${files.length} tệp lên hệ thống…`);
    uploadsInFlight += 1;
    try {
      // Nén (lib/nenTep.js) TUẦN TỰ, tên/loại theo bản nén (bản gửi cũng là bản đính lên cổng).
      if (typeof NenTep !== "undefined") {
        const nen = [];
        for (const f of files) {
          const out = await NenTep.forUpload(f);
          nen.push(out === f ? f : new File([out], NenTep.tenTep(f.name, out), {
            type: out.type || f.type, lastModified: f.lastModified,
          }));
        }
        files = nen;
      }
      const fd = new FormData();
      files.forEach((f) => fd.append("files", f, f.name));
      // Máy chủ OCR + phân loại ngay trong lượt tải: bản vẽ / hồ sơ dày chục trang qua mạng quầy chậm vượt 100 giây.
      const res = await uploadSessionFetch(`${BASE_URL}/api/v1/upload-sessions/${uploadSid}/files`,
        { method: "POST", body: fd, timeoutMs: UPLOAD_TIMEOUT_MS });
      const data = await res.json().catch(() => null);
      if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`);
      console.log("[TLND] upload session files", {
        source,
        fileCount: files.length,
        totalBytes,
        elapsedMs: Math.round(performance.now() - uploadStartedAt),
        accepted: (data?.accepted || []).map((item) => item.doc_key || null),
      });
      setStatus("");
      // Bytes vừa upload VẪN ĐANG trong tay → giữ lại, lúc đính khỏi tải ngược từ máy chủ.
      // CHỜ xong ở đây (không bắn-rồi-quên): giữ Blob là thao tác tức thời, mà nếu để chạy
      // nền thì cán bộ bấm "Đã đưa đủ" ngay là cache chưa kịp ghi → vẫn phải tải.
      await cacheUploadedBlobs(uploadSid, files, data?.accepted);
      if (data?.progress) renderDocProgress(data.progress, { preserveScroll: !$fileListScrim?.hidden });
      if (data?.progress && source === "picker") announceFilesReceived(data.progress);
      if (!$fileListScrim?.hidden) void loadUploadSessionFiles();
      const unknown = (data?.accepted || []).filter((a) => !a.doc_key).length;
      if (unknown) addBotMd(`⚠️ **${unknown} tệp** tôi chưa nhận ra loại — công dân scan lại rõ hơn hoặc cứ bấm "Đã đưa đủ" để tôi xử lý phần nhận được ạ.`);
      // Scan tại quầy (BE bật auto_run): đợt tệp đã tải + PHÂN LOẠI xong ngay trong request
      // này → tự chốt như bấm "Đã đưa đủ" (submitDocsComplete kèm page context để BE chọn
      // đúng bước: điền chủ hồ sơ / điền tờ khai / đính kèm). Guard theo state nên đợt tệp
      // sau đó (pipeline đang chạy, state đã rời collecting_docs) không bắn trùng.
      // MÁY QUÉT (source="scan") tệp về LẺ TẺ → KHÔNG tự chốt, để công dân bấm "Đã đưa đủ".
      const sessionFiles = Number(data?.progress?.files_count) || 0;
      if (source !== "scan" && source !== "reuse" && uploadSid && uploadSid === uploadAutoRunSid
          && lastState === "collecting_docs" && sessionFiles > 0) {
        setStatus("⏳ Đã nhận đợt tệp — tôi xử lý luôn ạ…");
        // __action:docs_done = đúng lệnh của nút "Đã đưa đủ" (BE chốt phiên rồi chạy pipeline).
        void submitDocsComplete("__action:docs_done", "system");
      }
      return data;
    } catch (err) {
      console.warn("[TLND] tải tệp lên lỗi:", err);
      setStatus(`⚠️ Chưa tải được tệp: ${viError(err)}`, true);
      setTimeout(() => setStatus(""), 5000);
      return null;
    } finally {
      uploadsInFlight = Math.max(0, uploadsInFlight - 1);
    }
  }
  $fileInput?.addEventListener("change", async (e) => {
    const files = [...(e.target.files || [])];
    e.target.value = "";
    await uploadFilesToSession(files, { source: "picker" });
  });

  // ── Máy quét tại quầy (scan-bridge agent) ──
  // Agent Go chạy nền trên máy cán bộ, theo dõi thư mục máy quét, bắn SSE khi có tệp mới. Ta nối
  // agent → tải tệp về → đổ vào CÙNG upload session (như chọn tệp tay) mà không cần bấm chọn.
  const $scanStatus = document.getElementById("scan-agent-status");
  let scanConn = null;               // { stop() } — 1 kết nối/sidebar
  let scanAgentConnected = false;    // đã handshake SSE + đã chọn thư mục
  let scanPickerTimer = null;        // hẹn bật hộp chọn tệp NẾU không có agent
  let scanWatermarkMs = 0;           // mốc chặn: chỉ nhận tệp MỚI HƠN (không kéo giấy người trước)
  let scanNewestMs = 0;              // mtime mới nhất phiên này đã nhận
  const scanUploadingRel = new Set(); // chặn tải trùng cùng rel đang bay
  let scanGuideShown = false;        // thẻ hướng dẫn đặt giấy (ảnh + lời) đã dựng chưa
  let scanReceivedCount = 0;         // số tệp máy quét đã nhận phiên này (để báo "đã nhận N tệp")
  void napWatermarkScan();
  void napDaGoScan();

  // ── Trạng thái panel (lib/trangThai.js — dùng chung với autofill) ──
  // "Đang làm việc" = request đang chạy + thao tác trên panel/trang gốc + con trỏ trong ô nhập + cờ bận
  // nghiệp vụ. Background không hỏi thẳng được iframe/khung bên, nên panel tự ghi nhịp theo TAB vào
  // storage — kiemBanMoi đọc để không nạp lại giữa lúc đang tải tệp quét lên.
  if (window.HccTrangThai && TAB_ID) {
    window.HccTrangThai.batDau({
      layCoBanNgoai: () => busy || scanUploadingRel.size > 0 || deletingFileIds.size > 0,
    });
    const khoTrangThai = chrome.storage?.session || chrome.storage?.local;
    const khoaTrangThai = `tlnd_trang_thai_panel:${TAB_ID}`;
    const ghiNhip = () => {
      try {
        khoTrangThai?.set({ [khoaTrangThai]: { tt: window.HccTrangThai.hienTai(), luc: Date.now() } },
          () => void chrome.runtime.lastError);
      } catch (_) { /* context mất — background coi nhịp cũ là hết hạn */ }
    };
    window.HccTrangThai.theoDoi(ghiNhip);
    setInterval(ghiNhip, 3000);
    ghiNhip();
  }

  // ── Nút "Cập nhật" chủ động ──
  // background (kiemBanMoi) ghi "bản mới đang chờ" vào storage mỗi nhịp kiểm; ở đây chỉ vẽ nút và hỏi xác
  // nhận. Cập nhật = nạp lại extension, mà content script bản mới chỉ được tiêm khi trang tải lại →
  // background tải lại đúng tab này sau khi nạp. Vì thế PHẢI hỏi: nội dung chưa lưu trên trang có thể mất.
  // Mặc định vẫn là tự nạp lại khi máy rảnh 60 giây — nút chỉ dành cho lúc cán bộ đang làm liên tục.
  const KHOA_BAN_CHO = "hcc_ban_moi_cho";
  const $capNhatBtn = document.getElementById("cap-nhat-btn");
  const $capNhatXn = document.getElementById("cap-nhat-xac-nhan");
  const $capNhatTieuDe = document.getElementById("cap-nhat-tieu-de");
  const $capNhatCanhBao = document.getElementById("cap-nhat-canh-bao");
  const $capNhatNgay = document.getElementById("cap-nhat-ngay");
  let banMoiCho = "";

  function veNutCapNhat() {
    let dangChay = "";
    try { dangChay = chrome.runtime.getManifest().version; } catch (_) { return; } // context đã mất
    chrome.storage.local.get(KHOA_BAN_CHO, (res) => {
      if (chrome.runtime.lastError) return;
      const v = res?.[KHOA_BAN_CHO]?.version;
      banMoiCho = typeof v === "string" && v && v !== dangChay ? v : "";
      if ($capNhatBtn) {
        $capNhatBtn.hidden = !banMoiCho;
        $capNhatBtn.title = banMoiCho ? `Đã có bản ${banMoiCho} (đang dùng ${dangChay}) — bấm để cập nhật ngay` : "";
      }
      if (!banMoiCho && $capNhatXn) $capNhatXn.hidden = true;
    });
  }

  function dangXuLyDo() {
    return busy || scanUploadingRel.size > 0 || deletingFileIds.size > 0
      || (window.HccTrangThai?.soRequestDangChay?.() || 0) > 0;
  }

  $capNhatBtn?.addEventListener("click", () => {
    if (!banMoiCho || !$capNhatXn) return;
    markActivity();
    $capNhatTieuDe.textContent = `Cập nhật Trợ lý lên bản ${banMoiCho}?`;
    $capNhatCanhBao.hidden = !dangXuLyDo();
    $capNhatNgay.disabled = false;
    $capNhatNgay.textContent = "Cập nhật ngay";
    $capNhatXn.hidden = false;
  });
  document.getElementById("cap-nhat-de-sau")?.addEventListener("click", () => {
    if ($capNhatXn) $capNhatXn.hidden = true;
  });
  $capNhatNgay?.addEventListener("click", () => {
    $capNhatNgay.disabled = true;
    $capNhatNgay.textContent = "Đang cập nhật…";
    const loi = (chu) => {
      $capNhatXn.hidden = true;
      setStatus(chu, true);
      setTimeout(() => setStatus(""), 5000);
      veNutCapNhat();
    };
    try {
      chrome.runtime.sendMessage({ action: "hccCapNhatNgay", tabId: Number(TAB_ID) || 0 }, (res) => {
        if (chrome.runtime.lastError) { loi("⚠️ Không gửi được lệnh cập nhật — thử lại sau."); return; }
        if (res?.ok) return; // extension sắp nạp lại: panel bị gỡ rồi trang tự tải lại
        if (res?.lyDo === "da-moi-nhat") {
          $capNhatXn.hidden = true;
          showToast("Trợ lý đã ở bản mới nhất.");
          veNutCapNhat();
          return;
        }
        loi("⚠️ Chưa kết nối được agent — thử lại sau.");
      });
    } catch (_) {
      loi("⚠️ Không gửi được lệnh cập nhật — thử lại sau.");
    }
  });
  chrome.storage.onChanged.addListener((thayDoi, vung) => {
    if (vung === "local" && KHOA_BAN_CHO in thayDoi) veNutCapNhat();
  });
  veNutCapNhat();

  // Thẻ hướng dẫn đặt giấy lên máy quét (ảnh + lời) — dựng MỘT lần khi máy quét sẵn sàng, đúng
  // như mockup panelScan. Ảnh là asset của chính extension (assets/scan-guide.jpg).
  // Dự phòng khi gặp server cũ chưa cấp scanGuide — CHỈ tiếng Việt, cùng lý do với
  // SCAN_FEEDBACK_FALLBACK: bản Mông chỉ có một nguồn là script_mong.py.
  const SCAN_GUIDE_FALLBACK = {
    heading: "🖨️ Đặt giấy tờ lên máy quét ở quầy",
    body: "Công dân đặt giấy lên máy scan **theo hướng dẫn trong hình** rồi ấn nút **Scan** ạ.",
    alt: "Hướng dẫn scan: đặt giấy úp mặt cần scan xuống rồi ấn nút Scan",
    zoom: "🔍 Bấm để xem hình to",
    note: "Chỉ đặt **từng tờ một** — máy tự kéo giấy vào. Xong hết thì bấm **\"Đã đưa đủ\"** giúp tôi.",
  };

  // Escape TRƯỚC rồi mới đổi **…** thành <b> — chữ do BE cấp không chèn được thẻ vào panel.
  function inlineBold(s) {
    return window.escapeHtml(String(s || "")).replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  }

  function renderScanGuideCard() {
    if (scanGuideShown) return;
    scanGuideShown = true;
    const pack = voiceCfg?.scanGuide || {};
    const viG = pack.vi || SCAN_GUIDE_FALLBACK;
    // Chỉ chú thích Mông khi ĐANG bật tiếng Mông VÀ BE có gửi bản đó xuống.
    const hmG = (voiceLang === "hmong" && _hmongAllowed()) ? pack.hmong : null;
    // Chú thích Mông đi NGAY DƯỚI dòng Việt tương ứng — thẻ này là các dòng rời, không
    // gộp được thành một khối cuối như câu chat.
    const hm = (key) => (hmG?.[key] ? `<div class="scan-guide-hm">${inlineBold(hmG[key])}</div>` : "");
    const el = document.createElement("div");
    el.className = "scan-guide";
    const img = chrome.runtime.getURL("assets/scan-guide.jpg");
    // alt của ảnh dùng bản Mông khi có: trình đọc màn hình đang ở tiếng Mông.
    const alt = window.escapeHtml(hmG?.alt || viG.alt || "");
    el.innerHTML = `
      <div class="scan-guide-h">${inlineBold(viG.heading)}</div>${hm("heading")}
      <div class="scan-guide-p">${inlineBold(viG.body)}</div>${hm("body")}
      <div class="scan-guide-pic" data-zoom="1" title="${window.escapeHtml(viG.zoom || "")}">
        <img class="scan-guide-img" src="${img}" alt="${alt}">
        <span class="scan-guide-zoom">${inlineBold(hmG?.zoom || viG.zoom)}</span>
      </div>
      <div class="scan-guide-note">${inlineBold(viG.note)}</div>${hm("note")}`;
    el.querySelector("[data-zoom]")?.addEventListener("click", () => openImageZoom(img, alt));
    addNode(el);
  }

  // Toast thoáng qua (tự biến mất) — mount 1 container vào body của sidebar.
  let $toastWrap = null;
  function showToast(text, { ms = 2600 } = {}) {
    if (!$toastWrap) {
      $toastWrap = document.createElement("div");
      $toastWrap.className = "tlnd-toasts";
      $toastWrap.setAttribute("aria-live", "polite");
      document.body.appendChild($toastWrap);
    }
    const t = document.createElement("div");
    t.className = "tlnd-toast";
    t.textContent = text;
    $toastWrap.appendChild(t);
    requestAnimationFrame(() => t.classList.add("show"));
    setTimeout(() => { t.classList.remove("show"); setTimeout(() => t.remove(), 250); }, ms);
  }

  // Thông báo mỗi lần máy quét trả tệp: TEXT (chèn NGAY TRÊN danh sách giấy tờ, luôn thấy gần
  // nút "Đã đưa đủ") + VOICE (đọc hướng dẫn). Một node duy nhất, cập nhật tại chỗ theo tổng số tệp.
  // BE chưa cấp scanFeedback (server cũ) thì vẫn phải có chữ. Bản dự phòng CHỈ tiếng Việt:
  // không nhúng bản Mông ở đây để lời thoại Mông chỉ có một nguồn duy nhất (script_mong.py).
  const SCAN_FEEDBACK_FALLBACK = {
    md: "🖨️ Tôi đã nhận **{count} tệp** giấy tờ từ máy quét.\n\n"
      + "- Còn giấy tờ cần scan thì công dân **đặt tiếp tờ nữa** vào máy — tôi tự nhận ạ.\n"
      + "- Đã đủ rồi thì bấm **\"Đã đưa đủ giấy tờ\"** ở dưới để tôi bắt đầu xử lý ạ.",
    tts: "Tôi đã nhận được một tệp giấy tờ. Nếu còn giấy tờ, công dân đặt tiếp vào máy scan,"
      + " tôi sẽ tự nhận. Xong hết thì bấm nút Đã đưa đủ giấy tờ ạ.",
    ttsMore: "Tôi đã nhận thêm một tệp, tổng cộng {count} tệp. Còn nữa thì công dân đặt tiếp"
      + " vào máy scan, đủ rồi bấm nút Đã đưa đủ giấy tờ để tôi thực hiện xử lý ạ.",
  };

  function renderScanFeedback() {
    const n = scanReceivedCount;
    const pack = voiceCfg?.scanFeedback || {};
    const viPack = pack.vi || SCAN_FEEDBACK_FALLBACK;
    // Chỉ dùng bản Mông khi ĐANG bật tiếng Mông VÀ BE thực sự gửi bản đó xuống. Thiếu bản
    // dịch thì nói tiếng Việt bằng giọng Việt — KHÔNG đọc chữ Việt bằng giọng Mông.
    const hmPack = (voiceLang === "hmong" && _hmongAllowed()) ? pack.hmong : null;
    const fill = (s) => String(s || "").replace(/\{count\}/g, String(n));
    let md = fill(viPack.md);
    // Khối Mông in nghiêng ở CUỐI, đúng bố cục câu chat do BE dựng.
    if (hmPack?.md) md += `\n\n*${fill(hmPack.md)}*`;
    let el = document.getElementById("scan-feedback-card");
    if (!el) {
      el = document.createElement("div");
      el.id = "scan-feedback-card";
      el.className = "scan-feedback";
      const anchor = document.getElementById("doc-progress-card"); // chèn NGAY TRÊN danh sách
      if (anchor?.parentNode) anchor.parentNode.insertBefore(el, anchor);
      else addNode(el);
    }
    el.innerHTML = window.renderMarkdown ? window.renderMarkdown(md) : md;
    $messages.scrollTop = $messages.scrollHeight;
    // Đọc thành tiếng (rảnh tay). Tệp đầu đọc đủ hướng dẫn; các tệp sau đọc gọn để đỡ rườm.
    const spoken = hmPack || viPack;
    const tts = fill(n <= 1 ? spoken.tts : (spoken.ttsMore || spoken.tts));
    if (voiceCfg?.tts && !ttsMuted && tts && !botWorking()) {
      try { stopReplyTts(); } catch (_) { /* ignore */ }
      window.__hccTTS?.speak?.(tts, hmPack ? "hmong" : "vi");
    }
  }

  // Tệp về từ ĐIỆN THOẠI (WS progress) hoặc CHỌN TỆP: CHỈ NÓI "em đã nhận N tệp mà công dân gửi lên nhé", không chèn
  // chữ vào chat (danh sách giấy tờ đã hiện số tệp). Chỉ nói khi số tệp TĂNG (WS bắn progress cả lúc
  // phân loại xong, không được đọc lặp). Máy quét đã có thẻ + lời riêng (renderScanFeedback).
  let filesAnnouncedSid = "";
  let filesAnnouncedCount = 0;
  let filesAnnounceTtsTimer = null;
  function announceFilesReceived(p) {
    if (!p || !uploadSid) return;
    if (filesAnnouncedSid !== uploadSid) { filesAnnouncedSid = uploadSid; filesAnnouncedCount = 0; }
    const n = Number(p.files_count ?? p.received) || 0;
    if (n <= filesAnnouncedCount) { filesAnnouncedCount = n; return; } // xoá bớt tệp → hạ mốc, không báo
    filesAnnouncedCount = n;
    if (document.getElementById("scan-feedback-card")) return;
    // Điện thoại gửi nhiều ảnh liền nhau → gom, chỉ đọc con số cuối.
    if (filesAnnounceTtsTimer) clearTimeout(filesAnnounceTtsTimer);
    filesAnnounceTtsTimer = setTimeout(() => {
      filesAnnounceTtsTimer = null;
      // Đã chốt giấy tờ, bot đang đọc/điền: câu "đã nhận N tệp" lúc này thừa và cắt mất câu bot đang nói.
      if (!voiceCfg?.tts || ttsMuted || botWorking()) return;
      try { stopReplyTts(); } catch (_) { /* ignore */ }
      // Chế độ Mông: đọc bản Mông BE gửi (voice/config localSpeech) bằng giọng Mông; BE cũ chưa có thì im.
      const lang = voiceLang === "hmong" && _hmongAllowed() ? "hmong" : "vi";
      const tpl = voiceCfg?.localSpeech?.[lang]?.filesReceived
        || (lang === "vi" ? "Tôi đã nhận {count} tệp mà công dân gửi lên nhé." : "");
      if (tpl) window.__hccTTS?.speak?.(String(tpl).replace("{count}", String(filesAnnouncedCount)), lang);
    }, 800);
  }

  // Lightbox phóng to ảnh — click nền hoặc Esc để đóng.
  function openImageZoom(src, alt) {
    const scrim = document.createElement("div");
    scrim.className = "img-zoom-scrim";
    scrim.innerHTML = `<img class="img-zoom-img" src="${src}" alt="${window.escapeHtml(alt || "")}">
      <button class="img-zoom-close" type="button" aria-label="Đóng">✕</button>`;
    const close = () => { scrim.remove(); document.removeEventListener("keydown", onKey); };
    const onKey = (e) => { if (e.key === "Escape") close(); };
    scrim.addEventListener("click", close);
    document.addEventListener("keydown", onKey);
    document.body.appendChild(scrim);
  }

  function setScanAgentStatus(state) {
    if (!$scanStatus) return;
    // da_ket_noi: KHÔNG hiện dòng "đang theo dõi" (thẻ hướng dẫn + thông báo mỗi tệp đã lo).
    // Chỉ hiện khi cần cán bộ thao tác: chưa chọn thư mục quét.
    const text = state === "chua_chon_thu_muc"
      ? "🖨️ Máy quét chưa chọn thư mục lưu ảnh — mở agent ở khay hệ thống chọn giúp tôi ạ."
      : "";
    $scanStatus.textContent = text;
    $scanStatus.hidden = !text;
  }
  const scanFileMtimeMs = (evt) => Number(evt?.mtimeMs) || Date.parse(evt?.at || "") || 0;
  const scanBaseName = (rel) => String(rel || "").split(/[\\/]/).pop() || "tep-quet";

  // MỘT chỗ duy nhất cho hai đường đưa tệp quét lên phiên: event file.added và lượt đối soát.
  // Chốt chặn đặt ở đây để đường thêm về sau không quên — cùng lý do với importOneScanFile bên
  // autofill. Trả true khi phiên thật sự có thêm/đổi tệp.
  async function onScanFile(evt, fetchBlob) {
    const rel = evt?.rel;
    if (!rel || !uploadSid || scanUploadingRel.has(rel) || scanDangDoiTen.has(rel)) return false;
    const mtime = scanFileMtimeMs(evt);
    // Watermark: bỏ tệp cũ hơn mốc (giấy của công dân TRƯỚC).
    if (scanWatermarkMs && mtime && mtime <= scanWatermarkMs) return false;
    scanUploadingRel.add(rel);
    const sid = uploadSid;
    const ve = scanDongBo?.batDauTai(rel); // chốt TRƯỚC await đầu tiên — xem scanDongBo.taiXong
    try {
      if (uploadSessionProgress?.complete) return false;   // phiên đã chốt → không nhận thêm
      const blob = await fetchBlob();
      if (!blob || !blob.size) return false;               // bỏ tệp 0 byte (máy đang ghi dở)
      const hash = await sha256Hex(blob);
      // Nội dung này đã bị GỠ TAY → không đưa lại (gỡ là một quyết định, không phải thao tác tạm).
      if (scanDaGo.has(hash)) {
        console.info("[TLND] scan: bỏ qua tệp đã bị gỡ tay", rel);
        return false;
      }
      // Cùng rel, cùng nội dung đã nằm trên phiên (agent bắn lại added khi mtime đổi mà nội dung y
      // nguyên, hoặc đối soát) → không tải lại.
      if (scanDongBo?.hashCua(rel) === hash) return false;
      const file = new File([blob], scanBaseName(rel), { type: blob.type || "application/octet-stream" });
      const data = await uploadFilesToSession([file], { source: "scan" });
      if (mtime > scanNewestMs) scanNewestMs = mtime;
      // BE trả `accepted` theo đúng thứ tự tệp gửi lên (router.upload_files) → gửi 1 tệp là accepted[0].
      const fid = data?.accepted?.[0]?.fid;
      let biGoNgay = false;
      let laCapNhat = false;
      if (scanDongBo && fid && sid === uploadSid) {
        for (const phaiXoa of scanDongBo.taiXong(ve, fid, hash)) {
          if (phaiXoa === fid) biGoNgay = true;      // tệp đã bị xoá khỏi đĩa trong lúc đang tải
          else laCapNhat = true;                     // máy quét ghi đè cùng tên → gỡ bản cũ
          await deleteUploadSessionFile({ fid: phaiXoa, name: scanBaseName(rel) });
        }
        void luuSoSachScan();
      }
      if (!data || biGoNgay) return false;
      if (laCapNhat) {
        showToast(`🖨️ Đã cập nhật bản mới: ${scanBaseName(rel)}`);
      } else {
        scanReceivedCount += 1;
        showToast(`🖨️ Đã nhận: ${scanBaseName(rel)}`);
        renderScanFeedback(); // text (trên danh sách) + voice hướng dẫn, cập nhật tổng số tệp
      }
      return true;
    } catch (err) {
      console.warn("[TLND] scan: không tải được tệp từ máy quét", rel, err?.message || err);
      return false;
    } finally {
      scanUploadingRel.delete(rel);
    }
  }
  async function onScanFileRemoved(evt) {
    const rel = evt?.rel;
    if (!rel) return;
    // Cặp event do CHÍNH mình đổi tên — tệp vẫn là tệp đó, sổ đã dời sang rel mới (ketThucSuaTen).
    if (scanDangDoiTen.has(rel)) return;
    if (!uploadSid || uploadSessionProgress?.complete) return;
    // Gỡ ĐÚNG tệp mình đã tải lên cho rel này. Không đoán theo tên như bản cũ: tệp trùng tên có thể là
    // giấy công dân tự tải từ điện thoại. rel không do mình tải lên → daXoa trả null → không gỡ.
    const fid = scanDongBo?.daXoa(rel);
    void luuSoSachScan();
    if (fid) await deleteUploadSessionFile({ fid, name: scanBaseName(rel) });
  }
  function connectScanAgent() {
    if (scanConn || !window.ScanAgent) return;
    scanConn = window.ScanAgent.connect({
      onStatus: (state) => {
        scanAgentConnected = state === "da_ket_noi";
        if (scanAgentConnected && scanPickerTimer) { clearTimeout(scanPickerTimer); scanPickerTimer = null; }
        setScanAgentStatus(state);
      },
      onFile: (evt, fetchBlob) => { void onScanFile(evt, fetchBlob); },
      onFileRemoved: (evt) => { void onScanFileRemoved(evt); },
      // Agent báo bản extension trên đĩa ≠ bản đang chạy → nhờ background kiểm NGAY. Background giữ
      // mọi luật "chỉ nạp lại khi rảnh" và gỡ panel trước khi nạp; thiếu đường này thì chờ nhịp 1 phút.
      onExtensionVersion: (v) => {
        try {
          if (v && v !== chrome.runtime.getManifest().version) {
            const p = chrome.runtime.sendMessage({ action: "hccKiemBanMoiNgay" }, () => void chrome.runtime.lastError);
            if (p && typeof p.catch === "function") p.catch(() => {}); // trình duyệt trả Promise dù có callback
          }
        } catch (_) { /* context mất — background tự lo theo nhịp */ }
      },
      onConnected: (helpers) => {
        scanAgentHelpers = helpers;
        // Agent bản cũ không khai caps → mảng rỗng → nút sửa tên tệp quét bị ẩn (khỏi bấm rồi ăn 404).
        const caps = Array.isArray(helpers?.caps) ? helpers.caps : [];
        const doiCaps = caps.join() !== scanAgentCaps.join();
        scanAgentCaps = caps;
        if (doiCaps && activeFileGroup) renderUploadFileList();
        void doiSoatTepQuet();
      },
    });
  }
  function disconnectScanAgent() {
    if (scanPickerTimer) { clearTimeout(scanPickerTimer); scanPickerTimer = null; }
    try { scanConn?.stop(); } catch (_) { /* ignore */ }
    scanConn = null;
    scanAgentConnected = false;
    scanUploadingRel.clear();
    scanAgentHelpers = null;
    scanAgentCaps = [];
    scanDoiSoatSid = "";
    scanGuideShown = false;
    scanReceivedCount = 0;
    setScanAgentStatus("");
  }
  // Nâng mốc khi bắt đầu phục vụ CÔNG DÂN MỚI (trò chuyện mới / thủ tục khác / logout) → không
  // tự kéo lại giấy tờ đã quét của người trước.
  function bumpScanWatermark() {
    if (scanNewestMs > scanWatermarkMs) scanWatermarkMs = scanNewestMs;
    scanNewestMs = 0;
    scanUploadingRel.clear();
    scanDongBo?.datLai();
    // Lưu mốc: iframe dựng lại sau điều hướng mà mất mốc là quay lại đúng lỗi "kéo giấy người trước".
    try { void chrome.storage.local.set({ [KHOA_WATERMARK_SCAN]: scanWatermarkMs }); } catch (_) { /* ignore */ }
  }

  function renderQrCard(a) {
    const el = document.createElement("div");
    el.className = "qr-card";
    el.innerHTML = `
      <img class="qr-img" alt="Mã QR tải giấy tờ" src="data:image/png;base64,${a.qr_png_base64}">
      <div class="qr-cap">Quét bằng camera điện thoại → mở trang tải ảnh<br>
        <span>Phiên ${window.escapeHtml(a.session_id)}</span></div>
      <div class="prog"><i style="width:0"></i></div>
      <div class="qr-stat">Đang chờ công dân quét mã…</div>`;
    addNode(el);
    $docProgress = el; // progress bar + status cập nhật qua WS
  }

  // Doc-row có tệp: nhấn CẢ DÒNG để xem trước (nút "Đã nhận N tệp ›" vẫn mở danh sách như cũ).
  function batXemTruocChoDong(row, group) {
    row.classList.add("co-xem");
    row.tabIndex = 0;
    row.setAttribute("role", "button");
    row.title = "Nhấn để xem trước các tệp đã nhận";
    row.addEventListener("click", (e) => {
      if (e.target.closest("button")) return;
      void moPreviewNhom(group, 0);
    });
    row.addEventListener("keydown", (e) => {
      if (e.target !== row || (e.key !== "Enter" && e.key !== " ")) return;
      e.preventDefault();
      void moPreviewNhom(group, 0);
    });
  }

  function renderDocProgress(p, { preserveScroll = false } = {}) {
    const preservedScrollTop = preserveScroll ? $messages.scrollTop : null;
    uploadSessionProgress = p || uploadSessionProgress;
    // Nhận được tệp ĐẦU TIÊN (kể cả tệp chưa nhận ra loại / slot tuỳ chọn) → mở khoá nút
    // "Đã đưa đủ giấy tờ, xử lý đi". BE dặn cứ bấm nút này để xử lý cả phần chưa nhận ra
    // loại, nên chỉ cần có bất kỳ tệp nào là cho chốt — không đợi đủ giấy bắt buộc.
    const received = (p.docs || []).reduce((n, d) => n + (d.received || 0), 0) + (p.unknown || 0);
    const gotAny = received > 0;
    docsReceived = gotAny;
    if (received !== docsCount) { docsCount = received; docsChangedAt = Date.now(); }
    if ($docsDoneChip) {
      $docsDoneChip.disabled = !gotAny;
      if (gotAny) $docsDoneChip.removeAttribute("title");
      else $docsDoneChip.title = "Công dân tải giấy tờ lên trước, tôi mới xử lý được ạ";
    }
    // Card danh sách giấy tờ (thay/đặt dưới card QR) — kiểu .doc-row prototype.
    let wrap = document.getElementById("doc-progress-card");
    // Đã qua bước nhận giấy mà chưa có card = sidebar vừa dựng lại sau khi trang reload (hộ kinh doanh reload sau mỗi
    // khối) và kênh tải tệp gửi lại tiến độ → không vẽ lại card giữa lúc điền / bổ sung thông tin.
    if (!wrap && DOCS_DONE_STATES.has(lastState)) return;
    if (!wrap) {
      wrap = document.createElement("div");
      wrap.id = "doc-progress-card";
      wrap.style.cssText = "align-self:stretch;display:flex;flex-direction:column;gap:7px;";
      addNode(wrap);
    }
    const rows = (p.docs || []).map((d) => {
      const repeatable = !!d.repeatable;
      const done = !repeatable && d.received >= d.sides;
      const count = Number(d.receivedCount ?? d.received) || 0;
      const row = document.createElement("div");
      row.className = `doc-row ${done ? "done-row" : ""}`;

      const icon = document.createElement("div");
      icon.className = "ic";
      icon.textContent = d.icon || "📄";
      const name = document.createElement("div");
      name.className = "nm";
      name.textContent = d.name || "Giấy tờ";
      if (voiceLang === "hmong" && d.nameHmong) { // chế độ tiếng Mông: dòng nghiêng dưới tên
        const hm = document.createElement("div");
        hm.className = "nm-hm";
        hm.textContent = d.nameHmong;
        name.appendChild(hm);
      }
      row.append(icon, name);

      if (count > 0) {
        batXemTruocChoDong(row, {
          docKey: d.key, name: d.name || "Giấy tờ đã nhận", icon: d.icon || "📄", unknown: false,
        });
        const view = document.createElement("button");
        view.type = "button";
        view.className = "doc-files-btn";
        view.textContent = voiceLang === "hmong"
          ? `Đã nhận ${count} tệp · Txais tau ${count} daim ›`
          : `Đã nhận ${count} tệp ›`;
        view.setAttribute("aria-label", `Xem ${count} tệp ${d.name || "giấy tờ"}`);
        view.addEventListener("click", () => void openUploadFileList({
          docKey: d.key, name: d.name || "Giấy tờ đã nhận", icon: d.icon || "📄", unknown: false,
        }, view));
        row.appendChild(view);
      } else {
        const status = document.createElement("span");
        status.className = "st";
        status.textContent = repeatable
          ? (voiceLang === "hmong" ? "Đã nhận 0 tệp · Tsis tau txais" : "Đã nhận 0 tệp")
          : `${d.received}/${d.sides}${d.sides > 1 ? " mặt" : ""}`;
        row.appendChild(status);
      }
      return row;
    });
    if ((p.unknown || 0) > 0) {
      const row = document.createElement("div");
      row.className = "doc-row unknown-row";
      const icon = document.createElement("div");
      icon.className = "ic";
      icon.textContent = "⚠️";
      const name = document.createElement("div");
      name.className = "nm";
      name.textContent = voiceLang === "hmong"
        ? "Tệp chưa nhận ra loại · Tsis paub yam twg" : "Tệp chưa nhận ra loại";
      const view = document.createElement("button");
      view.type = "button";
      view.className = "doc-files-btn";
      view.textContent = `Đã nhận ${p.unknown} tệp ›`;
      view.setAttribute("aria-label", `Xem ${p.unknown} tệp chưa nhận ra loại`);
      view.addEventListener("click", () => void openUploadFileList({
        docKey: null, name: "Tệp chưa nhận ra loại", icon: "⚠️", unknown: true,
      }, view));
      row.append(icon, name, view);
      batXemTruocChoDong(row, {
        docKey: null, name: "Tệp chưa nhận ra loại", icon: "⚠️", unknown: true,
      });
      rows.push(row);
    }
    wrap.replaceChildren(...rows);
    if (!$fileListScrim?.hidden) renderUploadFileList();
    placeDocsDoneAfterProgress();
    if ($docProgress) {
      const bar = $docProgress.querySelector(".prog i");
      const stat = $docProgress.querySelector(".qr-stat");
      if (bar && p.total) bar.style.width = `${(p.received / p.total) * 100}%`;
      // Chỉ hiện số đã nhận (không "/tổng" — tổng gồm slot tuỳ chọn dễ gây hiểu lầm còn thiếu).
      // TỔNG tệp (cả tuỳ chọn/chưa nhận ra loại), không chỉ giấy bắt buộc.
      const gotFiles = p.files_count ?? p.received ?? 0;
      if (stat) stat.textContent = p.complete
        ? `✅ Đã nhận ${gotFiles} tệp`
        : `Đã nhận ${gotFiles} tệp`;
    }
    $messages.scrollTop = preservedScrollTop ?? $messages.scrollHeight;
  }

  function stopUploadSubscription() {
    uploadWsGeneration += 1;
    if (uploadWsReconnectTimer) {
      clearTimeout(uploadWsReconnectTimer);
      uploadWsReconnectTimer = null;
    }
    if (uploadWs) {
      // Chủ động đóng khi đổi/xóa phiên: gỡ onclose trước để socket cũ không tự nối lại.
      uploadWs.onclose = null;
      uploadWs.onerror = null;
      try { uploadWs.close(); } catch (_) { /* đã đóng */ }
      uploadWs = null;
    }
  }

  function subscribeUploadSession(sid) {
    // Phiên upload mới: chưa nhận tệp nào → khoá lại nút "đủ giấy tờ" (renderChips vừa render
    // nó ở lượt này nên $docsDoneChip trỏ đúng nút hiện tại; khoá kể cả khi phiên trước đã mở).
    docsReceived = false;
    if ($docsDoneChip) {
      $docsDoneChip.disabled = true;
      $docsDoneChip.title = "Công dân tải giấy tờ lên trước, tôi mới xử lý được ạ";
    }
    stopUploadSubscription();
    const generation = uploadWsGeneration;
    const wsUrl = `${window.tlndWsBase(BASE_URL)}/ws/upload-sessions/${sid}`;
    let mobileConnectedSent = false;
    let completeSent = false;
    let reconnectAttempt = 0;
    let reconnectStatusShown = false;
    let everOpened = false;

    async function resyncAfterReconnect() {
      if (generation !== uploadWsGeneration || sid !== uploadSid) return;
      let data = null;
      try { data = await loadUploadSessionFiles(); } catch (e) {
        console.warn("[TLND] Đọc lại tiến độ phiên sau khi nối lại lỗi:", e?.message || e);
        return;
      }
      if (!data?.progress) return;
      void prefetchSessionFiles(uploadSid);
      const p = data.progress;
      const got = (p.docs || []).reduce((n, x) => n + (x.received || 0), 0) + (p.unknown || 0);
      // Điện thoại bấm "Dừng & gửi tất cả" đúng lúc WS đứt → lỡ sự kiện `complete` → hội thoại treo
      // ở bước nhận giấy. Chỉ bù khi hội thoại VẪN đang chờ giấy tờ.
      if (p.complete && got > 0 && !completeSent
          && ["qr_waiting", "collecting_docs"].includes(lastState)) {
        completeSent = true;
        void submitDocsComplete("__event:docs_complete", "system");
      }
    }

    function scheduleReconnect() {
      if (generation !== uploadWsGeneration || sid !== uploadSid || !api.conversationId) return;
      const delay = Math.min(1000 * (2 ** reconnectAttempt), 10000);
      reconnectAttempt += 1;
      if (uploadWsReconnectTimer) clearTimeout(uploadWsReconnectTimer);
      uploadWsReconnectTimer = setTimeout(connect, delay);
      console.warn(`[TLND] WS phiên ${sid} bị ngắt, thử nối lại sau ${delay}ms`);
    }

    function connect() {
      if (generation !== uploadWsGeneration || sid !== uploadSid) return;
      uploadWsReconnectTimer = null;
      let ws;
      try {
        ws = new WebSocket(wsUrl);
      } catch (_) {
        scheduleReconnect();
        return;
      }
      uploadWs = ws;
      ws.onopen = () => {
        if (reconnectStatusShown) setStatus("");
        reconnectStatusShown = false;
        reconnectAttempt = 0;
        // Sự kiện phát lúc WS đang đứt KHÔNG được gửi lại → nối lại là đọc lại tiến độ phiên, nếu
        // không danh sách giấy tờ đứng yên và nút "Đã đưa đủ giấy tờ" vẫn khoá dù máy chủ đã có tệp.
        if (everOpened) {
          void resyncAfterReconnect();
          // Nối lại giữa lúc xử lý (thường do BE khởi động lại): sự kiện "xong" phát lúc đứt bị lỡ, tác vụ nền có
          // thể đã chết theo BE → nhờ BE bù sự kiện / chạy lại tác vụ.
          if (["filling", "owner_filling", "attaching"].includes(lastState)) ask("__event:pipeline_resync", "system");
        }
        everOpened = true;
      };
      ws.onmessage = (ev) => {
        let d;
        try { d = JSON.parse(ev.data); } catch (_) { return; }
        // Ảnh từ điện thoại và tiến trình OCR/điền là hoạt động của phiên, không được timeout giữa chừng.
        if (["session_opened", "progress", "complete", "owner_fields_ready", "fields_ready", "attach_ready", "business_ready"].includes(d.type)) {
          markActivity();
        }
        if (d.type === "session_opened" && !mobileConnectedSent) {
          mobileConnectedSent = true;
          ask("__event:mobile_connected", "system");
        } else if (d.type === "progress") {
          renderDocProgress(d, { preserveScroll: !$fileListScrim?.hidden });
          if (scanUploadingRel.size === 0) announceFilesReceived(d); // tệp máy quét đã có thẻ riêng
          if (!$fileListScrim?.hidden) void loadUploadSessionFiles();
          // Kéo ngầm NGAY khi tệp về, trong lúc công dân còn đang chụp tệp sau → tới bước đính
          // thì phần lớn đã nằm sẵn trên máy, không phải ngồi chờ tải.
          void prefetchSessionFiles(uploadSid);
        } else if (d.type === "complete" && !completeSent) {
          // Lưới chắn đua /complete vs /files: nếu BE lỡ phát complete lúc phiên CHƯA có file
          // nào (upload còn đang bay), KHÔNG bắn docs_complete — tránh xử lý phiên rỗng "0 file,
          // thử lại lần 2 mới được". Chờ tới khi progress có file thật rồi complete lại.
          const got = (d.docs || []).reduce((n, x) => n + (x.received || 0), 0) + (d.unknown || 0);
          if (got <= 0) { renderDocProgress(d); return; }
          completeSent = true;
          renderDocProgress(d);
          void submitDocsComplete("__event:docs_complete", "system");
        } else if (d.type === "owner_fields_ready") {
          pipeDone();
          ask("__event:owner_fields_ready", "system");
        } else if (d.type === "fields_ready") {
          pipeDone(); // mốc thật: dữ liệu đã bóc xong
          ask("__event:fields_ready", "system");   // BE trả action fill_fields (docs/06)
        } else if (d.type === "attach_ready") {
          pipeDone();
          ask("__event:attach_ready", "system");   // BE trả action attach_plan
        } else if (d.type === "business_ready") {
          pipeDone();
          ask("__event:business_ready", "system"); // BE trả một action chạy 8 trang + đính kèm
        } else if (d.type === "pipeline_error") {
          pipeFail();
          ask("__event:pipeline_error", "system");
        }
      };
      ws.onerror = () => {
        reconnectStatusShown = true;
        setStatus("⚠️ Mất kết nối tiến trình giấy tờ, tôi đang tự nối lại…", true);
      };
      ws.onclose = () => {
        if (uploadWs === ws) uploadWs = null;
        scheduleReconnect();
      };
    }

    connect();
  }

  // ── Đính kèm tự động (Bước 6b — docs/06 §3.3) ──
  // Lấy file từ PHIÊN upload (đúng THỨ TỰ như pipeline đã thấy — fileIndex khớp),
  // chuyển thành dataUrl rồi giao engine attach-core thao tác DOM.
  // ===== Kho bytes tại chỗ =====
  // Đính kèm từng phải TẢI LẠI toàn bộ giấy tờ từ máy chủ, trong khi:
  //   - Scan/chọn tệp: bytes VỐN nằm trong sidebar trước khi upload → tải lại là phí 100%.
  //   - QR: tệp về từ lúc công dân còn đang chụp → kéo sẵn thì tới lúc đính đã có ở máy.
  //
  // Cache giữ BLOB chứ không giữ dataUrl: Blob là tham chiếu, trình duyệt tự đẩy xuống đĩa khi
  // cần → không phình heap, nhờ vậy KHÔNG cần trần dung lượng và đường scan mới dám nói là
  // không tải lại lần nào. Base64 để tới lúc đính mới làm (≈50-150ms cho 9MB, chạy song song).
  let fileCache = new Map();        // fid -> { name, type, blob }
  let fileCacheSid = "";
  const fileInFlight = new Map();   // fid -> Promise — gộp prefetch với lần tải lúc đính

  function resetFileCache(sid) {
    if (fileCacheSid === sid) return;
    fileCacheSid = sid || "";
    fileCache = new Map();
    fileInFlight.clear();
  }

  function blobToDataUrl(blob) {
    return new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve(r.result);
      // FileReader.error là DOMException (NotReadableError / NotFoundError…). PHẢI reject NÓ, KHÔNG
      // reject cái ProgressEvent (onerror nhận event) — String(event) = "[object ProgressEvent]"
      // nuốt mất lý do thật, khiến trợ lý báo "[object ProgressEvent]" vô nghĩa.
      r.onerror = () => reject(r.error || new Error("Không đọc được nội dung tệp."));
      try { r.readAsDataURL(blob); }
      catch (e) { reject(e instanceof Error ? e : new Error("Không đọc được nội dung tệp.")); }
    });
  }

  /** Tải 1 tệp, thử lại khi chớp mạng. Không có retry thì một cú 502 giết cả lượt đính kèm. */
  async function downloadSessionFile(sid, fid, name) {
    let lastError = null;
    for (let attempt = 1; attempt <= 3; attempt++) {
      try {
        const fr = await uploadSessionFetch(`${BASE_URL}/api/v1/upload-sessions/${sid}/files/${fid}`);
        if (fr.ok) {
          const blob = await fr.blob();
          return { name, type: blob.type || "image/jpeg", blob };
        }
        // 4xx = tệp không còn/không có quyền → thử lại vô ích.
        if (fr.status >= 400 && fr.status < 500) throw new Error(`HTTP ${fr.status}`);
        lastError = new Error(`HTTP ${fr.status}`);
      } catch (e) {
        lastError = e;
        if (String(e?.message || "").startsWith("HTTP 4")) break;
      }
      if (attempt < 3) await new Promise((ok) => setTimeout(ok, 800 * attempt));
    }
    throw new Error(`Không tải được tệp ${name}${lastError ? ` (${lastError.message})` : ""}.`);
  }

  /** Một fid chỉ tải ĐÚNG MỘT LẦN dù prefetch và bước đính cùng hỏi. */
  function ensureFileBytes(sid, fid, name) {
    resetFileCache(sid);
    const hit = fileCache.get(fid);
    if (hit) return Promise.resolve(hit);
    const flying = fileInFlight.get(fid);
    if (flying) return flying;
    const job = downloadSessionFile(sid, fid, name)
      .then((entry) => { fileCache.set(fid, entry); return entry; })
      .finally(() => fileInFlight.delete(fid));
    fileInFlight.set(fid, job);
    return job;
  }

  /** Giữ lại bytes ĐANG cầm trên tay (scan/chọn tệp) — đường này không tải về lần nào. */
  async function cacheUploadedBlobs(sid, files, accepted) {
    resetFileCache(sid);
    // Ghép fid với tệp theo THỨ TỰ; lệch độ dài thì BỎ cache hẳn. Ghép nhầm sẽ đính NHẦM
    // giấy tờ — hậu quả nặng hơn nhiều so với việc phải tải lại.
    if (!Array.isArray(accepted) || accepted.length !== files.length) {
      console.warn("[TLND] accepted lệch số tệp, bỏ cache bytes", {
        accepted: accepted?.length, files: files.length,
      });
      return;
    }
    for (let i = 0; i < accepted.length; i++) {
      const fid = accepted[i]?.fid;
      if (!fid || fileCache.has(fid)) continue;
      // BE trả kèm `name` → đối chiếu được, không tin mù vào thứ tự.
      const serverName = accepted[i]?.name;
      if (serverName && files[i]?.name && serverName !== files[i].name) {
        console.warn("[TLND] tên tệp lệch, bỏ cache bytes", { serverName, local: files[i].name });
        return;
      }
      fileCache.set(fid, {
        name: files[i].name,
        type: files[i].type || "application/octet-stream",
        blob: files[i],
      });
    }
  }

  /** Kéo ngầm tệp vừa về (QR) để lúc đính đã có sẵn. Lỗi thì im lặng — lúc đính tải lại. */
  async function prefetchSessionFiles(sid) {
    if (!sid) return;
    try {
      const res = await uploadSessionFetch(`${BASE_URL}/api/v1/upload-sessions/${sid}`);
      if (!res.ok) return;
      const sess = await res.json();
      resetFileCache(sid);
      await Promise.all((sess.files || [])
        .filter((f) => f?.fid && !fileCache.has(f.fid))
        .map((f) => ensureFileBytes(sid, f.fid, f.name).catch(() => null)));
    } catch (_) { /* prefetch hỏng không ảnh hưởng luồng chính */ }
  }

  /** Đọc MỘT tệp thành dataUrl BỀN BỈ. Blob đang cầm (cache cục bộ/scan) có thể không đọc được
   *  (tệp trên đĩa đã đổi/mất, blob rỗng/hỏng, hoặc RAM dồn). Server LUÔN giữ bản đã nhận hợp lệ
   *  → hỏng thì tải lại từ phiên rồi đọc lại, thử vài vòng. Chỉ khi cạn mọi cách mới ném lỗi
   *  TIẾNG VIỆT nêu rõ tệp nào để cán bộ quét/chọn lại. Nhờ vậy hầu như không bao giờ đính hụt. */
  async function readEntryToDataUrl(sid, f, entry) {
    if (entry?.blob && entry.blob.size) {
      try { return { entry, dataUrl: await blobToDataUrl(entry.blob) }; }
      catch (e) { console.warn("[TLND] đọc blob cục bộ lỗi, sẽ tải lại từ phiên:", f?.name, e?.name || e?.message || e); }
    }
    for (let attempt = 1; attempt <= 3; attempt++) {
      try {
        fileCache.delete(f.fid);
        const fresh = await downloadSessionFile(sid, f.fid, f.name);   // đã tự retry mạng 3 lần
        if (!fresh?.blob || !fresh.blob.size) throw new Error("tệp rỗng từ hệ thống");
        const dataUrl = await blobToDataUrl(fresh.blob);
        fileCache.set(f.fid, fresh);
        return { entry: fresh, dataUrl };
      } catch (e) {
        console.warn(`[TLND] tải lại+đọc tệp lỗi (vòng ${attempt}):`, f?.name, e?.name || e?.message || e);
        await new Promise((ok) => setTimeout(ok, 600 * attempt));
      }
    }
    throw new Error(
      `Không đọc được tệp "${f?.name || "giấy tờ"}" (đã thử lấy lại từ hệ thống nhiều lần). `
      + `Công dân vui lòng quét hoặc chọn lại tệp này rồi bấm đính kèm lại giúp tôi ạ.`
    );
  }

  async function fetchSessionFilesAsPayload(sid) {
    const res = await uploadSessionFetch(`${BASE_URL}/api/v1/upload-sessions/${sid}`);
    if (!res.ok) throw new Error(`Không lấy được danh sách giấy tờ của phiên (mã ${res.status}). Vui lòng thử lại.`);
    const sess = await res.json();
    resetFileCache(sid);
    const list = sess.files || [];
    // ĐỌC TUẦN TỰ (KHÔNG Promise.all): đọc nhiều tệp lớn thành base64 CÙNG LÚC làm dồn RAM →
    // FileReader lỗi. Tuần tự chậm hơn chút nhưng không bao giờ vỡ vì bộ nhớ.
    const out = [];
    for (let i = 0; i < list.length; i++) {
      const f = list[i];
      setStatus(`📥 Đang chuẩn bị giấy tờ ${i + 1}/${list.length}…`);
      const entry = await ensureFileBytes(sid, f.fid, f.name);
      const { entry: readEntry, dataUrl } = await readEntryToDataUrl(sid, f, entry);
      // Tên cán bộ đã sửa (tenHienThi) phải đi vào payload đính kèm, không chỉ hiện trên danh sách.
      out.push({ name: tenHienThi(f) || readEntry.name, type: readEntry.type, dataUrl, fid: f.fid });
    }
    setStatus("");
    return out;
  }

  /** Cổng giới hạn dung lượng (DVC quốc gia mới < 2 MB): BE đã nén tệp vượt mức và để bản nén trong
   *  phiên. `replaceFiles` = {fid gốc: {fid, name, type}} → tải bản nén thay vào đúng vị trí tệp gốc. */
  async function applyShrunkFiles(sid, files, replaceFiles) {
    if (!replaceFiles || typeof replaceFiles !== "object") return files;
    const out = [];
    for (const file of files) {
      const r = replaceFiles[file.fid];
      if (!r?.fid) { out.push(file); continue; }
      const { dataUrl } = await readEntryToDataUrl(sid, { fid: r.fid, name: r.name }, null);
      out.push({ ...file, name: r.name || file.name, type: r.type || "application/pdf", dataUrl });
    }
    return out;
  }

  /** Ô tải ảnh đầu trang kê khai (BE: mục kế hoạch target "bca-photo" — đăng ký xe nhập khẩu 1.013066, user 24/11): tải
   *  ảnh JPEG BE đã lưu trong phiên theo `photoFid`, gửi lệnh bcaPagePhotos (content/fill-core.js) gắn vào ô theo
   *  `match` (chữ trên ô). Không qua bảng Thành phần hồ sơ. → {filled, errors}. */
  async function attachPagePhotos(sid, items) {
    const fields = [];
    const errors = [];
    for (const item of items) {
      const label = item.componentName || item.fieldName || "ảnh";
      try {
        const { dataUrl } = await readEntryToDataUrl(sid, { fid: item.photoFid, name: item.photoName }, null);
        if (!dataUrl) throw new Error("empty");
        fields.push({
          name: item.fieldName || label, comp: "bca-photo", match: item.match || "", label,
          value: { name: item.photoName || "anh.jpg", type: item.photoType || "image/jpeg", dataUrl },
        });
      } catch (_) {
        errors.push(`Chưa tải được ảnh cho ô ${label} — công dân bấm Đính kèm lại giúp tôi ạ.`);
      }
    }
    if (!fields.length) return { filled: 0, errors };
    const res = await sendToContent({ action: "bcaPagePhotos", fields });
    if (!res) {
      return { filled: 0, errors: [...errors, "Trang chưa nhận lệnh gắn ảnh — tải lại trang (F5) rồi bấm Đính kèm lại ạ."] };
    }
    const missed = new Set(res.notFound || []);
    for (const f of fields) {
      if (missed.has(f.name)) errors.push(`Không thấy ô ${f.label} trên trang — công dân bấm Tải ảnh trên cổng để chọn ảnh ạ.`);
    }
    return { filled: Number(res.filled) || 0, errors };
  }

  /** Đổi MỌI lỗi (kể cả DOMException tiếng Anh của trình duyệt) thành câu TIẾNG VIỆT người dân
   *  hiểu được, đúng tình huống. Câu ta tự ném (đã có dấu tiếng Việt) thì giữ nguyên. */
  function viAttachError(e) {
    const raw = String(e?.message ?? e ?? "").trim();
    if (!raw) return "Chưa chuẩn bị được giấy tờ để đính kèm. Công dân vui lòng thử đính kèm lại ạ.";
    if (/[^\x00-\x7F]/.test(raw)) return raw; // có ký tự tiếng Việt = câu của mình → giữ nguyên
    const low = raw.toLowerCase();
    if (/notreadable|could not be read|not be read/.test(low))
      return "Không đọc được nội dung một tệp giấy tờ (tệp có thể đã bị di chuyển hoặc thay đổi trên máy). Công dân vui lòng quét/chọn lại tệp rồi đính kèm lại ạ.";
    if (/notfound|no such file|not found/.test(low))
      return "Một tệp giấy tờ không còn tìm thấy trên máy. Công dân vui lòng quét/chọn lại tệp rồi đính kèm lại ạ.";
    if (/network|failed to fetch|load failed|http [45]\d\d|timeout|timed out/.test(low))
      return "Mất kết nối khi lấy giấy tờ từ hệ thống. Công dân kiểm tra mạng rồi bấm đính kèm lại giúp tôi ạ.";
    if (/quota|memory|allocation/.test(low))
      return "Giấy tờ quá lớn nên máy xử lý chưa xong. Công dân thử đính lại từng tệp giúp tôi ạ.";
    return "Chưa đính được giấy tờ do sự cố kỹ thuật. Công dân vui lòng bấm đính kèm lại giúp tôi ạ.";
  }

  /** Lỗi kỹ thuật (câu tiếng Anh của trình duyệt, mã HTTP) → câu tiếng Việt ngắn, nói rõ việc cần làm. Câu đã là
   *  tiếng Việt (máy chủ hoặc mình tự ném) thì giữ nguyên; câu gốc chưa dịch được vẫn ghi console để tra. */
  function viError(e, fallback = "Có sự cố kỹ thuật. Công dân thử lại giúp tôi ạ.") {
    const raw = String(e?.message ?? e ?? "").trim();
    if (raw && /[^\x00-\x7F]/.test(raw)) return raw;
    const low = `${e?.name || ""} ${raw}`.toLowerCase();
    if (/timeouterror|aborterror|signal is aborted|timed? ?out/.test(low))
      return "Máy chủ xử lý quá lâu (mạng chậm hoặc tệp quá lớn). Công dân thử lại, hoặc gửi từng tệp một ạ.";
    if (/failed to fetch|networkerror|network error|load failed|err_internet|err_network/.test(low))
      return "Mất kết nối mạng. Kiểm tra mạng của máy rồi thử lại ạ.";
    const status = Number((low.match(/http (\d{3})/) || [])[1]) || 0;
    if (status === 401 || status === 403) return "Phiên đăng nhập đã hết hạn. Cán bộ đăng nhập lại giúp tôi ạ.";
    if (status === 413) return "Tệp quá lớn, máy chủ không nhận. Công dân scan lại nhẹ hơn hoặc chia nhỏ tệp ạ.";
    if (status >= 500) return "Máy chủ đang bận hoặc gặp sự cố. Thử lại sau ít phút ạ.";
    if (raw) console.warn("[TLND] lỗi chưa có câu tiếng Việt:", e?.name || "", raw);
    return fallback;
  }

  /** Lỗi micro / nhận giọng nói (offscreen gửi name + câu gốc của trình duyệt) → câu tiếng Việt kèm cách xử lý. */
  function viMicError(name, raw) {
    if (raw && /[^\x00-\x7F]/.test(String(raw))) return String(raw);
    if (name === "NotFoundError" || name === "DevicesNotFoundError")
      return "Không tìm thấy micro. Kiểm tra micro đã cắm vào máy chưa rồi bấm mic lại ạ.";
    if (name === "NotReadableError" || name === "TrackStartError")
      return "Micro đang bị ứng dụng khác dùng (Zalo, Zoom…) hoặc bị lỗi. Tắt ứng dụng đó rồi bấm mic lại ạ.";
    if (name === "OverconstrainedError")
      return "Micro của máy không dùng được. Chọn micro khác trong cài đặt âm thanh của máy ạ.";
    if (name === "AbortError") return "Micro bị ngắt giữa chừng. Bấm mic lại giúp tôi ạ.";
    return viError({ name, message: raw }, "Chưa bật được giọng nói. Bấm mic lại, hoặc gõ chữ giúp tôi ạ.");
  }

  // Dựng payload theo hợp đồng BE: sourceSegments trích đúng trang; sourceFileIndexes là
  // contract legacy gộp nguyên file. Tách trang lỗi phải dừng, không đính cả PDF hỗn hợp.
  async function preparePdfPayload(files, attachments) {
    if (!window.PdfConvert || !window.PDFLib) {
      const requiresPageSplit = (attachments || []).some((item) =>
        Array.isArray(item?.sourceSegments) && item.sourceSegments.length
      );
      if (requiresPageSplit) {
        throw new Error("Thiếu bộ xử lý PDF để tách đúng các giấy tờ trong file.");
      }
      return { files, attachments };
    }
    const outFiles = [];
    const outAtts = [];
    for (const item of attachments || []) {
      const segments = Array.isArray(item.sourceSegments) && item.sourceSegments.length
        ? item.sourceSegments
        : null;
      const src = Array.isArray(item.sourceFileIndexes) && item.sourceFileIndexes.length
        ? item.sourceFileIndexes : [item.fileIndex];
      const sources = src.map((i) => files[i]).filter(Boolean);
      if (!segments && !sources.length) continue;
      let file = segments ? files[Number(segments[0]?.fileIndex)] : sources[0];
      if (segments) {
        const composed = await PdfConvert.composeSegmentsToPdf(
          files,
          segments,
          item.documentName || file?.name || "tai-lieu"
        );
        file = { ...(file || {}), ...composed };
      } else {
        try {
          if (sources.length > 1) {
            const merged = await PdfConvert.mergeToPdf(sources, item.documentName || sources[0].name);
            file = { ...sources[0], ...merged };
          } else if (file.dataUrl && PdfConvert.isImage(file.type, file.name)) {
            const pdf = await PdfConvert.imageToPdf(file.dataUrl, file.name, file.type);
            file = { ...file, ...pdf };
          }
        } catch (e) {
          console.warn("[TLND] Chuyển/gộp PDF legacy thất bại, giữ file gốc:", file.name, e);
        }
      }
      const newIndex = outFiles.length;
      outFiles.push(file);
      // Tên tệp công dân đưa lên: tệp gửi cổng có thể đã đổi tên (ảnh → PDF, gộp nhiều tệp) nên báo cáo theo tệp cần
      // giữ tên gốc để cán bộ nhận ra tệp nào.
      const sourceNames = (segments ? segments.map((s) => files[Number(s?.fileIndex)]) : sources)
        .map((f) => f?.name).filter(Boolean);
      const rewritten = {
        ...item, fileIndex: newIndex, sourceFileIndexes: [newIndex], sourceNames: [...new Set(sourceNames)],
      };
      delete rewritten.sourceSegments;
      outAtts.push(rewritten);
    }
    return { files: outFiles, attachments: outAtts };
  }

  const SPLIT_ATTACH_PROCEDURES = new Set(["chung-thuc-ban-sao", "chung-thuc-chu-ky"]);

  // Thủ tục ngoài danh sách bật đa tab bằng cờ registry BE gửi kèm lệnh (action.splitTabs).
  function supportsSplitAttach(procedure, splitTabs = false) {
    return splitTabs === true || SPLIT_ATTACH_PROCEDURES.has(String(procedure || ""));
  }

  function planItemForSplitFile(attachments, originalIndex, file, bundleIndex = 0) {
    const item = (attachments || []).find((entry) => entry?.fileIndex === originalIndex)
      || (attachments || []).find((entry) =>
        Array.isArray(entry?.sourceFileIndexes) && entry.sourceFileIndexes.includes(originalIndex))
      || {};
    return {
      ...item,
      fileIndex: bundleIndex,
      sourceFileIndexes: [bundleIndex],
      fileName: file?.name || item.fileName,
      documentName: item.documentName || file?.name,
      detectedType: item.detectedType || item.documentName || file?.name,
    };
  }

  // giấy tờ thật xuống dòng "Thêm thành phần". Ô cố định STT1 nhận 1 file ẢO = COPY (đổi tên) của 1
  // file thật (DÙNG LẠI fileIndex → không tốn payload). No-op (null) cho account/thủ tục khác.
  function buildStt1VirtualItem(directive, source, files) {
    if (!directive || !source) return null;
    const idx = Number.isInteger(source.fileIndex) ? source.fileIndex : -1;
    if (idx < 0 || !Array.isArray(files) || !files[idx]) return null;
    const srcName = files[idx]?.name || source.documentName || "tai-lieu";
    return {
      ...source,
      virtualCopy: true,
      target: "existing",
      componentIndex: directive.componentIndex || 1,
      componentName: directive.componentName || source.componentName || "",
      needsAddComponent: false,
      appendOnOccupied: false,
      documentName: directive.documentName || srcName,
      fileIndex: idx,
      sourceFileIndexes: [idx],
      fileName: srcName,
    };
  }

  function buildCopyCertificationSplitBundles(files, attachments, stt1Virtual = null) {
    const bundles = [];
    for (let index = 0; index < (attachments || []).length; index++) {
      const item = attachments[index] || {};
      const file = Number.isInteger(item.fileIndex) ? files[item.fileIndex] : files[index];
      if (!file) continue;
      const real = {
        ...item,
        fileIndex: 0,
        sourceFileIndexes: [0],
        fileName: file.name || item.fileName,
        documentName: item.documentName || file.name,
      };
      const bundleAttachments = [real];
      // Hải Châu: mỗi tab thêm 1 file ẢO vào STT1 = copy chính file của tab (fileIndex 0 trong bundle).
      if (stt1Virtual) {
        const virtual = buildStt1VirtualItem(stt1Virtual, real, [file]);
        if (virtual) bundleAttachments.push(virtual);
      }
      bundles.push({ files: [file], attachments: bundleAttachments });
    }
    return bundles;
  }

  function isSignatureIdentityPlanItem(item) {
    if (item?.bundleRole === "identity") return true;
    if (item?.bundleRole === "signature_document") return false;
    const normalize = (value) => String(value || "").normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
    const values = [normalize(item?.detectedType), normalize(item?.documentName)];
    const exact = new Set([
      "can cuoc", "can cuoc cong dan", "the can cuoc", "cccd", "chung minh nhan dan", "cmnd",
      "ho chieu", "passport", "giay chung nhan can cuoc", "giay to tuy than",
    ]);
    const component = normalize(item?.componentName);
    return Number(item?.componentIndex) === 2 ||
      values.some((value) => exact.has(value) || value.startsWith("ho chieu ") || value.startsWith("passport ")) ||
      ["giay to tuy than", "can cuoc dien tu", "the can cuoc", "ho chieu"]
        .some((marker) => component.includes(marker));
  }

  // Chứng thực chữ ký: mỗi hồ sơ có đúng một văn bản STT1. Plan mới dùng bundleId để identity
  // matched đi đúng người ký và identity shared chỉ xuất hiện ở bundle đầu. Contract cũ chỉ được
  // fallback khi có tối đa một identity dùng chung.
  async function buildSignatureSplitBundles(files, attachments) {
    const entries = files.map((file, index) => ({
      file,
      planItem: planItemForSplitFile(attachments, index, file),
    }));
    const identityEntries = entries.filter((entry) => isSignatureIdentityPlanItem(entry.planItem));
    const documentEntries = entries.filter((entry) => !isSignatureIdentityPlanItem(entry.planItem));
    if (!documentEntries.length) {
      return { error: "Không tìm thấy giấy tờ, văn bản cần chứng thực chữ ký để đính vào STT1." };
    }

    const hasBundleContract = entries.some((entry) =>
      entry.planItem?.bundleId || entry.planItem?.bundleRole || entry.planItem?.identityScope);
    if (hasBundleContract) {
      // Tệp không có quan hệ hồ sơ (vd giấy tùy thân không khớp người ký nào) thì BỎ RIÊNG tệp đó
      // rồi đính tiếp phần còn lại. Trước đây hủy cả lượt: hỏng 1 tệp là mất cả 4, mà kế hoạch được
      // phát lại y nguyên nên bấm "Đính kèm lại" hỏng mãi (sự cố Nghĩa Hưng 21/09/2026).
      const usable = entries.filter((entry) => entry.planItem?.bundleId
        && ["signature_document", "identity"].includes(entry.planItem?.bundleRole));
      const skippedNames = entries.filter((entry) => !usable.includes(entry))
        .map((entry) => entry.file?.name || entry.planItem?.fileName || "một tệp");
      if (!usable.some((entry) => entry.planItem.bundleRole === "signature_document")) {
        return { error: "Kế hoạch nhiều hồ sơ không có giấy tờ, văn bản cần chứng thực chữ ký." };
      }
      if (skippedNames.length) {
        console.warn("[TLND-Split] bỏ tệp không có quan hệ hồ sơ:", skippedNames);
      }

      const bundleOrder = [];
      const grouped = new Map();
      for (const entry of usable) {
        const bundleId = String(entry.planItem.bundleId);
        if (!grouped.has(bundleId)) grouped.set(bundleId, []);
        grouped.get(bundleId).push(entry);
        if (entry.planItem.bundleRole === "signature_document" && !bundleOrder.includes(bundleId)) {
          bundleOrder.push(bundleId);
        }
      }
      if (bundleOrder.length !== grouped.size) {
        return { error: "Có bundle giấy tờ tùy thân nhưng thiếu văn bản cần chứng thực chữ ký." };
      }

      const bundles = [];
      for (const bundleId of bundleOrder) {
        const group = grouped.get(bundleId) || [];
        const documents = group.filter((entry) => entry.planItem.bundleRole === "signature_document");
        const identities = group.filter((entry) => entry.planItem.bundleRole === "identity");
        if (documents.length !== 1) {
          return { error: `Bundle ${bundleId} phải có đúng một văn bản cần chứng thực chữ ký.` };
        }
        if (identities.length > 1) {
          return { error: `Bundle ${bundleId} có nhiều nhóm giấy tờ tùy thân chưa được backend gộp.` };
        }

        const ordered = [...documents, ...identities];
        const bundleFiles = ordered.map((entry) => entry.file);
        const bundleAttachments = ordered.map((entry, bundleIndex) => ({
          ...entry.planItem,
          fileIndex: bundleIndex,
          sourceFileIndexes: [bundleIndex],
          fileName: entry.file?.name || entry.planItem.fileName,
          documentName: entry.planItem.documentName || entry.file?.name,
          target: "existing",
          componentIndex: entry.planItem.bundleRole === "identity" ? 2 : 1,
          needsAddComponent: false,
          appendOnOccupied: false,
        }));
        bundles.push({ files: bundleFiles, attachments: bundleAttachments });
      }
      return { bundles, skippedNames };
    }

    if (identityEntries.length > 1) {
      return { error: "Backend chưa trả quan hệ ghép hồ sơ cho nhiều giấy tờ tùy thân." };
    }

    let sharedIdentityFile = null;
    let sharedIdentityPlan = null;
    if (identityEntries.length) {
      sharedIdentityFile = identityEntries[0].file;
      sharedIdentityPlan = identityEntries[0].planItem;
    }

    return {
      bundles: documentEntries.map((entry, bundleIndex) => {
        const bundleFiles = [entry.file];
        const bundleAttachments = [{
          ...entry.planItem,
          fileIndex: 0,
          sourceFileIndexes: [0],
          fileName: entry.file?.name || entry.planItem.fileName,
          documentName: entry.planItem.documentName || entry.file?.name,
        }];
        if (bundleIndex === 0 && sharedIdentityFile && sharedIdentityPlan) {
          bundleFiles.push(sharedIdentityFile);
          bundleAttachments.push({
            ...sharedIdentityPlan,
            fileIndex: 1,
            sourceFileIndexes: [1],
            fileName: sharedIdentityFile.name || sharedIdentityPlan.fileName,
            target: "existing",
            componentIndex: 2,
            needsAddComponent: false,
            appendOnOccupied: false,
          });
        }
        return { files: bundleFiles, attachments: bundleAttachments };
      }),
    };
  }

  // ── Báo cáo đính kèm theo từng tệp (supportsAttachFileReport) ──
  // BE chỉ nhận NHÓM lý do (khóa) rồi tự ghi câu cho người dân; câu lỗi kỹ thuật của engine không ra tới màn hình.
  // Khớp chữ có dấu: câu lỗi do engine và cổng viết bằng tiếng Việt có dấu.
  function attachFailReason(text) {
    const raw = String(text || "");
    if (/dung lượng|vượt quá|quá lớn|\bMB\b|\b413\b/i.test(raw)) return "too_large";
    if (/không đọc được|bị hỏng|notreadable|could not be read|định dạng/i.test(raw)) return "corrupt";
    if (/mạng|kết nối|timeout|timed out|failed to fetch|\b50[0-4]\b|máy chủ/i.test(raw)) return "network";
    if (/không tìm thấy (dòng|thành phần|ô|input|nút)|không mở được|không có ô upload|chưa thấy bảng|không thấy dòng/i
      .test(raw)) return "no_slot";
    if (/cổng chưa|cổng báo|chưa ghi nhận|chưa tải xong|không gắn được/i.test(raw)) return "portal";
    return "other";
  }

  const foldFileName = (name) => String(name || "").normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/đ/gi, "d").toLowerCase().replace(/\.[a-z0-9]{2,5}$/, "").replace(/[^a-z0-9]+/g, " ").trim();

  // Một dòng kế hoạch → tên tệp gốc (nhiều tệp gộp thì nối bằng dấu phẩy) + tên giấy tờ đặt trên cổng.
  function planFileEntry(item, files) {
    const names = (Array.isArray(item?.sourceNames) && item.sourceNames.length
      ? item.sourceNames : [files?.[item?.fileIndex]?.name || item?.fileName]).filter(Boolean);
    const name = [...new Set(names)].join(", ");
    const renamed = String(item?.documentName || "").trim();
    return {
      name: name || renamed,
      renamed: renamed && foldFileName(renamed) !== foldFileName(name) ? renamed : "",
    };
  }

  // Kết quả engine đính 1 tab → { attached, failed }. Engine ví giấy tờ trả failedFiles theo fileIndex; engine khác
  // chỉ trả tên tệp đã lên trang → đối chiếu tên. Không đủ dữ liệu để biết tệp nào hỏng thì trả null (BE giữ câu cũ).
  function attachFileOutcome(attachments, files, res) {
    const rows = (attachments || []).filter((item) => item && !item.virtualCopy)
      .map((item) => ({ item, entry: planFileEntry(item, files) }));
    if (!rows.length) return null;
    const errorText = !res ? "chưa thấy bảng Thành phần hồ sơ" : [res.error, ...(res.errors || [])].filter(Boolean).join("; ");
    const failedAt = new Map();
    if (Array.isArray(res?.failedFiles)) {
      res.failedFiles.forEach((f) => failedAt.set(Number(f?.fileIndex), String(f?.error || errorText)));
    } else if (res && !errorText) {
      // Không lỗi nào → mọi tệp đã lên (hoặc đã có sẵn trên hồ sơ).
    } else if (!res || Array.isArray(res.fileNames) || Array.isArray(res.skippedNames)) {
      const landed = [...(res?.fileNames || []), ...(res?.skippedNames || [])].map(foldFileName).filter((s) => s.length >= 3);
      const hit = (name) => {
        const n = foldFileName(name);
        return n.length >= 3 && landed.some((l) => l.includes(n) || n.includes(l));
      };
      for (const { item, entry } of rows) {
        const candidates = [entry.renamed, files?.[item.fileIndex]?.name, ...String(entry.name).split(", ")];
        if (!candidates.some(hit)) failedAt.set(Number(item.fileIndex), errorText);
      }
    } else {
      return null;
    }
    const out = { attached: [], failed: [] };
    for (const { item, entry } of rows.slice(0, 200)) {
      if (failedAt.has(Number(item.fileIndex))) {
        out.failed.push({ ...entry, reason: attachFailReason(failedAt.get(Number(item.fileIndex))) });
      } else {
        out.attached.push(entry);
      }
    }
    return out;
  }

  // Đa tab: mỗi hồ sơ (ordinal) là một bộ tệp. Hồ sơ hỏng → mọi tệp của hồ sơ đó vào danh sách lỗi.
  function splitDossierFiles(bundles) {
    return (bundles || []).map((bundle, index) => ({
      ordinal: index + 1,
      entries: (bundle.attachments || []).filter((item) => item && !item.virtualCopy)
        .map((item) => planFileEntry(item, bundle.files)),
    }));
  }

  function splitFileOutcome(dossierFiles, results, fallbackError = "") {
    if (!Array.isArray(dossierFiles) || !dossierFiles.length) return null;
    const many = dossierFiles.length > 1;
    const out = { attached: [], failed: [] };
    for (const dossier of dossierFiles) {
      const result = (results || []).find((r) => Number(r?.ordinal) === Number(dossier.ordinal));
      for (const entry of dossier.entries || []) {
        const row = { ...entry, ...(many ? { dossier: dossier.ordinal } : {}) };
        if (result?.ok) out.attached.push(row);
        else out.failed.push({ ...row, reason: attachFailReason(result?.error || result?.code || fallbackError) });
      }
    }
    return out;
  }

  function splitQueueReport(status, dispatchId = "", dossierFiles = null) {
    const errors = (status?.results || [])
      .filter((item) => !item?.ok)
      .map((item) => `Hồ sơ ${item.ordinal || "?"}: ${item.error || item.code || "đính kèm thất bại"}`);
    const files = splitFileOutcome(dossierFiles, status?.results);
    return {
      attached: Number(status?.succeeded) || 0,
      errors,
      ...(files ? { files } : {}),
      mode: "split",
      queueId: status?.queueId || "",
      dossiersTotal: Number(status?.total) || 0,
      dossiersSucceeded: Number(status?.succeeded) || 0,
      dossiersFailed: Number(status?.failed) || 0,
      ...(dispatchId ? { dispatch_id: dispatchId } : {}),
    };
  }

  async function sendAttachLeaseSignal(eventName, dispatchId) {
    if (!dispatchId || !api.conversationId) return false;
    try {
      // Gọi thẳng API vì ask() đang busy trong lúc thi hành action. Reply của ACK/heartbeat
      // luôn rỗng; không render và không chen vào lịch sử hội thoại.
      await api.ask(`__event:${eventName}:${JSON.stringify({ dispatch_id: dispatchId })}`, {
        source: "system",
      });
      return true;
    } catch (error) {
      console.warn(`[TLND-AttachLease] ${eventName} thất bại`, error);
      return false;
    }
  }

  let activeSplitMonitor = null;
  async function monitorSplitQueue(queueId, totalHint = 0, dispatchId = "") {
    if (!queueId) return;
    if (activeSplitMonitor?.queueId === queueId) {
      // Plan được phát lại sau reload/mất ACK: tiếp quản lease mới nhưng không tạo vòng poll thứ hai.
      if (dispatchId) activeSplitMonitor.dispatchId = dispatchId;
      return;
    }
    const monitor = { queueId, dispatchId };
    activeSplitMonitor = monitor;
    const deadline = Date.now() + 30 * 60 * 1000;
    let missingCount = 0;
    let nextHeartbeatAt = 0;
    try {
      for (;;) {
        if (monitor.dispatchId && Date.now() >= nextHeartbeatAt) {
          await sendAttachLeaseSignal("attach_heartbeat", monitor.dispatchId);
          nextHeartbeatAt = Date.now() + 10000;
        }
        const status = await sendToBackground({ action: "getSplitAttachQueueStatus", queueId });
        if (status?.status === "done") {
          markActivity();
          setStatus("");
          // Chỉ báo backend sau khi TOÀN BỘ tab terminal; đây là điểm khác với popup auto-fill.
          const dossierFiles = (await readActiveSplit())?.dossierFiles || null;
          const acknowledged = await ask(
            `__action:attach_report:${JSON.stringify(splitQueueReport(status, monitor.dispatchId, dossierFiles))}`,
            "system"
          );
          if (!acknowledged) {
            await new Promise((resolve) => setTimeout(resolve, 2000));
            continue; // mạng lỗi: giữ marker + retry, không làm mất báo cáo terminal
          }
          await writeActiveSplit(null);
          return;
        }
        if (status?.status === "running") {
          markActivity(); // hàng đợi đang làm việc thật → không timeout giữa nhiều hồ sơ
          missingCount = 0;
          const ordinal = status.activeOrdinal || Math.min((status.completed || 0) + 1, status.total || 1);
          setStatus(`📎 Đang đính kèm hồ sơ ${ordinal}/${status.total || "?"}…`);
        } else if (!status?.status) {
          missingCount += 1;
        }
        if (Date.now() > deadline || missingCount >= 10) {
          setStatus("");
          await sendToBackground({ action: "abandonSplitAttachQueue", queueId });
          const lostFiles = splitFileOutcome((await readActiveSplit())?.dossierFiles, [], "mất kết nối");
          const acknowledged = await ask(`__action:attach_report:${JSON.stringify({
            attached: 0,
            errors: ["Không còn đọc được trạng thái hàng đợi tách hồ sơ."],
            ...(lostFiles ? { files: lostFiles } : {}),
            mode: "split",
            queueId,
            dossiersTotal: totalHint,
            dossiersSucceeded: 0,
            dossiersFailed: totalHint,
            ...(monitor.dispatchId ? { dispatch_id: monitor.dispatchId } : {}),
          })}`, "system");
          if (!acknowledged) {
            await new Promise((resolve) => setTimeout(resolve, 2000));
            continue;
          }
          await writeActiveSplit(null);
          return;
        }
        await new Promise((resolve) => setTimeout(resolve, 1200));
      }
    } finally {
      if (activeSplitMonitor === monitor) activeSplitMonitor = null;
    }
  }

  async function runSplitAttachPlan(a, files, attachments) {
    const built = a.procedure === "chung-thuc-chu-ky"
      ? await buildSignatureSplitBundles(files, attachments)
      : { bundles: buildCopyCertificationSplitBundles(files, attachments, a.stt1VirtualCopy) };
    if (built.error) return { report: { attached: 0, errors: [built.error], mode: "split" } };
    // Nói rõ tệp bị bỏ ngay tại chỗ: BE chỉ biết những tệp CHÍNH NÓ loại, còn tệp rơi ở đây là
    // phần BE bản cũ vẫn gửi sang. Không đọc thành tiếng — không phải việc công dân phải xử lý.
    if (built.skippedNames?.length) {
      addBotMd(`⚠️ Tôi bỏ qua ${built.skippedNames.length} tệp chưa xếp được vào hồ sơ nào: `
        + built.skippedNames.join(", ") + ". Các hồ sơ còn lại tôi đính bình thường ạ.");
    }
    const bundles = built.bundles || [];
    if (!bundles.length) return { report: { attached: 0, errors: ["Không có tài liệu để tách hồ sơ."], mode: "split" } };
    const dossierFiles = splitDossierFiles(bundles);
    // Hỏng trước khi đính được hồ sơ nào → mọi tệp vào danh sách lỗi cùng một lý do.
    const failAll = (error) => {
      const files = splitFileOutcome(dossierFiles, [], error);
      return { report: { attached: 0, errors: [error], mode: "split", ...(files ? { files } : {}) } };
    };

    const prepared = await sendToBackground({ action: "prepareSplitAttachQueue", originTabId: Number(TAB_ID) || null });
    if (prepared?.error) return failAll(prepared.error);
    const urlRes = await sendToContent({ action: "getDossierUrl" });
    if (!urlRes?.url) return failAll(urlRes?.error || "Không lấy được URL để mở hồ sơ mới.");

    const queueId = `split-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
    const first = bundles[0];
    const rest = bundles.slice(1);
    setStatus(`📎 Đang đính kèm hồ sơ 1/${bundles.length}…`);
    const firstRes = await sendToContent({
      action: "attachFilesByPlan",
      files: first.files,
      attachments: first.attachments,
      procedure: a.procedure || "",
      mode: "split",
      // Hồ sơ 1 là CHÍNH hồ sơ đang mở: đính kèm lại thì gỡ tệp lượt trước. Các tab tách là hồ sơ mới.
      clearExisting: a.clearExisting === true,
    });

    const reloadable = new Set([
      "wallet-stale-modal", "wallet-modal-not-opened", "wallet-device-upload-not-opened",
    ]);
    const needsRecovery = !!firstRes?.error && reloadable.has(String(firstRes?.code || ""));
    let waitForTabId = null;
    const initialResults = [];
    if (needsRecovery) {
      waitForTabId = Number(TAB_ID) || null;
      const staged = await sendToBackground({
        action: "stageDossierTabAttach",
        queueId,
        tabId: waitForTabId,
        files: first.files,
        attachments: first.attachments,
        procedure: a.procedure || "",
        recoveryCode: firstRes.code,
      });
      if (staged?.error) {
        const files = splitFileOutcome(dossierFiles, [], staged.error);
        return { report: { attached: 0, errors: [staged.error], mode: "split",
          dossiersTotal: bundles.length, dossiersSucceeded: 0, dossiersFailed: bundles.length,
          ...(files ? { files } : {}) } };
      }
    } else {
      initialResults.push({
        ok: !!firstRes?.ok && !firstRes?.error,
        ordinal: 1,
        code: firstRes?.code || null,
        error: firstRes?.error || null,
      });
    }

    // Một tài liệu, thao tác trực tiếp đã terminal → không cần dựng queue.
    if (!rest.length && !needsRecovery) {
      const ok = initialResults[0]?.ok;
      // Một hồ sơ = đính 1 tab: engine biết tệp nào hỏng thì báo đúng tệp đó.
      const files = attachFileOutcome(first.attachments, first.files, firstRes)
        || splitFileOutcome(dossierFiles, initialResults);
      return { report: {
        ...(files ? { files } : {}),
        attached: ok ? 1 : 0,
        errors: ok ? [] : [initialResults[0]?.error || "Đính kèm thất bại."],
        mode: "split",
        dossiersTotal: 1,
        dossiersSucceeded: ok ? 1 : 0,
        dossiersFailed: ok ? 0 : 1,
      } };
    }

    const items = rest.map((bundle, index) => ({
      ordinal: index + 2,
      url: urlRes.url,
      files: bundle.files,
      attachments: bundle.attachments,
      procedure: a.procedure || "",
    }));
    await chrome.storage.local.set({ [SPLIT_STAGE_KEY]: { items, stagedAt: Date.now() } });
    const started = await sendToBackground({
      action: "startSplitAttachQueue",
      queueId,
      total: bundles.length,
      waitForTabId,
      // Tab của sidebar này — background chuyển tiếp mốc "Nộp" của các tab tách về đây.
      originTabId: Number(TAB_ID) || null,
      // Lệnh gạt "cách nhận kết quả" mặc định (BE gửi khi tách hồ sơ) — khung hồ sơ phụ ở tab
      // tách tự gạt theo lệnh này, vì nó không nhận lệnh nào từ BE.
      resultMethod: a.resultMethod || null,
      initialResults,
      itemsStorageKey: SPLIT_STAGE_KEY,
    });
    try { await chrome.storage.local.remove(SPLIT_STAGE_KEY); } catch (_) { /* background cũng dọn */ }
    if (started?.error) {
      const files = splitFileOutcome(dossierFiles, initialResults, started.error);
      return { report: { attached: 0, errors: [started.error], mode: "split", ...(files ? { files } : {}) } };
    }

    await writeActiveSplit({
      queueId, total: bundles.length, ts: Date.now(), dispatch_id: a.dispatch_id || "", dossierFiles,
    });
    monitorSplitQueue(queueId, bundles.length, a.dispatch_id || ""); // chạy nền, giữ lease qua nhiều tab
    if (needsRecovery) {
      const reload = await sendToBackground({ action: "reloadDossierTabAttach", tabId: waitForTabId });
      if (reload?.error) console.warn("[TLND-Split] Không reload được tab đầu:", reload.error);
    }
    return { queued: true, queueId };
  }

  async function runAttachPlan(a) {
    const dispatchId = String(a.dispatch_id || "");
    let heartbeatTimer = null;
    let heartbeatPromise = Promise.resolve();
    try {
      await sendAttachLeaseSignal("attach_started", dispatchId);
      // Wizard hồ sơ: trang còn ở bước kê khai (chưa sang "Thành phần hồ sơ") mà chạy
      // engine sẽ ra "0 tệp" vô nghĩa → báo BE dặn người dân chuyển bước, watcher thấy
      // đúng bước sẽ tự đính lại. Trang không phải wizard (wizardStep=0) chạy như thường.
      // Bước "Thành phần hồ sơ" KHÁC nhau theo cổng (tư pháp = 3, MAE = 2) → BE gửi kèm
      // attach_step theo wizard của thủ tục; thiếu thì giữ mặc định 3 như trước.
      const attachStep = Number(a.attach_step) || 3;
      const pre = await sendToContent({ action: "getPageContext" });
      if (pre?.ok && pre.wizardStep && pre.wizardStep !== attachStep) {
        ask(`__event:attach_blocked:${JSON.stringify({
          wizardStep: pre.wizardStep, ...(dispatchId ? { dispatch_id: dispatchId } : {}),
        })}`, "system");
        return;
      }
      // Đóng dấu chữ ký trang hiện tại — watcher không bắn lại page_status cho đúng
      // trang này nữa (tránh BE phát lệnh đính kèm lần 2 khi engine đang chạy).
      if (pre?.ok) {
        lastPageSig = `${pre.formKind}|${pre.wizardStep || 0}|${pre.declarationTarget ? 1 : 0}|${pre.infoModal ? 1 : 0}|${pre.agencyBlock ? 1 : 0}|${pre.attachmentTarget ? 1 : 0}`;
      }
      if (a.mode === "split" && supportsSplitAttach(a.procedure, a.splitTabs)) {
        const active = await readActiveSplit();
        if (active?.queueId) {
          // Reload/panel dựng lại có thể làm watcher phát lại attach_plan. Queue cũ vẫn là nguồn
          // chân lý; tuyệt đối không khởi động lượt thứ hai hoặc báo attached=0 đè kết quả đang chạy.
          setStatus(`📎 Đang tiếp tục hàng đợi ${active.total || "?"} hồ sơ…`);
          await writeActiveSplit({ ...active, dispatch_id: dispatchId || active.dispatch_id || "" });
          monitorSplitQueue(active.queueId, active.total || 0, dispatchId || active.dispatch_id || "");
          return;
        }
      }
      if (dispatchId) {
        heartbeatTimer = setInterval(() => {
          // Nối đuôi để heartbeat cuối không ghi Mongo muộn hơn attach_report.
          heartbeatPromise = heartbeatPromise.then(
            () => sendAttachLeaseSignal("attach_heartbeat", dispatchId),
          );
        }, 10000);
      }
      setStatus("📎 Đang đính kèm giấy tờ vào hồ sơ…");
      const attachSid = a.session_id || uploadSid;
      // Ô tải ảnh đầu trang kê khai (target "bca-photo"): gắn trước, không qua engine bảng Thành phần hồ sơ. Kế hoạch chỉ
      // có ô ảnh (1.013066 — trang không có bảng) thì báo kết quả luôn, không gửi attachFilesByPlan rỗng.
      const photoItems = (a.attachments || []).filter((x) => x?.target === "bca-photo");
      const tableItems = (a.attachments || []).filter((x) => x?.target !== "bca-photo");
      const photoReport = photoItems.length ? await attachPagePhotos(attachSid, photoItems) : null;
      if (photoReport && !tableItems.length) {
        setStatus("");
        const report = { attached: photoReport.filled, skipped: 0, errors: photoReport.errors };
        if (a.fieldReview) {
          // Đếm lại ô của form sau lượt gắn ảnh để BE chỉ hiện "Đồng ý và tiếp tục" khi đủ ô bắt buộc.
          const marked = await sendToContent({ ...a.fieldReview, action: "fieldReviewMark" });
          if (marked?.stats) report.review = marked.stats;
        }
        await heartbeatPromise;
        ask(`__action:attach_report:${JSON.stringify({
          ...report, mode: a.mode || "merge", ...(dispatchId ? { dispatch_id: dispatchId } : {}),
        })}`, "system");
        return;
      }
      const raw = await applyShrunkFiles(attachSid, await fetchSessionFilesAsPayload(attachSid), a.replaceFiles);
      const { files, attachments } = await preparePdfPayload(raw, photoItems.length ? tableItems : a.attachments);
      if (a.mode === "split" && supportsSplitAttach(a.procedure, a.splitTabs)) {
        const split = await runSplitAttachPlan(a, files, attachments);
        if (split?.queued) return;
        setStatus("");
        await heartbeatPromise;
        const splitReport = split?.report || {
          attached: 0, errors: ["Không khởi động được chế độ nhiều hồ sơ."], mode: "split",
        };
        ask(`__action:attach_report:${JSON.stringify({
          ...splitReport, ...(dispatchId ? { dispatch_id: dispatchId } : {}),
        })}`, "system");
        return;
      }
      // Hải Châu merge 1 tab: chèn 1 file ẢO vào STT1 (BE đã đẩy giấy tờ thật xuống dòng "Thêm
      // thành phần"). Directive chỉ có với account đó → account khác giữ nguyên `attachments`.
      let sendAttachments = attachments;
      if (a.stt1VirtualCopy) {
        const src = attachments.find((x) => x && Number.isInteger(x.fileIndex) && files[x.fileIndex])
          || attachments[0];
        const virtual = buildStt1VirtualItem(a.stt1VirtualCopy, src, files);
        if (virtual) sendAttachments = [virtual, ...attachments];
      }
      const res = await sendToContent({
        action: "attachFilesByPlan",
        files,
        attachments: sendAttachments,
        procedure: a.procedure || "",
        mode: a.mode || "merge",
        // BE đánh dấu lượt đính kèm LẠI trên cùng hồ sơ → gỡ tệp lượt trước rồi mới đính.
        clearExisting: a.clearExisting === true,
      });
      setStatus("");
      const fileOutcome = attachFileOutcome(sendAttachments, files, res);
      const report = {
        ...(fileOutcome ? { files: fileOutcome } : {}),
        attached: res?.attached ?? res?.results?.filter?.((x) => x?.ok)?.length ?? 0,
        // Lượt bổ sung gửi lại toàn bộ danh sách còn lại. attach-core tự bỏ qua những
        // file đã có trên cổng; báo số skip để backend không hiểu nhầm "0 file mới" là lỗi.
        skipped: Number(res?.skipped) || 0,
        // res null = KHÔNG frame nào trả lời (listener tự im khi không thấy bảng thành phần hồ sơ,
        // hoặc trang vừa tải lại). Phải nói ra, nếu không backend chỉ thấy "0 tệp, 0 lỗi" và câu
        // báo cho công dân không có lý do nào để lần theo.
        errors: !res
          ? ["Trang không nhận lệnh đính kèm — chưa thấy bảng Thành phần hồ sơ hoặc trang vừa tải lại"]
          : res.error ? [res.error] : (res.errors || []),
      };
      if (photoReport) {
        report.attached += photoReport.filled;
        report.errors = [...report.errors, ...photoReport.errors];
      }
      if (a.fieldReview && res) {
        // eForm Nth Bộ Công an (form + bảng Thành phần hồ sơ cùng trang): đếm lại ô của form sau lượt đính để BE chỉ hiện
        // "Đồng ý và tiếp tục" khi đủ ô bắt buộc (content/bca/field-review.js).
        const marked = await sendToContent({ ...a.fieldReview, action: "fieldReviewMark" });
        if (marked?.stats) report.review = marked.stats;
      }
      await heartbeatPromise;
      ask(`__action:attach_report:${JSON.stringify({
        ...report, mode: a.mode || "merge", ...(dispatchId ? { dispatch_id: dispatchId } : {}),
      })}`, "system");
    } catch (e) {
      setStatus("");
      await heartbeatPromise;
      // Lỗi ra cho người dân PHẢI là tiếng Việt, đúng tình huống — không để lọt "[object …]" hay
      // câu lỗi tiếng Anh của trình duyệt.
      ask(`__action:attach_report:${JSON.stringify({
        attached: 0,
        errors: [viAttachError(e)],
        ...(dispatchId ? { dispatch_id: dispatchId } : {}),
      })}`, "system");
    } finally {
      if (heartbeatTimer) clearInterval(heartbeatTimer);
    }
  }

  // ── Thi hành actions từ BE (tuần tự) ──
  // Điền đợt 2: BE soát lại ở nền trong lúc lượt đầu đang điền, sidebar hỏi kết quả rồi ghi lại các ô BE sửa. Điền
  // xong chờ thêm tối đa SECOND_PASS_WAIT_MS; quá hạn thì thôi, không ghi muộn lên tờ khai đang được rà. Luôn gửi
  // patchFields kể cả khi không có ô nào: ảnh chụp form của lượt điền được hoãn tới bước này.
  const SECOND_PASS_WAIT_MS = 8000;
  const SECOND_PASS_POLL_MS = 1500;

  async function applySecondPass(requestId, baseFields, formSnapshot) {
    let fields = [];
    const deadline = Date.now() + SECOND_PASS_WAIT_MS;
    try {
      for (;;) {
        const res = await api.getSecondPass(requestId);
        console.info("[TLND] Kết quả soát đợt 2:", res?.status, Array.isArray(res?.fields) ? res.fields.length : res);
        if (res?.status === "done") {
          fields = Array.isArray(res.fields) ? res.fields : [];
          break;
        }
        if (res?.status !== "pending" || Date.now() + SECOND_PASS_POLL_MS > deadline) break;
        await new Promise((resolve) => setTimeout(resolve, SECOND_PASS_POLL_MS));
      }
    } catch (e) {
      console.warn("[TLND] Hỏi kết quả điền đợt 2 lỗi:", e);
    }
    await sendToContent({ action: "patchFields", fields, baseFields, formSnapshot });
  }

  async function runActions(actions) {
    for (const a of actions) {
      if (a.type === "arm_submit_watch") {
        await armSubmitWatch(a.rules);
      } else if (a.type === "new_conversation") {
        // Công dân NÓI "làm thủ tục khác" (chip đã tự xử ở renderChips). Một conversation =
        // một hồ sơ, nên đi đúng luồng của chip: xoá phiên rồi mở phiên mới.
        await returnToStart("new_procedure", { procedureKey: String(a.procedure_key || "") });
        return;
      } else if (a.type === "navigate" && a.url) {
        // Phải chờ storage ghi xong trước khi điều hướng; nếu iframe bị hủy sớm ở lượt đầu,
        // trang đích không thấy journey và sẽ chỉ hiện launcher.
        await saveJourney();
        setStatus("Đang chuyển trang…");
        await sendToContent({ action: "navigate", url: a.url });
      } else if (a.type === "verify_portal_state") {
        // ask() còn busy tới khi runActions kết thúc. Chạy ở lượt event-loop kế tiếp để
        // page_status không bị xếp hàng rồi chờ ngược chính request hiện tại.
        setTimeout(() => { void verifyPortalState(); }, 0);
      } else if (a.type === "hkd_open_block" || a.type === "hkd_focus" || a.type === "hkd_fill") {
        // Trợ lý hộ kinh doanh: mở khối / trỏ ô đang hỏi / điền ngay ô vừa trả lời. Đã đứng đúng khối (hoặc khối không có
        // trong menu) thì báo BE ngay; phải bấm menu thì trang reload và watcher báo page_status kèm businessPageKey.
        hkdChain = hkdChain.then(async () => {
          const res = await sendToContent({
            action: { hkd_open_block: "hkdOpenBlock", hkd_focus: "hkdFocus", hkd_fill: "hkdFill" }[a.type],
            page: a.page || "", names: a.names || [], fields: a.fields || [],
          }).catch(() => null);
          if (a.type === "hkd_fill" && a.report) {
            // Hộ kinh doanh bản DVCQG: BE chờ kết quả điền bảng ngành (mã cổng không có trong danh mục) — báo cả khi lỗi
            // để BE không chờ mãi.
            setTimeout(() => ask(`__event:hkd_filled:${JSON.stringify({
              page: a.page || "", ok: !!res?.ok, missingCodes: res?.missingCodes || [], notFound: res?.notFound || [],
              ...(res?.error || !res ? { error: String(res?.error || "no-response").slice(0, 200) } : {}),
            })}`, "system"), 0);
          }
          if (a.type === "hkd_fill" && res && "copied" in res) {
            // Khối chủ hộ / người nộp: báo BE đã sao chép tài khoản (người nộp: kèm có trùng chủ hộ không).
            setTimeout(() => ask(`__event:hkd_copied:${JSON.stringify({
              page: a.page, copied: !!res.copied, same: typeof res.sameAsOwner === "boolean" ? res.sameAsOwner : null,
              owner: res.ownerInfo || null,
            })}`, "system"), 0);
          }
          if (a.type === "hkd_open_block" && (res?.here || res?.missing)) {
            setTimeout(() => ask(`__event:hkd_arrived:${JSON.stringify({
              page: a.page, ...(res.missing ? { missing: true } : {}),
              ...(res.accountName ? { accountName: res.accountName } : {}),
            })}`, "system"), 0);
          }
        }).catch(() => {});
      } else if (a.type === "download_file" && a.path) {
        void downloadBackendFile(a.path, a.filename || "tai-lieu.docx");
      } else if (a.type === "hkd_prepare") {
        hkdChain = hkdChain.then(async () => {
          const res = await sendToContent({ action: "hkdPrepare" }).catch(() => null);
          // Bấm được thì trang reload, kết quả về qua hkdPrepared; không bấm được thì báo lỗi ngay.
          if (res && res.ok === false) {
            setTimeout(() => ask(`__event:hkd_prepared:${JSON.stringify({ ok: false, errors: res.errors || [] })}`,
              "system"), 0);
          }
        }).catch(() => {});
      } else if (a.type === "hkd_submit") {
        hkdChain = hkdChain.then(async () => {
          const res = await sendToContent({ action: "hkdSubmit" }).catch(() => null);
          if (!res?.ok) setTimeout(() => ask("__event:hkd_submit_failed", "system"), 0);
        }).catch(() => {});
      } else if (a.type === "hkd_check_name") {
        hkdChain = hkdChain.then(async () => {
          const res = await sendToContent({ action: "hkdCheckName", kind: a.kind || "vi", name: a.name || "" })
            .catch(() => null);
          setTimeout(() => ask(`__event:hkd_name_checked:${JSON.stringify({
            slot: a.slot, name: a.name, ok: !!res?.ok, text: res?.text || "", names: res?.names || [],
          })}`, "system"), 0);
        }).catch(() => {});
      } else if (a.type === "prepare_business_registration") {
        setStatus(a.enterpriseFlow
          ? "Đang mở hồ sơ đăng ký thành lập doanh nghiệp…"
          : a.workflow === "reissue"
          ? "Đang mở luồng Cấp lại Giấy chứng nhận hộ kinh doanh…"
          : a.workflow && a.workflow !== "create"
            ? "Đang mở luồng Đăng ký thay đổi hộ kinh doanh…"
            : "Đang mở trang kê khai Thành lập mới hộ kinh doanh…");
        const res = await sendToContent({
          action: "prepareBusinessRegistration",
          workflow: a.workflow || "",
          stop_at: a.stop_at || "",
          // Cổng ĐKKD qua mạng: loại hình doanh nghiệp để máy điền tự chọn ở wizard.
          enterpriseFlow: a.enterpriseFlow || null,
        });
        if (res?.error) {
          setStatus("", false);
          addBotMd(`⚠️ ${res.error}`);
        }
      } else if (a.type === "start_business_registration" && a.pages) {
        await hkdChain;  // ô vừa điền ngay (hỏi đáp hộ kinh doanh) phải xong trước khi máy điền lưu khối
        if (a.waitTts) await waitReplyTts(25000);
        pipeDone();
        setStatus("Đang chuẩn bị các khối dữ liệu và giấy tờ đính kèm…");
        try {
          const rawFiles = a.session_id
            ? await fetchSessionFilesAsPayload(a.session_id || uploadSid) : [];
          const prepared = Array.isArray(a.attachments) && a.attachments.length
            ? await preparePdfPayload(rawFiles, a.attachments)
            : { files: [], attachments: [] };
          const res = await sendToContent({
            action: "startBusinessRegistration",
            pages: a.pages,
            files: prepared.files,
            attachments: prepared.attachments,
            businessDefaults: a.businessDefaults || null,
            // Luồng thay đổi HKD: adapter cần workflow + businessFlow (khóa tra cứu hộ KD,
            // pageOrder động) — thiếu là nó bootstrap nhầm CREATE rồi đứng im ở màn tra cứu.
            workflow: a.workflow || "",
            businessFlow: a.businessFlow || null,
            // Lưu một khối của vòng hỏi đáp: máy điền không tự làm lại từ đầu khi bị đưa về Trang chủ.
            hkdBlock: !!a.hkd,
          });
          if (res?.error || !res?.ok) {
            setStatus("");
            const message = res?.error || "Trang HkdOnline chưa nhận lệnh tự điền.";
            ask(`__action:business_report:${JSON.stringify({
              ok: false, filledPages: 0, attached: 0, phase: "start", errors: [message],
            })}`, "system");
          }
        } catch (e) {
          setStatus("");
          ask(`__action:business_report:${JSON.stringify({
            ok: false, filledPages: 0, attached: 0, phase: "start",
            errors: [viAttachError(e)],
          })}`, "system");
        }
      } else if (a.type === "attach_business_documents") {
        // Đính kèm bổ sung (thay đổi nội dung HKD): chỉ chạy máy đính kèm trên hồ sơ đang mở, không điền lại khối nào.
        await hkdChain;
        pipeDone();
        setStatus("Đang chuẩn bị giấy tờ đính kèm bổ sung…");
        const fail = (message) => ask(`__action:business_report:${JSON.stringify({
          ok: false, filledPages: 0, attached: 0, phase: "attach", errors: [message],
        })}`, "system");
        try {
          const rawFiles = await fetchSessionFilesAsPayload(a.session_id || uploadSid);
          const prepared = Array.isArray(a.attachments) && a.attachments.length
            ? await preparePdfPayload(rawFiles, a.attachments)
            : { files: [], attachments: [] };
          const res = await sendToContent({
            action: "attachBusinessDocuments",
            files: prepared.files,
            attachments: prepared.attachments,
          });
          if (res?.error || !res?.ok) {
            setStatus("");
            fail(res?.error || "Trang HkdOnline chưa nhận lệnh đính kèm bổ sung.");
          }
        } catch (e) {
          setStatus("");
          fail(viAttachError(e));
        }
      } else if (a.type === "guided_click_next") {
        // Hoãn khỏi lượt hiện tại: runActions chạy BÊN TRONG ask() lúc cờ busy còn bật, nên
        // ask() lồng bên trong chỉ nằm lại pendingQueue và chờ ask() ngoài xong — mà ask()
        // ngoài lại đang chờ chính runActions → khoá cứng, bot im luôn sau khi bấm nút.
        const phase = a.phase || "";
        const expect = Number(a.expectStep) || 0;
        const ownerFields = Array.isArray(a.readOwnerFields) ? a.readOwnerFields : null;
        setTimeout(() => { void runGuidedNext(phase, expect, ownerFields); }, 0);
      } else if (a.type === "guided_click_back") {
        // Như guided_click_next: hoãn khỏi lượt hiện tại để ask() lồng bên trong không khoá cứng sidebar.
        setTimeout(() => { void runGuidedBack(); }, 0);
      } else if (a.type === "step_back_scan") {
        setTimeout(() => { void runStepBackScan(a); }, 0);
      } else if (a.type === "guided_submit") {
        setTimeout(() => { void runGuidedSubmit(a); }, 0);
      } else if (a.type === "open_eform") {
        setTimeout(() => { void runOpenEform(a); }, 0);
      } else if (a.type === "declaration_preview") {
        const required = a.required || [];
        setTimeout(() => { void runDeclarationPreview(required); }, 0);
      } else if (a.type === "declaration_confirm") {
        const expect = Number(a.expectStep) || 0;
        setTimeout(() => { void runDeclarationConfirm(expect); }, 0);
      } else if (a.type === "reload_page") {
        window.parent.postMessage({ __tlnd: "reloadPage" }, "*");
      } else if (a.type === "declaration_preview_close") {
        void sendToContent({ action: "declarationPreviewClose" });
      } else if (a.type === "press_chip" && a.send) {
        // Công dân chọn nút bằng lời → bấm đúng nút đó (nút còn sống gần nhất) để đi cùng đường
        // với bấm tay (đọc ô trên trang, ngữ cảnh trang…). setTimeout: không chạy lượt hỏi mới
        // ngay trong runActions.
        setTimeout(() => {
          const btn = [...document.querySelectorAll(".chip")]
            .filter((b) => b.dataset.send === a.send && !b.disabled).pop();
          if (!btn) return;
          chipPressByVoice = true;
          btn.click();
        }, 0);
      } else if (a.type === "chip_used" && a.send) {
        document.querySelectorAll(".chip").forEach((b) => {
          if (b.dataset.send !== a.send) return;
          (b.closest(".chips") || b.parentElement)?.querySelectorAll("button")
            .forEach((x) => { x.disabled = true; });
        });
      } else if (a.type === "consent_verbal") {
        markConsentVerbal(!!a.accepted);
      } else if (a.type === "select_result_method") {
        setTimeout(() => { void runSelectResultMethod(a); }, 0);
      } else if (a.type === "liz_commit_watch" || a.type === "liz_commit_check") {
        const source = a.type === "liz_commit_watch" ? "watch" : "manual";
        setTimeout(() => { void runLizCommitWatch(a, source); }, 0);
      } else if (a.type === "liz_commit_tick") {
        setTimeout(() => { void runLizCommitTick(a); }, 0);
      } else if (a.type === "lien_thong_next") {
        setTimeout(() => { void runLienThongMove(a); }, 0);
      } else if (a.type === "lien_thong_result_scan" || a.type === "lien_thong_result_set") {
        setTimeout(() => { void runLienThongResult(a); }, 0);
      } else if (a.type === "lien_thong_submit") {
        setTimeout(() => { void runLienThongSubmit(); }, 0);
      } else if (a.type === "bxd_next") {
        setTimeout(() => { void runBxdMove(a); }, 0);
      } else if (a.type === "bxd_result_scan" || a.type === "bxd_result_set") {
        setTimeout(() => { void runBxdResult(a); }, 0);
      } else if (a.type === "bxd_submit") {
        setTimeout(() => { void runBxdSubmit(); }, 0);
      } else if (a.type === "bca_submit") {
        setTimeout(() => { void runBcaSubmit(a); }, 0);
      } else if (a.type === "lc_result_scan" || a.type === "lc_result_set") {
        setTimeout(() => { void runLcResult(a); }, 0);
      } else if (a.type === "lc_next") {
        setTimeout(() => { void runLcNext(); }, 0);
      } else if (a.type === "bn_tab") {
        setTimeout(() => { void runBnTab(a); }, 0);
      } else if (a.type === "bn_account_save") {
        setTimeout(() => { void runBnAccountSave(); }, 0);
      } else if (a.type === "bn_agency") {
        setTimeout(() => { void runBnAgency(a); }, 0);
      } else if (a.type === "bn_result") {
        setTimeout(() => { void runBnResult(a); }, 0);
      } else if (a.type === "bn_submit") {
        setTimeout(() => { void runBnSubmit(); }, 0);
      } else if (a.type === "attach_authorization_doc") {
        setTimeout(() => { void runAttachAuthorizationDoc(a); }, 0);
      } else if (a.type === "wallet_list") {
        setTimeout(() => { void runWalletList(a); }, 0);
      } else if (a.type === "dvc_rating_scan") {
        setTimeout(() => { void runDvcRatingScan(a); }, 0);
      } else if (a.type === "dvc_rating_apply") {
        // Chọn mức bằng lời / nút "cho tất cả": bấm lần lượt trên trang như khi bấm từng dòng của thẻ.
        const level = String(a.level || "");
        (Array.isArray(a.items) ? a.items : []).forEach((no) => enqueueDvcRating(dvcRatingView, String(no), level));
      } else if (a.type === "dvc_rating_end") {
        closeDvcRatingView();
        void writeDvcRatingPending(null);
      } else if (a.type === "wallet_read") {
        setTimeout(() => { void runWalletRead(a); }, 0);
      } else if (a.type === "save_owner_profile") {
        setTimeout(() => { void runSaveOwnerProfile(); }, 0);
      } else if (a.type === "fill_owner_fields" && Array.isArray(a.fields)) {
        pipeDone();
        setStatus("Đang điền thông tin chủ hồ sơ…");
        const traceId = `owner-${Date.now().toString(36)}`;
        console.log("[TLND-OwnerFill][sidebar] send", {
          traceId,
          fields: a.fields.map((field) => ({
            key: field.key || field.name || field.label || "?",
            comp: field.comp || "",
            hasValue: field.value !== null && field.value !== undefined && field.value !== "",
          })),
        });
        const res = await sendToContent({
          action: "fillOwnerFields", fields: a.fields, traceId,
        });
        console.log("[TLND-OwnerFill][sidebar] response", { traceId, res });
        setStatus("");
        if (res?.error) addBotMd(`⚠️ ${res.error}`);
        const noFrameError = !res ? "Không tìm thấy frame chứa các ô Thông tin chủ hồ sơ." : "";
        const report = {
          filled: res?.filled || 0,
          kept: res?.kept || 0,
          filledLabels: res?.filledLabels || [],
          keptLabels: res?.keptLabels || [],
          notFound: res?.notFound || [],
          errors: res?.errors || (res?.error ? [res.error] : (noFrameError ? [noFrameError] : [])),
        };
        ask(`__action:owner_fill_report:${JSON.stringify(report)}`, "system");
      } else if (a.type === "fill_fields" && Array.isArray(a.fields)) {
        pipeDone(); // dữ liệu về tới nơi — card tiến trình chốt ✓ dù WS có rớt
        if ($steps?.dataset.state === "running") await waitReplyTts(8000);
        setStatus("Đang điền form…");
        // Cổng Bộ Công an: ô cam kết đã tích từ lượt trước thì bỏ tích — điền lại là dữ liệu mới, công dân phải cam đoan
        // lại (BE hiện lại nút tích ô sau lượt điền). Trợ lý bỏ tích nên bộ theo dõi ô không báo "công dân tự bỏ tích".
        if (a.fieldReview?.commitId || a.fieldReview?.commitLabel) {
          await sendToContent({
            action: "tickCommitBox", id: a.fieldReview.commitId || "", label: a.fieldReview.commitLabel || "",
            checked: false,
          });
        }
        const secondPassId = String(a.secondPass?.requestId || "");
        const res = await sendFillWithRetry({
          action: "fillFields", fields: a.fields, toolAccount: a.toolAccount || null,
          formSnapshot: a.formSnapshot || null,
          // Cổng Bắc Ninh: tab chứa các ô của lượt điền này (khối người ủy quyền / đơn đăng ký).
          bnTab: a.bnTab || "",
          // Có điền đợt 2 thì chụp form sau khi đợt 2 ghi xong, để ảnh là giá trị trợ lý điền cuối cùng.
          deferSnapshot: !!secondPassId,
        });
        // Đợt 2 ghi xong mới đếm ô / báo fill_report, nên bước bổ sung ô và đính kèm phía sau thấy giá trị cuối.
        if (secondPassId && !res?.error) await applySecondPass(secondPassId, a.fields, a.formSnapshot || null);
        setStatus("");
        if (res?.error) addBotMd(`⚠️ ${res.error}`);
        // Luồng bản 2: BE nói kết quả điền ở khung riêng theo số ô cổng đang hiện → không vẽ chú giải đếm từ payload.
        if (!a.noLegend) renderFillLegend(a.fields, res);
        // Báo BE kết quả điền THẬT (engine trả {filled, notFound, errors}) → bot sang rà soát.
        const report = { filled: res?.filled || 0, notFound: res?.notFound || [], errors: res?.errors || [] };
        if (a.fieldReview) {
          // Tô lại từng ô theo 3 màu (xanh / cam / đỏ) và đếm, để BE mời bổ sung ô còn trống.
          // Gửi nguyên bộ quy tắc ô của thủ tục (required, noAsk, zeroIsEmpty…) để thêm quy tắc không phải sửa sidebar.
          const marked = await sendToContent({ ...a.fieldReview, action: "fieldReviewMark" });
          if (marked?.stats) report.review = marked.stats;
          // Không bộ đọc ô nào trả lời (script mới chưa nạp vào tab: phải Tải lại extension + F5) → BE nhắc tải lại.
          else report.reviewMissing = true;
        }
        ask(`__action:fill_report:${JSON.stringify(report)}`, "system");
      } else if (a.type === "pipeline_steps") {
        renderStepsCard(a);
      } else if (a.type === "field_review_next") {
        // Điền ô vừa trả lời (nếu có), tìm ô trống kế tiếp, đưa con trỏ tới đó rồi báo BE hỏi ô đó.
        setStatus("Đang tìm ô còn trống…");
        const res = await sendToContent({ ...a, action: "fieldReviewNext" });
        setStatus("");
        ask(`__event:field_review_focus:${JSON.stringify(res?.ok ? res : { field: null })}`, "system");
      } else if (a.type === "field_review_stop") {
        void sendToContent({ action: "fieldReviewStop" });
      } else if (a.type === "select_agency") {
        // Cổng React mới: engine content/portal-dvc.js chọn Tỉnh/Xã + bấm "Đồng ý".
        // Không chụp trạng thái đăng nhập trước khi bấm: phiên trên DVCQG không chứng minh
        // cổng đích sẽ bỏ qua SSO. Watcher sẽ đọc chính trang đích để quyết định tiếp.
        setStatus("Đang chọn cơ quan thực hiện…");
        const res = await sendToContent({
          action: "selectAgency",
          province: a.province,
          ward: a.ward,
          // Cổng bộ ngành (GD&ĐT...): chuyển toggle "Sở" (không chọn sở cụ thể) rồi Đồng ý.
          soMode: a.soMode === true,
          // Gạt "Sở" xong chọn lại đúng cơ quan này ở ô thứ hai (vd Chi cục ATTP Đà Nẵng); rỗng = giữ Sở điền sẵn.
          soAgency: a.soAgency || "",
          // Trang kết quả nhiều thẻ mà thẻ đầu là cấp Sở: bấm "Nộp trực tuyến" ở thẻ có chữ này.
          cardIncludes: a.cardIncludes || "",
          // Thủ tục nộp thẳng (agencyDirectSubmit, vd 1.001194): không chọn Tỉnh/Xã, bấm "Nộp hồ sơ" → "Nộp trực tuyến".
          direct: a.direct === true,
        });
        const movedOn = !res?.ok && res?.code !== "card_not_found" && await agencyPageMovedOn();
        setStatus("");
        if (res?.ok) ask("__event:agency_selected", "system");
        // Tỉnh/xã đã chọn xong, chỉ thiếu thẻ đúng → câu riêng (bấm đúng thẻ), không phải
        // "chọn tay tỉnh/xã" như lỗi chọn cơ quan thường.
        else if (res?.code === "card_not_found") ask(`__event:agency_card_missing:${res.error || ""}`, "system");
        // Cổng đã sang trang kê khai / đăng nhập dù content không kịp trả lời → im lặng, watcher
        // gửi page_status của trang mới. Báo agency_failed ở đây là nhắc chọn tay trong khi đã vào form.
        else if (!movedOn) ask(`__event:agency_failed:${res?.error || "trang chưa sẵn sàng"}`, "system");
      } else if (a.type === "bca_tthc_submit") {
        // Trang thủ tục cổng Bộ Công an (/bocongan/bothutuc/tthc): bấm "Nộp hồ sơ" (a.bca-search-btn) sang trang chọn
        // trường hợp hồ sơ. Thành công thì im — watcher báo trang mới; lỗi thì BE dặn công dân bấm tay.
        setStatus("Đang bấm Nộp hồ sơ trên Cổng DVC Bộ Công an…");
        const res = await sendToContent({ action: "bcaTthcSubmit", code: a.code || "" });
        setStatus("");
        if (!res?.ok) ask(`__event:bca_tthc_failed:${res?.error || "trang chưa sẵn sàng"}`, "system");
      } else if (a.type === "bca_nth_submit") {
        // Trang xác nhận eForm Nth Bộ Công an: soát Mã xác nhận + ô chịu trách nhiệm rồi bấm "Nộp hồ sơ" của cổng. Báo lại
        // mọi kết quả (thiếu mã / chưa tích / cổng báo lỗi); trang không trả lời = script chưa nạp → BE dặn bấm tay.
        setStatus("Đang nộp hồ sơ…");
        const res = await sendToContent({ action: "bcaNthSubmit" });
        let movedOn = false;
        if (!res) {
          // Không ai trả lời: cổng đã nhận và chuyển trang (script trang cũ mất theo) thì im — watcher báo trang mới;
          // còn đứng ở trang xác nhận thì đúng là script chưa nạp → BE dặn công dân bấm tay.
          for (let i = 0; i < 6; i += 1) {
            const c = await readPageContext();
            if (c?.ok && pageSignal(c)) {
              movedOn = !c.bcaConfirmPage;
              break;
            }
            await new Promise((r) => setTimeout(r, 800));
          }
        }
        setStatus("");
        if (!movedOn) {
          await ask(`__action:bca_nth_submit_report:${JSON.stringify({
            clicked: !!res?.clicked, missing: res?.missing || [], confirm: !!res?.confirm,
            message: res?.message || res?.error || "", noEngine: !res,
          })}`, "system");
        }
      } else if (a.type === "pick_province_row") {
        // Cổng tỉnh (thủ tục đặc thù): bấm "Nộp hồ sơ" ở đúng dòng bảng thủ tục. Thành công thì im — cổng mở modal
        // Thông tin chung / dialog đăng nhập, watcher báo trạng thái mới. Không thấy dòng đúng thì BE dặn bấm tay.
        setStatus("Đang chọn đúng thủ tục trên cổng tỉnh…");
        const res = await sendToContent({
          action: "pickProvinceRow",
          rowIncludes: a.rowIncludes || "",
          rowIndex: Number(a.rowIndex) || 0,
        });
        setStatus("");
        if (!res?.ok) ask(`__event:province_row_failed:${res?.error || "trang chưa sẵn sàng"}`, "system");
      } else if (a.type === "fill_bca_agency") {
        // Cổng DVC Bộ Công an: content.js chọn Tỉnh → Xã ở khối "Cơ quan thực hiện". Báo lại cả khi lỗi
        // (BE mời chọn lại hoặc tự chọn trên trang).
        setStatus("Đang chọn cơ quan thực hiện…");
        const res = await sendToContent({ action: "fillBcaAgency", province: a.province, ward: a.ward });
        setStatus("");
        ask(`__event:bca_agency_result:${JSON.stringify(res || { ok: false, error: "no_response" })}`, "system");
      } else if (a.type === "bca_select_case") {
        // Cổng DVC Bộ Công an: chọn ô "Trường hợp" công dân vừa bấm (sau bước cơ quan). Báo lại cả khi lỗi — BE dặn chọn tay.
        setStatus("Đang chọn trường hợp…");
        const res = await sendToContent({ action: "bcaSelectCase", id: a.id || "", label: a.label || "" });
        setStatus("");
        ask(`__event:bca_case_result:${JSON.stringify(res || { ok: false, error: "no_response" })}`, "system");
      } else if (a.type === "tick_commit" && (a.id || a.label)) {
        // Nút cam "Tôi xin chịu trách nhiệm…": content.js tích ô cam kết theo id (không có id / không thấy id thì theo
        // nhãn — trang căn cước), báo lại để BE hiện nút Nộp hồ sơ.
        const res = await sendToContent({ action: "tickCommitBox", id: a.id, label: a.label || "" });
        ask(`__event:commit_result:${JSON.stringify({ ok: res?.ok === true, error: res?.error || "" })}`, "system");
      } else if (a.type === "fill_agency_plan" && Array.isArray(a.plan)) {
        // Liên thông khai sinh: engine content/fill-angular.js điền hộ khối chọn cơ quan
        // (loại khai sinh, tỉnh/xã, trường hợp, tick "Cùng địa bàn") theo plan từ BE. KHÁC
        // select_agency (cổng React) — đây là Angular Material, KHÔNG tự bấm "Chuyển bước tiếp
        // theo" (để người dân rà lại). Chỉ báo BE khi LỖI (BE dặn chọn tay); thành công thì im.
        setStatus("Đang chọn cơ quan thực hiện…");
        const res = await sendToContent({ action: "fillAgencyByPlan", fields: a.plan });
        if (res?.ok) {
          setStatus("Đã chọn cơ quan xong ✓");
          setTimeout(() => setStatus(""), 4000);
        } else {
          setStatus("");
          ask(`__event:agency_failed:${res?.error || "trang chưa sẵn sàng"}`, "system");
        }
      } else if (a.type === "confirm_info_modal") {
        // Modal "Thông tin chung": chọn đúng Đối tượng thực hiện do backend cấp rồi mới
        // bấm Xác nhận. Quá 3 lần vẫn lỗi → nhờ công dân chọn tay, không submit sai lựa chọn.
        setStatus("Đang xác nhận thông tin chung của hồ sơ…");
        infoModalTries += 1;
        const res = await sendToContent({
          action: "confirmInfoModal",
          executionSubject: a.executionSubject || null,
          infoFields: a.infoFields || null,
          // Cổng tỉnh: ô còn trống (Đơn vị tiếp nhận…) lấy lựa chọn đầu kể cả khi BE không gửi ô nào để chọn.
          fillEmpty: a.fillEmpty === true,
        });
        // Trang báo modal ĐÃ ĐÓNG (content chờ cổng nhận Xác nhận) → báo trạng thái trang ngay, không đợi nhịp
        // watcher; mở lại hạn mức cho lần modal sau. Chưa đóng (bản content cũ / lỗi) thì chờ một nhịp như trước.
        if (res?.closed) infoModalTries = 0;
        else await new Promise((r) => setTimeout(r, 1200));
        setStatus("");
        if (!res?.ok) {
          console.warn("[TLND-InfoModal][sidebar]", {
            attempt: infoModalTries,
            executionSubject: a.executionSubject || null,
            error: res?.error || "Không nhận được phản hồi từ trang",
          });
          if (infoModalTries <= 3) sendPageStatus();
          else {
            setStatus(a.infoFields
              ? "⚠️ Công dân chọn nốt các ô trong Thông tin chung rồi bấm Xác nhận giúp tôi ạ."
              : "⚠️ Công dân chọn Đối tượng thực hiện rồi bấm Xác nhận giúp tôi ạ.", true);
            setTimeout(() => setStatus(""), 5000);
          }
        } else if (infoModalTries <= 3) {
          sendPageStatus();
        } else {
          setStatus("⚠️ Công dân bấm nút Xác nhận trên trang giúp tôi ạ.", true);
          setTimeout(() => setStatus(""), 4000);
        }
      } else if (a.type === "attach_plan" && Array.isArray(a.attachments)) {
        await runAttachPlan(a);
      } else if (a.type === "show_qr") {
        uploadAutoRunSid = ""; // QR: ảnh về lần lượt từ điện thoại — không tự chốt theo đợt
        setUploadSession(a.session_id);
        renderQrCard(a);
        subscribeUploadSession(a.session_id);
      } else if (a.type === "resume_upload_session" && a.session_id) {
        // Điều chỉnh giấy tờ: dựng ngay checklist của CHÍNH phiên cũ. QR/Scan chỉ là
        // lựa chọn thêm tệp; công dân có thể chỉ xóa rồi bấm hoàn tất điều chỉnh.
        uploadAutoRunSid = "";
        const snapshotPromise = setUploadSession(a.session_id);
        subscribeUploadSession(a.session_id);
        await snapshotPromise;
      } else if (a.type === "pick_files" && a.session_id) {
        // Scan tại quầy: ưu tiên MÁY QUÉT (scan-bridge) — file quét ra tự vào cùng phiên upload,
        // không cần bấm. Nếu máy CHƯA cài agent (không kết nối trong ~1.5s) thì mở hộp chọn tệp
        // như cũ để vẫn dùng được. Agent đã kết nối sẵn (nối từ chặng trước) → bỏ qua hộp chọn.
        uploadAutoRunSid = a.auto_run === true ? a.session_id : "";
        setUploadSession(a.session_id);
        subscribeUploadSession(a.session_id);
        connectScanAgent();
        // Thẻ hướng dẫn đã dựng lúc chọn "Scan tại quầy" (renderDocOptions) — ở trên checklist.
        renderScanGuideCard(); // guard scanGuideShown → no-op nếu đã dựng; cứu ca khôi phục phiên
        if (scanPickerTimer) clearTimeout(scanPickerTimer);
        if (scanAgentConnected) { /* đang theo dõi máy quét → không bật hộp chọn tệp */ }
        else scanPickerTimer = setTimeout(() => {
          scanPickerTimer = null;
          if (!scanAgentConnected) $fileInput?.click();
        }, 1500);
      } else if (a.type === "update_docs_done_chip" && a.label) {
        updateDocsDoneChipLabel(a.label, a.labelHmong);
      } else if (a.type === "collapse_after_tts") {
        /* Thu gọn panel sau khi đọc xong — đã xử lý trong renderReply (onDone của TTS). */
      } else if (a.type === "await_logout_choice") {
        // Cổng đã xác nhận nộp thành công: giữ trang nguyên trạng để cán bộ chọn giữ phiên
        // hay logout. Deadline được lưu theo tab để reload sidebar không làm mất bộ đếm.
        const delayMs = Math.max(0, Math.min(Number(a.delay_ms) || 120000, 10 * 60 * 1000));
        submittedReported = true;
        if (watcherTimer) { clearInterval(watcherTimer); watcherTimer = null; }
        // Event submitted trùng chỉ dùng để nối lại runtime đã mất; không được cộng lại
        // hai phút hoặc ghi đè fingerprint của đúng công dân đang chờ lựa chọn.
        if (["pending", "deciding"].includes(completionLogoutState?.phase)) continue;
        await beginCompletionLogoutWait(delayMs, null, a.warning && typeof a.warning === "object" ? a.warning : null);
      } else if (a.type === "logout_citizen") {
        await resolveCompletionLogout("chosen_logout");
        returnToStart("completed");
      } else if (a.type === "continue_dossiers") {
        await resolveCompletionLogout("chosen_continue");
        returnToStart("continue");
      } else if (a.type === "fill_mae_agency") {
        // Cổng Bộ NN&MT: engine content/portal-mae.js điền Tỉnh + Sở + Trường hợp giải quyết
        // rồi bấm "Đồng ý và tiếp tục". Thành công thì SPA tự chuyển trang kê khai — im lặng
        // để watcher đọc page_status; chỉ báo BE khi LỖI (BE dặn chọn tay).
        setStatus("Đang chọn cơ quan và trường hợp giải quyết…");
        const res = await sendToContent({
          action: "fillMaeAgency",
          province: a.province || "",
          agency: a.agency || "",
          // agencyLevel "ward": hộp thoại chọn Tỉnh + Phường/Xã (thủ tục giải quyết ở cấp xã)
          // thay vì radio "Sở/Ban ngành".
          ward: a.ward || "",
          agencyLevel: a.agencyLevel || "",
          variant: a.variant || "",
          variantMatch: a.variantMatch || "",
          variantAvoid: a.variantAvoid || "",
          // Ô "Cấp thực hiện" (cổng iGate tỉnh) — chọn trước ô đơn vị.
          levelExact: a.levelExact || "",
          // Hộp thoại Bộ Xây dựng: nhãn NGUYÊN VĂN công dân đã chọn trên thẻ mae_dialog_choice.
          agencyExact: a.agencyExact || "",
          // Ô "Chi nhánh tiếp nhận hồ sơ" (một số Sở trên cổng Bộ Y tế).
          branchExact: a.branchExact || "",
          processExact: a.processExact || "",
          // Trang chọn cơ quan không có ô "Trường hợp giải quyết" → engine khỏi chờ ô đó.
          noProcess: a.noProcess === true,
          // Ô trường hợp hiện sau khi chọn đơn vị: từ 2 trường hợp thì engine dừng trước Đồng ý (needProcess).
          askProcess: a.askProcess === true,
        });
        if (res?.ok && res.needProcess) {
          // Gửi lại lựa chọn vừa đọc để BE hỏi trường hợp; bỏ bộ nhớ đọc cũ (chưa có ô trường hợp).
          setStatus("");
          maeDialogRead = { url: "", at: 0, data: null };
          const o = res.options || {};
          const fresh = { agency: o.agency || null, branch: o.branch || null, process: o.process || null };
          setTimeout(() => ask(`__event:mae_dialog_reread:${JSON.stringify(fresh)}`, "system"), 0);
        } else if (res?.ok) {
          setStatus("Đã chọn cơ quan và trường hợp xong ✓");
          setTimeout(() => setStatus(""), 4000);
        } else {
          setStatus("");
          ask(`__event:mae_agency_failed:${res?.error || "trang chưa sẵn sàng"}`, "system");
        }
      } else if (a.type === "procedure_guide") {
        // Thẻ QR hướng dẫn đã vẽ trong renderReply (trước câu xác nhận) — không còn việc gì ở đây.
      } else {
        console.warn("[TLND] action chưa hỗ trợ:", a.type);
      }
    }
  }

  // ── Header: thu gọn / đóng / TTS mute / cuộc trò chuyện mới ──
  // Màn login che header nên có cặp nút riêng — chung một hành vi thu gọn/đóng.
  const minimizePanel = () => window.parent.postMessage({ __tlnd: "minimizePanel" }, "*");
  const restorePanel = () => window.parent.postMessage({ __tlnd: "restorePanel" }, "*");
  const closePanel = () => window.parent.postMessage({ __tlnd: "closePanel" }, "*");
  if (EMBEDDED) {
    document.getElementById("close-btn")?.addEventListener("click", closePanel);
    document.getElementById("login-close-btn")?.addEventListener("click", closePanel);
  } else {
    // Khung bên do trình duyệt sở hữu: đóng/thu gọn là việc của nó. Để nút ở đó mà
    // bấm không ăn gì còn tệ hơn không có nút.
    for (const id of ["close-btn", "login-close-btn"]) {
      const b = document.getElementById(id);
      if (b) b.hidden = true;
    }
    // Giữ một port tới background suốt đời khung bên: port đứt = khung đã đóng → background báo
    // content.js hiện lại nút tròn. Chrome dọn service worker cũng làm đứt port trong khi khung vẫn
    // mở → tự nối lại để background dựng lại trạng thái "đang mở".
    const noiKhungBen = () => {
      if (!TAB_ID || !chrome.runtime?.id) return; // extension vừa được nạp lại — dừng hẳn
      try {
        const port = chrome.runtime.connect({ name: `tlnd-khung-ben:${TAB_ID}` });
        port.onDisconnect.addListener(() => {
          void chrome.runtime.lastError;
          setTimeout(noiKhungBen, 1000);
        });
      } catch (_) { setTimeout(noiKhungBen, 3000); }
    };
    noiKhungBen();
  }

  function showStartScreen() {
    stopIdleTracking();
    document.body.classList.add("start-mode");
    // Màn bắt đầu = lượt công dân mới: không thừa hưởng Rảnh tay của lượt trước (nói để bắt đầu thì tự bật lại).
    if (handsfree) setHandsfree(false);
    $startScreen.hidden = false;
    $startBtn.disabled = false;
    $subtitle.textContent = "Sẵn sàng hỗ trợ công dân";
  }

  function showChatScreen(activityAt = Date.now()) {
    document.body.classList.remove("start-mode");
    $startScreen.hidden = true;
    $subtitle.textContent = "Hỗ trợ thủ tục hành chính công";
    startIdleTracking(activityAt);
  }

  // Mỗi lượt dọn có hạn chờ: background hoặc một tab cổng không trả lời thì lượt đó coi như hỏng
  // để còn thử lại và còn điều hướng — chờ mãi là trang đứng nguyên đăng nhập của công dân.
  const CITIZEN_CLEANUP_ATTEMPTS = 3;
  const CITIZEN_CLEANUP_TIMEOUT_MS = 20000;
  const CITIZEN_NAVIGATE_TIMEOUT_MS = 3000;
  function resolveWithin(promise, ms) {
    return new Promise((resolve) => {
      const timer = setTimeout(() => resolve(null), ms);
      promise.then((value) => { clearTimeout(timer); resolve(value); }, () => { clearTimeout(timer); resolve(null); });
    });
  }

  // Xóa phiên đăng nhập của công dân rồi đưa trang về DVCQG cho lượt tiếp theo.
  // Tách khỏi returnToStart và gọi trong finally: đây là việc KHÔNG được phép lỡ — lỡ một lần
  // là công dân sau ngồi vào máy còn nguyên đăng nhập của người trước. Trước đây khối này nằm
  // CUỐI một try…finally không có catch, nên bất kỳ bước dọn nào ở trên ném lỗi là nó bị bỏ
  // qua hoàn toàn, không một dòng cảnh báo.
  async function clearCitizenSessionAndGoHome(dossierId = "") {
    let cookieCleanup = null;
    for (let attempt = 1; attempt <= CITIZEN_CLEANUP_ATTEMPTS; attempt += 1) {
      cookieCleanup = await resolveWithin(
        sendToBackground({ action: "clearCitizenDvcCookies", tabId: TAB_ID, principal: endedCitizenPrincipal }),
        CITIZEN_CLEANUP_TIMEOUT_MS,
      );
      if (cookieCleanup?.ok) break;
      console.warn(`[TLND] Chưa xóa hết phiên công dân (lần ${attempt}/${CITIZEN_CLEANUP_ATTEMPTS})`, {
        timedOut: !cookieCleanup,
        found: Number(cookieCleanup?.found) || 0,
        removed: Number(cookieCleanup?.removed) || 0,
        failed: Number(cookieCleanup?.failed) || 0,
        failedQueries: Number(cookieCleanup?.failedQueries) || 0,
        storageCleared: cookieCleanup?.storageCleared === true,
        storageError: cookieCleanup?.storageError || "",
        failedTabs: Number(cookieCleanup?.failedTabs) || 0,
        leftSession: Number(cookieCleanup?.leftSession) || 0,
      });
      if (attempt < CITIZEN_CLEANUP_ATTEMPTS) await new Promise((resolve) => setTimeout(resolve, 1000));
    }
    // Kết quả lượt cuối theo từng cổng vào nhật ký hồ sơ (không phản hồi thì danh sách rỗng).
    endedCitizenPrincipal = "";
    // Miền giữ lại vì tab khác đang là phiên người sau → thêm dòng có keptReason để theo dõi trên BE.
    const keptPortals = (Array.isArray(cookieCleanup?.kept) ? cookieCleanup.kept : [])
      .map((k) => ({ host: k.host, found: 0, removed: 0, left: 0, keptReason: k.reason }));
    if (keptPortals.length) console.info("[TLND] Không xóa phiên ở miền tab khác đang đăng nhập:", cookieCleanup.kept);
    void api.reportDossierEvent(dossierId, "logout_result",
      [...(Array.isArray(cookieCleanup?.portals) ? cookieCleanup.portals : []), ...keptPortals]);
    if (!cookieCleanup?.ok) {
      setStatus("⚠️ Chưa xóa hết phiên đăng nhập DVC/VNeID/Bộ Tư pháp. Cán bộ vui lòng kiểm tra trước khi tiếp nhận công dân tiếp theo.", true);
    } else {
      console.log(
        `[TLND] Đã xóa ${Number(cookieCleanup.removed) || 0} cookie và dữ liệu phiên web trên `
        + `${Number(cookieCleanup.clearedTabs) || 0} tab công dân.`,
      );
    }
    // Kiosk: app kiosk tự bắt trang nộp thành công (ghi nhận hồ sơ cho kiosk), tự xoá phiên công dân rồi đưa màn hình về
    // trang của nó. Điều hướng sang trang chủ DVC ở đây là kéo kiosk ra khỏi luồng của app.
    if (KIOSK) return;
    // Dọn xong (hoặc đã hết lượt thử) mới điều hướng CHÍNH tab đang làm thủ tục — dọn hỏng vẫn
    // phải rời trang cổng đang hiện thông tin công dân. Action navigate đã phản hồi trước khi
    // location.assign nên không làm đóng message channel.
    const navigation = await resolveWithin(
      sendToContent({ action: "navigate", url: DVC_HOME_URL }),
      CITIZEN_NAVIGATE_TIMEOUT_MS,
    );
    if (navigation?.ok) return;
    // Content script của trang không trả lời (trang treo, chưa nạp, bản cũ còn sót) → đổi URL tab
    // từ phía extension.
    const tabNav = await resolveWithin(
      chrome.tabs.update(Number(TAB_ID), { url: DVC_HOME_URL }).then(() => true),
      CITIZEN_NAVIGATE_TIMEOUT_MS,
    );
    if (!tabNav) {
      console.warn("[TLND] Không thể tự trở về trang chủ DVCQG", navigation);
      setStatus("⚠️ Không thể tự trở về trang chủ Dịch vụ công Quốc gia. Công dân vui lòng mở trang chủ giúp tôi ạ.", true);
    }
  }

  // Một đường dọn phiên dùng chung cho: hoàn thành, timeout và nút Trò chuyện mới.
  // procedureKey: công dân NÓI tên thủ tục khác giữa chừng → phiên mới tự chọn luôn thủ tục đó.
  async function returnToStart(reason = "manual", { procedureKey = "" } = {}) {
    if (endingSession) return;
    if (busy) { pendingReturnReason = reason; pendingReturnProcedure = procedureKey; return; }
    endingSession = true;
    // Mã hồ sơ = conversation id; giữ lại trước khi xóa conversation để ghi kết quả xóa phiên vào đúng hồ sơ.
    const endedDossierId = api.conversationId || "";
    try {
      // "new_procedure" (Chọn/Làm thủ tục khác): công dân vẫn ở quầy, chỉ đổi thủ tục → mở thẳng
      // danh sách thủ tục, không về màn giới thiệu, không đưa trang cổng về trang chủ.
      const shouldOpenProcedurePicker = reason === "continue" || reason === "new_procedure";
      stopCompletionLogoutRuntime();
      completionLogoutState = null;
      await writeCompletionLogoutState(null);
      stopIdleTracking();
      huongDanDaHien = "";
      stopVoice?.();
      stopReplyTts();
      setHandsfree?.(false);
      if (completionReturnTimer) { clearTimeout(completionReturnTimer); completionReturnTimer = null; }
      if (watcherTimer) { clearInterval(watcherTimer); watcherTimer = null; }
      stopUploadSubscription();
      // HkdOnline là WebForms full-postback và có state machine sống qua reload. Dọn nó
      // trước khi xóa conversation để phiên cũ không tự điền tiếp sau "Trò chuyện mới".
      await sendToContent({ action: "clearBusinessRegistrationState" });
      // Cổng hộ tịch mới nộp xong không chuyển trang: content script giữ dấu toast "Gửi hồ sơ thành công" tới khi
      // sidebar báo nhận. Hồ sơ trước được nhận qua cú bấm nộp thì dấu còn đó → hồ sơ kế tiếp trên cùng trang đọc
      // phải và nhảy thẳng sang "Hoàn thành". Xoá dấu trước khi mở hồ sơ mới.
      await sendToContent({ action: "ackSubmitToast" });
      resetUploadFileListState();
      // Công dân MỚI: nâng mốc watermark (chặn kéo lại giấy người trước) + ngắt máy quét để
      // chặng sau nối lại sạch.
      bumpScanWatermark();
      disconnectScanAgent();
      // Lý do kết thúc đi kèm để BE đóng sổ hồ sơ dở dang đúng nguyên nhân.
      // Đổi tài khoản: token đang cầm là của tài khoản MỚI, BE từ chối xoá phiên của tài khoản
      // cũ (403) → chỉ bỏ con trỏ, phiên cũ để TTL 24h tự dọn.
      clientLog("session_end", { reason: String(reason || "manual") });
      await flushClientLog();
      if (reason === "account_switch") api.conversationId = null;
      else await api.deleteConversation(reason || "manual");
      await clearJourney();
      await writeActiveSplit(null);
      $messages.innerHTML = "";
      pipeStop();
      $pipe = null; // node đã bị xoá cùng $messages — bỏ tham chiếu để card mới dựng lại được
      uploadSid = null;
      $docProgress = null;
      $docsDoneChip = null;
      docsReceived = false;
      lastState = "";
      lastReplyData = null;
      lastPageSig = "";
      fallbackChipShown = false;
      submittedReported = false;
      infoModalTries = 0; // hạn mức 3 lần xác nhận modal tính theo từng hồ sơ, không theo cả phiên sidebar
      pendingReturnReason = "";
      pendingReturnProcedure = "";
      if (shouldOpenProcedurePicker) {
        // “Không, nộp thêm hồ sơ” và “Trò chuyện mới” trong lúc chờ logout đều giữ
        // nguyên VNeID/trang thành công, nhưng phải mở ngay một conversation sạch để
        // cán bộ chọn thủ tục tiếp theo — không bắt quay qua màn giới thiệu.
        showChatScreen(Date.now());
        await ask("", "system");
        if (procedureKey) await ask(`__action:pick_procedure:${JSON.stringify({ key: procedureKey })}`, "system");
        else showProcedurePicker();
      } else {
        showStartScreen();
      }
      // "Trò chuyện mới" THỦ CÔNG: đưa CẢ trang web về trang chủ DVCQG cho lượt công dân mới
      // (không chỉ màn bắt đầu của sidebar). Đang ở trang chủ rồi thì thôi (navigate = reload
      // thừa); hết 20 phút (idle) giữ nguyên trang; "completed" điều hướng ở finally bên dưới.
      const alreadyOnDvcHome = START_FRESH_ON_DVC_HOME;
      // Kiosk: trang chủ là màn chọn thủ tục của app kiosk (khác nhau theo tỉnh, trợ lý không biết địa chỉ) — giữ nguyên
      // trang, lời chào kế tiếp nhắc công dân bấm nút Trang chủ của kiosk.
      if (reason === "manual" && KIOSK) {
        kioskNhacTrangChu = true;
        // Hồ sơ vừa bỏ vẫn nằm trên trang: lời chào kế tiếp và nhịp dò trang không mời đi tiếp đúng hồ sơ đó. Tải lại
        // trang (sidebar dựng mới) thì mời lại như thường.
        kioskBoQuaHoSoMoSan = true;
        resumeProbeSig = resumeSig(await sendToContent({ action: "getPageContext" }));
      } else if (reason === "manual" && !alreadyOnDvcHome) {
        const homeNav = await sendToContent({ action: "navigate", url: DVC_HOME_URL });
        if (!homeNav?.ok) {
          console.warn("[TLND] Không thể tự trở về trang chủ DVCQG", homeNav);
          setStatus("⚠️ Không thể tự trở về trang chủ Dịch vụ công Quốc gia. Công dân vui lòng mở trang chủ giúp tôi ạ.", true);
        }
      }
    } catch (error) {
      // Không nuốt im: returnToStart được gọi không await ở nhiều nơi nên lỗi ở đây từng biến
      // thành unhandled rejection lẫn trong console của trang, rất khó lần ra.
      console.error(`[TLND] Lỗi khi kết thúc phiên (reason=${reason})`, error);
    } finally {
      // finally chứ không phải cuối thân try: một bước dọn ở trên ném lỗi cũng KHÔNG được
      // phép làm lỡ việc xóa phiên công dân. Vẫn giữ đúng thứ tự "dọn phiên rồi mới điều
      // hướng" vì cả hai nằm trong clearCitizenSessionAndGoHome.
      if (reason === "completed") {
        try {
          await clearCitizenSessionAndGoHome(endedDossierId);
        } catch (error) {
          console.error("[TLND] Lỗi khi xóa phiên công dân", error);
          setStatus("⚠️ Chưa xóa được phiên đăng nhập của công dân. Cán bộ vui lòng đăng xuất thủ công trên cổng trước khi tiếp nhận người tiếp theo.", true);
        }
      }
      endingSession = false;
    }
  }

  // 🔄 Trò chuyện mới: kết thúc phiên hiện tại và quay về màn hình bắt đầu.
  // "Trò chuyện mới": công dân mới nhưng cán bộ vẫn ngồi quầy → vào thẳng màn chọn thủ tục, không dừng ở màn giới
  // thiệu và không hiện lại thông báo dữ liệu cá nhân (thông báo vẫn hiện khi bấm Bắt đầu). Trang cổng được đưa về trang chủ nên khung đẩy trang bị dựng
  // lại → nhớ ý định qua storage theo tab (hết hạn sau 60 giây) để lần dựng lại mở tiếp.
  const MO_CHON_THU_TUC_KEY = `tlnd_mo_chon_thu_tuc:${TAB_ID}`;
  async function docCoMoChonThuTuc() {
    try {
      const got = await chrome.storage.local.get(MO_CHON_THU_TUC_KEY);
      await chrome.storage.local.remove(MO_CHON_THU_TUC_KEY);
      return Date.now() - Number(got?.[MO_CHON_THU_TUC_KEY] || 0) < 60000;
    } catch (_) { return false; }
  }
  async function veManBatDau() {
    showStartScreen();
    if (await docCoMoChonThuTuc()) void beginConversation("", { boQuaThongBao: true });
  }
  async function resetConversation() {
    if (busy) return;
    // Trong hai phút chờ logout, "Trò chuyện mới" đồng nghĩa giữ phiên VNeID để nộp tiếp.
    if (completionLogoutState) { await returnToStart("continue"); return; }
    try { await chrome.storage.local.set({ [MO_CHON_THU_TUC_KEY]: Date.now() }); } catch (_) { /* không nhớ được → về màn bắt đầu */ }
    await returnToStart("manual");
    // Khung đẩy trang ngoài trang chủ sẽ bị dựng lại do điều hướng → lần dựng lại (bootChat) mở tiếp. Còn lại (đã ở
    // trang chủ, hoặc khung bên sống xuyên điều hướng) thì mở ngay.
    // Kiosk không điều hướng nên khung không dựng lại → mở ngay.
    if ((KIOSK || !(EMBEDDED && !START_FRESH_ON_DVC_HOME)) && document.body.classList.contains("start-mode")) {
      if (await docCoMoChonThuTuc()) void beginConversation("", { boQuaThongBao: true });
    }
  }
  document.getElementById("reset-btn")?.addEventListener("click", resetConversation);

  async function changeProcedure() {
    if (busy) return;
    openListAfterPicker = true;
    await returnToStart("new_procedure");
  }

  // spoken: câu công dân nói ở màn bắt đầu → gửi luôn làm câu đầu của phiên (BE hiểu "bắt đầu" hay tên thủ
  // tục, kèm thẻ chọn thủ tục) thay vì chào rồi mới xử lý câu nói — tránh hai lời chào chồng nhau.
  // Thông báo bảo vệ dữ liệu cá nhân, chữ do BE gửi trong voice/config. Chỉ mở phiên từ màn bắt đầu mới gọi tới đây,
  // mà màn bắt đầu luôn là lượt công dân mới (lần đầu, Trò chuyện mới, hết giờ, nộp xong) → hiện mỗi lần mở phiên;
  // đổi/làm thủ tục khác cùng công dân đi thẳng vào danh sách thủ tục nên không hiện lại.
  function renderPrivacyNotice(n) {
    const el = (tag, cls, text) => {
      const node = document.createElement(tag);
      if (cls) node.className = cls;
      if (text) node.textContent = text;
      return node;
    };
    document.getElementById("pdp-title").textContent = n.title || "";
    document.getElementById("pdp-sum").replaceChildren(...n.summary.map((text, i) => {
      const li = el("li");
      li.append(el("span", "pdp-n", String(i + 1)), el("span", "", text));
      return li;
    }));
    const items = Array.isArray(n.items) ? n.items : [];
    const nodes = [];
    if (n.detail_title || n.detail_intro) {
      const head = el("p", "pdp-hd", n.detail_title || "");
      if (n.detail_intro) head.append(document.createElement("br"), n.detail_intro);
      nodes.push(head);
    }
    items.forEach((it, i) => {
      const box = el("div");
      const p = el("p");
      p.append(el("span", "pdp-n", `${i + 1}.`), " ");
      if (it.heading) p.append(el("b", "", it.heading), " ");
      if (it.text) p.append(it.text);
      box.append(p);
      if (Array.isArray(it.bullets) && it.bullets.length) {
        const ul = el("ul");
        for (const [label, text] of it.bullets) {
          const li = el("li");
          if (label) li.append(el("b", "", label), " ");
          li.append(text || "");
          ul.append(li);
        }
        box.append(ul);
      }
      nodes.push(box);
    });
    if (n.version_line) nodes.push(el("p", "pdp-ver", n.version_line));
    const $detail = document.getElementById("pdp-detail");
    $detail.replaceChildren(...nodes);
    $detail.hidden = true;
    const $toggle = document.getElementById("pdp-toggle");
    $toggle.hidden = !items.length;
    const syncToggle = () => {
      const open = !$detail.hidden;
      $toggle.textContent = open ? (n.collapse_label || "Thu gọn") : (n.expand_label || "Xem đầy đủ");
      $toggle.setAttribute("aria-expanded", String(open));
    };
    $toggle.onclick = () => {
      $detail.hidden = !$detail.hidden;
      syncToggle();
      if (!$detail.hidden) $detail.scrollIntoView({ block: "start", behavior: "smooth" });
    };
    syncToggle();
    document.getElementById("pdp-ok").textContent = n.ok_label || "Đã hiểu";
  }

  async function showPrivacyNotice() {
    if (!voiceCfgLoaded) await loadVoiceConfig();
    const n = voiceCfg?.privacyNotice;
    if (!Array.isArray(n?.summary) || !n.summary.length) return; // BE cũ không gửi → mở phiên như trước
    renderPrivacyNotice(n);
    const $pdp = document.getElementById("pdp");
    const $ok = document.getElementById("pdp-ok");
    $pdp.hidden = false;
    document.getElementById("pdp-body").scrollTop = 0;
    $ok.focus();
    await new Promise((resolve) => $ok.addEventListener("click", resolve, { once: true }));
    $pdp.hidden = true;
  }

  let beginningConversation = false;
  async function beginConversation(spoken = "", { boQuaThongBao = false } = {}) {
    // Chờ cán bộ bấm xác nhận thông báo có thể kéo dài → chặn lượt bấm/nói "bắt đầu" thứ hai mở phiên trùng.
    if (busy || endingSession || beginningConversation) return;
    beginningConversation = true;
    $startBtn.disabled = true;
    try {
      if (!boQuaThongBao) await showPrivacyNotice();
      showChatScreen(Date.now());
      showStartHeard(""); // lần về màn bắt đầu sau (phiên mới) không còn lời cũ
      markActivity();
      if (spoken) {
        addUserText(spoken, "", true);
        await ask(spoken, "voice");
      } else {
        await ask("", "system"); // chỉ lúc này mới tạo conversation và phát câu chào hiện tại
      }
      showProcedurePicker();
    } finally {
      beginningConversation = false;
      $startBtn.disabled = false;
    }
  }
  $startBtn?.addEventListener("click", () => { void beginConversation(); });

  const TTS_MUTED_KEY = "tlnd_tts_muted";
  const $ttsBtn = document.getElementById("tts-btn");
  let ttsMuted = false;
  function renderTtsBtn() {
    // Nút giờ có icon + nhãn (span) → chỉ đổi từng phần, không xoá cả textContent (mất nhãn).
    const lb = $ttsBtn.querySelector(".tbl");
    $ttsBtn.classList.toggle("muted", ttsMuted);
    // Nhãn theo trạng thái như Figma ("Tắt âm thanh" nền hồng, icon loa gạch đỏ). Bản Mông ghép từ "Tshum" (Tắt) +
    // "Lub suab" (Âm thanh) đã có sẵn trong sidebar.
    if (lb) lb.textContent = ttsMuted ? "Tắt âm thanh" : "Âm thanh";
    const hm = $ttsBtn.querySelector(".tbl-hm");
    if (hm) hm.textContent = ttsMuted ? "Tshum lub suab" : "Lub suab";
    $ttsBtn.title = ttsMuted ? "Đang tắt đọc — bấm để bật" : "Đang bật đọc — bấm để tắt";
  }
  chrome.storage?.local.get([TTS_MUTED_KEY], (res) => { ttsMuted = !!res?.[TTS_MUTED_KEY]; renderTtsBtn(); });
  $ttsBtn?.addEventListener("click", () => {
    ttsMuted = !ttsMuted;
    renderTtsBtn();
    chrome.storage?.local.set({ [TTS_MUTED_KEY]: ttsMuted }, () => void chrome.runtime.lastError);
    if (ttsMuted) replyTtsInFlight = 0;
    window.__hccTTS?.setMuted?.(ttsMuted);
  });

  const soon = (msg) => () => { setStatus(msg); setTimeout(() => setStatus(""), 2500); };
  // Nút 📷: đang có phiên upload → mở lại hộp chọn tệp; chưa có → nhắc chọn cách gửi trong chat.
  document.getElementById("doc-btn")?.addEventListener("click", () => {
    if (uploadSid) $fileInput?.click();
    else soon("📷 Công dân chọn cách cung cấp giấy tờ trong hội thoại trước ạ.")();
  });

  // ══════════════ VOICE (Bước 4 — docs/04) ══════════════
  // Mic chạy trong OFFSCREEN document (iframe bị chặn getUserMedia) — sidebar chỉ gửi lệnh
  // asr-start/asr-stop qua background và nghe asr-event. Cơ chế port từ bản A Bảo (production).
  // tts mặc định TRUE: tin nhắn đầu (khôi phục phiên trên trang mới) thường đến TRƯỚC khi
  // fetch /voice/config xong — nuốt mất câu đọc. Server tắt TTS thì lệnh speak fail êm.
  let voiceCfg = { asr: false, tts: true };
  let voiceListening = false;
  let handsfree = false;
  // Khi card đánh giá bật ghi âm ý kiến: ASR đổ transcript vào ĐÂY (ô ý kiến) thay vì gửi chat.
  // (text, isFinal) => void; null = ASR chạy như bình thường (câu hỏi hội thoại).
  let ratingNoteSink = null;
  // Rảnh tay: CHỈ người dùng mới tắt (nút Rảnh tay, ✕, Cài đặt, nộp xong). Không nghe thấy gì / lỗi mạng chỉ
  // làm mic nghỉ một nhịp, vòng canh ensureMic tự mở lại khi bot đang chờ công dân nói.
  let micErrors = 0;       // lỗi kết nối liên tiếp → chờ lâu dần trước khi mở lại
  let pendingListen = false; // câu hỏi cần nghe ngay (listen_after_tts) mà bot còn đang nói / thao tác
  let micHuyCau = false; // bấm ✕ khung nghe → bỏ câu đang nói dở: partial/final về muộn không đổ vào ô nhập
  let micRetryAt = 0;
  let micStartedAt = 0;
  let micLastEventAt = 0;
  const HANDSFREE_KEY = TAB_ID ? `tlnd_handsfree:${TAB_ID}` : "";
  let BASE_URL = "";
  const $micBtn = document.getElementById("mic-btn");
  const $startMic = document.getElementById("start-mic-btn");
  const START_MIC_LABEL = $startMic?.querySelector(".start-mic-l")?.textContent || "";
  const $startHeard = document.getElementById("start-heard");
  // Màn bắt đầu: hiện lời công dân đang nói (partial nhạt, final đậm); "miss" = mic đóng mà chưa nghe được gì.
  function showStartHeard(text, kind = "final") {
    if (!$startHeard) return;
    $startHeard.hidden = !text;
    $startHeard.textContent = text ? (kind === "miss" ? text : `🎙 ${text}${kind === "partial" ? "…" : ""}`) : "";
    $startHeard.classList.toggle("partial", kind === "partial");
    $startHeard.classList.toggle("miss", kind === "miss");
  }
  let startByVoice = false; // đang nghe ở màn bắt đầu → câu nói đầu tiên mở phiên
  const $hfBtn = document.getElementById("handsfree-btn");

  // ── Chế độ tiếng Mông (Hmong) — BE quyết định qua conv.lang; sidebar chỉ mirror ──
  // Switch CHỈ hiện khi: BE bật hmong (/voice/config.langs) VÀ tài khoản thuộc tỉnh Lai Châu.
  // Lựa chọn LƯU THEO MÁY QUẦY (chrome.storage tlnd_lang): phiên chat bị tạo mới (reload
  // trang chủ DVC, hết 20 phút, "Trò chuyện mới") thì tự khôi phục lặng lẽ — trước đây
  // trạng thái chỉ sống trong conversation nên reload là switch tắt.
  let voiceLang = "vi"; // "vi" | "hmong" — dùng cho ASR (asr-start) + fallback giọng đọc
  let voiceCfgLoaded = false; // chưa fetch xong /voice/config thì KHÔNG được reset switch
  let hmongRestoredConv = ""; // đã tự khôi phục cho conversation nào (chống gửi lặp)
  const LANG_KEY = "tlnd_lang";
  // Giọng đọc + tốc độ cán bộ chọn, THEO TỪNG NGÔN NGỮ: { vi: "...", hmong: "..." }. Lưu theo TÀI KHOẢN (BE
  // account_settings.ttsVoiceVi / ttsVoiceHmong / ttsTempo) — đổi máy vẫn giữ; rỗng = giọng mặc định.
  let voiceChoice = {};
  let voiceTempo = null; // null = tốc độ mặc định của web quản trị
  const $voiceCard = document.getElementById("voice-card");
  const $voiceSelect = document.getElementById("voice-select");
  const $voiceTempoRange = document.getElementById("voice-tempo-range");
  const $voiceTempoValue = document.getElementById("voice-tempo-value");
  const $voiceTryBtn = document.getElementById("voice-try-btn");
  const VOICE_GENDER = { nam: "Nam", nu: "Nữ" };
  const VOICE_REGION = { bac: "Miền Bắc", trung: "Miền Trung", nam: "Miền Nam" };
  const VOICE_TRY_TEXT = "Dạ, tôi chào công dân. Đây là giọng đọc và tốc độ đang chọn ạ.";
  const $langBar = document.getElementById("lang-bar");
  const $langSwitch = document.getElementById("lang-switch");
  const $langState = document.getElementById("lang-state");

  function _foldVi(s) {
    return String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "")
      .replace(/Đ/g, "D").replace(/đ/g, "d").toLowerCase().trim();
  }

  function syncLangUI(lang) {
    voiceLang = lang === "hmong" ? "hmong" : "vi";
    const on = voiceLang === "hmong";
    $langSwitch?.classList.toggle("on", on);
    $langSwitch?.setAttribute("aria-checked", on ? "true" : "false");
    if ($langState) $langState.textContent = on ? "Bật (Qhib)" : "Tắt (Tshum)";
  }

  function _hmongAllowed() {
    const tinh = _foldVi(window.tlndAuth?.user?.tinh);
    return (voiceCfg.langs || []).includes("hmong") && tinh.includes("lai chau");
  }

  // ── Giọng đọc ──
  // Danh sách do web quản trị cấp (/voice/config → voiceOptions; BE cũ chỉ có voices) nên thêm giọng KHÔNG phải phát
  // hành lại extension. Ô chọn giọng ẩn khi ngôn ngữ chỉ có MỘT giọng: bày một lựa chọn duy nhất bấm vào không đổi gì là
  // làm cán bộ tưởng hỏng; thanh tốc độ vẫn hiện.
  function voiceOptionsFor(lang) {
    const table = (voiceCfg?.voiceOptions || {})[lang];
    if (Array.isArray(table)) return table;
    return ((voiceCfg?.voices || {})[lang] || []).map((v) => ({ id: v.id, name: v.label, gender: v.gender || "" }));
  }

  function voiceOptionText(v) {
    return [v.name || v.id, VOICE_GENDER[v.gender], VOICE_REGION[v.region], v.ethnicity].filter(Boolean).join(" · ");
  }

  function voiceTempoRange() {
    const t = voiceCfg?.tempo || {};
    return { min: Number(t.min) || 0.8, max: Number(t.max) || 1.3, def: Number(t.default) || 1 };
  }

  function renderVoiceSettings() {
    if (!$voiceCard || !$voiceSelect) return;
    $voiceCard.hidden = !voiceCfg?.tts;
    if ($voiceCard.hidden) return;
    const list = voiceOptionsFor(voiceLang);
    const current = voiceChoice[voiceLang] || (voiceCfg?.defaultVoice || {})[voiceLang] || "";
    $voiceSelect.hidden = list.length < 2;
    $voiceSelect.replaceChildren(...list.map((v) => {
      const opt = document.createElement("option");
      opt.value = v.id;
      opt.textContent = voiceOptionText(v);
      opt.selected = v.id === current;
      return opt;
    }));
    $voiceSelect.disabled = !accountSettingsLoaded;
    if ($voiceTempoRange) {
      const { min, max, def } = voiceTempoRange();
      $voiceTempoRange.min = String(Math.round(min * 100));
      $voiceTempoRange.max = String(Math.round(max * 100));
      $voiceTempoRange.value = String(Math.round(Math.min(max, Math.max(min, voiceTempo ?? def)) * 100));
      $voiceTempoRange.disabled = !accountSettingsLoaded;
      showVoiceTempo(Number($voiceTempoRange.value));
    }
    // Câu nghe thử là tiếng Việt — chế độ tiếng Mông không được đọc câu Việt.
    if ($voiceTryBtn) $voiceTryBtn.hidden = voiceLang === "hmong";
  }

  function showVoiceTempo(percent) {
    if ($voiceTempoValue) $voiceTempoValue.textContent = `${(percent / 100).toFixed(2)}×`;
  }

  function applyVoiceSettings(settings) {
    voiceChoice = { vi: settings?.ttsVoiceVi || "", hmong: settings?.ttsVoiceHmong || "" };
    const tempo = Number(settings?.ttsTempo);
    voiceTempo = settings?.ttsTempo != null && Number.isFinite(tempo) ? tempo : null;
    window.__hccTTS?.setVoice?.(voiceChoice);
    window.__hccTTS?.setTempo?.(voiceTempo);
  }

  $voiceSelect?.addEventListener("change", () => {
    markActivity();
    const key = voiceLang === "hmong" ? "ttsVoiceHmong" : "ttsVoiceVi";
    void saveAccountSetting({ [key]: $voiceSelect.value }, "voice-status");
  });
  $voiceTempoRange?.addEventListener("input", () => showVoiceTempo(Number($voiceTempoRange.value) || 100));
  $voiceTempoRange?.addEventListener("change", () => {
    markActivity();
    void saveAccountSetting({ ttsTempo: (Number($voiceTempoRange.value) || 100) / 100 }, "voice-status");
  });
  $voiceTryBtn?.addEventListener("click", () => {
    markActivity();
    stopReplyTts();
    window.__hccTTS?.speak?.(VOICE_TRY_TEXT, "vi");
  });

  function updateLangBar() {
    if (!$langBar) return;
    const allowed = _hmongAllowed();
    $langBar.hidden = !allowed;
    // Khung tĩnh (toolbar, placeholder, màn bắt đầu) song ngữ NGAY khi là quầy Lai Châu —
    // không đợi bật switch (mockup hiện song ngữ cả ở trạng thái "Tắt (Tshum)").
    document.body.classList.toggle("hmong-region", allowed);
    // Chỉ reset khi ĐÃ có config thật (đổi acc / server tắt hmong). renderAccount chạy
    // TRƯỚC khi fetch /voice/config xong — lúc đó langs còn rỗng, reset ở đây là tắt oan.
    if (voiceCfgLoaded && !allowed && voiceLang === "hmong") syncLangUI("vi");
    // Mỗi ngôn ngữ một danh mục giọng riêng → đổi ngôn ngữ phải vẽ lại ô chọn.
    renderVoiceSettings();
  }

  $langSwitch?.addEventListener("click", () => {
    const next = voiceLang === "hmong" ? "vi" : "hmong";
    syncLangUI(next); // đổi UI ngay; BE xác nhận bằng reply (d.lang) ngay sau
    // Nhớ lựa chọn theo MÁY (không theo phiên) — reload/phiên mới vẫn giữ tiếng Mông.
    chrome.storage?.local.set({ [LANG_KEY]: next }, () => void chrome.runtime.lastError);
    hmongRestoredConv = api.conversationId || ""; // người dùng tự chọn → đừng auto-đổi lại
    ask(`__action:set_lang:${JSON.stringify({ lang: next })}`, "chip",
      next === "hmong" ? "Bật tiếng Mông (Lus Hmoob)" : "Tắt tiếng Mông", { preserveScroll: true });
  });

  // Mở sidebar: hiện đúng trạng thái đã lưu NGAY (không đợi reply đầu) — switch "Bật" liền
  // tay nếu máy đang ở chế độ tiếng Mông; conversation sẽ xác nhận/đồng bộ ngay sau đó.
  chrome.storage?.local.get([LANG_KEY], (res) => {
    if (!chrome.runtime.lastError && res?.[LANG_KEY] === "hmong") syncLangUI("hmong");
  });

  // Phiên mới sinh ra lang="vi" nhưng máy quầy đã lưu tiếng Mông → gửi set_lang IM LẶNG
  // (BE trả reply rỗng, không bubble/không đọc) để phiên khớp lại. Mỗi conversation thử 1 lần.
  function maybeRestoreHmongLang(d) {
    if (d?.lang !== "vi" || !_hmongAllowed()) return;
    const convId = api.conversationId || "";
    if (!convId || hmongRestoredConv === convId) return;
    chrome.storage?.local.get([LANG_KEY], (res) => {
      if (chrome.runtime.lastError) return;
      if (res?.[LANG_KEY] !== "hmong" || hmongRestoredConv === convId) return;
      hmongRestoredConv = convId;
      syncLangUI("hmong");
      ask(`__action:set_lang:${JSON.stringify({ lang: "hmong", silent: true })}`,
        "system", "", { preserveScroll: true });
    });
  }

  const $voicePanel = document.getElementById("voice-panel");
  const $vpStatus = document.getElementById("vp-status");
  const $vpInterim = document.getElementById("vp-interim");
  function setMicUI(listening, label, connecting = false) {
    voiceListening = listening;
    $micBtn?.classList.toggle("listening", listening);
    if ($startMic) {
      $startMic.classList.toggle("listening", listening && startByVoice);
      const $l = $startMic.querySelector(".start-mic-l");
      if ($l) $l.textContent = listening && startByVoice ? "Đang nghe… công dân nói đi ạ" : START_MIC_LABEL;
    }
    if (listening && $voicePanel) {
      // Micro đang mở → khung nghe (mic nhịp + sóng) thay cho dòng trạng thái nhỏ: công dân
      // nhìn là biết máy đang nghe, và có nút ✕ để tắt ngay tại đó.
      $voicePanel.hidden = false;
      $voicePanel.classList.toggle("connecting", connecting);
      $vpStatus.textContent = label || "Đang nghe… công dân hãy nói";
      $vpInterim.textContent = "";
      setStatus("");
      return;
    }
    if ($voicePanel) { $voicePanel.hidden = true; $vpInterim.textContent = ""; }
    if (label) setStatus(label); else setStatus("");
  }
  document.getElementById("vp-close")?.addEventListener("click", () => {
    micHuyCau = true;
    $input.value = "";
    vuaOnhap();
    if (handsfree) setHandsfree(false); else stopVoice();
  });

  async function startVoice() {
    // asr-stop phát event "stopped" bất đồng bộ; nếu đang ở Cài đặt, vòng rảnh tay
    // không được tự nối lại micro cho tới khi người dùng quay về hội thoại.
    if (document.body.classList.contains("settings-mode") || !voiceCfg.asr || voiceListening) return;
    stopReplyTts(); // đang đọc mà mở mic = ngắt lời (barge-in)
    pendingListen = false;
    micHuyCau = false;
    micStartedAt = micLastEventAt = Date.now();
    setMicUI(true, "Đang kết nối micro…", true);
    const accessToken = await window.tlndAuth?.getAccessToken?.();
    // Trong lúc refresh, người dùng có thể dừng mic hoặc mở Cài đặt.
    if (!voiceListening || document.body.classList.contains("settings-mode")) return;
    if (!accessToken) {
      setMicUI(false, "⚠️ Phiên đăng nhập đã hết hạn.");
      return;
    }
    // voiceLang="hmong" → BE nối server ASR tiếng Mông (ws_asr đọc lang từ frame start).
    // warm: BE giữ được phiên nhiều lượt → chỉ mở lượt nói trên mic + WS đã giữ sẵn (xem warmVoice).
    chrome.runtime.sendMessage({
      type: "asr-start",
      warm: voiceCfg.asrWarm === true,
      lang: voiceLang,
      baseUrl: BASE_URL,
      accessToken,
    },
      () => void chrome.runtime.lastError);
  }
  // Giữ sẵn mic + WS nhận giọng nói (BE báo voiceCfg.asrWarm): bấm mic chỉ còn truyền âm thanh, khỏi chờ dựng phiên
  // mấy giây. Âm thanh chỉ rời máy khi đang có lượt nói. Báo sống ~20 giây/lần kèm token mới; rảnh quá hạn
  // IDLE_TIMEOUT_MS thì thôi báo → offscreen tự nhả mic sau ~60 giây (đóng tab cũng vậy).
  const ASR_WARM_BEAT_MS = 20000;
  async function warmVoice() {
    if (!voiceCfg.asr || voiceCfg.asrWarm !== true || !BASE_URL) return;
    if (lastActivityAt && Date.now() - lastActivityAt >= IDLE_TIMEOUT_MS) return;
    const accessToken = await window.tlndAuth?.getAccessToken?.();
    if (!accessToken) return;
    chrome.runtime.sendMessage({ type: "asr-warm", lang: voiceLang, baseUrl: BASE_URL, accessToken },
      () => void chrome.runtime.lastError);
  }
  setInterval(() => { void warmVoice(); }, ASR_WARM_BEAT_MS);
  function stopVoice() {
    chrome.runtime.sendMessage({ type: "asr-stop" }, () => void chrome.runtime.lastError);
    setMicUI(false);
  }
  // Trợ lý TỰ mở mic (không do người dùng bấm): không chen ngang câu bot đang đọc — mở mic là tạo lại offscreen,
  // nơi đang phát loa → câu đang đọc bị cắt. Đang đọc thì để onDone của câu đó / ensureMic mở sau.
  function listenWhenQuiet() {
    if (window.__hccTTS?.isSpeaking?.() || busy || botWorking() || micHeld()) {
      // Không rảnh tay (câu hỏi cần trả lời ngay): nhớ lại để ensureMic mở MỘT lượt khi bot xong việc.
      if (!handsfree) pendingListen = true;
      return;
    }
    startVoice();
  }
  // Bot đang thao tác trên trang (và ~2 giây sau lệnh cuối, trang còn đang đổi) hoặc đang đọc giấy tờ.
  // Lượt mở / lưu khối HkdOnline (trợ lý hộ kinh doanh, máy điền tờ khai): bot đang thao tác trên trang qua nhiều lần
  // reload → rảnh tay không mở mic tới khi có câu hỏi mới. Nhớ qua reload bằng sessionStorage của iframe (trần 3 phút).
  const HKD_BUSY_KEY = "tlnd_hkd_busy";
  function updateHkdBusy(d) {
    const types = (d.actions || []).map((a) => a.type);
    let busy = null;
    if (types.includes("hkd_open_block") || types.includes("start_business_registration")) busy = true;
    if (types.includes("attach_business_documents")) busy = true;  // đính kèm bổ sung hồ sơ thay đổi nội dung
    if (types.includes("hkd_focus") || (d.chips || []).length || d.state === "done") busy = false;
    if (busy === null) return;
    try {
      if (busy) sessionStorage.setItem(HKD_BUSY_KEY, String(Date.now()));
      else sessionStorage.removeItem(HKD_BUSY_KEY);
    } catch (e) { /* ignore */ }
  }
  function hkdBusy() {
    try {
      const at = Number(sessionStorage.getItem(HKD_BUSY_KEY) || 0);
      return !!at && Date.now() - at < 180000;
    } catch (e) { return false; }
  }
  function botWorking() {
    // $steps: thẻ tiến trình nhiều bước (luồng bản 2) — đang chạy là đang đọc giấy tờ / điền / đính, công dân chưa
    // cần nói gì; mic mở lúc này chỉ thu tiếng ồn thành lượt mới, lượt đó cắt luôn câu bot đang đọc.
    return pageWorkInFlight > 0 || Date.now() - pageWorkEndedAt < 2000 || (!!$pipe && !pipeFinished)
      || $steps?.dataset.state === "running" || hkdBusy();
  }
  // Câu "Em đang đọc giấy tờ…" tới ngay trước dữ liệu điền (giấy tờ đã đọc sẵn thì gần như liền nhau): cho câu đọc
  // xong rồi mới điền, tối đa vài giây, để công dân nghe được bot đang làm gì trước khi trang đổi.
  async function waitReplyTts(maxMs) {
    const deadline = Date.now() + maxMs;
    while ((replyTtsInFlight > 0 || window.__hccTTS?.isSpeaking?.()) && Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, 200));
    }
  }
  // Bước công dân bận tay với máy (đăng nhập VNeID, scan / chụp giấy tờ bằng điện thoại): quầy đông, mic mở là
  // thu tiếng xung quanh thành câu nói, bot đọc lại hướng dẫn liên tục hoặc bấm nhầm nút thật ("đủ rồi" →
  // chốt giấy tờ khi mới scan một nửa) → mic tạm nghỉ, rảnh tay vẫn bật. Đăng nhập: nghỉ tới khi rời trang
  // đăng nhập. Gửi giấy tờ: nghỉ tới khi đã có tệp, không còn đợt đang tải và ~5 giây không có tệp mới (máy quét
  // trả từng tờ, điện thoại gửi từng ảnh) — rồi mở để công dân nói "đính kèm đi / đủ rồi". Bấm nút mic vẫn nói được.
  function micHeld() {
    if (lastState === "guide_login") return loginPageNow !== false;
    if (lastState === "qr_waiting" || lastState === "collecting_docs") {
      return !docsReceived || uploadsInFlight > 0 || Date.now() - docsChangedAt < DOCS_SETTLE_MS;
    }
    return false;
  }
  // Trợ lý tự tắt mic (bot sắp đọc → không để mic nghe tiếng loa; phiên nghe treo → làm mới).
  function pauseMic() {
    if (voiceListening) stopVoice();
  }

  // Rảnh tay: lúc nào bot đang CHỜ công dân nói thì mic PHẢI đang nghe. Chờ = không đọc câu nào, không
  // đang gọi trợ lý, không ở Cài đặt / ghi ý kiến đánh giá / chờ đăng xuất sau khi nộp.
  function micWanted() {
    // Màn bắt đầu: mic chỉ mở khi bấm nút mic của màn đó (mở ngầm thì cú bấm nút thành TẮT mic).
    return (handsfree || pendingListen) && voiceCfg.asr && !voiceListening && !busy && !botWorking() && !ratingNoteSink
      && !micHeld()
      && !completionReturnTimer && !document.body.classList.contains("settings-mode")
      && !document.body.classList.contains("start-mode")
      && !window.__hccTTS?.isSpeaking?.() && Date.now() >= micRetryAt;
  }
  function ensureMic() {
    if (voiceListening && !startByVoice && document.body.classList.contains("start-mode")) {
      pauseMic(); // phiên nghe của rảnh tay còn sót khi về màn bắt đầu
      return;
    }
    if (voiceListening && !micByHand && micHeld()) {
      pauseMic(); // vào bước đăng nhập / gửi giấy tờ lúc mic đang mở → nghỉ, hết bước ensureMic mở lại
      return;
    }
    if (handsfree && voiceListening && (botWorking() || window.__hccTTS?.isSpeaking?.())) {
      pauseMic(); // bot bắt đầu nói / thao tác giữa lúc mic đang mở → tắt, xong việc mở lại
      return;
    }
    if (handsfree && voiceListening) {
      // Phiên nghe treo (kết nối mãi chưa xong, hoặc lâu không có tín hiệu nào) → làm mới.
      const now = Date.now();
      const stuckConnecting = $voicePanel?.classList.contains("connecting") && now - micStartedAt > 10000;
      if (stuckConnecting || now - micLastEventAt > 45000) pauseMic();
      return;
    }
    if (micWanted()) startVoice();
  }
  setInterval(ensureMic, 1500);

  function rememberHandsfree(on) {
    if (!HANDSFREE_KEY) return;
    const store = chrome.storage?.session || chrome.storage?.local;
    if (on) store?.set({ [HANDSFREE_KEY]: true }, () => void chrome.runtime.lastError);
    else store?.remove(HANDSFREE_KEY, () => void chrome.runtime.lastError);
  }
  // Sidebar là iframe trong trang cổng: mỗi lần cổng tải trang mới (đăng nhập xong, sang bước…) sidebar dựng
  // lại từ đầu → khôi phục rảnh tay của TAB này; ensureMic mở mic khi bot đọc xong câu của trang mới.
  if (HANDSFREE_KEY) {
    (chrome.storage?.session || chrome.storage?.local)?.get([HANDSFREE_KEY], (res) => {
      if (chrome.runtime.lastError || !res?.[HANDSFREE_KEY]) return;
      // Khởi động đã xong và đang ở màn bắt đầu (lượt mới) → không khôi phục rảnh tay của lượt trước.
      if (chatBootFinished && document.body.classList.contains("start-mode")) { rememberHandsfree(false); return; }
      handsfree = true;
      $hfBtn?.classList.add("active");
    });
  }

  // Trợ lý hộ kinh doanh: bấm menu mở khối làm trang reload (iframe dựng lại, watcher có thể chưa chạy) → adapter báo đã
  // tới khối và gửi lại tới khi có xác nhận; chờ khôi phục chat rồi báo BE.
  // Bước "Chuẩn bị" reload trang → adapter đọc kết quả (lỗi / Trang xác nhận) sau khi tải xong rồi báo.
  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.type !== "hkdPrepared") return;
    sendResponse({ ok: true });
    void (async () => {
      if (!(await waitForChatBoot(30000))) return;
      markActivity();
      ask(`__event:hkd_prepared:${JSON.stringify({ ok: msg.ok === true, errors: msg.errors || [] })}`, "system");
    })();
  });
  // Khối người nộp: nút "Sao chép thông tin đăng ký tài khoản" reload cả trang → adapter báo kết quả sau khi tải xong.
  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.type !== "hkdCopied" || !msg.page) return;
    sendResponse({ ok: true });
    void (async () => {
      if (!(await waitForChatBoot(30000))) return;
      markActivity();
      ask(`__event:hkd_copied:${JSON.stringify({
        page: msg.page, copied: !!msg.copied, same: typeof msg.same === "boolean" ? msg.same : null,
        owner: msg.owner || null,
      })}`, "system");
    })();
  });
  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.type !== "hkdArrived" || !msg.page) return;
    sendResponse({ ok: true });
    void (async () => {
      if (!(await waitForChatBoot(30000))) { console.warn("[HKD] chưa khôi phục được chat để báo tới khối", msg.page); return; }
      markActivity();
      console.log("[HKD] báo BE đã tới khối", msg.page);
      ask(`__event:hkd_arrived:${JSON.stringify({
        page: msg.page, ...(msg.accountName ? { accountName: msg.accountName } : {}),
      })}`, "system");
    })();
  });
  chrome.runtime.onMessage.addListener((msg) => {
    if (msg?.type === "businessProgress") {
      markActivity();
      setStatus(String(msg.text || "Đang xử lý hồ sơ hộ kinh doanh…"));
      return;
    }
    if (msg?.type === "businessDraftReady") {
      markActivity();
      setStatus("Đã tạo hồ sơ nháp hộ kinh doanh ✓");
      setTimeout(() => {
        setStatus("");
        sendPageStatus();
      }, 500);
      return;
    }
    if (msg?.type === "businessFlowCancelled") {
      markActivity();
      setStatus("Đã dừng tiến trình tự động kê khai.");
      setTimeout(() => setStatus(""), 3500);
      return;
    }
    if (msg?.type === "businessFlowFinished" && msg.report) {
      const report = msg.report;
      setStatus(
        report.ok
          ? "Đã tự điền và đính kèm xong ✓"
          : (report.cancelled ? "Đã dừng tiến trình tự động kê khai." : "⚠️ Luồng hộ kinh doanh đang dừng"),
        !report.ok && !report.cancelled
      );
      void (async () => {
        // iframe vừa được dựng lại sau postback có thể nhận runtime message trước khi bootChat
        // lấy conversation_id từ journey. Gửi sớm với conversationId=null sẽ tạo cuộc trò chuyện
        // mới và chèn màn chào/chọn thủ tục vào cuối phiên cũ.
        const restored = await waitForChatBoot();
        if (!restored) {
          setStatus("⚠️ Chưa khôi phục được cuộc trò chuyện để ghi nhận kết quả hồ sơ.", true);
          return;
        }
        markActivity();
        // Không dựa vào lastState: mode/phase từ RUN_KEY là dấu hiệu chắc chắn đây là kết quả
        // của lượt điền 8 khối cần đưa thành một tin nhắn trong chat.
        const isFullRun = report.mode === "full" || ["fill", "attach"].includes(report.phase);
        if (isFullRun) {
          const reply = await ask(`__action:business_report:${JSON.stringify(report)}`, "system");
          if (reply) sendToContent({ action: "ackBusinessResult" });
          else setTimeout(() => sendPageStatus(), 500);
        } else {
          // Lỗi ở chặng bootstrap (state guide_login): page_status mang result về backend
          // để hiện đúng hướng dẫn/thử lại, không biến thành kết quả điền hồ sơ.
          sendPageStatus();
        }
      })();
      return;
    }
    if (msg?.type !== "asr-event") return;
    // Card đánh giá đang ghi âm ý kiến → đổ transcript vào ô ý kiến, KHÔNG gửi thành câu hội
    // thoại (tách hẳn khỏi vòng rảnh tay để không kích hoạt gửi chat / auto-nghe lại).
    if (ratingNoteSink) {
      if (msg.event === "partial") ratingNoteSink(msg.text || "", false);
      else if (msg.event === "final") { setMicUI(false); ratingNoteSink((msg.text || "").trim(), true); }
      else if (msg.event === "state") {
        if (msg.state === "listening") setMicUI(true, "Đang nghe ý kiến…");
        else if (msg.state === "stopped") setMicUI(false);
      } else if (msg.event === "error") {
        setMicUI(false);
        setStatus("⚠️ Không ghi được ý kiến — công dân gõ giúp tôi nhé.", true);
        setTimeout(() => setStatus(""), 3000);
      }
      return;
    }
    micLastEventAt = Date.now();
    if (msg.event === "state") {
      if (msg.state === "listening") {
        micErrors = 0;
        setMicUI(true, "Đang nghe… công dân hãy nói");
      } else if (msg.state === "stopped") {
        // Mic màn bắt đầu đóng mà chưa có câu nào → nhắc nói lại (câu đã nghe được thì nhánh final đã xử lý).
        if (startByVoice && $startHeard && ($startHeard.hidden || $startHeard.classList.contains("partial"))) {
          showStartHeard("Tôi chưa nghe rõ, công dân bấm nút trên rồi nói lại giúp tôi ạ.", "miss");
        }
        startByVoice = false;
        micByHand = false;
        // Hết lượt mà không nghe thấy gì, hoặc trợ lý tự tắt → mic nghỉ; rảnh tay thì ensureMic mở lại
        // ngay khi bot đang chờ công dân nói (không tự tắt chế độ rảnh tay).
        setMicUI(false);
        if (handsfree) ensureMic();
      }
    } else if (msg.event === "partial") {
      if (micHuyCau) return;
      if (startByVoice) showStartHeard(msg.text || "", "partial");
      $input.value = msg.text || "";
      vuaOnhap();
      if ($vpInterim) $vpInterim.textContent = msg.text ? `“${msg.text}…”` : "";
    } else if (msg.event === "final") {
      setMicUI(false);
      $input.value = "";
      vuaOnhap();
      if (micHuyCau) return;
      const text = (msg.text || "").trim();
      if (startByVoice) {
        startByVoice = false;
        setMicUI(false);
        showStartHeard(text || "Tôi chưa nghe rõ, công dân bấm nút trên rồi nói lại giúp tôi ạ.", text ? "final" : "miss");
        if (text) {
          // Chọn nói ở màn bắt đầu = chọn chế độ rảnh tay: bật sẵn, chỉ tắt khi công dân tự tắt. Chưa mở mic
          // ngay — trợ lý đọc xong câu trả lời đầu thì listenWhenQuiet / ensureMic tự mở.
          setHandsfree(true, { listen: false });
          void beginConversation(text);
        }
        return;
      }
      if (text) {
        addUserText(text, "", true);
        ask(text, "voice");
      } else if (handsfree) {
        ensureMic();
      }
    } else if (msg.event === "error") {
      setMicUI(false);
      if (msg.name === "NotAllowedError" || msg.error === "not-allowed") {
        setStatus("⚠️ Chưa có quyền micro — đang mở trang cấp quyền…", true);
        window.open(chrome.runtime.getURL("permission.html"), "_blank");
        // Chưa cấp quyền thì mở lại bao nhiêu lần cũng lỗi → tắt rảnh tay, chờ cấp quyền xong bật lại.
        if (handsfree) setHandsfree(false);
      } else {
        console.warn("[TLND] lỗi giọng nói:", msg.name, msg.error);
        clientLog("voice_error", { name: String(msg.name || ""), error: String(msg.error || "").slice(0, 300) });
        setStatus(`⚠️ ${viMicError(msg.name, msg.error)}`, true);
        setTimeout(() => setStatus(""), 4000);
        // Rớt mạng / dịch vụ chập chờn: rảnh tay vẫn bật, mở lại mic sau 1s, 2s, 4s… (tối đa 30s).
        micErrors += 1;
        micRetryAt = Date.now() + Math.min(30000, 1000 * 2 ** (micErrors - 1));
      }
    }
  });

  $micBtn?.addEventListener("click", () => {
    if (!voiceCfg.asr) { soon("🎤 Máy chủ chưa bật giọng nói.")(); return; }
    if (voiceListening) stopVoice(); else { micByHand = true; startVoice(); }
  });
  // Màn bắt đầu: bấm rồi nói — câu nào cũng mở phiên; có tên thủ tục thì BE chọn luôn.
  $startMic?.addEventListener("click", () => {
    if (!voiceCfg.asr) { soon("🎤 Máy chủ chưa bật giọng nói.")(); return; }
    // Chỉ TẮT khi chính nút này đang nghe; mic đang mở vì việc khác thì nhận luôn làm "nói để bắt đầu".
    if (voiceListening && startByVoice) { startByVoice = false; showStartHeard(""); stopVoice(); return; }
    showStartHeard("");
    startByVoice = true;
    if (voiceListening) setMicUI(true, "Đang nghe… công dân hãy nói");
    else void startVoice();
  });

  function setHandsfree(on, { listen = true } = {}) {
    handsfree = on;
    pendingListen = false;
    micErrors = 0;
    micRetryAt = 0;
    rememberHandsfree(on);
    $hfBtn?.classList.toggle("active", on);
    if (on && !listen) return;
    if (on) {
      // Bật rảnh tay ngay ở màn chào → đọc lại câu chào (công dân nghe + thấy) rồi tự mở mic nghe.
      if (lastState === "greet" && lastReplyData?.tts_text && voiceCfg.tts && !ttsMuted) {
        stopReplyTts();
        window.__hccTTS?.speak?.(lastReplyData.tts_text, lastReplyData.tts_lang || "vi", () => listenWhenQuiet());
        return;
      }
      startVoice();
    } else { stopVoice(); stopReplyTts(); }
  }
  $hfBtn?.addEventListener("click", () => {
    if (!voiceCfg.asr) { soon("🎙️ Máy chủ chưa bật giọng nói.")(); return; }
    setHandsfree(!handsfree);
  });

  // Hỏi BE bật kênh voice nào + có tiếng Mông không. /voice/config YÊU CẦU đăng nhập
  // (backend gộp), nên chỉ gọi khi ĐÃ có token: gọi lúc chưa login → 401 → tưởng server tắt
  // voice → ẩn mic/Rảnh tay, không có langs → switch tiếng Mông ẩn, và không fetch lại sau
  // login → cài lần đầu phải reload trang mới hiện. Gọi lại sau MỖI lần đăng nhập thành công.
  let voiceCfgLoading = null;
  function loadVoiceConfig() {
    if (voiceCfgLoading) return voiceCfgLoading;
    voiceCfgLoading = (async () => {
      try {
        const res = await window.tlndAuth.authFetch(`${BASE_URL}/api/v1/voice/config`);
        if (res.ok) voiceCfg = await res.json();
        const idlePhut = Number(voiceCfg.idleTimeoutMinutes);
        if (Number.isFinite(idlePhut) && idlePhut >= 5 && idlePhut <= 240) IDLE_TIMEOUT_MS = idlePhut * 60 * 1000;
      } catch (_) { /* BE chưa chạy → giữ tắt */ }
      voiceCfgLoaded = true; // từ giờ updateLangBar mới được phép reset switch tiếng Mông
      // Hiện/ẩn 2 CHIỀU: lần trước ẩn (server tắt/chưa login) mà giờ bật thì phải hiện lại.
      const asrOn = !!voiceCfg.asr;
      if ($micBtn) $micBtn.hidden = !asrOn;
      if ($hfBtn) $hfBtn.hidden = !asrOn;
      updateLangBar(); // config về xong mới biết server có tiếng Mông không
      renderVoiceSettings(); // danh mục giọng cũng nằm trong config này
      window.__hccTTS?.setMuted?.(ttsMuted);
      void warmVoice();
    })().finally(() => { voiceCfgLoading = null; });
    return voiceCfgLoading;
  }

  // Init voice: lấy base URL cho tts.js/asr; đã có token thì hỏi config ngay, chưa thì chờ login.
  (async () => {
    BASE_URL = await window.tlndBaseUrl();
    window.HCC_BASE_URL = BASE_URL; // services/tts.js đọc biến này để dựng URL /ws/tts
    const st = await window.tlndAuth.load();
    if (st?.access) await loadVoiceConfig();
    else window.__hccTTS?.setMuted?.(ttsMuted);
  })();

  // ── Nhập tay ──
  function submitText() {
    const text = ($input.value || "").trim();
    if (!text || busy) return;
    $input.value = "";
    vuaOnhap();
    addUserText(text);
    ask(text, "text");
  }
  $form?.addEventListener("submit", (e) => { e.preventDefault(); submitText(); });
  // Enter gửi như ô một dòng cũ; Shift+Enter xuống dòng. Đang ghép dấu (Telex/VNI, isComposing) thì Enter là của bộ gõ.
  $input?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); submitText(); }
  });
  $input?.addEventListener("input", vuaOnhap);
  document.getElementById("send-btn")?.addEventListener("click", submitText);

  // ── Khởi động: journey còn hoạt động → khôi phục; không có/hết 20 phút → màn bắt đầu ──
  // Chỉ chạy SAU khi đã đăng nhập; token chết giữa chừng đăng nhập lại thì
  // KHÔNG boot lại (khung chat + phiên đang dở giữ nguyên phía sau màn login).
  // Quay về đúng trang chủ DVC = bắt đầu lượt công dân mới. Xóa cả conversation BE và
  // con trỏ journey của tab; KHÔNG xóa cookie DVC vì đây không phải tín hiệu nộp thành công.
  async function lamMoiVeTrangChuDVC(j) {
    if (j?.conversation_id) {
      api.conversationId = j.conversation_id;
      await api.deleteConversation("dvc-home");
    }
    await clearJourney();
    await writeCompletionLogoutState(null);
    await writeActiveSplit(null);
    await veManBatDau();
    console.log("[TLND] về trang chủ DVC → làm mới cuộc trò chuyện");
  }

  // Khung ĐẨY TRANG bị dựng lại ở mỗi lần điều hướng nên đọc được ?fresh=dvc-home.
  // Khung BÊN thì sống xuyên điều hướng — không có lần dựng lại nào để đọc tham số
  // đó, nên content.js báo bằng message. Thiếu đường này, công dân về trang chủ DVC
  // ở chế độ khung bên vẫn dính nguyên hồ sơ của người trước.
  chrome.runtime.onMessage.addListener((msg, sender) => {
    if (EMBEDDED || msg?.action !== "dvcHomeReached") return;
    if (Number(sender?.tab?.id) !== Number(TAB_ID)) return;
    void (async () => {
      const j = await loadJourney();
      if (!j?.conversation_id) return;   // chưa có hồ sơ nào để làm mới
      await lamMoiVeTrangChuDVC(j);
    })();
  });

  async function bootChat() {
    if (chatBootStarted) return;
    chatBootStarted = true;
    chatAccountId = currentAccountId();
    // Chuyển trang dựng lại content script → nạp lại luật nhận nút nộp NGAY, không chờ hồ sơ mới.
    void restoreSubmitWatch();
    try {
      const j = await loadJourney();
      let storedCompletionLogout = await readCompletionLogoutState();
      if (START_FRESH_ON_DVC_HOME) { await lamMoiVeTrangChuDVC(j); return; }
      if (j?.conversation_id) {
        const activityAt = Number(j.last_activity_at || j.ts || 0);
        if (!activityAt || Date.now() - activityAt >= IDLE_TIMEOUT_MS) {
          api.conversationId = j.conversation_id;
          await api.deleteConversation("idle");
          await clearJourney();
          await writeCompletionLogoutState(null);
          showStartScreen();
          console.log(`[TLND] phiên ${j.conversation_id} đã quá ${Math.round(IDLE_TIMEOUT_MS / 60000)} phút → màn bắt đầu`);
          return;
        }
        const conv = await api.getConversation(j.conversation_id).catch(() => null);
        if (conv) {
          clientLog("sidebar_restore", { state: String(conv.state || "") });
          showChatScreen(activityAt);
          if (conv.lang) syncLangUI(conv.lang); // khôi phục chế độ tiếng Mông của phiên
          maybeRestoreHmongLang({ lang: conv.lang }); // phiên đang "vi" + máy lưu hmong → bật lại ngay
          const activeSplit = await readActiveSplit();
          if (activeSplit?.queueId) {
            // Tab đầu có thể vừa reload để phục hồi ví tài liệu; nối lại poll queue thay vì báo mất lượt.
            monitorSplitQueue(
              activeSplit.queueId, activeSplit.total || 0, activeSplit.dispatch_id || "",
            );
          }
          // Mở lại khi CÒN Ở MÀN CHÀO (chưa làm gì) → chào lại + ĐỌC (handsfree nghe được câu chào),
          // không khôi phục im lặng như các bước giữa chừng. last_reply màn chào đã gồm card nơi/thủ tục.
          if (conv.state === "greet") {
            lastState = "greet";
            if (conv.last_reply) renderReply(conv.last_reply, {});
            showProcedurePicker();
            setProgress(conv.progress);
            scheduleResumeProbe();
            console.log(`[TLND] mở lại ở màn chào ${conv.conversation_id} → chào lại`);
            return;
          }
          // Bản cũ từng ghi lặp cùng lời hỏi đăng xuất vào history. Khi last_reply đang
          // là lựa chọn logout, bỏ toàn bộ bản sao trong history rồi dựng đúng một lần
          // từ last_reply để cả lời nhắn lẫn hai nút luôn đi cùng nhau.
          const restoresLogoutChoice = (conv.last_reply?.chips || []).some((chip) => [
            "__action:logout_citizen", "__action:continue_dossiers",
          ].includes(chip.send));
          const isLegacyLogoutPrompt = (text) => {
            const folded = String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "")
              .replace(/Đ/g, "D").replace(/đ/g, "d").toLowerCase();
            return folded.includes("hoan thanh viec nop ho so")
              && folded.includes("dang xuat tai khoan");
          };
          // Render lại đuôi hội thoại + reply cuối (chips/cards còn bấm được).
          (conv.history || []).slice(0, -1).forEach((h) => {
            if (restoresLogoutChoice && h.role === "bot" && isLegacyLogoutPrompt(h.text)) return;
            const tenThuTuc = conv.last_reply?.procedure_title;
            if (h.role === "user") {
              const u = addUserText(h.text);
              if (tenThuTuc && String(h.text || "").trim() === tenThuTuc.trim()) gonTenNguoiDung(u, h.text);
            } else gonTenThuTucTrongBong(addBotMd(h.text), tenThuTuc);
          });
          if (conv.last_reply) renderReply(conv.last_reply, { noTts: true });
          lastState = conv.state || lastState;
          if (conv.upload_session_id) {
            // Full navigation/F5 dựng lại sidebar và làm mất WebSocket cũ. Nối lại đúng
            // phiên để nhận tín hiệu mới; watcher attaching bên dưới sẽ lấy lại plan đã
            // hoàn tất trước khi kết nối lại.
            setUploadSession(conv.upload_session_id);
            subscribeUploadSession(conv.upload_session_id);
          }
          if (storedCompletionLogout?.conversationId
              && storedCompletionLogout.conversationId !== j.conversation_id) {
            await writeCompletionLogoutState(null);
            storedCompletionLogout = null;
          }
          const restoredCompletionLogout = storedCompletionLogout || j.completion_logout;
          if (restoredCompletionLogout) {
            // Sidebar có thể reload trong hai phút chờ lựa chọn. Nối lại đúng deadline cũ,
            // không cộng thêm hai phút và không phát lại event submitted.
            submittedReported = true;
            await beginCompletionLogoutWait(
              Math.max(0, Number(restoredCompletionLogout.deadline) - Date.now()),
              { ...restoredCompletionLogout, phase: "pending" },
            );
          } else {
            schedulePageWatcher();
          }
          setProgress(conv.progress);
          console.log(`[TLND] khôi phục phiên ${conv.conversation_id} state=${conv.state}`);
          // Đang ở chặng mở trang/đăng nhập → báo trạng thái trang cho BE quyết bước tiếp
          // (chọn cơ quan / nhắc QR / vào thẳng kê khai) — không bắt người dân bấm gì thêm.
          if (conv.state === "guide_login") {
            setTimeout(sendPageStatus, 500);
          }
          // Vừa mở trang "Dịch vụ công của tôi" để đánh giá (hoặc công dân vừa đăng nhập xong) → quét tiếp.
          setTimeout(() => { void resumeDvcRatingScan(); }, 800);
          return;
        }
        await clearJourney();
      }
      await writeCompletionLogoutState(null);
      await veManBatDau();
    } finally {
      // Runtime message kết quả HkdOnline chỉ được phép gọi backend sau mốc này; khi đó
      // api.conversationId đã được khôi phục hoặc boot đã kết luận không còn phiên hợp lệ.
      chatBootFinished = true;
    }
  }

  // ── Đăng nhập quầy (bắt buộc, mọi role) — api/auth.js giữ token, ở đây chỉ UI ──
  const $scrim = document.getElementById("login-scrim");
  const $loginForm = document.getElementById("login-form");
  const $loginUser = document.getElementById("login-user");
  const $loginPass = document.getElementById("login-pass");
  const $loginErr = document.getElementById("login-err");
  const $loginBtn = document.getElementById("login-btn");
  const $rememberLogin = document.getElementById("remember-login");
  const $forgetLoginBtn = document.getElementById("forget-login-btn");
  const $settingsBtn = document.getElementById("settings-btn");
  const $settingsScreen = document.getElementById("settings-screen");
  const $settingsBackBtn = document.getElementById("settings-back-btn");
  const $pinsScreen = document.getElementById("pins-screen");
  const $pinsBackBtn = document.getElementById("pins-back-btn");
  const $pinsSetSwitch = document.getElementById("pins-set-switch");
  const $pinsOnSwitch = document.getElementById("pins-on-switch");
  const $pinsOnDescription = document.getElementById("pins-on-description");
  const $pinsOpenBtn = document.getElementById("pins-open-btn");
  const $pinsOpenCount = document.getElementById("pins-open-count");
  const $pinsNameRow = document.getElementById("pins-name-row");
  const $pinsNameInput = document.getElementById("pins-name-input");
  const $pinsConfig = document.getElementById("pins-config");
  const $pinsCount = document.getElementById("pins-count");
  const $pinsList = document.getElementById("pins-list");
  const $pinsSearch = document.getElementById("pins-search");
  const $pinsFilters = document.getElementById("pins-filters");
  const $pinsFieldRow = document.getElementById("pins-field-row");
  const $pinsFieldSelect = document.getElementById("pins-field-select");
  const $pinsResults = document.getElementById("pins-results");
  const $startPins = document.getElementById("start-pins");
  const $attachSplitSwitch = document.getElementById("attach-split-switch");
  const $preferScanSwitch = document.getElementById("prefer-scan-switch");
  const $renameFilesSwitch = document.getElementById("rename-files-switch");
  const $submitterDeclarationSwitch = document.getElementById("submitter-declaration-switch");
  const $walletReuseSwitch = document.getElementById("wallet-reuse-switch");
  const $surveyMau01Row = document.getElementById("survey-mau01-row");
  const $surveyMau01Switch = document.getElementById("survey-mau01-switch");
  const $dvcRatingRow = document.getElementById("dvc-rating-row");
  const $dvcRatingSwitch = document.getElementById("dvc-rating-switch");
  const $fontScaleRange = document.getElementById("font-scale-range");
  const $fontScaleValue = document.getElementById("font-scale-value");
  const $fontScaleSample = document.getElementById("font-scale-sample");
  const $attachModeMerge = document.getElementById("attach-mode-merge");
  const $attachModeSplit = document.getElementById("attach-mode-split");
  const $panelModePush = document.getElementById("panel-mode-push");
  const $panelModeSide = document.getElementById("panel-mode-side");
  const $panelModeNote = document.getElementById("panel-mode-note");
  const $accBtn = document.getElementById("acc-btn");
  const $accPop = document.getElementById("acc-pop");
  let settingsReturnScrollTop = 0;
  let settingsPreviousSubtitle = "";
  let settingsResumeHandsfree = false;
  const settingsStatusTimers = new Map();
  const CAN_REMEMBER_LOGIN = chrome.extension?.inIncognitoContext !== true;
  let rememberedLoginLoaded = false;
  let loginPrefillRun = 0;
  document.getElementById("login-avatar").innerHTML = UI_IMG("robot.png", 64, 84, "brand-icon-login");

  function setLoginNotice(message, kind = "error") {
    if (!$loginErr) return;
    $loginErr.textContent = message || "";
    $loginErr.hidden = !message;
    $loginErr.classList.toggle("ok", kind === "ok");
  }

  function renderRememberedLoginState(hasSaved) {
    rememberedLoginLoaded = Boolean(hasSaved);
    $rememberLogin.checked = Boolean(hasSaved) && CAN_REMEMBER_LOGIN;
    $rememberLogin.disabled = !CAN_REMEMBER_LOGIN;
    $forgetLoginBtn.hidden = !hasSaved || !CAN_REMEMBER_LOGIN;
    if (!CAN_REMEMBER_LOGIN) {
      $rememberLogin.title = "Không thể ghi nhớ đăng nhập trong cửa sổ ẩn danh.";
    }
  }

  async function prefillLogin() {
    const run = ++loginPrefillRun;
    try {
      await window.RememberedLoginStore.clearLegacyPrefill();
      if (!CAN_REMEMBER_LOGIN) {
        if (run === loginPrefillRun) renderRememberedLoginState(false);
        return false;
      }
      const saved = await window.RememberedLoginStore.get();
      if (run !== loginPrefillRun) return false;
      renderRememberedLoginState(Boolean(saved));
      if (!saved) return false;
      if (!$loginUser.value) $loginUser.value = saved.username;
      if (!$loginPass.value) $loginPass.value = saved.password;
      return true;
    } catch (_) {
      if (run === loginPrefillRun) renderRememberedLoginState(false);
      return false;
    }
  }

  async function clearRememberedLogin({ clearFields = false, announce = false } = {}) {
    ++loginPrefillRun;
    try {
      await window.RememberedLoginStore.clear();
      renderRememberedLoginState(false);
      if (clearFields) {
        $loginUser.value = "";
        $loginPass.value = "";
        $loginUser.focus();
      }
      if (announce) setLoginNotice("Đã xóa thông tin đăng nhập được ghi nhớ.", "ok");
    } catch (error) {
      console.warn("[TLND-Login] Không xóa được thông tin đăng nhập đã nhớ:", error);
      if (announce) setLoginNotice("Chưa xóa được thông tin đã nhớ. Công dân thử lại giúp tôi ạ.");
    }
  }

  function renderAttachmentSettings() {
    $attachSplitSwitch?.classList.toggle("on", attachSplitDocuments);
    $attachSplitSwitch?.setAttribute("aria-checked", attachSplitDocuments ? "true" : "false");
    $preferScanSwitch?.classList.toggle("on", preferScan);
    $preferScanSwitch?.setAttribute("aria-checked", preferScan ? "true" : "false");
    const split = attachMode === "split";
    $attachModeMerge?.classList.toggle("on", !split);
    $attachModeMerge?.setAttribute("aria-checked", split ? "false" : "true");
    $attachModeSplit?.classList.toggle("on", split);
    $attachModeSplit?.setAttribute("aria-checked", split ? "true" : "false");
  }

  function restoreAttachmentSettings() {
    return new Promise((resolve) => {
      chrome.storage.local.get([ATTACH_SPLIT_DOCUMENTS_KEY, ATTACH_MODE_KEY, PREFER_SCAN_KEY], (res) => {
        if (!chrome.runtime.lastError) {
          attachSplitDocuments = res?.[ATTACH_SPLIT_DOCUMENTS_KEY] === true;
          attachMode = res?.[ATTACH_MODE_KEY] === "split" ? "split" : "merge";
          preferScan = res?.[PREFER_SCAN_KEY] === true;
        }
        renderAttachmentSettings();
        resolve();
      });
    });
  }

  // Báo ngay dưới dòng vừa bấm: "✓ Đã lưu" tự tắt; lỗi giữ lại kèm nút Thử lại tới khi bấm.
  function setSettingStatus(id, text, { error = false, pending = false, retry = null } = {}) {
    const el = document.getElementById(id);
    if (!el) return;
    clearTimeout(settingsStatusTimers.get(id));
    el.classList.toggle("error", error);
    el.classList.toggle("pending", pending);
    el.textContent = text;
    if (retry) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = "Thử lại";
      btn.addEventListener("click", () => {
        markActivity();
        setSettingStatus(id, "");
        retry();
      });
      el.append(btn);
    }
  }
  function announceSettingSaved(id) {
    setSettingStatus(id, "✓ Đã lưu");
    settingsStatusTimers.set(id, setTimeout(() => setSettingStatus(id, ""), 1800));
  }
  function announceSettingFailed(id, retry = null) {
    setSettingStatus(id, "Chưa lưu được.", { error: true, retry });
  }

  function saveAttachmentSettings(value) {
    attachSplitDocuments = value === true;
    renderAttachmentSettings();
    chrome.storage.local.set(
      { [ATTACH_SPLIT_DOCUMENTS_KEY]: attachSplitDocuments },
      () => {
        if (chrome.runtime.lastError) {
          announceSettingFailed("attach-split-status", () => saveAttachmentSettings(value));
          return;
        }
        announceSettingSaved("attach-split-status");
      },
    );
  }

  function renderRenameFilesSetting() {
    if (!$renameFilesSwitch) return;
    $renameFilesSwitch.classList.toggle("on", renameAttachmentFiles);
    $renameFilesSwitch.setAttribute("aria-checked", renameAttachmentFiles ? "true" : "false");
    // Khoá tới khi đọc được giá trị thật từ BE: lưu lúc chưa biết giá trị là ghi đè mù.
    $renameFilesSwitch.disabled = !accountSettingsLoaded;
  }

  function renderSubmitterDeclarationSetting() {
    if (!$submitterDeclarationSwitch) return;
    $submitterDeclarationSwitch.classList.toggle("on", submitterFromDeclaration);
    $submitterDeclarationSwitch.setAttribute("aria-checked", submitterFromDeclaration ? "true" : "false");
    $submitterDeclarationSwitch.disabled = !accountSettingsLoaded;
  }

  function renderWalletReuseSetting() {
    if (!$walletReuseSwitch) return;
    $walletReuseSwitch.classList.toggle("on", reuseWalletDocuments);
    $walletReuseSwitch.setAttribute("aria-checked", reuseWalletDocuments ? "true" : "false");
    $walletReuseSwitch.disabled = !accountSettingsLoaded;
  }

  function renderSurveyMau01Setting() {
    if (!$surveyMau01Switch) return;
    // Tài khoản ngoài Ninh Bình: giấu hẳn dòng cài đặt (BE cũng không bao giờ gửi phiếu Mẫu 01 cho họ).
    if ($surveyMau01Row) $surveyMau01Row.hidden = !citizenSurveyMau01Available;
    $surveyMau01Switch.classList.toggle("on", citizenSurveyMau01);
    $surveyMau01Switch.setAttribute("aria-checked", citizenSurveyMau01 ? "true" : "false");
    $surveyMau01Switch.disabled = !accountSettingsLoaded;
  }

  function renderDvcRatingSetting() {
    if ($dvcRatingRow) $dvcRatingRow.hidden = !dvcRatingAssistAvailable;
    if ($dvcRatingSwitch) {
      $dvcRatingSwitch.classList.toggle("on", dvcRatingAssist);
      $dvcRatingSwitch.setAttribute("aria-checked", dvcRatingAssist ? "true" : "false");
      $dvcRatingSwitch.disabled = !accountSettingsLoaded;
    }
  }

  function renderFontScaleSetting() {
    if (!$fontScaleRange) return;
    const percent = Math.round((fontScalePending ?? fontScale) * 100);
    $fontScaleRange.value = String(percent);
    showFontScalePreview(percent);
    $fontScaleRange.disabled = !accountSettingsLoaded;
  }

  // Chữ mẫu thể hiện đúng cỡ SẼ thấy: nó đang nằm trong vùng đã phóng theo cỡ hiện tại nên chia lại.
  function showFontScalePreview(percent) {
    if ($fontScaleValue) $fontScaleValue.textContent = `${percent}%`;
    if ($fontScaleSample) $fontScaleSample.style.fontSize = `${(13.5 * percent) / 100 / fontScale}px`;
  }

  function renderAccountSettings() {
    renderRenameFilesSetting();
    renderSubmitterDeclarationSetting();
    renderWalletReuseSetting();
    renderSurveyMau01Setting();
    renderDvcRatingSetting();
    renderFontScaleSetting();
    renderVoiceSettings();
  }

  function storeAccountSettings(settings) {
    renameAttachmentFiles = settings?.renameAttachmentFiles !== false;
    // BE cũ chưa có khoá này → coi như tắt (người nộp theo tài khoản, hành vi cũ).
    submitterFromDeclaration = settings?.submitterFromDeclaration === true;
    // BE cũ chưa có khoá này → tắt (không hỏi Ví cá nhân, hành vi cũ).
    reuseWalletDocuments = settings?.reuseWalletDocuments === true;
    // BE cũ chưa có hai khoá này → không có phiếu Mẫu 01 (giấu công tắc).
    citizenSurveyMau01 = settings?.citizenSurveyMau01 === true;
    citizenSurveyMau01Available = settings?.citizenSurveyMau01Available === true;
    // BE cũ chưa có hai khoá này → không có nút đánh giá trên Cổng DVC.
    dvcRatingAssist = settings?.dvcRatingAssist === true;
    dvcRatingAssistAvailable = settings?.dvcRatingAssistAvailable === true;
    // BE cũ chưa có khoá này → 100%.
    applyFontScale(settings?.fontScale ?? 1);
    applyVoiceSettings(settings);
    accountSettingsLoaded = true;
    renderAccountSettings();
    return new Promise((resolve) => {
      chrome.storage.local.set({ [ACCOUNT_SETTINGS_KEY]: settings || {} }, () => {
        void chrome.runtime.lastError;
        resolve();
      });
    });
  }

  const ACCOUNT_STATUS_IDS = ["rename-files-status", "submitter-declaration-status", "wallet-reuse-status",
    "survey-mau01-status", "dvc-rating-status", "font-scale-status", "voice-status"];

  // BE lỗi → giữ bản sao đang có trong storage (content vẫn đọc được), chỉ khoá công tắc và nói rõ lý do kèm
  // Thử lại — công tắc mờ không chữ thì cán bộ tưởng hỏng.
  async function refreshAccountSettings() {
    if (!accountSettingsLoaded) {
      for (const id of ACCOUNT_STATUS_IDS) setSettingStatus(id, "Đang tải cài đặt tài khoản…", { pending: true });
    }
    try {
      await storeAccountSettings(await api.getAccountSettings());
      for (const id of ACCOUNT_STATUS_IDS) setSettingStatus(id, "");
    } catch (e) {
      console.warn("[TLND] Không tải được cài đặt tài khoản:", e);
      accountSettingsLoaded = false;
      renderAccountSettings();
      for (const id of ACCOUNT_STATUS_IDS) {
        setSettingStatus(id, "Chưa tải được cài đặt tài khoản.", { error: true, retry: refreshAccountSettings });
      }
    }
  }

  // Đăng xuất: bỏ bản sao để cài đặt của cán bộ trước không áp sang người đăng nhập sau.
  function forgetAccountSettings() {
    renameAttachmentFiles = true;
    submitterFromDeclaration = false;
    reuseWalletDocuments = false;
    citizenSurveyMau01 = false;
    citizenSurveyMau01Available = false;
    dvcRatingAssist = false;
    dvcRatingAssistAvailable = false;
    applyFontScale(1);
    applyVoiceSettings({});
    accountSettingsLoaded = false;
    renderAccountSettings();
    chrome.storage.local.remove([ACCOUNT_SETTINGS_KEY], () => { void chrome.runtime.lastError; });
  }

  async function saveAccountSetting(changes, statusId) {
    if (!accountSettingsLoaded) return;
    accountSettingsLoaded = false; // khoá trong lúc lưu, chống bấm dồn
    renderAccountSettings();
    try {
      await storeAccountSettings(await api.updateAccountSettings(changes));
      announceSettingSaved(statusId);
    } catch (e) {
      console.warn("[TLND] Không lưu được cài đặt tài khoản:", e);
      accountSettingsLoaded = true;
      renderAccountSettings();
      announceSettingFailed(statusId, () => saveAccountSetting(changes, statusId));
    }
  }

  function saveRenameAttachmentFiles(value) {
    return saveAccountSetting({ renameAttachmentFiles: value === true }, "rename-files-status");
  }

  function savePreferScan(value) {
    preferScan = value === true;
    renderAttachmentSettings();
    chrome.storage.local.set(
      { [PREFER_SCAN_KEY]: preferScan },
      () => {
        if (chrome.runtime.lastError) {
          announceSettingFailed("prefer-scan-status", () => savePreferScan(value));
          return;
        }
        announceSettingSaved("prefer-scan-status");
      },
    );
  }

  function saveAttachMode(value) {
    attachMode = value === "split" ? "split" : "merge";
    renderAttachmentSettings();
    chrome.storage.local.set(
      { [ATTACH_MODE_KEY]: attachMode },
      () => {
        if (chrome.runtime.lastError) {
          announceSettingFailed("attach-mode-status", () => saveAttachMode(value));
          return;
        }
        announceSettingSaved("attach-mode-status");
      },
    );
  }

  // ── Vị trí khung: đẩy trang ↔ khung bên trình duyệt ──
  // Nguồn sự thật là lib/panelMode.js (nạp trước file này). Ở đây chỉ vẽ và lưu.
  const PM = globalThis.__TLND_PANEL_MODE__ || null;
  let panelMode = "push";

  function renderPanelMode() {
    if (!$panelModePush || !$panelModeSide) return;
    const hoTro = !!PM && PM.hoTroKhungBen();
    const ben = panelMode === "sidepanel";
    $panelModePush.classList.toggle("on", !ben);
    $panelModePush.setAttribute("aria-checked", ben ? "false" : "true");
    $panelModeSide.classList.toggle("on", ben);
    $panelModeSide.setAttribute("aria-checked", ben ? "true" : "false");
    $panelModeSide.disabled = !hoTro;
    if ($panelModeNote) {
      $panelModeNote.hidden = hoTro;
      if (!hoTro) {
        $panelModeNote.textContent =
          "Trình duyệt này chưa có khung bên (cần Chrome/Edge 114 trở lên). "
          + "Trợ lý sẽ luôn dùng chế độ đẩy trang.";
      }
    }
  }

  async function restorePanelMode() {
    if (!PM) return;
    panelMode = await PM.cheDoHieuLuc();
    renderPanelMode();
  }

  async function chuyenCheDo(value, daMoKhungBen) {
    if (!PM) return;
    const truoc = panelMode;
    if (value === truoc) return;
    panelMode = value;
    renderPanelMode();
    try {
      await PM.ghiCheDo(value);
    } catch (_) {
      panelMode = truoc;
      renderPanelMode();
      // Không kèm Thử lại: chuyển sang khung bên phải mở trong chính cú bấm của cán bộ.
      announceSettingFailed("panel-mode-status");
      return;
    }
    announceSettingSaved("panel-mode-status");
    // background nghe storage.onChanged rồi đặt openPanelOnActionClick, đường sidebar
    // cho từng tab, VÀ báo panelModeChanged cho mọi tab. Đường riêng dưới đây chỉ thêm
    // moKhung cho đúng tab công dân vừa bấm — tab đó phải thấy khung mở ra ngay.
    await sendToContent({ action: "panelModeChanged", mode: value, moKhung: value === "push" });
    if (value === "sidepanel") {
      // Khung đẩy trang (chính là cái đang chạy đoạn code này) sắp bị content.js gỡ.
      if (EMBEDDED && !daMoKhungBen) {
        setStatus("Đã chuyển sang khung bên. Bấm biểu tượng Trợ lý trên thanh công cụ để mở.", true);
      }
      return;
    }
    if (!EMBEDDED) {
      // Đang Ở TRONG khung bên mà chọn đẩy trang: content.js vừa dựng khung trên
      // trang, đóng khung bên này lại — để cả hai cùng sống là hai bản sidebar
      // cùng thao tác trên một hồ sơ.
      setTimeout(() => { try { window.close(); } catch (_) {} }, 150);
    }
  }

  $panelModePush?.addEventListener("click", () => {
    markActivity();
    void chuyenCheDo("push", false);
  });

  $panelModeSide?.addEventListener("click", () => {
    markActivity();
    if (!PM || panelMode === "sidepanel" || $panelModeSide.disabled) return;
    // sidePanel.open() phải nằm TRONG cú bấm: mọi await phía trước đều làm mất user
    // gesture và Chrome từ chối thẳng. Vì thế mở trước, ghi cài đặt sau — ngược lại
    // thứ tự thông thường, nhưng đây là ràng buộc của trình duyệt chứ không phải
    // lựa chọn. Chrome < 116 không có open() → daMo=false và báo cách mở bằng tay.
    let daMo = false;
    const tab = Number(TAB_ID);
    if (EMBEDDED && PM.hoTroMoNgay() && tab) {
      try {
        chrome.sidePanel
          .setOptions({ tabId: tab, path: PM.duongSidebar(tab), enabled: true })
          .catch(() => {});
        chrome.sidePanel.open({ tabId: tab }).catch(() => {});
        daMo = true;
      } catch (_) { daMo = false; }
    }
    void chuyenCheDo("sidepanel", daMo);
  });

  function openSettingsScreen() {
    if (!$settingsScreen || !$scrim?.hidden) return;
    if ($pinsScreen) $pinsScreen.hidden = true;
    settingsReturnScrollTop = $messages.scrollTop;
    settingsPreviousSubtitle = $subtitle.textContent;
    settingsResumeHandsfree = handsfree;
    stopVoice();
    stopReplyTts();
    $accPop.hidden = true;
    $accBtn.classList.remove("active");
    $settingsScreen.hidden = false;
    document.body.classList.add("settings-mode");
    $settingsBtn.classList.add("active");
    $settingsBtn.setAttribute("aria-label", "Đóng cài đặt");
    $subtitle.textContent = "Cài đặt";
    void refreshAccountSettings(); // có thể vừa đổi ở máy khác
    markActivity();
    requestAnimationFrame(() => $settingsBackBtn?.focus());
  }

  function closeSettingsScreen({ resumeVoice = true, restoreFocus = true } = {}) {
    if (!$settingsScreen || !document.body.classList.contains("settings-mode")) return;
    $settingsScreen.hidden = true;
    if ($pinsScreen) $pinsScreen.hidden = true;
    document.body.classList.remove("settings-mode");
    $settingsBtn.classList.remove("active");
    $settingsBtn.setAttribute("aria-label", "Mở cài đặt");
    $subtitle.textContent = settingsPreviousSubtitle
      || (document.body.classList.contains("start-mode")
        ? "Sẵn sàng hỗ trợ công dân" : "Hỗ trợ thủ tục hành chính công");
    requestAnimationFrame(() => {
      $messages.scrollTop = settingsReturnScrollTop;
      if (restoreFocus) $settingsBtn?.focus();
    });
    if (resumeVoice && settingsResumeHandsfree && handsfree && voiceCfg.asr) startVoice();
    settingsResumeHandsfree = false;
  }

  $settingsBtn?.addEventListener("click", () => {
    if (!document.body.classList.contains("settings-mode")) openSettingsScreen();
    else closeSettingsScreen();
  });
  $settingsBackBtn?.addEventListener("click", () => closeSettingsScreen());

  // ── Bảng dịch vụ ghim của máy (màn con của Cài đặt) ──
  // Mở từ Cài đặt thì ← quay về Cài đặt; mở từ khung ghim / menu tài khoản thì ← về thẳng hội thoại.
  let pinsBackToChat = false;
  function openPinsScreen({ backToChat = false } = {}) {
    if (!$pinsScreen) return;
    if (!document.body.classList.contains("settings-mode")) openSettingsScreen();
    if (!document.body.classList.contains("settings-mode")) return; // đang ở màn đăng nhập
    pinsBackToChat = backToChat;
    $settingsScreen.hidden = true;
    $pinsScreen.hidden = false;
    $pinsScreen.scrollTop = 0;
    $subtitle.textContent = "Dịch vụ ghim";
    if ($pinsSearch) $pinsSearch.value = "";
    // Lọc sẵn theo lĩnh vực của quầy (nếu đã chọn).
    pinFilter = pinCategories().some((c) => c.id === machinePins.field) ? machinePins.field : "";
    setSettingStatus("pins-status", "");
    renderPinsScreen();
    markActivity();
    requestAnimationFrame(() => $pinsBackBtn?.focus());
  }
  function closePinsScreen() {
    if (pinsBackToChat) { closeSettingsScreen(); return; }
    $pinsScreen.hidden = true;
    $settingsScreen.hidden = false;
    $subtitle.textContent = "Cài đặt";
    requestAnimationFrame(() => $pinsOpenBtn?.focus());
  }
  function pinStatus(text, error = false) {
    setSettingStatus("pins-status", text, { error });
    if (!error && text) settingsStatusTimers.set("pins-status", setTimeout(() => setSettingStatus("pins-status", ""), 2800));
  }
  // Danh sách để tìm/ghim: thẻ danh sách đang hiện, không có thì bản sao gần nhất lưu trên máy.
  function pinSource() {
    return homeServiceList?.items?.length ? homeServiceList.items : pinCatalog.items;
  }
  function pinCategories() {
    return homeServiceList?.items?.length ? homeServiceList.categories || [] : pinCatalog.categories;
  }
  let pinFilter = ""; // "" = tất cả, còn lại = id loại quầy
  function renderPinsUi() {
    const on = machinePins.on;
    for (const sw of [$pinsSetSwitch, $pinsOnSwitch]) {
      sw?.classList.toggle("on", on);
      sw?.setAttribute("aria-checked", String(on));
    }
    const count = `${machinePins.pins.length}/${PIN_MAX}`;
    if ($pinsOpenBtn) $pinsOpenBtn.hidden = !on;
    if ($pinsOpenCount) $pinsOpenCount.textContent = count;
    if ($pinsOnDescription) {
      $pinsOnDescription.textContent = on
        ? "Đang bật — bấm Bắt đầu là hiện ngay khung dịch vụ ghim."
        : "Đang tắt — trợ lý hiện các thủ tục hay dùng như bình thường. Danh sách đã ghim vẫn được giữ.";
    }
    renderStartPins();
  }
  function renderStartPins() {
    if (!$startPins) return;
    const n = machinePins.pins.length;
    $startPins.hidden = !machinePins.on;
    const where = machinePins.name ? `${machinePins.name} · ` : "";
    $startPins.textContent = !machinePins.on ? ""
      : n ? `📌 ${where}Đã ghim sẵn ${n} dịch vụ hay làm — bấm Bắt đầu là chọn được ngay.`
        : `📌 ${where}Đã bật ghim nhưng chưa ghim dịch vụ nào.`;
  }
  function renderPinsScreen() {
    renderPinsUi();
    if (!$pinsScreen || $pinsScreen.hidden) return;
    if ($pinsNameInput && document.activeElement !== $pinsNameInput) $pinsNameInput.value = machinePins.name;
    if ($pinsNameRow) $pinsNameRow.hidden = !machinePins.on;
    if ($pinsConfig) $pinsConfig.hidden = !machinePins.on;
    renderPinField();
    if (!machinePins.on) return;
    renderPinnedRows();
    renderPinResults();
  }
  function pinRowHtml(it) {
    const code = it.code ? `<span class="pins-cd">Mã ${window.escapeHtml(it.code)}</span>` : "";
    return `<span class="tl-ic">${bieuTuongThuTuc(it)}</span>
      <span class="pins-tx"><span class="pins-tn">${window.escapeHtml(it.title)}</span>${code}</span>`;
  }
  function renderPinnedRows() {
    if (!$pinsList) return;
    const byKey = new Map(pinSource().map((it) => [it.key, it]));
    const keys = machinePins.pins;
    if ($pinsCount) $pinsCount.textContent = `${keys.length}/${PIN_MAX}`;
    $pinsList.innerHTML = "";
    if (!keys.length) {
      $pinsList.innerHTML = `<p class="pins-empty">Chưa ghim dịch vụ nào. Tìm và bấm <b>Ghim</b> ở danh sách bên dưới.</p>`;
      return;
    }
    keys.forEach((key, i) => {
      // Key không có trong danh sách của tài khoản đang đăng nhập: vẫn hiện để cán bộ bỏ ghim được.
      const it = byKey.get(key) || { key, title: "Thủ tục không có trong danh sách của tài khoản này", icon: "📄" };
      const row = document.createElement("div");
      row.className = "pins-row";
      row.innerHTML = `<span class="pins-no" aria-hidden="true">${i + 1}</span>${pinRowHtml(it)}`;
      const acts = document.createElement("span");
      acts.className = "pins-acts";
      const act = (label, text, disabled, fn, cls = "") => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = cls;
        b.textContent = text;
        b.setAttribute("aria-label", label);
        b.disabled = disabled;
        b.addEventListener("click", () => { markActivity(); fn(); });
        acts.appendChild(b);
      };
      act(`Đưa lên: ${it.title}`, "↑", i === 0, () => movePin(i, -1));
      act(`Đưa xuống: ${it.title}`, "↓", i === keys.length - 1, () => movePin(i, 1));
      act(`Bỏ ghim: ${it.title}`, "✕", false, () => togglePin(key, it.title), "del");
      row.appendChild(acts);
      $pinsList.appendChild(row);
    });
  }
  function renderPinResults() {
    if (!$pinsResults) return;
    const items = pinSource();
    $pinsResults.innerHTML = "";
    if (!items.length) {
      $pinsResults.innerHTML = `<p class="pins-empty">Máy này chưa có danh sách thủ tục. Quay lại, bấm
        <b>Bắt đầu làm thủ tục</b> một lần để trợ lý tải danh sách rồi mở lại bảng này.</p>`;
      return;
    }
    // Cùng cách tìm với màn "Danh sách thủ tục": bỏ dấu, đủ mọi từ, hoặc theo mã TTHC.
    const query = $pinsSearch?.value || "";
    const ql = foldVi(query).trim();
    const words = ql.split(/\s+/).filter(Boolean);
    const match = (it) => !ql || codeMatches(it.code, query)
      || words.every((w) => [it.title, it.subtitle, it.label].map(foldVi).join(" ").includes(w));
    const cats = pinCategories();
    if (pinFilter && !cats.some((c) => c.id === pinFilter)) pinFilter = "";
    renderPinFilters(items, cats);
    let found = items.filter((it) => (!pinFilter || it.category === pinFilter) && match(it));
    let note = "";
    // Gõ tìm mà lĩnh vực đang lọc không có → tìm trên mọi thủ tục, báo rõ để cán bộ không tưởng thủ tục không có.
    if (!found.length && ql && pinFilter) {
      found = items.filter(match);
      if (found.length) note = "Không có trong lĩnh vực đang lọc — hiện kết quả từ tất cả thủ tục.";
    }
    if (note) {
      const p = document.createElement("p");
      p.className = "pins-empty";
      p.textContent = note;
      $pinsResults.appendChild(p);
    }
    if (!found.length) {
      $pinsResults.innerHTML = `<p class="pins-empty">Không tìm thấy thủ tục phù hợp. Thử tên ngắn hơn hoặc mã thủ tục.</p>`;
      return;
    }
    const LIMIT = 40;
    found.slice(0, LIMIT).forEach((it) => {
      const pinned = machinePins.pins.includes(it.key);
      const row = document.createElement("div");
      row.className = "pins-row";
      row.innerHTML = pinRowHtml(it);
      const b = document.createElement("button");
      b.type = "button";
      b.className = pinned ? "pins-tg on" : "pins-tg";
      b.textContent = pinned ? "✓ Đã ghim" : "Ghim";
      b.setAttribute("aria-pressed", String(pinned));
      b.setAttribute("aria-label", `${pinned ? "Bỏ ghim" : "Ghim"}: ${it.title}`);
      b.addEventListener("click", () => { markActivity(); togglePin(it.key, it.title); });
      row.appendChild(b);
      $pinsResults.appendChild(row);
    });
    if (found.length > LIMIT) {
      const more = document.createElement("p");
      more.className = "pins-empty";
      more.textContent = `Đang hiện ${LIMIT}/${found.length} thủ tục — gõ thêm tên hoặc mã để lọc.`;
      $pinsResults.appendChild(more);
    }
  }
  function renderPinFilters(items, cats) {
    if (!$pinsFilters) return;
    $pinsFilters.hidden = !cats.length;
    $pinsFilters.innerHTML = "";
    if (!cats.length) return;
    const chip = (id, label) => {
      const n = id ? items.filter((it) => it.category === id).length : items.length;
      if (!n && id !== pinFilter) return; // lĩnh vực tài khoản này không có thủ tục nào
      const b = document.createElement("button");
      b.type = "button";
      b.className = pinFilter === id ? "on" : "";
      b.setAttribute("aria-pressed", String(pinFilter === id));
      b.innerHTML = `${window.escapeHtml(label)} <i>${n}</i>`;
      b.addEventListener("click", () => { markActivity(); pinFilter = id; renderPinResults(); });
      $pinsFilters.appendChild(b);
    };
    chip("", "Tất cả");
    cats.forEach((c) => chip(c.id, c.label));
  }
  function renderPinField() {
    if (!$pinsFieldRow || !$pinsFieldSelect) return;
    const cats = pinCategories();
    $pinsFieldRow.hidden = !machinePins.on || !cats.length;
    if ($pinsFieldRow.hidden) return;
    const opts = [["", "Chưa chọn"], ...cats.map((c) => [c.id, c.label])];
    $pinsFieldSelect.innerHTML = opts
      .map(([id, label]) => `<option value="${window.escapeHtml(id)}">${window.escapeHtml(label)}</option>`).join("");
    $pinsFieldSelect.value = cats.some((c) => c.id === machinePins.field) ? machinePins.field : "";
  }
  function pinsChanged() {
    saveMachinePins();
    renderPinsScreen();
    refreshHomePins();
  }
  function togglePin(key, title) {
    const i = machinePins.pins.indexOf(key);
    if (i >= 0) {
      machinePins.pins.splice(i, 1);
      pinStatus(`Đã bỏ ghim: ${title}`);
    } else if (machinePins.pins.length >= PIN_MAX) {
      pinStatus(`Tối đa ${PIN_MAX} dịch vụ — bỏ bớt trước khi ghim thêm.`, true);
      return;
    } else {
      machinePins.pins.push(key);
      pinStatus(`Đã ghim: ${title} (số ${machinePins.pins.length})`);
    }
    pinsChanged();
  }
  function movePin(i, delta) {
    const j = i + delta;
    if (j < 0 || j >= machinePins.pins.length) return;
    const pins = machinePins.pins;
    [pins[i], pins[j]] = [pins[j], pins[i]];
    pinsChanged();
    // Giữ tiêu điểm trên nút vừa bấm ở dòng mới để bấm tiếp nhiều lần.
    const btn = $pinsList?.children[j]?.querySelectorAll(".pins-acts button")[delta < 0 ? 0 : 1];
    if (btn && !btn.disabled) btn.focus();
  }
  function setMachinePinsOn(on) {
    machinePins.on = on;
    pinsChanged();
  }
  $pinsSetSwitch?.addEventListener("click", () => { markActivity(); setMachinePinsOn(!machinePins.on); });
  $pinsOnSwitch?.addEventListener("click", () => { markActivity(); setMachinePinsOn(!machinePins.on); });
  $pinsOpenBtn?.addEventListener("click", () => openPinsScreen());
  $pinsBackBtn?.addEventListener("click", () => closePinsScreen());
  $pinsSearch?.addEventListener("input", () => { markActivity(); renderPinResults(); });
  $pinsFieldSelect?.addEventListener("change", () => {
    markActivity();
    machinePins.field = $pinsFieldSelect.value;
    pinFilter = machinePins.field;
    saveMachinePins();
    renderPinResults();
  });
  $pinsNameInput?.addEventListener("input", () => {
    machinePins.name = $pinsNameInput.value.trim().slice(0, 60);
    saveMachinePins();
    renderStartPins();
    refreshHomePins();
  });
  document.getElementById("acc-pins-btn")?.addEventListener("click", (e) => {
    e.stopPropagation();
    openPinsScreen({ backToChat: true });
  });
  try {
    chrome.storage.local.get([MACHINE_PINS_KEY, MACHINE_PIN_CATALOG_KEY], (res) => {
      if (chrome.runtime.lastError) return;
      machinePins = cleanMachinePins(res?.[MACHINE_PINS_KEY]);
      const saved = res?.[MACHINE_PIN_CATALOG_KEY];
      if (!pinCatalog.items.length && Array.isArray(saved?.items)) {
        pinCatalog = { items: saved.items, categories: Array.isArray(saved.categories) ? saved.categories : [] };
      }
      renderPinsScreen();
      refreshHomePins();
    });
  } catch (_) { /* không đọc được storage: chạy như máy chưa ghim */ }
  $preferScanSwitch?.addEventListener("click", () => {
    savePreferScan(!preferScan);
  });
  $renameFilesSwitch?.addEventListener("click", () => {
    markActivity();
    void saveRenameAttachmentFiles(!renameAttachmentFiles);
  });
  $submitterDeclarationSwitch?.addEventListener("click", () => {
    markActivity();
    void saveAccountSetting({ submitterFromDeclaration: !submitterFromDeclaration }, "submitter-declaration-status");
  });
  $walletReuseSwitch?.addEventListener("click", () => {
    markActivity();
    void saveAccountSetting({ reuseWalletDocuments: !reuseWalletDocuments }, "wallet-reuse-status");
  });
  $surveyMau01Switch?.addEventListener("click", () => {
    markActivity();
    void saveAccountSetting({ citizenSurveyMau01: !citizenSurveyMau01 }, "survey-mau01-status");
  });
  $dvcRatingSwitch?.addEventListener("click", () => {
    markActivity();
    void saveAccountSetting({ dvcRatingAssist: !dvcRatingAssist }, "dvc-rating-status");
  });
  // Xem báo cáo: mở trang thống kê và ĐĂNG NHẬP SẴN bằng tài khoản đang dùng. Token đi qua FRAGMENT
  // (#hcc=...) — fragment không gửi lên server nên không lọt log, trang báo cáo tự xoá khỏi thanh địa chỉ.
  // CHỈ trao access token, KHÔNG trao refresh: /auth/refresh xoay vòng sẽ thu hồi refresh token của
  // extension và đá cán bộ ra đăng nhập lại giữa lúc đang làm hồ sơ.
  const $reportBtn = document.getElementById("report-btn");
  $reportBtn?.addEventListener("click", async () => {
    markActivity();
    if ($reportBtn.disabled) return;
    $reportBtn.disabled = true;
    setSettingStatus("report-status", "");
    try {
      // Còn dưới 5 phút thì làm mới trước, để trang báo cáo không hết hạn ngay khi vừa mở.
      const token = await window.tlndAuth.getAccessToken(300);
      if (!token) {
        setSettingStatus("report-status", "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", { error: true });
        return;
      }
      const url = TLND_REPORT_URL_BY_BACKEND[await tlndBaseUrl()];
      if (!url) {
        setSettingStatus("report-status", "Chưa cấu hình trang báo cáo cho máy chủ đang dùng.", { error: true });
        return;
      }
      await chrome.tabs.create({ url: url + "#hcc=" + encodeURIComponent(token) });
    } catch (_) {
      setSettingStatus("report-status", "Không mở được trang báo cáo.", { error: true, retry: () => $reportBtn.click() });
    } finally {
      $reportBtn.disabled = false;
    }
  });
  // Gỡ chặn đăng nhập VNeID: xóa dữ liệu trang của các miền đăng nhập (background clearVneidBlock) rồi mở lại trang chủ
  // DVCQG — vào lại từ link cũ đang mở dễ bị chặn tiếp. Bấm hai lần trong 5 giây vì làm công dân đang đăng nhập bị đăng xuất.
  const $vneidUnblockBtn = document.getElementById("vneid-unblock-btn");
  const VNEID_UNBLOCK_LABEL = "Gỡ chặn";
  const VNEID_UNBLOCK_CONFIRM_MS = 5000;
  let vneidUnblockArmedUntil = 0;
  async function runVneidUnblock() {
    $vneidUnblockBtn.disabled = true;
    setSettingStatus("vneid-unblock-status", "Đang xoá dữ liệu đăng nhập cũ…", { pending: true });
    const res = await resolveWithin(sendToBackground({ action: "clearVneidBlock", tabId: TAB_ID }), CITIZEN_CLEANUP_TIMEOUT_MS);
    $vneidUnblockBtn.disabled = false;
    if (!res?.ok) {
      // Kèm lý do ngắn (tên cookie còn sót / lỗi trình duyệt, không giá trị) để chụp màn hình là chẩn đoán được.
      const why = res ? String(res.reason || res.error || "").slice(0, 120) : "trợ lý không phản hồi";
      setSettingStatus("vneid-unblock-status", `Chưa xoá hết dữ liệu đăng nhập cũ${why ? ` (${why})` : ""}.`,
        { error: true, retry: runVneidUnblock });
      return;
    }
    setSettingStatus("vneid-unblock-status", "✓ Đã gỡ chặn — đang mở lại trang chủ Dịch vụ công.");
    const nav = await resolveWithin(sendToContent({ action: "navigate", url: DVC_HOME_URL }), CITIZEN_NAVIGATE_TIMEOUT_MS);
    if (nav?.ok) return;
    const tabNav = await resolveWithin(
      chrome.tabs.update(Number(TAB_ID), { url: DVC_HOME_URL }).then(() => true),
      CITIZEN_NAVIGATE_TIMEOUT_MS,
    );
    if (!tabNav) setSettingStatus("vneid-unblock-status", "✓ Đã gỡ chặn. Vui lòng mở lại trang chủ Dịch vụ công.");
  }
  $vneidUnblockBtn?.addEventListener("click", () => {
    markActivity();
    if ($vneidUnblockBtn.disabled) return;
    if (Date.now() > vneidUnblockArmedUntil) {
      vneidUnblockArmedUntil = Date.now() + VNEID_UNBLOCK_CONFIRM_MS;
      $vneidUnblockBtn.textContent = "Bấm lần nữa để xác nhận";
      setTimeout(() => {
        if (Date.now() >= vneidUnblockArmedUntil) $vneidUnblockBtn.textContent = VNEID_UNBLOCK_LABEL;
      }, VNEID_UNBLOCK_CONFIRM_MS + 100);
      return;
    }
    vneidUnblockArmedUntil = 0;
    $vneidUnblockBtn.textContent = VNEID_UNBLOCK_LABEL;
    void runVneidUnblock();
  });
  // Kéo: chỉ đổi chữ mẫu + %. Thả tay (change): lưu theo tài khoản, lưu xong cả khung phóng theo.
  $fontScaleRange?.addEventListener("input", () => showFontScalePreview(Number($fontScaleRange.value) || 100));
  $fontScaleRange?.addEventListener("change", () => {
    markActivity();
    const next = clampFontScale((Number($fontScaleRange.value) || 100) / 100);
    if (next === fontScale) return;
    fontScalePending = next;
    void saveAccountSetting({ fontScale: next }, "font-scale-status").finally(() => {
      fontScalePending = null;
      renderFontScaleSetting();
    });
  });
  $attachSplitSwitch?.addEventListener("click", () => {
    markActivity();
    saveAttachmentSettings(!attachSplitDocuments);
  });
  $attachModeMerge?.addEventListener("click", () => {
    markActivity();
    saveAttachMode("merge");
  });
  $attachModeSplit?.addEventListener("click", () => {
    markActivity();
    saveAttachMode("split");
  });
  chrome.storage?.onChanged?.addListener((changes, areaName) => {
    if (areaName !== "local") return;
    let dirty = false;
    if (changes[ATTACH_SPLIT_DOCUMENTS_KEY]) {
      attachSplitDocuments = changes[ATTACH_SPLIT_DOCUMENTS_KEY].newValue === true;
      dirty = true;
    }
    if (changes[ATTACH_MODE_KEY]) {
      attachMode = changes[ATTACH_MODE_KEY].newValue === "split" ? "split" : "merge";
      dirty = true;
    }
    if (dirty) renderAttachmentSettings();
  });

  function showLogin() {
    closeSettingsScreen({ resumeVoice: false, restoreFocus: false });
    forgetAccountSettings();
    $scrim.hidden = false;
    $settingsBtn.hidden = true;
    $accBtn.hidden = true;
    $accBtn.classList.remove("active");
    $accPop.hidden = true;
    stopVoice();
    stopReplyTts();
    setHandsfree(false);
    void prefillLogin().then((hasSaved) => {
      setTimeout(() => {
        if ($scrim.hidden) return;
        if (hasSaved && $loginUser.value && $loginPass.value) $loginBtn?.focus();
        else $loginUser?.focus();
      }, 60);
    });
  }

  function renderAccount() {
    const u = window.tlndAuth.user;
    updateLangBar(); // switch tiếng Mông gate theo tỉnh của tài khoản (Lai Châu)
    if (!u) { $settingsBtn.hidden = true; $accBtn.hidden = true; return; }
    $settingsBtn.hidden = false;
    $accBtn.hidden = false;
    document.getElementById("acc-name").textContent = u.name || u.username;
    const place = [u.xa, u.tinh].filter(Boolean).join(", ");
    document.getElementById("acc-sub").textContent = place || u.username;
  }

  $accBtn?.addEventListener("click", (e) => {
    e.stopPropagation();
    const willOpen = $accPop.hidden;
    $accPop.hidden = !willOpen;
    $accBtn.classList.toggle("active", willOpen);
  });
  document.addEventListener("click", (e) => {
    if (!$accPop.hidden && !$accPop.contains(e.target)) {
      $accPop.hidden = true;
      $accBtn.classList.remove("active");
    }
  });
  document.getElementById("logout-btn")?.addEventListener("click", async () => {
    // Rời phiên → ngừng theo dõi máy quét + nâng mốc (không kéo lại giấy đã quét sau khi
    // đăng nhập lại).
    bumpScanWatermark();
    disconnectScanAgent();
    await window.tlndAuth.logout();
    showLogin();
  });

  $loginForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const u = ($loginUser.value || "").trim();
    const p = $loginPass.value || "";
    if (!u || !p || $loginBtn.disabled) return;
    $loginBtn.disabled = true;
    setLoginNotice("");
    try {
      await window.tlndAuth.login(u, p);
      // Đăng nhập lại CÙNG tài khoản (token hết hạn) thì giữ phiên đang dở. Đổi sang tài khoản
      // KHÁC thì phiên + danh sách thủ tục đang hiện vẫn của tài khoản trước (lọc provinceOnly
      // theo tỉnh tài khoản đó, lượt chat sau còn bị BE trả 403) → dọn về màn bắt đầu.
      const accountSwitched = chatBootStarted && !!chatAccountId && currentAccountId() !== chatAccountId;
      if (CAN_REMEMBER_LOGIN && $rememberLogin.checked) {
        try {
          await window.RememberedLoginStore.save(u, p);
          renderRememberedLoginState(true);
        } catch (error) {
          console.warn("[TLND-Login] Đăng nhập thành công nhưng không lưu được thông tin ghi nhớ:", error);
          renderRememberedLoginState(false);
        }
      } else {
        await clearRememberedLogin();
      }
      $loginPass.value = "";
      $scrim.hidden = true;
      renderAccount();
      void refreshAccountSettings();
      // BASE_URL có thể chưa sẵn nếu người dùng đăng nhập cực nhanh — chờ init voice xong.
      if (!BASE_URL) BASE_URL = await window.tlndBaseUrl();
      window.HCC_BASE_URL = BASE_URL;
      void loadVoiceConfig(); // /voice/config cần token → mới gọi được từ lúc này
      if (accountSwitched) {
        chatAccountId = currentAccountId();
        closeServiceSheet(); // sheet "Tất cả thủ tục" mở dở vẫn cầm danh sách của tài khoản trước
        await returnToStart("account_switch");
      }
      bootChat();
    } catch (err) {
      const invalidRememberedLogin = rememberedLoginLoaded
        && (err?.status === 401 || err?.data?.error === "INVALID_CREDENTIALS");
      if (invalidRememberedLogin) {
        await clearRememberedLogin();
        $loginPass.value = "";
      }
      const message = err?.message || "Đăng nhập thất bại";
      setLoginNotice(invalidRememberedLogin
        ? `${message} Thông tin đã nhớ đã được xóa.`
        : message);
    } finally {
      $loginBtn.disabled = false;
    }
  });

  $rememberLogin?.addEventListener("change", async () => {
    if (!$rememberLogin.checked) await clearRememberedLogin();
  });

  $forgetLoginBtn?.addEventListener("click", async () => {
    await clearRememberedLogin({ clearFields: true, announce: true });
  });

  // authFetch hết đường refresh (401 lần 2) → bật lại màn đăng nhập, chat giữ nguyên.
  window.addEventListener("tlnd-auth-required", showLogin);

  (async () => {
    await restoreAttachmentSettings();
    await restorePanelMode();
    const st = await window.tlndAuth.load();
    if (st?.access) { renderAccount(); void refreshAccountSettings(); bootChat(); }
    else showLogin();
  })();

  console.log(`[TLND] sidebar sẵn sàng — tabId=${TAB_ID}`);
})();
