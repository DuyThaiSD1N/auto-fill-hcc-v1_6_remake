// Thủ tục "Sở hoặc UBND xã" (agencyLevelByAccount): HCC tỉnh → Sở; tài khoản khác có xã đang chọn → UBND xã;
// chưa có xã → Sở. Cùng luật với BE app/procedures/agency_level.py.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");

const SRC = fs.readFileSync(path.join(__dirname, "..", "popup.js"), "utf8");

function extractFunction(name) {
  const start = SRC.indexOf(`function ${name}(`);
  assert.ok(start >= 0, `thiếu hàm ${name}`);
  let depth = 0;
  for (let i = SRC.indexOf("{", start); i < SRC.length; i += 1) {
    if (SRC[i] === "{") depth += 1;
    else if (SRC[i] === "}" && (depth -= 1) === 0) return SRC.slice(start, i + 1);
  }
  throw new Error(`không tách được ${name}`);
}

function load(role, ward, toggles = {}, choice = {}, office = {}) {
  const body = ["agencySoToggleOf", "agencySoLevelFor", "agencySoOfficeFor", "agencyLevelFor", "withAgencyLevel",
    "selectSoFor", "soAgencyFor", "submitCardIncludesFor"].map(extractFunction).join("\n");
  // eslint-disable-next-line no-new-func
  return new Function("currentUser", "agencyLocationFor", "agencySoToggleTable", "agencySoChoice", "agencySoOfficeChoice",
    `${body}\nreturn { selectSoFor, soAgencyFor, submitCardIncludesFor, withAgencyLevel, agencySoLevelFor };`,
  )({ role }, () => ({ province: "Tỉnh Quảng Trị", provinceSlug: "quangtri", ward }), toggles, choice, office);
}

const LINK = {
  key: "cap-gcn-attp-co-so-kinh-doanh-dich-vu-an-uong-byt",
  // BE trải sẵn nhánh theo tài khoản vào trường cũ — bản mới phải chọn lại theo xã đang chọn.
  selectSo: true,
  submitCardIncludes: "Cơ quan thực hiện: Sở Y tế",
  agencyLevelByAccount: {
    xa: { selectSo: false, submitCardIncludes: "Cơ quan thực hiện: UBND" },
    so: { selectSo: true, submitCardIncludes: "Cơ quan thực hiện: Sở Y tế" },
  },
};

for (const [role, ward, so, card] of [
  ["province", "Xã B", true, "Cơ quan thực hiện: Sở Y tế"],
  ["commune", "Xã B", false, "Cơ quan thực hiện: UBND"],
  ["user", "Xã B", false, "Cơ quan thực hiện: UBND"],
  ["user", "", true, "Cơ quan thực hiện: Sở Y tế"],
  ["commune", "", true, "Cơ quan thực hiện: Sở Y tế"],
]) {
  test(`${role} + xã "${ward}" → ${so ? "Sở" : "UBND xã"}`, () => {
    const fns = load(role, ward);
    assert.strictEqual(fns.selectSoFor(LINK), so);
    assert.strictEqual(fns.submitCardIncludesFor(LINK), card);
  });
}

// Lào Cai cấp Sở: luôn tick Sở; HCC tỉnh bấm thẻ Sở NN&MT, tài khoản xã bấm thẻ "Chi nhánh VPĐKĐĐ khu vực …" của xã.
// BE đã trải nhánh "xa" của tài khoản xã vào trường cũ → nhánh "so" phải xoá bảng theo xã bằng {}.
const LAO_CAI_SO = "Sở Nông nghiệp và Môi trường tỉnh Lào Cai";
const LAO_CAI_BY_WARD = { "Xã Mường Lai": "khu vực Lục Yên", "Phường Cam Đường": "khu vực Lào Cai - Cam Đường" };
const LAO_CAI_LINK = {
  key: "giao-dat-cho-thue-dat-lao-cai",
  selectSo: true,
  submitCardIncludes: LAO_CAI_SO,
  submitCardIncludesByWard: LAO_CAI_BY_WARD,
  agencyLevelByAccount: {
    so: { submitCardIncludesByWard: {} },
    xa: { submitCardIncludesByWard: LAO_CAI_BY_WARD },
  },
};

