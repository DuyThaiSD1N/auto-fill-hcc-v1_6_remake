// guided-steps.js — bấm hộ công dân nút "Bước tiếp theo" / "Gửi hồ sơ" của cổng tư pháp.
//
// Vì sao cần: nút điều hướng nằm CUỐI trang, dưới bảng thành phần hồ sơ dài — công dân lớn
// tuổi cuộn không tới. Trợ lý đặt nút trong khung chat rồi bấm hộ nút thật.
//
// Vì sao phải đọc lại lời cổng báo: khi thiếu dữ liệu, cổng chỉ nháy một toast ở góc màn hình
// (vd "Vui lòng đính kèm đủ Hồ sơ bắt buộc") rồi tự tắt sau vài giây. Không bắt được nó thì
// công dân chỉ thấy "bấm mà không có gì xảy ra".
//
// Xác nhận CHUYỂN BƯỚC THẬT do sidebar làm (đối chiếu wizardStep của getPageContext) — bộ đọc
// thanh bước đã có sẵn một bản duy nhất ở content.js, không nhân bản ở đây.
(() => {
  if (window.__TLND_GUIDED_STEPS__) return;
  window.__TLND_GUIDED_STEPS__ = true;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const fold = (s) => String(s || "")
    .normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/đ/gi, "d").replace(/\s+/g, " ").trim().toLowerCase();
  const isVisible = (el) => !!(el && el.offsetParent !== null);
  const plainText = (el) => String(el?.textContent || "").replace(/\s+/g, " ").trim();

  // id của cổng (ổn định hơn class Tailwind đổi theo build). Bước Thành phần hồ sơ KHÔNG có
  // data-e2e nên phải khai riêng id; data-e2e="btn-next" dùng chung cho cả nút "Bước tiếp
  // theo" (bước 1) lẫn "Gửi hồ sơ" (bước 4) → luôn kiểm chữ trên nút để không bấm nhầm nộp.
  // Nhánh ủy quyền của bước chủ hồ sơ MẤT data-e2e="btn-next" và đổi id — khai tường minh
  // chứ không trông vào nhánh dự phòng button[type=submit].
  const NEXT_SELECTORS = ['button[id^="kt_buoc-tiep-theo"]', "#nop-thu-tuc-b-3",
                          "#nop-thu-tuc-b-3-uy-quyen",
                          'button[data-e2e="btn-next"]', 'button[type="submit"]'];
  const NEXT_TEXTS = ["buoc tiep theo"];
  const SUBMIT_SELECTORS = ["#kt_gui-ho-so", 'button[data-e2e="btn-next"]',
                            'button[type="submit"]'];
  const SUBMIT_TEXTS = ["gui ho so", "nop ho so"];

  // Stepper iGate (cổng Bộ Y tế…): 4 panel cùng nằm trong DOM, panel ẩn chỉ đổi visibility nên
  // offsetParent vẫn có → CHỈ tìm trong panel đang mở. Nút sang bước của các bước giữa ghi "Tiếp tục".
  function stepperNextButton() {
    const panel = document.querySelector('.mat-horizontal-stepper-content[aria-expanded="true"]');
    if (!panel) return null;
    return Array.from(panel.querySelectorAll("button"))
      .find((el) => isVisible(el) && fold(el.textContent) === "tiep tuc") || null;
  }

  function findButton(selectors, texts) {
    const matchesText = (el) => {
      const text = fold(el.textContent);
      return texts.some((wanted) => text.includes(wanted));
    };
    for (const selector of selectors) {
      const found = Array.from(document.querySelectorAll(selector))
        .find((el) => isVisible(el) && matchesText(el));
      if (found) return found;
    }
    return Array.from(document.querySelectorAll("button"))
      .find((el) => isVisible(el) && matchesText(el)) || null;
  }

  // Toast của cổng mount động (không có sẵn trong DOM) + lỗi từng ô của shadcn/ui
  // (p[id$="-form-item-message"], .text-destructive) hiện ngay dưới ô sai.
  const MESSAGE_SELECTORS = ['[role="alert"]', '[class*="toast"]', '[class*="Toast"]',
                             ".alert", 'p[id$="-form-item-message"]', ".text-destructive"];

  function messageNodes() {
    const nodes = [];
    for (const selector of MESSAGE_SELECTORS) {
      for (const el of document.querySelectorAll(selector)) {
        if (isVisible(el) && plainText(el)) nodes.push(el);
      }
    }
    return nodes;
  }

  const snapshotMessages = () => new Set(messageNodes().map((el) => fold(el.textContent)));

  function newMessage(before) {
    for (const el of messageNodes()) {
      const folded = fold(el.textContent);
      // Chỉ lấy thông báo MỚI so với trước khi bấm: trang luôn có sẵn vài node lỗi ẩn/hiện,
      // đọc bừa là báo cho công dân một lỗi cũ không liên quan.
      if (!folded || before.has(folded)) continue;
      // Cổng cũng dùng đúng khung toast đó để báo NỘP THÀNH CÔNG. Đọc nó như lời chặn thì
      // bot sẽ bảo "trang chưa cho chuyển bước" ngay lúc hồ sơ vừa nộp xong.
      if (folded.includes("thanh cong") && !folded.includes("khong thanh cong")) continue;
      return plainText(el).slice(0, 200);
    }
    return "";
  }

  // React/Radix mở theo pointerdown chứ không phải click → bấm như người thật.
  function clickLikeUser(el) {
    for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup", "click"]) {
      try {
        el.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
      } catch (_) { el.click(); return; }
    }
  }

  // Bấm "Gửi hồ sơ": cổng gọi máy chủ lưu hồ sơ rồi mới chuyển trang / báo lỗi — lúc cổng chậm mất vài giây tới hơn
  // chục giây. Báo về sớm là trợ lý nói "chưa sang bước" giữa lúc hồ sơ đang được nộp, công dân bấm lại thành nộp đôi.
  const CLICK_WATCH_MS = 1600;
  const SUBMIT_WATCH_MS = 15000;

  async function pressAndWatch(button, watchMs = CLICK_WATCH_MS) {
    const before = snapshotMessages();
    const url = location.href;
    ownClickUntil = Date.now() + Math.max(OWN_CLICK_MS, watchMs + 1000);
    button.scrollIntoView({ block: "center" });
    clickLikeUser(button);
    // Cổng validate rồi mới hiện toast; toast tự tắt nên phải rình chứ không đọc một lần.
    let message = "";
    const until = Date.now() + watchMs;
    while (!message && Date.now() < until) {
      await sleep(200);
      message = newMessage(before);
      // Chờ dài: trang đã đổi (sang trang khác, nút nộp biến mất) là cổng đã nhận cú bấm — không chờ hết hạn.
      if (!message && watchMs > CLICK_WATCH_MS && (location.href !== url || !isVisible(button))) break;
    }
    return { ok: true, clicked: true, message };
  }

  // ── Báo lại lời cổng nháy ở toast ──
  // Công dân / cán bộ tự bấm trên cổng mà thiếu dữ liệu: cổng nháy toast vài giây rồi tắt, khung Trợ lý có thể đang che,
  // trợ lý không biết gì. Toast mới hiện (trừ toast thành công) → báo sidebar, BE nói lại nguyên lời cổng. Toast nảy ra
  // từ chính cú bấm của trợ lý (pressAndWatch đã đọc, báo kèm kết quả bấm) thì bỏ qua để khỏi nói hai lần.
  // Toast luôn nằm trong lớp position:fixed — lọc theo đó để không bắt nhầm dòng lỗi dưới ô (cũng có role=alert).
  const TOAST_SELECTORS = ['[role="region"][aria-label^="Notifications"] li', "#toast-container > *",
                           ".Toastify__toast", "[data-sonner-toast]", ".iziToast", ".ant-message-notice",
                           ".ant-notification-notice", ".p-toast-message", ".mat-mdc-snack-bar-container",
                           ".mat-snack-bar-container", '[role="alert"]'];
  // Dòng tiêu đề chung của toast — bỏ đi, chỉ giữ lời cổng báo.
  const TOAST_TITLES = new Set(["thong bao", "canh bao", "loi", "error", "warning", "x", "×", "dong"]);
  const OWN_CLICK_MS = 4000;
  const SAME_TOAST_MS = 10000;
  let ownClickUntil = 0;
  const reportedToasts = new WeakSet();
  const lastToastAt = new Map();

  function inFixedLayer(el) {
    for (let node = el, depth = 0; node && depth < 8; node = node.parentElement, depth++) {
      if (getComputedStyle(node).position === "fixed") return true;
    }
    return false;
  }

  function toastText(el) {
    return String(el.innerText || "").split("\n").map((line) => line.trim())
      .filter((line) => line && !TOAST_TITLES.has(fold(line))).join(" ").slice(0, 200);
  }

  function scanToasts() {
    if (Date.now() < ownClickUntil) return;
    for (const el of document.querySelectorAll(TOAST_SELECTORS.join(","))) {
      if (reportedToasts.has(el) || !el.getClientRects().length || !inFixedLayer(el)) continue;
      reportedToasts.add(el);
      const text = toastText(el);
      const kind = fold(`${el.className || ""} ${el.getAttribute("data-type") || ""}`);
      if (!text || kind.includes("success") || fold(text).includes("thanh cong")) continue;
      const key = fold(text);
      if (Date.now() - (lastToastAt.get(key) || 0) < SAME_TOAST_MS) continue;
      lastToastAt.set(key, Date.now());
      try {
        chrome.runtime.sendMessage({ __tlnd: "portalAlert", text }, () => void chrome.runtime.lastError);
      } catch (_) { /* extension vừa nạp lại: bỏ qua */ }
    }
  }

  let toastTimer = 0;
  if (typeof MutationObserver === "function" && document.documentElement) {
    new MutationObserver(() => {
      // Toast dựng chữ sau khi chèn khung: đợi một nhịp rồi mới đọc.
      clearTimeout(toastTimer);
      toastTimer = setTimeout(scanToasts, 300);
    }).observe(document.documentElement, { childList: true, subtree: true });
  }

  // ── Bước cuối của Kê khai (eForm tư pháp): "Xem trước" → hộp thoại "Xem tờ khai điện tử" → "Xác nhận" ──
  // Nút Xem trước dùng chung data-e2e="btn-next" với nút Bước tiếp theo → luôn kiểm chữ.
  const PREVIEW_SELECTORS = ["#xem-truoc-to-khai", 'button[data-e2e="btn-next"]'];
  const PREVIEW_TEXTS = ["xem truoc"];
  // Hộp thoại Radix là position:fixed → offsetParent luôn null, isVisible() coi là ẩn. Xét theo khung hiển thị.
  const shown = (el) => !!el && el.getClientRects().length > 0;
  // Tiêu đề thường là "Xem tờ khai điện tử"; nhận cả "Xem trước tờ khai" và alertdialog cho bản cổng khác.
  const isPreviewTitle = (text) => text.includes("xem to khai")
    || (text.includes("xem truoc") && text.includes("to khai"));
  const previewDialog = () => Array.from(document.querySelectorAll('[role="dialog"],[role="alertdialog"]'))
    .find((el) => shown(el) && isPreviewTitle(fold(el.textContent)));

  // Cổng tư pháp lâu lâu lờ cú bấm đầu (không mở, không báo gì): ~3 giây từ cú bấm (rình toast ~1,6 giây + 6 nhịp)
  // vẫn trống trơn thì bấm lại MỘT lần ngay, khỏi chờ hết ~20 giây mới thử lại. Cổng đã nháy lời chặn thì không bấm lại.
  const PREVIEW_RETRY_TICKS = 6;
  async function openPreview(button) {
    let watched = await pressAndWatch(button);
    if (!watched.message) {
      for (let i = 0; i < PREVIEW_RETRY_TICKS && !previewDialog(); i++) await sleep(250);
      if (!previewDialog() && button.isConnected !== false && !button.disabled) watched = await pressAndWatch(button);
    }
    // Cổng dựng bản xem trước (PDF) có lúc quá 10 giây → chờ tới ~20 giây. Cổng đã nháy toast chặn (còn
    // ô bắt buộc trống) thì bản xem trước sẽ không mở → chỉ chờ thêm ~3 giây rồi báo.
    const limit = watched.message ? 12 : 80;
    for (let i = 0; i < limit && !previewDialog(); i++) await sleep(250);
    return { ok: true, opened: !!previewDialog(), message: previewDialog() ? "" : watched.message };
  }

  // Bản xem trước VỪA MỞ (trợ lý bấm hay công dân tự bấm "Xem trước") → báo sidebar để trợ lý sang bước
  // Xác nhận. Chỉ báo lúc chuyển từ đóng sang mở; frame nào có hộp thoại thì frame đó báo.
  let previewWasOpen = false;
  setInterval(() => {
    const open = !!previewDialog();
    if (open && !previewWasOpen) {
      try {
        chrome.runtime.sendMessage({ action: "declarationPreviewSeen" }, () => void chrome.runtime.lastError);
      } catch (_) { /* extension vừa reload → bỏ qua */ }
    }
    previewWasOpen = open;
  }, 800);

  async function confirmPreview(dialog) {
    const button = Array.from(dialog.querySelectorAll("button"))
      .find((el) => isVisible(el) && fold(el.textContent) === "xac nhan")
      || Array.from(dialog.querySelectorAll("button")).find((el) => isVisible(el) && fold(el.textContent).includes("xac nhan"));
    if (!button) return { ok: false, message: "không thấy nút Xác nhận trong bản xem trước" };
    const watched = await pressAndWatch(button);
    return { ok: true, clicked: true, message: watched.message };
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    const action = msg?.action;
    if (!["declarationPreview", "declarationConfirm", "declarationPreviewClose"].includes(action)) return;
    const previewButton = findButton(PREVIEW_SELECTORS, PREVIEW_TEXTS);
    const dialog = previewDialog();
    // Frame không có trang Kê khai (không nút Xem trước, không bản xem trước) thì IM để frame đúng trả lời.
    if (!previewButton && !dialog) return;
    if (action === "declarationPreview") {
      if (dialog) { sendResponse({ ok: true, opened: true, message: "" }); return; }
      if (previewButton.disabled) { sendResponse({ ok: false, opened: false, message: "" }); return; }
      openPreview(previewButton).then(sendResponse)
        .catch((e) => sendResponse({ ok: false, opened: false, message: String(e?.message || e) }));
      return true;
    }
    if (action === "declarationConfirm") {
      if (!dialog) { sendResponse({ ok: false, noPreview: true, message: "" }); return; }
      confirmPreview(dialog).then(sendResponse)
        .catch((e) => sendResponse({ ok: false, message: String(e?.message || e) }));
      return true;
    }
    // Đóng bản xem trước để sửa tiếp: Radix đóng hộp thoại bằng phím Esc.
    if (dialog) {
      const close = Array.from(dialog.querySelectorAll("button"))
        .find((el) => isVisible(el) && /^(dong|huy|quay lai)$/.test(fold(el.textContent)));
      if (close) clickLikeUser(close);
      else document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    }
    sendResponse({ ok: true });
  });

  // Thủ tục có tờ khai nằm trong bảng Thành phần hồ sơ (nuôi con nuôi, khai sinh kết hợp nhận cha, mẹ, con): cổng
  // bỏ qua bước Kê khai, tờ khai chỉ mở khi bấm "Khai tờ khai" của ĐÚNG dòng. Dòng chọn theo STT (ô đầu của dòng);
  // không khớp STT thì theo tên tờ khai. Một dòng có hai nút (bố cục điện thoại / máy tính) — lấy nút đang hiện.
  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "openDeclarationEform") return;
    const buttons = Array.from(document.querySelectorAll("button"))
      .filter((el) => isVisible(el) && fold(el.textContent) === "khai to khai");
    if (!buttons.length) return; // frame không có bảng thành phần hồ sơ → im để frame đúng trả lời
    const rowOf = (el) => el.closest("tr");
    const stt = (tr) => fold(tr?.querySelector("td")?.textContent);
    const label = fold(msg.label);
    const button = buttons.find((el) => stt(rowOf(el)) === String(msg.row || ""))
      || (label ? buttons.find((el) => fold(rowOf(el)?.textContent).includes(label)) : null);
    if (!button) {
      sendResponse({ ok: false, clicked: false });
      return;
    }
    clickLikeUser(button);
    sendResponse({ ok: true, clicked: true });
  });

  // Nút "Quay lại" của wizard tư pháp: bước 1, 2, 4 có data-e2e="btn-back"; bước 3 là nút trơn chữ "Quay lại" đứng cạnh
  // "Bước tiếp theo" (#nop-thu-tuc-b-3) — khớp đúng nguyên chữ để không bấm nhầm nút khác.
  // Trang có thể có nhiều nút quay lại đang hiện (nút của khung trang đưa về đầu hồ sơ) → lấy nút nằm CẠNH nút đi tiếp
  // của bước đang mở: leo dần từ nút đi tiếp, khối cha gần nhất có nút quay lại là thanh nút của bước đó.
  const STEP_ACTION_SELECTORS = ["#nop-thu-tuc-b-3", "#nop-thu-tuc-b-3-uy-quyen", 'button[id^="kt_buoc-tiep-theo"]',
                                 "#xem-truoc-to-khai", "#kt_gui-ho-so", 'button[data-e2e="btn-next"]'];
  const isBackButton = (el) => isVisible(el)
    && (el.getAttribute("data-e2e") === "btn-back" || fold(el.textContent) === "quay lai");
  function stepBackButton() {
    const anchor = STEP_ACTION_SELECTORS
      .map((selector) => Array.from(document.querySelectorAll(selector)).find(isVisible))
      .find(Boolean);
    for (let box = anchor?.parentElement; box && box !== document.body; box = box.parentElement) {
      const back = Array.from(box.querySelectorAll("button")).find(isBackButton);
      if (back) return back;
    }
    return null;
  }

  function findBackButton() {
    const beside = stepBackButton();
    if (beside) return beside;
    const byE2e = Array.from(document.querySelectorAll('button[data-e2e="btn-back"]')).find(isVisible);
    if (byE2e) return byE2e;
    return Array.from(document.querySelectorAll("button"))
      .find((el) => isVisible(el) && fold(el.textContent) === "quay lai") || null;
  }

  // Nút "Quay lại" là <button> mặc định type=submit nằm trong form: cú click kéo theo submit, form không bị chặn thì
  // trình duyệt gửi form = tải lại trang → cổng mở lại từ bước Chủ hồ sơ. Chặn TRỌN đúng lần submit đó (submit phát
  // đồng bộ trong click()): chặn cả mặc định lẫn đường lan tới handler onSubmit của trang — ở bước Thông tin nhận kết
  // quả cùng form với "Gửi hồ sơ", onSubmit đó là NỘP HỒ SƠ (Cổng DVC quốc gia mới, đăng ký kết hôn). Người bấm thật
  // không bao giờ phát submit này: cổng vẽ lại bước (gỡ nút) trước khi trình duyệt submit; click() của extension thì
  // submit ngay khi nút còn trong form cũ. Handler onClick của nút vẫn chạy như cú bấm thật. Một sự kiện click duy
  // nhất: chuỗi pointer/mouse giả có thể để cổng xử lý chuyển bước hai lần.
  function clickBackWithoutReload(button) {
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

  // Cổng vẽ bước trước ngay trong lúc xử lý cú bấm → lệnh tới lần nữa sẽ trúng nút quay lại của bước đó và lùi 2 bước.
  const BACK_COOLDOWN_MS = 3000;
  let lastBackAt = 0;
  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "guidedClickBack") return;
    const button = findBackButton();
    // Frame không có nút thì IM để frame đúng trả lời (content script chạy ở mọi frame).
    if (!button) return;
    if (button.disabled) {
      sendResponse({ ok: false, clicked: false });
      return;
    }
    if (Date.now() - lastBackAt < BACK_COOLDOWN_MS) {
      sendResponse({ ok: true, clicked: true });
      return;
    }
    lastBackAt = Date.now();
    clickBackWithoutReload(button);
    sendResponse({ ok: true, clicked: true });
  });

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    const submit = msg?.action === "guidedSubmit";
    if (msg?.action !== "guidedClickNext" && !submit) return;
    // Trang nộp một trang (Cổng DVC quốc gia) do content/tu-phap-moi.js soát ô rồi mới bấm nộp;
    // khớp chữ "nop ho so" ở đây sẽ bấm thẳng "Lưu và nộp hồ sơ" khi chưa soát.
    if (window.__TLND__?.isSurveyDossierPage?.()) return;
    // Trang nộp liz (cổng Bộ VHTTDL): content/liz/one-page.js tích cam kết + soát ô rồi mới bấm nộp.
    if (submit && window.__TLND__?.isLizOnePage?.()) return;
    const button = submit
      ? findButton(SUBMIT_SELECTORS, SUBMIT_TEXTS)
      : stepperNextButton() || findButton(NEXT_SELECTORS, NEXT_TEXTS);
    // Frame không có nút thì IM để frame đúng trả lời (content script chạy ở mọi frame).
    if (!button) return;
    if (button.disabled) {
      sendResponse({ ok: false, clicked: false, message: "" });
      return true;
    }
    pressAndWatch(button, submit ? SUBMIT_WATCH_MS : CLICK_WATCH_MS)
      .then(sendResponse)
      .catch((e) => sendResponse({ ok: false, clicked: false, message: String(e?.message || e) }));
    return true; // async
  });
})();
