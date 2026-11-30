// Màn chọn thủ tục: lượt chào (BE gắn greeting vào thẻ service_list) chỉ in câu chào ngắn ở bong bóng cạnh robot
// như Figma, không thêm bong bóng chat riêng; câu đầy đủ vẫn đọc qua tts_text. Lượt khác kèm thẻ vẫn có bong bóng.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const strip = (s) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const sidebar = strip(fs.readFileSync(path.join(__dirname, "..", "sidebar.js"), "utf8"));
const render = sidebar.slice(sidebar.indexOf("function renderReply(d, opts)"));
const svc = sidebar.match(/function renderServiceList\(card\) \{[\s\S]*?\n  \}/)[0];

test("lượt chào (service_list.greeting) không vẽ bong bóng chat, vẫn đọc tts", () => {
  assert.match(render, /const greetCard = \(d\.cards \|\| \[\]\)\.some\(\(c\) => c\.kind === "service_list" && c\.greeting/);
  assert.match(render, /const \$botBubble = \(d\.display_md && !duplicateLogoutChoice && !greetCard\) \? addBotMd\(/);
  assert.doesNotMatch(render.slice(render.indexOf("const willSpeak")), /greetCard/, "tts không phụ thuộc cờ chào");
});

test("bong bóng robot: câu Figma ở tiếng Việt; tiếng Mông chỉ Xin chào + câu Mông BE gửi", () => {
  assert.match(svc, /<b>Xin chào công dân!<\/b>\s*<span>Hôm nay tôi có thể giúp gì cho bạn\?<\/span>/);
  assert.match(svc, /card\.greetingHmong \? [\s\S]*escapeHtml\(card\.greetingHmong\)[\s\S]*: ""/);
});
