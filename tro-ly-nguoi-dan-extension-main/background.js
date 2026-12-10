// Service worker — bấm icon extension → mở/đóng khung Trợ lý trên trang.
//
// Hai chế độ khung (xem lib/panelMode.js):
//   push      — iframe đẩy trang sang trái, do content.js dựng. MẶC ĐỊNH.
//   sidepanel — khung bên của chính trình duyệt (chrome.sidePanel).
// Ở chế độ sidepanel, cú bấm icon do CHROME xử lý (openPanelOnActionClick=true)
// nên listener dưới đây KHÔNG chạy. Cố tự mở bằng sidePanel.open() trong listener
// là hỏng: hàm đó đòi user gesture, mà đọc cài đặt là async nên gesture đã mất.

importScripts("lib/panelMode.js");
// config.js: base BE + failover (dùng chung với sidebar). submitClickReporter: gửi mốc nộp hồ sơ.
importScripts("api/config.js", "lib/submitClickReporter.js");
// Ảnh chụp form (content/form-snapshot); dùng refreshAuth của submitClickReporter.
importScripts("lib/formSnapshotOutbox.js");
const PM = globalThis.__TLND_PANEL_MODE__;

// Bấm icon. Content script còn sống thì chỉ bật/tắt panel như trước.
//
// Tab mở từ TRƯỚC lần nạp lại extension (tự cập nhật, bấm "⬆ Cập nhật", nạp tay ở chrome://extensions)
// giữ content script MỒ CÔI: mọi message tới nó hỏng ("Receiving end does not exist"), nên trước đây bấm
// icon im lặng và cán bộ phải tự tải lại trang. Giờ tiêm lại ĐỦ bộ file theo đúng thứ tự manifest rồi gửi
// lại. Đo 2026-09-14 trên Chrome 151: bản tiêm lại chạy trong isolated world MỚI (cờ window.__TLND_*__ của
// bản mồ côi không còn), nên các guard chống nạp trùng không chặn.
//
// Chỉ tiêm trên trang khớp content_scripts.matches — trùng khít web_accessible_resources, nên trang khác
// không bao giờ bị dựng panel chết. Panel/launcher mồ côi còn nằm trên trang (nạp lại mà không kịp
// hccGoPanelTruocKhiNapLai) thì gỡ trước: iframe của nó thuộc bản extension cũ đã chết, còn listener thuộc
// world cũ — để lại thì content.js mới sẽ dùng lại đúng cái xác đó (createPanel/showLauncher tìm theo id).
function khopMauUrl(url, mau) {
  const m = /^(\*|https?):\/\/(\*|(?:\*\.)?[^/*]+)(\/.*)$/.exec(String(mau || ""));
  if (!m || !url) return false;
  let u;
  try { u = new URL(url); } catch (e) { return false; }
  const scheme = u.protocol.slice(0, -1);
  if (m[1] === "*" ? scheme !== "http" && scheme !== "https" : scheme !== m[1]) return false;
  const host = m[2];
  if (host.startsWith("*.")) {
    const goc = host.slice(2);
    if (u.hostname !== goc && !u.hostname.endsWith("." + goc)) return false;
  } else if (host !== "*" && u.hostname !== host) {
    return false;
  }
  const duong = m[3].split("*").map((x) => x.replace(/[.+?^${}()|[\]\\]/g, "\\$&")).join(".*");
  return new RegExp("^" + duong + "$").test(u.pathname + u.search);
}

async function moPanelTheoIcon(tab) {
  if (!tab?.id) return "khong-tab";
  try {
    await chrome.tabs.sendMessage(tab.id, { action: "togglePanel" });
    return "da-gui";
  } catch (e) { /* không có content script sống — xét tiêm lại */ }
  const cs = chrome.runtime.getManifest().content_scripts?.[0];
  if (!cs || !(cs.matches || []).some((mau) => khopMauUrl(tab.url, mau))) return "khong-ho-tro";
  // id khớp PANEL_ID / BUBBLE_ID trong content.js.
  await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: () => {
      document.getElementById("tro-ly-nguoi-dan-panel")?.remove();
      document.getElementById("tro-ly-nguoi-dan-bubble")?.remove();
      document.getElementById("tro-ly-nguoi-dan-preview")?.remove(); // khớp PREVIEW_ID; iframe của bản cũ đã chết
      // Style bù lệch còn sót = bản cũ đã đẩy trang rồi chết mà không trả lề (bản cũ gỡ panel trước
      // khi nạp lại không trả lề). Trả lề ở đây, không thì content.js mới lưu nhầm 400px làm lề gốc.
      const tw = document.getElementById("tro-ly-nguoi-dan-tw-translate-override");
      if (tw) {
        tw.remove();
        const de = document.documentElement;
        de.style.marginRight = "";
        de.style.overflowX = "";
        de.style.transition = "";
      }
    },
  });
  const target = { tabId: tab.id, allFrames: !!cs.all_frames };
  if (cs.css?.length) await chrome.scripting.insertCSS({ target, files: cs.css });
  await chrome.scripting.executeScript({ target, files: cs.js });
  await chrome.tabs.sendMessage(tab.id, { action: "togglePanel" });
  return "tiem-lai";
}

chrome.action.onClicked.addListener((tab) => {
  moPanelTheoIcon(tab)
    .then((kq) => { if (kq === "khong-ho-tro") console.warn("[BG] Trang không hỗ trợ Trợ lý:", tab?.url); })
    .catch((e) => console.warn("[BG] Không mở được panel:", e?.message || e));
});

// ── Áp dụng chế độ khung ────────────────────────────────────────────────────
// Service worker bị Chrome giết/dựng lại liên tục, nên phải áp lại ở MỌI lần
// khởi động chứ không chỉ lúc người dùng đổi cài đặt — không thì sau một lần SW
// ngủ dậy, bấm icon lại quay về đẩy trang.

async function ganTuyChonKhungBen(tabId) {
  if (!tabId) return;
  try {
    await chrome.sidePanel.setOptions({
      tabId, path: PM.duongSidebar(tabId), enabled: true,
    });
  } catch (e) {
    console.warn("[BG] Không đặt được sidePanel cho tab", tabId, e?.message || e);
  }
}

// phatChoMoiTab=true CHỈ khi cài đặt thật sự đổi. Không được phát lúc SW khởi động
// lại (chuyện xảy ra liên tục): tab đang mở sẽ bị dựng/dọn khung mỗi lần SW ngủ dậy.
async function apDungCheDo(phatChoMoiTab = false) {
  const mode = await PM.cheDoHieuLuc();
  if (phatChoMoiTab) void baoMoiTab(mode);
  if (!PM.hoTroKhungBen()) return PM.DAY_TRANG;   // Chrome/Cốc Cốc cũ → không đụng gì
  const khungBen = mode === PM.KHUNG_BEN;
  try {
    await chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: khungBen });
  } catch (e) {
    console.warn("[BG] Không đổi được hành vi sidePanel:", e?.message || e);
    return PM.DAY_TRANG;
  }
  // Gán đường có sẵn tabId cho các tab đang mở. Chỉ bật khi thật sự ở chế độ khung
  // bên: bật khi đang chạy đẩy trang là mọc thêm một cửa thứ hai trong menu khung
  // bên của Chrome, mở ra hai phiên hội thoại song song trên cùng một tab.
  try {
    const tabs = await chrome.tabs.query({});
    await Promise.all(tabs.map((t) => (
      khungBen
        ? ganTuyChonKhungBen(t.id)
        : chrome.sidePanel.setOptions({ tabId: t.id, enabled: false }).catch(() => {})
    )));
  } catch (e) {
    console.warn("[BG] Không quét được tab để áp chế độ khung:", e?.message || e);
  }
  return mode;
}

void apDungCheDo();
chrome.runtime.onStartup?.addListener(() => void apDungCheDo());
chrome.runtime.onInstalled.addListener(() => void apDungCheDo());

// Tab mới / điều hướng: đường sidebar phải mang đúng tabId của tab đó.
chrome.tabs.onCreated.addListener(async (tab) => {
  if (!PM.hoTroKhungBen() || !tab?.id) return;
  if (await PM.cheDoHieuLuc() === PM.KHUNG_BEN) await ganTuyChonKhungBen(tab.id);
});

// Đổi cài đặt ở BẤT KỲ đâu đều áp lại — kể cả khi màn Cài đặt nằm trong khung bên
// của một cửa sổ khác.
// Đổi chế độ phải tới MỌI tab đang mở, không chỉ tab đang mở màn Cài đặt: bỏ sót
// là tab kia giữ nguyên khung đẩy trang trong khi cả máy đã chuyển sang khung bên.
async function baoMoiTab(mode) {
  let tabs = [];
  try { tabs = await chrome.tabs.query({}); } catch (_) { return; }
  await Promise.all(tabs.map(async (t) => {
    if (!t.id) return;
    try { await chrome.tabs.sendMessage(t.id, { action: "panelModeChanged", mode }); }
    catch (_) { /* tab không có content script — bình thường */ }
  }));
}

chrome.storage.onChanged.addListener((thayDoi, vung) => {
  if (vung !== "local" || !(PM.KHOA in thayDoi)) return;
  void apDungCheDo(true);
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.action !== "getPanelMode") return;
  // content.js hỏi đường này vì chrome.sidePanel không tồn tại trong content script.
  (async () => {
    sendResponse({
      mode: await PM.cheDoHieuLuc(),
      dat: await PM.docCheDo(),
      hoTro: PM.hoTroKhungBen(),
      moNgay: PM.hoTroMoNgay(),
      khungBenMo: khungBenMoTheoTab.has(sender?.tab?.id),
    });
  })();
  return true;
});

