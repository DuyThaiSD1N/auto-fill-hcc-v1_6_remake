// Background runtime xử lý click extension icon (Chrome service worker / Firefox event page).
// Firefox nạp các file này qua background.scripts (event page không có importScripts).
if (typeof importScripts === "function") importScripts("background/form-snapshot.js");
// BẢN CLONE THEO DÕI CA SỬA (14/12/2026): ghi từng bước trên cổng gửi về web Agent tự sửa (theo-doi/).
if (typeof importScripts === "function") importScripts("theo-doi/theo-doi.js", "theo-doi/recorder.js");
// Bấm icon → gửi message content script (top frame) tab hiện tại để toggle panel nổi.
chrome.action.onClicked.addListener(async (tab) => {
  if (!tab?.id) return;
  try {
    await chrome.tabs.sendMessage(tab.id, { action: "togglePanel" });
  } catch (e) {
    // Content script chưa có / mồ côi sau reload extension → inject lại rồi thử lại.
    try {
      // PHẢI inject ĐỦ bộ file theo đúng thứ tự manifest. Inject mỗi content.js sẽ thiếu
      // api/config.js (nơi khai SUBMIT_WATCH_KEY) → content.js ném ReferenceError ngay ở top-level,
      // IIFE dừng giữa chừng nên các const phía sau (sleep, FIELD_NAME_ALIASES...) không kịp khởi
      // tạo → mọi lần điền sau đó đều lỗi "Cannot access ... before initialization".
      // Đọc thẳng từ manifest để danh sách không lệch khi thêm/bớt file.
      const files = chrome.runtime.getManifest()?.content_scripts?.[0]?.js
        || ["api/config.js", "content/locations.js", "content.js"];
      await chrome.scripting.executeScript({ target: { tabId: tab.id }, files });
      await chrome.tabs.sendMessage(tab.id, { action: "togglePanel" });
    } catch (e2) {
      console.warn("[BG] Không mở được panel:", e2?.message || e2);
    }
  }
});

// Ngưỡng "cán bộ đã rời đi": cửa sổ mất focus VÀ không thao tác gì suốt ngần
// này thì coi như tab đó không còn được dùng. Khớp với NGUONG_NEN_MS bên
// lib/trangThai.js — hai chỗ nói về cùng một thứ, lệch nhau là ra hai kết luận
// khác nhau cho cùng một khoảnh khắc.
const NGUONG_ROI_DI_MS = 15 * 1000;

// Trình duyệt này có trả Promise cho `chrome.*` không? Hỏi thẳng thay vì suy từ
// một giá trị `undefined` mơ hồ. `chrome.tabs.query({})` không tham số callback:
// bản mới trả Promise, bản cũ trả undefined.
function hoTroPromise() {
  try {
    const r = chrome.tabs.query({});
    return !!(r && typeof r.then === "function");
  } catch (e) {
    return false;
  }
}

// Tab nào còn ĐANG ĐƯỢC DÙNG không?
//
// Thay cho phép kiểm cũ "có panel nào đang mở không" — phép đó quá chặt: panel
// mở suốt buổi nên không bao giờ nạp lại được bản mới. Ở đây hỏi thêm trang gốc
// xem cửa sổ có focus, tab có bị ẩn, và im lặng bao lâu rồi.
//
// Tab không trả lời (chưa có content script, hoặc content script đã mồ côi từ
// lần nạp lại trước) coi như KHÔNG được dùng: nó vốn đã hỏng sẵn, nạp lại không
// làm nó tệ thêm, mà cú bấm icon sẽ tự tiêm lại (xem chrome.action.onClicked).
async function coTabNaoDangLamViec() {
  let tabs;
  try { tabs = await chrome.tabs.query({}); } catch (e) { return true; } // không biết thì coi như CÓ
  // Trình duyệt CŨ không trả Promise cho chrome.tabs.query — nó trả `undefined`
  // và KHÔNG ném lỗi. Không chặn ở đây thì `tabs.map` mới ném, ở ngoài try, và
  // cả hàm hỏng theo một đường khó lần. Quan trọng hơn: không biết gì về các tab
  // thì câu trả lời đúng là "coi như đang bận", không phải "rảnh".
  if (!Array.isArray(tabs)) return true;
  const kq = await Promise.all(tabs.map(async (t) => {
    if (!t?.id) return false;
    let r;
    try { r = await chrome.tabs.sendMessage(t.id, { action: "hccTabDangLamViec" }); }
    catch (e) { return false; } // tab không có content script — không có gì để mất
    // `undefined` có HAI nghĩa khác hẳn nhau, phải phân biệt:
    //
    //   - Trình duyệt CŨ (sendMessage chưa trả Promise): mọi tab đều trả
    //     undefined mà không ném lỗi. Không biết gì ⇒ coi là bận.
    //   - Trình duyệt MỚI: undefined nghĩa là tab có người nhận message nhưng
    //     không ai trả lời — ví dụ một TRANG EXTENSION mở dạng tab (popup.html).
    //     Đó không phải panel trên trang cổng, không có gì để mất ⇒ rảnh.
    //
    // Gộp hai ca này lại là chặn vĩnh viễn: chỉ cần mở popup.html thành một tab
    // là không bao giờ tự cập nhật được nữa. Đã gặp thật khi trình diễn.
    if (r === undefined || r === null) return !hoTroPromise();
    if (!r.coPanel) return false;          // không có panel thì không có gì để mất
    if (r.an) return false;                 // tab bị ẩn
    if (!r.focus && Number(r.imLangMs) >= NGUONG_ROI_DI_MS) return false; // đã rời đi
    return true;
  }));
  return kq.some(Boolean);
}

// Gỡ panel ở MỌI tab ngay trước khi nạp lại. Cờ "panel đang mở" trong
// chrome.storage được giữ nguyên nên lần điều hướng kế tiếp panel tự mọc lại.
async function goPanelMoiTab() {
  let tabs = [];
  try { tabs = await chrome.tabs.query({}); } catch (e) { return; }
  await Promise.all(tabs.map(async (t) => {
    if (!t?.id) return;
    try { await chrome.tabs.sendMessage(t.id, { action: "hccGoPanelTruocKhiNapLai" }); }
    catch (e) { /* tab khong co content script - khong sao */ }
  }));
}


// ===== Tách hồ sơ (split KPI): hàng đợi file chờ đính, keyed theo tabId =====
// Mỗi tab hồ sơ mới giữ một bundle riêng; chữ ký có thể gồm tài liệu STT1 + CCCD dùng chung ở STT2.
const PENDING_ATTACH_KEY = "autofill_pending_attach";
const SPLIT_ATTACH_QUEUE_KEY = "autofill_split_attach_queue";
const SPLIT_ATTACH_QUEUE_STAGE_KEY = "autofill_split_attach_queue_stage";
const SPLIT_ATTACH_PROGRESS_KEY = "autofill_split_attach_progress";
const SPLIT_ATTACH_PROGRESS_TTL_MS = 24 * 60 * 60 * 1000;
// Khoá tạm chở tệp >45MB từ popup sang content ("__af_attach_files_<Date.now()>"): content đọc ngay rồi xoá, popup xoá
// lần nữa khi xong. Panel đóng/tải lại giữa chừng thì cả hai lần xoá đều không chạy → khối vài chục MB nằm lại mãi trong
// storage (unlimitedStorage) và tích dần tới khi ổ đĩa máy quầy đầy.
const ATTACH_FILES_KEY_PREFIX = "__af_attach_files_";
const ATTACH_FILES_KEY_MAX_AGE_MS = 10 * 60 * 1000;
// Lý do lần ghi storage gần nhất bị từ chối (vd FILE_ERROR_NO_SPACE khi ổ đĩa đầy) — đưa vào câu lỗi gửi popup để
// popup nói đúng nguyên nhân cho cán bộ.
let lastStorageWriteError = "";

async function sweepStaleAttachFileKeys() {
  try {
    const keys = typeof chrome.storage.local.getKeys === "function"
      ? await chrome.storage.local.getKeys()
      : Object.keys(await chrome.storage.local.get(null));
    const now = Date.now();
    const stale = keys.filter((key) => key.startsWith(ATTACH_FILES_KEY_PREFIX)
      && now - Number(key.slice(ATTACH_FILES_KEY_PREFIX.length)) > ATTACH_FILES_KEY_MAX_AGE_MS);
    if (stale.length) await chrome.storage.local.remove(stale);
    return stale.length;
  } catch (e) {
    console.warn("[BG] Dọn khoá tệp đính kèm tạm lỗi:", e?.message || e);
    return 0;
  }
}

async function getPendingMap() {
  try {
    const res = await chrome.storage.local.get(PENDING_ATTACH_KEY);
    return res[PENDING_ATTACH_KEY] || {};
  } catch (e) { return {}; }
}
async function setPendingMap(map) {
  try {
    await chrome.storage.local.set({ [PENDING_ATTACH_KEY]: map });
    return true;
  } catch (e) {
    return false;
  }
}

async function getSplitAttachQueue() {
  try {
    const res = await chrome.storage.local.get(SPLIT_ATTACH_QUEUE_KEY);
    return res[SPLIT_ATTACH_QUEUE_KEY] || null;
  } catch (e) { return null; }
}
async function setSplitAttachQueue(state) {
  try {
    await chrome.storage.local.set({ [SPLIT_ATTACH_QUEUE_KEY]: state });
    return true;
  } catch (e) {
    lastStorageWriteError = e?.message || String(e);
    return false;
  }
}
async function clearSplitAttachQueue() {
  try { await chrome.storage.local.remove(SPLIT_ATTACH_QUEUE_KEY); }
  catch (e) { /* ignore */ }
}

async function getSplitAttachProgress() {
  try {
    const res = await chrome.storage.local.get(SPLIT_ATTACH_PROGRESS_KEY);
    return res[SPLIT_ATTACH_PROGRESS_KEY] || null;
  } catch (e) { return null; }
}

async function setSplitAttachProgress(progress) {
  try {
    await chrome.storage.local.set({
      [SPLIT_ATTACH_PROGRESS_KEY]: {
        ...progress,
        updatedAt: Date.now(),
        expiresAt: Date.now() + SPLIT_ATTACH_PROGRESS_TTL_MS,
      },
    });
    return true;
  } catch (e) {
    lastStorageWriteError = e?.message || String(e);
    return false;
  }
}

async function updateSplitAttachProgress(state, patch = {}) {
  if (!state?.runId) return false;
  const current = await getSplitAttachProgress();
  if (!current || current.runId !== state.runId) return false;
  return await setSplitAttachProgress({ ...current, ...patch });
}

