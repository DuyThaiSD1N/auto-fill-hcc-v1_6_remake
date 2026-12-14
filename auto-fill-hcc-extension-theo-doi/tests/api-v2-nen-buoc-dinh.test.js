// Bước đính chỉ gửi bản nén khi thủ tục có cờ attachCompress (popup truyền compressUpload); không cờ → bản gốc.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { Blob } = require("node:buffer");

const endpointSource = fs.readFileSync(path.join(__dirname, "..", "api", "endpoints.js"), "utf8");

class TestFormData {
  constructor() { this.items = []; }
  append(name, value, filename) { this.items.push({ name, value, filename }); }
  get(name) { return this.items.find((item) => item.name === name)?.value ?? null; }
  getAll(name) { return this.items.filter((item) => item.name === name).map((item) => item.value); }
}

const calls = [];
const NenTep = {
  // PDF nén vẫn là PDF; ảnh PNG nén ra JPEG (đổi loại).
  forUpload: async (blob) => new Blob([`nen:${await blob.text()}`], {
    type: blob.type === "image/png" ? "image/jpeg" : blob.type,
  }),
  tenTep: (name, blob) => (blob.type === "image/jpeg" ? name.replace(/\.\w+$/, ".jpg") : name),
};
const sandbox = {
  Blob, FormData: TestFormData, Uint8Array, Array, JSON, console, decodeURIComponent, NenTep,
  crypto: globalThis.crypto,
  atob: (value) => Buffer.from(value, "base64").toString("binary"),
  chrome: { runtime: { getManifest: () => ({ version: "9.9.9" }) } },
  apiJson: async (requestPath, options) => {
    calls.push(options.body);
    return { fileRefs: true };
  },
};
vm.runInNewContext(`${endpointSource}\nglobalThis.testApi = api;`, sandbox);

const toFile = (name, type, text) => ({
  name, type, role: "doc", dataUrl: `data:${type};base64,${Buffer.from(text).toString("base64")}`,
});
const meta = (form) => JSON.parse(form.get("fileMetadata"));
const sentText = (form) => Promise.all(form.getAll("files").map((blob) => blob.text()));

(async () => {
  const pdf = toFile("to-khai.pdf", "application/pdf", "goc");

  // Không cờ: bước đính gửi bản gốc như trước.
  await sandbox.testApi.attachmentPlan({ procedure: "x", options: {}, files: [pdf] });
  assert.deepEqual(await sentText(calls[0]), ["goc"]);

  // Có cờ: gửi bản nén.
  await sandbox.testApi.attachmentPlan({ procedure: "x", options: {}, files: [pdf], compressUpload: true });
  assert.deepEqual(await sentText(calls[1]), ["nen:goc"]);
  assert.equal(meta(calls[1])[0].name, "to-khai.pdf");
  // Cờ chỉ dùng ở extension, không lọt vào options gửi BE.
  assert.equal("compressUpload" in JSON.parse(calls[1].get("options")), false);

  // Lượt sau cùng tệp: bản nén giống hệt → BE đã có, chỉ gửi mã.
  await sandbox.testApi.attachmentPlan({ procedure: "x", options: {}, files: [pdf], compressUpload: true });
  assert.ok(meta(calls[2])[0].stored);
  assert.equal(calls[2].getAll("files").length, 0);

  // Ảnh không đổi được sang PDF: bản nén đổi loại (PNG → JPEG) → bước đính gửi bản gốc, giữ tên.
  const png = toFile("anh.png", "image/png", "anh");
  await sandbox.testApi.attachmentPlan({ procedure: "x", options: {}, files: [png], compressUpload: true });
  assert.deepEqual(await sentText(calls[3]), ["anh"]);
  assert.equal(meta(calls[3])[0].name, "anh.png");

  console.log("api v2 nén bước đính: có cờ gửi bản nén, không cờ / đổi loại gửi bản gốc");
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
