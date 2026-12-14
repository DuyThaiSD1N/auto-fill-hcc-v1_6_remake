// Bản clone Auto Fill theo dõi ca sửa: theo-doi/theo-doi.js (lõi), theo-doi/recorder.js (background), theo-doi/panel-hook.js (panel).
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.join(__dirname, "..");
const read = (f) => fs.readFileSync(path.join(ROOT, f), "utf8");
const settle = (ms = 30) => new Promise((r) => setTimeout(r, ms));
const CODE = "at_job123ab.abcdefghijklmnopqrstuv";

function fakeChrome({ stored = {}, tab } = {}) {
  const store = { ...stored };
  const changed = new Set();
  const listeners = { message: [], updated: [], removed: [] };
  const chrome = {
    runtime: {
      lastError: undefined,
      onMessage: { addListener: (fn) => listeners.message.push(fn) },
      getManifest: () => ({ version: "1.32.2" }),
      sendMessage: (msg, cb) => { listeners.message.forEach((fn) => fn(msg, { tab })); cb?.(); },
    },
    storage: {
      local: {
        get: (keys, cb) => cb(Object.fromEntries(keys.map((k) => [k, store[k]]))),
        set: (obj) => {
          Object.assign(store, obj);
          for (const [k, v] of Object.entries(obj)) changed.forEach((fn) => fn({ [k]: { newValue: v } }, "local"));
        },
      },
      session: { get: async () => ({}), set: async () => {}, remove: async () => {} },
      onChanged: { addListener: (fn) => changed.add(fn) },
    },
    tabs: {
      get: async () => tab,
      query: async () => [tab],
      captureVisibleTab: async () => "data:image/jpeg;base64," + Buffer.from("anh").toString("base64"),
      onUpdated: { addListener: (fn) => listeners.updated.push(fn) },
      onRemoved: { addListener: (fn) => listeners.removed.push(fn) },
    },
    windows: { get: async () => ({ state: "normal" }) },
    scripting: {
      executeScript: async () => [
        { result: { url: "https://dichvucong.gov.vn/p/hs", html: "<html>trang</html>" } },
        { result: { url: "about:blank", html: "<html></html>" } },
      ],
    },
  };
  return { chrome, store, listeners };
}

function loadCore({ stored, tab, fetchImpl } = {}) {
  const fake = fakeChrome({ stored, tab });
  const posts = [];
  const ctx = {
    chrome: fake.chrome, console, setTimeout, clearTimeout, Blob, FormData, Response, CompressionStream, URL, Date, JSON, Promise,
    fetch: async (url, init) => {
      if (String(url).startsWith("data:")) return { blob: async () => new Blob([Buffer.from("anh")], { type: "image/jpeg" }) };
      posts.push({ url, init });
      return fetchImpl ? fetchImpl(url, init, posts.length) : { ok: true, status: 200 };
    },
  };
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(read("theo-doi/theo-doi.js"), ctx);
  return { ctx, TD: ctx.hccTheoDoi, posts, ...fake };
}

test("chỉ gửi khi bật và mã đúng dạng; gửi kèm mã ở header", async () => {
  const off = loadCore({ stored: { hcc_theo_doi: { on: true, code: "sai" } } });
  assert.equal(off.TD.active(), false);
  assert.equal(await off.TD.send(new FormData()), false);
  assert.equal(off.posts.length, 0);

  const on = loadCore({ stored: { hcc_theo_doi: { on: true, code: CODE, agent: "http://127.0.0.1:12118/" } } });
  assert.equal(on.TD.active(), true);
  assert.equal(await on.TD.send(new FormData()), true);
  assert.equal(on.posts[0].url, "http://127.0.0.1:12118/agent-api/watch/steps");
  assert.equal(on.posts[0].init.headers["X-Watch-Code"], CODE);
  assert.equal(on.TD.view().sent, 1);
});

test("quá cỡ thì bỏ bản chụp trang gửi lại; mã cũ / ca không còn thì tự tắt", async () => {
  const big = loadCore({
    stored: { hcc_theo_doi: { on: true, code: CODE } },
    fetchImpl: (_u, _i, n) => ({ ok: n > 1, status: n > 1 ? 200 : 413 }),
  });
  const form = new FormData();
  form.append("frame", new Blob(["x"]), "frame-0.html.gz");
  assert.equal(await big.TD.send(form), true);
  assert.equal(big.posts.length, 2);
  assert.equal(form.has("frame"), false);

  const gone = loadCore({ stored: { hcc_theo_doi: { on: true, code: CODE } }, fetchImpl: () => ({ ok: false, status: 401 }) });
  assert.equal(await gone.TD.send(new FormData()), false);
  assert.equal(gone.TD.active(), false);
  assert.match(gone.TD.view().lastError, /không đúng/);
  assert.equal(gone.store.hcc_theo_doi.on, false);
});

