// Hàng nút "← Quay lại" | "Bước tiếp theo" trên panel Auto Fill: bấm nút chuyển bước của wizard cổng (vd đang ở Thành
// phần hồ sơ của khai sinh → về trang tờ khai), giống lệnh "quay lại bước trước" của trợ lý người dân.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const read = (...p) => fs.readFileSync(path.join(root, ...p), "utf8");
const strip = (code) => code.replace(/\/\/.*/g, "");
const popup = read("popup.js");
const html = read("popup.html");
const content = read("content.js");

// ---- DOM giả tối thiểu để chạy đúng hàm tìm nút của content.js ----
class El {
  constructor(tag, { text = "", attrs = {}, visible = true, dialog = false, disabled = false } = {}) {
    this.tagName = tag.toUpperCase();
    this.textContent = text;
    this.attrs = attrs;
    this.visible = visible;
    this.dialog = dialog;
    this.disabled = disabled;
    this.children = [];
    this.parentElement = null;
    this.clicks = 0;
  }
  add(...kids) { for (const k of kids) { k.parentElement = this; this.children.push(k); } return this; }
  getAttribute(n) { return Object.prototype.hasOwnProperty.call(this.attrs, n) ? this.attrs[n] : null; }
  closest() {
    for (let el = this; el; el = el.parentElement) if (el.dialog) return el;
    return null;
  }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  matches(selector) {
    return selector.split(",").map((s) => s.trim()).some((s) => {
      if (s === 'button[data-e2e="btn-back"]') return this.tagName === "BUTTON" && this.attrs["data-e2e"] === "btn-back";
      if (s === 'button[data-e2e="btn-next"]') return this.tagName === "BUTTON" && this.attrs["data-e2e"] === "btn-next";
      if (s.startsWith("#")) return this.attrs.id === s.slice(1);
      if (s === 'button[id^="kt_buoc-tiep-theo"]') return this.tagName === "BUTTON" && String(this.attrs.id || "").startsWith("kt_buoc-tiep-theo");
      if (s === "button") return this.tagName === "BUTTON";
      if (s === "a.btn") return this.tagName === "A" && /\bbtn\b/.test(this.attrs.class || "");
      if (s === '[role="button"]') return this.attrs.role === "button";
      if (s === 'input[type="button"]') return this.tagName === "INPUT" && this.attrs.type === "button";
      return false;
    });
  }
  querySelectorAll(selector) { return this.all().filter((el) => el.matches(selector)); }
  click() { this.clicks += 1; }
}

function finder(body, which = "back") {
  const start = content.indexOf("const PORTAL_STEP_NEXT_SELECTORS");
  const end = content.indexOf("// Nút \"Quay lại\" là <button> mặc định type=submit", start);
  assert.ok(start > 0 && end > start, "không tìm thấy khối tìm nút Quay lại trong content.js");
  const ctx = vm.createContext({
    document: { body, querySelectorAll: (s) => body.querySelectorAll(s) },
    isVisible: (el) => !!el.visible,
    nodeText: (el) => String(el?.textContent || "").replace(/\s+/g, " ").trim(),
    foldChoiceText: (v) => String(v || "").replace(/Đ/g, "D").replace(/đ/g, "d").normalize("NFD")
      .replace(/[̀-ͯ]/g, "").toLowerCase().replace(/\s+/g, " ").trim(),
  });
  vm.runInContext(`${content.slice(start, end)}\nthis.back = findPortalBackButton; this.next = findPortalNextButton;`, ctx);
  return ctx[which]();
}

test("lấy nút Quay lại NẰM CẠNH nút đi tiếp của bước đang mở, không lấy nút quay lại của khung trang", () => {
  const headerBack = new El("button", { text: "Quay lại" });
  const back = new El("button", { text: "Quay lại" });
  const next = new El("button", { text: "Bước tiếp theo", attrs: { id: "nop-thu-tuc-b-3" } });
  const body = new El("body").add(
    new El("header").add(headerBack),
    new El("main").add(new El("div").add(new El("div").add(back, next))),
  );
  assert.equal(finder(body), back);
});