for (const [role, ward, card] of [
  ["province", "Phường Cam Đường", LAO_CAI_SO],
  ["province", "", LAO_CAI_SO],
  ["commune", "Xã Mường Lai", "khu vực Lục Yên"],
  ["commune", "Phường Cam Đường", "khu vực Lào Cai - Cam Đường"],
  ["commune", "", LAO_CAI_SO],
]) {
  test(`Lào Cai: ${role} + xã "${ward}" → ${card}`, () => {
    const fns = load(role, ward);
    assert.strictEqual(fns.selectSoFor(LAO_CAI_LINK), true);
    assert.strictEqual(fns.submitCardIncludesFor(LAO_CAI_LINK), card);
  });
}

test("thủ tục không khai agencyLevelByAccount giữ nguyên cấu hình", () => {
  const fns = load("commune", "Xã B");
  const link = { selectSo: true, submitCardIncludes: "Cơ quan thực hiện: Sở X" };
  assert.strictEqual(fns.selectSoFor(link), true);
  assert.strictEqual(fns.submitCardIncludesFor(link), "Cơ quan thực hiện: Sở X");
});

// Lựa chọn "Phường/ Xã | Văn phòng đất đai" đất đai Quảng Trị cấp tỉnh (BE gửi link.agencySoToggle + bảng agencySoToggles
// cho tài khoản Quảng Trị trừ cấp tỉnh): mặc định Văn phòng đất đai → tick Sở trên cổng, ô thứ hai LUÔN Sở NN&MT (người
// dùng chốt 03/12/2026), thẻ chi nhánh VPĐK theo xã hoặc theo văn phòng chọn trong list, bắt buộc đúng thẻ.
const QT_BRANCH = {
  "Phường Đồng Hới": "Chi nhánh Văn phòng Đăng ký đất đai khu vực VI - tỉnh Quảng Trị",
  "Xã Hướng Phùng": "Chi nhánh Văn phòng Đăng ký đất đai khu vực XVII - tỉnh Quảng Trị",
};
const QT_TOGGLES = {
  quangtri: {
    soText: "Văn phòng đất đai",
    soLabel: "Văn phòng Đăng ký đất đai - tỉnh Quảng Trị",
    soOptions: Object.entries(QT_BRANCH).map(([ward, name]) => ({ name, wards: [ward] })),
    so: {
      selectSo: true,
      soAgencyByProvince: { quangtri: "Sở Nông nghiệp và Môi trường" },
      submitCardIncludes: "",
      submitCardIncludesByWard: {
        "Phường Đồng Hới": "Chi nhánh Văn phòng Đăng ký đất đai khu vực VI - tỉnh Quảng Trị",
        "Xã Hướng Phùng": "Chi nhánh Văn phòng Đăng ký đất đai khu vực XVII - tỉnh Quảng Trị",
      },
      submitCardRequired: true,
    },
  },
};
const QT_LINK = { key: "tach-thua-hop-thua-dat-quang-tri", provinceOnlyAgency: true, agencySoToggle: "quangtri" };

test("Quảng Trị: mặc định Văn phòng đất đai — ô thứ hai Sở NN&MT + thẻ chi nhánh theo xã đang chọn", () => {
  for (const [ward, card] of [["Phường Đồng Hới", "khu vực VI"], ["Xã Hướng Phùng", "khu vực XVII"]]) {
    const fns = load("user", ward, QT_TOGGLES, {});
    assert.strictEqual(fns.agencySoLevelFor(QT_LINK), "so");
    assert.strictEqual(fns.selectSoFor(QT_LINK), true);
    assert.strictEqual(fns.soAgencyFor(QT_LINK), "Sở Nông nghiệp và Môi trường");
    assert.ok(fns.submitCardIncludesFor(QT_LINK).includes(card));
    assert.strictEqual(fns.withAgencyLevel(QT_LINK).submitCardRequired, true);
  }
});

