// Kiosk tự phục vụ: agent chèn nguyên văn extension qua proxy, lớp giả chrome.* mang runtime.id "tlnd-kiosk". Trên kiosk
// thủ tục chọn trên app kiosk (app chỉ ghi nhận hồ sơ đi qua màn chọn của nó) → trợ lý khai kioskRuntime để BE chỉ chào,
// không đưa danh sách / tìm thủ tục; "Trò chuyện mới" và nộp xong KHÔNG kéo trang về trang chủ DVC.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const strip = (src) => src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const sidebar = strip(fs.readFileSync(path.join(root, "sidebar.js"), "utf8"));

const between = (src, start, end) => {
  const i = src.indexOf(start);
  assert.ok(i >= 0, start);
  const j = src.indexOf(end, i + start.length);
  assert.ok(j > i, end);
  return src.slice(i, j);
};

test("nhận kiosk theo runtime.id của lớp giả proxy và khai kioskRuntime", () => {
  assert.match(sidebar, /const KIOSK = \(\(\) => \{ try \{ return chrome\.runtime\.id === "tlnd-kiosk"; \}/);
  assert.match(sidebar, /kioskRuntime: KIOSK,/);
});

test("thẻ chào kiosk chỉ vẽ lời chào, không danh sách / tìm kiếm, và được coi là lượt chào", () => {
  assert.match(sidebar, /if \(card\.kiosk\) \{ renderKioskGreeting\(card\); return; \}/);
  const kiosk = between(sidebar, "function renderKioskGreeting(card) {", "function renderServiceList(card) {");
  assert.doesNotMatch(kiosk, /openServiceSheet|navCard|svc-voice|renderCounterTools|renderDvcRatingEntry/);
  assert.match(kiosk, /kioskNhacTrangChu && card\.kioskHint/);
  assert.match(sidebar, /c\.greeting\s*&& \(\(c\.items \|\| \[\]\)\.length \|\| c\.kiosk\)/);
});

test("Trò chuyện mới trên kiosk không điều hướng về trang chủ DVC, mở lời chào ngay", () => {
  const ret = between(sidebar, "async function returnToStart(", "async function docCoMoChonThuTuc()");
  assert.match(ret, /if \(reason === "manual" && KIOSK\) \{\s*kioskNhacTrangChu = true;[\s\S]*?\} else if \(reason === "manual" && !alreadyOnDvcHome\)/);
  assert.match(sidebar, /if \(\(KIOSK \|\| !\(EMBEDDED && !START_FRESH_ON_DVC_HOME\)\) && document\.body\.classList\.contains\("start-mode"\)\)/);
});

test("nộp xong trên kiosk không điều hướng (app kiosk tự bắt trang thành công rồi về trang của nó)", () => {
  const fn = between(sidebar, "async function clearCitizenSessionAndGoHome(", "async function returnToStart(");
  const stop = fn.indexOf("if (KIOSK) return;");
  assert.ok(stop > 0, "thiếu nhánh kiosk");
  assert.ok(stop < fn.indexOf("DVC_HOME_URL"), "nhánh kiosk phải đứng trước mọi lệnh điều hướng");
});

test("Trò chuyện mới trên kiosk không mời lại hồ sơ vừa bỏ; tải lại trang thì mời như thường", () => {
  const ret = between(sidebar, "async function returnToStart(", "async function docCoMoChonThuTuc()");
  // Lượt chào kế tiếp báo BE bỏ qua hồ sơ trên trang, nhịp dò trang nhớ chữ ký trang hiện tại.
  assert.match(ret, /kioskBoQuaHoSoMoSan = true;\s*resumeProbeSig = resumeSig\(await sendToContent\(\{ action: "getPageContext" \}\)\);/);
  assert.match(sidebar, /\.\.\.\(kioskBoQuaHoSoMoSan \? \{ skipResume: true \} : \{\}\),/);
  // Một lần: tắt ngay sau khi dựng client_context của lượt đó.
  assert.match(sidebar, /capabilities: CLIENT_CAPABILITIES,\s*\};\s*kioskBoQuaHoSoMoSan = false;/);
  // Chữ ký trang dùng chung một hàm với nhịp dò (cùng cách nhận hồ sơ).
  assert.match(sidebar, /const sig = resumeSig\(c\);\s*if \(sig === resumeProbeSig/);
});

// Trang của chính app kiosk (WEB2 kiosk.<tỉnh>.gov.vn): nút Home mở trang chủ kèm isLogout=true sau khi xoá cookie,
// nộp xong app mở /vi/kiosk/callback?…&saved=true → hết lượt công dân, bỏ phiên đang nhớ; không dựng khung trợ lý.
const vm = require("node:vm");
const contentSrc = fs.readFileSync(path.join(root, "content.js"), "utf8");
const chayContentTrenKiosk = (url, runtimeId = "tlnd-kiosk") => {
  const removed = [];
  const diTiep = [];
  const u = new URL(url);
  const window = {};
  const chrome = {
    runtime: { id: runtimeId, lastError: undefined, getURL: (p) => p, sendMessage(m) { diTiep.push(m); } },
    storage: { local: { remove: (k, cb) => { removed.push(k); cb && cb(); } } },
  };
  window.top = window;
  // Ngoài nhánh kiosk, content.js đi tiếp tới phần dựng trợ lý (cần DOM, môi trường test không có) → dừng ở đó.
  try { vm.runInNewContext(contentSrc, { window, chrome, location: u, URLSearchParams, console }); } catch (_) { }
  return { removed, diTiep };
};

test("kiosk: nút Home (isLogout=true) và callback nộp xong bỏ phiên đang nhớ, không dựng trợ lý", () => {
  const home = chayContentTrenKiosk("https://kiosk.quangtri.gov.vn/vi/batso?isLogout=true");
  assert.deepEqual(home.removed, ["tlnd_journey"]);
  assert.deepEqual(home.diTiep, []);
  assert.deepEqual(
    chayContentTrenKiosk("https://kiosk.quangtri.gov.vn/vi/kiosk/callback?maSoHoSo=X&ministryCode=Y&saved=true").removed,
    ["tlnd_journey"],
  );
});

// Bấm Home khi đang làm dở không mang isLogout=true: về bất kỳ trang nào của app là đã rời hồ sơ, hồ sơ mở ra sau đó
// (kể cả cùng thủ tục) phải là phiên mới.
test("kiosk: về trang app kiosk bất kỳ cũng bỏ phiên đang nhớ, không dựng trợ lý", () => {
  const trang = chayContentTrenKiosk("https://kiosk.quangtri.gov.vn/vi/batso");
  assert.deepEqual(trang.removed, ["tlnd_journey"]);
  assert.deepEqual(trang.diTiep, []);
  assert.deepEqual(chayContentTrenKiosk("https://kiosk.quangtri.gov.vn/vi/kiosk/callback?maSoHoSo=X").removed, ["tlnd_journey"]);
});

test("Chrome thật (runtime.id khác) trên tên miền kiosk vẫn đi luồng cũ", () => {
  const r = chayContentTrenKiosk("https://kiosk.quangtri.gov.vn/vi/batso?isLogout=true", "abcdefghijklmnop");
  assert.deepEqual(r.removed, []);
  assert.ok(r.diTiep.length > 0);
});
