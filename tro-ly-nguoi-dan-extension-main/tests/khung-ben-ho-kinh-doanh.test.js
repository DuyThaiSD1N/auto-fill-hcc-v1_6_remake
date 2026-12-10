// Chế độ khung bên (chrome.sidePanel): máy điền hộ kinh doanh chạy xong một lượt không được dựng thêm khung đẩy trang —
// hai bản sidebar cùng lái một hội thoại trên một tab.
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const assert = require("node:assert/strict");

const content = fs.readFileSync(path.join(__dirname, "..", "content.js"), "utf8")
  .replace(/\/\*[\s\S]*?\*\//g, "")
  .replace(/^\s*\/\/.*$/gm, "");

function body(name) {
  const start = content.indexOf(`async function ${name}(`);
  assert.ok(start >= 0, `thiếu hàm ${name}`);
  const end = content.indexOf("\n  }\n", start);
  return content.slice(start, end);
}

test("finishBusinessRunUI: khung bên thì dừng trước khi dựng khung đẩy trang", () => {
  const fn = body("finishBusinessRunUI");
  const guard = fn.search(/if \(laKhungBen\(\)\) \{[^}]*return;/);
  assert.ok(guard >= 0, "thiếu chốt laKhungBen()");
  assert.ok(guard < fn.indexOf("createPanel("), "chốt phải đứng trước createPanel");
  assert.ok(guard < fn.indexOf("applySidebarPushLayout("), "chốt phải đứng trước khi đẩy trang");
  // Thẻ tiến trình vẫn phải gỡ ở cả hai chế độ.
  assert.ok(fn.indexOf("BUSINESS_PROGRESS_ID)?.remove()") < guard);
});
