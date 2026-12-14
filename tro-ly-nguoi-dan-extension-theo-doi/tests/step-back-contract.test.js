// Quay lại bước trước trên wizard tư pháp: trợ lý bấm nút "Quay lại" của cổng và đếm lại ô tờ khai khi lùi về Kê khai.
// BE (chat/step_back.py) chỉ bật khi thấy capability supportsStepBack.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const read = (...p) => fs.readFileSync(path.join(root, ...p), "utf8");
const strip = (code) => code.replace(/\/\/.*/g, "");
const sidebar = read("sidebar.js");
const guided = read("content", "guided-steps.js");

test("khai capability supportsStepBack", () => {
  const block = sidebar.match(/const CLIENT_CAPABILITIES = Object\.freeze\(\{([\s\S]*?)\}\);/);
  assert.ok(block, "không tìm thấy CLIENT_CAPABILITIES");
  assert.match(strip(block[1]), /supportsStepBack:\s*true/);
});

test("hai lệnh chạy ngoài runActions (không ask() lồng trong ask())", () => {
  const code = strip(sidebar);
  assert.match(code, /a\.type === "guided_click_back"\) \{\s*setTimeout\(\(\) => \{ void runGuidedBack\(\); \}, 0\);/);
  assert.match(code, /a\.type === "step_back_scan"\) \{\s*setTimeout\(\(\) => \{ void runStepBackScan\(a\); \}, 0\);/);
});

test("báo BE kết quả: không thấy nút / số ô tờ khai sau khi lùi", () => {
  const code = strip(sidebar);
  assert.match(code, /async function runGuidedBack\(\)[\s\S]*?action: "guidedClickBack"[\s\S]*?__event:step_back_failed/);
  assert.match(code, /async function runStepBackScan\(a\)[\s\S]*?action: "fieldReviewMark"[\s\S]*?__event:step_back_form:/);
});

test("engine bấm đúng nút Quay lại của cổng tư pháp", () => {
  const code = strip(guided);
  assert.match(code, /button\[data-e2e="btn-back"\]/);
  assert.match(code, /fold\(el\.textContent\) === "quay lai"/); // bước 3: nút trơn, khớp nguyên chữ
  assert.match(code, /msg\?\.action !== "guidedClickBack"/);
});

test("bấm nút Quay lại nằm cạnh nút đi tiếp của bước đang mở, ưu tiên trước mọi nút quay lại khác", () => {
  const code = strip(guided);
  assert.match(code, /STEP_ACTION_SELECTORS = \["#nop-thu-tuc-b-3"/);
  assert.match(code, /function findBackButton\(\) \{\s*const beside = stepBackButton\(\);\s*if \(beside\) return beside;/);
});

test("không bấm Quay lại hai lần liền (lùi 2 bước)", () => {
  const code = strip(guided);
  assert.match(code, /Date\.now\(\) - lastBackAt < BACK_COOLDOWN_MS[\s\S]*?lastBackAt = Date\.now\(\);\s*clickBackWithoutReload\(button\);/);
});

test("bấm Quay lại không để form submit tải lại trang (tải lại = cổng về bước Chủ hồ sơ)", () => {
  const code = strip(guided);
  const fn = code.match(/function clickBackWithoutReload\(button\) \{[\s\S]*?\n  \}/);
  assert.ok(fn, "không tìm thấy clickBackWithoutReload");
  assert.match(fn[0], /addEventListener\("submit", block, true\)/);
  assert.match(fn[0], /e\.target !== form\) return;\s*e\.preventDefault\(\);\s*e\.stopImmediatePropagation\(\);/);
  assert.match(fn[0], /button\.click\(\);[\s\S]*removeEventListener\("submit", block, true\)/);
  assert.doesNotMatch(fn[0], /clickLikeUser/);
});

// Mô phỏng cổng: nút Quay lại (type=submit mặc định) chung form với "Gửi hồ sơ"; click() của extension phát submit
// ĐỒNG BỘ khi nút còn trong form cũ → submit lan tới handler onSubmit của trang (= nộp hồ sơ) nếu không chặn trọn.
test("nói \"quay lại\" ở bước Nhận kết quả KHÔNG nộp hồ sơ: chặn trọn submit kéo theo cú bấm, gỡ chặn ngay sau", () => {
  const fn = guided.match(/function clickBackWithoutReload\(button\) \{[\s\S]*?\n  \}/);
  assert.ok(fn, "không tìm thấy clickBackWithoutReload");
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
  vm.runInContext(`${fn[0]}\nthis.run = clickBackWithoutReload;`, ctx);
  ctx.run(button);
  assert.equal(page.back, 1, "onClick của nút Quay lại vẫn chạy");
  assert.equal(page.sent, 0, "không được gọi onSubmit (Gửi hồ sơ) của trang");
  assert.equal(page.reloaded, 0, "không tải lại trang");
  assert.equal(listeners.length, 0, "gỡ listener chặn submit");
  submit(); // công dân tự bấm "Gửi hồ sơ" sau đó: trang phải nhận submit như thường
  assert.equal(page.sent, 1);
});
