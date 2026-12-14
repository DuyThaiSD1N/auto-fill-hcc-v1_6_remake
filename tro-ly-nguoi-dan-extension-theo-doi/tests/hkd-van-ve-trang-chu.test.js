// Hộ kinh doanh (HkdOnline) trên trợ lý: cổng thỉnh thoảng đá phiên về Trang chủ (Default.aspx) giữa lúc máy đang điền /
// đính kèm → máy nhận ra, vào lại "Đăng ký Hộ kinh doanh" và làm lại cả lượt từ đầu theo bản chụp state đầu lượt.
// Lượt lưu MỘT khối của vòng hỏi đáp không tự mở hồ sơ mới. Dữ liệu giả.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const source = fs.readFileSync(path.join(root, "content", "procedures", "business-registration.js"), "utf8");
const adapter = fs.readFileSync(path.join(root, "content", "business-registration-adapter.js"), "utf8").replace(/\r\n/g, "\n");
const sidebar = fs.readFileSync(path.join(root, "sidebar.js"), "utf8").replace(/\r\n/g, "\n");

const FILLALL_KEY = "autofill_fillall_state";
const ATTACH_KEY = "autofill_attachall_state";
const SEED_KEY = "autofill_fillall_restart_seed";
const MENU_HREF = "javascript:__doPostBack('ctl00$LV3$mCon','bĐăng ký Hộ kinh doanh')";

// `ids`: control WebForms có trên trang (vd màn đầu wizard "Tìm kiếm Hộ kinh doanh…").
function load({ pathname = "/HkdOnline/Default.aspx", store = {}, ids = [] } = {}) {
  const present = new Map(ids.map((id) => [id, { id, textContent: "", getAttribute: () => null }]));
  const data = JSON.parse(JSON.stringify(store));
  const timers = [];
  const ui = { progress: [], ended: [], restarted: [] };
  const posted = [];
  const session = new Map();
  const keys = (k) => (Array.isArray(k) ? k : [k]);
  const local = {
    get(k, cb) { const out = {}; for (const key of keys(k)) if (key in data) out[key] = JSON.parse(JSON.stringify(data[key])); cb(out); },
    set(obj, cb) { for (const [k, v] of Object.entries(obj)) data[k] = JSON.parse(JSON.stringify(v)); cb && cb(); },
    remove(k, cb) { for (const key of keys(k)) delete data[key]; cb && cb(); },
  };
  const eventTarget = { value: "", form: { submit() { posted.push(eventTarget.value); } } };
  const menuLink = {
    textContent: "ĐĂNG KÝ HỘ KINH DOANH",
    getAttribute: (name) => (name === "href" ? MENU_HREF : ""),
    click() {},
  };
  const onHome = () => /default\.aspx$|\/hkdonline\/?$/i.test(sandbox.window.location.pathname);
  const sandbox = {
    console: { log() {}, warn() {}, error() {} },
    Event: class {},
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; },
    clearTimeout() {},
    getComputedStyle: () => ({ display: "block", visibility: "visible" }),
    chrome: { storage: { local }, runtime: {} },
    document: {
      getElementById: (id) => (id === "__EVENTTARGET" ? eventTarget : (present.get(id) || null)),
      querySelector: () => null,
      querySelectorAll: (sel) => (sel === "a.AspNet-Menu-Link, .PrettyMenu a" && onHome() ? [menuLink] : []),
      forms: { namedItem: () => null },
    },
  };
  sandbox.window = {
    location: { hostname: "hokinhdoanh.dkkd.gov.vn", pathname },
    sessionStorage: {
      getItem: (k) => (session.has(k) ? session.get(k) : null),
      setItem: (k, v) => session.set(k, String(v)),
      removeItem: (k) => session.delete(k),
    },
    addEventListener() {},
    removeEventListener() {},
    __TLND__: {
      sleep: async () => {},
      norm: (s) => String(s || "").normalize("NFC").trim().toLowerCase().replace(/\s+/g, " "),
      fieldCandidates: () => [],
      setNativeValue: () => {},
      waitFor: async () => false,
      readAcctContact: () => "",
      fillFormStandard: async () => {},
      findStandardInput: () => null,
      findStandardSelect: () => null,
      isPostbackAddressField: () => false,
      isBusinessRunCancelled: () => false,
      setRunProgressText: (t) => ui.progress.push(String(t)),
      endFillAllUI: (t) => ui.ended.push(String(t)),
      businessRunRestarted: (n) => ui.restarted.push(n),
      setFillAllProgress() {},
    },
  };
  sandbox.location = sandbox.window.location;
  vm.runInNewContext(source, sandbox, { filename: "business-registration.js" });
  const settle = async () => { for (let i = 0; i < 20; i += 1) await new Promise((r) => setImmediate(r)); };
  const runTimer = async (ms) => {
    const i = timers.findIndex((t) => t.ms === ms);
    assert.ok(i >= 0, `không có hẹn giờ ${ms}ms`);
    const [t] = timers.splice(i, 1);
    t.fn();
    await settle();
  };
  return { H: sandbox.window.__TLND__, data, ui, posted, settle, runTimer };
}

