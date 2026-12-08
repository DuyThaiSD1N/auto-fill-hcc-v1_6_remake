// Bấm "Đã đưa đủ" (hoặc tự chốt) khi đợt tệp vừa chọn còn đang tải → BE khoá phiên giữa chừng, đợt đó bị 409 và
// bị bỏ sót khi điền / đính. Lệnh chốt phải chờ hết đợt đang tải rồi mới gửi.
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const assert = require("node:assert/strict");

const sidebar = fs.readFileSync(path.resolve(__dirname, "..", "sidebar.js"), "utf8")
  .replace(/\/\/[^\n]*/g, "");

test("submitDocsComplete chờ uploadsInFlight về 0 trước khi gửi lệnh chốt", () => {
  const start = sidebar.indexOf("async function submitDocsComplete");
  const block = sidebar.slice(start, start + 900);
  const wait = block.indexOf("while (uploadsInFlight > 0");
  const send = block.indexOf("return ask(");
  assert.ok(wait > 0, "phải chờ đợt tệp đang tải");
  assert.ok(send > wait, "chỉ gửi lệnh chốt sau khi chờ");
  assert.match(block, /Date\.now\(\) \+ UPLOAD_TIMEOUT_MS/, "chờ có hạn, không treo mãi");
});

test("mọi lối chốt giấy tờ đều đi qua submitDocsComplete", () => {
  assert.match(sidebar, /submitDocsComplete\(c\.send, "chip", c\.label\)/);
  assert.match(sidebar, /submitDocsComplete\("__action:docs_done", "system"\)/);
});
