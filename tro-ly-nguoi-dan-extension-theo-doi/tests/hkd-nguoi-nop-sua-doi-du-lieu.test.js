// Đăng ký hộ kinh doanh — khối "Người nộp hồ sơ": kiểm ô "Sửa đổi dữ liệu", chưa tích thì tích, rồi ghi
// nhân thân + nơi ở theo CCCD (hoặc tờ khai) của chính người nộp — kể cả khi người nộp là chủ hộ
// ("Người có thẩm quyền ký"). Ca gốc req_d285a9e76d4c: hồ sơ chỉ có CCCD của tài khoản, trước đây khối
// người nộp để nguyên dữ liệu tài khoản (không giới tính, nơi ở sai tỉnh).
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const NS = "__TLND__";
const source = fs.readFileSync(
  path.join(__dirname, "..", "content", "procedures", "business-registration.js"), "utf8");

const ROLE = "ctl00$C$PERS_SUBGroup";
const GENDER = "ctl00$C$PERSCtl$GENDER_IDFld";
const NAME_ID = "ctl00_C_PERSCtl_FULL_NAMEFld";
const DOB_ID = "ctl00_C_PERSCtl_DATE_OF_BIRTHFld";
const DOC_ID = "ctl00_C_PERSCtl_PERS_DOC_NOFld";

function radio(name, value, checked = false) {
  return { type: "radio", name, value, checked, id: `${name}_${value}`, dispatchEvent() {} };
}

function load({ authorized = false, account = {} } = {}) {
  const ids = new Map([
    [NAME_ID, { value: account.name || "" }],
    [DOB_ID, { value: account.dob || "" }],
    [DOC_ID, { value: account.id || "" }],
  ]);
  const radios = [
    radio(ROLE, "IS_SIGNER_BUTTON", !authorized),
    radio(ROLE, "IS_AUTHORIZED_BUTTON", authorized),
    radio(GENDER, "M"),
    radio(GENDER, "F"),
  ];
  const attr = (selector, key) => (selector.match(new RegExp(`\\[${key}="([^"]*)"\\]`)) || [])[1];
  const document = {
    getElementById: (id) => ids.get(id) || null,
    querySelector: (selector) => radios.find((r) => r.name === attr(selector, "name")
      && r.value === attr(selector, "value")) || null,
    querySelectorAll: (selector) => radios.filter((r) => r.name === attr(selector, "name")),
    forms: { namedItem: () => null },
  };
  const sandbox = {
    console: { log() {}, warn() {}, error() {} },
    Event: class { constructor(type) { this.type = type; } },
    setTimeout, clearTimeout,
    getComputedStyle: () => ({ display: "block", visibility: "visible" }),
    chrome: { storage: { local: { get() {}, set() {}, remove() {} } }, runtime: {} },
    document,
  };
  sandbox.window = {
    location: { hostname: "hokinhdoanh.dkkd.gov.vn", pathname: "/HkdOnline/Forms/APP/DW_PERSONEdit.aspx" },
    [NS]: {
      sleep: async () => {},
      norm: (value) => String(value || "").trim().toLowerCase().replace(/\s+/g, " "),
      fieldCandidates: () => [],
      setNativeValue: (el, value) => { el.value = value; },
      waitFor: async () => false,
      readAcctContact: () => "",
      fillFormStandard: async () => {},
      findStandardInput: () => null,
      findStandardSelect: () => null,
      isPostbackAddressField: () => false,
    },
    addEventListener() {},
    sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  };
  vm.runInNewContext(source, sandbox, { filename: "business-registration.js" });
  const gender = () => (radios.find((r) => r.name === GENDER && r.checked) || {}).value || "";
  return { H: sandbox.window[NS], ids, gender };
}

const plain = (value) => JSON.parse(JSON.stringify(value));
const addrValues = (fields) => plain(fields).map((f) => f.value);

// Trang người nộp đúng như BE trả cho req_d285a9e76d4c (chỉ có CCCD, không tờ khai).
const REQ_D285_FIELDS = [
  { name: ROLE, comp: "dom-radio", value: "Người có thẩm quyền ký Giấy đề nghị đăng ký Hộ kinh doanh" },
  {
    name: "__identityCandidates",
    comp: "raw",
    value: [{
      hoTen: "Trần Văn Bình", gioiTinh: "M", ngaySinh: "15/03/1995", soDinhDanh: "001095000123",
      diaChi: { quocGia: "Việt Nam", tinh: "Hà Nội", xa: "Từ Liêm", diaChi: "TDP 13 Nhân Mỹ" },
    }],
  },
];

