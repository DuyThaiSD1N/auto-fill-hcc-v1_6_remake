// Đi tiếp từ hồ sơ công dân đã mở sẵn trên wizard tư pháp: content.js gửi tên thủ tục (đầu thanh bước) + bước theo nút
// đi tiếp đang hiện; sidebar đưa hai tín hiệu vào page_context của MỌI lượt và khai capability (BE chat/page_resume.py).
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const strip = (src) => src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const content = strip(fs.readFileSync(path.join(root, "content.js"), "utf8"));
const sidebar = strip(fs.readFileSync(path.join(root, "sidebar.js"), "utf8"));

test("getPageContext đọc tên thủ tục ở thanh bước và bước theo id nút đi tiếp", () => {
  assert.match(content, /querySelector\("div\.step h2"\)/);
  for (const [id, step] of [["kt_buoc-tiep-theo-cho-ban-than", 1], ["nop-thu-tuc-b-3-uy-quyen", 1],
    ["xem-truoc-to-khai", 2], ["nop-thu-tuc-b-3", 3], ["kt_gui-ho-so", 4]]) {
    assert.match(content, new RegExp(`\\["${id}", ${step}\\]`), id);
  }
  // So nguyên id (getElementById), không khớp tiền tố: id ủy quyền trùng tiền tố id bước 3.
  assert.match(content, /isPageVisible\(document\.getElementById\(id\)\)/);
  assert.match(content, /wizardStep,\s*procedureTitle,\s*wizardButtonStep,/);
});

test("sidebar gửi hai tín hiệu trong page_context và khai supportsPageResume", () => {
  assert.match(sidebar, /supportsPageResume: true/);
  assert.match(sidebar, /procedureTitle: String\(effectivePageResult\?\.procedureTitle/);
  assert.match(sidebar, /wizardButtonStep: Number\(effectivePageResult\?\.wizardButtonStep\)/);
});

test("màn danh sách thủ tục: tên thủ tục + bước trên trang đổi thì báo BE page_resume_probe, không await trong timer", () => {
  const body = sidebar.slice(sidebar.indexOf("function scheduleResumeProbe"), sidebar.indexOf("function schedulePageWatcher"));
  assert.match(body, /if \(lastState !== "greet"\)/);
  assert.match(body, /Number\(c\.wizardButtonStep\) === step \? `\$\{c\.procedureTitle\}\|\$\{step\}` : ""/);
  // Trang nộp một trang (tư pháp mới): BE nhận thủ tục theo formalityId trên URL.
  assert.match(body, /c\?\.formKind === "surveyjs" && \/\[\?&\]formalityId=\/\.test\(String\(c\?\.url \|\| ""\)\)/);
  assert.match(body, /const sig = wizard \|\| onePage;/);
  assert.match(body, /if \(sig\) void ask\("__event:page_resume_probe", "system"\)/);
  assert.match(sidebar, /function schedulePageWatcher\(\) \{\s*scheduleResumeProbe\(\);/);
  assert.match(sidebar, /showProcedurePicker\(\);\s*setProgress\(conv\.progress\);\s*scheduleResumeProbe\(\);/);
});
