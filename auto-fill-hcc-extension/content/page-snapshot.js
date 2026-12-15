// Bản chụp trang cổng cho BE (app/page_snapshots/): DOM từng frame kèm giá trị đang nhập + nhật ký engine kể từ lần chụp
// trước — để dựng lại trang lúc lỗi điền/đính và chạy lại engine. Background quyết mốc chụp và gửi
// (background/page-snapshot.js). Nạp đầu danh sách content script để nhật ký bắt được mọi dòng log của engine nạp sau.
// Chép từ tro-ly-nguoi-dan-extension/content/page-snapshot.js; khoá tin nhắn giữa frame riêng (__hccSnap) để hai
// extension cài cùng máy không trả lời nhầm lệnh chụp của nhau.
(() => {
  "use strict";
  if (window.__HCC_PAGE_SNAPSHOT__) return;
  window.__HCC_PAGE_SNAPSHOT__ = true;

  const IS_TOP = window === window.top;
  const STEPLOG_MAX = 300;
  const DETAIL_MAX = 300;
  const FRAME_MAX_CHARS = 3 * 1024 * 1024;
  const DATA_URI_MAX = 2048;
  const CHILD_WAIT_MS = 2000;
  const NONCE_TTL_MS = 30000;
  const LOG_TAG = /^\[(TLND|AutoFill|HCC)/;
  const PANEL_ID = "autofill-hcc-panel";
  const BUBBLE_ID = "autofill-hcc-bubble";

  // ── Nhật ký engine: các dòng log có nhãn [TLND…]/[AutoFill…] của content script (console ở thế giới riêng của
  // extension, trang không thấy và không ghi vào được). Vòng đệm trong bộ nhớ, lấy ra khi chụp.
  const steps = [];
  function brief(value) {
    if (value == null || typeof value !== "object") return String(value);
    if (value instanceof Element) {
      return `<${value.tagName.toLowerCase()}${value.id ? `#${value.id}` : ""}>`;
    }
    if (value instanceof Error) return `${value.name}: ${value.message}`;
    try { return JSON.stringify(value).slice(0, DETAIL_MAX); } catch (_) { return "[object]"; }
  }
  for (const level of ["log", "info", "warn", "error"]) {
    const original = console[level];
    if (typeof original !== "function") continue;
    console[level] = function (...args) {
      try {
        if (typeof args[0] === "string" && LOG_TAG.test(args[0])) {
          steps.push({ t: Date.now(), src: "console", level, detail: args.map(brief).join(" ").slice(0, DETAIL_MAX) });
          if (steps.length > STEPLOG_MAX) steps.splice(0, steps.length - STEPLOG_MAX);
        }
      } catch (_) { /* nhật ký không được làm hỏng lời gọi log */ }
      return original.apply(this, args);
    };
  }

  // ── Tuần tự hoá DOM: chép giá trị ĐANG CÓ vào thuộc tính (không thì bản chụp chỉ còn giá trị ban đầu của trang), bỏ
  // script / on* / data: lớn, nối shadow DOM mở, giữ style + <base> để xem gần giống thật.
  function syncNode(src, dst, shadows) {
    const tag = src.tagName;
    if (tag === "INPUT") {
      const type = (src.type || "").toLowerCase();
      if (type === "checkbox" || type === "radio") {
        if (src.checked) dst.setAttribute("checked", ""); else dst.removeAttribute("checked");
      } else if (type === "password") {
        dst.setAttribute("value", "");
      } else if (type !== "file") {
        dst.setAttribute("value", src.value ?? "");
      }
    } else if (tag === "TEXTAREA") {
      dst.textContent = src.value ?? "";
    } else if (tag === "OPTION") {
      if (src.selected) dst.setAttribute("selected", ""); else dst.removeAttribute("selected");
    } else if (tag === "STYLE" && !src.textContent.trim()) {
      // CSS-in-JS chèn luật bằng insertRule → thẻ <style> rỗng chữ; lấy lại từ CSSOM.
      try {
        dst.textContent = Array.from(src.sheet?.cssRules || []).map((r) => r.cssText).join("\n");
      } catch (_) { /* sheet khác gốc */ }
    }
    if (src.shadowRoot && src.id !== PANEL_ID) shadows.push([dst, src.shadowRoot.innerHTML]);
  }

  function cleanTree(root) {
    root.querySelectorAll(`script, noscript, #${PANEL_ID}, #${BUBBLE_ID}`).forEach((el) => el.remove());
    for (const el of root.querySelectorAll("*")) {
      for (const attr of Array.from(el.attributes)) {
        const name = attr.name.toLowerCase();
        if (name.startsWith("on")) el.removeAttribute(attr.name);
        else if (attr.value.length > DATA_URI_MAX && /^\s*data:/i.test(attr.value)) el.setAttribute(attr.name, "data:,");
      }
    }
  }

  function serialize() {
    const source = document.documentElement;
    const clone = source.cloneNode(true);
    const a = document.createTreeWalker(source, NodeFilter.SHOW_ELEMENT);
    const b = document.createTreeWalker(clone, NodeFilter.SHOW_ELEMENT);
    let s = a.currentNode;
    let d = b.currentNode;
    // Chèn <template> shadow SAU khi duyệt xong: chèn giữa chừng làm hai cây lệch nhau, giá trị chép sai ô.
    const shadows = [];
    while (s && d) {
      syncNode(s, d, shadows);
      s = a.nextNode();
      d = b.nextNode();
    }
    for (const [host, html] of shadows) {
      const tpl = document.createElement("template");
      tpl.setAttribute("shadowrootmode", "open");
      tpl.innerHTML = html;
      host.prepend(tpl);
    }
    cleanTree(clone);
    const head = clone.querySelector("head");
    if (head) {
      const base = document.createElement("base");
      base.setAttribute("href", location.href);
      head.prepend(base);
    }
    let html = `<!DOCTYPE html>\n${clone.outerHTML}`;
    const truncated = html.length > FRAME_MAX_CHARS;
    if (truncated) html = html.slice(0, FRAME_MAX_CHARS);
    return { html, truncated };
  }

  async function gzipBase64(text) {
    const stream = new Blob([text]).stream().pipeThrough(new CompressionStream("gzip"));
    const bytes = new Uint8Array(await new Response(stream).arrayBuffer());
    let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(bin);
  }

  // ── Gom frame con. Lệnh chụp từ background tới MỌI frame kèm mã một lần (nonce); frame cha hỏi frame con qua
  // MessageChannel kèm đúng mã đó → trang không tự xin được DOM của frame khác gốc, và câu trả lời đi trên cổng riêng
  // (script của trang cha không nghe được). Không gọi thêm API chrome.* nào.
  const nonces = new Map();
  function rememberNonce(nonce) {
    const now = Date.now();
    for (const [k, at] of nonces) if (now - at > NONCE_TTL_MS) nonces.delete(k);
    nonces.set(nonce, now);
  }
  async function nonceKnown(nonce) {
    for (let waited = 0; waited <= 1500; waited += 100) {
      const at = nonces.get(nonce);
      if (at && Date.now() - at <= NONCE_TTL_MS) return true;
      await new Promise((r) => setTimeout(r, 100));
    }
    return false;
  }

  function askChild(win, nonce) {
    return new Promise((resolve) => {
      let done = false;
      const channel = new MessageChannel();
      const finish = (value) => {
        if (done) return;
        done = true;
        channel.port1.close();
        resolve(Array.isArray(value) ? value : []);
      };
      channel.port1.onmessage = (e) => finish(e.data);
      setTimeout(() => finish([]), CHILD_WAIT_MS);
      try { win.postMessage({ __hccSnap: nonce }, "*", [channel.port2]); } catch (_) { finish([]); }
    });
  }

  async function captureTree(nonce) {
    const own = serialize();
    const record = {
      url: location.href,
      truncated: own.truncated,
      html: await gzipBase64(own.html),
      steplog: steps.splice(0),
    };
    const children = [];
    for (const el of document.querySelectorAll("iframe, frame")) {
      if (el.contentWindow) children.push(askChild(el.contentWindow, nonce));
    }
    return [record, ...(await Promise.all(children)).flat()];
  }

  window.addEventListener("message", async (e) => {
    const nonce = e.data && typeof e.data === "object" ? e.data.__hccSnap : null;
    const port = e.ports?.[0];
    if (typeof nonce !== "string" || !port || e.source !== window.parent || IS_TOP) return;
    if (!(await nonceKnown(nonce))) { port.postMessage([]); return; }
    try { port.postMessage(await captureTree(nonce)); } catch (_) { port.postMessage([]); }
  });

  // ── Toast của cổng: thông báo nổi chỉ sống vài giây (lỗi tải tệp, thiếu ô, phiên hết hạn…) nên mốc chụp thường lỡ.
  // Toast MỚI theo nội dung (thư viện toast hay dựng node mới cho cùng một câu) → báo background chụp ngay. Chỉ canh sau
  // lệnh chụp đầu tiên (= BE đang bật chụp trang); toast đang có lúc bắt đầu canh coi là nền, không báo.
  const TOAST_SELECTOR = '[role="alert"], [role="status"], [class*="toast" i], [class*="notification" i], '
    + '[class*="snackbar" i], .swal2-popup';
  const TOAST_TEXT_MAX = 300;
  const TOAST_REPEAT_MS = 60000;
  const TOAST_GAP_MS = 5000;
  const TOAST_SCAN_MS = 300;
  const toastSeen = new Map();
  let toastWatching = false;
  let toastTimer = 0;
  let toastSentAt = 0;

  function visibleToast(el) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) return false;
    const cs = getComputedStyle(el);
    return cs.display !== "none" && cs.visibility !== "hidden" && Number(cs.opacity) !== 0;
  }

  function newToasts() {
    const now = Date.now();
    for (const [text, at] of toastSeen) if (now - at > TOAST_REPEAT_MS) toastSeen.delete(text);
    const found = [];
    for (const el of document.querySelectorAll(TOAST_SELECTOR)) {
      // Khung toast + vùng chữ bên trong cùng khớp selector → chỉ lấy phần tử ngoài cùng.
      if (el.closest(`#${PANEL_ID}`) || el.parentElement?.closest(TOAST_SELECTOR)) continue;
      const text = String(el.innerText || el.textContent || "").replace(/\s+/g, " ").trim().slice(0, TOAST_TEXT_MAX);
      if (text.length < 2 || toastSeen.has(text) || !visibleToast(el)) continue;
      toastSeen.set(text, now);
      found.push(text);
    }
    return found;
  }

  // Toast tới dồn trong khoảng giãn thì gom lại, gửi một lần khi hết khoảng giãn (không bỏ mất câu nào).
  const toastPending = [];
  function scanToasts() {
    toastTimer = 0;
    toastPending.push(...newToasts());
    if (!toastPending.length) return;
    const wait = TOAST_GAP_MS - (Date.now() - toastSentAt);
    if (wait > 0) { toastTimer = setTimeout(scanToasts, wait); return; }
    toastSentAt = Date.now();
    const text = toastPending.splice(0).join(" | ").slice(0, TOAST_TEXT_MAX);
    try { chrome.runtime.sendMessage({ action: "pageSnapshotToast", text }, () => void chrome.runtime.lastError); } catch (_) { }
  }

  function watchToasts() {
    if (toastWatching || !document.documentElement) return;
    toastWatching = true;
    newToasts();
    new MutationObserver(() => {
      if (!toastTimer) toastTimer = setTimeout(scanToasts, TOAST_SCAN_MS);
    }).observe(document.documentElement, { childList: true, subtree: true, attributes: true,
      attributeFilter: ["class", "style", "hidden", "aria-hidden"] });
  }

  // ── Chờ cổng tải xong: bấm nộp / sang bước thì cổng phủ lớp "Đang xử lý…" (khung fixed che gần kín màn + vòng quay)
  // vài giây — chụp ngay chỉ thấy lớp phủ. Chờ lớp phủ tắt hai nhịp liền (tối đa SETTLE_MAX_MS) rồi mới chụp. Vòng
  // quay nhỏ trong trang (danh sách đang tải) không chặn. NONCE_TTL_MS phải dài hơn SETTLE_MAX_MS để frame con còn trả.
  const BUSY_SELECTOR = '.animate-spin, [class*="spinner" i], [class*="loading" i], [aria-busy="true"]';
  const SETTLE_MAX_MS = 10000;
  const SETTLE_POLL_MS = 250;

  function blockingBusy() {
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    for (const el of document.querySelectorAll(BUSY_SELECTOR)) {
      if (el.closest(`#${PANEL_ID}`) || !visibleToast(el)) continue;
      for (let n = el, depth = 0; n && n !== document.body && depth < 8; n = n.parentElement, depth += 1) {
        if (getComputedStyle(n).position !== "fixed") continue;
        const r = n.getBoundingClientRect();
        if (r.width >= vw * 0.5 && r.height >= vh * 0.5) return true;
      }
    }
    return false;
  }

  async function settle() {
    const until = Date.now() + SETTLE_MAX_MS;
    let idle = 0;
    while (idle < 2 && Date.now() < until) {
      await new Promise((r) => setTimeout(r, SETTLE_POLL_MS));
      idle = blockingBusy() ? 0 : idle + 1;
    }
  }

  // ── Sang trang / sang bước: khung trên cùng báo background địa chỉ mới (tải trang hoặc SPA đổi đường dẫn), chờ
  // STEP_DELAY_MS cho cổng vẽ xong. Background chỉ chụp khi tab đã có mã hồ sơ và BE bật; trùng nội dung thì bỏ.
  const STEP_DELAY_MS = 1500;
  const STEP_POLL_MS = 1000;
  if (IS_TOP) {
    let lastWhere = "";
    let stepTimer = 0;
    const checkStep = () => {
      const where = location.host + location.pathname + location.search + location.hash;
      if (where === lastWhere) return;
      lastWhere = where;
      clearTimeout(stepTimer);
      stepTimer = setTimeout(() => {
        try { chrome.runtime.sendMessage({ action: "pageSnapshotStep" }, () => void chrome.runtime.lastError); } catch (_) { }
      }, STEP_DELAY_MS);
    };
    if (document.readyState === "complete") checkStep(); else window.addEventListener("load", checkStep, { once: true });
    setInterval(() => { if (lastWhere) checkStep(); }, STEP_POLL_MS);
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "pageSnapshotCapture" || typeof msg.nonce !== "string") return;
    rememberNonce(msg.nonce);
    watchToasts();
    if (!IS_TOP) return;
    if (typeof CompressionStream !== "function") { sendResponse({ ok: false, error: "no_compression" }); return; }
    (msg.settle ? settle() : Promise.resolve())
      .then(() => captureTree(msg.nonce))
      .then((frames) => sendResponse({ ok: true, frames }))
      .catch((err) => sendResponse({ ok: false, error: String(err?.message || err) }));
    return true;
  });
})();
