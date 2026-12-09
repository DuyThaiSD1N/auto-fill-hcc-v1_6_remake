const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function node(text, visible = true) {
  return {
    textContent: text,
    value: "",
    getBoundingClientRect: () => visible ? ({ width: 100, height: 20 }) : ({ width: 0, height: 0 }),
    querySelectorAll: () => [],
  };
}

const ids = new Map();
const fakeSelects = new Map();
const selectors = new Map();
const sandbox = {
  console,
  Event,
  MouseEvent: class {},
  setTimeout,
  clearTimeout,
  getComputedStyle: () => ({ display: "block", visibility: "visible" }),
  chrome: { storage: { local: { get() {}, set() {}, remove() {} } }, runtime: {} },
  document: {
    getElementById: (id) => ids.get(id) || null,
    querySelector: (selector) => selectors.get(selector) || null,
    querySelectorAll: () => [],
    forms: { namedItem: () => null },
  },
};
sandbox.window = {
  location: { pathname: "/HkdOnline/Forms/APP/Registration.aspx" },
  __HCC__: {
    sleep: async () => {},
    norm: (value) => String(value || "").trim().toLowerCase().replace(/\s+/g, " "),
    fieldCandidates: (f) => (f && f.name ? [f.name] : []),
    setNativeValue: () => {},
    waitFor: async () => false,
    readAcctContact: () => "",
    fillFormStandard: async () => {},
    findStandardInput: () => null,
    findStandardSelect: (names) => fakeSelects.get(names && names[0]) || null,
    isPostbackAddressField: () => false,
  },
  addEventListener() {},
};

const source = fs.readFileSync(
  path.join(__dirname, "..", "content", "procedures", "business-registration.js"),
  "utf8",
);
const contentSource = fs.readFileSync(path.join(__dirname, "..", "content.js"), "utf8");
vm.runInNewContext(source, sandbox, { filename: "business-registration.js" });
const detect = sandbox.window.__HCC__.detectBusinessChangeStage;
const detectHint = sandbox.window.__HCC__.detectBusinessProcedureHint;
const parseDeletePostback = sandbox.window.__HCC__.parseBusinessDeletePostback;
const isBusinessRowMarkedDeleted = sandbox.window.__HCC__.isBusinessRowMarkedDeleted;