test("bật / tắt ở trang Cài đặt thì background biết ngay (storage.onChanged)", () => {
  const core = loadCore({ stored: { hcc_theo_doi: { on: false, code: CODE } } });
  assert.equal(core.TD.active(), false);
  core.chrome.storage.local.set({ hcc_theo_doi: { on: true, code: CODE } });
  assert.equal(core.TD.active(), true);
});

function loadRecorder({ on = true, tab = { id: 7, active: true, windowId: 1, url: "https://dichvucong.gov.vn/p/hs?ma=1", title: "Nộp hồ sơ" } } = {}) {
  const core = loadCore({ stored: { hcc_theo_doi: { on, code: CODE } }, tab });
  vm.runInContext(read("theo-doi/recorder.js"), core.ctx);
  const sent = [];
  core.TD.send = async (form) => { sent.push(form); return true; };
  const message = (msg, sender = { tab }) => core.listeners.message.forEach((fn) => fn(msg, sender));
  return { ...core, sent, message, tab };
}

test("bước từ panel: ghi thao tác, chụp ảnh tab + HTML khung cổng, bỏ query khỏi url", async () => {
  const rec = loadRecorder();
  rec.message({ action: "hccTheoDoi", entry: { src: "panel", action: "fillFields", detail: "12 ô" } });
  rec.message({ action: "hccTheoDoi", entry: { src: "panel", action: "fillFields:done", result: "filled 12" }, trigger: "fill" });
  await settle(80);
  assert.equal(rec.sent.length, 1);
  const form = rec.sent[0];
  const meta = JSON.parse(form.get("meta"));
  assert.equal(meta.trigger, "fill");
  assert.equal(meta.url, "https://dichvucong.gov.vn/p/hs");
  assert.equal(meta.page.title, "Nộp hồ sơ");
  assert.equal(meta.extVersion, "1.32.2");
  assert.deepEqual(meta.steplog.map((e) => e.action), ["fillFields", "fillFields:done"]);
  assert.ok(form.get("screenshot"));
  assert.equal(form.getAll("frame").length, 1);  // khung about:blank bị bỏ
});

test("tắt theo dõi / tab ngoài cổng / bước trùng dồn dập thì không gửi; lỗi luôn chụp", async () => {
  const off = loadRecorder({ on: false });
  off.message({ action: "hccTheoDoi", entry: { src: "panel" }, trigger: "fill" });
  await settle(60);
  assert.equal(off.sent.length, 0);

  const other = loadRecorder({ tab: { id: 8, active: true, windowId: 1, url: "https://example.com/" } });
  other.message({ action: "hccTheoDoi", trigger: "step" });
  await settle(60);
  assert.equal(other.sent.length, 0);

  const rec = loadRecorder();
  rec.message({ action: "hccTheoDoi", trigger: "step" });
  rec.message({ action: "hccTheoDoi", trigger: "step" });
  rec.message({ action: "hccTheoDoi", trigger: "error", entry: { src: "status", detail: "Không điền được" } });
  rec.message({ action: "hccTheoDoi", trigger: "error" });
  await settle(100);
  assert.deepEqual(rec.sent.map((f) => JSON.parse(f.get("meta")).trigger).sort(), ["error", "error", "step"]);
});

test("bấm nộp / cổng báo đã nộp và trang cổng tải xong đều thành bước", async () => {
  const rec = loadRecorder();
  rec.message({ action: "dossierSubmitClicked", ref: "HS-1" });
  await settle(60);
  rec.message({ action: "dossierSubmitSeen", ref: "HS-1" });
  await settle(60);
  rec.listeners.updated.forEach((fn) => fn(7, { status: "complete" }, rec.tab));
  await settle(60);
  const triggers = rec.sent.map((f) => JSON.parse(f.get("meta")).trigger);
  assert.deepEqual(triggers, ["submit", "submitted", "step"]);
  const last = JSON.parse(rec.sent[2].get("meta")).steplog.at(-1);
  assert.equal(last.action, "load");
  assert.equal(last.detail, "https://dichvucong.gov.vn/p/hs");
});

