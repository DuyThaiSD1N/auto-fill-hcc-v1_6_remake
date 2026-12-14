// Đánh giá hồ sơ trên Cổng DVC quốc gia — trang "Dịch vụ công của tôi" (/ho-so-cong-dan/dvc-dich-vu-cong-cua-toi).
// BE điều khiển luồng (auto-fill-hcc-backend chat/dvc_rating.py); file này chỉ đọc trang và bấm nút theo lệnh sidebar:
//   dvcRatingProbe  — đang ở trang danh sách chưa.
//   dvcRatingScan   — bấm lần lượt 3 tab, đọc từng thẻ hồ sơ: mã hồ sơ, mã + tên thủ tục, trạng thái, đơn vị, ngày nộp,
//                     mức đã đánh giá. Thẻ còn đủ 3 nút mức = chưa đánh giá; còn 1 nút = đã đánh giá đúng mức đó.
//   dvcRatingClick  — bấm mức trên đúng thẻ → hộp "ĐÁNH GIÁ SỰ HÀI LÒNG" phải ghi đúng mã hồ sơ → Xác nhận → hậu kiểm
//                     thẻ chỉ còn nút mức vừa chọn. Hộp ghi mã khác thì bấm Đóng, không đánh giá nhầm hồ sơ.
//   dvcRatingShow   — cuộn tới thẻ hồ sơ và nháy viền.
// Trang dựng bằng React, class Tailwind dễ đổi → nhận thẻ theo nhãn chữ "Mã hồ sơ" và nút theo chữ mức, không theo class.
(() => {
  if (window !== window.top || window.__TLND_DVC_RATING__) return;
  window.__TLND_DVC_RATING__ = true;

  const LIST_PATH = "/ho-so-cong-dan/dvc-dich-vu-cong-cua-toi";
  const TABS = { PROCESSING: "proc", COMPLETED: "done", PENDING_SUBMISSION: "draft" };
  const LEVELS = { rat: "rat hai long", hai: "hai long", khong: "khong hai long" };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const fold = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/Đ/g, "D").replace(/đ/g, "d").replace(/\s+/g, " ").trim().toLowerCase();
  const text = (el) => String(el?.textContent || "").replace(/\s+/g, " ").trim();

  const isListPage = () => location.hostname === "dichvucong.gov.vn" && location.pathname.startsWith(LIST_PATH);
  const tabButtons = () => Array.from(document.querySelectorAll('button[role="tab"][data-key]'))
    .filter((b) => b.dataset.key in TABS);

  function labelSpans(root, label) {
    const want = fold(label);
    return Array.from(root.querySelectorAll("span")).filter((s) => !s.children.length && fold(text(s)) === want);
  }

  // Thẻ hồ sơ = tổ tiên lớn nhất chỉ chứa ĐÚNG MỘT nhãn "Mã hồ sơ".
  function cards() {
    return labelSpans(document, "Mã hồ sơ").map((label) => {
      let el = label;
      while (el.parentElement && el.parentElement !== document.body
        && labelSpans(el.parentElement, "Mã hồ sơ").length === 1) el = el.parentElement;
      return el;
    });
  }

  function fieldValue(card, label) {
    const span = labelSpans(card, label)[0];
    const box = span?.parentElement?.parentElement;
    return text(box?.querySelector("p"));
  }

  function levelOf(button) {
    const t = fold(text(button));
    return Object.keys(LEVELS).find((k) => LEVELS[k] === t) || "";
  }
  const levelButtons = (card) => Array.from(card.querySelectorAll("button")).filter((b) => levelOf(b));

  function readCard(card, tab) {
    const titleEl = Array.from(card.querySelectorAll("div")).find((d) => !d.children.length
      && /^\d+\.\d{6}(\.\d+)?\s/.test(text(d)));
    const title = text(titleEl);
    const buttons = levelButtons(card);
    return {
      tab,
      no: fieldValue(card, "Mã hồ sơ"),
      code: (title.match(/^\d+\.\d{6}(\.\d+)?/) || [""])[0],
      title,
      status: text(card.querySelector("div.inline-block")),
      unit: fieldValue(card, "Đơn vị xử lý"),
      date: fieldValue(card, "Ngày nộp"),
      // "" = chưa đánh giá (đủ 3 nút); mức = đã đánh giá (còn 1 nút); "none" = không có nút (hồ sơ chưa nộp).
      rated: buttons.length === 1 ? levelOf(buttons[0]) : buttons.length ? "" : "none",
    };
  }

  const cardSignature = () => cards().map((c) => fieldValue(c, "Mã hồ sơ")).join("|");

  // Chờ danh sách của tab vừa chọn dựng xong: đủ 1 giây và danh sách đứng yên 3 nhịp liền.
  async function settle(minMs = 1000, maxMs = 10000) {
    const t0 = Date.now();
    let prev = null;
    let stable = 0;
    while (Date.now() - t0 < maxMs) {
      await sleep(250);
      const sig = cardSignature();
      stable = sig === prev ? stable + 1 : 0;
      prev = sig;
      if (stable >= 3 && Date.now() - t0 >= minMs) return;
    }
  }

  async function selectTab(key) {
    const tab = tabButtons().find((b) => b.dataset.key === key);
    if (!tab) return false;
    if (tab.getAttribute("aria-selected") === "true") return true;
    tab.click();
    for (let waited = 0; waited < 5000 && tab.getAttribute("aria-selected") !== "true"; waited += 200) await sleep(200);
    await settle();
    return tab.getAttribute("aria-selected") === "true";
  }

  async function waitTabs(maxMs = 15000) {
    for (let waited = 0; waited <= maxMs; waited += 300) {
      if (tabButtons().length) return true;
      await sleep(300);
    }
    return false;
  }

  async function scan() {
    if (!isListPage()) return { ok: false, reason: "not_list" };
    if (!(await waitTabs())) return { ok: false, reason: "not_loaded" };
    await settle(600);
    const items = [];
    for (const [key, tab] of Object.entries(TABS)) {
      if (!(await selectTab(key))) continue;
      cards().forEach((card) => items.push(readCard(card, tab)));
    }
    await selectTab("PROCESSING");
    return { ok: true, items, drafts: items.filter((i) => i.tab === "draft").length };
  }

  async function findCard(no) {
    const hit = () => cards().find((c) => fieldValue(c, "Mã hồ sơ") === no);
    if (hit()) return hit();
    for (const key of ["PROCESSING", "COMPLETED"]) {
      await selectTab(key);
      if (hit()) return hit();
    }
    return null;
  }

  function findModal() {
    const heading = Array.from(document.querySelectorAll("h2"))
      .find((h) => fold(text(h)) === "danh gia su hai long" && h.offsetParent !== null);
    let box = heading;
    while (box && !Array.from(box.querySelectorAll("button")).some((b) => fold(text(b)) === "xac nhan")) {
      box = box.parentElement;
    }
    return box || null;
  }
  const modalButton = (modal, label) => Array.from(modal.querySelectorAll("button"))
    .find((b) => fold(text(b)) === fold(label));

  async function waitFor(fn, maxMs, stepMs = 200) {
    for (let waited = 0; waited <= maxMs; waited += stepMs) {
      const value = fn();
      if (value) return value;
      await sleep(stepMs);
    }
    return null;
  }

  async function rate(no, level) {
    if (!isListPage()) return { ok: false, error: "not_list" };
    if (!LEVELS[level] || !no) return { ok: false, error: "bad_request" };
    const card = await findCard(no);
    if (!card) return { ok: false, error: "not_found" };
    const buttons = levelButtons(card);
    if (buttons.length === 1) {
      const rated = levelOf(buttons[0]);
      return rated === level ? { ok: true, already: true } : { ok: false, error: "already_rated", rated };
    }
    const button = buttons.find((b) => levelOf(b) === level);
    if (!button) return { ok: false, error: "no_button" };
    card.scrollIntoView({ block: "center", behavior: "smooth" });
    await sleep(400);
    button.click();
    const modal = await waitFor(findModal, 6000);
    if (!modal) return { ok: false, error: "no_modal" };
    const modalNo = text(modal.querySelector("strong"));
    if (modalNo && modalNo !== no) {
      modalButton(modal, "Đóng")?.click();
      return { ok: false, error: "modal_mismatch" };
    }
    const confirm = modalButton(modal, "Xác nhận");
    if (!confirm) return { ok: false, error: "no_confirm" };
    confirm.click();
    const done = await waitFor(() => {
      const fresh = cards().find((c) => fieldValue(c, "Mã hồ sơ") === no);
      const left = fresh ? levelButtons(fresh) : [];
      return left.length === 1 && levelOf(left[0]) === level;
    }, 8000, 250);
    return done ? { ok: true } : { ok: false, error: "not_confirmed" };
  }

  async function show(no) {
    const card = await findCard(no);
    if (!card) return { ok: false };
    card.scrollIntoView({ block: "center", behavior: "smooth" });
    const prev = card.style.outline;
    card.style.outline = "3px solid #f59e0b";
    card.style.outlineOffset = "2px";
    setTimeout(() => { card.style.outline = prev; card.style.outlineOffset = ""; }, 2200);
    return { ok: true };
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    const run = {
      dvcRatingProbe: async () => ({ ok: true, listPage: isListPage(), url: location.href }),
      dvcRatingScan: scan,
      dvcRatingClick: () => rate(String(msg.no || ""), String(msg.level || "")),
      dvcRatingShow: () => show(String(msg.no || "")),
    }[msg?.action];
    if (!run) return;
    run().then(sendResponse).catch((e) => sendResponse({ ok: false, error: String(e?.message || e).slice(0, 200) }));
    return true; // async
  });
})();
