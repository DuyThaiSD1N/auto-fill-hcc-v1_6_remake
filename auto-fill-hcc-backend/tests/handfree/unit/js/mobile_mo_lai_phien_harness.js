// Chạy THẬT script trang điện thoại handfree (render_mobile_page) với DOM/fetch giả.
// Kịch bản: phiên đã chốt (nút khoá) → cán bộ "Điều chỉnh giấy tờ" mở lại phiên → tab hiện lại thì nút mở khoá.
const fs = require("node:fs");
const vm = require("node:vm");

const src = fs.readFileSync(process.argv[2], "utf8");
function el() {
  return {
    textContent: "", innerHTML: "", disabled: false, hidden: false, className: "", src: "", style: {},
    dataset: {}, classList: { add() {}, remove() {}, toggle() {} },
    addEventListener() {}, removeEventListener() {}, appendChild() {}, append() {}, remove() {}, click() {},
    querySelector: () => null, querySelectorAll: () => [],
  };
}
const els = {};
const docListeners = {};
const document = {
  hidden: false, visibilityState: "visible",
  getElementById: (id) => (els[id] ||= el()),
  createElement: () => el(),
  querySelector: () => null, querySelectorAll: () => [],
  addEventListener: (t, fn) => { (docListeners[t] ||= []).push(fn); },
  body: el(), head: el(),
};
const progress = (complete) => ({
  docs: [{ key: "cccd", name: "Căn cước", sides: 1, received: 1, receivedCount: 1 }],
  received: 1, total: 1, unknown: 0, files_count: 1, revision: complete ? 1 : 2, complete,
});
let serverComplete = true;
const ctx = {
  document, console, URLSearchParams, setTimeout, clearTimeout, setInterval: () => 0, clearInterval() {},
  location: { hash: "#token=TK", host: "x", protocol: "https:" },
  navigator: { userAgent: "iPhone", maxTouchPoints: 5, mediaDevices: {} },
  Headers: class { constructor() { this.m = {}; } set(k, v) { this.m[k] = v; } },
  fetch: async () => ({ ok: true, json: async () => ({ progress: progress(serverComplete) }) }),
  WebSocket: class { constructor() { setTimeout(() => {}, 0); } },
};
ctx.window = { addEventListener() {}, isSecureContext: true, ...ctx };
vm.createContext(ctx);
vm.runInContext(src, ctx);

const ids = ["gallery", "pdfBtn", "scanBtn", "finish"];
const snap = () => Object.fromEntries(ids.map((id) => [id, els[id].disabled]));
(async () => {
  await new Promise((r) => setTimeout(r, 20));
  const locked = snap();
  serverComplete = false;                       // BE reopen_for_supplement
  for (const fn of docListeners.visibilitychange || []) fn();
  await new Promise((r) => setTimeout(r, 20));
  console.log(JSON.stringify({ locked, reopened: snap(), stat: els.stat.textContent }));
})();