async function recordSplitAttachProgressResult(state, result = {}, ordinal = null) {
  const current = await getSplitAttachProgress();
  if (!current || !state?.runId || current.runId !== state.runId) return false;
  const ok = result.ok === true;
  return await setSplitAttachProgress({
    ...current,
    status: "running",
    completed: Math.min(Number(current.total) || 0, (Number(current.completed) || 0) + 1),
    succeeded: (Number(current.succeeded) || 0) + (ok ? 1 : 0),
    failed: (Number(current.failed) || 0) + (ok ? 0 : 1),
    // Hồ sơ hỏng theo số thứ tự — popup ghép với danh sách tệp của từng hồ sơ để báo đúng tệp nào chưa đính.
    failures: ok ? (current.failures || []) : [...(current.failures || []), {
      ordinal: Number(ordinal) || null, code: result.code || null, error: result.error || null,
    }].slice(-100),
    activeOrdinal: null,
    lastResult: {
      ordinal: Number(ordinal) || null,
      ok,
      code: result.code || null,
      error: result.error || null,
    },
  });
}

// Mọi mutation của queue đi qua một chuỗi Promise để clear/đóng tab không thể cùng lúc mở hai tab.
let splitQueueMutation = Promise.resolve();
function withSplitQueueLock(task) {
  const run = splitQueueMutation.then(task, task);
  splitQueueMutation = run.catch(() => {});
  return run;
}

// Chế độ ẩn danh "spanning": service worker thuộc hồ sơ thường nên tabs.create không kèm windowId mở tab ở cửa sổ
// thường (không có thì tự mở cửa sổ mới) → tab tách mất phiên đăng nhập của cửa sổ ẩn danh. Mở đúng cửa sổ của tab đã
// bắt đầu lượt đính; cửa sổ đó đã đóng thì mở như cũ.
async function splitQueueWindowId(sender, tabId) {
  if (sender?.tab?.windowId != null) return sender.tab.windowId;
  try { return tabId ? (await chrome.tabs.get(tabId))?.windowId ?? null : null; } catch (_) { return null; }
}
async function createSplitTab(windowId) {
  if (windowId != null) {
    try { return await chrome.tabs.create({ url: "about:blank", active: true, windowId }); } catch (_) { /* cửa sổ đã đóng */ }
  }
  return await chrome.tabs.create({ url: "about:blank", active: true });
}

// ── Giữ nhịp hàng chờ tách hồ sơ (chứng thực nhiều bản) ──
// Cổng tư pháp đá phiên VNeID (về màn "Chọn phương thức đăng nhập") khi một máy mở hồ sơ dồn dập. Trước khi mở hồ sơ
// kế, xin lượt ở BE (/api/v1/dossiers/pace/acquire): BE giữ khoảng cách tối thiểu theo từng máy + cổng và tự dò ngưỡng
// (chạy êm thì rút ngắn, bị đá thì nhân đôi + tạm dừng). BE lỗi / chưa đăng nhập / quá 4 giây → mở như cũ, không làm
// tắc quầy. Tab bị đá thì DỪNG hàng chờ ngay tại hồ sơ đó (không tính hỏng, không mở tab kế để tab kế cũng bị đá);
// cán bộ đăng nhập lại là máy tự mở lại đúng hồ sơ đó và làm tiếp.
const PACE_CLIENT_KEY = "autofill_pace_client_id";
const SPLIT_PACE_ALARM = "autofill-split-pace";
const PACE_FETCH_TIMEOUT_MS = 4000;
const PACE_MAX_WAIT_MS = 30 * 60 * 1000;
const PORTAL_LOGGED_OUT_CODE = "portal-logged-out";
// Số lần tự mở lại hồ sơ sau khi tab về trang thường mà cổng vẫn đá (cán bộ bấm "Quay về trang chủ" chứ chưa đăng nhập).
const SPLIT_LOGIN_RESUME_MAX = 3;

