// Móc theo dõi ca sửa vào panel Auto Fill (popup.html), 14/12/2026. Nạp SAU popup.js, không sửa popup.js:
// bọc ba hàm toàn cục của popup.js / trình duyệt rồi báo cho background (theo-doi/recorder.js) qua {action: "hccTheoDoi"}:
// - sendToContent: lệnh điền / đính / chọn cơ quan xuống trang → bước "fill" / "attach" / "step" khi lệnh xong;
// - setStatus: dòng trạng thái panel → nhật ký; dòng lỗi → bước "error";
// - fetch: lượt gọi backend /api/… (POST, hoặc chậm quá 3 giây) → nhật ký kèm mã req và thời gian, để ca sửa nối được bước trên
//   cổng với req ở backend và biết chậm ở đâu.
// Theo dõi tắt (hccTheoDoi chưa bật trong Cài đặt) thì panel không gửi gì, các hàm bọc chỉ gọi thẳng bản gốc.
(() => {
  "use strict";

  const STEP_OF = {
    fillFields: "fill",
    patchFields: "fill",
    fillBacNinhAuthorizedPerson: "fill",
    attachFilesByPlan: "attach",
    attachFilesViaWallet: "attach",
    startAttachAllBusiness: "attach",
    startSplitAttachQueue: "attach",
    stageDossierTabAttach: "attach",
    fillAgencyByPlan: "step",
    navigateBusinessPage: "step",
  };

  // Chỉ báo khi theo dõi đang bật (đọc cùng khoá cài đặt với theo-doi/theo-doi.js; background còn kiểm mã lần nữa).
  let watching = false;
  try {
    chrome.storage.local.get(["hcc_theo_doi"], (res) => { void chrome.runtime.lastError; watching = res?.hcc_theo_doi?.on === true; });
    chrome.storage.onChanged.addListener((changes, area) => {
      if (area === "local" && changes.hcc_theo_doi) watching = changes.hcc_theo_doi.newValue?.on === true;
    });
  } catch (_) { /* không có chrome.storage */ }

  function report(entry, trigger) {
    if (!watching) return;
    try { chrome.runtime.sendMessage({ action: "hccTheoDoi", entry, trigger }, () => void chrome.runtime.lastError); } catch (_) { /* bỏ */ }
  }

  function short(value, max = 240) {
    if (value == null) return "";
    if (typeof value === "string") return value.slice(0, max);
    if (value instanceof Error) return String(value.message || value).slice(0, max);
    try { return JSON.stringify(value).slice(0, max); } catch (_) { return String(value).slice(0, max); }
  }

  // Tóm tắt lệnh gửi xuống trang: không chép giá trị ô (dữ liệu người dân), chỉ đếm.
  function describe(payload) {
    const bits = [];
    if (Array.isArray(payload?.fields)) bits.push(`${payload.fields.length} ô`);
    if (Array.isArray(payload?.attachments)) bits.push(`${payload.attachments.length} mục đính`);
    if (Array.isArray(payload?.files)) bits.push(`${payload.files.length} tệp`);
    if (payload?.procedure) bits.push(String(payload.procedure));
    return bits.join(" · ");
  }

  function outcome(res) {
    if (!res) return "không trả lời";
    if (res.__messageError) return `lỗi gửi: ${res.__messageError}`;
    if (res.error) return `lỗi: ${short(res.error, 160)}`;
    const bits = [];
    for (const k of ["filled", "notFound", "attached", "failed", "skipped"]) {
      const v = res[k] ?? res.report?.[k];
      if (Array.isArray(v)) bits.push(`${k} ${v.length}`);
      else if (typeof v === "number") bits.push(`${k} ${v}`);
    }
    return bits.length ? bits.join(", ") : (res.ok === false ? "không thành công" : "xong");
  }

  if (typeof globalThis.sendToContent === "function") {
    const original = globalThis.sendToContent;
    globalThis.sendToContent = async function theoDoiSendToContent(payload) {
      const step = STEP_OF[payload?.action];
      if (!step || !watching) return original.apply(this, arguments);
      const started = Date.now();
      report({ src: "panel", action: payload.action, detail: describe(payload) });
      let res;
      try {
        res = await original.apply(this, arguments);
        return res;
      } catch (err) {
        res = { error: err };
        throw err;
      } finally {
        const failed = !res || res.__messageError || res.error || res.ok === false;
        report({
          src: "panel", action: `${payload.action}:done`, result: `${outcome(res)} · ${Math.round((Date.now() - started) / 100) / 10}s`,
        }, failed ? "error" : step);
      }
    };
  }

  if (typeof globalThis.setStatus === "function") {
    const original = globalThis.setStatus;
    let lastText = "";
    globalThis.setStatus = function theoDoiSetStatus(input, type) {
      const result = original.apply(this, arguments);
      try {
        const text = (document.getElementById("status")?.textContent || short(input)).trim();
        if (text && text !== lastText) {
          lastText = text;
          report({ src: "status", detail: text, result: type || "" }, type === "err" ? "error" : undefined);
        }
      } catch (_) { /* bỏ */ }
      return result;
    };
  }

  if (typeof globalThis.fetch === "function") {
    const original = globalThis.fetch;
    globalThis.fetch = async function theoDoiFetch(input, init) {
      if (!watching) return original.apply(this, arguments);
      const url = String(input?.url || input || "");
      const method = String(init?.method || input?.method || "GET").toUpperCase();
      let path = "";
      try { path = new URL(url, location.href).pathname; } catch (_) { /* bỏ */ }
      if (!path.startsWith("/api/") || /\/agent-api\//.test(path)) return original.apply(this, arguments);
      const started = Date.now();
      let res;
      try {
        res = await original.apply(this, arguments);
        return res;
      } finally {
        const ms = Date.now() - started;
        if (method !== "GET" || ms > 3000 || !res?.ok) {
          void (async () => {
            let requestId = "";
            try {
              if (res && /json/i.test(res.headers.get("content-type") || "") && /\/process/.test(path)) {
                requestId = String((await res.clone().json())?.requestId || "");
              }
            } catch (_) { /* bỏ */ }
            report({
              src: "backend", action: `${method} ${path}`.slice(0, 120),
              result: `${res ? `HTTP ${res.status}` : "không tới được"} · ${Math.round(ms / 100) / 10}s`, detail: requestId,
            });
          })();
        }
      }
    };
  }
})();