// ── Nút tròn trên trang mở khung bên ────────────────────────────────────────
// Đo trên Chrome 152 (2026-09-13): cú bấm THẬT trong content script chuyển được user gesture qua
// runtime.sendMessage, nên gọi sidePanel.open() ở đây được. Trình duyệt cũ không chuyển gesture
// thì open() bị từ chối → trả ok:false để content.js chỉ đường sang biểu tượng thanh công cụ.
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.action !== "openSidePanel") return;
  const tabId = sender?.tab?.id;
  if (!tabId || !PM.hoTroMoNgay()) { sendResponse({ ok: false }); return; }
  // KHÔNG await gì trước open(): mọi await đều làm rơi mất gesture vừa chuyển sang.
  try {
    chrome.sidePanel.setOptions({ tabId, path: PM.duongSidebar(tabId), enabled: true }).catch(() => {});
    chrome.sidePanel.open({ tabId })
      .then(() => sendResponse({ ok: true }))
      .catch((e) => {
        console.warn("[BG] Nút tròn không mở được khung bên:", e?.message || e);
        sendResponse({ ok: false });
      });
  } catch (e) {
    console.warn("[BG] Nút tròn không mở được khung bên:", e?.message || e);
    sendResponse({ ok: false });
  }
  return true;
});

// ── Khung bên đang mở cho tab nào ───────────────────────────────────────────
// Sidebar ở khung bên giữ một port suốt đời trang; port đứt nghĩa là khung đã đóng. Dùng port chứ
// không dùng sidePanel.onOpened/onClosed: hai sự kiện đó chỉ có ở Chrome gần đây, port thì chạy ở
// mọi bản có sidePanel. SW bị Chrome dọn thì bảng này mất, nhưng sidebar tự nối lại port nên bảng
// dựng lại được — và SW chết thì không có onDisconnect nào báo "đóng" oan.
const khungBenMoTheoTab = new Map(); // tabId -> số port đang mở

async function baoKhungBen(tabId, mo) {
  try { await chrome.tabs.sendMessage(tabId, { action: "khungBenTrangThai", mo }); }
  catch (_) { /* tab không có content script — bình thường */ }
}

chrome.runtime.onConnect.addListener((port) => {
  const m = /^tlnd-khung-ben:(\d+)$/.exec(port.name || "");
  if (!m) return;
  const tabId = Number(m[1]);
  khungBenMoTheoTab.set(tabId, (khungBenMoTheoTab.get(tabId) || 0) + 1);
  void baoKhungBen(tabId, true);
  port.onDisconnect.addListener(() => {
    const con = (khungBenMoTheoTab.get(tabId) || 1) - 1;
    if (con > 0) { khungBenMoTheoTab.set(tabId, con); return; }
    khungBenMoTheoTab.delete(tabId);
    void baoKhungBen(tabId, false);
  });
});

// Phiên đăng nhập của công dân: dọn ĐÚNG các cổng công dân đã đi qua + DVCQG/VNeID — không quét
// rộng *.gov.vn. Cổng iGate giữ phiên ở miền SSO RIÊNG cùng đơn vị (dichvucongbyt.moh.gov.vn →
// sso-dvc.moh.gov.vn, dvc.moet.gov.vn → ssodvc.moet.gov.vn, dichvucong.danang.gov.vn →
// ssoigate.danang.gov.vn): chỉ xóa miền cổng thì SSO tự đăng nhập lại bằng phiên người trước.
// Nên xóa theo MIỀN ĐƠN VỊ (3 nhãn cuối: moh.gov.vn, danang.gov.vn…) của từng cổng đã đi qua.
const DVCQG_LOGOUT_DOMAINS = Object.freeze(["dichvucong.gov.vn", "dancuquocgia.gov.vn"]);
// Trang SPA (Liên thông) giữ token ở localStorage — luôn dọn cùng DVCQG.
const DVCQG_STORAGE_HOSTS = Object.freeze([
  "dichvucong.gov.vn",
  "lienthong.dichvucong.gov.vn",
  "sso.dancuquocgia.gov.vn",
]);
const CITIZEN_TAB_URL_PATTERNS = Object.freeze(["https://*.gov.vn/*"]);
const CITIZEN_VISITED_KEY = "tlnd_citizen_visited_hosts"; // { [host]: lần thấy cuối (ms) }
const CITIZEN_VISIT_TTL_MS = 24 * 60 * 60 * 1000;

function citizenGovHost(url) {
  try {
    const u = new URL(String(url || ""));
    const host = u.hostname.toLowerCase();
    return u.protocol === "https:" && host.endsWith(".gov.vn") ? host : "";
  } catch (_) { return ""; }
}

// Miền đơn vị = 3 nhãn cuối. "gov.vn" trần không bao giờ là miền đơn vị.
function citizenUnitDomain(host) {
  const labels = String(host || "").replace(/^\./, "").toLowerCase().split(".").filter(Boolean);
  if (labels.length < 3 || labels.slice(-2).join(".") !== "gov.vn") return "";
  return labels.slice(-3).join(".");
}

function inCitizenDomains(host, domains) {
  const h = String(host || "").replace(/^\./, "").toLowerCase();
  return !!h && domains.some((d) => h === d || h.endsWith(`.${d}`));
}

let citizenVisitChain = Promise.resolve();
function mutateCitizenVisits(mutator) {
  const run = async () => {
    const res = await chrome.storage.local.get([CITIZEN_VISITED_KEY]);
    const map = res?.[CITIZEN_VISITED_KEY] || {};
    mutator(map);
    await chrome.storage.local.set({ [CITIZEN_VISITED_KEY]: map });
  };
  citizenVisitChain = citizenVisitChain.then(run, run).catch(() => {});
  return citizenVisitChain;
}

// Chỉ ghi khi tab đang có hồ sơ Trợ lý (tlnd_journey), là tab tách của hồ sơ, hoặc mở ra từ tab
// có hồ sơ: content script chạy trên mọi *.gov.vn nên ghi bừa là xóa cả cổng cán bộ tự mở.
async function rememberCitizenVisit(sender) {
  const host = citizenGovHost(sender?.url);
  const tabId = sender?.tab?.id;
  if (!host || !tabId) return;
  const res = await chrome.storage.local.get([JOURNEY_KEY, SPLIT_TAB_ORIGIN_KEY]);
  const journeys = res?.[JOURNEY_KEY] || {};
  const splits = res?.[SPLIT_TAB_ORIGIN_KEY] || {};
  const opener = sender?.tab?.openerTabId;
  if (!journeys[tabId] && !splits[tabId] && !(opener && journeys[opener])) return;
  await mutateCitizenVisits((map) => { map[host] = Date.now(); });
}

async function citizenVisitedHosts() {
  const res = await chrome.storage.local.get([CITIZEN_VISITED_KEY]);
  const map = res?.[CITIZEN_VISITED_KEY] || {};
  const now = Date.now();
  return Object.keys(map).filter((h) => citizenGovHost(`https://${h}/`) && now - Number(map[h] || 0) < CITIZEN_VISIT_TTL_MS);
}

chrome.runtime.onMessage.addListener((msg, sender) => {
  if (msg?.__tlnd !== "citizenPortalVisit") return;
  void rememberCitizenVisit(sender).catch(() => {});
});

async function citizenLogoutScope() {
  const visited = await citizenVisitedHosts();
  const domains = new Set(DVCQG_LOGOUT_DOMAINS);
  for (const host of visited) {
    const unit = citizenUnitDomain(host);
    if (unit) domains.add(unit);
  }
  return { domains: [...domains], hosts: [...new Set([...DVCQG_STORAGE_HOSTS, ...visited])] };
}

const JOURNEY_KEY = "tlnd_journey";
const COMPLETION_LOGOUT_KEY_PREFIX = "tlnd_completion_logout:";

// Click Đăng xuất thường điều hướng ngay, có thể hủy iframe sidebar trước khi nó kịp
// ghi trạng thái. Service worker xóa deadline theo tab để bộ đếm của công dân cũ
// tuyệt đối không sống lại khi trang kế tiếp dựng sidebar mới.
function clearCompletionLogoutForTab(tabId) {
  return new Promise((resolve) => {
    const key = String(tabId ?? "");
    if (!key) return resolve({ ok: false, cleared: false });
    const completionKey = `${COMPLETION_LOGOUT_KEY_PREFIX}${key}`;
    chrome.storage.local.get([JOURNEY_KEY, completionKey], (res) => {
      const journeys = res?.[JOURNEY_KEY] || {};
      const current = journeys[key];
      const hadSeparateState = !!res?.[completionKey];
      const hadLegacyState = !!current?.completion_logout;
      const removeSeparateState = () => {
        chrome.storage.local.remove([completionKey], () => {
          resolve({
            ok: !chrome.runtime.lastError,
            cleared: hadSeparateState || hadLegacyState,
          });
        });
      };
      if (!hadLegacyState) {
        removeSeparateState();
        return;
      }
      const next = { ...current };
      delete next.completion_logout;
      journeys[key] = next;
      chrome.storage.local.set({ [JOURNEY_KEY]: journeys }, removeSeparateState);
    });
  });
}

function citizenCookieRemovalHost(cookie, scope) {
  const domain = String(cookie?.domain || "").replace(/^\./, "").toLowerCase();
  if (!inCitizenDomains(domain, scope.domains)) return "";
  // Cookie đặt ở miền cha (ví dụ dancuquocgia.gov.vn) → xóa qua một host con đã đi qua thuộc
  // miền đó (URL khớp cookie miền cha), không có thì qua chính miền.
  return scope.hosts.find((host) => host.endsWith(`.${domain}`)) || domain;
}

function cookieRemovalUrl(cookie, host) {
  const path = String(cookie?.path || "/");
  if (!host) return "";
  // Cả cookie Secure và không-Secure đều có thể được xóa qua URL HTTPS; dùng một scheme
  // giúp quyền host không phải mở rộng thêm sang HTTP cho các cổng chỉ phục vụ HTTPS.
  return `https://${host}${path.startsWith("/") ? path : `/${path}`}`;
}

