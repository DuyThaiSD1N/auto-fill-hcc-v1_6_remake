// Phiếu đánh giá Mẫu 01 (người dân) — tài khoản Ninh Bình, sau khi nộp hồ sơ (BE: app/citizen_survey).
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const assert = require("node:assert/strict");

const root = path.resolve(__dirname, "..");
const sidebar = fs.readFileSync(path.join(root, "sidebar.js"), "utf8");
const html = fs.readFileSync(path.join(root, "sidebar.html"), "utf8");
const css = fs.readFileSync(path.join(root, "sidebar.css"), "utf8");

test("extension khai capability supportsSurveyMau01 (bản cũ không khai → BE gửi phiếu nhanh 5 mức)", () => {
  assert.match(sidebar, /CLIENT_CAPABILITIES[\s\S]*supportsSurveyMau01:\s*true/);
});

test("renderCard nhận card kind 'survey_mau01'", () => {
  assert.match(sidebar, /card\.kind === "survey_mau01"\) return renderSurveyMau01Card\(card\)/);
  assert.match(sidebar, /function renderSurveyMau01Card\(card\)/);
});

test("gửi phiếu bằng action survey_mau01, bỏ qua dùng chung rate_skip", () => {
  assert.match(sidebar, /__action:survey_mau01:\$\{JSON\.stringify\(out\)\}/);
  assert.match(sidebar, /renderSurveyMau01Card[\s\S]*finish\("__action:rate_skip"/);
});

test("phiếu chưa chọn đủ các dòng hài lòng thì KHÔNG gửi, tô đỏ dòng thiếu", () => {
  const body = sidebar.slice(sidebar.indexOf("function renderSurveyMau01Card"));
  assert.match(body, /if \(missing\.length\) \{[\s\S]*sm01-miss[\s\S]*return;\s*\}/);
  assert.match(css, /\.sm01-miss\s*\{/);
});

test("câu chữ phiếu lấy từ card (server-driven), không chép cứng câu hỏi", () => {
  assert.doesNotMatch(sidebar, /Hướng dẫn của Trợ lý dễ hiểu/);
  assert.match(sidebar, /const items = card\.items \|\| \[\]/);
  assert.match(sidebar, /const levels = card\.levels \|\| \[\]/);
});

test("cài đặt: công tắc phiếu Mẫu 01 lưu theo tài khoản, chỉ hiện khi BE báo citizenSurveyMau01Available", () => {
  assert.match(html, /id="survey-mau01-row"[^>]*hidden/);
  assert.match(html, /id="survey-mau01-switch"[^>]*role="switch"/);
  assert.match(sidebar, /citizenSurveyMau01Available = settings\?\.citizenSurveyMau01Available === true/);
  assert.match(sidebar, /\$surveyMau01Row\.hidden = !citizenSurveyMau01Available/);
  assert.match(sidebar, /saveAccountSetting\(\{ citizenSurveyMau01: !citizenSurveyMau01 \}, "survey-mau01-status"\)/);
  assert.match(css, /\.settings-row\[hidden\] \{ display: none; \}/);
});

test("đăng xuất tài khoản thì quên cài đặt phiếu Mẫu 01", () => {
  assert.match(sidebar, /function forgetAccountSettings\(\) \{[\s\S]*citizenSurveyMau01 = false;[\s\S]*citizenSurveyMau01Available = false;/);
});

test("ô chữ một dòng (họ tên người đánh giá, card meta type 'text') vẽ input và gửi kèm câu trả lời", () => {
  const body = sidebar.slice(sidebar.indexOf("function renderSurveyMau01Card"));
  assert.match(body, /q\.type === "text"\)[\s\S]*<input type="text" class="rating-note sm01-text"/);
  assert.match(body, /q\.type === "area" \|\| q\.type === "text"\) \{\s*out\[q\.k\] =/);
  assert.match(css, /\.rating-note\.sm01-text\s*\{/);
});

test("ô chữ bắt buộc (q.required — họ tên từ 03/12/2026): có dấu *, trống thì vào danh sách thiếu, không gửi", () => {
  const body = sidebar.slice(sidebar.indexOf("function renderSurveyMau01Card"));
  assert.match(body, /const req = q\.required \? ` <b class="sm01-req">\*<\/b>` : ""/);
  assert.match(body, /if \(q\.required && !out\[q\.k\]\) missing\.push\(q\.k\)/);
  // Gõ tên thì bỏ tô đỏ ngay (text input không bắn "change" tới khi rời ô).
  assert.match(body, /addEventListener\("input"[\s\S]*sm01-text[\s\S]*sm01-miss[\s\S]*progress\(\)/);
});
