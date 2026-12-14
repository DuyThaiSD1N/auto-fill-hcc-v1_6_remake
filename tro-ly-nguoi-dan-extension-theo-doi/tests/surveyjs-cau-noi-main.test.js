// Cầu nối MAIN world (content/surveyjs-main.js) vắng trên trang Cổng DVC quốc gia mới (req_d366c112be61: trang tải
// lúc extension tự nạp lại lên bản mới, bấm icon chỉ tiêm lại bộ isolated) → ô ngày + radio không điền được, ô bắt buộc trống không được
// tô. fill-surveyjs.js hỏi thử cầu nối, nhờ background tiêm lại; không tiêm được thì ô ngày / radio đi đường DOM.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const fillSrc = fs.readFileSync(path.join(root, "content", "fill-surveyjs.js"), "utf8");
const bgSrc = fs.readFileSync(path.join(root, "background.js"), "utf8").replace(/\r/g, "");
const REQUEST_EVENT = "__TLND_SJS_REQUEST__";
const RESULT_EVENT = "__TLND_SJS_RESULT__";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const plain = (x) => JSON.parse(JSON.stringify(x)); // mảng tạo trong vm khác realm

// ---- DOM giả: đủ bộ chọn mà fill-surveyjs.js dùng ----
const TOKEN = /^(?:\[([\w-]+)(?:=("?)([^"\]]*)\2)?\]|\.([\w-]+)|:not\(\[([\w-]+)(?:=("?)([^"\]]*)\6)?\]\))/;
function matchSimple(el, sel) {
  let rest = sel.trim();
  const tag = rest.match(/^[a-z]+/i)?.[0];
  if (tag) {
    if (tag.toUpperCase() !== el.tagName) return false;
    rest = rest.slice(tag.length);
  }
  while (rest) {
    const m = rest.match(TOKEN);
    if (!m) throw new Error(`bộ chọn chưa hỗ trợ: ${sel}`);
    rest = rest.slice(m[0].length);
    if (m[1] && !(m[3] === undefined ? el.hasAttribute(m[1]) : el.getAttribute(m[1]) === m[3])) return false;
    if (m[4] && !el.classList.includes(m[4])) return false;
    if (m[5] && (m[7] === undefined ? el.hasAttribute(m[5]) : el.getAttribute(m[5]) === m[7])) return false;
  }
  return true;
}

