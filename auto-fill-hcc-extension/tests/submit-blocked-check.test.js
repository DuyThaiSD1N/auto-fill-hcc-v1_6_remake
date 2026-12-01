// Cổng DVC quốc gia (trang nộp một trang) validate SAU cú bấm "Lưu và nộp hồ sơ": còn ô bắt buộc trống thì ô đổi
// aria-invalid="true", captcha thiếu thì nháy toast. Khi đó hồ sơ CHƯA nộp → không được ghi mốc nộp / hỏi đánh giá.
// Luật soát (blockedCheck) do BE cấp; chạy THẬT hàm soát của content.js trong vm với DOM giả.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const src = fs.readFileSync(path.join(__dirname, "..", "content.js"), "utf8");
const start = src.indexOf("    function visibleSubmitMatches(selector) {");
const endMarker = "        return !!text && !ok.some((t) => typeof t === \"string\" && t && text.includes(t));\n      });\n    }\n";
const end = src.indexOf(endMarker, start) + endMarker.length;
assert.ok(start > 0 && end > start, "không tìm thấy hàm soát chặn trong content.js");
const snippet = src.slice(start, end);

const CHECK = {
  waitMs: 2500,
  fieldErrorSelector: '[aria-invalid="true"], .sd-question__erbox',
  toastSelector: '.Toastify__toast, [role="alert"]',
  okText: ["thanh cong"],
};
const el = (text = "", shown = true) => ({ textContent: text, getClientRects: () => (shown ? [1] : []) });

function run(dom) {
  const ctx = vm.createContext({
    Array, Set,
    document: { querySelectorAll: (sel) => dom[sel] || [] },
    getComputedStyle: () => ({ visibility: "visible" }),
    foldSubmitLabel: (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d").toLowerCase(),
  });
  vm.runInContext(`${snippet}\nthis.api = { visibleSubmitMatches, submitLooksBlocked };`, ctx);
  return ctx.api;
}

test("còn ô bắt buộc trống (aria-invalid=true đang hiện) → bị chặn", () => {
  const api = run({ [CHECK.fieldErrorSelector]: [el()] });
  assert.equal(api.submitLooksBlocked(CHECK, new Set()), true);
});

test("toast MỚI báo lỗi (captcha) → bị chặn; toast cũ có từ trước cú bấm không tính", () => {
  const old = el("Lưu nháp thành công lúc trước");
  const captcha = el("Vui lòng nhập mã captcha");
  assert.equal(run({ [CHECK.toastSelector]: [captcha] }).submitLooksBlocked(CHECK, new Set()), true);
  const stale = el("Có lỗi cũ");
  assert.equal(run({ [CHECK.toastSelector]: [stale] }).submitLooksBlocked(CHECK, new Set([stale])), false);
  assert.equal(run({ [CHECK.toastSelector]: [old] }).submitLooksBlocked(CHECK, new Set()), false);
});

test("toast \"Gửi hồ sơ thành công\" hoặc không có gì → không chặn (ghi mốc nộp như thường)", () => {
  assert.equal(run({ [CHECK.toastSelector]: [el("Gửi hồ sơ thành công")] }).submitLooksBlocked(CHECK, new Set()), false);
  assert.equal(run({}).submitLooksBlocked(CHECK, new Set()), false);
  assert.equal(run({ [CHECK.fieldErrorSelector]: [el("", false)] }).submitLooksBlocked(CHECK, new Set()), false,
    "ô lỗi đang ẩn không tính");
});

test("cổng có blockedCheck: chờ rồi soát — bị chặn thì gỡ cú bấm khỏi sessionStorage, không gửi; cổng khác gửi ngay", () => {
  const i = src.indexOf('const click = { action: "dossierSubmitClicked"');
  const block = src.slice(i, src.indexOf("    function visibleSubmitMatches(selector) {", i));
  assert.match(block, /const check = rule\.blockedCheck;/);
  assert.match(block, /if \(submitLooksBlocked\(check, toastsBefore\)\) \{ forgetPendingSubmit\(clickId\); return; \}\s*sendSubmitClick\(click\);/);
  assert.ok(block.indexOf("rememberPendingSubmit(click);") < block.indexOf("const check = rule.blockedCheck;"),
    "vẫn ghi cú bấm trước: nộp được mà trang chuyển đi trước khi soát thì trang kế gửi lại");
  assert.match(block, /return;\s*\}\s*sendSubmitClick\(click\);\s*\};/);
});
