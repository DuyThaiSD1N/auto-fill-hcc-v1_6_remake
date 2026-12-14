// Nhận lệnh từ popup và điền dữ liệu cứng vào form hộ tịch điện tử.

// Guard chống nạp trùng: nếu content script bị inject lại (vd background re-inject sau khi
// reload extension), KHÔNG đăng ký listener lần 2 → tránh 1 click toggle 2 lần (mở rồi đóng ngay).
(() => {
  const CONTENT_VERSION = "panel-after-fill-v3";
  if (window.__AUTOFILL_HCC_MESSAGE_HANDLER__) {
    try {
      chrome.runtime.onMessage.removeListener(window.__AUTOFILL_HCC_MESSAGE_HANDLER__);
    } catch (e) {
      console.warn("[AutoFill] Không gỡ được listener cũ:", e);
    }
  }
  window.__AUTOFILL_HCC_CONTENT__ = true;
  window.__AUTOFILL_HCC_CONTENT_VERSION__ = CONTENT_VERSION;
  // Dấu hiệu "content script đã nạp" đọc được từ Console ngữ cảnh top (biến window ở trên nằm trong
  // isolated world, Console của trang không thấy): document.documentElement.dataset.hccContent.
  try { document.documentElement?.setAttribute("data-hcc-content", CONTENT_VERSION); } catch (_) { /* ignore */ }

  // Namespace chia sẻ giữa các file content (fill-angular.js...). Mỗi file 1 IIFE, giao tiếp qua đây.
  const H = (window.__HCC__ = window.__HCC__ || {});

  // ===== Location Manager: Load địa chỉ tỉnh/xã =====
  // Init và load data ngay khi content script chạy
  (async function initLocationManager() {
    // content/locations.js nạp trước content.js, nhưng nếu thiếu (hoặc đã nạp xong) thì bỏ qua —
    // gọi thẳng .load() trên undefined sẽ ném lỗi và chặn cả phần khởi tạo panel bên dưới.
    if (!window.locationManager || window.locationManager.loaded) return;
    try {
      await window.locationManager.load();
      console.log('[AutoFill] LocationManager loaded successfully');
    } catch (error) {
      console.error('[AutoFill] Failed to load LocationManager:', error);
    }
  })();

  // ===== Floating panel (chỉ trong top frame) =====
  const PANEL_ID = "autofill-hcc-panel";
  const BUBBLE_ID = "autofill-hcc-bubble";
  const IFRAME_ID = "autofill-hcc-iframe";
  const DROP_MASK_ID = "autofill-hcc-drop-mask"; // mask che kín panel lúc kéo file từ ngoài vào (xem wireExternalFileDrop)
  const UPDATE_BTN_ID = "autofill-hcc-cap-nhat";               // nút "Cập nhật" trên header (xem veNutCapNhat)
  const UPDATE_CONFIRM_ID = "autofill-hcc-cap-nhat-xac-nhan";
  const KHOA_BAN_CHO = "hcc_ban_moi_cho";                      // background (kiemBanMoi) ghi / xoá
  const IS_TOP_FRAME = window === window.top;
  const PANEL_MIN_H = 160; // chiều cao tối thiểu của iframe (px)
  // Nhãn phiên bản ở header panel = "<số> · <ngày phát hành>".
  //
  // SỐ đọc thẳng từ manifest, không gõ tay: bản trước gõ tay và đã trôi thật —
  // header hiện "1.17 · 8/9" trong khi manifest đã là 1.17.0.6. Đúng lúc cần trả
  // lời "bản vá đã tới máy này chưa?" thì nhãn lại nói sai.
  // NGÀY vẫn ghi tay (để hỗ trợ), đổi cùng mục đầu changelog.js — tests/release-version.test.js kiểm.
  const APP_RELEASE_DATE = "14/12";
  const APP_VERSION_LABEL = (() => {
    let v = "?";
    try { v = chrome.runtime.getManifest().version; } catch (e) { /* context đã mất */ }
    return `${v} · ${APP_RELEASE_DATE}`;
  })();
  // Trạng thái panel lưu THEO TAB (autofill_panel_open_<tabId>) để mỗi tab là 1 phiên độc lập:
  // reload cùng tab thì tự mở lại, nhưng mở TAB MỚI sẽ không bị kéo panel/phiên của tab cũ sang.
  let CURRENT_TAB_ID = null;

  function panelOpenKey() {
    return "autofill_panel_open_" + (CURRENT_TAB_ID ?? "");
  }
  // Trạng thái ĐÃ THU NHỎ (bubble) — lưu riêng để reload/postback dựng lại BUBBLE, KHÔNG bung panel full che form.
  function panelMinKey() {
    return "autofill_panel_min_" + (CURRENT_TAB_ID ?? "");
  }
  // Chỉ trạng thái thu nhỏ DO EXTENSION tạo ra sau khi nhận dữ liệu mới được tự mở lại ở bước đính kèm.
  // Tách key khỏi panelMinKey để không bao giờ hiểu nhầm thao tác thu nhỏ thủ công của cán bộ.
  function panelAutoMinKey() {
    return "autofill_panel_auto_min_" + (CURRENT_TAB_ID ?? "");
  }

  // sessionStorage: ĐỒNG BỘ, sống qua reload TRONG CÙNG TAB, tab MỚI không kế thừa → dùng để dựng lại
  // panel NGAY LẬP TỨC khi reload (không chờ async getTabId/storage → hết giật "ẩn rồi hiện").
  const SS_OPEN = "__af_panel_open";
  const SS_MIN = "__af_panel_min"; // đang thu nhỏ (bubble) — song song SS_OPEN, đồng bộ để reload giữ nguyên bubble
  const SS_AUTO_MIN = "__af_panel_auto_min"; // JSON { reason, procedure, phase, expiresAt }
  const SS_TAB = "__af_tab_id";
  const AUTO_MIN_TTL_MS = 30 * 60 * 1000;
  // Phiên "điền 8 trang" đang chạy (đồng bộ, sống qua reload trong cùng tab). Khi bật, KHÔNG mount lại
  // panel/iframe (nặng → nhấp nháy mỗi postback); chỉ hiện banner tiến độ nhẹ "Đang điền X/8".
  const SS_FILLALL = "__af_fillall_active";
  const SS_FILLALL_STEP = "__af_fillall_step"; // vd "3/8" — để dựng banner NGAY lúc reload, khỏi khe trống
  // Khóa trạng thái phiên fill-all trong chrome.storage.local (phải TRÙNG FILLALL_KEY ở business-registration.js).
  // Sống suốt phiên bất kể sessionStorage → dùng làm chốt chặn mount panel ở nhánh async khôi phục.
  const FILLALL_STATE_KEY = "autofill_fillall_state";
  // Tương tự cho phiên "đính kèm nhiều bước" (đăng ký hộ kinh doanh) — cũng ẩn panel + hiện tiến độ.
  const ATTACHALL_STATE_KEY = "autofill_attachall_state";
  // Và cho phiên điền 7 trang của cổng ĐKKD qua mạng (content/procedures/enterprise-registration.js).
  // Khóa riêng vì state machine HkdOnline sẽ tự resume nếu dùng chung FILLALL_STATE_KEY.
  const ENTERPRISE_FILLALL_STATE_KEY = "autofill_enterprise_fillall";
  function sessSet(k, v) { try { window.sessionStorage.setItem(k, v); } catch (e) { /* ignore */ } }
  function sessGet(k) { try { return window.sessionStorage.getItem(k); } catch (e) { return null; } }
  function sessDel(k) { try { window.sessionStorage.removeItem(k); } catch (e) { /* ignore */ } }

  function setPanelOpen(open) {
    // Ghi sessionStorage TRƯỚC (không phụ thuộc tabId) để lần reload sau khôi phục ngay.
    if (open) sessSet(SS_OPEN, "1"); else sessDel(SS_OPEN);
    if (CURRENT_TAB_ID == null) return; // chưa biết tab → chưa ghi chrome.storage, tránh key global
    try {
      if (open) chrome.storage.local.set({ [panelOpenKey()]: true });
      else chrome.storage.local.remove(panelOpenKey());
    } catch (e) { /* ignore */ }
  }

  // Lưu/xoá trạng thái thu nhỏ (mirror sessionStorage + chrome.storage như setPanelOpen).
  function setPanelMinimized(min) {
    if (min) sessSet(SS_MIN, "1"); else sessDel(SS_MIN);
    if (CURRENT_TAB_ID == null) return;
    try {
      if (min) chrome.storage.local.set({ [panelMinKey()]: true });
      else chrome.storage.local.remove(panelMinKey());
    } catch (e) { /* ignore */ }
  }

  function normalizeAutoMinState(value) {
    if (!value || typeof value !== "object") return null;
    if (value.reason !== "after-fill") return null;
    const expiresAt = Number(value.expiresAt || 0);
    if (!expiresAt || expiresAt <= Date.now()) return null;
    return {
      reason: "after-fill",
      procedure: String(value.procedure || ""),
      phase: value.phase === "filled" ? "filled" : "filling",
      expiresAt,
    };
  }

  function readAutoMinState() {
    try {
      const raw = sessGet(SS_AUTO_MIN);
      const state = normalizeAutoMinState(raw ? JSON.parse(raw) : null);
      if (!state && raw) sessDel(SS_AUTO_MIN);
      return state;
    } catch (_) {
      sessDel(SS_AUTO_MIN);
      return null;
    }
  }

  function setAutoMinState(value) {
    const state = normalizeAutoMinState(value);
    if (state) sessSet(SS_AUTO_MIN, JSON.stringify(state));
    else sessDel(SS_AUTO_MIN);
    if (CURRENT_TAB_ID == null) return;
    try {
      if (state) chrome.storage.local.set({ [panelAutoMinKey()]: state });
      else chrome.storage.local.remove(panelAutoMinKey());
    } catch (_) { /* ignore */ }
  }

  function clearAutoMinState() {
    setAutoMinState(null);
  }

  function removeUI() {
    goPreview(); // dong panel thi khong de khung xem truoc lo lung tren trang
    document.getElementById(PANEL_ID)?.remove();
    document.getElementById(BUBBLE_ID)?.remove();
    setPanelOpen(false);
    setPanelMinimized(false); // đóng hẳn → xoá luôn cờ thu nhỏ
    clearAutoMinState();
  }

  // ---- Trang này có mở được panel không? -----------------------------------
  //
  // `web_accessible_resources.matches` trong manifest mới là thứ quyết định,
  // KHÔNG phải `content_scripts.matches`. Panel là một
  // <iframe src="chrome-extension://…/popup.html">, và Chromium TỪ CHỐI nạp nó
  // từ trang không nằm trong danh sách đó.
  //
  // Phải kiểm vì có một đường đi vòng: bấm biểu tượng extension thì background
  // dùng activeTab + chrome.scripting tiêm content.js vào BẤT KỲ trang nào, kể
  // cả trang ngoài danh sách (xem chrome.action.onClicked). Khi đó content.js
  // dựng được khung panel nhưng iframe bên trong bị chặn — cán bộ nhận một cái
  // hộp CHẾT, không một lời giải thích, còn console chỉ có đúng một dòng
  // "Denying load of chrome-extension://…". Gặp thật 2026-09-11.
  function khopMauMatch(mau, url) {
    if (mau === "<all_urls>") return true;
    const m = /^(\*|https?|file|ftp):\/\/(\*|(?:\*\.)?[^/*]+)?(\/.*)$/.exec(mau);
    if (!m) return false;
    const [, giaoThuc, host, duong] = m;
    let u;
    try { u = new URL(url); } catch (e) { return false; }
    if (giaoThuc !== "*" && u.protocol !== giaoThuc + ":") return false;
    if (host && host !== "*") {
      if (host.startsWith("*.")) {
        const goc = host.slice(2);
        if (u.hostname !== goc && !u.hostname.endsWith("." + goc)) return false;
      } else if (u.hostname !== host) {
        return false;
      }
    }
    const re = new RegExp("^" + duong.split("*").map((x) => x.replace(/[.+?^${}()|[\]\\]/g, "\\$&")).join(".*") + "$");
    return re.test(u.pathname + u.search);
  }

  function trangDuocHoTro(url) {
    let khoi;
    try { khoi = chrome.runtime.getManifest().web_accessible_resources || []; }
    catch (e) { return true; } // không đọc được manifest thì đừng tự chặn
    const dia = url || location.href;
    for (const b of khoi) {
      if (!(b && Array.isArray(b.matches))) continue;
      if (!(Array.isArray(b.resources) && b.resources.some((r) => r === "popup.html"))) continue;
      if (b.matches.some((mau) => khopMauMatch(mau, dia))) return true;
    }
    return false;
  }

  function togglePanel() {
    if (!IS_TOP_FRAME) return;
    // Đang mở (kể cả đang thu nhỏ) → coi như đóng hẳn.
    if (document.getElementById(PANEL_ID) || document.getElementById(BUBBLE_ID)) {
      removeUI();
      return;
    }
    if (!trangDuocHoTro()) {
      showPageToast(
        "Trang này không nằm trong danh sách cổng dịch vụ công được hỗ trợ nên không mở được bảng trợ lý. " +
        "Hãy mở đúng trang cổng dịch vụ công rồi bấm lại.", "warn");
      console.warn("[AutoFill] Không mở panel: %s không khớp web_accessible_resources.matches trong manifest.", location.href);
      return;
    }
    // Lấy tabId của frame này (để iframe biết gửi message đúng tab khi user đổi tab khác).
    chrome.runtime.sendMessage({ action: "getTabId" }, (res) => {
      createPanel(res?.tabId ?? "");
    });
  }

  // Button trong header/hộp xác nhận nằm ở light DOM nên ăn CSS thẻ `button` của trang (HkdOnline đặt
  // display:block + float + margin + font Tahoma → hai nút –/× xếp chồng, header méo). Chốt inline các
  // thuộc tính đó; inline thắng mọi rule không !important của trang.
  const BUTTON_STYLE_RESET = { float: "none", margin: "0", fontFamily: "inherit", minWidth: "0", width: "auto", height: "auto" };

  function _headerBtn(txt) {
    const b = document.createElement("button");
    b.textContent = txt;
    Object.assign(b.style, BUTTON_STYLE_RESET, {
      display: "inline-block", fontWeight: "normal",
      background: "transparent", color: "#fff", border: "none",
      fontSize: "18px", lineHeight: "1", padding: "0 6px", cursor: "pointer",
    });
    return b;
  }

  // ---- Nút "Cập nhật" chủ động ---------------------------------------------
  // background (kiemBanMoi) ghi "bản mới đang chờ" vào storage mỗi nhịp kiểm; ở đây chỉ vẽ nút và hỏi xác
  // nhận. Cập nhật = nạp lại extension, mà content script bản mới chỉ được tiêm khi trang tải lại →
  // background tải lại đúng tab này sau khi nạp. Vì thế PHẢI hỏi: nội dung chưa lưu trên trang có thể mất.
  function veNutCapNhat() {
    const btn = document.getElementById(UPDATE_BTN_ID);
    if (!btn) return;
    let dangChay = "";
    try { dangChay = chrome.runtime.getManifest().version; } catch (e) { return; } // context đã mất
    chrome.storage.local.get(KHOA_BAN_CHO, (res) => {
      if (chrome.runtime.lastError) return;
      const v = res?.[KHOA_BAN_CHO]?.version;
      const hien = typeof v === "string" && !!v && v !== dangChay;
      btn.style.display = hien ? "inline-flex" : "none";
      btn.dataset.version = hien ? v : "";
      btn.title = hien ? `Đã có bản ${v} (đang dùng ${dangChay}) — bấm để cập nhật ngay` : "";
      // Header chỉ rộng 360px: đang có nút Cập nhật thì tạm cất "★ Lịch sử" cho khỏi tràn.
      const lichSu = btn.previousElementSibling;
      if (lichSu && lichSu.tagName === "BUTTON") lichSu.style.display = hien ? "none" : "";
      if (hien) {
        batNhapNhay(btn);
      } else {
        btn.__nhay?.cancel();
        btn.__nhay = null;
        document.getElementById(UPDATE_CONFIRM_ID)?.remove();
      }
    });
  }

  function batNhapNhay(btn) {
    if (btn.__nhay) return;
    // Máy bật "giảm chuyển động" thì chỉ giữ màu nổi, không nhấp nháy.
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    btn.__nhay = btn.animate(
      [
        { boxShadow: "0 0 0 0 rgba(255, 193, 7, .95)", transform: "scale(1)" },
        { boxShadow: "0 0 0 7px rgba(255, 193, 7, 0)", transform: "scale(1.06)" },
      ],
      { duration: 1300, iterations: Infinity, easing: "ease-out" },
    );
  }

  function moXacNhanCapNhat() {
    const btn = document.getElementById(UPDATE_BTN_ID);
    const root = document.getElementById(PANEL_ID);
    const version = btn?.dataset.version;
    if (!root || !version) return;
    document.getElementById(UPDATE_CONFIRM_ID)?.remove();
    const header = root.firstElementChild;
    const hop = document.createElement("div");
    hop.id = UPDATE_CONFIRM_ID;
    hop.setAttribute("role", "alertdialog");
    Object.assign(hop.style, {
      position: "absolute", left: "8px", right: "8px", top: `${(header?.offsetHeight || 32) + 6}px`,
      zIndex: "3", background: "#fff", color: "#1f2937", border: "1px solid #f4c04e",
      borderRadius: "8px", boxShadow: "0 8px 24px rgba(0,0,0,.2)", padding: "10px 12px",
      font: "12.5px/1.45 system-ui, 'Segoe UI', sans-serif", cursor: "default",
    });
    const tieuDe = document.createElement("div");
    tieuDe.textContent = `Cập nhật Trợ lý lên bản ${version}?`;
    Object.assign(tieuDe.style, { fontWeight: "700", marginBottom: "4px" });
    const moTa = document.createElement("div");
    moTa.textContent = "Trang sẽ tải lại để nạp bản mới. Nội dung đang nhập trên trang mà chưa lưu có thể mất.";
    const canhBao = document.createElement("div");
    canhBao.dataset.vai = "canh-bao-ban";
    canhBao.textContent = "⚠️ Trợ lý đang xử lý dở (điền / đính kèm) — nên bấm Để sau, chờ xong rồi cập nhật.";
    Object.assign(canhBao.style, { display: "none", marginTop: "6px", color: "#92400e", fontWeight: "600" });
    const hang = document.createElement("div");
    Object.assign(hang.style, { display: "flex", gap: "8px", justifyContent: "flex-end", marginTop: "10px" });
    const kieuNut = { ...BUTTON_STYLE_RESET, borderRadius: "6px", padding: "6px 12px", fontSize: "12px", fontWeight: "700", cursor: "pointer" };
    const deSau = document.createElement("button");
    deSau.type = "button";
    deSau.textContent = "Để sau";
    Object.assign(deSau.style, kieuNut, { border: "1px solid #d1d5db", background: "#fff", color: "#1f2937" });
    deSau.addEventListener("click", (e) => { e.stopPropagation(); hop.remove(); });
    const ngay = document.createElement("button");
    ngay.type = "button";
    ngay.textContent = "Cập nhật ngay";
    Object.assign(ngay.style, kieuNut, { border: "0", background: "#d97706", color: "#fff" });
    ngay.addEventListener("click", (e) => { e.stopPropagation(); capNhatNgay(ngay, hop); });
    hang.append(deSau, ngay);
    hop.append(tieuDe, moTa, canhBao, hang);
    root.appendChild(hop);
    // Hỏi panel có đang xử lý dở không — cờ bận nằm trong iframe popup, trang này không đọc được.
    document.getElementById(IFRAME_ID)?.contentWindow?.postMessage({ type: "autofill-hcc-hoi-ban" }, "*");
  }

  function hienCanhBaoBan(ban) {
    const el = document.querySelector(`#${UPDATE_CONFIRM_ID} [data-vai="canh-bao-ban"]`);
    if (el) el.style.display = ban ? "block" : "none";
  }

  function capNhatNgay(nut, hop) {
    nut.disabled = true;
    nut.textContent = "Đang cập nhật…";
    const loi = (chu) => { hop.remove(); showPageToast(chu, "warn"); veNutCapNhat(); };
    try {
      chrome.runtime.sendMessage({ action: "hccCapNhatNgay", tabId: CURRENT_TAB_ID }, (res) => {
        if (chrome.runtime.lastError) { loi("Không gửi được lệnh cập nhật — thử lại sau."); return; }
        if (res?.ok) return; // extension sắp nạp lại: panel bị gỡ rồi trang tự tải lại
        if (res?.lyDo === "da-moi-nhat") {
          hop.remove();
          showPageToast("Trợ lý đã ở bản mới nhất.", "success");
          veNutCapNhat();
          return;
        }
        loi("Chưa kết nối được agent — thử lại sau.");
      });
    } catch (e) {
      loi("Không gửi được lệnh cập nhật — thử lại sau.");
    }
  }

  function createPanel(tabId) {
    if (document.getElementById(PANEL_ID)) return;
    // Chốt chặn cuối: dựng khung panel trên trang không được phép nạp iframe chỉ
    // tạo ra một cái hộp chết. Thà không dựng gì.
    if (!trangDuocHoTro()) {
      console.warn("[AutoFill] Bỏ dựng panel: %s không khớp web_accessible_resources.matches.", location.href);
      return;
    }
    if (tabId != null && tabId !== "") { CURRENT_TAB_ID = tabId; sessSet(SS_TAB, String(tabId)); } // nhớ tab
    const root = document.createElement("div");
    root.id = PANEL_ID;
    Object.assign(root.style, {
      position: "fixed", top: "12px", right: "12px",
      width: "360px", height: "auto", maxHeight: "calc(100vh - 24px)",
      background: "#fff", border: "1px solid #ccc", borderRadius: "8px",
      boxShadow: "0 6px 24px rgba(0,0,0,.18)", zIndex: "2147483646",
      display: "flex", flexDirection: "column", overflow: "hidden",
      fontFamily: 'system-ui, "Segoe UI", sans-serif',
    });
    // Header (drag handle + thu nhỏ + đóng)
    const header = document.createElement("div");
    Object.assign(header.style, {
      background: "#1565c0", color: "#fff", padding: "6px 10px",
      display: "flex", alignItems: "center", justifyContent: "space-between",
      cursor: "move", userSelect: "none", fontSize: "13px", fontWeight: "600",
      flex: "0 0 auto",
    });
    const title = document.createElement("span");
    // Header 360px vừa khít logo + tên + pill version + Lịch sử + 2 nút: font máy quầy rộng hơn vài px là
    // tên rớt dòng. Cho khối tiêu đề co (minWidth 0), tên giữ một dòng, pill version co trước (có "…").
    Object.assign(title.style, { display: "flex", alignItems: "center", gap: "6px", minWidth: "0", flex: "1 1 auto" });
    const logo = document.createElement("img");
    logo.src = chrome.runtime.getURL("assets/icons/hcc-48.png");
    Object.assign(logo.style, { width: "18px", height: "18px", borderRadius: "3px", background: "#fff", flex: "0 0 auto" });
    const titleText = document.createElement("span");
    titleText.textContent = "Trợ lý nhân dân";
    Object.assign(titleText.style, { whiteSpace: "nowrap", flex: "0 0 auto" });
    // Pill version mờ ngay sau tiêu đề — nhận biết nhanh phiên bản khi hỗ trợ, không chiếm dòng riêng.
    const ver = document.createElement("span");
    ver.textContent = "v" + APP_VERSION_LABEL;
    // Tooltip cho lúc hỗ trợ từ xa: ID extension cho biết Chrome đang nạp đúng
    // bản nào (bản tự host và bản trên store có ID khác nhau).
    try { ver.title = "Phiên bản " + APP_VERSION_LABEL + " · ID " + chrome.runtime.id; } catch (e) { /* ignore */ }
    Object.assign(ver.style, {
      flex: "0 1 auto", minWidth: "0", overflow: "hidden", textOverflow: "ellipsis",
      fontSize: "10px", fontWeight: "600", lineHeight: "1",
      padding: "2px 6px", borderRadius: "999px", whiteSpace: "nowrap",
      background: "rgba(255,255,255,.22)", color: "#fff", letterSpacing: ".2px",
    });
    // Nút "Lịch sử cập nhật" ngay cạnh pill version → postMessage cho iframe (popup) mở popover.
    const histBtn = document.createElement("button");
    histBtn.type = "button";
    histBtn.textContent = "★ Lịch sử";
    histBtn.title = "Lịch sử cập nhật";
    Object.assign(histBtn.style, BUTTON_STYLE_RESET, {
      flex: "0 0 auto", fontSize: "10px", fontWeight: "700", lineHeight: "1",
      padding: "3px 8px", borderRadius: "999px", whiteSpace: "nowrap", cursor: "pointer",
      background: "rgba(255,255,255,.18)", color: "#fff", border: "1px solid rgba(255,255,255,.42)",
    });
    histBtn.addEventListener("click", (e) => {
      e.stopPropagation();  // không kích hoạt kéo panel
      const f = document.getElementById(IFRAME_ID);
      if (f && f.contentWindow) f.contentWindow.postMessage({ type: "autofill-hcc-open-history" }, "*");
    });
    // Nút "Cập nhật" — chỉ hiện khi agent đã tải bản MỚI về máy mà extension chưa nạp (cán bộ đang làm nên
    // cơ chế tự nạp lại lúc máy rảnh chưa chạy). Nhấp nháy để cán bộ để ý. Xem veNutCapNhat.
    const capNhatBtn = document.createElement("button");
    capNhatBtn.type = "button";
    capNhatBtn.id = UPDATE_BTN_ID;
    capNhatBtn.textContent = "⬆ Cập nhật";
    Object.assign(capNhatBtn.style, BUTTON_STYLE_RESET, {
      display: "none", flex: "0 0 auto", fontSize: "10px", fontWeight: "800", lineHeight: "1",
      padding: "3px 8px", borderRadius: "999px", whiteSpace: "nowrap", cursor: "pointer",
      background: "#ffc107", color: "#3b2a00", border: "1px solid #ffe08a",
    });
    capNhatBtn.addEventListener("click", (e) => { e.stopPropagation(); moXacNhanCapNhat(); });
    title.append(logo, titleText, ver, histBtn, capNhatBtn);
    const btns = document.createElement("div");
    Object.assign(btns.style, { display: "flex", alignItems: "center", flex: "0 0 auto" });
    const minBtn = _headerBtn("–");
    minBtn.title = "Thu nhỏ";
    minBtn.addEventListener("click", (e) => { e.stopPropagation(); minimizePanel(); });
    const closeBtn = _headerBtn("×");
    closeBtn.title = "Đóng";
    closeBtn.addEventListener("click", (e) => { e.stopPropagation(); removeUI(); });
    btns.append(minBtn, closeBtn);
    header.append(title, btns);
    root.appendChild(header);
    setTimeout(veNutCapNhat, 0); // chờ panel gắn vào trang xong mới tìm được nút theo id

    // Iframe load popup.html với param đánh dấu embedded + tabId.
    // Chiều cao auto-fit theo nội dung qua postMessage (xem listener bên dưới).
    const iframe = document.createElement("iframe");
    iframe.id = IFRAME_ID;
    iframe.src = chrome.runtime.getURL(`popup.html?embedded=1&tabId=${tabId}`);
    Object.assign(iframe.style, {
      border: "0", width: "100%", height: "420px", background: "#fff", display: "block",
      // Chống "giật": ẩn nội dung iframe đến khi popup render xong (nhận resize msg đầu) rồi HIỆN DẦN.
      opacity: "0", transition: "opacity 140ms ease",
    });
    // Fallback: nếu vì lý do gì không nhận được resize msg, vẫn hiện iframe sau khi load (khỏi trắng mãi).
    const reveal = () => { const f = document.getElementById(IFRAME_ID); if (f) f.style.opacity = "1"; };
    iframe.addEventListener("load", () => setTimeout(reveal, 60));
    setTimeout(reveal, 1500);
    root.appendChild(iframe);

    // Mask kéo-thả phía TRANG GỐC. Phải trông GIỐNG HỆT `.drop-overlay` trong popup.css: hai lớp
    // phủ nằm ở hai document khác nhau (bắt buộc — sự kiện kéo-thả không qua được biên iframe, mỗi
    // bên phải tự vẽ lấy), nhưng cán bộ chỉ nhìn thấy MỘT panel nên phải ra đúng một hình.
    //
    // Kéo file vào từ header → chỉ content.js thấy sự kiện → mask này hiện. Kéo thẳng vào giữa
    // iframe → chỉ popup.js thấy → lớp phủ của popup hiện. Trước đây hai lớp lệch nhau cả KIỂU
    // (viền 1px/2px, bo 5px/8px, nền .88/.92, đậm 600/700, icon 26px/28px, chỉ bên này có blur) lẫn
    // KHUNG (mask cũ `inset: 6px` tính theo CẢ panel nên trùm luôn header, còn lớp phủ trong iframe
    // chỉ trùm phần iframe) — nên tuỳ đường con trỏ đi vào mà hiện ra hai overlay trông khác hẳn
    // nhau. Giờ khung mask khớp đúng khung iframe (top đặt lại theo iframe.offsetTop trong
    // showMask) và kiểu chép đúng popup.css. Sửa kiểu ở đây thì phải sửa kèm bên popup.css.
    //
    // Tông XANH DƯƠNG trùng màu header panel (#1565c0) — không dùng xanh lá vì màu đó đã có nghĩa
    // riêng "đã kết nối máy quét" trong popup.js. Ẩn mặc định, KHÔNG chặn click (pointer-events
    // none) khi ẩn để không cản thao tác bình thường trên panel/iframe.
    const dropMask = document.createElement("div");
    dropMask.id = DROP_MASK_ID;
    const dropMaskIcon = document.createElement("div");
    dropMaskIcon.textContent = "📥";
    Object.assign(dropMaskIcon.style, { fontSize: "28px", lineHeight: "1" });
    const dropMaskText = document.createElement("div");
    dropMaskText.textContent = "Thả file vào đây để đính kèm";
    dropMask.append(dropMaskIcon, dropMaskText);
    Object.assign(dropMask.style, {
      // top là giá trị tạm — showMask() đặt lại theo mép trên iframe trước mỗi lần hiện.
      position: "absolute", left: "6px", right: "6px", bottom: "6px", top: "6px", zIndex: "1",
      display: "none", flexDirection: "column", alignItems: "center", justifyContent: "center",
      gap: "6px",
      background: "rgba(255,255,255,.92)", border: "2px dashed #1565c0", borderRadius: "5px",
      color: "#1565c0", fontSize: "13px", fontWeight: "700", lineHeight: "1.35", textAlign: "center",
      padding: "12px", pointerEvents: "none",
      backdropFilter: "blur(6px)", WebkitBackdropFilter: "blur(6px)",
      opacity: "0", transition: "opacity 140ms ease",
    });
    root.appendChild(dropMask);
    console.log("[AutoFill][DnD] mask kéo-thả đã dựng:", DROP_MASK_ID, dropMask);
    wireExternalFileDrop(root, iframe, dropMask);

    document.documentElement.appendChild(root);
    enableDrag(root, header);
    setPanelOpen(true);
    setPanelMinimized(false); // dựng panel FULL → không còn ở trạng thái thu nhỏ
    clearAutoMinState();
  }

  // ===== Kéo-thả file từ NGOÀI (Finder/Explorer) vào thẳng panel =====
  // CHỈ gắn trên chính panel (root = #autofill-hcc-panel), KHÔNG gắn trên document/trang gốc —
  // gắn ở document sẽ preventDefault() MỌI kéo-file trên cả trang, kể cả lúc cán bộ không hề định
  // thả vào extension (có thể phá luôn ô tải file khác của chính trang cổng dịch vụ công).
  //
  // Panel chứa iframe (popup.html) chiếm gần hết diện tích — nếu con trỏ rơi ĐÚNG vào vùng iframe
  // ngay từ đầu thì `content.js` không thấy được (iframe là document riêng, sự kiện kéo-thả không
  // tự nổi bọt qua biên iframe) — NHƯNG lúc đó bản thân iframe (popup.js) mới là nơi nhận đúng sự
  // kiện, không cần content.js can thiệp. `root` chỉ cần lo phần diện tích THẬT SỰ thuộc trang gốc
  // (header, viền quanh iframe) — đúng những gì con trỏ phải đi qua để vào tới panel từ ngoài.
  //
  // Gọi lại MỖI LẦN tạo panel (createPanel tạo `root` mới mỗi lần) — không dùng cờ dedup trên
  // window nữa vì listener giờ gắn trên phần tử `root` cụ thể (bị gỡ khỏi DOM cùng lúc panel đóng),
  // không phải trên document sống mãi suốt trang.
  function isFileDrag(e) {
    const types = e.dataTransfer?.types;
    return !!types && Array.from(types).includes("Files");
  }
  function wireExternalFileDrop(root, iframe, mask) {
    console.log("[AutoFill][DnD] wireExternalFileDrop: đã gắn listener trên #" + PANEL_ID + ".");
    let dragCount = 0;
    const showMask = () => {
      // Khớp khung với lớp phủ BÊN TRONG iframe (`.drop-overlay`, popup.css): cùng lùi 6px so với
      // mép iframe, nên kéo vào từ header hay kéo thẳng vào iframe đều ra đúng một hình ở đúng một
      // chỗ — không còn cảnh "hiện thêm một overlay mới" khi con trỏ đi qua biên iframe. Đọc lại
      // offsetTop mỗi lần hiện chứ không đo một lần lúc dựng: header cao thấp khác nhau tuỳ tiêu đề
      // có xuống dòng hay không, và panel dựng xong mới biết chiều cao thật.
      mask.style.top = (iframe.offsetTop + 6) + "px";
      mask.style.display = "flex";
      mask.style.pointerEvents = "auto";
      // display:none -> flex rồi đổi opacity NGAY trong cùng 1 nhịp sẽ không transition (trình
      // duyệt gộp 2 thay đổi cùng frame) — chờ 1 frame để "flex" áp dụng xong mới bật opacity.
      requestAnimationFrame(() => { mask.style.opacity = "1"; });
    };
    const hideMask = () => {
      dragCount = 0;
      mask.style.opacity = "0";
      mask.style.pointerEvents = "none";
      setTimeout(() => { if (mask.style.opacity === "0") mask.style.display = "none"; }, 150);
    };
    root.addEventListener("dragenter", (e) => {
      const fileDrag = isFileDrag(e);
      console.log("[AutoFill][DnD] dragenter (trên panel)", { fileDrag, types: e.dataTransfer?.types });
      if (!fileDrag) return;
      dragCount++;
      showMask();
    });
    root.addEventListener("dragover", (e) => {
      if (isFileDrag(e)) e.preventDefault(); // bat buoc de "drop" ban ra dung vi tri
    });
    root.addEventListener("dragleave", (e) => {
      if (!isFileDrag(e)) return;
      dragCount = Math.max(0, dragCount - 1);
      console.log("[AutoFill][DnD] dragleave (trên panel), dragCount còn:", dragCount);
      if (dragCount === 0) hideMask();
    });
    root.addEventListener("drop", (e) => {
      const fileDrag = isFileDrag(e);
      console.log("[AutoFill][DnD] drop (trên panel)", {
        fileDrag, maskDisplay: mask.style.display,
        target: e.target, isMaskTarget: e.target === mask,
        fileCount: e.dataTransfer?.files?.length,
      });
      if (!fileDrag) return;
      e.preventDefault(); // rơi trong root la chac chan thuoc panel - luon nhan, khong can kiem target === mask
      hideMask();
      const files = e.dataTransfer?.files;
      if (!files || !files.length) return;
      console.log("[AutoFill][DnD] gửi", files.length, "file sang iframe, iframe tồn tại:", !!iframe?.contentWindow);
      if (iframe?.contentWindow) {
        iframe.contentWindow.postMessage({ type: "autofill-hcc-drop-files", files: [...files] }, "*");
      }
    });
  }

  // ===== Xem trước giấy tờ TRÊN TRANG GỐC =====
  // Panel chỉ rộng 360px, không xem nổi một tờ A4 — nên khung xem trước phải nằm ngoài panel,
  // trên chính trang gốc, mới đủ chỗ.
  //
  // Nội dung là một iframe trỏ tới trang CỦA EXTENSION (preview.html) chứ không phải blob PDF
  // nhét thẳng vào trang gốc: cách sau phụ thuộc frame-src/object-src trong CSP của từng cổng
  // dịch vụ công, cổng nào siết là hỏng im lặng. Nhúng iframe chrome-extension:// thì đã được
  // chứng minh chạy trên cả 21 cổng — chính panel này là một iframe như vậy.
  const PREVIEW_ID = "autofill-hcc-preview";
  // Ân hạn sau khi rời DÒNG FILE: chuyển động trong khoảng này không tính là "đã đi chỗ khác", vì
  // con trỏ còn đang vượt khe từ panel sang khung (xem choChuotRoiDi).
  const PREVIEW_AN_HAN_MS = 500;
  let previewBox = null;      // khung noi tren trang goc
  let previewFrame = null;    // iframe preview.html ben trong
  let previewSanSang = false; // preview.js da bao ready chua
  let previewChoVe = null;    // du lieu xep hang cho toi khi iframe san sang
  let previewChoRoiDi = false; // đang xem tạm, con trỏ đã rời dòng file — chờ bằng chứng nó đi chỗ khác
  let previewTinTuLuc = 0;      // mốc hết ân hạn
  // Key file ĐANG GHIM ("" = không ghim). Cán bộ nhấn vào dòng file → ghim: khung không tự tắt khi
  // rời chuột nữa, chỉ đóng bằng ✕ / bấm ra ngoài / Esc (xem dongPreview).
  let previewGhimKey = "";
  const previewCache = new Map(); // key -> {name, mime, dataUrl}, khoi gui lai megabyte moi lan hover

  function dungPreview() {
    if (previewBox) return previewBox;
    const box = document.createElement("div");
    box.id = PREVIEW_ID;
    Object.assign(box.style, {
      position: "fixed", display: "none", zIndex: "2147483645", // duoi panel 1 bac, khong che panel
      background: "#fff", border: "1px solid #ccc", borderRadius: "8px", overflow: "hidden",
      boxShadow: "0 8px 32px rgba(0,0,0,.22)",
    });
    const f = document.createElement("iframe");
    f.id = PREVIEW_ID + "-iframe";
    f.src = chrome.runtime.getURL("preview.html");
    Object.assign(f.style, { border: "0", width: "100%", height: "100%", display: "block", background: "#f4f6f9" });
    box.appendChild(f);
    document.documentElement.appendChild(box);
    previewBox = box;
    previewFrame = f;
    return box;
  }

  // Đặt khung xem trước vào KHOẢNG TRỐNG LỚN NHẤT quanh panel.
  //
  // Bản đầu chốt CỠ trước (0.48vw × 0.7vh) rồi mới tìm chỗ — sai gốc: khi không đủ chỗ hai bên,
  // nhánh dự phòng kẹp khung về `vw - w` tức là đặt ĐÈ LÊN PANEL. Màn hẹp (<735px) luôn rơi vào
  // nhánh đó, và panel kéo ra giữa màn cũng vậy. Giờ làm ngược lại: đo 4 khoảng trống quanh panel
  // trước, chọn ô dùng được lớn nhất, rồi mới co khung cho vừa ô đó — không bao giờ đè lên panel.
  const PREVIEW_LE = 10;      // le voi mep man hinh
  const PREVIEW_KHE = 10;     // khe giua khung va panel
  const PREVIEW_W_MAX = 720, PREVIEW_H_MAX = 900;
  const PREVIEW_W_MIN = 260, PREVIEW_H_MIN = 200; // duoi muc nay thi xem cung khong ra gi

  function oTrongQuanhPanel(p, vw, vh) {
    return [
      { ten: "trai", x: PREVIEW_LE, y: PREVIEW_LE, w: p.left - PREVIEW_KHE - PREVIEW_LE, h: vh - 2 * PREVIEW_LE },
      { ten: "phai", x: p.right + PREVIEW_KHE, y: PREVIEW_LE, w: vw - PREVIEW_LE - (p.right + PREVIEW_KHE), h: vh - 2 * PREVIEW_LE },
      { ten: "tren", x: PREVIEW_LE, y: PREVIEW_LE, w: vw - 2 * PREVIEW_LE, h: p.top - PREVIEW_KHE - PREVIEW_LE },
      { ten: "duoi", x: PREVIEW_LE, y: p.bottom + PREVIEW_KHE, w: vw - 2 * PREVIEW_LE, h: vh - PREVIEW_LE - (p.bottom + PREVIEW_KHE) },
    ];
  }

  // Trả {x,y,w,h,deLen}. deLen=true nghĩa là không còn ô nào dùng được (màn quá bé / panel quá to)
  // nên đành phủ cả màn và nâng lên TRÊN panel — thà che panel còn hơn hiện một khung 100px vô dụng.
  function tinhChoPreview(vw, vh, p) {
    const caMan = { x: PREVIEW_LE, y: PREVIEW_LE, w: vw - 2 * PREVIEW_LE, h: vh - 2 * PREVIEW_LE };
    let o = null;
    if (p) {
      // Diện tích DÙNG ĐƯỢC (đã chặn trần theo cỡ tối đa): một ô rộng mênh mông nhưng cao 150px
      // không hơn gì ô 700x800 — chặn trần rồi mới so mới ra đúng thứ tự ưu tiên.
      const dienTich = (c) => Math.min(c.w, PREVIEW_W_MAX) * Math.min(c.h, PREVIEW_H_MAX);
      const hopLe = oTrongQuanhPanel(p, vw, vh).filter((c) => c.w >= PREVIEW_W_MIN && c.h >= PREVIEW_H_MIN);
      if (hopLe.length) o = hopLe.reduce((a, b) => (dienTich(b) > dienTich(a) ? b : a));
    } else {
      o = caMan; // panel dang thu nho/dong -> ca man hinh la cua minh
    }
    const deLen = !o;
    if (!o) o = caMan;
    const w = Math.max(1, Math.min(o.w, PREVIEW_W_MAX));
    const h = Math.max(1, Math.min(o.h, PREVIEW_H_MAX));
    // ÁP SÁT PANEL, không canh giữa ô trống. Canh giữa nhìn cân nhưng đẩy khung ra xa: màn 1920,
    // panel left=1548 → ô trái rộng 1528, khung 720 canh giữa nằm ở x=414, mép phải 1134, tức
    // CÁCH PANEL 414px — rê chuột từ dòng file sang khung không kịp trước khi hết giờ ẩn.
    // Áp sát thì khoảng phải vượt luôn đúng bằng PREVIEW_KHE (10px).
    const kep = (v, min, max) => Math.max(min, Math.min(v, max));
    let x, y;
    if (o.ten === "trai") { x = o.x + o.w - w; y = kep(p ? p.top : o.y, PREVIEW_LE, vh - PREVIEW_LE - h); }
    else if (o.ten === "phai") { x = o.x; y = kep(p ? p.top : o.y, PREVIEW_LE, vh - PREVIEW_LE - h); }
    else if (o.ten === "tren") { y = o.y + o.h - h; x = kep(p ? p.left : o.x, PREVIEW_LE, vw - PREVIEW_LE - w); }
    else if (o.ten === "duoi") { y = o.y; x = kep(p ? p.left : o.x, PREVIEW_LE, vw - PREVIEW_LE - w); }
    else { x = Math.round(o.x + (o.w - w) / 2); y = Math.round(o.y + (o.h - h) / 2); } // ca man / de len
    return { w, h, x: Math.round(x), y: Math.round(y), deLen, phia: o.ten || "caman" };
  }

  function rectPanelHienTai() {
    const panel = document.getElementById(PANEL_ID);
    if (!panel || panel.style.display === "none") return null; // dang thu nho -> coi nhu khong co
    const r = panel.getBoundingClientRect();
    return r.width && r.height ? r : null;
  }

  function datChoPreview(box) {
    const c = tinhChoPreview(window.innerWidth, window.innerHeight, rectPanelHienTai());
    Object.assign(box.style, {
      width: c.w + "px", height: c.h + "px", left: c.x + "px", top: c.y + "px",
      zIndex: c.deLen ? "2147483647" : "2147483645",
    });
  }

  function guiChoPreview(payload) {
    if (!previewSanSang) { previewChoVe = payload; return; } // xep hang, gui khi iframe bao ready
    previewFrame?.contentWindow?.postMessage({ type: "autofill-hcc-preview-render", ...payload }, "*");
  }

  function hienPreview(dl) {
    const box = dungPreview();
    previewChoRoiDi = false;
    datChoPreview(box);
    box.style.display = "block";
    guiChoPreview({ ...dl, ghim: !!previewGhimKey });
  }

  // Đóng HẲN. Khác chuotDaRoiDi: hàm kia là "xem tạm mà con trỏ đã đi chỗ khác" và bị bỏ qua khi
  // đang ghim; hàm này là quyết định của cán bộ (✕, bấm ra ngoài, Esc) nên luôn đóng và bỏ ghim.
  function dongPreview() {
    previewChoRoiDi = false;
    previewGhimKey = "";
    if (!previewBox || previewBox.style.display === "none") return;
    previewBox.style.display = "none";
    baoPanelDaAnPreview();
  }

  // Rời DÒNG file (chưa ghim) thì CHƯA ẩn — con trỏ có thể đang đi sang khung để cuộn xem trang 2, 3.
  // Chỉ ẩn khi có BẰNG CHỨNG con trỏ đã đi chỗ khác: trang gốc hoặc panel nhận lại mousemove.
  //
  // Vì sao không dựa vào mouseenter của khung như bản trước: khung chứa iframe KHÁC TIẾN TRÌNH
  // (preview.html, trong đó lồng trình xem PDF). Đo 2026-09-13 bằng sự kiện chuột của chính trình
  // duyệt: rê từ trang vào khung KHÔNG bắn một mouseenter nào lên khung ở trang cha — chỉ viền 1px là
  // của trang cha, đường rê bình thường nhảy qua. Hẹn giờ ẩn cũ vì thế luôn nổ và khung tắt ngay dưới
  // tay cán bộ. Còn khi con trỏ nằm trên khung thì trang cha và panel đều im lặng — tín hiệu đáng tin.
  function choChuotRoiDi() {
    if (previewGhimKey || !previewBox || previewBox.style.display === "none") return;
    previewChoRoiDi = true;
    previewTinTuLuc = Date.now() + PREVIEW_AN_HAN_MS;
  }

  function chuotDaRoiDi() {
    if (!previewChoRoiDi || previewGhimKey || Date.now() < previewTinTuLuc) return;
    previewChoRoiDi = false;
    if (!previewBox || previewBox.style.display === "none") return;
    previewBox.style.display = "none";
    baoPanelDaAnPreview();
  }

  // Đổi cỡ cửa sổ / zoom / kéo panel trong lúc đang xem: ô trống quanh panel đổi theo, phải tính
  // lại chứ không để khung nằm sai chỗ (hoặc đè lên panel) cho tới lần hover sau.
  window.addEventListener("resize", () => {
    // Thu nhỏ cửa sổ cũng đẩy panel ra ngoài y như kéo quá tay — kẹp lại. Chỉ áp cho panel ĐÃ
    // được kéo (có `left` tường minh); panel chưa kéo vẫn neo theo `right`, trình duyệt tự lo.
    const panel = document.getElementById(PANEL_ID);
    if (panel && panel.style.left && panel.style.right === "auto") {
      const v = kepPanelTrongMan(panel, parseFloat(panel.style.left) || 0, parseFloat(panel.style.top) || 0);
      panel.style.left = v.left + "px";
      panel.style.top = v.top + "px";
    }
    if (previewBox && previewBox.style.display !== "none") datChoPreview(previewBox);
    // Thu nhỏ cửa sổ làm iframe bị kẹp theo innerHeight; phóng to lại thì nội dung popup không đổi nên
    // ResizeObserver bên trong im lặng → panel kẹt ở cỡ nhỏ. Xin popup đo lại để nới theo cửa sổ mới.
    const iframe = document.getElementById(IFRAME_ID);
    iframe?.contentWindow?.postMessage({ type: "autofill-hcc-request-resize" }, "*");
  });

  // Panel tự tô sáng dòng file đang xem, nhưng nó KHÔNG biết lúc nào khung tắt (khung do
  // content.js quản, còn giữ mở khi con trỏ rê lên khung). Phải báo ngược thì panel mới bỏ
  // tô đúng lúc — không thì dòng sáng mãi dù khung đã tắt từ đời nào.
  // ---- Báo hoạt động của TRANG GỐC cho panel ------------------------------
  //
  // Panel nằm trong iframe nên nó mù với mọi thứ xảy ra ngoài khung: cán bộ gõ
  // vào form trên cổng thì `document.hasFocus()` của panel trả false và panel
  // tưởng cán bộ đã bỏ đi. Hai tín hiệu dưới đây vá đúng chỗ mù đó.
  //
  // `document.hasFocus()` gọi ở ĐÂY (document của trang gốc) mới đúng: theo
  // spec nó trả true khi focus nằm ở tài liệu này HOẶC bất kỳ frame con nào —
  // tức là "cửa sổ này có đang được dùng không", đúng thứ cần biết.
  const NHIP_BAO_HOAT_DONG_MS = 2000;
  let lucBaoHoatDongCuoi = 0;
  let lucHoatDongTrangCuoi = Date.now(); // dùng cho câu hỏi "tab này có đang được dùng không"

  function guiToiPanel(msg) {
    const f = document.getElementById(IFRAME_ID);
    f?.contentWindow?.postMessage(msg, "*");
  }

  function baoHoatDongTrang() {
    const gio = Date.now();
    lucHoatDongTrangCuoi = gio;
    if (gio - lucBaoHoatDongCuoi < NHIP_BAO_HOAT_DONG_MS) return; // gom bớt: mousemove bắn liên tục
    lucBaoHoatDongCuoi = gio;
    guiToiPanel({ type: "autofill-hcc-hoat-dong" });
  }

  function baoTrangThaiTrang() {
    guiToiPanel({
      type: "autofill-hcc-trang-thai-trang",
      focus: document.hasFocus(),
      an: document.visibilityState === "hidden",
    });
  }

  if (IS_TOP_FRAME) {
    for (const ev of ["mousemove", "mousedown", "keydown", "wheel", "touchstart", "click", "scroll"]) {
      document.addEventListener(ev, baoHoatDongTrang, { passive: true, capture: true });
    }
    window.addEventListener("focus", baoTrangThaiTrang);
    window.addEventListener("blur", baoTrangThaiTrang);
    document.addEventListener("visibilitychange", baoTrangThaiTrang);
    // Nhịp đều: panel có thể được dựng SAU khi trang đã mất/được focus từ lâu,
    // lúc đó không còn event nào để nó bám vào.
    setInterval(baoTrangThaiTrang, 3000);
  }

  function baoPanelDaAnPreview() {
    const f = document.getElementById(IFRAME_ID);
    f?.contentWindow?.postMessage({ type: "autofill-hcc-preview-hidden" }, "*");
  }

  function goPreview() {
    baoPanelDaAnPreview();
    previewChoRoiDi = false;
    previewBox?.remove();
    previewBox = null;
    previewFrame = null;
    previewSanSang = false;
    previewChoVe = null;
    previewGhimKey = "";
  }

  window.addEventListener("message", (e) => {
    const d = e.data;
    if (!d || typeof d.type !== "string") return;
    // preview.js (iframe con): bấm ✕ hoặc Esc trong khung.
    if (d.type === "autofill-hcc-preview-close" && previewFrame && e.source === previewFrame.contentWindow) {
      dongPreview();
      return;
    }
    // preview.js (iframe con) bao da san sang nhan du lieu.
    if (d.type === "autofill-hcc-preview-ready" && previewFrame && e.source === previewFrame.contentWindow) {
      previewSanSang = true;
      if (previewChoVe) { const tmp = previewChoVe; previewChoVe = null; guiChoPreview(tmp); }
      return;
    }
    // popup.js (panel) yeu cau hien/an. Chi nhan tu dung iframe panel.
    const panelFrame = document.getElementById(IFRAME_ID);
    if (!panelFrame || e.source !== panelFrame.contentWindow) return;
    if (d.type === "autofill-hcc-tra-loi-ban") { hienCanhBaoBan(!!d.ban); return; }
    if (d.type === "autofill-hcc-preview-show") {
      // Co dataUrl thi cache lai; lan sau popup chi gui `key` (PDF 3MB ~ 4MB base64, gui moi
      // lan hover la phi bang thua).
      if (d.dataUrl) previewCache.set(d.key, { name: d.name, mime: d.mime, dataUrl: d.dataUrl });
      const dl = previewCache.get(d.key);
      // Sửa tên file xong thì panel gửi lại `preview-show` với tên MỚI nhưng KHÔNG kèm dataUrl
      // (nội dung có đổi đâu, gửi lại megabyte làm gì). Phải vá tên vào bản cache, không thì
      // khung vẫn treo tên cũ cho tới lúc rê sang file khác rồi rê về.
      if (dl && d.name && d.name !== dl.name) dl.name = d.name;
      // Ghim: nhấn dòng file (ghim=true) thì chuyển ghim sang file đó. Rê chuột qua file KHÁC trong
      // lúc đang ghim thì bỏ qua — ghim là để đọc lâu, khung không được giật theo con trỏ.
      // Cache ở trên vẫn phải chạy trước: lần sau nhấn vào file đó thì khỏi gửi lại megabyte.
      if (d.ghim) previewGhimKey = d.key;
      else if (previewGhimKey && d.key !== previewGhimKey) return;
      if (!dl) { previewFrame && guiChoPreview({ name: d.name, mime: d.mime, dataUrl: "" }); return; }
      hienPreview(dl);
    } else if (d.type === "autofill-hcc-preview-hide") {
      choChuotRoiDi(); // rời dòng file: CHƯA ẩn, chờ bằng chứng con trỏ đi chỗ khác
    } else if (d.type === "autofill-hcc-preview-chuot-o-panel") {
      chuotDaRoiDi();  // con trỏ đang ở chỗ khác trong panel
    } else if (d.type === "autofill-hcc-preview-close") {
      dongPreview(); // panel: bấm ra ngoài dòng file / Esc trong panel
    }
  });

  // Bấm ra ngoài khung xem trước trên TRANG GỐC, hoặc Esc → đóng. Bấm vào panel thì không xử lý ở
  // đây: bấm TRONG iframe panel không tới được document này, còn bấm vào viền/tay kéo panel là
  // đang thao tác với panel chứ không phải "bỏ đi" — popup.js tự quyết phần bên trong.
  if (IS_TOP_FRAME) {
    document.addEventListener("pointerdown", (e) => {
      if (!previewBox || previewBox.style.display === "none" || previewBox.contains(e.target)) return;
      const panel = document.getElementById(PANEL_ID);
      if (panel && panel.contains(e.target)) return;
      dongPreview();
    }, true);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && previewBox && previewBox.style.display !== "none") dongPreview();
    }, true);
    // Bằng chứng "con trỏ đã đi chỗ khác" cho khung đang xem tạm (xem choChuotRoiDi). Trên viền khung
    // hay viền/tay kéo panel thì chưa tính — phần bên trong panel do popup.js tự báo.
    document.addEventListener("mousemove", (e) => {
      if (!previewChoRoiDi || !previewBox || previewBox.contains(e.target)) return;
      const panel = document.getElementById(PANEL_ID);
      if (panel && panel.contains(e.target)) return;
      chuotDaRoiDi();
    }, { capture: true, passive: true });
    // background ghi / xoá "bản mới đang chờ" → vẽ lại nút Cập nhật trên header panel.
    try {
      chrome.storage.onChanged.addListener((thayDoi, vung) => {
        if (vung === "local" && KHOA_BAN_CHO in thayDoi) veNutCapNhat();
      });
    } catch (e) { /* context mất */ }
  }

  // Dựng bubble góc phải trên (nếu chưa có). Tách riêng để nhánh khôi phục sau reload gọi được mà
  // KHÔNG cần panel tồn tại — reload lúc đang thu nhỏ chỉ dựng lại bubble, không bung panel che form.
  function showBubble() {
    if (document.getElementById(BUBBLE_ID)) return;
    const bubble = document.createElement("div");
    bubble.id = BUBBLE_ID;
    bubble.title = "Mở Trợ lý nhân dân";
    Object.assign(bubble.style, {
      position: "fixed", top: "12px", right: "12px",
      width: "48px", height: "48px", borderRadius: "50%",
      background: "#fff", overflow: "hidden",
      display: "flex", alignItems: "center", justifyContent: "center",
      boxShadow: "0 4px 14px rgba(0,0,0,.3)", cursor: "pointer",
      zIndex: "2147483646", userSelect: "none",
    });
    const bubbleImg = document.createElement("img");
    bubbleImg.src = chrome.runtime.getURL("assets/icons/hcc-128.png");
    Object.assign(bubbleImg.style, { width: "100%", height: "100%", objectFit: "cover" });
    bubble.appendChild(bubbleImg);
    bubble.addEventListener("click", restorePanel);
    document.documentElement.appendChild(bubble);
  }

  // Thu nhỏ: ẩn panel (giữ iframe để không mất trạng thái) + hiện bubble + LƯU cờ thu nhỏ (để reload giữ nguyên).
  function minimizePanel({ reason = "manual", procedure = "", preserveAuto = false, requirePanel = false } = {}) {
    const panel = document.getElementById(PANEL_ID);
    if (requirePanel && !panel) return false;
    if (panel) panel.style.display = "none";
    showBubble();
    setPanelMinimized(true);
    if (reason === "after-fill") {
      setAutoMinState({
        reason: "after-fill",
        procedure,
        phase: "filling",
        expiresAt: Date.now() + AUTO_MIN_TTL_MS,
      });
    } else if (!preserveAuto) {
      clearAutoMinState();
    }
    return true;
  }

  function requestIframeContentResize() {
    const iframe = document.getElementById(IFRAME_ID);
    if (!iframe?.contentWindow) return;
    const request = () => iframe.contentWindow?.postMessage({ type: "autofill-hcc-request-resize" }, "*");
    // Nhịp đầu sau khi display:flex để iframe có kích thước; nhịp sau bắt kịp Angular/ảnh/font vừa render.
    window.requestAnimationFrame(request);
    setTimeout(request, 100);
  }

  // Bấm bubble → hiện lại panel (tạo mới nếu chưa có) + xoá cờ thu nhỏ.
  function restorePanel() {
    document.getElementById(BUBBLE_ID)?.remove();
    setPanelMinimized(false);
    clearAutoMinState();
    const panel = document.getElementById(PANEL_ID);
    if (panel) {
      panel.style.display = "flex";
      requestIframeContentResize();
    }
    else chrome.runtime.sendMessage({ action: "getTabId" }, (res) => createPanel(res?.tabId ?? ""));
  }

  // Toast nằm trên TRANG CỔNG (không nằm trong iframe panel) nên cán bộ vẫn thấy khi panel đang thu nhỏ.
  // Dùng Shadow DOM để CSS của từng cổng không làm đổi màu/kích thước thông báo.
  const PAGE_TOAST_ID = "autofill-hcc-page-toast";
  let pageToastTimer = null;
  let pageToastRemoveTimer = null;

  function pageToastIcon(kind) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "2.4");
    path.setAttribute("stroke-linecap", "round");
    path.setAttribute("stroke-linejoin", "round");
    path.setAttribute("d", kind === "warn" ? "M12 7v6m0 4h.01M12 3l10 18H2L12 3z" : "M5 12.5l4.2 4.2L19 7");
    svg.appendChild(path);
    return svg;
  }

  function showPageToast(message, kind = "success") {
    if (!IS_TOP_FRAME) return false;
    const text = String(message || "").replace(/\s+/g, " ").trim().slice(0, 180);
    if (!text) return false;
    const tone = kind === "warn" ? "warn" : "success";
    if (pageToastTimer) clearTimeout(pageToastTimer);
    if (pageToastRemoveTimer) clearTimeout(pageToastRemoveTimer);
    document.getElementById(PAGE_TOAST_ID)?.remove();

    const host = document.createElement("div");
    host.id = PAGE_TOAST_ID;
    Object.assign(host.style, {
      position: "fixed",
      top: "18px",
      left: "50%",
      transform: "translateX(-50%)",
      width: "min(420px, calc(100vw - 32px))",
      zIndex: "2147483647",
      pointerEvents: "none",
    });
    const shadow = host.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = `
      .toast {
        box-sizing: border-box;
        display: flex;
        align-items: center;
        gap: 11px;
        width: 100%;
        padding: 12px 14px;
        border: 1px solid rgba(255,255,255,.28);
        border-radius: 10px;
        color: #fff;
        background: #166534;
        box-shadow: 0 10px 28px rgba(15,23,42,.28);
        font-family: system-ui, "Segoe UI", sans-serif;
        opacity: 0;
        transform: translateY(-10px);
        animation: toast-in 180ms ease-out forwards;
      }
      .toast.warn { background: #92400e; }
      .icon {
        flex: 0 0 30px;
        display: grid;
        place-items: center;
        width: 30px;
        height: 30px;
        border-radius: 999px;
        background: rgba(255,255,255,.16);
      }
      .icon svg { width: 19px; height: 19px; }
      .copy { min-width: 0; }
      .title { margin: 0 0 1px; font-size: 12px; line-height: 1.3; font-weight: 700; opacity: .9; }
      .message { margin: 0; font-size: 14px; line-height: 1.45; font-weight: 600; overflow-wrap: anywhere; }
      .toast.leaving { animation: toast-out 160ms ease-in forwards; }
      @keyframes toast-in { to { opacity: 1; transform: translateY(0); } }
      @keyframes toast-out { to { opacity: 0; transform: translateY(-8px); } }
      @media (prefers-reduced-motion: reduce) {
        .toast, .toast.leaving { animation-duration: 1ms; transform: none; }
      }
    `;
    const toast = document.createElement("div");
    toast.className = `toast ${tone}`;
    toast.setAttribute("role", "status");
    toast.setAttribute("aria-live", "polite");
    toast.setAttribute("aria-atomic", "true");
    const icon = document.createElement("span");
    icon.className = "icon";
    icon.appendChild(pageToastIcon(tone));
    const copy = document.createElement("div");
    copy.className = "copy";
    const title = document.createElement("p");
    title.className = "title";
    title.textContent = tone === "warn" ? "Cần rà soát" : "Hoàn tất";
    const body = document.createElement("p");
    body.className = "message";
    body.textContent = text;
    copy.append(title, body);
    toast.append(icon, copy);
    shadow.append(style, toast);
    document.documentElement.appendChild(host);

    pageToastTimer = setTimeout(() => {
      toast.classList.add("leaving");
      pageToastRemoveTimer = setTimeout(() => host.remove(), 180);
    }, 5000);
    return true;
  }

  H.showPageToast = showPageToast;

  // ===== Chế độ "điền 8 trang": ẩn panel/iframe (nặng, nhấp nháy mỗi postback), chỉ giữ thẻ tiến độ nhẹ =====
  // Extension Handfree tìm đúng 2 id này để bấm Dừng khi nó tiếp quản trang → không được đổi id,
  // và nút Dừng phải nằm ở light DOM (slot) để querySelector từ ngoài thấy được.
  const FILLALL_BANNER_ID = "af-fillall-progress";
  const FILLALL_CANCEL_ID = FILLALL_BANNER_ID + "-cancel";
  // Kết quả lượt chạy cho popup đọc khi panel dựng lại (popup.js FILLALL_RESULT_KEY, cùng đuôi tabId).
  const FILLALL_RESULT_KEY_PREFIX = "autofill_fillall_result_";
  // Engine HkdOnline gửi tên màn wizard (sau dấu "—") khi đang mở hồ sơ; đổi sang câu dễ hiểu.
  const FILLALL_STAGE_LABELS = {
    home: "Đang mở trang đăng ký hộ kinh doanh",
    "select-registration": "Đang chọn loại đăng ký",
    "search-business": "Đang tra cứu hộ kinh doanh",
    "select-change": "Đang chọn nội dung thay đổi",
    confirm: "Đang xác nhận và mở trang kê khai",
    "main-root": "Đang mở trang kê khai",
    main: "Đang mở trang kê khai",
    unknown: "Đang nhận diện màn hình hiện tại",
  };
  // Tách chuỗi tiến độ tự do của engine thành tiêu đề / chi tiết / số trang để dựng thẻ.
  function parseFillAllProgress(text) {
    const firstLine = String(text || "").split("\n").map((line) => line.trim()).find(Boolean)
      || "Đang xử lý hồ sơ...";
    const ratio = firstLine.match(/trang\s+(\d+)\s*\/\s*(\d+)/i);
    const stage = firstLine.match(/—\s*(home|select-registration|search-business|select-change|confirm|main-root|main|unknown)\s*$/i);
    const title = stage || /đang mở hồ sơ/i.test(firstLine)
      ? "Đang tự động mở trang kê khai"
      : "Đang tự động kê khai thông tin và đính kèm";
    const detail = stage
      ? FILLALL_STAGE_LABELS[stage[1].toLowerCase()]
      : firstLine.replace(/^[✓⚠]\s*/, "").replace(/^Đang điền trang\s+\d+\s*\/\s*\d+\s*[—-]?\s*/i, "").trim();
    return {
      title,
      detail: detail || (ratio ? "Đang điền thông tin" : "Đang xử lý hồ sơ..."),
      phase: /đính kèm|tài liệu|khai loại/i.test(firstLine) ? "Văn bản đính kèm" : "Kê khai thông tin",
      step: ratio ? Number(ratio[1]) : 0,
      total: ratio ? Number(ratio[2]) : 0,
    };
  }

  function ensureFillAllCard() {
    let host = document.getElementById(FILLALL_BANNER_ID);
    if (host?.shadowRoot) return host;
    host?.remove(); // banner kiểu cũ (không shadow) còn sót khi extension được nạp lại giữa phiên
    host = document.createElement("div");
    host.id = FILLALL_BANNER_ID;
    Object.assign(host.style, {
      position: "fixed", top: "12px", right: "12px", width: "min(360px, calc(100vw - 24px))",
      zIndex: "2147483646", display: "block",
      pointerEvents: "none", // thẻ không chặn click trang; chỉ nút Dừng nhận click.
    });
    const shadow = host.attachShadow({ mode: "open" });
    shadow.innerHTML = `
      <style>
        :host { color-scheme: light; }
        * { box-sizing: border-box; }
        .card {
          overflow: hidden; border: 1px solid #b9dfd2; border-radius: 14px;
          background: rgba(255,255,255,.98); color: #17324d;
          box-shadow: 0 10px 28px rgba(15, 61, 82, .18);
          font: 400 14px/1.45 system-ui, -apple-system, "Segoe UI", Arial, sans-serif;
          padding: 14px 14px 12px;
        }
        .head { display: flex; align-items: flex-start; gap: 10px; }
        .icon { flex: 0 0 22px; width: 22px; height: 22px; margin-top: 1px; }
        .spinner { color: #0a8f68; animation: af-spin .9s linear infinite; }
        .copy { min-width: 0; flex: 1; }
        .title { margin: 0; color: #096b52; font-size: 14px; line-height: 1.35; font-weight: 750; }
        .detail { margin: 3px 0 0; color: #28465f; font-size: 13px; line-height: 1.45; overflow-wrap: anywhere; }
        .meta { display: flex; justify-content: space-between; gap: 12px; margin-top: 11px; color: #5b7185; font-size: 12px; }
        .step { font-variant-numeric: tabular-nums; font-weight: 650; color: #36566f; }
        .track { height: 5px; margin-top: 7px; overflow: hidden; border-radius: 999px; background: #e4f2ed; }
        .bar {
          width: 100%; height: 100%; border-radius: inherit; background: #10a77b;
          transform: scaleX(1); transform-origin: left center; transition: transform 220ms ease-out;
        }
        .track.indeterminate .bar { width: 35%; transition: none; animation: af-slide 1.3s ease-in-out infinite; }
        .actions { display: flex; justify-content: flex-end; margin-top: 12px; }
        ::slotted(button) {
          min-height: 40px !important; padding: 0 15px !important; margin: 0 !important;
          border: 1px solid #d8a5a5 !important; border-radius: 10px !important;
          background: #fff !important; color: #a12626 !important; cursor: pointer !important;
          font: 700 13px/1 system-ui, -apple-system, "Segoe UI", Arial, sans-serif !important;
          pointer-events: auto !important; box-shadow: none !important; text-transform: none !important;
        }
        ::slotted(button:hover) { background: #fff5f5 !important; border-color: #c97979 !important; }
        ::slotted(button:focus-visible) { outline: 3px solid rgba(10,143,104,.32) !important; outline-offset: 2px !important; }
        @keyframes af-spin { to { transform: rotate(360deg); } }
        @keyframes af-slide { from { transform: translateX(-100%); } to { transform: translateX(290%); } }
        @media (prefers-reduced-motion: reduce) {
          .spinner, .track.indeterminate .bar { animation: none; }
          .bar { transition: none; }
        }
      </style>
      <section class="card" role="status" aria-label="Tiến trình tự động kê khai">
        <div class="head">
          <svg class="icon spinner" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="3" opacity=".22"></circle>
            <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" stroke-width="3" stroke-linecap="round"></path>
          </svg>
          <div class="copy">
            <p class="title" id="title"></p>
            <p class="detail" id="detail" aria-live="polite"></p>
          </div>
        </div>
        <div class="meta"><span id="phase"></span><span class="step" id="step"></span></div>
        <div class="track" id="track"><div class="bar" id="bar"></div></div>
        <div class="actions"><slot name="cancel"></slot></div>
      </section>`;
    (document.body || document.documentElement).appendChild(host);
    return host;
  }

  function showFillAllProgress(text) {
    const host = ensureFillAllCard();
    const shadow = host.shadowRoot;
    const view = parseFillAllProgress(text);
    shadow.getElementById("title").textContent = view.title;
    shadow.getElementById("detail").textContent = view.detail;
    shadow.getElementById("phase").textContent = view.phase;
    const determinate = view.step > 0 && view.total > 0;
    shadow.getElementById("step").textContent = determinate ? `Trang ${view.step}/${view.total}` : "";
    shadow.getElementById("track").classList.toggle("indeterminate", !determinate);
    shadow.getElementById("bar").style.transform = determinate
      ? `scaleX(${Math.max(0.04, Math.min(1, view.step / view.total))})`
      : "";
    if (!document.getElementById(FILLALL_CANCEL_ID)) {
      const btn = document.createElement("button");
      btn.id = FILLALL_CANCEL_ID;
      btn.slot = "cancel";
      btn.type = "button";
      btn.textContent = "Dừng tiến trình";
      btn.setAttribute("aria-label", "Dừng tiến trình tự động kê khai");
      btn.addEventListener("click", (e) => { e.stopPropagation(); cancelFillAll(); });
      host.appendChild(btn);
    }
    return host;
  }

  // Huỷ toàn bộ tiến trình fill 8 trang + đính kèm: xoá state trong chrome.storage → các state machine
  // (stepFillAll/stepAttachAll) tự dừng ở lần resume kế (không còn state → return sớm).
  function cancelFillAll() {
    try {
      chrome.storage.local.remove([FILLALL_STATE_KEY, ATTACHALL_STATE_KEY, ENTERPRISE_FILLALL_STATE_KEY]);
    } catch (e) { /* ignore */ }
    // Bản sao state trong sessionStorage (business-registration.js đọc khi storage trống) — không xoá thì engine đang chờ
    // (vd chờ kết quả soát) đọc lại bản sao rồi điền tiếp.
    try { window.sessionStorage.removeItem("__af_fillall_state_mirror"); } catch (e) { /* ignore */ }
    sessDel(SS_FILLALL);
    sessDel(SS_FILLALL_STEP);
    reopenPanelWithFillAllResult("Đã dừng tiến trình tự động. Bạn có thể thao tác lại trên trang.", "warn");
  }

  // Panel dựng lại nằm đúng góc của thẻ tiến độ (cùng z-index, gắn sau) nên mọi thông báo kết thúc vẽ trên
  // trang đều bị che. Kết quả đi vào dòng trạng thái của panel: ghi theo tab, popup vừa dựng đọc rồi xoá.
  function reopenPanelWithFillAllResult(text, type) {
    document.getElementById(FILLALL_BANNER_ID)?.remove();
    if (document.getElementById(PANEL_ID)) return;
    const tabId = CURRENT_TAB_ID ?? sessGet(SS_TAB) ?? "";
    const open = () => { if (!document.getElementById(PANEL_ID)) createPanel(tabId); };
    if (!text) return void open();
    try {
      chrome.storage.local.set({ [FILLALL_RESULT_KEY_PREFIX + tabId]: { text, type, at: Date.now() } }, open);
    } catch (e) { open(); } // context extension đã mất → vẫn dựng panel
  }

  // Bắt đầu phiên fill-all: đánh dấu (đồng bộ) + gỡ panel/bubble NGAY (không đụng SS_OPEN → nhớ để bật lại).
  function beginFillAllUI() {
    sessSet(SS_FILLALL, "1");
    document.getElementById(PANEL_ID)?.remove();
    document.getElementById(BUBBLE_ID)?.remove();
  }

  // Hiện tiến độ + mirror TOÀN VĂN sang sessionStorage để reload sau dựng banner NGAY (khỏi khe trống).
  function setRunProgressText(text) {
    sessSet(SS_FILLALL_STEP, text);
    showFillAllProgress(text);
  }

  // Tiến độ fill 8 trang: "Đang điền trang X/8 — <tên trang>".
  function setFillAllProgress(step, total, label) {
    setRunProgressText(`Đang điền trang ${step}/${total}${label ? " — " + label : ""}\n(đừng thao tác tới khi xong)`);
  }

  // Kết thúc phiên fill-all: xoá cờ + hiện lại panel nếu trước đó đang mở.
  function endFillAllUI(doneText) {
    sessDel(SS_FILLALL);
    sessDel(SS_FILLALL_STEP);
    // Fill-all CHỈ khởi động được từ panel đang mở → luôn dựng lại (không phụ thuộc sessionStorage, vốn có
    // thể đã bị reset qua các nhịp postback). createPanel sẽ tự set lại SS_OPEN + chrome.storage.
    // Engine báo lỗi bằng tiền tố "⚠", báo xong bằng "✓".
    reopenPanelWithFillAllResult(doneText || "", /^\s*⚠/.test(doneText || "") ? "warn" : "ok");
  }

  H.beginFillAllUI = beginFillAllUI;
  H.endFillAllUI = endFillAllUI;
  H.setFillAllProgress = setFillAllProgress;
  H.setRunProgressText = setRunProgressText;

  // Auto-fit: popup (iframe) gửi chiều cao nội dung → co panel "vừa đủ".
  if (IS_TOP_FRAME) {
    if (window.__AUTOFILL_HCC_RESIZE_HANDLER__) {
      window.removeEventListener("message", window.__AUTOFILL_HCC_RESIZE_HANDLER__);
    }
    const onResizeMsg = (e) => {
      const d = e.data;
      if (!d || d.type !== "autofill-hcc-resize") return;
      const iframe = document.getElementById(IFRAME_ID);
      if (!iframe) return;
      const max = window.innerHeight - 120;
      iframe.style.height = Math.max(PANEL_MIN_H, Math.min(d.height || 0, max)) + "px";
      if (iframe.style.opacity !== "1") iframe.style.opacity = "1"; // nội dung sẵn sàng → hiện dần
    };
    window.__AUTOFILL_HCC_RESIZE_HANDLER__ = onResizeMsg;
    window.addEventListener("message", onResizeMsg);
  }

  // Cổng dvc là SPA: URL có thể đổi không reload, hoặc nội dung thủ tục đổi sau khi URL đã đứng yên.
  // Theo dõi cả URL lẫn tín hiệu DOM; debounce + chữ ký giúp không quét lại theo mọi mutation nhỏ.
  // Content script ở isolated world nên không patch history.pushState của trang (main world): vẫn poll href
  // làm lưới an toàn, rồi retry vài nhịp để chờ Angular/Vue render xong tên thủ tục.
  if (IS_TOP_FRAME && !window.__AUTOFILL_HCC_URLWATCH__) {
    window.__AUTOFILL_HCC_URLWATCH__ = true;
    let lastHref = location.href;
    let lastSignalSignature = "";
    let domDetectTimer = null;
    let navigationRetryTimers = [];

    const postPanelPageChanged = (reason) => {
      const iframe = document.getElementById(IFRAME_ID);
      if (!iframe?.contentWindow) return;
      try {
        iframe.contentWindow.postMessage(
          { type: "autofill-hcc-page-changed", url: location.href, reason },
          "*"
        );
      } catch (_) { /* ignore */ }
    };

    const scheduleNavigationDetection = () => {
      navigationRetryTimers.forEach(clearTimeout);
      navigationRetryTimers = [0, 350, 1000, 2500].map((delay) =>
        setTimeout(() => postPanelPageChanged("url"), delay)
      );
    };

    const procedureSignalSignature = () => {
      try {
        const signals = collectProcedureSignals();
        return JSON.stringify([
          signals.url,
          signals.title,
          signals.headings,
          signals.businessProcedureHint,
          signals.enterpriseProcedureHint,
          signals.enterpriseEntityLabel,
          signals.bodyText,
        ]);
      } catch (_) {
        return "";
      }
    };

    const PROCEDURE_HEADING_SELECTOR = ".text-2xl.font-bold, h1, h2, title";
    const containsProcedureHeading = (node) => node?.nodeType === Node.ELEMENT_NODE
      && (node.matches(PROCEDURE_HEADING_SELECTOR) || node.querySelector(PROCEDURE_HEADING_SELECTOR));
    const isProcedureMutation = (mutations) => mutations.some((mutation) => {
      if (mutation.type === "characterData") {
        return !!mutation.target.parentElement?.closest(PROCEDURE_HEADING_SELECTOR);
      }
      if (mutation.type === "attributes") {
        // HKD đổi active wizard bằng class; các cổng khác chỉ quan tâm container có heading thủ tục.
        return location.hostname.includes("hokinhdoanh.dkkd.gov.vn")
          || !!mutation.target.closest?.(PROCEDURE_HEADING_SELECTOR)
          || containsProcedureHeading(mutation.target);
      }
      if (mutation.target.closest?.(PROCEDURE_HEADING_SELECTOR)) return true;
      return [...mutation.addedNodes, ...mutation.removedNodes].some((node) => {
        if (containsProcedureHeading(node)) return true;
        // Cổng không có heading (vd Lai Châu) thường thay cả một khối nội dung khi đổi thủ tục.
        return String(node.textContent || "").replace(/\s+/g, " ").trim().length >= 20;
      });
    });

    const notifyPanelUrlChanged = () => {
      if (location.href === lastHref) return;
      lastHref = location.href;
      lastSignalSignature = "";
      scheduleNavigationDetection();
    };

    window.addEventListener("popstate", notifyPanelUrlChanged);
    window.addEventListener("hashchange", notifyPanelUrlChanged);
    setInterval(notifyPanelUrlChanged, 1000);

    lastSignalSignature = procedureSignalSignature();
    const procedureObserver = new MutationObserver((mutations) => {
      if (!isProcedureMutation(mutations)) return;
      if (domDetectTimer) clearTimeout(domDetectTimer);
      domDetectTimer = setTimeout(() => {
        domDetectTimer = null;
        const signature = procedureSignalSignature();
        if (!signature || signature === lastSignalSignature) return;
        lastSignalSignature = signature;
        postPanelPageChanged("dom");
      }, 400);
    });
    procedureObserver.observe(document.documentElement, {
      childList: true,
      subtree: true,
      characterData: true,
      attributes: true,
      attributeFilter: ["class", "hidden", "aria-current", "aria-selected"],
    });
  }

  // Kẹp panel nằm TRỌN trong màn hình. Bản cũ chỉ kẹp `Math.max(0, ...)` — chặn được mép trái và
  // mép trên, bỏ ngỏ mép phải/dưới: kéo quá tay là panel ra hẳn ngoài màn và KHÔNG CÓ CÁCH NÀO
  // kéo lại (thanh tiêu đề để nắm cũng ra ngoài luôn), chỉ còn nước đóng mở lại hoặc F5.
  function kepPanelTrongMan(root, left, top) {
    const r = root.getBoundingClientRect();
    // Panel cao hơn cả màn (danh sách file dài) thì maxTop = 0 — cho dính mép trên, không âm.
    const maxLeft = Math.max(0, window.innerWidth - r.width);
    const maxTop = Math.max(0, window.innerHeight - r.height);
    return {
      left: Math.min(Math.max(0, left), maxLeft),
      top: Math.min(Math.max(0, top), maxTop),
    };
  }

  function enableDrag(root, handle) {
    let dragging = false, startX = 0, startY = 0, startTop = 0, startLeft = 0;
    handle.addEventListener("mousedown", (e) => {
      if (e.target.tagName === "BUTTON") return;
      dragging = true;
      startX = e.clientX; startY = e.clientY;
      const rect = root.getBoundingClientRect();
      startTop = rect.top; startLeft = rect.left;
      root.style.right = "auto"; // chuyển sang dùng left
      root.style.left = startLeft + "px";
      e.preventDefault();
    });
    document.addEventListener("mousemove", (e) => {
      if (!dragging) return;
      const v = kepPanelTrongMan(root, startLeft + e.clientX - startX, startTop + e.clientY - startY);
      root.style.left = v.left + "px";
      root.style.top = v.top + "px";
    });
    document.addEventListener("mouseup", () => { dragging = false; });
  }

  // [Bắc Ninh] Cổng DVC vẫn liệt kê option "Tỉnh Bắc Ninh" nên ô CHỌN tỉnh (select/combobox) và
  // chọn cơ quan thực hiện giữ nguyên tên đó; riêng ô NHẬP CHỮ trong tờ khai (địa chỉ...) ghi
  // "Thành phố Bắc Ninh". Chỉ đổi khi tên tỉnh đứng ở vị trí cấp tỉnh của địa chỉ (đầu chuỗi hoặc
  // sau dấu phẩy) → tên riêng như "Công an tỉnh Bắc Ninh" không bị đụng. Địa chỉ cũ đã có "Thành phố
  // Bắc Ninh" (thành phố thuộc tỉnh trước sáp nhập) thì để nguyên, tránh ra "..., Thành phố Bắc
  // Ninh, Thành phố Bắc Ninh".
  const TEXT_FIELD_COMP = /-(input|textarea)$/;
  const TINH_BAC_NINH_TRONG_DIA_CHI = /(^|[,;]\s*)([Tt])ỉnh(\s+)Bắc(\s+)Ninh(?![\p{L}\p{N}])/gu;
  function tenTinhBacNinhTrongOChu(fields) {
    return fields.map((f) => {
      if (typeof f?.value !== "string" || !TEXT_FIELD_COMP.test(String(f.comp || ""))) return f;
      const value = f.value.normalize("NFC");
      if (/thành phố\s+bắc ninh|tp\.?\s*bắc ninh/iu.test(value)) return f;
      const next = value.replace(TINH_BAC_NINH_TRONG_DIA_CHI, (m, lead, t, s1, s2) =>
        `${lead}${t === "T" ? "Thành phố" : "thành phố"}${s1}Bắc${s2}Ninh`);
      return next === value ? f : { ...f, value: next };
    });
  }

  function handleAutofillMessage(msg, sender, sendResponse) {
    // manifest inject content script vào all_frames. Các action state machine HkdOnline chỉ được
    // frame chính trả lời; nếu iframe con phản hồi `unknown` trước, popup sẽ dừng dù trang gốc đúng.
    if (window.top !== window && [
      "startFillAllBusiness",
      "startChangeBusiness",
      "startAttachAllBusiness",
      "navigateBusinessPage",
      "detectBusinessPage",
      "detectBusinessChangeStage",
    ].includes(msg?.action)) return;
    if (msg?.action === "togglePanel") { togglePanel(); sendResponse({ ok: true }); return; }
    // Nút "Đăng xuất khỏi dịch vụ công" (background logoutDvcPortals): localStorage / sessionStorage gắn với trang, xoá
    // từ ngoài không tới (SPA Liên thông giữ token ở đây). Giữ trạng thái mở / thu nhỏ panel để tải lại panel vẫn còn.
    if (msg?.action === "hccClearPortalWebStorage") {
      if (!IS_TOP_FRAME) return;
      const keep = {};
      for (const k of [SS_OPEN, SS_MIN, SS_TAB]) { const v = sessGet(k); if (v != null) keep[k] = v; }
      try {
        localStorage.clear();
        sessionStorage.clear();
        for (const [k, v] of Object.entries(keep)) sessSet(k, v);
        sendResponse({ ok: true });
      } catch (error) {
        sendResponse({ ok: false, error: error?.message || String(error) });
      }
      return;
    }
    // Trả lời cho background trước khi extension tự nạp lại (xem popup.js khối
    // extUpdate*). Nạp lại giữa lúc panel đang mở KHÔNG làm panel biến mất —
    // đo 2026-09-11: iframe vẫn hiển thị y nguyên, nhưng mọi chrome.* bên trong
    // ném "Extension context invalidated" và content script này thành mồ côi.
    // Cán bộ bấm nút mà không có gì xảy ra, không một dấu hiệu nào. Vì vậy còn
    // panel mở là KHÔNG được nạp lại.
    // Tab này có đang được dùng không — dùng để quyết định lúc nào được nạp lại
    // extension. Chỉ frame chính trả lời: iframe con không có panel, mà cũng
    // không đại diện cho "cửa sổ có đang được dùng".
    if (msg?.action === "hccTabDangLamViec") {
      if (!IS_TOP_FRAME) return;
      const gio = Date.now();
      sendResponse({
        coPanel: !!document.getElementById(PANEL_ID) || !!document.getElementById(BUBBLE_ID),
        focus: document.hasFocus(),
        an: document.visibilityState === "hidden",
        imLangMs: gio - (lucHoatDongTrangCuoi || 0),
      });
      return;
    }
    // Gỡ panel NGAY TRƯỚC khi extension nạp lại.
    //
    // Đo 2026-09-11: nạp lại KHÔNG làm panel biến mất — nó ở nguyên đó nhưng mọi
    // chrome.* bên trong ném "Extension context invalidated". Cán bộ bấm nút mà
    // không có gì xảy ra, không một dấu hiệu nào. Gỡ đi thì hỏng trở nên NHÌN
    // THẤY ĐƯỢC, mà lại tự lành: cờ "panel đang mở" trong chrome.storage được
    // GIỮ NGUYÊN, nên lần điều hướng kế tiếp content script mới được tiêm vào và
    // tự mở lại panel (xem nhánh đọc panelOpenKey lúc khởi tạo).
    if (msg?.action === "hccGoPanelTruocKhiNapLai") {
      if (!IS_TOP_FRAME) { sendResponse({ ok: true }); return; }
      try {
        document.getElementById(PANEL_ID)?.remove();
        document.getElementById(BUBBLE_ID)?.remove();
      } catch (e) { /* ignore */ }
      sendResponse({ ok: true });
      return;
    }
    if (msg?.action === "showPageToast") {
      if (!IS_TOP_FRAME) return;
      sendResponse({ ok: true, shown: showPageToast(msg.message, msg.kind) });
      return;
    }
    if (msg?.action === "minimizePanelForFill") {
      if (!IS_TOP_FRAME) return;
      const minimized = minimizePanel({
        reason: "after-fill",
        procedure: msg.procedure || "",
        requirePanel: true,
      });
      sendResponse({ ok: true, minimized });
      return;
    }
    if (msg?.action === "markPanelFillComplete") {
      if (!IS_TOP_FRAME) return;
      // Theo yêu cầu: fill xong GIỮ NGUYÊN icon (bubble), KHÔNG tự bung panel lại ở bước đính kèm
      // (trước đây tự mở nhưng iframe chưa fit chiều cao kịp → panel bị cắt ~1/5). Xoá cờ after-fill để
      // observer đính kèm ngừng theo dõi; panel vẫn ở bubble (qua SS_MIN). Cán bộ bấm icon để mở lại —
      // đường restorePanel fit đúng chiều cao. Phản hồi "đã điền" đã có page-toast nên không cần bung panel.
      clearAutoMinState();
      sendResponse({ ok: true, armed: false });
      return;
    }
    if (msg?.action === "restorePanelAfterFillFailure") {
      if (!IS_TOP_FRAME) return;
      const state = readAutoMinState();
      if (state) restorePanel();
      sendResponse({ ok: true, restored: !!state });
      return;
    }
    if (msg?.action === "clearPanelAutoRestore") {
      if (!IS_TOP_FRAME) return;
      clearAutoMinState();
      sendResponse({ ok: true });
      return;
    }
    if (msg?.action === "startFillAllBusiness") {
      const pages = (msg && msg.pages) || {};
      const st = {
        // Đi đúng thứ tự biểu mẫu từ đầu; đến trang người nộp mới sao chép contact tài khoản tại chỗ.
        order: withFinalTaxPass([...BUSINESS_PAGE_ORDER], pages),
        pages,
        step: 0,
        retries: 0,
        phase: "fill",
        filledStep: -1,
        // Default theo tài khoản/phường (vd Xuân Hương) do popup truyền xuống; giữ trong state để sống qua postback.
        businessDefaults: (msg && msg.businessDefaults) || null,
        // Gộp đính kèm: điền xong 8 trang → tự chạy state machine đính kèm (nếu popup gửi kèm).
        attachPayload: (msg && msg.attachPayload) || null,
        // Điền đợt 2 ({requestId, at}): đính kèm TRƯỚC trong lúc BE soát, đính xong lấy các trang đã soát rồi mới điền.
        secondPass: (msg && msg.secondPass && msg.secondPass.requestId) ? msg.secondPass : null,
        attachFirst: !!(msg && msg.secondPass && msg.secondPass.requestId && msg.attachPayload),
        // Còn đứng ở wizard (Chọn loại đăng ký / Xác nhận) thì tự bấm Thành lập mới → Tiếp theo → Bắt đầu
        // trước khi điền; đã ở trong hồ sơ thì bước này tự đánh dấu xong ngay lượt đầu.
        createBootstrap: true,
        bootstrapDone: false,
      };
      sessSet(SS_FILLALL, "1"); // đánh dấu SỚM (đồng bộ) để reload đầu không kịp mount lại panel
      H.setFillAllState(st).then(() => {
        sendResponse({ ok: true, started: true });
        // Ẩn panel/iframe SAU khi đã trả response (tránh phá iframe khi popup còn chờ). Reload đầu tiên
        // của postback sẽ tự xoá DOM; cờ SS_FILLALL giữ cho các reload sau không dựng lại.
        setTimeout(() => { beginFillAllUI(); H.stepFillAll(); }, 60);
      });
      return true;
    }
    if (msg?.action === "startChangeBusiness") {
      const flow = (msg && msg.businessFlow) || {};
      const pages = (msg && msg.pages) || {};
      const detected = typeof H.detectBusinessChangeStage === "function"
        ? H.detectBusinessChangeStage() : { stage: "unknown" };
      if (detected.stage === "unknown") {
        sendResponse({ error: "Trang hiện tại không thuộc luồng nghiệp vụ hộ kinh doanh đã chọn. Hãy mở đúng hồ sơ rồi chạy lại." });
        return true;
      }
      const order = withFinalTaxPass(Array.isArray(flow.pageOrder) && flow.pageOrder.length
        ? [...flow.pageOrder] : ["nguoi-nop-ho-so"], pages);
      const st = {
        workflow: flow.workflow || "change",
        businessFlow: flow,
        // Lưu riêng khóa tìm kiếm vì đây là dữ liệu bootstrap bắt buộc phải sống qua nhiều full postback.
        businessSearch: (msg && msg.businessSearch) || flow.search || null,
        order,
        pages,
        step: 0,
        retries: 0,
        phase: "fill",
        filledStep: -1,
        bootstrapDone: false,
        businessDefaults: (msg && msg.businessDefaults) || null,
        attachPayload: (msg && msg.attachPayload) || null,
      };
      sessSet(SS_FILLALL, "1");
      H.setFillAllState(st).then(() => {
        sendResponse({ ok: true, started: true, stage: detected.stage, order });
        setTimeout(() => { beginFillAllUI(); H.stepFillAll(); }, 60);
      });
      return true;
    }
    if (msg?.action === "startAttachAllBusiness") {
      // Đính kèm hộ kinh doanh (cổng HkdOnline): khai báo loại → tải file → gán loại → Lưu, qua nhiều postback.
      const files = Array.isArray(msg.files) ? msg.files : [];
      const attachments = Array.isArray(msg.attachments) ? msg.attachments : [];
      if (!files.length || !attachments.length) {
        sendResponse({ error: "Thiếu file hoặc kế hoạch đính kèm." });
        return true;
      }
      if (typeof H.startAttachAllBusiness !== "function") {
        sendResponse({ error: "Chưa nạp được module đính kèm hộ kinh doanh." });
        return true;
      }
      sessSet(SS_FILLALL, "1");
      H.startAttachAllBusiness(files, attachments, (msg && msg.businessDefaults) || null).then((r) => {
        sendResponse(r || { ok: true, started: true });
        setTimeout(() => { beginFillAllUI(); H.stepAttachAll(); }, 60);
      });
      return true;
    }
    if (msg?.action === "navigateBusinessPage") {
      H.navigateBusinessRegistrationPage(msg.page, msg.label).then(sendResponse);
      return true;
    }
    if (msg?.action === "detectBusinessPage") {
      // Chỉ frame có breadcrumb mới trả lời (tránh frame con trả null đè lên).
      if (!document.querySelector('[id*="SiteMapPath"]')) return;
      sendResponse(H.detectBusinessPageKey());
      return;
    }
    if (msg?.action === "detectBusinessChangeStage") {
      const result = typeof H.detectBusinessChangeStage === "function"
        ? H.detectBusinessChangeStage() : { stage: "unknown", pageKey: null };
      sendResponse({ ok: true, ...result });
      return;
    }
    if (msg?.action === "collectFormContext") {
      if (!hasFillableForm()) return;
      const formContext = collectFormContext();
      collectMojAccountContext()
        .then((account) => sendResponse({ ok: true, formContext: { ...formContext, ...account } }))
        .catch(() => sendResponse({ ok: true, formContext }));
      return true;
    }
    if (msg?.action === "listWalletDocuments") {
      // Hộp thoại ví mở từ dòng đính kèm → chỉ đọc được ở bước Thành phần hồ sơ. Trang chính trả lời luôn để panel báo
      // "tới bước Thành phần hồ sơ" thay vì chờ hết lượt thử lại của sendToContent.
      if (!hasAttachmentTarget()) {
        if (IS_TOP_FRAME) sendResponse({ ok: false, error: "attachment-row-not-found" });
        return;
      }
      listWalletDocuments(msg.limit)
        .then((res) => sendResponse(res))
        .catch((e) => sendResponse({ ok: false, error: e?.message || String(e) }));
      return true;
    }
    if (msg?.action === "collectAttachmentContext") {
      if (!hasAttachmentTarget()) {
        // Cổng DVC quốc gia bản mới chỉ có một frame: im lặng thì popup chỉ báo "Không kết nối được
        // trang", không biết vì sao. Trả lý do kèm số đếm để biết bảng có/không, nút có/không.
        if (IS_TOP_FRAME && isDvcqgSubmitPage()) sendResponse({ error: dvcqgAttachProbeMessage() });
        return;
      }
      sendResponse({ ok: true, attachmentContext: collectAttachmentContext() });
      return;
    }
    if (msg?.action === "attachFilesByPlan") {
      if (!hasAttachmentTarget()) return;
      const attachments = Array.isArray(msg.attachments) ? msg.attachments : [];
      if (!attachments.length) {
        sendResponse({ error: "Không có kế hoạch đính kèm từ backend." });
        return;
      }
      (async () => {
        let files = Array.isArray(msg.files) ? msg.files : [];
        // File lớn (hợp đồng vài chục MB) vượt giới hạn 64MiB của sendMessage → popup ghi vào
        // chrome.storage.local, chỉ gửi key; đọc lại ở đây rồi XOÁ key để không phình storage.
        if (msg.filesStorageKey) {
          try {
            const got = await chrome.storage.local.get(msg.filesStorageKey);
            const stored = got?.[msg.filesStorageKey];
            if (Array.isArray(stored?.files)) files = stored.files;
          } catch (e) {
            console.warn("[AutoFill] đọc file đính kèm từ storage lỗi:", e);
          } finally {
            try { chrome.storage.local.remove(msg.filesStorageKey); } catch (e) { /* ignore */ }
          }
        }
        if (!files.length) {
          sendResponse({ error: "Không có file nào để đính kèm." });
          return;
        }
        const res = await attachFilesByPlan(files, attachments, msg.procedure || "", { mode: msg.mode || "merge" });
        sendResponse(res);
      })();
      return true;
    }
    if (msg?.action === "getDossierUrl") {
      // Chỉ frame TRÊN CÙNG trả URL hồ sơ; trả URL SẠCH (giữ maThuTuc/tinhThanhId) để mở hồ sơ MỚI.
      if (window.top !== window) return;
      try {
        const u = new URL(location.href);
        const keep = new URLSearchParams();
        for (const k of ["maThuTuc", "tinhThanhId"]) {
          const v = u.searchParams.get(k);
          if (v) keep.set(k, v);
        }
        sendResponse({ ok: true, url: u.origin + u.pathname + (keep.toString() ? "?" + keep.toString() : "") });
      } catch (e) {
        console.warn("[AutoFill] Lấy URL hồ sơ lỗi:", e);
        sendResponse({ error: "Không đọc được địa chỉ hồ sơ trên trang." });
      }
      return;
    }
    if (msg?.action === "detectProcedure") {
      // Chỉ frame TRÊN CÙNG trả lời (URL + heading nằm ở trang gốc, không phải iframe con).
      if (window.top !== window) return;
      sendResponse({ ok: true, signals: collectProcedureSignals() });
      return;
    }
    // Panel hỏi định kỳ loại form của trang (nút "Điền biểu mẫu và đính kèm hồ sơ" chỉ hiện ở trang
    // nộp hồ sơ mới — SurveyJS, form và thành phần hồ sơ cùng một trang). Chỉ đọc DOM, rẻ.
    if (msg?.action === "getFormKind") {
      if (window.top !== window) return;
      sendResponse({ ok: true, formKind: detectFormKind() || "" });
      return;
    }
    if (msg?.action === "getPortalFlowState") {
      // Chỉ cổng DVC quốc gia có khối chọn cơ quan + modal "Thông tin chung"
      // (content/agency-select.js trả lời). Cổng khác trả unsupported để popup đi thẳng, không
      // phải chờ hết vòng retry inject của sendToContent.
      if (window.top !== window || window.__HCC_AGENCY_FLOW__) return;
      sendResponse({ ok: true, unsupported: true });
      return;
    }
    if (msg?.action === "getPortalPrincipal") {
      // Danh tính tài khoản VNeID đang đăng nhập trên CỔNG → popup gắn consent theo (người + thủ tục).
      if (window.top !== window) return;
      sendResponse({ ok: true, principal: extractPortalPrincipal() });
      return;
    }
    if (msg?.action === "attachFilesViaWallet") {
      if (!hasAttachmentTarget()) return;
      const files = Array.isArray(msg.files) ? msg.files : [];
      if (!files.length) {
        sendResponse({ error: "Không có file nào để đính kèm." });
        return;
      }
      attachFilesToRequiredCopyCertification(files).then(sendResponse);
      return true;
    }
    if (msg?.action === "openBacNinhTab") {
      if (typeof H.isBacNinhForm === "function" && !H.isBacNinhForm()) return;
      if (typeof H.activateBacNinhTab !== "function") {
        sendResponse({ error: "Engine biểu mẫu Bắc Ninh chưa sẵn sàng." });
        return true;
      }
      Promise.resolve(H.activateBacNinhTab(msg.tabName)).then(sendResponse)
        .catch(() => sendResponse({ error: "Không mở được phần biểu mẫu yêu cầu." }));
      return true;
    }
    if (msg.action === "fillBacNinhAuthorizedPerson") {
      const fields = tenTinhBacNinhTrongOChu(Array.isArray(msg.fields) ? msg.fields : []);
      if (typeof H.isBacNinhForm === "function" && !H.isBacNinhForm()) return;
      if (!fields.length || typeof H.fillAuthorizedPersonBacNinh !== "function") {
        sendResponse({ error: "Không có dữ liệu người được ủy quyền hoặc engine Bắc Ninh chưa sẵn sàng." });
        return;
      }
      Promise.resolve().then(() => H.fillAuthorizedPersonBacNinh(fields, msg.subjectOption)).then(sendResponse)
        .catch(() => sendResponse({ error: "Không điền được thông tin người ủy quyền." }));
      return true;
    }
    // Điền đợt 2: popup hoãn ảnh chụp form của lượt điền tới sau bước này, nên frame chứa form luôn bắt đầu
    // theo dõi ở đây kể cả khi không có ô nào cần ghi lại.
    if (msg.action === "patchFields") {
      H.formSnapshot?.arm?.(msg.formSnapshot);
      const formKind = detectFormKind();
      if (!formKind) return;
      const patch = Array.isArray(msg.fields) ? msg.fields : [];
      const base = Array.isArray(msg.baseFields) ? msg.baseFields : [];
      const known = new Set(base.map((f) => f?.name));
      // Form SurveyJS, form cũ (x-*), form Bắc Ninh (Liferay), form Angular và form Form.io (data[...]) mỗi bên một bộ
      // ghi lại ô; nền tảng khác
      // chưa có thì bỏ qua bản vá. Cổng Form.io bọc trong khung Angular (Bộ Y tế…) bị nhận là "angular" — ô data[...] / dom-*
      // vẫn đi bộ ghi Form.io, như lượt điền đầu (forceStandard của fillFields).
      const standardPatch = patch.some((f) =>
        String(f?.comp || "").startsWith("dom-") || String(f?.name || "").startsWith("data["));
      const patcher = formKind === "surveyjs" ? H.patchFormSurveyJs
        : formKind === "bacninh" ? H.patchFormBacNinh
        : formKind === "legacy" ? H.patchFormLegacy
          : formKind === "standard" || (formKind === "angular" && standardPatch) ? H.patchFormStandard
            : formKind === "angular" ? H.patchFormAngular : null;
      const canPatch = patch.length && typeof patcher === "function";
      Promise.resolve().then(() => (canPatch ? patcher(patch) : { filled: 0, skipped: [] }))
        .catch((e) => {
          console.warn("[AutoFill] điền đợt 2 lỗi:", e);
          return { filled: 0, skipped: [] };
        })
        .then((res) => {
          console.info("[AutoFill] Điền đợt 2:", { formKind, patcher: !!patcher, fields: patch.length, ...res });
          H.formSnapshot?.track?.(msg.formSnapshot, [...base, ...patch.filter((f) => !known.has(f?.name))], formKind);
          sendResponse(res);
        });
      return true;
    }
    // Hàng nút "← Quay lại" | "Bước tiếp theo" trên panel: panel hỏi định kỳ (findPortalNav) để biết nút nào bấm được,
    // bấm thì clickPortalBack / clickPortalNext bấm nút tương ứng của wizard cổng. Frame không có nút nào thì IM để
    // frame đúng trả lời.
    if (msg?.action === "findPortalNav" || msg?.action === "clickPortalBack" || msg?.action === "clickPortalNext") {
      const back = findPortalBackButton();
      const next = findPortalNextButton();
      if (!back && !next) return;
      const state = (button) => ({
        found: !!button,
        disabled: !button || !!button.disabled || button.getAttribute("aria-disabled") === "true",
      });
      const nav = { ok: true, back: state(back), next: state(next), clicked: false };
      if (msg.action === "findPortalNav") {
        sendResponse(nav);
        return;
      }
      const goBack = msg.action === "clickPortalBack";
      const button = goBack ? back : next;
      if (!button || (goBack ? nav.back : nav.next).disabled) {
        sendResponse(nav);
        return;
      }
      // Cổng vẽ bước mới ngay trong lúc xử lý cú bấm → bấm thêm lần nữa sẽ trúng nút của bước đó, đi / lùi 2 bước.
      if (Date.now() - portalNavClickedAt < PORTAL_NAV_COOLDOWN_MS) {
        sendResponse({ ...nav, clicked: true });
        return;
      }
      portalNavClickedAt = Date.now();
      if (goBack) clickPortalBackWithoutReload(button);
      else {
        button.scrollIntoView?.({ block: "center", inline: "center" });
        button.click(); // một click logic như lượt tự qua bước Chủ hồ sơ; cổng tự validate, thiếu ô thì báo trên trang
      }
      sendResponse({ ...nav, clicked: true });
      return;
    }
    if (msg.action !== "fillFields") return;
    H.formSnapshot?.arm?.(msg.formSnapshot);
    // Content script chạy trên mọi frame; chỉ frame thật sự chứa form mới xử lý.
    // Phát hiện loại form: Angular mới ([formcontrolname]), web-component cũ (x-*),
    // hoặc form HTML thường (input/select[name]) của các thủ tục đất đai.
    const formKind = detectFormKind();
    if (!formKind) return; // frame không chứa form thật
    let fields = tenTinhBacNinhTrongOChu(Array.isArray(msg.fields) ? msg.fields : []);
    // Lượt điền MỘT trang HKD cũng phải áp default theo địa bàn (vd "Lý do giải thể" / "Địa chỉ nhận
    // kết quả" của tài khoản Hải Châu), giống hệt lượt tự chạy cả luồng.
    if (msg.businessPage && typeof H.applyBusinessLocalDefaults === "function") {
      try { fields = H.applyBusinessLocalDefaults(fields, msg.businessDefaults, msg.businessPage); }
      catch (e) { console.warn("[AutoFill] default theo địa bàn:", e); }
    }
    // Giấy không ghi mã ngành → BE gửi tên ngành OCR vào ô "Ngành, nghề chưa khớp mã". Tài khoản có câu ghi chú cố định
    // (Xuân Hương, Lâm Đồng…) thì ô đó vẫn phải là đúng câu cố định như khi có mã.
    const businessActText = String(msg.businessDefaults?.businessActText || "").trim();
    if (msg.businessPage === "nganh-nghe-kinh-doanh" && businessActText) {
      fields = fields.map((f) => (String(f?.name || "").endsWith("BUSINESS_ACT_TEXTFld") ? { ...f, value: businessActText } : f));
    }
    if (!fields.length) { sendResponse({ error: "Không có trường nào để điền." }); return; }
    // comp "bca-*" (cổng Bộ Công an) chỉ engine standard biết; bước đính kèm hộ chiếu gửi riêng ô ảnh chân dung
    // "bca-photo" (không kèm ô dom-*) → vẫn phải vào fillFormStandard.
    const isStandardField = (f) => /^(dom|bca)-/.test(String(f?.comp || ""))
      || String(f?.name || "").startsWith("data[");
    const isLegacyField = (f) => String(f?.comp || "").startsWith("x-");
    // Một thủ tục có thể trả HAI bộ ô cho hai frame (vd Xác nhận thông tin hộ tịch: trang cổng Form.io
    // data[...] + eForm hộ tịch x-* trong iframe tokhaidientu). Không tách thì ô data[...] ép frame eForm
    // sang engine standard và toàn bộ ô x-* bị bỏ. Frame nào chỉ giữ bộ của mình; không còn ô nào thì im
    // lặng để frame kia trả lời popup.
    if (fields.some(isStandardField) && fields.some(isLegacyField)) {
      fields = formKind === "legacy"
        ? fields.filter((f) => !isStandardField(f))
        : fields.filter((f) => !isLegacyField(f));
      if (!fields.length) return;
    }
    const forceStandard = fields.some(isStandardField);
    // Form Bắc Ninh dùng engine riêng (khớp ô theo NHÃN, comp bn-*) — ưu tiên trước mọi nhánh khác.
    const filler = formKind === "bacninh"
      ? H.fillFormBacNinh
      : formKind === "surveyjs" ? H.fillFormSurveyJs : (forceStandard
        ? fillFormStandard
        : (formKind === "liz" ? H.fillFormLiz
          : (formKind === "angular" ? H.fillFormAngular : (formKind === "legacy" ? H.fillForm : fillFormStandard))));
    if (typeof filler !== "function") {
      sendResponse({ error: `Engine điền chưa nạp (formKind=${formKind}).` });
      return;
    }
    // LUÔN trả response (kể cả khi engine ném lỗi) → tránh popup retry/re-inject gây điền lặp.
    Promise.resolve().then(() => (formKind === "surveyjs" ? filler(fields, msg.toolAccount) : filler(fields)))
      .then((res) => {
        // HKD quét riêng trang ngành nghề: điền ghi chú mặc định theo tài khoản/phường nếu popup có config.
        // Luồng này không tự Lưu; cán bộ vẫn rà soát và lưu như các lần điền lẻ khác.
        if (msg.businessPage === "nganh-nghe-kinh-doanh" && typeof H.fillBusinessActDefault === "function") {
          try { H.fillBusinessActDefault(msg.businessDefaults); } catch (e) { /* không chặn response điền chính */ }
        }
        // deferSnapshot: còn điền đợt 2 phía sau, lệnh patchFields mới bắt đầu theo dõi.
        if (!res?.error && !msg.deferSnapshot) H.formSnapshot?.track?.(msg.formSnapshot, fields, formKind);
        sendResponse(res);
      })
      .catch((e) => {
        console.warn("[AutoFill] Điền dữ liệu lên trang lỗi:", e);
        sendResponse({ error: "Không điền được dữ liệu lên trang. Vui lòng thử lại." });
      });
    return true; // giữ kênh để phản hồi bất đồng bộ (cascade địa danh cần chờ)
  }

  // ===== Quay lại bước trước của wizard cổng (Chủ hồ sơ → Kê khai → Thành phần hồ sơ → Nhận kết quả) =====
  // Cùng cách trợ lý người dân bấm (tro-ly content/guided-steps.js): trang có thể có nhiều nút quay lại (nút của khung
  // trang đưa về đầu hồ sơ / danh sách thủ tục) → chỉ lấy nút nằm CẠNH nút đi tiếp của bước đang mở: leo dần từ nút đi
  // tiếp, khối cha gần nhất có nút quay lại là thanh nút của bước đó. Không có nút đi tiếp thì chỉ nhận nút
  // data-e2e="btn-back" (cổng tư pháp mới) — không bấm bừa một nút "Quay lại" bất kỳ. Bỏ nút trong hộp thoại (ví giấy
  // tờ, bản xem trước có nút "Quay lại" riêng).
  const PORTAL_STEP_NEXT_SELECTORS = ["#nop-thu-tuc-b-3", "#nop-thu-tuc-b-3-uy-quyen", 'button[id^="kt_buoc-tiep-theo"]',
    "#xem-truoc-to-khai", "#kt_gui-ho-so", 'button[data-e2e="btn-next"]'];
  const PORTAL_STEP_NEXT_TEXTS = ["buoc tiep theo", "chuyen buoc tiep theo", "tiep tuc", "tiep theo", "buoc tiep"];
  const PORTAL_BACK_TEXTS = ["quay lai", "quay lai buoc truoc", "tro lai", "tro lai buoc truoc", "buoc truoc"];
  const PORTAL_BUTTON_SELECTOR = 'button, a.btn, [role="button"], input[type="button"]';
  const PORTAL_NAV_COOLDOWN_MS = 3000;
  let portalNavClickedAt = 0;

  function portalButtonText(el) {
    const raw = el?.tagName === "INPUT" ? el.value : nodeText(el);
    return foldChoiceText(raw).replace(/[^a-z0-9 ]+/g, " ").replace(/\s+/g, " ").trim();
  }

  function portalButtonUsable(el) {
    return isVisible(el) && !el.closest('[role="dialog"], dialog, .modal, .ant-modal, .mat-dialog-container, .cdk-overlay-pane');
  }

  function isPortalBackButton(el) {
    return portalButtonUsable(el)
      && (el.getAttribute("data-e2e") === "btn-back" || PORTAL_BACK_TEXTS.includes(portalButtonText(el)));
  }

  function portalStepNextButton() {
    for (const selector of PORTAL_STEP_NEXT_SELECTORS) {
      const hit = Array.from(document.querySelectorAll(selector)).find(portalButtonUsable);
      if (hit) return hit;
    }
    return Array.from(document.querySelectorAll(PORTAL_BUTTON_SELECTOR))
      .find((el) => portalButtonUsable(el) && PORTAL_STEP_NEXT_TEXTS.includes(portalButtonText(el))) || null;
  }

  function findPortalBackButton() {
    const anchor = portalStepNextButton();
    for (let box = anchor?.parentElement; box && box !== document.body; box = box.parentElement) {
      const back = Array.from(box.querySelectorAll(PORTAL_BUTTON_SELECTOR)).find(isPortalBackButton);
      if (back) return back;
    }
    return Array.from(document.querySelectorAll('button[data-e2e="btn-back"]')).find(portalButtonUsable) || null;
  }

  // Nút đi tiếp để BẤM: phải khớp NGUYÊN chữ đi tiếp ("Bước tiếp theo", "Tiếp tục"…). data-e2e="btn-next" của bước cuối
  // là "Gửi hồ sơ", #kt_gui-ho-so / #xem-truoc-to-khai cũng nằm trong danh sách neo → kiểm chữ để KHÔNG BAO GIỜ bấm nộp
  // hay mở xem trước. Ưu tiên nút theo id / data-e2e của cổng, rồi mới tới nút bất kỳ đúng chữ.
  function isPortalNextButton(el) {
    return portalButtonUsable(el) && PORTAL_STEP_NEXT_TEXTS.includes(portalButtonText(el));
  }

  function findPortalNextButton() {
    for (const selector of PORTAL_STEP_NEXT_SELECTORS) {
      const hit = Array.from(document.querySelectorAll(selector)).find(isPortalNextButton);
      if (hit) return hit;
    }
    return Array.from(document.querySelectorAll(PORTAL_BUTTON_SELECTOR)).find(isPortalNextButton) || null;
  }

  // Nút "Quay lại" là <button> mặc định type=submit nằm trong form: cú click kéo theo submit, form không bị chặn thì
  // trình duyệt gửi form = tải lại trang → cổng mở lại từ bước Chủ hồ sơ. Chặn TRỌN đúng lần submit đó (submit phát
  // đồng bộ trong click()): chặn cả mặc định lẫn đường lan tới handler onSubmit của trang — ở bước Thông tin nhận kết
  // quả cùng form với "Gửi hồ sơ", onSubmit đó là NỘP HỒ SƠ (Cổng DVC quốc gia mới, đăng ký kết hôn). Người bấm thật
  // không bao giờ phát submit này: cổng vẽ lại bước (gỡ nút) trước khi trình duyệt submit; click() của extension thì
  // submit ngay khi nút còn trong form cũ. Handler onClick của nút vẫn chạy như cú bấm thật. Một sự kiện click duy
  // nhất: chuỗi pointer/mouse giả có thể để cổng xử lý chuyển bước hai lần.
  function clickPortalBackWithoutReload(button) {
    const form = button.form;
    const block = (e) => {
      if (e.target !== form) return;
      e.preventDefault();
      e.stopImmediatePropagation();
    };
    if (form) window.addEventListener("submit", block, true);
    try {
      button.click();
    } finally {
      if (form) window.removeEventListener("submit", block, true);
    }
  }

  window.__AUTOFILL_HCC_MESSAGE_HANDLER__ = handleAutofillMessage;
  chrome.runtime.onMessage.addListener(handleAutofillMessage);

  // ===== Mốc "cán bộ bấm Gửi hồ sơ" =====
  // Chỉ CHẤM MỐC kết thúc hồ sơ, không can thiệp cú bấm. Đặt ở content script (không ở popup)
  // để vẫn ghi được khi panel đã đóng. Luật do BE cấp (portal_submit.py) → thêm cổng mới không
  // phải phát hành lại extension.
  if (IS_TOP_FRAME) {
    let submitRules = null;
    let lastSubmitClickAt = 0;
    // SUBMIT_WATCH_KEY vốn do api/config.js cấp. Nếu content.js bị inject THIẾU file đó, tham chiếu
    // trần sẽ ném ReferenceError ngay tại top-level → IIFE dừng giữa chừng, các const phía sau
    // (sleep, FIELD_NAME_ALIASES...) không kịp khởi tạo và MỌI lần điền sau đó đều hỏng. Đọc qua
    // window + fallback hằng để một file thiếu không giết cả content script.
    const SUBMIT_WATCH_KEY = (typeof window !== "undefined" && window.SUBMIT_WATCH_KEY)
      || "autofill_submit_watch";
    const SUBMIT_CLICKABLE = 'button, a, input[type="submit"], input[type="button"]';
    const SS_PENDING_SUBMIT_KEY = "__autofill_pending_submit";
    const PENDING_SUBMIT_TTL_MS = 10 * 60 * 1000;

    const foldSubmitLabel = (s) => String(s || "")
      .replace(/Đ/g, "D").replace(/đ/g, "d")
      .normalize("NFD").replace(/[̀-ͯ]/g, "")
      .replace(/\s+/g, " ").trim().toLowerCase();

    chrome.storage.local.get([SUBMIT_WATCH_KEY], (res) => {
      void chrome.runtime.lastError;
      submitRules = res?.[SUBMIT_WATCH_KEY]?.rules || null;
    });
    // Popup nạp /procedures sau khi content script đã chạy → nghe thay đổi để khỏi lỡ hồ sơ đầu.
    chrome.storage.onChanged.addListener((changes, area) => {
      if (area !== "local" || !changes[SUBMIT_WATCH_KEY]) return;
      submitRules = changes[SUBMIT_WATCH_KEY].newValue?.rules || null;
    });

    const onSubmitClick = (e) => {
      if (!submitRules) return;
      const rule = submitRules[location.hostname];
      if (!rule) return;
      // input[type=submit]: cổng HkdOnline (ASP.NET) dùng input chứ không phải button/a.
      const el = e.target?.closest?.(SUBMIT_CLICKABLE);
      if (!el) return;
      // Cổng chặn BẮT BUỘC: chỉ đúng trang nộp hồ sơ. Nút chữ giống nhau ở trang chủ/tra cứu
      // mà tính nhầm là thổi phồng số hồ sơ — sai kiểu đó không ai phát hiện ra.
      let ref = "";
      if (rule.urlPattern) {
        // pathname + hash: cổng SPA (liên thông) để đường dẫn trong hash, bỏ hash là không
        // phân biệt nổi trang nào. Query cố ý bỏ — nó đổi liên tục theo phiên.
        let m = null;
        try { m = new RegExp(rule.urlPattern).exec(location.pathname + location.hash); }
        catch (_) { return; }
        if (!m) return;
        ref = m[1] || "";
      }
      // <input> không có textContent — nhãn nằm ở value.
      const label = foldSubmitLabel(el.tagName === "INPUT" ? el.value : el.textContent);
      let hit = (rule.buttonIds || []).includes(String(el.id || ""))
        || (rule.buttonText || []).some((t) => label === t);
      // Nền tảng Form.io: nút cuối không có id và nhãn đổi theo thủ tục ("Nộp hồ sơ" vs
      // "Thanh toán") → chỉ còn thuộc tính là mỏ neo ổn định.
      if (!hit && rule.buttonSelector) {
        try { hit = el.matches(rule.buttonSelector); } catch (_) {}
      }
      if (!hit) return;
      if (Date.now() - lastSubmitClickAt < 3000) return; // bấm dồn / double-click
      lastSubmitClickAt = Date.now();
      // Mã + giờ bấm sinh NGAY tại cú bấm: background có thể phải gửi lại muộn (token hết hạn,
      // mất mạng) — BE cần giờ thật và cần nhận ra lần gửi lại là cùng một cú bấm.
      let clickId = "";
      try { clickId = crypto.randomUUID(); } catch (_) { clickId = "c-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10); }
      const click = { action: "dossierSubmitClicked", host: location.hostname, ref, clickId, clickedAt: lastSubmitClickAt };
      rememberPendingSubmit(click);
      const check = rule.blockedCheck;
      if (check && typeof check === "object") {
        // Cổng validate SAU cú bấm (còn ô bắt buộc trống, captcha) → chờ rồi soát; bị chặn thì hồ sơ chưa nộp: bỏ cú
        // bấm, không ghi mốc nộp / không hỏi đánh giá. Nộp được mà trang chuyển đi trước khi soát xong thì cú bấm đã
        // nằm trong sessionStorage, trang kế gửi lại.
        const toastsBefore = new Set(visibleSubmitMatches(check.toastSelector));
        setTimeout(() => {
          if (submitLooksBlocked(check, toastsBefore)) { forgetPendingSubmit(clickId); return; }
          sendSubmitClick(click);
        }, Math.min(Math.max(Number(check.waitMs) || 0, 500), 8000));
        return;
      }
      sendSubmitClick(click);
    };
    function visibleSubmitMatches(selector) {
      if (typeof selector !== "string" || !selector) return [];
      let list = [];
      try { list = Array.from(document.querySelectorAll(selector)); } catch (_) { return []; }
      return list.filter((el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden");
    }
    // Ô lỗi đang hiện (dù có từ trước cú bấm: vẫn còn trống là vẫn bị chặn) hoặc toast MỚI không phải câu thành công.
    function submitLooksBlocked(check, toastsBefore) {
      if (visibleSubmitMatches(check.fieldErrorSelector).length) return true;
      const ok = Array.isArray(check.okText) ? check.okText : [];
      return visibleSubmitMatches(check.toastSelector).some((el) => {
        if (toastsBefore.has(el)) return false;
        const text = foldSubmitLabel(el.textContent);
        return !!text && !ok.some((t) => typeof t === "string" && t && text.includes(t));
      });
    }
    // Popup nạp lại content.js vào trang đang mở khi trang chưa trả lời kịp (cổng chậm/treo). Mỗi lần nạp chạy lại cả
    // file → phải gỡ bộ nghe của lần nạp trước, không thì MỘT cú bấm Gửi hồ sơ thành nhiều mốc nộp. Gỡ-rồi-gắn chứ không
    // "có rồi thì thôi": sau khi extension cập nhật, bộ nghe cũ còn trên trang nhưng không gửi được gì nữa.
    if (window.__AUTOFILL_HCC_SUBMIT_CLICK__) {
      document.removeEventListener("click", window.__AUTOFILL_HCC_SUBMIT_CLICK__, true);
    }
    window.__AUTOFILL_HCC_SUBMIT_CLICK__ = onSubmitClick;
    document.addEventListener("click", onSubmitClick, true); // capture: cổng có handler riêng có thể stopPropagation

    // Cổng nộp bằng TẢI LẠI CẢ TRANG (HkdOnline: confirm() rồi postback ASP.NET): sendMessage chưa
    // kịp mở kênh thì trang đã bị huỷ cùng content script → mốc nộp mất ở mọi lần. Ghi cú bấm vào
    // sessionStorage (ghi đồng bộ, còn sau khi tải lại trong cùng tab + cùng tên miền) TRƯỚC khi gửi;
    // trang kế tiếp nạp lên thì gửi lại. Gửi lại cú bấm đã tới là vô hại: cùng clickId nên BE chỉ
    // ghi một sự kiện.
    function sendSubmitClick(click) {
      try { chrome.runtime.sendMessage(click, () => void chrome.runtime.lastError); } catch (_) {}
    }
    function readPendingSubmits() {
      try {
        const list = JSON.parse(sessionStorage.getItem(SS_PENDING_SUBMIT_KEY) || "[]");
        return Array.isArray(list) ? list : [];
      } catch (_) { return []; }
    }
    function rememberPendingSubmit(click) {
      try {
        const list = readPendingSubmits().filter((it) => Date.now() - Number(it?.clickedAt || 0) < PENDING_SUBMIT_TTL_MS);
        list.push(click);
        sessionStorage.setItem(SS_PENDING_SUBMIT_KEY, JSON.stringify(list.slice(-5)));
      } catch (_) { /* sessionStorage bị chặn → vẫn còn đường gửi thẳng */ }
    }
    function forgetPendingSubmit(clickId) {
      try {
        const list = readPendingSubmits().filter((it) => it?.clickId !== clickId);
        sessionStorage.setItem(SS_PENDING_SUBMIT_KEY, JSON.stringify(list));
      } catch (_) { /* ignore */ }
    }
    {
      const pending = readPendingSubmits().filter((it) => it?.action === "dossierSubmitClicked" && it.clickId
        && Date.now() - Number(it.clickedAt || 0) < PENDING_SUBMIT_TTL_MS);
      try { sessionStorage.removeItem(SS_PENDING_SUBMIT_KEY); } catch (_) {}
      pending.forEach(sendSubmitClick);
    }

    // Lớp 2 — chữ trên MÀN KẾT QUẢ, cho lúc cú bấm không bắt được (nút trong khung lạ, nộp bằng
    // phím Enter, cổng đổi nút). Chỉ tin câu xác nhận nộp/gửi hồ sơ của cổng, KHÔNG ghép
    // "thành công" + "mã hồ sơ" (màn tra cứu cũng có). Cổng mà màn kết quả nói khác (liên thông)
    // thì BE khai successText riêng — khóa cả urlPattern. Cùng bộ câu với handfree (page_status).
    // Background quyết định có ghi hay không (đã có mốc bấm thì chữ này là của chính lần đó).
    const SUCCESS_PHRASES = ["nop ho so thanh cong", "gui ho so thanh cong"];
    const matchUrl = (rule) => {
      if (!rule.urlPattern) return { ok: true, ref: "" };
      try {
        const m = new RegExp(rule.urlPattern).exec(location.pathname + location.hash);
        return m ? { ok: true, ref: m[1] || "" } : { ok: false, ref: "" };
      } catch (_) { return { ok: false, ref: "" }; }
    };
    const pageShowsSubmitSuccess = (rule, body) => {
      if (SUCCESS_PHRASES.some((p) => body.includes(p))) return true;
      const groups = rule.successText;
      if (!Array.isArray(groups) || !groups.length || !matchUrl(rule).ok) return false;
      return groups.some((g) => Array.isArray(g) && g.length
        && g.every((p) => typeof p === "string" && p && body.includes(p)));
    };
    // Mốc chữ thành công XUẤT HIỆN trên document này (0 = đang không hiện). Báo một lần cho mỗi
    // lần hiện; chữ biến mất rồi hiện lại (SPA sang hồ sơ khác rồi nộp tiếp) là lần mới.
    let submitSuccessShownAt = 0;
    // Cùng lý do với bộ nghe cú bấm: nạp lại content.js thì dừng vòng dò chữ của lần nạp trước.
    if (window.__AUTOFILL_HCC_SUBMIT_SEEN_TIMER__) clearInterval(window.__AUTOFILL_HCC_SUBMIT_SEEN_TIMER__);
    window.__AUTOFILL_HCC_SUBMIT_SEEN_TIMER__ = setInterval(() => {
      const rule = submitRules?.[location.hostname];
      // Tab ẩn: chữ vẫn nằm đó, quay lại là bắt — khỏi đọc innerText của cả chục tab nền.
      if (!rule || !document.body || document.hidden) return;
      const shown = pageShowsSubmitSuccess(rule, foldSubmitLabel(document.body.innerText || ""));
      if (!shown) { submitSuccessShownAt = 0; return; }
      if (submitSuccessShownAt) return;
      submitSuccessShownAt = Date.now();
      try {
        chrome.runtime.sendMessage(
          { action: "dossierSubmitSeen", host: location.hostname, ref: matchUrl(rule).ref, seenAt: submitSuccessShownAt },
          () => void chrome.runtime.lastError,
        );
      } catch (_) {}
    }, 3000);
  }

  // Sau khi chuyển trang (WebForms reload → DOM bị xoá), tự bật lại panel nổi nếu trước đó đang mở.
  // Chống giật: dựng lại panel NGAY (document_start + sessionStorage đồng bộ), iframe hiện dần khi sẵn sàng.
  if (IS_TOP_FRAME) {
    // (1) NGAY LẬP TỨC (đồng bộ): panel trước đó đang mở trong tab này → dựng lại luôn, không chờ async
    //     → không còn khoảng "trống panel" giữa lúc reload → hết giật.
    const restoreEarly = () => {
      // Đang chạy tiến trình nhiều bước (fill 8 trang / đính kèm) → KHÔNG dựng lại panel/iframe (nặng,
      // nhấp nháy); chỉ dựng lại banner tiến độ ngay (toàn văn đã mirror ở SS_FILLALL_STEP).
      if (sessGet(SS_FILLALL) === "1") {
        showFillAllProgress(sessGet(SS_FILLALL_STEP) || "Đang xử lý hồ sơ...");
        return;
      }
      if (sessGet(SS_OPEN) !== "1") return;
      const cachedTab = sessGet(SS_TAB) || "";
      if (cachedTab) CURRENT_TAB_ID = cachedTab;
      // Trước đó user thu nhỏ → chỉ dựng lại BUBBLE, KHÔNG bung panel full (đây là bug che form khi click gây postback).
      if (sessGet(SS_MIN) === "1") {
        if (!document.getElementById(PANEL_ID)) showBubble();
        return;
      }
      if (!document.getElementById(PANEL_ID)) createPanel(cachedTab);
    };
    if (document.documentElement) restoreEarly();
    else document.addEventListener("DOMContentLoaded", restoreEarly, { once: true });

    // (2) Đối chiếu với chrome.storage (per-tab, chuẩn hơn) + lấy tabId thật.
    try {
      chrome.runtime.sendMessage({ action: "getTabId" }, (r) => {
        if (chrome.runtime.lastError) return;
        CURRENT_TAB_ID = r?.tabId ?? "";
        sessSet(SS_TAB, String(CURRENT_TAB_ID));
        // Đọc CẢ cờ panel-open LẪN trạng thái fill-all. Cổng này reload kiểu reset sessionStorage ở nhiều
        // nhịp → SS_FILLALL có thể mất; nhưng FILLALL_STATE_KEY (chrome.storage) sống suốt phiên → dùng nó
        // làm chốt chặn mount panel (nếu chỉ dựa sessionStorage thì nhịp sau panel sẽ hiện lại).
        chrome.storage.local.get([panelOpenKey(), panelMinKey(), panelAutoMinKey(), FILLALL_STATE_KEY,
          ATTACHALL_STATE_KEY, ENTERPRISE_FILLALL_STATE_KEY], (res) => {
          if (chrome.runtime.lastError) return;
          const fillSt = res && res[FILLALL_STATE_KEY];
          const attachSt = (res && res[ATTACHALL_STATE_KEY]) || (res && res[ENTERPRISE_FILLALL_STATE_KEY]);
          if (sessGet(SS_FILLALL) === "1" || fillSt || attachSt) {
            // Đang chạy fill-all / đính-kèm nhiều bước → không mount panel; giữ cờ sync + banner cho nhịp sau.
            if (fillSt || attachSt) {
              sessSet(SS_FILLALL, "1");
              // Đang đính kèm trước khi điền (điền đợt 2): banner đính kèm, không phải "Đang điền trang 1/8".
              if (fillSt && fillSt.phase !== "attaching-first" && typeof fillSt.step === "number"
                && Array.isArray(fillSt.order)) {
                setFillAllProgress(fillSt.step + 1, fillSt.order.length, "");
              } else if (attachSt && !document.getElementById(FILLALL_BANNER_ID)) {
                showFillAllProgress("Đang đính kèm hồ sơ...");
              } else if (!document.getElementById(FILLALL_BANNER_ID)) {
                showFillAllProgress("Đang xử lý...");
              }
            }
            return;
          }
          const openByStore = res && res[panelOpenKey()];
          const openBySess = sessGet(SS_OPEN) === "1";
          if (!(openByStore || openBySess)) return;
          const storedAutoMin = normalizeAutoMinState(res && res[panelAutoMinKey()]);
          if (storedAutoMin) sessSet(SS_AUTO_MIN, JSON.stringify(storedAutoMin));
          else if (res && res[panelAutoMinKey()]) clearAutoMinState();
          // Đang thu nhỏ (per-tab qua chrome.storage, chuẩn hơn sessionStorage vốn có thể bị reset) → giữ bubble,
          // không mount panel full. sessionStorage đồng bộ lại để nhánh restoreEarly nhịp sau cũng biết.
          if ((res && res[panelMinKey()]) || sessGet(SS_MIN) === "1") {
            sessSet(SS_MIN, "1");
            // Nếu nhánh đồng bộ lỡ dựng panel full (hiếm: SS_MIN mất mà SS_OPEN còn) → thu lại về bubble.
            if (document.getElementById(PANEL_ID)) minimizePanel({ preserveAuto: true });
            else showBubble();
            maybeRestorePanelForAttachment();
            return;
          }
          if (!document.getElementById(PANEL_ID)) createPanel(CURRENT_TAB_ID);
        });
      });
    } catch (e) { /* ignore */ }
  }

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  // normalize("NFC") là BẮT BUỘC, không phải cho đẹp: nhãn option của cổng liên thông khai sinh
  // lưu ở dạng tổ hợp khác NFC ("Không có yếu tố nước ngoài"), nên so === với chuỗi NFC của
  // backend là TRƯỢT dù hai chuỗi hiện ra y hệt nhau trên màn hình — không cách nào nhìn ra.
  // Bản handfree đã chuẩn hoá từ trước (content/fill-core.js); bản này thì chưa, nên cùng một
  // kế hoạch điền mà chạy được ở handfree lại hỏng ở đây.
  const norm = (s) => (s || "").normalize("NFC").trim().toLowerCase().replace(/\s+/g, " ");

  // Fill-tất-cả-8-trang: mỗi lần trang load lại (sau Lưu/điều hướng), nếu đang có phiên thì chạy bước kế.
  if (IS_TOP_FRAME && !window.__AUTOFILL_HCC_FILLALL_RESUMED__) {
    window.__AUTOFILL_HCC_FILLALL_RESUMED__ = true;
    let resumeTimer = null;
    const resume = () => {
      // DOMContentLoaded và pageshow cùng có thể chạy trên navigation thường. Debounce để chỉ có
      // một step; pageshow còn cứu trường hợp document ngành nghề được khôi phục từ bfcache.
      if (resumeTimer) clearTimeout(resumeTimer);
      resumeTimer = setTimeout(() => {
        if (typeof H.getFillAllState === "function" && typeof H.stepFillAll === "function") {
          H.getFillAllState().then((st) => {
            if (!st) return;
            console.log("[FillAll] auto-resume", st.step, st.phase, st.pendingIndustryDelete || "");
            Promise.resolve(H.stepFillAll()).catch((error) => {
              console.error("[FillAll] auto-resume lỗi:", error);
            });
          });
        }
        // Phiên đính kèm hộ kinh doanh cũng resume qua từng postback.
        if (typeof H.getAttachAllState === "function" && typeof H.stepAttachAll === "function") {
          H.getAttachAllState().then((st) => { if (st) H.stepAttachAll(); });
        }
      }, 600);
    };
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", resume, { once: true });
    } else {
      setTimeout(resume, 0); // defer để const/hàm bên dưới đã khởi tạo (tránh TDZ)
    }
    window.addEventListener("pageshow", resume);
  }

  const SPLIT_RELOADABLE_WALLET_CODES = new Set([
    "wallet-stale-modal",
    "wallet-modal-not-opened",
    "wallet-device-upload-not-opened",
  ]);
  const SPLIT_MAX_RELOADS_PER_WALLET_CODE = 3;

  function isSplitReloadableWalletError(code) {
    return SPLIT_RELOADABLE_WALLET_CODES.has(String(code || ""));
  }

  // ===== Tách hồ sơ (split): tab hồ sơ mới tự đính bundle file từ background khi tới Bước 3 =====
  // Trang nộp hồ sơ reload/chuyển bước → content script chạy lại; mỗi lần load kiểm tra pending của tab.
  // Portal React (cổng mới): tab mới dừng ở "Thông tin chủ hồ sơ" → tự bấm "Bước tiếp theo" để qua
  // trang đính kèm. Chỉ bấm đúng ở bước này và chỉ tính retry khi DOM thực sự KHÔNG chuyển bước.
  // eForm cũ KHÔNG có nút này (data-e2e/id không khớp) → no-op, giữ nguyên hành vi user tự điều hướng.
  if (IS_TOP_FRAME && !window.__AUTOFILL_HCC_SPLIT_POLLER__) {
    window.__AUTOFILL_HCC_SPLIT_POLLER__ = true;
    try {
      chrome.runtime.sendMessage({ action: "getPendingAttach" }, (res) => {
        if (chrome.runtime.lastError) return;
        const pending = res?.pending;
        const pendingFiles = Array.isArray(pending?.files) && pending.files.length
          ? pending.files
          : (pending?.file ? [pending.file] : []);
        const pendingAttachments = Array.isArray(pending?.attachments) && pending.attachments.length
          ? pending.attachments
          : (pending?.planItem ? [pending.planItem] : []);
        if (!pendingFiles.length || !pendingAttachments.length) return;
        let deadline = Date.now() + 5 * 60 * 1000; // hết hạn 5 phút ACTIVE để tránh poll vô tận
        let busy = false;
        let terminal = false;
        let hiddenSince = null;
        let nextFailures = 0;
        const maxNextFailures = 5;
        const recoveryBaseKey = `__af_split_attach_reload_${pending.ts || "legacy"}`;
        const recoveryTotalKey = `${recoveryBaseKey}_total`;
        const ownerStepPresent = () => Array.from(document.querySelectorAll("h1, h2, h3")).some((heading) =>
          isVisible(heading) && foldedNodeText(heading).includes("thong tin chu ho so")
        );
        const findOwnerNextButton = () => {
          if (!ownerStepPresent()) return null;
          return Array.from(document.querySelectorAll(
            'button[id^="kt_buoc-tiep-theo"], button[data-e2e="btn-next"]'
          )).find((btn) =>
            !btn.disabled && btn.getAttribute("aria-disabled") !== "true" && isVisible(btn)
          ) || null;
        };
        const clickNextAndVerify = async () => {
          const btn = findOwnerNextButton();
          if (!btn) return { attempted: false, advanced: false };
          const beforeUrl = location.href;
          btn.scrollIntoView({ block: "center", inline: "center" });
          btn.focus?.();
          btn.click(); // một click logic; không phát chuỗi event kép lên nút submit của React
          const advanced = await waitFor(() =>
            location.href !== beforeUrl ||
            !ownerStepPresent() ||
            hasAttachmentTarget(),
            4000,
            120
          );
          return { attempted: true, advanced: !!advanced };
        };
        const recoveryKeyForCode = (code) =>
          `${recoveryBaseKey}_${String(code || "unknown").replace(/[^a-z0-9_-]+/gi, "_")}`;
        const splitReloadCount = (code) => {
          try { return Number.parseInt(sessionStorage.getItem(recoveryKeyForCode(code)) || "0", 10) || 0; }
          catch (_) { return 0; }
        };
        const splitReloadTotal = () => {
          try { return Number.parseInt(sessionStorage.getItem(recoveryTotalKey) || "0", 10) || 0; }
          catch (_) { return 0; }
        };
        const markSplitReload = (code) => {
          try {
            sessionStorage.setItem(recoveryKeyForCode(code), String(splitReloadCount(code) + 1));
            sessionStorage.setItem(recoveryTotalKey, String(splitReloadTotal() + 1));
            return true;
          } catch (_) {
            return false; // không reload nếu không lưu được guard, tránh reload vô hạn
          }
        };
        const seedInitialSplitReload = () => {
          const code = String(pending?.recoveryCode || "");
          const count = Number.parseInt(String(pending?.recoveryCount || "0"), 10) || 0;
          if (!isSplitReloadableWalletError(code) || count <= 0) return;
          try {
            // Tab đầu tiên đã reload một lượt để chuyển từ popup sang state machine. Seed guard để
            // tổng số reload của chính trạng thái treo này vẫn bị chặn ở mức 3 như các tab mới.
            if (splitReloadCount(code) < count) {
              sessionStorage.setItem(recoveryKeyForCode(code), String(count));
            }
            if (splitReloadTotal() < count) {
              sessionStorage.setItem(recoveryTotalKey, String(count));
            }
          } catch (_) { /* guard chỉ là cơ chế chống lặp; lỗi storage thì tick sẽ tự dừng an toàn */ }
        };
        const clearSplitReloadGuards = () => {
          try {
            sessionStorage.removeItem(recoveryBaseKey); // dọn guard của bản extension cũ
            sessionStorage.removeItem(recoveryTotalKey);
            for (const code of SPLIT_RELOADABLE_WALLET_CODES) {
              sessionStorage.removeItem(recoveryKeyForCode(code));
            }
          } catch (_) { /* ignore */ }
        };
        const finishPendingAttach = (ok, details = {}) => {
          if (terminal) return;
          terminal = true;
          if (ok) showPageToast("Đã đính kèm xong hồ sơ.", "success");
          if (!ok && details.code === "wallet-file-not-persisted") {
            showPageToast("Cổng chưa nhận file sau 2 lần thử. Hàng đợi đã dừng tại hồ sơ này.", "warn");
            chrome.runtime.sendMessage({
              action: "pausePendingAttach",
              code: details.code,
              error: details.error || null,
            });
            return;
          }
          chrome.runtime.sendMessage({
            action: ok ? "clearPendingAttach" : "failPendingAttach",
            code: details.code || null,
            error: details.error || null,
          });
        };
        seedInitialSplitReload();
        // Cổng đá phiên VNeID (làm nhanh quá) → tab về màn "Chọn phương thức đăng nhập". Nhận ra màn đó để background dừng
        // hàng chờ tại hồ sơ này và giãn nhịp, thay vì chờ hết 5 phút rồi tính hỏng và mở tab kế (tab kế cũng bị đá).
        const loginScreenVisible = () => {
          const text = foldChoiceText(String(document.body?.innerText || ""));
          if (text.includes("chon phuong thuc dang nhap")) return true;
          return /^\/oauth/i.test(location.pathname) && text.includes("dang nhap bang vneid");
        };
        // Đang trên đường đăng nhập (VNeID trả mã về cổng) thì không được điều hướng tab đi chỗ khác.
        const loginInProgress = () => {
          if (/^\/oauth/i.test(location.pathname)) return true;
          try {
            const q = new URL(location.href).searchParams;
            return q.has("session_state") || (q.has("code") && q.has("state"));
          } catch (_) { return false; }
        };
        const askBackground = (message) => new Promise((resolve) => {
          try {
            chrome.runtime.sendMessage(message, (r) => { void chrome.runtime.lastError; resolve(r || null); });
          } catch (_) { resolve(null); }
        });
        let landedChecked = false;
        const tick = async () => {
          if (terminal) return;
          // Chrome và React throttle tab nền; tuyệt đối không click modal hoặc tiêu retry khi tab ẩn.
          // Queue background luôn activate đúng một tab, còn người dùng chuyển tay thì tiến trình tạm dừng.
          if (document.hidden) {
            if (!hiddenSince) hiddenSince = Date.now();
            setTimeout(tick, 500);
            return;
          }
          if (hiddenSince) {
            deadline += Date.now() - hiddenSince;
            hiddenSince = null;
          }
          const atAttachStep = !busy && typeof hasAttachmentTarget === "function" && hasAttachmentTarget();
          if (!busy && !atAttachStep && loginScreenVisible()) {
            terminal = true; // không tính hỏng, không mở tab kế: background giữ hồ sơ này chờ đăng nhập lại
            chrome.runtime.sendMessage({ action: "splitTabLoggedOut", url: location.href, host: location.hostname }, () => {
              void chrome.runtime.lastError;
            });
            return;
          }
          if (!landedChecked && !busy && document.readyState !== "loading" && !loginInProgress()) {
            landedChecked = true;
            busy = true;
            const landed = await askBackground({ action: "splitTabLanded", url: location.href });
            busy = false;
            if (landed?.navigating || landed?.waiting) {
              terminal = true; // background mở lại hồ sơ trên tab này → trang mới tự chạy poller
              return;
            }
            if (landed?.inPlace) deadline = Date.now() + 5 * 60 * 1000;
          }
          if (Date.now() > deadline) {
            finishPendingAttach(false, { code: "split-timeout", error: "Hết thời gian chờ trang đính kèm sẵn sàng." });
            return;
          }
          if (!busy && atAttachStep) {
            busy = true; // TỚI BƯỚC 3 → tự đính toàn bộ bundle theo kế hoạch STT1/STT2
            try {
              const r = await attachFilesByPlan(pendingFiles, pendingAttachments, pending.procedure || "", { mode: "split" });
              // Không coi kết quả đính một phần là thành công: chứng thực chữ ký phải đủ cả STT1 và STT2.
              if (r?.ok && !r?.error) {
                clearSplitReloadGuards();
                finishPendingAttach(true);
                return;
              }
              if (isSplitReloadableWalletError(r?.code)) {
                // Cổng React đôi khi cần nhiều hơn một lượt khởi tạo lại. Cho mỗi trạng thái treo reload
                // tối đa 3 lần, đồng thời giữ trần tổng 9 lần cho cả pending để không tạo vòng lặp vô hạn.
                const maxReloadTotal = SPLIT_RELOADABLE_WALLET_CODES.size * SPLIT_MAX_RELOADS_PER_WALLET_CODE;
                if (
                  splitReloadCount(r.code) < SPLIT_MAX_RELOADS_PER_WALLET_CODE &&
                  splitReloadTotal() < maxReloadTotal
                ) {
                  if (markSplitReload(r.code)) {
                    console.warn(`[AutoFill-Split] Ví tài liệu bị treo (${r.code}), reload để cổng khởi tạo lại trạng thái này.`);
                    location.reload();
                  } else {
                    console.warn("[AutoFill-Split] Không lưu được reload guard; dừng để tránh vòng lặp.");
                    finishPendingAttach(false, { code: r.code, error: r.error || "Không lưu được reload guard." });
                  }
                  return;
                }
                console.warn(`[AutoFill-Split] Trạng thái ${r.code} vẫn lỗi sau reload; dừng để tránh vòng lặp.`, r.error);
                finishPendingAttach(false, { code: r.code, error: r.error });
                return;
              }
              if (r?.error) {
                console.warn("[AutoFill-Split] Đính kèm lỗi terminal; chuyển sang tab kế tiếp.", r.error);
                finishPendingAttach(false, { code: r.code || "attach-failed", error: r.error });
                return;
              }
            } catch (e) { /* thử lại vòng sau */ }
            busy = false;
          } else if (!busy && nextFailures < maxNextFailures && ownerStepPresent()) {
            busy = true;
            const step = await clickNextAndVerify();
            busy = false;
            if (step.attempted && !step.advanced) {
              nextFailures++;
              console.warn(`[AutoFill-Split] Bước tiếp theo chưa chuyển trang (${nextFailures}/${maxNextFailures}).`);
            }
            if (step.advanced) {
              setTimeout(tick, 500);
              return;
            }
            if (nextFailures >= maxNextFailures) {
              console.warn("[AutoFill-Split] Dừng retry Bước tiếp theo sau nhiều lần trang không chuyển.");
              finishPendingAttach(false, {
                code: "owner-next-not-advanced",
                error: "Nút Bước tiếp theo không chuyển sang trang đính kèm.",
              });
              return;
            }
          }
          setTimeout(tick, 1200);
        };
        tick();
      });
    } catch (e) { /* ignore */ }
  }

  function detectFormKind() {
    // Cổng DVC quốc gia mới (/nop-ho-so): SurveyJS trong React, ô không có name → nhận theo
    // .sd-question[data-name]; engine riêng content/fill-surveyjs.js ghi qua model survey.
    if (document.querySelectorAll(".sd-question[data-name]").length >= 3) return "surveyjs";
    // Cổng Bắc Ninh (Liferay) có field portlet đặc trưng `_org_bn_hoso_noptructuyen_*` —
    // prefix chỉ cổng này dùng → nhận diện chắc chắn, ưu tiên trước "standard" (cũng có input[name]).
    if (document.querySelectorAll('[name^="_org_bn_hoso_noptructuyen_"]').length >= 3) return "bacninh";
    // Trang HOÀN THIỆN TÀI KHOẢN VNeID (/vneidsso) — portlet khác (`_taikhoan_sso_vneid_`), cùng engine
    // fill-bacninh.js (nhánh fillAccountBacNinh khớp NAME suffix). Cùng "bacninh" để dùng chung dispatch.
    if (document.querySelectorAll('[name*="_taikhoan_sso_vneid_"]').length >= 3) return "bacninh";
    // Cổng Bộ VHTTDL (dichvucong.bvhttdl.gov.vn) — Angular Material bọc trong custom element `liz-*`,
    // DOM strip HẾT formcontrolname → engine riêng fill-liz.js khớp theo (.group-header, mat-label).
    // Nhận diện bằng liz-form-component (prefix riêng cổng này) + không có formcontrolname → không đụng
    // nhánh "angular" bên dưới (nhánh đó cần formcontrolname).
    if (
      document.querySelectorAll("liz-form-component, liz-input, liz-datepicker, liz-select").length >= 3 &&
      document.querySelectorAll("[formcontrolname]").length === 0
    ) return "liz";
    // Cổng DVC Bộ Công an (jQuery + select2, id = name, gốc form là div không phải <form>): nhận theo ô họ tên đặc
    // trưng của form cư trú / người kê khai cấp đổi căn cước (txtFULLNAME_NDN) / nút thêm người lưu trú.
    if (location.hostname === "dichvucong.dancuquocgia.gov.vn"
      && (document.getElementById("txtFULLNAME") || document.getElementById("txtFULLNAME_NDN")
        || document.getElementById("btnAddPersonLT"))) {
      return "standard";
    }
    const ngCount = document.querySelectorAll("[formcontrolname]").length;
    const legacyCount = document.querySelectorAll("x-input, x-date, x-radio").length;
    const standardCount = document.querySelectorAll(
      "#form-content input[name], #form-content select[name], #form-content textarea[name], " +
      "form input[name], form select[name], form textarea[name], " +
      ".form-wrapper input[name], .form-wrapper select[name], .form-wrapper textarea[name]"
    ).length;
    // Form.io (cổng iGate tỉnh, vd Quảng Ngãi "tính lại tiền SDĐ"): ô data[...] có thể render NGOÀI
    // <form>/.form-wrapper → đếm riêng, nếu không frame chứa form im lặng và popup báo "Không kết nối được trang".
    const formioCount = document.querySelectorAll(
      'input[name^="data["], select[name^="data["], textarea[name^="data["]'
    ).length;
    if (ngCount >= 3) return "angular";
    if (legacyCount >= 3) return "legacy";
    if (standardCount >= 3 || formioCount >= 3) return "standard";
    return "";
  }

  // Khỏi cần user bấm chọn trang. Trả { pageKey, label }; pageKey=null nếu không nhận ra.

  // ===== FILL TẤT CẢ 8 TRANG đăng ký kinh doanh (fill → Lưu → sang trang, tự lặp qua reload) =====
  // Cổng ASP.NET reload sau MỖI lần Lưu/điều hướng → không thể lặp trong 1 context. State máy được
  // lưu ở chrome.storage.local, mỗi lần content script load lại thì chạy tiếp 1 bước.
  const BUSINESS_PAGE_ORDER = [
    "hinh-thuc-dang-ky", "dia-chi", "nganh-nghe-kinh-doanh", "ten-ho-kinh-doanh",
    "chu-ho-kinh-doanh", "thong-tin-ve-von", "thong-tin-ve-thue", "nguoi-nop-ho-so",
  ];

  /**
   * Hồ sơ kê "Địa chỉ nhận thông báo thuế" = "Giống địa chỉ trụ sở chính": cổng KHÔNG chép địa chỉ
   * trụ sở sang khối thuế ở lượt lưu đầu. Xếp thêm một lượt "Thông tin về thuế" ở CUỐI (sau trang
   * người nộp hồ sơ, ngay trước đính kèm) để quay lại tick "Địa chỉ khác" rồi tick lại "Giống địa
   * chỉ trụ sở chính" và Lưu — lúc đó cổng mới ghi địa chỉ thật. Hồ sơ kê "Địa chỉ khác" đã điền
   * cascade tay nên không cần lượt này.
   */
  function withFinalTaxPass(order, pages) {
    const taxKey = H.TAX_PAGE_KEY || "thong-tin-ve-thue";
    const skip = (why) => {
      console.log("[FillAll] KHÔNG chèn lượt chốt địa chỉ thuế:", why);
      return order;
    };
    if (typeof H.taxWantsSameAsHeadOffice !== "function") return skip("thiếu business-registration.js");
    if (!order.includes(taxKey)) return skip("luồng không đi qua trang thuế");
    if (!H.taxWantsSameAsHeadOffice((pages && pages[taxKey]) || [])) {
      return skip('hồ sơ không kê "Giống địa chỉ trụ sở chính"');
    }
    console.log("[FillAll] chèn lượt chốt địa chỉ thuế vào cuối order");
    return [...order, taxKey];
  }
  // Trang thuế có thể đổi sau điền đợt 2 (engine HkdOnline tính lại thứ tự trước khi điền).
  H.withFinalTaxPass = withFinalTaxPass;

  // readAcctContact: đọc sđt/email tài khoản (span _Vw chế độ xem, fallback input). Dùng bởi business-registration.js.
  function readAcctContact(baseId) {
    const vw = ((document.getElementById(baseId + "_Vw") || {}).textContent || "").trim();
    if (vw) return vw;
    const inp = document.getElementById(baseId);
    return ((inp && inp.value) || "").trim();
  }

  function hasFillableForm() {
    return !!detectFormKind();
  }

  function hasAttachmentTarget() {
    // Cổng Bộ Công an (cư trú): bảng giấy tờ #tblGiayToDinhKem (ô chọn tệp ẩn trong label.btn-file, không có nút chữ
    // "Chọn tệp") hoặc khung nhóm #tphs_new_<i> chưa nạp. Thiếu nhánh này thì popup im lặng, không gọi BE đính kèm.
    if (isBcaPortal() && document.querySelector('#tblGiayToDinhKem, [id^="tphs_new_"], input[type="file"][id^="fileUpload"]')) {
      return true;
    }
    if (dvcqgAttachmentRows().length) return true;
    // Mọi dòng đã có tệp thì cổng tư pháp không còn nút chọn tệp nào nhưng vẫn là bảng thành phần hồ sơ.
    if (findAttachmentRows().length) return true;
    return !!(
      document.querySelector('input[type="file"][name*="filethanhPhanHoSo"]') || // cổng Bắc Ninh
      findCopyCertificationAttachmentRow() ||
      findButtonByText(document, ["Chọn tệp đính kèm", "Chọn tệp"]) ||
      // Cổng QN "miền núi hải đảo" (vd ĐK tài sản gắn liền đất): bảng thành phần hồ sơ KHÔNG có dòng
      // sẵn, chỉ có nút "Thêm thành phần hồ sơ" để tự thêm từng dòng → vẫn là trang đính kèm hợp lệ.
      // Thiếu nhánh này thì collectAttachmentContext bị gate trượt → không sendResponse → "Không kết nối được trang".
      findButtonByText(document, ["Thêm thành phần hồ sơ"]) ||
      // Cổng iGate tỉnh (vd Quảng Ngãi "tính lại tiền SDĐ"): bảng "Không có thông tin giấy tờ", chỉ có nút
      // "+ Thêm giấy tờ" (modal app-add-form, engine content/attach-mae.js) → cũng là trang đính kèm.
      // Quảng Ngãi render nút này là <a class="btn_addNewFile mat-stroked-button">, KHÔNG phải <button>.
      findButtonByText(document, ["Thêm giấy tờ"]) ||
      Array.from(document.querySelectorAll("a.btn_addNewFile, a.mat-stroked-button, a[role='button']"))
        .some((node) => isVisible(node) && foldedNodeText(node).endsWith("them giay to")) ||
      // Cổng DVC quốc gia mới: nút icon "Tải lên file" theo dòng, input file ẩn dùng chung ngoài bảng.
      document.querySelector('button[title="Tải lên file"]') ||
      fixedSlotUploadInputs().length > 0 // cổng Bộ VHTTDL: input file trong <app-upload-flie-multi> (nút icon, không chữ "Chọn tệp")
    );
  }

  const ATTACHMENT_STEP_SNIPPETS = ["thanh phan ho so", "ho so kem theo"];

  // Một số cổng Angular (Ninh Bình...) render SẴN input[type=file] của mọi bước trong DOM.
  // Vì vậy sự tồn tại của input chỉ đủ cho engine đính kèm, nhưng KHÔNG đủ để tự bung panel sau fill.
  // Nếu stepper có bước hồ sơ đính kèm thì chỉ tin đúng bước đang aria-selected=true.
  function activeAttachmentStepState() {
    const headers = Array.from(document.querySelectorAll(
      'mat-step-header[role="tab"], [role="tab"][aria-controls^="cdk-step-content-"]'
    ));
    const attachmentHeaders = headers.filter((header) => {
      const text = foldedNodeText(header);
      return ATTACHMENT_STEP_SNIPPETS.some((snippet) => text.includes(snippet));
    });
    if (!attachmentHeaders.length) return null;
    return attachmentHeaders.some((header) =>
      header.getAttribute("aria-selected") === "true" && isVisible(header)
    );
  }

  function attachmentInputHasVisibleScope(input) {
    if (!input) return false;
    if (isVisible(input)) return true;
    // Native file input thường bị ẩn, còn hàng/nút upload mới là phần cán bộ nhìn thấy.
    const scope = input.closest?.(
      "tr, li, .form-group, .input-group, app-upload-flie-multi, [class*='upload']"
    );
    return !!scope && isVisible(scope);
  }

  function hasVisibleAttachmentTarget() {
    const stepState = activeAttachmentStepState();
    if (stepState === false) return false;
    // Bước "Thành phần hồ sơ" đang active là bằng chứng mạnh; native input có thể bị CSS ẩn.
    if (stepState === true) return hasAttachmentTarget();

    const copyRow = findCopyCertificationAttachmentRow();
    if (copyRow && isVisible(copyRow)) return true;
    if (findButtonByText(document, ["Chọn tệp đính kèm", "Chọn tệp"])) return true;
    const inputs = [
      ...document.querySelectorAll('input[type="file"][name*="filethanhPhanHoSo"]'),
      ...fixedSlotUploadInputs(),
    ];
    return inputs.some(attachmentInputHasVisibleScope);
  }

  function maybeRestorePanelForAttachment() {
    if (!IS_TOP_FRAME || location.hostname.includes("hokinhdoanh.dkkd.gov.vn")) return false;
    const state = readAutoMinState();
    // phase=filling chặn observer bật panel lại do chính thao tác điền làm DOM thay đổi.
    if (!state || state.phase !== "filled" || !hasVisibleAttachmentTarget()) return false;
    restorePanel(); // đồng thời xoá cờ → chỉ tự mở đúng một lần
    return true;
  }

  // SPA có thể đưa màn đính kèm vào DOM mà không reload. Quan sát nhẹ, debounce và chỉ làm việc khi
  // đang có cờ after-fill; thu nhỏ thủ công không tạo cờ nên hoàn toàn không bị ảnh hưởng.
  if (IS_TOP_FRAME && !window.__AUTOFILL_HCC_ATTACH_REOPEN_WATCH__) {
    window.__AUTOFILL_HCC_ATTACH_REOPEN_WATCH__ = true;
    let attachReopenTimer = null;
    const scheduleAttachmentReopen = () => {
      if (!readAutoMinState()) return;
      if (attachReopenTimer) clearTimeout(attachReopenTimer);
      attachReopenTimer = setTimeout(() => {
        attachReopenTimer = null;
        maybeRestorePanelForAttachment();
      }, 250);
    };
    const startAttachmentReopenWatch = () => {
      scheduleAttachmentReopen();
      const observer = new MutationObserver(scheduleAttachmentReopen);
      observer.observe(document.documentElement, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ["class", "hidden", "style"],
      });
    };
    if (document.documentElement) startAttachmentReopenWatch();
    else document.addEventListener("DOMContentLoaded", startAttachmentReopenWatch, { once: true });
  }

  async function waitFor(fn, timeout = 3000, interval = 100) {
    const start = Date.now();
    while (Date.now() - start < timeout) {
      const v = fn();
      if (v) return v;
      await sleep(interval);
    }
    return null;
  }

  const COPY_CERT_ATTACHMENT_SNIPPETS = [
    "ban chinh giay to",
    "co so de chung thuc ban sao",
    "ban sao can chung thuc",
  ];

  function nodeText(el) {
    return String(el?.textContent || "").replace(/\s+/g, " ").trim();
  }

  // Tín hiệu để popup tự nhận diện thủ tục theo trang: URL + các heading (tên thủ tục).
  function collectProcedureSignals() {
    const headings = [];
    const visibleHeadings = [];
    const seen = new Set();
    // Trần độ dài phải đủ cho TÊN THỦ TỤC ĐẦY ĐỦ: h2 cổng Bộ Xây dựng in nguyên tên gộp mọi loại công trình
    // (vd "Gia hạn giấy phép xây dựng đối với công trình cấp III, cấp IV (công trình Không theo tuyến/…) và
    // nhà ở riêng lẻ" ~308 ký tự). Trần cũ 250 loại mất h2 này nên nhận diện theo heading không bao giờ khớp.
    const push = (raw, visible = false) => {
      const s = String(raw || "").replace(/\s+/g, " ").trim();
      if (s.length >= 6 && s.length <= 1200 && !seen.has(s)) {
        seen.add(s);
        headings.push(s);
        if (visible) visibleHeadings.push(s);
      }
    };
    // Heading chuẩn của eForm hộ tịch/chứng thực (moj) = đúng tên thủ tục; kèm h1/h2 dự phòng.
    document.querySelectorAll(".text-2xl.font-bold, h1, h2")
      .forEach((el) => push(nodeText(el), isVisible(el)));
    // Văn bản hiển thị (cắt ngắn) — để nhận diện cổng SPA không có heading (vd laichau): khớp tên thủ tục.
    const fullText = String(document.body?.innerText || "").replace(/\s+/g, " ").trim();
    const bodyText = fullText.slice(0, 6000);
    // Mã TTHC in trên trang (vd cổng Bộ Công an: "1.001456 - Cấp hộ chiếu phổ thông…") — quét CẢ trang, không cắt
    // 6000 ký tự. Popup chỉ dùng cho thủ tục BE khai detect.codeOnPage (xem pageCodeMatches ở popup.js).
    // Nhận cả mã kèm số quy trình sau dấu chấm: iGate Khánh Hòa in "Quy trình: 1.117042.01" (10/12/2026); đuôi từ 3 chữ
    // số trở lên (vd mã đầy đủ "1.013949.000.00.00.H18") vẫn bỏ như trước.
    const pageProcedureCodes = Array.from(new Set(
      Array.from(fullText.matchAll(/(?:^|[^\d.])([123]\.\d{6})(?!\d)(?!\.\d{3})/g), (m) => m[1])
    )).slice(0, 30);
    // HkdOnline có cùng URL/domain cho nhiều loại hồ sơ. Hint dựa vào marker của ACTIVE wizard step
    // và loại hồ sơ đang hiển thị, tránh suy thủ tục chỉ vì tên option xuất hiện trong body.
    const businessProcedureHint = typeof H.detectBusinessProcedureHint === "function"
      ? H.detectBusinessProcedureHint() : "";
    // Cổng ĐKKD qua mạng (dangkyquamang) cũng dùng chung domain/URL cho mọi loại hình doanh nghiệp.
    // Hint chỉ nói "đang ở cổng doanh nghiệp, bước nào" để popup không giữ nhầm thủ tục hộ kinh doanh.
    const enterpriseProcedureHint = typeof H.detectEnterpriseProcedureHint === "function"
      ? H.detectEnterpriseProcedureHint() : "";
    // Loại hình đọc từ chính hồ sơ đang mở ("Loại hình doanh nghiệp: Công ty cổ phần") — thứ duy
    // nhất phân biệt được CTCP với TNHH/DNTN/hợp danh trên cùng domain.
    const enterpriseEntityLabel = typeof H.detectEnterpriseEntityLabel === "function"
      ? H.detectEnterpriseEntityLabel() : "";
    return {
      url: location.href,
      title: document.title || "",
      headings,
      visibleHeadings,
      bodyText,
      pageProcedureCodes,
      businessProcedureHint,
      enterpriseProcedureHint,
      enterpriseEntityLabel,
    };
  }

  // Danh tính tài khoản VNeID đang đăng nhập TRÊN CỔNG (để gắn consent theo người + thủ tục).
  // CHỈ quét trong VÙNG TÀI KHOẢN (neo theo link định danh / #account_name) — KHÔNG quét cả trang, vì
  // biểu mẫu cũng có số định danh của NGƯỜI NỘP (vd 036192014693) sẽ bị vớ nhầm. Đọc không ra → trả
  // {cccd:null} → popup rơi về fallback "mã phiên + thủ tục". Không bao giờ throw.
  function extractPortalPrincipal() {
    const CCCD_RE = /(?<!\d)\d{12}(?!\d)/; // số định danh = đúng 12 chữ số (điện thoại 10 số không dính)
    let cccd = null;
    let name = null;
    try {
      // moj (dichvucongnganhtuphap.moj.gov.vn): drawer tài khoản có link "thong-tin-dinh-danh"/"ho-so-ca-nhan".
      // Neo vào link rồi leo lên ancestor GẦN NHẤT có <h3> (khối hồ sơ: tên + CCCD) — không leo tới body.
      const idLink = document.querySelector(
        'a[href*="thong-tin-dinh-danh"], a[href*="ho-so-ca-nhan"], a[href*="thong-tin-tai-khoan"]'
      );
      if (idLink) {
        let scope = idLink.parentElement;
        let hops = 0;
        while (scope && hops < 8 && !scope.querySelector("h3")) { scope = scope.parentElement; hops++; }
        if (scope) {
          const txt = String(scope.innerText || scope.textContent || "");
          const m = txt.match(CCCD_RE);
          if (m) cccd = m[0];
          const h3 = scope.querySelector("h3");
          if (h3) {
            const t = String(h3.innerText || h3.textContent || "").replace(/\s+/g, " ").trim();
            if (t && !/\d{6,}/.test(t)) name = t; // <h3> phải là tên, không phải dãy số
          }
        }
      }
      // Angular (Lâm Đồng/Lai Châu…): #account_name CHỈ có tên (không CCCD) → dùng cho bằng chứng, gate rơi phiên.
      if (!name) {
        const el = document.querySelector("#account_name");
        if (el) {
          const t = String(el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
          if (t && !/\d{6,}/.test(t)) name = t;
        }
      }
    } catch (e) {
      /* cổng lạ / DOM đổi → trả null, không chặn luồng */
    }
    return { cccd: cccd || null, name: name || null, host: location.hostname };
  }

  function foldedNodeText(el) {
    return foldChoiceText(nodeText(el));
  }

  function textContainsAll(el, snippets) {
    const text = foldedNodeText(el);
    return snippets.every((snippet) => text.includes(snippet));
  }

  function findButtonByText(root, labels) {
    const wants = labels.map((label) => foldChoiceText(label));
    return Array.from(root.querySelectorAll("button")).find((button) => {
      if (!isVisible(button)) return false;
      const text = foldedNodeText(button);
      return wants.some((want) => text === want || text.includes(want));
    }) || null;
  }

  function findButtonsByText(root, labels) {
    const wants = labels.map((label) => foldChoiceText(label));
    return Array.from(root.querySelectorAll("button")).filter((button) => {
      if (!isVisible(button) || button.disabled) return false;
      const text = foldedNodeText(button);
      return wants.some((want) => text === want || text.includes(want));
    });
  }

  function shortText(value, max = 240) {
    const text = String(value || "").replace(/\s+/g, " ").trim();
    return text.length > max ? text.slice(0, max) + "..." : text;
  }

  function describeElementForLog(el) {
    if (!el) return null;
    const rect = el.getBoundingClientRect?.();
    return {
      tag: el.tagName,
      text: shortText(nodeText(el), 160),
      disabled: !!el.disabled,
      visible: isVisible(el),
      className: shortText(el.className, 160),
      id: el.id || "",
      name: el.getAttribute?.("name") || "",
      rect: rect ? {
        x: Math.round(rect.x),
        y: Math.round(rect.y),
        w: Math.round(rect.width),
        h: Math.round(rect.height),
      } : null,
      html: shortText(el.outerHTML, 500),
    };
  }

  function describeAttachmentRowForLog(row) {
    if (!row) return null;
    const cells = Array.from(row.cells || []);
    return {
      componentName: shortText(attachmentComponentName(row), 240),
      attachedFile: shortText(rowAttachedFileName(row), 160),
      rowText: shortText(nodeText(row), 500),
      cellCount: cells.length,
      cells: cells.map((cell, index) => ({
        index,
        visible: isVisible(cell),
        text: shortText(nodeText(cell), 220),
        buttons: findButtonsByText(cell, ["Chọn tệp đính kèm", "Chọn tệp"]).map(describeElementForLog),
      })),
    };
  }

  function visibleDialogSnapshot() {
    return Array.from(document.querySelectorAll("[role='dialog']")).map((dialog, index) => ({
      index,
      visible: isVisible(dialog),
      state: dialog.getAttribute("data-state") || "",
      text: shortText(nodeText(dialog), 500),
    }));
  }

  function attachDebug(label, data = {}) {
    console.log(`[AutoFill-AttachPlan][debug] ${label}`, data);
  }

  function findDialogByText(label) {
    const want = foldChoiceText(label);
    return Array.from(document.querySelectorAll("[role='dialog']")).find((dialog) =>
      foldedNodeText(dialog).includes(want)
    ) || null;
  }

  function findDialogsByText(label) {
    const want = foldChoiceText(label);
    return Array.from(document.querySelectorAll("[role='dialog']")).filter((dialog) =>
      foldedNodeText(dialog).includes(want)
    );
  }

  function findLatestDialogByText(label) {
    const dialogs = findDialogsByText(label).filter(isVisible);
    return dialogs[dialogs.length - 1] || null;
  }

  const WALLET_DIALOG_TITLE = "Danh sách tài liệu điện tử";

  function visibleWalletDialogs() {
    return findDialogsByText(WALLET_DIALOG_TITLE).filter(isVisible);
  }

  // Modal ví tài liệu MỚI hiện ra so với `before` — thứ duy nhất chứng minh cú click của TA đã
  // mở được modal. "Có modal mang tiêu đề đó" là KHÔNG đủ: cổng vừa lỗi thì modal của tệp trước
  // có thể chưa kịp đóng, và ta sẽ thao tác trên đúng cái modal cũ đó — nút "Thêm vào ví" còn
  // disabled từ lần tải hỏng, ô Tên tài liệu còn tên cũ → tệp lành cũng chờ hết hạn rồi báo hỏng.
  //
  // So theo NODE nhưng chỉ tính node ĐANG HIỆN: Radix giữ modal trong DOM với data-state
  // ="closed" rồi dùng lại chính node đó khi mở. Đóng đúng cách → lúc chụp mốc nó vô hình →
  // mở lại vẫn được nhận là mới.
  function findNewWalletDialog(before) {
    const dialogs = visibleWalletDialogs();
    for (let index = dialogs.length - 1; index >= 0; index--) {
      if (!before.has(dialogs[index])) return dialogs[index];
    }
    return null;
  }

  function findCopyCertificationAttachmentRow() {
    const rows = Array.from(document.querySelectorAll("tr"));
    const matched = rows.find((row) =>
      textContainsAll(row, COPY_CERT_ATTACHMENT_SNIPPETS) &&
      (findAttachmentFileInput(row) || findAttachmentChooseButton(row))
    );
    if (matched) return matched;

    const button = findButtonByText(document, ["Chọn tệp đính kèm", "Chọn tệp"]);
    return button?.closest?.("tr") || null;
  }

  function isAddAttachmentRow(row) {
    return !!findButtonByText(row, ["Thêm thành phần hồ sơ"]);
  }

  function attachmentComponentName(row) {
    if (!row) return "";
    const cells = Array.from(row.cells || []);
    const cell = cells[1] || cells[0] || row;
    const clone = cell.cloneNode(true);
    clone.querySelectorAll("button, svg, input, textarea, select").forEach((node) => node.remove());
    const text = nodeText(clone)
      .replace(/\bBắt buộc\b/gi, "")
      .replace(/^Tên Hồ Sơ:\s*/i, "")
      .replace(/\s+/g, " ")
      .trim();
    if (text) return text;
    const input = findComponentNameInput(row);
    return String(input?.value || "").trim();
  }

  function hasAttachmentChooseControl(row) {
    return !!(
      findAttachmentChooseButton(row) ||
      findAttachmentFileInput(row)
    );
  }

  // Cổng tư pháp thay hẳn nút "Chọn tệp đính kèm" bằng chip tên tệp khi dòng đã có tệp (không còn ô
  // chọn tệp nào). Dòng đó vẫn là dòng thành phần hồ sơ: bỏ nó thì đính kèm lại không nhận ra tệp đã
  // có và đếm dòng theo STT bị lệch. Chỉ nhận dòng dữ liệu (td) trong bảng có tiêu đề cột thành phần
  // hồ sơ để không vơ bảng khác.
  function isFilledComponentTableRow(row, componentTables = new Map()) {
    if (row?.cells?.[0]?.tagName !== "TD") return false;
    const table = row.closest?.("table");
    if (!table) return false;
    if (!componentTables.has(table)) {
      componentTables.set(table, textContainsAll(table, ["ten thanh phan ho so", "dinh kem tep tin"]));
    }
    return componentTables.get(table) && rowHasAttachedFile(row);
  }

  function findAttachmentCandidateRows() {
    const componentTables = new Map();
    return Array.from(document.querySelectorAll("tr")).filter((row) => {
      if (isAddAttachmentRow(row)) return false;
      return hasAttachmentChooseControl(row) || isFilledComponentTableRow(row, componentTables);
    });
  }

  function findAttachmentRows() {
    return findAttachmentCandidateRows().filter((row) => !!attachmentComponentName(row));
  }

  function componentTextMatches(row, componentName) {
    if (!row) return false;
    if (textContainsAll(row, COPY_CERT_ATTACHMENT_SNIPPETS)) return textContainsAll({ textContent: componentName }, COPY_CERT_ATTACHMENT_SNIPPETS);
    const rowText = foldChoiceText(attachmentComponentName(row));
    const want = foldChoiceText(componentName || "");
    if (!rowText || !want) return false;
    return rowText === want || rowText.includes(want) || want.includes(rowText);
  }

  function findAttachmentRowByComponent(componentName, componentIndex) {
    const rows = findAttachmentRows();
    if (componentIndex && rows[componentIndex - 1]) {
      const indexed = rows[componentIndex - 1];
      if (componentTextMatches(indexed, componentName) || textContainsAll(indexed, COPY_CERT_ATTACHMENT_SNIPPETS)) {
        return indexed;
      }
    }
    if (foldChoiceText(componentName || "").includes("ban chinh giay to")) {
      return findCopyCertificationAttachmentRow();
    }
    return rows.find((row) => componentTextMatches(row, componentName)) || null;
  }

  function collectAttachmentContext() {
    const dvcqgRows = dvcqgAttachmentRows();
    if (dvcqgRows.length) {
      return {
        components: dvcqgRows.map((row, index) => ({
          index: index + 1,
          componentName: dvcqgRowName(row),
          required: false,
          hasFile: !!dvcqgRowFileText(row),
        })),
      };
    }
    return {
      components: findAttachmentRows().map((row, index) => ({
        index: index + 1,
        componentName: attachmentComponentName(row),
        required: foldedNodeText(row).includes("bat buoc"),
        hasFile: !!nodeText(row.cells?.[2] || "").trim(),
      })),
    };
  }

  function fileExtension(name) {
    const match = String(name || "").match(/(\.[^.\s]+)$/);
    return match ? match[1] : "";
  }

  // Cài đặt THEO TÀI KHOẢN "đổi tên tệp theo loại giấy tờ khi đính kèm": popup/trang Cài đặt chép từ BE
  // vào storage (khoá phải trùng chữ với api/account-settings.js). Thiếu bản sao = BẬT, đúng hành vi cũ.
  const ACCOUNT_SETTINGS_KEY = "autofill_account_settings";
  let renameAttachmentFiles = true;
  function applyAccountSettings(value) {
    renameAttachmentFiles = !(value && typeof value === "object" && value.renameAttachmentFiles === false);
  }
  const accountSettingsReady = new Promise((resolve) => {
    try {
      chrome.storage.local.get([ACCOUNT_SETTINGS_KEY], (res) => {
        if (!chrome.runtime.lastError) applyAccountSettings(res?.[ACCOUNT_SETTINGS_KEY]);
        resolve();
      });
      chrome.storage.onChanged.addListener((changes, area) => {
        if (area === "local" && changes[ACCOUNT_SETTINGS_KEY]) {
          applyAccountSettings(changes[ACCOUNT_SETTINGS_KEY].newValue);
        }
      });
    } catch (_) { resolve(); }
  });

  // Tắt đổi tên: nhiều tệp gốc trùng tên (ảnh điện thoại cùng tên "image.jpg") mà tải lên y nguyên thì
  // bước "đã có trong hồ sơ" coi tệp sau là tệp trước → bỏ sót. Tên thuộc về tệp ĐẦU TIÊN giữ nó
  // (nhận theo nội dung), tệp khác cùng tên được thêm số " 2", " 3"… — cùng một tệp luôn ra cùng tên
  // nên đính lại/hậu kiểm vẫn khớp.
  const originalUploadNameOwners = new Map();
  function payloadContentKey(payload) {
    const dataUrl = String(payload?.dataUrl || "");
    const mid = Math.floor(dataUrl.length / 2);
    return `${dataUrl.length}:${dataUrl.slice(mid, mid + 64)}:${dataUrl.slice(-64)}`;
  }
  function uniqueOriginalFileName(payload, ext) {
    const base = attachmentDocumentName(payload);
    const owner = payloadContentKey(payload);
    for (let n = 1; ; n++) {
      const suffix = n === 1 ? "" : ` ${n}`;
      const name = base.slice(0, 50 - suffix.length).trim() + suffix;
      const key = foldChoiceText(name);
      const current = originalUploadNameOwners.get(key);
      if (!current || current === owner) {
        originalUploadNameOwners.set(key, owner);
        return name + ext;
      }
    }
  }

  // forceRename: tệp ẢO (virtualCopy, cùng byte với tệp thật) phải giữ tên riêng dù tắt đổi tên.
  function safeAttachmentFileName(payload, documentName, { forceRename = false } = {}) {
    const ext = fileExtension(payload?.name);
    if (!renameAttachmentFiles && !forceRename) return uniqueOriginalFileName(payload, ext);
    let base = String(documentName || "").trim() || attachmentDocumentName(payload);
    // documentName có thể ĐÃ kèm đuôi (vd "…đất.pdf") → bỏ đuôi trùng để KHÔNG thành "…đất.pdf.pdf".
    if (ext && base.toLowerCase().endsWith(ext.toLowerCase())) base = base.slice(0, -ext.length);
    // Ngoặc kép / ký tự cấm trong tên tệp (vd Bằng "Tổ quốc ghi công") → cổng hiện "%22" và không nhận tệp.
    base = base.replace(/["“”]/g, "").replace(/[\\/:*?<>|\u0000-\u001f]+/g, " ").replace(/\s+/g, " ").trim()
      || attachmentDocumentName(payload);
    return base + ext;
  }

  // Nhiều tệp cùng lên MỘT ô (fixed-slot, HkdOnline) mà cùng loại giấy thì cùng tên → đánh số " 2", " 3"…
  // để cổng và cán bộ phân biệt được. Tắt đổi tên thì uniqueOriginalFileName đã tự tách tên theo nội dung.
  function dataUrlFilesForBatch(entries) {
    const seen = new Map();
    return entries.map(({ payload, documentName }) => {
      let name = String(documentName || "").trim();
      if (renameAttachmentFiles && name) {
        name = name.replace(/\.[a-z0-9]{2,5}$/i, "");
        const key = foldChoiceText(name);
        const count = (seen.get(key) || 0) + 1;
        seen.set(key, count);
        if (count > 1) name = `${name} ${count}`;
      }
      return dataUrlToFile(payload, name);
    });
  }

  // File dựng ra → payload nguồn của nó (chống trùng khi đính kèm lại, xem rememberUploadedFiles).
  const ATTACH_FILE_SOURCE = new WeakMap();

  function dataUrlToFile(payload, documentName = "", nameOptions = {}) {
    const dataUrl = String(payload?.dataUrl || "");
    const comma = dataUrl.indexOf(",");
    if (comma < 0) throw new Error(`File ${payload?.name || ""} không có dataUrl hợp lệ.`);
    const meta = dataUrl.slice(0, comma);
    const b64 = dataUrl.slice(comma + 1);
    const mime = (/^data:([^;,]+)/.exec(meta)?.[1]) || payload?.type || "application/octet-stream";
    const binary = atob(b64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    const file = new File([bytes], safeAttachmentFileName(payload, documentName, nameOptions), {
      type: mime,
      lastModified: Date.now(),
    });
    ATTACH_FILE_SOURCE.set(file, payload);
    return file;
  }

  // normalize NFC: tên tệp tạo trên macOS ở dạng NFD (chữ + dấu tách rời) → dấu bị coi là ký tự lạ,
  // thành "uy quye n thie t". Dựng sẵn dấu trước khi lọc ký tự.
  function attachmentDocumentName(file) {
    const raw = String(file?.name || "tai-lieu")
      .normalize("NFC")
      .replace(/\.[^.]+$/, "")
      .replace(/[^\p{L}\p{N}_\-\s]+/gu, " ")
      .replace(/\s+/g, " ")
      .trim();
    return (raw || "tai-lieu").slice(0, 50);
  }

  // Ô "Tên tài liệu" của Ví cá nhân / Danh sách tài liệu điện tử (cổng Đà Nẵng). Thực nghiệm: DẤU CÁCH và
  // CHỮ TIẾNG VIỆT CÓ DẤU đều được chấp nhận — chỉ DẤU CHẤM (kể cả đuôi ".pdf") mới gây "Tên tài liệu không
  // hợp lệ". → GIỮ nguyên chữ (kể cả có dấu), số, dấu cách, "_", "-"; chỉ bỏ đuôi file + loại dấu chấm và
  // ký tự lạ khác. KHÔNG fold dấu, KHÔNG đổi dấu cách thành "_".
  function walletSafeDocumentName(name) {
    const s = String(name || "")
      .normalize("NFC")                         // tên NFD (macOS) → dấu không bị lọc mất, xem attachmentDocumentName
      .replace(/\.[^.\s]+$/, "")               // bỏ đuôi file (.pdf, .jpg…)
      .replace(/[^\p{L}\p{N}_\-\s]+/gu, " ")   // giữ chữ (mọi ngôn ngữ), số, _, -, dấu cách; bỏ dấu chấm & ký tự khác
      .replace(/\s+/g, " ")
      .trim();
    return s.slice(0, 100) || "Tài liệu";
  }

  function setFilesOnInput(input, files, options = {}) {
    if (!input || !files.length) return false;
    if (files.length > 1 && options.allowMultiple !== false) {
      input.multiple = true;
      input.setAttribute("multiple", "");
    }
    const dt = new DataTransfer();
    files.forEach((file) => dt.items.add(file));
    const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "files");
    if (desc?.set) desc.set.call(input, dt.files);
    else input.files = dt.files;
    // Một số form (vd Hỗ trợ mai táng) đọc xong sẽ RESET input.files về rỗng để cho phép
    // chọn lại cùng file → check sau dispatch sẽ thành false-negative. Chốt kết quả gán ở đây.
    const assigned = !!(input.files && input.files.length === files.length);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    input.dispatchEvent(new Event("blur", { bubbles: true }));
    if (options.assumeConsumed) return assigned;
    return input.files && input.files.length === files.length;
  }

  function markAttachmentResult(target, ok) {
    injectAutofillStyles();
    if (ok) markFilled(target);
    else markUnfilled(target);
  }

  async function attachFilesToInput(input, payloadFiles, markTarget, method) {
    const files = payloadFiles.map(dataUrlToFile);
    const ok = setFilesOnInput(input, files);
    await sleep(500);
    markAttachmentResult(markTarget || input?.parentElement || input, ok);
    if (!ok) {
      return {
        error: `Không gắn được file vào input đính kèm (${method}).`,
        attached: 0,
        fileNames: files.map((file) => file.name),
      };
    }
    return {
      ok: true,
      method,
      attached: files.length,
      fileNames: files.map((file) => file.name),
    };
  }

  function findWalletUploadDoneButton(dialog) {
    return Array.from(dialog.querySelectorAll("button")).find((button) => {
      if (!isVisible(button) || button.disabled) return false;
      const text = foldedNodeText(button);
      if (
        text.includes("chon lai") ||
        text.includes("tai len tu thiet bi") ||
        text.includes("tao tep") ||
        text.includes("ky so") ||
        text.includes("quay lai")
      ) {
        return false;
      }
      return (
        text.includes("them vao vi") ||
        text.includes("tai len & chon") ||
        text.includes("tai len va chon") ||
        text === "chon"
      );
    }) || null;
  }

  async function ensureWalletDocumentName(dialog, documentName) {
    const input = await waitFor(() => dialog.querySelector('input[name="documentName"]'), 4000, 100);
    if (!input) return false;
    // Ô này chỉ nhận [chữ cái, số, _, -] → phải làm sạch (bỏ đuôi file, khoảng trắng, dấu). Fallback cũ
    // "Tài liệu chứng thực" có dấu cách nên cũng không hợp lệ → dùng walletSafeDocumentName.
    const safeName = walletSafeDocumentName(documentName);
    setNativeValue(input, safeName, { typing: true, commit: true });
    await sleep(150);
    return true;
  }

  // `uploadFailed` (tuỳ chọn): cổng vừa hiện đúng toast "…thất bại" → thoát chờ NGAY (newPortalUploadFailure).
  async function waitForUploadCompletion(dialog, previousText, uploadFailed = null) {
    const completed = await waitFor(() => {
      if (uploadFailed?.()) return true; // thoát chờ; kết luận vẫn do bước kiểm tên tệp trên dòng
      const doneButton = findWalletUploadDoneButton(dialog);
      if (!doneButton) return true;
      if (!document.documentElement.contains(dialog)) return true;
      const text = foldedNodeText(doneButton);
      return !text.includes("dang tai len") && !doneButton.disabled && text !== previousText;
    }, 6000, 150);
    return !!completed;
  }

  async function waitForWalletDialogClosed(dialog, uploadFailed = null) {
    const closed = await waitFor(() =>
      !!uploadFailed?.() ||
      !document.documentElement.contains(dialog) ||
      dialog.getAttribute("data-state") === "closed" ||
      !isVisible(dialog),
      2500,
      100
    );
    return !!closed;
  }

  function findLatestDialog() {
    const dialogs = Array.from(document.querySelectorAll("[role='dialog']")).filter(isVisible);
    return dialogs[dialogs.length - 1] || null;
  }

  function findDialogCloseButton(dialog) {
    return Array.from(dialog.querySelectorAll("button")).find((button) => {
      const text = foldedNodeText(button);
      return text === "close" || text.includes("close") || text === "x" || !!button.querySelector("svg.lucide-x");
    }) || null;
  }

  async function closeDocumentWalletDialogs() {
    const dialogs = findDialogsByText("Danh sách tài liệu điện tử").filter(isVisible);
    for (const dialog of dialogs.reverse()) {
      const closeButton = findDialogCloseButton(dialog);
      if (closeButton) closeButton.click();
      else document.dispatchEvent(new KeyboardEvent("keydown", { bubbles: true, key: "Escape" }));
      await sleep(250);
    }
    const closed = await waitFor(() => !findLatestDialogByText("Danh sách tài liệu điện tử"), 3000, 100);
    return !!closed;
  }

  // ── Ví cá nhân của cổng Bộ Tư pháp: lấy giấy tờ đã ký số (nguồn "Cổng DVC" của panel) ──
  // Bản chép theo nghĩa từ tro-ly-nguoi-dan-extension/content/attach-core.js (listWalletDocuments,
  // pickExistingWalletDocument) — sửa logic ở một bên thì kiểm bên kia.
  // API danh sách chỉ trả cho token đăng nhập của cổng — extension không đọc token: mở hộp thoại ví của dòng hồ sơ để
  // TRANG tự gọi, content/moj-upload-watch-main.js (MAIN world) chuyển phần dữ liệu trả về qua sự kiện dưới. Mỗi trang
  // 10 tệp, mới nhất trước → bấm "Sau" tới khi đủ số cần.
  const WALLET_LIST_EVENT = "__HCC_MOJ_WALLET_LIST__";
  const WALLET_TAB_LABELS = { uploaded: "Tài liệu tải lên", issued: "Tài liệu được cấp" };

  // Nút "Close" mặc định của Radix trong hộp thoại này bị ẩn và bấm không đóng → bấm nút X ở tiêu đề trước.
  async function closeWalletListDialog() {
    for (const dialog of findDialogsByText(WALLET_DIALOG_TITLE).filter(isVisible)) {
      Array.from(dialog.querySelectorAll("button")).filter((b) => isVisible(b) && b.querySelector("svg.lucide-x"))
        .forEach((b) => b.click());
    }
    if (await waitFor(() => !findLatestDialogByText(WALLET_DIALOG_TITLE), 1500, 100)) return;
    await closeDocumentWalletDialogs();
  }

  function walletTabButton(dialog, tab) {
    return findButtonByText(dialog, [WALLET_TAB_LABELS[tab] || WALLET_TAB_LABELS.uploaded]);
  }

  // Đọc tối đa `limit` tệp mới nhất của từng mục (tải lên trước, được cấp sau). Mục được cấp không trả danh sách thì
  // chỉ trả mục tải lên.
  async function listWalletDocuments(limit) {
    const want = Math.max(1, Math.min(Number(limit) || 20, 50));
    const pages = { uploaded: new Map(), issued: new Map() };
    const total = { uploaded: 0, issued: 0 };
    let origin = "";
    const onList = (event) => {
      try {
        const data = JSON.parse(event.detail || "{}");
        if (!data || !Array.isArray(data.items) || data.keyword) return;
        const tab = data.tab === "issued" ? "issued" : "uploaded";
        pages[tab].set(Number(data.page) || 1, data.items);
        origin = data.origin || origin;
        total[tab] = Number(data.total) || total[tab];
      } catch (_) { /* sự kiện lạ */ }
    };
    const collected = (tab) => Array.from(pages[tab].values()).reduce((n, items) => n + items.length, 0);
    document.addEventListener(WALLET_LIST_EVENT, onList);
    try {
      const row = findCopyCertificationAttachmentRow();
      if (!row) return { ok: false, error: "attachment-row-not-found" };
      const opened = await openDocumentWalletForRow(row, {});
      if (opened?.error) return { ok: false, error: opened.code || "wallet-modal-not-opened" };
      const readTab = async (tab, timeout) => {
        if (!(await waitFor(() => pages[tab].has(1), timeout, 150))) return false;
        let page = 1;
        while (collected(tab) < want && collected(tab) < total[tab]) {
          const next = Array.from(opened.dialog.querySelectorAll("button"))
            .find((b) => isVisible(b) && !b.disabled && foldedNodeText(b) === "sau");
          if (!next) break;
          next.click();
          page += 1;
          if (!(await waitFor(() => pages[tab].has(page), 6000, 150))) break;
        }
        return true;
      };
      if (!(await readTab("uploaded", 8000))) return { ok: false, error: "wallet-list-timeout" };
      const button = walletTabButton(opened.dialog, "issued");
      if (button) {
        button.click();
        await readTab("issued", 6000);
      }
      const items = ["uploaded", "issued"].flatMap((tab) =>
        Array.from(pages[tab].keys()).sort((a, b) => a - b).flatMap((p) => pages[tab].get(p)).slice(0, want)
          .map((item) => ({ ...item, tab })));
      return { ok: true, origin, total: total.uploaded + total.issued, items };
    } finally {
      document.removeEventListener(WALLET_LIST_EVENT, onList);
      await closeWalletListDialog();
    }
  }

  // Đính giấy có sẵn trong ví bằng nút "Chọn" của đúng dòng (mục kế hoạch có walletPick). Cổng chỉ tính "dùng lại giấy
  // tờ" khi chọn từ ví. Ví có thể hàng nghìn tệp, nhiều tệp trùng tên → tìm theo ô "Tìm kiếm tài liệu" rồi khớp ĐÚNG id
  // qua danh sách API trả về (thứ tự dòng bảng = thứ tự danh sách). Không nghe được danh sách mới khớp theo tên dòng.
  function walletTableRows(dialog) {
    return Array.from(dialog.querySelectorAll("tbody tr")).filter((tr) => tr.cells?.length > 1);
  }

  function walletRowName(tr) {
    return String(tr.cells[0]?.querySelector("span")?.textContent || "").trim();
  }

  function walletRowChooseButton(tr) {
    return Array.from(tr.querySelectorAll("button")).find((b) => isVisible(b) && !b.disabled && foldedNodeText(b) === "chon")
      || null;
  }

  async function pickExistingWalletDocument(dialog, pick) {
    const wantName = String(pick?.name || "").trim();
    const wantId = String(pick?.id || "");
    const tab = pick?.tab === "issued" ? "issued" : "uploaded";
    let latest = null;
    const onList = (event) => {
      try {
        const data = JSON.parse(event.detail || "{}");
        if (data && Array.isArray(data.items) && (data.tab === "issued" ? "issued" : "uploaded") === tab) latest = data;
      } catch (_) { /* sự kiện lạ */ }
    };
    const findRow = () => {
      const rows = walletTableRows(dialog);
      if (latest) {
        const index = latest.items.findIndex((item) => String(item?.id || "") === wantId);
        const row = index >= 0 ? rows[index] : null;
        return row && attachmentKeyEquals(walletRowName(row), latest.items[index].name) ? row : null;
      }
      return rows.find((row) => attachmentKeyEquals(walletRowName(row), wantName)) || null;
    };
    const settle = async (timeout) => {
      await waitFor(() => latest, timeout, 120);
      await sleep(250); // bảng dựng lại sau khi danh sách về
    };
    document.addEventListener(WALLET_LIST_EVENT, onList);
    try {
      const tabButton = walletTabButton(dialog, tab);
      if (tabButton) {
        latest = null;
        tabButton.click();
        await settle(4000);
      }
      // Chưa nghe được danh sách sau khi đổi tab (tab đang mở sẵn thì cổng không gọi lại) → chưa khớp theo tên vội:
      // tìm kiếm để có danh sách mang id, tránh chọn nhầm tệp trùng tên.
      let row = latest ? findRow() : null;
      const keyword = dialog.querySelector('input[name="keyword"]');
      if (!row && keyword && wantName) {
        latest = null;
        setNativeValue(keyword, wantName, { typing: true, commit: true });
        await sleep(150);
        const submit = Array.from(dialog.querySelectorAll('button[type="submit"]')).find(isVisible)
          || findButtonByText(dialog, ["Tìm kiếm"]);
        if (submit) submit.click();
        else keyword.form?.requestSubmit?.();
        await settle(6000);
        row = findRow();
        // Nhiều tệp trùng tên quá một trang kết quả → lật thêm vài trang.
        for (let page = 2; !row && latest && page <= 5; page++) {
          const next = Array.from(dialog.querySelectorAll("button"))
            .find((b) => isVisible(b) && !b.disabled && foldedNodeText(b) === "sau");
          if (!next) break;
          latest = null;
          next.click();
          await settle(6000);
          row = findRow();
        }
      }
      const button = row ? walletRowChooseButton(row) : null;
      attachDebug("wallet pick", { tab, wantName, found: !!row, button: !!button, listed: latest?.items?.length ?? null });
      if (!button) return { code: "wallet-pick-not-found", error: `Không tìm thấy "${wantName}" trong Ví cá nhân.` };
      button.click(); // một lần: clickLikeUser bắn thêm click thứ hai
      return { ok: true };
    } finally {
      document.removeEventListener(WALLET_LIST_EVENT, onList);
    }
  }

  function walletDeviceUploadState(previousDialog) {
    // React có thể thay toàn bộ node Radix dialog khi chuyển từ danh sách ví sang form upload.
    // Luôn đọc lại modal đang sống; không giữ cứng node trước khi click.
    const liveDialog = findLatestDialogByText("Danh sách tài liệu điện tử") ||
      (previousDialog && document.documentElement.contains(previousDialog) && isVisible(previousDialog)
        ? previousDialog
        : findLatestDialog());
    if (!liveDialog) return { dialog: null, input: null };
    const input = liveDialog.querySelector("#upload-container input[type='file']") ||
      liveDialog.querySelector("input[type='file']");
    return { dialog: liveDialog, input };
  }

  async function openWalletDeviceUpload(previousDialog) {
    let lastButton = null;
    for (let attempt = 0; attempt < 2; attempt++) {
      const initial = walletDeviceUploadState(previousDialog);
      if (initial.input) return { ...initial, button: lastButton };
      const liveDialog = initial.dialog;
      if (!liveDialog) break;

      const button = findButtonByText(liveDialog, ["Tải lên từ thiết bị"]);
      if (!button || button.disabled || button.getAttribute("aria-disabled") === "true") break;
      lastButton = button;
      button.scrollIntoView?.({ block: "center", inline: "center" });
      button.focus?.();
      button.click();

      const opened = await waitFor(() => {
        const state = walletDeviceUploadState(liveDialog);
        return state.input ? state : null;
      }, attempt === 0 ? 2500 : 4000, 100);
      if (opened) return { ...opened, button };
      await sleep(attempt === 0 ? 300 : 0);
    }

    const finalState = walletDeviceUploadState(previousDialog);
    return { ...finalState, button: lastButton };
  }

  function findComponentNameInput(root) {
    const controls = Array.from(root.querySelectorAll("input:not([type='hidden']):not([type='file']), textarea"))
      .filter((el) => isVisible(el) && !el.disabled && el.getAttribute("name") !== "documentName");
    const preferred = controls.find((el) => {
      const box = el.closest(".space-y-2, .form-group, label, div") || el.parentElement || el;
      const text = foldChoiceText(
        [
          el.getAttribute("name"),
          el.getAttribute("placeholder"),
          el.getAttribute("aria-label"),
          nodeText(box),
        ].filter(Boolean).join(" ")
      );
      return text.includes("thanh phan") || text.includes("ten ho so") || text.includes("ten tai lieu");
    });
    return preferred || controls[0] || null;
  }

  function findComponentNameInputs(root) {
    return Array.from(root.querySelectorAll("input:not([type='hidden']):not([type='file']), textarea"))
      .filter((el) => !el.disabled && el.getAttribute("name") !== "documentName");
  }

  async function fillAttachmentComponentName(row, componentName) {
    const inputs = findComponentNameInputs(row);
    if (!inputs.length) return false;
    for (const input of inputs) {
      setNativeValue(input, componentName, { typing: true, commit: true });
    }
    await sleep(250);
    return true;
  }

  function findReusableBlankAttachmentRow() {
    return findAttachmentCandidateRows().find((row) =>
      !attachmentComponentName(row) && findComponentNameInput(row)
    ) || null;
  }

  function componentNameForAppendedFile(planItem = {}, payloadFile = {}) {
    const componentName = String(planItem.componentName || "").trim();
    if (componentName && !isCopyCertificationDefaultComponentName(componentName)) return componentName;
    return String(planItem.detectedType || planItem.documentName || attachmentDocumentName(payloadFile) || "Tài liệu chứng thực").trim();
  }

  function isCopyCertificationDefaultComponentName(value) {
    return foldChoiceText(value || "").includes("ban chinh giay to");
  }

  function rowAttachedFileName(row) {
    if (!row) return "";
    const cells = Array.from(row?.cells || []);
    const attachCell = cells[2] || row;
    if (!attachCell) return "";
    const clone = attachCell.cloneNode(true);
    clone.querySelectorAll("button, svg, input, textarea, select").forEach((node) => node.remove());
    const text = nodeText(clone);
    if (!text || foldChoiceText(text).includes("chon tep")) return "";
    return text;
  }

  function rowHasAttachedFile(row) {
    return !!rowAttachedFileName(row);
  }

  function liveAttachmentRowForVerification(row, planItem = {}) {
    if (row && document.documentElement.contains(row)) return row;
    const componentName = planItem?.componentName || "";
    const componentIndex = planItem?.componentIndex || null;
    return findAttachmentRowByComponent(componentName, componentIndex) ||
      (Number(componentIndex) === 1 ? findCopyCertificationAttachmentRow() : null) ||
      null;
  }

  /** Lý do THẬT từ cổng (toast/alert), vd "Upload thất bại (File Service): Upload failed: 500".
   *  Không có dòng này thì cán bộ chỉ thấy "cổng chưa ghi nhận" — đúng nhưng không đủ để biết
   *  nên thử lại hay báo quản trị cổng. Cắt 200 ký tự: toast dài thường là nội dung trang. */
  function readPortalUploadError() {
    const nodes = Array.from(document.querySelectorAll(
      '[role="alert"], [role="status"], [class*="toast" i], [class*="notification" i], [class*="snackbar" i]'
    )).filter((node) => isVisible(node));
    for (const node of nodes) {
      const text = String(node.innerText || node.textContent || "").replace(/\s+/g, " ").trim();
      if (!text || text.length > 300) continue;
      if (/that bai|failed|loi|error|500|502|503|504/.test(foldChoiceText(text))) return text.slice(0, 200);
    }
    return "";
  }

  // NGOẠI LỆ HẸP (đồng bộ bản Handfree) cho nguyên tắc "toast chỉ giải thích": đúng câu lỗi TẢI TỆP
  // của cổng mới được HOÃN tệp sớm. Không có nó, mỗi tệp hỏng chờ hết ~20s × 3 lượt trong khi cổng
  // đã báo hỏng ngay giây đầu. Tránh ba kiểu khai hỏng oan Handfree từng gặp:
  //   - khớp CỤM "thất bại" trên chữ CÓ DẤU, không khớp "lỗi"/mã HTTP trơn (readPortalUploadError
  //     thì lỏng — chỉ dùng soạn câu báo, KHÔNG dùng ở đây);
  //   - chỉ toast MỚI theo NỘI DUNG so với mốc chụp trước tệp này → toast tệp trước còn treo không cắt;
  //   - chỉ đóng đúng toast này (nút X), không đụng thông báo khác.
  // Hoãn sớm KHÔNG phải kết luận cuối: lượt sau bỏ qua dòng đã có tệp + bước soi lại bảng cuối cùng
  // vớt tệp cổng ghi nhận trễ → không mất, không đính trùng.
  // Hai câu cổng thật: "Upload thất bại (File Service): Upload failed: 500…" và
  // "Tải lên tài liệu thất bại, vui lòng thử lại".
  const UPLOAD_FAILURE_RE = /upload thất bại|upload failed|tải lên thất bại|tải lên tài liệu thất bại|tải tệp thất bại|không tải được (?:file|tệp)/i;

  function uploadFailureToastNodes() {
    return Array.from(document.querySelectorAll(
      '[role="alert"], [role="status"], [class*="toast" i], [class*="notification" i], [class*="snackbar" i]'
    )).filter((node) => isVisible(node)).map((node) => {
      const text = nodeText(node);
      if (!text || text.length > 300 || !UPLOAD_FAILURE_RE.test(text)) return null;
      return { node, text: text.slice(0, 200) };
    }).filter(Boolean);
  }

  /** Mốc chụp NGAY TRƯỚC khi đưa tệp vào ô tải — theo NỘI DUNG (React hay dựng lại node). */
  function snapshotUploadFailures() {
    return uploadFailureToastNodes().map((hit) => foldChoiceText(hit.text));
  }

  function newPortalUploadFailure(before = []) {
    const seen = new Set(before);
    for (const hit of uploadFailureToastNodes()) {
      if (!seen.has(foldChoiceText(hit.text))) return hit.text;
    }
    return "";
  }

  // Lưới thứ hai cạnh toast: mã HTTP của API tải tệp moj, do content/moj-upload-watch-main.js (MAIN
  // world) báo sang. Cổng có ca lỗi HTTP mà không hiện toast → không có lưới này thì phải chờ hết hạn.
  // Chỉ xét MÃ HTTP (khác 2xx hoặc 0 = lỗi mạng); không có script đó (trang mở trước khi cài) → không
  // có sự kiện nào, engine chạy y luồng cũ.
  const MOJ_FILE_API_EVENT = "__HCC_MOJ_FILE_API__";
  const mojFileApiFailures = [];
  let mojFileApiSeq = 0;
  document.addEventListener(MOJ_FILE_API_EVENT, (event) => {
    let detail = null;
    try { detail = JSON.parse(event.detail); } catch (_) { return; }
    if (!detail || detail.phase !== "end") return;
    mojFileApiSeq++;
    const status = Number(detail.status) || 0;
    if (status >= 200 && status < 300) return;
    mojFileApiFailures.push({ seq: mojFileApiSeq, path: String(detail.path || ""), status, message: String(detail.message || "") });
    if (mojFileApiFailures.length > 20) mojFileApiFailures.shift();
  });

  /** Mốc chụp NGAY TRƯỚC khi đưa tệp vào ô tải: chỉ lỗi API SAU mốc mới là của tệp này. */
  function mojFileApiMark() {
    return mojFileApiSeq;
  }

  function newMojFileApiFailure(mark = 0) {
    const hit = mojFileApiFailures.find((item) => item.seq > mark);
    if (!hit) return "";
    const code = hit.status ? `HTTP ${hit.status}` : "lỗi mạng";
    return `API ${hit.path} trả ${code}${hit.message ? `: ${hit.message}` : ""}`;
  }

  /** Đóng toast "…thất bại" (nút X) TRƯỚC khi sang tệp kế: toast này treo rất lâu, còn trên màn thì
   *  tệp kế (chưa đính) bị hiểu nhầm là hỏng, và tệp hỏng thật với CÙNG câu than không được nhận là
   *  lỗi mới. Không tìm thấy nút X → để nguyên; mốc so theo nội dung vẫn chặn đọc nhầm. */
  async function dismissUploadFailureToasts() {
    let clicked = 0;
    for (const { node } of uploadFailureToastNodes()) {
      // Nút X có thể nằm ở khung toast bao ngoài vùng chữ → leo lên tối đa 4 cấp tìm nút đóng.
      let box = node;
      let closeBtn = null;
      for (let depth = 0; box && depth < 5 && !closeBtn; depth++, box = box.parentElement) {
        closeBtn = Array.from(box.querySelectorAll("button, [role='button'], [aria-label]")).find((b) => {
          if (!isVisible(b)) return false;
          const label = foldChoiceText(`${b.getAttribute("aria-label") || ""} ${b.getAttribute("title") || ""}`);
          const text = nodeText(b);
          return label.includes("close") || label.includes("dong") || text === "×" || text === "x"
            || text === "✕" || b.hasAttribute("toast-close") || b.hasAttribute("data-close-button")
            || !!b.querySelector("svg.lucide-x");
        }) || null;
      }
      if (closeBtn) { clickLikeUser(closeBtn); clicked++; }
    }
    if (clicked) await waitFor(() => !uploadFailureToastNodes().length, 1500, 100);
    return clicked;
  }

  async function waitForPersistedAttachment(row, planItem = {}, previousName = "", timeout = 8000,
    uploadFailed = null) {
    // Modal đóng chỉ chứng minh thao tác click đã chạy. Cổng React có thể đóng modal nhưng request
    // lưu file thất bại; chỉ tên file xuất hiện thật trên dòng hồ sơ mới là hậu điều kiện thành công.
    // Cổng moj hay ĐƠ (block main thread) rất lâu sau "Thêm vào ví & Chọn": nới thời gian (freeze
    // có thể >12s) VÀ CHECK LẦN CUỐI sau khi hết đơ (Date.now vượt hạn ngay trong lúc đơ; thoát mà
    // không kiểm lại là bỏ sót đúng lúc dòng vừa gắn xong → báo "chưa ghi nhận" oan).
    const start = Date.now();
    const probe = () => {
      const liveRow = liveAttachmentRowForVerification(row, planItem);
      if (!liveRow) return null;
      const attachedName = rowAttachedFileName(liveRow);
      if (!attachedName || attachedName === previousName) return null;
      return { row: liveRow, fileName: attachedName };
    };
    while (Date.now() - start < timeout) {
      const hit = probe();
      if (hit) return hit;
      if (uploadFailed?.()) break; // vẫn probe lần cuối bên dưới: tên đã lên thì vẫn là thành công
      await sleep(150);
    }
    return probe(); // lần cuối: dòng có thể vừa cập nhật ngay khi cổng hết đơ
  }

  function attachmentTextKey(value) {
    return foldChoiceText(value || "")
      .replace(/\.(pdf|jpe?g|png|webp|xml|docx?|xlsx?|mp3|mp4|wav|mov)\b/g, "")
      .replace(/\s+/g, " ")
      .trim();
  }

  function attachmentKeyEquals(a, b) {
    const left = attachmentTextKey(a);
    const right = attachmentTextKey(b);
    return !!left && left === right;
  }

  function attachmentPlanLabels(planItem = {}, payloadFile = {}) {
    const componentName = String(planItem.componentName || "").trim();
    // Tắt đổi tên: tên gốc thô có thể trùng tệp KHÁC (hai ảnh "image.jpg") → chỉ nhận đúng tên sẽ tải lên.
    const ownNames = renameAttachmentFiles || planItem.virtualCopy === true
      ? [attachmentDocumentName(payloadFile), payloadFile.name]
      : [safeAttachmentFileName(payloadFile, planItem.documentName)];
    // Đính bằng nút "Chọn" của ví thì dòng mang tên tệp trong ví.
    if (planItem.walletPick?.name) ownNames.push(planItem.walletPick.name);
    return uniqueElements([
      isCopyCertificationDefaultComponentName(componentName) ? "" : componentName,
      planItem.detectedType,
      planItem.documentName,
      componentNameForAppendedFile(planItem, payloadFile),
      ...ownNames,
    ].filter(Boolean)).map(attachmentTextKey).filter(Boolean);
  }

  function findExistingAttachedRowForPlanItem(planItem = {}, payloadFile = {}) {
    const labels = attachmentPlanLabels(planItem, payloadFile);
    if (!labels.length) return null;
    const wantsNewComponent = planItem?.target === "new" || planItem?.needsAddComponent;
    const expectedNewComponent = wantsNewComponent ? componentNameForAppendedFile(planItem, payloadFile) : "";
    return findAttachmentRows().find((row) => {
      const attachedName = rowAttachedFileName(row);
      if (!attachedName) return false;
      const componentName = attachmentComponentName(row);
      if (wantsNewComponent) {
        // Thành phần động do extension tự đặt tên phải khớp chính xác. So kiểu chứa nhau sẽ
        // nhận nhầm các tên gần giống, ví dụ "CCCD ... HÒA" với "CCCD ... HOÀN".
        return attachmentKeyEquals(componentName, expectedNewComponent) &&
          labels.some((label) => attachmentKeyEquals(attachedName, label));
      }
      // Với các dòng cố định, tên thành phần hồ sơ thường là mô tả dài và có thể chứa
      // nhãn của dòng khác (vd dòng 1 có cụm "giao dịch đã được chứng thực"). Nếu dùng
      // componentName để bắt trùng, file của dòng 2 sẽ bị skip nhầm khi dòng 1 đã có file.
      // Tên file là định danh tài liệu, không phải nhãn component. Phải so chính xác để
      // "Giấy khai sinh" không nuốt "Giấy khai sinh 2" và HÒA không nuốt HOÀN.
      return labels.some((label) => attachmentKeyEquals(attachedName, label));
    }) || null;
  }

  // reservedNames: tên thành phần mới của các tệp KHÁC còn chờ đính. Dòng trống mang đúng tên đó là dòng engine đã thêm
  // cho tệp kia; so chứa nhau thì "X 2" lấy mất dòng "X" → tệp "X" thêm dòng "X" thứ hai, cổng chặn "Tên hồ sơ không
  // được trùng nhau". Dòng form tự thêm sẵn (bản dịch CTV) vẫn khớp chứa nhau như cũ.
  function findEmptyAttachmentRowByComponent(componentName, reservedNames = []) {
    return findAttachmentRows().find((row) => {
      if (!componentTextMatches(row, componentName) || rowHasAttachedFile(row)) return false;
      const rowName = attachmentComponentName(row);
      return attachmentKeyEquals(rowName, componentName) ||
        !reservedNames.some((name) => attachmentKeyEquals(rowName, name));
    }) || null;
  }

  function attachmentFileCell(row) {
    const cells = Array.from(row?.cells || []);
    return cells[2] || row || null;
  }

  function findAttachmentFileInput(row) {
    const attachCell = attachmentFileCell(row);
    return attachCell?.querySelector?.("input[type='file']") || null;
  }

  function findAttachmentChooseButtons(row) {
    const attachCell = attachmentFileCell(row);
    const fromAttachCell = attachCell ? findButtonsByText(attachCell, ["Chọn tệp đính kèm", "Chọn tệp"]) : [];
    if (fromAttachCell.length) return fromAttachCell;
    return row ? findButtonsByText(row, ["Chọn tệp đính kèm", "Chọn tệp"]) : [];
  }

  function findAttachmentChooseButton(row) {
    return findAttachmentChooseButtons(row)[0] || null;
  }

  function uniqueElements(items) {
    const seen = new Set();
    const result = [];
    for (const item of items) {
      if (!item || seen.has(item)) continue;
      seen.add(item);
      result.push(item);
    }
    return result;
  }

  function clickLikeUser(el) {
    if (!el) return;
    el.focus?.();
    for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup", "click"]) {
      const ev = type.startsWith("pointer") && typeof PointerEvent === "function"
        ? new PointerEvent(type, { bubbles: true, cancelable: true, pointerType: "mouse", isPrimary: true })
        : new MouseEvent(type, { bubbles: true, cancelable: true, view: window });
      el.dispatchEvent(ev);
    }
    el.click?.();
  }

  async function resolveLiveAttachmentRow(row, planItem = {}) {
    if (row && document.documentElement.contains(row)) return row;
    const componentName = planItem?.componentName || "";
    const componentIndex = planItem?.componentIndex || null;
    if (componentName || componentIndex) {
      const live = await waitFor(() =>
        findAttachmentRowByComponent(componentName, componentIndex),
        2500,
        100
      );
      if (live) return live;
    }
    return row || null;
  }

  async function openDocumentWalletForRow(row, planItem = {}) {
    const liveRow = await resolveLiveAttachmentRow(row, planItem);
    if (!liveRow) return { error: "Không tìm thấy dòng hồ sơ để chọn tệp.", code: "attachment-row-not-found" };

    // Dọn tàn dư của tệp TRƯỚC trước khi click: modal cũ còn mở là cú click này thành vô nghĩa.
    if (visibleWalletDialogs().length) await closeDocumentWalletDialogs();
    // Mốc so sánh: modal nào ĐANG hiện lúc này là của tệp trước, không phải do ta mở.
    const dialogsBefore = new Set(visibleWalletDialogs());

    const preciseButtons = findAttachmentChooseButtons(liveRow);
    const legacyRowButton = findButtonByText(liveRow, ["Chọn tệp đính kèm", "Chọn tệp"]);
    const globalButton = findButtonByText(document, ["Chọn tệp đính kèm", "Chọn tệp"]);
    const buttons = uniqueElements([
      ...preciseButtons,
      legacyRowButton,
      globalButton?.closest?.("tr") === liveRow ? globalButton : null,
    ]);
    attachDebug("open-modal candidates", {
      planItem: {
        fileIndex: planItem?.fileIndex,
        fileName: planItem?.fileName,
        documentName: planItem?.documentName,
        componentName: planItem?.componentName,
        target: planItem?.target,
      },
      row: describeAttachmentRowForLog(liveRow),
      preciseButtonCount: preciseButtons.length,
      candidateCount: buttons.length,
      buttons: buttons.map(describeElementForLog),
      dialogsBefore: visibleDialogSnapshot(),
    });
    if (!buttons.length) return { error: "Không tìm thấy nút Chọn tệp đính kèm.", code: "attachment-button-not-found", row: liveRow };

    // Mỗi nút thử click tối đa 2 lần, chờ modal lâu hơn (trang còn bận re-render/preview sau khi
    // đính các file trước → click đầu dễ hụt; tăng timeout + retry để file cuối không bị bỏ sót).
    for (let index = 0; index < buttons.length; index++) {
      const button = buttons[index];
      for (let attempt = 0; attempt < 2; attempt++) {
        button.scrollIntoView({ block: "center", inline: "center" });
        await sleep(attempt === 0 ? 150 : 500);
        attachDebug("open-modal click", {
          index,
          attempt,
          button: describeElementForLog(button),
          activeBefore: describeElementForLog(document.activeElement),
        });
        // Radix/React xử lý một logical click. clickLikeUser phát cả MouseEvent("click") rồi
        // el.click(), có thể làm nút toggle mở modal xong đóng ngay trước lúc waitFor quan sát.
        button.focus?.();
        button.click();
        // ĐÒI MODAL MỚI, không nhận modal "đang có sẵn": xem findNewWalletDialog.
        const dialog = await waitFor(() => findNewWalletDialog(dialogsBefore), 2500, 120);
        if (dialog) return { ok: true, dialog, row: liveRow };
        attachDebug("open-modal no-dialog-after-click", {
          index,
          attempt,
          button: describeElementForLog(button),
          activeAfter: describeElementForLog(document.activeElement),
          dialogsAfter: visibleDialogSnapshot(),
          bodyHasWalletTitle: foldedNodeText(document.body).includes("danh sach tai lieu dien tu"),
        });
      }
    }

    // Phân biệt hai ca hỏng KHÁC HẲN nhau:
    //  - modal cũ vẫn treo trên màn: trang đang kẹt, tải lại trang mới gỡ được (mã reloadable);
    //  - màn sạch mà click không ra modal: nút/dòng có vấn đề, reload vô ích.
    const stuckDialog = dialogsBefore.size && visibleWalletDialogs().some((d) => dialogsBefore.has(d));
    return {
      error: stuckDialog
        ? "Modal Danh sách tài liệu điện tử của tệp trước còn treo, không mở được modal mới."
        : "Không mở được modal Danh sách tài liệu điện tử.",
      code: stuckDialog ? "wallet-stale-modal" : "wallet-modal-not-opened",
      row: liveRow,
      debug: {
        row: describeAttachmentRowForLog(liveRow),
        buttonCount: buttons.length,
        buttons: buttons.map(describeElementForLog),
        dialogs: visibleDialogSnapshot(),
        stuckDialog,
      },
    };
  }

  function findRemoveAttachmentButton(row) {
    const attachCell = attachmentFileCell(row);
    return Array.from(attachCell?.querySelectorAll("button") || []).find((button) => {
      if (!isVisible(button)) return false;
      const text = foldedNodeText(button);
      if (text.includes("chon tep") || text.includes("xem")) return false;
      const imgAlt = foldChoiceText(button.querySelector("img")?.getAttribute("alt") || "");
      return (
        text.includes("close") ||
        text === "x" ||
        imgAlt.includes("close") ||
        !!button.querySelector("svg.lucide-x")
      );
    }) || null;
  }

  async function confirmIfNeeded() {
    const dialog = findLatestDialog();
    if (!dialog) return;
    const text = foldedNodeText(dialog);
    if (!text.includes("xoa") && !text.includes("xac nhan") && !text.includes("dong y")) return;
    const button = findButtonByText(dialog, ["Xác nhận", "Đồng ý", "Có", "Xóa"]);
    if (button) {
      button.click();
      await sleep(300);
    }
  }

  async function clearExistingAttachment(row, expectedDocumentName = "") {
    const currentName = rowAttachedFileName(row);
    if (!currentName) return true;
    const expected = foldChoiceText(expectedDocumentName || "");
    if (expected && foldChoiceText(currentName).includes(expected)) return true;

    const removeButton = findRemoveAttachmentButton(row);
    if (!removeButton) {
      console.warn("[AutoFill-AttachPlan] Row đã có file nhưng không tìm thấy nút xóa:", currentName);
      return false;
    }
    removeButton.click();
    await sleep(250);
    await confirmIfNeeded();
    await waitFor(() => !rowAttachedFileName(row), 3000, 100);
    return !rowAttachedFileName(row);
  }

  async function submitComponentName(root) {
    const button = findButtonByText(root, ["Thêm", "Thêm mới", "Lưu", "Xác nhận", "Đồng ý", "Hoàn tất"]);
    if (!button || button.disabled) return false;
    button.click();
    await sleep(500);
    return true;
  }

  // Thành phần thêm mới TRÙNG TÊN thành phần đã có (vd bản dịch CTV gộp 1 hồ sơ: nhiều dòng
  // "Bản dịch và giấy tờ, văn bản cần dịch.") → đánh số tăng dần " 2", " 3"… cho tên không trùng.
  // Chỉ kích hoạt khi THỰC SỰ trùng nên không ảnh hưởng thủ tục đặt tên theo từng tài liệu.
  function uniqueComponentName(componentName) {
    const base = String(componentName || "").trim();
    if (!base) return base;
    const existing = findAttachmentRows()
      .map((row) => foldChoiceText(attachmentComponentName(row)))
      .filter(Boolean);
    if (!existing.includes(foldChoiceText(base))) return base;
    for (let n = 2; n < 100; n++) {
      const candidate = `${base} ${n}`;
      if (!existing.includes(foldChoiceText(candidate))) return candidate;
    }
    return base;
  }

  async function addAttachmentComponent(componentName) {
    // Đặt tên duy nhất TRƯỚC khi thêm để mỗi lần thêm là một số mới (2, 3, 4…), tránh trùng tên dòng.
    const uniqueName = uniqueComponentName(componentName);
    const reusableBlankRow = findReusableBlankAttachmentRow();
    if (reusableBlankRow) {
      const beforeRows = findAttachmentCandidateRows();
      await fillAttachmentComponentName(reusableBlankRow, uniqueName);
      const row = await waitFor(() => {
        if (document.documentElement.contains(reusableBlankRow) && componentTextMatches(reusableBlankRow, uniqueName)) {
          return reusableBlankRow;
        }
        const rows = findAttachmentRows();
        return rows.find((candidate) =>
          !beforeRows.includes(candidate) && componentTextMatches(candidate, uniqueName)
        ) || null;
      }, 3000, 100);
      if (row) {
        // KHÔNG tô xanh ở đây: mới thêm được DÒNG TRỐNG, chưa có tệp nào vào. Bước đính sau đó
        // hỏng thì dòng vẫn giữ màu xanh cũ và cán bộ tưởng đã xong.
        return row;
      }
    }

    const beforeRows = findAttachmentCandidateRows();
    const beforeCount = beforeRows.length;
    const addButton = findButtonByText(document, ["Thêm thành phần hồ sơ"]);
    if (!addButton) throw new Error("Không tìm thấy nút Thêm thành phần hồ sơ.");

    addButton.click();
    await sleep(350);

    const dialog = findLatestDialog();
    if (dialog && !foldedNodeText(dialog).includes("danh sach tai lieu dien tu")) {
      const input = findComponentNameInput(dialog);
      if (input) {
        await fillAttachmentComponentName(dialog, uniqueName);
        await submitComponentName(dialog);
      }
    } else {
      const newRow = await waitFor(() => {
        const rows = findAttachmentCandidateRows();
        if (rows.length > beforeCount) return rows[rows.length - 1];
        return null;
      }, 1500, 100);
      if (newRow && findComponentNameInput(newRow)) {
        await fillAttachmentComponentName(newRow, uniqueName);
        await submitComponentName(newRow);
      }
    }

    const row = await waitFor(() => {
      const rows = findAttachmentCandidateRows();
      if (rows.length > beforeCount) {
        const newRows = rows.filter((row) => !beforeRows.includes(row));
        const matched = newRows.find((candidate) =>
          componentTextMatches(candidate, uniqueName) && !rowHasAttachedFile(candidate)
        );
        return matched || newRows.find((candidate) => !rowHasAttachedFile(candidate)) || null;
      }
      return rows.find((candidate) =>
        componentTextMatches(candidate, uniqueName) && !rowHasAttachedFile(candidate)
      ) || null;
    }, 4000, 120);

    if (!row) throw new Error(`Không thêm được thành phần hồ sơ "${uniqueName}".`);
    // Như trên: tạo được dòng CHƯA PHẢI là đính xong. Màu xanh chỉ được đặt sau khi
    // waitForPersistedAttachment thấy tên tệp hiện thật trên dòng.
    return row;
  }

  // SPLIT (cổng Đà Nẵng lưu danh sách "thành phần hồ sơ" theo mẫu per tài khoản/thủ tục): hồ sơ/tab SAU bị
  // DÍNH các dòng "Thêm thành phần" đã thêm ở tab TRƯỚC (thường RỖNG). Xóa hết dòng ĐÃ THÊM (dòng có nút
  // trash `img[alt="delete"]`) — dòng CỐ ĐỊNH (STT1 "Bản chính giấy tờ…") KHÔNG có nút xóa nên được giữ.
  async function clearAddedAttachmentRows() {
    let removed = 0;
    for (let guard = 0; guard < 20; guard++) {
      const rows = findAttachmentRows();
      const deletable = rows.find((row) =>
        Array.from(row.querySelectorAll('img[alt="delete"]')).some((img) => isVisible(img.closest("button") || img))
      );
      if (!deletable) break;
      const btn = Array.from(deletable.querySelectorAll('img[alt="delete"]'))
        .map((img) => img.closest("button"))
        .find((b) => b && isVisible(b));
      if (!btn) break;
      const before = findAttachmentRows().length;
      btn.click();
      // Cổng hiện HỘP XÁC NHẬN role="alertdialog" ("Bạn có muốn xóa tệp đính kèm" / nút "Xác nhận") — role
      // KHÁC "dialog" nên findLatestDialog không bắt được. Đợi alertdialog rồi bấm "Xác nhận".
      const confirmDlg = await waitFor(() =>
        Array.from(document.querySelectorAll('[role="alertdialog"], [role="dialog"]'))
          .filter(isVisible)
          .find((d) => foldedNodeText(d).includes("xoa")) || null,
        2000, 100
      );
      if (confirmDlg) {
        const yes = findButtonByText(confirmDlg, ["Xác nhận", "Đồng ý", "Xóa", "Có"]);
        if (yes) { yes.click(); await sleep(300); }
      }
      const shrank = await waitFor(() => findAttachmentRows().length < before, 2500, 100);
      if (!shrank) break; // không xóa được → dừng, tránh lặp vô hạn
      removed++;
    }
    return removed;
  }

  async function attachOneFileViaDocumentWallet(row, payloadFile, planItem = {}) {
    const intendedDocumentName = planItem.documentName || attachmentDocumentName(payloadFile);
    row = await resolveLiveAttachmentRow(row, planItem);
    if (!row) return { error: `Không tìm thấy dòng hồ sơ "${planItem.componentName || ""}".`, fileNames: [payloadFile.name] };
    const staleDialogsClosed = await closeDocumentWalletDialogs();
    if (!staleDialogsClosed) {
      return {
        error: "Modal Danh sách tài liệu điện tử cũ không đóng được.",
        code: "wallet-stale-modal",
        fileNames: [payloadFile.name],
        debug: { dialogs: visibleDialogSnapshot() },
      };
    }
    row = await resolveLiveAttachmentRow(row, planItem);
    if (!row) return { error: `Không tìm thấy dòng hồ sơ "${planItem.componentName || ""}".`, fileNames: [payloadFile.name] };
    const existingName = rowAttachedFileName(row);
    if (existingName && (foldChoiceText(existingName).includes(foldChoiceText(intendedDocumentName))
      || attachmentKeyEquals(existingName, planItem.walletPick?.name))) {
      markAttachmentResult(row, true);
      return { ok: true, attached: 1, fileNames: [existingName], skipped: true };
    }
    if (existingName) {
      if (planItem.appendOnOccupied === false) {
        return {
          error: `Dòng hồ sơ đã có file "${existingName}", không ghi đè file cũ.`,
          fileNames: [payloadFile.name],
        };
      }
      const appendComponentName = componentNameForAppendedFile(planItem, payloadFile);
      attachDebug("row occupied, append new component", {
        existingName,
        intendedDocumentName,
        appendComponentName,
        row: describeAttachmentRowForLog(row),
      });
      const appendedRow = await addAttachmentComponent(appendComponentName);
      return await attachOneFileViaDocumentWallet(appendedRow, payloadFile, {
        ...planItem,
        target: "new",
        needsAddComponent: true,
        componentIndex: null,
        componentName: appendComponentName,
        appendOnOccupied: false,
      });
    }

    const openResult = await openDocumentWalletForRow(row, planItem);
    if (openResult?.error) {
      console.warn("[AutoFill-AttachPlan] Không mở được modal upload", {
        error: openResult.error,
        debug: openResult.debug,
        planItem,
        payloadFile: { name: payloadFile?.name, type: payloadFile?.type },
      });
      return { error: openResult.error, code: openResult.code, fileNames: [payloadFile.name], debug: openResult.debug };
    }
    let dialog = openResult.dialog;
    row = openResult.row || row;

    if (planItem.walletPick) {
      const pickName = String(planItem.walletPick.name || payloadFile.name || "");
      const picked = await pickExistingWalletDocument(dialog, planItem.walletPick);
      if (picked?.ok) {
        await waitForWalletDialogClosed(dialog);
        if (document.documentElement.contains(dialog) && isVisible(dialog)) await closeWalletListDialog();
        const persisted = await waitForPersistedAttachment(row, planItem, existingName, 8000);
        if (!persisted) {
          markAttachmentResult((await resolveLiveAttachmentRow(row, planItem)) || row, false);
          return { code: "wallet-file-not-persisted", error: `Cổng chưa ghi nhận ${pickName} vào dòng hồ sơ.`,
            fileNames: [pickName] };
        }
        markAttachmentResult(persisted.row, true);
        return { ok: true, attached: 1, fileNames: [pickName], walletPicked: true };
      }
      // Không thấy đúng tệp trong ví (đã xoá / đổi tên trên cổng) → vẫn đính bằng bản đã tải về, không bỏ sót giấy.
      console.warn("[AutoFill-AttachPlan] Không chọn được tệp trong ví, tải lên thay thế", { pickName, error: picked?.error });
    }

    const deviceUpload = await openWalletDeviceUpload(dialog);
    dialog = deviceUpload.dialog || dialog;
    const uploadInput = deviceUpload.input;
    if (!uploadInput) {
      return {
        error: "Đã mở ví tài liệu nhưng nút Tải lên từ thiết bị không chuyển sang form chọn file.",
        code: "wallet-device-upload-not-opened",
        fileNames: [payloadFile.name],
        debug: {
          hasDeviceUploadButton: !!deviceUpload.button,
          dialog: shortText(nodeText(dialog), 500),
        },
      };
    }

    const file = dataUrlToFile(payloadFile, intendedDocumentName, { forceRename: planItem.virtualCopy === true });
    // Mốc toast "…thất bại" chụp NGAY TRƯỚC khi đưa tệp vào: chỉ toast MỚI sau mốc mới là của tệp này.
    const failuresBefore = snapshotUploadFailures();
    const apiMark = mojFileApiMark();
    const uploadFailed = () => newPortalUploadFailure(failuresBefore) || newMojFileApiFailure(apiMark);
    // Mã RIÊNG, KHÔNG thuộc SPLIT_RELOADABLE_WALLET_CODES: cổng 500 thì reload trang không chữa được,
    // chỉ cần hoãn tệp cho lượt sau như mọi lỗi tạm thời khác.
    const uploadRejected = (portalError) => {
      markAttachmentResult(dialog, false);
      return {
        error: `Cổng báo tải tệp ${file.name} thất bại — cổng báo: ${portalError}`,
        code: "wallet-upload-rejected",
        portalError,
        fileNames: [file.name],
      };
    };
    if (!setFilesOnInput(uploadInput, [file], { allowMultiple: false })) {
      markAttachmentResult(dialog, false);
      return { error: `Không gắn được file ${file.name} vào input tải tệp.`, fileNames: [file.name] };
    }

    await waitFor(() => uploadFailed() || dialog.querySelector('input[name="documentName"]') || findWalletUploadDoneButton(dialog), 4000, 100);
    if (uploadFailed()) return uploadRejected(uploadFailed());
    // Cổng hiển thị "Tên tài liệu" (không phải tên tệp) trên dòng thành phần → tắt đổi tên thì ô này cũng
    // mang tên tệp vừa tải lên; tệp ảo vẫn giữ tên loại giấy như tên tệp của nó.
    const walletDocumentName = renameAttachmentFiles || planItem.virtualCopy === true ? intendedDocumentName : file.name;
    const nameOk = await ensureWalletDocumentName(dialog, walletDocumentName);
    if (!nameOk) {
      markAttachmentResult(dialog, false);
      return { error: `Không tìm thấy ô Tên tài liệu cho file ${file.name}.`, fileNames: [file.name] };
    }

    const doneButton = await waitFor(() => {
      if (uploadFailed()) return "upload-failed";
      const button = findWalletUploadDoneButton(dialog);
      if (button && !button.disabled) return button;
      return null;
    }, 6000, 100);
    if (doneButton === "upload-failed") return uploadRejected(uploadFailed());
    if (!doneButton) {
      markAttachmentResult(dialog, false);
      return { error: "Không tìm thấy nút Thêm vào ví & Chọn sau khi tải file.", fileNames: [file.name] };
    }

    const previousText = foldedNodeText(doneButton);
    doneButton.click();
    const uploadCompleted = await waitForUploadCompletion(dialog, previousText, uploadFailed);
    const dialogClosed = await waitForWalletDialogClosed(dialog, uploadFailed);
    if (document.documentElement.contains(dialog) && isVisible(dialog)) {
      await closeDocumentWalletDialogs();
    }
    const persisted = await waitForPersistedAttachment(row, planItem, existingName, 8000, uploadFailed);
    if (!persisted) {
      const liveRow = liveAttachmentRowForVerification(row, planItem) || row;
      const portalError = readPortalUploadError() || newMojFileApiFailure(apiMark);
      markAttachmentResult(liveRow || dialog, false);
      return {
        error: `Cổng chưa ghi nhận file ${file.name} vào dòng hồ sơ; ô vẫn chưa có tên file`
          + (portalError ? ` — cổng báo: ${portalError}` : "."),
        code: "wallet-file-not-persisted",
        portalError,
        fileNames: [file.name],
        debug: {
          uploadCompleted,
          dialogClosed,
          portalError,
          row: describeAttachmentRowForLog(liveRow),
        },
      };
    }
    markAttachmentResult(persisted.row, true);
    return { ok: true, attached: 1, fileNames: [file.name] };
  }

  async function attachFilesViaDocumentWalletModal(row, payloadFiles) {
    const attachedNames = [];
    const errors = [];

    for (const payloadFile of payloadFiles) {
      const currentRow = findCopyCertificationAttachmentRow() || row;
      const result = await attachOneFileViaDocumentWallet(currentRow, payloadFile);
      if (result?.error) {
        errors.push(result.error);
        break;
      }
      attachedNames.push(...(result.fileNames || []));
      await sleep(600);
    }

    if (errors.length) {
      return {
        error: errors.join("; "),
        attached: attachedNames.length,
        fileNames: attachedNames,
      };
    }
    return {
      ok: true,
      method: "wallet-modal",
      attached: attachedNames.length,
      fileNames: attachedNames,
    };
  }

  function payloadForPlanItem(payloadFiles, planItem, index) {
    const byIndex = Number.isInteger(planItem?.fileIndex) ? payloadFiles[planItem.fileIndex] : null;
    if (byIndex) return byIndex;
    return payloadFiles.find((file) => file.name === planItem.fileName) || payloadFiles[index] || null;
  }

  function isIdentityAttachmentItem(item) {
    if (Number(item?.componentIndex) === 2) return true;
    const text = foldChoiceText([
      item?.detectedType,
      item?.componentName,
      item?.documentName,
      item?.fileName,
    ].filter(Boolean).join(" "));
    return text.includes("can cuoc cong dan") || text.includes("cccd");
  }

  function isGenericDocumentNameForPlan(name) {
    const text = foldChoiceText(name || "");
    return /^(\d+|img|image|photo|scan|screenshot|zalo|z\d+|file|document|tai lieu)([\s_:-]*\d*)?$/.test(text);
  }

  function normalizeAttachmentPlan(attachments, procedure = "") {
    const items = attachments.map((item) => ({ ...item }));
    for (const item of items) {
      if (isGenericDocumentNameForPlan(item.documentName) && item.detectedType) {
        item.documentName = item.detectedType;
      }
    }

    // Hotfix STT1 file ảo (Đà Nẵng/Hải Châu): plan đã được BE định hình chủ đích (giấy tờ thật đều
    // target=new, 1 file ảo vào STT1). KHÔNG chạy heuristic đảo CCCD↔STT1 nữa — nếu chạy sẽ đẩy nhầm
    // giấy tờ thật lên STT1 và biến file ảo (fileName chứa "CCCD") thành bản trùng của giấy tờ thật → bị bỏ qua.
    if (procedure === "chung-thuc-ban-sao" && items.length > 1 && !items.some((item) => item.virtualCopy)) {
      const existing = items.find((item) => item.target === "existing" || item.needsAddComponent === false);
      const primary = items.find((item) =>
        !isIdentityAttachmentItem(item) &&
        foldChoiceText(item.detectedType || item.componentName || item.documentName || "") !== "tai lieu chung thuc"
      );
      if (existing && primary && existing !== primary && isIdentityAttachmentItem(existing)) {
        for (const item of items) {
          if (item === primary) {
            item.target = "existing";
            item.componentIndex = 1;
            item.needsAddComponent = false;
          } else {
            item.target = "new";
            item.componentIndex = null;
            item.needsAddComponent = true;
            if (!item.componentName || foldChoiceText(item.componentName).includes("ban chinh giay to")) {
              item.componentName = item.detectedType || item.documentName || "Tài liệu chứng thực";
            }
          }
        }
      }
    }

    return items.sort((a, b) => {
      const ax = a.target === "existing" || a.needsAddComponent === false ? 0 : 1;
      const bx = b.target === "existing" || b.needsAddComponent === false ? 0 : 1;
      return ax - bx;
    });
  }

  // Hàng trống mà form TỰ THÊM sẵn (tên preset trùng hàng đã có — vd bản dịch CTV gộp 1 hồ sơ):
  // nếu tên đang TRÙNG KHÍT một hàng khác VÀ ô tên SỬA được → đánh số " 2"/" 3"… trước khi đính,
  // để các thành phần thêm mới không trùng tên. Hàng cố định (tên là <p>, không có ô nhập) giữ nguyên.
  async function ensureUniqueEmptyRowName(row, baseName) {
    const base = String(baseName || "").trim();
    if (!base || !findComponentNameInput(row)) return;
    const foldBase = foldChoiceText(base);
    const hasDuplicate = findAttachmentRows().some(
      (other) => other !== row && foldChoiceText(attachmentComponentName(other)) === foldBase
    );
    if (!hasDuplicate) return; // chưa trùng (thường là hàng đầu tiên) → giữ tên gốc
    const uniqueName = uniqueComponentName(base);
    if (uniqueName && foldChoiceText(uniqueName) !== foldBase) {
      await fillAttachmentComponentName(row, uniqueName);
    }
  }

  // LƯỢT CHỐT sau khi đính xong: dòng thành phần THÊM MỚI có ô TÊN là <input> (vd bản dịch CTV
  // nhiều dòng) hay bị cổng để CÙNG một tên → đánh số " 2"/" 3"… vào các input TRÙNG (giữ lần đầu
  // làm gốc). Chạy CUỐI (không có thao tác đính nào sau đó) để React không revert giữa chừng: input
  // controlled + cổng commit tên có debounce ~500ms nên set xong phải CHỜ cho lưu.
  function componentNameInputsOfRow(row) {
    const cell = (row && row.cells && row.cells[1]) || row;
    if (!cell) return [];
    return Array.from(cell.querySelectorAll("input:not([type='file']):not([type='hidden']), textarea"))
      .filter((el) => el.getAttribute("name") !== "documentName");
  }

  // Base (tên gốc, bỏ số đuôi) của ô input tên trong 1 dòng; "" nếu dòng không có ô input.
  function componentNameInputBase(row) {
    const inputs = componentNameInputsOfRow(row);
    if (!inputs.length) return "";
    const primary = inputs.find(isVisible) || inputs[0];
    return String(primary.value || "").trim().replace(/\s+\d+$/, "").trim();
  }

  async function renumberDuplicateComponentNameInputs() {
    const rows = findAttachmentRows();
    if (rows.length < 2) return;
    // Tập base SẠCH lấy từ các ô input (giá trị input không lẫn tên file như text dòng cố định).
    const bases = new Set();
    for (const row of rows) {
      const base = componentNameInputBase(row);
      if (base) bases.add(base);
    }
    for (const base of bases) {
      const foldBase = foldChoiceText(base);
      // Đếm theo THỨ TỰ dòng: dòng CỐ ĐỊNH (tên <p>, không ô input) mà text CHỨA base tính là lần
      // đầu (số 1); mỗi ô input cùng base tăng số → dòng thêm mới thành 2, 3, 4… Dòng cố định giữ nguyên.
      let count = 0;
      for (const row of rows) {
        const inputs = componentNameInputsOfRow(row);
        if (!inputs.length) {
          if (foldChoiceText(attachmentComponentName(row)).includes(foldBase)) count += 1;
          continue;
        }
        if (foldChoiceText(componentNameInputBase(row)) !== foldBase) continue; // input của base khác
        count += 1;
        if (count >= 2) {
          const target = `${base} ${count}`;
          for (const input of inputs) setNativeValue(input, target, { typing: true, commit: true });
          await sleep(650); // > debounce ~500ms để cổng commit tenHoSoKemTheo, tránh bị revert
        }
      }
    }
  }

  // Cổng Bộ Tư pháp — cột "Loại chứng thực" (Chứng thực điện tử / Chứng thực giấy / Chứng thực điện tử & giấy) của
  // bảng thành phần hồ sơ. BE gắn `certificationType` lên mục kế hoạch theo tài khoản (phường Lương Tài, Bắc Ninh →
  // "Chứng thực điện tử"). Gọi ở cuối attachFilesByPlan nên tách hồ sơ đa tab thì tab nào cũng tự chọn cho hồ sơ của
  // mình. Chọn cho MỌI dòng của bảng (dòng cố định STT1 + dòng "Thêm thành phần"); dòng đã đúng thì bỏ qua.
  function certificationTypeColumnCells() {
    const cells = [];
    for (const table of document.querySelectorAll("table")) {
      if (!textContainsAll(table, ["ten thanh phan ho so", "loai chung thuc"])) continue;
      const rows = Array.from(table.rows || []);
      const header = rows.find((row) => Array.from(row.cells || []).some((cell) => cell.tagName === "TH"));
      const column = header
        ? Array.from(header.cells).findIndex((cell) => foldedNodeText(cell) === "loai chung thuc")
        : -1;
      if (column < 0) continue;
      for (const row of rows) {
        if (row === header || row.cells?.[0]?.tagName !== "TD" || isAddAttachmentRow(row)) continue;
        const cell = row.cells[column];
        if (cell && isVisible(cell)) cells.push(cell);
      }
    }
    return cells;
  }

  function certificationTypeTrigger(cell) {
    const candidates = Array.from(cell.querySelectorAll(
      "button, [role='combobox'], [aria-haspopup='listbox'], .ant-select-selector, input:not([type='hidden'])"
    )).filter(isVisible);
    return candidates[0] || null;
  }

  function certificationTypeShown(cell) {
    const trigger = certificationTypeTrigger(cell);
    if (trigger?.tagName === "INPUT") return foldChoiceText(trigger.value);
    // Radix: <button role="combobox"><span>giá trị</span><svg/icon></button> → đọc <span> đầu, bỏ ký tự mũi tên.
    const valueNode = trigger?.querySelector("span") || trigger || cell;
    return foldChoiceText(nodeText(valueNode).replace(/[▲▼▾▿⌄]/g, ""));
  }

  function openCertificationTypeOptions() {
    const selector = "[role='option'], [cmdk-item], .ant-select-item-option, [role='listbox'] > li, [role='menuitem']";
    return Array.from(document.querySelectorAll(selector)).filter(isVisible);
  }

  async function waitCertificationTypeOptions(timeout = 900) {
    const deadline = Date.now() + timeout;
    for (;;) {
      const options = openCertificationTypeOptions();
      if (options.length) return options;
      if (Date.now() > deadline) return [];
      await sleep(100);
    }
  }

  function closeCertificationTypeOptions() {
    const init = { key: "Escape", code: "Escape", keyCode: 27, which: 27, bubbles: true, cancelable: true };
    (document.activeElement || document.body).dispatchEvent(new KeyboardEvent("keydown", init));
  }

  function fireCertificationPointer(el, types) {
    const init = { bubbles: true, cancelable: true, view: window, button: 0, pointerType: "mouse", isPrimary: true };
    for (const type of types) {
      try {
        el.dispatchEvent(type.startsWith("pointer") && typeof PointerEvent === "function"
          ? new PointerEvent(type, { ...init, buttons: type.endsWith("down") ? 1 : 0 })
          : new MouseEvent(type, { ...init, buttons: type.endsWith("down") ? 1 : 0 }));
      } catch (_) { /* ignore */ }
    }
  }

  // Mở dropdown: thư viện mỗi nơi mở ở một sự kiện (Radix mở ở pointerdown chuột, nơi khác ở mousedown hoặc
  // click, có nơi chỉ ăn phím). Thử LẦN LƯỢT, mở được thì dừng để không bấm lần nữa làm nó đóng lại.
  async function openCertificationTypeDropdown(trigger) {
    try { trigger.scrollIntoView?.({ block: "center" }); } catch (_) { /* ignore */ }
    fireCertificationPointer(trigger, ["pointerdown", "mousedown"]);
    let options = await waitCertificationTypeOptions(500);
    if (options.length) return options;
    fireCertificationPointer(trigger, ["pointerup", "mouseup", "click"]);
    options = await waitCertificationTypeOptions(600);
    if (options.length) return options;
    try { trigger.focus?.(); } catch (_) { /* ignore */ }
    for (const key of ["Enter", "ArrowDown"]) {
      trigger.dispatchEvent(new KeyboardEvent("keydown", { key, code: key, bubbles: true, cancelable: true }));
      options = await waitCertificationTypeOptions(500);
      if (options.length) return options;
    }
    return [];
  }

  async function selectCertificationTypeInCell(cell, label) {
    const want = foldChoiceText(label);
    if (certificationTypeShown(cell) === want) return true;
    const trigger = certificationTypeTrigger(cell);
    if (!trigger) return await selectCertificationTypeNative(cell, want);
    const options = await openCertificationTypeDropdown(trigger);
    // So KHỚP ĐÚNG: "Chứng thực điện tử & giấy" cũng chứa "chứng thực điện tử".
    const option = options.find((node) => foldedNodeText(node) === want);
    if (!option) {
      if (options.length) closeCertificationTypeOptions();
      return await selectCertificationTypeNative(cell, want);
    }
    try { option.scrollIntoView?.({ block: "nearest" }); } catch (_) { /* ignore */ }
    // Radix Select chặn (preventDefault) pointerup ĐẦU TIÊN sau khi mở bằng chuột để không chọn nhầm dòng dưới con
    // trỏ → bắn một pointerup "mồi" ra ngoài trước, rồi mới bấm option.
    fireCertificationPointer(document.body, ["pointerup"]);
    fireCertificationPointer(option, ["pointermove", "pointerdown", "mousedown", "pointerup", "mouseup", "click"]);
    await sleep(350);
    if (certificationTypeShown(cell) !== want && option.isConnected && isVisible(option)) {
      try { option.focus?.(); } catch (_) { /* ignore */ }
      option.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", bubbles: true, cancelable: true }));
      await sleep(350);
    }
    if (openCertificationTypeOptions().length) closeCertificationTypeOptions();
    if (certificationTypeShown(cell) === want) return true;
    return await selectCertificationTypeNative(cell, want);
  }

  // Dự phòng: <select> thật trong ô (có nơi là select hiển thị, có nơi là select ẩn mà Radix để sẵn cho autofill và
  // nghe onChange). Có trigger thì vẫn kiểm bằng chữ trên trigger, không tin riêng giá trị của select ẩn.
  async function selectCertificationTypeNative(cell, want) {
    const native = cell.querySelector("select");
    const option = native && Array.from(native.options).find((opt) => foldChoiceText(opt.textContent) === want);
    if (!option) return false;
    const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")?.set;
    if (setter) setter.call(native, option.value); else native.value = option.value;
    native.dispatchEvent(new Event("input", { bubbles: true }));
    native.dispatchEvent(new Event("change", { bubbles: true }));
    await sleep(250);
    if (certificationTypeTrigger(cell)) return certificationTypeShown(cell) === want;
    return foldChoiceText(native.selectedOptions?.[0]?.textContent) === want;
  }

  async function applyCertificationTypeToRows(label) {
    const want = String(label || "").trim();
    if (!want) return { ok: true, changed: 0 };
    let failed = 0;
    // Dò lại cột mỗi dòng: React vẽ lại bảng sau mỗi lần chọn, giữ node cũ là cầm rác.
    const total = certificationTypeColumnCells().length;
    for (let index = 0; index < total; index++) {
      let done = false;
      for (let attempt = 1; attempt <= 2 && !done; attempt++) {
        const cell = certificationTypeColumnCells()[index];
        if (!cell) break;
        done = await selectCertificationTypeInCell(cell, want);
        if (!done) await sleep(300);
      }
      if (!done) failed += 1;
    }
    if (failed) {
      console.warn(`[AutoFill-Attach] chưa chọn được "Loại chứng thực" = ${want} ở ${failed}/${total} dòng`);
      showPageToast(`Chưa chọn được Loại chứng thực "${want}" ở ${failed} dòng — vui lòng chọn tay.`, "warn");
    }
    return { ok: !failed, total, failed };
  }

  // Tên thành phần MỚI của các tệp KHÁC trong kế hoạch còn chờ đính (chưa nằm sẵn trên trang) → rowForPlanItem không lấy
  // dòng trống mang đúng tên đó cho tệp đang đính. Viết inline trước đây quên lấy otherIndex trong filter → ReferenceError
  // mọi lượt có từ 2 mục "thêm thành phần" trở lên, cả lượt báo "Chưa tìm thấy mục phù hợp trên cổng" (04/12/2026).
  function reservedNewComponentNames(plannedAttachments, item, payloadFiles) {
    return (plannedAttachments || [])
      .map((other, otherIndex) => ({ other, otherIndex }))
      .filter(({ other, otherIndex }) => other && other !== item && (other.target === "new" || other.needsAddComponent) &&
        !findExistingAttachedRowForPlanItem(other, payloadForPlanItem(payloadFiles, other, otherIndex)))
      .map(({ other }) => other.componentName);
  }

  async function rowForPlanItem(planItem, reservedNames = []) {
    const componentName = planItem?.componentName || "Tài liệu chứng thực";
    const emptyExistingRow = findEmptyAttachmentRowByComponent(componentName, reservedNames);
    if (emptyExistingRow) {
      await ensureUniqueEmptyRowName(emptyExistingRow, componentName);
      return emptyExistingRow;
    }
    if (planItem?.target === "new" || planItem?.needsAddComponent) {
      return await addAttachmentComponent(componentName);
    }
    return findAttachmentRowByComponent(componentName, planItem?.componentIndex) ||
      findCopyCertificationAttachmentRow();
  }

  // Các ô đính kèm cố định của thủ tục Hỗ trợ mai táng: nhận diện đúng hàng theo text.
  const FIXED_SLOT_KEYWORDS = {
    to_khai_mai_tang: ["de nghi ho tro chi phi mai tang", "ho tro chi phi mai tang", "mau so 04", "to khai de nghi"],
    giay_chung_tu: ["giay chung tu hoac giay bao tu", "giay chung tu", "giay bao tu"],
    quyet_dinh_thoi_huong: ["thoi huong tro cap", "danh sach thoi huong", "thoi huong"],
    // Khai sinh liên thông (bảng + menu "Chọn tệp tin"): khớp đúng dòng theo tên giấy tờ.
    birth_proof: ["chung sinh", "lam chung", "cam doan"],
    residence_form: ["thay doi thong tin cu tru", "thay doi noi cu tru", "cu tru"],
    household_application: ["don de nghi dau noi nuoc sach va hop dong dich vu cap nuoc (theo mau", "don de nghi dau noi nuoc sach"],
    organization_application: ["don de nghi dau noi nuoc sach va hop dong dich vu cap nuoc (to chuc", "cap nuoc (to chuc"],
    business_registration_or_establishment: ["quyet dinh thanh lap", "dang ky kinh doanh", "dang ky doanh nghiep"],
    // Điểm trò chơi điện tử công cộng (Bộ VHTTDL) — khớp dòng theo text, dự phòng slotIndex 0/1/2.
    tro_choi_don_de_nghi: ["de nghi cap giay chung nhan du dieu kien hoat dong diem cung cap dich vu tro choi dien tu", "mau so 51a"],
    tro_choi_giay_tuy_than: ["chung minh nhan dan/can cuoc/can cuoc cong dan cua chu diem", "can cuoc cong dan cua chu diem"],
    tro_choi_gpkd: ["giay chung nhan dang ky kinh doanh/giay chung nhan dang ky doanh nghiep", "dang ky kinh doanh/giay chung nhan"],
    legal_land_house_document: ["giay to chung minh nha dat hop phap"],
    land_house_transfer_contract: ["hop dong chuyen nhuong quyen su dung dat quyen so huu nha o", "hop dong mua ban nha dat co xac nhan"],
    organization_property_or_lease_authorization: ["co quan to chuc doanh nghiep tai dia chi de nghi cap nuoc", "thue tru so", "van ban cua chu so huu nha dat uy quyen"],
    doi_ten_legal_land_house_document: ["giay to chung minh nha dat hop phap"],
    doi_ten_confirmed_name_change_application: ["don xin doi ten trong hop dong dich vu cap nuoc co xac nhan", "xac nhan va dau cua 02 don vi"],
    doi_ten_org_property_or_lease_authorization: ["co quan to chuc doanh nghiep tai dia chi de nghi cap nuoc", "thue tru so", "van ban cua chu so huu nha dat uy quyen"],
    doi_ten_business_registration_or_establishment: ["quyet dinh thanh lap", "dang ky kinh doanh", "dang ky doanh nghiep"],
    doi_ten_template_name_change_application: ["don de nghi doi ten trong hop dong dich vu cap nuoc (theo mau"],
    doi_ten_transfer_contract: ["hop dong chuyen nhuong quyen su dung dat quyen so huu nha o", "hop dong mua ban nha dat co xac nhan"],
    doi_ten_owner_consent_company_rental: ["cong ty thue nha phai co giay dong thuan", "chu nha dong y de cong ty dung ten dong ho nuoc"],
    attp_dossier: ["thanh phan ho so", "don de nghi cap giay chung nhan", "giay xac nhan du suc khoe", "tap huan kien thuc an toan thuc pham"],
    phieu_dang_ky_du_tuyen: ["phieu dang ky du tuyen", "mau so 01", "du tuyen cong chuc", "du tuyen vien chuc"],
    gpxd_application: ["don de nghi cap giay phep xay dung theo mau so 1 phu luc so ii", "don de nghi cap giay phep xay dung"],
    gpxd_land_document: ["giay to hop phap ve dat dai chung minh su phu hop muc dich su dung dat", "mot trong nhung giay to hop phap ve dat dai", "dieu 53 cua nghi dinh so 175"],
    gpxd_design_dossier: ["ho so thiet ke xay dung doi voi nha o rieng le", "doi voi nha o rieng le cua ho gia dinh ca nhan", "doi voi nha o rieng le cua to chuc"],
  };

  // Từ khoá nhận dòng do BE gửi theo từng ô (slotKeywords) → thêm/sửa thủ tục không phải phát hành extension.
  // Bảng trên chỉ còn cho planner chưa gửi slotKeywords.
  function fixedSlotKeywords(item) {
    // Ô có sectionHeader (nhánh Lào Cai) khớp từ khoá trong phạm vi nhánh ở chỗ khác — không dùng ở đây.
    const fromBe = item.sectionHeader ? [] : (item.slotKeywords || []).map(foldChoiceText).filter(Boolean);
    return fromBe.length ? fromBe : FIXED_SLOT_KEYWORDS[item.slotKey] || [];
  }

  // input[type=file] thuộc bảng thành phần hồ sơ (có nút "Chọn tệp tin"/btn_upload gần đó).
  function isUploadSlotInput(input) {
    // Cổng Bộ VHTTDL (liz): input file nằm trong <app-upload-flie-multi>, nút upload là icon fa-upload
    // (không có text "Chọn tệp") → nhận diện thẳng theo custom element bọc input.
    if (input.closest && input.closest("app-upload-flie-multi")) return true;
    let node = input;
    for (let i = 0; i < 5 && node; i++) {
      if (node.querySelector && node.querySelector(".btn_upload")) return true;
      const text = foldChoiceText(nodeText(node));
      if (
        text.includes("chon tep tin") ||
        (text.includes("chon tep") && (text.includes("ban sao") || text.includes("ban chinh")))
      ) return true;
      node = node.parentElement;
    }
    return false;
  }

  function fixedSlotUploadInputs() {
    return Array.from(document.querySelectorAll('input[type="file"]')).filter(isUploadSlotInput);
  }

  function fixedSlotRowText(input) {
    const row =
      input.closest("tr") ||
      input.closest("td") ||
      input.closest("li, [class*='ng-star-inserted']") ||
      input.parentElement;
    return foldChoiceText(nodeText(row || input));
  }

  async function chooseBootstrapFileOptionForInput(input) {
    const group = input.closest(".input-group, .form-group, td, li") || input.parentElement;
    if (!group) return false;
    const toggle = Array.from(group.querySelectorAll("button, a")).find((el) =>
      foldChoiceText(nodeText(el)).includes("chon tep tin")
    );
    if (toggle) {
      clickLikeUser(toggle);
      await sleep(80);
    }
    const options = Array.from(group.querySelectorAll(".dropdown-menu .selector-scanner, .dropdown-menu a, li a"));
    const choose = options.find((el) => foldChoiceText(nodeText(el)) === "chon tep tin") ||
      options.find((el) => foldChoiceText(nodeText(el)).includes("chon tep tin"));
    if (!choose) return false;
    clickLikeUser(choose);
    await sleep(120);
    return true;
  }

  // Bảng thành phần chia NHÁNH ("a) Đối với trường hợp…", "b) Đối với trường hợp…", vd Lào Cai 1.115667):
  // các nhánh lặp lại cùng tên giấy tờ → chỉ giữ input thuộc các dòng nằm giữa tiêu đề nhánh của item và
  // tiêu đề nhánh kế tiếp. Không thấy tiêu đề → rỗng (không đoán sang nhánh khác).
  // Ba kiểu tiêu đề nhóm đã gặp: "a) Đối với trường hợp…" (1.115667/1.115668), "(1) Hồ sơ đề nghị…"
  // (1.115651), "(2) Đối với trường hợp…" (1.115671 — đánh số thay vì chữ cái).
  const FIXED_SLOT_SECTION_RE = /(^|\s)(?:[a-z]\) doi voi truong hop|\(\d+\) (?:ho so de nghi|doi voi truong hop))/;

  function fixedSlotSectionInputs(inputs, sectionHeader) {
    const header = foldChoiceText(sectionHeader);
    const rows = Array.from(document.querySelectorAll("tr"));
    // Lấy dòng tiêu đề TRONG CÙNG (text ngắn nhất): bảng lồng trong <tr> layout thì dòng ngoài cũng chứa header.
    let start = -1;
    rows.forEach((row, i) => {
      const text = foldChoiceText(nodeText(row));
      if (text.includes(header) && (start < 0 || text.length < foldChoiceText(nodeText(rows[start])).length)) start = i;
    });
    if (start < 0) return [];
    let end = rows.length;
    for (let i = start + 1; i < rows.length; i++) {
      if (FIXED_SLOT_SECTION_RE.test(foldChoiceText(nodeText(rows[i])))) {
        end = i;
        break;
      }
    }
    const sectionRows = new Set(rows.slice(start + 1, end));
    return inputs.filter((el) => sectionRows.has(el.closest("tr")));
  }

  // Tích checkbox chọn giấy tờ của dòng (cổng iGate VNPT bọc bằng iCheck: input ẩn, click vào lớp phủ).
  async function tickFixedSlotRow(row) {
    const cb = row?.querySelector?.('input[type="checkbox"]');
    if (!cb || cb.checked) return;
    const helper = cb.parentElement?.querySelector?.("ins.iCheck-helper");
    clickLikeUser(helper || cb.closest("label") || cb);
    await sleep(150);
    if (!cb.checked) {
      cb.checked = true;
      cb.dispatchEvent(new Event("click", { bubbles: true }));
      cb.dispatchEvent(new Event("change", { bubbles: true }));
      if (helper) cb.parentElement.classList.add("checked");
      await sleep(100);
    }
  }

  // Ghi ô "Số bản" của dòng thành phần (cổng iGate VNPT, vd Lào Cai 1.011443: dòng GCN phải ghi số trang).
  // Ưu tiên ô có name mang "soBan"/"soLuong"; không có thì lấy ô text DUY NHẤT trong dòng đang chứa một số
  // nguyên (giá trị mặc định "1"). Nhiều ứng viên thì không đoán, để cán bộ tự sửa.
  function setFixedSlotRowCopies(row, count) {
    const value = String(parseInt(count, 10) || "");
    if (!row || !value) return false;
    const inputs = Array.from(row.querySelectorAll("input")).filter((el) => {
      const type = String(el.type || "text").toLowerCase();
      return (type === "text" || type === "number") && !el.readOnly && !el.disabled;
    });
    const byName = inputs.filter((el) => /so_?ban|so_?luong/i.test(`${el.name || ""} ${el.id || ""}`));
    const numeric = inputs.filter((el) => /^\d{1,3}$/.test(String(el.value || "").trim()));
    const target = byName.length === 1 ? byName[0] : numeric.length === 1 ? numeric[0] : null;
    if (!target) {
      console.warn("[AutoFill-FixedSlot] không xác định được ô Số bản", {
        byName: byName.length,
        numeric: numeric.length,
      });
      return false;
    }
    setNativeValue(target, value, { typing: true, commit: true });
    return true;
  }

  // Dự phòng: khoanh nhánh trên CHÍNH danh sách dòng thành phần mà findAttachmentRows() nhận ra (cùng nguồn với
  // attachmentContext gửi BE), khớp tên dòng theo từ khóa rồi lấy input file bất kỳ trong dòng.
  function findSectionAttachmentRow(item) {
    const header = foldChoiceText(item.sectionHeader);
    const keywords = (item.slotKeywords || []).map(foldChoiceText).filter(Boolean);
    const rows = findAttachmentRows();
    const names = rows.map((row) => foldChoiceText(attachmentComponentName(row)));
    const start = names.findIndex((name) => name.includes(header));
    if (start < 0 || !keywords.length) return null;
    for (let i = start + 1; i < rows.length; i++) {
      if (FIXED_SLOT_SECTION_RE.test(names[i])) break;
      if (keywords.some((kw) => names[i].includes(kw))) return rows[i];
    }
    return null;
  }

  function findFixedSlotInput(item, usedInputs) {
    if (item.sectionHeader) {
      const scoped = fixedSlotSectionInputs(fixedSlotUploadInputs(), item.sectionHeader)
        .filter((el) => !usedInputs.has(el));
      const keywords = (item.slotKeywords || []).map(foldChoiceText).filter(Boolean);
      if (!keywords.length) return null;
      const byScope = scoped.find((el) => keywords.some((kw) => fixedSlotRowText(el).includes(kw)));
      if (byScope) return byScope;
      const row = findSectionAttachmentRow(item);
      const rowInputs = row ? Array.from(row.querySelectorAll('input[type="file"]')) : [];
      const input = rowInputs.find((el) => !usedInputs.has(el)) || null;
      console.log("[AutoFill-FixedSlot] tra ô theo nhánh", {
        slot: item.slotName,
        scopedInputs: scoped.length,
        rowFound: !!row,
        rowInputs: rowInputs.length,
        rowHtml: row && !input ? row.outerHTML.slice(0, 4000) : undefined,
      });
      return input;
    }
    const inputs = fixedSlotUploadInputs();
    const free = inputs.filter((el) => !usedInputs.has(el));
    const keywords = fixedSlotKeywords(item);
    const byText = free.find((el) => {
      const text = fixedSlotRowText(el);
      return keywords.some((kw) => text.includes(kw));
    });
    if (byText) return byText;
    // Fallback theo thứ tự ô trên form (slotIndex) nếu không khớp được theo text.
    if (Number.isInteger(item.slotIndex) && inputs[item.slotIndex] && !usedInputs.has(inputs[item.slotIndex])) {
      return inputs[item.slotIndex];
    }
    return null;
  }

  function otherListFileRows() {
    return Array.from(document.querySelectorAll("#_fcgiayToKhac > li, li[id^='giayToKhac_lr_']")).filter((row) =>
      row.querySelector('input[name="HoSoOnline_giayToKhac[]"]')
    );
  }

  function hasOtherListFileAttachment() {
    return !!document.querySelector('input[name="HoSoOnline_giayToKhac[]"]');
  }

  function otherListFileNameInput(row) {
    return row?.querySelector?.('input[name="HoSoOnline_giayToKhac[]"]') || null;
  }

  function otherListFileInput(row) {
    return row?.querySelector?.('input[type="file"][name^="HoSoOnline_giayToKhac_file_"]') || null;
  }

  function otherListFileHasFile(row) {
    const fileInput = otherListFileInput(row);
    if (fileInput?.files?.length) return true;
    const textInput = fileInput?.closest?.(".input-group")?.querySelector?.('input[readonly="readonly"], input[readonly]');
    return !!String(textInput?.value || "").trim();
  }

  async function ensureOtherListFileRow(componentName) {
    let rows = otherListFileRows();
    let row = rows.find((candidate) => {
      const nameInput = otherListFileNameInput(candidate);
      return nameInput && !String(nameInput.value || "").trim() && !otherListFileHasFile(candidate);
    }) || null;

    if (!row) {
      const addButton = rows[rows.length - 1]?.querySelector?.("input.act.add, button.act.add, .act.add");
      if (addButton) {
        const beforeCount = rows.length;
        clickLikeUser(addButton);
        row = await waitFor(() => {
          const nextRows = otherListFileRows();
          return nextRows.length > beforeCount ? nextRows[nextRows.length - 1] : null;
        }, 2500, 100);
      }
    }
    if (!row) throw new Error(`Không tìm thấy dòng Giấy tờ khác để thêm "${componentName}".`);

    const input = otherListFileNameInput(row);
    if (!input) throw new Error(`Không tìm thấy ô tên Giấy tờ khác cho "${componentName}".`);
    setNativeValue(input, componentName, { typing: true, commit: true });
    await sleep(150);
    return row;
  }

  function otherListFileAttachedName(row) {
    const fileInput = otherListFileInput(row);
    const textInput = fileInput?.closest?.(".input-group")?.querySelector?.('input[readonly="readonly"], input[readonly]');
    const name = String(textInput?.value || "").trim() || fileInput?.files?.[0]?.name || "";
    return name.split(/[\\/]/).pop();
  }

  async function attachOneFileToOtherListFile(payloadFile, planItem = {}) {
    const componentName = planItem.componentName || planItem.documentName || attachmentDocumentName(payloadFile);
    const file = dataUrlToFile(payloadFile, planItem.documentName || componentName);
    // Đính kèm lại: dòng đã mang tệp nguồn này (theo tên nó từng lên cổng), hoặc — chưa nhớ — dòng cùng tên giấy tờ
    // mang trọn tên tệp → không thêm dòng mới (mỗi lượt sẽ đẻ thêm một bản).
    const memory = readUploadedNames();
    const remembered = !!(memory[attachSourceKey(file)] || []).length;
    const existing = otherListFileRows().find((candidate) => {
      const shown = attpDocFingerprint(otherListFileAttachedName(candidate));
      if (!shown || shownIndexForFile([shown], file, memory) < 0) return false;
      return remembered || attachmentKeyEquals(otherListFileNameInput(candidate)?.value, componentName);
    });
    if (existing) {
      markAttachmentResult(existing, true);
      return { ok: true, method: "other-listfile", attached: 0, fileNames: [], skippedNames: [file.name] };
    }
    const row = await ensureOtherListFileRow(componentName);
    const input = otherListFileInput(row);
    if (!input) {
      return { error: `Không tìm thấy input file Giấy tờ khác cho "${componentName}".`, fileNames: [] };
    }
    // GÁN THẲNG trước: trên cổng iGate VNPT (Lai Châu/Lào Cai) bấm option "Chọn tệp tin" MỞ HỘP THOẠI FILE
    // của hệ điều hành (chặn UI). Chỉ bấm khi gán hụt, và không bao giờ bấm với bảng chia nhánh.
    let ok = setFilesOnInput(input, [file], { assumeConsumed: true });
    if (!ok && !planItem.noChooserClick) {
      await chooseBootstrapFileOptionForInput(input);
      ok = setFilesOnInput(input, [file], { assumeConsumed: true });
    }
    await sleep(500);
    markAttachmentResult(row, ok);
    if (!ok) return { error: `Không gắn được file vào Giấy tờ khác "${componentName}".`, fileNames: [file.name] };
    rememberUploadedFiles([file]);
    return { ok: true, method: "other-listfile", attached: 1, fileNames: [file.name] };
  }

  // Form đính kèm kiểu BẢNG + MENU (vd khai sinh liên thông): mỗi dòng có nút mat-menu-trigger
  // "Chọn tệp tin"; bấm mở mat-menu (overlay render lazy) chứa input[type=file] ẩn (#fileDinhKem).
  function menuSlotTriggers() {
    return Array.from(document.querySelectorAll("button.mat-menu-trigger")).filter((b) =>
      foldChoiceText(nodeText(b)).includes("chon tep tin")
    );
  }

  // Text của dòng (tên giấy tờ) chứa nút "Chọn tệp tin" — để khớp đúng ô theo nội dung.
  function menuSlotRowText(trigger) {
    const row =
      trigger.closest("tr") ||
      trigger.closest("li, [class*='ng-star-inserted']") ||
      trigger.parentElement;
    return foldChoiceText(nodeText(row || trigger));
  }

  function findMenuSlotTrigger(item, usedTriggers) {
    const all = menuSlotTriggers();
    if (!all.length) return null;
    const free = all.filter((b) => !usedTriggers.has(b));
    // GPXD có nhiều dòng bản vẽ gần giống nhau; STT13 cũng chứa "02 bộ bản vẽ..."
    // nên ưu tiên slotIndex đã map từ BE để tránh match nhầm trước STT27.
    const idx = Number.isInteger(item.slotIndex) ? item.slotIndex : 0;
    if (String(item.slotKey || "").startsWith("gpxd_") && all[idx] && !usedTriggers.has(all[idx])) {
      return all[idx];
    }
    // 1) Ưu tiên khớp theo NỘI DUNG dòng (tên giấy tờ) — bền vững với số dòng/thứ tự nút.
    const keywords = fixedSlotKeywords(item);
    if (keywords.length) {
      const byText = free.find((b) => {
        const text = menuSlotRowText(b);
        return keywords.some((kw) => text.includes(kw));
      });
      if (byText) return byText;
    }
    // 2) Fallback theo VỊ TRÍ (slotIndex) trên danh sách đầy đủ.
    if (all[idx] && !usedTriggers.has(all[idx])) return all[idx];
    // 3) Fallback cuối: ô trống đầu tiên.
    return free[0] || null;
  }

  function openMenuPanels() {
    return Array.from(
      document.querySelectorAll(
        ".cdk-overlay-container .mat-menu-panel, .cdk-overlay-container .mat-mdc-menu-panel"
      )
    );
  }

  async function openMenuGetFileInput(trigger) {
    // Chụp tập panel đang mở TRƯỚC khi click để nhận diện panel mới của đúng trigger này.
    const before = new Set(openMenuPanels().map((p) => p.id).filter(Boolean));
    trigger.click(); // mở mat-menu → overlay render input ẩn
    return await waitFor(() => {
      // 1) Panel gắn ĐÚNG trigger này qua aria-controls (chuẩn nhất, tránh lấy nhầm panel dòng khác).
      const ctrl = trigger.getAttribute("aria-controls");
      let panel = ctrl ? document.getElementById(ctrl) : null;
      // 2) Hoặc panel MỚI xuất hiện (không thuộc tập trước click); chỉ lấy panel duy nhất nếu còn 1.
      if (!panel) {
        const panels = openMenuPanels();
        panel = panels.find((p) => p.id && !before.has(p.id)) || (panels.length === 1 ? panels[0] : null);
      }
      return panel ? panel.querySelector('input[type="file"]') : null;
    }, 3000);
  }

  async function closeOpenMenu() {
    const backdrop = document.querySelector(".cdk-overlay-backdrop");
    if (backdrop) backdrop.click();
    else document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    // Đợi overlay đóng HẲN: nếu không, dòng kế tiếp mở menu khi panel dòng trước còn đang đóng
    // → querySelector trả panel cũ → bơm nhầm file vào dòng trước.
    await waitFor(() => openMenuPanels().length === 0, 1500);
  }

  // Tên tệp đặt theo phân loại LLM có thể khác giữa hai lượt đính kèm → chống trùng phải lần từ tệp NGUỒN (tên gốc + cỡ)
  // về tên nó đã lên cổng ở trang này, không so tên mới với dòng. Nhớ trong sessionStorage của tab (sống qua F5).
  const UPLOADED_NAMES_KEY = "hcc_attach_uploaded_names";

  function attachSourceKey(file) {
    const payload = ATTACH_FILE_SOURCE.get(file);
    if (!payload) return "";
    // Theo host, không theo đường dẫn: cổng SPA đổi URL giữa các bước; tệp phải còn hiện trên dòng mới được bỏ qua.
    return `${location.host}|${payload.name || ""}|${String(payload.dataUrl || "").length}`;
  }

  function readUploadedNames() {
    try { return JSON.parse(sessionStorage.getItem(UPLOADED_NAMES_KEY) || "{}") || {}; } catch { return {}; }
  }

  function rememberUploadedFiles(files) {
    const memory = readUploadedNames();
    for (const file of files) {
      const key = attachSourceKey(file);
      if (key) memory[key] = [...new Set([...(memory[key] || []), file.name])].slice(-5);
    }
    const keys = Object.keys(memory);
    for (const key of keys.slice(0, Math.max(0, keys.length - 200))) delete memory[key];
    try { sessionStorage.setItem(UPLOADED_NAMES_KEY, JSON.stringify(memory)); } catch { /* bị chặn → chỉ mất chống trùng */ }
  }

  // Vị trí tệp đang hiện (fingerprint) mà tệp này đã chiếm, -1 nếu chưa có.
  //  - Đã nhớ tệp nguồn: so với các tên nó từng lên cổng; cổng cắt ngắn tên hiển thị ("…khuyết ....pdf") → nhận tiền tố.
  //  - Chưa nhớ: chỉ trùng TRỌN tên — nhiều tệp khác nhau có thể cùng nhãn, bỏ nhầm là sót tệp.
  function shownIndexForFile(shown, file, memory) {
    // Cổng Bộ Công an đổi tên tệp đã đính thành "<tên>_<mốc giờ 10/13 số>.pdf" → so cả bản bỏ mốc giờ (như trợ lý).
    const stampless = (fp) => [fp, ...[10, 13].filter((n) => fp.length > n + 5 && new RegExp(`\\d{${n}}$`).test(fp))
      .map((n) => fp.slice(0, -n))];
    const remembered = (memory[attachSourceKey(file)] || []).map(attpDocFingerprint);
    if (remembered.length) {
      return shown.findIndex((fp) => remembered.some((name) => stampless(fp).includes(name)
        || (fp.length >= 12 && name.startsWith(fp))));
    }
    const own = attpDocFingerprint(file.name);
    return shown.findIndex((fp) => stampless(fp).includes(own));
  }

  // eForm Nth cổng Bộ Công an (hộ chiếu, con dấu, thị thực, thẻ tạm trú): tệp đã đính của một dòng nằm ở
  // ul[id^="ul_file_info_"] > li = [span.download-file][span.trash-file title="Remove this file" > i.fa-trash-o]
  // [a.file-info] (DOM thật 19/11). Cổng nhận thêm bản trùng chứ không thay → "Đính kèm lại" ra hai tệp cùng dòng.
  // Trước khi gắn tệp mới: bấm thùng rác các tệp cũ KHÔNG thuộc lượt này (tệp cùng tên, bỏ mốc giờ, thì giữ).
  const BCA_NTH_HOST = "dichvucong.bocongan.gov.vn";
  const BCA_NTH_FILE_ITEMS = 'ul[id^="ul_file_info_"] > li';
  const BCA_NTH_TRASH = 'span.trash-file, [title="Remove this file"], i.fa-trash-o, i.fa-trash';
  const BCA_NTH_DIALOGS = ".modal.in, .modal.show, .bootbox, .jconfirm-box, .swal2-popup, [role='dialog'], [role='alertdialog']";

  async function clearBcaNthStaleFiles(row, files) {
    if (location.hostname !== BCA_NTH_HOST || !row) return 0;
    const memory = readUploadedNames();
    const keep = (li) => {
      const fp = attpDocFingerprint(nodeText(li.querySelector("a.file-info") || li));
      return files.some((file) => shownIndexForFile([fp], file, memory) >= 0);
    };
    let removed = 0;
    const failed = new Set();
    for (let guard = 0; guard < 10; guard++) {
      const li = Array.from(row.querySelectorAll(BCA_NTH_FILE_ITEMS))
        .find((item) => !failed.has(item) && item.querySelector(BCA_NTH_TRASH) && !keep(item));
      if (!li) break;
      const icon = li.querySelector(BCA_NTH_TRASH);
      const button = icon.closest("span.trash-file, a, button") || icon;
      const dialogsBefore = new Set(Array.from(document.querySelectorAll(BCA_NTH_DIALOGS)).filter(isVisible));
      button.click();
      const gone = () => !li.isConnected || !isVisible(li);
      // Cổng có thể hỏi lại "Bạn có chắc muốn xóa?" → chỉ bấm hộp MỚI mọc sau cú bấm.
      const dialog = await waitFor(() => Array.from(document.querySelectorAll(BCA_NTH_DIALOGS))
        .find((d) => isVisible(d) && !dialogsBefore.has(d)) || (gone() ? "gone" : null), 2000, 100);
      if (dialog && dialog !== "gone") {
        const yes = findButtonByText(dialog, ["Đồng ý", "Xác nhận", "Xóa", "Xoá", "Có", "OK"]);
        if (yes) { yes.click(); await sleep(300); }
      }
      if (await waitFor(gone, 4000, 100)) removed++;
      else failed.add(li); // không gỡ được → bỏ qua, tránh lặp vô hạn
    }
    if (removed || failed.size) console.log("[AutoFill-FixedSlot] gỡ tệp cũ (Bộ Công an)", { removed, failed: failed.size });
    return removed;
  }

  // Đính kèm lại: tệp đã nằm trên dòng thì không gắn nữa (cổng nhận thêm bản trùng chứ không thay).
  function filesNotOnRow(row, files) {
    const shown = attpRowAttachedFingerprints(row);
    const memory = readUploadedNames();
    return files.filter((file) => {
      const at = shownIndexForFile(shown, file, memory);
      if (at < 0) return true;
      shown.splice(at, 1); // mỗi tệp đang hiện chỉ đỡ cho MỘT tệp
      return false;
    });
  }

  // Cổng tải tệp lên File Service rồi mới vẽ tên tệp lên dòng. Cùng mốc với "dòng nhận file" của ví: hụt mà tệp lên
  // muộn thì lượt đính lại thấy tên trên dòng, không gắn trùng.
  const FIXED_SLOT_LAND_TIMEOUT_MS = 8000;

  // Bằng chứng tệp đã lên cổng ở ô input cố định: tên tệp hiện trên dòng — chữ trên chip/link của ô, hoặc ô readonly
  // kiểu bootstrap-filestyle (tên tệp nằm trong value, không trong textContent).
  function fixedSlotFilesLanded(row, files) {
    const missing = filesNotOnRow(row, files);
    if (!missing.length) return true;
    const shown = Array.from(row?.querySelectorAll?.("input[readonly]") || [])
      .map((el) => attpDocFingerprint(String(el.value || "").split(/[\\/]/).pop()))
      .filter((fp) => fp.length >= 6);
    const memory = readUploadedNames();
    return missing.every((file) => shownIndexForFile(shown, file, memory) >= 0);
  }

  const ATTACH_LANDED_STYLE_ID = "hcc-attach-landed-style";

  // Tô xanh + dấu ✓ đúng chip tên tệp đã lên cổng (viền <tr> không hiện trên bảng của cổng nên tô ô chứa chip).
  function markLandedFileChips(row, files) {
    if (!document.getElementById(ATTACH_LANDED_STYLE_ID)) {
      const st = document.createElement("style");
      st.id = ATTACH_LANDED_STYLE_ID;
      st.textContent = ".hcc-attach-landed{color:#2e7d32 !important;font-weight:600 !important}"
        + ".hcc-attach-landed::before{content:\"\\2713  \";color:#2e7d32;font-weight:700}";
      (document.head || document.documentElement).appendChild(st);
    }
    const memory = readUploadedNames();
    const fileRe = /\.(pdf|jpe?g|png|webp|docx?|xlsx?)\b/i;
    const chips = Array.from(row?.querySelectorAll?.("*") || []).filter((el) => !el.children.length
      && fileRe.test(el.textContent || "")
      && files.some((file) => shownIndexForFile([attpDocFingerprint(el.textContent)], file, memory) >= 0));
    chips.forEach((el) => el.classList.add("hcc-attach-landed"));
    const cells = new Set(chips.map((el) => el.closest("td") || row));
    if (!cells.size) cells.add(row);
    cells.forEach((cell) => markAttachmentResult(cell, true));
  }

  // Đính kèm cho thủ tục có ô upload cố định: bơm thẳng file vào input ẩn của đúng hàng, không qua
  // modal "ví giấy tờ". Hỗ trợ 2 dạng: (1) input cạnh .btn_upload (vd mai táng); (2) bảng + menu
  // "Chọn tệp tin" (vd khai sinh liên thông). Gom nhiều file cùng 1 ô (input multiple) nếu có.
  async function attachFilesByFixedSlot(payloadFiles, attachments) {
    const attachedNames = [];
    const skippedNames = [];
    const errors = [];
    const usedInputs = new Set();
    const usedTriggers = new Set();
    const failedSlots = [];
    const fail = (item, message) => {
      errors.push(message);
      const label = String(item.slotName || item.componentName || "");
      failedSlots.push((label.match(/^[a-z]-\d+/) || [])[0] || label.slice(0, 40));
    };

    const bySlot = new Map();
    attachments.forEach((item, i) => {
      const key = item.repeatUpload
        ? `${item.slotKey || `idx-${item.slotIndex}`}-repeat-${i}`
        : item.slotKey || `idx-${item.slotIndex}`;
      if (!bySlot.has(key)) bySlot.set(key, { item, indices: [] });
      bySlot.get(key).indices.push(i);
    });
    // Cổng tick sẵn mọi dòng (bảng 29 dòng GPXD, dvc.moc Bộ Xây dựng): dòng tick mà trống chặn chuyển bước → bỏ tích
    // hết trước khi đính, dòng nào đính được thì tích lại.
    const untick = attachments.some((item) => item.untickUnplannedRows);
    if (untick) await uncheckAllAttpRows();

    for (const { item, indices } of bySlot.values()) {
      const slotLabel = item.slotName || item.componentName || "";
      const files = dataUrlFilesForBatch(indices
        .map((i) => ({ payload: payloadForPlanItem(payloadFiles, attachments[i], i), documentName: attachments[i].documentName }))
        .filter((entry) => entry.payload));
      if (!files.length) {
        fail(item, `Không tìm thấy file cho ô "${slotLabel}".`);
        continue;
      }
      const fileNames = files.map((f) => f.name);

      // (1) Ô upload trực tiếp: input ẩn cạnh .btn_upload (vd mai táng).
      let input = findFixedSlotInput(item, usedInputs);
      if (input && item.tickRow) {
        const row = input.closest("tr");
        await tickFixedSlotRow(row);
        // Tích có thể làm cổng dựng lại ô upload của dòng → lấy lại input còn gắn trong DOM.
        if (!input.isConnected && row?.isConnected) {
          input = Array.from(row.querySelectorAll('input[type="file"]')).find(isUploadSlotInput) || null;
        }
      }
      if (input) {
        if (!item.repeatUpload) usedInputs.add(input);
        console.log("[AutoFill-FixedSlot] attaching (input)", { slotIndex: item.slotIndex, slotName: slotLabel, fileNames });
        // GÁN THẲNG bằng DataTransfer TRƯỚC (input ẩn vẫn set được). Nếu đã gán → KHÔNG click "Chọn tệp tin":
        // ở cổng Lai Châu click option đó MỞ HỘP THOẠI FILE GỐC của OS (thừa, chặn UI). Chỉ khi gán hụt
        // (cổng chỉ nhận file sau khi mở dropdown, vd mai táng) mới click rồi thử lại.
        // assumeConsumed: form mai táng reset input.files sau khi đọc → lấy kết quả gán trước dispatch.
        const slotRow = input.closest("tr");
        const markTarget = input.closest("tr") || input.closest("td") || input.parentElement || input;
        await clearBcaNthStaleFiles(slotRow || markTarget, files);
        const pending = filesNotOnRow(markTarget, files);
        skippedNames.push(...fileNames.filter((name) => !pending.some((f) => f.name === name)));
        if (!pending.length) {
          markAttachmentResult(markTarget, true);
          continue;
        }
        let ok = setFilesOnInput(input, pending, { assumeConsumed: true });
        if (!ok && !item.sectionHeader && !item.noChooserClick) {
          await chooseBootstrapFileOptionForInput(input);
          ok = setFilesOnInput(input, pending, { assumeConsumed: true });
        }
        // Gán được vào input chưa phải là đã lên cổng: cổng tải tệp lên File Service bất đồng bộ và có thể hỏng
        // im lặng. Chỉ nhận thành công khi tên tệp hiện trên dòng. Nhớ tệp nguồn trước để so khớp chịu được tên
        // bị cổng cắt ngắn khi hiển thị.
        const liveRow = () => (markTarget.isConnected ? markTarget
          : findFixedSlotInput(item, new Set())?.closest("tr") || markTarget);
        const assigned = ok;
        if (ok) {
          rememberUploadedFiles(pending);
          ok = !!(await waitFor(() => fixedSlotFilesLanded(liveRow(), pending), FIXED_SLOT_LAND_TIMEOUT_MS, 300));
        }
        if (ok) markLandedFileChips(liveRow(), pending);
        else markAttachmentResult(liveRow(), false);
        if (ok && untick && slotRow) await tickAttpRowCheckbox(slotRow);
        if (ok && item.soBan) setFixedSlotRowCopies(slotRow, item.soBan);
        if (ok) attachedNames.push(...pending.map((f) => f.name));
        else if (assigned) fail(item, `Cổng chưa ghi nhận tệp ở ô "${slotLabel}" — tên tệp không hiện trên dòng.`);
        else fail(item, `Không gắn được file vào ô "${slotLabel}".`);
        continue;
      }

      // Dòng khoanh theo nhánh: không có input trong nhánh thì báo lỗi, KHÔNG rơi xuống menu (fallback
      // "ô trống đầu tiên" sẽ đính nhầm sang nhánh khác).
      if (item.sectionHeader) {
        fail(item, `Không tìm thấy ô đính kèm "${slotLabel}".`);
        continue;
      }

      // (2) Ô kiểu bảng + menu: mở "Chọn tệp tin" → input ẩn trong overlay (vd khai sinh liên thông).
      const trigger = findMenuSlotTrigger(item, usedTriggers);
      if (trigger) {
        if (!item.repeatUpload) usedTriggers.add(trigger);
        const markTarget = trigger.closest("tr") || trigger.closest("td") || trigger.parentElement || trigger;
        await clearBcaNthStaleFiles(markTarget, files);
        const pending = filesNotOnRow(markTarget, files);
        skippedNames.push(...fileNames.filter((name) => !pending.some((f) => f.name === name)));
        if (!pending.length) {
          markAttachmentResult(markTarget, true);
          continue;
        }
        console.log("[AutoFill-FixedSlot] attaching (menu)", {
          slotIndex: item.slotIndex, slotName: slotLabel, fileNames: pending.map((f) => f.name),
        });
        const menuInput = await openMenuGetFileInput(trigger);
        if (!menuInput) {
          await closeOpenMenu();
          fail(item, `Không mở được ô đính kèm "${slotLabel}".`);
          continue;
        }
        let ok = setFilesOnInput(menuInput, pending, { assumeConsumed: true });
        await sleep(500);
        await closeOpenMenu();
        // Như ô input: chỉ nhận thành công khi tên tệp hiện trên dòng (cổng cập nhật bất đồng bộ nên dò bằng poll).
        const assigned = ok;
        if (ok) {
          rememberUploadedFiles(pending);
          ok = !!(await waitFor(() => fixedSlotFilesLanded(markTarget, pending)
            || pending.every((f) => menuSlotRowText(trigger).includes(foldChoiceText(f.name))),
          FIXED_SLOT_LAND_TIMEOUT_MS, 300));
        }
        if (ok && untick && trigger.closest("tr")) await tickAttpRowCheckbox(trigger.closest("tr"));
        if (ok) markLandedFileChips(markTarget, pending);
        else markAttachmentResult(markTarget, false);
        if (ok) attachedNames.push(...pending.map((f) => f.name));
        else if (assigned) fail(item, `Cổng chưa ghi nhận tệp ở ô "${slotLabel}" — tên tệp không hiện trên dòng.`);
        else fail(item, `Không gắn được file vào ô "${slotLabel}".`);
        continue;
      }

      fail(item, `Không tìm thấy ô đính kèm "${slotLabel}".`);
    }

    if (errors.length) {
      console.warn("[AutoFill-FixedSlot] lỗi đính kèm", errors);
      // Bảng chia nhánh: ô nào không đính được thì BỎ QUA, vẫn tính là xong nếu có ít nhất một tệp vào được.
      if (attachments.some((it) => it.sectionHeader) && (attachedNames.length || skippedNames.length)) {
        return {
          ok: true,
          method: "fixed-slot",
          attached: attachedNames.length,
          skipped: skippedNames.length,
          fileNames: attachedNames,
          skippedNames,
          failedNames: failedSlots.map((label) => `ô ${label}`),
        };
      }
      return {
        // Bảng chia nhánh (Lào Cai): nhiều lỗi nối dài > 160 ký tự sẽ bị friendlyError thay bằng câu chung
        // → báo gọn các ô hỏng, chi tiết để console.
        error: attachments.some((it) => it.sectionHeader)
          ? `Chưa đính kèm được ô: ${failedSlots.join(", ")}.`
          : errors.join("; "),
        attached: attachedNames.length,
        skipped: skippedNames.length,
        fileNames: attachedNames,
        skippedNames,
      };
    }
    return {
      ok: true,
      method: "fixed-slot",
      attached: attachedNames.length,
      skipped: skippedNames.length,
      fileNames: attachedNames,
      skippedNames,
    };
  }

  // Chế độ TÁCH HỒ SƠ (split): ép mọi file về STT1 (dòng "Bản chính giấy tờ…"), KHÔNG thêm dòng.
  // Mỗi hồ sơ chỉ 1 file → file khác thuộc hồ sơ/tab khác (popup + background điều phối).
  function forceRow1PlanItem(item, procedure = "") {
    // CHỈ chứng thực chữ ký có cấu trúc STT1=tài liệu, STT2=giấy tùy thân: giấy tùy thân PHẢI vào STT2.
    // Chứng thực bản sao tách mỗi tài liệu thành một hồ sơ riêng nên cả CCCD cũng vào STT1 của tab đó.
    // Case bản dịch đặt forceFirstRow vì tên file có thể chứa chữ "CCCD" nhưng vẫn là tài liệu hàng 1.
    if (
      procedure === "chung-thuc-chu-ky" &&
      !item?.forceFirstRow &&
      isIdentityAttachmentItem(item)
    ) {
      const row2 = findAttachmentRows()[1] || null;
      const name2 = row2 ? attachmentComponentName(row2) : "";
      return {
        ...item,
        target: "existing",
        componentIndex: 2,
        needsAddComponent: false,
        appendOnOccupied: false,
        componentName: name2 || item?.componentName || "",
      };
    }
    const row1 = findCopyCertificationAttachmentRow() || findAttachmentRows()[0] || null;
    const name1 = row1 ? attachmentComponentName(row1) : "";
    return {
      ...item,
      target: "existing",
      componentIndex: 1,
      needsAddComponent: false,
      appendOnOccupied: false, // STT1 đã có file → KHÔNG thêm dòng mới (giữ 1 hồ sơ 1 file)
      componentName: name1 || item?.componentName || "",
    };
  }

  // ===== Engine đính kèm bảng-checkbox (Form.io/Angular CDK table, vd ATTP cấp lại — Bộ Công Thương) =====
  // Mỗi dòng giấy tờ: mat-checkbox (chọn) + rdo_File (Bản chính/Bản sao) + ô upload input[type=file] (ở CUỐI
  // dòng, KHÔNG phải cells[2] như findAttachmentFileInput mặc định). Khớp dòng bằng componentName (substring
  // fold). Với target "attp-row": tick checkbox → chọn loại bản → set file vào input trong dòng.
  async function tickAttpRowCheckbox(row) {
    const cell = row.cells?.[1] || row.cells?.[0] || row;
    const cb = cell.querySelector('input[type="checkbox"]') || row.querySelector('input[type="checkbox"]');
    if (!cb || cb.checked) return;
    const clickable = cb.closest("mat-checkbox") || cb.closest("label") || cb;
    clickable.click();
    await sleep(200);
    if (!cb.checked) {
      cb.checked = true;
      cb.dispatchEvent(new Event("input", { bubbles: true }));
      cb.dispatchEvent(new Event("change", { bubbles: true }));
    }
  }

  // Ngược với tickAttpRowCheckbox: dòng cổng tick SẴN nhưng hồ sơ không có giấy tờ đó (BE gửi
  // untickRows, vd "Giấy phép lao động … đối với người nước ngoài") → bỏ tick. KHÔNG đụng dòng đã có tệp.
  async function untickAttpRowCheckbox(row) {
    const cell = row.cells?.[1] || row.cells?.[0] || row;
    const cb = cell.querySelector('input[type="checkbox"]') || row.querySelector('input[type="checkbox"]');
    if (!cb || !cb.checked || attpRowAttachedFingerprints(row).length) return false;
    const clickable = cb.closest("mat-checkbox") || cb.closest("label") || cb;
    clickable.click();
    await sleep(200);
    if (cb.checked) {
      cb.checked = false;
      cb.dispatchEvent(new Event("input", { bubbles: true }));
      cb.dispatchEvent(new Event("change", { bubbles: true }));
    }
    return true;
  }

  // Cổng tick sẵn MỌI dòng (dvc.moc Bộ Xây dựng) → dòng không đính bị coi là bắt buộc khi chuyển bước. BE gửi
  // untickUnplannedRows → bấm "Chọn/Bỏ chọn tất cả" tới khi không còn dòng tick (ô đang lửng thì lần 1 tick hết,
  // lần 2 bỏ hết). Đã có dòng mang tệp (bấm Đính kèm lần 2) thì KHÔNG bấm: bỏ chọn tất cả bỏ tick cả dòng đó.
  async function uncheckAllAttpRows() {
    const rows = findAttachmentRows();
    if (!rows.length || rows.some((row) => attpRowAttachedFingerprints(row).length)) return false;
    const rowBox = (row) => {
      const cell = row.cells?.[1] || row.cells?.[0] || row;
      return cell.querySelector('input[type="checkbox"]') || row.querySelector('input[type="checkbox"]');
    };
    const anyRowChecked = () => findAttachmentRows().some((row) => !!rowBox(row)?.checked);
    const header = document.querySelector(".check-all-checkbox mat-checkbox, .check-all-checkbox input[type='checkbox']");
    if (header) {
      for (let i = 0; i < 2 && anyRowChecked(); i++) {
        (header.querySelector("label") || header).click();
        await sleep(300);
      }
    } else {
      // Cổng không có ô "Chọn/Bỏ chọn tất cả" (dvc.moet Bộ GD&ĐT) → bỏ tick từng dòng đang tick.
      for (const row of findAttachmentRows()) {
        const cb = rowBox(row);
        if (!cb?.checked) continue;
        (cb.closest("mat-checkbox") || cb.closest("label") || cb).click();
        await sleep(150);
      }
    }
    return !anyRowChecked();
  }

  async function setAttpRowLoaiBan(row, loaiBan) {
    const want = foldChoiceText(loaiBan || "");   // "ban chinh" | "ban sao"
    if (!want) return;
    const radios = Array.from(row.querySelectorAll("mat-radio-button"));
    const target = radios.find((r) => foldChoiceText(nodeText(r)).includes(want));
    if (!target) return;
    const input = target.querySelector('input[type="radio"]');
    if (input?.checked || target.classList.contains("mat-radio-checked")) return;
    (target.querySelector("label") || target).click();
    await sleep(150);
  }

  // Fingerprint tên tài liệu: bỏ đuôi file + mọi ký tự KHÔNG phải chữ/số (khoảng trắng, "_", ".", "…",
  // "/") → chuỗi chữ-số thuần. Nhờ vậy so khớp được bất kể dấu phân cách hay tên bị cắt ngắn khi hiển thị.
  function attpDocFingerprint(value) {
    return foldChoiceText(value || "").replace(/\.[a-z0-9]{2,5}$/i, "").replace(/[^a-z0-9]/g, "");
  }

  // Ô upload của dòng. Cổng MAE (gia hạn CCHN thú y…) có HAI khối uploadBtn: "Scan tệp tin" đứng TRƯỚC,
  // "Chọn tệp tin" (button.btn_upload + input multiple) đứng SAU — querySelector trần trúng input của Scan
  // nên tệp không lên. Lấy input mà khối bọc gần nhất CHỈ có nút "Chọn tệp tin".
  function attpRowUploadInput(row) {
    const inputs = Array.from(row?.querySelectorAll?.('input[type="file"]') || []);
    if (inputs.length <= 1) return inputs[0] || null;
    const isChooser = (el) => {
      const text = foldChoiceText(nodeText(el));
      return !text.includes("scan") && (text.includes("chon tep") || el.classList?.contains("btn_upload"));
    };
    for (const input of inputs) {
      for (let node = input.parentElement; node && node !== row; node = node.parentElement) {
        const buttons = Array.from(node.querySelectorAll("button, a"));
        if (!buttons.length) continue;
        if (buttons.every(isChooser)) return input;
        break;
      }
    }
    // Không nhận ra nút: "Chọn tệp tin" luôn đứng sau "Scan tệp tin".
    return inputs[inputs.length - 1];
  }

  // Đọc fingerprint các file ĐÃ đính trong ô đính kèm của dòng. Ô đính kèm là ô chứa input[type=file]
  // (ở cổng Đà Nẵng/Bộ Xây dựng là CỘT CUỐI, KHÁC cells[2] = cột "Loại bản") → không dùng rowAttachedFileName.
  function attpRowAttachedFingerprints(row) {
    const input = attpRowUploadInput(row);
    const cell = (input && input.closest('td, th, mat-cell, [role="cell"], [role="gridcell"]')) || row;
    if (!cell) return [];
    const fileRe = /\.(pdf|jpe?g|png|webp|docx?|xlsx?)\b/i;
    // eForm Nth Bộ Công an: tệp đã đính = ul[id^="ul_file_info_"] > li. Bấm thùng rác thì cổng ẩn / gỡ dần li, chữ tên
    // tệp có thể còn trong DOM → chỉ đếm li đang hiện, nếu không "Đính kèm lại" tưởng tệp vẫn còn và bỏ qua (19/11).
    const nthItems = cell.querySelectorAll('ul[id^="ul_file_info_"] > li');
    if (nthItems.length || cell.querySelector('ul[id^="ul_file_info_"]')) {
      return Array.from(nthItems).filter((li) => li.isConnected && isVisible(li))
        .map((li) => attpDocFingerprint(nodeText(li.querySelector("a.file-info") || li)))
        .filter((fp) => fp.length >= 6);
    }
    // Mỗi file hiển thị 1 phần tử LÁ chứa đuôi file; loại nút "Chọn tệp tin" (không có đuôi file).
    const leaves = Array.from(cell.querySelectorAll("*")).filter(
      (el) => !el.children.length && fileRe.test(el.textContent || "")
    );
    const texts = leaves.length ? leaves.map((el) => el.textContent) : [];
    if (!texts.length) {
      const whole = nodeText(cell);
      if (fileRe.test(whole)) texts.push(whole);
    }
    return texts.map(attpDocFingerprint).filter((fp) => fp.length >= 6);
  }

  // Dòng ĐÃ có file trùng tài liệu này chưa? So 24 ký tự đầu (chịu được tên bị cắt "..." khi hiển thị).
  // Tắt đổi tên: tệp lên cổng mang tên gốc → so thêm đúng tên sẽ tải lên (payload), không chỉ documentName.
  function attpRowHasDoc(row, item, payload = null) {
    const names = [item.documentName || item.fileName || ""];
    if (!renameAttachmentFiles && payload) names.push(safeAttachmentFileName(payload, item.documentName));
    const attached = attpRowAttachedFingerprints(row);
    return names.some((name) => {
      const want = attpDocFingerprint(name);
      if (want.length < 6) return false;
      const probe = want.slice(0, 24);
      return attached.some((fp) => fp.startsWith(probe) || probe.startsWith(fp.slice(0, 24)));
    });
  }

  async function attachFilesByAttpRow(payloadFiles, attachments) {
    const fileNames = [];
    const skippedNames = [];
    const errors = [];
    // Gom item theo DÒNG (componentName) — 1 dòng có thể nhận NHIỀU file (vd "sức khỏe" = danh sách + sổ
    // KSK; GCN ATTP = nhiều bản). Set 1 lần với đủ file để không ghi đè lẫn nhau (ô upload là multiple).
    const groups = new Map();
    for (const item of attachments) {
      const key = foldChoiceText(item.componentName || item.documentName || item.fileName || "");
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(item);
    }
    if (attachments.some((item) => item.untickUnplannedRows)) await uncheckAllAttpRows();
    // Dòng cổng tick sẵn mà hồ sơ không có (untickRows) → bỏ tick, trừ dòng chính kế hoạch sắp đính tệp.
    const untickNames = [...new Set(attachments.flatMap((item) => item.untickRows || []))];
    for (const name of untickNames) {
      const row = findAttachmentRowByComponent(name);
      const planned = attachments.some((item) => componentTextMatches(row, item.componentName || ""));
      if (row && !planned) await untickAttpRowCheckbox(row);
    }
    for (const items of groups.values()) {
      const first = items[0];
      const row = await waitFor(
        () => findAttachmentRowByComponent(first.componentName, first.componentIndex),
        2500,
        120
      );
      if (!row) { errors.push(`Không tìm thấy dòng "${first.documentName || first.componentName}".`); continue; }
      row.scrollIntoView?.({ block: "center" });
      // CHỐNG TRÙNG: dòng đã có file trùng tài liệu này (vd bấm "Đính kèm" 2 lần) → bỏ qua, không đính lại.
      const pending = items.filter((item) => {
        if (attpRowHasDoc(row, item, payloadForPlanItem(payloadFiles, item))) {
          skippedNames.push(item.documentName || item.fileName || "");
          return false;
        }
        return true;
      });
      if (!pending.length) { markAttachmentResult(row, true); continue; }
      await tickAttpRowCheckbox(row);
      await setAttpRowLoaiBan(row, first.loaiBan);
      // Ô upload ở CUỐI dòng (không phải cells[2]) → tìm trong cả dòng, đúng ô của nút "Chọn tệp tin".
      const input = attpRowUploadInput(row);
      if (!input) { errors.push(`Dòng "${first.documentName}" không có ô upload.`); continue; }
      const files = [];
      const sent = [];
      for (const item of pending) {
        const payload = payloadForPlanItem(payloadFiles, item);
        if (!payload) { errors.push(`Thiếu file cho "${item.fileName}".`); continue; }
        try { files.push(dataUrlToFile(payload, item.documentName)); sent.push({ item, payload }); }
        catch (e) { console.warn("[AutoFill-Attach] Đọc file lỗi:", item.fileName, e); errors.push(`Không đọc được tệp "${item.fileName}".`); }
      }
      if (!files.length) continue;
      const ok = setFilesOnInput(input, files, { assumeConsumed: true });
      if (!ok) {
        markAttachmentResult(row, false);
        errors.push(`Đính file thất bại cho "${first.documentName}".`);
        await sleep(500);
        continue;
      }
      // Gắn được tệp vào ô chưa có nghĩa cổng đã nhận (cổng MAE từng không tải lên mà dòng vẫn tích): chỉ tính tệp
      // có tên hiện trong ô đính kèm của dòng. Dòng vừa dựng lại thì tìm lại theo tên thành phần.
      const currentRow = () => (row.isConnected ? row : findAttachmentRowByComponent(first.componentName, first.componentIndex));
      const shown = ({ item, payload }) => { const r = currentRow(); return !!r && attpRowHasDoc(r, item, payload); };
      await waitFor(() => sent.every(shown), 8000, 300);
      const landed = sent.filter(shown);
      markAttachmentResult(currentRow() || row, landed.length === sent.length);
      fileNames.push(...landed.map(({ item }) => item.fileName));
      for (const { item } of sent.filter((entry) => !landed.includes(entry))) {
        errors.push(`Cổng chưa nhận tệp "${item.documentName || item.fileName}" vào dòng — chọn tệp lại bằng tay.`);
      }
    }
    return {
      ok: !errors.length,
      method: "attp-row",
      attached: fileNames.length,
      skipped: skippedNames.length,
      fileNames,
      skippedNames,
      errors,
      error: errors.length ? errors.join("; ") : undefined,
    };
  }

  // ===== Đính kèm Cổng DVC quốc gia bản mới (dichvucong.gov.vn/nop-ho-so) =====
  // Bảng "Thành phần hồ sơ": mỗi dòng chỉ có nút icon title="Tải lên file", không có nút "Chọn tệp" hay input
  // riêng; cả bảng dùng CHUNG một input file (không multiple) đặt sau bảng. Bấm nút của dòng để cổng ghi nhớ
  // dòng đang chọn (không có user activation nên hộp chọn tệp không bật), rồi gán tệp vào input chung và chờ
  // tên tệp hiện trong ô "Tài liệu đính kèm" (div#profile-component-<i>) của dòng đó. Mỗi lượt một tệp.
  // So title đã bỏ dấu: chuỗi tiếng Việt trên cổng có thể ở dạng NFD, selector `[title="Tải lên file"]` (NFC)
  // sẽ trượt. Không dùng hằng số cấp module: handler message đăng ký từ đầu file, hằng số khai báo ở đây
  // mà phần giữa file lỗi trên một trang nào đó là chạm TDZ và popup báo "Không kết nối được trang".
  function dvcqgUploadButton(row) {
    return Array.from(row?.querySelectorAll?.("button[title]") || [])
      .find((button) => foldChoiceText(button.getAttribute("title")) === "tai len file") || null;
  }

  function isDvcqgSubmitPage() {
    return location.hostname === "dichvucong.gov.vn" && location.pathname.startsWith("/nop-ho-so");
  }

  function dvcqgAttachProbeMessage() {
    const rows = Array.from(document.querySelectorAll("table tbody tr"));
    const withButton = rows.filter((row) => dvcqgUploadButton(row));
    const shown = withButton.filter((row) => isVisible(row));
    return "Chưa thấy bảng thành phần hồ sơ để đính kèm "
      + `(bảng: ${document.querySelectorAll("table").length}, dòng có nút "Tải lên file": ${withButton.length}, `
      + `đang hiển thị: ${shown.length}). Kéo xuống phần THÀNH PHẦN HỒ SƠ rồi bấm lại.`;
  }

  function dvcqgAttachmentRows() {
    return Array.from(document.querySelectorAll("table tbody tr"))
      .filter((row) => dvcqgUploadButton(row) && isVisible(row));
  }

  function dvcqgRowName(row) {
    return nodeText(row.cells?.[1] || row);
  }

  function dvcqgRowFileText(row) {
    return nodeText(row.querySelector('[id^="profile-component-"]') || row.cells?.[4]);
  }

  // Bản copy của tro-ly-nguoi-dan-extension/content/attach-core.js (attachFilesByBcaPlan) — sửa một bên thì port bên kia;
  // khác duy nhất: mở nhóm qua MAIN world bằng CustomEvent thay vì background.
  // ===== Cổng DVC Bộ Công an (đăng ký tạm trú / thường trú): mục "HỒ SƠ ĐÍNH KÈM" ngay trên trang kê khai =====
  // Mục chia 5 nhóm theo trường hợp chỗ ở; bảng giấy tờ của nhóm (#tphs_new_<i>) CHỈ nạp khi bấm vào nhóm
  // (onclick load_table_tphs_new(i)). BE (pipelines/dang_ky_tam_tru/attach) chọn MỘT nhóm, mỗi item target
  // "bca-row": dòng sẵn có chứa chữ `rowKey`, hoặc `newRow` → bấm "+ Thêm mới" của nhóm rồi ghi tên giấy tờ.
  function isBcaPortal() {
    return location.hostname === "dichvucong.dancuquocgia.gov.vn";
  }

  function bcaText(value) {
    return foldChoiceText(String(value || "")).replace(/[^a-z0-9 ]+/g, " ").replace(/\s+/g, " ").trim();
  }

  function bcaGroupRows(container) {
    return Array.from(container?.querySelectorAll("tr") || []).filter((tr) => tr.querySelector('input[type="file"]'));
  }

  // Nút mở nhóm là <a href="javascript:load_table_tphs_new(i);"><p>- Đăng ký tạm trú …</p></a> (crawl 27/10/2026):
  // handler nằm ở HREF. Dò theo chữ thì phải leo lên <a> — bấm div.row bọc ngoài (cũng chứa đúng chữ nhóm) không làm gì.
  function bcaGroupToggle(index, label) {
    const call = `load_table_tphs_new(${index})`;
    const byHandler = Array.from(document.querySelectorAll("a[href], [onclick]")).find((el) =>
      `${el.getAttribute("href") || ""} ${el.getAttribute("onclick") || ""}`.replace(/\s+/g, "").includes(call));
    const want = bcaText(label);
    // Trang khác thủ tục (vd xác nhận thông tin cư trú TT=THUONGTRU_09) có thể đánh số nhóm khác trang thường trú →
    // link đúng số nhưng KHÁC chữ nhóm thì dò lại theo chữ; không thấy mới dùng link theo số.
    if (byHandler && (!want || bcaText(byHandler.textContent).includes(want))) return byHandler;
    const hit = want && Array.from(document.querySelectorAll("a p, a span, a")).find((el) => {
      const text = bcaText(el.textContent);
      return text.includes(want) && text.length <= want.length + 20;
    });
    return hit?.closest("a") || byHandler || null;
  }

  // Số nhóm thật của link mở nhóm (load_table_tphs_new(i)) — null khi link không mang số.
  function bcaToggleIndex(toggle) {
    const match = `${toggle?.getAttribute?.("href") || ""} ${toggle?.getAttribute?.("onclick") || ""}`
      .replace(/\s+/g, "").match(/load_table_tphs_new\((\d+)\)/);
    return match ? Number(match[1]) : null;
  }

  // Bảng của nhóm: trong #tphs_new_<i>, hoặc (cổng vẽ ra chỗ khác) bảng có ô chọn tệp MỚI xuất hiện sau cú bấm.
  function bcaLoadedContainer(index, before) {
    const box = document.getElementById(`tphs_new_${index}`);
    if (bcaGroupRows(box).length) return box;
    const fresh = Array.from(document.querySelectorAll('input[type="file"]'))
      .find((input) => !before.has(input) && input.closest("tr"));
    return fresh ? (fresh.closest("table")?.parentElement || fresh.closest("tr").parentElement) : null;
  }

  // Đổi sang nhóm khác khi bảng của một nhóm đang hiện (mặc định cổng nạp sẵn nhóm 0), load_table_tphs_new hỏi
  // DlgUtil.showConfirm "Các giấy tờ công dân nộp sẽ mất nếu chọn trường hợp … khác. Công dân có đồng ý chuyển?"
  // — phải bấm đồng ý thì bảng mới chuyển sang #tphs_new_<i>. Dò hộp theo câu hỏi rồi lấy nút đồng ý gần nhất.
  const BCA_CONFIRM_LABELS = ["dong y", "co", "ok", "xac nhan", "yes", "chap nhan", "dong y chuyen"];

  function bcaSwitchConfirmButton() {
    const message = Array.from(document.querySelectorAll("div, p, span, td")).find((el) =>
      isVisible(el) && String(el.textContent || "").length < 400
      && bcaText(el.textContent).includes("giay to cong dan nop se mat"));
    for (let scope = message?.parentElement, hops = 0; scope && hops < 8; scope = scope.parentElement, hops++) {
      const button = Array.from(scope.querySelectorAll('button, a.btn, input[type="button"]')).filter(isVisible)
        .find((el) => BCA_CONFIRM_LABELS.includes(bcaText(el.textContent || el.value)));
      if (button) return button;
    }
    return null;
  }

  // Auto Fill không có host_permissions *.gov.vn → không executeScript từ background; nhờ content/bca-datepicker-main.js
  // (MAIN world) gọi load_table_tphs_new(i) qua CustomEvent.
  function bcaLoadGroupInMainWorld(index) {
    const requestId = globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    return new Promise((resolve) => {
      const onResult = (event) => {
        let data;
        try { data = JSON.parse(String(event.detail || "{}")); } catch { return; }
        if (data.requestId !== requestId) return;
        clearTimeout(timer);
        document.removeEventListener("__HCC_BCA_LOAD_GROUP_RESULT__", onResult);
        resolve(data);
      };
      const timer = setTimeout(() => {
        document.removeEventListener("__HCC_BCA_LOAD_GROUP_RESULT__", onResult);
        resolve(null);
      }, 3000);
      document.addEventListener("__HCC_BCA_LOAD_GROUP_RESULT__", onResult);
      document.dispatchEvent(new CustomEvent("__HCC_BCA_LOAD_GROUP_REQUEST__", { detail: JSON.stringify({ requestId, index }) }));
    });
  }

  async function bcaOpenGroup(index, label) {
    const toggle = bcaGroupToggle(index, label);
    index = bcaToggleIndex(toggle) ?? index; // link tìm theo chữ nhóm → dùng số nhóm thật của trang
    const current = document.getElementById(`tphs_new_${index}`);
    if (bcaGroupRows(current).length && isVisible(current)) return current; // đang mở — bấm nữa là đóng lại
    const before = new Set(document.querySelectorAll('input[type="file"]'));
    const loaded = () => bcaLoadedContainer(index, before);
    if (toggle) {
      toggle.scrollIntoView?.({ block: "center" });
      toggle.click(); // MỘT lần: bấm lại là hỏi/chuyển lần nữa
    }
    let triggered = !!toggle;
    let confirmed = false;
    const startedAt = Date.now();
    while (Date.now() - startedAt < 9000) {
      const box = loaded();
      if (box) return box;
      const confirm = confirmed ? null : bcaSwitchConfirmButton();
      if (confirm) {
        confirm.click();
        confirmed = true;
        console.log("[AutoFill-Attach] BCA đồng ý chuyển nhóm giấy tờ", { index });
      } else if (!confirmed && (!triggered || Date.now() - startedAt > 2500)
          && !document.getElementById(`tphs_new_${index}`)?.innerHTML.trim() && !bcaSwitchConfirmButton()) {
        // Bấm link "javascript:" từ content script có thể bị CSP của extension chặn (không hộp hỏi, khung vẫn trống)
        // → nhờ background gọi thẳng load_table_tphs_new(i) trong MAIN world của trang. Chỉ một lần.
        if (triggered !== "main") {
          console.log("[AutoFill-Attach] BCA mở nhóm qua MAIN world", { index, res: await bcaLoadGroupInMainWorld(index) });
          triggered = "main";
        }
      }
      await sleep(200);
    }
    return null;
  }

  // Thủ tục một trường hợp (điều chỉnh thông tin cư trú — BE gửi `bcaPlainTable`): bảng giấy tờ hiện sẵn, không có nhóm
  // để bấm → lấy bảng đang hiện có ô chọn tệp; chưa thấy thì mới thử mở nhóm như thường.
  function bcaVisibleTable() {
    // Bảng giấy tờ của trang (crawl 16/11/2026: div#div_TPHS_OLD > table#tblGiayToDinhKem, ô chọn tệp #fileUpload<i>).
    const known = document.getElementById("tblGiayToDinhKem");
    if (bcaGroupRows(known).length) return known;
    const row = Array.from(document.querySelectorAll("tr"))
      .find((tr) => tr.querySelector('input[type="file"]') && isVisible(tr));
    return row ? (row.closest("table") || row.parentElement) : null;
  }

  // Ô phụ của dòng giấy tờ — Loại giấy tờ (cboKIND_OF_FILE<i>), Số lượng (txtNUM_OF_DOC<i>), Ghi chú (txtNOTE_OF_DOC<i>
  // trang thường trú, txtFILE_NOTE<i> trang tạm trú):
  // BE gửi `rowFields` {kind, count, note}. Ô không có trên dòng thì bỏ qua; Số lượng / Ghi chú chỉ ghi khi đang trống
  // (đính kèm lại không ghi đè chữ cán bộ đã sửa).
  function bcaFillRowFields(row, fields) {
    if (!row || !fields) return;
    const kind = row.querySelector('select[id^="cboKIND_OF_FILE"]');
    if (kind && !kind.disabled && fields.kind) {
      const want = bcaText(fields.kind);
      const option = Array.from(kind.options || []).find((o) => bcaText(o.textContent) === want);
      if (option && kind.value !== option.value) {
        kind.value = option.value;
        kind.dispatchEvent(new Event("change", { bubbles: true }));
      }
    }
    for (const [prefixes, value] of [[["txtNUM_OF_DOC"], fields.count], [["txtNOTE_OF_DOC", "txtFILE_NOTE"], fields.note]]) {
      const input = row.querySelector(prefixes.map((p) => `input[id^="${p}"], textarea[id^="${p}"]`).join(", "));
      // Cổng điền sẵn Số lượng "0" — coi như trống.
      const current = String(input?.value || "").trim();
      if (input && value && !input.disabled && (!current || current === "0")) {
        setNativeValue(input, String(value), { typing: false, commit: true });
      }
    }
  }

  // Ô tích "Chọn giấy tờ" của dòng: cổng dùng bootstrap-table, ô đầu dòng là td.bs-checkbox ẨN (btSelectItem, dòng đã
  // "selected") — tích nhầm ô đó thì ô thật chkIS_COMPULSORY<i> vẫn trống. Có ô chkIS_COMPULSORY thì dùng nó.
  function bcaRowCheckbox(row) {
    return row.querySelector('input[type="checkbox"][id^="chkIS_COMPULSORY"]')
      || Array.from(row.querySelectorAll('input[type="checkbox"]')).find((box) => !box.closest("td.bs-checkbox"))
      || row.querySelector('input[type="checkbox"]');
  }

  function bcaAddRowButton(container) {
    // Nút "+ Thêm mới" của cổng là #btnDocument (load_table_tphs_new ẩn/hiện nó theo bảng giấy tờ của nhóm).
    const byId = document.getElementById("btnDocument");
    if (byId && isVisible(byId)) return byId;
    // Trang đăng ký thường trú: nút "Thêm" (a#add_gtdk[title="Thêm"], id lặp) chỉ có ở DÒNG CUỐI của bảng.
    const lastRowAdd = Array.from(container?.querySelectorAll('a[title="Thêm"], #add_gtdk') || []).filter(isVisible).pop();
    if (lastRowAdd) return lastRowAdd;
    for (let scope = container, hops = 0; scope && hops < 4; scope = scope.parentElement, hops++) {
      const button = Array.from(scope.querySelectorAll('button, a, input[type="button"]'))
        .find((el) => bcaText(el.textContent || el.value).includes("them moi"));
      if (button) return button;
    }
    return null;
  }

  async function bcaAddRow(container, name) {
    const button = bcaAddRowButton(container);
    if (!button) return null;
    const before = bcaGroupRows(container).length;
    button.click(); // MỘT lần, bấm 2 lần là thêm 2 dòng
    const row = await waitFor(() => {
      const rows = bcaGroupRows(container);
      return rows.length > before ? rows[rows.length - 1] : null;
    }, 4000, 150);
    if (!row) return null;
    const nameInput = bcaRowNameInput(row);
    if (nameInput) setNativeValue(nameInput, name, { typing: false, commit: true });
    return row;
  }

  // Ô "Tên giấy tờ" của dòng thêm mới = ô nhập gần nhất TRƯỚC ô chọn "Hình thức giấy tờ" (cboFILE_TYPE<i>). Dòng có
  // ô ẩn + cột STT ở đầu và ô tên không khai type="text" → đừng đoán theo số cột hay theo [type=text] (trượt sang Ghi chú).
  function bcaRowNameInput(row) {
    // Trang đăng ký thường trú: ô tên dòng thêm mới là input#txtNAME_FILE<i> (dòng sẵn có là <p> cùng id).
    const named = row.querySelector('input[id^="txtNAME_FILE"]');
    if (named) return named;
    const cells = Array.from(row.cells || []);
    const selectAt = cells.findIndex((td) => td.querySelector("select"));
    const before = selectAt > 0 ? cells.slice(0, selectAt) : [];
    for (const td of before.reverse()) {
      const input = td.querySelector(
        'input:not([type="checkbox"]):not([type="radio"]):not([type="hidden"]):not([type="file"]), textarea');
      if (input) return input;
    }
    return null;
  }

  // Cổng từ chối tên tệp có . , ~ " # % & * : < > ? / { | } ("Vui lòng chọn tệp không có ký tự đặc biệt…") → thay bằng
  // dấu cách. Nhiều tệp cùng một dòng thì đánh số "Tên 1", "Tên 2" — chỉ thêm số, không thêm dấu.
  const BCA_FILENAME_FORBIDDEN = /[.,~"#%&*:<>?/\\{|}]+/g;

  function bcaFilesForRow(entries) {
    const withPayload = entries.filter((e) => e.payload);
    return withPayload.map((e, i) => {
      const file = dataUrlToFile(e.payload, e.item.documentName || "");
      const ext = (file.name.match(/\.[a-z0-9]{2,5}$/i) || [""])[0];
      let base = file.name.slice(0, file.name.length - ext.length).normalize("NFC")
        .replace(BCA_FILENAME_FORBIDDEN, " ").replace(/\s+/g, " ").trim() || "Tai lieu";
      if (withPayload.length > 1) base = `${base} ${i + 1}`;
      const renamed = new File([file], base + ext, { type: file.type, lastModified: Date.now() });
      ATTACH_FILE_SOURCE.set(renamed, e.payload);
      return renamed;
    });
  }

  async function attachFilesByBcaPlan(payloadFiles, attachments) {
    if (window.__AUTOFILL_HCC_ATTACH_BUSY__) {
      return { error: "Đang có lượt đính kèm khác đang chạy, vui lòng đợi hoàn tất." };
    }
    window.__AUTOFILL_HCC_ATTACH_BUSY__ = true;
    try {
      const items = attachments.filter((item) => item?.target === "bca-row");
      const { groupIndex, groupLabel, bcaPlainTable } = items[0] || {};
      const container = (bcaPlainTable && bcaVisibleTable()) || await bcaOpenGroup(groupIndex, groupLabel || "");
      if (!container) return { error: `Không mở được nhóm giấy tờ "${groupLabel || groupIndex}" ở mục Hồ sơ đính kèm.` };
      // Gom tệp theo dòng: nhiều tệp cùng một giấy (vd tờ khai chụp từng trang) vào chung một ô chọn tệp.
      const rows = new Map();
      items.forEach((item, i) => {
        const key = item.newRow ? `new:${item.componentName}` : `row:${item.rowKey}`;
        if (!rows.has(key)) rows.set(key, { item, entries: [] });
        rows.get(key).entries.push({ item, payload: payloadForPlanItem(payloadFiles, item, i) });
      });
      const attachedNames = [];
      const skippedNames = [];
      const errors = [];
      for (const { item, entries } of rows.values()) {
        let files = bcaFilesForRow(entries);
        // Đính kèm lại: dòng tự thêm lượt trước đã mang đủ tệp → không bấm "Thêm mới" lần nữa. Tên giấy tờ do LLM đặt có thể
        // khác giữa hai lượt → chỉ đòi trùng tên dòng khi chưa nhớ được tệp nguồn.
        const memory = readUploadedNames();
        const allRemembered = files.every((f) => (memory[attachSourceKey(f)] || []).length);
        const reusable = item.newRow && files.length && bcaGroupRows(container).find((tr) =>
          (allRemembered || attachmentKeyEquals(bcaRowNameInput(tr)?.value, item.componentName))
          && !filesNotOnRow(tr, files).length);
        const row = reusable || (item.newRow
          ? await bcaAddRow(container, item.componentName)
          : bcaGroupRows(container).find((tr) => bcaText(tr.textContent).includes(item.rowKey)));
        if (!row) {
          const seen = bcaGroupRows(container).map((tr) => nodeText(tr).slice(0, 60)).join(" | ");
          errors.push(item.newRow ? `Không thêm được dòng "${item.componentName}".`
            : `Không thấy dòng "${item.componentName}" trong nhóm giấy tờ (đang có: ${seen || "không dòng nào"}).`);
          continue;
        }
        const pending = filesNotOnRow(row, files);
        skippedNames.push(...files.filter((f) => !pending.includes(f)).map((f) => f.name));
        if (!pending.length) {
          bcaFillRowFields(row, item.rowFields);
          markAttachmentResult(row, true);
          continue;
        }
        files = pending;
        const checkbox = bcaRowCheckbox(row);
        if (checkbox && !checkbox.checked) checkbox.click(); // MỘT lần, bấm 2 lần là bỏ tick
        const ok = setFilesOnInput(row.querySelector('input[type="file"]'), files, {
          allowMultiple: true, assumeConsumed: true,
        });
        if (ok) bcaFillRowFields(row, item.rowFields);
        markAttachmentResult(row, ok);
        if (ok) rememberUploadedFiles(files);
        if (ok) attachedNames.push(...files.map((f) => f.name));
        else errors.push(`Gán tệp thất bại cho dòng "${item.componentName}".`);
        await sleep(400); // cổng tải tệp lên ngay khi chọn — giãn nhịp giữa các dòng
      }
      if (!attachedNames.length && !skippedNames.length) return { error: errors.join("; ") || "Không đính được tệp nào." };
      return {
        ok: true, method: "bca", attached: attachedNames.length, fileNames: attachedNames,
        skipped: skippedNames.length, skippedNames, errors,
      };
    } catch (e) {
      return { error: `Lỗi đính kèm Cổng Bộ Công an: ${e?.message || e}` };
    } finally {
      window.__AUTOFILL_HCC_ATTACH_BUSY__ = false;
    }
  }

  async function attachFilesByPlan(payloadFiles, attachments, procedure = "", opts = {}) {
    await accountSettingsReady; // cờ đổi tên tệp phải có trước khi dựng File đầu tiên
    if (isBcaPortal() && Array.isArray(attachments) && attachments.some((item) => item?.target === "bca-row")) {
      return attachFilesByBcaPlan(payloadFiles, attachments);
    }
    // Cổng Bắc Ninh: DOM đính kèm khác hẳn (checkbox + input file theo thành phần) → engine riêng.
    if (detectFormKind() === "bacninh" && typeof H.attachBacNinhByPlan === "function") {
      return H.attachBacNinhByPlan(payloadFiles, attachments, opts);
    }
    // Cổng DVC quốc gia mới: nút "Tải lên file" theo dòng + một input dùng chung → engine riêng.
    if (detectFormKind() === "surveyjs" && typeof H.attachSurveyJsByPlan === "function") {
      return H.attachSurveyJsByPlan(payloadFiles, attachments);
    }
    if (window.__AUTOFILL_HCC_ATTACH_BUSY__) {
      return { error: "Đang có lượt đính kèm khác đang chạy, vui lòng đợi hoàn tất." };
    }
    window.__AUTOFILL_HCC_ATTACH_BUSY__ = true;
    const splitMode = opts.mode === "split";
    try {
      const attachedNames = [];
      const skippedNames = [];
      // Tệp KHÔNG đính được nhưng kế hoạch cho phép bỏ qua (Lào Cai) — khác skippedNames (= đã có sẵn).
      const failedNames = [];
      const errors = [];
      // Tệp hỏng thật theo fileIndex của payload — popup dựng danh sách từng tệp (tên gốc, lý do) từ đây.
      const failedFiles = [];
      let fixedFailed = false;
      let errorCode = null;
      const allAttachments = Array.isArray(attachments) ? attachments.filter(Boolean) : [];
      let remainingAttachments = allAttachments;

      // Bảng-checkbox thuần (ATTP cấp lại...) vẫn dùng engine riêng như cũ.
      const attpItems = allAttachments.filter((item) => item.target === "attp-row");
      const addDocumentItems = allAttachments.filter((item) => item.target === "add-document-dialog");
      const genericNewItems = allAttachments.filter((item) =>
        item.target !== "add-document-dialog" &&
        (item.target === "new" || item.needsAddComponent === true)
      );

      // SPLIT + có dòng phải "Thêm thành phần" (flow file ảo Hải Châu): dọn các dòng đã thêm còn DÍNH từ
      // tab/hồ sơ trước để mỗi hồ sơ chỉ giữ đúng dòng của nó. No-op ở cổng không có nút xóa dạng này.
      if (splitMode && genericNewItems.length) {
        try { await clearAddedAttachmentRows(); } catch (e) { console.warn("[AutoFill-Attach] clear leftover rows:", e); }
      }

      if (attpItems.length && !addDocumentItems.length && !genericNewItems.length) {
        return await attachFilesByAttpRow(payloadFiles, attpItems);
      }

      // Cổng Quảng Ninh có thể vừa có các hàng cố định vừa có giấy tờ phải tạo bằng nút
      // "Thêm thành phần hồ sơ". Không return sau nhóm attp-row: giữ engine bảng đã ổn định cho
      // các hàng cố định, rồi chuyển riêng nhóm target=new xuống engine tạo hàng generic bên dưới.
      const onlyAttpAndGenericNew =
        attpItems.length + genericNewItems.length === allAttachments.length;
      if (attpItems.length && genericNewItems.length && onlyAttpAndGenericNew) {
        const fixedRowResult = await attachFilesByAttpRow(payloadFiles, attpItems);
        attachedNames.push(...(fixedRowResult.fileNames || []));
        skippedNames.push(...(fixedRowResult.skippedNames || []));
        if (fixedRowResult.error) {
          return {
            error: fixedRowResult.error,
            attached: attachedNames.length,
            skipped: skippedNames.length,
            fileNames: attachedNames,
            skippedNames,
          };
        }
        remainingAttachments = genericNewItems;
      }

      // Cổng NNMT trộn hàng cố định với hàng phải tạo qua modal "Thêm giấy tờ". Chạy hàng cố định
      // trước; sau khi modal tạo xong hàng động, tái sử dụng chính engine attp-row để upload file.
      if (addDocumentItems.length) {
        // Cho phép kèm cả fixed-slot (ô upload cố định, vd Văn bản đề nghị hưu trí) — chạy TRƯỚC modal.
        const unsupported = allAttachments.filter((item) =>
          item.target !== "attp-row" && item.target !== "add-document-dialog" && item.target !== "fixed-slot"
        );
        if (unsupported.length) {
          return { error: "Kế hoạch đính kèm chứa target chưa hỗ trợ trong luồng hỗn hợp Thêm giấy tờ." };
        }

        const fixedSlotItems = allAttachments.filter((item) => item.target === "fixed-slot");
        if (fixedSlotItems.length) {
          const fixedResult = await attachFilesByFixedSlot(payloadFiles, fixedSlotItems);
          attachedNames.push(...(fixedResult.fileNames || []));
          skippedNames.push(...(fixedResult.skippedNames || []));
          if (fixedResult.error) {
            return {
              error: fixedResult.error,
              attached: attachedNames.length,
              skipped: skippedNames.length,
              fileNames: attachedNames,
              skippedNames,
            };
          }
        }

        if (attpItems.length) {
          const fixedRowResult = await attachFilesByAttpRow(payloadFiles, attpItems);
          attachedNames.push(...(fixedRowResult.fileNames || []));
          skippedNames.push(...(fixedRowResult.skippedNames || []));
          if (fixedRowResult.error) {
            return {
              error: fixedRowResult.error,
              attached: attachedNames.length,
              skipped: skippedNames.length,
              fileNames: attachedNames,
              skippedNames,
            };
          }
        }

        // Chính target từ BE là contract bật engine; không khóa theo procedure key vì nhiều thủ tục
        // trên cùng cổng MAE dùng chung modal này (xóa đăng ký tàu cá, cấp GCN ATTP...).
        if (typeof H.ensureMaeAddDocumentRows !== "function") {
          return {
            error: `Extension chưa nạp engine Thêm giấy tờ cho thủ tục "${procedure || "không xác định"}".`,
            attached: attachedNames.length,
            skipped: skippedNames.length,
            fileNames: attachedNames,
            skippedNames,
          };
        }
        const ensureResult = await H.ensureMaeAddDocumentRows(addDocumentItems);
        // Modal không tạo được dòng nhưng BE chỉ sẵn dòng dự phòng (fallbackComponentName) → ĐÍNH CHUNG
        // vào dòng đó thay vì bỏ tệp, rồi nhắc cán bộ ghi chú hồ sơ.
        if (ensureResult?.error && addDocumentItems.every((item) => item.fallbackComponentName)) {
          const fallbackItems = addDocumentItems.map((item) => ({
            ...item,
            target: "attp-row",
            needsAddComponent: false,
            componentName: item.fallbackComponentName,
            loaiBan: "", // giữ loại bản của dòng dự phòng, không đổi sang loại của giấy tờ gốc
          }));
          const fallbackResult = await attachFilesByAttpRow(payloadFiles, fallbackItems);
          attachedNames.push(...(fallbackResult.fileNames || []));
          skippedNames.push(...(fallbackResult.skippedNames || []));
          const rowNames = [...new Set(addDocumentItems.map((item) => item.componentName))].join("; ");
          const fallbackNames = [...new Set(addDocumentItems.map((item) => item.fallbackComponentName))].join("; ");
          const note = `Không thêm được dòng "${rowNames}" qua nút Thêm giấy tờ (${ensureResult.error}) — `
            + `đã đính kèm chung vào dòng "${fallbackNames}". Vui lòng ghi rõ ở phần Ghi chú hồ sơ.`;
          if (fallbackResult.error) {
            return {
              error: `${note} ${fallbackResult.error}`,
              attached: attachedNames.length,
              skipped: skippedNames.length,
              fileNames: attachedNames,
              skippedNames,
            };
          }
          return {
            ok: true,
            method: "attp-row+add-document-dialog-fallback",
            attached: attachedNames.length,
            skipped: skippedNames.length,
            fileNames: attachedNames,
            skippedNames,
            notes: [note],
          };
        }
        if (ensureResult?.error) {
          return {
            error: ensureResult.error,
            attached: attachedNames.length,
            skipped: skippedNames.length,
            fileNames: attachedNames,
            skippedNames,
          };
        }

        const dynamicRowItems = addDocumentItems.map((item) => ({
          ...item,
          target: "attp-row",
          needsAddComponent: false,
        }));
        const dynamicResult = await attachFilesByAttpRow(payloadFiles, dynamicRowItems);
        attachedNames.push(...(dynamicResult.fileNames || []));
        skippedNames.push(...(dynamicResult.skippedNames || []));
        if (dynamicResult.error) {
          return {
            error: dynamicResult.error,
            attached: attachedNames.length,
            skipped: skippedNames.length,
            fileNames: attachedNames,
            skippedNames,
          };
        }
        return {
          ok: true,
          method: "attp-row+add-document-dialog",
          attached: attachedNames.length,
          skipped: skippedNames.length,
          fileNames: attachedNames,
          skippedNames,
        };
      }

      const fixedItems = remainingAttachments.filter((item) => item.target === "fixed-slot");
      const normalItems = remainingAttachments.filter((item) => item.target !== "fixed-slot");

      // Thủ tục có ô upload cố định vẫn có thể kèm giấy tờ thêm mới (vd cấp nước sạch có CCCD
      // ở "Giấy tờ khác"). Chạy fixed-slot trước rồi tiếp tục xử lý phần còn lại.
      if (fixedItems.length) {
        const fixedResult = await attachFilesByFixedSlot(payloadFiles, fixedItems);
        attachedNames.push(...(fixedResult.fileNames || []));
        skippedNames.push(...(fixedResult.skippedNames || []));
        failedNames.push(...(fixedResult.failedNames || []));
        if (fixedResult.error) errors.push(fixedResult.error);
        // Lỗi ô cố định chỉ có nhãn ô, không gắn được với tệp → popup đối chiếu theo tên tệp đã lên trang.
        if (fixedResult.error || fixedResult.failedNames?.length) fixedFailed = true;
        if (!normalItems.length) {
          if (errors.length) {
            return {
              error: errors.join("; "),
              attached: attachedNames.length,
              skipped: skippedNames.length,
              fileNames: attachedNames,
              skippedNames,
            };
          }
          return {
            ok: true,
            method: "fixed-slot",
            attached: attachedNames.length,
            skipped: skippedNames.length,
            fileNames: attachedNames,
            skippedNames,
          };
        }
      }

      // Hải Châu (Đà Nẵng): bundle split có file ẢO (virtualCopy) → GIỮ nguyên kế hoạch BE (giấy tờ thật
      // target=new, file ảo target=STT1), KHÔNG ép mọi file về STT1. Split thường vẫn ép hết về STT1.
      const plannedAttachments = (splitMode && !normalItems.some((it) => it && it.virtualCopy))
        // split thường: ép về STT1; keepPlannedRow (BE chỉ định dòng, vd "Dự thảo giao dịch") giữ dòng kế hoạch.
        ? normalItems.map((item) => (item?.keepPlannedRow === true
          ? { ...item, appendOnOccupied: false }
          : forceRow1PlanItem(item, procedure)))
        : normalizeAttachmentPlan(normalItems, procedure);

      // ROUND-ROBIN: hỏng thì HOÃN lại rồi đi tiếp, hết lượt mới quay lại thử phần hoãn.
      // Thay cho vòng thử-lại-tại-chỗ cũ, vì (1) cổng vừa trả 500 thì thử ngay cũng 500,
      // (2) sleep(2000*attempt) tại chỗ là thời gian chết, (3) quan trọng nhất: `break` cũ làm
      // MỘT tệp hỏng chặn hết các tệp còn lại — lô 4 tệp gặp 500 xen kẽ thì chỉ vào được 2-3.
      // Khoảng cách giữa hai lần thử của cùng một tệp giờ = thời gian đính các tệp khác, giãn
      // hơn nhiều so với sleep cũ.
      // 5 lượt: File Service của cổng hay trả 500/đơ ở bước "Thêm vào ví" — lỗi TẠM THỜI, và lỗi HTTP
      // giờ được bắt ngay (newMojFileApiFailure) nên lượt hỏng tốn ít thời gian. Không thử lại TẠI CHỖ (cổng vừa 500 thì thử ngay cũng 500); round-robin giãn cách
      // bằng thời gian đính tệp khác + backoff tăng dần để server kịp hồi. Hỏng 1 tệp không chặn tệp khác.
      const MAX_ROUNDS = 5;
      const lastErrorByIndex = new Map();
      let queue = plannedAttachments.map((item, index) => ({ item: item || {}, index }));
      // Split tab: ví React treo thì click lại tại chỗ không chữa được — dừng cả lượt và trả
      // ngay cho state machine để nó áp giới hạn reload theo từng trạng thái.
      let splitAbort = false;
      let lastFailAt = 0; // mốc hỏng gần nhất — đo khoảng nghỉ cổng đã có trước lượt thử lại
      // Báo cán bộ MỘT lần mỗi lượt khi cổng làm hỏng tệp mà tệp đó còn lượt thử lại: trong lúc chờ
      // không thấy gì chuyển động thì tưởng máy treo. Toast của extension nằm trong shadow DOM nên
      // không lẫn vào bộ dò toast của cổng.
      let retryAnnounced = false;
      const announceRetry = (round) => {
        if (retryAnnounced || round >= MAX_ROUNDS) return;
        retryAnnounced = true;
        showPageToast("Dịch vụ công đang lỗi — tôi đang đính kèm lại, vui lòng chờ chút…", "warn");
      };

      for (let round = 1; round <= MAX_ROUNDS && queue.length && !splitAbort; round++) {
        const deferred = [];
        if (round > 1) {
          console.warn(`[AutoFill-AttachPlan] lượt ${round}: thử lại ${queue.length} tệp bị hoãn`);
          await closeDocumentWalletDialogs();
          // Cổng 500/đơ cần thời gian hồi (thử lại ngay cũng 500) — nhưng thời gian đính các tệp SAU tệp
          // lỗi đã là khoảng nghỉ rồi. Chỉ chờ PHẦN CÒN THIẾU tính từ lần hỏng GẦN NHẤT: tệp 3/5 hỏng thì
          // lúc xong tệp 5 cổng đã nghỉ đủ → thử lại ngay; tệp CUỐI hỏng mới phải chờ đủ khoảng này.
          const minGapMs = round === 2 ? 500 : 1000;
          const backoffMs = Math.max(0, minGapMs - (Date.now() - lastFailAt));
          if (backoffMs) await sleep(backoffMs);
        }
        for (const { item, index: i } of queue) {
          const payloadFile = payloadForPlanItem(payloadFiles, item, i);
          if (!payloadFile) {
            // Thiếu file trong payload là lỗi dữ liệu, thử lại vòng sau cũng vậy → báo luôn.
            errors.push(`Không tìm thấy file ${item.fileName || i + 1} trong payload.`);
            failedFiles.push({ fileIndex: item.fileIndex, error: "Không đọc được tệp." });
            continue;
          }
          console.log("[AutoFill-AttachPlan] attaching", {
            fileIndex: item.fileIndex,
            payloadName: payloadFile.name,
            documentName: item.documentName,
            componentName: item.componentName,
            target: item.target,
          });

          const existingRow = findExistingAttachedRowForPlanItem(item, payloadFile);
          if (existingRow) {
            const existingName = rowAttachedFileName(existingRow);
            attachDebug("skip duplicate attachment", {
              existingName,
              item,
              payloadFile: { name: payloadFile?.name, type: payloadFile?.type },
              row: describeAttachmentRowForLog(existingRow),
            });
            skippedNames.push(existingName || item.documentName || payloadFile.name);
            // Lượt trước có thể đã ghi lỗi cho chính tệp này; giờ nó nằm sẵn trên trang thì
            // lỗi đó hết hiệu lực, không được đem ra than ở cuối.
            lastErrorByIndex.delete(i);
            markAttachmentResult(existingRow, true);
            await sleep(150);
            continue;
          }

          if ((item.target === "new" || item.needsAddComponent) && hasOtherListFileAttachment()) {
            let result;
            try {
              result = await attachOneFileToOtherListFile(payloadFile, item);
            } catch (e) {
              console.warn("[AutoFill-AttachPlan] Giấy tờ khác lỗi:", e);
              result = { error: `Không thêm được Giấy tờ khác "${item.documentName || payloadFile.name}".` };
            }
            if (result?.error && item.noChooserClick) {
              // Kế hoạch cho phép bỏ qua (Lào Cai): không thử lại, không chặn các tệp khác.
              console.warn("[AutoFill-AttachPlan] bỏ qua tệp Giấy tờ khác", result.error);
              failedNames.push(item.documentName || payloadFile.name);
              failedFiles.push({ fileIndex: item.fileIndex, error: result.error });
              continue;
            }
            if (result?.error) {
              lastErrorByIndex.set(i, result.error);
              await dismissUploadFailureToasts(); // toast treo → tệp kế bị đọc nhầm là hỏng
              announceRetry(round);
              lastFailAt = Date.now();
              deferred.push({ item, index: i });
              continue;
            }
            lastErrorByIndex.delete(i);
            attachedNames.push(...(result.fileNames || []));
            skippedNames.push(...(result.skippedNames || []));
            await sleep(400);
            continue;
          }
          if ((item.target === "new" || item.needsAddComponent) && item.noChooserClick) {
            // Cổng iGate VNPT không có luồng "ví giấy tờ": rơi xuống đó chỉ bấm lung tung (mở hộp thoại file).
            console.warn("[AutoFill-AttachPlan] không có mục Giấy tờ khác → bỏ qua", item.documentName);
            failedNames.push(item.documentName || payloadFile.name);
            failedFiles.push({ fileIndex: item.fileIndex, error: "Không tìm thấy mục Giấy tờ khác." });
            continue;
          }

          let row;
          try {
            row = await rowForPlanItem(item, reservedNewComponentNames(plannedAttachments, item, payloadFiles));
          } catch (e) {
            console.warn("[AutoFill-Attach] Tìm dòng hồ sơ lỗi:", e);
            lastErrorByIndex.set(i, `Không mở được dòng hồ sơ "${item.componentName || ""}".`);
            lastFailAt = Date.now();
            deferred.push({ item, index: i });
            continue;
          }
          if (!row) {
            lastErrorByIndex.set(i, `Không tìm thấy dòng hồ sơ "${item.componentName || ""}".`);
            lastFailAt = Date.now();
            deferred.push({ item, index: i });
            continue;
          }

          const result = await attachOneFileViaDocumentWallet(row, payloadFile, item);
          if (result?.error) {
            errorCode = errorCode || result.code || null;
            console.warn("[AutoFill-AttachPlan] attach item failed", {
              round,
              error: result.error,
              portalError: result.portalError || null,
              debug: result.debug,
              item,
              payloadFile: { name: payloadFile?.name, type: payloadFile?.type },
            });
            lastErrorByIndex.set(i, result.error);
            lastFailAt = Date.now();
            deferred.push({ item, index: i });
            if (splitMode && isSplitReloadableWalletError(result.code)) {
              splitAbort = true;
              break;
            }
            await dismissUploadFailureToasts(); // toast treo → tệp kế bị đọc nhầm là hỏng
            announceRetry(round);
            await closeDocumentWalletDialogs();
            continue;
          }
          lastErrorByIndex.delete(i);
          attachedNames.push(...(result.fileNames || []));
          // Tách hồ sơ = nhiều hồ sơ liền trên cổng: giãn nhịp tải tệp hơn để cổng không đá phiên vì dồn dập.
          await sleep(splitMode ? 1500 : 600);
        }
        queue = deferred;
      }

      // TRƯỚC KHI THAN, SOI LẠI BẢNG. Cổng moj ghi nhận CHẬM và báo lỗi TRỄ: tệp ta đã bỏ cuộc
      // vẫn có thể nằm sẵn trên dòng vài giây sau đó. Đã gặp thật ở bản Handfree — 8/8 dòng có
      // file mà trợ lý vẫn báo "đính được 6, còn lỗi", bắt cán bộ đi tìm thứ không hề thiếu.
      // Càng cần từ khi các mốc chờ rút ngắn: bỏ cuộc sớm thì dễ kết luận hỏng oan hơn.
      if (queue.length) {
        await sleep(1500); // ân hạn cho lượt ghi nhận cuối cùng của cổng
        const stillMissing = [];
        for (const { item, index } of queue) {
          const payloadFile = payloadForPlanItem(payloadFiles, item, index);
          const landedRow = payloadFile ? findExistingAttachedRowForPlanItem(item, payloadFile) : null;
          if (!landedRow) {
            stillMissing.push({ item, index });
            continue;
          }
          attachDebug("tệp đã lên trang sau khi bỏ cuộc", {
            index,
            fileName: rowAttachedFileName(landedRow),
            row: describeAttachmentRowForLog(landedRow),
          });
          markAttachmentResult(landedRow, true);
          attachedNames.push(rowAttachedFileName(landedRow) || payloadFile?.name || "");
          lastErrorByIndex.delete(index);
        }
        queue = stillMissing;
      }

      // Hết lượt mà còn hoãn = hỏng thật. Báo TỪNG tệp để cán bộ biết phải đính tay ô nào,
      // thay vì một câu lỗi chung rồi im lặng bỏ qua phần còn lại như trước.
      for (const { item, index } of queue) {
        const message = lastErrorByIndex.get(index);
        if (message) errors.push(message);
        failedFiles.push({ fileIndex: item.fileIndex, error: message || "" });
      }
      const fileReport = fixedFailed ? {} : { failedFiles };

      // Lượt chốt: đánh số các dòng thành phần thêm mới trùng tên (vd bản dịch CTV nhiều dòng →
      // "… 2", "… 3"…). No-op với thủ tục không có ô tên editable hoặc tên đã khác nhau.
      try { await renumberDuplicateComponentNameInputs(); }
      catch (e) { console.warn("[AutoFill-Attach] đánh số tên thành phần lỗi:", e); }

      // Cấu hình theo tài khoản (BE gắn trên từng mục): chọn ô "Loại chứng thực" của các dòng trong hồ sơ ĐANG MỞ.
      // Tách hồ sơ thì mỗi tab gọi lại hàm này với mục của tab đó nên tab nào cũng được chọn.
      const certificationType = allAttachments.map((item) => String(item?.certificationType || "").trim()).find(Boolean);
      if (certificationType) {
        try { await applyCertificationTypeToRows(certificationType); }
        catch (e) { console.warn("[AutoFill-Attach] chọn Loại chứng thực lỗi:", e); }
      }

      if (errors.length) {
        return {
          error: errors.join("; "),
          code: errorCode,
          attached: attachedNames.length,
          skipped: skippedNames.length,
          fileNames: attachedNames,
          skippedNames,
          ...fileReport,
        };
      }
      if (!attachedNames.length && failedNames.length) {
        return {
          error: "Không đính kèm được tệp nào vào bảng thành phần hồ sơ.",
          attached: 0,
          skipped: skippedNames.length,
          fileNames: [],
          skippedNames,
          failedNames,
          ...fileReport,
        };
      }
      return {
        ok: true,
        method: "wallet-plan",
        failedNames,
        attached: attachedNames.length,
        skipped: skippedNames.length,
        fileNames: attachedNames,
        skippedNames,
        ...fileReport,
      };
    } catch (e) {
      console.warn("[AutoFill-Attach] Lỗi đính kèm file theo plan:", e);
      return { error: "Không đính kèm được tài liệu vào hồ sơ. Vui lòng thử lại." };
    } finally {
      window.__AUTOFILL_HCC_ATTACH_BUSY__ = false;
    }
  }

  async function attachFilesToRequiredCopyCertification(payloadFiles) {
    try {
      const row = findCopyCertificationAttachmentRow();
      if (!row) {
        return { error: "Không tìm thấy thành phần hồ sơ bắt buộc để đính kèm file." };
      }

      // Không bơm thẳng vào input ẩn ở dòng hồ sơ: form này có nhánh preview/download
      // dễ serialize File object thành "[object File].html". Đi qua modal upload của trang
      // để dùng đúng handler upload/đính kèm nội bộ.
      return await attachFilesViaDocumentWalletModal(row, payloadFiles);
    } catch (e) {
      console.warn("[AutoFill-Attach] Lỗi đính kèm file:", e);
      return { error: "Không đính kèm được tệp. Vui lòng thử lại." };
    }
  }

  // Bôi xanh/đỏ component đã điền/không điền được, để dễ nhận biết trên UI.
  function injectAutofillStyles() {
    if (document.getElementById("autofill-style")) return;
    const st = document.createElement("style");
    st.id = "autofill-style";
    st.textContent = `
    .autofill-filled {
      background-color: #e8f5e9 !important;
      outline: 2px solid #4caf50 !important;
      outline-offset: 1px !important;
      border-radius: 3px !important;
      transition: background-color 0.3s, outline 0.3s;
    }
    .autofill-not-filled {
      background-color: #ffebee !important;
      outline: 2px solid #e53935 !important;
      outline-offset: 1px !important;
      border-radius: 3px !important;
      transition: background-color 0.3s, outline 0.3s;
    }
    .autofill-default {
      background-color: #fff8e1 !important;
      outline: 2px solid #f9a825 !important;
      outline-offset: 1px !important;
      border-radius: 3px !important;
      transition: background-color 0.3s, outline 0.3s;
    }
  `;
    (document.head || document.documentElement).appendChild(st);
  }

  function clearAutofillMarks() {
    document.querySelectorAll(".autofill-filled, .autofill-not-filled, .autofill-default").forEach((el) => {
      el.classList.remove("autofill-filled");
      el.classList.remove("autofill-not-filled");
      el.classList.remove("autofill-default");
    });
  }

  function markFilled(el) {
    if (el && el.classList) {
      el.classList.remove("autofill-not-filled");
      // Giữ viền vàng (giá trị mặc định) — không đè thành xanh.
      if (!el.classList.contains("autofill-default")) el.classList.add("autofill-filled");
    }
  }

  // Tô VIỀN VÀNG cho các field có default=true (giá trị BE điền mặc định, không từ giấy tờ).
  // Chạy SAU markAngularMarks: đổi mọi mark XANH bên trong container của field sang VÀNG
  // (vì các hàm điền tô xanh ở element khác nhau, không cố định 1 chỗ).
  function _convertGreenToYellow(container) {
    if (!container) return;
    const targets = [];
    if (container.classList && container.classList.contains("autofill-filled")) targets.push(container);
    if (container.querySelectorAll) targets.push(...container.querySelectorAll(".autofill-filled"));
    targets.forEach((el) => {
      el.classList.remove("autofill-filled");
      el.classList.remove("autofill-not-filled");
      el.classList.add("autofill-default");
    });
  }

  function markDefaultsYellow(fields) {
    for (const f of fields || []) {
      if (!f || !f.default) continue;
      if (f.comp === "radio-bylabel") {
        const want = norm(f.value);
        const btn = Array.from(document.querySelectorAll("mat-radio-button.mat-radio-checked"))
          .find((b) => { const t = norm(b.textContent); return t && (t.includes(want) || want.includes(t)); });
        _convertGreenToYellow(btn ? (btn.closest("mat-radio-group") || btn.parentElement) : null);
        continue;
      }
      _convertGreenToYellow(findFormControl(fieldCandidates(f)));
    }
  }

  function markUnfilled(el) {
    if (el && el.classList && !el.classList.contains("autofill-filled")) {
      el.classList.add("autofill-not-filled");
    }
  }

  function isVisible(el) {
    if (!el) return false;
    const style = window.getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") return false;
    const rect = el.getBoundingClientRect();
    if ((rect.width > 0 || rect.height > 0) && el.getClientRects().length > 0) return true;
    return el.offsetParent !== null;
  }

  // Header dropdown thường có icon ▼/▲ ở cuối; lọc bỏ trước khi so.
  const ARROW_RE = /[▲▼▾▿]/g;
  function isPlaceholderText(t) {
    const s = (t || "").replace(ARROW_RE, "").trim().toLowerCase();
    if (!s) return true;
    if (s.startsWith("chọn ") || s.startsWith("chon ")) return true;
    if (/^-+\s*chọn\s*-*$/.test(s)) return true;       // -- Chọn -- / Chọn / ---
    if (s.includes("vui lòng chọn")) return true;       // Vui lòng chọn dữ liệu
    return false;
  }

  // Quét toàn bộ component trong frame; ô nào còn rỗng/-- Chọn -- → mark đỏ.
  // Đã filled (xanh) thì markUnfilled bỏ qua (không đè).
  function markAllEmptyFieldsRed() {
    // x-input + x-input-number + x-date + x-date-text: kiểm tra giá trị input
    document.querySelectorAll("x-input, x-input-number").forEach((c) => {
      if (!isVisible(c)) return;
      const inp = c.querySelector("input");
      if (!inp || !inp.value || !inp.value.trim()) markUnfilled(inp?.parentElement || c);
    });
    document.querySelectorAll("x-date").forEach((c) => {
      if (!isVisible(c)) return;
      const day = c.querySelector('input[name$="-day"]');
      const month = c.querySelector('input[name$="-month"]');
      const year = c.querySelector('input[name$="-year"]');
      const filled = [day, month, year].every((x) => x && x.value && x.value.trim());
      if (!filled) markUnfilled((day || month || year)?.parentElement || c);
    });
    document.querySelectorAll("x-date-text").forEach((c) => {
      if (!isVisible(c)) return;
      const day = c.querySelector('input[id$="-day"]');
      const month = c.querySelector('input[id$="-month"]');
      const year = c.querySelector('input[id$="-year"]');
      const filled = [day, month, year].every((x) => x && x.value && x.value.trim());
      const target = (day || month || year)?.parentElement || c;
      if (!filled) {
        markUnfilled(target);
      } else {
        // Đã có đủ giá trị (điền ở pass sau / form tự điền) → gỡ vệt đỏ pass-1, tô xanh.
        c.classList.remove("autofill-not-filled");
        markFilled(target);
        markFilled(c);
      }
    });
    // x-radio: chưa có checkbox nào checked
    document.querySelectorAll("x-radio").forEach((c) => {
      if (!isVisible(c)) return;
      if (!c.querySelector('input[type="checkbox"]:checked')) markUnfilled(c);
    });
    // x-select / x-select-default: header hiển thị "-- Chọn --" hoặc "Vui lòng chọn..."
    const checkSelectHeader = (header) => {
      if (!header || !isVisible(header)) return;
      if (isPlaceholderText(header.textContent)) markUnfilled(header);
    };
    document.querySelectorAll("x-select").forEach((c) => {
      if (!isVisible(c)) return;
      checkSelectHeader(c.querySelector(".input-field-select"));
    });
    document.querySelectorAll("x-select-default").forEach((c) => {
      if (!isVisible(c)) return;
      checkSelectHeader(c.querySelector("div[tabindex]"));
    });
    // x-select-area: từng sub-widget + ô địa chỉ
    document.querySelectorAll("x-select-area").forEach((c) => {
      if (!isVisible(c)) return;
      c.querySelectorAll('[id^="custom-select-"]').forEach((w) => {
        checkSelectHeader(w.querySelector(".input-field-select"));
      });
      const addr = c.querySelector("input.input-field");
      if (addr && isVisible(addr.parentElement || addr) && (!addr.value || !addr.value.trim())) {
        markUnfilled(addr.parentElement || addr);
      }
    });
  }

  function dispatchInputEvent(el, type, init = {}) {
    const EventCtor = typeof InputEvent === "function" && type === "input" ? InputEvent : Event;
    try {
      el.dispatchEvent(new EventCtor(type, { bubbles: true, ...init }));
    } catch {
      el.dispatchEvent(new Event(type, { bubbles: true }));
    }
  }

  function keyToKeyCode(key) {
    switch (key) {
      case "Enter": return 13;
      case "Tab": return 9;
      case "Escape": return 27;
      case "Backspace": return 8;
      case "ArrowDown": return 40;
      case "ArrowUp": return 38;
      default:
        return typeof key === "string" && key.length === 1 ? key.toUpperCase().charCodeAt(0) : 0;
    }
  }

  function dispatchKeyboardEvent(el, type, key) {
    const keyCode = keyToKeyCode(key);
    try {
      const ev = new KeyboardEvent(type, { bubbles: true, cancelable: true, key });
      // KeyboardEvent constructor bỏ qua keyCode/which → ép qua getter. Nhiều lib (Choices.js,
      // jQuery-based) chốt phím Enter bằng event.keyCode === 13, thiếu nó thì nhánh Enter chết.
      if (keyCode) {
        Object.defineProperty(ev, "keyCode", { get: () => keyCode });
        Object.defineProperty(ev, "which", { get: () => keyCode });
      }
      el.dispatchEvent(ev);
    } catch {
      el.dispatchEvent(new Event(type, { bubbles: true, cancelable: true }));
    }
  }

  // Set value qua native setter để framework (React/web-component) nhận biết thay đổi.
  // Với input thường, có thể bật typing/commit để giống thao tác nhập tay hơn
  // (một số form mirror field ở keyup/blur thay vì chỉ input/change).
  function setNativeValue(el, value, options = {}) {
    const text = String(value ?? "");
    const key = text.slice(-1) || "Unidentified";
    if (options.typing && typeof el.focus === "function") el.focus();
    if (options.typing) {
      dispatchKeyboardEvent(el, "keydown", key);
      dispatchKeyboardEvent(el, "keypress", key);
      dispatchInputEvent(el, "beforeinput", { data: text, inputType: "insertReplacementText" });
    }
    const proto = Object.getPrototypeOf(el);
    const desc = Object.getOwnPropertyDescriptor(proto, "value");
    if (desc && desc.set) desc.set.call(el, text);
    else el.value = text;
    dispatchInputEvent(el, "input", { data: text, inputType: "insertReplacementText" });
    if (options.typing) {
      dispatchKeyboardEvent(el, "keyup", key);
      el.dispatchEvent(new Event("compositionend", { bubbles: true }));
    }
    if (options.change !== false) el.dispatchEvent(new Event("change", { bubbles: true }));
    if (options.commit) el.dispatchEvent(new Event("blur", { bubbles: true }));
  }

  const LEGACY_MIRROR_FIELDS = [
    ["SoDinhDanhC", "SoGiayToDinhDanhC"],
    ["SoDinhDanhC", "SoGiayToTuyThanC"],
    ["SoDinhDanhC", "NYC_SoGiayToTuyThan"],
    ["NYC_SoDinhDanh", "NYC_SoGiayToTuyThan"],
    ["NYC_SoDinhDanh", "SoGiayToDinhDanhC"],
    ["SoDinhDanhC1", "SoGiayToDinhDanhC1"],
    ["SoDinhDanhC1", "SoGiayToTuyThanC1"],
    ["SoDinhDanhCha", "SoGiayToDinhDanhCha"],
    ["SoDinhDanhMe", "SoGiayToDinhDanhMe"],
    ["SoDinhDanh_BenNam", "SoGiayToDinhDanh_BenNam"],
    ["SoDinhDanh_BenNu", "SoGiayToDinhDanh_BenNu"],
    ["SoDinhDanh", "SoGiayToDinhDanh"],
  ];

  const FIELD_NAME_ALIASES = {
    LoaiDangKy: ["loaiDangKy"],
    loaiDangKy: ["LoaiDangKy"],
    SoGiayToDinhDanhC1: ["SoGiayToTuyThanC1", "SoDinhDanhC1"],
    SoGiayToTuyThanC1: ["SoGiayToDinhDanhC1", "SoDinhDanhC1"],
  };

  function fieldCandidates(f) {
    const names = [
      f.name,
      ...(Array.isArray(f.aliases) ? f.aliases : []),
      ...(FIELD_NAME_ALIASES[f.name] || []),
    ];
    return names.filter(Boolean).filter((n, i, arr) => arr.indexOf(n) === i);
  }

  function standardNameVariants(names) {
    const out = [];
    for (const raw of names) {
      const name = String(raw || "").trim();
      if (!name) continue;
      out.push(name);
      const dataKey = name.match(/^data\[([^\]]+)\]$/)?.[1];
      // Form.io selectboxes đặt CÙNG một name "data[key][]" cho mọi option (phân biệt bằng value/nhãn)
      // → thử cả hai dạng để BE gửi "data[key]" hay "data[key][]" đều khớp.
      if (dataKey) out.push(dataKey, `data[${dataKey}][]`);
      const arrayKey = name.match(/^data\[([^\]]+)\]\[\]$/)?.[1];
      if (arrayKey) out.push(arrayKey, `data[${arrayKey}]`);
      if (name.startsWith("CongDan_")) out.push(name.slice("CongDan_".length));
      else out.push("CongDan_" + name);
    }
    return out.filter(Boolean).filter((n, i, arr) => arr.indexOf(n) === i);
  }

  function formioStableRadioName(name) {
    // "Stable name" = tên radio Form.io đã BỎ đuôi [instance-id] ngẫu nhiên (vd cổng khuyết tật Lâm Đồng:
    // DOM name = data[khuyetTat1Obj][khuyetTatRadio1][ehzqddg-ew6asu7], BE gửi ...[khuyetTatRadio1]).
    // Nhận diện qua field-key chứa "radio". Trả cả khi name ĐÃ ổn định (không có đuôi id) để so khớp 2 chiều.
    const text = String(name || "").trim();
    if (!text.startsWith("data[")) return "";
    const parts = text.match(/\[[^\]]+\]/g) || [];
    if (parts.length < 2) return "";
    const last = parts[parts.length - 1].slice(1, -1).toLowerCase();
    const secondLast = parts[parts.length - 2].slice(1, -1).toLowerCase();
    if (last.includes("radio")) return "data" + parts.join("");                    // đã ổn định
    if (secondLast.includes("radio")) return "data" + parts.slice(0, -1).join(""); // bỏ đuôi [instance-id]
    return "";
  }

  function formioBaseDataName(name) {
    const text = String(name || "").trim();
    if (!text.startsWith("data[")) return "";
    const parts = text.match(/\[[^\]]+\]/g) || [];
    if (parts.length < 1) return "";
    return "data" + parts[0];
  }

  function formioRadioNameMatches(actualName, expectedName) {
    const actual = String(actualName || "").trim().toLowerCase();
    const expected = String(expectedName || "").trim().toLowerCase();
    if (!actual || !expected) return false;
    if (actual === expected) return true;

    // ƯU TIÊN radio LỒNG (field-key chứa "radio", vd data[khuyetTatNObj][khuyetTatRadioX][id]): so theo
    // STABLE name (đã bỏ đuôi [instance-id]) và phải khớp ĐÚNG field-key. KHÔNG dùng base data[khuyetTatNObj]
    // vì cha (khuyetTatRadio) và các con (khuyetTatRadio1..6) CHUNG base → sẽ khớp nhầm cha↔con, con↔con.
    const actualStable = formioStableRadioName(actual);
    const expectedStable = formioStableRadioName(expected);
    if (actualStable || expectedStable) {
      return (actualStable || actual) === (expectedStable || expected);
    }

    // Field radio ĐƠN (data[key] hoặc data[key][instance-id], key KHÔNG chứa "radio"): khớp theo base.
    const actualBase = formioBaseDataName(actual).toLowerCase();
    const expectedBase = formioBaseDataName(expected).toLowerCase();
    if (actualBase && expectedBase && actualBase === expectedBase) return true;
    if (expectedBase && actual.startsWith(expectedBase + "[")) return true;
    if (actualBase && expected.startsWith(actualBase + "[")) return true;
    return expected.startsWith("data[") && actual.startsWith(expected + "[");
  }

  function readInputLikeValue(names) {
    const candidates = standardNameVariants(Array.isArray(names) ? names : [names]);
    for (const n of candidates) {
      const escaped = CSS.escape(n);
      const el = document.querySelector(`input[name="${escaped}"], textarea[name="${escaped}"], select[name="${escaped}"]`);
      const value = el && String(el.value || "").trim();
      if (value && !isPlaceholderText(value)) return value;
    }
    for (const n of candidates) {
      const escaped = CSS.escape(n);
      const el = document.querySelector(`[formcontrolname="${escaped}"]`);
      const value = el && String(el.value || "").trim();
      if (value && !isPlaceholderText(value)) return value;
    }
    return "";
  }

  function readSurveyJsAccountValue(name) {
    return typeof H.readSurveyJsValue === "function" ? H.readSurveyJsValue(name) : "";
  }

  function readNgReflectValue(attrName) {
    const el = document.querySelector(`[${attrName}]`);
    return el ? String(el.getAttribute(attrName) || "").trim() : "";
  }

  // [Bộ VHTTDL — liz] Họ tên + số định danh của khối "Thông tin người nộp hồ sơ" là input disabled KHÔNG
  // có name/formcontrolname (cổng đổ từ tài khoản định danh) → đọc theo (.group-header, <mat-label>).
  function readLizAccountValue(labelPrefixes) {
    if (!document.querySelector("liz-input, liz-form-component")) return "";
    const wanted = labelPrefixes.map(foldChoiceText);
    for (const mf of document.querySelectorAll("mat-form-field")) {
      const header = mf.closest(".group")?.querySelector(".group-header");
      if (!foldChoiceText(nodeText(header)).includes("nguoi nop")) continue;
      const label = foldChoiceText(nodeText(mf.querySelector("mat-label")));
      if (!wanted.some((w) => label.startsWith(w))) continue;
      const value = String(mf.querySelector("input")?.value || "").trim();
      if (value && !isPlaceholderText(value)) return value;
    }
    return "";
  }

  // [Bắc Ninh] Trang tài khoản VNeID (/vneidsso): đọc ô prefill theo NAME suffix trong portlet
  // `_taikhoan_sso_vneid_` (bỏ hidden). Mốc để BE chọn ĐÚNG người trong giấy tờ upload.
  function readBacNinhAccountValue(key) {
    const nodes = document.querySelectorAll(`[name$="_${key}"]`);
    for (const el of nodes) {
      if (!(el.getAttribute("name") || "").includes("_taikhoan_sso_vneid_")) continue;
      if ((el.getAttribute("type") || "").toLowerCase() === "hidden") continue;
      const val = (el.value || "").trim();
      if (val) return val;
    }
    return "";
  }

  // [Tư pháp eForm tokhaidientu.moj.gov.vn] Dữ liệu VNeID người đăng nhập mà cổng đổ sẵn vào mục I
  // (DataDefault). Mục I không hiện giới tính/dân tộc và chỉ hiện địa chỉ sau khi tick "Trong Nước",
  // nên đọc từ đúng API cổng dùng để nạp dữ liệu đó (cùng origin, cookie phiên). CHỈ nhặt các khoá
  // nhân thân làm mốc đối chiếu ở BE; phần còn lại (SĐT, cha mẹ, hộ khẩu...) bỏ, không log.
  // API lỗi → đọc các ô mục I đang hiện trên DOM.
  const MOJ_EFORM_HOST = "tokhaidientu.moj.gov.vn";
  const MOJ_ACCOUNT_TIMEOUT_MS = 3000;

  function parseMaybeJson(value) {
    if (typeof value !== "string") return value;
    try { return JSON.parse(value); } catch { return null; }
  }

  function readEformDate(name) {
    const d = readInputLikeValue(`${name}-day`);
    const m = readInputLikeValue(`${name}-month`);
    const y = readInputLikeValue(`${name}-year`);
    return d && m && y ? `${d}/${m}/${y}` : readInputLikeValue(`${name}-name-date-input`);
  }

  function withoutEmpty(obj) {
    return Object.fromEntries(Object.entries(obj).filter(([, v]) => v && (typeof v !== "object" || Object.values(v).some(Boolean))));
  }

  async function collectMojAccountContext() {
    // TTHN có mục I người yêu cầu (HoVaTenC); tờ khai kết hôn không có mục này (chỉ bên nam/nữ) nhưng
    // getDataEform vẫn trả thông tin chủ tài khoản → họ tên/số cũng lấy từ API.
    if (location.host !== MOJ_EFORM_HOST
      || !document.querySelector('[name="HoVaTenC"], [name="HoTenBenNam"], [name="HoTenBenNu"]')) return {};
    const fromDom = {
      applicantBirthday: readEformDate("NgaySinhC"),
      applicantIdDate: readEformDate("NgayCapDDC"),
      applicantIdIssuer: readInputLikeValue("NoiCapDDC"),
    };
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), MOJ_ACCOUNT_TIMEOUT_MS);
    try {
      // Cổng gửi Uri = URL tờ khai bỏ tham số "mode".
      const uri = new URL(location.href);
      uri.searchParams.delete("mode");
      const res = await fetch(`https://${MOJ_EFORM_HOST}/api/eform-service/eform/getDataEform`, {
        method: "POST",
        credentials: "include",
        signal: controller.signal,
        headers: {
          "Content-Type": "application/json",
          clienttype: "APP",
          mahethong: "KPDL",
          "csrf-session": "undefined",
          "csrf-token": "undefined",
        },
        body: JSON.stringify({ Uri: uri.toString() }),
      });
      if (!res.ok) return withoutEmpty(fromDom);
      const valueForm = parseMaybeJson((await res.json())?.result?.valueForm);
      const body = parseMaybeJson(valueForm?.Body ?? valueForm?.body);
      if (!body || typeof body !== "object") return withoutEmpty(fromDom);
      const pick = (key) => String(body[key] ?? "").trim();
      // Dân tộc/giới tính/tỉnh/xã là MÃ danh mục của cổng — BE giải mã.
      return withoutEmpty({
        applicantFullname: pick("HoVaTenC"),
        applicantIdentityNumber: pick("SoDinhDanhC") || pick("SoGiayToDinhDanhC"),
        applicantBirthday: pick("NgaySinhC") || fromDom.applicantBirthday,
        applicantGender: pick("GioiTinhC"),
        applicantEthnicity: pick("DanTocC"),
        applicantIdDate: pick("NgayCapDDC") || fromDom.applicantIdDate,
        applicantIdIssuer: pick("NoiCapDDC") || fromDom.applicantIdIssuer,
        applicantAddress: {
          tinh: pick("TT_TinhThanhC"),
          xa: pick("TT_PhuongXaC"),
          diaChi: pick("TT_SoNhaToDanPhoC"),
        },
      });
    } catch {
      return withoutEmpty(fromDom);
    } finally {
      clearTimeout(timer);
    }
  }

  function collectFormContext() {
    const checkbox = document.querySelector('input[type="checkbox"][name="data[isOwnerDossierCheck]"]');
    const combinedVariant = detectCombinedBirthFormVariant();
    return {
      applicantFullname:
        readInputLikeValue("data[fullname]") ||
        readNgReflectValue("ng-reflect-fullname") ||
        // Form eform (vd Xác nhận TTHN, Khai tử): người yêu cầu cổng điền sẵn ở HoVaTenC.
        readInputLikeValue(["HoVaTenC", "NYC_HoVaTen"]) ||
        // Cổng iGate VNPT (Nth.FormBuilder, vd Lào Cai): khối người nộp prefill từ tài khoản định danh.
        readInputLikeValue("CongDan_tenCongDan") ||
        readBacNinhAccountValue("hoTen") ||
        readLizAccountValue(["ten nguoi"]) ||
        readSurveyJsAccountValue("citizenName") ||
        // Lý lịch tư pháp (3.000333) đã chọn "Khai hộ": tài khoản là người được ủy quyền.
        // Đăng ký thành lập hộ kinh doanh (1.001612) đã chọn "Người được ủy quyền": tài khoản ở khối người nộp _NYQ.
        readSurveyJsAccountValue("citizenName_NYQ") ||
        readSurveyJsAccountValue("citizenHoVaTen_NYC_UyQuyen"),
      applicantIdentityNumber:
        readInputLikeValue("data[identityNumber]") ||
        readNgReflectValue("ng-reflect-identity-number") ||
        readInputLikeValue(["SoDinhDanhC", "SoGiayToDinhDanhC", "NYC_SoGiayToTuyThan"]) ||
        readInputLikeValue("CongDan_soCmnd") ||
        readBacNinhAccountValue("soDinhDanh") ||
        readLizAccountValue(["cmnd", "so dinh danh"]) ||
        readSurveyJsAccountValue("citizenIdentity") ||
        // Lý lịch tư pháp (3.000333): số giấy tờ của tài khoản ở khối Cá nhân / Khai hộ.
        readSurveyJsAccountValue("citizenSoGiayTo") ||
        readSurveyJsAccountValue("citizenIdentity_NYQ") ||
        readSurveyJsAccountValue("citizenSoGiayTo_NYC_UyQuyen"),
      ownerFullname: readInputLikeValue("data[ownerFullname]"),
      ownerIdentityNumber: readInputLikeValue("data[ownerIdentityNumber]"),
      ownerDossierChecked: !!checkbox?.checked,
      ...(combinedVariant || {}),
    };
  }

  function detectCombinedBirthFormVariant() {
    const hasNamedControl = (name) => !!document.querySelector(`[name="${CSS.escape(name)}"]`);
    const birthSignature = ["HoTenKS", "HoTenMeKS", "HoTenChaKS"];
    const recognitionSignature = ["HotenA", "hotenB", "loaiXacNhan"];
    const birthMatches = birthSignature.filter(hasNamedControl);
    const recognitionMatches = recognitionSignature.filter(hasNamedControl);

    let formVariant = "";
    let formSignature = [];
    if (birthMatches.length === birthSignature.length && recognitionMatches.length === 0) {
      formVariant = "birth_registration";
      formSignature = birthMatches;
    } else if (recognitionMatches.length === recognitionSignature.length && birthMatches.length === 0) {
      formVariant = "parent_child_recognition";
      formSignature = recognitionMatches;
    }
    if (!formVariant) return null;

    const titleNode = Array.from(document.querySelectorAll("h1, h2, h3, h4, legend, strong"))
      .find((node) => /khai sinh|nhận cha|nhận mẹ|nhận con/i.test(nodeText(node)));
    return {
      formVariant,
      formTitle: nodeText(titleNode) || document.title || "",
      formSignature,
    };
  }

  function findFormControl(names) {
    for (const n of names) {
      const el = document.querySelector(`[formcontrolname="${CSS.escape(n)}"]`);
      if (el) return el;
    }
    const wanted = new Set(names.map((n) => String(n).toLowerCase()));
    const byFormControl = Array.from(document.querySelectorAll("[formcontrolname]")).find((node) =>
      wanted.has(String(node.getAttribute("formcontrolname") || "").toLowerCase())
    );
    if (byFormControl) return byFormControl;

    // Một số ô Angular chỉ được render động sau khi chọn "Khác" và input con chỉ có `name`
    // (không có formcontrolname trên app-input). Trả container Angular gần nhất để các hàm fill/mark
    // vẫn thao tác giống control thông thường; fallback cuối là chính input.
    for (const n of names) {
      const escaped = CSS.escape(n);
      const named = document.querySelector(
        `input[name="${escaped}"], textarea[name="${escaped}"], select[name="${escaped}"]`
      );
      if (named) return named.closest("app-input, mat-form-field") || named;
    }
    return Array.from(document.querySelectorAll("input[name], textarea[name], select[name]")).map((node) => ({
      node,
      name: String(node.getAttribute("name") || "").toLowerCase(),
    })).find((item) => wanted.has(item.name))?.node || null;
  }

  // Tô VIỀN VÀNG cho field default trên form x-* (legacy). markDefaultsYellow gốc chỉ xử Angular
  // (formcontrolname); ở đây tìm container x-* theo name rồi đổi mọi mark xanh trong đó sang vàng.

  // ============================================================================
  // ENGINE FILL CHO FORM HTML THƯỜNG (input/select/textarea có name)
  // Dùng cho nhóm thủ tục đất đai không render Angular hoặc x-* web-component.
  // ============================================================================

  function standardControlVisible(el) {
    return !!el && (isVisible(standardMarkTarget(el)) || isVisible(el));
  }

  function standardOccurrence(value) {
    const n = Number(value);
    return Number.isInteger(n) && n >= 0 ? n : null;
  }

  function pickStandardControl(elements, occurrence = null) {
    const visible = elements.filter(standardControlVisible);
    const pool = visible.length ? visible : elements;
    const explicitOccurrence = standardOccurrence(occurrence);
    if (explicitOccurrence !== null) return pool[explicitOccurrence] || null;
    return pool.find((el) => !el.disabled) || pool[0] || null;
  }

  // getElementById chỉ có ở document; trong một khối con phải tra bằng querySelector.
  function standardById(root, id) {
    if (!id) return null;
    if (root === document) return document.getElementById(id);
    try {
      return root.querySelector(`#${CSS.escape(id)}`);
    } catch (e) {
      return null;
    }
  }

  function collectStandardInputs(names, root = document) {
    const candidates = standardNameVariants(names);
    const found = [];
    const add = (el) => {
      if (el && ["input", "textarea"].includes(el.tagName?.toLowerCase?.()) && !found.includes(el)) found.push(el);
    };
    for (const n of candidates) {
      const escaped = CSS.escape(n);
      root.querySelectorAll(`input[name="${escaped}"], textarea[name="${escaped}"]`).forEach(add);
    }
    for (const n of candidates) {
      const base = n.startsWith("CongDan_") ? n.slice("CongDan_".length) : n;
      add(standardById(root, "_fc" + base));
      add(standardById(root, base));
    }
    const wanted = new Set(candidates.map((n) => String(n).toLowerCase()));
    Array.from(root.querySelectorAll("input[name], textarea[name]")).forEach((node) => {
      if (wanted.has(String(node.getAttribute("name") || "").toLowerCase())) add(node);
    });
    return found;
  }

  function findStandardInput(names, occurrence = null, root = document) {
    return pickStandardControl(collectStandardInputs(names, root), occurrence);
  }

  function findStandardInputForField(field, candidates, occurrence = null, root = document) {
    return findStandardInput(candidates, occurrence, root) || findStandardDatagridFallbackInput(field);
  }

  function collectStandardSelects(names, root = document) {
    const candidates = standardNameVariants(names);
    const found = [];
    const add = (el) => {
      if (el && el.tagName?.toLowerCase?.() === "select" && !found.includes(el)) found.push(el);
    };
    for (const n of candidates) {
      root.querySelectorAll(`select[name="${CSS.escape(n)}"]`).forEach(add);
    }
    for (const n of candidates) {
      const base = n.startsWith("CongDan_") ? n.slice("CongDan_".length) : n;
      add(standardById(root, "_fc" + base));
      add(standardById(root, base));
    }
    const wanted = new Set(candidates.map((n) => String(n).toLowerCase()));
    Array.from(root.querySelectorAll("select[name]")).forEach((node) => {
      if (wanted.has(String(node.getAttribute("name") || "").toLowerCase())) add(node);
    });
    return found;
  }

  function findStandardSelect(names, occurrence = null, root = document) {
    return pickStandardControl(collectStandardSelects(names, root), occurrence);
  }

  function findStandardSelects(names, occurrence = null, root = document) {
    const found = collectStandardSelects(names, root).filter(standardControlVisible);
    const explicitOccurrence = standardOccurrence(occurrence);
    if (explicitOccurrence !== null) {
      const selected = found[explicitOccurrence];
      return selected ? [selected] : [];
    }
    return found;
  }

  // Nhãn của MỘT option trong nhóm selectboxes: chữ trong <label> bọc chính ô đó (bỏ dấu câu cuối câu).
  function checkboxOptionLabel(el) {
    const label = el?.closest?.("label") || el?.parentElement;
    return foldChoiceText(nodeText(label)).replace(/[.,;:]+$/g, "").trim();
  }

  function findStandardCheckbox(names, optionValue = null, optionLabel = null, root = document) {
    const candidates = standardNameVariants(names);
    const wantedOption = optionValue == null ? "" : String(optionValue);
    // Nhóm selectboxes (vd 12 phạm vi hành nghề thú y) dùng CHUNG name "data[deNghi][]", chỉ khác value
    // (a, b, c…) và nhãn. Key value do Form.io sinh nên BE không đoán được → khớp theo NHÃN mới chắc.
    const wantedLabel = optionLabel == null
      ? ""
      : foldChoiceText(optionLabel).replace(/[.,;:]+$/g, "").trim();
    const matchesOption = (node) => {
      if (wantedOption && String(node.value) === wantedOption) return true;
      if (!wantedLabel) return !wantedOption;
      return checkboxOptionLabel(node) === wantedLabel;
    };
    for (const n of candidates) {
      const selector = `input[type="checkbox"][name="${CSS.escape(n)}"]`;
      const nodes = Array.from(root.querySelectorAll(selector));
      const el = (wantedOption || wantedLabel) ? nodes.find(matchesOption) : nodes[0];
      if (el) return el;
    }
    const wanted = new Set(candidates.map((n) => String(n).toLowerCase()));
    return Array.from(root.querySelectorAll('input[type="checkbox"][name]')).find((node) =>
      wanted.has(String(node.getAttribute("name") || "").toLowerCase()) && matchesOption(node)
    ) || null;
  }

  function findStandardRadio(names, root = document) {
    const candidates = standardNameVariants(names);
    for (const n of candidates) {
      const el = root.querySelector(`input[type="radio"][name="${CSS.escape(n)}"]`);
      if (el) return el;
    }
    return Array.from(root.querySelectorAll('input[type="radio"][name]')).find((node) =>
      candidates.some((name) => formioRadioNameMatches(node.getAttribute("name"), name))
    ) || null;
  }

  function standardMarkTarget(el) {
    return el?.closest?.(".form-group") || el?.parentElement || el;
  }

  function refreshStandardSelectPlugins(select) {
    if (!window.jQuery) return;
    try {
      const $el = window.jQuery(select);
      $el.trigger("change");
      if (typeof $el.selectpicker === "function") $el.selectpicker("refresh");
      if (typeof $el.select2 === "function") $el.trigger("change.select2");
    } catch (e) {
      console.warn("[AutoFill-STD] Không refresh được select plugin:", e);
    }
  }

  // Ô ngày form-builder cổng DVC Bộ Công an (Nth) có nút chọn định dạng cạnh ô nhập (Ngày/Tháng/Năm · Tháng/Năm · Năm).
  // Giấy tờ chỉ ghi NĂM (năm sinh cha/mẹ trên tờ khai hộ chiếu 1.001456) → BE gửi field.dateFormat ("Năm" / "Tháng/Năm"):
  // chọn định dạng TRƯỚC rồi mới gõ. DOM SUY (chưa chụp sau khi bấm nút): tìm trong .input-group của ô một <select> hoặc
  // một mục a/li/button có chữ ĐÚNG nhãn ("Năm" không khớp "Ngày/Tháng/Năm"). Không thấy → gõ như cũ.
  async function pickStandardDateFormat(el, label) {
    if (!el || !label) return false;
    const want = foldChoiceText(label);
    const box = el.closest?.(".input-group") || el.parentElement;
    if (!box) return false;
    for (const select of box.querySelectorAll("select")) {
      const option = Array.from(select.options || []).find((o) => foldChoiceText(o.textContent) === want);
      if (!option) continue;
      if (select.value !== option.value) {
        select.value = option.value;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      }
      return true;
    }
    const item = Array.from(box.querySelectorAll("a, li, button, [data-format]"))
      .find((node) => node !== el && foldChoiceText(node.textContent) === want && !node.querySelector("a, button"));
    if (!item) {
      console.warn(`[AutoFill-STD] ${el.name || el.id}: không thấy nút định dạng "${label}" — gõ thẳng giá trị.`);
      return false;
    }
    item.click();
    await sleep(200);
    return true;
  }

  // keepPortalValue (BE gửi theo ô, cổng DVC Bộ Công an): ô của CHỦ TÀI KHOẢN VNeID mà cổng có thể đổ sẵn (SĐT, email
  // người kê khai…). Ô đang có giá trị KHÔNG do extension ghi (cổng lấy từ VNeID / CSDL dân cư, hoặc cán bộ gõ tay) → giữ
  // nguyên, không ghi giấy tờ đè lên (user 20/11/2026: SĐT/email Phần I cấp lại căn cước bị thay bằng của người trên
  // giấy). Ô extension tự ghi ở lượt trước (data-autofill-value trùng giá trị đang hiện) vẫn ghi lại được khi điền lại.
  // Bản copy ở tro-ly-nguoi-dan-extension-main/content/fill-core.js — sửa một bên thì port bên kia.
  function standardKeepsPortalValue(f, el) {
    if (!f?.keepPortalValue || f.clear || !el) return false;
    const shown = String(el.value ?? "").trim();
    return !!shown && shown !== String(el.dataset?.autofillValue ?? "").trim();
  }

  function fillStandardInput(el, value, options = {}) {
    if (!el) return false;
    setNativeValue(el, value, {
      typing: true,
      commit: options.commit !== false,
      change: options.change,
    });
    markFilled(standardMarkTarget(el));
    return true;
  }

  function parseDmyDate(text) {
    const m = String(text || "").trim().match(/^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})$/);
    if (!m) return null;
    const d = +m[1], mo = +m[2], y = +m[3];
    if (mo < 1 || mo > 12 || d < 1 || d > 31) return null;
    const obj = new Date(y, mo - 1, d);
    return isNaN(obj.getTime()) ? null : obj;
  }

  // Chọn ngày trên LỊCH flatpickr như người dùng: mở lịch → gõ năm → chọn tháng → bấm ô ngày. Instance
  // `el._flatpickr` do script TRANG gắn nên content script (isolated world) KHÔNG đọc được, còn inline script
  // bị CSP cổng chặn; nhưng sự kiện DOM thì tới được listener của flatpickr → flatpickr tự setDate (điền đủ
  // ô ẩn + ô hiển thị theo format riêng của form, bắn onChange cho Form.io). Mọi bước flatpickr xử lý đồng bộ.
  // Trả false khi không mở được lịch / lịch không có dropdown tháng / ngày bị khoá → để fallback gõ chữ.
  function pickFlatpickrCalendarDate(el, dateObj) {
    if (!el || !dateObj) return false;
    const container = el.closest?.(".formio-component-datetime") || el.closest?.(".formio-component") || standardMarkTarget(el);
    const inputs = container ? Array.from(container.querySelectorAll("input")) : [el];
    const visible = inputs.find((n) => n.type !== "hidden" && n.classList.contains("input")) ||
      inputs.find((n) => n.type !== "hidden") || el;
    if (visible.disabled) return false;

    const close = () => document.body?.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
    // Lịch đang mở sẵn (cán bộ vừa bấm vào ô) bị loại khỏi "lịch vừa mở" bên dưới, kể cả khi đó là lịch của chính
    // ô này → rơi xuống gõ chữ, flatpickr xoá lại khi lịch đóng. Đóng hết rồi mới mở.
    if (document.querySelector(".flatpickr-calendar.open")) close();
    const openBefore = new Set(document.querySelectorAll(".flatpickr-calendar.open"));
    visible.dispatchEvent(new FocusEvent("focus"));
    visible.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
    // CHỈ nhận lịch của CHÍNH ô này: lịch nằm trong component, hoặc lịch VỪA mở sau cú bấm. Lấy bừa
    // ".flatpickr-calendar.open" đầu trang là bấm ngày vào lịch của ô KHÁC → ghi sai ngày sang ô đó.
    const calendar = container?.querySelector(".flatpickr-calendar.open") ||
      Array.from(document.querySelectorAll(".flatpickr-calendar.open")).find((c) => !openBefore.has(c));
    if (!calendar) return false;

    const year = calendar.querySelector(".cur-year");
    const month = calendar.querySelector("select.flatpickr-monthDropdown-months");
    if (!year || !month) {
      close();
      return false;
    }
    setNativeValue(year, String(dateObj.getFullYear()), { change: false });
    year.dispatchEvent(new KeyboardEvent("keyup", { bubbles: true, key: "Enter" }));
    month.value = String(dateObj.getMonth());
    month.dispatchEvent(new Event("change", { bubbles: true }));

    const day = Array.from(calendar.querySelectorAll(".dayContainer .flatpickr-day")).find((node) =>
      !node.classList.contains("prevMonthDay") &&
      !node.classList.contains("nextMonthDay") &&
      node.textContent.trim() === String(dateObj.getDate())
    );
    if (!day || day.classList.contains("flatpickr-disabled")) {
      close();
      return false;
    }
    day.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
    if (calendar.classList.contains("open")) close();
    // flatpickr ghi ngày vào ô ẩn gốc theo dateFormat của form (d/m/Y, ISO...) → chỉ cần thấy đúng năm.
    return String(el.value || visible.value || "").includes(String(dateObj.getFullYear()));
  }

  function fillStandardDate(el, value, opts = {}) {
    if (!el) return false;
    const text = String(value ?? "").trim();
    if (!text) return false;
    const group = standardMarkTarget(el);

    // Form.io datetime dùng flatpickr: set .value trực tiếp vào ô bị flatpickr GHI ĐÈ lại rỗng (→ báo
    // "bắt buộc"). Chọn trên lịch để chính flatpickr setDate — không phụ thuộc d/m/Y hay ISO của form.
    const dateObj = parseDmyDate(text);
    if (dateObj && el.classList?.contains("flatpickr-input") && pickFlatpickrCalendarDate(el, dateObj)) {
      markFilled(group);
      return true;
    }

    // Không chọn được trên lịch → fallback GÕ giá trị. Định dạng theo LOẠI ô (BE báo qua opts.iso):
    // - opts.iso=true (ô datetime lưu ISO "Y-m-dTH:i:S", vd tuNgay/denNgay): set ISO + hiển thị "Y-m-d
    //   12:00 AM" (giờ mặc định 00:00). KHÔNG gõ dd/mm/yyyy (ô format Y-m-d sẽ parse sai → 2008-08-26).
    // - mặc định (ô lưu dd/MM/yyyy, vd birthday/identityDate): gõ dd/mm/yyyy như cũ.
    const visible = group?.querySelector?.('input:not([type="hidden"])');
    if (opts.iso && dateObj) {
      const pad = (n) => String(n).padStart(2, "0");
      const ymd = `${dateObj.getFullYear()}-${pad(dateObj.getMonth() + 1)}-${pad(dateObj.getDate())}`;
      setNativeValue(el, `${ymd}T00:00:00`, { typing: false, commit: true });
      if (visible && visible !== el) setNativeValue(visible, `${ymd} 12:00 AM`, { typing: false, commit: true });
      markFilled(group);
      return true;
    }
    setNativeValue(el, text, { typing: true, commit: true });
    if (visible && visible !== el) setNativeValue(visible, text, { typing: true, commit: true });
    markFilled(group);
    return true;
  }

  // Field có cờ clear (BE không có dữ liệu cho ô mà cổng đã đổ sẵn từ tài khoản, vd Ngày sinh người nộp) →
  // XÓA giá trị. Ô flatpickr: xoá ô gốc trước rồi mới blur ô hiển thị — lúc blur flatpickr/Form.io đọc lại ô
  // gốc, thấy rỗng thì setDate("") (xoá hẳn), nếu còn ngày cũ thì nó tự ghi lại.
  function clearStandardDate(el) {
    if (!el) return false;
    const group = standardMarkTarget(el);
    const visible = group?.querySelector?.('input:not([type="hidden"])');
    setNativeValue(el, "", { typing: false, commit: false });
    if (visible && visible !== el) setNativeValue(visible, "", { typing: true, commit: true });
    else el.dispatchEvent(new Event("blur", { bubbles: true }));
    return !String(el.value || "").trim();
  }

  function clearStandardInput(el) {
    if (!el) return false;
    setNativeValue(el, "", { typing: true, commit: true });
    return !String(el.value || "").trim();
  }

  function choiceDisplayText(el) {
    if (!el) return "";
    const span = el.querySelector?.("span");
    const text = span ? span.textContent : el.textContent;
    // Mục của select nhiều có nút xoá "Remove item" (không kèm ":") nằm trong textContent.
    return String(text || "").replace(/Remove item.*/i, "").trim();
  }

  function foldChoiceText(value) {
    return norm(String(value || "")
      .replace(/Đ/g, "D")
      .replace(/đ/g, "d")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      // Đồng nhất MỌI dấu gạch (hyphen/en-dash/em-dash…) + khoảng trắng quanh → 1 space.
      // Tên xã sáp nhập "Phường Xuân Hương – Đà Lạt" (OCR ra en-dash) vs option "… - Đà Lạt"
      // (hyphen) trước đây không khớp → select địa bàn quay vòng chọn mãi không được.
      .replace(/\s*[-–—‐‑]+\s*/g, " "));
  }

  // Dân tộc Bru - Vân Kiều: mỗi cổng ghi một kiểu ("Bru Vân Kiều", "Bru-Vân Kiều", "Bru - Vân Kiều"), giấy tờ có khi
  // chỉ ghi "Bru" / "Vân Kiều" → coi là một; ô có gõ lọc thì gõ "Bru". Không gồm nhóm địa phương "Bru Vân Kiều (Bru)".
  function laBruVanKieu(value) {
    const key = foldChoiceText(value).replace(/[^a-z0-9]/g, "");
    return key === "bru" || key === "bruvankieu" || key === "vankieu";
  }

  function stripAdminPrefix(value) {
    let text = String(value || "");
    let prev = "";
    while (text !== prev) {
      prev = text;
      text = text.replace(/^(tinh|thanh pho|tp|xa|phuong|thi tran|thi xa|huyen|quan)\s+/i, "");
    }
    return text.trim();
  }

  function choiceTextVariants(value) {
    const raw = norm(value);
    const folded = foldChoiceText(value);
    return [raw, folded, stripAdminPrefix(raw), stripAdminPrefix(folded)]
      .filter(Boolean)
      .filter((v, i, arr) => arr.indexOf(v) === i);
  }

  function choiceMatches(el, value) {
    const raw = String(value ?? "");
    const wants = choiceTextVariants(raw);
    const texts = choiceTextVariants(choiceDisplayText(el));
    const dataValues = choiceTextVariants(el?.getAttribute?.("data-value") || "");
    const foldedWant = foldChoiceText(raw);
    const genderValue = foldedWant === "nam" ? "1" : (foldedWant === "nu" ? "2" : "");
    return (
      (laBruVanKieu(raw) && laBruVanKieu(choiceDisplayText(el))) ||
      dataValues.some((v) => wants.includes(v)) ||
      (!!genderValue && dataValues.includes(genderValue)) ||
      texts.some((text) => wants.some((want) => text === want || text.includes(want) || want.includes(text)))
    );
  }

  // Chấm ĐIỂM khớp option (cao = khớp tốt hơn). Dùng để CHỌN option tốt nhất thay cho .find() —
  // .find() lấy option ĐẦU khớp lỏng, nên "Điện Bàn Đông" bị chọn nhầm "Điện Bàn" (option ngắn là
  // CON của giá trị cần). Ưu tiên: khớp data-value/exact text > option CHỨA want > want CHỨA option.
  function choiceScore(optText, optDataValue, value) {
    const wants = choiceTextVariants(String(value ?? ""));
    const texts = choiceTextVariants(optText || "");
    const dataValues = choiceTextVariants(optDataValue || "");
    const foldedWant = foldChoiceText(String(value ?? ""));
    const genderValue = foldedWant === "nam" ? "1" : (foldedWant === "nu" ? "2" : "");
    if (dataValues.some((v) => wants.includes(v))) return 4;
    if (genderValue && dataValues.includes(genderValue)) return 4;
    if (laBruVanKieu(value) && laBruVanKieu(optText)) return 3;            // "Bru" ≡ "Bru-Vân Kiều" ≡ "Bru Vân Kiều"
    if (texts.some((t) => wants.includes(t))) return 3;                    // text == want (chính xác)
    if (texts.some((t) => wants.some((w) => w && t.includes(w)))) return 2; // option CHỨA want
    if (texts.some((t) => wants.some((w) => t && w.includes(t)))) return 1; // want CHỨA option (lỏng)
    return 0;
  }

  // Chọn option KHỚP TỐT NHẤT trong danh sách. getText/getDataValue tuỳ loại phần tử (DOM option,
  // Choices item, hay object Form.io). Hoà điểm → option có TEXT DÀI HƠN (cụ thể hơn) thắng.
  function bestChoiceOption(options, value, getText, getDataValue) {
    let best = null, bestScore = 0, bestLen = -1;
    for (const o of options) {
      const text = getText ? getText(o) : choiceDisplayText(o);
      const dv = getDataValue ? getDataValue(o) : (o && o.getAttribute ? o.getAttribute("data-value") : "");
      const score = choiceScore(text, dv, value);
      if (score <= 0) continue;
      const len = foldChoiceText(text || "").length;
      if (score > bestScore || (score === bestScore && len > bestLen)) {
        best = o; bestScore = score; bestLen = len;
      }
    }
    return best;
  }

  function choiceSearchTerms(select, value) {
    const raw = String(value ?? "").trim();
    if (!raw) return [""];
    const terms = [raw];
    // Chuỗi dài (vd tên cơ quan cấp "Cục Cảnh sát Quản lý hành chính về trật tự xã hội") hay làm
    // fuzzy-search của Choices.js trượt → option không lọt vào danh sách render. Thử thêm cụm ngắn
    // đầu để LỌC ra, việc so khớp cuối vẫn dùng giá trị đầy đủ nên không chọn nhầm.
    const words = raw.split(/\s+/);
    if (words.length > 3) {
      const push = (t) => { if (t && !terms.includes(t)) terms.push(t); };
      push(words.slice(0, 3).join(" "));
      push(words.slice(0, 2).join(" "));
    }
    return terms;
  }

  function isAreaSelectName(name) {
    // village/ward = ô Phường/Xã (con cascade của Tỉnh) trên form Form.io moha — phải nhận là
    // ô địa chỉ để điền SAU Tỉnh và được retry chờ options con load. Thiếu thì điền hụt dù giá trị đúng.
    // maphuongxa: ô Phường/Xã của eForm Lai Châu (CongDan_maPhuongXa) — "maxa" KHÔNG khớp "maphuongxa"
    //   nên phải liệt kê riêng, nếu không ô Xã điền hụt do options con load bất đồng bộ ("lúc được lúc không").
    // tinhthanhphonopdon: ô "Tỉnh/TP nộp đơn" (Form.io ATTP cấp lại) là Choices.js REMOTE-SEARCH — chỉ vài
    //   option mặc định, phải gõ để nạp thêm qua API. Không nhận là area-select → chỉ thử 1 lần ~600ms,
    //   remote nạp chưa kịp thì bỏ. Nhận là area-select để được retry + timeout dài như ô Tỉnh.
    // tinhtp/px1/tinhthanhpho/quanhuyen: các ô Tỉnh/Phường-xã ở cổng Bộ GD&ĐT dvc.moet.gov.vn (Cấp bản sao
    //   văn bằng) — field-key riêng, phải nhận là area-select để cascade Tỉnh→Phường/Xã điền đủ.
    // change_owner_type_idfld: ô "Lý do thay đổi thông tin chủ hộ kinh doanh" (HkdOnline) là select con
    //   cascade theo "Loại đăng ký thay đổi" (CHANGE_OWNER_TYPE_TITLE_IDFld) — danh sách lý do nạp lại
    //   SAU khi đổi Loại, không nhận area-select thì thử 1 lần rồi bỏ, hụt mất "Khác" dù giá trị đúng.
    // diachihoatdong][tinhthanh|xaphuong: Tỉnh/Phường-xã của đơn vị KDVT (Bộ XD, cấp phù hiệu).
    // phuongxaaa/tinhthanhqwaasa: Phường/xã của lô đất (con cascade của data[province] lần 2) và Tỉnh nơi làm
    //   đơn ở tờ đơn Gia hạn GPXD (Bộ XD dvc.moc) — key đặt bừa, không chứa mẫu nào ở trên.
    // tinhnhankq/xanhankq: Tỉnh / Phường-xã nhận kết quả của form đăng ký xe cổng DVC Bộ Công an
    //   (CongDan__fsTinhNhanKQ → CongDan__fsXaNhanKQ, bootstrap-select, danh mục xã nạp theo tỉnh).
    // quequanmapx: Phường/xã địa chỉ cơ quan của form đăng ký mẫu con dấu cổng DVC Bộ Công an
    //   (CongDan__fs_BCAQueQuanMaTinh → CongDan__fs_BCAQueQuanMaPX; ô tỉnh đã khớp "matinh"), xã nạp qua API theo tỉnh.
    // quequanmaqh/noiohientaimaqh: Phường/Xã thường trú / tạm trú của form cấp hộ chiếu phổ thông 1.001456 cùng cổng
    //   (CongDan__fs_BCAQueQuanMaTinh → _BCAQueQuanMaQH, _BCANoiOHienTaiMaTinh → _BCANoiOHienTaiMaQH).
    // bcatinh/bcaxa + tamtru|thuongtru: ba nhóm Tỉnh → Phường/xã của form cấp thị thực 1.001194 cùng cổng
    //   (CongDan__fs_BCATinhTamTru → _BCAXaTamTru, _BCATinhThuongTru → _BCAXaThuongTru, _BCATinhTamTruBaoLanh →
    //   _BCAXaTamTruBaoLanh) — tên không chứa mẫu nào ở trên.
    return /province|district|village|ward|matinh|maphuongxa|maxa|tinhthanhphonopdon|tinhthanhpho|quanhuyen|tinhtp|px1|country_idfld|city_idfld|ward_idfld|street_numberfld|addr[a-z]*ctl|change_owner_type_idfld|diachihoatdong\]\[(tinhthanh|xaphuong)|phuongxaaa|tinhthanhqwaasa|tinhnhankq|xanhankq|quequanmapx|quequanmaqh|noiohientaimaqh|bca(tinh|xa)(tamtru|thuongtru)/.test(String(name || "").toLowerCase());
  }

  function isAreaSelectField(f) {
    return f?.comp === "dom-select" && fieldCandidates(f).some(isAreaSelectName);
  }

  // Đổi Tỉnh xong, ô Phường/Xã con VẪN GIỮ danh sách của tỉnh CŨ tới khi AJAX của cổng về (eForm Nth Lai Châu:
  // CongDan_maPhuongXa nạp lại theo #maTinhThanh, tài khoản đổ sẵn Hà Nội). Danh sách cũ là select thường đã có
  // option nên bị coi "đã ổn định, không có giá trị" → dừng sớm, hụt xã (9/11, 1.115578 "Xã Phong Thổ"). Chụp
  // dấu option của các ô địa bàn khác TRƯỚC khi chọn Tỉnh; Tỉnh đổi giá trị thì ô nào còn y nguyên danh sách
  // cũ trong STANDARD_AREA_CASCADE_RELOAD_MS được coi là ĐANG NẠP.
  const STANDARD_AREA_CASCADE_RELOAD_MS = 8000;
  let standardAreaCascade = null;

  function standardSelectOptionsFingerprint(select) {
    const values = Array.from(select?.options || []).map((o) => o.value);
    return `${values.length}:${values.slice(0, 5).join(",")}:${values.slice(-3).join(",")}`;
  }

  function snapshotStandardAreaCascade(names, occurrence, root) {
    const own = findStandardSelects(names, occurrence, root);
    const stale = new Map();
    document.querySelectorAll("select").forEach((sel) => {
      if (!own.includes(sel) && isAreaSelectName(sel.name || sel.id)) stale.set(sel, standardSelectOptionsFingerprint(sel));
    });
    return { own, values: own.map((sel) => sel.value), stale };
  }

  function commitStandardAreaCascade(snapshot) {
    if (!snapshot?.own.some((sel, i) => sel.value !== snapshot.values[i])) return;
    standardAreaCascade = { until: Date.now() + STANDARD_AREA_CASCADE_RELOAD_MS, stale: snapshot.stale };
  }

  function standardSelectAwaitingCascade(select) {
    const cascade = standardAreaCascade;
    if (!cascade || Date.now() > cascade.until || !cascade.stale.has(select)) return false;
    return cascade.stale.get(select) === standardSelectOptionsFingerprint(select);
  }

  function isPostbackAddressField(f) {
    return fieldCandidates(f).some(isAreaSelectName);
  }

  function dispatchChoiceMouse(el, type) {
    // button 0 (chuột trái), buttons 1 khi nhấn giữ — vài handler bỏ qua click nếu button != 0.
    const init = { bubbles: true, cancelable: true, view: window, button: 0, buttons: type.endsWith("down") ? 1 : 0 };
    try {
      if (typeof PointerEvent === "function" && type.startsWith("pointer")) {
        el.dispatchEvent(new PointerEvent(type, init));
      } else {
        el.dispatchEvent(new MouseEvent(type, init));
      }
    } catch {
      el.dispatchEvent(new Event(type, { bubbles: true, cancelable: true }));
    }
  }

  function choicesVisibleOptions(choices) {
    return Array.from(choices?.querySelectorAll?.(".choices__item--choice") || [])
      .filter((o) => !o.classList.contains("has-no-choices"));
  }

  function choicesListSignature(choices) {
    return choicesVisibleOptions(choices).map(choiceDisplayText).join(" | ");
  }

  function choicesHasNoChoices(choices) {
    return !!choices?.querySelector?.(".choices__item--choice.has-no-choices");
  }

  function choicesDropdownOpen(choices) {
    return !!(
      choices?.classList?.contains("is-open") ||
      choices?.querySelector?.('.choices__list--dropdown[aria-expanded="true"]')
    );
  }

  function setInputValueDirect(el, value) {
    const text = String(value ?? "");
    const proto = Object.getPrototypeOf(el);
    const desc = Object.getOwnPropertyDescriptor(proto, "value");
    if (desc && desc.set) desc.set.call(el, text);
    else el.value = text;
  }

  function dispatchPasteEvent(el, text) {
    try {
      const ev = new ClipboardEvent("paste", { bubbles: true, cancelable: true });
      Object.defineProperty(ev, "clipboardData", {
        get: () => ({ getData: () => String(text ?? "") }),
      });
      el.dispatchEvent(ev);
    } catch {
      el.dispatchEvent(new Event("paste", { bubbles: true, cancelable: true }));
    }
  }

  const STANDARD_AREA_FIELD_BUDGET_MS = 5000;
  const STANDARD_AREA_STABILIZE_BUDGET_MS = 1800;

  function standardSelectBudgetLeft(deadline = 0) {
    return deadline ? deadline - Date.now() : Infinity;
  }

  function standardSelectWaitMs(deadline, requested) {
    if (!deadline) return requested;
    return Math.max(0, Math.min(requested, standardSelectBudgetLeft(deadline)));
  }

  async function waitForStandardSelect(fn, timeout, interval, deadline = 0) {
    const allowed = standardSelectWaitMs(deadline, timeout);
    if (allowed <= 0) return null;
    return waitFor(fn, allowed, Math.min(interval, allowed));
  }

  async function sleepForStandardSelect(delay, deadline = 0) {
    const allowed = standardSelectWaitMs(deadline, delay);
    if (allowed <= 0) return false;
    await sleep(allowed);
    return allowed >= delay;
  }

  const searchedStandardSelects = new WeakSet();

  async function writeChoicesSearch(search, raw, choices, deadline = 0, select = null) {
    if (!search || search.disabled) return false;
    const text = laBruVanKieu(raw) ? "Bru" : String(raw ?? "");
    if (typeof search.focus === "function") search.focus();
    dispatchChoiceMouse(search, "pointerdown");
    dispatchChoiceMouse(search, "mousedown");
    dispatchChoiceMouse(search, "mouseup");
    dispatchChoiceMouse(search, "click");

    // Choices.js trên Form.io thỉnh thoảng không consume việc set value một phát:
    // input có chữ nhưng dropdown vẫn giữ list mặc định. Do đó mô phỏng paste trước,
    // nếu list không đổi mới fallback sang nhập từng ký tự.
    setInputValueDirect(search, "");
    dispatchInputEvent(search, "beforeinput", { data: null, inputType: "deleteContentBackward" });
    dispatchInputEvent(search, "input", { data: null, inputType: "deleteContentBackward" });
    search.dispatchEvent(new Event("change", { bubbles: true }));
    await sleepForStandardSelect(60, deadline);

    const before = choicesListSignature(choices);
    if (!text) return true;

    dispatchPasteEvent(search, text);
    dispatchInputEvent(search, "beforeinput", { data: text, inputType: "insertFromPaste" });
    setInputValueDirect(search, text);
    dispatchInputEvent(search, "input", { data: text, inputType: "insertFromPaste" });
    dispatchKeyboardEvent(search, "keyup", text.slice(-1) || "Unidentified");
    search.dispatchEvent(new Event("change", { bubbles: true }));

    const applied = await waitForStandardSelect(() => {
      if (String(search.value || "") !== text) return null;
      const after = choicesListSignature(choices);
      return after !== before || choicesHasNoChoices(choices) ? true : null;
    }, 450, 50, deadline);
    if (select) searchedStandardSelects.add(select);
    if (applied) return true;

    setInputValueDirect(search, "");
    dispatchInputEvent(search, "input", { data: null, inputType: "deleteContentBackward" });
    await sleepForStandardSelect(50, deadline);
    let typed = "";
    for (const ch of Array.from(text)) {
      typed += ch;
      dispatchKeyboardEvent(search, "keydown", ch);
      dispatchKeyboardEvent(search, "keypress", ch);
      dispatchInputEvent(search, "beforeinput", { data: ch, inputType: "insertText" });
      setInputValueDirect(search, typed);
      dispatchInputEvent(search, "input", { data: ch, inputType: "insertText" });
      dispatchKeyboardEvent(search, "keyup", ch);
      if (!await sleepForStandardSelect(8, deadline)) break;
    }
    search.dispatchEvent(new Event("change", { bubbles: true }));
    const typedApplied = await waitForStandardSelect(() => {
      const after = choicesListSignature(choices);
      return after !== before || choicesHasNoChoices(choices) ? true : null;
    }, 450, 50, deadline);
    // Chữ đã nằm trong ô mà danh sách vẫn đứng yên (cổng Bộ XD cấp phù hiệu: "Tại", "Kính gửi", "Loại hình
    // doanh nghiệp") → gõ thêm MỘT dấu cách vào ĐẦU ô, đúng thao tác tay cán bộ dùng để ô chịu lọc.
    if (!typedApplied) await nudgeChoicesSearchLeadingSpace(search, text, choices, before, deadline);
    if (select) searchedStandardSelects.add(select);
    return true;
  }

  async function nudgeChoicesSearchLeadingSpace(search, text, choices, before, deadline = 0) {
    if (!search || search.disabled || standardSelectBudgetLeft(deadline) <= 0) return false;
    if (typeof search.focus === "function") search.focus();
    try { search.setSelectionRange?.(0, 0); } catch { /* ignore */ }
    dispatchKeyboardEvent(search, "keydown", " ");
    dispatchKeyboardEvent(search, "keypress", " ");
    dispatchInputEvent(search, "beforeinput", { data: " ", inputType: "insertText" });
    setInputValueDirect(search, " " + String(text ?? "").replace(/^\s+/, ""));
    try { search.setSelectionRange?.(1, 1); } catch { /* ignore */ }
    dispatchInputEvent(search, "input", { data: " ", inputType: "insertText" });
    dispatchKeyboardEvent(search, "keyup", " ");
    search.dispatchEvent(new Event("change", { bubbles: true }));
    // Nguồn tìm từ xa trả chậm hơn search client-side → chờ lâu hơn hai bước trên.
    return !!await waitForStandardSelect(() => {
      const after = choicesListSignature(choices);
      return after !== before || choicesHasNoChoices(choices) ? true : null;
    }, 1500, 80, deadline);
  }

  async function openChoicesDropdown(choices, raw, deadline = 0, select = null) {
    const opener =
      choices.querySelector(".form-control.ui.selection.dropdown, .form-control, .choices__inner, [role='combobox']") ||
      choices.querySelector(".choices__list--single") ||
      choices;
    if (!choicesDropdownOpen(choices)) {
      if (typeof opener.focus === "function") opener.focus();
      ["pointerdown", "mousedown", "pointerup", "mouseup", "click"].forEach((type) => dispatchChoiceMouse(opener, type));
      await waitForStandardSelect(() => choicesDropdownOpen(choices), 500, 40, deadline);
    }
    const search = await waitForStandardSelect(() => {
      const input = choices.querySelector(".choices__input--cloned");
      return input && !input.disabled ? input : null;
    }, 500, 40, deadline);
    if (search && !search.disabled) {
      await writeChoicesSearch(search, raw, choices, deadline, select);
    }
  }

  function currentChoicesValue(choices) {
    return choiceDisplayText(choices?.querySelector?.(".choices__list--single .choices__item"));
  }

  // Mục ĐANG CHỌN của Choices: select đơn (.choices__list--single) HOẶC select nhiều (.choices__list--multiple,
  // vd "Loại hình kinh doanh vận tải" cổng Bộ XD cấp phù hiệu). Bỏ placeholder.
  function choicesSelectedItems(choices) {
    return Array.from(choices?.querySelectorAll?.(
      ".choices__list--single .choices__item, .choices__list--multiple .choices__item",
    ) || []).filter((item) => !isPlaceholderText(choiceDisplayText(item)));
  }

  function isStandardMultiSelect(select) {
    if (!select) return false;
    if (select.multiple) return true;
    const group = standardMarkTarget(select);
    const choices = group?.classList?.contains("choices") ? group : group?.querySelector?.(".choices");
    return choices?.getAttribute?.("data-type") === "select-multiple";
  }

  // Select NHIỀU: form có thể chọn SẴN mục mặc định sai (vd "…bằng xe buýt") → bấm nút xoá (×) của các mục
  // không nằm trong giá trị cần, rồi chọn lần lượt từng giá trị. Nhiều giá trị ngăn bằng "|".
  async function fillStandardMultiSelect(select, value) {
    const group = standardMarkTarget(select);
    const choices = group?.classList?.contains("choices") ? group : group?.querySelector?.(".choices");
    const wants = String(value ?? "").split("|").map((s) => s.trim()).filter(Boolean);
    if (!choices || !wants.length) return false;
    for (const item of choicesSelectedItems(choices)) {
      if (wants.some((w) => choiceMatches(item, w))) continue;
      const btn = item.querySelector(".choices__button, [data-button]");
      if (!btn) continue;
      ["pointerdown", "mousedown", "pointerup", "mouseup", "click"].forEach((type) => dispatchChoiceMouse(btn, type));
      await sleep(200);
    }
    let ok = true;
    for (const want of wants) {
      if (!await pickChoicesItem(select, want, 0)) ok = false;
      await sleep(150);
    }
    if (ok) markFilled(group);
    return ok;
  }

  function currentStandardSelectMatches(select, value) {
    if (!select) return false;
    const group = standardMarkTarget(select);
    const choices = group?.classList?.contains("choices") ? group : group?.querySelector?.(".choices");
    const currentChoice = currentChoicesValue(choices);
    if (currentChoice && !isPlaceholderText(currentChoice)) {
      return choiceMatches({ textContent: currentChoice, getAttribute: () => "" }, value);
    }
    const selected = select.selectedOptions?.[0];
    const selectedText = selected ? selected.textContent : "";
    return !!selectedText && !isPlaceholderText(selectedText) && choiceMatches(selected, value);
  }

  function formioKeyFromSelect(select, names = []) {
    const candidates = [select?.name, ...(Array.isArray(names) ? names : [])].filter(Boolean);
    for (const raw of candidates) {
      // Form.io key = segment trong cặp [] CUỐI CÙNG của name. Hỗ trợ cả key PHẲNG data[province]
      // lẫn key LỒNG data[panel_caNhanToChuc][dichVu] (getComponent dùng leaf key). Key phẳng cho leaf
      // y hệt regex cũ nên KHÔNG đổi hành vi thủ tục hiện có; chỉ THÊM khả năng khớp select lồng panel.
      const segments = [...String(raw || "").trim().matchAll(/\[([^\]]+)\]/g)].map((m) => m[1]);
      const leaf = segments.length ? segments[segments.length - 1] : "";
      if (leaf && leaf !== "data" && !leaf.includes("$")) return leaf;
    }
    for (const raw of candidates) {
      const text = String(raw || "").trim();
      if (text && !text.includes("[") && !text.includes("$")) return text;
    }
    return "";
  }

  // Component Form.io ĐÚNG của select. getComponent(leaf) trả component ĐẦU TIÊN trùng key lá, nên hai ô cùng
  // key lá ở hai khối (vd "Tại" data[TinhThanh] và Tỉnh đơn vị KDVT data[T_DonViKinhDoanh][DiaChiHoatDong]
  // [TinhThanh], cổng Bộ XD cấp phù hiệu) bị ghi NHẦM sang ô kia mà vẫn báo thành công. Key lồng → tìm theo
  // đường dẫn đầy đủ; không chắc đúng ô thì trả null để đi đường chọn trên giao diện Choices.
  function formioComponentForSelect(holder, select, names = []) {
    const key = formioKeyFromSelect(select, names);
    if (!key || typeof holder?.formio?.getComponent !== "function") return { key, comp: null, nested: false };
    const fullName = [select?.name, ...(Array.isArray(names) ? names : [])]
      .find((n) => /^data\[/.test(String(n || ""))) || "";
    const segments = [...String(fullName).matchAll(/\[([^\]]+)\]/g)].map((m) => m[1]);
    const nested = segments.length > 1 && segments[segments.length - 1] === key;
    const get = (path) => { try { return holder.formio.getComponent(path); } catch { return null; } };
    if (!nested) return { key, comp: get(key), nested };

    const path = segments.join(".");
    const isThis = (c) => !!c && c.component?.key === key &&
      (!c.path || String(c.path).replace(/\[(\d+)\]/g, ".$1") === path);
    let comp = get(path);
    if (!isThis(comp)) comp = get(key);
    if (!isThis(comp) && typeof holder.formio.everyComponent === "function") {
      comp = null;
      try {
        holder.formio.everyComponent((c) => {
          if (c?.path && isThis(c)) { comp = c; return false; }
          return undefined;
        });
      } catch { /* ignore */ }
    }
    return { key, comp: isThis(comp) ? comp : null, nested };
  }

  function formioOptionText(option) {
    if (!option) return "";
    if (typeof option === "string") return option;
    if (typeof option !== "object") return String(option ?? "");
    const value = option.value;
    return String(
      option.label ||
      option.name ||
      option.text ||
      value?.label ||
      value?.name ||
      value?.text ||
      (typeof value === "string" ? value : "") ||
      ""
    ).replace(/<[^>]+>/g, "");
  }

  function formioFindHolderNear(el) {
    const roots = [];
    let node = el;
    while (node) {
      const ctx = node.__ngContext__ || node.__ng_context__ || node.ngContext;
      if (ctx) roots.push(ctx);
      node = node.parentElement;
    }
    if (!roots.length) return null;

    const seen = new WeakSet();
    const scan = (obj, depth = 0) => {
      if (!obj || typeof obj !== "object" || seen.has(obj) || depth > 6) return null;
      seen.add(obj);
      if (obj.submission?.data && obj.formio?.getComponent) return obj;

      let props = [];
      try { props = Object.getOwnPropertyNames(obj).slice(0, 180); } catch { return null; }
      for (const k of props) {
        let value;
        try { value = obj[k]; } catch { continue; }
        const hit = scan(value, depth + 1);
        if (hit) return hit;
      }
      if (Array.isArray(obj)) {
        for (const value of obj.slice(0, 180)) {
          const hit = scan(value, depth + 1);
          if (hit) return hit;
        }
      }
      return null;
    };

    for (const root of roots) {
      const hit = scan(root);
      if (hit) return hit;
    }
    return null;
  }

  function formioOptionToValue(option, comp = null) {
    if (!option || typeof option !== "object") return option;
    if (option.value && typeof option.value === "object") return option.value;
    if (option.name) return { name: option.name, id: option.id || option.name };
    if (option.value !== undefined && comp?.component?.dataSrc === "values") return option.value;
    if (option.value !== undefined && option.label) return { label: option.label, value: option.value };
    return option.value !== undefined ? option.value : option;
  }

  function knownIdentityAgencyValue(value) {
    const folded = foldChoiceText(value);
    const canonical =
      folded === "bo cong an" ? "Bộ Công an" :
        folded === "giay to khac" ? "Giấy tờ khác" :
          folded.includes("cuc canh sat quan ly hanh chinh ve trat tu xa hoi")
            ? "Cục Cảnh sát quản lý hành chính về trật tự xã hội" :
            "";
    return canonical ? { name: canonical, id: canonical } : null;
  }

  function ensureFormioSelectOption(comp, label, value) {
    const option = { label, value };
    if (Array.isArray(comp.selectOptions) && !comp.selectOptions.some((o) => choiceMatches({ textContent: formioOptionText(o), getAttribute: () => "" }, label))) {
      comp.selectOptions.push(option);
    }
    if (Array.isArray(comp.items) && !comp.items.some((o) => choiceMatches({ textContent: formioOptionText(o), getAttribute: () => "" }, label))) {
      comp.items.push(option);
    }
    const values = comp.component?.data?.values;
    if (Array.isArray(values) && !values.some((o) => choiceMatches({ textContent: formioOptionText(o), getAttribute: () => "" }, label))) {
      values.push(value);
    }
    return option;
  }

  async function fillFormioSelectComponent(select, value, names = [], deadline = 0) {
    if (!select) return false;
    if (!formioKeyFromSelect(select, names)) return false;
    const holder = formioFindHolderNear(select);
    const { key, comp, nested } = formioComponentForSelect(holder, select, names);
    if (!holder || !comp) return false;

    const raw = String(value ?? "").trim();
    if (!raw) return false;
    const findOption = () => {
      const all = [
        ...(Array.isArray(comp.selectOptions) ? comp.selectOptions : []),
        ...(Array.isArray(comp.items) ? comp.items : []),
      ];
      return bestChoiceOption(all, raw, (option) => formioOptionText(option), () => "");
    };

    let option = null;
    const attempts = isAreaSelectName(select.name) ? 8 : 4;
    for (let i = 0; i < attempts; i++) {
      if (standardSelectBudgetLeft(deadline) <= 0) break;
      option = findOption();
      if (option) break;
      try { comp.updateItems?.(); } catch { /* ignore */ }
      try { comp.refreshItems?.(); } catch { /* ignore */ }
      if (!await sleepForStandardSelect(isAreaSelectName(select.name) ? 250 : 120, deadline)) break;
    }

    let finalValue = option ? formioOptionToValue(option, comp) : null;
    if (!finalValue && key === "identityAgency") {
      finalValue = knownIdentityAgencyValue(raw);
      if (finalValue) option = ensureFormioSelectOption(comp, finalValue.name, finalValue);
    }
    if (!finalValue) return false;

    // Key lồng: data[key] ở gốc submission là ô KHÁC (hoặc rác) → chỉ ghi qua component.
    if (!nested) holder.submission.data[key] = finalValue;
    try { comp.setValue(finalValue, { modified: true }); } catch (e) { console.warn("[AutoFill-STD] Form.io setValue lỗi:", key, e); }
    try { comp.updateValue(finalValue, { modified: true }); } catch (e) { console.warn("[AutoFill-STD] Form.io updateValue lỗi:", key, e); }
    try { comp.triggerChange?.({ modified: true }); } catch { /* ignore */ }
    try { comp.redraw?.(); } catch (e) { console.warn("[AutoFill-STD] Form.io redraw lỗi:", key, e); }

    const ok = await waitForStandardSelect(() => currentStandardSelectMatches(select, raw) ||
      choiceMatches({ textContent: formioOptionText(comp.dataValue || (!nested && holder.submission.data[key])), getAttribute: () => "" }, raw),
      800,
      80,
      deadline
    );
    if (!ok) return false;
    markFilled(standardMarkTarget(select));
    return true;
  }

  // comp "dom-vehicle-add" (thủ tục "Cấp GP liên vận Việt-Lào") — bảng "Danh sách phương tiện":
  // - Biển số CÓ trong ô "Chọn phương tiện" (BienSoXeData, nạp từ hồ sơ xe của tài khoản) → chọn + bấm
  //   "Thêm" (themxe) để cổng TỰ đổ dòng đầy đủ.
  // - Biển số KHÔNG có trong tài khoản → bấm "Thêm mới" tạo dòng trống rồi ĐIỀN từng ô của dòng từ dữ liệu xe.
  // field.value = JSON mảng xe (bienSo/trongTai/namSanXuat/nhanHieu/soKhung/soMay/mauSon/hinhThucHoatDong/
  // cuaKhau/tuNgay/denNgay/nienHan). field.addButtonName = name nút thêm.
  function _plateKey(s) {
    return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]/gi, "").toLowerCase();
  }

  function _datagridRows() {
    return [...document.querySelectorAll('.formio-component-DanhSachPhuongTien tbody tr[ref="datagrid-DanhSachPhuongTien-row"]')];
  }

  function _rowIndex(row) {
    const el = row?.querySelector('[name*="[DanhSachPhuongTien]["]');
    const m = el && String(el.getAttribute("name") || "").match(/\[DanhSachPhuongTien\]\[(\d+)\]/);
    return m ? m[1] : null;
  }

  function _rowBienSoInput(idx) {
    return idx == null
      ? null
      : document.querySelector(`[name="${CSS.escape(`data[panel_caNhanToChuc][DanhSachPhuongTien][${idx}][BienSoXe]`)}"]`);
  }

  // Đọc giá trị hiển thị hiện tại của 1 ô (input value hoặc Choices single item) để BIẾT ô đã điền đúng chưa.
  function _rowCellValue(base, sub) {
    const el = document.querySelector(`[name="${CSS.escape(base + sub)}"]`);
    if (!el) return "";
    const group = standardMarkTarget(el);
    const choices = group?.classList?.contains("choices") ? group : group?.querySelector?.(".choices");
    if (choices) {
      const label = currentChoicesValue(choices);
      return label && !isPlaceholderText(label) ? label : "";
    }
    return String(el.value || "").trim();
  }

  function _cellMatches(base, sub, val) {
    if (val == null || val === "") return true;
    const cur = _rowCellValue(base, sub);
    if (!cur) return false;
    return choiceMatches({ textContent: cur, getAttribute: () => "" }, String(val));
  }

  // Điền các ô của MỘT dòng datagrid (theo index) từ object xe. Khớp ô bằng NAME đầy đủ (duy nhất theo index).
  //
  // Form.io datagrid VẼ LẠI (redraw) cả dòng sau MỖI thay đổi → ô điền trước có thể bị reset khi điền ô
  // sau (đặc biệt Choices select mở dropdown). Trong ISOLATED world không set được model qua API, nên
  // dùng vòng VERIFY-REFILL: điền → chờ ổn định → kiểm ô nào còn thiếu → điền lại, lặp tới khi đủ.
  async function _fillDatagridVehicleRow(idx, v) {
    const base = `data[panel_caNhanToChuc][DanhSachPhuongTien][${idx}]`;
    const q = (sub) => document.querySelector(`[name="${CSS.escape(base + sub)}"]`);
    const setText = (sub, val) => { if (val == null || val === "") return; const el = q(sub); if (el) fillStandardInput(el, String(val)); };
    const setDate = (sub, val) => { if (!val) return; const el = q(sub); if (el) fillStandardDate(el, String(val)); };
    const setSel = async (sub, val) => {
      if (!val) return; const name = base + sub; const el = document.querySelector(`select[name="${CSS.escape(name)}"]`);
      if (el) await fillStandardSelectAny(el, String(val), [name], 0);  // datagrid select → pickChoicesItem theo đúng element dòng
    };

    const textJobs = [
      ["[BienSoXe]", v.bienSo], ["[SoChoNgoi]", v.trongTai], ["[NamSanXuat]", v.namSanXuat],
      ["[NhanHieu]", v.nhanHieu], ["[SoKhung]", v.soKhung], ["[SoMay]", v.soMay],
      ["[NienHanSuDung]", v.nienHan || "0"],
    ];
    const dateJobs = [["[NgayCap]", v.tuNgay], ["[NgayHetHan]", v.denNgay]];
    const selJobs = [
      ["[MauSon]", v.mauSon], ["[HinhThucHoatDong]", v.hinhThucHoatDong], ["[CuaKhau]", v.cuaKhau],
    ];
    if (v.loaiPhuongTien) selJobs.push(["[LoaiPhuongTien]", v.loaiPhuongTien]);

    // Lặp tới 4 vòng: mỗi vòng CHỈ điền ô nào đang THIẾU (đã đúng thì bỏ qua → không kích redraw thừa).
    for (let attempt = 0; attempt < 4; attempt++) {
      for (const [sub, val] of textJobs) if (!_cellMatches(base, sub, val)) { setText(sub, val); await sleep(60); }
      for (const [sub, val] of dateJobs) if (!_cellMatches(base, sub, val)) { setDate(sub, val); await sleep(60); }
      // Chờ redraw do text/date settle rồi mới đụng Choices (mở dropdown lúc đang redraw sẽ trượt).
      await sleep(400);
      for (const [sub, val] of selJobs) {
        if (_cellMatches(base, sub, val)) continue;
        await setSel(sub, val);
        await sleep(250);  // để redraw sau khi chọn select này settle trước khi sang ô kế.
      }
      await sleep(300);
      const allDone =
        textJobs.every(([s, val]) => _cellMatches(base, s, val)) &&
        dateJobs.every(([s, val]) => _cellMatches(base, s, val)) &&
        selJobs.every(([s, val]) => _cellMatches(base, s, val));
      if (allDone) break;
    }
  }

  async function fillVehicleAddRows(field, candidates) {
    let vehicles = [];
    try {
      const parsed = JSON.parse(String(field?.value || ""));
      if (Array.isArray(parsed)) vehicles = parsed.filter((v) => v && typeof v === "object");
    } catch {
      // Tương thích ngược: value là danh sách biển số ngăn "|".
      vehicles = String(field?.value || "").split("|").map((s) => s.trim()).filter(Boolean).map((b) => ({ bienSo: b }));
    }
    if (!vehicles.length) return false;

    const rowCount = () => _datagridRows().length;
    const filledBienSo = () =>
      _datagridRows().filter((r) => { const el = _rowBienSoInput(_rowIndex(r)); return el && String(el.value || "").trim(); }).length;
    const findAddButton = () =>
      (field?.addButtonName ? document.querySelector(`button[name="${CSS.escape(field.addButtonName)}"]`) : null) ||
      document.querySelector(".formio-component-themxe button");
    const emptyRow = () =>
      _datagridRows().find((r) => { const el = _rowBienSoInput(_rowIndex(r)); return el && !String(el.value || "").trim(); });

    let done = 0;
    for (const v of vehicles) {
      const select =
        findStandardSelect(candidates, 0) || document.querySelector(`select[name="${CSS.escape(field.name)}"]`);
      const container = select ? standardMarkTarget(select) : null;
      const optionTexts = container
        ? [...container.querySelectorAll('.choices__list--dropdown [role="option"], .choices__item--choice')]
          .map((o) => (o.textContent || "").trim())
          .filter(Boolean)
        : [];
      const want = _plateKey(v.bienSo);
      const optionText = want
        ? optionTexts.find((t) => _plateKey(t) === want) ||
        optionTexts.find((t) => _plateKey(t) && (_plateKey(t).includes(want) || want.includes(_plateKey(t))))
        : null;

      if (select && optionText) {
        // (A) Xe CÓ trong tài khoản → chọn biển số + bấm Thêm, cổng tự đổ dòng.
        const before = { rows: rowCount(), filled: filledBienSo() };
        const picked =
          (await fillFormioSelectComponent(select, optionText, candidates)) ||
          (await fillStandardSelectAny(select, optionText, candidates, 0));
        const btn = findAddButton();
        if (picked && btn) {
          btn.click();
          await waitFor(() => rowCount() > before.rows || filledBienSo() > before.filled, 4000, 150);
          done++;
          continue;
        }
      }

      // (B) Xe KHÔNG có trong tài khoản → dùng dòng trống sẵn có, nếu không có thì bấm "Thêm mới".
      if (!v.bienSo) { console.warn("[AutoFill-STD] Bỏ qua 1 phương tiện thiếu biển số."); continue; }
      let row = emptyRow();
      if (!row) {
        const btn = findAddButton();
        if (!btn) { console.warn("[AutoFill-STD] Không thấy nút Thêm mới"); break; }
        const before = rowCount();
        btn.click();
        await waitFor(() => rowCount() > before, 4000, 150);
        const rows = _datagridRows();
        row = rows[rows.length - 1];
      }
      const idx = _rowIndex(row);
      if (idx == null) { console.warn("[AutoFill-STD] Không xác định được dòng phương tiện mới."); continue; }
      console.warn(`[AutoFill-STD] Biển số "${v.bienSo}" không có trong tài khoản → thêm mới + điền tay dòng ${idx}.`);
      await _fillDatagridVehicleRow(idx, v);
      done++;
    }
    return done > 0;
  }
  // comp "dom-click": NÚT Form.io mở panel nhập liệu (vd "Thêm phương tiện" của cổng Bộ Xây dựng, thủ tục cấp
  // phù hiệu) — phải bấm TRƯỚC các ô trong panel (BE phát field này ngay trước các ô đó). f.buttonKey = key
  // component (wrapper .formio-component-<key>); f.waitName = một ô trong panel: đã hiện thì KHÔNG bấm lại (điền
  // lần 2 không đóng/mở panel), bấm xong chờ ô đó render rồi mới điền tiếp.
  // Nút này là CÔNG TẮC (bấm lần nữa là đóng panel) → mỗi lượt chỉ MỘT cú click, và chỉ bấm lại khi panel
  // vẫn chưa mở sau khi chờ đủ. Nút trong khối Thẩm định render trễ → chờ nút xuất hiện + hết disabled.
  // Không có waitName (vd nút "Thêm" đưa xe trong panel vào danh sách, BE phát SAU các ô panel) → bấm một lần.
  // f.skipIfListed = chữ định danh bản ghi (vd biển số xe): đã có trong một ô bảng trên trang (bản ghi đã thêm
  // ở lượt điền trước) → vòng điền bỏ nút + các ô cùng panel, không thêm trùng (xem fillFormStandard).
  function standardListHasText(text) {
    const want = norm(text);
    if (!want) return false;
    return Array.from(document.querySelectorAll("table td")).some((td) => norm(td.textContent) === want);
  }

  // Khối cha của panel mà nút dom-click phục vụ: theo ô chờ (nút mở panel) hoặc theo chính tên nút (nút "Thêm"
  // nằm trong panel).
  function standardClickPanelPrefix(f) {
    return String(f.waitName || f.name || "").replace(/\[[^\]]*\]$/, "");
  }

  async function clickStandardButton(f, candidates, root = document) {
    // Panel coi là ĐÃ MỞ khi ô chờ hiện, HOẶC bất kỳ ô nào cùng khối cha của nó (data[A][B][x] → data[A][B])
    // hiện ra — phòng tên ô chờ lệch so với form thật mà bấm lần 2 lại đóng mất panel.
    const panelPrefix = String(f.waitName || "").replace(/\[[^\]]*\]$/, "");
    const panelReady = () => {
      if (!f.waitName) return null;
      const el = root.querySelector(`[name="${CSS.escape(f.waitName)}"]`);
      if (el && standardControlVisible(el)) return el;
      if (!panelPrefix.includes("[")) return null;
      return Array.from(root.querySelectorAll(`[name^="${CSS.escape(panelPrefix)}["]`))
        .find(standardControlVisible) || null;
    };
    const findButton = () => {
      const btn = candidates.map((n) => root.querySelector(`button[name="${CSS.escape(n)}"]`)).find(Boolean) ||
        (f.buttonKey ? root.querySelector(`.formio-component-${CSS.escape(f.buttonKey)} button`) : null);
      return btn && !btn.disabled ? btn : null;
    };
    if (panelReady()) return true;
    for (let attempt = 1; attempt <= 2; attempt++) {
      const btn = findButton() || await waitFor(findButton, 2000, 100);
      if (!btn) {
        console.warn(`[AutoFill-STD] Không thấy nút ${f.name} (lần ${attempt}).`);
        return false;
      }
      try { btn.scrollIntoView({ block: "center" }); } catch (_) { /* ignore */ }
      await sleep(150);
      // Chuỗi sự kiện chuột như thao tác tay; click() cuối là cú click DUY NHẤT (không bắn thêm "click").
      ["pointerover", "mouseover", "pointerdown", "mousedown", "pointerup", "mouseup"].forEach((type) => {
        try { btn.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window })); } catch (_) { /* ignore */ }
      });
      btn.click();
      if (!f.waitName) { await sleep(400); return true; }
      if (await waitFor(panelReady, 3000, 100)) {
        // Choices/flatpickr trong panel dựng sau input một nhịp.
        await sleep(300);
        console.log(`[AutoFill-STD] Đã bấm ${f.name} — panel mở (lần ${attempt}).`);
        return true;
      }
      console.warn(`[AutoFill-STD] Bấm ${f.name} lần ${attempt} nhưng panel chưa mở${attempt < 2 ? " → bấm lại" : ""}.`);
    }
    return false;
  }

  // comp "dom-editgrid": bảng Form.io EDITGRID (vd "Danh sách máy chính" của tờ khai đăng ký tàu cá). Khác
  // datagrid: mỗi dòng phải bấm "Thêm" → điền ô data[GRID][i][field] trong dòng đang mở → bấm "Lưu" mới vào
  // danh sách. f.value = mảng object {field: giá trị}. Bảng đã có đủ số dòng (điền lần 2) → không thêm trùng.
  async function fillStandardEditGrid(f, root = document) {
    const key = String(f.gridKey || String(f.name || "").replace(/^data\[|\]$/g, "")).trim();
    const rows = (Array.isArray(f.value) ? f.value : []).filter((r) => r && typeof r === "object");
    if (!key || !rows.length) return false;
    const ref = (suffix) => `[ref="${CSS.escape(`editgrid-${key}-${suffix}`)}"]`;
    const wrap = () => root.querySelector(`.formio-component-${CSS.escape(key)}`);
    const rowCount = () => wrap()?.querySelectorAll(`li${ref("row")}`).length || 0;
    const openSave = () => wrap()?.querySelector(`button${ref("saveRow")}`) || null;
    const press = (btn) => {
      try { btn.scrollIntoView({ block: "center" }); } catch (_) { /* ignore */ }
      ["pointerdown", "mousedown", "pointerup", "mouseup"].forEach((type) => {
        try { btn.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window })); } catch (_) { /* ignore */ }
      });
      btn.click();
    };
    if (!(wrap() || await waitFor(wrap, 2000, 100))) return false;
    if (!openSave() && rowCount() >= rows.length) return true;
    let ok = true;
    for (let i = openSave() ? rowCount() - 1 : rowCount(); i < rows.length; i++) {
      if (!openSave()) {
        const add = wrap()?.querySelector(`button${ref("addRow")}`);
        if (!add || add.disabled) { ok = false; break; }
        press(add);
      }
      const prefix = `data[${key}][${i}][`;
      const firstInput = () => Array.from(wrap()?.querySelectorAll(`[name^="${CSS.escape(prefix)}"]`) || [])
        .find(standardControlVisible) || null;
      if (!await waitFor(firstInput, 3000, 100)) { ok = false; break; }
      await sleep(200);
      for (const [field, value] of Object.entries(rows[i])) {
        if (value === null || value === undefined || value === "") continue;
        const el = wrap()?.querySelector(`input[name="${CSS.escape(prefix + field + "]")}"], textarea[name="${CSS.escape(prefix + field + "]")}"]`);
        if (el && !el.disabled) fillStandardInput(el, String(value));
        else console.warn(`[AutoFill-STD] Editgrid ${key}: không thấy ô ${field} dòng ${i}.`);
        await sleep(60);
      }
      const save = openSave();
      if (!save) { ok = false; break; }
      await sleep(150);
      press(save);
      if (!await waitFor(() => !openSave(), 2500, 100)) {
        console.warn(`[AutoFill-STD] Editgrid ${key}: dòng ${i} chưa lưu được (còn ô bắt buộc trống?).`);
        ok = false;
        break;
      }
      await sleep(200);
    }
    return ok;
  }

  function shouldPreferFormioSelectComponent(select, names = []) {
    if (!select) return false;
    const group = standardMarkTarget(select);
    const choices = group?.classList?.contains("choices") ? group : group?.querySelector?.(".choices");
    if (!choices?.classList?.contains("formio-choices")) return false;

    const key = formioKeyFromSelect(select, names).toLowerCase();
    const selectName = String(select.name || "");
    return (
      isAreaSelectName(selectName) ||
      key === "nation" ||
      key.includes("identityagency")
    );
  }

  function standardFieldIdentity(field) {
    const name = fieldCandidates(field)[0] || field?.name || "";
    const occurrence = standardOccurrence(field?.occurrence);
    return `${name}::${occurrence === null ? "auto" : occurrence}`;
  }

  function standardFieldDeadline(deadlines, field, budgetMs = STANDARD_AREA_FIELD_BUDGET_MS) {
    const key = standardFieldIdentity(field);
    if (!deadlines.has(key)) deadlines.set(key, Date.now() + budgetMs);
    return deadlines.get(key);
  }

  // Chỉ kết luận "không có giá trị" sớm khi nguồn option đã có tính quyết định:
  // - Form.io dùng danh sách tĩnh values/json;
  // - native select thuần đã có option;
  // - hoặc Choices.js đã thực hiện tìm kiếm và trả "không có lựa chọn".
  // Nguồn URL/resource/custom chưa ổn định vẫn được chờ hết ngân sách RIÊNG của ô.
  function standardSelectOptionState(select, value, names = []) {
    if (!select) return { settled: false, hasValue: false };
    const texts = [];
    const holder = formioKeyFromSelect(select, names) ? formioFindHolderNear(select) : null;
    const { comp } = formioComponentForSelect(holder, select, names);
    if (Array.isArray(comp?.selectOptions)) comp.selectOptions.forEach((o) => texts.push(formioOptionText(o)));
    if (Array.isArray(comp?.items)) comp.items.forEach((o) => texts.push(formioOptionText(o)));

    const group = standardMarkTarget(select);
    const choices = group?.classList?.contains("choices") ? group : group?.querySelector?.(".choices");
    if (choices) choicesVisibleOptions(choices).forEach((o) => texts.push(choiceDisplayText(o)));
    Array.from(select.options || []).forEach((o) => texts.push(o.textContent));

    const real = [...new Set(texts.filter(Boolean))].filter((text) => {
      const folded = foldChoiceText(text);
      return folded && folded !== "chon" && !folded.includes("chon ") && !folded.startsWith("-");
    });
    const hasValue = real.some((text) => choiceMatches({ textContent: text, getAttribute: () => "" }, value));
    const dataSrc = String(comp?.component?.dataSrc || "").toLowerCase();
    const staticSource = dataSrc === "values" || dataSrc === "json";
    const hasChoicesSearch = !!choices?.querySelector?.(".choices__input--cloned");
    const plainNativeSource = !comp && !hasChoicesSearch && real.length > 0;
    const searchedEmpty = searchedStandardSelects.has(select) && choicesHasNoChoices(choices);
    const loading = !!(
      comp?.loading || comp?.isLoading ||
      choices?.classList?.contains("is-loading") ||
      choices?.getAttribute?.("aria-busy") === "true" ||
      choices?.querySelector?.('[aria-busy="true"], .is-loading, .spinner-border, .loading')
    );
    // Select thường còn danh sách của tỉnh cũ (vừa đổi Tỉnh) → đang nạp, chưa kết luận "không có giá trị".
    const awaitingCascade = plainNativeSource && standardSelectAwaitingCascade(select);
    return {
      settled: !loading && !awaitingCascade && (staticSource || plainNativeSource || searchedEmpty),
      hasValue,
      awaitingCascade,
    };
  }

  // Ô select Form.io: nhờ content/formio-select-main.js (MAIN world) gọi chính API component — nguồn từ xa thì
  // tải theo từ khoá và chờ API trả thật; danh sách nạp sẵn (custom/values/json) thì chọn thẳng, không gõ tìm
  // (gõ tìm trên nguồn custom làm cổng chạy lại JS nạp danh sách → trống/hiện mã id). Isolated world không thấy
  // instance Form.io nên đường gõ DOM chỉ đoán thời gian chờ và hay trượt/chọn nhầm.
  // handled=false (không phải Form.io từ xa, cầu nối chưa nạp, không tải được) → bên gọi đi đường DOM cũ.
  // handled=true, ok=false → đã tải danh sách mà không có option khớp: để trống, KHÔNG thử đường DOM khớp lỏng.
  const FORMIO_SELECT_REQUEST_EVENT = "__HCC_FORMIO_SELECT_REQUEST__";
  const FORMIO_SELECT_RESULT_EVENT = "__HCC_FORMIO_SELECT_RESULT__";
  const FORMIO_SELECT_READY_ATTR = "data-hcc-formio-select-ready";
  const FORMIO_SELECT_TARGET_ATTR = "data-hcc-formio-select-target";

  // clear=true: bỏ chọn (setValue rỗng của component) thay vì chọn option — xem clearStandardSelect.
  async function fillFormioRemoteSelectViaMain(select, value, { clear = false } = {}) {
    if (!select?.closest?.(".formio-component") || (!clear && !String(value ?? "").trim())) return { handled: false };
    if (document.documentElement?.getAttribute(FORMIO_SELECT_READY_ATTR) !== "1") {
      console.info(`[AutoFill-STD] ${select.name}: cầu nối Form.io (MAIN world) chưa nạp → đường DOM.`);
      return { handled: false, reason: "bridge-not-ready" };
    }
    const requestId = globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    const startedAt = Date.now();
    select.setAttribute(FORMIO_SELECT_TARGET_ATTR, requestId);
    try {
      const result = await new Promise((resolve) => {
        let timer = null;
        const onResult = (event) => {
          let data;
          try { data = JSON.parse(String(event.detail || "{}")); } catch { return; }
          if (data.requestId !== requestId) return;
          clearTimeout(timer);
          document.removeEventListener(FORMIO_SELECT_RESULT_EVENT, onResult);
          resolve(data);
        };
        // Lớn hơn TOTAL_BUDGET_MS bên MAIN (20s) để không bỏ cuộc trong lúc MAIN vẫn đang setValue.
        timer = setTimeout(() => {
          document.removeEventListener(FORMIO_SELECT_RESULT_EVENT, onResult);
          resolve({ handled: false, reason: "timeout" });
        }, 23000);
        document.addEventListener(FORMIO_SELECT_RESULT_EVENT, onResult);
        document.dispatchEvent(new CustomEvent(FORMIO_SELECT_REQUEST_EVENT, {
          detail: JSON.stringify({ requestId, value: String(value ?? ""), clear }),
        }));
      });
      const ms = Date.now() - startedAt;
      if (!result.handled) {
        console.info(`[AutoFill-STD] ${select.name}: cầu nối Form.io bỏ qua (${result.reason || "?"}, ${ms}ms) → đường DOM.`, result);
      } else if (clear) {
        console.info(`[AutoFill-STD] ${select.name}: cầu nối Form.io bỏ chọn (${result.ok ? "xong" : result.reason}, ${ms}ms).`);
      } else if (result.ok) {
        markFilled(standardMarkTarget(select));
        console.info(`[AutoFill-STD] ${select.name}: cầu nối Form.io chọn "${result.label || value}" (${ms}ms).`);
      } else {
        console.warn(`[AutoFill-STD] ${select.name}: không có option khớp "${value}" (${result.reason || "?"}, ${result.options ?? "?"} option, ${ms}ms) → để trống.`);
      }
      return result;
    } finally {
      select.removeAttribute(FORMIO_SELECT_TARGET_ATTR);
    }
  }

  // Field có cờ clear cho ô chọn (BE không có dữ liệu cho ô mà cổng đã chọn sẵn theo tài khoản, vd Giới tính "Nam",
  // Tỉnh thửa đất "Tỉnh Tuyên Quang") → BỎ CHỌN. Ưu tiên cầu nối MAIN world; không có thì bấm nút xoá (×) của
  // Choices nếu ô cho phép.
  async function clearStandardSelect(select) {
    if (!select) return false;
    if (isStandardEmptyControl(select)) return true;
    const viaMain = await fillFormioRemoteSelectViaMain(select, "", { clear: true });
    if (viaMain?.handled) return !!viaMain.ok;
    const btn = standardMarkTarget(select)?.querySelector?.(
      ".choices__list--single .choices__button, .choices__list--single [data-button]"
    );
    if (!btn) return false;
    ["pointerdown", "mousedown", "pointerup", "mouseup", "click"].forEach((type) => dispatchChoiceMouse(btn, type));
    await sleep(200);
    return isStandardEmptyControl(select);
  }

  // BE gắn f.searchOnce cho ô Choices tìm TỪ XA mà mở/gõ lại nhiều lần là HỎNG (cổng Bộ XD cấp phù hiệu: Màu
  // sơn, Loại phương tiện… — mỗi lượt mở lại không chọn gì là ô render sang mã id '63d…'). Chỉ MỘT lượt đúng
  // thao tác tay: mở ô → gõ chữ → thêm MỘT dấu cách vào đầu → chờ kết quả → bấm chọn. Không thấy option thì
  // đóng dropdown để trống cho cán bộ; KHÔNG thử từ khác, KHÔNG ghi thẳng Form.io.
  async function fillChoicesSearchOnce(select, value) {
    const group = standardMarkTarget(select);
    const choices = group?.classList?.contains("choices") ? group : group?.querySelector?.(".choices");
    const raw = String(value ?? "").trim();
    if (!choices || !raw || choices.classList.contains("is-disabled")) return false;
    const isSelected = () => choicesSelectedItems(choices).some((item) =>
      choiceMatches({ textContent: choiceDisplayText(item), getAttribute: () => "" }, raw));
    if (isSelected()) {
      markFilled(group);
      return true;
    }

    const opener = choices.querySelector(".choices__inner, [role='combobox']") || choices;
    if (!choicesDropdownOpen(choices)) {
      if (typeof opener.focus === "function") opener.focus();
      ["pointerdown", "mousedown", "pointerup", "mouseup", "click"].forEach((type) => dispatchChoiceMouse(opener, type));
      await waitFor(() => choicesDropdownOpen(choices), 800, 40);
    }
    const search = await waitFor(() => {
      const input = choices.querySelector(".choices__input--cloned");
      return input && !input.disabled ? input : null;
    }, 800, 40);
    if (!search) return false;

    if (typeof search.focus === "function") search.focus();
    dispatchInputEvent(search, "beforeinput", { data: raw, inputType: "insertText" });
    setInputValueDirect(search, raw);
    dispatchInputEvent(search, "input", { data: raw, inputType: "insertText" });
    await sleep(80);
    await nudgeChoicesSearchLeadingSpace(search, raw, choices, choicesListSignature(choices));

    const target = await waitFor(() => bestChoiceOption(choicesVisibleOptions(choices), raw), 3000, 100);
    if (!target) {
      dispatchKeyboardEvent(search, "keydown", "Escape");
      console.warn(`[AutoFill-STD] ${select.name}: không thấy option "${raw}" sau một lượt tìm → để trống.`);
      return false;
    }
    if (typeof target.scrollIntoView === "function") target.scrollIntoView({ block: "nearest" });
    const clickTarget = target.querySelector("span") || target;
    ["mouseover", "mousemove", "pointerdown", "mousedown", "pointerup", "mouseup", "click"].forEach((type) =>
      dispatchChoiceMouse(clickTarget, type));
    let selected = await waitFor(isSelected, 500, 60);
    if (!selected) {
      // Cùng MỘT option đang được highlight — Enter chỉ xác nhận lựa chọn, không mở/tìm lại.
      dispatchKeyboardEvent(search, "keydown", "Enter");
      dispatchKeyboardEvent(search, "keyup", "Enter");
      selected = await waitFor(isSelected, 500, 60);
    }
    if (selected) markFilled(group);
    return !!selected;
  }

  async function pickChoicesItem(select, value, deadline = 0) {
    const group = standardMarkTarget(select);
    const choices = group?.classList?.contains("choices") ? group : group?.querySelector?.(".choices");
    if (!choices || choices.classList.contains("is-disabled") || choices.getAttribute("aria-disabled") === "true") {
      return false;
    }
    if (standardSelectBudgetLeft(deadline) <= 0) return false;
    const raw = String(value ?? "");
    if (choicesSelectedItems(choices).some((item) => choiceMatches(item, value))) {
      markFilled(group);
      return true;
    }

    let target = null;
    const isAreaSelect = isAreaSelectName(select.name);
    const targetTimeout = isAreaSelect ? 800 : 600;
    const terms = choiceSearchTerms(select, raw);
    for (let ti = 0; ti < terms.length; ti++) {
      if (standardSelectBudgetLeft(deadline) <= 0) break;
      await openChoicesDropdown(choices, terms[ti], deadline, select);
      // Term đầu (chuỗi đầy đủ) chỉ chờ ngắn vì search client-side gần như tức thì; nếu trượt thì
      // sang cụm ngắn hơn. Term cuối mới chờ đủ lâu (phòng options con cascade load bất đồng bộ).
      const isLast = ti === terms.length - 1;
      target = await waitForStandardSelect(() => {
        const options = Array.from(choices.querySelectorAll(".choices__item--choice"))
          .filter((o) => !o.classList.contains("has-no-choices"));
        return bestChoiceOption(options, value);
      }, isLast ? targetTimeout : 450, 100, deadline);
      if (target) break;
    }
    if (!target && standardSelectBudgetLeft(deadline) > 0) {
      // Ô tìm từ xa (cổng Bộ XD cấp phù hiệu: Màu sơn, Loại phương tiện, Kính gửi…): chữ đã vào ô mà danh sách
      // chỉ hiện "Không tìm thấy" — bước viết chữ coi thế là đã lọc nên không tự gõ dấu cách. Gõ lại chữ đầy
      // đủ rồi CHỦ ĐỘNG thêm một dấu cách vào đầu như thao tác tay, chờ kết quả tìm từ xa lâu hơn.
      await openChoicesDropdown(choices, raw, deadline, select);
      const search = choices.querySelector(".choices__input--cloned");
      if (search && !search.disabled) {
        await nudgeChoicesSearchLeadingSpace(search, raw, choices, choicesListSignature(choices), deadline);
        target = await waitForStandardSelect(
          () => bestChoiceOption(choicesVisibleOptions(choices), value),
          2000,
          100,
          deadline
        );
      }
    }
    if (!target) {
      // Chưa thấy option khớp (có thể cascade con chưa nạp xong) → thử lại ở lượt retry/stabilize sau.
      // Không kết luận "vô vọng" nếu nguồn còn đang tải; deadline RIÊNG của ô chặn việc lặp quá lâu.
      return false;
    }

    if (typeof target.scrollIntoView === "function") target.scrollIntoView({ block: "nearest" });
    const search = choices.querySelector(".choices__input--cloned");
    const isSelected = () => choicesSelectedItems(choices).some((item) =>
      choiceMatches({ textContent: choiceDisplayText(item), getAttribute: () => "" }, value));

    // Cách 1 — click tổng hợp đúng option khi dropdown đang mở (ổn với select nhỏ như Giới tính,
    // không dùng Enter để tránh Enter đóng dropdown làm hụt lượt chọn).
    const clickTarget = target.querySelector("span") || target;
    ["mouseover", "mousemove", "pointerdown", "mousedown", "pointerup", "mouseup", "click"].forEach((type) => {
      dispatchChoiceMouse(target, type);
      if (clickTarget !== target) dispatchChoiceMouse(clickTarget, type);
    });
    let selected = await waitForStandardSelect(isSelected, 350, 60, deadline);
    if (!selected) {
      // Một số bản Choices/Form.io bỏ qua MouseEvent tự tạo nhưng vẫn chạy listener khi gọi click().
      try { clickTarget.click(); } catch { /* ignore */ }
      selected = await waitForStandardSelect(isSelected, 350, 60, deadline);
    }

    // Cách 2 — luồng bàn phím Choices.js: highlight bằng mouseover rồi Enter (đã có keyCode 13).
    // Re-query option vì click ở trên có thể đã đổi trạng thái danh sách.
    if (!selected) {
      const again = bestChoiceOption(
        Array.from(choices.querySelectorAll(".choices__item--choice"))
          .filter((o) => !o.classList.contains("has-no-choices")),
        value,
      ) || target;
      dispatchChoiceMouse(again, "mouseover");
      dispatchChoiceMouse(again, "mousemove");
      await sleepForStandardSelect(30, deadline);
      if (search && !search.disabled) {
        dispatchKeyboardEvent(search, "keydown", "Enter");
        dispatchKeyboardEvent(search, "keypress", "Enter");
        dispatchKeyboardEvent(search, "keyup", "Enter");
      } else {
        dispatchChoiceMouse(again, "click");
      }
      selected = await waitForStandardSelect(isSelected, 450, 70, deadline);
    }

    // Cách 3 — ép Enter trên container + đồng bộ Form.io lần cuối.
    if (!selected) {
      dispatchKeyboardEvent(choices, "keydown", "Enter");
      dispatchKeyboardEvent(choices, "keyup", "Enter");
      select.dispatchEvent(new Event("input", { bubbles: true }));
      select.dispatchEvent(new Event("change", { bubbles: true }));
      selected = await waitForStandardSelect(isSelected, 350, 70, deadline);
    }

    // Retry đúng hiện tượng thực tế: option đã có nhưng commit/search state của Choices bị kẹt.
    // Clear search rồi thử term có thêm khoảng trắng, sau đó xoá/điền lại term gốc như thao tác tay.
    if (!selected && search && !search.disabled) {
      for (const term of [raw + " ", raw]) {
        if (standardSelectBudgetLeft(deadline) <= 0) break;
        await openChoicesDropdown(choices, term, deadline, select);
        const again = await waitForStandardSelect(() =>
          bestChoiceOption(choicesVisibleOptions(choices), value),
          targetTimeout,
          80,
          deadline
        );
        if (!again) continue;
        if (typeof again.scrollIntoView === "function") again.scrollIntoView({ block: "nearest" });
        const againClickTarget = again.querySelector("span") || again;
        ["mouseover", "mousemove", "pointerdown", "mousedown", "pointerup", "mouseup", "click"].forEach((type) => {
          dispatchChoiceMouse(again, type);
          if (againClickTarget !== again) dispatchChoiceMouse(againClickTarget, type);
        });
        try { againClickTarget.click(); } catch { /* ignore */ }
        selected = await waitForStandardSelect(isSelected, 450, 60, deadline);
        if (selected) break;
        dispatchChoiceMouse(again, "mouseover");
        dispatchKeyboardEvent(search, "keydown", "Enter");
        dispatchKeyboardEvent(search, "keypress", "Enter");
        dispatchKeyboardEvent(search, "keyup", "Enter");
        selected = await waitForStandardSelect(isSelected, 450, 70, deadline);
        if (selected) break;
      }
    }
    if (!selected) return false;
    markFilled(group);
    return true;
  }

  function fillStandardSelect(el, value) {
    if (!el) return false;
    const raw = String(value ?? "");
    const want = norm(raw);
    const options = Array.from(el.options || []);
    let target =
      options.find((o) => String(o.value) === raw) ||
      options.find((o) => norm(o.textContent) === want) ||
      // Khớp lỏng: chọn option TỐT NHẤT (không lấy option đầu) để "Điện Bàn Đông" không dính "Điện Bàn".
      bestChoiceOption(options, raw, (o) => o.textContent, () => "");
    if (!target) {
      console.warn(`[AutoFill-STD] select[name="${el.name}"] không khớp "${raw}". Option:`,
        options.map((o) => `${o.value}:${o.textContent.trim()}`).filter(Boolean).slice(0, 25));
      return false;
    }

    const currentText = el.selectedOptions?.[0]?.textContent || "";
    const alreadySelected =
      choiceMatches(el.selectedOptions?.[0], raw) ||
      (norm(currentText) && norm(currentText) === norm(target.textContent));
    if (alreadySelected) {
      refreshStandardSelectPlugins(el);
      markFilled(standardMarkTarget(el));
      return true;
    }

    // Form.io select trên cổng này hay render mọi option value="[object Object]".
    // Set bằng `.value` sẽ chọn option đầu cùng value (vd "Bộ Công an") dù target text là
    // "Cục Cảnh sát...". Dùng selectedIndex mới trỏ đúng option đã match bằng text.
    const targetIndex = options.indexOf(target);
    if (targetIndex >= 0 && options.filter((o) => String(o.value) === String(target.value)).length > 1) {
      el.selectedIndex = targetIndex;
    } else {
      const desc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value");
      if (desc && desc.set) desc.set.call(el, target.value);
      else el.value = target.value;
    }
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    el.dispatchEvent(new Event("blur", { bubbles: true }));
    refreshStandardSelectPlugins(el);
    markFilled(standardMarkTarget(el));
    return true;
  }

  async function fillStandardSelectAny(el, value, names = [], occurrence = null, deadline = 0, root = document) {
    const isAreaSelect = names.some(isAreaSelectName) || isAreaSelectName(el?.name);
    if (isAreaSelect && !deadline) deadline = Date.now() + STANDARD_AREA_FIELD_BUDGET_MS;
    if (!el && names.length) {
      el = await waitForStandardSelect(
        () => findStandardSelect(names, occurrence, root),
        isAreaSelect ? 3000 : 2500,
        100,
        deadline
      );
    }
    if (!el) return false;
    if (standardSelectBudgetLeft(deadline) <= 0) return false;
    const initialOptionState = isAreaSelect
      ? standardSelectOptionState(el, value, names)
      : { settled: false, hasValue: false };
    if (initialOptionState.settled && !initialOptionState.hasValue) return false;
    const enabled = await waitForStandardSelect(() => {
      const current = el || (names.length ? findStandardSelect(names, occurrence, root) : null);
      const group = standardMarkTarget(current);
      const choices = group?.classList?.contains("choices") ? group : group?.querySelector?.(".choices");
      if (!current.disabled && (
        !choices ||
        (!choices.classList.contains("is-disabled") && choices.getAttribute("aria-disabled") !== "true")
      )) return current;
      return null;
    }, isAreaSelect ? 3000 : 2500, 100, deadline);
    if (enabled) el = enabled;
    const preferFormio = shouldPreferFormioSelectComponent(el, names);
    // Nguồn động chưa có option trong component: tìm qua Choices trước để tránh chờ Form.io nhiều vòng
    // rồi mới phát hiện giá trị không tồn tại. Nguồn tĩnh/đã có option vẫn giữ đường Form.io nhanh, ổn định.
    if (preferFormio && (!isAreaSelect || initialOptionState.hasValue) &&
      await fillFormioSelectComponent(el, value, names, deadline)) return true;
    if (await pickChoicesItem(el, value, deadline)) return true;
    const searchedOptionState = isAreaSelect
      ? standardSelectOptionState(el, value, names)
      : { settled: false, hasValue: false };
    if (searchedOptionState.settled && !searchedOptionState.hasValue) return false;
    if (await fillFormioSelectComponent(el, value, names, deadline)) return true;
    return fillStandardSelect(el, value);
  }

  async function fillStandardSelectAll(names, value, occurrence = null, deadline = 0, root = document) {
    const isAreaSelect = names.some(isAreaSelectName);
    if (isAreaSelect && !deadline) deadline = Date.now() + STANDARD_AREA_FIELD_BUDGET_MS;
    let filledAny = false;
    const delays = [0, 250, 600, 1200];
    for (let round = 0; round < delays.length; round++) {
      const delay = delays[round];
      if (standardSelectBudgetLeft(deadline) <= 0) break;
      if (delay && !await sleepForStandardSelect(delay, deadline)) break;
      const selects = findStandardSelects(names, occurrence, root);
      if (!selects.length) continue;

      const states = selects.map((sel) => standardSelectOptionState(sel, value, names));
      // Còn danh sách của tỉnh cũ: CHƯA chọn (khớp lỏng trên danh sách cũ là chọn nhầm), chờ thêm lượt trong ngân
      // sách của ô cho tới khi cổng nạp xong danh sách mới.
      if (isAreaSelect && states.every((state) => state.awaitingCascade && !state.hasValue)) {
        if (round === delays.length - 1) delays.push(400);
        continue;
      }
      if (isAreaSelect && states.every((state) => state.settled && !state.hasValue)) {
        console.warn(`[AutoFill-STD] Dừng sớm select "${names[0]}"="${value}" — danh sách đã ổn định và không có giá trị.`);
        break;
      }

      for (const sel of selects) {
        if (currentStandardSelectMatches(sel, value)) {
          markFilled(standardMarkTarget(sel));
          filledAny = true;
          continue;
        }
        const state = standardSelectOptionState(sel, value, names);
        if (isAreaSelect && state.settled && !state.hasValue) continue;
        if (await fillStandardSelectAny(sel, value, names, occurrence, deadline, root)) filledAny = true;
        await sleepForStandardSelect(120, deadline);
      }

      const latest = findStandardSelects(names, occurrence, root);
      if (latest.length && latest.every((sel) => currentStandardSelectMatches(sel, value))) {
        return true;
      }
    }
    return filledAny;
  }

  // Cổng DVC Bộ Công an (form-builder Nth): <select> ẩn + bootstrap-select (div.bootstrap-select đứng ngay sau select).
  // Chạy thật hộ chiếu 1.001456 (18/11): đặt value + change thì ô Tỉnh hiện đúng chữ nhưng Phường/Xã thường trú / tạm trú
  // không chọn được → chọn như người dùng: bấm nút mở menu, chờ mục khớp ĐÚNG tên (khớp đủ chữ trước; bỏ tiền tố
  // Phường/Xã/Tỉnh chỉ khi ra đúng MỘT mục), bấm mục đó — bootstrap-select tự đặt value và bắn change + changed.bs.select
  // cho script cổng. Không thấy thì đóng menu, để đường cũ chạy tiếp. Dùng click() đơn: clickLikeUser bắn hai lần click.
  function bootstrapSelectWrapper(select) {
    if (!select) return null;
    const inside = select.closest?.(".bootstrap-select");
    if (inside) return inside;
    for (let sib = select.nextElementSibling; sib; sib = sib.nextElementSibling) {
      if (sib.classList?.contains("bootstrap-select")) return sib;
    }
    return null;
  }

  function bootstrapItemKey(text) {
    return foldChoiceText(text).replace(/^(phuong|xa|thi tran|dac khu|tinh|thanh pho)\s+/, "").trim();
  }

  async function pickBootstrapSelectItem(select, value, waitMs = 2500) {
    const wrap = bootstrapSelectWrapper(select);
    const button = wrap?.querySelector?.("button.dropdown-toggle");
    const want = String(value ?? "").trim();
    if (!button || button.disabled || !want) return false;
    const wantFull = foldChoiceText(want);
    const wantKey = bootstrapItemKey(want);
    const itemText = (a) => (a.querySelector(".text") || a).textContent || "";
    const findItem = () => {
      const items = Array.from(wrap.querySelectorAll(".dropdown-menu li:not(.disabled) a"));
      const exact = items.find((a) => foldChoiceText(itemText(a)) === wantFull);
      if (exact) return exact;
      const byKey = wantKey ? items.filter((a) => bootstrapItemKey(itemText(a)) === wantKey) : [];
      return byKey.length === 1 ? byKey[0] : null;
    };
    const isOpen = () => wrap.classList.contains("open") || wrap.classList.contains("show");
    if (!isOpen()) button.click();
    const item = await waitFor(findItem, waitMs, 100);
    if (item) {
      item.click();
      await sleep(250);
    }
    if (isOpen()) button.click();
    if (!item) return false;
    const ok = foldChoiceText(select.selectedOptions?.[0]?.textContent || "") === foldChoiceText(itemText(item));
    if (ok) markFilled(standardMarkTarget(select));
    return ok;
  }

  // field.firstOption: chọn mục THẬT đầu tiên (mục ngay dưới "-- Chưa chọn --"). Ô Cơ quan tiếp nhận eForm Bộ Công an
  // (hộ chiếu 1.001456, thẻ tạm trú 1.003460, thị thực 1.001194 — user 19/11/2026) chỉ có cơ quan đã chọn ở bước chọn
  // trường hợp hồ sơ, tên đổi theo tỉnh nên BE không biết trước chữ để khớp.
  function firstRealSelectOption(select) {
    return Array.from(select?.options || []).find((o) => {
      const value = String(o.value ?? "").trim();
      const text = foldChoiceText(o.textContent || "");
      return value && value !== "-1" && !o.disabled && text
        && !text.includes("chua chon") && !/^[-\s.]*(chon|lua chon)[-\s.]*$/.test(text);
    }) || null;
  }

  // Dự phòng khi tên ô (BE suy từ file mapping) lệch DOM thật: ô select đứng cùng khối với nhãn bắt đầu bằng `label`
  // ("Cơ quan tiếp nhận (*)"), leo tối đa 3 cấp cha từ nhãn.
  function findSelectByLabel(label, root = document) {
    const want = foldChoiceText(label);
    if (!want) return null;
    for (const node of Array.from(root.querySelectorAll("label"))) {
      // "17. Cơ quan tiếp nhận (*)" (hộ chiếu đánh số mục) → bỏ số đầu nhãn.
      if (!foldChoiceText(node.textContent || "").replace(/^\d+\s*[.)]?\s*/, "").startsWith(want)) continue;
      const forId = node.getAttribute("for");
      const byFor = forId ? document.getElementById(forId) : null;
      if (byFor?.tagName === "SELECT") return byFor;
      let box = node.parentElement;
      for (let level = 0; box && level < 3; level++, box = box.parentElement) {
        const select = box.querySelector("select");
        if (select) return select;
      }
    }
    return null;
  }

  async function pickFirstSelectOption(select, waitMs = 2500) {
    if (!select) return false;
    const option = firstRealSelectOption(select) || await waitFor(() => firstRealSelectOption(select), waitMs, 100);
    if (!option) return false;
    if (select.value === option.value) {
      markFilled(standardMarkTarget(select));
      return true;
    }
    if (bootstrapSelectWrapper(select) && await pickBootstrapSelectItem(select, option.textContent || "", waitMs)) return true;
    select.value = option.value;
    select.dispatchEvent(new Event("input", { bubbles: true }));
    select.dispatchEvent(new Event("change", { bubbles: true }));
    if (select.value !== option.value) return false;
    markFilled(standardMarkTarget(select));
    return true;
  }

  async function fillStandardCheckbox(el, value) {
    if (!el) return false;
    const wantTrue = value === true || String(value).toLowerCase() === "true" || String(value) === "1";
    const target = standardMarkTarget(el);
    if (el.checked !== wantTrue) {
      // iCheck (cổng DVC Bộ Công an — loại hộ chiếu gắn chip 1.001456): input opacity 0, lớp phủ ins.iCheck-helper nhận cú
      // bấm. Bấm khung .form-group không làm gì; tự đặt checked thì ô vẽ của iCheck + script cổng không biết → bấm lớp phủ.
      const helper = el.parentElement?.querySelector?.(":scope > ins.iCheck-helper");
      (helper || el.closest("label") || target || el).click();
      await sleep(250);
      if (el.checked !== wantTrue) {
        el.checked = wantTrue;
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
        if (helper) el.parentElement.classList.toggle("checked", wantTrue);
      }
    } else {
      // Re-dispatch so Form.io runs dependent copy logic even when the checkbox
      // was already selected in the loaded form.
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    }
    markFilled(target);
    await sleep(350);
    return el.checked === wantTrue;
  }

  // Chữ đi liền SAU một ô radio, dừng ở ô radio kế tiếp — đúng thứ mắt người đọc là nhãn của ô đó.
  // Cần vì hai kiểu markup mà `parentElement.textContent` xử lý sai, đều gặp trên cổng ĐKKD
  // (dangkyquamang.dkkd.gov.vn, trang TaxInformation.aspx, nhóm "Phương pháp tính thuế"):
  //   1. input và chữ nằm ở HAI ô <td> khác nhau -> thẻ cha của input KHÔNG có chữ nào, nhãn đọc ra
  //      rỗng, mà nhãn rỗng thì radioValueMatches cố tình KHÔNG khớp -> không ô nào được tick;
  //   2. CẢ BỐN ô nằm chung MỘT thẻ cha -> mọi ô đều trả về đúng một chuỗi gộp cả bốn nhãn, nên ô
  //      nào cũng "khớp" và bộ điền tick nhầm ô đầu danh sách.
  // Leo lên cấp cha chỉ khi chưa nhặt được chữ nào, và chặn ở TR/TABLE/FORM/BODY để không vơ sang
  // nhãn của nhóm radio khác trên cùng trang.
  function radioTrailingText(radio) {
    // Chỉ leo TỐI ĐA một cấp: đủ cho kiểu hai ô <td>, mà không đi lạc sang nhãn của nhóm khác khi
    // một ô radio thật sự không có chữ nào đi kèm.
    let node = radio;
    for (let hop = 0; hop < 2 && node; hop++) {
      const parts = [];
      for (let sib = node.nextSibling; sib; sib = sib.nextSibling) {
        if (sib.nodeType === 3) {
          parts.push(sib.nodeValue || "");
          continue;
        }
        if (sib.nodeType !== 1) continue;
        if (sib.matches?.('input[type="radio"]') || sib.querySelector?.('input[type="radio"]')) break;
        parts.push(sib.textContent || "");
      }
      const text = parts.join(" ").trim();
      if (text) return text;
      node = node.parentElement;
      if (!node || ["TR", "TABLE", "FORM", "BODY"].includes(node.tagName)) return "";
    }
    return "";
  }

  function radioLabelText(radio) {
    if (!radio) return "";
    const explicit = radio.id ? document.querySelector(`label[for="${CSS.escape(radio.id)}"]`) : null;
    const wrapping = radio.closest("label");
    return String(
      explicit?.textContent ||
      wrapping?.textContent ||
      radioTrailingText(radio) ||
      radio.parentElement?.textContent ||
      ""
    ).trim();
  }

  function radioValueMatches(radio, value) {
    const raw = String(value ?? "").trim();
    const folded = foldChoiceText(raw);
    const radioValue = foldChoiceText(radio?.value || "");
    const label = foldChoiceText(radioLabelText(radio));
    const wants = new Set([folded]);
    if (folded === "nam") wants.add("m");
    if (folded === "nu") wants.add("f");
    if (folded === "ca nhan") wants.add("p");
    if (folded === "phuong phap ke khai") wants.add("dec");
    // Nhãn RỖNG (radio không có <label for> và thẻ cha chỉ chứa mỗi input) thì KHÔNG được coi là
    // khớp: "".includes bất kỳ chuỗi nào cũng đúng, nên một ô nhãn rỗng sẽ nuốt MỌI giá trị và ô
    // đó bị tick bất kể người ta muốn chọn gì.
    return wants.has(radioValue) ||
      (!!label && Array.from(wants).some(
        (want) => !!want && (label === want || label.includes(want) || want.includes(label))));
  }

  async function fillStandardRadio(el, value) {
    if (!el) return false;
    const name = el.getAttribute("name");
    const findGroup = () => name
      ? Array.from(document.querySelectorAll(`input[type="radio"][name="${CSS.escape(name)}"]`))
      : [el].filter(Boolean);
    const findTarget = () => {
      const group = findGroup();
      const matched = group.find((radio) => radioValueMatches(radio, value));
      if (matched) return matched;
      // Nhóm chỉ có MỘT ô thì không có gì để chọn nhầm — vẫn tick như cũ.
      if (group.length === 1) return group[0];
      return null;
    };
    let target = findTarget();
    if (!target) {
      // TUYỆT ĐỐI không tick đại ô đầu tiên. Đây là hồ sơ pháp lý: bỏ trống rồi báo "không điền
      // được" thì cán bộ còn nhìn thấy mà sửa, chứ tick sai một ô là hồ sơ nộp đi mang câu trả lời
      // mà không ai kê khai. Lỗi thật đã gặp: đơn ghi "Khấu trừ", cổng lại nhận "Không phải nộp
      // thuế GTGT". In luôn các ô đang có để lần sau biết cổng đặt tên/nhãn thế nào.
      const group = findGroup();
      console.warn(`[AutoFill-STD] radio không khớp giá trị ${JSON.stringify(value)} — KHÔNG tick ô nào.`,
        group.map((radio) => ({ value: radio.value, nhan: radioLabelText(radio) })));
      return false;
    }

    if (target.disabled) {
      const enabledTarget = await waitFor(() => {
        const current = findTarget();
        return current && !current.disabled ? current : null;
      }, 1200, 80);
      target = enabledTarget || findTarget();
      if (!target) return false;
      if (target.disabled) {
        target.disabled = false;
        target.removeAttribute("disabled");
        target.setAttribute("data-autofill-enabled-disabled-radio", "true");
        target.closest(".form-check")?.classList?.remove("disabled");
        target.closest("[ref='wrapper']")?.classList?.remove("disabled");
      }
    }
    if (!target.checked) {
      const label = target.id ? document.querySelector(`label[for="${CSS.escape(target.id)}"]`) : null;
      (label || target).click();
      await sleep(250);
    }
    if (!target.checked) {
      target.checked = true;
      target.dispatchEvent(new Event("click", { bubbles: true }));
    }
    target.dispatchEvent(new Event("input", { bubbles: true }));
    target.dispatchEvent(new Event("change", { bubbles: true }));
    target.dispatchEvent(new Event("blur", { bubbles: true }));
    markFilled(standardMarkTarget(target));
    return target.checked;
  }

  // Field `clear`: BE xoá giá trị cổng đổ sẵn (vd nhân thân tài khoản khi người nộp theo tờ khai là người
  // khác). Ô vừa bị xoá là ô TRỐNG nên không được mang viền xanh "đã điền"; `markEmpty` → tô đỏ để cán bộ
  // biết phải nhập tay.
  // Field `enableInput`: ô cổng khoá (disabled) theo tài khoản VNeID nhưng người nộp theo tờ khai là người
  // khác → bỏ disabled ở MỌI input của component (ô ngày Form.io = input ẩn flatpickr + ô hiển thị) rồi
  // mới ghi, để cán bộ còn sửa được khi OCR sai.
  function enableStandardFieldInputs(f, candidates, occurrence, root) {
    const el = findStandardInputForField(f, candidates, occurrence, root) || findStandardSelect(candidates, occurrence, root);
    const group = el?.closest?.(".formio-component") || standardMarkTarget(el);
    const inputs = group?.querySelectorAll ? Array.from(group.querySelectorAll("input, select, textarea")) : [];
    if (el && !inputs.includes(el)) inputs.push(el);
    for (const node of inputs) {
      if (!node.disabled && !node.hasAttribute("disabled")) continue;
      node.disabled = false;
      node.removeAttribute("disabled");
      node.setAttribute("data-autofill-enabled-disabled", "true");
    }
  }

  function markStandardCleared(f, candidates, occurrence, root) {
    const el = findStandardInputForField(f, candidates, occurrence, root) || findStandardSelect(candidates, occurrence, root);
    const target = standardMarkTarget(el);
    if (!target?.classList) return;
    target.classList.remove("autofill-filled");
    if (f.markEmpty) target.classList.add("autofill-not-filled");
  }

  function isStandardEmptyControl(control) {
    if (!control || control.disabled) return false;
    if (String(control.name || "").includes("BUSINESS_ACT_TEXTFld")) {
      const code = findStandardInput(["ctl00$C$newBusinessLineCode"]);
      if (String(code?.value || "").trim() || hasAnyBusinessLineInList()) return false;
    }
    const tag = control.tagName.toLowerCase();
    if (tag === "select") {
      const selected = control.selectedOptions && control.selectedOptions[0];
      const text = selected ? selected.textContent : "";
      return !String(control.value || "").trim() || isPlaceholderText(text);
    }
    if (control.type === "hidden") return false;
    return !String(control.value || "").trim();
  }

  // Ô "bắt buộc": Form.io gắn class `required` trên .form-group + `aria-required="true"` trên control
  // + nhãn có dấu (*); các cổng khác có thể dùng `*`/(*) trong nhãn hoặc thuộc tính required.
  function isRequiredGroup(group, control) {
    if (control) {
      if (control.getAttribute("aria-required") === "true" || control.required) return true;
      if (control.getAttribute("aria-required") === "false") return false;
    }
    if (group.classList.contains("required")) return true;
    if (group.querySelector(".field-required")) return true;
    const label = group.querySelector("label, .col-form-label, .control-label");
    if (label && /[*＊]/.test(label.textContent || "")) return true;
    return false;
  }

  // Tô ĐỎ ô TRỐNG. Nếu form có đánh dấu ô bắt buộc (Form.io…) → CHỈ tô ô bắt buộc-mà-trống (để người
  // dùng biết trường buộc phải điền tay mà giấy tờ không có); form không có dấu bắt buộc → tô mọi ô trống.
  function markAllStandardEmptyFieldsRed() {
    const groups = Array.from(document.querySelectorAll(
      // Form.io render trong <div class="formio-form"> (KHÔNG phải <form>) → phải thêm .formio-form,
      // nếu không sẽ KHÔNG bắt được ô nào để tô đỏ trên các cổng Form.io (moha, GPXD…).
      "#form-content .form-group, .form-wrapper .form-group, form .form-group, " +
      ".formio-form .form-group, [ref='webform'] .form-group"
    ));
    const controlOf = (g) => g.querySelector("input[name]:not([type='hidden']), textarea[name], select[name]");
    const requiredOnly = groups.some((g) => isRequiredGroup(g, controlOf(g)));
    for (const group of groups) {
      if (!isVisible(group)) continue;
      const control = controlOf(group);
      if (!control) continue;
      if (!isStandardEmptyControl(control)) continue;
      if (requiredOnly && !isRequiredGroup(group, control)) continue;
      markUnfilled(group);
    }
  }

  function parseStandardDatagridName(name) {
    // Khớp cả grid ở gốc `data[GRID][i][field]` LẪN grid lồng trong panel `data[panel][GRID][i][field]`
    // (vd bảng kê cây xanh data[panel][tbantest][0][stt]). grid = đoạn ngay TRƯỚC [index] — ref DOM
    // (datagrid-<grid>-tbody/row/addRow) dùng đúng leaf này, không kèm tiền tố panel.
    const m = String(name || "").match(/^data(?:\[[^\]]+\])*\[([^\]]+)\]\[(\d+)\]\[([^\]]+)\]$/);
    if (!m) return null;
    return { grid: m[1], index: Number(m[2]), field: m[3] };
  }

  function standardDatagridRows(grid) {
    const escaped = CSS.escape(grid);
    const exactRef = `datagrid-${grid}-row`;
    const tbody =
      document.querySelector(`tbody[ref="datagrid-${escaped}-tbody"]`) ||
      document.querySelector(`tbody[data-key="datagrid-${escaped}"]`) ||
      document.querySelector(`button[ref="datagrid-${escaped}-addRow"]`)?.closest("table")?.querySelector("tbody");
    const rows = tbody
      ? Array.from(tbody.querySelectorAll(`tr[ref="${CSS.escape(exactRef)}"]`))
      : Array.from(document.querySelectorAll(`tr[ref="${CSS.escape(exactRef)}"]`));
    return rows.filter((row) => isVisible(row) || isVisible(row.closest("table")));
  }

  function standardDatagridAddButton(grid) {
    const escaped = CSS.escape(grid);
    return document.querySelector(`button[ref="datagrid-${escaped}-addRow"]`) ||
      Array.from(document.querySelectorAll("button.formio-button-add-row")).find((button) => {
        const table = button.closest("table");
        return !!table?.querySelector?.(`tbody[ref="datagrid-${escaped}-tbody"], tbody[data-key="datagrid-${escaped}"]`);
      }) ||
      null;
  }

  function standardDatagridFallbackColumn(fieldKey, controls) {
    const key = String(fieldKey || "");
    const hasStt = controls.some((el) => /\[stt\]$/i.test(String(el.name || "")));
    if (/^textField1$/i.test(key)) return hasStt ? 1 : 0;
    if (/^textField2$/i.test(key)) return hasStt ? 2 : 1;
    return null;
  }

  function findStandardDatagridFallbackInput(field) {
    for (const name of fieldCandidates(field || {})) {
      const parsed = parseStandardDatagridName(name);
      if (!parsed) continue;
      const row = standardDatagridRows(parsed.grid)[parsed.index];
      if (!row) continue;
      const controls = Array.from(row.querySelectorAll("input[name]:not([type='hidden']), textarea[name]"))
        .filter((el) => standardControlVisible(el) && !el.disabled);
      const col = standardDatagridFallbackColumn(parsed.field, controls);
      if (col == null) continue;
      const target = controls[col];
      if (target) return target;
    }
    return null;
  }

  // Panel Form.io "collapsible" (vd khối "Địa chỉ thửa đất/ địa chỉ xây dựng" của cổng Quảng Ngãi) mặc
  // định ĐÓNG: header có aria-expanded="false" và phần thân chưa mở nên các ô bên trong không điền
  // được (BE trả field nhưng FE báo notFound). Bấm header để mở TRƯỚC khi điền. Chỉ nhắm panel của
  // Form.io (.formio-component-panel) nên không đụng accordion khác của trang.
  async function expandCollapsedFormioPanels() {
    const headers = Array.from(
      document.querySelectorAll('.formio-component-panel [aria-expanded="false"][role="button"]')
    ).filter((el) => el.querySelector?.(".formio-collapse-icon") || el.classList?.contains("card-header"));
    let opened = 0;
    for (const header of headers) {
      try {
        header.click();
        opened += 1;
      } catch { /* panel lỗi không được chặn cả lượt điền */ }
    }
    // Form.io render thân panel sau một nhịp; chờ ngắn để querySelector thấy ô bên trong.
    if (opened) await sleep(300);
    return opened;
  }

  async function ensureStandardDatagridRows(fields) {
    const maxByGrid = new Map();
    for (const f of fields || []) {
      for (const name of fieldCandidates(f)) {
        const parsed = parseStandardDatagridName(name);
        if (!parsed || !Number.isInteger(parsed.index)) continue;
        const current = maxByGrid.get(parsed.grid) ?? -1;
        if (parsed.index > current) maxByGrid.set(parsed.grid, parsed.index);
      }
    }

    for (const [grid, maxIndex] of maxByGrid.entries()) {
      if (maxIndex <= 0) continue;
      // Chờ datagrid render (panel có thể mở chậm) trước khi bấm "Thêm dòng".
      await waitFor(() => standardDatagridRows(grid).length > 0 || standardDatagridAddButton(grid), 2000, 100);
      // Số lần bấm theo đúng số dòng cần (vd >5 nguyện vọng thi tuyển), +2 dự phòng lần bấm hụt; tối thiểu 12.
      const maxClicks = Math.max(12, maxIndex + 2);
      for (let guard = 0; guard < maxClicks && standardDatagridRows(grid).length <= maxIndex; guard++) {
        const before = standardDatagridRows(grid).length;
        const button = standardDatagridAddButton(grid);
        if (!button || button.disabled) break;
        try { button.scrollIntoView({ block: "nearest" }); } catch (_) { /* ignore */ }
        // Form.io "Thêm dòng": một số bản BỎ QUA .click() thuần → bắn cả chuỗi sự kiện chuột rồi mới click().
        for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup", "click"]) {
          try { button.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window })); } catch (_) { /* ignore */ }
        }
        try { button.click(); } catch (_) { /* ignore */ }
        await waitFor(() => standardDatagridRows(grid).length > before, 1500, 80);
        await sleep(180);
      }
      if (standardDatagridRows(grid).length <= maxIndex) {
        console.warn(`[AutoFill-STD] Datagrid "${grid}": chỉ tạo được ${standardDatagridRows(grid).length}/${maxIndex + 1} dòng.`);
      }
    }
  }

  function isOwnerDossierCheckboxField(field) {
    if (field?.comp !== "dom-checkbox") return false;
    const candidates = fieldCandidates(field);
    return candidates.includes("data[isOwnerDossierCheck]") || candidates.includes("data[isOwnerDossier]");
  }

  function standardCheckboxWantsTrue(field) {
    return field?.value === true || String(field?.value).toLowerCase() === "true" || String(field?.value) === "1";
  }

  // "scope" = CSS selector của KHỐI chứa ô, giới hạn vùng dò DOM cho đúng MỘT ô.
  //
  // Cổng DVCQG dựng nhiều khối trên CÙNG một trang bằng các form Form.io riêng nên field-key lặp lại:
  // data[fullname] vừa là "Họ và tên người nộp hồ sơ" (cổng tự đổ tài khoản VNeID đang đăng nhập), vừa
  // là "Họ và tên" trong mục Thông tin chung của tờ đơn — hai ô đó là HAI NGƯỜI khác nhau khi nộp thay.
  // Không giới hạn vùng dò thì querySelector luôn trúng ô ĐẦU TIÊN theo thứ tự tài liệu, tức khối người
  // nộp, và ta ghép họ tên người này với giấy tờ tùy thân người kia — nhìn vào vẫn thấy "đủ dữ liệu"
  // nên không ai soát ra.
  //
  // "scopeAway" = tên ô CHỈ có ở KHỐI CẤM (vd ô tích "Người nộp hồ sơ là chủ hồ sơ" chỉ có ở khối
  // người nộp). Selector scope có thể trỏ vào panel BỌC cả khối cấm (Form.io đặt tên panel theo key
  // nên panel tờ đơn có thể là panel gốc của cả trang) — lúc đó querySelector vẫn trúng ô ĐẦU TIÊN,
  // tức ô của khối cấm. Khai scopeAway để phát hiện vùng dò còn quá rộng và thu hẹp lại.
  //
  // "scopeNear" = tên một ô CÙNG KHỐI với ô đang điền nhưng KHÔNG trùng tên với khối cấm (vd
  // data[bangCapChuyenMon] chỉ có trong tờ đơn). Dùng làm neo để leo ngược lên đúng khối.
  //
  // Trả về: document (không khai scope) | Element (khối cần dò) | null (không tách được → BỎ ô).
  function standardScopeRoot(field) {
    const selector = String(field?.scope || "").trim();
    const away = standardScopeAwayNames(field);
    let root = document;
    if (selector) {
      try {
        root = document.querySelector(selector);
      } catch (e) {
        // Selector hỏng (hoặc trình duyệt quá cũ không hiểu :has) → KHÔNG được rơi về cả trang: ô khai
        // scope là ô có field-key trùng với khối cấm, dò cả trang là ghi đè thẳng lên khối đó.
        console.warn(`[AutoFill-STD] scope không hợp lệ "${selector}" → bỏ ô ${field?.name}:`, e);
        return null;
      }
    }
    if (!away.length) return root;
    // Vùng dò không chứa khối cấm (hoặc trang này không render khối cấm) → đã đủ hẹp.
    if (root && !standardScopeHasControl(root, away)) return root;
    const narrowed = standardAnchoredScopeRoot(field?.scopeNear, away);
    if (narrowed) return narrowed;
    // Thà bỏ trống cho cán bộ điền tay còn hơn ghi đè nhân thân người khác vào khối cấm.
    console.warn(
      `[AutoFill-STD] ${field?.name}: không tách được vùng dò khỏi khối "${away.join(", ")}" → bỏ ô.`,
    );
    return null;
  }

  function standardScopeAwayNames(field) {
    const raw = field?.scopeAway;
    return (Array.isArray(raw) ? raw : [raw]).map((name) => String(name ?? "").trim()).filter(Boolean);
  }

  function standardScopeHasControl(root, names) {
    if (!root) return false;
    // PHẢI dò theo cùng bộ biến thể tên mà vòng điền dùng (standardNameVariants). Khối người nộp hồ sơ
    // do Angular dựng nên ô mang name TRẦN "ownerFullname", còn BE gửi khoá Form.io "data[ownerFullname]";
    // so khớp nguyên văn thì không thấy mốc nào, vùng dò tưởng đã đủ hẹp và ô của tờ đơn rơi thẳng vào
    // khối người nộp.
    return standardNameVariants(names).some((name) => {
      try {
        return !!root.querySelector(`[name="${CSS.escape(name)}"]`);
      } catch (e) {
        return false;
      }
    });
  }

  // Khối cần dò = tổ tiên CAO NHẤT của ô neo mà vẫn CHƯA chứa khối cấm.
  function standardAnchoredScopeRoot(near, away) {
    const anchorName = String(near ?? "").trim();
    if (!anchorName || !away.length) return null;
    let anchor = null;
    try {
      anchor = document.querySelector(`[name="${CSS.escape(anchorName)}"]`);
    } catch (e) {
      anchor = null;
    }
    let node = anchor?.parentElement || null;
    let root = null;
    while (node && node !== document.body && node !== document.documentElement) {
      if (standardScopeHasControl(node, away)) break;
      root = node;
      node = node.parentElement;
    }
    return root;
  }

  // ---- KHỐI NHÂN THÂN CẤM GHI (vd "Thông tin người nộp hồ sơ" = tài khoản VNeID đang đăng nhập) ----
  //
  // BE không phát ô nào của khối này nên MỌI giá trị của ta xuất hiện ở đó đều là ghi đè ngoài ý muốn.
  // Nguyên nhân có thể là vùng dò trượt sang khối cấm, vòng điền lại, HOẶC chính cổng tự sao chép sang
  // sau khi ta điền khối khác — scope chỉ chặn được nguyên nhân đầu. Cách chặn không phụ thuộc nguyên
  // nhân: chụp giá trị khối cấm TRƯỚC khi điền, xong xuôi ô nào đổi thành ĐÚNG dữ liệu ta vừa ghi thì
  // trả lại giá trị cũ. Giá trị lạ (do cổng tự đổi) không đụng tới.
  //
  // Nhận diện khối cấm từ chính payload, không hardcode thủ tục: mốc scopeAway nào KHÔNG phải ô dữ liệu
  // ta sẽ điền thì chỉ có ở khối cấm. Leo ngược từ mốc đó, dừng ngay trước khi vùng dò chạm ô dữ liệu
  // của khối ĐƯỢC PHÉP điền (ô không khai scope — vd data[ownerFullname] của khối chủ hồ sơ).
  const STANDARD_DATA_COMPS = new Set(["dom-input", "dom-date", "dom-datetime", "dom-select", "raw"]);

  function standardUnscopedDataNames(fields) {
    const names = new Set();
    for (const f of fields || []) {
      // Ô khai scope dùng chung field-key với khối cấm (data[fullname] của tờ đơn) → không phải mốc.
      // Checkbox/radio không phải ô dữ liệu nhân thân: ô tích "Người nộp hồ sơ là chủ hồ sơ" nằm NGAY
      // trong khối cấm và ta có chạm để mở khoá khối sau, lấy nó làm mốc dừng thì khối cấm hụt mất.
      if (f?.scope || f?.scopeNear || !STANDARD_DATA_COMPS.has(f?.comp)) continue;
      for (const n of fieldCandidates(f)) names.add(String(n));
    }
    return names;
  }

  function standardForbiddenRoots(fields) {
    const allowed = standardUnscopedDataNames(fields);
    const guards = new Set();
    for (const f of fields || []) {
      for (const name of standardScopeAwayNames(f)) {
        if (!allowed.has(name)) guards.add(name);
      }
    }
    const stop = Array.from(allowed);
    const roots = [];
    for (const guard of guards) {
      let marker = null;
      try {
        marker = document.querySelector(`[name="${CSS.escape(guard)}"]`);
      } catch (e) {
        marker = null;
      }
      if (!marker) continue;
      let node = marker.parentElement;
      let root = null;
      while (node && node !== document.body && node !== document.documentElement) {
        if (stop.length && standardScopeHasControl(node, stop)) break;
        root = node;
        node = node.parentElement;
      }
      if (root && !roots.includes(root)) roots.push(root);
    }
    return roots;
  }

  function standardInsideForbidden(roots, node) {
    if (!node || node === document) return false;
    return (roots || []).some((root) => root === node || (root.contains && root.contains(node)));
  }

  function standardControlText(el) {
    if (!el) return "";
    if (String(el.tagName || "").toLowerCase() === "select") {
      const option = el.options ? el.options[el.selectedIndex] : null;
      return String((option && option.text) ?? el.value ?? "");
    }
    return String(el.value ?? "");
  }

  function snapshotStandardControls(roots) {
    const snapshot = [];
    for (const root of roots || []) {
      const controls = root.querySelectorAll ? root.querySelectorAll("input, textarea, select") : [];
      Array.from(controls).forEach((el) => {
        snapshot.push({ el, value: el.value, text: standardControlText(el) });
      });
    }
    return snapshot;
  }

  // Khoá so khớp "giá trị này là của ta": bỏ dấu, bỏ khoảng trắng để "Tỉnh Lai Châu" (ta gửi) khớp
  // được nhãn option "Tỉnh Lai Châu" đang hiển thị trên ô select của khối cấm.
  function standardValueKey(value) {
    return foldChoiceText(String(value ?? "")).replace(/\s+/g, "");
  }

  function standardWrittenValueKeys(fields) {
    const keys = new Set();
    const add = (value) => {
      if (value === true || value === false || value === null || value === undefined) return;
      const key = standardValueKey(value);
      if (key.length >= 2) keys.add(key);
    };
    for (const f of fields || []) {
      const value = f?.value;
      if (value && typeof value === "object") Object.values(value).forEach(add);
      else add(value);
    }
    return keys;
  }

  function restoreStandardForbidden(snapshot, writtenKeys) {
    const reverted = [];
    for (const item of snapshot || []) {
      const el = item?.el;
      if (!el || el.isConnected === false) continue;
      const now = standardControlText(el);
      if (now === item.text) continue;
      if (!writtenKeys.has(standardValueKey(now))) continue;
      try {
        el.value = item.value;
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
      } catch (e) {
        continue;
      }
      const target = standardMarkTarget(el);
      if (target && target.classList) target.classList.remove("autofill-filled");
      reverted.push(el.name || el.id || "(?)");
    }
    return reverted;
  }

  // Vùng dò của ô khai scope, CÓ CHỜ khối render. Xem chú thích ở vòng điền: khối tờ đơn do Form.io
  // dựng trễ hơn khối Angular đầu trang, không chờ thì ô của tờ đơn bị bỏ trắng oan.
  async function standardScopeRootWaiting(field) {
    const root = standardScopeRoot(field);
    if (root || !field?.scope) return root;
    return await waitFor(() => standardScopeRoot(field), 3000, 100);
  }

  function orderStandardFields(fields) {
    const ownerCheckboxes = fields.filter(isOwnerDossierCheckboxField);
    const regularFields = fields.filter((field) => !isOwnerDossierCheckboxField(field));

    return [
      // Khi người nộp KHÁC chủ hồ sơ, bỏ tick trước để cổng mở các ô chủ hồ sơ rồi mới điền dữ liệu.
      ...ownerCheckboxes.filter((field) => !standardCheckboxWantsTrue(field)),
      ...regularFields.filter((field) => !isPostbackAddressField(field)),
      ...regularFields.filter((field) => isPostbackAddressField(field)),
      // Checkbox này tự sao chép người nộp sang chủ hồ sơ. Phải tick SAU KHI người nộp đã được điền,
      // nếu không cổng sẽ sao chép giá trị cũ đang có trên form và ghi đè chủ hồ sơ vừa bóc tách.
      ...ownerCheckboxes.filter(standardCheckboxWantsTrue),
    ];
  }

  // Báo cáo lần điền gần nhất, GHI RA DOM (thuộc tính trên <html>) chứ không phải biến JS: content
  // script chạy ở "isolated world" nên script dán vào Console của trang KHÔNG đọc được biến của nó,
  // còn DOM thì dùng chung. Nhờ vậy docs/crawl-eform.js đọc được extension đã quyết định gì cho từng ô:
  // vùng dò ra khối nào, ô nào bị bỏ, và bản extension nào đang chạy.
  function publishStandardFillReport(result, scopeLog) {
    try {
      const report = {
        version: APP_VERSION_LABEL,
        at: new Date().toISOString(),
        filled: result.filled,
        notFound: result.notFound,
        errors: result.errors,
        scope: scopeLog,
      };
      document.documentElement.setAttribute("data-autofill-report", JSON.stringify(report));
    } catch (e) {
      console.warn("[AutoFill-STD] Không ghi được báo cáo ra DOM:", e);
    }
  }

  // ── Cổng DVC Bộ Công an — Thông báo lưu trú: thêm người lưu trú qua modal (comp "bca-guest-list") ──
  // value = [{hoTen, soDinhDanh, fields: [{id, comp, value}]}], mỗi người một lượt: bấm "THÊM MỚI NGƯỜI LƯU TRÚ" →
  // modal #addpersonLT → điền theo id (guest_*) đúng thứ tự BE gửi → "Lưu". Trang chỉ thêm dòng vào bảng
  // #listTTNguoiLuuTru khi hợp lệ; lỗi thì hiện toastr đỏ và GIỮ modal → dừng ở người đó cho cán bộ sửa tay, không
  // mở thêm modal chồng lên. Người khai (tài khoản) cũng là người lưu trú → tích "Người khai thông tin là Người lưu
  // trú" để cổng tự đổ dữ liệu VNeID và khoá ô nhân thân; ô bị khoá thì không ghi đè.
  // Bản copy của tro-ly-nguoi-dan-extension/content/fill-core.js (fillBcaGuestList) — sửa một bên thì port bên kia;
  // khác duy nhất: ngày gán qua content/bca-datepicker-main.js (CustomEvent) thay vì background.
  const BCA_GUEST_MODAL = "addpersonLT";
  const BCA_DATES_REQUEST_EVENT = "__HCC_BCA_DATES_REQUEST__";
  const BCA_DATES_RESULT_EVENT = "__HCC_BCA_DATES_RESULT__";

  function bcaGuestFold(s) {
    return String(s || "").replace(/Đ/g, "D").replace(/đ/g, "d")
      .normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\s+/g, " ").trim().toLowerCase();
  }

  function bcaVisible(el) {
    return !!el && getComputedStyle(el).display !== "none" && el.getClientRects().length > 0;
  }

  function bcaGuestListed(guest) {
    const table = document.getElementById("listTTNguoiLuuTru");
    const text = bcaGuestFold(table?.textContent);
    if (!text) return false;
    const id = String(guest.soDinhDanh || "");
    return id ? text.includes(bcaGuestFold(id)) : text.includes(bcaGuestFold(guest.hoTen));
  }

  function bcaToastError() {
    const toasts = Array.from(document.querySelectorAll("#toast-container .toast-error .toast-message"));
    return toasts.map((t) => t.textContent.trim()).filter(Boolean).pop() || "";
  }

  async function bcaSetPickerDates(dates) {
    if (!dates.length) return null;
    const requestId = globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    const res = await new Promise((resolve) => {
      const onResult = (event) => {
        let data;
        try { data = JSON.parse(String(event.detail || "{}")); } catch { return; }
        if (data.requestId !== requestId) return;
        clearTimeout(timer);
        document.removeEventListener(BCA_DATES_RESULT_EVENT, onResult);
        resolve(data);
      };
      const timer = setTimeout(() => {
        document.removeEventListener(BCA_DATES_RESULT_EVENT, onResult);
        resolve(null);
      }, 3000);
      document.addEventListener(BCA_DATES_RESULT_EVENT, onResult);
      document.dispatchEvent(new CustomEvent(BCA_DATES_REQUEST_EVENT, { detail: JSON.stringify({ requestId, dates }) }));
    });
    console.log("[AutoFill-STD] BCA datepicker:", res);
    if (!res?.ok) {
      // Cầu nối chưa nạp: ít nhất ghi chữ và đóng lịch.
      for (const { id, value } of dates) {
        const el = document.getElementById(id);
        if (!el) continue;
        fillStandardInput(el, value);
        el.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", keyCode: 27, which: 27, bubbles: true }));
        el.blur?.();
      }
    }
    return res;
  }

  // Tích "Người khai thông tin là Người lưu trú": cổng thiếu dữ liệu VNeID thì bật hộp #Noti_Miss_Info và tự bỏ tích
  // → đóng hộp đó, điền đủ ô như người thường.
  async function bcaTickSelfGuest() {
    const box = document.getElementById("chkIS_CHANGED_PERSON");
    if (!box || box.disabled) return false;
    if (!box.checked) box.click();
    await sleep(600);
    const miss = document.getElementById("Noti_Miss_Info");
    if (bcaVisible(miss)) {
      miss.querySelector("[data-dismiss='modal'] button, [data-dismiss='modal']")?.click();
      await sleep(300);
    }
    return box.checked;
  }

  async function bcaFillGuestField(sub) {
    const value = String(sub.value ?? "");
    if (sub.comp === "dom-radio") {
      const radio = document.querySelector(`#${BCA_GUEST_MODAL} input[type="radio"][name="${CSS.escape(sub.id)}"][value="${CSS.escape(value)}"]`);
      if (!radio || radio.disabled) return !!radio;
      if (!radio.checked) radio.click();
      return radio.checked;
    }
    const el = document.getElementById(sub.id);
    if (!el) return false;
    if (sub.comp === "dom-select") {
      // Ô bị khoá chờ cổng mở (chọn quốc tịch Việt Nam mới mở Tỉnh/Xã) hoặc chờ danh sách con nạp theo ô cha.
      const ready = () => !el.disabled && Array.from(el.options || []).some((o) => o.value && o.value !== "-1");
      if (!ready()) await waitFor(ready, 3000, 100);
      if (el.disabled) return true; // ô cổng khoá theo dữ liệu VNeID (đã tích người khai là người lưu trú)
      return fillStandardSelect(el, value);
    }
    if (el.disabled) return true;
    return fillStandardInput(el, value);
  }

  async function fillBcaGuest(guest) {
    const opener = document.querySelector("#btnAddPersonLT button") || document.getElementById("btnAddPersonLT");
    const modal = document.getElementById(BCA_GUEST_MODAL);
    if (!opener || !modal) return { ok: false, reason: "không thấy nút Thêm mới người lưu trú" };
    if (bcaVisible(modal)) return { ok: false, reason: "hộp Thêm mới người lưu trú đang mở dở" };
    opener.click();
    if (!await waitFor(() => bcaVisible(document.getElementById("guest_txtCITIZENNAME")), 4000, 100)) {
      return { ok: false, reason: "không mở được hộp Thêm mới người lưu trú" };
    }
    await sleep(300);
    const notifierId = String(document.getElementById("txtIDENTIFIER_NUMBER")?.value || "").replace(/\D/g, "");
    if (notifierId && notifierId === String(guest.soDinhDanh || "")) await bcaTickSelfGuest();

    const dates = [];
    const missing = [];
    for (const sub of guest.fields || []) {
      if (sub.comp === "dom-date") {
        const el = document.getElementById(sub.id);
        if (el && !el.disabled) dates.push({ id: sub.id, value: String(sub.value) });
        continue;
      }
      try {
        if (!await bcaFillGuestField(sub)) missing.push(sub.id);
      } catch (e) {
        console.warn(`[AutoFill-STD] BCA người lưu trú: lỗi ô ${sub.id}:`, e);
        missing.push(sub.id);
      }
      // Quốc tịch / Tỉnh đổi là cổng mở khối địa chỉ / nạp lại danh sách Xã.
      await sleep(sub.id === "guest_mulNATIONALITY" || sub.id === "guest_cboRDPROVINCE_ID" ? 400 : 60);
    }
    await bcaSetPickerDates(dates);
    if (missing.length) console.warn(`[AutoFill-STD] BCA người lưu trú ${guest.hoTen}: chưa điền được`, missing);

    document.getElementById("btnSaveNLT")?.click();
    const saved = await waitFor(() => !bcaVisible(modal) && bcaGuestListed(guest), 5000, 150);
    if (saved) return { ok: true, missing };
    return { ok: false, reason: bcaToastError() || "cổng chưa nhận, kiểm tra các ô báo đỏ trong hộp" };
  }

  // Ảnh chân dung 4x6 (comp "bca-photo", value {name, type, dataUrl} — BE đã đổi sang JPEG dưới 2 MB): ô tải ảnh ĐẦU trang
  // kê khai cổng DVC Bộ Công an (hộ chiếu 1.001456, thẻ tạm trú 1.003460: input file name="filename46", id custom-file-input-46, có thuộc tính
  // typeimg, trong #A08-checkimg). Gắn tệp vào input rồi phát input/change như người chọn tệp; KHÔNG bấm nút "Tải ảnh" (nút
  // đó mở hộp chọn tệp của Windows). Cổng đọc tệp lúc change (kiểm .jpg + dung lượng, hiện tên / ảnh xem trước) — SUY theo
  // DOM đã ghi ở attach-core.js, chưa chạy cổng thật.
  // Bản copy ở tro-ly-nguoi-dan-extension-main/content/fill-core.js (fillBcaPhotoField) — sửa một bên thì port bên kia.
  // Chữ của RIÊNG một ô tải ảnh (chữ + placeholder / title / aria-label): khung = tổ tiên lớn nhất (tối đa 5 cấp) chỉ
  // chứa đúng một input file. Cha đã chứa nhiều ô (ba ô đứng phẳng một hàng) → lấy các phần tử anh em đứng trước input,
  // dừng ở ô tải ảnh liền trước.
  function bcaPhotoSlotText(input) {
    const FILE = 'input[type="file"]';
    const hasFile = (el) => !!(el?.matches?.(FILE) || el?.querySelector?.(FILE));
    let parts = [];
    let box = input.parentElement;
    if (box && box.querySelectorAll(FILE).length > 1) {
      for (let el = input.previousElementSibling; el && !hasFile(el); el = el.previousElementSibling) parts.push(el);
    } else {
      for (let up = box?.parentElement, level = 0; up && up !== document.body && level < 4; up = up.parentElement, level++) {
        if (up.querySelectorAll(FILE).length > 1) break;
        box = up;
      }
      parts = box ? [box] : [];
    }
    const attrs = (el) => ["placeholder", "title", "aria-label"].map((a) => el?.getAttribute?.(a) || "");
    const text = [input, ...parts].flatMap((el) => [
      el === input ? "" : el.textContent || "", ...attrs(el),
      ...Array.from(el?.querySelectorAll?.("[placeholder], [title], [aria-label]") || []).flatMap(attrs),
    ]);
    return foldChoiceText(text.filter(Boolean).join(" "));
  }

  function findBcaPhotoInput(name, match) {
    const key = String(name || "");
    const byName = key ? document.querySelector(`input[type="file"][name="${CSS.escape(key)}"]`) : null;
    if (byName) return byName;
    const suffix = key.replace(/^filename/i, "");
    const byId = suffix ? document.getElementById(`custom-file-input-${suffix}`) : null;
    if (byId) return byId;
    // Ô không biết trước name (đăng ký xe nhập khẩu 1.013066, ảnh 24/11: "Ảnh phương tiện (*)", "Ảnh chứng từ nguồn gốc
    // mặt trước / mặt sau (*)" + nút Tải ảnh): BE gửi `match` = cụm chữ đã bỏ dấu trên ô → input file có cụm đó trong chữ
    // của riêng ô. Không rơi xuống dò "chân dung" bên dưới để khỏi gắn nhầm ô.
    const want = foldChoiceText(match || "");
    if (want) {
      return Array.from(document.querySelectorAll('input[type="file"]'))
        .find((input) => bcaPhotoSlotText(input).includes(want)) || null;
    }
    // Trang biến thể đổi name: ô ảnh có chữ "chân dung" (ô trang hộ chiếu filenamehc của thẻ tạm trú 1.003460: "nhân
    // thân") quanh nó trong khối tải ảnh đầu trang.
    const inputs = Array.from(document.querySelectorAll('#A08-checkimg input[type="file"], input[type="file"][typeimg]'));
    return inputs.find((input) => {
      const box = input.closest(".form-group, .input-group, td, .row") || input.parentElement;
      return foldChoiceText(box?.textContent || "").includes(/hc$/i.test(key) ? "nhan than" : "chan dung");
    }) || null;
  }

  function bcaPhotoFile(payload) {
    const dataUrl = String(payload?.dataUrl || "");
    const comma = dataUrl.indexOf(",");
    if (comma < 0) return null;
    const binary = atob(dataUrl.slice(comma + 1));
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    return new File([bytes], String(payload?.name || "anh_chan_dung_4x6.jpg"), {
      type: payload?.type || "image/jpeg",
      lastModified: Date.now(),
    });
  }

  async function fillBcaPhotoField(f, result) {
    const input = findBcaPhotoInput(f.name, f.match) || await waitFor(() => findBcaPhotoInput(f.name, f.match), 2500, 100);
    const file = input ? bcaPhotoFile(f.value) : null;
    if (!input || !file) {
      result.notFound.push(f.name);
      console.warn(`[AutoFill-STD] Không thấy ô tải ảnh ${f.name}`);
      return false;
    }
    const dt = new DataTransfer();
    dt.items.add(file);
    const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "files");
    if (desc?.set) desc.set.call(input, dt.files);
    else input.files = dt.files;
    // Cổng có thể đọc xong rồi xoá input.files để chọn lại được cùng tệp → chốt kết quả gán TRƯỚC khi phát change.
    const ok = !!(input.files && input.files.length === 1);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    await sleep(600);
    // Cổng nhận ảnh thì ghi tên tệp vào ô ẩn hd_filename<typeimg> (id custom-file-hidden<typeimg>) hoặc dựng ảnh xem trước
    // trong #wrap-imagePreview<typeimg> (DOM 1.003460, 19/11). Không thấy dấu nào → chỉ ghi log để soát (thứ tự cổng làm
    // các bước này chưa chụp được, không coi là trượt).
    const suffix = input.getAttribute("typeimg") || String(f.name || "").replace(/^filename/i, "");
    const accepted = () => !!(document.getElementsByName(`hd_filename${suffix}`)[0]?.value
      || document.getElementById(`custom-file-hidden${suffix}`)?.value
      || document.getElementById(`wrap-imagePreview${suffix}`)?.querySelector?.("img[src]"));
    if (ok && !accepted() && !await waitFor(accepted, 4000, 150)) {
      console.warn(`[AutoFill-STD] ${f.name}: đã gắn ${file.name} nhưng chưa thấy cổng nhận (hd_filename${suffix} trống, `
        + "chưa có ảnh xem trước).");
    } else if (ok) {
      console.log(`[AutoFill-STD] ${f.name}: cổng đã nhận ảnh ${file.name}.`);
    }
    const box = input.closest(".input-group, .custom-file, .form-group, td") || input.parentElement || input;
    injectAutofillStyles();
    if (ok) markFilled(box);
    else markUnfilled(box);
    if (ok) result.filled++;
    else result.notFound.push(f.name);
    return ok;
  }

  // Cơ quan thực hiện (comp "bca-agency", value {province, ward}): chọn Tỉnh (accomStay_cboPROVINCE_ID) rồi CHỜ danh
  // sách Xã (accomStay_cboADDRESS_ID) nạp theo tỉnh mới chọn Xã — danh sách cũ còn nằm đó tới khi cổng nạp xong, khớp
  // sớm là chọn nhầm xã trùng tên của tỉnh cũ. Khớp trọn tên (bỏ dấu) → tên bỏ tiền tố nếu chỉ một dòng khớp.
  // onlyIfEmpty: Tỉnh và Xã đã chọn sẵn (handfree chọn hộ trên thẻ / cán bộ chọn tay) thì giữ nguyên.
  // ward rỗng = nộp tại cấp TỈNH (vd cấp đổi căn cước "Cấp Tỉnh"): chỉ chọn ô Tỉnh. Option dạng "Công an Tỉnh X" /
  // "Công an phường Y" (trang cấp đổi căn cước) khớp lỏng sau khi bỏ "Công an" + tiền tố đơn vị hành chính.
  async function fillBcaAgencyField(f, result) {
    // Mỗi trang đặt id riêng cho cặp Tỉnh → Xã (BE gửi kèm); thiếu thì là trang Thông báo lưu trú.
    const city = document.getElementById(f.value?.cityId || "accomStay_cboPROVINCE_ID");
    const ward = document.getElementById(f.value?.wardId || "accomStay_cboADDRESS_ID");
    const province = String(f.value?.province || "");
    const wardName = String(f.value?.ward || "");
    const provinceOnly = !wardName;
    const picked = (sel) => !!sel?.value && sel.value !== "-1";
    if (!city || (!ward && !provinceOnly)) {
      result.notFound.push("Cơ quan thực hiện");
      return;
    }
    if (f.onlyIfEmpty && picked(city) && (provinceOnly || picked(ward))) {
      await waitBcaAgencyReady(f);
      return;
    }
    const bare = (s) => bcaGuestFold(s).replace(/^cong an\s+/, "").replace(/^(tinh|thanh pho|phuong|xa|dac khu|thi tran)\s+/, "");
    const pick = (sel, name) => {
      const options = Array.from(sel.options || []).filter((o) => o.value && o.value !== "-1");
      const full = options.filter((o) => bcaGuestFold(o.text) === bcaGuestFold(name));
      if (full.length === 1) return full[0];
      const loose = options.filter((o) => bare(o.text) === bare(name));
      return loose.length === 1 ? loose[0] : null;
    };
    const cityOpt = pick(city, province);
    if (!cityOpt) {
      result.notFound.push(`Tỉnh/Thành phố cơ quan thực hiện (${province})`);
      return;
    }
    const signature = () => Array.from(ward?.options || []).map((o) => o.value).join("|");
    const before = signature();
    const changed = city.value !== cityOpt.value;
    fillStandardSelect(city, cityOpt.value);
    if (!provinceOnly) {
      const wardOpt = await waitFor(() => ((!changed || signature() !== before) ? pick(ward, wardName) : null), 8000, 250);
      if (!wardOpt) {
        result.notFound.push(`Xã/Phường/Đặc khu cơ quan thực hiện (${wardName})`);
        return;
      }
      fillStandardSelect(ward, wardOpt.value);
    }
    result.filled++;
    if (f.default) {
      for (const el of (provinceOnly ? [city] : [city, ward])) {
        const target = standardMarkTarget(el);
        target?.classList?.remove("autofill-filled");
        target?.classList?.add("autofill-default");
      }
    }
    // Cổng tự chọn ô "Cơ quan thực hiện" sau setTimeout 100ms và chép xã sang khối cơ sở lưu trú.
    await sleep(300);
    await waitBcaAgencyReady(f);
  }

  // readySelect: ô cổng nạp SAU khi chọn xong cơ quan (vd Trường hợp của trang thường trú) — chờ có option thật rồi
  // mới điền tiếp, kẻo ô kế tiếp chọn trên danh sách rỗng. readyPick: ô đó chỉ có MỘT lựa chọn thật và đang trống (vd
  // "Địa chỉ cơ quan Công an tiếp nhận" của trang cấp đổi căn cước) → chọn luôn; nhiều lựa chọn thì để cán bộ chọn.
  async function waitBcaAgencyReady(f) {
    const ready = f.value?.readySelect && document.getElementById(f.value.readySelect);
    if (!ready) return;
    const realOptions = () => Array.from(ready.options || []).filter((o) => o.value && !["0", "-1"].includes(o.value));
    await waitFor(() => realOptions().length > 0, 10000, 250);
    const options = realOptions();
    if (f.value?.readyPick && options.length === 1 && !options.includes(ready.selectedOptions?.[0])) {
      fillStandardSelect(ready, options[0].value);
    }
  }

  // "Đối tượng kê khai" (comp "bca-declarant", radio radIsNCC, trang cấp căn cước từ đủ 14 tuổi): người kê khai là TÀI
  // KHOẢN VNeID đang đăng nhập (Phần I, cổng đổ sẵn và khoá), không phải người ký trên giấy. value {selfId, otherId,
  // otherBlock, accountNameId, accountIdId, subject: {name, id}}: tài khoản trùng người cần cấp (cùng số định danh; một
  // bên thiếu số thì so họ tên) → radio selfId; khác người → radio otherId rồi chờ khối Phần II (otherBlock) hiện.
  // Trả "self" / "other" / null — ô khai bcaOtherOnly chỉ điền khi "other".
  // Bản copy ở tro-ly-nguoi-dan-extension/content/fill-core.js (fillBcaDeclarantField) — sửa một bên thì port bên kia.
  async function fillBcaDeclarantField(f, result) {
    const v = f.value || {};
    const label = "Đối tượng kê khai";
    const nameEl = document.getElementById(v.accountNameId || "txtFULLNAME_NDN");
    const idEl = document.getElementById(v.accountIdId || "txtIDENTIFY_NUMBER_NDN");
    if (!nameEl) {
      result.notFound.push(label);
      return null;
    }
    await waitFor(() => String(nameEl.value || "").trim() || String(idEl?.value || "").trim(), 6000, 200);
    const accountName = bcaGuestFold(nameEl.value);
    const accountId = String(idEl?.value || "").replace(/\D/g, "");
    const subjectName = bcaGuestFold(v.subject?.name);
    const subjectId = String(v.subject?.id || "").replace(/\D/g, "");
    let decision = null;
    if (accountId && subjectId) decision = accountId === subjectId ? "self" : "other";
    else if (accountName && subjectName) decision = accountName === subjectName ? "self" : "other";
    console.log(`[AutoFill-STD] BCA đối tượng kê khai: tài khoản "${nameEl.value}" → ${decision || "(không chọn)"}`);
    // Trang khác cùng cổng (cấp đổi / cấp lại căn cước, 19/11) có thể đặt id radio khác → dò trong nhóm radio cùng name
    // theo nhãn selfLabel / otherLabel. Hai nhãn chung đuôi "…người cần cấp đổi căn cước": nhãn trùng trọn trước, rồi
    // nhãn chứa nhãn muốn chọn mà KHÔNG chứa nhãn còn lại (thẻ cha bọc cả hai radio thì không nhận).
    const byLabel = (want, avoid) => {
      const w = bcaGuestFold(want);
      if (!w) return null;
      const a = bcaGuestFold(avoid);
      const group = Array.from(document.querySelectorAll('input[type="radio"]'))
        .filter((r) => r.getAttribute("name") === f.name);
      const text = (r) => bcaGuestFold(radioLabelText(r));
      return group.find((r) => text(r) === w)
        || group.find((r) => text(r).includes(w) && !(a && text(r).includes(a))) || null;
    };
    const radio = !decision ? null : document.getElementById(decision === "self" ? v.selfId : v.otherId)
      || (decision === "self" ? byLabel(v.selfLabel, v.otherLabel) : byLabel(v.otherLabel, v.selfLabel));
    if (radio && !radio.checked && !radio.disabled) radio.click();
    if (!radio?.checked) {
      result.notFound.push(decision ? label : `${label} (chưa đọc được tài khoản đăng nhập ở Phần I)`);
      return null;
    }
    if (decision === "other" && v.otherBlock) {
      await waitFor(() => bcaVisible(document.getElementById(v.otherBlock)), 3000, 100);
    }
    result.filled++;
    return decision;
  }

  // Ô Phần I của CHỦ TÀI KHOẢN (SĐT, email người kê khai trang căn cước) BE gắn bcaAccountIs {name, id} = người có giá trị
  // đó trên giấy: chỉ ghi khi Phần I (txtFULLNAME_NDN / txtIDENTIFY_NUMBER_NDN, cổng khoá theo tài khoản) đúng là người
  // đó — so số định danh, một bên thiếu số thì so họ tên; Phần I chưa đổ thì không ghi (user 20/11/2026: tài khoản khác
  // người trên giấy vẫn bị ghi SĐT / email người trên giấy vào Phần I).
  // Bản copy ở tro-ly-nguoi-dan-extension-main/content/fill-core.js (bcaAccountIs) — sửa một bên thì port bên kia.
  async function bcaAccountIs(match) {
    const shown = (id) => String(document.getElementById(id)?.value || "").trim();
    await waitFor(() => shown("txtFULLNAME_NDN") || shown("txtIDENTIFY_NUMBER_NDN"), 3000, 200);
    const accountName = bcaGuestFold(shown("txtFULLNAME_NDN"));
    const accountId = shown("txtIDENTIFY_NUMBER_NDN").replace(/\D/g, "");
    const wantName = bcaGuestFold(match?.name);
    const wantId = String(match?.id || "").replace(/\D/g, "");
    if (accountId && wantId) return accountId === wantId;
    return !!accountName && !!wantName && accountName === wantName;
  }

  // "Mối quan hệ của người kê khai với người cần cấp căn cước" (comp "bca-relation", trang cấp căn cước dưới 14 tuổi):
  // người kê khai là TÀI KHOẢN VNeID đang đăng nhập (Phần I, cổng đổ sẵn và khoá), giấy tờ chỉ cho biết ai là cha, mẹ.
  // value {target, people: [{relation, name, id}], fallback}: so số định danh rồi họ tên Phần I với từng người trên giấy
  // (hai bên cùng có số mà khác số = người trùng tên, không tính) → trùng thì chọn relation; không trùng ai → fallback
  // ("Người đại diện hợp pháp"), chọn như ô thường (user 16/11: không tô vàng). Phần I chưa đổ tên/số → không chọn.
  // Bản copy ở tro-ly-nguoi-dan-extension/content/fill-core.js (fillBcaRelationField) — sửa một bên thì port bên kia.
  async function fillBcaRelationField(f, result) {
    const v = f.value || {};
    const label = "Mối quan hệ của người kê khai với người cần cấp căn cước";
    const select = document.getElementById(v.target || f.name);
    const nameEl = document.getElementById(v.accountNameId || "txtFULLNAME_NDN");
    const idEl = document.getElementById(v.accountIdId || "txtIDENTIFY_NUMBER_NDN");
    if (!select || !nameEl) {
      result.notFound.push(label);
      return;
    }
    await waitFor(() => String(nameEl.value || "").trim() || String(idEl?.value || "").trim(), 6000, 200);
    const accountName = bcaGuestFold(nameEl.value);
    const accountId = String(idEl?.value || "").replace(/\D/g, "");
    if (!accountName && !accountId) {
      result.notFound.push(`${label} (chưa đọc được tài khoản đăng nhập ở Phần I)`);
      return;
    }
    const people = (Array.isArray(v.people) ? v.people : []).filter((p) => p && p.relation);
    const sameId = (p) => !!accountId && !!p.id && String(p.id) === accountId;
    const otherId = (p) => !!accountId && !!p.id && String(p.id) !== accountId;
    const match = people.find(sameId)
      || people.find((p) => !!accountName && !!p.name && bcaGuestFold(p.name) === accountName && !otherId(p));
    const relation = match ? match.relation : v.fallback;
    console.log(`[AutoFill-STD] BCA quan hệ người kê khai: tài khoản "${nameEl.value}" → ${relation || "(không chọn)"}`
      + (match ? "" : " (không trùng cha/mẹ trên giấy)"));
    if (!relation || !fillStandardSelect(select, relation)) {
      result.notFound.push(label);
      return;
    }
    result.filled++;
  }

  // Bảng dòng lặp của cổng Bộ Công an (comp "bca-rows", value {addSelector, rows: [[{id, comp, value}]]}): ô dòng n có
  // id <tiền tố><n>; dòng chưa có thì bấm nút "thêm" ở dòng cuối (addSelector) rồi chờ ô của dòng đó hiện.
  async function fillBcaRows(f, result) {
    const rows = Array.isArray(f.value?.rows) ? f.value.rows : [];
    for (let i = 0; i < rows.length; i++) {
      const cells = Array.isArray(rows[i]) ? rows[i] : [];
      if (!cells.length) continue;
      const firstId = cells[0].id;
      if (!document.getElementById(firstId)) {
        const buttons = Array.from(document.querySelectorAll(f.value.addSelector || "")).filter(bcaVisible);
        buttons[buttons.length - 1]?.click();
        if (!await waitFor(() => document.getElementById(firstId), 3000, 100)) {
          result.notFound.push(`Dòng ${i + 1} bảng ${f.name}`);
          return;
        }
        await sleep(200);
      }
      for (const sub of cells) {
        try {
          if (await bcaFillGuestField(sub)) result.filled++;
          else result.notFound.push(sub.id);
        } catch (e) {
          console.warn(`[AutoFill-STD] BCA bảng: lỗi ô ${sub.id}:`, e);
          result.notFound.push(sub.id);
        }
        await sleep(60);
      }
    }
  }

  async function fillBcaGuestList(field, result) {
    const guests = Array.isArray(field.value) ? field.value : [];
    for (let i = 0; i < guests.length; i++) {
      const guest = guests[i] || {};
      const label = `Người lưu trú ${guest.hoTen || i + 1}`;
      if (bcaGuestListed(guest)) {
        result.filled++;
        continue;
      }
      const res = await fillBcaGuest(guest);
      console.log(`[AutoFill-STD] BCA ${label}:`, res);
      if (res.ok) {
        result.filled++;
        await sleep(400);
        continue;
      }
      result.notFound.push(`${label} (${res.reason})`);
      // Hộp còn mở với lỗi của người này: dừng, những người sau cán bộ tự thêm.
      for (const rest of guests.slice(i + 1)) result.notFound.push(`Người lưu trú ${rest?.hoTen || ""}`.trim());
      return;
    }
  }

  // keepMarks: điền đợt 2 ghi thêm vài ô lên form lượt đầu đã tô màu — giữ màu các ô lượt đầu.
  async function fillFormStandard(fields, { keepMarks = false } = {}) {
    injectAutofillStyles();
    if (!keepMarks) clearAutofillMarks();
    await expandCollapsedFormioPanels();
    await ensureStandardDatagridRows(fields);
    // Chụp khối nhân thân cấm ghi TRƯỚC khi điền ô nào (xem standardForbiddenRoots).
    const forbiddenRoots = standardForbiddenRoots(fields);
    const forbiddenSnapshot = snapshotStandardControls(forbiddenRoots);
    const result = { filled: 0, notFound: [], errors: [] };
    const areaDeadlines = new Map();
    const failedFieldKeys = new Set();
    const scopeLog = [];
    const orderedFields = orderStandardFields(fields);
    // Panel có bản ghi đã nằm trong danh sách (xem standardListHasText) → bỏ nút mở/thêm và các ô của panel.
    const listedPanels = new Set(fields
      .filter((f) => f.comp === "dom-click" && f.skipIfListed && standardListHasText(f.skipIfListed))
      .map(standardClickPanelPrefix)
      .filter((prefix) => prefix.includes("[")));
    if (listedPanels.size) {
      console.log(`[AutoFill-STD] Bản ghi đã có trong danh sách → không thêm lại: ${Array.from(listedPanels).join(", ")}`);
    }
    const inListedPanel = (f) => (f.comp === "dom-click" && listedPanels.has(standardClickPanelPrefix(f))) ||
      Array.from(listedPanels).some((prefix) => String(f.name || "").startsWith(`${prefix}[`));

    let bcaDeclarant = null;
    // Ô vòng này cố ý KHÔNG ghi theo tài khoản đăng nhập (bcaOtherOnly / bcaSelfOnly / bcaAccountIs): các vòng sau
    // (điền lại ô trống, gán ngày datepicker…) cũng phải bỏ, không thì ô trống bị ghi lại (20/11: SĐT / email người
    // trên giấy vẫn vào Phần I của tài khoản khác qua reapplyEmptyStandardTextFields).
    const heldBack = new Set();
    for (const f of orderedFields) {
      if (inListedPanel(f)) {
        result.filled++;
        continue;
      }
      if (f.comp === "bca-declarant") {
        bcaDeclarant = await fillBcaDeclarantField(f, result);
        continue;
      }
      // Khối người cần cấp chỉ mở khi tài khoản là cha/mẹ/người đại diện (xem fillBcaDeclarantField).
      // SĐT / email Phần I lấy của người cần cấp trên giấy: tài khoản là người khác (cha/mẹ/người đại diện) thì
      // không ghi số / email người khác vào ô của chủ tài khoản (19/11).
      if ((f.bcaOtherOnly && bcaDeclarant !== "other") || (f.bcaSelfOnly && bcaDeclarant !== "self")) {
        heldBack.add(f);
        continue;
      }
      if (f.bcaAccountIs && !await bcaAccountIs(f.bcaAccountIs)) {
        console.log(`[AutoFill-STD] ${f.name}: tài khoản đăng nhập không phải người có giá trị này trên giấy → không ghi.`);
        heldBack.add(f);
        continue;
      }
      if (f.comp === "bca-guest-list") {
        await fillBcaGuestList(f, result);
        continue;
      }
      if (f.comp === "bca-photo") {
        await fillBcaPhotoField(f, result);
        continue;
      }
      if (f.comp === "bca-agency") {
        await fillBcaAgencyField(f, result);
        continue;
      }
      if (f.comp === "bca-rows") {
        await fillBcaRows(f, result);
        continue;
      }
      if (f.comp === "bca-relation") {
        await fillBcaRelationField(f, result);
        continue;
      }
      // Ô khai scope mà trang không có khối đó → bỏ qua, không tính notFound (xem standardScopeRoot).
      //
      // ⚠ Khối khai trong scope render TRỄ: Form.io dựng panel tờ đơn SAU khi khối Angular ở đầu trang
      // đã hiện. Trước đây vùng dò không thấy khối là bỏ ô NGAY, trong khi ô không khai scope lại có
      // vòng chờ riêng (waitFor 1s) nên vẫn điền được — kết quả: giữa cùng một panel, ô "Bằng cấp
      // chuyên môn" và "Kính gửi" có chữ còn Họ tên/Ngày sinh/Nơi cư trú của tờ đơn bị bỏ trắng. Phải
      // chờ khối xuất hiện rồi mới quyết định bỏ ô.
      let root = await standardScopeRootWaiting(f);
      // Chốt chặn cuối, không phụ thuộc vì sao vùng dò trượt: ô khai scope mà vùng dò lại nằm trong
      // khối cấm ghi (vd "Thông tin người nộp hồ sơ") thì BỎ ô. Thà để trống cho cán bộ gõ tay còn hơn
      // ghép nhân thân người trong hồ sơ vào giấy tờ tùy thân của tài khoản đang đăng nhập.
      const hitForbidden = !!(f.scope && standardInsideForbidden(forbiddenRoots, root));
      if (hitForbidden) {
        console.warn(`[AutoFill-STD] ${f.name}: vùng dò rơi vào khối cấm ghi → bỏ ô.`);
        root = null;
      }
      scopeLog.push({
        name: f.name,
        scope: f.scope || "",
        root: hitForbidden ? "khoi-cam" : root === document ? "ca-trang" : root ? "dung-khoi" : "bo-o",
      });
      if (f.scope || f.scopeAway) {
        console.log(
          `[AutoFill-STD] scope ${f.name} → "${f.scope || "(theo ô neo)"}": ${root === document ? "dò cả trang" : root ? "thấy khối" : "KHÔNG tách được khối, bỏ qua ô"}`,
        );
      }
      if (!root) continue;
      const candidates = fieldCandidates(f);
      const occurrence = standardOccurrence(f.occurrence);
      if (f.enableInput) enableStandardFieldInputs(f, candidates, occurrence, root);
      // comp "dom-expect": ô extension CHỊU TRÁCH NHIỆM điền nhưng BE không có dữ liệu → KHÔNG điền, chỉ
      // TÔ ĐỎ nếu ô đang trống (để user biết cần điền tay), kể cả khi form không đánh dấu ô đó bắt buộc.
      // Không tính vào filled/notFound.
      if (f.comp === "dom-expect") {
        const el = findStandardInputForField(f, candidates, occurrence, root) || findStandardSelect(candidates, occurrence, root);
        if (el && isStandardEmptyControl(el)) markUnfilled(standardMarkTarget(el));
        continue;
      }
      // comp "dom-owner-copy": nút copy Phần I → Phần III (vd đính chính Lâm Đồng data[BUTTON3]). Bấm ở
      // hook post-fill reapplyOwnerDossierCopy (SAU khi Phần I + cascade ổn định), bỏ qua ở vòng chính
      // để không bị tính notFound.
      if (f.comp === "dom-owner-copy") continue;
      try {
        let ok = false;
        if (f.comp === "dom-vehicle-add") {
          ok = await fillVehicleAddRows(f, candidates);
        } else if (f.comp === "dom-click") {
          ok = await clickStandardButton(f, candidates, root);
        } else if (f.comp === "dom-editgrid") {
          ok = await fillStandardEditGrid(f, root);
        } else if (f.comp === "dom-checkbox") {
          const el = findStandardCheckbox(candidates, f.optionValue, f.optionLabel, root);
          ok = await fillStandardCheckbox(el, f.value);
        } else if (f.comp === "dom-radio") {
          // Radio có thể render ĐỘNG sau khi chọn radio cha (vd bảng dạng khuyết tật: chọn nhóm "Có" thì
          // Angular mới bật các radio con) → chờ như dom-input/date, tránh bỏ sót mục con render trễ.
          const el = findStandardRadio(candidates, root) || await waitFor(() => findStandardRadio(candidates, root), 1500, 80);
          ok = await fillStandardRadio(el, f.value);
        } else if (f.comp === "dom-select" && f.clear) {
          ok = await clearStandardSelect(findStandardSelect(candidates, occurrence, root));
        } else if (f.comp === "dom-select") {
          // Ô Tỉnh/Xã giữ luồng cascade + ngân sách riêng. Select nhiều cũng hỏi cầu nối (danh sách nạp sẵn);
          // cầu nối bỏ qua thì về fillStandardMultiSelect như cũ.
          const trySelect = async (attempt) => {
            let ok = false;
            if (f.firstOption) {
              // Chọn mục thật đầu tiên của danh sách (xem pickFirstSelectOption), không khớp theo chữ.
              const el = findStandardSelect(candidates, occurrence, root)
                || (f.firstOptionLabel ? findSelectByLabel(f.firstOptionLabel, root) : null);
              return pickFirstSelectOption(el, attempt ? 1200 : 2500);
            }
            // Cổng DVC Bộ Công an: ô bootstrap-select chọn như người dùng trước (pickBootstrapSelectItem). Danh sách Phường/Xã
            // còn của tỉnh cũ (có mục thật) thì chờ lượt sau; danh sách trống vẫn mở menu (cổng có thể nạp khi mở).
            if (location.hostname === "dichvucong.bocongan.gov.vn") {
              const el = findStandardSelect(candidates, occurrence, root);
              const stale = el && standardSelectAwaitingCascade(el)
                && Array.from(el.options || []).some((o) => o.value && o.value !== "-1");
              if (el && !stale && bootstrapSelectWrapper(el)) {
                const cascade = isAreaSelectField(f) ? snapshotStandardAreaCascade(candidates, occurrence, root) : null;
                if (await pickBootstrapSelectItem(el, f.value, attempt ? 1200 : 2500)) {
                  if (cascade) commitStandardAreaCascade(cascade);
                  return true;
                }
              }
            }
            let viaMain = null;
            if (!isAreaSelectField(f)) {
              const el = findStandardSelect(candidates, occurrence, root)
                || (f.searchOnce ? await waitFor(() => findStandardSelect(candidates, occurrence, root), 2500, 100) : null);
              if (el) viaMain = await fillFormioRemoteSelectViaMain(el, f.value);
            }
            if (viaMain?.handled) {
              ok = !!viaMain.ok;
            } else if (isAreaSelectField(f)) {
              // Lượt thử lại (waitMs) cần ngân sách MỚI: ngân sách lượt đầu đã tiêu hết lúc chờ danh sách.
              const deadline = attempt ? Date.now() + STANDARD_AREA_FIELD_BUDGET_MS : standardFieldDeadline(areaDeadlines, f);
              const cascade = snapshotStandardAreaCascade(candidates, occurrence, root);
              ok = await fillStandardSelectAll(candidates, f.value, occurrence, deadline, root);
              if (ok) commitStandardAreaCascade(cascade);
            } else if (f.searchOnce) {
              const el = findStandardSelect(candidates, occurrence, root)
                || await waitFor(() => findStandardSelect(candidates, occurrence, root), 2500, 100);
              ok = !!el && await fillChoicesSearchOnce(el, f.value);
            } else {
              const el = findStandardSelect(candidates, occurrence, root);
              ok = isStandardMultiSelect(el)
                ? await fillStandardMultiSelect(el, f.value)
                : await fillStandardSelectAny(el, f.value, candidates, occurrence, 0, root);
            }
            return ok;
          };
          ok = await trySelect(0);
          // waitMs (BE gửi theo ô, trần 10 s): danh sách nạp chậm qua API (eForm cổng DVC Bộ Công an: Phường/xã nạp theo
          // Tỉnh, Loại hình cơ quan nạp lại sau Nơi tiếp nhận) → chưa khớp thì thử lại tới hết waitMs thay vì bỏ ngay.
          const waitMs = Math.min(Math.max(Number(f.waitMs) || 0, 0), 10000);
          const waitUntil = Date.now() + waitMs;
          for (let attempt = 1; !ok && Date.now() < waitUntil; attempt++) {
            await sleep(400);
            ok = await trySelect(attempt);
          }
        } else if (f.comp === "dom-date" || f.comp === "dom-datetime") {
          const el = findStandardInputForField(f, candidates, occurrence, root) || await waitFor(() => findStandardInputForField(f, candidates, occurrence, root), 1000, 80);
          // Ô flatpickr trong panel render ĐỘNG: lịch (.flatpickr-calendar) dựng TRỄ sau input → chờ lịch có
          // trong DOM rồi mới chọn ngày trên lịch (xem pickFlatpickrCalendarDate).
          if (el && el.classList?.contains("flatpickr-input")) {
            const hasCalendar = () => !!document.querySelector(".flatpickr-calendar");
            if (!hasCalendar()) await waitFor(hasCalendar, 1500, 80);
          }
          // dom-datetime: ô lưu ISO có giờ (vd tuNgay/denNgay) → fallback set ISO 00:00:00; dom-date: ô
          // dd/MM/yyyy (vd birthday) → fallback gõ dd/mm/yyyy. Chọn trên lịch đúng cho cả hai.
          ok = f.clear ? clearStandardDate(el) : fillStandardDate(el, f.value, { iso: f.comp === "dom-datetime" });
        } else if (f.comp === "dom-input" || f.comp === "raw") {
          const el = findStandardInputForField(f, candidates, occurrence, root) || await waitFor(() => findStandardInputForField(f, candidates, occurrence, root), 1000, 80);
          const postbackAddressInput = isPostbackAddressField(f);
          if (!f.clear && f.dateFormat) await pickStandardDateFormat(el, f.dateFormat);
          if (f.clear) ok = clearStandardInput(el);
          else if (standardKeepsPortalValue(f, el)) {
            console.log(`[AutoFill-STD] ${f.name}: cổng đã có sẵn "${el.value}" (tài khoản VNeID) → giữ nguyên.`);
            ok = true;
          } else {
            ok = fillStandardInput(el, f.value, postbackAddressInput ? { change: false, commit: false } : {});
            if (ok && f.keepPortalValue && el?.dataset) el.dataset.autofillValue = String(el.value ?? "");
          }
        } else {
          const input = findStandardInputForField(f, candidates, occurrence, root);
          if (input) ok = fillStandardInput(input, f.value);
          else ok = await fillStandardSelectAny(findStandardSelect(candidates, occurrence, root), f.value, candidates, occurrence, 0, root);
        }

        if (ok && f.clear) markStandardCleared(f, candidates, occurrence, root);
        if (ok) result.filled++;
        else {
          failedFieldKeys.add(standardFieldIdentity(f));
          result.notFound.push(f.name);
          console.warn(`[AutoFill-STD] Không điền được ${f.name}`);
        }
      } catch (e) {
        result.errors.push(f.name);
        console.warn(`[AutoFill-STD] Lỗi điền ${f.name}:`, e);
      }
      await sleep(50);
    }

    const writable = fields.filter((f) => !heldBack.has(f));
    await retryStandardAreaSelects(writable, result, areaDeadlines, failedFieldKeys);
    await stabilizeStandardAreaSelects(writable, result, failedFieldKeys);
    // Cổng DVC Bộ Công an: ô ngày là bootstrap-datepicker — gõ chữ thì lịch treo, giá trị không vào model của picker.
    if (location.hostname === "dichvucong.dancuquocgia.gov.vn") {
      await bcaSetPickerDates(writable.filter((f) => f.comp === "dom-date" && f.value && !f.clear)
        .map((f) => ({ id: f.name, value: String(f.value) })));
    }
    await reapplyEmptyStandardTextFields(writable);
    await reapplyOwnerDossierCopy(writable);
    await reselectOwnerSelectsAfterCopy(writable);
    // Trả lại khối cấm ghi trước khi tô đỏ, để ô vừa hoàn nguyên được đánh dấu đúng là đang trống.
    const reverted = restoreStandardForbidden(forbiddenSnapshot, standardWrittenValueKeys(fields));
    if (reverted.length) {
      console.warn(`[AutoFill-STD] Hoàn nguyên khối không được ghi đè: ${reverted.join(", ")}`);
    }
    markAllStandardEmptyFieldsRed();
    scheduleBusinessLineCodeSubmit(fields, result);
    publishStandardFillReport(result, scopeLog);
    console.log("[AutoFill-STD] Kết quả:", result);
    return result;
  }

  // Điền đợt 2 trên form Form.io (data[...]): chỉ ghi ô còn đúng như lượt đầu đã điền (hoặc đang trống). Ô cán bộ đã sửa
  // tay (khác giá trị lượt đầu, khoá "from" của bản vá) thì bỏ qua. Đọc giá trị đang hiện bằng chính bộ đọc ảnh chụp form.
  function standardPatchSame(shown, first) {
    const clean = (v) => foldChoiceText(stripAdminPrefix(String(v ?? "")));
    const a = clean(shown);
    const b = clean(first);
    return !!a && !!b && (a === b || a.includes(b) || b.includes(a));
  }

  function standardPatchUntouched(f) {
    const read = H.formSnapshot?.readFields?.([f], "standard")?.[0];
    const shown = read ? read.value : null;
    if (shown == null) return null;
    if (shown === "" || shown === false || (Array.isArray(shown) && !shown.length)) return true;
    const hasFirst = f.from != null && f.from !== "";
    return hasFirst && standardPatchSame(Array.isArray(shown) ? shown.join(" ") : shown, f.from);
  }

  async function patchFormStandard(fields) {
    const result = { filled: 0, skipped: [] };
    const todo = [];
    for (const f of (fields || []).filter((x) => x && x.value != null && x.value !== "")) {
      const untouched = standardPatchUntouched(f);
      const isNew = f.from == null || f.from === "";
      if (untouched === false || (untouched === null && !isNew)) {
        result.skipped.push({ name: f.name, reason: untouched === false ? "changed" : "not-found" });
      } else {
        todo.push(f);
      }
    }
    if (!todo.length) return result;
    const res = await fillFormStandard(todo, { keepMarks: true });
    result.filled = res.filled || 0;
    for (const name of [...(res.notFound || []), ...(res.errors || [])]) result.skipped.push({ name, reason: "not-filled" });
    return result;
  }

  // Trạng thái option của 1 field địa bàn theo đúng occurrence; chỉ "settled" khi từng select cụ thể
  // đã có nguồn option quyết định. Field thất bại vẫn giữ notFound nhưng không ảnh hưởng deadline field khác.
  function areaSelectOptionState(f, root = document) {
    const candidates = fieldCandidates(f);
    const selects = findStandardSelects(candidates, standardOccurrence(f.occurrence), root);
    if (!selects.length || String(f.value ?? "") === "") return { loaded: false, settled: false, hasValue: false };
    const states = selects.map((select) => standardSelectOptionState(select, f.value, candidates));
    const settled = states.every((state) => state.settled);
    return { loaded: settled, settled, hasValue: states.some((state) => state.hasValue) };
  }

  function clearStandardFieldNotFound(result, failedFieldKeys, field) {
    failedFieldKeys.delete(standardFieldIdentity(field));
    const index = result.notFound.indexOf(field.name);
    if (index >= 0) result.notFound.splice(index, 1);
  }

  async function retryStandardAreaSelects(fields, result, deadlines, failedFieldKeys) {
    const pending = fields.filter((f) => isAreaSelectField(f) && !f.clear && failedFieldKeys.has(standardFieldIdentity(f)));
    if (!pending.length) return;

    for (const f of pending) {
      // Vòng retry cũng phải tôn trọng scope: không thì select Tỉnh/Phường của tờ đơn sẽ rơi vào ô
      // Tỉnh/Phường ĐẦU TIÊN trên trang, tức khối người nộp hồ sơ (nhân thân tài khoản VNeID).
      const root = standardScopeRoot(f);
      if (!root) continue;
      const deadline = standardFieldDeadline(deadlines, f);
      if (standardSelectBudgetLeft(deadline) <= 0) continue;
      const state = areaSelectOptionState(f, root);
      if (state.settled && !state.hasValue) continue;
      try {
        const ok = await fillStandardSelectAll(
          fieldCandidates(f),
          f.value,
          standardOccurrence(f.occurrence),
          deadline,
          root
        );
        if (ok) {
          result.filled++;
          clearStandardFieldNotFound(result, failedFieldKeys, f);
          console.log(`[AutoFill-STD] Retry OK ${f.name} occurrence=${standardOccurrence(f.occurrence)}`);
        }
      } catch (e) {
        console.warn(`[AutoFill-STD] Retry lỗi ${f.name}:`, e);
      }
    }
  }

  // Cổng ASP.NET (dkkd.gov.vn: hộ kinh doanh, đăng ký doanh nghiệp qua mạng) để select địa bàn ở
  // AutoPostBack: mỗi lần đổi Tỉnh/Phường-Xã là một AJAX partial postback dựng LẠI node select và
  // xoá các ô đã điền bằng script. NGAY sau khi ta chọn, ô vẫn đang đúng giá trị nhưng postback
  // CHƯA về — kết luận "đã ổn định" ở khoảnh khắc đó là lượt sau bấm Lưu giữa lúc postback đang
  // chạy, cổng dựng lại khối và hồ sơ đi với Phường/Xã rỗng (đúng lỗi "điền nhanh nên hụt xã").
  // Form Form.io (moha/moet/Lai Châu) không có __VIEWSTATE và không postback → giữ nguyên đường
  // thoát nhanh như cũ, không ngủ thêm giây nào.
  function isAspNetPostbackForm() {
    return !!document.querySelector('input[name="__VIEWSTATE"], #__VIEWSTATE');
  }

  function standardAreaFingerprint(fields) {
    return fields.map((f) => {
      const root = standardScopeRoot(f);
      if (!root) return "-";
      return findStandardSelects(fieldCandidates(f), standardOccurrence(f.occurrence), root)
        .map((sel) => `${sel.options?.length || 0}/${sel.value || ""}`)
        .join("|");
    }).join(";");
  }

  // Chờ khối địa bàn đứng yên: danh sách option + giá trị không đổi qua hai nhịp liền, VÀ không
  // thoát trước STANDARD_AREA_POSTBACK_MIN_MS. Chờ tối thiểu là bắt buộc: lúc postback đang bay
  // thì DOM chưa đổi gì cả, "đứng yên" ở nhịp đầu không phân biệt được với "đã xong".
  const STANDARD_AREA_POSTBACK_MIN_MS = 1500;
  const STANDARD_AREA_POSTBACK_MAX_MS = 6000;

  async function waitStandardAreaQuiet(fields) {
    const minUntil = Date.now() + STANDARD_AREA_POSTBACK_MIN_MS;
    const maxUntil = Date.now() + STANDARD_AREA_POSTBACK_MAX_MS;
    let last = standardAreaFingerprint(fields);
    while (Date.now() < maxUntil) {
      await sleep(250);
      const now = standardAreaFingerprint(fields);
      const quiet = now === last;
      last = now;
      if (quiet && Date.now() >= minUntil) return true;
    }
    return false;
  }

  async function stabilizeStandardAreaSelects(fields, result, failedFieldKeys) {
    const targets = fields.filter((f) =>
      isAreaSelectField(f) && !f.clear && !failedFieldKeys.has(standardFieldIdentity(f))
    );
    if (!targets.length) return;
    const deadlines = new Map();

    const isStable = (f) => {
      const root = standardScopeRoot(f);
      if (!root) return true; // Ô bị scope loại khỏi trang này → không có gì để ổn định.
      const selects = findStandardSelects(fieldCandidates(f), standardOccurrence(f.occurrence), root);
      return selects.length && selects.every((sel) => currentStandardSelectMatches(sel, f.value));
    };

    // Cổng ASP.NET: chờ postback cuối cùng của cascade về TRƯỚC khi kết luận gì (xem
    // waitStandardAreaQuiet) — không thì vòng dưới thấy ô còn đúng giá trị ta vừa set và thoát
    // ngay, trong khi postback đang bay và sẽ xoá mất Phường/Xã.
    if (isAspNetPostbackForm()) await waitStandardAreaQuiet(targets);

    for (const delay of [800, 1600]) {
      // Kiểm TRƯỚC: nếu mọi ô địa chỉ đã đúng thì thoát ngay, không ngủ (form moha không postback
      // xoá field nên vòng ổn định là thừa). Chỉ ngủ+sửa khi còn ô lệch (form postback HkdOnline).
      if (targets.every(isStable)) return;
      await sleep(delay);
      for (const f of targets) {
        const root = standardScopeRoot(f);
        if (!root) continue;
        const candidates = fieldCandidates(f);
        const occurrence = standardOccurrence(f.occurrence);
        const selects = findStandardSelects(candidates, occurrence, root);
        const matches = selects.length && selects.every((sel) => currentStandardSelectMatches(sel, f.value));
        if (matches) continue;
        try {
          const deadline = standardFieldDeadline(deadlines, f, STANDARD_AREA_STABILIZE_BUDGET_MS);
          await fillStandardSelectAll(candidates, f.value, occurrence, deadline, root);
        } catch (e) {
          console.warn(`[AutoFill-STD] Stabilize lỗi ${f.name}:`, e);
        }
        await sleep(120);
      }
    }
  }

  // Postback của select địa chỉ (Tỉnh/Phường) render lại form từ ViewState → xoá các ô text đã
  // điền bằng JS (Họ tên, Ngày sinh, Số định danh, Số nhà...). Sau khi cascade địa chỉ ổn định,
  // điền lại các ô text/date đang trống; lặp vài lần phòng postback muộn xoá tiếp.
  async function reapplyEmptyStandardTextFields(fields) {
    const SIMPLE = new Set(["dom-input", "dom-date", "dom-datetime", "raw"]);
    // Field `clear` CỐ Ý để trống — điền lại chuỗi rỗng chỉ làm markFilled tô xanh đè lên màu đỏ.
    // Nút dom-click KHÔNG có waitName (vd "Thêm" của panel phương tiện) đã chốt panel vào danh sách → form xoá
    // trắng các ô panel; điền lại là đổ nhân bản xe vừa thêm vào panel. Bỏ các ô cùng khối cha với nút đó.
    const committed = fields
      .filter((f) => f.comp === "dom-click" && !f.waitName)
      .map(standardClickPanelPrefix)
      .filter((prefix) => prefix.includes("["));
    const targets = fields.filter((f) => SIMPLE.has(f.comp) && !isAreaSelectField(f) && !f.clear)
      .filter((f) => !committed.some((prefix) => String(f.name || "").startsWith(`${prefix}[`)));
    if (!targets.length) return;

    for (const delay of [250, 600, 1000]) {
      await sleep(delay);
      let refilled = 0;
      for (const f of targets) {
        const root = standardScopeRoot(f);
        if (!root) continue;
        const candidates = fieldCandidates(f);
        const el = findStandardInputForField(f, candidates, standardOccurrence(f.occurrence), root);
        if (!el || el.disabled) continue;
        if (String(el.value || "").trim()) continue; // còn giá trị → bỏ qua
        // Ô "Số nhà" nằm trong khối địa chỉ: điền không commit để khỏi kích hoạt postback mới.
        const opts = isPostbackAddressField(f) ? { change: false, commit: false } : {};
        if (f.comp === "dom-date" || f.comp === "dom-datetime") fillStandardDate(el, f.value, { iso: f.comp === "dom-datetime" });
        else fillStandardInput(el, f.value, opts);
        refilled++;
      }
      if (!refilled) return; // không còn ô nào trống → xong
    }
  }

  // Cổng iGate (Quảng Trị…): tích "Chủ hồ sơ cũng là người nộp hồ sơ" (tích SAU CÙNG, xem orderStandardFields, rồi
  // reapplyOwnerDossierCopy bắn change lần nữa) làm cổng chép Phần I sang khối chủ hồ sơ, Giới tính chép thành MÃ "2" mà ô
  // data[ownerGender] không có option mang mã đó → ô hiện "2" thay cho "Nữ" (02/12/2026, 1.012818 Quảng Trị). Sau lượt chép,
  // chọn lại các ô select data[owner…] đang hiện khác giá trị BE gửi; ô đã khớp thì để nguyên.
  async function reselectOwnerSelectsAfterCopy(fields) {
    if (!fields.some((f) => isOwnerDossierCheckboxField(f) && standardCheckboxWantsTrue(f))) return;
    const targets = fields.filter((f) => f.comp === "dom-select" && !f.clear && !f.firstOption &&
      String(f.value ?? "").trim() && fieldCandidates(f).some((name) => /^data\[owner/i.test(name)));
    if (!targets.length) return;
    await sleep(300);
    for (const f of targets) {
      const root = standardScopeRoot(f);
      if (!root) continue;
      const candidates = fieldCandidates(f);
      const occurrence = standardOccurrence(f.occurrence);
      const el = findStandardSelect(candidates, occurrence, root);
      if (!el || el.disabled || currentStandardSelectMatches(el, f.value)) continue;
      console.log(`[AutoFill-STD] ${f.name}: cổng chép người nộp sang chủ hồ sơ làm ô hiện sai → chọn lại "${f.value}".`);
      try {
        const viaMain = await fillFormioRemoteSelectViaMain(el, f.value);
        if (!viaMain?.handled) await fillStandardSelectAny(el, f.value, candidates, occurrence, 0, root);
      } catch (e) {
        console.warn(`[AutoFill-STD] Chọn lại ${f.name} lỗi:`, e);
      }
    }
  }

  async function reapplyOwnerDossierCopy(fields) {
    // (1) Dạng CHECKBOX "Người nộp là chủ hồ sơ" — tick để form tự copy Phần I → chủ hồ sơ. Tên field-key
    // khác nhau theo cổng: data[isOwnerDossierCheck] (đa số) và data[isOwnerDossier] (cổng Bộ GD&ĐT — Cấp
    // bản sao văn bằng). Re-dispatch change SAU khi Phần I + cascade ổn định để copy đủ dữ liệu.
    const ownerCheckField = fields.find((f) =>
      (fieldCandidates(f).includes("data[isOwnerDossierCheck]") || fieldCandidates(f).includes("data[isOwnerDossier]")) &&
      (f.value === true || String(f.value).toLowerCase() === "true" || String(f.value) === "1")
    );
    if (ownerCheckField) {
      const checkbox = findStandardCheckbox(fieldCandidates(ownerCheckField));
      // Postback địa chỉ có thể render lại checkbox sau vòng điền chính. Luôn áp lại trạng thái true tại
      // hook cuối; fillStandardCheckbox cũng re-dispatch change khi checkbox đã tick để copy dữ liệu mới.
      if (checkbox) await fillStandardCheckbox(checkbox, true);
    }

    // (2) Dạng NÚT bấm (comp dom-owner-copy, vd đính chính Lâm Đồng data[BUTTON3]) — bấm SAU khi Phần I
    // + cascade Tỉnh/Phường đã ổn định để form copy đủ thông tin xuống Phần III chủ hồ sơ.
    const ownerCopyBtnField = fields.find((f) => f.comp === "dom-owner-copy");
    if (ownerCopyBtnField) {
      const cands = fieldCandidates(ownerCopyBtnField);
      let btn = null;
      for (const n of cands) {
        btn = document.querySelector(`button[name="${CSS.escape(n)}"], input[name="${CSS.escape(n)}"]`);
        if (btn) break;
      }
      if (!btn) {
        btn = Array.from(document.querySelectorAll("button, input[type='button']")).find((b) =>
          foldChoiceText(nodeText(b)).includes("nguoi nop la chu ho so"));
      }
      if (btn) {
        clickLikeUser(btn);
        await sleep(400);
      } else {
        console.warn("[AutoFill-STD] Không tìm thấy nút 'Người nộp là chủ hồ sơ' (dom-owner-copy).");
      }
    }
  }

  function findBusinessLineCodeField(fields) {
    return fields.find((f) => fieldCandidates(f).includes("ctl00$C$newBusinessLineCode") && String(f.value || "").trim());
  }

  function hasBusinessLineInList(code) {
    const wanted = norm(code);
    if (!wanted) return false;
    const listing = document.getElementById("ctl00_C_PnlListing") || document;
    const rows = Array.from(listing.querySelectorAll("table tr"));
    return rows.some((row) => {
      const text = norm(row.textContent || "");
      return text && !text.includes("danh sách trống") && text.includes(wanted);
    });
  }

  function hasAnyBusinessLineInList() {
    const listing = document.getElementById("ctl00_C_PnlListing") || document;
    const rows = Array.from(listing.querySelectorAll("table tr"));
    return rows.some((row) => {
      const text = norm(row.textContent || "");
      return text &&
        !text.includes("danh sách trống") &&
        !text.includes("danh sách ngành nghề kinh doanh") &&
        !text.includes("mã số ngành");
    });
  }

  function scheduleBusinessLineCodeSubmit(fields, result) {
    const codeField = findBusinessLineCodeField(fields);
    if (!codeField) return;

    const code = String(codeField.value || "").trim();
    if (!code || hasBusinessLineInList(code)) return;

    const input = findStandardInput(["ctl00$C$newBusinessLineCode"]);
    const hidden = findStandardInput(["ctl00$C$newBusinessLineCodeVal"]);
    const addButton =
      document.querySelector('input[name="ctl00$C$BtnAddBl"], input#ctl00_C_BtnAddBl') ||
      Array.from(document.querySelectorAll('input[type="submit"], button')).find((button) =>
        norm(button.value || button.textContent || "").includes("thêm ngành nghề bằng mã số")
      );

    if (!input || !addButton) {
      result.notFound.push("ctl00$C$BtnAddBl");
      console.warn("[AutoFill-STD] Không tìm thấy nút Thêm ngành nghề bằng mã số để submit mã ngành.");
      return;
    }

    setNativeValue(input, code, { typing: true, commit: true });
    if (hidden) setNativeValue(hidden, code, { typing: false, commit: true });

    result.postActions = result.postActions || [];
    result.postActions.push(`submit business line code ${code}`);
    setTimeout(() => {
      try {
        console.log("[AutoFill-STD] Submit mã ngành nghề:", code);
        addButton.click();
      } catch (e) {
        console.warn("[AutoFill-STD] Không submit được mã ngành nghề:", e);
      }
    }, 250);
  }

  Object.assign(H, {
    sleep, norm, setNativeValue, dispatchInputEvent, dispatchKeyboardEvent, isVisible, waitFor,
    fieldCandidates, findFormControl, markFilled, markUnfilled, markDefaultsYellow,
    clearAutofillMarks, _convertGreenToYellow, injectAutofillStyles, markAllEmptyFieldsRed,
    FIELD_NAME_ALIASES, LEGACY_MIRROR_FIELDS,
    fillFormStandard, patchFormStandard, findStandardInput, findStandardSelect, isPostbackAddressField,
    isOwnerDossierCheckboxField, standardCheckboxWantsTrue, orderStandardFields,
    readAcctContact, dataUrlToFile, dataUrlFilesForBatch, setFilesOnInput, payloadForPlanItem,
  });

})(); // end guard chống nạp trùng
