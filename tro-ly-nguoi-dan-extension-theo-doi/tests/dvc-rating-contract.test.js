// Đánh giá hồ sơ trên Cổng DVC quốc gia ("Dịch vụ công của tôi") — tài khoản Bắc Ninh (BE: chat/dvc_rating.py).
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const assert = require("node:assert/strict");

const root = path.resolve(__dirname, "..");
const sidebar = fs.readFileSync(path.join(root, "sidebar.js"), "utf8");
const html = fs.readFileSync(path.join(root, "sidebar.html"), "utf8");
const content = fs.readFileSync(path.join(root, "content/dvc-rating.js"), "utf8");
const manifest = JSON.parse(fs.readFileSync(path.join(root, "manifest.json"), "utf8"));

test("khai capability supportsDvcRating (bản cũ không khai → BE không đưa nút)", () => {
  assert.match(sidebar, /CLIENT_CAPABILITIES[\s\S]*supportsDvcRating:\s*true/);
});

test("content script chỉ nạp ở Cổng DVC quốc gia, frame chính", () => {
  const entry = manifest.content_scripts.find((c) => (c.js || []).includes("content/dvc-rating.js"));
  assert.ok(entry, "thiếu content/dvc-rating.js trong manifest");
  assert.deepEqual(entry.matches, ["https://dichvucong.gov.vn/*"]);
  assert.ok(!entry.all_frames && !entry.world);
  assert.match(content, /window !== window\.top/);
});

test("nhận thẻ theo nhãn 'Mã hồ sơ' và nút theo chữ mức; 3 nút = chưa đánh giá, 1 nút = đã đánh giá", () => {
  assert.match(content, /labelSpans\(document, "Mã hồ sơ"\)/);
  assert.match(content, /rated: buttons\.length === 1 \? levelOf\(buttons\[0\]\) : buttons\.length \? "" : "none"/);
  assert.match(content, /PROCESSING: "proc", COMPLETED: "done", PENDING_SUBMISSION: "draft"/);
});

test("bấm mức: hộp xác nhận phải ghi đúng mã hồ sơ, lệch thì Đóng; xác nhận xong hậu kiểm thẻ còn đúng 1 nút", () => {
  const body = content.slice(content.indexOf("async function rate("));
  assert.match(body, /if \(modalNo && modalNo !== no\) \{\s*modalButton\(modal, "Đóng"\)\?\.click\(\);/);
  assert.match(body, /modalButton\(modal, "Xác nhận"\)/);
  assert.match(body, /left\.length === 1 && levelOf\(left\[0\]\) === level/);
});

test("lệnh BE: dvc_rating_scan / dvc_rating_apply / dvc_rating_end; thẻ kind dvc_rating", () => {
  assert.match(sidebar, /a\.type === "dvc_rating_scan"\) \{\s*setTimeout\(\(\) => \{ void runDvcRatingScan\(a\); \}, 0\);/);
  assert.match(sidebar, /a\.type === "dvc_rating_apply"/);
  assert.match(sidebar, /a\.type === "dvc_rating_end"\) \{\s*closeDvcRatingView\(\);\s*void writeDvcRatingPending\(null\);/);
  assert.match(sidebar, /card\.kind === "dvc_rating"\) return renderDvcRatingCard\(card\)/);
});

test("bấm trên trang theo hàng đợi, kết quả báo BE qua setTimeout (không await ask trong runActions)", () => {
  const body = sidebar.slice(sidebar.indexOf("function enqueueDvcRating"), sidebar.indexOf("function closeDvcRatingView"));
  assert.match(body, /dvcRatingChain = dvcRatingChain\.then\(/);
  assert.match(body, /sendToContent\(\{ action: "dvcRatingClick", no, level \}\)/);
  assert.match(body, /setTimeout\(\(\) => \{ void ask\(`__event:dvc_rating_result:/);
});

test("mở trang danh sách: dừng đồng hồ tự đăng xuất, khối nút cũ thôi là khối đăng xuất; sidebar mới quét tiếp", () => {
  const body = sidebar.slice(sidebar.indexOf("async function runDvcRatingScan"));
  assert.match(body, /await resolveCompletionLogout\("dvc_rating"\)/);
  assert.match(body, /wrap\.classList\.remove\("logout-choice"\)/);
  assert.match(body, /await writeDvcRatingPending\(\{ \.\.\.pending, navs: 1 \}\);\s*await saveJourney\(\);/);
  assert.match(sidebar, /setTimeout\(\(\) => \{ void resumeDvcRatingScan\(\); \}, 800\);/);
});

test("lối vào nằm trong màn danh sách thủ tục (BE gửi card.dvcRating); cài đặt chỉ tài khoản Bắc Ninh", () => {
  assert.match(sidebar, /const rating = renderDvcRatingEntry\(card\.dvcRating\);\s*if \(rating\) el\.appendChild\(rating\);/);
  const body = sidebar.slice(sidebar.indexOf("function renderDvcRatingEntry"), sidebar.indexOf("const COUNTER_TOOL_PAGES"));
  assert.match(body, /if \(!entry\?\.send\) return null;/);
  assert.match(body, /void ask\(entry\.send, "chip", entry\.title \|\| ""\)/);
  assert.doesNotMatch(html, /start-rating-btn/);
  assert.match(html, /id="dvc-rating-row"[^>]*hidden/);
  assert.match(html, /id="dvc-rating-switch"[^>]*role="switch"/);
  assert.match(sidebar, /saveAccountSetting\(\{ dvcRatingAssist: !dvcRatingAssist \}, "dvc-rating-status"\)/);
  assert.match(sidebar, /function forgetAccountSettings\(\) \{[\s\S]*dvcRatingAssist = false;[\s\S]*dvcRatingAssistAvailable = false;/);
});
