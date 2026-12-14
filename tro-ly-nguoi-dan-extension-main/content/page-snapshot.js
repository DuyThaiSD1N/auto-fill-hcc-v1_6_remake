// Bản chụp trang cổng cho BE (app/page_snapshots/): DOM từng frame kèm giá trị đang nhập + nhật ký engine kể từ lần chụp
// trước — để dựng lại trang lúc lỗi điền/đính và chạy lại engine. Sidebar quyết mốc chụp và gửi (lib/pageSnapshot.js).
// Nạp đầu danh sách content script để nhật ký bắt được mọi dòng log của engine nạp sau.
(() => {
  "use strict";
  if (window.__TLND_PAGE_SNAPSHOT__) return;
  window.__TLND_PAGE_SNAPSHOT__ = true;

  const IS_TOP = window === window.top;
  const STEPLOG_MAX = 300;
  const DETAIL_MAX = 300;
  const FRAME_MAX_CHARS = 3 * 1024 * 1024;
  const DATA_URI_MAX = 2048;
  const CHILD_WAIT_MS = 2000;
  const NONCE_TTL_MS = 10000;
  const LOG_TAG = /^\[(TLND|AutoFill|HCC)/;
  const PANEL_ID = "tro-ly-nguoi-dan-panel";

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
    root.querySelectorAll(`script, noscript, #${PANEL_ID}`).forEach((el) => el.remove());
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

  // ── Gom frame con. Lệnh chụp từ sidebar tới MỌI frame kèm mã một lần (nonce); frame cha hỏi frame con qua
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
      try { win.postMessage({ __tlndSnap: nonce }, "*", [channel.port2]); } catch (_) { finish([]); }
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
    const nonce = e.data && typeof e.data === "object" ? e.data.__tlndSnap : null;
    const port = e.ports?.[0];
    if (typeof nonce !== "string" || !port || e.source !== window.parent || IS_TOP) return;
    if (!(await nonceKnown(nonce))) { port.postMessage([]); return; }
    try { port.postMessage(await captureTree(nonce)); } catch (_) { port.postMessage([]); }
  });

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "pageSnapshotCapture" || typeof msg.nonce !== "string") return;
    rememberNonce(msg.nonce);
    if (!IS_TOP) return;
    if (typeof CompressionStream !== "function") { sendResponse({ ok: false, error: "no_compression" }); return; }
    captureTree(msg.nonce)
      .then((frames) => sendResponse({ ok: true, frames }))
      .catch((err) => sendResponse({ ok: false, error: String(err?.message || err) }));
    return true;
  });
})();
