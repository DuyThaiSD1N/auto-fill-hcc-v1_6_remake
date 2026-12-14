// Nút "Đăng xuất khỏi dịch vụ công" ở chân panel — cùng việc với nút "Gỡ chặn đăng nhập VNeID" của trợ lý.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");
const assert = require("node:assert/strict");

const root = path.resolve(__dirname, "..");
const background = fs.readFileSync(path.join(root, "background.js"), "utf8");
const popup = fs.readFileSync(path.join(root, "popup.js"), "utf8");
const html = fs.readFileSync(path.join(root, "popup.html"), "utf8");
const content = fs.readFileSync(path.join(root, "content.js"), "utf8");

const COOKIES = [
  { name: "sso-session", domain: ".sso.dancuquocgia.gov.vn", path: "/", storeId: "0" },
  { name: "dvc-session", domain: "dichvucong.gov.vn", path: "/", storeId: "0" },
  { name: "bca-session", domain: "dichvucong.bocongan.gov.vn", path: "/", storeId: "0" },
  { name: "justice-session", domain: "dichvucongnganhtuphap.moj.gov.vn", path: "/", storeId: "0" },
  { name: "moh-session", domain: "dichvucong.moh.gov.vn", path: "/", storeId: "0" },
  { name: "staff-session", domain: "trolyhoso-hcc.tiengnoi.vn", path: "/", storeId: "0" },
];

function runtime({ tabUrl = "https://dichvucongnganhtuphap.moj.gov.vn/ho-so", originsUnsupported = false } = {}) {
  const block = background.slice(background.indexOf("const DVC_LOGOUT_DOMAINS"));
  const listeners = [];
  const removedCookies = [];
  const dataRemovals = [];
  const tabMessages = [];
  const chrome = {
    runtime: { onMessage: { addListener: (fn) => listeners.push(fn) } },
    tabs: {
      get: async () => ({ id: 99, url: tabUrl }),
      sendMessage: async (tabId, message) => { tabMessages.push({ tabId, message }); return { ok: true }; },
    },
    cookies: {
      getAllCookieStores: async () => [{ id: "0", tabIds: [99] }],
      getAll: async () => COOKIES.filter((c) => !removedCookies.includes(c.name)),
      remove: async (details) => { removedCookies.push(details.name); return details; },
    },
    browsingData: {
      remove: async (options, dataTypes) => {
        if (originsUnsupported && options.origins) throw new Error("origins not supported");
        dataRemovals.push({ options, dataTypes });
      },
    },
  };
  const context = vm.createContext({ chrome, console: { warn() {} }, setTimeout, clearTimeout, URL, Promise });
  vm.runInContext(block, context);
  const dispatch = (msg) => new Promise((resolve) => {
    for (const fn of listeners) if (fn(msg, {}, resolve) === true) return;
    resolve(undefined);
  });
  return { dispatch, removedCookies, dataRemovals, tabMessages };
}

test("xoá dữ liệu VNeID / DVCQG / BCA + cổng đang mở, không đụng cổng khác", async () => {
  const rt = runtime();
  const res = await rt.dispatch({ action: "hccLogoutDvcPortals", tabId: 99 });
  assert.equal(res.ok, true);
  assert.deepEqual([...res.domains], ["dancuquocgia.gov.vn", "dichvucong.gov.vn", "bocongan.gov.vn", "moj.gov.vn"]);
  for (const n of ["sso-session", "dvc-session", "bca-session", "justice-session"]) {
    assert.ok(rt.removedCookies.includes(n), `phải xoá ${n}`);
  }
  for (const n of ["moh-session", "staff-session"]) assert.equal(rt.removedCookies.includes(n), false, `không xoá ${n}`);
  const first = rt.dataRemovals[0];
  assert.ok(first.options.origins.includes("https://sso.dancuquocgia.gov.vn"));
  assert.ok(first.options.origins.includes("https://dichvucongnganhtuphap.moj.gov.vn"));
  assert.equal(first.options.origins.some((o) => o.includes("moh.gov.vn")), false);
  assert.deepEqual({ ...first.dataTypes }, { cookies: true, localStorage: true, indexedDB: true });
  assert.deepEqual(rt.tabMessages.map((m) => m.message.action), ["hccClearPortalWebStorage"]);
});

test("Firefox không nhận bộ lọc origins → xoá theo hostnames, vẫn báo sạch", async () => {
  const rt = runtime({ originsUnsupported: true });
  const res = await rt.dispatch({ action: "hccLogoutDvcPortals", tabId: 99 });
  assert.equal(res.ok, true);
  assert.ok(rt.dataRemovals[0].options.hostnames.includes("sso.dancuquocgia.gov.vn"));
});

test("tab không phải cổng gov: không gửi lệnh vào trang, vẫn xoá miền đăng nhập", async () => {
  const rt = runtime({ tabUrl: "chrome://newtab/" });
  const res = await rt.dispatch({ action: "hccLogoutDvcPortals", tabId: 99 });
  assert.equal(res.ok, true);
  assert.equal(rt.tabMessages.length, 0);
  assert.equal(rt.removedCookies.includes("justice-session"), false);
});

test("nút nằm dưới hàng Hướng dẫn / Cài đặt, bấm hai lần, xong về trang chủ DVCQG", () => {
  const dock = html.slice(html.indexOf('class="bottom-dock"'));
  assert.match(dock, /id="settingsBtn"[\s\S]*?<\/div>\s*(?:<!--[\s\S]*?-->\s*)?<div class="dvc-logout-row">[\s\S]*?id="dvcLogoutBtn"/);
  assert.match(dock, />Đăng xuất khỏi dịch vụ công</);
  const start = popup.indexOf("async function runDvcLogout(");
  const block = popup.slice(start, popup.indexOf('const agencyFillBtn', start));
  assert.match(block, /action: "hccLogoutDvcPortals"/);
  assert.match(block, /Bấm lần nữa để xác nhận/);
  assert.match(block, /url: DVC_HOME_URL/);
  assert.match(content, /msg\?\.action === "hccClearPortalWebStorage"[\s\S]{0,300}if \(!IS_TOP_FRAME\) return;/);
});
