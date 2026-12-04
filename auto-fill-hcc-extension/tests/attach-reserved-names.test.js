// Lỗi thật (04/12/2026, đăng ký lại khai sinh 1.004884, cổng Bộ Tư pháp): đoạn tính "tên thành phần mới của tệp
// khác" viết inline trong attachFilesByPlan quên lấy otherIndex trong filter → ReferenceError khi kế hoạch có từ 2 mục
// "thêm thành phần" trở lên. Lỗi bị catch thành "Không mở được dòng hồ sơ" cho MỌI tệp → panel báo 5/5 tệp "Chưa tìm
// thấy mục phù hợp trên cổng", trang không đổi gì. Chạy THẬT hàm của content.js trong vm, helper DOM thay bằng bản giả.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const src = fs.readFileSync(path.join(__dirname, "..", "content.js"), "utf8");

function slice(from, to) {
  const start = src.indexOf(from);
  const end = src.indexOf(to, start + 1);
  assert.ok(start >= 0 && end > start, `không cắt được đoạn ${from} → ${to}`);
  return src.slice(start, end);
}

function load({ onPage = [] } = {}) {
  const calls = [];
  const ctx = {
    payloadForPlanItem: (files, item, index) => {
      calls.push({ fileName: item.fileName, index });
      return files[item.fileIndex] || files[index] || null;
    },
    // Tệp có tên trong onPage coi như đã nằm sẵn trên một dòng của trang.
    findExistingAttachedRowForPlanItem: (item, payload) =>
      (payload && onPage.includes(item.fileName) ? { row: item.fileName } : null),
  };
  vm.createContext(ctx);
  vm.runInContext(
    slice("function reservedNewComponentNames", "\n  async function rowForPlanItem")
      + "\nthis.reservedNewComponentNames = reservedNewComponentNames;",
    ctx,
  );
  return { fn: ctx.reservedNewComponentNames, calls };
}

// Kế hoạch đúng như BE trả cho hồ sơ gặp lỗi (đã qua normalizeAttachmentPlan: dòng có sẵn lên trước).
const files = ["bhyt.pdf", "cccd.pdf", "uy-quyen.pdf", "the-hoi-vien.pdf", "trich-luc-khai-tu.pdf"].map((name) => ({ name }));
const plan = [
  { fileIndex: 1, fileName: "cccd.pdf", target: "existing", componentIndex: 3, componentName: "+ Trường hợp người yêu cầu không có giấy tờ…" },
  { fileIndex: 2, fileName: "uy-quyen.pdf", target: "existing", componentIndex: 5, componentName: "- Văn bản ủy quyền…" },
  { fileIndex: 0, fileName: "bhyt.pdf", target: "new", needsAddComponent: true, componentName: "Thẻ bảo hiểm y tế" },
  { fileIndex: 3, fileName: "the-hoi-vien.pdf", target: "new", needsAddComponent: true, componentName: "Thẻ hội viên Hội người cao tuổi" },
  { fileIndex: 4, fileName: "trich-luc-khai-tu.pdf", target: "new", needsAddComponent: true, componentName: "Trích lục khai tử" },
];

test("kế hoạch có nhiều mục thêm thành phần không văng lỗi, trả đủ tên của tệp khác", () => {
  const { fn } = load();
  assert.deepEqual([...fn(plan, plan[0], files)], [
    "Thẻ bảo hiểm y tế", "Thẻ hội viên Hội người cao tuổi", "Trích lục khai tử",
  ]);
  // Mục đang đính không tự giữ chỗ tên của chính nó.
  assert.deepEqual([...fn(plan, plan[2], files)], ["Thẻ hội viên Hội người cao tuổi", "Trích lục khai tử"]);
});

test("đối chiếu tệp đã lên trang theo đúng vị trí của mục khác trong kế hoạch", () => {
  const { fn, calls } = load({ onPage: ["the-hoi-vien.pdf"] });
  assert.deepEqual([...fn(plan, plan[0], files)], ["Thẻ bảo hiểm y tế", "Trích lục khai tử"]);
  assert.deepEqual(calls.map((c) => c.index), [2, 3, 4]);
});

test("dòng có sẵn (target existing) không giữ chỗ tên", () => {
  const { fn } = load();
  const onlyExisting = plan.slice(0, 2);
  assert.deepEqual([...fn(onlyExisting, onlyExisting[0], files)], []);
});

test("attachFilesByPlan gọi hàm riêng, không viết lại bản inline", () => {
  const loop = slice("async function attachFilesByPlan", "\n  async function attachFilesToRequiredCopyCertification");
  assert.match(loop, /rowForPlanItem\(item, reservedNewComponentNames\(plannedAttachments, item, payloadFiles\)\)/);
  assert.doesNotMatch(loop, /otherIndex/);
});