async function paceClientId() {
  try {
    const cur = (await chrome.storage.local.get(PACE_CLIENT_KEY))?.[PACE_CLIENT_KEY];
    if (typeof cur === "string" && /^[A-Za-z0-9_-]{8,64}$/.test(cur)) return cur;
    let id = "";
    try { id = crypto.randomUUID(); } catch (_) { /* môi trường không có crypto */ }
    id = id || `m-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
    await chrome.storage.local.set({ [PACE_CLIENT_KEY]: id });
    return id;
  } catch (_) {
    return "";
  }
}

function paceHostOf(url) {
  try { return new URL(String(url || "")).hostname.toLowerCase(); } catch (_) { return ""; }
}

/** POST tới BE giữ nhịp. Trả JSON hoặc null (lỗi / chưa đăng nhập / quá hạn) — bên gọi coi null là "cứ chạy". */
async function pacePost(path, body) {
  try {
    const store = await chrome.storage.local.get([SUBMIT_WATCH_KEY, "auth_tokens"]);
    const conf = store?.[SUBMIT_WATCH_KEY] || {};
    const bases = [...new Set([conf.base, ...(Array.isArray(conf.bases) ? conf.bases : [])]
      .map((b) => String(b || "").trim().replace(/\/+$/, "")).filter(Boolean))];
    let tokens = store?.auth_tokens;
    if (!bases.length || !tokens?.accessToken) return null;
    const clientId = await paceClientId();
    if (!clientId) return null;
    const post = async (base) => {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), PACE_FETCH_TIMEOUT_MS);
      try {
        return await fetch(base + path, {
          method: "POST",
          headers: { "Content-Type": "application/json", Authorization: "Bearer " + tokens.accessToken },
          body: JSON.stringify({ clientId, ...body }),
          signal: ctrl.signal,
        });
      } finally { clearTimeout(timer); }
    };
    for (const base of bases) {
      let res;
      try { res = await post(base); } catch (_) { continue; }
      if (SUBMIT_INFRA_STATUS.has(res.status)) continue;
      if (res.status === 401 && tokens.refreshToken) {
        const nt = await refreshSubmitTokens(base, tokens);
        if (!nt) return null;
        tokens = nt;
        try { res = await post(base); } catch (_) { continue; }
      }
      if (!res.ok) return null;
      return await res.json();
    }
  } catch (_) { /* BE giữ nhịp hỏng → cứ chạy */ }
  return null;
}

/** Xin lượt mở hồ sơ trên cổng của `url`. Trả { waitMs } — 0 là mở ngay. */
async function acquireSplitPace(url, ordinal) {
  const host = paceHostOf(url);
  if (!host) return { waitMs: 0, reason: "" };
  const res = await pacePost("/api/v1/dossiers/pace/acquire", { host, ordinal: Number(ordinal) || null });
  if (!res || res.ok !== false) return { waitMs: 0, reason: "" };
  return { waitMs: Math.min(PACE_MAX_WAIT_MS, Math.max(1000, Number(res.waitMs) || 0)), reason: String(res.reason || "") };
}

function scheduleSplitPaceWake(ms) {
  const delay = Math.max(0, Number(ms) || 0);
  // setTimeout là đường chính; service worker bị Chrome tắt giữa chừng thì báo thức (tối thiểu 30 giây) đánh thức lại.
  setTimeout(() => { void wakeSplitPace(); }, delay + 200);
  try { chrome.alarms.create(SPLIT_PACE_ALARM, { when: Date.now() + Math.max(delay, 30000) + 1000 }); } catch (_) { /* ignore */ }
}

function sameDossierPage(a, b) {
  try {
    const x = new URL(String(a || ""));
    const y = new URL(String(b || ""));
    return x.origin === y.origin && x.pathname.replace(/\/+$/, "") === y.pathname.replace(/\/+$/, "");
  } catch (_) { return false; }
}

/** Tab bị đá đã về trang thường (đăng nhập lại xong): giữ nhịp rồi mở lại đúng hồ sơ trên chính tab đó. */
async function resumeLoggedOutSplitTabUnlocked(state) {
  const tabId = Number(state?.activeTabId) || null;
  const url = state?.activeItem?.url;
  if (!tabId || !url || state?.paused?.code !== PORTAL_LOGGED_OUT_CODE) return { resume: false };
  const ordinal = Number(state.activeItem?.ordinal) || null;
  const pace = await acquireSplitPace(url, ordinal);
  if (pace.waitMs > 0) {
    state.paused.resumeAt = Date.now() + pace.waitMs;
    await setSplitAttachQueue(state);
    scheduleSplitPaceWake(pace.waitMs);
    return { resume: true, waiting: true, waitMs: pace.waitMs };
  }
  delete state.paused;
  await setSplitAttachQueue(state);
  await chrome.tabs.update(tabId, { url, active: true });
  return { resume: true, navigating: true };
}

/** Hết giờ chờ: mở hồ sơ kế (đang giãn nhịp) hoặc mở lại hồ sơ bị đá (đã đăng nhập lại). */
async function wakeSplitPace() {
  return await withSplitQueueLock(async () => {
    const state = await getSplitAttachQueue();
    if (!state) return { skipped: true };
    const due = (at) => Date.now() >= Number(at || 0) - 300;
    if (!state.activeTabId && state.pacing) {
      if (!due(state.pacing.until)) { scheduleSplitPaceWake(Number(state.pacing.until) - Date.now()); return { early: true }; }
      delete state.pacing;
      if (!await setSplitAttachQueue(state)) return { skipped: true };
      return await openNextSplitQueueItemUnlocked();
    }
    if (state.activeTabId && state.paused?.code === PORTAL_LOGGED_OUT_CODE && state.paused.resumeAt) {
      if (!due(state.paused.resumeAt)) {
        scheduleSplitPaceWake(Number(state.paused.resumeAt) - Date.now());
        return { early: true };
      }
      return await resumeLoggedOutSplitTabUnlocked(state);
    }
    return { skipped: true };
  });
}

async function openNextSplitQueueItemUnlocked() {
  let state = await getSplitAttachQueue();
  if (!state) return { done: true };
  if (state.activeTabId) return { waiting: true, tabId: state.activeTabId };
  if (state.pacing && Date.now() < Number(state.pacing.until) - 300) {
    return { ok: true, waiting: true, pacing: true, remaining: state.remaining?.length || 0 };
  }

  while (Array.isArray(state.remaining) && state.remaining.length) {
    // Giữ nhịp: BE bảo chờ thì CHƯA lấy hồ sơ ra khỏi hàng, hẹn giờ rồi xin lại (wakeSplitPace).
    const head = state.remaining[0];
    const pace = await acquireSplitPace(head?.url, head?.ordinal);
    if (pace.waitMs > 0) {
      const until = Date.now() + pace.waitMs;
      state.pacing = { until, ordinal: Number(head?.ordinal) || null, reason: pace.reason };
      if (!await setSplitAttachQueue(state)) break;
      scheduleSplitPaceWake(pace.waitMs);
      console.log("[AutoFill-SplitQueue] Giữ nhịp cổng", { ordinal: head?.ordinal, waitMs: pace.waitMs, reason: pace.reason });
      return { ok: true, waiting: true, pacing: true, waitMs: pace.waitMs, remaining: state.remaining.length };
    }
    delete state.pacing;
    const item = state.remaining.shift();
    let tab = null;
    try {
      const files = Array.isArray(item?.files) ? item.files.filter(Boolean) : [];
      const attachments = Array.isArray(item?.attachments) ? item.attachments.filter(Boolean) : [];
      if (!item?.url || !files.length || !attachments.length) {
        throw new Error("Bundle tách hồ sơ không đủ URL/file/kế hoạch đính kèm.");
      }

      // Modal Radix/React không ổn định trong tab nền. Chỉ tạo DUY NHẤT một tab và kích hoạt nó;
      // tab kế tiếp chỉ được tạo khi content báo thành công hoặc thất bại terminal.
      tab = await createSplitTab(state.windowId);
      const pendingMap = await getPendingMap();
      pendingMap[tab.id] = {
        files,
        attachments,
        procedure: item.procedure,
        ts: Date.now(),
      };
      // Tab tách là hồ sơ RIÊNG trên cổng nhưng cùng LƯỢT đính kèm → gieo khóa hồ sơ gốc vào
      // session của tab để cú bấm "Gửi hồ sơ" ở đây báo về được. Không gieo thì
      // reportDossierSubmitClick không thấy khóa và bỏ im lặng → mất hết hồ sơ tách.
      if (item.dossierId) {
        await chrome.storage.local.set({
          ["autofill_session_" + tab.id]: { dossierId: item.dossierId },
        });
        await addSplitSubmitMember(item.dossierId, tab.id);
      }
      if (!await setPendingMap(pendingMap)) throw new Error("Không lưu được bundle đính kèm cho tab kế tiếp.");

      state.activeTabId = tab.id;
      // url: tab bị cổng đá về màn đăng nhập thì mở lại đúng hồ sơ này sau khi cán bộ đăng nhập lại.
      state.activeItem = { ordinal: item.ordinal || null, url: item.url };
      if (!await setSplitAttachQueue(state)) throw new Error("Không lưu được trạng thái hàng đợi tách hồ sơ.");
      await updateSplitAttachProgress(state, {
        status: "running",
        activeOrdinal: Number(item.ordinal) || null,
        paused: null,
      });
      await chrome.tabs.update(tab.id, { url: item.url, active: true });
      console.log("[AutoFill-SplitQueue] Bắt đầu bundle", item.ordinal || "?", {
        tabId: tab.id,
        remaining: state.remaining.length,
        procedure: item.procedure,
      });
      return { ok: true, tabId: tab.id, remaining: state.remaining.length };
    } catch (e) {
      if (tab?.id != null) {
        const pendingMap = await getPendingMap();
        if (pendingMap[tab.id]) { delete pendingMap[tab.id]; await setPendingMap(pendingMap); }
        try { await chrome.tabs.remove(tab.id); } catch (_) { /* ignore */ }
      }
      state.activeTabId = null;
      state.activeItem = null;
      state.results = Array.isArray(state.results) ? state.results : [];
      const failedResult = { ok: false, ordinal: item?.ordinal || null, error: e?.message || String(e) };
      state.results.push(failedResult);
      await recordSplitAttachProgressResult(state, failedResult, item?.ordinal || null);
      if (!await setSplitAttachQueue(state)) break;
    }
  }

  const progress = await getSplitAttachProgress();
  if (progress && state?.runId && progress.runId === state.runId) {
    await setSplitAttachProgress({
      ...progress,
      status: "completed",
      completed: Number(progress.total) || Number(progress.completed) || 0,
      activeOrdinal: null,
      paused: null,
    });
  }
  await clearSplitAttachQueue();
  console.log("[AutoFill-SplitQueue] Đã xử lý hết hàng đợi.", state?.results || []);
  return { done: true, results: state?.results || [] };
}

async function finishSplitQueueTabUnlocked(tabId, result = {}) {
  const state = await getSplitAttachQueue();
  if (!state || Number(state.activeTabId) !== Number(tabId)) return { queueAdvanced: false };
  state.results = Array.isArray(state.results) ? state.results : [];
  state.results.push({
    ok: result.ok === true,
    ordinal: state.activeItem?.ordinal || null,
    code: result.code || null,
    error: result.error || null,
  });
  state.activeTabId = null;
  state.activeItem = null;
  delete state.paused;
  await recordSplitAttachProgressResult(state, result, state.results[state.results.length - 1]?.ordinal || null);
  if (!await setSplitAttachQueue(state)) return { queueAdvanced: false, error: "Không lưu được kết quả tab." };
  console.log("[AutoFill-SplitQueue] Kết thúc bundle", state.results[state.results.length - 1]);
  // Cho cổng giải phóng request/session của tab vừa xong trước khi khởi tạo eForm tiếp theo.
  await new Promise((resolve) => setTimeout(resolve, 800));
  const next = await openNextSplitQueueItemUnlocked();
  return { queueAdvanced: true, next };
}

// Cho phép content script / popup-iframe lấy tabId của chính nó.
// Dọn state theo tab khi tab đóng (key panel + session lưu theo tabId, tránh tồn đọng storage).
chrome.tabs.onRemoved.addListener(async (tabId) => {
  try {
    void noteSplitTabClosed(tabId);
    chrome.storage.local.remove([
      "autofill_panel_open_" + tabId,
      "autofill_session_" + tabId,
      "autofill_phone_upload_" + tabId,
    ]);
    void mutateSubmitStore(SUBMIT_MARKS_KEY, (cur) => {
      const all = cur && typeof cur === "object" ? { ...cur } : {};
      delete all[tabId];
      return all;
    });
    await withSplitQueueLock(async () => {
      const map = await getPendingMap();
      if (map[tabId]) { delete map[tabId]; await setPendingMap(map); }
      await finishSplitQueueTabUnlocked(tabId, { ok: false, code: "tab-closed", error: "Tab hồ sơ đã bị đóng." });
    });
  } catch (e) { /* ignore */ }
});

// Mốc "bấm Gửi hồ sơ" từ content script → BE. Xử ở background chứ không ở popup vì popup có
// thể đã đóng lúc cán bộ bấm nộp; background thì luôn sống dậy được.
// SUBMIT_WATCH_KEY khai lại ở đây (service worker không nạp api/config.js) — sửa thì sửa cả hai.
const SUBMIT_WATCH_KEY = "autofill_submit_watch";

// Cờ "cần hỏi đánh giá", theo KHÓA HỒ SƠ chứ không theo tab.
// - theo hồ sơ: chứng thực tách nhiều tab dùng CHUNG một dossierId và tab nào cũng bấm nộp —
//   đánh dấu theo tab thì cán bộ bị hỏi 4 lần cho 1 hồ sơ.
// - vào storage chứ không giữ trong RAM của popup: bấm nộp xong trang thường điều hướng/postback
//   ngay (HkdOnline là full postback), panel dựng lại là mất sạch trạng thái trong RAM.
const RATING_PENDING_KEY = "autofill_rating_pending";
const RATING_DONE_KEY = "autofill_rating_done";
// Trần danh sách hồ sơ ĐÃ hỏi: chỉ để chống hỏi lại, không phải dữ liệu cần giữ lâu.
const RATING_DONE_MAX = 200;

async function markRatingPending(dossierId, tabId) {
  if (!dossierId) return false;
  const store = await chrome.storage.local.get([RATING_PENDING_KEY, RATING_DONE_KEY]);
  const done = Array.isArray(store?.[RATING_DONE_KEY]) ? store[RATING_DONE_KEY] : [];
  // Đã hỏi rồi thì thôi — kể cả khi cán bộ bấm nộp thêm lần nữa trên chính hồ sơ đó.
  if (done.includes(dossierId)) return false;
  const pending = store?.[RATING_PENDING_KEY];
  if (pending?.dossierId === dossierId) return true; // đã chờ sẵn, không ghi đè mốc cũ
  await chrome.storage.local.set({
    [RATING_PENDING_KEY]: { dossierId, tabId: tabId ?? null, at: Date.now() },
  });
  return true;
}

// Đính tách nhiều tab: mọi tab dùng CHUNG khóa hồ sơ nên cờ đánh giá phải chờ đủ số TAB đã bấm
// nộp — hỏi ở cú bấm đầu là hỏi khi các tab khác còn chưa nộp. Đếm theo tab: một tab bấm lại
// nhiều lần vẫn là một hồ sơ. Tab của lượt tách đóng mà chưa nộp → bỏ hồ sơ đó, trừ khỏi tổng.
// Hồ sơ không có sổ (không tách) → hỏi ngay ở cú bấm như cũ.
const SPLIT_SUBMIT_KEY = "autofill_split_submit";

async function startSplitSubmitBook(items, originTabId, total) {
  const dossierId = String(items.find((it) => it?.dossierId)?.dossierId || "");
  await mutateSubmitStore(SPLIT_SUBMIT_KEY, () => (dossierId && total > 1
    ? { dossierId, originTabId, total, members: originTabId ? [originTabId] : [], tabs: [], closed: [],
      done: 0, expected: total, released: false, at: Date.now() }
    : null));
}

async function addSplitSubmitMember(dossierId, tabId) {
  await mutateSubmitStore(SPLIT_SUBMIT_KEY, (book) => {
    if (book && !book.released && book.dossierId === dossierId && !book.members.includes(tabId)) {
      book.members.push(tabId);
    }
    return book || null;
  });
}

// null = không có lượt tách đang chờ khớp `match` → để luồng cũ quyết.
async function updateSplitSubmitBook(match, change) {
  let out = null;
  await mutateSubmitStore(SPLIT_SUBMIT_KEY, (book) => {
    if (!book || book.released || !match(book)) return book || null;
    change(book);
    book.done = book.tabs.length;
    book.expected = Math.max(1, book.done, book.total - book.closed.length);
    if (book.done >= book.expected) book.released = true;
    out = { dossierId: book.dossierId, originTabId: book.originTabId, done: book.done,
      total: book.expected, complete: book.released };
    return book;
  });
  return out;
}

async function noteSplitTabClosed(tabId) {
  const split = await updateSplitSubmitBook(
    (book) => book.members.includes(tabId) && !book.tabs.includes(tabId) && !book.closed.includes(tabId),
    (book) => { book.closed.push(tabId); });
  if (!split?.complete) return;
  // Tab đóng là tab cuối còn chờ → các tab còn lại đã nộp hết. Hỏi ở tab gốc (panel nào dựng
  // lại trước cũng đọc được cờ ở storage).
  await markRatingPending(split.dossierId, split.originTabId);
  try {
    await chrome.runtime.sendMessage({ action: "dossierSubmitted", tabId: split.originTabId, dossierId: split.dossierId });
  } catch (_) { /* panel chưa dựng → cờ ở storage lo tiếp */ }
}

// ── Gửi mốc nộp lên BE: hàng đợi bền + làm mới token ──
// Trước đây gửi một phát bằng access token đang nằm trong storage: token sống 1 giờ và chỉ
// popup biết làm mới, nên token hết hạn đúng lúc bấm nộp là BE trả 401 — mà fetch không ném
// lỗi với 401 nên extension vẫn tưởng đã ghi. Đo trên prod: ~1,6% hồ sơ đã hỏi đánh giá (tức
// chắc chắn đã bấm nộp) mà sổ hồ sơ vẫn "chưa nộp". Giờ mỗi mốc vào hàng đợi trong storage,
// gửi đến khi BE nhận (res.ok) mới xoá; lần gửi lại mang giờ bấm thật + mã cú bấm để BE không
// ghi trùng (dossiers/repo.add_submit_event).
const SUBMIT_OUTBOX_KEY = "autofill_submit_outbox";
// Mốc nộp theo TAB (không để trong autofill_session_<tab>: popup ghi đè nguyên phiên bằng
// snapshot của nó, mọi khoá lạ trong đó sẽ mất).
const SUBMIT_MARKS_KEY = "autofill_submit_marks";
const SUBMIT_OUTBOX_ALARM = "autofill-submit-outbox";
const SUBMIT_OUTBOX_MAX_AGE_MS = 3 * 24 * 60 * 60 * 1000;
const SUBMIT_OUTBOX_MAX = 100;
const SUBMIT_FETCH_TIMEOUT_MS = 20000;
const SUBMIT_RETRY_STATUS = new Set([401, 408, 429]);
const SUBMIT_INFRA_STATUS = new Set([502, 503, 504]);

function newSubmitClickId() {
  try { return crypto.randomUUID(); } catch (_) { }
  return "c-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
}

let submitStoreChain = Promise.resolve();
// Mọi đọc-sửa-ghi hàng đợi/mốc đi qua một chuỗi: enqueue lúc đang flush không được mất mục.
function mutateSubmitStore(key, fn) {
  const run = async () => {
    const cur = (await chrome.storage.local.get([key]))?.[key];
    const next = fn(cur);
    await chrome.storage.local.set({ [key]: next });
    return next;
  };
  submitStoreChain = submitStoreChain.then(run, run);
  return submitStoreChain;
}

async function fetchWithTimeout(url, init) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), SUBMIT_FETCH_TIMEOUT_MS);
  try { return await fetch(url, { ...init, signal: ctrl.signal }); }
  finally { clearTimeout(timer); }
}

// BE XOAY VÒNG refresh token (token cũ bị thu hồi ngay). Popup có thể làm mới cùng lúc với ta:
// bên thua nhận 401 dù cặp token mới đã có trong storage → đọc lại trước khi coi là hỏng.
// Không bao giờ xoá token ở đây: đá cán bộ ra màn đăng nhập là việc của popup.
async function refreshSubmitTokens(base, used) {
  try {
    const res = await fetchWithTimeout(base + "/auth/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refreshToken: used.refreshToken }),
    });
    if (res.ok) {
      const nt = await res.json();
      if (nt?.accessToken && nt?.refreshToken) {
        const saved = { accessToken: nt.accessToken, refreshToken: nt.refreshToken, savedAt: Date.now() };
        // Cán bộ vừa đăng xuất / đăng nhập tài khoản khác trong lúc ta làm mới → không được
        // hồi sinh phiên cũ vào storage; cặp mới chỉ dùng cho request này.
        const cur = (await chrome.storage.local.get(["auth_tokens"]))?.auth_tokens;
        if (cur?.refreshToken === used.refreshToken) await chrome.storage.local.set({ auth_tokens: saved });
        return saved;
      }
    }
  } catch (_) { /* mạng — thử lại sau */ }
  await new Promise((r) => setTimeout(r, 1500));
  const cur = (await chrome.storage.local.get(["auth_tokens"]))?.auth_tokens;
  return cur?.accessToken && cur.accessToken !== used.accessToken ? cur : null;
}

/** Gửi MỘT mốc. "ok" = BE đã nhận · "drop" = BE từ chối hẳn (gửi lại cũng vậy) · "retry". */
async function sendSubmitReport(item) {
  const store = await chrome.storage.local.get([SUBMIT_WATCH_KEY, "auth_tokens"]);
  const conf = store?.[SUBMIT_WATCH_KEY] || {};
  // Base popup đang dùng lúc nạp thủ tục trước, rồi tới các base còn lại (chính/phụ) khi lỗi hạ tầng.
  const bases = [...new Set([conf.base, ...(Array.isArray(conf.bases) ? conf.bases : [])]
    .map((b) => String(b || "").trim().replace(/\/+$/, "")).filter(Boolean))];
  let tokens = store?.auth_tokens;
  if (!bases.length || !tokens?.accessToken) return "retry"; // chưa đăng nhập — chờ popup
  // sentAt = giờ máy lúc GỬI (dựng lại mỗi lần gửi): BE lấy quãng bấm→gửi đo trên cùng đồng hồ máy để bù
  // đồng hồ máy quầy lệch. BE cũ bỏ qua khoá lạ.
  const body = () => JSON.stringify({
    dossierId: item.dossierId, portalHost: item.host || "", portalDossierRef: item.ref || "",
    clickId: item.clickId, clickedAt: item.clickedAt, sentAt: Date.now(), source: item.source || "click",
  });
  const post = (base) => fetchWithTimeout(base + "/api/v1/dossiers/submit-click", {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + tokens.accessToken },
    body: body(),
  });
  for (const base of bases) {
    let res;
    try { res = await post(base); } catch (_) { continue; }
    if (SUBMIT_INFRA_STATUS.has(res.status)) continue;
    if (res.status === 401 && tokens.refreshToken) {
      const nt = await refreshSubmitTokens(base, tokens);
      if (!nt) return "retry";
      tokens = nt;
      try { res = await post(base); } catch (_) { continue; }
    }
    if (res.ok) return "ok";
    if (SUBMIT_RETRY_STATUS.has(res.status) || res.status >= 500) return "retry";
    return "drop";
  }
  return "retry";
}

// GET kết quả điền đợt 2 của một lượt process. Dùng chung base, token và cách làm mới token với mốc nộp. Lỗi / chưa đăng
// nhập → "none" (engine điền theo kết quả lượt đầu).
async function fetchSecondPass(requestId) {
  if (!requestId) return { status: "none" };
  const store = await chrome.storage.local.get([SUBMIT_WATCH_KEY, "auth_tokens"]);
  const conf = store?.[SUBMIT_WATCH_KEY] || {};
  const bases = [...new Set([conf.base, ...(Array.isArray(conf.bases) ? conf.bases : [])]
    .map((b) => String(b || "").trim().replace(/\/+$/, "")).filter(Boolean))];
  let tokens = store?.auth_tokens;
  if (!bases.length || !tokens?.accessToken) return { status: "none" };
  const get = (base) => fetchWithTimeout(`${base}/api/v1/process/${encodeURIComponent(requestId)}/second-pass`, {
    headers: { Authorization: "Bearer " + tokens.accessToken },
  });
  for (const base of bases) {
    let res;
    try { res = await get(base); } catch (_) { continue; }
    if (SUBMIT_INFRA_STATUS.has(res.status)) continue;
    if (res.status === 401 && tokens.refreshToken) {
      const next = await refreshSubmitTokens(base, tokens);
      if (!next) return { status: "none" };
      tokens = next;
      try { res = await get(base); } catch (_) { continue; }
    }
    if (!res.ok) return { status: "none" };
    try { return await res.json(); } catch (_) { return { status: "none" }; }
  }
  return { status: "none" };
}

let submitFlushing = null;
function flushSubmitOutbox() {
  if (submitFlushing) return submitFlushing;
  submitFlushing = (async () => {
    let queue = (await chrome.storage.local.get([SUBMIT_OUTBOX_KEY]))?.[SUBMIT_OUTBOX_KEY];
    queue = Array.isArray(queue) ? queue : [];
    const fresh = queue.filter((it) => it?.clickId && Date.now() - Number(it.clickedAt || 0) < SUBMIT_OUTBOX_MAX_AGE_MS);
    if (fresh.length !== queue.length) {
      const keep = new Set(fresh.map((it) => it.clickId));
      await mutateSubmitStore(SUBMIT_OUTBOX_KEY, (cur) => (Array.isArray(cur) ? cur : []).filter((it) => keep.has(it?.clickId)));
    }
    // Đúng thứ tự: mốc dò chữ luôn xếp SAU cú bấm của cùng lần nộp — gửi chệch thứ tự thì BE
    // không lọc được mốc dò chữ trùng. Mục đầu chưa gửi được thì dừng cả hàng.
    for (const item of fresh) {
      const r = await sendSubmitReport(item);
      if (r === "retry") {
        try { chrome.alarms.create(SUBMIT_OUTBOX_ALARM, { delayInMinutes: 1 }); } catch (_) {}
        return;
      }
      if (r === "drop") console.warn("[BG] BE từ chối mốc nộp hồ sơ, bỏ khỏi hàng đợi:", item.dossierId);
      await mutateSubmitStore(SUBMIT_OUTBOX_KEY, (cur) => (Array.isArray(cur) ? cur : []).filter((it) => it?.clickId !== item.clickId));
    }
  })().catch((e) => console.warn("[BG] Không gửi được hàng đợi mốc nộp:", e?.message || e))
    .finally(() => { submitFlushing = null; });
  return submitFlushing;
}

async function enqueueSubmitReport(item) {
  await mutateSubmitStore(SUBMIT_OUTBOX_KEY, (cur) => {
    const list = (Array.isArray(cur) ? cur : []).filter((it) => it?.clickId !== item.clickId);
    list.push(item);
    return list.slice(-SUBMIT_OUTBOX_MAX);
  });
  void flushSubmitOutbox();
}

// Hàng đợi còn mốc thì mọi dịp sống dậy đều thử gửi: hẹn giờ, trình duyệt mở lại, và lúc popup
// vừa đăng nhập/làm mới token (401 vì refresh token hỏng chỉ gỡ được khi cán bộ đăng nhập lại).
chrome.alarms.onAlarm.addListener((a) => { if (a?.name === SUBMIT_OUTBOX_ALARM) void flushSubmitOutbox(); });
chrome.alarms.onAlarm.addListener((a) => { if (a?.name === SPLIT_PACE_ALARM) void wakeSplitPace(); });
chrome.runtime.onStartup.addListener(() => { void flushSubmitOutbox(); });
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && changes.auth_tokens?.newValue?.accessToken) void flushSubmitOutbox();
});

async function readSubmitSession(tabId) {
  const sessionKey = "autofill_session_" + tabId;
  const store = await chrome.storage.local.get([sessionKey, SUBMIT_MARKS_KEY]);
  const session = store?.[sessionKey];
  const marks = store?.[SUBMIT_MARKS_KEY]?.[tabId] || {};
  return { sessionKey, session, marks, dossierId: String(session?.dossierId || "").trim() };
}

async function markTabSubmitted(tabId, sessionKey, session, patch) {
  await mutateSubmitStore(SUBMIT_MARKS_KEY, (cur) => {
    const all = cur && typeof cur === "object" ? cur : {};
    return { ...all, [tabId]: { ...(all[tabId] || {}), ...patch } };
  });
  // GIỮ khóa, chỉ đánh dấu đã nộp: chứng thực tách nhiều tab còn bấm nộp tiếp trên chính khóa
  // này và mỗi lần là một sự kiện. Khóa mới sinh ở LƯỢT process/đính kèm kế tiếp (popup.js
  // ensureDossierId), tức khi cán bộ bắt đầu hồ sơ khác.
  await chrome.storage.local.set({ [sessionKey]: { ...session, dossierSubmitted: true } });
}

async function afterDossierSubmitted(tabId, dossierId) {
  // Bấm nộp = coi như đã nộp. Không chờ cổng báo "thành công": câu chữ đó khác nhau theo cổng
  // và chỉ thu thập được bằng cách nộp hồ sơ thật, nên chờ nó là không bao giờ hỏi được ở
  // phần lớn cổng. Đổi lại: có thể hỏi cả khi cổng báo thiếu giấy tờ — chấp nhận.
  const split = await updateSplitSubmitBook((book) => book.dossierId === dossierId, (book) => {
    if (!book.tabs.includes(tabId)) book.tabs.push(tabId);
  });
  const waiting = split && !split.complete;
  if (!waiting) await markRatingPending(dossierId, tabId);
  try {
    await chrome.runtime.sendMessage({
      action: "dossierSubmitted", tabId, dossierId,
      ...(waiting ? { splitSubmit: { done: split.done, total: split.total } } : {}),
    });
  } catch (_) { /* panel chưa dựng lại sau điều hướng → cờ ở storage lo tiếp */ }
}

async function reportDossierSubmitClick(tabId, host, ref, clickId, clickedAt) {
  if (!tabId) return;
  const { sessionKey, session, marks, dossierId } = await readSubmitSession(tabId);
  // Chưa có khóa = extension chưa điền/đính kèm gì cho hồ sơ này → không có gì để chấm.
  // Cố ý: báo cáo chỉ tính hồ sơ trợ lý có tham gia.
  if (!dossierId) return;
  // Một tab = một hồ sơ của lượt đính kèm. Khóa giữ trên tab tới lượt điền/đính kèm sau, nên cú
  // bấm nộp tiếp theo trên chính tab này là bấm lại hoặc hồ sơ làm tay không qua trợ lý.
  // Tab tách nộp được vì mỗi tab có mốc riêng.
  if (marks.clickDossierId === dossierId || marks.textDossierId === dossierId) return;
  const at = Number(clickedAt) || Date.now();
  await markTabSubmitted(tabId, sessionKey, session, { clickDossierId: dossierId });
  await enqueueSubmitReport({
    dossierId, host: host || "", ref: ref || "", source: "click",
    clickId: String(clickId || "") || newSubmitClickId(), clickedAt: at,
  });
  await afterDossierSubmitted(tabId, dossierId);
}

// Lớp 2: màn kết quả hiện chữ "nộp hồ sơ thành công" (hoặc successText riêng của cổng) mà cú
// bấm không bắt được — nút nằm trong khung lạ, nộp bằng phím Enter, cổng đổi nút.
async function reportDossierSubmitSeen(tabId, host, ref, seenAt) {
  if (!tabId) return;
  const { sessionKey, session, marks, dossierId } = await readSubmitSession(tabId);
  if (!dossierId) return;
  const at = Number(seenAt) || Date.now();
  // Chữ đã nằm sẵn trên trang TỪ TRƯỚC khi bắt đầu hồ sơ này (cán bộ làm hồ sơ mới ngay trên
  // màn kết quả của hồ sơ cũ) → là của hồ sơ cũ.
  const createdAt = Number(session?.dossierCreatedAt || 0);
  if (createdAt && at < createdAt) return;
  // Lọc THEO TAB + HỒ SƠ, không theo thời gian: tab này đã có cú bấm (hoặc đã ghi chữ) cho hồ
  // sơ này thì chữ "thành công" là của chính lần đó. Không dùng cửa sổ thời gian vì hàng đợi tách
  // tự chuyển sang tab kế — tab cũ bị ẩn, chữ của nó chỉ được dò khi cán bộ quay lại, có khi rất lâu.
  // Không lọc theo cả hồ sơ vì các tab tách dùng CHUNG khóa: tab 2 rớt cú bấm mà bị cú bấm tab 1
  // che thì đếm thiếu một hồ sơ (BE cũng không lọc lại — text_dedupe_window=False).
  if (marks.clickDossierId === dossierId || marks.textDossierId === dossierId) return;
  await markTabSubmitted(tabId, sessionKey, session, { textDossierId: dossierId });
  await enqueueSubmitReport({
    dossierId, host: host || "", ref: ref || "", source: "text",
    clickId: newSubmitClickId(), clickedAt: at,
  });
  await afterDossierSubmitted(tabId, dossierId);
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.action === "hccCoTabNaoDangLamViec") {
    coTabNaoDangLamViec().then((co) => sendResponse({ co }));
    return true;
  }
  if (msg?.action === "hccGoPanelMoiTab") {
    goPanelMoiTab().then(() => sendResponse({ ok: true }));
    return true;
  }
  if (msg?.action === "getTabId") {
    sendResponse({ tabId: sender?.tab?.id ?? null });
    return true;
  }
  if (msg?.action === "dossierSubmitClicked") {
    void reportDossierSubmitClick(sender?.tab?.id, msg.host, msg.ref, msg.clickId, msg.clickedAt);
    sendResponse?.({ ok: true });
    return true;
  }
  if (msg?.action === "dossierSubmitSeen") {
    void reportDossierSubmitSeen(sender?.tab?.id, msg.host, msg.ref, msg.seenAt);
    sendResponse?.({ ok: true });
    return true;
  }
  // Điền đợt 2 hộ kinh doanh: engine HkdOnline (content script, sống qua nhiều postback — panel bị dựng lại sau mỗi lần
  // tải trang) hỏi kết quả soát của lượt điền sau khi đính kèm xong.
  if (msg?.action === "hkdSecondPass") {
    fetchSecondPass(String(msg.requestId || "")).then(sendResponse, () => sendResponse({ status: "none" }));
    return true;
  }
  // Proxy fetch: popup-iframe gọi API BE qua background để TRÁNH mixed-content blocking
  // (popup nhúng iframe trên trang HTTPS, fetch http:// bị auto-upgrade → ERR_SSL_PROTOCOL_ERROR).
  // Background SW chạy ở context extension thuần, fetch http:// bình thường.
  if (msg?.action === "apiFetch") {
    (async () => {
      try {
        const init = { method: msg.method || "GET", headers: msg.headers || {} };
        if (msg.body != null) init.body = msg.body;
        const res = await fetch(msg.url, init);
        const body = await res.text();
        sendResponse({ ok: res.ok, status: res.status, body });
      } catch (e) {
        sendResponse({ error: e?.message || String(e) });
      }
    })();
    return true; // giữ kênh cho phản hồi async
  }

  // Tải 1 ảnh (nhị phân) từ BE → dataURL base64. apiFetch trả text làm HỎNG nhị phân,
  // nên ảnh phiên QR dùng riêng handler này. GET mở (guard bằng sid bí mật, không cần token).
  if (msg?.action === "fetchImageDataUrl") {
    (async () => {
      try {
        const res = await fetch(msg.url, { headers: msg.headers || {} });
        if (!res.ok) return sendResponse({ error: `HTTP ${res.status}` });
        const blob = await res.blob();
        const dataUrl = await new Promise((resolve, reject) => {
          const r = new FileReader();
          r.onload = () => resolve(r.result);
          r.onerror = () => reject(r.error);
          r.readAsDataURL(blob);
        });
        sendResponse({ ok: true, dataUrl, type: blob.type });
      } catch (e) {
        sendResponse({ error: e?.message || String(e) });
      }
    })();
    return true;
  }

  // ===== Điều phối tách hồ sơ (split) =====
  if (msg?.action === "stageDossierTabAttach") {
    (async () => {
      const tabId = Number(msg.tabId);
      try {
        if (!Number.isInteger(tabId) || tabId <= 0) throw new Error("Không xác định được tab hồ sơ hiện tại.");
        await chrome.tabs.get(tabId); // xác nhận tab vẫn còn trước khi ghi pending
        const files = Array.isArray(msg.files) && msg.files.length ? msg.files : (msg.file ? [msg.file] : []);
        const attachments = Array.isArray(msg.attachments) && msg.attachments.length
          ? msg.attachments
          : (msg.planItem ? [msg.planItem] : []);
        if (!files.length || !attachments.length) throw new Error("Thiếu bộ file/kế hoạch phục hồi cho tab hiện tại.");
        const map = await getPendingMap();
        map[tabId] = {
          files,
          attachments,
          procedure: msg.procedure,
          ts: Date.now(),
          // Lượt reload chuyển từ thao tác trực tiếp sang state machine được tính là lượt đầu tiên.
          recoveryCode: msg.recoveryCode || null,
          recoveryCount: msg.recoveryCode ? 1 : 0,
        };
        if (!await setPendingMap(map)) throw new Error("Không lưu được hàng đợi phục hồi cho tab hiện tại.");
        sendResponse({ ok: true, tabId, ts: map[tabId].ts });
      } catch (e) {
        sendResponse({ error: e?.message || String(e) });
      }
    })();
    return true;
  }
  if (msg?.action === "reloadDossierTabAttach") {
    (async () => {
      const tabId = Number(msg.tabId);
      try {
        if (!Number.isInteger(tabId) || tabId <= 0) throw new Error("Không xác định được tab cần tải lại.");
        const map = await getPendingMap();
        if (!map[tabId]) throw new Error("Tab hiện tại chưa có hàng đợi đính kèm để phục hồi.");
        await chrome.tabs.reload(tabId);
        sendResponse({ ok: true, tabId });
      } catch (e) {
        await withSplitQueueLock(async () => {
          const map = await getPendingMap();
          if (map[tabId]) { delete map[tabId]; await setPendingMap(map); }
          await finishSplitQueueTabUnlocked(tabId, {
            ok: false,
            code: "tab-reload-failed",
            error: e?.message || String(e),
          });
        });
        sendResponse({ error: e?.message || String(e) });
      }
    })();
    return true;
  }
  if (msg?.action === "sweepStaleAttachFileKeys") {
    sweepStaleAttachFileKeys().then((removed) => sendResponse({ ok: true, removed }));
    return true;
  }
  if (msg?.action === "startSplitAttachQueue") {
    (async () => {
      let itemsStorageKey = "";
      try {
        itemsStorageKey = String(msg.itemsStorageKey || "");
        let rawItems = msg.items;
        if (itemsStorageKey) {
          if (itemsStorageKey !== SPLIT_ATTACH_QUEUE_STAGE_KEY) {
            throw new Error("Khóa staging của hàng đợi tách hồ sơ không hợp lệ.");
          }
          const staged = await chrome.storage.local.get(itemsStorageKey);
          rawItems = staged?.[itemsStorageKey]?.items;
          if (!Array.isArray(rawItems)) {
            throw new Error("Không đọc được dữ liệu hàng đợi tách hồ sơ từ storage.");
          }
        }
        const items = Array.isArray(rawItems) ? rawItems.filter(Boolean) : [];
        if (!items.length) throw new Error("Hàng đợi tách hồ sơ không có bundle hợp lệ.");
        const waitForTabId = Number(msg.waitForTabId) || null;
        const result = await withSplitQueueLock(async () => {
          if (waitForTabId) {
            await chrome.tabs.get(waitForTabId);
            const pendingMap = await getPendingMap();
            if (!pendingMap[waitForTabId]) {
              throw new Error("Tab hiện tại chưa có bundle phục hồi trước khi bắt đầu hàng đợi.");
            }
          }
          const state = {
            remaining: items,
            activeTabId: waitForTabId,
            activeItem: waitForTabId ? { ordinal: 1 } : null,
            results: [],
            startedAt: Date.now(),
            runId: String(msg.runId || `split-${Date.now()}`),
            windowId: await splitQueueWindowId(sender, Number(msg.originTabId) || waitForTabId),
          };
          const total = Math.max(Number(msg.totalBundles) || 0, items.length + (waitForTabId ? 1 : 0));
          await startSplitSubmitBook(items, Number(msg.originTabId) || null, total);
          const initialCompleted = Math.max(0, Math.min(total, Number(msg.initialCompleted) || 0));
          const initialSucceeded = Math.max(0, Math.min(initialCompleted, Number(msg.initialSucceeded) || 0));
          if (!await setSplitAttachProgress({
            runId: state.runId,
            originTabId: Number(msg.originTabId) || null,
            procedure: String(msg.procedure || ""),
            status: "running",
            total,
            completed: initialCompleted,
            succeeded: initialSucceeded,
            failed: Math.max(0, initialCompleted - initialSucceeded),
            activeOrdinal: waitForTabId ? 1 : null,
            startedAt: state.startedAt,
            paused: null,
            lastResult: null,
          })) {
            throw new Error(`Không lưu được tiến độ hàng đợi tách hồ sơ: ${lastStorageWriteError}`);
          }
          if (!await setSplitAttachQueue(state)) {
            throw new Error(`Không lưu được hàng đợi tách hồ sơ tuần tự: ${lastStorageWriteError}`);
          }
          return waitForTabId
            ? { ok: true, waiting: true, tabId: waitForTabId, remaining: items.length }
            : await openNextSplitQueueItemUnlocked();
        });
        sendResponse(result);
      } catch (e) {
        sendResponse({ error: e?.message || String(e) });
      } finally {
        if (itemsStorageKey) {
          try { await chrome.storage.local.remove(itemsStorageKey); } catch (_) { /* ignore */ }
        }
      }
    })();
    return true;
  }
  if (msg?.action === "getPendingAttach") {
    (async () => {
      const map = await getPendingMap();
      sendResponse({ pending: map[sender?.tab?.id] || null });
    })();
    return true;
  }
  if (msg?.action === "clearPendingAttach") {
    (async () => {
      const tabId = msg.tabId ?? sender?.tab?.id;
      const result = await withSplitQueueLock(async () => {
        const map = await getPendingMap();
        if (tabId != null && map[tabId]) { delete map[tabId]; await setPendingMap(map); }
        return await finishSplitQueueTabUnlocked(tabId, { ok: true });
      });
      sendResponse({ ok: true, ...result });
    })();
    return true;
  }
  if (msg?.action === "pausePendingAttach") {
    (async () => {
      const tabId = msg.tabId ?? sender?.tab?.id;
      const result = await withSplitQueueLock(async () => {
        const state = await getSplitAttachQueue();
        if (!state || Number(state.activeTabId) !== Number(tabId)) {
          return { paused: false };
        }
        // Giữ nguyên pending + activeTabId để không mở tab kế tiếp. Reload thủ công tab này sẽ đọc
        // lại bundle và chạy lại; đóng tab thì onRemoved mới kết thúc bundle lỗi và chuyển tiếp.
        state.paused = {
          tabId,
          code: msg.code || "attach-failed",
          error: msg.error || "Đính kèm thất bại.",
          pausedAt: Date.now(),
        };
        await updateSplitAttachProgress(state, {
          status: "paused",
          activeOrdinal: Number(state.activeItem?.ordinal) || null,
          paused: {
            ordinal: Number(state.activeItem?.ordinal) || null,
            code: msg.code || "attach-failed",
            error: msg.error || "Đính kèm thất bại.",
          },
        });
        const saved = await setSplitAttachQueue(state);
        return { paused: saved, tabId };
      });
      sendResponse({ ok: true, ...result });
    })();
    return true;
  }
  // Tab của hàng chờ rơi về màn "Chọn phương thức đăng nhập": cổng đã đá phiên. Dừng hàng chờ tại hồ sơ này (giữ pending
  // để làm lại), báo BE giãn nhịp máy này. Báo lặp (tab tải lại, cán bộ bấm thử) chỉ tính một lần.
  if (msg?.action === "splitTabLoggedOut") {
    (async () => {
      const tabId = sender?.tab?.id;
      const result = await withSplitQueueLock(async () => {
        const state = await getSplitAttachQueue();
        if (!state || Number(state.activeTabId) !== Number(tabId)) return { handled: false };
        if (state.paused?.code === PORTAL_LOGGED_OUT_CODE) {
          delete state.paused.resumeAt; // đang chờ mở lại mà cổng vẫn đá → chờ cán bộ đăng nhập
          await setSplitAttachQueue(state);
          return { handled: true, already: true };
        }
        const ordinal = Number(state.activeItem?.ordinal) || null;
        state.paused = { tabId, code: PORTAL_LOGGED_OUT_CODE, pausedAt: Date.now(), resumes: 0 };
        await setSplitAttachQueue(state);
        return { handled: true, already: false, ordinal, host: paceHostOf(msg.url) || String(msg.host || "") };
      });
      sendResponse({ ok: true, ...result });
      if (result.handled && !result.already && result.host) {
        void pacePost("/api/v1/dossiers/pace/kicked", { host: result.host, ordinal: result.ordinal });
      }
    })();
    return true;
  }
  // Content script của tab hàng chờ vừa tải xong một trang thường (không phải màn đăng nhập). Nếu hàng chờ đang dừng vì
  // bị đá thì cán bộ vừa đăng nhập lại: mở lại đúng hồ sơ (giữ nhịp trước). Trang đang mở chính là hồ sơ → làm tại chỗ.
  if (msg?.action === "splitTabLanded") {
    (async () => {
      const tabId = sender?.tab?.id;
      const result = await withSplitQueueLock(async () => {
        const state = await getSplitAttachQueue();
        if (!state || Number(state.activeTabId) !== Number(tabId) || state.paused?.code !== PORTAL_LOGGED_OUT_CODE) {
          return { resume: false };
        }
        const url = state.activeItem?.url;
        // Tab đầu (tab gốc) không có URL hồ sơ riêng: cán bộ tự mở lại, poller đính khi tới bước đính kèm.
        if (!url) return { resume: false };
        if (sameDossierPage(msg.url, url)) {
          delete state.paused;
          await setSplitAttachQueue(state);
          return { resume: true, inPlace: true };
        }
        if (state.paused.resumeAt) return { resume: true, waiting: true }; // đã hẹn giờ mở lại
        state.paused.resumes = (Number(state.paused.resumes) || 0) + 1;
        if (state.paused.resumes > SPLIT_LOGIN_RESUME_MAX) {
          await setSplitAttachQueue(state);
          return { resume: false, exhausted: true };
        }
        return await resumeLoggedOutSplitTabUnlocked(state);
      });
      sendResponse({ ok: true, ...result });
    })();
    return true;
  }
  if (msg?.action === "failPendingAttach") {
    (async () => {
      const tabId = msg.tabId ?? sender?.tab?.id;
      const result = await withSplitQueueLock(async () => {
        const map = await getPendingMap();
        if (tabId != null && map[tabId]) { delete map[tabId]; await setPendingMap(map); }
        return await finishSplitQueueTabUnlocked(tabId, {
          ok: false,
          code: msg.code || "attach-failed",
          error: msg.error || "Đính kèm thất bại.",
        });
      });
      sendResponse({ ok: true, ...result });
    })();
    return true;
  }
  // Nút "Đã nộp hết, đánh giá": cú bấm của tab còn lại bị lọt (Enter, nút lạ) → cán bộ tự chốt.
  if (msg?.action === "splitSubmitRelease") {
    (async () => {
      let dossierId = "";
      await mutateSubmitStore(SPLIT_SUBMIT_KEY, (book) => {
        if (book && !book.released && book.tabs.length) {
          book.released = true;
          dossierId = book.dossierId;
        }
        return book || null;
      });
      if (dossierId) await markRatingPending(dossierId, sender?.tab?.id);
      sendResponse({ ok: !!dossierId });
    })();
    return true;
  }
  if (msg?.action === "clearAllPendingAttach") {
    (async () => {
      await withSplitQueueLock(async () => {
        await setPendingMap({});
        await clearSplitAttachQueue();
        try {
          await chrome.storage.local.remove([SPLIT_ATTACH_QUEUE_STAGE_KEY, SPLIT_ATTACH_PROGRESS_KEY]);
        } catch (_) { /* ignore */ }
      });
      sendResponse({ ok: true });
    })();
    return true;
  }
});

// Kéo file phiên QR về dataURL theo CHUNK qua Port (thay cho fetchImageDataUrl gửi 1 cục).
// chrome.runtime message có trần kích thước (~64MB); file lớn (PDF 65MB → base64 ~87MB) gửi 1
// message sẽ HỤT → popup không nhận được. Port stream từng mảnh nhỏ để vượt trần này.
chrome.runtime.onConnect.addListener((port) => {
  if (port.name !== "filePull") return;
  port.onMessage.addListener(async (msg) => {
    try {
      // PHẢI có timeout: fetch trần treo vô hạn thì port không bao giờ settle, popup coi như
      // đang kéo dở và KHÔNG thử lại → file "gửi rồi mà không thấy". 60s đủ cho PDF scan qua 4G.
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 60000);
      let res;
      try {
        res = await fetch(msg.url, { headers: msg.headers || {}, signal: ctrl.signal });
      } finally {
        clearTimeout(timer);
      }
      if (!res.ok) {
        console.warn("[BG] Kéo tệp phiên QR lỗi:", res.status, msg.url);
        port.postMessage({ error: `HTTP ${res.status}` });
        return;
      }
      const blob = await res.blob();
      const dataUrl = await new Promise((resolve, reject) => {
        const r = new FileReader();
        r.onload = () => resolve(r.result);
        r.onerror = () => reject(r.error);
        r.readAsDataURL(blob);
      });
      port.postMessage({ meta: true, type: blob.type });
      const CHUNK = 4 * 1024 * 1024; // 4MB/mảnh — an toàn dưới trần message
      for (let i = 0; i < dataUrl.length; i += CHUNK) {
        port.postMessage({ chunk: dataUrl.slice(i, i + CHUNK) });
      }
      port.postMessage({ done: true });
    } catch (e) {
      try { port.postMessage({ error: e?.message || String(e) }); } catch (_) { /* port đã đóng */ }
    }
  });
});

// ===== Tự cập nhật: kiểm tra ở BACKGROUND, không phụ thuộc panel =====
//
// Bản đầu đặt phép kiểm trong panel (`popup.js`), mà panel chỉ nối tới agent khi
// cán bộ đã mở nó và chọn thủ tục trên trang cổng (`ensureScanAgentConnected`
// chỉ được gọi từ `selectProcedure`). Máy nào cài xong rồi để đó thì extension
// KHÔNG BAO GIỜ biết có bản mới — đo 2026-09-12: đĩa đã có 1.17.0.16 mà trình
// duyệt vẫn đứng ở 1.17.0.15 sau 45 giây.
//
// Service worker thì luôn được `chrome.alarms` đánh thức, không cần ai mở gì.
const ALARM_CAP_NHAT = "hcc-kiem-ban-moi";
const NHIP_KIEM_PHUT = 1;
// Máy không có thao tác nào suốt ngần này thì coi là rảnh. Đây chính là "chờ nó
// không hoạt động bao lâu rồi mới cập nhật" — nạp lại giữa lúc cán bộ đang làm
// là cắt ngang công việc, mà thứ đang chờ chỉ là một bản vá.
const NGUONG_RANH_GIAY = 60;
const CONG_AGENT = [28147, 28148, 28149, 28150, 28151];

function datLichKiemBanMoi() {
  try { chrome.alarms.create(ALARM_CAP_NHAT, { periodInMinutes: NHIP_KIEM_PHUT }); }
  catch (e) { console.warn("[BG] khong dat duoc lich kiem ban moi:", e); }
}
chrome.runtime.onInstalled.addListener(datLichKiemBanMoi);
chrome.runtime.onStartup.addListener(datLichKiemBanMoi);
chrome.runtime.onStartup.addListener(() => { void sweepStaleAttachFileKeys(); });
chrome.runtime.onInstalled.addListener(() => { void sweepStaleAttachFileKeys(); });
datLichKiemBanMoi(); // và ngay khi service worker vừa dậy

chrome.alarms.onAlarm.addListener((a) => {
  if (a?.name === ALARM_CAP_NHAT) void kiemBanMoi();
});

// ── Nút "Cập nhật" chủ động trên panel ──────────────────────────────────────
// Mặc định vẫn là tự nạp lại khi máy rảnh NGUONG_RANH_GIAY giây (kiemBanMoi) — bao được đa số ca. Cán bộ
// ngồi làm liên tục thì có khi cả buổi không rảnh, nên mỗi nhịp kiểm ghi "bản mới đang chờ" vào storage;
// panel đọc + nghe storage.onChanged để hiện nút cho cán bộ tự chọn lúc cập nhật.
const KHOA_BAN_CHO = "hcc_ban_moi_cho";                  // { version, luc }
const KHOA_TAI_LAI_TAB = "hcc_tai_lai_tab_sau_cap_nhat"; // { tabId, luc }
const TUOI_TAI_LAI_TAB_MS = 2 * 60 * 1000;

async function ghiBanCho(version) {
  try {
    const cu = (await chrome.storage.local.get(KHOA_BAN_CHO))?.[KHOA_BAN_CHO];
    // Cùng bản thì khỏi ghi lại mỗi phút — mỗi lần ghi là một storage.onChanged bắn tới mọi panel.
    if (cu && cu.version === version) return;
    await chrome.storage.local.set({ [KHOA_BAN_CHO]: { version, luc: Date.now() } });
  } catch (e) { /* mất nút thì chỉ là chờ tới lúc máy rảnh như cũ */ }
}

async function boBanCho() {
  try { await chrome.storage.local.remove(KHOA_BAN_CHO); } catch (e) { /* ignore */ }
}

// Panel vừa nghe agent báo có bản mới trên đĩa → kiểm NGAY, khỏi chờ nhịp 1 phút. kiemBanMoi tự giữ mọi
// luật "chỉ nạp lại khi rảnh", nên gọi thêm lần nào cũng an toàn.
chrome.runtime.onMessage.addListener((msg) => {
  if (msg?.action === "hccKiemBanMoiNgay") void kiemBanMoi();
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.action !== "hccCapNhatNgay") return;
  (async () => {
    const d = await hoiAgent();
    const trenDia = d?.ext_versions?.[chrome.runtime.id];
    // Chỉ nạp lại khi trên đĩa THẬT SỰ có bản khác. Nút còn treo sau khi đã lên bản rồi thì thôi — nạp lại
    // vô ích là tải lại trang cổng oan.
    if (typeof trenDia !== "string" || !trenDia || trenDia === chrome.runtime.getManifest().version) {
      if (d) await boBanCho();
      sendResponse({ ok: false, lyDo: d ? "da-moi-nhat" : "khong-thay-agent" });
      return;
    }
    const tabId = Number(msg.tabId) || sender?.tab?.id || 0;
    if (tabId) {
      try { await chrome.storage.local.set({ [KHOA_TAI_LAI_TAB]: { tabId, luc: Date.now() } }); }
      catch (e) { /* không tải lại được tab thì panel mọc lại ở lần điều hướng kế tiếp */ }
    }
    sendResponse({ ok: true, version: trenDia });
    // Cán bộ đã xác nhận nên KHÔNG hỏi mayDangRanh / coTabNaoDangLamViec nữa. Gỡ panel khắp nơi trước (nạp
    // lại không làm panel biến mất, chỉ làm nó chết bên trong), rồi nạp lại.
    await goPanelMoiTab();
    console.info("[BG] Can bo bam Cap nhat - nap lai de len ban", trenDia);
    setTimeout(() => chrome.runtime.reload(), 150); // để câu trả lời kịp về panel
  })();
  return true;
});

// Service worker MỚI sau khi nạp lại: tải lại đúng tab cán bộ vừa bấm "Cập nhật". Content script bản mới
// chỉ được tiêm khi trang tải lại; cờ "panel đang mở" vẫn giữ nên panel mọc lại như trước. Chỉ tin mốc còn
// mới — mốc sót lại (trình duyệt tắt ngang) không được tải lại trang oan lúc mở máy hôm sau.
(async () => {
  try {
    const kho = await chrome.storage.local.get([KHOA_TAI_LAI_TAB, KHOA_BAN_CHO]);
    if (kho?.[KHOA_BAN_CHO]?.version === chrome.runtime.getManifest().version) await boBanCho();
    const r = kho?.[KHOA_TAI_LAI_TAB];
    if (!r) return;
    await chrome.storage.local.remove(KHOA_TAI_LAI_TAB);
    if (Date.now() - Number(r.luc || 0) > TUOI_TAI_LAI_TAB_MS) return;
    await chrome.tabs.reload(Number(r.tabId));
  } catch (e) {
    console.warn("[BG] Khong tai lai duoc tab sau khi cap nhat:", e?.message || e);
  }
})();

// Dò agent trên dải cổng của nó. KHÔNG cần token: /v1/ping là endpoint duy nhất
// không xác thực, và agent trả Access-Control-Allow-Origin: * nên service worker
// gọi được bằng CORS thường, không cần host_permissions cho 127.0.0.1.
async function hoiAgent() {
  // Kèm version ĐANG CHẠY của chính mình: agent chuyển lên CMS để trang Máy biết
  // Chrome đang chạy bản nào (khác bản trên đĩa khi chưa nạp lại). Agent bản cũ
  // bỏ qua query lạ, phản hồi ping không đổi (scan-bridge docs/local-api.md §1).
  const truyVan = `ext_id=${encodeURIComponent(chrome.runtime.id)}` +
    `&ext_ver=${encodeURIComponent(chrome.runtime.getManifest().version)}`;
  for (const cong of CONG_AGENT) {
    try {
      const ctrl = new AbortController();
      const hen = setTimeout(() => ctrl.abort(), 800);
      const res = await fetch(`http://127.0.0.1:${cong}/v1/ping?${truyVan}`, { signal: ctrl.signal });
      clearTimeout(hen);
      if (!res.ok) continue;
      const d = await res.json();
      if (d && d.app === "scan-bridge-agent") return d;
    } catch (e) { /* cổng này không có agent — thử cổng sau */ }
  }
  return null;
}