async function cookieStoreIdForTab(tabId) {
  if (!Number.isInteger(Number(tabId)) || Number(tabId) <= 0) return null;
  const stores = await chrome.cookies.getAllCookieStores();
  return stores.find((store) => Array.isArray(store?.tabIds)
    && store.tabIds.some((id) => Number(id) === Number(tabId)))?.id || null;
}

const CITIZEN_HOME_URL = "https://dichvucong.gov.vn/";
// Lệnh tới tab cổng và lệnh xóa dữ liệu trang không có hạn chờ của Chrome: một tab treo (không
// trả lời) là cả lượt dọn đứng im, sidebar không bao giờ điều hướng về DVCQG.
const CITIZEN_TAB_MESSAGE_TIMEOUT_MS = 3000;
const CITIZEN_STORAGE_TIMEOUT_MS = 10000;

function withCitizenTimeout(promise, ms) {
  let timer;
  return Promise.race([
    promise,
    new Promise((_, reject) => { timer = setTimeout(() => reject(new Error("timeout")), ms); }),
  ]).finally(() => clearTimeout(timer));
}

// Cookie là của CẢ trình duyệt, không của riêng tab. Tab khác đang đăng nhập dở (trang SSO/VNeID, trang cổng nhận kết
// quả đăng nhập ?session_state=…/?code=&state=) hoặc đã đăng nhập tài khoản KHÁC công dân vừa xong → phiên lúc này là
// của người sau. Xóa đúng lúc đó làm hỏng lượt đăng nhập của họ: VNeID trả về mà cổng mất cookie/storage để đối chiếu
// → xoay mãi hoặc quay lại màn "Chọn phương thức đăng nhập".
const CITIZEN_BUSY_CHECK_TIMEOUT_MS = 1500;

function citizenLoginInProgressUrl(url) {
  try {
    const u = new URL(String(url || ""));
    if (/xacthuc|vneid|sso/.test(u.hostname)) return true;
    return u.searchParams.has("session_state") || (u.searchParams.has("code") && u.searchParams.has("state"));
  } catch (_) { return false; }
}

// Cùng cách băm với sidebar (completionPrincipalFingerprint) để so tài khoản mà không giữ CCCD/tên thô.
async function citizenPrincipalFingerprint(principal) {
  const raw = String(principal?.cccd || principal?.name || "")
    .normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/Đ/g, "D").replace(/đ/g, "d").replace(/\s+/g, " ").trim().toUpperCase();
  if (!raw || !globalThis.crypto?.subtle) return "";
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(raw));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function citizenBusyTabs(tabId, storeId, principal) {
  const busy = [];
  let tabs = [];
  try { tabs = await chrome.tabs.query({ url: [...CITIZEN_TAB_URL_PATTERNS] }); } catch (_) { return busy; }
  // Chỉ tab cùng kho cookie (cửa sổ ẩn danh có kho riêng, không dùng chung phiên).
  let storeTabs = null;
  if (storeId) {
    try {
      const store = (await chrome.cookies.getAllCookieStores()).find((item) => item?.id === storeId);
      if (Array.isArray(store?.tabIds)) storeTabs = new Set(store.tabIds.map(Number));
    } catch (_) { /* không đọc được kho thì xét mọi tab */ }
  }
  await Promise.all((tabs || []).map(async (tab) => {
    const id = Number(tab?.id);
    const host = citizenGovHost(tab?.url);
    if (!host || !Number.isInteger(id) || id <= 0 || id === Number(tabId)) return;
    if (storeTabs && !storeTabs.has(id)) return;
    if (citizenLoginInProgressUrl(tab.url)) {
      busy.push({ host, reason: "login_url" });
      return;
    }
    let ctx = null;
    try {
      ctx = await withCitizenTimeout(
        chrome.tabs.sendMessage(id, { action: "getPageContext" }, { frameId: 0 }),
        CITIZEN_BUSY_CHECK_TIMEOUT_MS,
      );
    } catch (_) { return; }
    if (!ctx?.ok) return;
    if (ctx.loginPage) {
      busy.push({ host, reason: "login_page" });
      return;
    }
    // Không biết tài khoản của công dân vừa xong hoặc của tab kia → không đủ căn cứ, vẫn xóa như cũ.
    if (ctx.loggedIn && principal) {
      const current = await citizenPrincipalFingerprint(ctx.principal);
      if (current && current !== principal) busy.push({ host, reason: "other_account" });
    }
  }));
  return busy;
}

async function clearCitizenDvcCookies(tabId, { principal = "" } = {}) {
  const fullScope = await citizenLogoutScope();
  const storeId = await cookieStoreIdForTab(tabId).catch(() => null);
  // Có tab đang là phiên của người sau → giữ miền SSO VNeID chung + miền đơn vị của các tab đó; vẫn dọn các cổng khác
  // công dân trước đã đi qua. Tab SSO đang hiện màn đăng nhập nghĩa là SSO không còn phiên của người trước để lộ.
  const busyTabs = await citizenBusyTabs(tabId, storeId, String(principal || ""));
  const keptReasons = new Map();
  for (const { host, reason } of busyTabs) {
    const unit = citizenUnitDomain(host);
    if (unit && !keptReasons.has(unit)) keptReasons.set(unit, reason);
  }
  if (busyTabs.length && !keptReasons.has("dancuquocgia.gov.vn")) keptReasons.set("dancuquocgia.gov.vn", busyTabs[0].reason);
  const keptDomains = [...keptReasons.keys()];
  const scope = {
    domains: fullScope.domains.filter((domain) => !inCitizenDomains(domain, keptDomains)),
    hosts: fullScope.hosts.filter((host) => !inCitizenDomains(host, keptDomains)),
  };
  if (keptDomains.length) console.info("[TLND] Giữ phiên vì tab khác đang đăng nhập / là người sau:", busyTabs);

  // Dọn TRONG trang trước: SPA (Liên thông) giữ token cả trong bộ nhớ trang và ghi lại vào
  // localStorage — chỉ xóa từ ngoài (browsingData) thì tab còn mở vẫn đăng nhập. Tab cổng khác
  // công dân đã đi qua thì đưa về trang chủ DVCQG để ứng dụng cũ chết hẳn — nhưng CHỈ SAU KHI đã xóa
  // cookie: tải lại trang lúc cookie phiên còn sống thì phản hồi của máy chủ ghi lại cookie ngay sau
  // lượt xóa, công dân trước vẫn đăng nhập. Tab đang làm do sidebar tự điều hướng sau khi dọn xong.
  let clearedTabs = 0;
  let failedTabs = 0;
  const tabsVeTrangChu = [];
  try {
    const tabs = await chrome.tabs.query({ url: [...CITIZEN_TAB_URL_PATTERNS] });
    for (const tab of tabs || []) {
      const id = Number(tab?.id);
      const host = citizenGovHost(tab?.url);
      if (!Number.isInteger(id) || id <= 0 || !inCitizenDomains(host, scope.domains)) continue;
      try {
        await withCitizenTimeout(
          chrome.tabs.sendMessage(id, { action: "clearCitizenPortalSessionStorage", localStorage: true }),
          CITIZEN_TAB_MESSAGE_TIMEOUT_MS,
        );
        clearedTabs += 1;
      } catch (_) {
        // Tab có thể chưa nạp content script hoặc không trả lời; cookie và dữ liệu origin vẫn
        // được dọn bên dưới.
      }
      if (id !== Number(tabId) && scope.hosts.includes(host)) tabsVeTrangChu.push(id);
    }
  } catch (_) {
    failedTabs += 1;
  }

  const queryDetails = [{}];
  if (storeId) queryDetails[0].storeId = storeId;

  // Phiên đăng nhập chính là cookie không partition. Nếu Chrome hỗ trợ partition key,
  // quét thêm partition hiện tại để không bỏ sót cookie của iframe SSO.
  if (typeof chrome.cookies.getPartitionKey === "function"
      && Number.isInteger(Number(tabId)) && Number(tabId) > 0) {
    try {
      // Chrome trả BAO NGOÀI { partitionKey: {...} }, KHÔNG trả thẳng CookiePartitionKey.
      // Nhét nguyên bao ngoài vào getAll làm Chrome ném "Unexpected property: 'partitionKey'"
      // — và ném ĐỒNG BỘ ngay trong .map() nên Promise.allSettled bên dưới không đỡ được:
      // cả lượt dọn đổ vỡ, không xóa nổi một cookie nào, công dân trước vẫn đăng nhập.
      const res = await chrome.cookies.getPartitionKey({ tabId: Number(tabId) });
      const partitionKey = res?.partitionKey || res;
      // Chỉ gửi khi có topLevelSite thật: object rỗng/hình dạng lạ cũng bị API từ chối.
      if (partitionKey && typeof partitionKey.topLevelSite === "string" && partitionKey.topLevelSite) {
        queryDetails.push({ ...(storeId ? { storeId } : {}), partitionKey });
      }
    } catch (_) {
      /* Chrome cũ hoặc frame không còn tồn tại: lượt cookie thường vẫn tiếp tục. */
    }
  }
  // async arrow: biến cú ném ĐỒNG BỘ của API thành promise bị từ chối để allSettled đỡ được.
  // Một lượt quét hỏng chỉ được làm hỏng chính nó, không được kéo sập việc dọn phiên công dân.
  const queries = await Promise.allSettled(
    queryDetails.map(async (details) => chrome.cookies.getAll(details)),
  );

  const unique = new Map();
  let failedQueries = 0;
  for (const query of queries) {
    if (query.status !== "fulfilled") {
      failedQueries += 1;
      continue;
    }
    for (const cookie of query.value || []) {
      const removalHost = citizenCookieRemovalHost(cookie, scope);
      if (!removalHost) continue;
      const key = [
        cookie.storeId || storeId || "",
        cookie.domain || "",
        cookie.path || "/",
        cookie.name || "",
        JSON.stringify(cookie.partitionKey || null),
      ].join("|");
      unique.set(key, { cookie, removalHost });
    }
  }

  let removed = 0;
  let failed = 0;
  const removedCookies = [];
  await Promise.all([...unique.values()].map(async ({ cookie, removalHost }) => {
    const url = cookieRemovalUrl(cookie, removalHost);
    if (!url || !cookie?.name) {
      failed += 1;
      return;
    }
    const details = { url, name: cookie.name };
    if (cookie.storeId || storeId) details.storeId = cookie.storeId || storeId;
    if (cookie.partitionKey) details.partitionKey = cookie.partitionKey;
    try {
      const result = await chrome.cookies.remove(details);
      if (result) {
        removed += 1;
        removedCookies.push({ cookie });
      } else failed += 1;
    } catch (_) {
      failed += 1;
    }
  }));

  // Kết quả theo TỪNG cổng (miền trong phạm vi dọn) cho nhật ký hồ sơ: tìm thấy / đã xóa / còn lại sau khi quét lại.
  const portalOf = (cookie) => {
    const domain = String(cookie?.domain || "").replace(/^\./, "").toLowerCase();
    return scope.domains.find((d) => domain === d || domain.endsWith(`.${d}`)) || "";
  };
  const portals = new Map(scope.domains.map((d) => [d, { host: d, found: 0, removed: 0, left: 0, leftNames: [] }]));
  let leftSession = 0;
  for (const { cookie } of unique.values()) {
    const row = portals.get(portalOf(cookie));
    if (row) row.found += 1;
  }
  for (const { cookie } of removedCookies) {
    const row = portals.get(portalOf(cookie));
    if (row) row.removed += 1;
  }
  const recheck = await Promise.allSettled(queryDetails.map(async (details) => chrome.cookies.getAll(details)));
  for (const query of recheck) {
    if (query.status !== "fulfilled") continue;
    for (const cookie of query.value || []) {
      const row = portals.get(portalOf(cookie));
      if (!row) continue;
      row.left += 1;
      // Cookie httpOnly chỉ máy chủ ghi được → còn sót là phiên đăng nhập sống lại. Cookie JS (thống kê…) trang tự ghi
      // lại liên tục, không tính là chưa dọn sạch kẻo lần nào cũng báo lỗi.
      if (cookie.httpOnly) leftSession += 1;
      const name = String(cookie.name || "").slice(0, 80);
      if (name && row.leftNames.length < 10 && !row.leftNames.includes(name)) row.leftNames.push(name);
    }
  }

  // localStorage/IndexedDB: các host đã đi qua + host đang giữ cookie phiên (miền SSO của cổng).
  const origins = new Set(scope.hosts.map((host) => `https://${host}`));
  for (const { cookie } of unique.values()) {
    const host = String(cookie?.domain || "").replace(/^\./, "").toLowerCase();
    if (host) origins.add(`https://${host}`);
  }
  let storageCleared = false;
  let storageError = "";
  try {
    await withCitizenTimeout(chrome.browsingData.remove(
      { origins: [...origins] },
      { localStorage: true, indexedDB: true },
    ), CITIZEN_STORAGE_TIMEOUT_MS);
    storageCleared = true;
  } catch (error) {
    storageError = error?.message || String(error);
  }

  for (const id of tabsVeTrangChu) {
    try { await chrome.tabs.update(id, { url: CITIZEN_HOME_URL }); } catch (_) { failedTabs += 1; }
  }

  const ok = failedQueries === 0 && failed === 0 && storageCleared && failedTabs === 0 && leftSession === 0;
  // Đã dọn sạch lượt này → hồ sơ sau bắt đầu lại từ DVCQG. Chưa sạch thì giữ danh sách cổng
  // để sidebar thử lại vẫn dọn đủ các cổng công dân đã đi qua.
  if (ok) {
    await mutateCitizenVisits((map) => {
      for (const host of Object.keys(map)) if (!inCitizenDomains(host, keptDomains)) delete map[host];
    });
  }

  // Không đưa GIÁ TRỊ cookie ra ngoài; chỉ số đếm + tên cookie còn sót (chẩn đoán vì sao chưa đăng xuất).
  return {
    ok,
    scopes: scope.domains.length,
    found: unique.size,
    removed,
    failed,
    failedQueries,
    storageCleared,
    storageError,
    clearedTabs,
    failedTabs,
    leftSession,
    // Tên miền + số đếm + tên cookie còn sót (không giá trị). Cổng không còn cookie nào vẫn báo (đã đăng xuất sẵn).
    portals: [...portals.values()],
    // Miền KHÔNG xóa lượt này vì tab khác đang là phiên người sau (tên miền + lý do, không định danh).
    kept: [...keptReasons].map(([host, reason]) => ({ host, reason })),
  };
}

