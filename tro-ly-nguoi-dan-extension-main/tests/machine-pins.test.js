// Dịch vụ ghim THEO MÁY: lưu chrome.storage.local (không theo tài khoản, không storage.sync), mặc định tắt, tối đa 8,
// bật thì màn chọn thủ tục CHỈ hiện khung ghim; bảng ghim là màn con của Cài đặt.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "sidebar.html"), "utf8");
const sidebar = fs.readFileSync(path.join(root, "sidebar.js"), "utf8");
const code = sidebar.replace(/^\s*\/\/.*$/gm, "");

function extractFn(name) {
  const start = sidebar.indexOf(`function ${name}(`);
  assert.ok(start >= 0, name);
  let depth = 0;
  // Thân hàm bắt đầu ở ") {" — tham số mặc định dạng { a = 1 } = {} cũng có ngoặc nhọn.
  for (let i = sidebar.indexOf(") {", start) + 2; i < sidebar.length; i++) {
    if (sidebar[i] === "{") depth++;
    else if (sidebar[i] === "}" && --depth === 0) return sidebar.slice(start, i + 1);
  }
  throw new Error(name);
}

test("lưu theo máy: chrome.storage.local, không dùng storage.sync", () => {
  assert.match(code, /const MACHINE_PINS_KEY = "tlnd_machine_pins";/);
  assert.match(code, /chrome\.storage\.local\.set\(\{ \[MACHINE_PINS_KEY\]: machinePins \}/);
  assert.match(code, /chrome\.storage\.local\.get\(\[MACHINE_PINS_KEY, MACHINE_PIN_CATALOG_KEY\]/);
  assert.doesNotMatch(code, /storage\.sync/);
});

test("cấu hình đọc từ storage: mặc định tắt, bỏ key trùng/rỗng, tối đa 8, tên ≤ 60 ký tự", () => {
  const clean = new Function("PIN_MAX", `${extractFn("cleanMachinePins")}; return cleanMachinePins;`)(8);
  assert.deepEqual(clean(undefined), { on: false, name: "", field: "", pins: [] });
  assert.equal(clean({ field: "tu-phap" }).field, "tu-phap");
  assert.equal(clean({ on: "true" }).on, false);
  const keys = Array.from({ length: 10 }, (_, i) => `k${i}`);
  const v = clean({ on: true, name: "x".repeat(80), pins: ["a", "a", "", 3, ...keys] });
  assert.equal(v.on, true);
  assert.equal(v.name.length, 60);
  assert.deepEqual(v.pins, ["a", ...keys.slice(0, 7)]);
});

test("thủ tục ghim theo thứ tự cán bộ xếp; key không có trong danh sách tài khoản thì ẩn", () => {
  const pinnedItems = new Function("machinePins", `${extractFn("pinnedItems")}; return pinnedItems;`)(
    { pins: ["c", "x", "a"] });
  const items = [{ key: "a" }, { key: "b" }, { key: "c" }];
  assert.deepEqual(pinnedItems(items).map((it) => it.key), ["c", "a"]);
});

test("bật ghim: màn chọn thủ tục chỉ hiện khung ghim (không kèm thủ tục hay dùng); tắt: như cũ", () => {
  const fill = extractFn("fillHomeServiceList");
  assert.match(fill, /const pinned = machinePins\.on \? pinnedItems\(all\) : \[\];/);
  assert.match(fill, /if \(machinePins\.on && \(pinned\.length \|\| !hmongMode\)\) \{\s*box\.appendChild\(renderPinBox\(pinned, hmongMode\)\);\s*return;/);
  assert.match(fill, /ask\.textContent = "Bạn có thể hỏi tôi:";/);
  const render = extractFn("renderServiceList");
  assert.match(render, /rememberPinCatalog\(all, card\.categories\);/);
  assert.match(render, /fillHomeServiceList\(\);/);
});

test("bấm thủ tục ghim đi đúng đường chọn thủ tục như thẻ thường", () => {
  const tiles = extractFn("renderServiceTiles");
  assert.match(tiles, /b\.addEventListener\("click", \(\) => pickProcedure\(it\)\);/);
});

test("Cài đặt có công tắc + lối vào bảng ghim; màn chờ và menu tài khoản có lối vào", () => {
  assert.match(html, /<button id="pins-set-switch" class="settings-switch"[^>]*role="switch"[^>]*aria-checked="false"/);
  assert.match(html, /<button id="pins-open-btn" class="pins-open" type="button" hidden>/);
  assert.match(html, /<section class="settings-screen pins-screen" id="pins-screen"[^>]*hidden>/);
  assert.match(html, /<p class="start-pins" id="start-pins" hidden><\/p>/);
  assert.match(html, /<button id="acc-pins-btn" class="acc-pins" type="button">Dịch vụ ghim của máy này<\/button>/);
  assert.match(code, /\$pinsOpenBtn\?\.addEventListener\("click", \(\) => openPinsScreen\(\)\);/);
});

test("đóng Cài đặt đóng cả bảng ghim (màn con dùng chung body.settings-mode)", () => {
  const close = extractFn("closeSettingsScreen");
  assert.match(close, /if \(!\$settingsScreen \|\| !document\.body\.classList\.contains\("settings-mode"\)\) return;/);
  assert.match(close, /if \(\$pinsScreen\) \$pinsScreen\.hidden = true;/);
  assert.match(extractFn("openSettingsScreen"), /if \(\$pinsScreen\) \$pinsScreen\.hidden = true;/);
});

test("lĩnh vực của quầy: 6 loại BE gửi kèm thẻ, lưu theo máy, bảng ghim lọc sẵn theo lĩnh vực; BE cũ không gửi thì ẩn", () => {
  assert.match(code, /rememberPinCatalog\(all, card\.categories\);/);
  assert.match(html, /<div class="settings-row" id="pins-field-row" hidden>/);
  assert.match(html, /<div class="pins-filters" id="pins-filters" role="group" aria-label="Lọc theo lĩnh vực" hidden><\/div>/);
  assert.match(extractFn("openPinsScreen"), /pinFilter = pinCategories\(\)\.some\(\(c\) => c\.id === machinePins\.field\) \? machinePins\.field : "";/);
  assert.match(extractFn("renderPinField"), /\$pinsFieldRow\.hidden = !machinePins\.on \|\| !cats\.length;/);
  assert.match(extractFn("renderPinFilters"), /\$pinsFilters\.hidden = !cats\.length;/);
});