// Máy có đang rảnh không — theo thao tác chuột/phím của CẢ MÁY, không chỉ tab này.
async function mayDangRanh() {
  try {
    const tt = await chrome.idle.queryState(NGUONG_RANH_GIAY);
    return tt === "idle" || tt === "locked";
  } catch (e) {
    return false; // hỏi không được thì coi như đang dùng
  }
}

async function kiemBanMoi() {
  const d = await hoiAgent();
  if (!d) return;
  // Tra version CỦA CHÍNH MÌNH bằng chrome.runtime.id — agent giữ nhiều
  // extension, mỗi cái một version.
  const trenDia = d.ext_versions && d.ext_versions[chrome.runtime.id];
  if (typeof trenDia !== "string" || !trenDia) return;
  if (trenDia === chrome.runtime.getManifest().version) { await boBanCho(); return; }
  // Có bản mới đang chờ → panel hiện nút "Cập nhật" (cán bộ đang làm thì còn lâu mới tới lúc máy rảnh).
  await ghiBanCho(trenDia);

  if (!(await mayDangRanh())) return;
  if (await coTabNaoDangLamViec()) return;

  // Gỡ panel khắp nơi trước khi nạp lại: nạp lại KHÔNG làm panel biến mất, nó
  // chỉ chết bên trong (xem coTabNaoDangLamViec). Gỡ đi thì hỏng thành nhìn
  // thấy được, và cờ panelOpenKey được giữ nên panel tự mọc lại ở lần điều
  // hướng kế tiếp.
  await goPanelMoiTab();
  console.info("[BG] Nap lai de len ban", trenDia);
  chrome.runtime.reload();
}