// Nút "Gỡ chặn đăng nhập VNeID" (Cài đặt): tường lửa trước sso.dancuquocgia.gov.vn trả "URL được yêu cầu đã bị từ chối…
// Mã hỗ trợ…", hoặc VNeID xoay mãi, khi trình duyệt giữ cookie/dữ liệu trang cũ, lệch của các miền đăng nhập. Xóa sạch dữ
// liệu trang của ĐÚNG các miền đó + miền đơn vị cổng tab đang mở, trong kho cookie của tab (kể cả cửa sổ ẩn danh).
const VNEID_BLOCK_DOMAINS = Object.freeze(["dancuquocgia.gov.vn", "dichvucong.gov.vn", "bocongan.gov.vn"]);
const VNEID_BLOCK_HOSTS = Object.freeze([
  "sso.dancuquocgia.gov.vn", "dancuquocgia.gov.vn", "dichvucong.gov.vn", "lienthong.dichvucong.gov.vn",
  "dichvucong.bocongan.gov.vn",
]);

async function clearVneidBlock(tabId) {
  let tabHost = "";
  try { tabHost = citizenGovHost((await chrome.tabs.get(Number(tabId)))?.url); } catch (_) { /* tab đã đóng */ }
  const domains = [...VNEID_BLOCK_DOMAINS];
  const unit = citizenUnitDomain(tabHost);
  if (unit && !domains.includes(unit)) domains.push(unit);

  // sessionStorage gắn với tab, xóa từ ngoài không tới → xóa trong trang trước khi rời trang.
  if (tabHost && inCitizenDomains(tabHost, domains)) {
    try {
      await withCitizenTimeout(
        chrome.tabs.sendMessage(Number(tabId), { action: "clearCitizenPortalSessionStorage", localStorage: true }),
        CITIZEN_TAB_MESSAGE_TIMEOUT_MS,
      );
    } catch (_) { /* trang chặn/treo không trả lời: dữ liệu origin vẫn xóa bên dưới */ }
  }

  const storeId = await cookieStoreIdForTab(tabId).catch(() => null);
  const query = storeId ? { storeId } : {};
  const inScope = (cookie) => !!cookie?.name
    && inCitizenDomains(String(cookie.domain || "").replace(/^\./, "").toLowerCase(), domains);
  const cookieKey = (cookie) => [cookie.domain, cookie.path, cookie.name, JSON.stringify(cookie.partitionKey || null)].join("|");
  let cookies = [];
  let queryError = "";
  try { cookies = (await chrome.cookies.getAll(query)).filter(inScope); } catch (error) { queryError = error?.message || String(error); }
  const origins = new Set([...VNEID_BLOCK_HOSTS, ...(tabHost ? [tabHost] : [])].map((host) => `https://${host}`));
  let removed = 0;
  const notRemoved = new Set();
  await Promise.all(cookies.map(async (cookie) => {
    const host = String(cookie.domain || "").replace(/^\./, "").toLowerCase();
    origins.add(`https://${host}`);
    const details = { url: cookieRemovalUrl(cookie, host), name: cookie.name };
    if (cookie.storeId || storeId) details.storeId = cookie.storeId || storeId;
    if (cookie.partitionKey) details.partitionKey = cookie.partitionKey;
    try {
      if (await chrome.cookies.remove(details)) removed += 1;
      else notRemoved.add(cookieKey(cookie));
    } catch (_) { notRemoved.add(cookieKey(cookie)); }
  }));
  // remove trả null cả khi cookie đã mất trước đó (trùng tên host-only/miền, trang tự xóa) → chỉ tính là sót nếu quét lại
  // vẫn còn đúng cookie đó.
  let leftNames = [];
  if (notRemoved.size) {
    try {
      leftNames = (await chrome.cookies.getAll(query)).filter((cookie) => inScope(cookie) && notRemoved.has(cookieKey(cookie)))
        .map((cookie) => String(cookie.name).slice(0, 40));
    } catch (_) { leftNames = [...notRemoved].map((key) => key.split("|")[2].slice(0, 40)); }
  }

  // Cookie phân vùng + localStorage/IndexedDB của các origin trên — phần quyết định đăng nhập, phải xong mới báo sạch.
  let storageError = "";
  try {
    await withCitizenTimeout(chrome.browsingData.remove({ origins: [...origins] }, {
      cookies: true, localStorage: true, indexedDB: true,
    }), CITIZEN_STORAGE_TIMEOUT_MS);
  } catch (error) { storageError = error?.message || String(error); }
  // Bộ nhớ đệm + service worker: lọc theo origin trên hồ sơ trình duyệt lớn có thể mất hàng chục giây → chạy nền, không
  // tính vào kết quả (không phải thứ tường lửa xét).
  chrome.browsingData.remove({ origins: [...origins] }, { cacheStorage: true, serviceWorkers: true, cache: true })
    .catch((error) => console.warn("[TLND] Gỡ chặn VNeID: chưa xóa được bộ nhớ đệm", error?.message || error));

  const reason = queryError ? `cookie: ${queryError}`
    : storageError ? `dữ liệu trang: ${storageError}`
      : leftNames.length ? `còn cookie ${leftNames.slice(0, 5).join(", ")}` : "";
  if (reason) console.warn("[TLND] Gỡ chặn VNeID chưa sạch:", reason);
  return { ok: !reason, removed, leftNames, reason, domains };
}

