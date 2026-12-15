// Bộ ghi theo dõi ca sửa ở background (Auto Fill, 14/12/2026). Nạp sau theo-doi/theo-doi.js (background.js importScripts).
//
// Nguồn sự kiện:
// - panel (popup.html, theo-doi/panel-hook.js): lệnh điền / đính xuống trang, dòng trạng thái panel, lượt gọi backend (mã req),
//   gửi {action: "hccTheoDoi", trigger?, entry} — trigger có thì chụp một bước;
// - tab cổng (*.gov.vn) tải xong trang → bước "step";
// - content.js báo bấm nộp / cổng báo đã nộp (dossierSubmitClicked / dossierSubmitSeen) → bước "submit" / "submitted";
// - tab cổng đứng yên quá 90 giây sau thao tác cuối → bước "stuck" (một lần cho mỗi thao tác).
// Mỗi bước gửi: meta (trigger, giờ, url, trạng thái trang, nhật ký 80 thao tác gần nhất), ảnh màn hình tab (chỉ khi tab đang hiện),
// bản chụp HTML từng khung (gzip). Theo dõi tắt thì không làm gì cả.
(() => {
  "use strict";

  const TD = globalThis.hccTheoDoi;
  if (!TD || typeof chrome === "undefined" || !chrome.runtime?.onMessage) return;

  const STEPLOG_MAX = 80;
  const FRAMES_MAX = 6;
  const FRAME_CHARS = 3_000_000;
  const SHOT_MAX = 1_500_000;
  const STUCK_MS = 90_000;
  const PORTAL = /^https:\/\/([^/]+\.)?gov\.vn\//i;
  const TRIGGERS = new Set(["step", "fill", "attach", "submit", "error", "stuck", "toast", "submitted", "bug_report", "chat"]);

  // Nhật ký theo tab. Service worker có thể bị tắt giữa chừng: ghi kèm chrome.storage.session để không mất mạch thao tác.
  const logs = new Map();
  const lastCapture = new Map();
  const stuckTimers = new Map();

  function plain(url) {
    return String(url || "").split(/[?#]/)[0].slice(0, 300);
  }

  // Giữ PROMISE theo tab: hai sự kiện đến cùng lúc phải dùng chung một mảng, không mỗi bên nạp một bản rồi đè nhau.
  function logOf(tabId) {
    if (!logs.has(tabId)) {
      logs.set(tabId, (async () => {
        try { return (await chrome.storage.session.get(`td_log_${tabId}`))[`td_log_${tabId}`] || []; } catch (_) { return []; }
      })());
    }
    return logs.get(tabId);
  }

  async function push(tabId, entry) {
    if (!TD.active() || !tabId) return;
    const log = await logOf(tabId);
    const clean = { t: Date.now() };
    for (const k of ["src", "action", "detail", "result", "frame"]) {
      if (entry?.[k] !== undefined && entry[k] !== null && entry[k] !== "") clean[k] = String(entry[k]).slice(0, 300);
    }
    log.push(clean);
    if (log.length > STEPLOG_MAX) log.splice(0, log.length - STEPLOG_MAX);
    try { await chrome.storage.session.set({ [`td_log_${tabId}`]: log }); } catch (_) { /* bỏ */ }
    armStuck(tabId);
  }

  // Service worker MV3 bị tắt sau ~30 giây rảnh nên setTimeout 90 giây gần như không bao giờ chạy: hẹn bằng chrome.alarms (sống
  // qua lúc worker tắt, đánh thức worker dậy). Còn giữ setTimeout cho môi trường không có alarms (test).
  const STUCK_ALARM = "td_stuck_";
  function armStuck(tabId) {
    clearTimeout(stuckTimers.get(tabId));
    if (chrome.alarms?.create) {
      void chrome.alarms.create(`${STUCK_ALARM}${tabId}`, { delayInMinutes: STUCK_MS / 60_000 });
      return;
    }
    stuckTimers.set(tabId, setTimeout(() => { void capture(tabId, "stuck"); }, STUCK_MS));
  }
  chrome.alarms?.onAlarm?.addListener((alarm) => {
    if (!alarm.name.startsWith(STUCK_ALARM)) return;
    const tabId = Number(alarm.name.slice(STUCK_ALARM.length));
    if (Number.isInteger(tabId) && TD.active()) void capture(tabId, "stuck");
  });

  async function shot(tab) {
    if (!tab?.active) return null;
    try {
      const win = await chrome.windows.get(tab.windowId);
      if (win?.state === "minimized") return null;
      let url = await chrome.tabs.captureVisibleTab(tab.windowId, { format: "jpeg", quality: 60 });
      let blob = await (await fetch(url)).blob();
      if (blob.size > SHOT_MAX) {
        url = await chrome.tabs.captureVisibleTab(tab.windowId, { format: "jpeg", quality: 35 });
        blob = await (await fetch(url)).blob();
      }
      // Tab phải vẫn là tab đang hiện sau khi chụp (người dùng có thể vừa chuyển tab).
      const again = await chrome.tabs.get(tab.id);
      return again?.active && blob.size <= SHOT_MAX * 1.3 ? blob : null;
    } catch (_) {
      return null;
    }
  }

  async function gzip(text) {
    const stream = new Blob([text]).stream().pipeThrough(new CompressionStream("gzip"));
    return new Response(stream).blob();
  }

  async function frames(tabId) {
    try {
      const results = await chrome.scripting.executeScript({
        target: { tabId, allFrames: true },
        func: (max) => ({ url: location.href, html: document.documentElement ? document.documentElement.outerHTML.slice(0, max) : "" }),
        args: [FRAME_CHARS],
      });
      const out = [];
      for (const r of results || []) {
        const v = r?.result;
        if (!v?.html || !/^https?:/i.test(v.url || "")) continue;
        out.push(await gzip(v.html));
        if (out.length >= FRAMES_MAX) break;
      }
      return out;
    } catch (_) {
      return [];
    }
  }

  async function capture(tabId, trigger) {
    if (!TD.active() || !tabId) return;
    trigger = TRIGGERS.has(trigger) ? trigger : "step";
    const now = Date.now();
    const last = lastCapture.get(tabId);
    // Bước cùng loại dồn dập (vd trang tải lại nhiều khung) chỉ chụp một lần; lỗi luôn chụp.
    if (trigger !== "error" && last && last.trigger === trigger && now - last.at < 1500) return;
    lastCapture.set(tabId, { trigger, at: now });
    if (trigger !== "stuck") armStuck(tabId);
    let tab;
    try { tab = await chrome.tabs.get(tabId); } catch (_) { return; }
    if (!PORTAL.test(tab?.url || "")) return;
    const [image, htmls, log] = await Promise.all([shot(tab), frames(tabId), logOf(tabId)]);
    const form = new FormData();
    form.append("meta", JSON.stringify({
      trigger,
      at: now,
      url: plain(tab.url),
      page: { title: String(tab.title || "").slice(0, 200) },
      steplog: log.slice(-STEPLOG_MAX),
      extVersion: chrome.runtime.getManifest().version,
    }));
    if (image) form.append("screenshot", image, "screenshot.jpg");
    htmls.forEach((blob, n) => form.append("frame", blob, `frame-${n}.html.gz`));
    await TD.send(form);
  }

  // Panel + content báo thao tác. Không trả lời (sendResponse) để không chen vào các listener khác của background.
  chrome.runtime.onMessage.addListener((msg, sender) => {
    const tabId = Number(msg?.tabId) || sender?.tab?.id;
    if (msg?.action === "hccTheoDoi") {
      void (async () => {
        if (msg.entry) await push(tabId, msg.entry);
        if (msg.trigger) await capture(tabId, msg.trigger);
      })();
    } else if (msg?.action === "dossierSubmitClicked" || msg?.action === "dossierSubmitSeen") {
      const submitted = msg.action === "dossierSubmitSeen";
      void (async () => {
        await push(tabId, { src: "page", action: submitted ? "submitted" : "submit", detail: msg.ref || "" });
        await capture(tabId, submitted ? "submitted" : "submit");
      })();
    }
    return false;
  });

  // Trang cổng tải xong (chuyển bước, sang trang khác) → một bước.
  chrome.tabs.onUpdated.addListener((tabId, info, tab) => {
    if (info.status !== "complete" || !PORTAL.test(tab?.url || "")) return;
    void (async () => {
      await push(tabId, { src: "page", action: "load", detail: plain(tab.url) });
      await capture(tabId, "step");
    })();
  });

  chrome.tabs.onRemoved.addListener((tabId) => {
    logs.delete(tabId);
    lastCapture.delete(tabId);
    clearTimeout(stuckTimers.get(tabId));
    stuckTimers.delete(tabId);
    try { void chrome.alarms?.clear?.(`${STUCK_ALARM}${tabId}`); } catch (_) { /* bỏ */ }
    try { void chrome.storage.session.remove(`td_log_${tabId}`); } catch (_) { /* bỏ */ }
  });

  // Vừa bật theo dõi: chụp ngay tab cổng đang mở để ca có mốc đầu. Lần báo đầu tiên là lúc worker (khởi động lại sau khi rảnh)
  // nạp xong cài đặt từ storage, không phải người dùng vừa bật: chỉ ghi mốc, không chụp.
  let wasActive = TD.loaded?.() ? TD.active() : null;
  TD.onChange((v) => {
    if (wasActive === null) {
      wasActive = v.active;
      return;
    }
    if (v.active && !wasActive) {
      void chrome.tabs.query({ active: true, lastFocusedWindow: true }).then(([tab]) => {
        if (tab?.id && PORTAL.test(tab.url || "")) void push(tab.id, { src: "watch", action: "on" }).then(() => capture(tab.id, "step"));
      }).catch(() => {});
    }
    wasActive = v.active;
  });

  globalThis.hccTheoDoiRecorder = { capture, push, plain };
})();