test("cổng tư pháp mới: nút data-e2e=btn-back", () => {
  const back = new El("button", { text: "←", attrs: { "data-e2e": "btn-back" } });
  const next = new El("button", { text: "Tiếp", attrs: { "data-e2e": "btn-next" } });
  assert.equal(finder(new El("body").add(new El("div").add(back, next))), back);
  // Không có nút đi tiếp (bước cuối) vẫn nhận btn-back.
  const only = new El("button", { text: "Quay lại", attrs: { "data-e2e": "btn-back" } });
  assert.equal(finder(new El("body").add(new El("div").add(only))), only);
});

test("nút đi tiếp theo chữ (cổng không có id) + nút quay lại có mũi tên", () => {
  const back = new El("button", { text: "« Quay lại bước trước" });
  const next = new El("button", { text: "Bước tiếp theo »" });
  assert.equal(finder(new El("body").add(new El("div").add(back, next))), back);
});

test("không bấm bừa: không có nút đi tiếp, không btn-back → không tìm thấy", () => {
  const loose = new El("button", { text: "Quay lại" });
  assert.equal(finder(new El("body").add(new El("div").add(loose))), null);
});

test("bỏ nút Quay lại trong hộp thoại và nút đang ẩn", () => {
  const next = new El("button", { text: "Bước tiếp theo", attrs: { id: "kt_buoc-tiep-theo-2" } });
  const inDialog = new El("button", { text: "Quay lại" });
  const hidden = new El("button", { text: "Quay lại", visible: false });
  const body = new El("body").add(new El("div").add(
    new El("div", { dialog: true }).add(inDialog), hidden, next,
  ));
  assert.equal(finder(body), null);
});

test("content: frame không có nút thì im, chặn bấm 2 lần liền, không để form submit tải lại trang", () => {
  const code = strip(content);
  assert.match(code, /const back = findPortalBackButton\(\);\s*const next = findPortalNextButton\(\);\s*if \(!back && !next\) return;/);
  assert.match(code, /Date\.now\(\) - portalNavClickedAt < PORTAL_NAV_COOLDOWN_MS[\s\S]*?portalNavClickedAt = Date\.now\(\);\s*if \(goBack\) clickPortalBackWithoutReload\(button\);/);
  const fn = code.match(/function clickPortalBackWithoutReload\(button\) \{[\s\S]*?\n  \}/);
  assert.ok(fn, "không tìm thấy clickPortalBackWithoutReload");
  assert.match(fn[0], /addEventListener\("submit", block, true\)/);
  assert.match(fn[0], /e\.target !== form\) return;\s*e\.preventDefault\(\);\s*e\.stopImmediatePropagation\(\);/);
  assert.match(fn[0], /button\.click\(\);[\s\S]*removeEventListener\("submit", block, true\)/);
});

// Mô phỏng cổng: nút Quay lại (type=submit mặc định) chung form với "Gửi hồ sơ"; click() của extension phát submit
// ĐỒNG BỘ khi nút còn trong form cũ → submit lan tới handler onSubmit của trang (= nộp hồ sơ) nếu không chặn trọn.
function backClickOnSubmitForm(code, fnName) {
  const fn = code.match(new RegExp(`function ${fnName}\\(button\\) \\{[\\s\\S]*?\\n  \\}`));
  assert.ok(fn, `không tìm thấy ${fnName}`);
  const listeners = [];
  const window = {
    addEventListener: (type, cb, capture) => listeners.push({ type, cb, capture }),
    removeEventListener: (type, cb, capture) => {
      const i = listeners.findIndex((l) => l.type === type && l.cb === cb && l.capture === capture);
      if (i >= 0) listeners.splice(i, 1);
    },
  };
  const page = { back: 0, sent: 0, reloaded: 0 };
  const form = {};
  const submit = () => {
    const e = {
      target: form, defaultPrevented: false, stopped: false,
      preventDefault() { this.defaultPrevented = true; },
      stopPropagation() { this.stopped = true; },
      stopImmediatePropagation() { this.stopped = true; },
    };
    for (const l of listeners.filter((x) => x.type === "submit" && x.capture)) {
      l.cb(e); // window, pha capture: chạy trước mọi listener của trang (React gắn ở khung gốc)
      if (e.stopped) break;
    }
    if (!e.stopped) page.sent += 1; // onSubmit của form bước Nhận kết quả = Gửi hồ sơ
    if (!e.defaultPrevented) page.reloaded += 1;
  };
  const button = { form, click() { page.back += 1; submit(); } };
  const ctx = vm.createContext({ window });
  vm.runInContext(`${fn[0]}\nthis.run = ${fnName};`, ctx);
  ctx.run(button);
  const after = { ...page };
  submit(); // cán bộ tự bấm "Gửi hồ sơ" sau đó: trang phải nhận submit như thường
  return { after, listeners, sentLater: page.sent - after.sent };
}