const PAGES = { "dia-chi": [{ name: "ctl00$C$X", comp: "dom-input", value: "Thon A" }] };
const PAYLOAD = { files: [{ name: "giay.pdf", dataUrl: "data:application/pdf;base64,AAAA" }], attachments: [{ fileIndex: 0, category: "BUSREGFRM" }] };
// Lượt đủ của trợ lý bắt đầu khi đã đứng trong hồ sơ nháp (bootstrapDone = true từ lúc khởi động).
const seedState = () => ({
  workflow: "create", order: ["hinh-thuc-dang-ky", "dia-chi"], pages: PAGES, step: 0, retries: 0, phase: "fill",
  filledStep: -1, bootstrapDone: true, bootstrapOnly: false, attachPayload: PAYLOAD, __runId: "run-1",
});

test("đang điền giữa chừng bị đưa về Trang chủ → dựng lại state đầu lượt, đi lại wizard Thành lập mới", async () => {
  const kicked = { ...seedState(), step: 1, phase: "saving" };
  const { H, data, ui, posted, settle, runTimer } = load({
    store: { [FILLALL_KEY]: kicked, [SEED_KEY]: { runId: "run-1", state: seedState() }, [ATTACH_KEY]: { phase: "upload" } },
  });
  H.stepFillAll();
  await settle();
  const st = data[FILLALL_KEY];
  assert.equal(st.step, 0);
  assert.equal(st.bootstrapDone, false, "bản chụp ghi bootstrapDone=true vẫn phải đi lại wizard");
  assert.equal(st.bootstrapOnly, false);
  assert.equal(st.homeRestarts, 1);
  assert.deepEqual(st.attachPayload, PAYLOAD);
  assert.equal(data[ATTACH_KEY], undefined);
  assert.deepEqual(ui.restarted, [1]);
  assert.match(ui.progress.at(-1), /làm lại từ đầu \(lần 1\/3\)/);

  await runTimer(300);
  assert.deepEqual(posted, ["ctl00$LV3$mCon"]);
  assert.equal(data[FILLALL_KEY].homeTries, 1);
});

test("lượt lưu một khối của vòng hỏi đáp: không chụp, bị đưa về Trang chủ thì báo dừng, không mở hồ sơ mới", async () => {
  const block = { ...seedState(), order: ["dia-chi"], singleBlock: true, attachPayload: null };
  delete block.__runId;
  const { H, data, ui, posted, settle } = load({ store: { [FILLALL_KEY]: block } });
  H.stepFillAll();
  await settle();
  assert.equal(data[SEED_KEY], undefined);
  assert.equal(data[FILLALL_KEY], undefined);
  assert.deepEqual(posted, []);
  assert.match(ui.ended[0], /^⚠ Cổng đã đưa về Trang chủ khi đang làm hồ sơ/);
});

test("pha chuẩn bị (bootstrapOnly) đứng ở Trang chủ là bình thường: bấm menu, không làm lại", async () => {
  const prepare = { workflow: "create", bootstrapOnly: true, stopAtStage: null, bootstrapDone: false, order: [], pages: {},
    step: 0, phase: "bootstrap" };
  const { H, data, ui, posted, settle } = load({ store: { [FILLALL_KEY]: prepare } });
  H.stepFillAll();
  await settle();
  assert.deepEqual(ui.restarted, []);
  assert.equal(data[SEED_KEY], undefined);
  assert.deepEqual(posted, ["ctl00$LV3$mCon"]);
});

test("lượt đầu tiên của lượt đủ chụp state vào khoá riêng", async () => {
  const start = { ...seedState(), step: 1, phase: "probing-owner" };
  delete start.__runId;
  const { H, data, settle } = load({ pathname: "/HkdOnline/Forms/APP/DW_DOCUMENTEdit.aspx", store: { [FILLALL_KEY]: start } });
  H.stepFillAll();
  await settle();
  assert.ok(data[SEED_KEY].runId);
  assert.equal(data[SEED_KEY].state.__runId, data[SEED_KEY].runId);
  assert.deepEqual(data[SEED_KEY].state.attachPayload, PAYLOAD);
});

