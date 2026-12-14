const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const assert = require("node:assert/strict");

const root = path.resolve(__dirname, "..");
const html = fs.readFileSync(path.join(root, "sidebar.html"), "utf8");
const sidebar = fs.readFileSync(path.join(root, "sidebar.js"), "utf8");
const css = fs.readFileSync(path.join(root, "sidebar.css"), "utf8");
const content = fs.readFileSync(path.join(root, "content.js"), "utf8");

test("màn bắt đầu đứng trước conversation", () => {
  assert.match(html, /id="start-screen"/);
  assert.match(html, /id="start-btn"[^>]*>Bắt đầu làm thủ tục</);
  assert.match(sidebar, /\$startBtn\?\.addEventListener\("click"/);
  assert.match(sidebar, /await ask\("", "system"\);[\s\S]*showProcedurePicker\(\)/);
  // Màn chọn thủ tục giữa khung chat cuộn XUỐNG đáy; trang chủ giữ đầu khung để không che lời chào của robot.
  assert.match(sidebar, /function showProcedurePicker\(\)[\s\S]*?\$messages\.scrollTop = document\.body\.classList\.contains\("home-mode"\) \? 0 : \$messages\.scrollHeight;/);
  assert.match(sidebar, /conv\.state === "greet"[\s\S]*showProcedurePicker\(\)/);
  assert.match(sidebar, /async function bootChat\(\)[\s\S]*?showStartScreen\(\);[\s\S]*?finally \{[\s\S]*?chatBootFinished = true/);
});

test("đăng nhập tài khoản KHÁC trong cùng khung thì bỏ phiên + danh sách thủ tục của tài khoản trước", () => {
  // bootChat chỉ chạy một lần: đăng nhập lại cùng tài khoản (token hết hạn) giữ phiên dở. Đổi tài khoản mà
  // không dọn thì sheet "Tất cả thủ tục" vẫn lọc provinceOnly theo tỉnh tài khoản cũ (KH tìm ra bản Tuyên Quang).
  assert.match(sidebar, /async function bootChat\(\) \{\s*if \(chatBootStarted\) return;\s*chatBootStarted = true;\s*chatAccountId = currentAccountId\(\);/);
  const loginAt = sidebar.indexOf("await window.tlndAuth.login(u, p)");
  const block = sidebar.slice(loginAt, sidebar.indexOf("} catch (err) {", loginAt));
  assert.match(block, /const accountSwitched = chatBootStarted && !!chatAccountId && currentAccountId\(\) !== chatAccountId;/);
  assert.match(block, /if \(accountSwitched\) \{[\s\S]*?closeServiceSheet\(\);[\s\S]*?await returnToStart\("account_switch"\);\s*\}\s*bootChat\(\);/);
  // Token mới không có quyền với phiên cũ (BE 403) → chỉ bỏ con trỏ, không gọi DELETE.
  assert.match(sidebar, /if \(reason === "account_switch"\) api\.conversationId = null;\s*else await api\.deleteConversation\(reason \|\| "manual"\);/);
});

test("ba bước mở đầu là nhãn hướng dẫn, không mang hình thức nút", () => {
  assert.match(html, /<b aria-hidden="true">01<\/b>/);
  assert.match(css, /\.start-steps li \{[\s\S]*background: transparent; border: 0; border-radius: 0;[\s\S]*box-shadow: none;/);
  assert.match(css, /\.start-steps li \+ li \{ border-top:/);
});

test("cổng báo nộp thành công hỏi giữ phiên và mặc định logout sau 2 phút", () => {
  assert.match(content, /const SUBMIT_SUCCESS_PHRASES = \["nop ho so thanh cong", "gui ho so thanh cong"\];/);
  assert.match(content, /SUBMIT_SUCCESS_PHRASES\.some\(\(p\) => body\.includes\(p\)\) && successPhraseShown\(document\.body\)/);
  assert.doesNotMatch(content, /body\.includes\("thanh cong"\) && body\.includes\("ma ho so"\)/);
  assert.match(sidebar, /!submittedReported && \(\s*\(lastState === "done" && \(ctx\.submitted \|\| ctx\.submittedToast\)\)/);
  assert.match(sidebar, /submittedReported = true;\s*clearInterval\(watcherTimer\); watcherTimer = null;\s*(if \(ctx\.submittedToast\)[^\n]*\n\s*)?ask\(`__event:submitted:/);
  assert.match(sidebar, /a\.type === "await_logout_choice"/);
  assert.match(sidebar, /Number\(a\.delay_ms\) \|\| 120000/);
  assert.match(sidebar, /a\.type === "logout_citizen"[\s\S]*returnToStart\("completed"\)/);
  assert.match(sidebar, /a\.type === "continue_dossiers"[\s\S]*returnToStart\("continue"\)/);
  assert.match(sidebar, /async function resetConversation\(\) \{[\s\S]*?if \(completionLogoutState\) \{ await returnToStart\("continue"\); return; \}[\s\S]*?await returnToStart\("manual"\)/);
  assert.doesNotMatch(sidebar, /a\.type === "return_to_start"/);
  assert.doesNotMatch(sidebar, /function renderPhoneForm/);
  assert.match(sidebar, /chips\.filter\(\(c\) => c\.send !== "__action:finish_procedure"\)/);
});

test("timeout mặc định 40 phút, BE đổi được qua voice/config, nhận hoạt động từ cả sidebar lẫn trang cổng", () => {
  // Công dân lớn tuổi soạn/chụp giấy tờ tại quầy hay lâu, phiên tự kết thúc giữa chừng là mất hồ sơ đang làm dở.
  // Ghim số ở đây CÓ chủ đích — đổi mốc mặc định ảnh hưởng trực tiếp tới công dân đang ngồi trước máy. Mốc thật do
  // BE gửi (idleTimeoutMinutes) để đổi không phải phát hành extension; giá trị lạ thì giữ mặc định.
  assert.match(sidebar, /let IDLE_TIMEOUT_MS = 40 \* 60 \* 1000/);
  assert.match(sidebar, /Number\(voiceCfg\.idleTimeoutMinutes\)/);
  assert.match(sidebar, /idlePhut >= 5 && idlePhut <= 240\) IDLE_TIMEOUT_MS = idlePhut \* 60 \* 1000/);
  assert.match(sidebar, /last_activity_at/);
  assert.match(content, /persistPageActivity/);
  assert.match(content, /\["pointerdown", "keydown", "input", "change", "scroll"\]/);
});