// Cầu nối SurveyJS (content/surveyjs-main.js, MAIN world) vắng trên trang Cổng DVC quốc gia mới — trang tải lúc
// extension đang nạp lại, hoặc mở trước khi extension chạy, rồi chỉ bộ script isolated được tiêm lại — thì
// content/fill-surveyjs.js nhờ tiêm lại nhóm MAIN của manifest vào đúng frame. Chỉ tiêm khi trang thật sự chưa có:
// tiêm chồng lên bản đang sống thì phần chặn hộp chọn tệp tách làm hai trạng thái, hộp chọn tệp của máy bật lên lúc
// đính kèm. Auto Fill không có host_permissions *.gov.vn → tiêm nhờ quyền activeTab (cán bộ đã bấm icon trên tab
// này); chưa có quyền thì executeScript lỗi, báo không tiêm được.
const SJS_MAIN_FILE = "content/surveyjs-main.js";
async function injectSurveyJsMain(sender) {
  const tabId = sender?.tab?.id;
  let host = "";
  try { host = new URL(sender?.url || sender?.tab?.url || "").hostname; } catch (e) { /* không có URL */ }
  if (tabId == null || host !== "dichvucong.gov.vn") return { ok: false, error: "not-dvcqg" };
  const group = (chrome.runtime.getManifest().content_scripts || [])
    .find((cs) => cs.world === "MAIN" && (cs.js || []).includes(SJS_MAIN_FILE));
  if (!group) return { ok: false, error: "no-group" };
  const target = { tabId, frameIds: [sender.frameId ?? 0] };
  const [probe] = await chrome.scripting.executeScript({
    target, world: "MAIN", func: () => typeof window.__HCC_SJS_HANDLER__ === "function",
  });
  if (probe?.result) return { ok: true, injected: false };
  await chrome.scripting.executeScript({ target, world: "MAIN", files: group.js });
  console.info("[BG] Đã tiêm lại cầu nối SurveyJS vào tab", tabId);
  return { ok: true, injected: true };
}