class El {
  constructor(tag, { attrs = {}, cls = [], text = "" } = {}) {
    this.tagName = tag.toUpperCase();
    this.attrs = { ...attrs };
    this.classList = cls;
    this.text = text;
    this.children = [];
    this.parentElement = null;
    this.offsetParent = {};
    this.isConnected = true;
    this.events = [];
  }
  append(...kids) { for (const k of kids) { k.parentElement = this; this.children.push(k); } return this; }
  getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }
  hasAttribute(n) { return n in this.attrs; }
  setAttribute(n, v) { this.attrs[n] = String(v); }
  removeAttribute(n) { delete this.attrs[n]; }
  get textContent() { return this.text + this.children.map((c) => c.textContent).join(""); }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  matches(sel) { return sel.split(",").some((s) => matchSimple(this, s)); }
  querySelectorAll(sel) { return this.all().filter((e) => e.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  closest(sel) { for (let e = this; e; e = e.parentElement) if (e.matches?.(sel)) return e; return null; }
  dispatchEvent(ev) { this.events.push(ev.type); return true; }
  scrollIntoView() {}
}

class Input extends El {
  constructor(type, attrs = {}) {
    super("input", { attrs: { type, ...attrs } });
    this.type = type;
    this.value = attrs.value || "";
    this.checked = false;
  }
  click() {
    if (this.type !== "radio") return;
    const q = this.closest("[data-name]");
    for (const other of q.querySelectorAll('input[type="radio"]')) other.checked = false;
    this.checked = true;
  }
}

function question(name, ...kids) {
  return new El("div", { attrs: { "data-name": name } }).append(...kids);
}

function radioGroup(name, options) {
  const inputs = options.map(([value, text]) => new Input("radio", { value }));
  const q = question(name, ...options.map(([, text], i) => new El("label", { cls: ["sd-item"], text }).append(inputs[i])));
  return { q, inputs };
}

function page() {
  const body = new El("body");
  const hoTen = new Input("text");
  const ngaySinh = new Input("date");
  const ngayCap = new Input("text"); // ô chữ có mặt nạ ngày dd/mm/yyyy
  const quanHe = radioGroup("citizenQuanhe__17", [["1", "Bản thân"], ["2", "Khác"]]);
  const noiCuTru = radioGroup("citizenNoicutru__17", [["1", "Trong nước"], ["2", "Khác"]]);
  body.append(
    question("citizenNDKHoten__17", hoTen),
    question("citizenNDKNgaythangnamsinh__17", ngaySinh),
    question("citizenNDKNgaycap__17", ngayCap),
    quanHe.q, noiCuTru.q,
  );
  return { body, hoTen, ngaySinh, ngayCap, quanHe: quanHe.inputs, noiCuTru: noiCuTru.inputs };
}

const FIELDS = [
  { name: "citizenQuanhe", comp: "sjs-radio", value: "Khác", code: "2" },
  { name: "citizenNDKHoten", comp: "sjs-text", value: "DƯƠNG THỊ MẪU" },
  { name: "citizenNDKNgaythangnamsinh", comp: "sjs-date", value: "02/01/1961", code: "1961-01-02" },
  { name: "citizenNDKNgaycap", comp: "sjs-date", value: "28/06/2021", code: "2021-06-28" },
  { name: "citizenNoicutru", comp: "sjs-radio", value: "Trong nước" }, // không có mã → theo chữ
];

// mainAtStart: cầu nối có sẵn; injectWorks: background tiêm được (cài cầu nối giả trả lời mọi lệnh).
function setup({ mainAtStart = false, injectWorks = false } = {}) {
  const dom = page();
  const listeners = {};
  const document = {
    head: { appendChild() {} }, documentElement: { appendChild() {} },
    getElementById: () => null, createElement: () => ({}),
    querySelectorAll: (sel) => dom.body.querySelectorAll(sel),
    querySelector: (sel) => dom.body.querySelector(sel),
    addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
    removeEventListener(type, fn) { listeners[type] = (listeners[type] || []).filter((f) => f !== fn); },
    dispatchEvent(ev) { for (const fn of [...(listeners[ev.type] || [])]) fn(ev); return true; },
  };
  class CustomEvent { constructor(type, init) { this.type = type; this.detail = init?.detail; } }
  class Event { constructor(type) { this.type = type; } }
  const mainOps = [];
  const installMain = () => document.addEventListener(REQUEST_EVENT, (ev) => {
    const payload = JSON.parse(ev.detail);
    mainOps.push(payload.op);
    let result = { ok: true };
    if (payload.op === "setValues") result = { ok: true, results: payload.fields.map((f) => ({ name: f.name, ok: true })) };
    if (payload.op === "emptyRequired") result = { ok: true, names: [] };
    document.dispatchEvent(new CustomEvent(RESULT_EVENT, { detail: JSON.stringify({ requestId: payload.requestId, ...result }) }));
  });
  if (mainAtStart) installMain();
  const messages = [];
  const chrome = {
    runtime: {
      lastError: undefined,
      sendMessage(msg, cb) {
        messages.push(msg.action);
        if (injectWorks) installMain();
        setTimeout(() => cb({ ok: injectWorks }), 0);
      },
    },
  };
  const window = {
    __TLND__: { isVisible: (el) => !!el && !!el.offsetParent },
    scrollTo() {},
  };
  const quiet = { warn() {}, info() {}, log() {} };
  const location = { href: "https://dichvucong.gov.vn/nop-ho-so", hostname: "dichvucong.gov.vn" };
  vm.runInNewContext(fillSrc, {
    window, document, chrome, location, CustomEvent, Event, console: quiet, setTimeout, clearTimeout,
  });
  return { H: window.__TLND__, dom, messages, mainOps };
}

test("cầu nối MAIN vắng, tiêm không được: ô ngày + radio đi đường DOM, không còn báo chưa khớp", async () => {
  const { H, dom, messages, mainOps } = setup();
  const res = await H.fillFormSurveyJs(FIELDS, null);
  assert.deepEqual(plain(res.notFound), []);
  assert.equal(res.filled, FIELDS.length);
  assert.ok(messages.includes("injectSurveyJsMain"), "phải nhờ background tiêm lại cầu nối");
  assert.deepEqual(mainOps, []);
  assert.equal(dom.ngaySinh.value, "1961-01-02", "input type=date nhận yyyy-mm-dd");
  assert.equal(dom.ngayCap.value, "28/06/2021", "ô chữ mặt nạ ngày nhận dd/mm/yyyy");
  assert.ok(dom.ngaySinh.events.includes("input") && dom.ngaySinh.events.includes("change"));
  assert.ok(dom.quanHe[1].checked && !dom.quanHe[0].checked, "radio chọn theo mã 2 = Khác");
  assert.ok(dom.noiCuTru[0].checked, "radio không có mã chọn theo chữ");
  assert.equal(dom.hoTen.value, "DƯƠNG THỊ MẪU");
});

test("cầu nối MAIN vắng, background tiêm lại được: điền qua model, không gõ DOM", async () => {
  const { H, dom, messages, mainOps } = setup({ injectWorks: true });
  const res = await H.fillFormSurveyJs(FIELDS, null);
  assert.deepEqual(plain(res.notFound), []);
  assert.deepEqual(messages, ["injectSurveyJsMain"], "chỉ nhờ tiêm MỘT lần cho cả trang");
  assert.deepEqual(mainOps, ["ping", "setValues", "emptyRequired"]);
  assert.equal(dom.ngaySinh.value, "");
  assert.ok(!dom.quanHe[1].checked);
});

test("cầu nối MAIN có sẵn: không nhờ background tiêm", async () => {
  const { H, messages, mainOps } = setup({ mainAtStart: true });
  const res = await H.fillFormSurveyJs(FIELDS, null);
  assert.deepEqual(plain(res.notFound), []);
  assert.deepEqual(messages, []);
  assert.deepEqual(mainOps, ["ping", "setValues", "emptyRequired"]);
});

// ---- background: chỉ tiêm nhóm MAIN của manifest khi trang thật sự chưa có cầu nối ----
function loadInject(manifest, probeResult) {
  const start = bgSrc.indexOf("const SJS_MAIN_FILE");
  const end = bgSrc.indexOf("chrome.runtime.onMessage.addListener", start);
  assert.ok(start > 0 && end > start, "không thấy hàm tiêm cầu nối trong background.js");
  const khopStart = bgSrc.indexOf("function khopMauUrl(");
  const khopEnd = bgSrc.indexOf("async function moPanelTheoIcon", khopStart);
  assert.ok(khopStart > 0 && khopEnd > khopStart, "không thấy khopMauUrl trong background.js");
  const calls = [];
  const chrome = {
    runtime: { getManifest: () => manifest },
    scripting: {
      executeScript: async (opts) => {
        calls.push(opts);
        return opts.func ? [{ result: probeResult }] : [{}];
      },
    },
  };
  const fn = new Function("chrome", "console", "URL", `${bgSrc.slice(khopStart, khopEnd)}
${bgSrc.slice(start, end)}; return tiemCauNoiSurveyJs;`)(
    chrome, { info() {} }, URL);
  return { inject: fn, calls };
}

const MANIFEST = JSON.parse(fs.readFileSync(path.join(root, "manifest.json"), "utf8"));
const SENDER = { tab: { id: 7 }, frameId: 3, url: "https://dichvucong.gov.vn/nop-ho-so?formalityId=x" };

test("background tiêm đúng nhóm MAIN có surveyjs-main.js vào đúng frame khi chưa có cầu nối", async () => {
  const { inject, calls } = loadInject(MANIFEST, false);
  assert.deepEqual(await inject(SENDER), { ok: true, injected: true });
  assert.equal(calls.length, 2);
  assert.deepEqual(calls[1].target, { tabId: 7, frameIds: [3] });
  assert.equal(calls[1].world, "MAIN");
  const group = MANIFEST.content_scripts.find((cs) => cs.world === "MAIN" && cs.js.includes("content/surveyjs-main.js"));
  assert.deepEqual(calls[1].files, group.js);
});

test("background không tiêm chồng khi cầu nối đang sống, không tiêm ngoài Cổng DVC quốc gia", async () => {
  const alive = loadInject(MANIFEST, true);
  assert.deepEqual(await alive.inject(SENDER), { ok: true, injected: false });
  assert.equal(alive.calls.length, 1, "chỉ hỏi, không tiêm file");
  const other = loadInject(MANIFEST, false);
  const res = await other.inject({ ...SENDER, url: "https://dichvucong.bacninh.gov.vn/x" });
  assert.equal(res.ok, false);
  assert.equal(other.calls.length, 0);
});
