// 2.001583 Đăng ký thành lập công ty TNHH một thành viên (cổng dangkyquamang, loại hình LLC1): trang "Thông tin về chủ sở
// hữu" trong máy điền khối dữ liệu; đính kèm theo từng dòng (rowPlan) — một tệp gộp cả bộ lên nhiều loại tài liệu, tệp
// trùng không tải. Dữ liệu giả.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const strip = (src) => src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const read = (name) => strip(fs.readFileSync(path.join(__dirname, "..", name), "utf8"));
const enterprise = read("content/procedures/enterprise-registration.js");
const engine = read("content/procedures/business-registration.js");

function extract(src, name) {
  const start = src.search(new RegExp(`function ${name}\\(`));
  assert.ok(start >= 0, `thiếu ${name}`);
  let depth = 0;
  for (let i = src.indexOf("{", start); i < src.length; i++) {
    if (src[i] === "{") depth++;
    else if (src[i] === "}" && --depth === 0) return src.slice(start, i + 1);
  }
  throw new Error(`không tách được ${name}`);
}

function block(src, head) {
  const start = src.indexOf(head);
  assert.ok(start >= 0, `thiếu ${head}`);
  let depth = 0;
  for (let i = src.indexOf("{", start); i < src.length; i++) {
    if (src[i] === "{") depth++;
    else if (src[i] === "}" && --depth === 0) return src.slice(start, i + 1);
  }
  throw new Error(`không tách được ${head}`);
}

test("máy điền khối dữ liệu có trang Thông tin về chủ sở hữu (OWN_PCtl) đứng sau ngành nghề", () => {
  const spec = block(enterprise, '"thong-tin-chu-so-huu": {');
  assert.match(spec, /path: "information_of_owner\.aspx"/);
  assert.match(spec, /probe: '\[name\^="ctl00\$C\$OWN_PCtl"\]'/);
  assert.match(spec, /save: "ctl00\$C\$btnSave"/);
  const order = ["\"nganh-nghe-kinh-doanh\": {", "\"thong-tin-chu-so-huu\": {", "\"ten-doanh-nghiep\": {"]
    .map((head) => enterprise.indexOf(head));
  assert.deepStrictEqual([...order].sort((a, b) => a - b), order);
  // Nhãn phụ của mục menu chỉ khớp đúng hệt (không vơ "Danh sách người đại diện của tổ chức").
  assert.match(enterprise, /menuLabels: \["Danh sách người đại diện"\]/);
  assert.match(enterprise, /\|\| \(spec\.menuLabels \|\| \[\]\)\.map\(findMenuLinkExact\)\.find\(Boolean\) \|\| null;/);
  assert.match(extract(enterprise, "findMenuLinkExact"), /fold\(link\.textContent\) === wanted/);
});

function startAttach() {
  const saved = [];
  const ATTACH_TYPE = vm.runInNewContext(`(${block(engine, "const ATTACH_TYPE = {").replace(/^const ATTACH_TYPE = /, "")})`);
  const ctx = { ATTACH_TYPE, setAttachAllState: async (st) => { saved.push(st); }, Number };
  vm.createContext(ctx);
  vm.runInContext(`async ${extract(engine, "startAttachAllBusiness")}`, ctx);
  return { run: (...args) => ctx.startAttachAllBusiness(...args), saved, ATTACH_TYPE };
}

test("loại tài liệu của cổng bản một thành viên khai đúng nhãn dropdown", () => {
  const { ATTACH_TYPE } = startAttach();
  assert.strictEqual(ATTACH_TYPE.DN_CPID.label, "Bản sao Giấy tờ pháp lý cá nhân");
  assert.strictEqual(ATTACH_TYPE.DN_AUTH.label, "Văn bản ủy quyền cho người đại diện làm thủ tục ĐKDN");
  assert.strictEqual(ATTACH_TYPE.ENTREGFRM.label, "Giấy đề nghị đăng ký doanh nghiệp");
  assert.strictEqual(ATTACH_TYPE.CHARTER.label, "Điều lệ công ty");
});

test("rowPlan: tệp gộp lên ba dòng, tệp lẻ trùng không tải; không cờ thì mỗi tệp một loại như cũ", async () => {
  const files = [{ name: "gop.pdf" }, { name: "mau2.pdf" }, { name: "cccd.jpg" }];
  const rows = [
    { fileIndex: 0, category: "ENTREGFRM", documentName: "Giấy đề nghị đăng ký doanh nghiệp", rowPlan: true },
    { fileIndex: 0, category: "CHARTER", documentName: "Điều lệ công ty", rowPlan: true },
    { fileIndex: 0, category: "OTHERS", documentName: "Danh sách chủ sở hữu hưởng lợi", rowPlan: true },
    { fileIndex: 2, category: "DN_CPID", documentName: "Căn cước", rowPlan: true },
  ];
  const a = startAttach();
  await a.run(files, rows, {}, {});
  const st = a.saved[0];
  assert.deepStrictEqual(st.files.map((f) => f.name), ["gop.pdf", "gop.pdf", "gop.pdf", "cccd.jpg"]);
  assert.deepStrictEqual(st.plan.map((p) => [p.fileIndex, p.category, p.documentName]), [
    [0, "ENTREGFRM", "Giấy đề nghị đăng ký doanh nghiệp"], [0, "CHARTER", "Điều lệ công ty"],
    [0, "OTHERS", "Danh sách chủ sở hữu hưởng lợi"], [2, "DN_CPID", "Căn cước"],
  ]);
  assert.deepStrictEqual([...st.declareTypes], ["ENTREGFRM", "CHARTER", "OTHERS", "DN_CPID"]);

  const b = startAttach();
  await b.run(files, rows.map(({ rowPlan, ...rest }) => rest), {}, {});
  assert.deepStrictEqual(b.saved[0].files.map((f) => f.name), ["gop.pdf", "mau2.pdf", "cccd.jpg"]);
  assert.deepStrictEqual(b.saved[0].plan.map((p) => p.category), ["ENTREGFRM", "OTHERS", "DN_CPID"]);
});
