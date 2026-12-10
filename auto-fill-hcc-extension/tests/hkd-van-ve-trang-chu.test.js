// Hộ kinh doanh (HkdOnline): cổng thỉnh thoảng đá phiên về Trang chủ (Default.aspx) giữa lúc máy đang điền / đính kèm →
// máy nhận ra, vào lại "Đăng ký Hộ kinh doanh" và làm lại cả lượt từ đầu theo bản chụp state đầu lượt. Dữ liệu giả.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "..", "content", "procedures", "business-registration.js"), "utf8");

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
  const eventTarget = {
    value: "",
    form: { submit() { posted.push(eventTarget.value); } },
  };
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
    __HCC__: {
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
  return { H: sandbox.window.__HCC__, data, timers, ui, posted, settle, runTimer, location: sandbox.window.location };
}

const PAGES = { "dia-chi": [{ name: "ctl00$C$X", comp: "dom-input", value: "Thon A" }] };
const PAYLOAD = { files: [{ name: "giay.pdf", dataUrl: "data:application/pdf;base64,AAAA" }], attachments: [{ fileIndex: 0, category: "BUSREGFRM" }] };
const seedState = () => ({
  order: ["hinh-thuc-dang-ky", "dia-chi"], pages: PAGES, step: 0, retries: 0, phase: "fill", filledStep: -1,
  attachPayload: PAYLOAD, createBootstrap: true, bootstrapDone: false, __runId: "run-1",
});

test("lượt đầu tiên chụp state đầu lượt vào khoá riêng, gắn mã lượt vào state", async () => {
  // Pha attaching-first: stepFillAll dừng ngay sau bước chụp, không chạy tiếp vào DOM của trang.
  const start = { ...seedState(), attachFirst: true, phase: "attaching-first" };
  delete start.__runId;
  const { H, data, settle } = load({
    pathname: "/HkdOnline/Forms/APP/DW_DOCUMENTEdit.aspx",
    store: { [FILLALL_KEY]: start },
  });
  H.stepFillAll();
  await settle();
  const runId = data[FILLALL_KEY].__runId;
  assert.ok(runId);
  assert.equal(data[SEED_KEY].runId, runId);
  assert.equal(data[SEED_KEY].state.step, 0);
  assert.equal(data[SEED_KEY].state.__runId, runId);
  assert.deepEqual(data[SEED_KEY].state.attachPayload, PAYLOAD);
});

test("đang điền giữa chừng bị đưa về Trang chủ → dựng lại state đầu lượt, bấm menu Đăng ký Hộ kinh doanh", async () => {
  const kicked = { ...seedState(), step: 1, phase: "saving", bootstrapDone: true, attachPayload: null, unverifiedPages: [{ label: "x" }] };
  const { H, data, ui, posted, settle, runTimer } = load({
    store: { [FILLALL_KEY]: kicked, [SEED_KEY]: { runId: "run-1", state: seedState() }, [ATTACH_KEY]: { phase: "upload" } },
  });
  H.stepFillAll();
  await settle();
  const st = data[FILLALL_KEY];
  assert.equal(st.step, 0);
  assert.equal(st.phase, "fill");
  assert.equal(st.bootstrapDone, false);
  assert.equal(st.createBootstrap, true);
  assert.equal(st.homeRestarts, 1);
  assert.deepEqual(st.attachPayload, PAYLOAD, "tệp đính kèm lấy lại từ bản chụp");
  assert.equal(st.unverifiedPages, undefined);
  assert.equal(data[ATTACH_KEY], undefined, "máy đính kèm của lượt hỏng bị dọn");
  assert.deepEqual(ui.restarted, [1]);
  assert.match(ui.progress.at(-1), /Trang chủ giữa chừng .* làm lại từ đầu \(lần 1\/3\)/);
  assert.deepEqual(ui.ended, []);

  await runTimer(300);
  assert.deepEqual(posted, ["ctl00$LV3$mCon"], "submit postback của menu Đăng ký Hộ kinh doanh");
  assert.equal(data[FILLALL_KEY].homeTries, 1);
});