// Hàm có tên (không viết listener nặc danh): test cắt background.js theo mốc listener nặc danh đầu tiên.
function onInjectSurveyJsMain(msg, sender, sendResponse) {
  if (msg?.action !== "injectSurveyJsMain") return undefined;
  injectSurveyJsMain(sender)
    .then(sendResponse)
    .catch((e) => sendResponse({ ok: false, error: String(e?.message || e) }));
  return true;
}
chrome.runtime.onMessage.addListener(onInjectSurveyJsMain);

// Nút "Đăng xuất khỏi dịch vụ công" (chân panel): cùng việc với nút "Gỡ chặn đăng nhập VNeID" của trợ lý
// (tro-ly-nguoi-dan-extension-main/background.js clearVneidBlock). Tường lửa trước sso.dancuquocgia.gov.vn trả "URL được
// yêu cầu đã bị từ chối…", hoặc VNeID xoay mãi, khi trình duyệt giữ cookie/dữ liệu trang cũ của các miền đăng nhập →
// xoá sạch dữ liệu trang của ĐÚNG các miền đó + miền đơn vị cổng tab đang mở, trong kho cookie của tab (kể cả ẩn danh).
const DVC_LOGOUT_DOMAINS = Object.freeze(["dancuquocgia.gov.vn", "dichvucong.gov.vn", "bocongan.gov.vn"]);
const DVC_LOGOUT_HOSTS = Object.freeze([
  "sso.dancuquocgia.gov.vn", "dancuquocgia.gov.vn", "dichvucong.gov.vn", "lienthong.dichvucong.gov.vn",
  "dichvucong.bocongan.gov.vn",
]);
const DVC_LOGOUT_TAB_MESSAGE_TIMEOUT_MS = 3000;
const DVC_LOGOUT_STORAGE_TIMEOUT_MS = 10000;

