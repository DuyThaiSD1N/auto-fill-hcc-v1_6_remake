// Engine Cổng DVC quốc gia mới (dichvucong.gov.vn/nop-ho-so) — biểu mẫu SurveyJS trong React.
// Giá trị ghi qua MODEL survey ở MAIN world (content/surveyjs-main.js) vì dropdown/ngày không nhận gõ DOM;
// DOM chỉ dùng để tô kết quả và làm dự phòng khi model không đọc được.
// Đính kèm: bảng thành phần có nút "Tải lên file" theo dòng + MỘT input file dùng chung (không multiple)
// → bấm nút của dòng (hộp thoại OS bị chặn ở MAIN world) rồi nạp từng tệp.
// Tách khỏi content.js — dùng namespace window.__HCC__.
(() => {
  const H = window.__HCC__ || (window.__HCC__ = {});
  const {
    sleep, isVisible, dataUrlFilesForBatch, payloadForPlanItem, setFilesOnInput,
  } = H;

  const REQUEST_EVENT = "__HCC_SJS_REQUEST__";
  const RESULT_EVENT = "__HCC_SJS_RESULT__";
  const UPLOAD_BUTTON = 'button[title="Tải lên file"]';

  const fold = (s) => String(s ?? "")
    .replace(/Đ/g, "D").replace(/đ/g, "d")
    .normalize("NFD").replace(/[̀-ͯ]/g, "")
    .toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  const stripAdmin = (s) => fold(s).replace(/^(tinh|thanh pho|tp|xa|phuong|thi tran|dac khu)\s+/, "");
  // Dân tộc Bru - Vân Kiều: "Bru", "Bru Vân Kiều", "Bru-Vân Kiều", "Bru - Vân Kiều", "Vân Kiều" là một
  // (không gồm nhóm địa phương "Bru Vân Kiều (Bru)").
  const laBruVanKieu = (s) => ["bru", "bruvankieu", "vankieu"].includes(fold(s).replace(/ /g, ""));

  function sendMain(payload, timeout) {
    return new Promise((resolve) => {
      const requestId = `sjs-${Date.now()}-${Math.random().toString(36).slice(2)}`;
      const onResult = (event) => {
        let data;
        try { data = JSON.parse(String(event.detail || "{}")); } catch { return; }
        if (data.requestId !== requestId) return;
        done(data);
      };
      const timer = setTimeout(() => done({ ok: false, error: "timeout" }), timeout);
      function done(data) {
        clearTimeout(timer);
        document.removeEventListener(RESULT_EVENT, onResult);
        resolve(data);
      }
      document.addEventListener(RESULT_EVENT, onResult);
      document.dispatchEvent(new CustomEvent(REQUEST_EVENT, { detail: JSON.stringify({ ...payload, requestId }) }));
    });
  }

  // Cầu nối MAIN world (content/surveyjs-main.js) có thể VẮNG trên trang: trang tải đúng lúc extension đang nạp lại để
  // lên bản mới, hoặc mở trước khi extension chạy, rồi chỉ bộ script isolated được tiêm lại. Khi đó mọi lệnh tới model
  // survey hết giờ: ô chữ / ô chọn còn điền được qua DOM, ô ngày và radio thì không, ô bắt buộc còn trống không được tô
  // đỏ (req_d366c112be61 — ngày sinh, ngày cấp người được cấp Giấy XNTTHN). Hỏi thử trước; không ai trả lời thì nhờ
  // background tiêm lại nhóm MAIN của manifest rồi hỏi lại. Cầu nối có rồi thì nhớ cho cả trang (script MAIN không
  // mất khi extension nạp lại). Lệnh tới MAIN chạy đồng bộ trong dispatchEvent → có cầu nối là trả lời ngay.
  const PING_TIMEOUT_MS = 1500;
  let mainReady = null;
  const pingMain = async () => (await sendMain({ op: "ping" }, PING_TIMEOUT_MS)).error !== "timeout";

  function askInjectMain() {
    return new Promise((resolve) => {
      try {
        chrome.runtime.sendMessage({ action: "injectSurveyJsMain" }, (res) => {
          void chrome.runtime.lastError;
          resolve(!!res?.ok);
        });
      } catch {
        resolve(false); // extension vừa nạp lại: script này mồ côi, không gọi được background
      }
    });
  }

  function ensureMain() {
    if (!mainReady) {
      mainReady = (async () => {
        if (await pingMain()) return true;
        console.warn("[AutoFill-SurveyJS] cầu nối MAIN world không trả lời — nhờ background tiêm lại");
        return (await askInjectMain()) && pingMain();
      })();
      // Không tiêm được (chưa có quyền trên tab) thì lần gọi sau hỏi lại.
      mainReady.then((ok) => { if (!ok) mainReady = null; });
    }
    return mainReady;
  }

  // Không có cầu nối thì trả lỗi ngay để bên gọi đi đường dự phòng, không đợi hết `timeout`.
  async function callMain(payload, timeout = 60000) {
    if (!(await ensureMain())) return { ok: false, error: "no-main" };
    return sendMain(payload, timeout);
  }

  // data-name = "<tên>__<hậu tố số>"; bản mobile lặp lại DOM nên chỉ lấy phần tử đang hiện.
  function questionEl(name) {
    const nodes = Array.from(document.querySelectorAll("[data-name]")).filter((node) => {
      const dn = node.getAttribute("data-name") || "";
      return dn === name || dn.startsWith(`${name}__`);
    });
    return nodes.find((node) => isVisible(node)) || nodes[0] || null;
  }

  function matchScore(want, text) {
    const w = fold(want);
    const t = fold(text);
    if (!w || !t) return 0;
    if (t === w || (laBruVanKieu(want) && laBruVanKieu(text))) return 100;
    if (stripAdmin(t) === stripAdmin(w)) return 95;
    if (t.includes(w) || w.includes(t)) return 80 - Math.min(20, Math.abs(t.length - w.length) / 4);
    const wt = new Set(w.split(" ")), tt = new Set(t.split(" "));
    const common = [...wt].filter((x) => tt.has(x)).length;
    return common ? Math.round((common / Math.max(wt.size, tt.size)) * 70) : 0;
  }

  // Dự phòng khi model không có danh mục (tải lười): mở dropdown thật rồi bấm option khớp nhất.
  async function pickDropdownDom(name, value) {
    const el = questionEl(name);
    const box = el?.querySelector(".sd-dropdown");
    if (!box) return false;
    box.click();
    let items = [];
    for (let i = 0; i < 20 && !items.length; i++) {
      await sleep(200);
      items = Array.from(el.querySelectorAll(".sv-list__item")).filter(isVisible);
    }
    let best = null;
    let bestScore = 0;
    for (const item of items) {
      const score = matchScore(value, item.textContent);
      if (score > bestScore) { best = item; bestScore = score; }
    }
    if (!best || bestScore < 50) {
      document.body.click();
      return false;
    }
    (best.querySelector(".sv-list__item-body") || best).click();
    await sleep(300);
    return true;
  }

  function setTextDom(name, value) {
    const input = questionEl(name)?.querySelector("input:not([type=hidden]):not([readonly]), textarea");
    if (!input) return false;
    const desc = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input), "value");
    if (desc?.set) desc.set.call(input, String(value ?? ""));
    else input.value = String(value ?? "");
    ["input", "change", "blur"].forEach((type) => input.dispatchEvent(new Event(type, { bubbles: true })));
    return true;
  }

  // "dd/mm/yyyy" hoặc "yyyy-mm-dd…" → "yyyy-mm-dd"; không phải ngày đủ thì "".
  function isoDate(value) {
    const text = String(value ?? "").trim();
    if (/^\d{4}-\d{2}-\d{2}/.test(text)) return text.slice(0, 10);
    const m = text.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
    return m ? `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}` : "";
  }

  // Ô ngày khi không tới được model: <input type="date"> nhận yyyy-mm-dd, ô chữ có mặt nạ ngày nhận dd/mm/yyyy. Gán qua
  // setter gốc rồi phát sự kiện (React nghe focusout cho onBlur) để cổng ghi vào model.
  function setDateDom(name, field) {
    const input = questionEl(name)?.querySelector("input:not([type=hidden]):not([readonly]):not([disabled])");
    const iso = isoDate(field.code || field.value);
    if (!input || !iso) return false;
    const want = input.type === "date" ? iso : iso.split("-").reverse().join("/");
    const desc = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input), "value");
    if (desc?.set) desc.set.call(input, want);
    else input.value = want;
    ["input", "change", "focusout", "blur"].forEach((type) => input.dispatchEvent(new Event(type, { bubbles: true })));
    return input.value === want;
  }

  // Radio khi không tới được model: bấm đúng ô theo mã lựa chọn BE gửi (value của input), không có mã thì theo chữ.
  async function pickRadioDom(name, value, code) {
    const el = questionEl(name);
    const inputs = el ? Array.from(el.querySelectorAll('input[type="radio"]')) : [];
    const hasCode = code !== undefined && code !== null && code !== "";
    let target = hasCode ? inputs.find((input) => String(input.value) === String(code)) || null : null;
    if (!target) {
      let bestScore = 0;
      for (const input of inputs) {
        const text = input.closest("label, .sd-item")?.textContent || input.getAttribute("aria-label") || "";
        const score = matchScore(value, text);
        if (score > bestScore) { target = input; bestScore = score; }
      }
      if (bestScore < 50) target = null;
    }
    if (!target) return false;
    if (!target.checked) target.click();
    // Radio làm cổng hiện thêm khối phía sau (nơi cư trú → tỉnh / xã / địa chỉ) → chờ vẽ rồi mới điền ô kế tiếp.
    await sleep(300);
    return !!target.checked;
  }

  // Ô chữ / ngày / radio chỉ gõ DOM khi KHÔNG tới được model; tới được model mà model báo trượt thì DOM cũng không hơn.
  const DOM_IF_NO_MODEL = new Set(["sjs-text", "sjs-date", "sjs-radio"]);
  function fillDom(field) {
    if (field.comp === "sjs-dropdown") return pickDropdownDom(field.name, field.value);
    if (field.comp === "sjs-date") return setDateDom(field.name, field);
    if (field.comp === "sjs-radio") return pickRadioDom(field.name, field.value, field.code);
    return setTextDom(field.name, field.value);
  }

  // React vẽ lại là ghi đè `class` → class tô màu của content.js mất ngay. Đánh dấu bằng thuộc tính
  // data-hcc-mark (React không quản) + CSS riêng; màu giống autofill-filled / -default / -not-filled.
  const MARK_ATTR = "data-hcc-mark";
  function injectMarkStyles() {
    if (document.getElementById("hcc-sjs-mark-style")) return;
    const style = document.createElement("style");
    style.id = "hcc-sjs-mark-style";
    const rule = (kind, bg, color) =>
      `[${MARK_ATTR}="${kind}"] .sd-input, [${MARK_ATTR}="${kind}"] fieldset, tr[${MARK_ATTR}="${kind}"] {` +
      ` background-color: ${bg} !important; outline: 2px solid ${color} !important;` +
      " outline-offset: 1px !important; border-radius: 3px !important; }";
    style.textContent = [
      rule("filled", "#e8f5e9", "#4caf50"),
      rule("default", "#fff8e1", "#f9a825"),
      rule("not-filled", "#ffebee", "#e53935"),
    ].join("\n");
    (document.head || document.documentElement).appendChild(style);
  }

  function setMark(el, kind) {
    if (el) el.setAttribute(MARK_ATTR, kind);
  }

  // ENGINE NHẸ (chạy được trên máy quầy cấu hình thấp): biểu mẫu SurveyJS lớn vừa vẽ lại vừa cuộn mượt theo từng
  // ô làm máy yếu đơ → không lướt theo từng ô; điền xong nhảy thẳng tới ô đỏ đầu tiên. Đính: nhảy tới đúng dòng
  // đang tải lên, xong cả lượt về đầu trang. Không cuộn mượt (behavior "auto").
  function followTo(el) {
    try { el?.scrollIntoView?.({ block: "center", behavior: "auto" }); } catch (_) { /* trang đổi DOM — bỏ qua */ }
  }
  function backToTop() {
    try { window.scrollTo({ top: 0, behavior: "auto" }); } catch (_) { /* bỏ qua */ }
  }

  // Dò [data-name] MỘT lần cho cả lượt thay vì quét cả trang + getComputedStyle cho từng ô; trượt thì dò như thường.
  function questionIndex() {
    const index = new Map();
    for (const node of document.querySelectorAll("[data-name]")) {
      const dn = node.getAttribute("data-name") || "";
      for (const key of new Set([dn, dn.replace(/__\d+$/, "")])) {
        const cur = index.get(key);
        if (!cur || (cur.offsetParent === null && node.offsetParent !== null)) index.set(key, node);
      }
    }
    return (name) => {
      const el = index.get(name);
      return el?.isConnected ? el : questionEl(name);
    };
  }

  function markField(field, ok, find = questionEl) {
    setMark(find(field.name), ok ? (field.default ? "default" : "filled") : "not-filled");
  }

  // "UBND xã X" từ tên xã của tài khoản trợ lý ("Xã X" / "Phường X" / "X").
  function kinhGuiFromWard(ward) {
    const text = String(ward || "").replace(/\s+/g, " ").trim();
    if (!text) return "";
    const m = text.match(/^(xã|phường|thị trấn|đặc khu)\s+(.+)$/i);
    return m ? `UBND ${m[1].toLowerCase()} ${m[2]}` : `UBND ${text}`;
  }

  async function fillFormSurveyJs(fields, toolAccount) {
    injectMarkStyles();
    // Ô cc-select "Hình thức nhận kết quả" không thuộc form SurveyJS → chọn riêng sau lượt điền.
    const resultMethods = fields.filter((f) => f.comp === "dvc-result-method");
    fields = fields.filter((f) => f.comp !== "dvc-result-method");
    document.querySelectorAll(`[${MARK_ATTR}]`).forEach((el) => el.removeAttribute(MARK_ATTR));
    // notices: câu báo nguyên văn cho cán bộ (popup hiện trong "Xem chi tiết"), vd ngành cổng không có trong danh mục.
    const result = { filled: 0, notFound: [], errors: [], skipped: [], notices: [] };
    const res = await callMain({ op: "setValues", fields }, 120000);
    const byName = new Map((res.ok ? res.results || [] : []).map((r) => [r.name, r]));
    if (!res.ok) console.warn("[AutoFill-SurveyJS] không đọc được model survey:", res.error);

    const find = questionIndex();
    for (const field of fields) {
      let r = byName.get(field.name) || { ok: false, reason: res.error || "not-found" };
      // Cổng chủ động xoá lại sau khi điền ("cleared-after-set") → không gõ đè qua DOM, tô đỏ cho cán bộ xem.
      const domRetry = !r.ok && r.reason !== "readonly" && r.reason !== "cleared-after-set" && !field.clear &&
        (field.comp === "sjs-dropdown" || (!res.ok && DOM_IF_NO_MODEL.has(field.comp)));
      if (domRetry) r = (await fillDom(field)) ? { ok: true } : r;
      if (Array.isArray(r.missingCodes) && r.missingCodes.length) {
        // Danh mục ngành của cổng ít ngành hơn danh mục cấp 4 của BE: mã không có thì engine để trống dòng đó.
        result.notices.push(`Danh mục ngành của cổng chưa có mã ${r.missingCodes.join(", ")} — dòng ngành đó đang để `
          + "trống, chọn ngành gần nhất có trên cổng.");
      }
      if (r.ok) result.filled++;
      // BE trả ô về trống (giấy không có giá trị): cố ý để trống, tô đỏ cho cán bộ nhập, không tính là trượt.
      else if (r.reason === "readonly" || r.reason === "cleared-by-be") result.skipped.push(field.name);
      else {
        result.notFound.push(field.name);
        console.warn("[AutoFill-SurveyJS] chưa điền", field.name, r.reason);
      }
      if (Array.isArray(r.parts)) r.parts.forEach((part) => markField({ name: part.name }, part.ok, find));
      // Bảng tìm theo tiêu đề cột (thành viên hộ gia đình): tô theo tên câu hỏi thật engine trả về.
      else markField(r.qName ? { ...field, name: r.qName } : field, r.ok, find);
    }

    // Nơi chọn ở thẻ "Chọn cơ quan thực hiện" thắng tài khoản (nộp hộ về xã khác); không qua bước chọn → tài khoản.
    const where = H.chosenAgency ? await H.chosenAgency.placeForPage(location.href, toolAccount) : toolAccount;
    const place = { kinhGui: kinhGuiFromWard(where?.xa), tai: String(where?.tinh || "").trim() };
    if (place.kinhGui || place.tai) {
      const placeRes = await callMain({ op: "fillPlace", place }, 40000);
      for (const r of placeRes.results || []) {
        if (r.ok) result.filled++;
        markField({ name: r.name, default: true }, r.ok, find);
      }
    }

    for (const field of resultMethods) {
      const wrapper = resultMethodWrapper();
      if (wrapper && await ccChoose(wrapper, field.value)) result.filled++;
      else {
        result.notFound.push(field.name);
        console.warn("[AutoFill-SurveyJS] chưa chọn được", field.name, field.value);
      }
    }

    const empty = await callMain({ op: "emptyRequired" }, 20000);
    for (const name of empty.names || []) {
      const el = find(name);
      if (el && !el.getAttribute(MARK_ATTR)) setMark(el, "not-filled");
    }
    // Không lướt theo từng ô → điền xong nhảy thẳng tới ô cần cán bộ xem đầu tiên.
    followTo(document.querySelector(`[${MARK_ATTR}="not-filled"]`));
    return result;
  }

  // Điền đợt 2: ghi lại riêng các ô lớp soát của BE sửa sau lượt điền đầu. Vẫn là engine điền nên tô như ô điền
  // thường; khác lượt đầu ở chỗ không xoá dấu màu đang có và không cuộn trang. Ô MAIN world bỏ qua (cán bộ đã
  // sửa, cổng khoá, không còn trên trang) giữ nguyên dấu cũ.
  async function patchFormSurveyJs(fields) {
    injectMarkStyles();
    fields = fields.filter((f) => f.comp !== "dvc-result-method");
    const result = { filled: 0, skipped: [] };
    const res = await callMain({ op: "patchValues", fields }, 60000);
    if (!res.ok) {
      console.warn("[AutoFill-SurveyJS] không ghi được điền đợt 2:", res.error);
      return result;
    }
    const find = questionIndex();
    const byName = new Map(fields.map((f) => [f.name, f]));
    for (const r of res.results || []) {
      const field = byName.get(r.name) || { name: r.name };
      if (r.ok) result.filled++;
      else result.skipped.push(r.name);
      // Ô địa chỉ gộp: tô từng ô con thật (tên ô gộp của BE không có trên trang).
      if (Array.isArray(r.parts)) r.parts.forEach((part) => markField({ name: part.name }, part.ok, find));
      else if (r.ok || r.reason === "cleared-after-set") markField(field, r.ok, find);
    }
    return result;
  }

  // ---- Ô chọn cc-select của trang nộp (React tự viết, ngoài form SurveyJS, không id/name) ----
  // Khung: .cc-select-wrapper > .cc-select-container > [.cc-select (ô điều khiển), .cc-select-dropdown >
  // (.cc-select-search-wrapper, .cc-select-option-list)]. "Hình thức nhận kết quả" neo theo nhãn; "Chọn trường hợp thực
  // hiện" (cạnh tiêu đề THÀNH PHẦN HỒ SƠ, bản large) neo theo chữ / placeholder trong ô, không thấy thì theo tiêu đề.
  // Danh sách option chỉ dựng khi mở → bấm như người thật rồi lấy phần tử sâu nhất chứa chữ.
  const CC_LOG = "[cc-select]";

  function ccClick(el) {
    for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup", "click"]) {
      try {
        el.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
      } catch (_) { el.click(); return; }
    }
  }

  // Chữ đang hiện ở ô điều khiển (giá trị đã chọn hoặc placeholder), bỏ phần dropdown / ô tìm kiếm.
  function ccSelectedText(wrapper) {
    const label = wrapper?.querySelector(".cc-select-selected-label");
    if (label) return fold(label.getAttribute("title") || label.textContent || "");
    const control = wrapper?.querySelector(".cc-select") || wrapper;
    if (!control) return "";
    const parts = [];
    const walk = (node) => {
      for (const child of node.childNodes) {
        if (child.nodeType === 3) parts.push(child.textContent);
        if (child.nodeType !== 1) continue;
        if (child.matches(".cc-select-dropdown, .cc-select-option-list, .cc-select-search-wrapper")) continue;
        if (child.tagName === "INPUT") {
          if (!child.matches(".cc-select-search-input")) parts.push(child.value || "");
          continue;
        }
        walk(child);
      }
    };
    walk(control);
    return fold(parts.join(" "));
  }

  function resultMethodWrapper() {
    const title = Array.from(document.querySelectorAll("span, label, div, p"))
      .find((el) => !el.children.length && isVisible(el) && fold(el.textContent) === "hinh thuc nhan ket qua");
    let node = title;
    for (let i = 0; node && i < 5; i++) {
      node = node.parentElement;
      const wrapper = node?.querySelector(".cc-select-wrapper");
      if (wrapper) return wrapper;
    }
    return null;
  }

  function executionCaseWrapper() {
    const result = resultMethodWrapper();
    const wrappers = Array.from(document.querySelectorAll(".cc-select-wrapper"))
      .filter((w) => w !== result && isVisible(w));
    // Chữ "trường hợp" có thể chỉ nằm ở placeholder (thuộc tính, không có trong textContent).
    const textOf = (w) => fold([w.textContent, ...Array.from(w.querySelectorAll("[placeholder]"))
      .map((el) => el.getAttribute("placeholder"))].join(" "));
    const byText = wrappers.find((w) => /truong hop/.test(textOf(w)) && !/tra ket qua/.test(textOf(w)));
    if (byText) return byText;
    const title = Array.from(document.querySelectorAll("h1, h2, h3, h4, h5, h6, span, label, div, p"))
      .find((el) => !el.children.length && isVisible(el) && fold(el.textContent) === "thanh phan ho so");
    let node = title;
    for (let i = 0; node && i < 6; i++) {
      node = node.parentElement;
      const near = wrappers.find((w) => node?.contains(w));
      if (near) return near;
    }
    return null;
  }

  function ccOptions(wrapper) {
    const list = wrapper?.querySelector(".cc-select-option-list");
    return list && isVisible(list) ? Array.from(list.children).filter((el) => isVisible(el)) : [];
  }

  function ccOption(wrapper, want, prefer) {
    const has = (el) => fold(el.textContent).includes(want);
    // Ưu tiên option trong danh sách của CHÍNH ô này; không có danh sách thì dò cả trang như trước.
    const items = ccOptions(wrapper).filter(has);
    if (items.length) return (prefer && items.find((el) => fold(el.textContent).includes(prefer))) || items[0];
    const found = Array.from(document.querySelectorAll('[role="option"], li, div, span'))
      .filter((el) => !el.closest(".cc-select-selector") && !el.closest(".cc-select-search-wrapper") && has(el)
        && isVisible(el))
      .filter((el) => !Array.from(el.children).some(has));
    return (prefer && found.find((el) => fold(el.textContent).includes(prefer))) || found[0] || null;
  }

  // Chọn option chứa `label` (đã chọn sẵn thì giữ). `prefer`: nhiều option cùng chứa label thì lấy option có chữ này.
  async function ccChoose(wrapper, label, prefer = "") {
    const want = fold(label);
    const wantPrefer = fold(prefer);
    const chosen = () => !!want && ccSelectedText(wrapper).includes(want);
    const opener = () => wrapper.querySelector(".cc-select-selector") || wrapper.querySelector(".cc-select") || wrapper;
    for (let round = 0; round < 3 && !chosen(); round++) {
      ccClick(opener());
      let option = null;
      for (let i = 0; i < 14 && !option; i++) {
        await sleep(150);
        // Bấm mở mà danh sách chưa hiện (ô bật/tắt hai lần trong một lượt sự kiện) → bấm lại một lần.
        if (i === 4 && !ccOptions(wrapper).length) ccClick(opener());
        option = ccOption(wrapper, want, wantPrefer);
      }
      console.info(CC_LOG, "vòng", round + 1, { want, options: ccOptions(wrapper).length, found: !!option });
      if (option) {
        ccClick(option);
        await sleep(500);
      } else {
        document.activeElement?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
        await sleep(200);
      }
    }
    console.info(CC_LOG, "kết quả", { want, shown: ccSelectedText(wrapper), ok: chosen() });
    return chosen();
  }

  // Có giấy cần dòng của một trường hợp riêng (vd giấy ủy quyền nộp hồ sơ hộ kinh doanh) → chọn trường hợp trước khi
  // đính: cổng dựng lại bảng thành phần theo trường hợp.
  async function chooseExecutionCase(attachments) {
    const item = attachments.find((a) => a.executionCase);
    if (!item) return "";
    const wrapper = executionCaseWrapper();
    if (!wrapper) console.warn(CC_LOG, "không thấy ô Chọn trường hợp thực hiện");
    if (wrapper && await ccChoose(wrapper, item.executionCase, item.executionCasePrefer || "")) {
      await sleep(800);
      return "";
    }
    return `Không chọn được "${item.executionCase}" ở ô Chọn trường hợp thực hiện — chọn tay rồi đính lại giấy ủy quyền.`;
  }

  function uploadRows() {
    return Array.from(document.querySelectorAll("tr"))
      .filter((tr) => isVisible(tr) && tr.querySelector(UPLOAD_BUTTON));
  }

  function findUploadRow(item) {
    const rows = uploadRows();
    const want = fold(item.slotName || item.componentName).slice(0, 40);
    // Có tên dòng mà không khớp thì báo lỗi, không đính nhầm sang dòng cùng số thứ tự — trừ khi BE chỉ dòng dự phòng
    // (dòng chỉ có sau khi chọn trường hợp thực hiện, chọn hỏng thì về dòng dự phòng).
    if (want) {
      const fallback = fold(item.fallbackSlotName || "").slice(0, 40);
      return rows.find((tr) => fold(tr.textContent).includes(want))
        || (fallback ? rows.find((tr) => fold(tr.textContent).includes(fallback)) : null) || null;
    }
    return rows[item.slotIndex || 0] || null;
  }

  // Thông báo nổi của cổng (toast) — để báo đúng lý do khi cổng từ chối tệp.
  function portalToasts() {
    return Array.from(document.querySelectorAll('[role="alert"], [role="status"], [class*="toast" i]'))
      .filter((el) => isVisible(el))
      .map((el) => String(el.textContent || "").replace(/\s+/g, " ").trim())
      .filter(Boolean);
  }

  // Nhớ NỘI DUNG các tệp đã đính trên trang này (theo tab): lượt đính lại bỏ qua tệp cùng nội dung mà tên còn trên
  // dòng, dù tên tệp khác (một tệp tải lên hai lần, bật/tắt đổi tên). Cổng chỉ hiện tên, không cho đọc lại nội dung
  // nên phải tự nhớ; tệp cán bộ đính tay không có trong bộ nhớ → vẫn chỉ nhận theo tên. sessionStorage: đóng tab là
  // mất, không lẫn sang hồ sơ khác (khoá theo URL hồ sơ).
  const ATTACHED_KEY = `hcc_sjs_attached:${location.pathname}${location.search}`;

  function readAttached() {
    try { return JSON.parse(sessionStorage.getItem(ATTACHED_KEY) || "[]"); } catch { return []; }
  }

  function rememberAttached(entry) {
    try {
      sessionStorage.setItem(ATTACHED_KEY, JSON.stringify([...readAttached(), entry].slice(-200)));
    } catch { /* hết chỗ / bị chặn: chỉ mất khả năng nhận trùng theo nội dung */ }
  }

  async function contentHash(file) {
    try {
      const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
      return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
    } catch { return ""; }
  }

  // Nhịp dò tên tệp / trạng thái tải: mỗi lượt dò quét mọi dòng bảng + đọc props React → thưa (400 ms) cho máy yếu.
  const UPLOAD_TICK_MS = 400;

  // Trạng thái tải của tệp mới nhất mang tên `name` (MAIN world đọc props React của dòng tệp), chờ hết
  // pending/uploading. Không đọc được (cổng đổi cấu trúc / bản MAIN cũ) → "unknown": giữ kết quả theo tên tệp.
  async function uploadOutcome(name, ticks) {
    let last = "";
    for (let t = 0; t < ticks; t++) {
      const res = await callMain({ op: "uploadStatus", name }, 3000);
      last = Array.isArray(res?.statuses) ? res.statuses[res.statuses.length - 1] || "" : "";
      if (!last) return "unknown";
      if (last !== "pending" && last !== "uploading") return last;
      await sleep(UPLOAD_TICK_MS);
    }
    console.warn("[AutoFill-SurveyJS] hết hạn chờ trạng thái tải", { file: name, status: last });
    return "timeout";
  }

  async function attachSurveyJsByPlan(payloadFiles, attachments) {
    injectMarkStyles();
    const attachedNames = [];
    const skippedNames = [];
    const errors = [];
    const runStartedAt = Date.now();
    await callMain({ op: "suppressPicker", on: true }, 5000);
    // Dòng tệp tải hỏng (đỏ) hoặc kẹt "đang tải" (không fileId — nộp sẽ thiếu tệp) còn từ lượt trước: tên vẫn hiện
    // nên bị coi là đã đính và bỏ qua → dọn trước.
    await callMain({ op: "removeUploads", statuses: ["error", "pending", "uploading"] }, 30000);
    const caseError = await chooseExecutionCase(attachments);
    if (caseError) errors.push(caseError);
    try {
      for (let i = 0; i < attachments.length; i++) {
        const item = attachments[i];
        const payload = payloadForPlanItem(payloadFiles, item, i);
        if (!payload) { errors.push(`Không tìm thấy file "${item.fileName}".`); continue; }
        const [file] = dataUrlFilesForBatch([{ payload, documentName: item.documentName }]);
        const row = findUploadRow(item);
        const button = row?.querySelector(UPLOAD_BUTTON);
        if (!button) {
          errors.push(`Không tìm thấy dòng đính kèm "${item.slotName || ""}" trên trang.`);
          continue;
        }
        // Bằng chứng thành công = TÊN TỆP hiện thêm trên dòng (cổng tải xong mới hiện); chờ xong mới nạp tệp kế
        // tiếp vào cùng input. React có thể vẽ lại dòng → mỗi lượt dò lại dòng. Cổng có thể rút gọn tên dài →
        // nhận cả phần đầu tên khi nội dung dòng đã đổi.
        const wanted = fold(file.name);
        const head = fold(file.name.replace(/\.[^.]+$/, "")).slice(0, 12);
        const rowText = () => fold((findUploadRow(item) || row).textContent);
        const count = (text, part) => (part ? text.split(part).length - 1 : 0);
        const beforeText = rowText();
        // Đính lại cả lượt: tệp cùng tên, hoặc cùng NỘI DUNG với tệp đã đính mà tên còn trên dòng, thì bỏ qua.
        const hash = await contentHash(file);
        const rowKey = fold(item.slotName || item.componentName || String(item.slotIndex || 0)).slice(0, 40);
        const sameContent = hash && readAttached()
          .find((e) => e.hash === hash && e.row === rowKey && count(beforeText, fold(e.name)) > 0);
        if (count(beforeText, wanted) > 0 || sameContent) {
          skippedNames.push(sameContent ? sameContent.name : file.name);
          setMark(row, "filled");
          continue;
        }
        const before = count(beforeText, wanted);
        const beforeHead = count(beforeText, head);
        const shown = () => {
          const text = rowText();
          return count(text, wanted) > before || (text !== beforeText && count(text, head) > beforeHead);
        };
        followTo(row);
        await sleep(250); // cho trang cuộn tới dòng trước khi bấm "Tải lên file"
        let portalError = "";
        let toastsBefore = new Set();
        // Một lượt: bấm "Tải lên file" của dòng → chờ cổng THẬT SỰ mở input (MAIN world bắt lệnh mở hộp chọn tệp
        // và gắn data-hcc-picker) → nạp MỘT tệp vào input dùng chung (không multiple) → chờ tên tệp hiện trên dòng.
        // Cổng còn bận lượt trước thì bỏ qua cú bấm (không có dấu) → bấm lại ngay, không chờ hết hạn.
        const openPicker = async () => {
          for (let click = 0; click < 2; click++) {
            document.querySelectorAll("input[data-hcc-picker]").forEach((el) => el.removeAttribute("data-hcc-picker"));
            const button = (findUploadRow(item) || row).querySelector(UPLOAD_BUTTON);
            if (!button) return null;
            button.click();
            for (let w = 0; w < 10; w++) {
              await sleep(100);
              const input = document.querySelector('input[type="file"][data-hcc-picker]');
              if (input?.isConnected) return input;
            }
          }
          // Cổng không mở input qua lệnh bắt được → dùng input dùng chung như trước.
          return document.querySelector('input[type="file"][accept*=".zip"]') ||
            document.querySelector('input[type="file"]');
        };
        const attempt = async (ticks) => {
          const input = await openPicker();
          if (!input) return false;
          toastsBefore = new Set(portalToasts());
          if (!setFilesOnInput(input, [file], { allowMultiple: false, assumeConsumed: true })) return false;
          for (let t = 0; t < ticks && !portalError; t++) {
            await sleep(UPLOAD_TICK_MS);
            if (shown()) return true;
            // Lời từ chối dung lượng/định dạng ("Vui lòng chọn tệp nhỏ hơn 2MB!", "…tệp đúng định dạng!") không
            // chứa chữ lỗi nào → phải khớp riêng, không thì chờ hết hạn rồi nạp lại lần hai trong khi cổng đã từ
            // chối ngay.
            portalError = portalToasts()
              .find((msg) => !toastsBefore.has(msg)
                && /loi|that bai|khong|vuot|qua|nho hon \d|dung luong|dinh dang/.test(fold(msg))) || "";
          }
          return false;
        };
        // Tệp đã nạp mà hết hạn vẫn chưa hiện → nạp lại MỘT lần (kiểm lại trước để không đính trùng tệp lên muộn).
        // Hạn = 10s + 5s mỗi MB: tệp nặng đang tải dở mà nạp lại là đính trùng.
        const sizeMb = Math.ceil((file.size || 0) / (1024 * 1024));
        const firstTicks = Math.round(Math.min(60000, 10000 + sizeMb * 5000) / UPLOAD_TICK_MS);
        const startedAt = Date.now();
        let attempts = 1;
        let ok = await attempt(firstTicks);
        if (!ok && !portalError) {
          ok = shown();
          if (!ok) { attempts = 2; ok = await attempt(firstTicks); }
        }
        // Cổng chỉ chạy đúng khi tải TỪNG tệp: nạp chồng lúc tệp trước đang tải thì cổng bỏ qua tệp mới (tệp xong
        // đặt lại dòng đang tải về rỗng) hoặc ghi kết quả tải vào sai chỗ (dòng kẹt "đang tải", không fileId dù
        // server đã nhận — nộp sẽ thiếu tệp). Chờ trạng thái thật của tệp này rồi mới sang tệp kế; kẹt → xoá dòng,
        // nạp lại một lần.
        let outcome = ok ? await uploadOutcome(file.name, firstTicks) : "";
        if (outcome === "timeout") {
          await callMain({ op: "removeUploads", name: file.name, statuses: ["pending", "uploading"] }, 15000);
          attempts++;
          ok = await attempt(firstTicks);
          outcome = ok ? await uploadOutcome(file.name, firstTicks) : "";
        }
        if (outcome === "error" || outcome === "timeout") {
          ok = false;
          if (outcome === "error") {
            // Lý do lấy theo toast cổng hiện khi tải hỏng: chỉ toast nói về dung lượng mới là lỗi dung lượng; "Upload
            // file thất bại" (vd tường lửa cổng chặn — tệp nhỏ cũng bị) không phải, khuyên nén là sai hướng.
            let toast = "";
            for (let w = 0; w < 5 && !toast; w++) {
              toast = portalToasts().find((msg) => !toastsBefore.has(msg)) || "";
              if (!toast) await sleep(200);
            }
            portalError = /\d ?mb|dung luong/.test(fold(toast))
              ? "tệp quá lớn (cổng chỉ nhận tệp dưới 2 MB), nén nhỏ rồi đính lại"
              : "đính kèm file thất bại, đính lại tệp này";
          } else {
            portalError = "cổng không ghi nhận tệp sau khi tải — đính lại tệp này trước khi nộp";
          }
          await callMain({ op: "removeUploads", name: file.name, statuses: ["error", "pending", "uploading"] }, 15000);
        }
        console.info("[AutoFill-SurveyJS] đính kèm", {
          file: file.name, sizeKB: Math.round((file.size || 0) / 1024), ms: Date.now() - startedAt, attempts, ok, outcome,
        });
        if (ok) {
          attachedNames.push(file.name);
          if (hash) rememberAttached({ hash, name: file.name, row: rowKey });
        } else {
          errors.push(`Không đính kèm được "${file.name}"${portalError ? ` (cổng báo: ${portalError})` : ""}.`);
          console.warn("[AutoFill-SurveyJS] đính kèm hụt", { file: file.name, portalError, rowText: rowText().slice(0, 300) });
        }
        const markRow = findUploadRow(item) || row;
        if (markRow.isConnected) setMark(markRow, ok ? "filled" : "not-filled");
      }
      console.info("[AutoFill-SurveyJS] xong lượt đính", { totalMs: Date.now() - runStartedAt, errors: errors.length });
    } finally {
      await callMain({ op: "suppressPicker", on: false }, 5000);
      backToTop();
    }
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
      method: "surveyjs",
      attached: attachedNames.length,
      skipped: skippedNames.length,
      fileNames: attachedNames,
      skippedNames,
    };
  }

  // Đọc giá trị đang hiện của một câu hỏi (ô readonly cổng đổ từ tài khoản): dropdown lấy nhãn, text lấy value.
  function readSurveyJsValue(name) {
    const el = questionEl(name);
    if (!el) return "";
    const label = el.querySelector(".sd-dropdown__value .sv-string-viewer");
    if (label) return String(label.textContent || "").trim();
    const input = el.querySelector("input:not([type=hidden]):not(.sd-dropdown__filter-string-input), textarea");
    return String(input?.value || "").trim();
  }

  H.fillFormSurveyJs = fillFormSurveyJs;
  H.patchFormSurveyJs = patchFormSurveyJs;
  H.attachSurveyJsByPlan = attachSurveyJsByPlan;
  H.readSurveyJsValue = readSurveyJsValue;
})();
