const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.join(__dirname, "..");
const read = (f) => fs.readFileSync(path.join(ROOT, f), "utf8");
const stripComments = (src) => src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");

test("content/page-snapshot.js nạp ĐẦU danh sách content script của cổng, mọi frame", () => {
  const manifest = JSON.parse(read("manifest.json"));
  const main = manifest.content_scripts.find((c) => c.js.includes("content/fill-core.js"));
  assert.equal(main.all_frames, true);
  assert.equal(main.js[0], "content/page-snapshot.js");
});

test("sidebar nạp lib/pageSnapshot.js trước sidebar.js, khai capability, hook ask + sendToContent", () => {
  const html = read("sidebar.html");
  assert.ok(html.indexOf("<script src=\"lib/pageSnapshot.js\">") > 0
    && html.indexOf("<script src=\"lib/pageSnapshot.js\">") < html.indexOf("<script src=\"sidebar.js\">"));
  const src = stripComments(read("sidebar.js"));
  assert.match(src, /supportsPageSnapshot:\s*true/);
  assert.match(src, /async function ask\([^)]*\)\s*\{[\s\S]{0,600}pageSnapshot\.onAsk\(message\)/);
  assert.match(src, /if \(work\) pageSnapshot\.logAction\(payload, res\)/);
  assert.match(read("api/client.js"), /sendPageSnapshot\(convId, form\)[\s\S]{0,200}\/page-snapshots/);
});

test("không thêm API chrome.* mới (kiosk): lib không gọi chrome, content chỉ dùng onMessage có sẵn", () => {
  assert.doesNotMatch(stripComments(read("lib/pageSnapshot.js")), /chrome\./);
  const calls = stripComments(read("content/page-snapshot.js")).match(/chrome\.[\w.]+/g) || [];
  assert.deepEqual([...new Set(calls)], ["chrome.runtime.onMessage.addListener"]);
});

test("frame con chỉ trả DOM qua MessageChannel khi mã chụp đến từ lệnh của extension", () => {
  const src = stripComments(read("content/page-snapshot.js"));
  assert.match(src, /e\.source !== window\.parent/);
  assert.match(src, /nonceKnown\(nonce\)/);
  assert.match(src, /new MessageChannel\(\)/);
  assert.match(src, /type === "password"[\s\S]{0,60}setAttribute\("value", ""\)/);
});

function loadUploader({ enabled = true, frames, uploadStatus = 200 } = {}) {
  const calls = { content: [], uploads: [] };
  const ctx = {
    window: {}, console, setInterval: () => 0, crypto: globalThis.crypto, TextEncoder, FormData, Blob, atob, URL,
    Date, Math, JSON, Promise,
  };
  vm.createContext(ctx);
  vm.runInContext(read("lib/pageSnapshot.js"), ctx);
  const api = {
    conversationId: "c-1",
    async sendPageSnapshot(convId, form) {
      calls.uploads.push({ convId, meta: JSON.parse(form.get("meta")), frames: form.getAll("frame").length });
      return { ok: uploadStatus === 200, status: uploadStatus };
    },
  };
  const snap = ctx.window.tlndCreatePageSnapshot({
    api,
    async sendToContent(payload) {
      calls.content.push(payload);
      return { ok: true, frames: frames || [{ url: "https://dichvucong.gov.vn/p/x", html: Buffer.from("gz").toString("base64"), steplog: [] }] };
    },
    getState: () => "attaching",
    getConfig: () => ({ pageSnapshot: { enabled, maxPerConversation: 2 } }),
    extVersion: "1.21.17",
    kiosk: false,
  });
  return { snap, calls };
}

const settle = () => new Promise((r) => setTimeout(r, 30));
const status = (o) => `__event:page_status:${JSON.stringify({ url: "https://dichvucong.gov.vn/p/x", ...o })}`;

test("chụp khi sang bước trang mới, bỏ bản trùng, gắn mốc lỗi theo báo cáo điền/đính", async () => {
  const { snap, calls } = loadUploader();
  snap.onAsk(status({ wizardStep: 3 }));
  snap.onAsk(status({ wizardStep: 3 }));
  await settle();
  assert.equal(calls.uploads.length, 1);
  assert.equal(calls.uploads[0].meta.trigger, "step");
  assert.equal(calls.uploads[0].meta.page.wizardStep, 3);
  assert.match(calls.content[0].nonce, /^[a-z0-9]{8,}$/);
  snap.onAsk(`__action:attach_report:${JSON.stringify({ attached: 0, errors: ["x"] })}`);
  await settle();
  assert.equal(calls.uploads[1].meta.trigger, "error");
  assert.equal(calls.uploads[1].meta.seq, 1);
});

test("không chụp khi BE chưa bật; dừng khi đủ trần hoặc BE trả 429", async () => {
  const off = loadUploader({ enabled: false });
  off.snap.onAsk(status({ wizardStep: 1 }));
  off.snap.onAsk("__event:pipeline_error");
  await settle();
  assert.equal(off.calls.content.length, 0);

  const capped = loadUploader({ uploadStatus: 429 });
  capped.snap.onAsk("__event:pipeline_error");
  await settle();
  capped.snap.onAsk("__event:pipeline_error");
  await settle();
  assert.equal(capped.calls.uploads.length, 1);
});

test("nhật ký lệnh thao tác của sidebar đi kèm bản chụp kế tiếp, xếp theo giờ cùng nhật ký frame", async () => {
  const { snap, calls } = loadUploader({
    frames: [{ url: "https://a.gov.vn/", html: "", steplog: [{ t: 5, src: "console", detail: "[TLND-Attach] x" }] }],
  });
  snap.logAction({ action: "attachFilesByPlan" }, { attached: 1 });
  snap.onAsk(`__action:fill_report:${JSON.stringify({ filled: 3, notFound: [], errors: [] })}`);
  await settle();
  const meta = calls.uploads[0].meta;
  assert.equal(meta.trigger, "fill");
  assert.deepEqual(meta.steplog.map((s) => s.src), ["console", "sidebar"]);
  assert.equal(meta.steplog[0].frame, 0);
  assert.equal(meta.steplog[1].action, "attachFilesByPlan");
});