test("điền đợt 2 đã soát: làm lại giữ các trang đã soát, không chờ BE soát lần nữa", async () => {
  const soat = { "dia-chi": [{ name: "ctl00$C$X", comp: "dom-input", value: "Thon B" }] };
  const kicked = { ...seedState(), step: 1, bootstrapDone: true, secondPass: { requestId: "r" }, secondPassDone: true,
    pages: soat, order: ["hinh-thuc-dang-ky", "dia-chi", "dia-chi"] };
  const { H, data, settle } = load({ store: { [FILLALL_KEY]: kicked, [SEED_KEY]: { runId: "run-1", state: seedState() } } });
  H.stepFillAll();
  await settle();
  assert.deepEqual(data[FILLALL_KEY].pages, soat);
  assert.deepEqual(data[FILLALL_KEY].order, ["hinh-thuc-dang-ky", "dia-chi", "dia-chi"]);
  assert.equal(data[FILLALL_KEY].secondPassDone, true);
});

test("đang tự mở hồ sơ từ Trang chủ (wizard) thì không tính là bị văng", async () => {
  const { H, data, ui, posted, settle } = load({
    store: { [FILLALL_KEY]: seedState(), [SEED_KEY]: { runId: "run-1", state: seedState() } },
  });
  H.stepFillAll();
  await settle();
  assert.deepEqual(ui.restarted, []);
  assert.deepEqual(posted, ["ctl00$LV3$mCon"]);
  assert.equal(data[FILLALL_KEY].homeRestarts, undefined);
});

test("quá 3 lần bị đưa về Trang chủ thì dừng hẳn, dọn state và bản chụp", async () => {
  const kicked = { ...seedState(), step: 1, bootstrapDone: true, homeRestarts: 3 };
  const { H, data, ui, settle } = load({ store: { [FILLALL_KEY]: kicked, [SEED_KEY]: { runId: "run-1", state: seedState() } } });
  H.stepFillAll();
  await settle();
  assert.equal(data[FILLALL_KEY], undefined);
  assert.equal(data[SEED_KEY], undefined);
  assert.match(ui.ended[0], /^⚠ Cổng đã 3 lần đưa về Trang chủ/);
});

test("bản chụp của lượt khác (hoặc không có) → báo dừng thay vì đứng im", async () => {
  const kicked = { ...seedState(), step: 1, bootstrapDone: true };
  const { H, data, ui, settle } = load({ store: { [FILLALL_KEY]: kicked, [SEED_KEY]: { runId: "run-cu", state: seedState() } } });
  H.stepFillAll();
  await settle();
  assert.equal(data[FILLALL_KEY], undefined);
  assert.match(ui.ended[0], /^⚠ Cổng đã đưa về Trang chủ khi đang làm hồ sơ/);
});

test("đính kèm sau khi điền bị đưa về Trang chủ → máy đính kèm dựng lại cả lượt từ bản chụp", async () => {
  const attach = { files: PAYLOAD.files, plan: [], declareTypes: ["BUSREGFRM"], declareCounts: {}, declared: [], phase: "upload",
    thenFill: false, restartRunId: "run-1", homeRestarts: 1 };
  const { H, data, ui, settle } = load({ store: { [ATTACH_KEY]: attach, [SEED_KEY]: { runId: "run-1", state: seedState() } } });
  H.stepAttachAll();
  await settle();
  assert.equal(data[ATTACH_KEY], undefined);
  assert.equal(data[FILLALL_KEY].step, 0);
  assert.equal(data[FILLALL_KEY].homeRestarts, 2);
  assert.deepEqual(ui.restarted, [2]);
});

test("đính kèm trước khi điền (pha attaching-first) → nhường máy điền làm lại, máy đính kèm không tự xử", async () => {
  const fill = { ...seedState(), bootstrapDone: true, attachFirst: true, phase: "attaching-first" };
  const attach = { files: PAYLOAD.files, plan: [], declareTypes: ["BUSREGFRM"], declared: [], phase: "upload", thenFill: true };
  const { H, data, ui, settle } = load({
    store: { [FILLALL_KEY]: fill, [ATTACH_KEY]: attach, [SEED_KEY]: { runId: "run-1", state: seedState() } },
  });
  H.stepAttachAll();
  await settle();
  assert.equal(data[ATTACH_KEY].phase, "upload");
  assert.deepEqual(ui.restarted, []);
  H.stepFillAll();
  await settle();
  assert.equal(data[ATTACH_KEY], undefined);
  assert.equal(data[FILLALL_KEY].phase, "fill");
  assert.equal(data[FILLALL_KEY].attachFirstDone, undefined);
  assert.deepEqual(ui.restarted, [1]);
});

