// Trang chủ theo Figma: đầu phiên (khung chat chỉ có màn chọn thủ tục) header + thanh nút + robot chào nằm liền
// trên một nền elip xanh có cảnh thành phố; có tin khác là về giao diện chat thường.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const strip = (s) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const sidebar = strip(fs.readFileSync(path.join(root, "sidebar.js"), "utf8"));
const html = fs.readFileSync(path.join(root, "sidebar.html"), "utf8");
const css = strip(fs.readFileSync(path.join(root, "sidebar.css"), "utf8"));

test("home-mode bật khi màn chọn thủ tục là nội dung duy nhất, theo dõi khung tin nhắn", () => {
  const fn = sidebar.match(/function syncHomeMode\(\) \{[\s\S]*?\n  \}/)[0];
  assert.match(fn, /\$messages\.children\.length === 1/);
  assert.match(fn, /classList\.contains\("svc-block"\)/);
  assert.match(sidebar, /new MutationObserver\(syncHomeMode\)\.observe\(\$messages, \{ childList: true \}\)/);
});

test("lớp nền elip có trong sidebar.html", () => {
  assert.match(html, /<div class="home-bg" aria-hidden="true">/);
});

test("home-mode: header bỏ mép sóng, nền trong suốt; không áp khi đang ở màn bắt đầu/cài đặt", () => {
  assert.match(css, /body\.home-mode:not\(\.start-mode, \.settings-mode\) \.home-bg \{[\s\S]*?display: block/);
  assert.match(css, /body\.home-mode:not\(\.start-mode, \.settings-mode\) \.bot-h-top \{ background: transparent; -webkit-mask: none; mask: none; \}/);
});
