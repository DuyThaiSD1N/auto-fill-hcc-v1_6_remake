const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");
const assert = require("node:assert/strict");

// Nút "Gỡ chặn đăng nhập VNeID" (cuối trang Cài đặt): xoá dữ liệu trang của các miền đăng nhập + cổng tab đang làm,
// cùng việc với nút của extension handfree.
const root = path.join(__dirname, "..");
const manifest = JSON.parse(fs.readFileSync(path.join(root, "manifest.json"), "utf8"));
const settingsHtml = fs.readFileSync(path.join(root, "settings.html"), "utf8");
const settingsJs = fs.readFileSync(path.join(root, "settings.js"), "utf8");
const popupJs = fs.readFileSync(path.join(root, "popup.js"), "utf8");

test("manifest có quyền cookie/dữ liệu trang cho các cổng gov.vn", () => {
  assert.ok(manifest.permissions.includes("cookies"));
  assert.ok(manifest.permissions.includes("browsingData"));
  assert.ok(manifest.host_permissions.includes("https://*.gov.vn/*"));
});

test("thẻ Sửa lỗi đăng nhập nằm cuối trang Cài đặt, có nút Gỡ chặn", () => {
  const titles = [...settingsHtml.matchAll(/<h2 id="[^"]+">([^<]+)<\/h2>/g)].map((m) => m[1]);
  assert.equal(titles[titles.length - 1], "Sửa lỗi đăng nhập");
  assert.match(settingsHtml, /id="vneidUnblockBtn"[^>]*>|<button id="vneidUnblockBtn"/);
});

test("popup mở Cài đặt kèm id tab cổng đang làm", () => {
  const code = popupJs.replace(/\/\/.*$/gm, "");
  assert.match(code, /settingsBtn\?\.addEventListener\("click", async \(\) => \{[\s\S]{0,200}getTargetTabId\(\)[\s\S]{0,200}settings\.html\$\{tabId \? `\?tab=\$\{tabId\}` : ""\}/);
});

function loadUnblock({ cookies, hangCache = false, tabs = [] }) {
  const removals = [];
  const browsingData = [];
  const jar = cookies.map((c) => ({ path: "/", storeId: "0", ...c }));
  const chrome = {
    cookies: {
      async getAllCookieStores() { return [{ id: "0", tabIds: tabs.map((t) => t.id) }]; },
      async getAll() { return jar.slice(); },
      async remove(details) {
        removals.push(details);
        const host = new URL(details.url).hostname;
        const i = jar.findIndex((c) => c.name === details.name
          && (host === c.domain.replace(/^\./, "") || host.endsWith(c.domain.replace(/^\./, ""))));
        if (i < 0) return null;
        jar.splice(i, 1);
        return { name: details.name };
      },
    },
    browsingData: {
      async remove(options, dataTypes) {
        browsingData.push({ options, dataTypes });
        if (hangCache && dataTypes.cache) await new Promise(() => {});
      },
    },
    tabs: {
      async get(id) { return tabs.find((t) => t.id === id); },
      async query() { return tabs; },
    },
  };
  const start = settingsJs.indexOf("const VNEID_BLOCK_DOMAINS");
  const end = settingsJs.indexOf("function showVneidUnblockStatus(");
  const context = {
    chrome, console, setTimeout, clearTimeout, Promise, URL, URLSearchParams, JSON, Number, String, Array, Set, Date,
    document: { getElementById: () => null },
    location: { search: "" },
  };
  vm.runInNewContext(`${settingsJs.slice(start, end)}\nglobalThis.api = { clearVneidBlock, vneidUnblockTargetTab };`, context);
  return { api: context.api, removals, browsingData, location: context.location };
}

const COOKIES = [
  { name: "TS01sso", domain: ".dancuquocgia.gov.vn" },
  { name: "dvc-session", domain: "dichvucong.gov.vn" },
  { name: "bca", domain: "dichvucong.bocongan.gov.vn" },
  { name: "justice-session", domain: "dichvucongnganhtuphap.moj.gov.vn" },
  { name: "SESSIONID", domain: "dichvucongbyt.moh.gov.vn" },
  { name: "gov-wide", domain: ".gov.vn" },
  { name: "staff", domain: "trolyhoso-hcc-admin.tiengnoi.vn" },
];
const MOJ_TAB = { id: 9, windowId: 1, url: "https://dichvucongnganhtuphap.moj.gov.vn/nop-ho-so/1", lastAccessed: 2 };

test("xoá VNeID/DVCQG/Bộ Công an + cổng của tab đang làm, không đụng cổng khác", async () => {
  const { api, removals, browsingData } = loadUnblock({ cookies: COOKIES, tabs: [MOJ_TAB] });
  const res = await api.clearVneidBlock(MOJ_TAB);
  assert.equal(res.ok, true);
  assert.deepEqual([...res.domains], ["dancuquocgia.gov.vn", "dichvucong.gov.vn", "bocongan.gov.vn", "moj.gov.vn"]);
  const removed = removals.map((d) => d.name);
  for (const name of ["TS01sso", "dvc-session", "bca", "justice-session"]) assert.ok(removed.includes(name), `phải xoá ${name}`);
  for (const name of ["SESSIONID", "gov-wide", "staff"]) assert.equal(removed.includes(name), false, `không được xoá ${name}`);
  assert.ok(removals.every((d) => d.storeId === "0"), "xoá đúng kho cookie của tab");
  assert.deepEqual({ ...browsingData[0].dataTypes }, { cookies: true, localStorage: true, indexedDB: true });
  assert.ok(browsingData[0].options.origins.includes("https://sso.dancuquocgia.gov.vn"));
  assert.equal(browsingData[0].options.origins.some((o) => o.includes("moh.gov.vn")), false);
});

test("xoá bộ nhớ đệm chậm/treo KHÔNG làm nút báo chưa sạch", async () => {
  const { api } = loadUnblock({ cookies: COOKIES, hangCache: true, tabs: [MOJ_TAB] });
  const res = await api.clearVneidBlock(MOJ_TAB);
  assert.equal(res.ok, true);
  assert.equal(res.reason, "");
});

test("tab cổng: ưu tiên ?tab= do popup gửi, không có thì lấy tab gov.vn dùng gần nhất", async () => {
  const other = { id: 5, url: "https://dichvucong.gov.vn/", lastAccessed: 9 };
  const loaded = loadUnblock({ cookies: [], tabs: [MOJ_TAB, other] });
  assert.equal((await loaded.api.vneidUnblockTargetTab()).id, 5);
  loaded.location.search = "?tab=9";
  assert.equal((await loaded.api.vneidUnblockTargetTab()).id, 9);
});

test("bấm hai lần mới xoá, xoá xong đưa tab cổng về trang chủ DVCQG", () => {
  const code = settingsJs.slice(settingsJs.indexOf("async function runVneidUnblock("));
  assert.match(code, /Bấm lần nữa để xác nhận/);
  assert.match(code, /chrome\.tabs\.update\(tab\.id, \{ url: VNEID_DVC_HOME_URL, active: true \}\)/);
});