test("đính kèm sau khi điền bị đưa về Trang chủ → dựng lại cả lượt; đính kèm bổ sung thì báo dừng", async () => {
  const attach = { files: PAYLOAD.files, plan: [], declareTypes: ["BUSREGFRM"], declared: [], phase: "upload",
    restartRunId: "run-1", homeRestarts: 0 };
  const first = load({ store: { [ATTACH_KEY]: attach, [SEED_KEY]: { runId: "run-1", state: seedState() } } });
  first.H.stepAttachAll();
  await first.settle();
  assert.equal(first.data[ATTACH_KEY], undefined);
  assert.equal(first.data[FILLALL_KEY].bootstrapDone, false);
  assert.deepEqual(first.ui.restarted, [1]);

  const supplement = { ...attach, supplement: true };
  delete supplement.restartRunId;
  const second = load({ store: { [ATTACH_KEY]: supplement, [SEED_KEY]: { runId: "run-1", state: seedState() } } });
  second.H.stepAttachAll();
  await second.settle();
  assert.equal(second.data[ATTACH_KEY], undefined);
  assert.equal(second.data[FILLALL_KEY], undefined);
  assert.match(second.ui.ended[0], /^⚠ Cổng đã đưa về Trang chủ khi đang đính kèm/);
});

test("điền xong chuyển sang đính kèm: giữ bản chụp, máy đính kèm nhận mã lượt", () => {
  const body = source.replace(/\r\n/g, "\n");
  assert.match(body, /await clearFillAllState\(\{ keepSeed: willAttach \}\);/);
  assert.match(body, /H\.startAttachAllBusiness\(payload\.files, payload\.attachments,\s*\{ restartRunId: st\.__runId \|\| "", homeRestarts: st\.homeRestarts \|\| 0 \}\);/);
});

test("sidebar báo lượt lưu một khối, adapter ghi singleBlock; làm lại thì tiến độ về bước mở hồ sơ", () => {
  assert.match(sidebar, /action: "startBusinessRegistration",[\s\S]{0,900}hkdBlock: !!a\.hkd,/);
  assert.match(adapter, /singleBlock: !!msg\?\.hkdBlock,/);
  const hook = adapter.slice(adapter.indexOf("H.businessRunRestarted = function"), adapter.indexOf("H.businessDraftReady = "));
  for (const line of ['run.progressPhase = "bootstrap";', "run.currentPage = 0;", "run.filledPages = 0;",
    "run.attachmentStarted = false;", "run.uploadedAttachments = 0;"]) {
    assert.ok(hook.includes(line), line);
  }
});

for (const [workflow, wizardType] of [["change", "change"], ["dissolution", "change"], ["suspension", "change"], ["reissue", "reissue"]]) {
  test(`luồng ${workflow}: đang điền bị đưa về Trang chủ → làm lại từ đầu, giữ khoá tra cứu hộ kinh doanh`, async () => {
    const search = { method: "businessNumber", value: "0000000000" };
    const seed = { workflow, businessFlow: { wizardType, search }, businessSearch: search, order: ["nguoi-nop-ho-so"],
      pages: {}, step: 0, phase: "fill", filledStep: -1, bootstrapDone: false, __runId: "run-1" };
    const kicked = { ...seed, bootstrapDone: true, step: 0, phase: "saving", searchTries: 2 };
    const { H, data, ui, posted, settle, runTimer } = load({
      store: { [FILLALL_KEY]: kicked, [SEED_KEY]: { runId: "run-1", state: seed } },
    });
    H.stepFillAll();
    await settle();
    const st = data[FILLALL_KEY];
    assert.equal(st.workflow, workflow);
    assert.equal(st.bootstrapDone, false);
    assert.equal(st.searchTries, undefined, "đếm lượt tra cứu về 0");
    assert.deepEqual(st.businessSearch, search);
    assert.deepEqual(ui.restarted, [1]);
    await runTimer(300);
    assert.deepEqual(posted, ["ctl00$LV3$mCon"]);
  });
}

// Cổng còn đá về MÀN ĐẦU wizard (URL vẫn Registration.aspx): "Tìm kiếm Hộ kinh doanh để tiến hành đăng ký thay đổi" /
// "Chọn loại đăng ký trực tuyến". Trước đây máy đính kèm rơi vào nhánh "Đang khai loại tài liệu…" và đứng im.
const WIZARD_PATH = "/HkdOnline/Forms/APP/Registration.aspx";
const SEARCH_IDS = ["ctl00_C_myWizard_GDT_CODEFld", "ctl00_C_myWizard_PERS_DOC_NOFbl"];
const SELECT_IDS = ["ctl00_C_myWizard_CtlType"];
const changeSeed = () => {
  const search = { method: "businessNumber", value: "0000000000" };
  return { workflow: "change", businessFlow: { wizardType: "change", search }, businessSearch: search,
    order: ["nguoi-nop-ho-so"], pages: {}, step: 0, phase: "fill", filledStep: -1, bootstrapDone: false,
    attachPayload: PAYLOAD, __runId: "run-1" };
};

