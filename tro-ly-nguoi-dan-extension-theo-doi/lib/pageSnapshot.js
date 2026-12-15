// Chụp trang cổng ở các mốc của hồ sơ rồi gửi BE (POST /assistant/conversations/{id}/page-snapshots) — dữ liệu gỡ lỗi
// để tái hiện lỗi điền/đính. Chỉ chạy khi /voice/config trả pageSnapshot.enabled (BE tắt được tức thì). Mọi lỗi đều nuốt:
// không bao giờ chặn hay làm chậm luồng chính. DOM do content/page-snapshot.js tuần tự hoá.
(() => {
  "use strict";

  const STUCK_MS = 90000;
  const STUCK_CHECK_MS = 15000;
  const MAX_FRAMES = 6;
  const STEPLOG_MAX = 300;
  const DETAIL_MAX = 300;
  const PAGE_MAX_CHARS = 15000;
  const DEDUPE_TRIGGERS = new Set(["step", "stuck"]);
  // Toast chụp tối đa 15 lần mỗi phiên — cổng hiện nhiều toast "đã lưu" thì không ăn hết hạn mức chụp của phiên.
  const TOAST_MAX = 15;
  // Ảnh màn hình tab cổng (JPEG) gửi kèm DOM: thử chất lượng 60, quá 1,5 MB thì chụp lại ở 35, vẫn quá thì bỏ ảnh.
  // Chrome cho chụp khoảng 2 lần/giây → giãn các lần chụp ít nhất 600 ms (chờ trong hàng chụp, không chặn luồng chính).
  const SHOT_QUALITIES = [60, 35];
  const SHOT_MAX_BYTES = 1.5 * 1024 * 1024;
  const SHOT_GAP_MS = 600;
  const SHOT_TIMEOUT_MS = 5000;
  const JPEG_DATA_URL = "data:image/jpeg;base64,";

  function short(value) {
    try { return (typeof value === "string" ? value : JSON.stringify(value) || "").slice(0, DETAIL_MAX); } catch (_) {
      return "";
    }
  }

  function parseTail(message, prefix) {
    try { return JSON.parse(message.slice(prefix.length)); } catch (_) { return null; }
  }

  function b64ToBytes(b64) {
    const bin = atob(b64);
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i += 1) out[i] = bin.charCodeAt(i);
    return out;
  }

  async function sha256(text) {
    const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
    return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
  }

  // Khoá trang: đổi khoá = sang bước mới của cổng → chụp mốc "step".
  function pageKey(ps) {
    let where = "";
    try { const u = new URL(ps.url || ""); where = u.host + u.pathname; } catch (_) { where = String(ps.url || ""); }
    return [where, ps.wizardStep, ps.formKind, ps.attachmentTarget, ps.lcStep, ps.ltStep, ps.bnTab, ps.agencyBlock,
      ps.loginPage, ps.infoModal].map((v) => (v == null ? "" : String(v))).join("|");
  }

  function hasAttachError(r) {
    return !!r && ((Array.isArray(r.errors) && r.errors.length > 0) || Number(r.failed) > 0
      || Number(r.dossiersFailed) > 0);
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  // Hết giờ thì coi như không có kết quả (null) — API chụp của trình duyệt treo cũng không giữ hàng chụp mãi.
  function withTimeout(promise, ms) {
    let timer = 0;
    return Promise.race([
      Promise.resolve(promise).catch(() => null),
      new Promise((resolve) => { timer = setTimeout(() => resolve(null), ms); }),
    ]).finally(() => clearTimeout(timer));
  }

  // Tab cổng đang là tab HIỂN THỊ trong cửa sổ của nó: chụp màn hình lấy tab đang hiện của cửa sổ, tab cổng nằm nền thì
  // ảnh là của tab khác → không chụp. `hidden` = sidebar (nhúng trong tab cổng) bị ẩn: tab nền hoặc cửa sổ thu nhỏ.
  function tabVisible(tab) {
    return !!tab && tab.active === true && tab.discarded !== true && tab.hidden !== true
      && Number.isInteger(tab.windowId) && tab.windowId >= 0;
  }

  function sameHost(a, b) {
    try { return new URL(a).host === new URL(b).host; } catch (_) { return true; }
  }

  // Theo dõi ca sửa: mốc BE nhận (schemas.py); mốc "chat" chỉ gửi về ca sửa.
  const BE_TRIGGERS = new Set(["step", "fill", "attach", "submit", "error", "stuck", "toast", "submitted", "bug_report"]);

  window.tlndCreatePageSnapshot = function create({ api, sendToContent, getState, getConfig, extVersion, kiosk,
    screen, watch }) {
    let conv = "";
    let seq = 0;
    let sent = 0;
    let lastHash = "";
    let lastPageKey = "";
    let lastPage = {};
    let chain = Promise.resolve();
    let actionLog = [];
    let stuckKey = "";
    let stuckSince = 0;
    let stuckDone = "";
    let toasts = 0;
    let lastShotAt = 0;

    function beConfig() {
      const c = getConfig()?.pageSnapshot;
      return c && c.enabled === true ? c : null;
    }

    // Theo dõi ca sửa (theo-doi/theo-doi.js) bật thì luôn chụp, kèm ảnh, không cần cờ BE và không cần hội thoại.
    function watching() {
      try { return !!watch && watch.active() === true; } catch (_) { return false; }
    }

    function config() {
      const c = beConfig();
      if (!watching()) return c;
      return { ...(c || { maxPerConversation: 200 }), enabled: true };
    }

    function syncConversation() {
      const id = String(api.conversationId || "");
      if (id === conv) return id;
      conv = id;
      seq = 0;
      sent = 0;
      lastHash = "";
      actionLog = [];
      toasts = 0;
      return id;
    }

    function enabled() {
      const c = config();
      if (!c) return false;
      const id = syncConversation();
      if (watching()) return true;
      return !!id && sent < (Number(c.maxPerConversation) || 200);
    }

    function toBe(trigger) {
      const c = beConfig();
      return !!c && !!conv && BE_TRIGGERS.has(trigger) && sent < (Number(c.maxPerConversation) || 200);
    }

    // Lệnh thao tác sidebar gửi xuống trang và kết quả engine trả về — phần nhật ký frame không thấy.
    function logAction(payload, res) {
      if (!config() || (!syncConversation() && !watching())) return;
      actionLog.push({ t: Date.now(), src: "sidebar", action: String(payload?.action || ""), result: short(res) });
      if (actionLog.length > STEPLOG_MAX) actionLog.splice(0, actionLog.length - STEPLOG_MAX);
    }

    async function upload(convId, form) {
      for (let attempt = 0; attempt < 2; attempt += 1) {
        try {
          const res = await api.sendPageSnapshot(convId, form);
          if (res.ok) { sent += 1; return; }
          if (res.status === 429) { sent = Infinity; return; }
          if (res.status >= 400 && res.status < 500) return;
        } catch (_) { /* thử lại 1 lần rồi bỏ */ }
      }
    }

    // Ảnh màn hình tab cổng (screen = {getTab, capture} do sidebar cấp; kiosk / trình duyệt thiếu API thì không có).
    // CHỈ chụp khi đang theo dõi ca sửa và chỉ gửi về ca sửa: bản chụp gửi BE không kèm ảnh (người dùng gỡ ảnh khỏi bản chính,
    // cờ pageSnapshot.screenshot của BE không còn tác dụng).
    // Trả {bytes, url} hoặc null. Chỉ chụp khi tab cổng đang hiển thị trước VÀ sau lần chụp (người dùng chuyển tab giữa
    // chừng thì ảnh có thể là tab khác → bỏ). Lỗi quyền (thiếu activeTab), quá giới hạn 2 lần/giây… → null, vẫn gửi DOM.
    async function screenshot() {
      try {
        if (!watching() || !screen || typeof screen.getTab !== "function"
          || typeof screen.capture !== "function") return null;
        const before = await withTimeout(screen.getTab(), SHOT_TIMEOUT_MS);
        if (!tabVisible(before)) return null;
        for (const quality of SHOT_QUALITIES) {
          const wait = lastShotAt + SHOT_GAP_MS - Date.now();
          if (wait > 0) await sleep(wait);
          lastShotAt = Date.now();
          const dataUrl = await withTimeout(screen.capture(before.windowId, quality), SHOT_TIMEOUT_MS);
          if (typeof dataUrl !== "string" || !dataUrl.startsWith(JPEG_DATA_URL)) return null;
          const bytes = b64ToBytes(dataUrl.slice(JPEG_DATA_URL.length));
          if (bytes.length > SHOT_MAX_BYTES) continue;
          const after = await withTimeout(screen.getTab(), SHOT_TIMEOUT_MS);
          if (!tabVisible(after) || after.windowId !== before.windowId) return null;
          return { bytes, url: String(after.url || before.url || "") };
        }
      } catch (_) { /* ảnh chỉ là phụ — mọi lỗi bỏ ảnh */ }
      return null;
    }

    async function run(trigger, page) {
      if (!enabled()) return;
      const convId = conv;
      const nonce = `${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`;
      // Toast chỉ sống vài giây → chụp ngay, ảnh màn hình chụp song song với DOM; mốc khác chờ lớp phủ "Đang xử lý…"
      // của cổng tắt (content/page-snapshot.js) rồi mới chụp ảnh để ảnh khớp DOM.
      const toast = trigger === "toast";
      const shotNow = toast ? screenshot() : null;
      const res = await sendToContent({ action: "pageSnapshotCapture", nonce, settle: !toast });
      if (!res?.ok || !Array.isArray(res.frames) || !res.frames.length || convId !== syncConversation()) return;
      const frames = res.frames.slice(0, MAX_FRAMES);
      const steplog = [
        ...actionLog.splice(0),
        ...frames.flatMap((f, n) => (Array.isArray(f.steplog) ? f.steplog : []).map((s) => ({ ...s, frame: n }))),
      ].sort((a, b) => (a.t || 0) - (b.t || 0)).slice(-STEPLOG_MAX);
      const hash = await sha256(frames.map((f) => f.html || "").join("|"));
      if (DEDUPE_TRIGGERS.has(trigger) && hash === lastHash && !steplog.length) return;
      lastHash = hash;
      let pageJson = "";
      try { pageJson = JSON.stringify(page || {}); } catch (_) { pageJson = ""; }
      const meta = {
        seq: seq++,
        trigger,
        at: Date.now(),
        url: String(frames[0].url || "").slice(0, 2000),
        page: pageJson && pageJson.length <= PAGE_MAX_CHARS ? (page || {}) : {},
        extVersion: String(extVersion || "").slice(0, 32),
        kiosk: !!kiosk,
        frames: frames.map((f, n) => ({ n, url: String(f.url || "").slice(0, 2000), truncated: !!f.truncated })),
        steplog,
      };
      const form = new FormData();
      form.append("meta", JSON.stringify(meta));
      frames.forEach((f, n) => {
        form.append("frame", new Blob([b64ToBytes(f.html || "")], { type: "application/gzip" }), `frame-${n}.html.gz`);
      });
      const shot = await (shotNow || screenshot());
      if (toBe(trigger)) await upload(convId, form);  // BE: chỉ DOM, không ảnh
      if (watching()) {
        // Tab đã sang trang của host khác so với DOM vừa chụp → ảnh không cùng trang, bỏ.
        if (shot && sameHost(shot.url, meta.url) && convId === syncConversation()) {
          form.append("screenshot", new Blob([shot.bytes], { type: "image/jpeg" }), "screenshot.jpg");
        }
        form.append("conv", convId);
        await watch.send(form);
      }
    }

    function capture(trigger, page = lastPage) {
      if (!enabled()) return;
      chain = chain.then(() => run(trigger, page)).catch(() => {});
    }

    // Gọi ở đầu ask(): đọc lệnh máy sắp gửi BE để biết mốc (đổi bước trang, xong điền, xong đính, bấm nộp, lỗi).
    function onAsk(message) {
      // Theo dõi ca sửa: câu cán bộ / công dân gõ hoặc nói cũng là một bước (nhật ký + ảnh lúc đó).
      if (typeof message === "string" && !message.startsWith("__") && message.trim() && watching()) {
        syncConversation();  // đổi hội thoại thì nhật ký cũ bị xoá: xoá trước khi ghi câu này, không phải sau
        actionLog.push({ t: Date.now(), src: "user", detail: short(message) });
        if (actionLog.length > STEPLOG_MAX) actionLog.splice(0, actionLog.length - STEPLOG_MAX);
        capture("chat");
        return;
      }
      if (typeof message !== "string" || !message.startsWith("__") || !config()) return;
      if (message.startsWith("__event:page_status:")) {
        const ps = parseTail(message, "__event:page_status:");
        if (!ps) return;
        lastPage = ps;
        const key = pageKey(ps);
        if (key !== lastPageKey) {
          lastPageKey = key;
          capture("step", ps);
        }
        return;
      }
      for (const name of ["fill_report", "owner_fill_report"]) {
        const prefix = `__action:${name}:`;
        if (message.startsWith(prefix)) {
          const r = parseTail(message, prefix) || {};
          capture((r.notFound || []).length || (r.errors || []).length ? "error" : "fill");
          return;
        }
      }
      for (const name of ["attach_report", "authorization_attach_report"]) {
        const prefix = `__action:${name}:`;
        if (message.startsWith(prefix)) {
          capture(hasAttachError(parseTail(message, prefix)) ? "error" : "attach");
          return;
        }
      }
      if (message.startsWith("__event:submit_clicked")) capture("submit");
      // Cổng đã báo nộp thành công (sidebar gửi một lần mỗi hồ sơ) — mốc "submit" chụp lúc bấm, trang còn "Đang xử lý".
      else if (message.startsWith("__event:submitted")) capture("submitted");
      else if (message === "__event:pipeline_error") capture("error");
    }

    // Toast mới của cổng (content/page-snapshot.js báo lên): ghi câu toast vào nhật ký rồi chụp ngay khi toast còn trên trang.
    function onToast(text) {
      if (!enabled() || toasts >= TOAST_MAX) return;
      toasts += 1;
      actionLog.push({ t: Date.now(), src: "toast", detail: short(String(text || "")) });
      if (actionLog.length > STEPLOG_MAX) actionLog.splice(0, actionLog.length - STEPLOG_MAX);
      capture("toast");
    }

    // Cùng trạng thái hội thoại + cùng trang quá 90 giây → chụp một lần cho cặp đó (thường là kẹt chờ trang).
    setInterval(() => {
      if (!enabled()) return;
      const key = `${conv}|${getState() || ""}|${lastPageKey}`;
      if (key !== stuckKey) { stuckKey = key; stuckSince = Date.now(); return; }
      if (stuckDone !== key && Date.now() - stuckSince >= STUCK_MS) {
        stuckDone = key;
        capture("stuck");
      }
    }, STUCK_CHECK_MS);

    return { onAsk, logAction, capture, onToast };
  };
})();
