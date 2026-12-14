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

test("không thêm API chrome.* mới (kiosk): lib không gọi chrome, content chỉ dùng onMessage/sendMessage có sẵn", () => {
  assert.doesNotMatch(stripComments(read("lib/pageSnapshot.js")), /chrome\./);
  const calls = stripComments(read("content/page-snapshot.js")).match(/chrome\.[\w.]+/g) || [];
  assert.deepEqual([...new Set(calls)].sort(),
    ["chrome.runtime.lastError", "chrome.runtime.onMessage.addListener", "chrome.runtime.sendMessage"]);
  // sendMessage từ content đã có sẵn (báo cú bấm nộp) — toast đi cùng đường, không phải API mới.
  assert.match(stripComments(read("content.js")), /chrome\.runtime\.sendMessage\(click/);
});

test("toast: content chỉ canh sau lệnh chụp đầu tiên, bỏ qua panel trợ lý; sidebar chỉ nhận toast của tab mình", () => {
  const src = stripComments(read("content/page-snapshot.js"));
  assert.match(src, /rememberNonce\(msg\.nonce\);\s*watchToasts\(\);/);
  assert.match(src, /el\.closest\(`#\$\{PANEL_ID\}`\)/);
  assert.match(src, /__tlnd: "pageToast"/);
  const sidebar = stripComments(read("sidebar.js"));
  assert.match(sidebar, /msg\?\.__tlnd === "pageToast"[\s\S]{0,200}String\(sender\?\.tab\?\.id \|\| ""\) === String\(TAB_ID\)\) pageSnapshot\.onToast\(msg\.text\)/);
});

test("frame con chỉ trả DOM qua MessageChannel khi mã chụp đến từ lệnh của extension", () => {
  const src = stripComments(read("content/page-snapshot.js"));
  assert.match(src, /e\.source !== window\.parent/);
  assert.match(src, /nonceKnown\(nonce\)/);
  assert.match(src, /new MessageChannel\(\)/);
  assert.match(src, /type === "password"[\s\S]{0,60}setAttribute\("value", ""\)/);
});

test("chụp sau khi lớp phủ đang xử lý của cổng tắt: chỉ lớp fixed che quá nửa màn, có trần chờ, mã chụp sống lâu hơn trần", () => {
  const src = stripComments(read("content/page-snapshot.js"));
  assert.match(src, /\(msg\.settle \? settle\(\) : Promise\.resolve\(\)\)\s*\.then\(\(\) => captureTree\(msg\.nonce\)\)/);
  assert.match(src, /position !== "fixed"[\s\S]{0,120}r\.width >= vw \* 0\.5 && r\.height >= vh \* 0\.5/);
  const ttl = Number(src.match(/NONCE_TTL_MS = (\d+)/)[1]);
  const max = Number(src.match(/SETTLE_MAX_MS = (\d+)/)[1]);
  assert.ok(ttl >= max + 10000, "frame con phải còn nhận mã chụp sau khi khung chính chờ hết trần");
});