test("chỉ đính kèm (không có lượt điền) bị đưa về Trang chủ → báo dừng", async () => {
  const attach = { files: PAYLOAD.files, plan: [], declareTypes: ["BUSREGFRM"], declared: [], phase: "upload", thenFill: false };
  const { H, data, ui, settle } = load({ store: { [ATTACH_KEY]: attach } });
  H.stepAttachAll();
  await settle();
  assert.equal(data[ATTACH_KEY], undefined);
  assert.match(ui.ended[0], /^⚠ Cổng đã đưa về Trang chủ khi đang đính kèm/);
});

test("luồng thay đổi: Trang chủ là một bước của wizard, bấm menu rồi đi tiếp", async () => {
  const change = { workflow: "change", businessFlow: { wizardType: "change" }, order: ["nguoi-nop-ho-so"], pages: {},
    step: 0, phase: "fill", bootstrapDone: false };
  const { H, posted, settle } = load({ store: { [FILLALL_KEY]: change } });
  assert.equal(H.detectBusinessChangeStage().stage, "home");
  H.stepFillAll();
  await settle();
  assert.deepEqual(posted, ["ctl00$LV3$mCon"]);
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
  const attach = { files: PAYLOAD.files, plan: [], declareTypes: ["BUSREGFRM"], declareCounts: {}, declared: [],
    phase: "declare", thenFill: false, restartRunId: "run-1", homeRestarts: 0 };
  const { H, data, ui, posted, settle, runTimer } = load({ pathname: WIZARD_PATH, ids: SEARCH_IDS,
    store: { [ATTACH_KEY]: attach, [SEED_KEY]: { runId: "run-1", state: changeSeed() } } });
  H.stepAttachAll();
  await settle();
  assert.equal(data[ATTACH_KEY], undefined);
  assert.equal(data[FILLALL_KEY].bootstrapDone, false);
  assert.equal(data[FILLALL_KEY].homeRestarts, 1);
  assert.deepEqual(ui.restarted, [1]);
  assert.ok(!ui.progress.some((t) => t === "Đang khai loại tài liệu…"), "không rơi vào nhánh đứng im");
  assert.match(ui.progress.at(-1), /^Cổng vừa đưa ra khỏi hồ sơ, về bước đầu Đăng ký hộ kinh doanh — làm lại từ đầu \(lần 1\/3\)/);
  assert.equal(H.detectBusinessChangeStage().stage, "search-business");
  await runTimer(300);
  assert.deepEqual(posted, [], "không cần về Trang chủ bấm menu");
});

test("đang điền bị đưa về màn Chọn loại đăng ký trực tuyến → làm lại, wizard Thành lập mới đi tiếp từ màn đó", async () => {
  const kicked = { ...seedState(), bootstrapDone: true, step: 1, phase: "saving" };
  const { H, data, ui, posted, settle, runTimer } = load({ pathname: WIZARD_PATH, ids: SELECT_IDS,
    store: { [FILLALL_KEY]: kicked, [SEED_KEY]: { runId: "run-1", state: seedState() } } });
  H.stepFillAll();
  await settle();
  assert.equal(data[FILLALL_KEY].step, 0);
  assert.equal(data[FILLALL_KEY].bootstrapDone, false);
  assert.equal(data[FILLALL_KEY].createBootstrap, true);
  assert.deepEqual(ui.restarted, [1]);
  await runTimer(300);
  assert.deepEqual(posted, []);
});

test("luồng thay đổi cán bộ tự đứng ở màn Tìm kiếm Hộ kinh doanh (chưa vào hồ sơ) → không tính là bị văng", async () => {
  const change = { ...changeSeed(), attachPayload: null };
  delete change.__runId;
  const { H, ui, posted, settle } = load({ pathname: WIZARD_PATH, ids: SEARCH_IDS, store: { [FILLALL_KEY]: change } });
  H.stepFillAll();
  await settle();
  assert.deepEqual(ui.restarted, []);
  assert.ok(!ui.ended.some((t) => /ra khỏi hồ sơ/.test(t)));
  assert.deepEqual(posted, []);
});

test("chỉ đính kèm bị đưa về màn đầu wizard → báo dừng thay vì đứng im", async () => {
  const attach = { files: PAYLOAD.files, plan: [], declareTypes: ["BUSREGFRM"], declared: [], phase: "declare", thenFill: false };
  const { H, data, ui, settle } = load({ pathname: WIZARD_PATH, ids: SELECT_IDS, store: { [ATTACH_KEY]: attach } });
  H.stepAttachAll();
  await settle();
  assert.equal(data[ATTACH_KEY], undefined);
  assert.match(ui.ended[0], /^⚠ Cổng đã đưa ra khỏi hồ sơ, về bước đầu Đăng ký hộ kinh doanh khi đang đính kèm/);
});