function dvcLogoutGovHost(url) {
  try {
    const u = new URL(String(url || ""));
    const host = u.hostname.toLowerCase();
    return u.protocol === "https:" && host.endsWith(".gov.vn") ? host : "";
  } catch (_) { return ""; }
}

// Miền đơn vị = 3 nhãn cuối. "gov.vn" trần không bao giờ là miền đơn vị.
function dvcLogoutUnitDomain(host) {
  const labels = String(host || "").replace(/^\./, "").toLowerCase().split(".").filter(Boolean);
  if (labels.length < 3 || labels.slice(-2).join(".") !== "gov.vn") return "";
  return labels.slice(-3).join(".");
}

function dvcLogoutInDomains(host, domains) {
  const h = String(host || "").replace(/^\./, "").toLowerCase();
  return !!h && domains.some((d) => h === d || h.endsWith(`.${d}`));
}

function dvcLogoutWithin(promise, ms) {
  let timer;
  return Promise.race([
    promise,
    new Promise((_, reject) => { timer = setTimeout(() => reject(new Error("timeout")), ms); }),
  ]).finally(() => clearTimeout(timer));
}

async function dvcLogoutCookieStoreId(tabId) {
  if (!Number.isInteger(Number(tabId)) || Number(tabId) <= 0) return null;
  const stores = await chrome.cookies.getAllCookieStores();
  return stores.find((store) => Array.isArray(store?.tabIds)
    && store.tabIds.some((id) => Number(id) === Number(tabId)))?.id || null;
}

