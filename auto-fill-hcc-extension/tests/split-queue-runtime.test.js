const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const source = fs.readFileSync(path.join(root, "background.js"), "utf8");
const storage = {};
const createdTabs = [];
const updatedTabs = [];
let nextTabId = 100;
// Chrome gọi MỌI listener onMessage, kênh trả lời giữ mở nếu một listener trả true. Background có
// nhiều listener (scan-bridge thêm vài cái) → không được chỉ giữ listener đăng ký sau cùng.
const runtimeListeners = [];
const runtimeListener = (...args) => runtimeListeners.map((listener) => listener(...args)).includes(true);

const chrome = {
  action: { onClicked: { addListener() {} } },
  scripting: { async executeScript() {} },
  storage: {
    local: {
      async get(key) {
        if (typeof key === "string") return { [key]: storage[key] };
        return { ...storage };
      },
      async set(values) { Object.assign(storage, values); },
      async remove(keys) {
        for (const key of Array.isArray(keys) ? keys : [keys]) delete storage[key];
      },
    },
    // Hàng đợi mốc nộp nghe token mới để gửi lại (background.js).
    onChanged: { addListener() {} },
  },
  tabs: {
    onRemoved: { addListener() {} },
    async create(options) {
      const tab = { id: nextTabId++, ...options };
      createdTabs.push(tab);
      return tab;
    },
    async update(tabId, options) {
      updatedTabs.push({ tabId, ...options });
      return { id: tabId, ...options };
    },
    async get(tabId) { return { id: tabId, windowId: 5 }; },
    async reload() {},
    async remove() {},
    async sendMessage() {},
  },
  runtime: {
    onMessage: {
      addListener(listener) { runtimeListeners.push(listener); },
    },
    onConnect: { addListener() {} },
    // Tự cập nhật (scan-bridge): background đặt lịch kiểm bản mới và đọc version lúc nạp.
    onInstalled: { addListener() {} },
    onStartup: { addListener() {} },
    getManifest() { return { version: "0.0.0-test" }; },
  },
  alarms: { onAlarm: { addListener() {} }, async create() {} },
};

// BE giữ nhịp giả: mặc định không có (fetch ném lỗi → extension mở như cũ).
const fetchCalls = [];
let paceReply = null;
async function fakeFetch(url, init) {
  if (!paceReply) throw new Error("no BE");
  fetchCalls.push({ url, body: JSON.parse(init.body) });
  const reply = typeof paceReply === "function" ? paceReply(url) : paceReply;
  return { status: 200, ok: true, async json() { return reply; } };
}
// Hẹn giờ dài (chờ giãn nhịp, hạn fetch) giữ lại để test tự bấm; mốc ngắn chạy ngay.
const heldTimers = [];
function flushHeldTimers() {
  const due = heldTimers.splice(0);
  for (const callback of due) callback();
}

vm.runInNewContext(source, {
  chrome,
  console,
  // Không chờ 800 ms giữa hai tab trong unit test; production vẫn dùng setTimeout thật.
  setTimeout(callback, ms) {
    if (Number(ms) > 1000) { heldTimers.push(callback); return 0; }
    callback();
    return 0;
  },
  clearTimeout() {},
  fetch: fakeFetch,
  URL,
  AbortController,
  Promise,
  Date,
  Number,
  Array,
  String,
});

function dispatch(message, tabId = null) {
  return new Promise((resolve, reject) => {
    let settled = false;
    const returned = runtimeListener(message, tabId == null ? {} : { tab: { id: tabId } }, (response) => {
      settled = true;
      resolve(response);
    });
    if (returned !== true && !settled) reject(new Error(`Message ${message.action} không giữ response async`));
  });
}

function bundle(ordinal) {
  return {
    ordinal,
    url: `https://example.test/dossier-${ordinal}`,
    files: [{ name: `file-${ordinal}.pdf`, dataUrl: "data:application/pdf;base64,AA==" }],
    attachments: [{ fileIndex: 0, componentIndex: 1 }],
    procedure: ordinal % 2 ? "chung-thuc-ban-sao" : "chung-thuc-chu-ky",
  };
}