test("đang đính kèm bị đưa về màn Tìm kiếm Hộ kinh doanh → làm lại cả lượt, đi tiếp wizard từ chính màn đó", async () => {
  const attach = { files: PAYLOAD.files, plan: [], declareTypes: ["BUSREGFRM"], declared: [], phase: "declare",
    restartRunId: "run-1", homeRestarts: 0 };
  const { H, data, ui, posted, settle, runTimer } = load({ pathname: WIZARD_PATH, ids: SEARCH_IDS,
    store: { [ATTACH_KEY]: attach, [SEED_KEY]: { runId: "run-1", state: changeSeed() } } });
  H.stepAttachAll();
  await settle();
  assert.equal(data[ATTACH_KEY], undefined);
  assert.equal(data[FILLALL_KEY].bootstrapDone, false);
  assert.equal(data[FILLALL_KEY].homeRestarts, 1);
  assert.deepEqual(ui.restarted, [1]);
  assert.ok(!ui.progress.some((t) => t === "Đang khai loại tài liệu…"), "không rơi vào nhánh đứng im");
  assert.match(ui.progress.at(-1), /^Cổng vừa đưa ra khỏi hồ sơ, về bước đầu Đăng ký hộ kinh doanh — tôi làm lại từ đầu \(lần 1\/3\)/);

  await runTimer(300);
  assert.ok(ui.progress.some((t) => t.startsWith("Đăng ký thay đổi HKD — search-business")), "bootstrap chạy ở màn tìm kiếm");
  assert.deepEqual(posted, [], "không cần về Trang chủ bấm menu");
});

test("đang điền bị đưa về màn Chọn loại đăng ký trực tuyến → làm lại, wizard Thành lập mới đi tiếp từ màn đó", async () => {
  const kicked = { ...seedState(), step: 1, phase: "saving" };
  const { H, data, ui, posted, settle, runTimer } = load({ pathname: WIZARD_PATH, ids: SELECT_IDS,
    store: { [FILLALL_KEY]: kicked, [SEED_KEY]: { runId: "run-1", state: seedState() } } });
  H.stepFillAll();
  await settle();
  assert.equal(data[FILLALL_KEY].step, 0);
  assert.equal(data[FILLALL_KEY].bootstrapDone, false);
  assert.deepEqual(ui.restarted, [1]);
  await runTimer(300);
  assert.ok(ui.progress.some((t) => t.startsWith("Thành lập mới hộ kinh doanh — select-registration")));
  assert.deepEqual(posted, []);
});

test("pha chuẩn bị dừng ở màn Tìm kiếm Hộ kinh doanh là bình thường, không tính là bị văng", async () => {
  const prepare = { workflow: "change", businessFlow: { wizardType: "change" }, stopAtStage: "search-business",
    bootstrapDone: false, order: [], pages: {}, step: 0, phase: "bootstrap" };
  const { H, data, ui, settle } = load({ pathname: WIZARD_PATH, ids: SEARCH_IDS, store: { [FILLALL_KEY]: prepare } });
  H.stepFillAll();
  await settle();
  assert.deepEqual(ui.restarted, []);
  assert.deepEqual(ui.ended, []);
  assert.equal(data[SEED_KEY], undefined);
  assert.equal(data[FILLALL_KEY], undefined, "dừng đúng màn chỉ định");
});

test("lượt lưu một khối bị đưa về màn đầu wizard → báo dừng, không mở hồ sơ mới", async () => {
  const block = { ...seedState(), order: ["dia-chi"], singleBlock: true, attachPayload: null };
  delete block.__runId;
  const { H, data, ui, posted, settle } = load({ pathname: WIZARD_PATH, ids: SEARCH_IDS, store: { [FILLALL_KEY]: block } });
  H.stepFillAll();
  await settle();
  assert.equal(data[FILLALL_KEY], undefined);
  assert.deepEqual(posted, []);
  assert.match(ui.ended[0], /^⚠ Cổng đã đưa ra khỏi hồ sơ, về bước đầu Đăng ký hộ kinh doanh khi đang làm hồ sơ/);
});

test("quá 3 lần bị đưa về màn đầu wizard thì dừng hẳn", async () => {
  const kicked = { ...changeSeed(), bootstrapDone: true, homeRestarts: 3 };
  const { H, data, ui, settle } = load({ pathname: WIZARD_PATH, ids: SEARCH_IDS,
    store: { [FILLALL_KEY]: kicked, [SEED_KEY]: { runId: "run-1", state: changeSeed() } } });
  H.stepFillAll();
  await settle();
  assert.equal(data[FILLALL_KEY], undefined);
  assert.match(ui.ended[0], /^⚠ Cổng đã 3 lần đưa ra khỏi hồ sơ/);
});
