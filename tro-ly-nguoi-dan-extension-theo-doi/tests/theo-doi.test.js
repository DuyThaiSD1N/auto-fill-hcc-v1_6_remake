// Bản clone theo dõi ca sửa: theo-doi/theo-doi.js + nhánh watch của lib/pageSnapshot.js.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.join(__dirname, "..");
const read = (f) => fs.readFileSync(path.join(ROOT, f), "utf8");
const settle = () => new Promise((r) => setTimeout(r, 40));
const CODE = "job123ab.abcdefghijklmnopqrstuv";
const status = (o) => `__event:page_status:${JSON.stringify({ url: "https://dichvucong.gov.vn/p/x", ...o })}`;

function loadSnap({ beEnabled = false, watchOn = true, conv = "c-1" } = {}) {
  const calls = { be: [], watch: [] };
  const ctx = {
    window: {}, console, setInterval: () => 0, setTimeout, clearTimeout, crypto: globalThis.crypto, TextEncoder,
    FormData, Blob, atob, URL, Date, Math, JSON, Promise,
  };
  vm.createContext(ctx);
  vm.runInContext(read("lib/pageSnapshot.js"), ctx);
  const api = {
    conversationId: conv,
    async sendPageSnapshot(convId, form) {
      calls.be.push({ convId, meta: JSON.parse(form.get("meta")) });
      return { ok: true, status: 200 };
    },
  };
  const jpeg = "data:image/jpeg;base64," + Buffer.from("anh").toString("base64");
  const snap = ctx.window.tlndCreatePageSnapshot({
    api,
    async sendToContent() {
      calls.dom = (calls.dom || 0) + 1;  // mỗi bước một DOM khác (bản trùng bị bỏ)
      return { ok: true, frames: [{ url: "https://dichvucong.gov.vn/p/x", html: Buffer.from(`gz${calls.dom}`).toString("base64"), steplog: [] }] };
    },
    getState: () => "filling",
    getConfig: () => ({ pageSnapshot: { enabled: beEnabled, maxPerConversation: 50 } }),
    extVersion: "1.22.3",
    kiosk: false,
    screen: {
      getTab: async () => ({ active: true, windowId: 1, url: "https://dichvucong.gov.vn/p/x" }),
      capture: async () => jpeg,
    },
    watch: {
      active: () => watchOn,
      async send(form) {
        calls.watch.push({ meta: JSON.parse(form.get("meta")), conv: form.get("conv"), shot: !!form.get("screenshot"),
          frames: form.getAll("frame").length });
      },
    },
  });
  return { snap, calls };
}

test("BE tắt bản chụp, theo dõi bật: vẫn chụp từng bước kèm ảnh, chỉ gửi về ca sửa", async () => {
  const { snap, calls } = loadSnap({ beEnabled: false });
  snap.onAsk(status({ wizardStep: 1 }));
  await settle();
  snap.onAsk(status({ wizardStep: 2 }));
  await new Promise((r) => setTimeout(r, 800));  // hai lần chụp ảnh cách nhau ít nhất 600 ms
  assert.equal(calls.be.length, 0);
  assert.equal(calls.watch.length, 2);
  assert.deepEqual(calls.watch.map((c) => c.meta.trigger), ["step", "step"]);
  assert.ok(calls.watch.every((c) => c.shot && c.frames === 1 && c.conv === "c-1"));
});

test("câu người dùng nói / gõ là một bước 'chat' có nhật ký, không gửi BE (BE không nhận mốc này)", async () => {
  const { snap, calls } = loadSnap({ beEnabled: true });
  snap.onAsk("điền lại ngày cấp giúp tôi");
  await settle();
  assert.equal(calls.be.length, 0);
  assert.equal(calls.watch.length, 1);
  assert.equal(calls.watch[0].meta.trigger, "chat");
  assert.ok(calls.watch[0].meta.steplog.some((s) => s.src === "user" && s.detail.includes("ngày cấp")));
});

test("BE bật + theo dõi bật: mốc thường đi cả hai nơi", async () => {
  const { snap, calls } = loadSnap({ beEnabled: true });
  snap.onAsk(status({ wizardStep: 4 }));
  await settle();
  assert.equal(calls.be.length, 1);
  assert.equal(calls.watch.length, 1);
});

test("chưa có hội thoại vẫn theo dõi được; tắt theo dõi thì như bản gốc", async () => {
  const a = loadSnap({ beEnabled: true, conv: "" });
  a.snap.onAsk(status({ wizardStep: 1 }));
  await settle();
  assert.equal(a.calls.be.length, 0);
  assert.equal(a.calls.watch.length, 1);
  const b = loadSnap({ beEnabled: false, watchOn: false });
  b.snap.onAsk(status({ wizardStep: 1 }));
  b.snap.onAsk("xin chào");
  await settle();
  assert.equal(b.calls.be.length + b.calls.watch.length, 0);
});

function loadWatch(responses) {
  const store = {};
  const posts = [];
  const ctx = {
    window: {}, console, document: { getElementById: () => null },
    chrome: {
      runtime: { lastError: undefined },
      storage: { local: { get: (keys, cb) => cb({ ...store }), set: (v) => Object.assign(store, v) } },
    },
    async fetch(url, init) {
      posts.push({ url, code: init.headers["X-Watch-Code"], frames: init.body.getAll("frame").length });
      const status = responses.shift() ?? 200;
      return { ok: status === 200, status };
    },
    FormData, Blob, Promise, String, Set,
  };
  vm.createContext(ctx);
  vm.runInContext(read("theo-doi/theo-doi.js"), ctx);
  return { w: ctx.window.tlndTheoDoi, posts, store };
}

function form() {
  const f = new FormData();
  f.append("meta", "{}");
  f.append("frame", new Blob(["x"]), "frame-0.html.gz");
  return f;
}

test("mã sai dạng thì không bật; gửi về đúng địa chỉ kèm mã; 413 thì gửi lại không DOM", async () => {
  const { w, posts, store } = loadWatch([413, 200]);
  w.save({ on: true, code: "sai" });
  assert.equal(w.active(), false);
  w.save({ on: true, code: CODE, agent: "http://localhost:12008/" });
  assert.equal(w.active(), true);
  assert.equal(store.tlnd_theo_doi.agent, "http://localhost:12008");
  await w.send(form());
  assert.deepEqual(posts.map((p) => [p.url, p.code, p.frames]), [
    ["http://localhost:12008/agent-api/watch/steps", CODE, 1],
    ["http://localhost:12008/agent-api/watch/steps", CODE, 0],
  ]);
  assert.equal(w.view().sent, 1);
});

test("mã đã cấp lại / ca không còn thì tự tắt theo dõi và báo", async () => {
  const { w } = loadWatch([401]);
  w.save({ on: true, code: CODE });
  await w.send(form());
  assert.equal(w.active(), false);
  assert.match(w.view().lastError, /Mã theo dõi/);
});

test("sidebar nạp theo-doi trước pageSnapshot, truyền watch, manifest có <all_urls> để chụp ảnh không cần bấm biểu tượng", () => {
  const html = read("sidebar.html");
  assert.ok(html.indexOf('src="theo-doi/theo-doi.js"') > 0 && html.indexOf('src="theo-doi/theo-doi.js"') < html.indexOf('src="lib/pageSnapshot.js"'));
  assert.match(read("sidebar.js"), /watch: window\.tlndTheoDoi \|\| null/);
  const manifest = JSON.parse(read("manifest.json"));
  assert.ok(manifest.host_permissions.includes("<all_urls>"));
  assert.match(manifest.name, /theo dõi/);
});