(async () => {
  storage.autofill_split_attach_queue_stage = {
    items: [bundle(2), bundle(3)],
    stagedAt: Date.now(),
  };
  const started = await dispatch({
    action: "startSplitAttachQueue",
    itemsStorageKey: "autofill_split_attach_queue_stage",
    runId: "run-test-1",
    originTabId: 77,
    procedure: "chung-thuc-ban-sao",
    totalBundles: 3,
    initialCompleted: 1,
    initialSucceeded: 1,
  });
  assert.equal(started.ok, true);
  assert.equal(storage.autofill_split_attach_queue_stage, undefined, "Staging phải được dọn sau khi background nhận");
  assert.equal(createdTabs.length, 1, "Khởi động queue chỉ được mở một tab");
  assert.equal(createdTabs[0].active, true, "Tab đang đính kèm phải được activate");
  assert.equal(createdTabs[0].windowId, 5, "tab tách phải mở trong cửa sổ của tab gốc (ẩn danh)");
  assert.equal(updatedTabs[0].active, true);
  assert.equal(storage.autofill_split_attach_queue.activeTabId, createdTabs[0].id);
  assert.equal(storage.autofill_split_attach_queue.remaining.length, 1);
  assert.equal(storage.autofill_split_attach_progress.status, "running");
  assert.equal(storage.autofill_split_attach_progress.completed, 1);
  assert.equal(storage.autofill_split_attach_progress.succeeded, 1);
  assert.equal(storage.autofill_split_attach_progress.activeOrdinal, 2);
  assert.equal(storage.autofill_split_attach_progress.originTabId, 77);

  await dispatch({
    action: "pausePendingAttach",
    code: "wallet-file-not-persisted",
    error: "test",
  }, createdTabs[0].id);
  assert.equal(createdTabs.length, 1, "Dòng chưa có file thật thì không được mở tab tiếp theo");
  assert.equal(storage.autofill_split_attach_queue.activeTabId, createdTabs[0].id);
  assert.equal(storage.autofill_split_attach_queue.paused.code, "wallet-file-not-persisted");
  assert.ok(storage.autofill_pending_attach[createdTabs[0].id], "Phải giữ pending để reload tab có thể thử lại");
  assert.equal(storage.autofill_split_attach_progress.status, "paused");
  assert.equal(storage.autofill_split_attach_progress.activeOrdinal, 2);

  await dispatch({ action: "clearPendingAttach" }, createdTabs[0].id);
  assert.equal(createdTabs.length, 2, "Chỉ sau khi tab đầu thành công mới được mở tab thứ hai");
  assert.equal(storage.autofill_split_attach_queue.activeTabId, createdTabs[1].id);
  assert.equal(createdTabs[1].windowId, 5, "tab tách phải mở trong cửa sổ của tab gốc (ẩn danh)");
  assert.equal(storage.autofill_split_attach_queue.remaining.length, 0);
  assert.equal(storage.autofill_split_attach_progress.completed, 2);
  assert.equal(storage.autofill_split_attach_progress.succeeded, 2);
  assert.equal(storage.autofill_split_attach_progress.activeOrdinal, 3);

  await dispatch({ action: "failPendingAttach", code: "wallet-modal-not-opened", error: "test" }, createdTabs[1].id);
  assert.equal(createdTabs.length, 2, "Queue hết không được mở thêm tab");
  assert.equal(storage.autofill_split_attach_queue, undefined, "Queue phải được dọn khi xử lý xong");
  assert.equal(storage.autofill_split_attach_progress.status, "completed");
  assert.equal(storage.autofill_split_attach_progress.completed, 3);
  assert.equal(storage.autofill_split_attach_progress.succeeded, 2);
  assert.equal(storage.autofill_split_attach_progress.failed, 1);
  assert.doesNotMatch(JSON.stringify(storage.autofill_split_attach_progress), /dataUrl/,
    "Bản tổng kết không được giữ nội dung file");

  // ── Giữ nhịp: BE bảo chờ thì chưa mở tab kế; hết giờ chờ mới mở ──
  storage.autofill_submit_watch = { base: "https://be.test" };
  storage.auth_tokens = { accessToken: "tok" };
  paceReply = { ok: true, waitMs: 0 };
  storage.autofill_split_attach_queue_stage = { items: [bundle(2), bundle(3)], stagedAt: Date.now() };
  await dispatch({
    action: "startSplitAttachQueue",
    itemsStorageKey: "autofill_split_attach_queue_stage",
    runId: "run-pace",
    originTabId: 77,
    procedure: "chung-thuc-ban-sao",
    totalBundles: 3,
    initialCompleted: 1,
    initialSucceeded: 1,
  });
  assert.equal(createdTabs.length, 3, "BE cho lượt thì mở hồ sơ 2 ngay");
  assert.equal(fetchCalls[0].url, "https://be.test/api/v1/dossiers/pace/acquire");
  assert.equal(fetchCalls[0].body.host, "example.test");
  assert.match(fetchCalls[0].body.clientId, /^[A-Za-z0-9_-]{8,64}$/, "mã máy tự sinh, giữ ở storage");
  const tabHoSo2 = createdTabs[2].id;

  paceReply = { ok: false, waitMs: 40000, reason: "gap" };
  await dispatch({ action: "clearPendingAttach" }, tabHoSo2);
  assert.equal(createdTabs.length, 3, "BE bảo chờ thì chưa mở hồ sơ 3");
  assert.equal(storage.autofill_split_attach_queue.activeTabId, null);
  assert.equal(storage.autofill_split_attach_queue.remaining.length, 1, "hồ sơ 3 vẫn nằm trong hàng");
  assert.equal(storage.autofill_split_attach_queue.pacing.ordinal, 3);
  assert.equal(storage.autofill_split_attach_progress.status, "running", "không đổi trạng thái hiển thị");

  paceReply = { ok: true, waitMs: 0 };
  storage.autofill_split_attach_queue.pacing.until = Date.now() - 1; // hết giờ chờ
  flushHeldTimers();
  await new Promise((resolve) => setImmediate(resolve));
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(createdTabs.length, 4, "hết giờ chờ thì tự mở hồ sơ 3");
  const tabHoSo3 = createdTabs[3].id;
  assert.equal(storage.autofill_split_attach_queue.activeTabId, tabHoSo3);
  assert.equal(storage.autofill_split_attach_queue.pacing, undefined);

  // ── Bị cổng đá về màn đăng nhập: dừng tại hồ sơ đó, báo BE, đăng nhập lại thì mở lại đúng hồ sơ ──
  fetchCalls.length = 0;
  const kicked = await dispatch({ action: "splitTabLoggedOut", url: "https://example.test/oauth?session_state=x" }, tabHoSo3);
  assert.equal(kicked.handled, true);
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(fetchCalls[0].url, "https://be.test/api/v1/dossiers/pace/kicked");
  assert.equal(fetchCalls[0].body.ordinal, 3);
  assert.equal(storage.autofill_split_attach_queue.paused.code, "portal-logged-out");
  assert.ok(storage.autofill_pending_attach[tabHoSo3], "giữ bộ tệp để làm lại hồ sơ này");
  const again = await dispatch({ action: "splitTabLoggedOut", url: "https://example.test/oauth" }, tabHoSo3);
  assert.equal(again.already, true, "báo lặp chỉ tính một lần");
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(fetchCalls.length, 1);

  const updatesBefore = updatedTabs.length;
  const landed = await dispatch({ action: "splitTabLanded", url: "https://example.test/danh-sach-thu-tuc?vneid=1" }, tabHoSo3);
  assert.equal(landed.navigating, true, "đăng nhập lại xong thì mở lại hồ sơ");
  assert.deepEqual(
    JSON.parse(JSON.stringify(updatedTabs.slice(updatesBefore))),
    [{ tabId: tabHoSo3, url: "https://example.test/dossier-3", active: true }],
  );
  assert.equal(storage.autofill_split_attach_queue.paused, undefined);
  assert.equal(createdTabs.length, 4, "không mở tab mới");

  // Trang hồ sơ tải lại bình thường: không làm gì thêm.
  const normal = await dispatch({ action: "splitTabLanded", url: "https://example.test/dossier-3" }, tabHoSo3);
  assert.equal(normal.resume, false);
  await dispatch({ action: "clearPendingAttach" }, tabHoSo3);
  assert.equal(storage.autofill_split_attach_queue, undefined);
  assert.equal(storage.autofill_split_attach_progress.succeeded, 3);

  console.log("split queue runtime: one active tab at a time for copy/signature bundles passed");
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