// Cookie phân vùng + localStorage/IndexedDB của các origin. Firefox không nhận bộ lọc `origins` → thử `hostnames`.
async function dvcLogoutRemoveData(origins, dataTypes) {
  try {
    await chrome.browsingData.remove({ origins }, dataTypes);
  } catch (error) {
    const hostnames = origins.map((o) => o.replace(/^https:\/\//, ""));
    try { await chrome.browsingData.remove({ hostnames }, dataTypes); } catch (_) { throw error; }
  }
}

async function logoutDvcPortals(tabId) {
  let tabHost = "";
  try { tabHost = dvcLogoutGovHost((await chrome.tabs.get(Number(tabId)))?.url); } catch (_) { /* tab đã đóng */ }
  const domains = [...DVC_LOGOUT_DOMAINS];
  const unit = dvcLogoutUnitDomain(tabHost);
  if (unit && !domains.includes(unit)) domains.push(unit);

  // sessionStorage gắn với tab, xoá từ ngoài không tới → xoá trong trang trước khi rời trang (content.js giữ trạng thái
  // mở / thu nhỏ panel).
  if (tabHost && dvcLogoutInDomains(tabHost, domains)) {
    try {
      await dvcLogoutWithin(
        chrome.tabs.sendMessage(Number(tabId), { action: "hccClearPortalWebStorage" }, { frameId: 0 }),
        DVC_LOGOUT_TAB_MESSAGE_TIMEOUT_MS,
      );
    } catch (_) { /* trang chặn/treo không trả lời: dữ liệu origin vẫn xoá bên dưới */ }
  }

  const storeId = await dvcLogoutCookieStoreId(tabId).catch(() => null);
  const query = storeId ? { storeId } : {};
  const inScope = (cookie) => !!cookie?.name
    && dvcLogoutInDomains(String(cookie.domain || "").replace(/^\./, "").toLowerCase(), domains);
  const cookieKey = (cookie) => [cookie.domain, cookie.path, cookie.name, JSON.stringify(cookie.partitionKey || null)].join("|");
  let cookies = [];
  let queryError = "";
  try { cookies = (await chrome.cookies.getAll(query)).filter(inScope); } catch (error) { queryError = error?.message || String(error); }
  const origins = new Set([...DVC_LOGOUT_HOSTS, ...(tabHost ? [tabHost] : [])].map((host) => `https://${host}`));
  let removed = 0;
  const notRemoved = new Set();
  await Promise.all(cookies.map(async (cookie) => {
    const host = String(cookie.domain || "").replace(/^\./, "").toLowerCase();
    origins.add(`https://${host}`);
    const path = String(cookie.path || "/");
    const details = { url: `https://${host}${path.startsWith("/") ? path : `/${path}`}`, name: cookie.name };
    if (cookie.storeId || storeId) details.storeId = cookie.storeId || storeId;
    if (cookie.partitionKey) details.partitionKey = cookie.partitionKey;
    try {
      if (await chrome.cookies.remove(details)) removed += 1;
      else notRemoved.add(cookieKey(cookie));
    } catch (_) { notRemoved.add(cookieKey(cookie)); }
  }));
  // remove trả null cả khi cookie đã mất trước đó → chỉ tính là sót nếu quét lại vẫn còn đúng cookie đó.
  let leftNames = [];
  if (notRemoved.size) {
    try {
      leftNames = (await chrome.cookies.getAll(query)).filter((cookie) => inScope(cookie) && notRemoved.has(cookieKey(cookie)))
        .map((cookie) => String(cookie.name).slice(0, 40));
    } catch (_) { leftNames = [...notRemoved].map((key) => key.split("|")[2].slice(0, 40)); }
  }

  let storageError = "";
  try {
    await dvcLogoutWithin(dvcLogoutRemoveData([...origins], { cookies: true, localStorage: true, indexedDB: true }),
      DVC_LOGOUT_STORAGE_TIMEOUT_MS);
  } catch (error) { storageError = error?.message || String(error); }
  // Bộ nhớ đệm + service worker: hồ sơ trình duyệt lớn có thể mất hàng chục giây → chạy nền, không tính vào kết quả.
  dvcLogoutRemoveData([...origins], { cacheStorage: true, serviceWorkers: true, cache: true })
    .catch((error) => console.warn("[BG] Đăng xuất DVC: chưa xoá được bộ nhớ đệm", error?.message || error));

  const reason = queryError ? `cookie: ${queryError}`
    : storageError ? `dữ liệu trang: ${storageError}`
      : leftNames.length ? `còn cookie ${leftNames.slice(0, 5).join(", ")}` : "";
  if (reason) console.warn("[BG] Đăng xuất DVC chưa sạch:", reason);
  return { ok: !reason, removed, leftNames, reason, domains };
}

function onLogoutDvcPortals(msg, sender, sendResponse) {
  if (msg?.action !== "hccLogoutDvcPortals") return undefined;
  logoutDvcPortals(Number(msg.tabId) || sender?.tab?.id)
    .then(sendResponse)
    .catch((error) => sendResponse({ ok: false, reason: error?.message || String(error) }));
  return true;
}
chrome.runtime.onMessage.addListener(onLogoutDvcPortals);
