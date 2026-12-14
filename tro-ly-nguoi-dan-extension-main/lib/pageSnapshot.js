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

  window.tlndCreatePageSnapshot = function create({ api, sendToContent, getState, getConfig, extVersion, kiosk }) {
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

    function config() {
      const c = getConfig()?.pageSnapshot;
      return c && c.enabled === true ? c : null;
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
      if (!c || !syncConversation()) return false;
      return sent < (Number(c.maxPerConversation) || 200);
    }

    // Lệnh thao tác sidebar gửi xuống trang và kết quả engine trả về — phần nhật ký frame không thấy.
    function logAction(payload, res) {
      if (!config() || !syncConversation()) return;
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

    async function run(trigger, page) {
      if (!enabled()) return;
      const convId = conv;
      const nonce = `${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`;
      // Toast chỉ sống vài giây → chụp ngay; mốc khác chờ lớp phủ "Đang xử lý…" của cổng tắt (content/page-snapshot.js).
      const res = await sendToContent({ action: "pageSnapshotCapture", nonce, settle: trigger !== "toast" });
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
      await upload(convId, form);
    }

    function capture(trigger, page = lastPage) {
      if (!enabled()) return;
      chain = chain.then(() => run(trigger, page)).catch(() => {});
    }

    // Gọi ở đầu ask(): đọc lệnh máy sắp gửi BE để biết mốc (đổi bước trang, xong điền, xong đính, bấm nộp, lỗi).
    function onAsk(message) {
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