test("Quay lại ở bước Nhận kết quả KHÔNG nộp hồ sơ: chặn trọn submit kéo theo cú bấm, gỡ chặn ngay sau", () => {
  const { after, listeners, sentLater } = backClickOnSubmitForm(content, "clickPortalBackWithoutReload");
  assert.equal(after.back, 1, "onClick của nút Quay lại vẫn chạy");
  assert.equal(after.sent, 0, "không được gọi onSubmit (Gửi hồ sơ) của trang");
  assert.equal(after.reloaded, 0, "không tải lại trang");
  assert.equal(listeners.length, 0, "gỡ listener chặn submit");
  assert.equal(sentLater, 1, "submit sau đó (cán bộ tự bấm Gửi hồ sơ) không bị chặn");
});

test("Bước tiếp theo: chỉ bấm nút đúng chữ đi tiếp, KHÔNG BAO GIỜ bấm Gửi / Nộp hồ sơ hay Xem trước", () => {
  const next = new El("button", { text: "Bước tiếp theo", attrs: { id: "kt_buoc-tiep-theo-1" } });
  assert.equal(finder(new El("body").add(new El("div").add(next)), "next"), next);
  const send = new El("button", { text: "Gửi hồ sơ", attrs: { "data-e2e": "btn-next", id: "kt_gui-ho-so" } });
  const preview = new El("button", { text: "Xem trước tờ khai", attrs: { id: "xem-truoc-to-khai" } });
  const nop = new El("button", { text: "Nộp hồ sơ" });
  const back = new El("button", { text: "Quay lại", attrs: { "data-e2e": "btn-back" } });
  const last = new El("body").add(new El("div").add(back, preview, send, nop));
  assert.equal(finder(last, "next"), null);
  assert.equal(finder(last, "back"), back, "bước cuối vẫn quay lại được");
  // iGate: nút giữa các bước ghi "Tiếp tục"; panel bước ẩn không tính.
  const hiddenNext = new El("button", { text: "Tiếp tục", visible: false });
  const tiepTuc = new El("button", { text: "Tiếp tục" });
  assert.equal(finder(new El("body").add(hiddenNext, tiepTuc), "next"), tiepTuc);
  // Nút "Tiếp tục" trong hộp thoại không phải nút chuyển bước.
  assert.equal(finder(new El("body").add(new El("div", { dialog: true }).add(new El("button", { text: "Tiếp tục" }))), "next"), null);
});

test("panel: hàng hai nút chia đôi, ẩn mặc định; nút trang không có thì mờ; gửi thẳng một lần", () => {
  assert.match(html, /<div id="portalNavBar" class="portal-nav" hidden>\s*<button id="portalBackBtn"[^>]*disabled[\s\S]*?<button id="portalNextBtn"[^>]*disabled/);
  assert.match(read("popup.css"), /\.portal-nav \{[^}]*grid-template-columns: 1fr 1fr;/);
  const code = strip(popup);
  assert.match(code, /portalNavBar\.hidden = !\(portalNav\?\.back\?\.found \|\| portalNav\?\.next\?\.found\);/);
  assert.match(code, /portalBackBtn\.disabled = busy \|\| !portalNavUsable\("back"\);/);
  assert.match(code, /portalNextBtn\.disabled = busy \|\| !portalNavUsable\("next"\);/);
  assert.match(code, /askPortalNav\("findPortalNav"\)/);
  assert.match(code, /askPortalNav\(goBack \? "clickPortalBack" : "clickPortalNext"\)/);
  const fn = code.match(/async function askPortalNav\(action\) \{[\s\S]*?\n\}/);
  assert.ok(fn);
  assert.match(fn[0], /chrome\.tabs\.sendMessage\(tabId, \{ action \}/);
  assert.doesNotMatch(fn[0], /sendToContent/);
});
