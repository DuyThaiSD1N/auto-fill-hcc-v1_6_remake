// portal-dvc.js — engine cho CỔNG REACT MỚI dichvucong.gov.vn (trang chi tiết thủ tục).
// Nhiệm vụ Bước nâng cấp kết hôn: khối "Chọn cơ quan thực hiện" — chọn Tỉnh/Xã theo
// phiên hội thoại rồi bấm "Đồng ý" để vào kê khai.
//
// DOM của khối (cổng React, class Tailwind đổi theo build nên KHÔNG dùng làm selector):
//   - combobox = button[aria-haspopup="listbox"], giá trị hiện ở span đầu tiên (class truncate)
//   - dropdown mở bằng click (markup options render động — quét rộng [role=option]/li sau khi mở)
//   - radio sr-only (searchType=PROVINCE/commune=WARD) mặc định ĐÚNG → không đụng
//   - submit: button[type=submit] chữ "Đồng ý"
// Selector khớp TEXT fold dấu — không dùng class Tailwind (đổi theo build).
(() => {
  if (window.__TLND_PORTAL_DVC__) return;
  window.__TLND_PORTAL_DVC__ = true;
  const H = window.__TLND__ || (window.__TLND__ = {});

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  // fill-core export helper qua namespace H; giữ fallback cục bộ để portal engine không
  // phụ thuộc một biến global không tồn tại trong isolated content-script scope.
  const nodeText = typeof H.nodeText === "function"
    ? H.nodeText
    : (el) => String(el?.textContent || "").replace(/\s+/g, " ").trim();
  const ownerLog = (stage, detail = {}) => {
    console.log("[TLND-OwnerFill]", stage, {
      href: location.href,
      ...detail,
    });
  };
  const ownerWarn = (stage, detail = {}) => {
    console.warn("[TLND-OwnerFill]", stage, {
      href: location.href,
      ...detail,
    });
  };
  const infoLog = (stage, detail = {}) => {
    console.log("[TLND-InfoModal]", stage, { href: location.href, ...detail });
  };
  const infoWarn = (stage, detail = {}) => {
    console.warn("[TLND-InfoModal]", stage, { href: location.href, ...detail });
  };
  const fold = (s) => String(s || "")
    .replace(/Đ/g, "D").replace(/đ/g, "d")
    .normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/\s+/g, " ").trim().toLowerCase();

  async function waitFor(fn, timeout = 4000, interval = 120) {
    const start = Date.now();
    while (Date.now() - start < timeout) {
      const v = fn();
      if (v) return v;
      await sleep(interval);
    }
    return null;
  }

  function isVisible(el) {
    if (!el) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }

  function leafByText(text, scope = document) {
    const wanted = fold(text).replace(/:$/, "");
    const exact = Array.from(scope.querySelectorAll("h1,h2,h3,h4,p,label,span,div")).filter((el) =>
      !el.children.length && fold(el.textContent).replace(/:$/, "") === wanted);
    // Ưu tiên node hiện; nếu cổng dùng display/measurement lạ thì vẫn lấy node exact trong
    // khối định danh thay vì trả null hoàn toàn.
    return exact.find(isVisible) || exact[0] || null;
  }

  function valueBesideLabel(label, scope = document) {
    const node = leafByText(label, scope);
    if (!node) return "";
    const row = node.parentElement;
    const siblings = Array.from(row?.children || []);
    const index = siblings.indexOf(node);
    for (const candidate of siblings.slice(index + 1)) {
      const value = nodeText(candidate);
      if (value && fold(value) !== fold(label)) return value;
    }
    return "";
  }

  function ownerIdentityScope() {
    const heading = leafByText("Thông tin định danh");
    if (!heading) return null;
    let scope = heading.parentElement;
    for (let i = 0; i < 6 && scope; i++, scope = scope.parentElement) {
      if (leafByText("Họ và tên", scope) && leafByText("Số giấy tờ", scope)) return scope;
    }
    return null;
  }

  function extractOwnerContext() {
    const scope = ownerIdentityScope();
    if (!scope) return null;
    const context = {
      fullName: valueBesideLabel("Họ và tên", scope),
      identityNumber: valueBesideLabel("Số giấy tờ", scope).replace(/\D/g, ""),
      dateOfBirth: valueBesideLabel("Ngày tháng năm sinh", scope),
      gender: valueBesideLabel("Giới tính", scope),
      nationality: valueBesideLabel("Quốc tịch", scope),
      documentType: valueBesideLabel("Loại giấy tờ", scope),
      currentAddress: valueBesideLabel("Địa chỉ chi tiết", scope),
    };
    return (context.fullName || context.identityNumber) ? context : null;
  }

  function ownerFieldSection(field) {
    const sectionLabel = String(field.sectionLabel || "").trim();
    if (!sectionLabel) return { root: document, anchor: null };
    const anchor = leafByText(sectionLabel);
    if (!anchor) return null;
    return { root: anchor.closest("form") || anchor.parentElement || document, anchor };
  }

  function isAfterSectionAnchor(element, anchor) {
    if (!anchor) return true;
    return !!(anchor.compareDocumentPosition(element) & Node.DOCUMENT_POSITION_FOLLOWING);
  }

  function ownerFieldCandidate(section, selector) {
    return Array.from(section.root.querySelectorAll(selector))
      .find((element) => isVisible(element) && isAfterSectionAnchor(element, section.anchor)) || null;
  }

  function normalizedOwnerFieldLabel(value) {
    // Cổng bọc dấu bắt buộc trong <span>*</span>. Bỏ marker ở cuối để label có
    // phần tử con vẫn khớp, nhưng không làm lỏng việc so tên trường.
    return fold(value).replace(/\s*\*+\s*$/, "").replace(/:$/, "").trim();
  }

  function matchesOwnerFieldLabel(element, wanted, section, allowChildren = false) {
    if ((!allowChildren && element.children.length) || !isVisible(element) ||
        !isAfterSectionAnchor(element, section.anchor)) return false;
    const text = normalizedOwnerFieldLabel(element.textContent);
    return text === wanted || text.startsWith(`${wanted} (`);
  }

  function ownerFieldLabel(field, section) {
    const wanted = normalizedOwnerFieldLabel(field.label || "");
    if (!wanted) return null;

    // Ưu tiên <label> thật và cho phép label chứa <span>*</span>. Các node generic
    // vẫn phải là leaf để không bắt nhầm wrapper chứa cả cụm form.
    const label = Array.from(section.root.querySelectorAll("label"))
      .find((element) => matchesOwnerFieldLabel(element, wanted, section, true));
    if (label) return label;
    return Array.from(section.root.querySelectorAll("p,span,div"))
      .find((element) => matchesOwnerFieldLabel(element, wanted, section)) || null;
  }

  function fieldControl(field) {
    const section = ownerFieldSection(field);
    // Field có sectionLabel mà section chưa xuất hiện thì không được fallback ra toàn trang:
    // đặc biệt tránh điền nhầm "Ngày tháng năm sinh" của khối định danh.
    if (!section) return { control: null, scope: null };
    if (field.dataE2e) {
      const byE2e = ownerFieldCandidate(
        section, `[data-e2e="${CSS.escape(String(field.dataE2e))}"]`
      );
      if (byE2e) return { control: byE2e, scope: byE2e.parentElement };
    }
    if (field.name) {
      const named = ownerFieldCandidate(
        section, `[name="${CSS.escape(String(field.name))}"]`
      );
      if (named) return { control: named, scope: named.parentElement };
    }
    const label = ownerFieldLabel(field, section);
    if (!label) return { control: null, scope: null };
    let scope = label.parentElement;
    for (let i = 0; i < 6 && scope; i++, scope = scope.parentElement) {
      const selector = field.comp === "owner-combobox"
        ? 'input[role="combobox"]'
        : "input:not([type=hidden]),textarea";
      const control = Array.from(scope.querySelectorAll(selector)).find((element) =>
        isVisible(element) && isAfterSectionAnchor(element, section.anchor));
      if (control) return { control, scope };
      if (scope === section.root) break;
    }
    return { control: null, scope: null };
  }

  function setReactValue(input, value, blur = true) {
    const text = ownerScalarValue(value);
    if (typeof H.setNativeValue === "function") {
      H.setNativeValue(input, text, { typing: true, commit: blur });
      return;
    }
    const proto = input instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
    if (setter) setter.call(input, text);
    else input.value = text;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    if (blur) input.dispatchEvent(new Event("blur", { bubbles: true }));
  }

  // ── Ô ngày cổng React MỚI (comp "owner-date") ─────────────────────────────────────────
  // Input MASK từng segment (placeholder "dd/MM/yyyy") do React kiểm soát CHẶT: gán .value +
  // bắn input/change đều bị revert về "dd/MM/yyyy" (đã kiểm trực tiếp trên cổng). CHỈ mô phỏng
  // GÕ PHÍM mới ăn — mask tự dựng từng segment trong onKeyDown và KHÔNG chặn event tổng hợp
  // (isTrusted). Ba điều bắt buộc, thiếu cái nào là sai:
  //   1) XOÁ SẠCH trước (End + Backspace nhiều lần) — giá trị cũ làm segment NĂM bị dồn lệch;
  //   2) đưa con trỏ về segment đầu (Home + ArrowLeft) — nếu không, số dồn hết vào segment đang chọn;
  //   3) gõ CÓ ĐỘ TRỄ giữa các phím — React nhảy segment ở lần render kế; gõ đồng bộ thì kẹt 1 segment.
  const DATE_KEYCODE = { ArrowLeft: 37, ArrowRight: 39, Home: 36, End: 35, Backspace: 8, Delete: 46 };
  function dispatchDateKey(input, type, k) {
    const code = DATE_KEYCODE[k] ?? k.charCodeAt(0);
    const ev = new KeyboardEvent(type, {
      bubbles: true, cancelable: true, key: k, code: k.length === 1 ? `Digit${k}` : k,
    });
    // KeyboardEvent constructor bỏ qua keyCode/which → ép qua getter (mask đọc keyCode/which,
    // thiếu thì onKeyDown bỏ luôn phím — đây là lý do bản gõ phím thiếu keyCode trước đó câm).
    Object.defineProperty(ev, "keyCode", { get: () => code });
    Object.defineProperty(ev, "which", { get: () => code });
    input.dispatchEvent(ev);
  }
  async function tapDateKey(input, k, wait) {
    dispatchDateKey(input, "keydown", k);
    if (k.length === 1) dispatchDateKey(input, "keypress", k);
    dispatchDateKey(input, "keyup", k);
    await sleep(wait);
  }
  // Trả về "ddMMyyyy" (8 số) từ giá trị BE gửi ("d/m/yyyy" hoặc ISO "yyyy-m-d"); null nếu không phải ngày.
  function ownerDateDigits(value) {
    const raw = ownerScalarValue(value);
    let m = raw.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
    if (m) return m[1].padStart(2, "0") + m[2].padStart(2, "0") + m[3];
    m = raw.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
    if (m) return m[3].padStart(2, "0") + m[2].padStart(2, "0") + m[1];
    return null;
  }
  async function fillOwnerDate(input, value) {
    // Guard: nếu control là wrapper (vd sau này gắn data-e2e lên div bọc) thì lấy input bên trong.
    if (input && !input.matches?.("input, textarea")) {
      input = input.querySelector?.("input:not([type=hidden])") || input;
    }
    const digits = ownerDateDigits(value);
    if (!digits) { ownerWarn("owner-date:bad-format", { value: ownerScalarValue(value) }); return false; }
    const typeSequence = async () => {
      input.focus();
      try { input.click(); } catch (_) {}
      await sleep(60);
      await tapDateKey(input, "End", 40);                                   // 1) xoá sạch
      for (let i = 0; i < 12; i++) await tapDateKey(input, "Backspace", 30);
      await tapDateKey(input, "Home", 40);                                  // 2) về segment ngày
      for (let i = 0; i < 4; i++) await tapDateKey(input, "ArrowLeft", 20);
      for (const ch of digits) await tapDateKey(input, ch, 55);             // 3) gõ ddMMyyyy
      input.dispatchEvent(new Event("blur", { bubbles: true }));
      await sleep(80);
      return /^\d{2}\/\d{2}\/\d{4}$/.test(String(input.value || "").trim());
    };
    // Thử lại 1 lần: đôi khi lần đầu con trỏ chưa về đúng segment (component vừa mount).
    let ok = await typeSequence();
    if (!ok) ok = await typeSequence();
    ownerLog("owner-date:result", {
      want: `${digits.slice(0, 2)}/${digits.slice(2, 4)}/${digits.slice(4)}`, got: input.value, ok,
    });
    return ok;
  }

  function comboDisplayedValue(scope) {
    const displayed = scope?.querySelector('[class*="singleValue"]');
    return nodeText(displayed);
  }

  function ownerScalarValue(value) {
    if (value && typeof value === "object" && !Array.isArray(value)) {
      return String(value.diaChi || value.dia_chi || value.diachi || "").trim();
    }
    return String(value ?? "").trim();
  }

  function usableOwnerValue(value) {
    const text = ownerScalarValue(value);
    const normalized = fold(text);
    return !!text && normalized !== "[object object]" && normalized !== "dd/mm/yyyy";
  }

  function ownerMarkTarget(control, scope, comp) {
    // scope là wrapper của đúng field (chứa cả label + control) và ổn định qua
    // vòng render React. Parent trực tiếp của input ngày/select có thể bị thay node.
    if (scope?.classList && scope.isConnected) return scope;
    if (comp === "owner-combobox") {
      return control.closest('[class$="-control"]') || control.parentElement?.parentElement || scope || control;
    }
    return control.parentElement || scope || control;
  }

  function markOwner(control, scope, comp, ok) {
    const target = ownerMarkTarget(control, scope, comp);
    const marker = ok ? H.markFilled : H.markUnfilled;
    if (typeof marker === "function") marker(target);
  }

  function markCurrentOwnerField(field, fallbackControl, fallbackScope, ok) {
    // React có thể thay input/wrapper ngay sau input/change/blur. Tìm lại field
    // hiện hành để class màu không bị gắn vào node cũ đã rời DOM.
    const current = fieldControl(field);
    markOwner(
      current.control || fallbackControl,
      current.scope || fallbackScope,
      field.comp,
      ok,
    );
  }

  function reactSelectOptions() {
    const explicit = Array.from(document.querySelectorAll(
      '[role="option"], [id^="react-select-"][id*="-option-"], [class*="-option"]'
    )).filter((el) => isVisible(el));
    const leaves = Array.from(document.querySelectorAll("div,li,button,span"))
      .filter((el) => !el.children.length && isVisible(el) && fold(el.textContent));
    return [...new Set([...explicit, ...leaves])];
  }

  function matchReactSelectOption(target, roots = []) {
    const wanted = fold(target);
    if (roots.length) {
      const leaf = optionCandidates(roots).find((el) => fold(el.textContent) === wanted);
      if (leaf) {
        return leaf.closest(
          '[role="option"], [id^="react-select-"][id*="-option-"], [class*="-option"], li, button'
        ) || leaf;
      }
    }
    const leaf = reactSelectOptions().find((el) => fold(el.textContent) === wanted);
    return leaf?.closest?.(
      '[role="option"], [id^="react-select-"][id*="-option-"], [class*="-option"], li, button'
    ) || leaf || null;
  }

  function visibleReactSelectValues() {
    return reactSelectOptions()
      .map((el) => nodeText(el))
      .filter(Boolean)
      .filter((text, index, all) => all.indexOf(text) === index)
      .slice(0, 8);
  }

  async function openOwnerReactSelect(input, control) {
    const roots = [];
    const observer = new MutationObserver((mutations) => {
      for (const mutation of mutations) {
        for (const node of mutation.addedNodes) {
          if (node.nodeType === 1) roots.push(node);
        }
      }
    });
    observer.observe(document.documentElement, { childList: true, subtree: true });

    // React Select mở menu ở onMouseDown. Chỉ phát đúng thao tác mở, tránh chuỗi click
    // nhiều event làm component toggle mở rồi đóng lại.
    const opener = control.querySelector('[class*="indicatorContainer"]') || control;
    ownerLog("react-select:open", {
      inputId: input.id || "",
      expandedBefore: input.getAttribute("aria-expanded"),
      openerClass: opener.className || "",
    });
    opener.dispatchEvent(new MouseEvent("mousedown", {
      bubbles: true, cancelable: true, view: window, button: 0,
    }));
    await waitFor(() => input.getAttribute("aria-expanded") === "true" || roots.length, 1800, 80);
    await sleep(250);
    observer.disconnect();
    const connected = roots.filter((node) => node.isConnected);
    ownerLog("react-select:opened", {
      inputId: input.id || "",
      expandedAfter: input.getAttribute("aria-expanded"),
      mutationRoots: connected.length,
      visibleValues: visibleReactSelectValues(),
    });
    return connected;
  }

  async function fillOwnerCombobox(input, scope, value) {
    const current = comboDisplayedValue(scope);
    if (usableOwnerValue(current)) {
      ownerLog("react-select:kept", { current });
      return { kept: true };
    }
    const wanted = ownerScalarValue(value);
    if (!wanted) {
      ownerWarn("react-select:missing-value");
      return { missing: true };
    }
    const control = input.closest('[class$="-control"]') || input;
    ownerLog("react-select:start", { wanted, inputId: input.id || "" });

    // React Select không nhận việc gán input.value như một giá trị đã chọn. Phải mở menu,
    // tìm option thật rồi click; menu thường được portal vào cuối body nên không giới hạn scope.
    const roots = await openOwnerReactSelect(input, control);
    const option = await waitFor(() => matchReactSelectOption(wanted, roots), 3000, 100);

    if (!option) {
      const seen = visibleReactSelectValues();
      ownerWarn("react-select:option-not-found", {
        wanted,
        expanded: input.getAttribute("aria-expanded"),
        seen,
      });
      document.body.click();
      return {
        error: `Không thấy lựa chọn "${wanted}"` +
          (seen.length ? `. Danh sách đang có: ${seen.join(" | ")}` : ""),
      };
    }

    try { option.scrollIntoView({ block: "nearest" }); } catch (_) {}
    ownerLog("react-select:option-click", {
      wanted,
      optionText: nodeText(option),
      optionId: option.id || "",
      optionClass: option.className || "",
    });
    option.click();
    const selected = await waitFor(() => {
      const displayed = comboDisplayedValue(scope);
      return usableOwnerValue(displayed) &&
        fold(displayed) === fold(wanted)
        ? displayed : null;
    }, 2500, 100);
    if (selected) {
      ownerLog("react-select:selected", { wanted, selected });
      return { filled: true };
    }
    ownerWarn("react-select:not-committed", {
      wanted,
      displayed: comboDisplayedValue(scope),
      expanded: input.getAttribute("aria-expanded"),
    });
    return { error: `Đã click nhưng React Select chưa nhận "${wanted}"` };
  }

  // Đọc giá trị ĐANG CÓ của các ô chủ hồ sơ để backend hậu kiểm trước khi chuyển bước.
  // Ô không tìm thấy thì VẮNG khỏi kết quả (không trả chuỗi rỗng): backend phân biệt "trang
  // để trống" với "bộ dò không thấy ô" — thấy không chắc thì thà cho qua để chính cổng chặn,
  // còn hơn chặn oan công dân.
  function readOwnerFields(fields) {
    const values = {};
    for (const field of fields || []) {
      const { control, scope } = fieldControl(field);
      if (!control) continue;
      const raw = field.comp === "owner-combobox"
        ? comboDisplayedValue(scope)
        : control.value;
      const key = field.key || field.name || field.label || "";
      if (!key) continue;
      values[key] = {
        value: usableOwnerValue(raw) ? ownerScalarValue(raw) : "",
        // Bắt buộc hay không phải đọc từ CHÍNH trang, không khai cứng ở backend: cùng một ô
        // "Địa chỉ chi tiết" có dấu * ở nhánh tự làm nhưng KHÔNG có ở nhánh ủy quyền.
        required: fieldMarkedRequired(field),
      };
    }
    return values;
  }

  // Trạng thái các ô BẮT BUỘC của trang chủ hồ sơ, đọc THUẦN từ DOM (không cần contract của
  // backend, nên dùng được ngay ở nhịp page_status đầu tiên). Backend lấy đây để quyết định
  // có phải xin giấy tờ ngay tại bước này không: còn ô trống thì quét giấy để tự điền, đủ
  // hết rồi thì khỏi bắt công dân quét lại. Nhánh ủy quyền có thêm 4 ô luôn trống nên tự
  // rơi vào vế "còn thiếu" mà không cần luật riêng.
  function ownerFormRequiredState() {
    const labels = Array.from(document.querySelectorAll("label"))
      .filter((element) => isVisible(element) && /\*/.test(element.textContent || ""));
    let required = 0;
    let missing = 0;
    for (const label of labels) {
      let filled = null;
      let scope = label.parentElement;
      for (let i = 0; i < 6 && scope && filled === null; i++, scope = scope.parentElement) {
        // react-select chỉ dựng singleValue khi ĐÃ chọn; input của nó luôn rỗng nên phải
        // xét trước, nếu không ô "Nơi cấp" đã chọn vẫn bị tính là thiếu.
        const combo = scope.querySelector('[class*="singleValue"]');
        if (combo) { filled = !!nodeText(combo); break; }
        const control = Array.from(scope.querySelectorAll("input:not([type=hidden]),textarea"))
          .find(isVisible);
        if (control) filled = usableOwnerValue(control.value);
      }
      if (filled === null) continue; // không dò ra ô thì không kết luận
      required += 1;
      if (!filled) missing += 1;
    }
    return { required, missing };
  }

  // Cổng bọc dấu sao trong <span class="text-red-500"> *</span> ngay trong <label>.
  function fieldMarkedRequired(field) {
    const section = ownerFieldSection(field);
    const label = section ? ownerFieldLabel(field, section) : null;
    if (!label) return false;
    return /\*/.test(String(label.textContent || ""));
  }

  async function fillOwnerFields(fields) {
    if (typeof H.injectAutofillStyles === "function") H.injectAutofillStyles();
    if (typeof H.clearAutofillMarks === "function") H.clearAutofillMarks();
    let filled = 0;
    let kept = 0;
    const filledLabels = [];
    const keptLabels = [];
    const notFound = [];
    const errors = [];
    ownerLog("fill:start", {
      fields: (fields || []).map((field) => ({
        key: field.key || field.name || field.label || "?",
        comp: field.comp || "",
        hasValue: usableOwnerValue(field.value),
      })),
    });
    for (const field of fields || []) {
      const { control, scope } = fieldControl(field);
      const label = field.label || field.key || field.name || "?";
      if (!control) {
        notFound.push(label);
        ownerWarn("field:control-not-found", {
          label, name: field.name || "", comp: field.comp || "",
        });
        continue;
      }
      ownerLog("field:control-found", {
        label,
        name: field.name || "",
        sectionLabel: field.sectionLabel || "",
        comp: field.comp || "",
        tag: control.tagName,
        id: control.id || "",
      });
      try {
        if (field.comp === "owner-combobox") {
          const result = await fillOwnerCombobox(control, scope, field.value);
          if (result.kept) { kept += 1; keptLabels.push(label); markCurrentOwnerField(field, control, scope, true); }
          else if (result.filled) { filled += 1; filledLabels.push(label); markCurrentOwnerField(field, control, scope, true); }
          else if (result.missing) { notFound.push(label); markCurrentOwnerField(field, control, scope, false); }
          else { errors.push(`${label}: ${result.error}`); markCurrentOwnerField(field, control, scope, false); }
        } else if (usableOwnerValue(control.value) && field.overwrite !== true) {
          kept += 1;
          keptLabels.push(label);
          markCurrentOwnerField(field, control, scope, true);
        } else if (!usableOwnerValue(field.value)) {
          notFound.push(label);
          markCurrentOwnerField(field, control, scope, false);
        } else {
          // Ô ngày (owner-date) là input mask React — setReactValue/bắn event bị revert;
          // phải mô phỏng gõ phím. Field thường vẫn dùng setReactValue như cũ.
          const ok = field.comp === "owner-date"
            ? await fillOwnerDate(control, field.value)
            : (setReactValue(control, field.value), usableOwnerValue(control.value));
          if (ok) {
            filled += 1;
            filledLabels.push(label);
            // Date component cập nhật state sau blur; chờ render xong rồi đánh
            // dấu wrapper mới thay vì parent cũ của input.
            await sleep(80);
            markCurrentOwnerField(field, control, scope, true);
          } else {
            errors.push(`${label}: trang không nhận giá trị`);
            markCurrentOwnerField(field, control, scope, false);
          }
        }
      } catch (error) {
        errors.push(`${label}: ${String(error?.message || error)}`);
        ownerWarn("field:error", { label, error: String(error?.message || error) });
        markCurrentOwnerField(field, control, scope, false);
      }
    }
    const result = { ok: errors.length === 0, filled, kept, filledLabels, keptLabels, notFound, errors };
    ownerLog("fill:done", result);
    return result;
  }

  Object.assign(H, { extractOwnerContext, fillOwnerFields, ownerFormRequiredState });

  // Khối "Chọn cơ quan thực hiện" — tìm theo heading fold text (id/class React đổi theo build).
  function agencyBlock() {
    const heads = Array.from(document.querySelectorAll("div, h3, h4"))
      .filter((el) => fold(el.textContent).startsWith("chon co quan thuc hien") && el.children.length === 0);
    for (const h of heads) {
      let cur = h;
      for (let i = 0; i < 4 && cur; i++) {
        cur = cur.parentElement;
        if (cur && cur.querySelector('button[aria-haspopup="listbox"]')) return cur;
      }
    }
    return null;
  }

  // Khối "Chọn cơ quan thực hiện" của cổng có lúc CHƯA cập nhật tên xã sau sáp nhập (còn "Xã …"
  // trong khi danh mục hiện hành là "Phường …"): gõ tên hiện hành là không ra option nào. CHỈ đổi
  // tên lúc CHỌN cơ quan. Cùng bảng _PORTAL_AGENCY_WARDS của backend (app/locations/catalog.py);
  // BE đã đổi sẵn, bảng này đỡ khi BE đang trỏ tới chưa cập nhật. Hiện trống: cổng đã đổi Hiệp Hòa
  // (Bắc Ninh) sang "Phường Hiệp Hòa".
  const PORTAL_AGENCY_WARDS = {};

  function portalAgencyWard(province, ward) {
    const provinceCore = fold(province).replace(/^(tinh|thanh pho)\s+/, "");
    const aliases = PORTAL_AGENCY_WARDS[provinceCore];
    return (aliases && aliases[fold(ward)]) || ward;
  }

  // Ô Phường/Xã của khối "Chọn cơ quan thực hiện" có xã ra HAI dòng cùng tên và cổng lỗi ở xã đó: chọn thẳng dòng
  // đúng không ăn. Khai các dòng phải bấm LẦN LƯỢT (vị trí trong danh sách, đếm từ 1), khoá theo tỉnh rồi tên xã
  // trần. Cổng gộp còn một dòng thì mỗi lượt lấy dòng đó. Bản sao ở Auto Fill content/agency-select.js (WARD_PICKS).
  const PORTAL_AGENCY_WARD_PICKS = {
    // Phường Bắc Nha Trang: chọn dòng trên rồi chọn lại dòng dưới (10/11/2026).
    "khanh hoa": { "bac nha trang": [1, 2] },
  };

  function portalAgencyWardPicks(province, ward) {
    const provinceCore = fold(province).replace(/^(tinh|thanh pho)\s+/, "");
    const wardCore = fold(ward).replace(/^(phuong|xa|thi tran|dac khu)\s+/, "");
    return PORTAL_AGENCY_WARD_PICKS[provinceCore]?.[wardCore] || [1];
  }

  function comboValue(btn) {
    const span = btn.querySelector("span");
    return span ? span.textContent.trim() : "";
  }

  // Click "như người thật" — React/lib dropdown có thể mở ở mousedown thay vì click.
  function clickLikeUser(el) {
    for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup", "click"]) {
      try {
        el.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
      } catch (_) { el.click(); return; }
    }
  }

  // MARKUP-AGNOSTIC: không đoán cấu trúc dropdown —
  // MutationObserver bắt các node ĐƯỢC THÊM vào DOM sau khi click combobox; option nằm
  // trong đó dù render kiểu gì (portal, sibling, ul/li hay div trần).
  async function openAndCollect(btn, timeout = 3000) {
    const roots = [];
    const obs = new MutationObserver((muts) => {
      for (const m of muts) {
        for (const n of m.addedNodes) if (n.nodeType === 1) roots.push(n);
      }
    });
    obs.observe(document.documentElement, { childList: true, subtree: true });
    clickLikeUser(btn);
    const t0 = Date.now();
    while (Date.now() - t0 < timeout && roots.length === 0) await sleep(120);
    await sleep(300); // cho danh sách render đủ
    obs.disconnect();
    return roots.filter((n) => n.isConnected);
  }

  // Lá có text trong các root vừa xuất hiện = ứng viên option (query TƯƠI mỗi lần gọi —
  // gõ search xong danh sách re-render trong cùng root).
  function optionCandidates(roots) {
    const out = [];
    for (const root of roots) {
      if (!root.isConnected) continue;
      const nodes = [root, ...root.querySelectorAll("*")];
      for (const el of nodes) {
        if (el.children.length === 0 && isVisible(el)) {
          const t = fold(el.textContent);
          if (t.length >= 2 && t.length <= 120) out.push(el);
        }
      }
    }
    return out;
  }

  function matchOption(roots, target, occurrence = 1) {
    const wanted = fold(target);
    const cands = optionCandidates(roots);
    // CHÍNH XÁC → option chứa target → target chứa option ("UBND Phường Song Liễu" / "Song Liễu").
    // Nhiều dòng cùng tên: lấy dòng thứ `occurrence` (PORTAL_AGENCY_WARD_PICKS), ít dòng hơn thì dòng cuối.
    const exact = cands.filter((el) => fold(el.textContent) === wanted);
    let hit = exact[Math.min(occurrence, exact.length) - 1];
    if (!hit) hit = cands.find((el) => fold(el.textContent).includes(wanted));
    if (!hit) hit = cands.find((el) => {
      const t = fold(el.textContent);
      return t.length >= 4 && wanted.includes(t);
    });
    if (!hit) return null;
    // Click vào phần tử "bấm được" gần nhất (option thường là cha của span text).
    return hit.closest('[role="option"], li, button') || hit;
  }

  function typeIntoSearch(roots, target) {
    for (const root of roots) {
      if (!root.isConnected) continue;
      const inp = [root, ...root.querySelectorAll("input")].find(
        (el) => el.tagName === "INPUT" && isVisible(el));
      if (inp) {
        const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
        desc.set.call(inp, target);
        inp.dispatchEvent(new Event("input", { bubbles: true }));
        return true;
      }
    }
    return false;
  }

  // force=true: LUÔN mở dropdown chọn lại dù giá trị hiển thị có vẻ đúng — text trên nút
  // có thể chỉ là giá trị nhớ từ phiên trước, React state chưa init → danh sách xã không nạp.
  async function pickCombo(btn, target, { force = false, timeout = 4000, occurrence = 1 } = {}) {
    if (!target) return { ok: true, skipped: true };
    if (!force && fold(comboValue(btn)) === fold(target)) return { ok: true, kept: true };

    const roots = await openAndCollect(btn);
    let opt = null;
    const t0 = Date.now();
    while (Date.now() - t0 < timeout && !opt) {
      opt = matchOption(roots, target, occurrence);
      if (!opt) await sleep(200);
    }
    if (!opt && typeIntoSearch(roots, target)) {
      const t1 = Date.now();
      while (Date.now() - t1 < 3000 && !opt) {
        await sleep(250);
        opt = matchOption(roots, target, occurrence);
      }
    }
    if (!opt) {
      // Chẩn đoán: liệt kê những gì THẤY trong dropdown để sửa selector từ xa.
      const seen = optionCandidates(roots).slice(0, 10).map((el) => el.textContent.trim()).filter(Boolean);
      document.body.click(); // đóng dropdown cho sạch
      return {
        ok: false,
        error: `Không thấy "${target}". Dropdown hiện ${roots.length} khối, thấy: ` +
               (seen.length ? seen.join(" | ").slice(0, 200) : "(trống)"),
      };
    }
    try { opt.scrollIntoView({ block: "nearest" }); } catch (_) {}
    clickLikeUser(opt);
    // Chờ giá trị combobox đổi (React re-render).
    await waitFor(() => fold(comboValue(btn)).includes(fold(target)), 2000);
    return { ok: true };
  }

  // Cổng bộ ngành (GD&ĐT...): khối cơ quan có toggle "Phường/Xã | Sở" — CHỈ cần chuyển
  // sang "Sở", KHÔNG chọn sở cụ thể trong combo. Bấm Đồng ý xong danh sách dịch vụ công
  // hiện ra và nút "Nộp trực tuyến" ĐẦU TIÊN (mặc định là Sở chuyên ngành của thủ tục)
  // được bấm ở clickNopTrucTuyen như luồng chung.
  async function switchToSoToggle(block) {
    const target = Array.from(block.querySelectorAll("label, button, span, div"))
      .find((el) => el.children.length === 0 && isVisible(el) && fold(el.textContent) === "so");
    if (!target) return { error: 'Không thấy lựa chọn "Sở" trong khối chọn cơ quan.' };
    clickLikeUser(target.closest("label, button") || target);
    await sleep(700); // React nạp lại khối theo loại cơ quan vừa chọn
    return { ok: true };
  }

  // Ô chọn của khối cơ quan, dò TƯƠI theo thứ tự: chọn rồi thì cổng thay <button> bằng <input value> kèm nút x
  // (Auto Fill content/agency-select.js đã gặp) → giữ node cũ là cầm rác.
  const AGENCY_COMBO = 'button[aria-haspopup="listbox"], input:not([type="radio"]):not([type="checkbox"])';
  const agencyCombos = (scope) => Array.from(scope.querySelectorAll(AGENCY_COMBO)).filter(isVisible);
  const agencyComboValue = (el) => (!el ? "" : el.tagName === "INPUT" ? String(el.value || "").trim() : comboValue(el));

  // Nút x của ô đã có giá trị: khung NHỎ NHẤT chỉ chứa đúng ô này — leo quá là vớ nút x của ô Tỉnh bên cạnh.
  function agencyClearButton(control, block) {
    let node = control?.parentElement || null;
    for (let depth = 0; node && node !== block && depth < 4; depth += 1) {
      if (agencyCombos(node).length > 1) break;
      const clear = Array.from(node.querySelectorAll('button, [role="button"]'))
        .find((el) => el !== control && isVisible(el) && el.getAttribute("aria-haspopup") !== "listbox");
      if (clear) return clear;
      node = node.parentElement;
    }
    return null;
  }

  // Gạt "Sở" xong cổng điền sẵn Sở ĐẦU danh sách ở ô thứ hai. BE gửi soAgency (agencySoByProvince, vd Đà Nẵng
  // 2.000591 → "Chi cục An toàn thực phẩm thành phố") thì chọn lại đúng cơ quan đó, khớp theo CHỨA chuỗi vì nhãn
  // cổng dài hơn (thêm tên tỉnh). Không khớp thì báo lỗi, KHÔNG để Sở điền sẵn đi tiếp (nộp nhầm cơ quan).
  async function pickSoAgency(block, target) {
    const wanted = fold(target);
    const control = () => agencyCombos(block)[1] || null;
    const done = () => fold(agencyComboValue(control())).includes(wanted);
    const placeholder = () => /^[-\s]*(chon|$)/.test(fold(agencyComboValue(control())));
    let roots = [];
    const find = () => optionCandidates(roots).find((el) => fold(el.textContent).includes(wanted)) || null;

    // Cổng nạp danh sách Sở rồi mới điền sẵn option đầu: chọn trước nhịp đó là bị nó đè lại.
    await waitFor(() => control() && !placeholder(), 4000);
    if (!control()) return { error: "Không thấy ô chọn Sở sau khi tích Sở." };
    if (done()) return { ok: true, kept: true };

    roots = await openAndCollect(control(), 1500);
    let opt = await waitFor(find, 1200);
    if (!opt && control()?.tagName === "INPUT") {
      // Bấm vào ô đã có giá trị không ra danh sách đủ → bấm x cho ô về dạng nút chọn rồi mở lại.
      const clear = agencyClearButton(control(), block);
      if (clear) {
        document.body.click();
        clickLikeUser(clear);
        await waitFor(placeholder, 3000);
        if (control()) roots = await openAndCollect(control());
        opt = await waitFor(find, 1500);
      }
    }
    if (!opt && typeIntoSearch(roots, target)) opt = await waitFor(find, 3000, 250);
    if (!opt) {
      const seen = optionCandidates(roots).slice(0, 10).map((el) => el.textContent.trim()).filter(Boolean);
      document.body.click(); // đóng dropdown cho sạch
      return { error: `Không thấy "${target}" trong danh sách Sở. Thấy: ${seen.join(" | ").slice(0, 200) || "(trống)"}` };
    }
    const clickable = opt.closest('[role="option"], li, button') || opt;
    try { clickable.scrollIntoView({ block: "nearest" }); } catch (_) {}
    clickLikeUser(clickable);
    if (!await waitFor(done, 3000)) return { error: `Đã bấm "${target}" nhưng ô Sở chưa đổi.` };
    return { ok: true };
  }

  // Sau "Đồng ý" trang hiện danh sách cơ quan/dịch vụ → tự bấm luôn "Nộp trực tuyến",
  // không dừng giữa chừng bắt người dân bấm.
  async function clickNopTrucTuyen() {
    const btn = await waitFor(() => {
      const cands = Array.from(document.querySelectorAll("button, a"))
        .filter((b) => isVisible(b) && fold(b.textContent).includes("nop truc tuyen"));
      return cands[0] || null;
    }, 7000);
    if (!btn) return false;
    try { btn.scrollIntoView({ block: "center" }); } catch (_) {}
    clickLikeUser(btn);
    return true;
  }

  // ── Chọn ĐÚNG thẻ kết quả theo chữ (agencyCardIncludes) ──
  // Có thủ tục do CẢ Sở lẫn UBND xã tiếp nhận: trang kết quả ra nhiều thẻ, thẻ đầu là cấp Sở.
  // Cách dò thẻ lấy từ Auto Fill (content/agency-select.js::submitCard), nơi đã chạy thật.
  const nopTrucTuyenButtons = (scope) =>
    Array.from((scope || document).querySelectorAll("button, a"))
      .filter((b) => isVisible(b) && fold(b.textContent).includes("nop truc tuyen"));

  // Thẻ bao quanh một nút: ancestor LỚN NHẤT vẫn chỉ chứa đúng nút đó. Leo thêm một bậc là ôm
  // luôn nút của thẻ bên cạnh → đọc nhầm cơ quan của thẻ khác.
  function resultCard(button) {
    let node = button?.parentElement || null;
    let card = null;
    for (let depth = 0; node && depth < 8; depth += 1) {
      if (nopTrucTuyenButtons(node).length !== 1) break;
      card = node;
      node = node.parentElement;
    }
    return card;
  }

  // Nút "Sau" (title="Trang sau") của phân trang danh sách kết quả — chỉ lấy khi còn bấm được (trang cuối thì cổng
  // để disabled).
  const nextResultPageButton = () => Array.from(document.querySelectorAll("button, a"))
    .find((b) => isVisible(b) && !b.disabled && b.getAttribute?.("aria-disabled") !== "true"
      && (b.getAttribute?.("title") === "Trang sau" || fold(b.textContent) === "sau")) || null;
  const resultPageSignature = () => nopTrucTuyenButtons().map((b) => fold(resultCard(b)?.textContent)).join("|");

  // Trang kết quả có thể chia nhiều trang (vd Sở NN&MT Quảng Trị: 19 thẻ, 10 thẻ/trang) → trang này không có thẻ cần
  // bấm thì bấm "Sau" sang trang kế rồi dò tiếp, tối đa RESULT_PAGE_LIMIT trang.
  const RESULT_PAGE_LIMIT = 6;

  async function clickNopTrucTuyenByCard(cardIncludes) {
    const want = fold(cardIncludes);
    let seen = 0;
    for (let page = 1; page <= RESULT_PAGE_LIMIT; page += 1) {
      const first = await waitFor(() => nopTrucTuyenButtons()[0] || null, 7000);
      if (!first) return { error: 'Không thấy nút "Nộp trực tuyến" nào sau khi bấm Đồng ý.' };
      // Danh sách kết quả React vẽ DẦN → đợi số thẻ đứng yên rồi mới chốt; chọn sớm là chọn trên
      // danh sách chưa đủ.
      let count = nopTrucTuyenButtons().length;
      for (let round = 0; round < 5; round += 1) {
        await sleep(400);
        const now = nopTrucTuyenButtons().length;
        if (now === count) break;
        count = now;
      }
      const all = nopTrucTuyenButtons();
      seen += all.length;
      const btn = all.find((b) => fold(resultCard(b)?.textContent).includes(want));
      if (btn) {
        try { btn.scrollIntoView({ block: "center" }); } catch (_) {}
        clickLikeUser(btn);
        return { ok: true, cards: all.length, page };
      }
      const next = nextResultPageButton();
      if (!next) break;
      const before = resultPageSignature();
      try { next.scrollIntoView({ block: "center" }); } catch (_) {}
      clickLikeUser(next);
      // Chờ cổng vẽ danh sách trang mới (thẻ khác trang cũ) rồi mới dò.
      if (!await waitFor(() => nopTrucTuyenButtons().length && resultPageSignature() !== before, 7000)) break;
    }
    // KHÔNG lùi về thẻ đầu khi không khớp: thẻ đầu chính là thẻ sai (cấp Sở), bấm nó là nộp
    // nhầm cơ quan mà không ai hay. Dừng lại để công dân bấm đúng thẻ.
    return {
      error: `Không thấy thẻ có dòng "${cardIncludes}" trong ${seen} thẻ kết quả.`,
      code: "card_not_found",
    };
  }

  // Thủ tục "nộp thẳng" (BE agencyDirectSubmit — cùng cờ directSubmit của Auto Fill, vd 1.001194 Bộ Công an cấp tỉnh):
  // KHÔNG chọn Tỉnh/Xã, bấm luôn "Nộp hồ sơ" của khối rồi "Nộp trực tuyến" ở danh sách hiện ra (Auto Fill
  // content/agency-select.js::directSubmitStage đã chạy luồng này).
  async function directSubmit(block) {
    const SUBMIT_LABELS = ["nop ho so", "dong y"];
    const submit = Array.from(block.querySelectorAll('button[type="submit"], button'))
      .find((b) => isVisible(b) && SUBMIT_LABELS.includes(fold(b.textContent)) && !b.disabled);
    if (!submit) return { error: 'Không thấy nút "Nộp hồ sơ" trong khối chọn cơ quan.' };
    const submitLabel = submit.textContent.trim();
    clickLikeUser(submit);
    await sleep(500);
    if (!await clickNopTrucTuyen()) return { error: 'Không thấy nút "Nộp trực tuyến" sau khi bấm Nộp hồ sơ.' };
    return { ok: true, direct: true, submit: submitLabel, nop_truc_tuyen: true };
  }

  async function selectAgency({ province, ward, soMode = false, soAgency = "", cardIncludes = "", direct = false }) {
    const block = await waitFor(agencyBlock, 6000);
    if (!block) return { error: 'Không thấy khối "Chọn cơ quan thực hiện" trên trang.' };
    if (direct) return directSubmit(block);

    const combos = Array.from(block.querySelectorAll('button[aria-haspopup="listbox"]'));
    if (combos.length < 2) return { error: `Chỉ thấy ${combos.length}/2 ô chọn tỉnh/xã.` };

    // TỈNH chọn chủ động TRƯỚC (force) → React nạp danh sách xã theo tỉnh.
    const provRes = await pickCombo(combos[0], province, { force: true });
    if (!provRes.ok) return { error: `Tỉnh: ${provRes.error}` };
    await sleep(800); // chờ danh sách xã nạp theo tỉnh vừa chọn

    if (soMode) {
      // Cổng bộ ngành: chỉ chuyển toggle "Sở" rồi Đồng ý — KHÔNG chọn sở trong combo
      // (kết quả đầu tiên của danh sách sau Đồng ý mới là Sở chuyên ngành cần nộp).
      const toggle = await switchToSoToggle(block);
      if (toggle.error) return toggle;
      // Riêng tỉnh BE gửi soAgency: chọn lại đúng cơ quan đó thay cho Sở cổng điền sẵn.
      const so = soAgency ? await pickSoAgency(block, soAgency) : null;
      if (so?.error) return so;
    } else {
      // XÃ: danh sách nạp async → chờ dài hơn. ward RỖNG thì pickCombo tự bỏ qua
      // (thủ tục bộ ngành chỉ cần tỉnh).
      // Xã cổng lỗi (PORTAL_AGENCY_WARD_PICKS) bấm lần lượt từng dòng, vd Bắc Nha Trang: dòng trên rồi dòng dưới.
      const picks = portalAgencyWardPicks(province, ward);
      for (let step = 0; step < picks.length; step += 1) {
        // Chọn rồi thì cổng thay <button> bằng <input> → lượt sau dò lại ô, combos[1] cũ đã thành rác.
        const wardCombo = step === 0 ? combos[1] : agencyCombos(block)[1];
        if (!wardCombo) return { error: "Xã: không thấy ô Phường/Xã để chọn lại." };
        const wardRes = await pickCombo(wardCombo, portalAgencyWard(province, ward),
          { force: true, timeout: 8000, occurrence: picks[step] });
        if (!wardRes.ok) return { error: `Xã: ${wardRes.error}` };
        if (step < picks.length - 1) await sleep(600); // chờ cổng nhận lựa chọn rồi mới mở lại
      }
    }

    // Nút chốt trong block: "Đồng ý" (chưa đăng nhập) HOẶC "Nộp hồ sơ" (đã đăng nhập).
    // Khớp text fold, không tin class.
    const SUBMIT_LABELS = ["dong y", "nop ho so", "nop truc tuyen"];
    const submit = Array.from(block.querySelectorAll('button[type="submit"], button'))
      .find((b) => SUBMIT_LABELS.some((k) => fold(b.textContent).includes(k)));
    if (!submit) {
      const seen = Array.from(block.querySelectorAll("button"))
        .map((b) => b.textContent.trim()).filter(Boolean).slice(0, 6);
      return { error: `Không thấy nút nộp (Đồng ý / Nộp hồ sơ). Nút trong khối: ${seen.join(" | ") || "(trống)"}` };
    }
    const submitLabel = submit.textContent.trim();
    clickLikeUser(submit);
    await sleep(500);

    // Trình tự trên cổng: "Nộp hồ sơ"/"Đồng ý" trong khối → danh sách cơ quan
    // hiện ra kèm nút "Nộp trực tuyến" RIÊNG → phải bấm nốt. Chỉ bỏ qua khi nút vừa bấm
    // đã chính là "Nộp trực tuyến".
    if (cardIncludes && !fold(submitLabel).includes("nop truc tuyen")) {
      const picked = await clickNopTrucTuyenByCard(cardIncludes);
      if (picked.error) return picked;
      return { ok: true, province: comboValue(combos[0]), ward: comboValue(combos[1]),
               submit: submitLabel, nop_truc_tuyen: true, cards: picked.cards };
    }
    const submitted = fold(submitLabel).includes("nop truc tuyen") ? true : await clickNopTrucTuyen();
    return { ok: true, province: comboValue(combos[0]), ward: comboValue(combos[1]),
             submit: submitLabel, nop_truc_tuyen: submitted };
  }

  // Message riêng — chỉ frame có khối cơ quan mới trả lời (all_frames: im lặng nếu không match).
  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "selectAgency") return;
    if (!agencyBlock()) return; // frame không chứa khối → để frame đúng trả lời
    selectAgency({
      province: msg.province || "",
      ward: msg.ward || "",
      soMode: msg.soMode === true,
      soAgency: msg.soAgency || "",
      cardIncludes: msg.cardIncludes || "",
      direct: msg.direct === true,
    })
      .then(sendResponse)
      .catch((e) => sendResponse({ error: String(e?.message || e) }));
    return true; // async
  });

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "getOwnerContext") return;
    const ownerContext = extractOwnerContext();
    if (!ownerContext) return; // frame không có khối định danh → để frame đúng trả lời
    sendResponse({ ok: true, ownerContext });
  });

  // ── Bước Thông tin nhận kết quả: gạt công tắc "cách nhận kết quả" ──
  // Cổng dựng ba công tắc Radix (role="switch", data-state="checked|unchecked"), CẢ BA tắt khi
  // vào bước. Khớp theo NHÃN đã fold dấu chứ không theo id: id kiểu ":r91:-form-item" do React
  // sinh lại mỗi lần render. Là switch chứ không phải radio → bật cái mới KHÔNG tự tắt cái cũ,
  // phải tự tắt.
  // HÀNG của một công tắc = tổ tiên gần nhất còn chứa ĐÚNG MỘT công tắc. Leo theo số cấp cố
  // định là sai: ba hàng nằm chung một div bọc, leo tới đó thì text chứa cả ba nhãn nên công
  // tắc ĐẦU TIÊN khớp với mọi nhãn — gạt xong lại bị chính vòng "tắt cái khác" tắt đi.
  function resultSwitchRow(sw) {
    let row = sw;
    let scope = sw.parentElement;
    for (let i = 0; i < 5 && scope; i++) {
      if (scope.querySelectorAll('button[role="switch"]').length > 1) break;
      row = scope;
      scope = scope.parentElement;
    }
    return row;
  }

  function resultSwitchByLabel(label) {
    const wanted = fold(label);
    if (!wanted) return null;
    for (const sw of document.querySelectorAll('button[role="switch"]')) {
      if (!isVisible(sw)) continue;
      if (fold(resultSwitchRow(sw).textContent).includes(wanted)) return sw;
    }
    return null;
  }

  const resultSwitchOn = (sw) => sw?.getAttribute("data-state") === "checked"
    || sw?.getAttribute("aria-checked") === "true";

  async function setResultSwitch(sw, on) {
    if (!sw || resultSwitchOn(sw) === on) return true;
    try { sw.scrollIntoView({ block: "center" }); } catch (_) { /* ignore */ }
    clickLikeUser(sw);
    return !!await waitFor(() => resultSwitchOn(sw) === on, 2500);
  }

  // Ô bắt buộc còn trống trong khối vừa hiện ra sau khi bật công tắc. Đọc dấu * của CHÍNH cổng,
  // không khai cứng danh sách: mỗi cách nhận kết quả mở một bộ ô khác nhau và cổng còn đổi.
  function missingResultFields() {
    const missing = [];
    for (const label of document.querySelectorAll("label")) {
      if (!isVisible(label) || !/\*/.test(String(label.textContent || ""))) continue;
      const ten = String(label.textContent || "").replace(/\*/g, "").replace(/\s+/g, " ").trim();
      if (!ten) continue;
      const box = label.closest("div");
      const control = box?.querySelector("input, textarea, button[role='combobox'], [aria-haspopup='listbox']");
      if (!control) continue;
      const daCo = control.tagName === "INPUT" || control.tagName === "TEXTAREA"
        ? String(control.value || "").trim()
        // Combobox chưa chọn hiển thị chữ mờ "Chọn…"/"Nhập hoặc chọn" — coi như trống.
        : String(control.textContent || "").trim().replace(/^(chọn|nhập).*/i, "");
      if (!daCo && !missing.includes(ten)) missing.push(ten);
    }
    return missing.slice(0, 5);
  }

  async function selectResultMethod({ label, allLabels, needsInput, onlyIfUnset = false }) {
    const target = resultSwitchByLabel(label);
    if (!target) return { ok: false, error: "Không thấy công tắc trên trang." };
    // Khung hồ sơ phụ gọi lại mỗi lần công dân quay về tab: đã có công tắc nào bật (công dân tự
    // chọn, hoặc lượt trước đã gạt) thì KHÔNG đụng — gạt tiếp là tắt mất lựa chọn của công dân.
    if (onlyIfUnset) {
      const dangBat = [label, ...(allLabels || [])].find((ten) => {
        const sw = resultSwitchByLabel(ten);
        return sw && resultSwitchOn(sw);
      });
      if (dangBat) return { ok: true, skipped: true, current: dangBat, missing: [] };
    }
    if (!await setResultSwitch(target, true)) {
      return { ok: false, error: "Gạt công tắc mà trang không đổi trạng thái." };
    }
    for (const khac of (allLabels || [])) {
      if (fold(khac) === fold(label)) continue;
      const sw = resultSwitchByLabel(khac);
      if (sw && resultSwitchOn(sw)) await setResultSwitch(sw, false);
    }
    // Chỉ soi ô trống cho cách thật sự đòi thêm thông tin (bưu chính). Quét cả trang cho cách
    // không đòi gì là mời gọi báo nhầm ô bắt buộc của khối khác trên cùng trang.
    if (!needsInput) return { ok: true, missing: [] };
    await sleep(600); // React dựng khối ô phụ của cách vừa chọn
    return { ok: true, missing: missingResultFields() };
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "selectResultMethod") return;
    // Frame không có công tắc nào thì IM để frame đúng trả lời (content script chạy mọi frame).
    if (!resultSwitchByLabel(msg.label)) return;
    selectResultMethod(msg)
      .then(sendResponse)
      .catch((e) => sendResponse({ ok: false, error: String(e?.message || e) }));
    return true; // async
  });

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "readOwnerFields") return;
    const values = readOwnerFields(Array.isArray(msg.fields) ? msg.fields : []);
    // Frame không có ô nào thì im để frame đúng trả lời (content script chạy ở mọi frame).
    if (!Object.keys(values).length) return;
    sendResponse({ ok: true, values });
  });

  // Ô "Lưu thông tin mới sửa đổi vào "Thông tin định danh" của tôi." cuối bước chủ hồ sơ: checkbox Radix
  // (button role=checkbox) cạnh nhãn; tick thì cổng mở hộp thoại "Ghi đè thông tin mới sửa đổi vào hồ sơ cá nhân?"
  // (role=alertdialog) — phải bấm "Xác nhận" thì ô mới giữ dấu tick.
  function ownerProfileSaveCheckbox() {
    const label = Array.from(document.querySelectorAll("label"))
      .find((el) => isVisible(el) && fold(el.textContent).startsWith("luu thong tin moi sua doi vao"));
    let scope = label?.parentElement;
    for (let i = 0; i < 4 && scope; i++, scope = scope.parentElement) {
      const box = scope.querySelector('button[role="checkbox"]');
      if (box) return box;
    }
    return null;
  }

  async function saveOwnerProfile() {
    const box = ownerProfileSaveCheckbox();
    if (!box) return { ok: false, error: "không thấy ô Lưu thông tin trên trang" };
    if (box.getAttribute("aria-checked") === "true") return { ok: true, already: true };
    box.click();
    const dialog = await waitFor(() => Array.from(document.querySelectorAll('[role="alertdialog"]'))
      .find((el) => isVisible(el) && fold(el.textContent).includes("ghi de thong tin")), 3000);
    if (dialog) {
      const confirm = Array.from(dialog.querySelectorAll("button"))
        .find((btn) => fold(btn.textContent) === "xac nhan");
      if (!confirm) return { ok: false, error: "hộp thoại không có nút Xác nhận" };
      confirm.click();
    }
    // Cổng lưu NGAY khi bấm Xác nhận: hiện toast "Cập nhật thông tin người dùng thành công" và có thể bỏ dấu tick
    // → toast là tín hiệu chính; ô còn giữ dấu tick (cổng lưu lúc bấm Bước tiếp theo) cũng tính là xong.
    // React có thể dựng lại ô sau khi đóng hộp thoại → dò lại ô mỗi nhịp, không giữ tham chiếu cũ.
    const done = await waitFor(() => {
      if (fold(document.body?.innerText || "").includes("cap nhat thong tin nguoi dung thanh cong")) return "toast";
      const dialogOpen = Array.from(document.querySelectorAll('[role="alertdialog"]')).some(isVisible);
      return !dialogOpen && ownerProfileSaveCheckbox()?.getAttribute("aria-checked") === "true" ? "checked" : null;
    }, 5000);
    return done ? { ok: true, via: done } : { ok: false, error: "cổng chưa báo cập nhật thành công" };
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "saveOwnerProfile") return;
    // Content script chạy ở mọi frame: chỉ frame có ô này trả lời.
    if (!ownerProfileSaveCheckbox()) return;
    saveOwnerProfile()
      .then(sendResponse)
      .catch((e) => sendResponse({ ok: false, error: String(e?.message || e) }));
    return true;
  });

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "fillOwnerFields") return;
    const fields = Array.isArray(msg.fields) ? msg.fields : [];
    // Không phụ thuộc ownerIdentityScope: context có thể fallback từ principal VNeID.
    // Chỉ frame có ít nhất một control thật mới giành quyền phản hồi.
    const matchingFields = fields.filter((field) => fieldControl(field).control);
    if (!matchingFields.length) {
      ownerLog("message:skip-frame", {
        traceId: msg.traceId || "",
        fieldCount: fields.length,
      });
      return;
    }
    ownerLog("message:accepted", {
      traceId: msg.traceId || "",
      fieldCount: fields.length,
      matchingCount: matchingFields.length,
    });
    fillOwnerFields(fields)
      .then((result) => {
        ownerLog("message:response", { traceId: msg.traceId || "", result });
        sendResponse(result);
      })
      .catch((e) => {
        const error = String(e?.message || e);
        ownerWarn("message:error", { traceId: msg.traceId || "", error });
        sendResponse({ error });
      });
    return true;
  });

  function infoSubjectCombobox(dialog) {
    const label = leafByText("Đối tượng thực hiện", dialog);
    if (!label) return null;
    let scope = label.parentElement;
    for (let depth = 0; depth < 5 && scope && scope !== dialog; depth += 1, scope = scope.parentElement) {
      const control = Array.from(scope.querySelectorAll('button[role="combobox"]')).find(isVisible);
      if (control) return control;
    }
    return null;
  }

  function infoSubjectOption(target, portalValue, roots = []) {
    const candidates = [
      ...optionCandidates(roots),
      ...Array.from(document.querySelectorAll(
        '[role="option"], [data-radix-collection-item], [data-value]'
      )).filter(isVisible),
    ];
    const wanted = fold(target);
    const exact = [...new Set(candidates)].find((element) => {
      const value = String(element.getAttribute?.("data-value") || "");
      return (portalValue && value === String(portalValue)) || fold(nodeText(element)) === wanted;
    });
    return exact?.closest?.('[role="option"], [data-radix-collection-item], button, li')
      || exact || null;
  }

  async function selectInfoSubject(dialog, requested) {
    if (!requested?.label) return { kept: true, selected: "" };
    const combobox = infoSubjectCombobox(dialog);
    if (!combobox) throw new Error("Không tìm thấy ô Đối tượng thực hiện");

    const target = String(requested.label || "").trim();
    const current = nodeText(combobox);
    infoLog("subject:start", {
      current,
      target,
      portalValue: requested.portalValue ?? "",
    });
    if (fold(current) === fold(target)) {
      infoLog("subject:kept", { current });
      return { kept: true, selected: current };
    }

    const roots = await openAndCollect(combobox);
    const option = await waitFor(
      () => infoSubjectOption(target, requested.portalValue, roots),
      3000,
      100,
    );
    if (!option) {
      const seen = Array.from(document.querySelectorAll('[role="option"]'))
        .filter(isVisible).map(nodeText).filter(Boolean).slice(0, 8);
      throw new Error(`Không thấy lựa chọn ${target}; danh sách đang có: ${seen.join(" | ") || "(trống)"}`);
    }

    option.scrollIntoView?.({ block: "nearest" });
    clickLikeUser(option);
    const selected = await waitFor(() => {
      const value = nodeText(combobox);
      return fold(value) === fold(target) ? value : "";
    }, 2500, 100);
    if (!selected) throw new Error(`Trang chưa nhận lựa chọn ${target}`);
    infoLog("subject:selected", { selected });
    return { kept: false, selected };
  }

  // Thủ tục nộp ở cấp Sở: modal còn thêm Cấp thực hiện → Thủ tục → Cơ quan thực hiện → Đơn vị
  // tiếp nhận, ô sau chỉ nạp khi ô trước đã chọn. Nhãn có dấu "*" con nên KHÔNG dùng leafByText.
  const INFO_COMBO_SELECTOR = '[role="combobox"], button[aria-haspopup="listbox"]';
  const cleanInfoLabel = (s) => fold(s).replace(/[*:]/g, "").trim();

  function infoFieldLabel(dialog, label) {
    const wanted = cleanInfoLabel(label);
    const hits = Array.from(dialog.querySelectorAll("label,p,span,div")).filter((el) => {
      if (el.querySelector(INFO_COMBO_SELECTOR) || !isVisible(el)) return false;
      const text = cleanInfoLabel(el.textContent);
      return text === wanted || text.startsWith(`${wanted} `);
    });
    // Node sâu nhất = nhãn thật, không phải khối bọc cả ô.
    return hits.find((el) => !hits.some((other) => other !== el && el.contains(other))) || null;
  }

  function infoCombos(dialog) {
    return Array.from(dialog.querySelectorAll(INFO_COMBO_SELECTOR)).filter(isVisible);
  }

  function infoFieldCombobox(dialog, label) {
    const node = infoFieldLabel(dialog, label);
    if (!node) return null;
    // Ô ĐẦU TIÊN đứng sau nhãn — leo lên cha dễ vớ nhầm ô của trường đứng trước.
    return infoCombos(dialog).find((el) =>
      node.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING) || null;
  }

  function infoComboValue(control) {
    return control?.tagName === "INPUT" ? String(control.value || "").trim() : nodeText(control);
  }

  function infoComboEmpty(control) {
    const value = fold(infoComboValue(control));
    return !value || value.startsWith("chon") || value.startsWith("tim kiem");
  }

  function infoOptionNodes(roots) {
    const nodes = [];
    for (const root of roots) {
      if (!root.isConnected) continue;
      nodes.push(...[root, ...root.querySelectorAll('[role="option"], [cmdk-item]')]
        .filter((el) => el.matches?.('[role="option"], [cmdk-item]') && isVisible(el)));
    }
    const options = nodes.length ? nodes : optionCandidates(roots);
    return options.filter((el) => {
      const text = fold(nodeText(el));
      return text && !/^(khong co|khong tim thay|no result|tim kiem|chon )/.test(text);
    });
  }

  async function pickInfoField(control, wanted) {
    const roots = await openAndCollect(control);
    const target = fold(wanted);
    const find = () => infoOptionNodes(roots).find((el) => fold(nodeText(el)).includes(target));
    let option = await waitFor(find, 3000, 150);
    if (!option) {
      if (control.tagName === "INPUT") {
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(control, wanted);
        control.dispatchEvent(new Event("input", { bubbles: true }));
      } else {
        typeIntoSearch(roots, wanted);
      }
      option = await waitFor(find, 3000, 150);
    }
    if (!option) {
      const seen = infoOptionNodes(roots).slice(0, 8).map(nodeText);
      document.body.click();
      throw new Error(`Không thấy "${wanted}"; danh sách đang có: ${seen.join(" | ") || "(trống)"}`);
    }
    option.scrollIntoView?.({ block: "nearest" });
    clickLikeUser(option);
    if (!await waitFor(() => fold(infoComboValue(control)).includes(target), 3000, 120)) {
      throw new Error(`Trang chưa nhận lựa chọn ${wanted}`);
    }
  }

  /**
   * Field KHÔNG nhãn (cổng tỉnh, vd chi nhánh VPĐK Quảng Ninh): dò TỪNG ô tới ô nào có lựa chọn cần tìm. Modal cổng tỉnh
   * có Cấp thực hiện / Tỉnh / Cơ quan thực hiện / Đơn vị tiếp nhận, thứ tự đổi theo thủ tục — tìm theo TÊN thì chỉ đúng
   * một ô chứa nó, không đặt nhầm vào ô khác (cùng cách content/portal-quangninh.js của Auto Fill).
   */
  async function pickInfoAnyCombo(dialog, wanted) {
    const target = fold(wanted);
    const subject = infoSubjectCombobox(dialog);
    for (let index = 0; index < infoCombos(dialog).length; index += 1) {
      const control = infoCombos(dialog)[index];
      if (!control || control === subject) continue;
      if (fold(infoComboValue(control)).includes(target)) return control;
      try {
        await pickInfoField(control, wanted);
        return control;
      } catch (_) {
        await sleep(300); // pickInfoField đã đóng danh sách → thử ô kế
      }
    }
    throw new Error(`Không thấy "${wanted}" ở ô nào của Thông tin chung`);
  }

  async function fillInfoFields(dialog, fields) {
    const chosen = [];
    for (const field of fields) {
      if (!field.label) {
        const control = await pickInfoAnyCombo(dialog, field.value);
        chosen.push(infoComboValue(control));
        await sleep(600); // cổng gọi API nạp ô phụ thuộc (Đơn vị tiếp nhận theo cơ quan)
        continue;
      }
      const control = await waitFor(() => infoFieldCombobox(dialog, field.label), 4000, 150);
      if (!control) throw new Error(`Không tìm thấy ô ${field.label}`);
      const current = infoComboValue(control);
      if (!infoComboEmpty(control) && fold(current).includes(fold(field.value))) continue;
      await pickInfoField(control, field.value);
      chosen.push(`${field.label}: ${infoComboValue(control)}`);
      await sleep(600); // cổng gọi API nạp ô phụ thuộc
    }
    // Ô còn trống (điển hình Đơn vị tiếp nhận): lấy lựa chọn ĐẦU, như cán bộ hay để mặc định.
    // Danh sách rỗng hẳn = ô không áp dụng; có lựa chọn mà chọn không được thì báo lỗi, KHÔNG
    // bấm Xác nhận để khỏi gửi hồ sơ thiếu nơi tiếp nhận.
    const subject = infoSubjectCombobox(dialog);
    for (let index = 0; index < infoCombos(dialog).length; index += 1) {
      const control = infoCombos(dialog)[index];
      if (!control || control === subject || !infoComboEmpty(control)) continue;
      const roots = await openAndCollect(control);
      const option = await waitFor(() => infoOptionNodes(roots)[0], 4000, 200);
      if (!option) {
        document.body.click();
        await sleep(300);
        continue;
      }
      const label = nodeText(option);
      clickLikeUser(option);
      if (!await waitFor(() => !infoComboEmpty(control), 3000, 120)) {
        throw new Error(`Trang chưa nhận lựa chọn ${label}`);
      }
      chosen.push(label);
      await sleep(600);
    }
    infoLog("fields:filled", { chosen });
    return chosen;
  }

  // Cổng Bộ Tư pháp có lúc nạp các ô của modal rất chậm: ô hiện chữ nhưng form chưa ghi nhận giá trị, bấm Xác nhận
  // lúc đó cổng báo "Vui lòng chọn …" và modal đứng nguyên. Chờ các ô có giá trị và đứng yên hai nhịp liền rồi mới bấm.
  const INFO_SETTLE_MS = 8000;
  // Sau khi bấm: chờ modal đóng; cổng còn báo lỗi chọn ô thì chờ thêm rồi bấm lại ngay trong trang (không vòng qua BE).
  const INFO_CLOSE_MS = 15000;
  const infoDialogOpen = (dialog, btn) => dialog.isConnected && isVisible(dialog) && btn.isConnected && isVisible(btn);
  // Dòng lỗi cổng chèn dưới ô ("Vui lòng chọn đơn vị tiếp nhận") — lấy đúng nút chữ lá, không lẫn chữ ô bên cạnh.
  const infoDialogError = (dialog) => {
    const leaf = Array.from(dialog.querySelectorAll("p,span,div,small"))
      .find((el) => !el.children.length && fold(el.textContent).startsWith("vui long") && isVisible(el));
    return leaf ? nodeText(leaf).slice(0, 120) : "";
  };

  async function settleInfoCombos(dialog) {
    const snapshot = () => infoCombos(dialog).map((c) => fold(infoComboValue(c))).join("|");
    const deadline = Date.now() + INFO_SETTLE_MS;
    let prev = null;
    let stableSince = 0;
    while (Date.now() < deadline && dialog.isConnected) {
      const sig = snapshot();
      if (sig !== prev) { prev = sig; stableSince = Date.now(); }
      const stableMs = Date.now() - stableSince;
      const combos = infoCombos(dialog);
      // Đủ ô có giá trị + đứng yên ~0,8 giây → bấm. Còn ô trống (ô không áp dụng) mà mọi ô đã đứng yên ~2 giây thì
      // cũng bấm: chờ tiếp không làm ô đó có giá trị, chỉ làm công dân đợi.
      if (combos.length && !infoDialogError(dialog)
          && (stableMs >= 800 && !combos.some(infoComboEmpty) || stableMs >= 2000)) return true;
      await sleep(200);
    }
    return false;
  }

  async function clickUntilClosed(dialog, btn) {
    const deadline = Date.now() + INFO_CLOSE_MS;
    let clicks = 0;
    while (Date.now() < deadline) {
      if (!infoDialogOpen(dialog, btn)) return { closed: true, clicks };
      const before = infoDialogError(dialog);
      clickLikeUser(btn);
      clicks += 1;
      // Chờ modal đóng; cổng hiện dòng lỗi MỚI (bấm lúc chưa nạp xong) thì thôi chờ, sang nhịp bấm lại luôn.
      await waitFor(() => !infoDialogOpen(dialog, btn) || (infoDialogError(dialog) && infoDialogError(dialog) !== before),
        2500, 150);
      if (!infoDialogOpen(dialog, btn)) return { closed: true, clicks };
      infoLog("confirm:retry", { clicks, error: infoDialogError(dialog) });
      // Dòng lỗi của cổng ở nguyên tới lần bấm sau → không chờ nó tắt, nghỉ một nhịp cho cổng nạp xong rồi bấm lại.
      await sleep(1500);
    }
    return { closed: !infoDialogOpen(dialog, btn), clicks, error: infoDialogError(dialog) };
  }

  // Cổng tỉnh cùng nền có thể không gắn data-e2e → nút "Xác nhận" của dialog tiêu đề "Thông tin chung".
  function infoConfirmButton() {
    const tagged = Array.from(document.querySelectorAll(
      'button[data-e2e="confirm-button-information"]'
    )).find(isVisible);
    if (tagged) return tagged;
    return Array.from(document.querySelectorAll('[role="dialog"]'))
      .filter((d) => isVisible(d) && fold(d.textContent).includes("thong tin chung"))
      .flatMap((d) => Array.from(d.querySelectorAll("button")))
      .find((b) => isVisible(b) && fold(b.textContent) === "xac nhan") || null;
  }

  async function confirmInfoModal(executionSubject, infoFields, fillEmpty = false) {
    const btn = infoConfirmButton();
    if (!btn) return null; // frame không có modal → để frame đúng trả lời
    const dialog = btn.closest('[role="dialog"]');
    if (!dialog || !isVisible(dialog)) throw new Error("Không tìm thấy modal Thông tin chung");
    // Field không nhãn = chọn theo tên ở mọi ô (pickInfoAnyCombo).
    const fields = Array.isArray(infoFields) ? infoFields.filter((f) => f?.value) : [];
    const chosen = (fields.length || fillEmpty) ? await fillInfoFields(dialog, fields) : [];
    const subjectResult = await selectInfoSubject(dialog, executionSubject);
    const settled = await settleInfoCombos(dialog);
    infoLog("confirm:click", { executionSubject: executionSubject || null, subjectResult, chosen, settled });
    const result = await clickUntilClosed(dialog, btn);
    if (!result.closed) {
      throw new Error(`Cổng chưa nhận Xác nhận${result.error ? `: ${result.error}` : ""}`);
    }
    return { ok: true, closed: true, clicks: result.clicks, ...subjectResult, chosen };
  }

  // ── Bảng "Danh sách thủ tục hành chính" của CỔNG TỈNH (provincePortalFlow, port content/portal-quangninh.js) ──
  // Một mã TTHC ra NHIỀU dòng (đồng bằng / "Miền núi, hải đảo"…), mỗi dòng một nút "Nộp hồ sơ".
  const provinceSubmitButtons = () => Array.from(document.querySelectorAll("button, a"))
    .filter((el) => isVisible(el) && fold(el.textContent) === "nop ho so");
  const provinceRowOf = (button) => button?.closest?.("tr") || button?.parentElement || null;

  /**
   * Ưu tiên khớp CHỮ trong dòng (`rowIncludes`: chuỗi, hoặc mảng phải chứa ĐỦ) vì thứ tự bảng đổi theo dữ liệu cổng;
   * không khớp mới rơi về VỊ TRÍ (`rowIndex`, đếm từ 1). Không có rowIndex hoặc bảng thiếu dòng thì KHÔNG bấm: mở nhầm
   * biến thể (đồng bằng thay vì miền núi, "không phải nộp" thay vì "phải nộp nghĩa vụ tài chính") là sai cả hồ sơ.
   */
  async function pickProvinceRow({ rowIncludes = "", rowIndex = 0 } = {}) {
    if (!await waitFor(() => provinceSubmitButtons().length, 12000, 300)) {
      return { ok: false, error: "chưa thấy nút Nộp hồ sơ trên bảng thủ tục" };
    }
    // Bảng render DẦN: chờ số nút đứng yên rồi mới chốt, bấm sớm là trúng dòng khác.
    let count = provinceSubmitButtons().length;
    for (let round = 0; round < 5; round += 1) {
      await sleep(400);
      const now = provinceSubmitButtons().length;
      if (now === count) break;
      count = now;
    }
    const all = provinceSubmitButtons();
    const wanted = (Array.isArray(rowIncludes) ? rowIncludes : [rowIncludes]).map(fold).filter(Boolean);
    let button = null;
    if (wanted.length) {
      button = all.find((b) => {
        const text = fold(provinceRowOf(b)?.textContent);
        return wanted.every((part) => text.includes(part));
      }) || null;
      if (!button) infoWarn("province-row:no-text-match", { rowIncludes, rows: all.length });
    }
    if (!button && rowIndex > 0) {
      if (rowIndex > all.length) {
        return { ok: false, error: `bảng mới có ${all.length} dòng, cần dòng thứ ${rowIndex}` };
      }
      button = all[rowIndex - 1];
    }
    if (!button) return { ok: false, error: "không thấy dòng đúng thủ tục" };
    infoLog("province-row:click", { rowIncludes, rowIndex, rows: all.length });
    button.scrollIntoView?.({ block: "center" });
    clickLikeUser(button);
    return { ok: true, rows: all.length };
  }

  // ── Cổng DVC Bộ Công an: trang thủ tục /bocongan/bothutuc/tthc?...MaTTHC=<mã> (sau "Nộp trực tuyến" của DVCQG) ──
  // Nút: <a href="/bo-cong-an/tiep-nhan-online/chon-truong-hop-ho-so?..." class="btn bca-search-btn">Nộp hồ sơ</a>, port
  // Auto Fill content/agency-select.js::findBcaSubmitButton. Menu đầu trang có "Nộp hồ sơ trực tuyến" — so khớp đúng cả
  // cụm nên không dính. Chỉ bấm khi MaTTHC trên URL trùng mã BE gửi (trang thủ tục khác thì để công dân tự xem).
  function bcaTthcSubmitButton() {
    const nodes = [
      ...document.querySelectorAll("a.bca-search-btn, button.bca-search-btn"),
      ...document.querySelectorAll("a, button"),
    ];
    return nodes
      .filter(isVisible)
      .filter((node) => !node.closest("header, nav, .dvc-header"))
      .find((node) => fold(node.textContent) === "nop ho so") || null;
  }

  async function bcaTthcSubmit({ code = "" } = {}) {
    const params = new URLSearchParams(location.search);
    const onPage = params.get("MaTTHC") || params.get("MaTTHCDP") || "";
    if (!onPage) return { ok: false, error: "trang chưa có mã thủ tục" };
    if (code && onPage !== code) return { ok: false, error: `trang đang mở thủ tục ${onPage}, không phải ${code}` };
    const button = await waitFor(bcaTthcSubmitButton, 12000, 300);
    if (!button) return { ok: false, error: 'không thấy nút "Nộp hồ sơ"' };
    button.scrollIntoView?.({ block: "center" });
    clickLikeUser(button);
    return { ok: true };
  }

  // ── eForm Nth Bộ Công an: trang "xác nhận thông tin nộp" (/tiep-nhan-online/xac-nhan-thong-tin-nop-moi, ảnh 18/11) ──
  // Mã xác nhận (captcha) + ô "Tôi xin chịu trách nhiệm trước pháp luật về lời khai trên" + nút "Nộp hồ sơ". Công dân TỰ
  // nhập mã và tự tích ô (user 18/11); lệnh bcaNthSubmit chỉ soát hai ô đó rồi bấm nút nộp. Cổng hỏi lại "chắc chắn
  // nộp?" thì để công dân tự bấm Đồng ý (như content/bca/field-review.js).
  const BCA_NTH_COMMIT = "chiu trach nhiem truoc phap luat";
  const BCA_NTH_ALERT_SEL = ".modal.in, .modal.show, .jconfirm-box, .toast, .toast-message, .swal2-popup, .bootbox, "
    + ".alert-danger, .noty_body";

  function bcaNthCaptchaInput() {
    const byName = Array.from(document.querySelectorAll(
      'input[name*="captcha" i], input[id*="captcha" i], input[name*="maxacnhan" i], input[id*="maxacnhan" i]',
    )).find(isVisible);
    if (byName) return byName;
    // Theo nhãn "Mã xác nhận (*)": khung gần nhất (≤ 4 tầng) có ô chữ đang hiện.
    const label = Array.from(document.querySelectorAll("label, .control-label, span, div")).find((el) => {
      const text = fold(el.textContent).replace(/[\s(*)]+$/, "");
      return isVisible(el) && text.length < 30 && text.startsWith("ma xac nhan");
    });
    for (let node = label?.parentElement, depth = 0; node && depth < 4; node = node.parentElement, depth += 1) {
      const input = Array.from(node.querySelectorAll('input[type="text"], input:not([type])')).find(isVisible);
      if (input) return input;
    }
    return null;
  }

  // Ô tích chịu trách nhiệm: nhãn của ô, hoặc khung GẦN (≤ 4 tầng, chữ ngắn) chứa câu cam kết — không lấy khung to bao
  // cả trang (ô "Nhận trực tiếp / qua bưu chính" cùng trang sẽ bị nhận nhầm).
  function bcaNthCommitBox() {
    const near = (box) => {
      for (let node = box, depth = 0; node && depth < 4; node = node.parentElement, depth += 1) {
        const text = fold(node.textContent);
        if (text.includes(BCA_NTH_COMMIT)) return text.length < 250;
      }
      return false;
    };
    return Array.from(document.querySelectorAll('input[type="checkbox"]')).find((box) =>
      Array.from(box.labels || []).some((l) => fold(l.textContent).includes(BCA_NTH_COMMIT)) || near(box)) || null;
  }

  // iCheck (cổng Bộ Công an) giữ trạng thái ở cả input lẫn khung bọc .checked.
  const bcaNthTicked = (box) => !!box && (box.checked || !!box.parentElement?.classList?.contains("checked"));

  function bcaNthAlerts() {
    return Array.from(document.querySelectorAll(BCA_NTH_ALERT_SEL)).filter(isVisible).map((el) => {
      const body = el.querySelector(".modal-body, .jconfirm-content, .swal2-html-container, .bootbox-body") || el;
      const buttons = Array.from(el.querySelectorAll("button, a.btn")).filter(isVisible).map((b) => fold(b.textContent));
      return { el, text: String(body.textContent || "").replace(/\s+/g, " ").trim().slice(0, 300), buttons };
    }).filter((a) => a.text);
  }

  const bcaNthIsConfirm = (a) => /\?|chac chan|xac nhan/.test(fold(a.text))
    && a.buttons.some((b) => /^(dong y|xac nhan|co|ok|nop)\b/.test(b));

  async function bcaNthSubmit() {
    const captcha = bcaNthCaptchaInput();
    if (captcha && !String(captcha.value || "").trim()) {
      captcha.scrollIntoView?.({ block: "center" });
      captcha.focus?.();
      return { clicked: false, missing: ["captcha"] };
    }
    const box = bcaNthCommitBox();
    if (box && !bcaNthTicked(box)) {
      box.scrollIntoView?.({ block: "center" });
      return { clicked: false, missing: ["commit"] };
    }
    const button = bcaTthcSubmitButton();
    if (!button) return { clicked: false, missing: [] };
    const before = new Set(bcaNthAlerts().map((a) => a.el));
    button.scrollIntoView?.({ block: "center" });
    await sleep(300);
    button.click();
    let shown = null;
    for (let waited = 0; waited < 3000 && !shown; waited += 250) {
      await sleep(250);
      shown = bcaNthAlerts().find((a) => !before.has(a.el)) || null;
    }
    if (shown && bcaNthIsConfirm(shown)) return { clicked: true, confirm: true };
    return { clicked: true, message: shown && !/thanh cong/.test(fold(shown.text)) ? shown.text : "" };
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "bcaNthSubmit" || window.top !== window) return;
    if (location.hostname !== "dichvucong.bocongan.gov.vn") return;
    bcaNthSubmit()
      .then(sendResponse)
      .catch((error) => sendResponse({ clicked: false, error: String(error?.message || error) }));
    return true;
  });

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "bcaTthcSubmit" || window.top !== window) return;
    if (location.hostname !== "dichvucong.bocongan.gov.vn") return;
    bcaTthcSubmit(msg)
      .then(sendResponse)
      .catch((error) => sendResponse({ ok: false, error: String(error?.message || error) }));
    return true;
  });

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "pickProvinceRow" || window.top !== window) return;
    pickProvinceRow(msg)
      .then(sendResponse)
      .catch((error) => sendResponse({ ok: false, error: String(error?.message || error) }));
    return true;
  });

  // Modal "Thông tin chung" của wizard hồ sơ: chọn Đối tượng thực hiện theo contract
  // backend rồi mới bấm "Xác nhận". data-e2e là hook ổn định hơn class Tailwind động.
  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.action !== "confirmInfoModal") return;
    confirmInfoModal(msg.executionSubject || null, msg.infoFields || null, msg.fillEmpty === true)
      .then((result) => {
        if (result) sendResponse(result);
      })
      .catch((error) => {
        const message = String(error?.message || error);
        infoWarn("confirm:error", {
          executionSubject: msg.executionSubject || null,
          error: message,
        });
        sendResponse({ ok: false, error: message });
      });
    return true;
  });
})();
