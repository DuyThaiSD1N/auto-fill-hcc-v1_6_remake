const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const contentSource = fs.readFileSync(path.join(__dirname, "..", "content.js"), "utf8");
const angularSource = fs.readFileSync(path.join(__dirname, "..", "content", "fill-angular.js"), "utf8");

// Cổng liên thông render ô "Dân tộc khác" bằng input[name], không có formcontrolname.
assert.match(contentSource, /input\[name="\$\{escaped\}"\], textarea\[name="\$\{escaped\}"\], select\[name="\$\{escaped\}"\]/);
assert.match(contentSource, /named\.closest\("app-input, mat-form-field"\) \|\| named/);

const helperStart = contentSource.indexOf("function findFormControl(names)");
const helperEnd = contentSource.indexOf("\n  // Tô VIỀN VÀNG", helperStart);
assert.ok(helperStart >= 0 && helperEnd > helperStart, "Không tách được findFormControl");

const appInput = { kind: "app-input" };
const namedInput = {
  getAttribute: (name) => name === "name" ? "ChaDantocKhac" : "",
  closest: (selector) => selector === "app-input, mat-form-field" ? appInput : null,
};
const sandbox = {
  CSS: { escape: (value) => String(value) },
  document: {
    querySelector: (selector) => selector.includes('input[name="ChaDantocKhac"]') ? namedInput : null,
    querySelectorAll: () => [],
  },
};
vm.runInNewContext(`
  ${contentSource.slice(helperStart, helperEnd)}
  globalThis.find = findFormControl;
`, sandbox);
assert.equal(sandbox.find(["ChaDantocKhac"]), appInput);

// Ô động phải được chờ sau khi dropdown dân tộc vừa chọn "Khác"; ô "Là người yêu cầu" của khối nhận mai táng
// (liên thông khai tử) chỉ hiện sau khi radio IsCqtc chọn "Cá nhân" — và chỉ chờ ở đúng nhánh có ô đó.
assert.match(angularSource, /if \(!el && dynamicControlMayAppear\(f\.name\)\)/);
assert.match(angularSource, /if \(controlOnOtherBranch\(f\.name\)\) continue;/);
const dynStart = angularSource.indexOf("const LT_KHAITU_PAGE");
const dynFn = angularSource.indexOf("function dynamicControlMayAppear");
const dynClose = dynFn >= 0 ? /\r?\n\}\r?\n/.exec(angularSource.slice(dynFn)) : null;
const dynEnd = dynClose ? dynFn + dynClose.index + dynClose[0].length : -1;
assert.ok(dynStart >= 0 && dynEnd > dynStart, "Không tách được dynamicControlMayAppear");
function onPage(hostsOnPage) {
  const box = { document: { querySelector: (sel) => sel.split(",").some((s) => hostsOnPage.includes(s.trim())) || null } };
  vm.runInNewContext(`${angularSource.slice(dynStart, dynEnd)}
    globalThis.mayAppear = dynamicControlMayAppear;
    globalThis.otherBranch = controlOnOtherBranch;`, box);
  return box;
}
const trangBhxh = onPage(["khaitu-b2-ke-khai", "khaitu-kekhai-chuyen-bhxh"]);
assert.equal(trangBhxh.mayAppear("BhxhNhantrocapIsNyc"), true);
assert.equal(trangBhxh.mayAppear("CanhanIsNyc"), false, "nhánh BHXH không có ô CanhanIsNyc, không chờ");
assert.equal(trangBhxh.mayAppear("ChaDantocKhac"), true);
assert.equal(trangBhxh.mayAppear("NdktHo"), false);
// Ô người nhận của nhánh LĐTBXH bị bỏ qua (không báo không khớp) trên trang nhánh BHXH, và ngược lại.
assert.equal(trangBhxh.otherBranch("CanhanTen"), true);
assert.equal(trangBhxh.otherBranch("NnmtpQuanheNguoichet"), true);
assert.equal(trangBhxh.otherBranch("BhxhNhantrocapHoten"), false);
assert.equal(trangBhxh.otherBranch("NdktHo"), false);
const trangLdtbxh = onPage(["khaitu-sua-b2-ke-khai", "khaitu-sua-kekhai-laodongthuongbinhxahoi"]);
assert.equal(trangLdtbxh.mayAppear("CanhanIsNyc"), true);
assert.equal(trangLdtbxh.mayAppear("BhxhNhantrocapIsNyc"), false);
assert.equal(trangLdtbxh.otherBranch("BhxhNhantrocapQuanhe"), true);
assert.equal(trangLdtbxh.otherBranch("CanhanDiaChi"), false);
// Trang không phải liên thông khai tử (cổng khác trùng tên ô) thì không bỏ qua gì.
assert.equal(onPage([]).otherBranch("CanhanTen"), false);

