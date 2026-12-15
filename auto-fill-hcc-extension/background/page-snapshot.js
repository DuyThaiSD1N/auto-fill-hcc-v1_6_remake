// Chụp trang cổng ở các mốc hồ sơ → BE POST /api/v1/dossiers/{dossierId}/page-snapshots — dữ liệu gỡ lỗi để tái hiện
// lỗi điền/đính. Đặt ở background, không ở popup: panel tự thu nhỏ sau khi điền, sang trang mới chỉ còn bong bóng (không
// có popup) nên mốc nộp sẽ lỡ. Chỉ chụp khi tab đã có mã hồ sơ (sau lượt Điền/Đính đầu, autofill_session_<tab>) và
// /procedures trả pageSnapshot.enabled (popup ghi vào CONFIG_KEY). Mọi lỗi đều nuốt: không chặn luồng chính.
// DOM do content/page-snapshot.js tuần tự hoá. Dùng chung base, token, cách làm mới token với mốc nộp: SUBMIT_WATCH_KEY,
// fetchWithTimeout, refreshSubmitTokens khai ở background.js.
(() => {
  "use strict";
  const CONFIG_KEY = "autofill_page_snapshot";
  const MAX_FRAMES = 6;
  const STEPLOG_MAX = 300;
  const DETAIL_MAX = 300;
  const CAPTURE_TIMEOUT_MS = 30000;
  // Toast chụp tối đa 15 lần mỗi hồ sơ — cổng hiện nhiều toast "đã lưu" thì không ăn hết hạn mức chụp.
  const TOAST_MAX = 15;
  const INFRA_STATUS = new Set([502, 503, 504]);
  const EXT_VERSION = (() => {
    try { return String(chrome.runtime.getManifest().version || "").slice(0, 32); } catch (_) { return ""; }
  })();

  const dossiers = new Map();
  const actionLogs = new Map();
  const chains = new Map();
  const submitClicks = new Set();

  function dossierState(id) {
    if (!dossiers.has(id)) dossiers.set(id, { seq: 0, sent: 0, stopped: false, lastHash: "", toasts: 0 });
    return dossiers.get(id);
  }

  function short(value) {
    try { return (typeof value === "string" ? value : JSON.stringify(value) || "").slice(0, DETAIL_MAX); } catch (_) {
      return "";
    }
  }

  function pushLog(tabId, entry) {
    const log = actionLogs.get(tabId) || [];
    log.push({ t: Date.now(), ...entry });
    if (log.length > STEPLOG_MAX) log.splice(0, log.length - STEPLOG_MAX);
    actionLogs.set(tabId, log);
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

  // Lệnh tới MỌI frame (frame con cần mã một lần để trả DOM cho frame cha); chỉ khung trên cùng trả lời.
  function askTab(tabId, payload) {
    return new Promise((resolve) => {
      const timer = setTimeout(() => resolve(null), CAPTURE_TIMEOUT_MS);
      try {
        chrome.tabs.sendMessage(tabId, payload, (res) => {
          void chrome.runtime.lastError;
          clearTimeout(timer);
          resolve(res || null);
        });
      } catch (_) {
        clearTimeout(timer);
        resolve(null);
      }
    });
  }

  /** Số HTTP của lần gửi cuối (0 = không gửi được). */
  async function upload(dossierId, form) {
    const store = await chrome.storage.local.get([SUBMIT_WATCH_KEY, "auth_tokens"]);
    const conf = store?.[SUBMIT_WATCH_KEY] || {};
    const bases = [...new Set([conf.base, ...(Array.isArray(conf.bases) ? conf.bases : [])]
      .map((b) => String(b || "").trim().replace(/\/+$/, "")).filter(Boolean))];
    let tokens = store?.auth_tokens;
    if (!bases.length || !tokens?.accessToken) return 0;
    const post = (base) => fetchWithTimeout(`${base}/api/v1/dossiers/${encodeURIComponent(dossierId)}/page-snapshots`, {
      method: "POST", headers: { Authorization: "Bearer " + tokens.accessToken }, body: form,
    });
    for (const base of bases) {
      let res;
      try { res = await post(base); } catch (_) { continue; }
      if (INFRA_STATUS.has(res.status)) continue;
      if (res.status === 401 && tokens.refreshToken) {
        const next = await refreshSubmitTokens(base, tokens);
        if (!next) return 401;
        tokens = next;
        try { res = await post(base); } catch (_) { continue; }
      }
      return res.status;
    }
    return 0;
  }

  async function run(tabId, trigger) {
    const sessionKey = "autofill_session_" + tabId;
    const store = await chrome.storage.local.get([CONFIG_KEY, sessionKey]);
    const conf = store?.[CONFIG_KEY];
    const session = store?.[sessionKey];
    const dossierId = String(session?.dossierId || "").trim();
    if (conf?.enabled !== true || !dossierId) {
      actionLogs.delete(tabId);
      return;
    }
    // Đã bấm nộp: mã hồ sơ còn giữ trên tab tới lượt Điền/Đính sau → trang cán bộ đi tiếp không thuộc hồ sơ này.
    if (session.dossierSubmitted && trigger !== "submit" && trigger !== "submitted") return;
    const st = dossierState(dossierId);
    if (st.stopped || st.sent >= (Number(conf.maxPerDossier) || 50)) return;
    const nonce = `${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`;
    // Toast chỉ sống vài giây → chụp ngay; mốc khác chờ lớp phủ "Đang xử lý…" của cổng tắt (content/page-snapshot.js).
    const res = await askTab(tabId, { action: "pageSnapshotCapture", nonce, settle: trigger !== "toast" });
    if (!res?.ok || !Array.isArray(res.frames) || !res.frames.length) return;
    const frames = res.frames.slice(0, MAX_FRAMES);
    const steplog = [
      ...(actionLogs.get(tabId) || []).splice(0),
      ...frames.flatMap((f, n) => (Array.isArray(f.steplog) ? f.steplog : []).map((s) => ({ ...s, frame: n }))),
    ].sort((a, b) => (a.t || 0) - (b.t || 0)).slice(-STEPLOG_MAX);
    const hash = await sha256(frames.map((f) => f.html || "").join("|"));
    if (trigger === "step" && hash === st.lastHash && !steplog.length) return;
    st.lastHash = hash;
    const meta = {
      seq: st.seq++,
      trigger,
      at: Date.now(),
      url: String(frames[0].url || "").slice(0, 2000),
      page: {},
      extVersion: EXT_VERSION,
      kiosk: false,
      frames: frames.map((f, n) => ({ n, url: String(f.url || "").slice(0, 2000), truncated: !!f.truncated })),
      steplog,
    };
    const form = new FormData();
    form.append("meta", JSON.stringify(meta));
    frames.forEach((f, n) => {
      form.append("frame", new Blob([b64ToBytes(f.html || "")], { type: "application/gzip" }), `frame-${n}.html.gz`);
    });
    const status = await upload(dossierId, form);
    if (status >= 200 && status < 300) st.sent += 1;
    // 403 = BE tắt chụp, 429 = hồ sơ đã đủ bản chụp → thôi chụp hồ sơ này tới khi service worker nạp lại.
    else if (status === 403 || status === 429) st.stopped = true;
  }

  function capture(tabId, trigger) {
    if (!tabId) return;
    const next = (chains.get(tabId) || Promise.resolve()).then(() => run(tabId, trigger)).catch(() => {});
    chains.set(tabId, next);
  }

  chrome.runtime.onMessage.addListener((msg, sender) => {
    const action = msg?.action;
    // Popup báo xong điền / đính kèm (kết quả engine vào nhật ký bản chụp).
    if (action === "pageSnapshotMark") {
      const tabId = Number(msg.tabId);
      if (!tabId) return undefined;
      pushLog(tabId, { src: "panel", action: short(String(msg.source || "")), result: short(String(msg.result || "")) });
      capture(tabId, String(msg.trigger || ""));
      return undefined;
    }
    const tabId = sender?.tab?.id;
    if (!tabId) return undefined;
    if (action === "pageSnapshotStep") capture(tabId, "step");
    else if (action === "pageSnapshotToast") {
      void chrome.storage.local.get(["autofill_session_" + tabId]).then((s) => {
        const st = dossierState(String(s?.["autofill_session_" + tabId]?.dossierId || "").trim() || "_");
        if (st.toasts >= TOAST_MAX) return;
        st.toasts += 1;
        pushLog(tabId, { src: "toast", detail: short(String(msg.text || "")) });
        capture(tabId, "toast");
      }, () => {});
    } else if (action === "dossierSubmitClicked") {
      // Trang tải lại thì content gửi lại cú bấm chưa chắc tới (cùng clickId) → chỉ chụp lần đầu.
      const clickId = String(msg.clickId || "");
      if (clickId && submitClicks.has(clickId)) return undefined;
      if (submitClicks.size > 200) submitClicks.clear();
      if (clickId) submitClicks.add(clickId);
      capture(tabId, "submit");
    } else if (action === "dossierSubmitSeen") capture(tabId, "submitted");
    return undefined;
  });
  chrome.tabs.onRemoved.addListener((tabId) => {
    actionLogs.delete(tabId);
    chains.delete(tabId);
  });
})();