function loadUploader({ enabled = true, frames, uploadStatus = 200, max = 2, screenshot, screen } = {}) {
  const calls = { content: [], uploads: [] };
  const ctx = {
    window: {}, console, setInterval: () => 0, setTimeout, clearTimeout, crypto: globalThis.crypto, TextEncoder,
    FormData, Blob, atob, URL, Date, Math, JSON, Promise,
  };
  vm.createContext(ctx);
  vm.runInContext(read("lib/pageSnapshot.js"), ctx);
  const api = {
    conversationId: "c-1",
    async sendPageSnapshot(convId, form) {
      const shot = form.get("screenshot");
      calls.uploads.push({ convId, meta: JSON.parse(form.get("meta")), frames: form.getAll("frame").length,
        shot: shot ? { type: shot.type, name: shot.name, size: shot.size } : null });
      return { ok: uploadStatus === 200, status: uploadStatus };
    },
  };
  const snap = ctx.window.tlndCreatePageSnapshot({
    api,
    async sendToContent(payload) {
      calls.content.push({ ...payload, tabsAtCall: calls.tabs || 0 });
      if (calls.order) calls.order.push("dom");
      return { ok: true, frames: frames || [{ url: "https://dichvucong.gov.vn/p/x", html: Buffer.from("gz").toString("base64"), steplog: [] }] };
    },
    getState: () => "attaching",
    getConfig: () => ({ pageSnapshot: { enabled, maxPerConversation: max, ...(screenshot === undefined ? {} : { screenshot }) } }),
    extVersion: "1.21.17",
    kiosk: false,
    screen: screen ? screen(calls) : undefined,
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
  assert.equal(calls.content[0].settle, true, "mốc thường chờ cổng tải xong");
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

test("toast mới: chụp mốc toast kèm câu toast trong nhật ký, tối đa 15 lần mỗi phiên, không chụp khi BE tắt", async () => {
  const { snap, calls } = loadUploader({ max: 100,
    frames: [{ url: "https://a.gov.vn/", html: "", steplog: [] }] });
  snap.onToast("Tệp vượt quá dung lượng cho phép");
  await settle();
  assert.equal(calls.uploads[0].meta.trigger, "toast");
  assert.equal(calls.content[0].settle, false, "toast chỉ sống vài giây → chụp ngay");
  assert.deepEqual(calls.uploads[0].meta.steplog.map((s) => [s.src, s.detail]), [["toast", "Tệp vượt quá dung lượng cho phép"]]);
  for (let i = 0; i < 20; i += 1) snap.onToast(`toast ${i}`);
  await settle();
  assert.equal(calls.uploads.filter((u) => u.meta.trigger === "toast").length, 15);

  const off = loadUploader({ enabled: false });
  off.snap.onToast("x");
  await settle();
  assert.equal(off.calls.content.length, 0);
});

test("cổng báo nộp thành công: chụp mốc submitted sau mốc submit, kể cả khi trang chưa đổi", async () => {
  const { snap, calls } = loadUploader();
  snap.onAsk(`__event:submit_clicked:${JSON.stringify({ text: "Nộp hồ sơ" })}`);
  snap.onAsk(`__event:submitted:${JSON.stringify({ tab_id: 7 })}`);
  await settle();
  assert.deepEqual(calls.uploads.map((u) => u.meta.trigger), ["submit", "submitted"]);
});

// Ảnh màn hình giả: dataURL JPEG đủ `size` byte (đầu FF D8 FF như JPEG thật).
const jpegUrl = (size = 64) => `data:image/jpeg;base64,${Buffer.concat([Buffer.from([0xff, 0xd8, 0xff]), Buffer.alloc(size - 3)]).toString("base64")}`;

// screen giả: getTab trả lần lượt các tab trong `tabs` (hết thì giữ tab cuối), capture trả lần lượt `shots`.
function fakeScreen({ tabs = [{ id: 7, active: true, windowId: 2, url: "https://dichvucong.gov.vn/p/x" }], shots = [jpegUrl()] } = {}) {
  return (calls) => {
    calls.order = [];
    calls.tabs = 0;
    calls.captures = [];
    return {
      async getTab() {
        const tab = tabs[Math.min(calls.tabs, tabs.length - 1)];
        calls.tabs += 1;
        return tab;
      },
      async capture(windowId, quality) {
        calls.captures.push({ windowId, quality, at: Date.now() });
        calls.order.push("shot");
        const shot = shots[Math.min(calls.captures.length - 1, shots.length - 1)];
        if (shot instanceof Error) throw shot;
        return shot;
      },
    };
  };
}

test("ảnh màn hình: tab cổng đang hiện → gửi kèm phần screenshot JPEG (chất lượng 60), chụp sau khi DOM xong", async () => {
  const { snap, calls } = loadUploader({ screenshot: true, screen: fakeScreen() });
  snap.onAsk("__event:pipeline_error");
  await settle();
  assert.equal(calls.uploads.length, 1);
  assert.deepEqual(calls.uploads[0].shot, { type: "image/jpeg", name: "screenshot.jpg", size: 64 });
  assert.deepEqual(calls.captures.map((c) => [c.windowId, c.quality]), [[2, 60]]);
  assert.deepEqual(calls.order, ["dom", "shot"], "mốc thường: chờ cổng tải xong rồi mới chụp ảnh cho khớp DOM");
  assert.equal(calls.content[0].tabsAtCall, 0);
});

test("ảnh màn hình: toast chụp ảnh ngay, không chờ DOM", async () => {
  const { snap, calls } = loadUploader({ screenshot: true, screen: fakeScreen() });
  snap.onToast("Đã lưu");
  await settle();
  assert.equal(calls.content[0].tabsAtCall, 1, "toast: bắt đầu chụp ảnh trước khi xin DOM");
  assert.equal(calls.content[0].settle, false);
  assert.ok(calls.uploads[0].shot);
});

test("ảnh màn hình: tab cổng không phải tab đang hiện / bị ẩn / chuyển tab giữa chừng → bỏ ảnh, vẫn gửi DOM", async () => {
  const cases = [
    [{ id: 7, active: false, windowId: 2 }],
    [{ id: 7, active: true, windowId: 2, hidden: true }],
    [{ id: 7, active: true, windowId: 2, discarded: true }],
    [{ id: 7, active: true, windowId: 2 }, { id: 7, active: false, windowId: 2 }],
    [{ id: 7, active: true, windowId: 2 }, { id: 7, active: true, windowId: 3 }],
    [null],
  ];
  for (const tabs of cases) {
    const { snap, calls } = loadUploader({ screenshot: true, screen: fakeScreen({ tabs }) });
    snap.onAsk("__event:pipeline_error");
    await settle();
    assert.equal(calls.uploads.length, 1, JSON.stringify(tabs));
    assert.equal(calls.uploads[0].frames, 1);
    assert.equal(calls.uploads[0].shot, null, JSON.stringify(tabs));
    if (tabs.length === 1) assert.equal(calls.captures.length, 0, "tab không hiện thì không gọi API chụp");
  }
});

test("ảnh màn hình: BE tắt cờ screenshot (hoặc BE cũ không gửi cờ) → không đụng API chụp", async () => {
  for (const screenshot of [false, undefined]) {
    const { snap, calls } = loadUploader({ screenshot, screen: fakeScreen() });
    snap.onAsk("__event:pipeline_error");
    await settle();
    assert.equal(calls.uploads[0].shot, null);
    assert.equal(calls.tabs, 0);
  }
  const noScreen = loadUploader({ screenshot: true });
  noScreen.snap.onAsk("__event:pipeline_error");
  await settle();
  assert.equal(noScreen.calls.uploads[0].shot, null, "kiosk / thiếu API: không có screen");
});

test("ảnh màn hình: chụp lỗi (thiếu quyền, quá 2 lần/giây) hoặc không phải JPEG → bỏ ảnh, vẫn gửi DOM", async () => {
  for (const shot of [null, new Error("Either the '<all_urls>' or 'activeTab' permission is required."), "data:image/png;base64,AAAA"]) {
    const { snap, calls } = loadUploader({ screenshot: true, screen: fakeScreen({ shots: [shot] }) });
    snap.onAsk("__event:pipeline_error");
    await settle();
    assert.equal(calls.uploads.length, 1);
    assert.equal(calls.uploads[0].shot, null);
  }
});

test("ảnh màn hình: trang đã sang host khác so với DOM → bỏ ảnh", async () => {
  const { snap, calls } = loadUploader({ screenshot: true,
    screen: fakeScreen({ tabs: [{ id: 7, active: true, windowId: 2, url: "https://khac.gov.vn/" }] }) });
  snap.onAsk("__event:pipeline_error");
  await settle();
  assert.equal(calls.uploads[0].shot, null);
});

test("ảnh màn hình: quá 1,5 MB → chụp lại chất lượng 35 sau ít nhất 600 ms; vẫn quá thì bỏ ảnh", async () => {
  const big = jpegUrl(1.6 * 1024 * 1024);
  const ok = loadUploader({ screenshot: true, screen: fakeScreen({ shots: [big, jpegUrl(100)] }) });
  ok.snap.onAsk("__event:pipeline_error");
  await new Promise((r) => setTimeout(r, 900));
  assert.deepEqual(ok.calls.captures.map((c) => c.quality), [60, 35]);
  assert.ok(ok.calls.captures[1].at - ok.calls.captures[0].at >= 590, "giãn lần chụp theo giới hạn của Chrome");
  assert.equal(ok.calls.uploads[0].shot.size, 100);

  const tooBig = loadUploader({ screenshot: true, screen: fakeScreen({ shots: [big, big] }) });
  tooBig.snap.onAsk("__event:pipeline_error");
  await new Promise((r) => setTimeout(r, 900));
  assert.equal(tooBig.calls.uploads.length, 1);
  assert.equal(tooBig.calls.uploads[0].shot, null);
});

test("sidebar cấp screen cho lib: bỏ khi kiosk / thiếu API, chỉ chụp tab của sidebar, JPEG", () => {
  const src = stripComments(read("sidebar.js"));
  assert.match(src, /screen: pageSnapshotScreen\(\)/);
  assert.match(src, /if \(KIOSK \|\| !Number\(TAB_ID\) \|\| typeof chrome\.tabs\?\.captureVisibleTab !== "function"/);
  assert.match(src, /chrome\.tabs\.get\(Number\(TAB_ID\)/);
  assert.match(src, /chrome\.tabs\.captureVisibleTab\(windowId, \{ format: "jpeg", quality \}/);
});
