// Thẻ ví chỉ đưa lên giấy đã ký số; giấy chưa ký số BE gửi trong card.hidden, thẻ vẽ ở cuối mỗi mục (chỉ xem tên).
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");

const src = fs.readFileSync(path.join(__dirname, "..", "sidebar.js"), "utf8")
  .replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");

test("sidebar khai cờ supportsWalletHiddenList", () => {
  assert.match(src, /supportsWalletHiddenList:\s*true/);
});

test("thẻ ví vẽ giấy chưa ký số của đúng mục đang mở", () => {
  const body = src.slice(src.indexOf("function renderWalletDocs"), src.indexOf("async function runSaveOwnerProfile"));
  assert.match(body, /Array\.isArray\(card\.hidden\)/);
  assert.match(body, /hiddenIn\(activeTab\)/);
  assert.match(body, /wrap\.append\([^)]*hiddenBox/);
});