// Cho khung Trợ lý (popup chạy trong iframe) lấy tabId của chính nó.
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.action === "getTabId") {
    sendResponse({ tabId: sender?.tab?.id ?? null });
    return true;
  }
  // Cổng DVC Bộ Công an: ô ngày là bootstrap-datepicker — gán ngày qua API của picker (MAIN world) rồi ĐÓNG lịch.
  // Gõ chữ từ content script thì lịch bật lên và treo, giá trị không vào model của picker (mất khi đóng).
  if (msg?.action === "bcaSetDatepickers" && sender?.tab?.id != null && Array.isArray(msg.dates)) {
    chrome.scripting.executeScript({
      target: { tabId: sender.tab.id, frameIds: [sender.frameId ?? 0] },
      world: "MAIN",
      func: (dates) => {
        const $ = window.jQuery;
        return dates.map(({ id, value }) => {
          const el = document.getElementById(id);
          if (!el) return { id, ok: false };
          // Chỉ ô ĐÚNG là datepicker mới gọi API lịch — gọi lên ô chữ thường (vd txtDOB0) là vô tình dựng lịch mới.
          const isPicker = !!($ && $(el).data("datepicker")) || el.getAttribute("data-provide") === "datepicker";
          if (isPicker && $ && $.fn && $.fn.datepicker) {
            const $el = $(el);
            $el.datepicker("update", value);
            $el.trigger("change");
            $el.datepicker("hide");
          } else {
            el.value = value;
            el.dispatchEvent(new Event("change", { bubbles: true }));
          }
          // blur() trên ô CHƯA focus không bắn sự kiện → ô có onblur (vd txtBIRTHDATE_NCC trang cấp căn cước dưới 14
          // tuổi: onChangeBirthDate() tính ô bắt buộc "Loại hồ sơ") phải phát blur tay.
          const focused = document.activeElement === el;
          el.blur();
          if (!focused && el.hasAttribute("onblur")) el.dispatchEvent(new FocusEvent("blur"));
          return { id, ok: el.value === value, value: el.value };
        });
      },
      args: [msg.dates],
    })
      .then((results) => sendResponse({ ok: true, results: results?.[0]?.result || [] }))
      .catch((e) => sendResponse({ ok: false, error: String(e?.message || e) }));
    return true;
  }
  // Cổng DVC Bộ Công an: mở nhóm giấy tờ ở mục Hồ sơ đính kèm bằng chính hàm của trang (MAIN world).
  // Dự phòng khi bấm <a href="javascript:load_table_tphs_new(i)"> từ content script bị CSP chặn.
  if (msg?.action === "bcaLoadGroup" && sender?.tab?.id != null && Number.isInteger(msg.index)) {
    chrome.scripting.executeScript({
      target: { tabId: sender.tab.id, frameIds: [sender.frameId ?? 0] },
      world: "MAIN",
      func: (index) => {
        if (typeof window.load_table_tphs_new !== "function") return false;
        window.load_table_tphs_new(index);
        return true;
      },
      args: [msg.index],
    })
      .then((results) => sendResponse({ ok: results?.[0]?.result === true }))
      .catch((e) => sendResponse({ ok: false, error: String(e?.message || e) }));
    return true;
  }
  if (msg?.action === "clearVneidBlock") {
    clearVneidBlock(sender?.tab?.id ?? (Number(msg.tabId) || undefined))
      .then(sendResponse)
      .catch((error) => sendResponse({ ok: false, error: error?.message || String(error) }));
    return true;
  }
  if (msg?.action === "clearCitizenDvcCookies") {
    // Khung bên (side panel) không có sender.tab → sidebar gửi kèm tabId của nó.
    clearCitizenDvcCookies(sender?.tab?.id ?? (Number(msg.tabId) || undefined), { principal: msg.principal })
      .then(sendResponse)
      .catch((error) => sendResponse({
        ok: false,
        scopes: 0,
        found: 0,
        removed: 0,
        failed: 0,
        failedQueries: 1,
        storageCleared: false,
        storageError: error?.message || String(error),
        clearedTabs: 0,
        failedTabs: 0,
        error: error?.message || String(error),
      }));
    return true;
  }
  if (msg?.action === "citizenManualLogoutDetected") {
    clearCompletionLogoutForTab(sender?.tab?.id).then(sendResponse);
    return true;
  }
});

// ───────────── Tách hồ sơ chứng thực: queue tuần tự, bền qua MV3 service-worker sleep ─────────────
// Không truyền dataUrl của cả queue qua runtime message (có thể vượt trần ~64 MiB). Sidebar staging
// bundle trong storage; background chỉ nhận key nhẹ, mỗi lúc mở đúng MỘT tab active.
const PENDING_ATTACH_KEY = "tro_ly_pending_attach";
const SPLIT_ATTACH_QUEUE_KEY = "tro_ly_split_attach_queue";
const SPLIT_ATTACH_QUEUE_STAGE_KEY = "tro_ly_split_attach_queue_stage";

async function getPendingMap() {
  try {
    const res = await chrome.storage.local.get(PENDING_ATTACH_KEY);
    return res[PENDING_ATTACH_KEY] || {};
  } catch (_) { return {}; }
}

async function setPendingMap(map) {
  try {
    await chrome.storage.local.set({ [PENDING_ATTACH_KEY]: map });
    return true;
  } catch (_) { return false; }
}

async function getSplitAttachQueue() {
  try {
    const res = await chrome.storage.local.get(SPLIT_ATTACH_QUEUE_KEY);
    return res[SPLIT_ATTACH_QUEUE_KEY] || null;
  } catch (_) { return null; }
}

async function setSplitAttachQueue(state) {
  try {
    await chrome.storage.local.set({ [SPLIT_ATTACH_QUEUE_KEY]: state });
    return true;
  } catch (_) { return false; }
}

let splitQueueMutation = Promise.resolve();
function withSplitQueueLock(task) {
  const run = splitQueueMutation.then(task, task);
  splitQueueMutation = run.catch(() => {});
  return run;
}

function splitQueueSummary(state) {
  if (!state) return null;
  const results = Array.isArray(state.results) ? state.results : [];
  return {
    queueId: state.queueId,
    status: state.status || "running",
    total: Number(state.total) || 0,
    completed: results.length,
    succeeded: results.filter((r) => r?.ok).length,
    failed: results.filter((r) => !r?.ok).length,
    activeOrdinal: state.activeItem?.ordinal || null,
    results,
    startedAt: state.startedAt || null,
    completedAt: state.completedAt || null,
  };
}

async function completeSplitQueueUnlocked(state) {
  state.status = "done";
  state.activeTabId = null;
  state.activeItem = null;
  state.remaining = [];
  state.completedAt = Date.now();
  state.updatedAt = Date.now();
  await setSplitAttachQueue(state); // giữ summary nhẹ để sidebar đóng/mở lại vẫn báo kết quả được
  console.log("[TLND-SplitQueue] Hoàn tất", splitQueueSummary(state));
  return { done: true, summary: splitQueueSummary(state) };
}

// Hàng đợi nằm trong chrome.storage.local nên sống qua cả lần tắt Chrome. Tab đang xử lý không bao
// giờ báo xong (trang chuyển đi, lỗi, Chrome tắt giữa chừng — mở lại thì mã tab đổi nên onRemoved
// không còn khớp) là "running" kẹt mãi và mọi lượt tách sau đều bị từ chối. Coi là BỎ DỞ khi tab
// đang xử lý không còn, hoặc quá hạn chờ của sidebar (monitorSplitQueue) mà không tiến triển.
const SPLIT_QUEUE_STALE_MS = 30 * 60 * 1000;
async function isSplitQueueAbandoned(state) {
  if (state?.status !== "running") return false;
  if (Date.now() - Number(state.updatedAt || state.startedAt || 0) > SPLIT_QUEUE_STALE_MS) return true;
  if (!state.activeTabId) return false;
  try { await chrome.tabs.get(Number(state.activeTabId)); return false; }
  catch (_) { return true; }
}

// ── Tab tách → tab gốc (để đếm được cú bấm "Nộp" ở tab tách) ──
// Chứng thực tách mỗi tài liệu thành một hồ sơ riêng trên một tab MỚI. Mốc nộp của handfree đi
// qua sidebar của tab gốc (sidebar mới có token + phiên trò chuyện), mà sidebar chỉ nhận cú bấm
// từ đúng tab của nó → cú bấm ở tab tách bị bỏ, 4 hồ sơ chỉ đếm được 1. Nhớ tab tách thuộc tab
// gốc nào để background chuyển tiếp về đúng sidebar đó.
// Key RIÊNG, không nằm trong state hàng đợi: hàng đợi xoá khi đính kèm xong, còn công dân bấm
// "Nộp" SAU đó — gắn vào hàng đợi là mất dấu đúng lúc cần.
const SPLIT_TAB_ORIGIN_KEY = "tlnd_split_tab_origin";

async function getSplitTabOrigins() {
  try {
    const res = await chrome.storage.local.get([SPLIT_TAB_ORIGIN_KEY]);
    return res?.[SPLIT_TAB_ORIGIN_KEY] || {};
  } catch (_) { return {}; }
}

async function rememberSplitTabOrigin(splitTabId, originTabId) {
  if (!splitTabId || !originTabId || splitTabId === originTabId) return;
  const map = await getSplitTabOrigins();
  map[splitTabId] = originTabId;
  try { await chrome.storage.local.set({ [SPLIT_TAB_ORIGIN_KEY]: map }); } catch (_) { /* bỏ qua */ }
}

async function forgetSplitTabOrigin(tabId) {
  const map = await getSplitTabOrigins();
  if (!(tabId in map)) return;
  delete map[tabId];
  try { await chrome.storage.local.set({ [SPLIT_TAB_ORIGIN_KEY]: map }); } catch (_) { /* bỏ qua */ }
}

