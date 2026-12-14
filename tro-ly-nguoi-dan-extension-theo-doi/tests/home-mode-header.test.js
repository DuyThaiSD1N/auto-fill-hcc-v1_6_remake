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
  assert.match(css, /body\.home-mode:not\(\.start-mode, \.settings-mode\) \.bot-h-top \{ background: transparent; \}/);
});

test("đã chọn thủ tục (lượt không kèm thẻ chọn, state khác greet) thì gỡ khối chào + danh sách, trước mọi nhánh return", () => {
  const render = sidebar.slice(sidebar.indexOf("function renderReply(d, opts)"));
  const go = render.indexOf('$messages.querySelectorAll(".svc-block").forEach((n) => n.remove())');
  assert.ok(go > 0 && go < render.indexOf("return;"), "phải gỡ trước nhánh QR hướng dẫn return sớm");
  assert.match(render, /if \(d\.state && d\.state !== "greet" && !\(d\.cards \|\| \[\]\)\.some\(\(c\) => c\.kind === "service_list"\)\)/);
});

test("Trò chuyện mới vào thẳng màn chọn thủ tục; nút Rảnh tay đứng đầu thanh nút (Figma)", () => {
  assert.match(sidebar, /chrome\.storage\.local\.set\(\{ \[MO_CHON_THU_TUC_KEY\]: Date\.now\(\) \}\)/);
  const bar = html.slice(html.indexOf('<div class="tbar">'), html.indexOf('<main class="bot-b"'));
  const ids = [...bar.matchAll(/<button id="([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(ids, ["handsfree-btn", "tts-btn", "reset-btn"]);
  assert.match(bar, /<span class="tbl">Rảnh tay<\/span>/);
  assert.match(sidebar, /\$hfBtn\?\.addEventListener\("click"/);
});

test("nút âm thanh khi tắt theo Figma: nhãn Tắt âm thanh, nền hồng, icon loa gạch đỏ", () => {
  assert.match(sidebar, /lb\.textContent = ttsMuted \? "Tắt âm thanh" : "Âm thanh"/);
  assert.match(css, /\.tbar \.tb\.muted, \.tbar \.tb\.muted:hover \{ background: #fdf3f2; \}/);
  assert.match(css, /\.tbar \.tb\.muted \.tbi \{ color: #cf3e30; \}/);
  assert.match(html, /<svg class="vx ic-off" viewBox="0 0 24 24"[\s\S]*?<path d="M22 2 2 22"\/>/);
});

test("phiên bản hiện ở chân màn đăng nhập và dưới tiêu đề Cài đặt (vị trí Figma); màn đăng nhập neo phía trên, đệm trên co được (Figma 1920)", () => {
  assert.match(html, /<\/form>\s*<p class="login-ver" id="login-ver"><\/p>/);
  assert.match(html, /<h1 id="settings-title">Cài đặt<\/h1>\s*<p class="settings-ver" id="settings-ver"><\/p>/);
  assert.match(sidebar, /\$sv\.textContent = `Phiên bản: \$\{\$rm\.textContent\}`/);
  assert.match(css, /\.login-scrim::before \{ content: ""; flex: 0 1 116px; \}/);
  assert.match(css, /\.login-card \{\s*margin-bottom: auto;/);
});

test("popover tài khoản có dòng phiên bản ở chân (Figma)", () => {
  assert.match(html, /<button id="logout-btn" type="button">Đăng xuất<\/button>\s*<div class="acc-ver" id="acc-ver"><\/div>/);
  assert.match(sidebar, /\$av\.textContent = `Phiên bản: \$\{\$rm\.textContent\}`/);
});

test("header không hiện dòng phiên bản (Figma); số vẫn chép sang popover tài khoản/đăng nhập/Cài đặt", () => {
  assert.match(css, /\.bot-h \.release-meta \{\s*display: none;/);
  assert.match(sidebar, /\$lv\.textContent = \$rm\.textContent/);
});

test("ô nhập nhiều dòng: câu dài xuống dòng, Enter gửi (trừ lúc bộ gõ đang ghép dấu), Shift+Enter xuống dòng", () => {
  assert.match(html, /<textarea id="chat-input" rows="1"/);
  assert.match(sidebar, /e\.key === "Enter" && !e\.shiftKey && !e\.isComposing/);
  assert.match(sidebar, /\$input\?\.addEventListener\("input", vuaOnhap\)/);
  assert.match(css, /#chat-input \{[^}]*resize: none;/);
});

test("khung chat: 2 nút Âm thanh/Trò chuyện mới nằm dưới mép sóng header (Figma), trang chủ giữ sát header", () => {
  const tbar = css.match(/\n\.tbar \{[^}]*\}/)[0];
  assert.doesNotMatch(tbar, /margin-top: -/);
  assert.match(tbar, /padding: 10px 8px 8px;/);
  assert.match(css, /body\.home-mode:not\(\.start-mode, \.settings-mode\) \.tbar \{ margin-top: -14px; padding-top: 0; \}/);
});

test("ô nhập dài hơn 1 dòng (Figma): chữ cả ngang, nút ảnh/mic xuống hàng dưới; tối đa 3 dòng rồi cuộn", () => {
  const fn = sidebar.match(/function vuaOnhap\(\) \{[\s\S]*?\n  \}/)[0];
  assert.match(fn, /classList\.add\("nhieu-dong"\)/);
  assert.match(fn, /Math\.min\(\$input\.scrollHeight, 82\)/);
  assert.match(css, /\.inp-box\.nhieu-dong \{[^}]*grid-template-areas: "chu chu chu" "anh \. mic";/);
});

test("ô thủ tục (hay dùng + Tất cả thủ tục): icon Vuesax theo item.iconVx (Figma, #2DAEA9), không có thì giữ emoji", () => {
  for (const n of ["shield-security", "profile-add", "lovely", "document-copy", "profile-tick", "user-edit", "shop"]) {
    assert.match(sidebar, new RegExp(`"${n}": '<svg class="tt-ic"`));
  }
  assert.match(sidebar, /Object\.hasOwn\(ICON_THU_TUC, it\.iconVx \|\| ""\)/);
  assert.match(sidebar, /<span class="tl-ic">\$\{bieuTuongThuTuc\(it\)\}<\/span>/);
  assert.match(sidebar, /<span class="srow-ic">\$\{bieuTuongThuTuc\(it\)\}<\/span>/);
  assert.match(css, /:is\(\.tl-ic, \.srow-ic\) svg\.tt-ic \{ width: 20px; height: 20px; color: #2daea9; \}/);
});

test("màn Danh sách thủ tục: ẩn 2 nút Âm thanh/Trò chuyện mới, header về dạng thường (Figma)", () => {
  assert.match(css, /body\.svc-sheet-mode \.tbar \{ display: none; \}/);
  assert.match(sidebar, /function openServiceSheet[\s\S]*?classList\.add\("svc-sheet-mode"\);\s*syncHomeMode\(\);\s*const head =/);
  assert.match(sidebar, /function closeServiceSheet[\s\S]*?classList\.remove\("svc-sheet-mode"\);\s*syncHomeMode\(\);/);
  assert.match(sidebar, /toggle\("home-mode", !document\.body\.classList\.contains\("svc-sheet-mode"\)/);
});

test("nền header theo Figma (Bg.svg): gradient + 2 lớp đường cong xanh nhạt, giãn theo khung", () => {
  const top = css.match(/\n\.bot-h-top \{[^}]*\}/)[0];
  assert.match(top, /background: url\("assets\/ui\/nen-header\.svg"\) 0 0 \/ 100% 100% no-repeat;/);
  assert.doesNotMatch(top, /mask/);
  const svg = fs.readFileSync(path.join(root, "assets/ui/nen-header.svg"), "utf8");
  assert.match(svg, /preserveAspectRatio="none"/);
  assert.equal((svg.match(/fill="#2EC3E6"/g) || []).length, 2);
});

test("lớp phủ thả tệp có nút ✕ góc trên phải (bấm được dù lớp phủ pointer-events:none) và Esc để tắt", () => {
  assert.match(html, /<div id="drop-overlay"[\s\S]*?<button id="drop-overlay-close" class="drop-overlay-close" type="button"[\s\S]*?<\/div>/);
  assert.match(css, /\.drop-overlay-close \{[^}]*position: absolute; top: 10px; right: 10px; pointer-events: auto;/);
  assert.match(sidebar, /getElementById\("drop-overlay-close"\)\?\.addEventListener\("click", anLop\)/);
  assert.match(sidebar, /e\.key === "Escape" && !\$dropOverlay\.hidden\) anLop\(\)/);
});

test("khung chat: hàng 2 nút là lớp kính đè lên mép trên danh sách tin nhắn (Figma), bỏ thanh tiến độ", () => {
  // Hàng nút nằm ngay trên <main> (không trong header) để vùng tin nhắn trượt được xuống dưới nó.
  assert.match(html, /<div class="tbar">[\s\S]*?<\/div>\s*<main class="bot-b" id="messages">/);
  assert.doesNotMatch(html.match(/<header class="bot-h">[\s\S]*?<\/header>/)[0], /class="tbar"/);
  const chat = "body:not(.home-mode, .start-mode, .settings-mode, .svc-sheet-mode)";
  const esc = chat.replace(/[.()]/g, "\\$&");
  assert.match(css, new RegExp(`${esc} \\.tbar \\{\\s*z-index: 2; padding-top: 2px; margin-bottom: calc\\(-1 \\* var\\(--tbar-h, 42px\\)\\);`));
  assert.match(css, new RegExp(`${esc} \\.tbar::before \\{[^}]*inset: -88px 0 0;[^}]*linear-gradient\\(to top, rgba\\(255, 255, 255, 0\\) 0, #fff 53px\\)`));
  // Chỉ vùng tin nhắn đứng ngay sau hàng nút (khung hồ sơ phụ dùng chung CSS, không có hàng nút).
  assert.match(css, new RegExp(`${esc} \\.tbar \\+ \\.bot-b \\{ padding-top: calc\\(12px \\+ var\\(--tbar-h, 42px\\)\\); \\}`));
  assert.match(sidebar, /setProperty\("--tbar-h", `\$\{\$tbar\.offsetHeight\}px`\)/);
  assert.match(css, /:is\(\.bot-h, \.tbar, \.bot-f, \.bot-b\) svg\.vx/);
  assert.doesNotMatch(html + css + sidebar, /step-meter|meterBar/);
});

test("thứ tự lớp khung chat: header trên cùng → nền hàng nút (nằm dưới header, không vệt sáng) → tin nhắn", () => {
  const esc = "body:not(.home-mode, .start-mode, .settings-mode, .svc-sheet-mode)".replace(/[.()]/g, "\\$&");
  assert.match(css, new RegExp(`${esc} :is\\(\\.bot-h, \\.lang-bar\\) \\{ position: relative; z-index: 3; \\}`));
  assert.match(css, new RegExp(`${esc} \\.bot-h \\{ background: transparent; \\}`));
});

test("khung chat: hộp xác nhận Cập nhật nằm trên nền trắng của hàng nút (lỗi thật: chỉ lộ tiêu đề, phải về trang chủ)", () => {
  // Hộp nằm giữa header và hàng nút; hàng nút z-index 2 có ::before trắng trùm 88px lên trên — hộp không nâng lớp
  // thì bị phủ mất thân + 2 nút Để sau / Cập nhật ngay.
  const thuTu = ["<header class=\"bot-h\">", 'id="cap-nhat-xac-nhan"', '<div class="tbar">'].map((s) => html.indexOf(s));
  assert.ok(thuTu.every((i, k) => i > 0 && (k === 0 || i > thuTu[k - 1])), "hộp phải nằm giữa header và hàng nút");
  const esc = "body:not(.home-mode, .start-mode, .settings-mode, .svc-sheet-mode)".replace(/[.()]/g, "\\$&");
  assert.match(css, new RegExp(`${esc} \\.cap-nhat-xac-nhan \\{ position: relative; z-index: 3; \\}`));
  assert.match(css, new RegExp(`${esc} \\.tlnd-app:has\\(> \\.cap-nhat-xac-nhan:not\\(\\[hidden\\]\\)\\) \\{ background: #fff; \\}`));
});

test("màn bắt đầu: cụm nút nối liền các bước, cả khối căn giữa; trang chủ neo hai thẻ đáy; dãn dòng 16px chỉ khi khung cao ≥ 940px", () => {
  assert.match(css, /\.start-btn \{\s*margin-top: 6px;/);
  assert.match(css, /\.start-screen \{[\s\S]*?justify-content: safe center;/);
  assert.match(css, /body\.home-mode:not\(\.start-mode, \.settings-mode\) \.svc-block \{ flex: 1 0 auto; \}/);
  assert.match(css, /body\.home-mode:not\(\.start-mode, \.settings-mode\) \.svc-cards \{ margin-top: auto; \}/);
  assert.match(css, /@media \(min-height: 940px\) \{\s*body\.home-mode:not\(\.start-mode, \.settings-mode\) \.svc-block \{ gap: 16px; \}/);
  assert.doesNotMatch(html, /class="start-mic" type="button">🎤/);
  assert.match(html, /class="start-mic" type="button"><svg class="vx start-mic-ic"/);
});
