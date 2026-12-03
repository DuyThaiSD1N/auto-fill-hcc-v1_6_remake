const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

// Dịch vụ ghim của máy: panel (popup.js) và trang Cài đặt (settings.js) dùng chung khoá lưu; bấm dòng ghim đi đúng
// luồng "Mở trang thủ tục" có sẵn. Khoá contract để merge chép đè file không nuốt mất nửa nào.
const root = path.join(__dirname, "..");
const strip = (src) => src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const popup = strip(fs.readFileSync(path.join(root, "popup.js"), "utf8"));
const settings = strip(fs.readFileSync(path.join(root, "settings.js"), "utf8"));
const popupHtml = fs.readFileSync(path.join(root, "popup.html"), "utf8");
const settingsHtml = fs.readFileSync(path.join(root, "settings.html"), "utf8");

test("panel và Cài đặt dùng chung khoá ghim theo máy + danh mục panel lưu sẵn", () => {
  for (const src of [popup, settings]) {
    assert.match(src, /MACHINE_PINS_KEY = "autofill_machine_pins"/);
    assert.match(src, /MACHINE_PIN_CATALOG_KEY = "autofill_machine_pin_catalog"/);
    assert.match(src, /PIN_MAX = 8/);
  }
  assert.match(popup, /keKhaiLinkList = list;\s*savePinCatalog\(\);/, "nạp danh mục xong phải lưu cho trang Cài đặt");
  assert.match(popup, /pinCategories = Array\.isArray\(res\?\.categories\)/);
});

test("khối ghim ở màn Đi đến thủ tục, bấm dòng ghim đi luồng Mở trang thủ tục", () => {
  assert.match(popupHtml, /id="pinBlock"/);
  assert.match(popupHtml, /id="pinMoreBtn"/);
  assert.match(popup, /renderPinBlock\(showDest\);/, "applyDestOpen phải vẽ lại khối ghim");
  const open = popup.slice(popup.indexOf("async function openPinned"), popup.indexOf("function applyMachinePins"));
  assert.match(open, /await onDestGoClick\(\)/);
  assert.match(open, /needsAgencySelect && !locationIsCompleteFor\(link\)/);
  assert.match(popup, /chrome\.storage\.onChanged\.addListener\([\s\S]{0,120}MACHINE_PINS_KEY/);
});

test("ô Thủ tục và Chuyển thủ tục khác đưa dịch vụ ghim lên đầu", () => {
  assert.match(popup, /for \(const item of pinnedFirst\(keKhaiLinks\(\)\)\)/);
  assert.match(popup, /const matched = pinnedFirst\(keKhaiLinks\(\)\)\.filter/);
});

test("trang Cài đặt có bảng cấu hình ghim, mặc định tắt", () => {
  assert.match(settingsHtml, /id="ghim"/);
  assert.match(settingsHtml, /<input id="pinsOnSetting" type="checkbox">/);
  for (const id of ["pinNameInput", "pinFieldSelect", "pinList", "pinSearch", "pinFilters", "pinResults"]) {
    assert.match(settingsHtml, new RegExp(`id="${id}"`));
  }
});