// ── Thẻ "hồ sơ phụ" của tab tách (CHỈ để hiển thị) ──
// Tab tách sinh bằng tabs.create nên không có dấu phiên (tlnd_journey) → content.js không dựng
// khung, công dân bấm bong bóng thì ra màn bắt đầu y như chưa làm gì. Ghi vài thông tin nhẹ để
// tab đó dựng được khung "hồ sơ phụ" CHỈ ĐỌC (nó không cầm phiên, không gửi gì lên BE).
// Key RIÊNG, KHÔNG nhét vào SPLIT_TAB_ORIGIN_KEY: bản đồ kia là đường đếm mốc "Nộp hồ sơ" vừa vá
// sau sự cố đếm thiếu hồ sơ tách — đổi hình dạng giá trị của nó là đụng đúng chỗ đó.
const SPLIT_TAB_INFO_KEY = "tlnd_split_tab_info";
// Tab đóng lúc service worker đang ngủ thì không ai dọn được mục của nó. Mốc thời gian để tab
// mang lại đúng số tab cũ (Chrome dùng lại id) không dựng nhầm thẻ của hồ sơ hôm trước.
const SPLIT_TAB_INFO_TTL_MS = 12 * 60 * 60 * 1000;

async function getSplitTabInfos() {
  try {
    const res = await chrome.storage.local.get([SPLIT_TAB_INFO_KEY]);
    return res?.[SPLIT_TAB_INFO_KEY] || {};
  } catch (_) { return {}; }
}

// Nhãn ngắn để công dân nhận ra tab này là hồ sơ của giấy tờ nào. detectedType là loại giấy đã
// chuẩn hoá ("Căn cước công dân"), dễ đọc hơn documentName — thứ có thể là cả câu mô tả.
function splitDocLabel(item) {
  const first = (Array.isArray(item?.attachments) ? item.attachments : [])[0] || {};
  const raw = String(first.detectedType || first.documentName || first.fileName
    || item?.files?.[0]?.name || "").trim();
  return raw.length > 40 ? `${raw.slice(0, 39)}…` : raw;
}

// Chỉ giữ đúng các trường engine gạt công tắc cần; dữ liệu lạ không được lọt vào storage chung.
function cleanResultMethod(raw) {
  const label = String(raw?.label || "").trim();
  if (!label) return null;
  return {
    method: String(raw.method || ""),
    label,
    allLabels: (Array.isArray(raw.allLabels) ? raw.allLabels : []).map((x) => String(x || "")).filter(Boolean),
    needsInput: raw.needsInput === true,
    // Danh sách để khung hồ sơ phụ vẽ card chọn cách nhận kết quả như hồ sơ chính.
    options: (Array.isArray(raw.options) ? raw.options : [])
      .map((o) => ({
        key: String(o?.key || ""),
        label: String(o?.label || ""),
        icon: String(o?.icon || ""),
        desc: String(o?.desc || ""),
        needsInput: o?.needsInput === true,
      }))
      .filter((o) => o.key && o.label),
  };
}

async function rememberSplitTabInfo(splitTabId, info) {
  if (!splitTabId) return;
  const map = await getSplitTabInfos();
  map[splitTabId] = { ...info, ts: Date.now() };
  try { await chrome.storage.local.set({ [SPLIT_TAB_INFO_KEY]: map }); } catch (_) { /* bỏ qua */ }
}

async function forgetSplitTabInfo(tabId) {
  const map = await getSplitTabInfos();
  if (!(tabId in map)) return;
  delete map[tabId];
  try { await chrome.storage.local.set({ [SPLIT_TAB_INFO_KEY]: map }); } catch (_) { /* bỏ qua */ }
}

// Khung hồ sơ phụ xin quay về tab gốc. Đi qua background vì content script không có chrome.tabs.
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.action !== "focusDossierTab") return;
  (async () => {
    try {
      const tabId = Number(msg.tabId);
      if (!Number.isInteger(tabId) || tabId <= 0) throw new Error("Thiếu tab để quay về.");
      const tab = await chrome.tabs.get(tabId);
      await chrome.tabs.update(tabId, { active: true });
      if (tab?.windowId != null) await chrome.windows.update(tab.windowId, { focused: true });
      sendResponse({ ok: true });
    } catch (e) { sendResponse({ error: e?.message || String(e) }); }
  })();
  return true;
});

// Cú bấm "Nộp": (1) background TỰ gửi mốc lên BE (lib/submitClickReporter.js) — không phụ thuộc
// sidebar còn sống; (2) tab tách thì chuyển tiếp thêm về sidebar tab gốc để nó hiện phiếu đánh
// giá. CHỈ chuyển tiếp tab TÁCH (có trong bản đồ): cú bấm ở chính tab gốc thì sidebar đã tự nhận
// trực tiếp. Hai đường mang chung clickId nên BE không đếm đôi.
// Cùng đường chuyển tiếp cho câu báo "dịch vụ công đang lỗi, em đính lại": tab tách không có sidebar.
chrome.runtime.onMessage.addListener((msg, sender) => {
  if (msg?.__tlnd !== "submitClicked" && msg?.__tlnd !== "attachRetrying") return;
  const tabId = sender?.tab?.id;
  if (!tabId) return;
  void (async () => {
    const originTabId = (await getSplitTabOrigins())[tabId];
    if (msg.__tlnd === "submitClicked") {
      void globalThis.__TLND_SUBMIT__?.reportClick({
        tabId, originTabId, host: msg.host, ref: msg.ref, clickId: msg.clickId, clickedAt: msg.clickedAt,
      });
    }
    if (!originTabId) return;
    try {
      await chrome.runtime.sendMessage(msg.__tlnd === "attachRetrying"
        ? { __tlnd: "attachRetryingRelay", originTabId }
        : {
          __tlnd: "submitClickedRelay", originTabId, splitTabId: tabId, host: msg.host || "", ref: msg.ref || "",
          clickId: msg.clickId || "", clickedAt: msg.clickedAt,
        });
    } catch (_) { /* sidebar tab gốc đã đóng — mốc nộp background đã gửi ở trên */ }
  })();
});

chrome.tabs.onRemoved.addListener((tabId) => {
  void relaySplitTabClosed(tabId);
  void forgetSplitTabOrigin(tabId);
  void forgetSplitTabInfo(tabId);
});