// Hồ sơ thay đổi mở ra với Tỉnh đang đứng ở option CHỨA tên tỉnh nhưng không phải option đúng:
// phải chọn lại Tỉnh để cổng nạp danh sách Phường/Xã mới, không được coi là đã đúng tỉnh.
function fakeSelect(name, options, selected, onChange) {
  const sel = {
    name,
    options: options.map(([value, textContent]) => ({ value, textContent })),
    value: selected,
    get selectedOptions() { return this.options.filter((o) => o.value === this.value); },
    dispatchEvent(event) { if (event.type === "change" && onChange) onChange(this); return true; },
  };
  fakeSelects.set(name, sel);
  return sel;
}
const CITY = "ctl00$C$ADDRCtl$CITY_IDFld";
const WARD = "ctl00$C$ADDRCtl$WARD_IDFld";
fakeSelect(WARD, [["", ""], ["9001", "Xã Cũ Một"], ["9002", "Xã Cũ Hai"]], "9001");
const citySel = fakeSelect(CITY, [["", ""], ["68", "Tỉnh Lâm Đồng (cũ)"], ["168", "Tỉnh Lâm Đồng"]], "68", (sel) => {
  if (sel.value === "168") fakeSelect(WARD, [["", ""], ["101", "Xã Ka Đô"], ["102", "Xã Đơn Dương"]], "");
});
(async () => {
  await sandbox.window.__HCC__.fillAddressCascade([
    { name: CITY, comp: "dom-select", value: "Lâm Đồng" },
    { name: WARD, comp: "dom-select", value: "Đơn Dương" },
  ]);
  assert.equal(citySel.value, "168");
  assert.equal(fakeSelects.get(WARD).value, "102");
  console.log("business change workflow: address cascade re-chooses province on loose match passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });

// Máy yếu: trước khi Lưu phải đọc lại DOM — ô hồ sơ có giá trị mà select đang trống/đứng ở
// "-- Chọn --" là chưa điền được; ô không thấy trên DOM chỉ tính thiếu TRƯỚC khi Lưu.
(async () => {
  const H = sandbox.window.__HCC__;
  const TYPE = "ctl00$C$TYPE_IDFld";
  const REASON = "ctl00$C$REASON_IDFld";
  fakeSelect(TYPE, [["", ""], ["1", "Loại A"]], "1");
  fakeSelect(REASON, [["0", "-- Chọn --"], ["7", "Khác"]], "0");
  const fields = [
    { name: TYPE, comp: "dom-select", value: "Loại A" },
    { name: REASON, comp: "dom-select", value: "Khác" },
    { name: "ctl00$C$NOTE_TXTFld", comp: "dom-input", value: "ghi chú" },
    { name: "ctl00$C$EMPTY_TXTFld", comp: "dom-input", value: "" },
    { name: "__businessLines", comp: "dom-input", value: "x" },
  ];
  assert.deepEqual(Array.from(H.businessFieldsMissing(fields), (f) => f.name), [REASON, "ctl00$C$NOTE_TXTFld"]);
  assert.deepEqual(Array.from(H.businessFieldsMissing(fields, { postSave: true }), (f) => f.name), [REASON]);
  // fillFormStandard giả không điền được gì → hết lượt điền bù vẫn trả lại đúng ô còn trống.
  const still = await H.ensureBusinessFieldsFilled(fields.slice(0, 2), "test");
  assert.deepEqual(Array.from(still, (f) => f.name), [REASON]);
  fakeSelects.get(REASON).value = "7";
  assert.equal((await H.ensureBusinessFieldsFilled(fields.slice(0, 2), "test")).length, 0);
  console.log("business change workflow: verify filled fields before save passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });

const cases = [
  ["ctl00_C_myWizard_LblQuestion1", "Chọn loại đăng ký trực tuyến", "select-registration"],
  ["ctl00_C_myWizard_Label2", "Tìm kiếm Hộ kinh doanh để tiến hành đăng ký thay đổi", "search-business"],
  ["ctl00_C_myWizard_Label11", "Chọn loại đăng ký thay đổi", "select-change"],
  ["ctl00_C_myWizard_Label12", "Xác nhận thông tin đăng ký", "confirm"],
];

for (const [id, text, expected] of cases) {
  ids.clear();
  ids.set(id, node(text));
  assert.equal(detect().stage, expected);
  const expectedHint = expected === "select-registration" ? "choice"
    : expected === "search-business" ? "shared-business-search" : "change";
  assert.equal(detectHint(), expectedHint);
}

// Heading có thể có rect=0 trên cổng thật; control ASP.NET vẫn phải nhận diện đúng WizardStep.
ids.clear();
ids.set("ctl00_C_myWizard_CtlType_1", node("", false));
assert.equal(detect().stage, "select-registration");
ids.clear();
ids.set("ctl00_C_myWizard_GDT_CODEFld", node("", false));
assert.equal(detect().stage, "search-business");
ids.clear();
ids.set("ctl00_C_myWizard_CtlAmendmentType_0", node("", false));
assert.equal(detect().stage, "select-change");
ids.clear();
ids.set("ctl00_C_myWizard_FinishNavigationTemplateContainerID_FinishButton", node("", false));
assert.equal(detect().stage, "confirm");
ids.clear();
ids.set("ctl00_C_REI_REASONTxt", node("", false));
ids.set("ctl00_C_REI_TYPE_IDChBox_0", node("", false));
assert.deepEqual(JSON.parse(JSON.stringify(detect())), {
  stage: "main", pageKey: "thong-tin-de-nghi-cap-lai", label: "",
});

ids.clear();
ids.set("ctl00_C_myWizard_Label12", node("Xác nhận thông tin đăng ký"));
ids.set("ctl00_C_myWizard_InfoChnType", node("Đăng ký cấp lại Giấy chứng nhận hộ kinh doanh"));
assert.equal(detect().stage, "confirm");
assert.equal(detectHint(), "reissue");

ids.set("ctl00_C_myWizard_InfoChnType", node("Thành lập mới hộ kinh doanh"));
assert.equal(detectHint(), "create");

ids.clear();
assert.equal(detect().stage, "unknown");
assert.equal(detectHint(), "");

const sitemap = node("");
sitemap.querySelectorAll = () => [node("Ngành nghề kinh doanh")];
selectors.set("#ctl00_LV4_SiteMapPath1", sitemap);
ids.set("ctl00_C_INFOCtl_DOCUMENT_TYPE_IDFld", node("Thành lập mới hộ kinh doanh"));
assert.equal(detect().stage, "unknown");
assert.equal(detectHint(), "create");
ids.set("ctl00_C_INFOCtl_DOCUMENT_TYPE_IDFld", node("Đăng ký thay đổi nội dung hộ kinh doanh"));
assert.deepEqual(JSON.parse(JSON.stringify(detect())), {
  stage: "main", pageKey: "nganh-nghe-kinh-doanh", label: "ngành nghề kinh doanh",
});
assert.equal(detectHint(), "change-exact");

sitemap.querySelectorAll = () => [node("Thông báo quyết định giải thể")];
assert.deepEqual(JSON.parse(JSON.stringify(detect())), {
  stage: "main", pageKey: "cham-dut-hoat-dong", label: "thông báo quyết định giải thể",
});
assert.equal(detectHint(), "dissolution");

sitemap.querySelectorAll = () => [node("Thông tin cấp lại GCN/GXN")];
ids.set("ctl00_C_INFOCtl_DOCUMENT_TYPE_IDFld", node("Đăng ký cấp lại Giấy chứng nhận hộ kinh doanh"));
assert.deepEqual(JSON.parse(JSON.stringify(detect())), {
  stage: "main", pageKey: "thong-tin-de-nghi-cap-lai", label: "thông tin cấp lại gcn/gxn",
});
assert.equal(detectHint(), "reissue");

sitemap.querySelectorAll = () => [node("Người nộp hồ sơ")];
assert.deepEqual(JSON.parse(JSON.stringify(detect())), {
  stage: "main", pageKey: "nguoi-nop-ho-so", label: "người nộp hồ sơ",
});
assert.equal(detectHint(), "reissue");

sitemap.querySelectorAll = () => [node("Khối dữ liệu")];
ids.set("ctl00_C_BLCtl_LblFilterExpand_DB", node("Khối dữ liệu"));
ids.set("ctl00_C_BLCtl_CtlList", node("Hình thức đăng ký Địa chỉ Ngành nghề kinh doanh"));
sandbox.window.location.pathname = "/HkdOnline/Forms/APP/DW_DOCUMENTEdit.aspx";
assert.deepEqual(JSON.parse(JSON.stringify(detect())), {
  stage: "main-root", pageKey: null, label: "khối dữ liệu",
});
assert.equal(detectHint(), "reissue");

// Trang tổng quan hồ sơ thành lập mới không có pageKey; metadata phải thắng session workflow cũ.
ids.set("ctl00_C_INFOCtl_DOCUMENT_TYPE_IDFld", node("Thành lập mới hộ kinh doanh"));
assert.equal(detect().stage, "unknown");
assert.equal(detectHint(), "create");

sandbox.window.location.pathname = "/HkdOnline/Forms/APP/ATTACHMENTS.aspx";
assert.equal(detect().stage, "unknown");

const directDelete = {
  getAttribute(name) {
    if (name === "href") {
      return "javascript:__doPostBack('ctl00$C$BActCtl$CtlList$ctl02$LnkDelete','')";
    }
    if (name === "onclick") return "return confirm('Bạn có muốn xóa bản ghi này không?');";
    return "";
  },
};
assert.deepEqual(JSON.parse(JSON.stringify(parseDeletePostback(directDelete))), {
  target: "ctl00$C$BActCtl$CtlList$ctl02$LnkDelete",
  arg: "",
});

const optionsDelete = {
  getAttribute(name) {
    if (name === "href") return "";
    if (name === "onclick") {
      return "return confirm('Xóa?') && WebForm_DoPostBackWithOptions(new WebForm_PostBackOptions(\"ctl00$C$BActCtl$CtlList$ctl03$LnkDelete\", \"Delete$3\", true, \"\", \"\", false, false));";
    }
    return "";
  },
};
assert.deepEqual(JSON.parse(JSON.stringify(parseDeletePostback(optionsDelete))), {
  target: "ctl00$C$BActCtl$CtlList$ctl03$LnkDelete",
  arg: "Delete$3",
});

const restoredRow = {
  querySelector: () => null,
  querySelectorAll: () => [{
    value: "",
    textContent: "Khôi phục",
    getAttribute: () => "",
  }],
};
assert.equal(isBusinessRowMarkedDeleted(restoredRow), true);
assert.equal(isBusinessRowMarkedDeleted({
  querySelector: () => null,
  querySelectorAll: () => [{ value: "", textContent: "Xóa", getAttribute: () => "" }],
}), false);

const sourceText = source;
assert.match(sourceText, /findBusinessRowByCode\(pendingRemove\)/);
assert.ok(sourceText.includes('a[id$="LnkDelete"]'));
assert.match(sourceText, /submitBusinessDeleteWithoutNativeConfirm\(control\)/);
assert.doesNotMatch(sourceText, /clickSaveDetectReload\(control\)/);
assert.match(sourceText, /st\.phase = "deleting-industry"/);
assert.match(sourceText, /reconcile xóa ngành/);
assert.match(sourceText, /rowStillExists=\$\{!!remainingRow\}/);
assert.match(sourceText, /markedDeleted=\$\{markedDeleted\}/);
assert.match(sourceText, /đã xóa mềm mã ngành, tiếp tục state machine/);
assert.match(sourceText, /row && !isBusinessRowMarkedDeleted\(row\)/);
assert.doesNotMatch(sourceText, /failChangeWorkflow\("Không bổ sung được mã ngành sau nhiều lần thử\."\)/);
assert.match(sourceText, /bỏ qua mã ngành bổ sung sau 4 lần thử, tiếp tục luồng/);
assert.match(sourceText, /không thấy ô\/nút lưu ngành không mã, bỏ qua và tiếp tục luồng/);
assert.match(sourceText, /fillBusinessLineDescriptions\(\{ items: availableCoded \}, st\.businessDefaults\)/);
assert.match(sourceText, /storage\.set timeout — tiếp tục state machine/);
assert.match(sourceText, /FILLALL_SESSION_MIRROR_KEY/);
assert.match(sourceText, /newestFillAllState/);
assert.match(contentSource, /window\.addEventListener\("pageshow", resume\)/);
assert.match(contentSource, /\[FillAll\] auto-resume/);
assert.match(contentSource, /\[FillAll\] auto-resume lỗi/);
assert.match(contentSource, /window\.top !== window && \[/);
assert.match(contentSource, /"detectBusinessChangeStage",/);
assert.match(contentSource, /"startChangeBusiness",/);
assert.match(contentSource, /businessSearch: \(msg && msg\.businessSearch\) \|\| flow\.search \|\| null/);
assert.match(sourceText, /nameChange \? "Y" : "N"/);
assert.match(sourceText, /amendmentValue === "DISSOLU"/);
assert.match(sourceText, /const search = st\.businessSearch \|\| flow\.search \|\| \{\}/);
assert.doesNotMatch(sourceText, /window\.Confirm=function/);
assert.match(sourceText, /value="\$\{amendmentValue\}"/);
assert.match(sourceText, /TAX_TERMINATION_NOTICE/);
assert.match(sourceText, /BUSINESS_REG_CERT_ORIGINAL/);
assert.match(sourceText, /matchCopiedApplicant/);
assert.match(sourceText, /detected\.stage === "main" \|\| detected\.stage === "main-root"/);
assert.match(sourceText, /value="\$\{registrationOption\}"/);
assert.match(sourceText, /flow\.wizardType === "reissue"/);
assert.match(sourceText, /Cổng đang ở nhánh Đăng ký thay đổi \(CHN\), không phải nhánh Cấp lại GCN \(REI\)/);
assert.match(sourceText, /Bước xác nhận không hiển thị loại Cấp lại Giấy chứng nhận/);
assert.match(sourceText, /async function handleReissuePage\(st\)/);
assert.match(sourceText, /kind === "cap_doi" \? label\.includes\("cap doi"\)/);
assert.match(sourceText, /Cổng không có lựa chọn \$\{wanted\} tương ứng với hồ sơ; không chọn loại khác thay thế/);
assert.match(sourceText, /BUSREISSUEFRM/);

console.log("business change workflow: stage selectors, delete confirmation and safety guards passed");

// ===== Trang "Chấm dứt hoạt động" trên máy yếu (Đơn Dương, 09/12/2026 — cùng bản sửa bên trợ lý) =====
// Giả lập cổng: đổi "Loại hình chấm dứt hoạt động" → postback về CHẬM (chỉ tới ở nhịp chờ kế tiếp) và dựng lại
// ô "Lý do giải thể" (ô cũ bị thay, chữ ghi vào ô cũ mất). Ô lý do khoá tới khi cổng nhận Loại hình.
const DISS_TYPE = "ctl00$C$UC_DW_DISSOLUTIONCtl$DISSOLUTION_TYPE_IDFld";
const DISS_REASON = "ctl00$C$UC_DW_DISSOLUTIONCtl$REASON_DESCFld";

function loadDissolutionPortal({ fullPostback = false, preselected = false } = {}) {
  const log = [];
  const listeners = new Map();
  const marks = { filled: [], unfilled: [] };
  let pending = false;
  const makeReason = (disabled) => ({ name: DISS_REASON, value: "", disabled, readOnly: false });
  const select = {
    name: DISS_TYPE,
    disabled: false,
    selectedIndex: preselected ? 1 : 0,
    options: [{ value: "", textContent: "" }, { value: "OTHER", textContent: "Lý do khác" }],
    get value() { return this.options[this.selectedIndex]?.value || ""; },
    get selectedOptions() { return [this.options[this.selectedIndex]].filter(Boolean); },
    dispatchEvent(ev) {
      if (ev.type !== "change") return true;
      log.push(`change:${this.value}`);
      if (fullPostback) (listeners.get("beforeunload") || []).forEach((fn) => fn());
      else pending = true;
      return true;
    },
  };
  let reason = makeReason(!preselected);
  const postback = () => {
    if (!pending) return;
    pending = false;
    log.push("postback");
    reason = makeReason(select.value !== "OTHER");
  };
  const sleep = async () => { postback(); };
  const box = {
    console: { log() {}, warn() {}, error() {} },
    Event,
    setTimeout,
    clearTimeout,
    getComputedStyle: () => ({ display: "block", visibility: "visible" }),
    chrome: { storage: { local: { get() {}, set(_v, cb) { cb && cb(); }, remove() {} } }, runtime: {} },
    document: {
      readyState: "complete",
      getElementById: () => null,
      querySelector: () => null,
      querySelectorAll: () => [],
      forms: { namedItem: () => null },
    },
  };
  box.window = {
    location: { hostname: "hokinhdoanh.dkkd.gov.vn", pathname: "/HkdOnline/Forms/APP/Dissolution.aspx" },
    __HCC__: {
      sleep,
      norm: (value) => String(value || "").trim().toLowerCase().replace(/\s+/g, " "),
      fieldCandidates: (f) => [f.name],
      setNativeValue: (el, value) => {
        log.push(`reason:${el === reason ? "live" : "stale"}:${el.disabled ? "locked" : "open"}`);
        el.value = value;
      },
      waitFor: async (fn) => {
        for (let i = 0; i < 5; i++) {
          const v = fn();
          if (v) return v;
          await sleep();
        }
        return null;
      },
      readAcctContact: () => "",
      fillFormStandard: async () => {},
      findStandardInput: (names) => (names.includes(DISS_REASON) ? reason : null),
      findStandardSelect: (names) => (names.includes(DISS_TYPE) ? select : null),
      isPostbackAddressField: () => false,
      markFilled: (el) => marks.filled.push(el),
      markUnfilled: (el) => marks.unfilled.push(el),
    },
    addEventListener(type, fn) { listeners.set(type, [...(listeners.get(type) || []), fn]); },
    removeEventListener(type, fn) { listeners.set(type, (listeners.get(type) || []).filter((x) => x !== fn)); },
    sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  };
  vm.runInNewContext(source, box, { filename: "business-registration.js" });
  return { H: box.window.__HCC__, select, log, marks, get reason() { return reason; } };
}

const DISS_REASON_TEXT = "Chấm dứt hoạt động kinh doanh. Đã hoàn thành nghĩa vụ thuế theo Thông báo số 123/TB-TCS.";
const dissolutionFields = (type = "OTHER", reasonText = DISS_REASON_TEXT) => [
  { name: DISS_TYPE, comp: "dom-select", value: type },
  ...(reasonText ? [{ name: DISS_REASON, comp: "dom-input", value: reasonText }] : []),
];

async function dissolutionChecks() {
  // Chọn Lý do khác → chờ cổng xác nhận → mới điền Lý do giải thể, vào ô mới đã mở khoá (không ghi vào ô sắp bị
  // dựng lại).
  {
    const portal = loadDissolutionPortal();
    const st = { step: 0 };
    assert.equal(await portal.H.fillDissolutionPageInOrder(st, dissolutionFields()), "ok");
    assert.equal(portal.select.value, "OTHER");
    assert.equal(portal.reason.value, DISS_REASON_TEXT);
    assert.deepEqual(portal.log, ["change:OTHER", "postback", "reason:live:open"]);
    assert.equal(st.dissolutionTypeTries, 1);
    assert.equal(st.unverifiedPages, undefined);
  }
  // Loại hình BE gửi chữ không khớp mục nào → chọn mục chung "Lý do khác".
  {
    const portal = loadDissolutionPortal();
    assert.equal(portal.H.dissolutionTypeOption(portal.select, "Tự nguyện chấm dứt").value, "OTHER");
    assert.equal(portal.H.dissolutionTypeOption(portal.select, "lý do khác").value, "OTHER");
    assert.equal(await portal.H.fillDissolutionPageInOrder({ step: 0 }, dissolutionFields("Tự nguyện chấm dứt")), "ok");
    assert.equal(portal.select.value, "OTHER");
    assert.equal(portal.reason.value, DISS_REASON_TEXT);
  }
  // Loại hình làm tải lại cả trang → dừng; lượt tải sau không chọn lại mà điền Lý do.
  {
    const first = loadDissolutionPortal({ fullPostback: true });
    const st = { step: 0 };
    assert.equal(await first.H.fillDissolutionPageInOrder(st, dissolutionFields()), "reloading");
    assert.deepEqual(first.log, ["change:OTHER"]);
    assert.equal(st.dissolutionTypeTries, 1);
    const reloaded = loadDissolutionPortal({ preselected: true });
    assert.equal(await reloaded.H.fillDissolutionPageInOrder(st, dissolutionFields()), "ok");
    assert.deepEqual(reloaded.log, ["reason:live:open"]);
    assert.equal(reloaded.reason.value, DISS_REASON_TEXT);
    assert.equal(st.dissolutionTypeTries, 1);
  }
  // Hồ sơ không có lý do (BE không gửi, tài khoản không có default) → vẫn chọn Loại hình, tô đỏ ô Lý do, báo chưa đủ.
  {
    const portal = loadDissolutionPortal();
    const st = { step: 0 };
    assert.equal(await portal.H.fillDissolutionPageInOrder(st, dissolutionFields("OTHER", "")), "unverified");
    assert.equal(portal.select.value, "OTHER");
    assert.ok(portal.marks.unfilled.includes(portal.reason));
    assert.deepEqual(JSON.parse(JSON.stringify(st.unverifiedPages)), [{ label: "Chấm dứt hoạt động", count: 1 }]);
  }
  // stepFillAll đưa trang Chấm dứt hoạt động qua bước điền tuần tự, không fill một nhịp.
  assert.match(source, /targetKey === DISSOLUTION_PAGE_KEY\)[\s\S]{0,300}fillDissolutionPageInOrder\(st, pageFields\)/);
  assert.match(source, /if \(outcome === "reloading"\) return;/);
  assert.match(source, /st\.dissolutionTypeTries = 0;/);
}

dissolutionChecks().then(
  () => console.log("business change workflow: Chấm dứt hoạt động điền tuần tự Loại hình → Lý do passed"),
  (err) => { console.error(err); process.exitCode = 1; },
);