test("Quảng Trị: chọn văn phòng khác trong list → thẻ theo văn phòng đó (ô thứ hai vẫn Sở NN&MT); đổi xã thì về mặc định", () => {
  const xvii = QT_BRANCH["Xã Hướng Phùng"];
  const chosen = { [QT_LINK.key]: { name: xvii, ward: "Phường Đồng Hới" } };
  let fns = load("user", "Phường Đồng Hới", QT_TOGGLES, {}, chosen);
  assert.strictEqual(fns.soAgencyFor(QT_LINK), "Sở Nông nghiệp và Môi trường");
  assert.strictEqual(fns.submitCardIncludesFor(QT_LINK), xvii);
  // Xã đổi sau khi chọn → về chi nhánh của xã mới.
  fns = load("user", "Xã Hướng Phùng", QT_TOGGLES, {},
    { [QT_LINK.key]: { name: QT_BRANCH["Phường Đồng Hới"], ward: "Phường Đồng Hới" } });
  assert.strictEqual(fns.submitCardIncludesFor(QT_LINK), xvii);
  // Tên lạ → bỏ qua; đang tích Phường/ Xã → luồng cũ.
  fns = load("user", "Phường Đồng Hới", QT_TOGGLES, {},
    { [QT_LINK.key]: { name: "Văn phòng bịa", ward: "Phường Đồng Hới" } });
  assert.strictEqual(fns.submitCardIncludesFor(QT_LINK), QT_BRANCH["Phường Đồng Hới"]);
  fns = load("user", "Phường Đồng Hới", QT_TOGGLES, { [QT_LINK.key]: "xa" }, chosen);
  assert.strictEqual(fns.submitCardIncludesFor(QT_LINK), "");
});

test("Quảng Trị: xã vắng bảng chi nhánh → không chốt thẻ trừ khi chọn văn phòng trong list", () => {
  const fns = load("user", "Đặc khu Cồn Cỏ", QT_TOGGLES, {});
  assert.strictEqual(fns.soAgencyFor(QT_LINK), "Sở Nông nghiệp và Môi trường");
  assert.strictEqual(fns.submitCardIncludesFor(QT_LINK), "");
  const picked = load("user", "Đặc khu Cồn Cỏ", QT_TOGGLES, {},
    { [QT_LINK.key]: { name: QT_BRANCH["Phường Đồng Hới"], ward: "Đặc khu Cồn Cỏ" } });
  assert.strictEqual(picked.soAgencyFor(QT_LINK), "Sở Nông nghiệp và Môi trường");
  assert.strictEqual(picked.submitCardIncludesFor(QT_LINK), QT_BRANCH["Phường Đồng Hới"]);
});

test("Quảng Trị: tích Phường/ Xã → luồng cũ (không tick Sở, không chốt thẻ)", () => {
  const fns = load("user", "Phường Đồng Hới", QT_TOGGLES, { [QT_LINK.key]: "xa" });
  assert.strictEqual(fns.agencySoLevelFor(QT_LINK), "xa");
  assert.strictEqual(fns.selectSoFor(QT_LINK), false);
  assert.strictEqual(fns.submitCardIncludesFor(QT_LINK), "");
  assert.ok(!fns.withAgencyLevel(QT_LINK).submitCardRequired);
});

test("Quảng Trị: BE không gửi bảng (tài khoản tỉnh / tỉnh khác) → không có lựa chọn, luồng cũ", () => {
  const fns = load("province", "Phường Đồng Hới", {}, {});
  assert.strictEqual(fns.agencySoLevelFor(QT_LINK), "");
  assert.strictEqual(fns.selectSoFor(QT_LINK), false);
});

test("đi vòng chép cả agencyLevelByAccount của link cầu", () => {
  const src = fs.readFileSync(path.join(__dirname, "..", "popup-ke-khai-di-vong.js"), "utf8");
  assert.match(src, /TRUONG_TRANG_DVC = \[[^\]]*"agencyLevelByAccount"/);
});