// Tab tách đóng → báo sidebar tab gốc để BE không chờ mãi hồ sơ đã bỏ mới mời đánh giá.
// Phải gọi TRƯỚC forgetSplitTabOrigin: storage chạy theo thứ tự gọi nên lần đọc này còn thấy tab tách.
async function relaySplitTabClosed(tabId) {
  const originTabId = (await getSplitTabOrigins())[tabId];
  if (!originTabId) return;
  try {
    await chrome.runtime.sendMessage({ __tlnd: "splitTabClosedRelay", originTabId, splitTabId: tabId });
  } catch (_) { /* sidebar tab gốc đã đóng */ }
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

async function openNextSplitQueueItemUnlocked() {
  let state = await getSplitAttachQueue();
  if (!state) return { done: true };
  if (state.status === "done") return { done: true, summary: splitQueueSummary(state) };
  if (state.activeTabId) return { waiting: true, tabId: state.activeTabId };

  while (Array.isArray(state.remaining) && state.remaining.length) {
    const item = state.remaining.shift();
    let tab = null;
    try {
      const files = Array.isArray(item?.files) ? item.files.filter(Boolean) : [];
      const attachments = Array.isArray(item?.attachments) ? item.attachments.filter(Boolean) : [];
      if (!item?.url || !files.length || !attachments.length) {
        throw new Error("Bundle tách hồ sơ không đủ URL, file hoặc kế hoạch đính kèm.");
      }

      // Lưu pending + activeTabId TRƯỚC khi điều hướng để content không thể đọc hụt bundle.
      tab = await createSplitTab(state.windowId);
      const pending = await getPendingMap();
      pending[tab.id] = {
        queueId: state.queueId,
        ordinal: item.ordinal || null,
        files,
        attachments,
        procedure: item.procedure,
        ts: Date.now(),
      };
      if (!await setPendingMap(pending)) throw new Error("Không lưu được bundle cho tab mới.");
      await rememberSplitTabOrigin(tab.id, state.originTabId);
      await rememberSplitTabInfo(tab.id, {
        ordinal: Number(item.ordinal) || null,
        total: Number(state.total) || null,
        label: splitDocLabel(item),
        originTabId: Number(state.originTabId) || null,
        resultMethod: state.resultMethod || null,
      });
      state.activeTabId = tab.id;
      state.activeItem = { ordinal: item.ordinal || null };
      state.updatedAt = Date.now();
      if (!await setSplitAttachQueue(state)) throw new Error("Không lưu được trạng thái queue.");
      await chrome.tabs.update(tab.id, { url: item.url, active: true });
      return { ok: true, tabId: tab.id, remaining: state.remaining.length };
    } catch (e) {
      if (tab?.id != null) {
        const pending = await getPendingMap();
        delete pending[tab.id];
        await setPendingMap(pending);
        try { await chrome.tabs.remove(tab.id); } catch (_) { /* bỏ qua */ }
      }
      state.activeTabId = null;
      state.activeItem = null;
      state.results = Array.isArray(state.results) ? state.results : [];
      state.results.push({ ok: false, ordinal: item?.ordinal || null,
        code: "open-tab-failed", error: e?.message || String(e) });
      state.updatedAt = Date.now();
      if (!await setSplitAttachQueue(state)) break;
    }
  }
  return await completeSplitQueueUnlocked(state);
}

async function finishSplitQueueTabUnlocked(tabId, result = {}) {
  const state = await getSplitAttachQueue();
  if (!state || state.status === "done" || Number(state.activeTabId) !== Number(tabId)) {
    return { queueAdvanced: false };
  }
  state.results = Array.isArray(state.results) ? state.results : [];
  state.results.push({
    ok: result.ok === true,
    ordinal: state.activeItem?.ordinal || null,
    code: result.code || null,
    error: result.error || null,
  });
  state.activeTabId = null;
  state.activeItem = null;
  state.updatedAt = Date.now();
  if (!await setSplitAttachQueue(state)) return { queueAdvanced: false, error: "Không lưu được kết quả tab." };
  await new Promise((resolve) => setTimeout(resolve, 800));
  return { queueAdvanced: true, next: await openNextSplitQueueItemUnlocked() };
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.action === "prepareSplitAttachQueue") {
    (async () => {
      const current = await getSplitAttachQueue();
      if (current?.status === "running") {
        // Chính tab gốc của hàng đợi cũ mở lượt tách mới: sidebar còn dấu hàng đợi (tlnd_active_split_by_tab) thì đã
        // theo dõi tiếp chứ không gọi tới đây → sidebar đã rời lượt cũ (sang hồ sơ khác), không ai chờ báo cáo của
        // nó, còn tab tách cũ để mở thì chặn mọi lượt tách tới 30 phút.
        const sameOrigin = Number(msg.originTabId) > 0 && Number(current.originTabId) === Number(msg.originTabId);
        if (!sameOrigin && !await isSplitQueueAbandoned(current)) {
          sendResponse({ error: "Đang có một lượt tách hồ sơ khác chưa hoàn tất." });
          return;
        }
        console.warn("[TLND-SplitQueue] Dọn hàng đợi bỏ dở", splitQueueSummary(current));
      }
      await setPendingMap({});
      await chrome.storage.local.remove([SPLIT_ATTACH_QUEUE_KEY, SPLIT_ATTACH_QUEUE_STAGE_KEY]);
      sendResponse({ ok: true });
    })();
    return true;
  }
  if (msg?.action === "stageDossierTabAttach") {
    (async () => {
      try {
        const tabId = Number(msg.tabId);
        if (!Number.isInteger(tabId) || tabId <= 0) throw new Error("Không xác định được tab hiện tại.");
        await chrome.tabs.get(tabId);
        const files = Array.isArray(msg.files) ? msg.files.filter(Boolean) : [];
        const attachments = Array.isArray(msg.attachments) ? msg.attachments.filter(Boolean) : [];
        if (!files.length || !attachments.length) throw new Error("Thiếu bundle phục hồi cho tab hiện tại.");
        const pending = await getPendingMap();
        pending[tabId] = {
          queueId: msg.queueId,
          ordinal: 1,
          files,
          attachments,
          procedure: msg.procedure,
          ts: Date.now(),
          recoveryCode: msg.recoveryCode || null,
          recoveryCount: msg.recoveryCode ? 1 : 0,
        };
        if (!await setPendingMap(pending)) throw new Error("Không lưu được bundle phục hồi.");
        sendResponse({ ok: true, tabId });
      } catch (e) { sendResponse({ error: e?.message || String(e) }); }
    })();
    return true;
  }
  if (msg?.action === "reloadDossierTabAttach") {
    (async () => {
      const tabId = Number(msg.tabId);
      try {
        const pending = await getPendingMap();
        if (!pending[tabId]) throw new Error("Tab chưa có bundle phục hồi.");
        await chrome.tabs.reload(tabId);
        sendResponse({ ok: true, tabId });
      } catch (e) {
        await withSplitQueueLock(async () => {
          const pending = await getPendingMap();
          if (pending[tabId]) { delete pending[tabId]; await setPendingMap(pending); }
          await finishSplitQueueTabUnlocked(tabId, {
            ok: false, code: "tab-reload-failed", error: e?.message || String(e),
          });
        });
        sendResponse({ error: e?.message || String(e) });
      }
    })();
    return true;
  }
  if (msg?.action === "startSplitAttachQueue") {
    (async () => {
      const itemsStorageKey = String(msg.itemsStorageKey || "");
      try {
        if (itemsStorageKey !== SPLIT_ATTACH_QUEUE_STAGE_KEY) throw new Error("Khóa staging không hợp lệ.");
        const staged = await chrome.storage.local.get(itemsStorageKey);
        const items = staged?.[itemsStorageKey]?.items;
        if (!Array.isArray(items)) throw new Error("Không đọc được hàng đợi từ storage.");
        const queueId = String(msg.queueId || "");
        if (!queueId) throw new Error("Thiếu mã queue.");
        const waitForTabId = Number(msg.waitForTabId) || null;
        const result = await withSplitQueueLock(async () => {
          const current = await getSplitAttachQueue();
          if (current?.status === "running") throw new Error("Đang có một queue khác hoạt động.");
          if (waitForTabId) {
            await chrome.tabs.get(waitForTabId);
            const pending = await getPendingMap();
            if (!pending[waitForTabId]) throw new Error("Tab hiện tại chưa có bundle phục hồi.");
          }
          const initialResults = Array.isArray(msg.initialResults) ? msg.initialResults.filter(Boolean) : [];
          const state = {
            queueId,
            status: "running",
            total: Number(msg.total) || (items.length + initialResults.length + (waitForTabId ? 1 : 0)),
            remaining: items.filter(Boolean),
            activeTabId: waitForTabId,
            activeItem: waitForTabId ? { ordinal: 1 } : null,
            // Tab có sidebar đã bắt đầu lượt tách — đích chuyển tiếp mốc "Nộp" của các tab tách.
            originTabId: Number(msg.originTabId) || waitForTabId || null,
            windowId: await splitQueueWindowId(sender, Number(msg.originTabId) || waitForTabId),
            // Lệnh gạt "cách nhận kết quả" mặc định do BE gửi kèm. Tab tách chạy khung hồ sơ phụ
            // không nói chuyện với BE nên chỉ có nguồn này để tự gạt ở bước nhận kết quả.
            resultMethod: cleanResultMethod(msg.resultMethod),
            results: initialResults,
            startedAt: Date.now(),
            updatedAt: Date.now(),
          };
          if (!await setSplitAttachQueue(state)) throw new Error("Không lưu được queue.");
          return waitForTabId ? { ok: true, waiting: true, tabId: waitForTabId }
            : await openNextSplitQueueItemUnlocked();
        });
        sendResponse({ ...result, queueId });
      } catch (e) { sendResponse({ error: e?.message || String(e) }); }
      finally { try { await chrome.storage.local.remove(itemsStorageKey); } catch (_) { /* bỏ qua */ } }
    })();
    return true;
  }
  // Sidebar hết hạn chờ đã báo lỗi về BE → bỏ hàng đợi đó, không để "running" chặn lượt sau.
  if (msg?.action === "abandonSplitAttachQueue") {
    (async () => {
      await withSplitQueueLock(async () => {
        const state = await getSplitAttachQueue();
        if (!state || state.status !== "running" || state.queueId !== msg.queueId) return;
        const pending = await getPendingMap();
        if (state.activeTabId && pending[state.activeTabId]) {
          delete pending[state.activeTabId];
          await setPendingMap(pending);
        }
        await completeSplitQueueUnlocked(state);
      });
      sendResponse({ ok: true });
    })();
    return true;
  }
  if (msg?.action === "getSplitAttachQueueStatus") {
    (async () => {
      const state = await getSplitAttachQueue();
      if (!state || (msg.queueId && state.queueId !== msg.queueId)) return sendResponse({ status: null });
      sendResponse({ ok: true, ...splitQueueSummary(state) });
    })();
    return true;
  }
  if (msg?.action === "getPendingAttach") {
    (async () => {
      const pending = await getPendingMap();
      sendResponse({ pending: pending[sender?.tab?.id] || null });
    })();
    return true;
  }
  if (msg?.action === "clearPendingAttach" || msg?.action === "failPendingAttach") {
    (async () => {
      const tabId = msg.tabId ?? sender?.tab?.id;
      const result = await withSplitQueueLock(async () => {
        const pending = await getPendingMap();
        if (tabId != null && pending[tabId]) { delete pending[tabId]; await setPendingMap(pending); }
        return await finishSplitQueueTabUnlocked(tabId, {
          ok: msg.action === "clearPendingAttach",
          code: msg.code || (msg.action === "clearPendingAttach" ? null : "attach-failed"),
          error: msg.error || null,
        });
      });
      sendResponse({ ok: true, ...result });
    })();
    return true;
  }
});

// Đóng tab đang xử lý được tính là một hồ sơ lỗi, nhưng queue vẫn tiếp tục tab kế tiếp.
chrome.tabs.onRemoved.addListener(async (tabId) => {
  try {
    await withSplitQueueLock(async () => {
      const pending = await getPendingMap();
      if (pending[tabId]) { delete pending[tabId]; await setPendingMap(pending); }
      await finishSplitQueueTabUnlocked(tabId, {
        ok: false, code: "tab-closed", error: "Tab hồ sơ đã bị đóng.",
      });
    });
  } catch (_) { /* bỏ qua */ }
});

// ───────────── Voice ASR qua offscreen document ─────────────
// Mic bị chặn trong iframe popup → đẩy việc thu mic + WS sang offscreen (top-level extension).
// popup → SW {type:"asr-start"|"asr-stop"} → SW đảm bảo offscreen tồn tại → chuyển lệnh xuống.
// QUAN TRỌNG: tạo MỚI offscreen mỗi lượt. Tái dùng document làm AudioContext lần 2 trở đi
// khởi tạo "suspended"/không thu được (mic sáng đèn nhưng im) → chỉ lần đầu chạy. Vì vậy đóng
// offscreen sau mỗi lượt (final/stop/error) để lượt sau luôn là document mới = giống lần đầu.
const OFFSCREEN_OPTS = {
  url: "offscreen.html",
  reasons: ["USER_MEDIA", "AUDIO_PLAYBACK"],
  justification: "Thu âm micro (ASR) và phát giọng đọc (TTS) cho trợ lý giọng nói.",
};

