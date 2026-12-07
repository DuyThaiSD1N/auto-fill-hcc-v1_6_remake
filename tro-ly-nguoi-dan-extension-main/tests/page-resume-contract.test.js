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
  assert.match(content, /wizardStep,\s*procedureTitle: procedureTitle \|\| igateTitle \|\| lcTitle,\s*wizardButtonStep,/);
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
  assert.match(body, /if \(sig\) void ask\("__event:page_resume_probe", "system"\)/);
  assert.match(sidebar, /function schedulePageWatcher\(\) \{\s*scheduleResumeProbe\(\);/);
  assert.match(sidebar, /showProcedurePicker\(\);\s*setProgress\(conv\.progress\);\s*scheduleResumeProbe\(\);/);
});

test("cổng iGate (Bộ Y tế): tên thủ tục ở h2.title trang kê khai, trang danh sách báo BE cả trang chọn trường hợp", () => {
  // Chỉ đọc h2 trên host iGate có thanh bước mat-stepper, không đè tên thanh bước tư pháp.
  assert.match(content, /const igateTitle = maeHost && wizardStep && !procedureTitle\s*\?\s*String\(document\.querySelector\("app-apply h2\.title"\)/);
  assert.match(sidebar, /supportsPageResumeIgate: true/);
  const body = sidebar.slice(sidebar.indexOf("function scheduleResumeProbe"), sidebar.indexOf("function schedulePageWatcher"));
  assert.match(body, /\/\\\/padsvc\\\/apply-online\\\/\/\.test\(url\)/);
  assert.match(body, /\/\\\/nps\\\/apply\\\?\(\?:\.\*&\)\?MaTTHC=\/\.test\(url\)/);
  assert.match(body, /const sig = wizard \|\| onePage \|\| igate \|\| ownPortal \|\| lienThong \|\| bca \|\| cuTru \|\| bacNinh \|\| hkd;/);
});

test("cổng Lai Châu đọc mã TTHC ở tiêu đề h4 bước 2–3; trang danh sách báo BE cả trang nộp Bộ VHTTDL và Lai Châu", () => {
  assert.match(content, /const lcTitle = \["dichvucong\.laichau\.gov\.vn", "dichvucong\.bocongan\.gov\.vn"\]\.includes\(location\.hostname\)\s*&& !procedureTitle/);
  assert.match(content, /procedureTitle: procedureTitle \|\| igateTitle \|\| lcTitle,/);
  assert.match(sidebar, /c\?\.formKind === "liz" && \/\^https:\\\/\\\/dichvucong\\\.bvhttdl\\\.gov\\\.vn\\\/nop-ho-so/);
  assert.match(sidebar, /Number\(c\?\.lcStep\) >= 2 \? `\$\{c\.procedureTitle\}\|lc\$\{c\.lcStep\}`/);
  assert.match(sidebar, /const sig = wizard \|\| onePage \|\| igate \|\| ownPortal \|\| lienThong \|\| bca \|\| cuTru \|\| bacNinh \|\| hkd;/);
});

test("cổng liên thông: page_context mọi lượt gửi bước thanh bước, trang danh sách báo BE khi mở hồ sơ #/ke-khai/<mã>", () => {
  assert.match(sidebar, /lienThongStep: Number\(ctx\?\.lienThongStep\) \|\| 0,/);
  assert.match(sidebar, /lienthong\\\.dichvucong\\\.gov\\\.vn\\\/#\\\/ke-khai/);
});

test("cổng DVC Bộ Công an: trang danh sách báo BE khi mở trang chọn trường hợp hoặc trang nhập thông tin", () => {
  assert.match(sidebar, /chon-truong-hop-ho-so\\\?\(\?:\.\*&\)\?ma-thu-tuc-public=/);
  assert.match(sidebar, /c\?\.bcaKeKhaiForm && c\?\.procedureTitle \? `\$\{c\.procedureTitle\}\|bca`/);
});

test("cổng cư trú / căn cước Bộ Công an: trang danh sách báo BE khi mở trang hồ sơ một trang đã dựng khối cơ quan", () => {
  assert.match(sidebar, /const cuTru = c\?\.bcaAgencyBlock && \/\^https:\\\/\\\/dichvucong\\\.dancuquocgia\\\.gov\\\.vn/);
});

test("cổng Bắc Ninh: trang danh sách báo BE khi mở trang nộp (maThuTucHanhChinh trên URL + tab đang mở)", () => {
  assert.match(sidebar, /const bacNinh = Number\(c\?\.bnTab\) > 0 && \/\[\?&\]_org_bn_hoso_noptructuyen_maThuTucHanhChinh=\//);
  assert.match(sidebar, /bnTab: Number\(ctx\?\.bnTab\) \|\| 0,/);
});

test("hộ kinh doanh HkdOnline: page_context mọi lượt gửi loại hồ sơ, trang danh sách báo BE khi đang trong hồ sơ", () => {
  assert.match(sidebar, /businessProcedureHint: String\(ctx\?\.businessProcedureHint \|\| ""\),/);
  assert.match(sidebar, /const hkd = c\?\.businessHost && \["main", "main-root"\]\.includes\(c\?\.businessStage\) && c\?\.businessProcedureHint/);
});
