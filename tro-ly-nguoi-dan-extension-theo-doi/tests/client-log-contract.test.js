// Nhật ký phía sidebar (BE chat/turn_log.py, POST /conversations/{id}/client-log): những gì BE không thấy qua /chat
// phải vào nhật ký phiên, và hàng đợi phải xả TRƯỚC khi xoá phiên (BE chuyển phiên đi gửi kho ngay sau đó).
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const strip = (src) => src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const sidebar = strip(fs.readFileSync(path.join(root, "sidebar.js"), "utf8"));
const client = strip(fs.readFileSync(path.join(root, "api/client.js"), "utf8"));

test("api client gửi lô sự kiện về client-log của đúng phiên", () => {
  assert.match(client, /async sendClientLog\(convId, events\)/);
  assert.match(client, /\/api\/v1\/assistant\/conversations\/\$\{encodeURIComponent\(convId\)\}\/client-log/);
});

test("sidebar gom theo phiên, lô tối đa 100, gửi lỗi thì bỏ", () => {
  assert.match(sidebar, /const CLIENT_LOG_BATCH = 100;/);
  assert.match(sidebar, /clientLogQueue\.push\(\{ conv, event: \{ t: Date\.now\(\), type,/);
  assert.match(sidebar, /try \{ await api\.sendClientLog\(conv, events\.slice\(i, i \+ CLIENT_LOG_BATCH\)\); \} catch \(_\)/);
});

test("ghi cảnh báo thanh trạng thái, lỗi gọi trợ lý, lỗi giọng nói, tải lại sidebar, lỗi JS", () => {
  assert.match(sidebar, /if \(isErr\) clientLog\("status_error"/);
  assert.match(sidebar, /clientLog\("ask_error",/);
  assert.match(sidebar, /clientLog\("voice_error",/);
  assert.match(sidebar, /clientLog\("sidebar_restore",/);
  assert.match(sidebar, /window\.addEventListener\("error", \(e\) => \{\s*clientLog\("js_error"/);
  assert.match(sidebar, /window\.addEventListener\("unhandledrejection"/);
});

test("kết thúc phiên: xả nhật ký rồi mới xoá phiên", () => {
  assert.match(sidebar, /clientLog\("session_end", \{ reason: String\(reason \|\| "manual"\) \}\);\s*await flushClientLog\(\);\s*if \(reason === "account_switch"\) api\.conversationId = null;\s*else await api\.deleteConversation\(reason \|\| "manual"\);/);
});