async function ensureFreshOffscreen() {
  await closeOffscreen(); // đảm bảo không còn document cũ → luôn tạo mới
  try {
    await chrome.offscreen.createDocument(OFFSCREEN_OPTS);
  } catch (e) {
    if (!/single offscreen/i.test(e?.message || "")) throw e;
    await closeOffscreen(); // race: còn sót document → đóng rồi tạo lại
    await chrome.offscreen.createDocument(OFFSCREEN_OPTS);
  }
}

// Giữ sẵn phiên nhận giọng nói (voice/config.asrWarm): DÙNG LẠI offscreen đang có, không tạo mới mỗi lượt — mic +
// WS giữ sẵn sống trong document đó (services/asr.js AsrWarmSession tự resume AudioContext thay cho việc tạo lại).
async function ensureOffscreen() {
  if (await chrome.offscreen.hasDocument()) return;
  await chrome.offscreen.createDocument(OFFSCREEN_OPTS).catch((e) => {
    if (!/single offscreen/i.test(e?.message || "")) throw e;
  });
}

async function closeOffscreen() {
  try {
    if (await chrome.offscreen.hasDocument()) await chrome.offscreen.closeDocument();
  } catch (_) {
    /* không có document / version cũ → bỏ qua */
  }
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "asr-warm" || (msg?.type === "asr-start" && msg.warm === true)) {
    // asr-warm: sidebar báo sống, mở sẵn mic + WS. asr-start warm: bấm mic → chỉ mở lượt nói trên phiên giữ sẵn.
    (async () => {
      try {
        await ensureOffscreen();
        chrome.runtime.sendMessage(
          {
            target: "offscreen",
            cmd: msg.type === "asr-warm" ? "warm" : "arm",
            lang: msg.lang || "vi",
            baseUrl: msg.baseUrl,
            accessToken: msg.accessToken || "",
          },
          () => void chrome.runtime.lastError,
        );
        sendResponse({ ok: true });
      } catch (e) {
        sendResponse({ ok: false, error: e?.message || String(e) });
      }
    })();
    return true;
  }
  if (msg?.type === "asr-cool") {
    (async () => {
      if (await chrome.offscreen.hasDocument()) {
        chrome.runtime.sendMessage({ target: "offscreen", cmd: "cool" }, () => void chrome.runtime.lastError);
      }
      sendResponse?.({ ok: true });
    })();
    return true;
  }
  if (msg?.type === "asr-start") {
    (async () => {
      try {
        await ensureFreshOffscreen();
        chrome.runtime.sendMessage(
          {
            target: "offscreen",
            cmd: "start",
            lang: msg.lang || "vi",
            baseUrl: msg.baseUrl,
            accessToken: msg.accessToken || "",
          },
          () => void chrome.runtime.lastError,
        );
        sendResponse({ ok: true });
      } catch (e) {
        sendResponse({ ok: false, error: e?.message || String(e) });
      }
    })();
    return true; // async sendResponse
  }
  if (msg?.type === "asr-stop") {
    // Offscreen dùng CHUNG cho ASR và TTS. Đóng cả document ở đây sẽ cắt câu TTS
    // vừa phát (đặc biệt: thông báo hỏi đăng xuất gọi stopVoice ngay sau renderReply).
    // Chỉ dừng session micro; giữ document để hàng đợi loa tiếp tục phát bình thường.
    (async () => {
      try {
        if (await chrome.offscreen.hasDocument()) {
          chrome.runtime.sendMessage(
            { target: "offscreen", cmd: "stop" },
            () => void chrome.runtime.lastError,
          );
        }
        sendResponse?.({ ok: true });
      } catch (e) {
        sendResponse?.({ ok: false, error: e?.message || String(e) });
      }
    })();
    return true;
  }
  // Lượt kết thúc tự nhiên/lỗi → đóng offscreen để lượt sau tạo mới. Riêng "stopped"
  // là lệnh dừng micro chủ động; giữ offscreen vì cùng document có thể đang phát TTS.
  // CHỈ đóng sau khi popup đã nhận event (event được broadcast tới cả popup lẫn SW cùng lúc).
  if (msg?.type === "asr-event") {
    // Phiên giữ sẵn (msg.warm) sống qua nhiều lượt — đóng offscreen là mất mic + WS vừa giữ.
    if ((msg.event === "final" || msg.event === "error") && !msg.warm) {
      closeOffscreen();
    }
    return false;
  }
  // TTS phát tại offscreen (sống xuyên chuyển trang, miễn autoplay policy). Tái dùng
  // document nếu có, KHÔNG đóng sau khi đọc — asr-start vẫn tạo mới (cắt loa = barge-in).
  if (msg?.type === "tts-speak") {
    (async () => {
      try {
        if (!(await chrome.offscreen.hasDocument())) {
          await chrome.offscreen.createDocument(OFFSCREEN_OPTS).catch((e) => {
            if (!/single offscreen/i.test(e?.message || "")) throw e;
          });
        }
        chrome.runtime.sendMessage(
          {
            target: "offscreen",
            cmd: "tts-speak",
            url: msg.url,
            protocols: msg.protocols || [],
            text: msg.text,
            id: msg.id,
          },
          () => void chrome.runtime.lastError,
        );
        sendResponse({ ok: true });
      } catch (e) {
        sendResponse({ ok: false, error: e?.message || String(e) });
      }
    })();
    return true; // async sendResponse
  }
  if (msg?.type === "tts-stop") {
    chrome.runtime.sendMessage(
      { target: "offscreen", cmd: "tts-stop" },
      () => void chrome.runtime.lastError,
    );
    sendResponse?.({ ok: true });
    return false;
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
  if (await coPanelDangLamViec()) return true;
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
// Sidebar tự ghi trạng thái (lib/trangThai.js) theo tab — background không hỏi thẳng được iframe hay
// khung bên. Có panel nào "đang làm việc" trong 10 giây gần nhất (đang tải tệp quét lên, đang gọi BE…)
// là bận. Nhịp quá 60 giây = panel đã chết → dọn.
const TIEN_TO_TRANG_THAI_PANEL = "tlnd_trang_thai_panel:";
async function coPanelDangLamViec() {
  const kho = chrome.storage.session || chrome.storage.local;
  let tatCa;
  try { tatCa = await kho.get(null); } catch (e) { return false; }
  // Trình duyệt cũ không trả Promise → không biết gì → coi như bận (cùng quy ước với các tab).
  if (tatCa === undefined || tatCa === null) return !hoTroPromise();
  const gio = Date.now();
  const hetHan = [];
  let ban = false;
  for (const [k, v] of Object.entries(tatCa)) {
    if (!k.startsWith(TIEN_TO_TRANG_THAI_PANEL)) continue;
    const tuoi = gio - Number(v?.luc || 0);
    if (tuoi > 60 * 1000) { hetHan.push(k); continue; }
    if (tuoi <= 10 * 1000 && v?.tt === "dang-lam-viec") ban = true;
  }
  if (hetHan.length) { try { await kho.remove(hetHan); } catch (_) { /* ignore */ } }
  return ban;
}

// Sidebar vừa nghe agent báo có bản extension mới trên đĩa → kiểm NGAY, khỏi chờ nhịp 1 phút.
// kiemBanMoi tự giữ mọi luật "chỉ nạp lại khi rảnh", nên gọi thêm lần nào cũng an toàn.
chrome.runtime.onMessage.addListener((msg) => {
  if (msg?.action === "hccKiemBanMoiNgay") void kiemBanMoi();
});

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

// moPanelTheoIcon chỉ tiêm lại content_scripts[0] (isolated). Cầu nối SurveyJS (content/surveyjs-main.js, MAIN
// world) nằm ở nhóm khác: trang Cổng DVC quốc gia mới tải đúng lúc extension tự nạp lại (kiemBanMoi), hoặc mở trước
// khi extension chạy, thì không có cầu nối — ô ngày / radio không điền được, ô bắt buộc trống không được tô
// (req_d366c112be61). content/fill-surveyjs.js hỏi thử cầu nối, không ai trả lời thì nhờ tiêm lại nhóm MAIN vào đúng
// frame. Chỉ tiêm khi trang thật sự chưa có: tiêm chồng lên bản đang sống thì phần chặn hộp chọn tệp tách làm hai
// trạng thái, hộp chọn tệp của máy bật lên lúc đính kèm.
const SJS_MAIN_FILE = "content/surveyjs-main.js";
async function tiemCauNoiSurveyJs(sender) {
  const tabId = sender?.tab?.id;
  const nhom = (chrome.runtime.getManifest().content_scripts || [])
    .find((cs) => cs.world === "MAIN" && (cs.js || []).includes(SJS_MAIN_FILE));
  if (tabId == null || !nhom) return { ok: false, error: "no-tab-or-group" };
  if (!(nhom.matches || []).some((mau) => khopMauUrl(sender.url || sender.tab?.url, mau))) {
    return { ok: false, error: "not-dvcqg" };
  }
  const target = { tabId, frameIds: [sender.frameId ?? 0] };
  const [daCo] = await chrome.scripting.executeScript({
    target, world: "MAIN", func: () => typeof window.__TLND_SJS_HANDLER__ === "function",
  });
  if (daCo?.result) return { ok: true, injected: false };
  await chrome.scripting.executeScript({ target, world: "MAIN", files: nhom.js });
  console.info("[BG] Đã tiêm lại cầu nối SurveyJS vào tab", tabId);
  return { ok: true, injected: true };
}

// Hàm có tên (không viết listener nặc danh): test cắt background.js theo mốc listener nặc danh đầu tiên.
function onInjectSurveyJsMain(msg, sender, sendResponse) {
  if (msg?.action !== "injectSurveyJsMain") return undefined;
  tiemCauNoiSurveyJs(sender)
    .then(sendResponse)
    .catch((e) => sendResponse({ ok: false, error: String(e?.message || e) }));
  return true;
}
chrome.runtime.onMessage.addListener(onInjectSurveyJsMain);
