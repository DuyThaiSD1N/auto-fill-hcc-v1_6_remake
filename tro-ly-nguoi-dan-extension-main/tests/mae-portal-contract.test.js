// Contract luồng cổng Bộ NN&MT (dichvucongnnmt.mae.gov.vn) — thủ tục Cấp/cấp lại GP khai
// thác thủy sản: engine portal-mae + tín hiệu maeAgencyBlock + attach attp-row + attach_step.
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const assert = require("node:assert/strict");

const root = path.resolve(__dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");
const manifest = JSON.parse(read("manifest.json"));
const sidebar = read("sidebar.js");
const content = read("content.js");
const portalMae = read("content/portal-mae.js");
const attachCore = read("content/attach-core.js");

test("manifest khai đủ cổng MAE: host_permissions + content script portal-mae", () => {
  assert.ok(manifest.host_permissions.includes("https://dichvucongnnmt.mae.gov.vn/*"),
    "thiếu host_permissions cho dichvucongnnmt.mae.gov.vn (dọn cookie/phiên cần quyền này)");
  const cs = manifest.content_scripts[0];
  assert.ok(cs.matches.includes("https://dichvucongnnmt.mae.gov.vn/*"));
  const jsList = cs.js;
  assert.ok(jsList.includes("content/portal-mae.js"), "portal-mae.js chưa được inject");
  assert.ok(jsList.indexOf("content/portal-mae.js") > jsList.indexOf("content/fill-core.js"),
    "portal-mae phải nạp SAU fill-core");
});

test("content.js phát tín hiệu maeAgencyBlock và null formKind trên trang chọn cơ quan MAE", () => {
  assert.ok(content.includes('form#ngSelectAgencyForm1'), "nhận trang MAE theo id form ổn định");
  assert.ok(content.includes("maeAgencyBlock,"), "getPageContext phải trả maeAgencyBlock");
  assert.ok(/formKind:\s*\(loginPage \|\| infoModal \|\| maeAgencyBlock/.test(content),
    "maeAgencyBlock phải null formKind (3 radio của form MAE gây dương tính giả standard)");
  assert.ok(content.includes('[["thong tin ho so"], ["thanh phan ho so"],'), "wizard MAE 4 nhãn riêng");
  assert.ok(content.includes(
    '["thong tin phi", "hinh thuc nhan ket qua", "thong tin bo sung", "dang ky nhan ket qua"], ["nop ho so"]]'),
  "bước 3: MAE ghi Thông tin phí, cổng Bộ Y tế ghi Hình thức nhận kết quả, Quảng Trị ghi Đăng ký nhận kết quả…");
});

test("sidebar chuyển maeAgencyBlock lên BE: pageSignal + payload page_status + watcher sig", () => {
  assert.ok(/pageSignal = \(c\) =>[\s\S]{0,400}c\.maeAgencyBlock/.test(sidebar),
    "pageSignal thiếu maeAgencyBlock — watcher sẽ không đánh thức BE trên trang MAE");
  assert.ok(sidebar.includes("maeAgencyBlock: !!c.maeAgencyBlock"),
    "page_status payload thiếu maeAgencyBlock");
  assert.ok(/const sig = `[^`]*maeAgencyBlock[^`]*`/.test(sidebar),
    "chữ ký watcher thiếu maeAgencyBlock — đổi trang MAE sẽ không được báo lại");
});

test("sidebar thi hành fill_mae_agency và báo lỗi qua __event:mae_agency_failed", () => {
  assert.ok(sidebar.includes('a.type === "fill_mae_agency"'));
  assert.ok(sidebar.includes('action: "fillMaeAgency"'));
  assert.ok(sidebar.includes("__event:mae_agency_failed:"));
});

test("portal-mae dùng selector ổn định (formcontrolname), không dựa id mat-* động", () => {
  for (const marker of [
    'form#ngSelectAgencyForm1',
    'mat-select[formcontrolname="${control}"]',
    '"agency1"', '"agency"', '"procedureProcess"',
    'mat-radio-group[formcontrolname="selectedLevel"]',
    "dong y va tiep tuc",
  ]) {
    assert.ok(portalMae.includes(marker), `portal-mae thiếu marker: ${marker}`);
  }
  assert.ok(!/#mat-select-\d|#mat-radio-\d/.test(portalMae), "cấm selector id mat-* động");
  // Radio khớp theo input value chứ không phải nhãn/id: "1" = Sở/Ban ngành, "0" = Phường/Xã
  // (thủ tục giải quyết ở cấp xã). Xem tests/mae-agency-ward.test.js.
  assert.ok(portalMae.includes("r.value === wantValue"), "radio khớp theo input value");
  assert.ok(portalMae.includes('clickLevelRadio("1")'), "nhánh Sở/Ban ngành giữ value=1");
});

test("attach-core có engine attp-row: khớp dòng theo componentName, chống trùng, set file cuối dòng", () => {
  assert.ok(attachCore.includes("async function attachFilesByAttpRow"));
  assert.ok(/item\.target === "attp-row"/.test(attachCore), "dispatcher phải nhận target attp-row");
  assert.ok(attachCore.includes("attpRowHasDoc"), "thiếu chống đính trùng theo fingerprint tên tài liệu");
  // Header bảng MAE ("Tên giấy tờ" + "Đính kèm giấy tờ") — GIỮ NGUYÊN 2 biến thể cũ.
  assert.ok(attachCore.includes('"ten thanh phan ho so", "dinh kem tep tin"'));
  assert.ok(attachCore.includes('"ten giay to", "so ban", "tep tin"'));
  assert.ok(attachCore.includes('"ten giay to", "dinh kem giay to"'));
});

test("runAttachPlan gate theo attach_step BE gửi (MAE bước 2, tư pháp mặc định 3)", () => {
  assert.ok(sidebar.includes("Number(a.attach_step) || 3"),
    "gate wizard phải đọc attach_step từ action attach_plan, thiếu thì mặc định 3");
  assert.ok(sidebar.includes("pre.wizardStep !== attachStep"),
    "so sánh bước hiện tại với attachStep, không hardcode 3");
});

test("trường hợp giải quyết: token tránh nhiều cụm nối \"|\" (quy trình thường cổng Tuyên Quang tránh cả iLis lẫn VBDLIS)", () => {
  assert.ok(portalMae.includes('const avoids = String(variantAvoid || "").split("|").map((t) => t.trim()).filter(Boolean);'));
  assert.ok(portalMae.includes("if (avoids.some((t) => text.includes(t))) return false;"));
  assert.ok(portalMae.includes("return avoids.length > 0;"));
  assert.ok(!/text\.includes\(variantAvoid\)/.test(portalMae), "không so cả chuỗi token tránh như một cụm");
});

test("noProcess: trang chọn cơ quan không có ô Trường hợp giải quyết thì không chờ ô đó", () => {
  assert.ok(sidebar.includes("noProcess: a.noProcess === true"), "sidebar phải chuyển cờ noProcess của BE xuống content");
  assert.ok(portalMae.includes("noProcess: msg.noProcess === true"), "handler fillMaeAgency phải nhận noProcess");
  assert.ok(/const own = noProcess \? \{\} : await provinceFormProcess\(/.test(portalMae)
    && /noProcess \|\| own\.checked \? \{ ok: true, skipped: true \} : await pickProcedureProcess\(/.test(portalMae),
    "noProcess phải bỏ qua pickProcedureProcess (chờ tới 9s)");
});

test("trang chọn nơi và loại (Bộ NN&MT): đọc ô Trường hợp sau khi chọn Sở/xã, nhiều trường hợp thì dừng trước Đồng ý", () => {
  const fn = portalMae.slice(portalMae.indexOf("async function provinceFormProcess"));
  assert.ok(/pickExactOption\("procedureProcess", processExact/.test(fn), "BE gửi nhãn đã chốt → chọn đúng nhãn");
  assert.ok(/readMatSelectOptions\("procedureProcess"\)/.test(fn) && /needProcess: true, options: \{ process \}/.test(fn),
    "từ 2 trường hợp khác tên → trả needProcess kèm danh sách, không bấm Đồng ý");
  const ward = portalMae.slice(portalMae.indexOf('if (agencyLevel === "ward")'), portalMae.indexOf("const agreeWard"));
  assert.ok(/provinceFormProcess\(processExact, askProcess, MAE_PROCESS_WAIT_MS\)/.test(ward)
    && /if \(wardProcess\.stop\) return wardProcess\.stop;/.test(ward), "nhánh cấp xã cũng đọc ô trường hợp trước Đồng ý");
  assert.ok(/if \(own\.stop\) return own\.stop;/.test(portalMae), "nhánh Sở dừng trước Đồng ý khi cần hỏi");
});

test("ô Chi nhánh tiếp nhận hồ sơ (receivingBranch, cổng Bộ Y tế): đọc lựa chọn gửi BE và chọn đúng nhãn BE gửi lại", () => {
  assert.match(portalMae, /\["agency", "agency"\], \["branch", "receivingBranch"\], \["process", "procedureProcess"\]/);
  // Chọn chi nhánh SAU đơn vị thực hiện, TRƯỚC trường hợp rồi mới bấm Đồng ý.
  const dialog = portalMae.slice(portalMae.indexOf('form.id === "ngSelectAgencyForm"'), portalMae.indexOf("findAgreeButton, 4000"));
  const branchAt = dialog.indexOf('pickExactOption("receivingBranch", branchExact');
  assert.ok(branchAt > dialog.indexOf('pickExactOption("agency"') && branchAt < dialog.indexOf('pickExactOption("procedureProcess"'));
  assert.match(portalMae, /branchExact: msg\.branchExact \|\| ""/);
  assert.match(sidebar, /branchExact: a\.branchExact \|\| ""/);
  assert.match(sidebar, /branch: res\.branch \|\| null/);
});

test("ô Trường hợp hiện SAU khi chọn đơn vị: engine dừng trước Đồng ý, sidebar gửi lại lựa chọn (mae_dialog_reread)", () => {
  const dialog = portalMae.slice(portalMae.indexOf('form.id === "ngSelectAgencyForm"'), portalMae.indexOf("findAgreeButton, 4000"));
  // Đọc lại SAU khi chọn đơn vị + chi nhánh, TRƯỚC khi chọn trường hợp / bấm Đồng ý.
  const at = dialog.indexOf("if (askProcess && !fold(processExact))");
  assert.ok(at > dialog.indexOf('pickExactOption("receivingBranch"') && at < dialog.indexOf('pickExactOption("procedureProcess"'));
  assert.match(dialog, /\(fresh\?\.process\?\.options \|\| \[\]\)\.length > 1\) return \{ ok: true, dialog: true, needProcess: true, options: fresh \}/);
  assert.match(portalMae, /askProcess: msg\.askProcess === true/);
  assert.match(sidebar, /askProcess: a\.askProcess === true/);
  assert.match(sidebar, /supportsMaeProcessReread: true/);
  // Không await ask trong runActions (khoá sidebar).
  assert.match(sidebar, /setTimeout\(\(\) => ask\(`__event:mae_dialog_reread:\$\{JSON\.stringify\(fresh\)\}`, "system"\), 0\)/);
});

test('ô "Cấp thực hiện" (agencyLevel, cổng iGate tỉnh): đọc gửi BE, chọn cấp TRƯỚC đơn vị, đơn vị còn trống thì gửi lại', () => {
  assert.match(portalMae, /\["level", "agencyLevel"\], \["agency", "agency"\]/);
  const dialog = portalMae.slice(portalMae.indexOf('form.id === "ngSelectAgencyForm"'), portalMae.indexOf("findAgreeButton, 4000"));
  const levelAt = dialog.indexOf('pickExactOption("agencyLevel", levelExact');
  assert.ok(levelAt >= 0 && levelAt < dialog.indexOf('pickExactOption("agency", agencyExact'));
  assert.match(dialog, /fold\(levelExact\) && !fold\(agencyExact\) && fresh\?\.agency && !fold\(fresh\.agency\.current\)/);
  assert.match(portalMae, /levelExact: msg\.levelExact \|\| ""/);
  assert.match(sidebar, /levelExact: a\.levelExact \|\| ""/);
  assert.match(sidebar, /level: res\.level \|\| null/);
});
