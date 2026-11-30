// Contract luồng "Đăng ký thay đổi nội dung hộ kinh doanh" (HkdOnline, workflow change):
// adapter nhận workflow/businessFlow từ BE (không hardcode create/8 trang), engine change
// có stage home + stopAtStage (dừng ở màn tra cứu nhận giấy tờ) + delay trước khi điền.
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const assert = require("node:assert/strict");

const root = path.resolve(__dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");
const adapter = read("content/business-registration-adapter.js");
const engine = read("content/procedures/business-registration.js");
const sidebar = read("sidebar.js");
const content = read("content.js");

test("adapter: workflow/businessFlow từ action BE, order động, không hardcode create", () => {
  assert.ok(adapter.includes("function workflowOf(msg)"));
  assert.ok(adapter.includes("stopAtStage: String(msg?.stop_at"));
  assert.ok(/businessFlow\.pageOrder\.length\s*\?\s*\[\.\.\.businessFlow\.pageOrder\]/.test(adapter),
    "order phải lấy từ businessFlow.pageOrder khi có (trang động của luồng change)");
  assert.ok(adapter.includes("businessSearch: businessFlow?.search || null"),
    "thiếu businessSearch thì stepChangeBootstrap không tra cứu được hộ KD");
  // Regex phase phải nhận 2 màn wizard riêng của luồng change.
  assert.ok(adapter.includes("search-business|select-change"));
  // Không còn `workflow: "create"` hardcode trong startPrepare/startFullRun.
  assert.ok(!/workflow:\s*"create",/.test(adapter));
});

test("engine change: nhận stage home, stopAtStage, delay ~5s khi vào Khối dữ liệu", () => {
  // Handfree đáp xuống TRANG CHỦ HkdOnline → luồng change phải tự bấm menu như create.
  assert.match(engine, /function detectBusinessChangeStage\(\) \{[\s\S]{0,900}stage: "home"/);
  assert.ok(engine.includes("st.stopAtStage && detected.stage === st.stopAtStage"));
  // Câu bắt đầu + nghỉ ~5 giây trước khi điền các khối (yêu cầu nghiệp vụ 09/09).
  assert.match(engine, /Tôi bắt đầu điền các khối cần sửa[\s\S]{0,200}await sleep\(5000\)/);
  // Owner-probe + chốt lại địa chỉ thuế đã được đồng bộ từ auto-fill.
  assert.ok(engine.includes("function handleOwnerProbe"));
  assert.ok(engine.includes("function taxWantsSameAsHeadOffice"));
  assert.ok(engine.includes("const OWNER_CHANGE_TYPE_FIELDS"));
  // Guard handfree phải SỐNG SÓT qua đồng bộ engine.
  assert.match(engine, /async function stepFillAll\(\) \{[\s\S]{0,300}isBusinessRunCancelled/);
  assert.match(engine, /async function advanceFillAll\([\s\S]{0,120}isBusinessRunCancelled/);
  assert.ok(engine.includes("stepCreateBootstrap(st)"), "dispatch bootstrap thành lập mới phải còn");
  assert.ok(engine.includes("detectBusinessAnyStage"));
});

test("page_status dùng stage GỘP (create + change) để BE thấy search-business/select-change", () => {
  assert.ok(content.includes("detectBusinessAnyStage"));
  assert.ok(adapter.includes("detectBusinessAnyStage"));
});

test("sidebar chuyển tiếp ĐỦ tham số change ở CẢ prepare lẫn start (bug 09/09: sót start → đơ)", () => {
  assert.ok(sidebar.includes('stop_at: a.stop_at || ""'));
  assert.ok(sidebar.includes("Đang mở luồng Đăng ký thay đổi hộ kinh doanh"));
  // start_business_registration PHẢI mang workflow + businessFlow xuống adapter —
  // thiếu là adapter default create, bootstrap sai màn rồi đứng im.
  const start = sidebar.indexOf('action: "startBusinessRegistration"');
  assert.ok(start > 0);
  const block = sidebar.slice(start, start + 700);
  assert.ok(block.includes('workflow: a.workflow || ""'));
  assert.ok(block.includes("businessFlow: a.businessFlow || null"));
  // prepare cũng mang workflow (khối riêng phía trên).
  const prepare = sidebar.indexOf('action: "prepareBusinessRegistration"');
  assert.ok(sidebar.slice(prepare, prepare + 300).includes('workflow: a.workflow || ""'));
});

test("đính kèm bổ sung: sidebar khai cờ + chuyển lệnh attach_business_documents, adapter chỉ chạy máy đính kèm", () => {
  assert.ok(sidebar.includes("supportsBusinessAttachMore: true"));
  const at = sidebar.indexOf('a.type === "attach_business_documents"');
  assert.ok(at > 0);
  const block = sidebar.slice(at, at + 1400);
  assert.ok(block.includes('action: "attachBusinessDocuments"'));
  assert.ok(block.includes("preparePdfPayload(rawFiles, a.attachments)"));
  assert.ok(block.includes("__action:business_report:"), "lỗi phải báo BE để hiện nút Thử lại");
  assert.ok(sidebar.includes('"startBusinessRegistration", "attachBusinessDocuments"'), "tắt mic khi bot đang đính");
  // Adapter: không dựng máy điền (setFillAllState), chỉ khởi động máy đính kèm ở chế độ supplement.
  const fn = adapter.slice(adapter.indexOf("async function startAttachOnly"), adapter.indexOf("async function clearBusinessRun"));
  assert.ok(fn.includes("H.startAttachAllBusiness(files, attachments, { supplement: true })"));
  assert.ok(fn.includes("H.stepAttachAll()"));
  assert.ok(!fn.includes("setFillAllState"), "không điền lại khối nào");
  assert.ok(fn.includes('["main", "main-root"].includes(detected.stage)'), "chỉ chạy khi đang ở trong hồ sơ");
  // Chấm dứt / tạm ngừng / cấp lại: trang trong hồ sơ có icon ⚙ đính kèm cũng nhận.
  assert.ok(fn.includes('document.getElementById("ctl00_C_BLCtl_ImgAttachmentSettings")'));
  assert.ok(fn.includes("if (!inDossier)"));
  assert.ok(adapter.includes('msg?.action === "attachBusinessDocuments"'));
});

test("đính kèm bổ sung: máy đính kèm tải tệp mới dù trang đã có dòng cũ, chỉ gán loại cho dòng mới", () => {
  assert.ok(engine.includes("if (opts && opts.supplement) st.supplement = true;"));
  assert.ok(engine.includes("if (existing.length && (!st.supplement || st.uploaded)) return void handleClassifyPhase(st, existing);"));
  assert.ok(engine.includes("if (st.supplement) st.baseRows = existing.length;"));
  assert.ok(engine.includes("if (st.supplement) rows = rows.slice(Math.min(rows.length, st.baseRows || 0));"));
  assert.ok(engine.includes("if (st.supplement && !sameCount && !byName) return;"));
});
