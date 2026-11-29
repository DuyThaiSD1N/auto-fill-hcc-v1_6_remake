const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");

const root = path.resolve(__dirname, "..");
const html = fs.readFileSync(path.join(root, "sidebar.html"), "utf8");
const css = fs.readFileSync(path.join(root, "sidebar.css"), "utf8");
const sidebar = fs.readFileSync(path.join(root, "sidebar.js"), "utf8");

test("cài đặt mở trong panel và bánh răng đứng cạnh tài khoản", () => {
  const settingsButton = html.indexOf('id="settings-btn"');
  const accountButton = html.indexOf('id="acc-btn"');

  // Thứ tự theo thiết kế: tài khoản → cài đặt → đóng.
  assert.ok(accountButton > 0);
  assert.ok(settingsButton > accountButton);
  assert.match(html, /id="settings-screen"/);
  assert.match(html, /Tách tệp có nhiều giấy tờ/);
  assert.match(html, /Hai mặt CCCD của một\s+người vẫn để chung\./);
  assert.match(css, /body\.settings-mode[\s\S]*\.bot-b[\s\S]*display: none/);
  assert.match(sidebar, /function openSettingsScreen\(\)/);
  assert.match(sidebar, /function closeSettingsScreen\(/);
  assert.doesNotMatch(sidebar, /settings[^\n]{0,80}(window\.open|chrome\.tabs\.create)/i);
});

test("tùy chọn lưu theo máy và đi xuyên client context dưới dạng boolean riêng", () => {
  assert.match(sidebar, /ATTACH_SPLIT_DOCUMENTS_KEY = "tlnd_attach_split_documents"/);
  assert.match(sidebar, /let attachSplitDocuments = false/);
  assert.match(sidebar, /attachment_preferences:\s*\{ splitDocuments: attachSplitDocuments, attachMode \}/);
  assert.match(sidebar, /chrome\.storage\.local\.set\([\s\S]*ATTACH_SPLIT_DOCUMENTS_KEY/);
  assert.match(sidebar, /chrome\.storage\?\.onChanged\?\.addListener/);
  assert.match(sidebar, /await restoreAttachmentSettings\(\)/);
  assert.doesNotMatch(sidebar, /attachment_preferences:\s*\{\s*splitMode:/);
});

test("cách đính kèm chứng thực chọn sẵn ở Cài đặt: 2 option, mặc định merge, lưu theo máy", () => {
  // UI: card riêng + segmented 2 nút (radio) — không còn bắt buộc trả lời chip giữa luồng.
  assert.match(html, /Chứng thực: nộp thành/);
  assert.match(html, /id="attach-mode-merge"[\s\S]{0,200}1 hồ sơ chung/);
  assert.match(html, /id="attach-mode-split"[\s\S]{0,200}Mỗi tài liệu 1 hồ sơ/);
  assert.match(html, /id="attach-mode-group" role="radiogroup"/);
  assert.match(css, /\.settings-seg \{/);
  // State: mặc định "merge" (giữ hành vi cũ), chỉ nhận đúng "split" làm giá trị thứ hai.
  assert.match(sidebar, /ATTACH_MODE_KEY = "tlnd_attach_mode"/);
  assert.match(sidebar, /let attachMode = "merge"/);
  assert.match(sidebar, /attachMode = res\?\.\[ATTACH_MODE_KEY\] === "split" \? "split" : "merge"/);
  assert.match(sidebar, /function saveAttachMode\(value\)/);
  // Sync đa tab qua storage.onChanged cho cả hai key cài đặt.
  assert.match(sidebar, /changes\[ATTACH_MODE_KEY\]/);
});

test("mở cài đặt tạm dừng giọng nói nhưng không tắt chế độ rảnh tay", () => {
  const start = sidebar.indexOf("function openSettingsScreen");
  const end = sidebar.indexOf("function closeSettingsScreen", start);
  const openBlock = sidebar.slice(start, end);

  assert.match(openBlock, /settingsResumeHandsfree = handsfree/);
  assert.match(openBlock, /stopVoice\(\)/);
  assert.match(openBlock, /stopReplyTts\(\)/);
  assert.doesNotMatch(openBlock, /setHandsfree\(false\)/);
  assert.match(sidebar, /function startVoice\(\)[\s\S]*settings-mode/);
  assert.match(sidebar, /settingsResumeHandsfree && handsfree && voiceCfg\.asr[\s\S]*startVoice\(\)/);
});
