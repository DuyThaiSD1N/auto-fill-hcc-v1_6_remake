// Theo dõi ca sửa (14/12/2026, người dùng yêu cầu; bản clone thử trước, từ 1.32.3 có trong Auto Fill chính): cán bộ tự làm trên
// trình duyệt của mình (Chrome, Edge, Cốc Cốc…), extension ghi từng
// bước (theo-doi/recorder.js ở background: tải trang cổng, điền, đính kèm, lỗi trên panel, bấm nộp) kèm ảnh màn hình + bản chụp
// trang, gửi thẳng về ca sửa lỗi trên web Agent tự sửa (POST /agent-api/watch/steps, mã theo dõi do web cấp).
// Cùng giao thức với bản clone trợ lý (tro-ly-nguoi-dan-extension-theo-doi/theo-doi/theo-doi.js); khác ở chỗ chạy được cả trong
// service worker (không có window / document) và nghe chrome.storage.onChanged để trang Cài đặt bật / tắt là background biết ngay.
// Mọi lỗi đều nuốt, không chặn luồng chính. Mặc định TẮT: chỉ chạy khi cán bộ dán mã theo dõi và bật trong Cài đặt.
// Ảnh màn hình (tabs.captureVisibleTab) và gửi tới web Agent tự sửa (địa chỉ tuỳ nơi cài, không có CORS) cần quyền mọi trang:
// bản chính khai "<all_urls>" ở optional_host_permissions và chỉ hỏi lúc bật theo dõi, nên cập nhật extension không bật hộp hỏi
// quyền với người không dùng.
(() => {
  "use strict";

  const KEY = "hcc_theo_doi";
  const DEFAULT_AGENT = "http://localhost:12008";
  // Mã theo dõi: "<mã ca>.<bí mật>" (web cấp ở trang chi tiết ca, khối "Theo dõi trên Chrome").
  const CODE_RE = /^[A-Za-z0-9_-]{4,80}\.[A-Za-z0-9_-]{16,128}$/;

  let state = { on: false, code: "", agent: DEFAULT_AGENT, sent: 0, lastError: "" };
  const listeners = new Set();

  function notify() {
    listeners.forEach((fn) => { try { fn(view()); } catch (_) { /* bỏ */ } });
  }

  function view() {
    return { ...state, active: active() };
  }

  function active() {
    return state.on === true && CODE_RE.test(state.code);
  }

  function jobOf(code) {
    return String(code || "").split(".")[0];
  }

  function cleanAgent(url) {
    const v = String(url || "").trim().replace(/\/+$/, "");
    return /^https?:\/\/[^\s/]+$/.test(v) ? v : DEFAULT_AGENT;
  }

  function apply(v) {
    v = v || {};
    state = {
      on: v.on === true, code: String(v.code || ""), agent: cleanAgent(v.agent),
      sent: Number(v.sent) || 0, lastError: String(v.lastError || ""),
    };
    notify();
  }

  let loaded = false;
  function load() {
    try {
      chrome.storage.local.get([KEY], (res) => { void chrome.runtime.lastError; loaded = true; apply(res?.[KEY]); });
      chrome.storage.onChanged.addListener((changes, area) => {
        if (area === "local" && changes[KEY]) apply(changes[KEY].newValue);
      });
    } catch (_) { /* không có chrome.storage (test) */ }
  }

  function save(next) {
    const reset = next.code !== undefined || next.on === true;
    state = {
      ...state, ...next, agent: cleanAgent(next.agent ?? state.agent),
      ...(reset ? { sent: 0, lastError: "" } : {}),
    };
    try { chrome.storage.local.set({ [KEY]: state }); } catch (_) { /* bỏ */ }
    notify();
  }

  // Ghi kết quả gửi (đếm, lỗi, tắt khi mã hỏng) lên bản MỚI NHẤT trong storage, và chỉ khi mã vẫn là mã vừa gửi: người dùng
  // đổi mã / tắt ở trang Cài đặt lúc đang gửi thì bản cũ của background không được đè lên.
  function saveResult(code, next) {
    const write = (current) => {
      const now = { ...current, agent: cleanAgent(current.agent) };
      if (String(now.code || "") !== code) return;
      const merged = { ...now, ...next, ...(next.sent === undefined ? {} : { sent: (Number(now.sent) || 0) + 1 }) };
      try { chrome.storage.local.set({ [KEY]: merged }); } catch (_) { /* bỏ */ }
      apply(merged);
    };
    try {
      chrome.storage.local.get([KEY], (res) => { void chrome.runtime.lastError; write(res?.[KEY] || state); });
    } catch (_) {
      write(state);  // không có chrome.storage (test)
    }
  }

  // Gửi một bước. Quá cỡ (413) thì bỏ bản chụp trang, chỉ gửi nhật ký + ảnh. Mã sai / ca đã xoá (401/403/404) thì tắt theo dõi.
  async function send(form) {
    if (!active()) return false;
    const code = state.code;
    const url = `${state.agent}/agent-api/watch/steps`;
    const post = () => fetch(url, { method: "POST", headers: { "X-Watch-Code": code }, body: form });
    try {
      let res = await post();
      if (res.status === 413 && form.has("frame")) {
        form.delete("frame");
        res = await post();
      }
      if (res.ok) { saveResult(code, { sent: 1, lastError: "" }); return true; }
      if ([401, 403, 404].includes(res.status)) {
        saveResult(code, {
          on: false,
          lastError: res.status === 404 ? "Không tìm thấy ca sửa của mã này." : "Mã theo dõi không đúng hoặc đã được cấp lại.",
        });
        return false;
      }
      saveResult(code, { lastError: `Web Agent tự sửa trả HTTP ${res.status}.` });
    } catch (_) {
      saveResult(code, { lastError: `Không gửi được tới ${state.agent} (dịch vụ agent chưa chạy?).` });
    }
    return false;
  }

  // Xin quyền mọi trang (phải gọi ngay trong lượt bấm của người dùng). Đã có quyền thì trình duyệt trả true luôn, không hỏi.
  function askPermission() {
    try {
      if (!chrome.permissions?.request) return Promise.resolve(true);
      return Promise.resolve(chrome.permissions.request({ origins: ["<all_urls>"] })).catch(() => false);
    } catch (_) {
      return Promise.resolve(false);
    }
  }

  // Nối vào trang Cài đặt (khối "Theo dõi ca sửa" trong settings.html).
  let bound = false;
  function bindSettings(doc) {
    if (bound || !doc) return;
    const $on = doc.getElementById("theoDoiOn");
    const $code = doc.getElementById("theoDoiCode");
    const $agent = doc.getElementById("theoDoiAgent");
    const $status = doc.getElementById("theoDoiStatus");
    if (!$on || !$code || !$agent || !$status) return;
    bound = true;
    const render = (v) => {
      $on.checked = v.active;
      if (doc.activeElement !== $code) $code.value = v.code;
      if (doc.activeElement !== $agent) $agent.value = v.agent;
      $status.classList.toggle("error", !!v.lastError);
      $status.textContent = v.lastError
        || (v.active ? `Đang gửi từng bước về ca ${jobOf(v.code)} · đã gửi ${v.sent} bước.`
          : (v.on && !CODE_RE.test(v.code) ? "Mã theo dõi chưa đúng dạng." : "Đang tắt."));
    };
    listeners.add(render);
    $on.addEventListener("change", () => {
      const code = $code.value.trim();
      if ($on.checked && !CODE_RE.test(code)) {
        $on.checked = false;
        $status.textContent = "Dán mã theo dõi lấy ở trang chi tiết ca trên web Agent tự sửa trước.";
        return;
      }
      if (!$on.checked) { save({ on: false, code, agent: $agent.value }); return; }
      void askPermission().then((ok) => {
        if (!ok) {
          $on.checked = false;
          $status.classList.add("error");
          $status.textContent = "Chưa cho phép quyền đọc và chụp trang: bật lại rồi bấm \"Cho phép\" để gửi được từng bước.";
          return;
        }
        save({ on: true, code, agent: $agent.value });
      });
    });
    $code.addEventListener("change", () => save({ code: $code.value.trim() }));
    $agent.addEventListener("change", () => save({ agent: $agent.value }));
    render(view());
  }

  globalThis.hccTheoDoi = {
    active, send, view, save, bindSettings, askPermission, onChange: (fn) => listeners.add(fn), CODE_RE, KEY,
    loaded: () => loaded,  // đã đọc xong cài đặt từ storage (service worker vừa khởi động thì chưa)
  };
  load();
})();

// Trang Cài đặt (settings.html) nạp file này: tự nối khối "Theo dõi ca sửa" khi trang dựng xong. Service worker không có document.
if (typeof document !== "undefined" && document.addEventListener) {
  document.addEventListener("DOMContentLoaded", () => globalThis.hccTheoDoi?.bindSettings(document));
}
