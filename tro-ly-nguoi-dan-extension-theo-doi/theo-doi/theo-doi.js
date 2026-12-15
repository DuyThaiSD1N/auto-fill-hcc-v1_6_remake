// Theo dõi ca sửa (14/12/2026; bản clone thử trước, từ 1.22.5 có trong trợ lý chính): cán bộ tự làm trên trình duyệt của mình, extension ghi từng bước — mỗi mốc bản
// chụp trang (lib/pageSnapshot.js: đổi bước cổng, điền xong, đính xong, lỗi, bấm nộp, toast, kẹt, tin nhắn) kèm ảnh màn hình —
// và gửi thẳng về ca sửa lỗi trên web Agent tự sửa (POST /agent-api/watch/steps, mã theo dõi do web cấp).
// Không phụ thuộc cờ pageSnapshot của BE. Mọi lỗi đều nuốt, không chặn luồng chính. Mặc định TẮT.
// Ảnh màn hình và gửi tới web Agent tự sửa (địa chỉ tuỳ nơi cài, không có CORS) cần quyền mọi trang: bản chính khai "<all_urls>"
// ở optional_host_permissions và chỉ hỏi lúc bật theo dõi, nên cập nhật extension không bật hộp hỏi quyền với người không dùng.
(() => {
  "use strict";

  const KEY = "tlnd_theo_doi";
  const DEFAULT_AGENT = "http://localhost:12008";
  // Mã theo dõi: "<mã ca>.<bí mật>" (web cấp ở trang chi tiết ca, nút "Mã theo dõi trên Chrome").
  const CODE_RE = /^[A-Za-z0-9_-]{4,80}\.[A-Za-z0-9_-]{16,128}$/;

  let state = { on: false, code: "", agent: DEFAULT_AGENT };
  let sent = 0;
  let lastError = "";
  const listeners = new Set();

  function notify() {
    listeners.forEach((fn) => { try { fn(view()); } catch (_) { /* bỏ */ } });
  }

  function view() {
    return { ...state, sent, lastError, active: active() };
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

  function load() {
    try {
      chrome.storage.local.get([KEY], (res) => {
        void chrome.runtime.lastError;
        const v = res?.[KEY] || {};
        state = { on: v.on === true, code: String(v.code || ""), agent: cleanAgent(v.agent) };
        notify();
      });
    } catch (_) { /* không có chrome.storage (kiosk / test) */ }
  }

  function save(next) {
    state = { ...state, ...next, agent: cleanAgent(next.agent ?? state.agent) };
    if (next.code !== undefined || next.on === true) { sent = 0; lastError = ""; }
    try { chrome.storage.local.set({ [KEY]: state }); } catch (_) { /* bỏ */ }
    notify();
  }

  // Gửi một bước. Quá cỡ (413) thì bỏ DOM, chỉ gửi nhật ký + ảnh. Mã sai / ca đã xoá (401/403/404) thì tắt theo dõi.
  async function send(form) {
    if (!active()) return;
    const url = `${state.agent}/agent-api/watch/steps`;
    const post = () => fetch(url, { method: "POST", headers: { "X-Watch-Code": state.code }, body: form });
    try {
      let res = await post();
      if (res.status === 413 && form.has("frame")) {
        form.delete("frame");
        res = await post();
      }
      if (res.ok) { sent += 1; lastError = ""; notify(); return; }
      if ([401, 403, 404].includes(res.status)) {
        lastError = res.status === 404 ? "Không tìm thấy ca sửa của mã này." : "Mã theo dõi không đúng hoặc đã được cấp lại.";
        save({ on: false });
        return;
      }
      lastError = `Web Agent tự sửa trả HTTP ${res.status}.`;
    } catch (_) {
      lastError = `Không gửi được tới ${state.agent} (dịch vụ agent chưa chạy?).`;
    }
    notify();
  }

  // Xin quyền mọi trang (phải gọi ngay trong lượt bấm). Đã có quyền thì trình duyệt trả true luôn; kiosk không có API thì cho qua.
  function askPermission() {
    try {
      if (!chrome.permissions?.request) return Promise.resolve(true);
      return Promise.resolve(chrome.permissions.request({ origins: ["<all_urls>"] })).catch(() => false);
    } catch (_) {
      return Promise.resolve(true);
    }
  }

  // Nối vào màn Cài đặt của sidebar (khối "Theo dõi ca sửa" trong sidebar.html).
  let bound = false;
  function bindSettings() {
    if (bound) return;
    const $sw = document.getElementById("theo-doi-switch");
    const $code = document.getElementById("theo-doi-code");
    const $agent = document.getElementById("theo-doi-agent");
    const $status = document.getElementById("theo-doi-status");
    const $badge = document.getElementById("theo-doi-badge");
    if (!$sw || !$code || !$agent || !$status) return;
    bound = true;
    const render = (v) => {
      $sw.setAttribute("aria-checked", v.active ? "true" : "false");
      if (document.activeElement !== $code) $code.value = v.code;
      if (document.activeElement !== $agent) $agent.value = v.agent;
      if ($badge) $badge.hidden = !v.active;
      $status.textContent = v.lastError
        || (v.active ? `Đang gửi từng bước về ca ${jobOf(v.code)} · đã gửi ${v.sent} bước.`
          : (state.on && !CODE_RE.test(state.code) ? "Mã theo dõi chưa đúng dạng." : "Đang tắt."));
    };
    listeners.add(render);
    $sw.addEventListener("click", () => {
      const code = $code.value.trim();
      if (!state.on && !CODE_RE.test(code)) {
        $status.textContent = "Dán mã theo dõi lấy ở trang chi tiết ca trên web Agent tự sửa trước.";
        return;
      }
      if (state.on) { save({ on: false, code, agent: $agent.value }); return; }
      void askPermission().then((ok) => {
        if (!ok) {
          $status.textContent = "Chưa cho phép quyền đọc và chụp trang: bấm bật lại rồi chọn \"Cho phép\".";
          return;
        }
        save({ on: true, code, agent: $agent.value });
      });
    });
    $code.addEventListener("change", () => save({ code: $code.value.trim() }));
    $agent.addEventListener("change", () => save({ agent: $agent.value }));
    render(view());
  }

  window.tlndTheoDoi = { active, send, view, save, bindSettings, askPermission, onChange: (fn) => listeners.add(fn), CODE_RE };
  load();
})();
