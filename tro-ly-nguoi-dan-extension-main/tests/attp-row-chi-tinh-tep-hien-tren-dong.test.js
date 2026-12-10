// Đính kèm bảng-checkbox "attp-row": gắn được tệp vào ô chưa phải là cổng đã nhận (cổng MAE từng không tải lên
// mà dòng vẫn tích, panel báo "đã đính 1/1"). Chỉ tệp có tên hiện trên dòng mới tính là đã đính.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const source = fs.readFileSync(path.join(__dirname, "..", "content/attach-core.js"), "utf8");
const start = source.indexOf("async function attachFilesByAttpRow");
const body = source.slice(start, source.indexOf('method: "attp-row"', start))
  .replace(/\/\/.*$/gm, "");

test("attp-row chỉ báo đã đính khi tên tệp hiện trên dòng", () => {
  assert.ok(start > 0);
  const setAt = body.indexOf("setFilesOnInput(input, files");
  const checkAt = body.indexOf("attpRowHasDoc(r, item, payload)");
  assert.ok(setAt > 0 && checkAt > setAt, "sau khi gắn tệp phải kiểm tên tệp trên dòng");
  assert.doesNotMatch(body, /if \(ok\) fileNames\.push/, "không còn tính đã đính chỉ vì gắn được vào ô");
  assert.match(body, /fileNames\.push\(\.\.\.landed\.map/);
  assert.match(body, /Cổng chưa nhận tệp/);
});