function loadPanel() {
  const reports = [];
  const status = { textContent: "" };
  const ctx = {
    console, setTimeout, URL, JSON, Promise, Date, location: { href: "chrome-extension://abc/popup.html" },
    document: { getElementById: (id) => (id === "status" ? status : null) },
    chrome: { runtime: { lastError: undefined, sendMessage: (msg, cb) => { reports.push(msg); cb?.(); } } },
  };
  ctx.globalThis = ctx;
  ctx.sendToContent = async (payload) => (payload.action === "fillFields" ? { ok: true, filled: ["a", "b"], notFound: ["c"] } : { ok: true });
  ctx.setStatus = (text, type) => { status.textContent = type === "err" ? `Lỗi: ${text}` : text; };
  ctx.fetch = async (url) => ({
    ok: true, status: 200,
    headers: { get: () => "application/json" },
    clone: () => ({ json: async () => ({ requestId: "req_abc123" }) }),
    url,
  });
  vm.createContext(ctx);
  vm.runInContext(read("theo-doi/panel-hook.js"), ctx);
  return { ctx, reports };
}

test("panel: lệnh điền báo trước / sau kèm kết quả, không chép giá trị ô", async () => {
  const { ctx, reports } = loadPanel();
  const res = await ctx.sendToContent({ action: "fillFields", fields: [{ name: "hoTen", value: "Nguyễn Văn A" }] });
  assert.equal(res.ok, true);
  assert.equal(reports.length, 2);
  assert.equal(reports[0].entry.action, "fillFields");
  assert.equal(reports[0].entry.detail, "1 ô");
  assert.equal(reports[0].trigger, undefined);
  assert.equal(reports[1].trigger, "fill");
  assert.match(reports[1].entry.result, /filled 2, notFound 1/);
  assert.ok(!JSON.stringify(reports).includes("Nguyễn Văn A"));
  await ctx.sendToContent({ action: "getFormKind" });  // lệnh đọc trang: không báo
  assert.equal(reports.length, 2);
});

test("panel: dòng lỗi thành bước error, lượt gọi backend ghi mã req + thời gian", async () => {
  const { ctx, reports } = loadPanel();
  ctx.setStatus("Đang xử lý");
  ctx.setStatus("hết thời gian chờ", "err");
  assert.deepEqual(reports.map((r) => r.trigger), [undefined, "error"]);
  assert.equal(reports[1].entry.detail, "Lỗi: hết thời gian chờ");

  await ctx.fetch("http://localhost:12105/api/v2/process", { method: "POST" });
  await settle();
  const backend = reports.at(-1).entry;
  assert.equal(backend.src, "backend");
  assert.equal(backend.action, "POST /api/v2/process");
  assert.equal(backend.detail, "req_abc123");
  assert.match(backend.result, /^HTTP 200 · /);

  const before = reports.length;
  await ctx.fetch("http://localhost:12105/api/v1/procedures");  // GET nhanh: không ghi
  await ctx.fetch("https://dichvucong.gov.vn/x", { method: "POST" });  // ngoài backend: không ghi
  await settle();
  assert.equal(reports.length, before);
});

test("nối đủ vào bản clone: background, manifest, panel, trang Cài đặt", () => {
  assert.match(read("background.js"), /importScripts\("theo-doi\/theo-doi\.js", "theo-doi\/recorder\.js"\)/);
  const manifest = JSON.parse(read("manifest.json"));
  assert.deepEqual(manifest.background.scripts.slice(1, 3), ["theo-doi/theo-doi.js", "theo-doi/recorder.js"]);
  assert.ok(manifest.host_permissions.includes("<all_urls>"));
  assert.match(manifest.name, /theo dõi ca sửa/);
  const popup = read("popup.html");
  assert.ok(popup.indexOf("theo-doi/panel-hook.js") > popup.indexOf('src="popup.js"'));
  const settings = read("settings.html");
  for (const id of ["theoDoiOn", "theoDoiCode", "theoDoiAgent", "theoDoiStatus"]) assert.ok(settings.includes(`id="${id}"`));
  assert.ok(settings.includes('src="theo-doi/theo-doi.js"'));
});
