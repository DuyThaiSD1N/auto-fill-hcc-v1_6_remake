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