test("chủ hộ tự nộp, hồ sơ chỉ có CCCD (req_d285a9e76d4c): ghi giới tính + nơi ở theo CCCD", () => {
  const { H, ids, gender } = load({
    account: { name: "TRẦN VĂN BÌNH", dob: "15/03/1995", id: "001095000123" },
  });
  const st = { pages: { "nguoi-nop-ho-so": REQ_D285_FIELDS } };
  const declared = H.declaredSubmitterIdentity(st, REQ_D285_FIELDS);
  const override = H.buildSubmitterOverride(st, REQ_D285_FIELDS, declared);
  assert.ok(override, "chủ hộ tự nộp cũng phải có nhân thân để ghi");
  assert.equal(override.hoTen, "TRẦN VĂN BÌNH", "họ tên giữ đúng dấu của tài khoản");
  assert.equal(override.gioiTinh, "M");
  assert.equal(override.soDinhDanh, "001095000123");

  const addr = H.submitterAddressFields(st, REQ_D285_FIELDS, [], override, null);
  assert.deepEqual(addrValues(addr), ["Việt Nam", "Hà Nội", "Từ Liêm", "TDP 13 Nhân Mỹ"],
    "đơn không ghi nơi ở → lấy nơi ở trên CCCD, không để nguyên tỉnh của tài khoản");

  H.applySubmitterOverride(override);
  assert.equal(gender(), "M");
  assert.equal(ids.get(DOC_ID).value, "001095000123");
});

test("chủ hộ tự nộp: nơi ở trong đơn vẫn đứng trước nơi ở trên CCCD", () => {
  const { H } = load({ account: { name: "TRẦN VĂN BÌNH", id: "001095000123" } });
  const fields = [...REQ_D285_FIELDS, {
    name: "__applicantAddress", comp: "raw",
    value: { role: "self", self: { quocGia: "Việt Nam", tinh: "Quảng Trị", xa: "Đông Hà", diaChi: "12 Lê Lợi" } },
  }];
  const st = { pages: { "nguoi-nop-ho-so": fields } };
  const override = H.buildSubmitterOverride(st, fields, H.declaredSubmitterIdentity(st, fields));
  const addr = H.submitterAddressFields(st, fields, [], override, null);
  assert.deepEqual(addrValues(addr), ["Việt Nam", "Quảng Trị", "Đông Hà", "12 Lê Lợi"]);
});

function declarationPages({ ownerId = "001090000001", submitterId = "001090000001" } = {}) {
  const nguoiNop = [
    { name: ROLE, comp: "dom-radio", value: "Người có thẩm quyền ký Giấy đề nghị đăng ký Hộ kinh doanh" },
    { name: "ctl00$C$PERSCtl$FULL_NAMEFld", comp: "dom-input", value: "Nguyễn Thị Hoa" },
    { name: "ctl00$C$PERSCtl$DATE_OF_BIRTHFld", comp: "dom-date", value: "01/02/1990" },
    { name: "ctl00$C$PERSCtl$PERS_DOC_NOFld", comp: "dom-input", value: submitterId },
  ];
  const chuHo = [
    { name: "ctl00$C$OWNER_TYPE_RbBox", comp: "dom-radio", value: "P" },
    { name: "ctl00$C$OWN_PCtl$PERSCtl$FULL_NAMEFld", comp: "dom-input", value: "Nguyễn Thị Hoa" },
    { name: "ctl00$C$OWN_PCtl$PERSCtl$GENDER_IDFld", comp: "dom-radio", value: "F" },
    { name: "ctl00$C$OWN_PCtl$PERSCtl$PERS_DOC_NOFld", comp: "dom-input", value: ownerId },
  ];
  return { nguoiNop, st: { pages: { "nguoi-nop-ho-so": nguoiNop, "chu-ho-kinh-doanh": chuHo } } };
}

