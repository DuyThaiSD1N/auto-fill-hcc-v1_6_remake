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

test("nền trang chủ (Figma) có trong sidebar.html, ảnh tồn tại", () => {
  assert.match(html, /<div class="home-bg" aria-hidden="true"><img src="assets\/ui\/nen-trang-chu\.svg"/);
  assert.ok(fs.existsSync(path.join(root, "assets/ui/nen-trang-chu.svg")));
});

test("home-mode: header bỏ mép sóng, nền trong suốt; không áp khi đang ở màn bắt đầu/cài đặt", () => {
  assert.match(css, /body\.home-mode:not\(\.start-mode, \.settings-mode\) \.home-bg \{[\s\S]*?display: block/);
  assert.match(css, /body\.home-mode:not\(\.start-mode, \.settings-mode\) \.bot-h-top \{ background: transparent; -webkit-mask: none; mask: none; \}/);
});

test("đã chọn thủ tục (lượt không kèm thẻ chọn, state khác greet) thì gỡ khối chào + danh sách, trước mọi nhánh return", () => {
  const render = sidebar.slice(sidebar.indexOf("function renderReply(d, opts)"));
  const go = render.indexOf('$messages.querySelectorAll(".svc-block").forEach((n) => n.remove())');
  assert.ok(go > 0 && go < render.indexOf("return;"), "phải gỡ trước nhánh QR hướng dẫn return sớm");
  assert.match(render, /if \(d\.state && d\.state !== "greet" && !\(d\.cards \|\| \[\]\)\.some\(\(c\) => c\.kind === "service_list"\)\)/);
});

test("Trò chuyện mới vào thẳng màn chọn thủ tục; nút Dùng Mic đã bỏ", () => {
  assert.match(sidebar, /chrome\.storage\.local\.set\(\{ \[MO_CHON_THU_TUC_KEY\]: Date\.now\(\) \}\)/);
  assert.doesNotMatch(html, /id="handsfree-btn"/);
});

test("nút âm thanh khi tắt theo Figma: nhãn Tắt âm thanh, nền hồng, icon loa gạch đỏ", () => {
  assert.match(sidebar, /lb\.textContent = ttsMuted \? "Tắt âm thanh" : "Âm thanh"/);
  assert.match(css, /\.bot-h \.tb\.muted, \.bot-h \.tb\.muted:hover \{ background: #fdf3f2; \}/);
  assert.match(css, /\.bot-h \.tb\.muted \.tbi \{ color: #cf3e30; \}/);
  assert.match(html, /<svg class="vx ic-off" viewBox="0 0 24 24"[\s\S]*?<path d="M22 2 2 22"\/>/);
});

test("phiên bản hiện ở chân màn đăng nhập và dưới tiêu đề Cài đặt (vị trí Figma); màn đăng nhập căn giữa dọc", () => {
  assert.match(html, /<\/form>\s*<p class="login-ver" id="login-ver"><\/p>/);
  assert.match(html, /<h1 id="settings-title">Cài đặt<\/h1>\s*<p class="settings-ver" id="settings-ver"><\/p>/);
  assert.match(sidebar, /\$sv\.textContent = `Phiên bản: \$\{\$rm\.textContent\}`/);
  assert.match(css, /\.login-card \{\s*margin-block: auto;/);
});

test("popover tài khoản có dòng phiên bản ở chân (Figma)", () => {
  assert.match(html, /<button id="logout-btn" type="button">Đăng xuất<\/button>\s*<div class="acc-ver" id="acc-ver"><\/div>/);
  assert.match(sidebar, /\$av\.textContent = `Phiên bản: \$\{\$rm\.textContent\}`/);
});