// Bỏ tick "Là người yêu cầu" / đổi radio IsCqtc xong phải chờ cổng xoá ô người nhận (debounce) rồi mới điền tiếp.
assert.match(angularSource, /const SETTLE_AFTER_TOGGLE_MS = \{ IsCqtc: 800, CanhanIsNyc: 700, BhxhNhantrocapIsNyc: 700 \}/);
assert.match(angularSource, /if \(settle\) await sleep\(settle\);/);
assert.match(angularSource, /ok = await fillNgRadio\(el, f\.value\)/);

// req_fd3689937195: radio đã chọn đúng sẵn thì KHÔNG bấm lại — bấm lại làm cổng (nhánh chuyển BHXH) xoá khối người
// nhận vừa điền. Phải đổi thật thì bấm rồi chờ theo SETTLE_AFTER_TOGGLE_MS.
(async () => {
  const radioStart = angularSource.indexOf("async function fillNgRadio(el, value)");
  const radioClose = /\r?\n\}\r?\n/.exec(angularSource.slice(radioStart));
  assert.ok(radioStart >= 0 && radioClose, "Không tách được fillNgRadio");
  const radioSrc = angularSource.slice(radioStart, radioStart + radioClose.index + radioClose[0].length);
  function radioBox() {
    const box = {
      clicked: [], slept: [], marked: [],
      norm: (s) => String(s || "").normalize("NFC").trim().toLowerCase().replace(/\s+/g, " "),
      SETTLE_AFTER_TOGGLE_MS: { IsCqtc: 800 },
    };
    box.clickMatRadio = (b) => box.clicked.push(b.textContent);
    box.markFilled = (b) => box.marked.push(b.textContent);
    box.sleep = async (ms) => { box.slept.push(ms); };
    vm.runInNewContext(`${radioSrc}\nglobalThis.fillNgRadio = fillNgRadio;`, box);
    return box;
  }
  const nut = (text, value, checked) => ({
    textContent: text, getAttribute: (n) => (n === "value" ? value : null),
    classList: { contains: (c) => checked && c === "mat-radio-checked" },
  });
  const nhom = (btns) => ({ querySelectorAll: () => btns, getAttribute: (n) => (n === "formcontrolname" ? "IsCqtc" : null) });

  const sanSang = radioBox();
  assert.equal(await sanSang.fillNgRadio(nhom([nut("Cơ quan tổ chức", "1", false), nut(" Cá nhân ", "0", true)]), "Cá nhân"), true);
  assert.deepEqual(sanSang.clicked, [], "đã chọn sẵn thì không bấm");
  assert.deepEqual(sanSang.slept, []);

  const phaiDoi = radioBox();
  assert.equal(await phaiDoi.fillNgRadio(nhom([nut("Cơ quan tổ chức", "1", true), nut("Cá nhân ", "0", false)]), "Cá nhân"), true);
  assert.deepEqual(phaiDoi.clicked, ["Cá nhân "]);
  assert.deepEqual(phaiDoi.slept, [800]);
  console.log("angular radio: không bấm lại radio đã chọn + chờ sau khi đổi IsCqtc passed");
})().catch((e) => { console.error(e); process.exit(1); });
assert.match(angularSource, /await waitFor\(\(\) => findFormControl\(candidates\), 4000, 50\)/);

// Không được coi click option là thành công giả: phải verify nhãn ng-select đã commit đúng giá trị.
assert.match(angularSource, /function ngSelectedMatches\(ng, want\)/);
assert.match(angularSource, /await waitFor\(\(\) => ngSelectedMatches\(ng, want\), 1500, 50\)/);
assert.match(angularSource, /ng-select \[\$\{fcn\}\] không commit/);

console.log("angular dynamic ethnicity: name fallback + render wait passed");