test("chủ hộ tự nộp, hồ sơ chỉ có tờ khai: giới tính theo tờ khai, ngày sinh chỉ bù khi ô trống", () => {
  const { nguoiNop, st } = declarationPages();
  const blank = load({ account: { name: "NGUYỄN THỊ HOA", id: "001090000001" } });
  const override = blank.H.buildSubmitterOverride(st, nguoiNop, blank.H.declaredSubmitterIdentity(st, nguoiNop));
  assert.equal(override.gioiTinh, "F");
  assert.equal(override.ngaySinh, "01/02/1990");
  assert.equal(override.hoTen, "NGUYỄN THỊ HOA", "họ tên vẫn theo tài khoản");
  blank.H.applySubmitterOverride(override);
  assert.equal(blank.gender(), "F");

  const filled = load({ account: { name: "NGUYỄN THỊ HOA", dob: "02/01/1990", id: "001090000001" } });
  const declared = filled.H.declaredSubmitterIdentity(st, nguoiNop);
  assert.equal(declared.ngaySinh, "", "ngày sinh tài khoản (CSDLQG) không bị chữ viết tay đè");
  assert.equal(declared.gioiTinh, "F");
});

test("tờ khai của người khác (số định danh lệch tài khoản) thì không ghi gì vào khối người nộp", () => {
  const { nguoiNop, st } = declarationPages({ ownerId: "001090000009", submitterId: "001090000009" });
  const { H } = load({ account: { name: "NGUYỄN THỊ HOA", id: "001090000001" } });
  assert.equal(H.declaredSubmitterIdentity(st, nguoiNop), null);
  assert.equal(H.buildSubmitterOverride(st, nguoiNop, null), null);
});

test("người được ủy quyền: vẫn ghi theo CCCD khớp tài khoản, nơi ở trên CCCD", () => {
  const { H } = load({ authorized: true, account: { name: "TRẦN VĂN BÌNH", id: "001095000123" } });
  const st = { pages: { "nguoi-nop-ho-so": REQ_D285_FIELDS } };
  const override = H.buildSubmitterOverride(st, REQ_D285_FIELDS, null);
  assert.equal(override.gioiTinh, "M");
  const addr = H.submitterAddressFields(st, REQ_D285_FIELDS, [], override, null);
  assert.deepEqual(addrValues(addr), ["Việt Nam", "Hà Nội", "Từ Liêm", "TDP 13 Nhân Mỹ"]);
});

test("trang người nộp: kiểm 'Sửa đổi dữ liệu' trước khi ghi, ở cả hai vai trò", () => {
  const handler = source.slice(source.indexOf("async function handleCopyPersonPage"),
    source.indexOf("async function handleChangeOwnerPage"));
  assert.doesNotMatch(source, /submitterNeedsRewrite/, "không còn bỏ qua ô khi nhân thân đã trùng tài khoản");
  assert.match(handler, /const declared = submitterIsAuthorized\(\) \? null : declaredSubmitterIdentity\(st, fields\);/);
  const step3 = handler.slice(handler.indexOf("// 3. Điền ĐỊA CHỈ"), handler.indexOf("// 4. Lưu."));
  assert.match(step3, /if \(submitterOverride \|\| addrFields\.length\) \{\s*if \(await enableSubmitterEdit\(st\)\) return;/);
  assert.ok(step3.indexOf("enableSubmitterEdit(st)") < step3.indexOf("applySubmitterOverride(submitterOverride)"));
  assert.ok(step3.indexOf("enableSubmitterEdit(st)") < step3.indexOf("fillAddressCascade(addrFields)"),
    "tích ô trước khi chạy cascade nơi ở");
  assert.match(source, /function applySubmitterOverride\(override\) \{\s*if \(!override\) return;/,
    "không còn chỉ ghi cho người được ủy quyền");
  const enable = source.slice(source.indexOf("async function enableSubmitterEdit"),
    source.indexOf("async function waitForPanelSettle"));
  assert.match(enable, /if \(box\.checked\) return false;/, "đã tích thì không bấm lại (bỏ tích là cổng nạp lại tài khoản)");
  assert.ok(enable.indexOf("await setFillAllState(st)") < enable.indexOf("clickSaveDetectReload(box)"),
    "lưu state trước khi tích: ô AutoPostBack có thể reload cả trang");
});
