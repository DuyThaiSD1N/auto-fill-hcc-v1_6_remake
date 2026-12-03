const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const content = fs.readFileSync(path.join(root, "content.js"), "utf8");
const helpersStart = content.indexOf("function attachmentTextKey");
const helpersEnd = content.indexOf("\n  function attachmentPlanLabels", helpersStart);

assert.ok(helpersStart >= 0 && helpersEnd > helpersStart, "Không tìm thấy helper so tên file đính kèm");

const context = {
  foldChoiceText(value) {
    return String(value || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/đ/g, "d")
      .replace(/Đ/g, "D")
      .toLowerCase();
  },
};
vm.createContext(context);
vm.runInContext(
  content.slice(helpersStart, helpersEnd) +
    "\nthis.attachmentKeyEquals = attachmentKeyEquals;",
  context,
);

assert.equal(
  context.attachmentKeyEquals("CCCD VŨ HUY HOÀN.pdf", "CCCD VŨ HUY HOÀN"),
  true,
  "Cùng tên, chỉ khác đuôi file, phải được nhận là trùng",
);
assert.equal(
  context.attachmentKeyEquals("CCCD VŨ HUY HOÀN.pdf", "CCCD VŨ HUY HÒA"),
  false,
  "HOÀN và HÒA là hai chủ thể khác nhau, không được bỏ qua",
);
assert.equal(
  context.attachmentKeyEquals("Giấy khai sinh.pdf", "Giấy khai sinh 2"),
  false,
  "Giấy khai sinh và Giấy khai sinh 2 là hai tài liệu khác nhau",
);

const existingRowStart = content.indexOf("function findExistingAttachedRowForPlanItem");
const existingRowEnd = content.indexOf("\n  function findEmptyAttachmentRowByComponent", existingRowStart);
const existingRowSource = content.slice(existingRowStart, existingRowEnd);
assert.match(
  existingRowSource,
  /if \(wantsNewComponent\)[\s\S]*?attachmentKeyEquals\(componentName, expectedNewComponent\)[\s\S]*?attachmentKeyEquals\(attachedName, label\)/,
  "Thành phần động phải dùng so khớp chính xác cho cả tên dòng và tên file",
);
assert.match(
  existingRowSource,
  /return labels\.some\(\(label\) => attachmentKeyEquals\(attachedName, label\)\)/,
  "Dòng cố định cũng phải so tên file chính xác, không dùng phép chứa nhau",
);
assert.doesNotMatch(
  existingRowSource,
  /attachmentKeyMatches\(attachedName, label\)/,
  "Không được dùng substring để bỏ qua file ở dòng cố định",
);

console.log("attachment duplicate names: exact dynamic matching passed");

// LỖI THẬT (chứng thực giao dịch, tách giấy tờ có 2 căn cước): tệp "Căn cước công dân 2" lấy mất dòng trống
// "Căn cước công dân" mà engine vừa thêm cho tệp đang chờ đính lại → tệp kia thêm dòng trùng tên, cổng chặn chuyển
// bước. Dòng trống mang tên của thành phần mới KHÁC còn chờ đính thì chỉ tệp đó được dùng; dòng form tự thêm sẵn
// (bản dịch CTV) vẫn khớp chứa nhau.
{
  const start = content.indexOf("  function findEmptyAttachmentRowByComponent");
  const end = content.indexOf("\n  }\n", start) + 4;
  const ctx = {
    attachmentKeyEquals: context.attachmentKeyEquals,
    rows: [],
    findAttachmentRows() { return this.rows; },
    attachmentComponentName: (row) => row.name,
    rowHasAttachedFile: (row) => !!row.file,
    componentTextMatches(row, want) {
      const a = context.foldChoiceText(row.name);
      const b = context.foldChoiceText(want);
      return a === b || a.includes(b) || b.includes(a);
    },
  };
  vm.createContext(ctx);
  vm.runInContext(content.slice(start, end).replace("findAttachmentRows()", "this.findAttachmentRows()")
    + "\nthis.findEmpty = findEmptyAttachmentRowByComponent;", ctx);
  const cccdRow = { name: "Căn cước công dân" };
  ctx.rows = [cccdRow];
  assert.equal(ctx.findEmpty("Căn cước công dân 2", ["Căn cước công dân"]), null,
    "Dòng trống của tệp 'Căn cước công dân' đang chờ đính lại không được cho tệp '... 2'");
  assert.equal(ctx.findEmpty("Căn cước công dân", ["Căn cước công dân 2"]), cccdRow,
    "Đúng tên thì vẫn dùng lại dòng trống của chính mình");
  const presetRow = { name: "Bản dịch và giấy tờ, văn bản cần dịch." };
  ctx.rows = [{ name: presetRow.name, file: "a.pdf" }, presetRow];
  assert.equal(ctx.findEmpty("Bản dịch và giấy tờ, văn bản cần dịch. 2", []), presetRow,
    "Dòng form tự thêm sẵn vẫn khớp chứa nhau như cũ");
}
