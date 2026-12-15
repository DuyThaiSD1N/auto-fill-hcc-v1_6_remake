const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.join(__dirname, "..");
const read = (f) => fs.readFileSync(path.join(ROOT, f), "utf8");
const stripComments = (src) => src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");

test("content/page-snapshot.js nạp ĐẦU content script cổng (mọi frame) và có trong danh sách re-inject của popup", () => {
  const manifest = JSON.parse(read("manifest.json"));
  assert.equal(manifest.content_scripts[0].all_frames, true);
  assert.equal(manifest.content_scripts[0].js[0], "content/page-snapshot.js");
  assert.match(read("popup.js"), /files: \["content\/page-snapshot\.js", "api\/config\.js",/);
  assert.match(read("background.js"), /importScripts\("background\/form-snapshot\.js", "background\/page-snapshot\.js"\)/);
});

test("content: khoá tin nhắn frame riêng của Auto Fill, bỏ panel/bong bóng, chờ lớp phủ, báo đổi trang từ khung trên cùng", () => {
  const src = stripComments(read("content/page-snapshot.js"));
  assert.match(src, /__hccSnap: nonce/);
  assert.doesNotMatch(src, /__tlnd/);
  assert.match(src, /PANEL_ID = "autofill-hcc-panel"/);
  assert.match(src, /#\$\{PANEL_ID\}, #\$\{BUBBLE_ID\}/);
  assert.match(src, /\(msg\.settle \? settle\(\) : Promise\.resolve\(\)\)\s*\.then\(\(\) => captureTree\(msg\.nonce\)\)/);
  const ttl = Number(src.match(/NONCE_TTL_MS = (\d+)/)[1]);
  const max = Number(src.match(/SETTLE_MAX_MS = (\d+)/)[1]);
  assert.ok(ttl >= max + 10000);
  assert.match(src, /action: "pageSnapshotToast"/);
  assert.match(src, /if \(IS_TOP\) \{[\s\S]{0,800}action: "pageSnapshotStep"/);
  assert.match(src, /type === "password"[\s\S]{0,60}setAttribute\("value", ""\)/);
});

test("popup: báo mốc điền/đính sau MỌI đường trả kết quả của sendToContent, ghi cờ BE vào storage", () => {
  const src = stripComments(read("popup.js"));
  assert.equal((src.match(/if \(!res\?\.__messageError\) \{ notePageSnapshot\(tabId, payload, res\); return res; \}/g) || []).length, 2);
  assert.doesNotMatch(src, /if \(!res\?\.__messageError\) return res;/);
  assert.match(src, /autofill_page_snapshot: \{ enabled: ps\?\.enabled === true/);
});

const GZ = Buffer.from("x").toString("base64");

function loadBackground({ config = { enabled: true, maxPerDossier: 3 }, session = { dossierId: "d-1" }, status = 200,
  html = GZ, frameLog = [{ t: 1, src: "console", detail: "[AutoFill] x" }] } = {}) {
  const calls = { content: [], uploads: [] };
  const storage = {
    autofill_page_snapshot: config,
    autofill_session_7: session,
    autofill_submit_watch: { base: "https://be.test" },
    auth_tokens: { accessToken: "a", refreshToken: "r" },
  };
  const listeners = [];
  const chrome = {
    runtime: { getManifest: () => ({ version: "1.32" }), onMessage: { addListener: (f) => listeners.push(f) }, lastError: null },
    tabs: {
      onRemoved: { addListener() {} },
      sendMessage(tabId, msg, cb) {
        calls.content.push({ tabId, ...msg });
        cb({ ok: true, frames: [{ url: "https://dvc.gov.vn/a", html, steplog: frameLog }] });
      },
    },
    storage: { local: { get: async (keys) => Object.fromEntries(keys.map((k) => [k, storage[k]])) } },
  };
  const ctx = {
    chrome, console, setTimeout, clearTimeout, crypto: globalThis.crypto, TextEncoder, FormData, Blob, atob, Date, Math,
    JSON, Promise, Number, String, Array, Map, Set, Uint8Array,
    SUBMIT_WATCH_KEY: "autofill_submit_watch",
    refreshSubmitTokens: async () => null,
    fetchWithTimeout: async (url, init) => {
      calls.uploads.push({ url, meta: JSON.parse(init.body.get("meta")), frames: init.body.getAll("frame").length });
      return { status };
    },
  };
  vm.createContext(ctx);
  vm.runInContext(read("background/page-snapshot.js"), ctx);
  const send = (msg, tabId = 7) => listeners.forEach((f) => f(msg, { tab: tabId ? { id: tabId } : undefined }));
  const settle = () => new Promise((r) => setTimeout(r, 30));
  return { calls, send, settle, storage };
}

test("mốc điền: chụp tab, gửi theo mã hồ sơ, kèm kết quả engine + nhật ký frame", async () => {
  const b = loadBackground();
  b.send({ action: "pageSnapshotMark", tabId: 7, trigger: "fill", source: "fillFields", result: "{\"filled\":3}" }, 0);
  await b.settle();
  assert.equal(b.calls.content[0].action, "pageSnapshotCapture");
  assert.equal(b.calls.content[0].settle, true);
  const up = b.calls.uploads[0];
  assert.equal(up.url, "https://be.test/api/v1/dossiers/d-1/page-snapshots");
  assert.equal(up.meta.trigger, "fill");
  assert.equal(up.frames, 1);
  assert.ok(up.meta.steplog.some((s) => s.src === "panel" && s.action === "fillFields"));
  assert.ok(up.meta.steplog.some((s) => s.src === "console" && s.frame === 0));
});

test("BE tắt hoặc tab chưa có mã hồ sơ → không chụp", async () => {
  for (const opts of [{ config: { enabled: false } }, { config: null }, { session: {} }]) {
    const b = loadBackground(opts);
    b.send({ action: "pageSnapshotStep" });
    await b.settle();
    assert.equal(b.calls.content.length, 0);
  }
});

test("đổi trang trùng nội dung thì bỏ; toast chụp ngay không chờ lớp phủ", async () => {
  const b = loadBackground({ frameLog: [] });
  b.send({ action: "pageSnapshotStep" });
  b.send({ action: "pageSnapshotStep" });
  await b.settle();
  assert.equal(b.calls.uploads.length, 1);
  b.send({ action: "pageSnapshotToast", text: "Upload thất bại" });
  await b.settle();
  assert.equal(b.calls.content.at(-1).settle, false);
  assert.equal(b.calls.uploads.at(-1).meta.trigger, "toast");
  assert.ok(b.calls.uploads.at(-1).meta.steplog.some((s) => s.src === "toast"));
});

test("bấm nộp: chụp submit một lần mỗi cú bấm, sau đó chỉ nhận submitted; trang đi tiếp không gắn vào hồ sơ đã nộp", async () => {
  const b = loadBackground({ config: { enabled: true, maxPerDossier: 10 } });
  b.send({ action: "dossierSubmitClicked", clickId: "k1" });
  b.send({ action: "dossierSubmitClicked", clickId: "k1" });
  await b.settle();
  assert.deepEqual(b.calls.uploads.map((u) => u.meta.trigger), ["submit"]);
  b.storage.autofill_session_7 = { dossierId: "d-1", dossierSubmitted: true };
  b.send({ action: "pageSnapshotStep" });
  b.send({ action: "dossierSubmitSeen" });
  await b.settle();
  assert.deepEqual(b.calls.uploads.map((u) => u.meta.trigger), ["submit", "submitted"]);
});

test("BE trả 429/403 → thôi chụp hồ sơ đó", async () => {
  const b = loadBackground({ status: 429 });
  b.send({ action: "pageSnapshotMark", tabId: 7, trigger: "attach" }, 0);
  await b.settle();
  b.send({ action: "pageSnapshotMark", tabId: 7, trigger: "error" }, 0);
  await b.settle();
  assert.equal(b.calls.uploads.length, 1);
});
