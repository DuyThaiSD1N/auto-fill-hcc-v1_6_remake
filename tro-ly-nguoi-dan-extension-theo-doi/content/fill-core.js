// fill-core.js — LÕI ĐIỀN FORM dùng chung, bóc từ auto-fill-hcc-extension/content.js.
// Chứa: helper DOM (sleep/norm/waitFor/setNativeValue), tô màu kết quả điền (xanh/đỏ/vàng),
// alias tên field, engine điền form HTML thường (standard) + dispatcher message "fillFields".
// Các engine nền tảng (fill-legacy / fill-angular / fill-bacninh) NẠP SAU file này và
// destructure helper từ namespace window.__TLND__ → thứ tự trong manifest QUAN TRỌNG.
(() => {
  if (window.__TLND_FILL_CORE__) return; // guard chống nạp trùng
  window.__TLND_FILL_CORE__ = true;

const H = (window.__TLND__ = window.__TLND__ || {});

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// normalize("NFC") BẮT BUỘC: chữ Việt dấu chồng (ô/ế/ầ…) ở option cổng Angular thường render dạng
// tổ hợp (NFD) trong khi value từ BE là dựng sẵn (NFC) → so trần "===" trượt dù nhìn giống hệt
// (vd mat-select IsNuocNgoai). NFC canonical hai bên nên khớp; an toàn cho mọi engine khớp text.
const norm = (s) => (s || "").normalize("NFC").trim().toLowerCase().replace(/\s+/g, " ");

function detectFormKind() {
  // Trang nộp một trang của Cổng DVC quốc gia (SurveyJS trong React) — engine content/fill-surveyjs.js.
  // Câu hỏi SurveyJS không có input[name] nên các nhánh dưới không nhận ra; xét trước để không lẫn.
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
  // Cổng DVC Bộ Công an (jQuery + select2, id = name): form cư trú nhận theo ô họ tên đặc trưng (Thông báo lưu trú:
  // nút thêm người lưu trú; cấp đổi căn cước: ô họ tên người kê khai txtFULLNAME_NDN), không phụ thuộc ô có nằm
  // trong <form> hay không.
  if (location.hostname === "dichvucong.dancuquocgia.gov.vn"
    && (document.getElementById("txtFULLNAME") || document.getElementById("txtFULLNAME_NDN")
      // Trang căn cước khác bộ id người kê khai (cấp căn cước từ đủ 14 tuổi, 18/11/2026: không nhận ra form → trợ lý
      // không biết đang ở bước kê khai): có khối cơ quan Công an tỉnh → xã, hoặc từ 3 ô theo kiểu id txt* / cbo* của cổng.
      || document.getElementById("cboORGTinh")
      || document.querySelectorAll('input[id^="txt"], select[id^="cbo"]').length >= 3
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
  if (ngCount >= 3) return "angular";
  if (legacyCount >= 3) return "legacy";
  if (standardCount >= 3) return "standard";
  return "";
}

function nodeText(el) {
  return String(el?.textContent || "").replace(/\s+/g, " ").trim();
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
    if (dataKey) out.push(dataKey);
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

function readNgReflectValue(attrName) {
  const el = document.querySelector(`[${attrName}]`);
  return el ? String(el.getAttribute(attrName) || "").trim() : "";
}

// Khối "Thông tin người nộp" của trang SurveyJS do cổng đổ từ tài khoản VNeID (ô chỉ đọc).
function readSurveyJsAccountValue(name) {
  return typeof H.readSurveyJsValue === "function" ? H.readSurveyJsValue(name) : "";
}

// eForm Nth cổng DVC Bộ Công an (đăng ký xe, hộ chiếu, trình báo mất hộ chiếu…): Phần I "Họ và tên" / "Mã định danh"
// cổng khoá theo tài khoản VNeID (ô readonly) → mốc chủ tài khoản để BE không điền giấy tờ của người khác (user 20/11/2026,
// Auto Fill đọc cùng hai ô). Chỉ lấy ô KHOÁ: ô cùng tên cổng cho sửa (vd khối người nước ngoài của thị thực) là dữ liệu kê
// khai, không phải tài khoản.
function readBcaAccountValue(name) {
  if (globalThis.location?.hostname !== "dichvucong.bocongan.gov.vn") return "";
  const el = document.querySelector(`input[name="${CSS.escape(name)}"]`);
  if (!el || !(el.readOnly || el.disabled)) return "";
  const value = String(el.value || "").trim();
  return value && !isPlaceholderText(value) ? value : "";
}

function collectFormContext() {
  const checkbox = document.querySelector('input[type="checkbox"][name="data[isOwnerDossierCheck]"]');
  const combinedVariant = detectCombinedBirthFormVariant();
  return {
    applicantFullname:
      readSurveyJsAccountValue("citizenName") ||
      // Lý lịch tư pháp (3.000333) đã chọn "Khai hộ": tài khoản là người được ủy quyền.
      readSurveyJsAccountValue("citizenHoVaTen_NYC_UyQuyen") ||
      // Đăng ký thành lập hộ kinh doanh (1.001612) đã chọn "Người được ủy quyền": tài khoản ở khối người nộp _NYQ.
      readSurveyJsAccountValue("citizenName_NYQ") ||
      readInputLikeValue("data[fullname]") ||
      readNgReflectValue("ng-reflect-fullname") ||
      // Form eform (vd Xác nhận TTHN, Khai tử): người yêu cầu cổng điền sẵn ở HoVaTenC.
      readInputLikeValue(["HoVaTenC", "NYC_HoVaTen"]) ||
      readBacNinhAccountValue("hoTen") ||
      readLizAccountValue(["ten nguoi"]) ||
      readBcaAccountValue("CongDan_tenCongDan"),
    applicantIdentityNumber:
      readSurveyJsAccountValue("citizenIdentity") ||
      // Lý lịch tư pháp (3.000333): số giấy tờ của tài khoản ở khối Cá nhân / Khai hộ.
      readSurveyJsAccountValue("citizenSoGiayTo") ||
      readSurveyJsAccountValue("citizenSoGiayTo_NYC_UyQuyen") ||
      readSurveyJsAccountValue("citizenIdentity_NYQ") ||
      readInputLikeValue("data[identityNumber]") ||
      readNgReflectValue("ng-reflect-identity-number") ||
      readInputLikeValue(["SoDinhDanhC", "SoGiayToDinhDanhC", "NYC_SoGiayToTuyThan"]) ||
      readBacNinhAccountValue("soDinhDanh") ||
      readLizAccountValue(["cmnd", "so dinh danh"]) ||
      readBcaAccountValue("CongDan_soCmnd"),
    ownerFullname: readInputLikeValue("data[ownerFullname]"),
    ownerIdentityNumber: readInputLikeValue("data[ownerIdentityNumber]"),
    ownerDossierChecked: !!checkbox?.checked,
    ...(combinedVariant || {}),
  };
}

// Tờ khai eForm Bộ Tư pháp (vd Xác nhận TTHN): mục I cổng đổ từ VNeID nhưng nhiều ô (ngày sinh,
// dân tộc, nơi cư trú) là mã danh mục/ô tách ngày, nên đọc từ đúng API cổng dùng để nạp dữ liệu đó
// (cùng origin, cookie phiên). CHỈ nhặt các khoá nhân thân làm mốc đối chiếu ở BE; phần còn lại
// (SĐT, cha mẹ, hộ khẩu...) bỏ. API lỗi → đọc các ô mục I đang hiện trên DOM.
const MOJ_EFORM_HOST = "tokhaidientu.moj.gov.vn";
const MOJ_ACCOUNT_TIMEOUT_MS = 3000;
// Mỗi lượt chat đều thu formContext; dữ liệu tài khoản không đổi trong một tờ khai nên chỉ gọi API
// một lần cho mỗi URL, tránh cộng thêm độ trễ mạng vào từng câu trả lời.
const mojAccountCache = new Map();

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
  if (mojAccountCache.has(location.href)) return mojAccountCache.get(location.href);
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
    const account = withoutEmpty({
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
    mojAccountCache.set(location.href, account);
    return account;
  } catch {
    return withoutEmpty(fromDom);
  } finally {
    clearTimeout(timer);
  }
}

function detectCombinedBirthFormVariant() {
  const hasNamedControl = (name) => !!document.querySelector(`[name="${CSS.escape(name)}"]`);
  const birthSignature = ["HoTenKS", "HoTenMeKS", "HoTenChaKS"];
  const recognitionSignature = ["HotenA", "hotenB", "loaiXacNhan"];
  // Đơn xin nhận con nuôi (eForm NCNV5) mở từ dòng 5 bảng Thành phần hồ sơ của thủ tục nuôi con nuôi
  // trong nước — cũng chỉ hiện khi công dân bấm "Khai tờ khai" nên trợ lý cần biết tờ khai đang mở.
  const adoptionSignature = ["HoVaTenCN", "truongHopNhanNuoi"];
  const birthMatches = birthSignature.filter(hasNamedControl);
  const recognitionMatches = recognitionSignature.filter(hasNamedControl);
  const adoptionMatches = adoptionSignature.filter(hasNamedControl);

  let formVariant = "";
  let formSignature = [];
  if (birthMatches.length === birthSignature.length && recognitionMatches.length === 0) {
    formVariant = "birth_registration";
    formSignature = birthMatches;
  } else if (recognitionMatches.length === recognitionSignature.length && birthMatches.length === 0) {
    formVariant = "parent_child_recognition";
    formSignature = recognitionMatches;
  } else if (adoptionMatches.length === adoptionSignature.length
    && birthMatches.length === 0 && recognitionMatches.length === 0) {
    formVariant = "adoption_application";
    formSignature = adoptionMatches;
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

function findStandardCheckbox(names, optionValue = null, root = document) {
  const candidates = standardNameVariants(names);
  const wantedOption = optionValue == null ? "" : String(optionValue);
  for (const n of candidates) {
    const selector = `input[type="checkbox"][name="${CSS.escape(n)}"]`;
    const el = wantedOption
      ? Array.from(root.querySelectorAll(selector)).find((node) => String(node.value) === wantedOption)
      : root.querySelector(selector);
    if (el) return el;
  }
  const wanted = new Set(candidates.map((n) => String(n).toLowerCase()));
  return Array.from(root.querySelectorAll('input[type="checkbox"][name]')).find((node) =>
    wanted.has(String(node.getAttribute("name") || "").toLowerCase()) &&
    (!wantedOption || String(node.value) === wantedOption)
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
// chọn định dạng TRƯỚC rồi mới gõ. Cùng cách với Auto Fill (content.js). DOM SUY (chưa chụp sau khi bấm nút).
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
// người kê khai…). Ô đang có giá trị KHÔNG do trợ lý ghi (cổng lấy từ VNeID / CSDL dân cư, hoặc cán bộ gõ tay) → giữ
// nguyên, không ghi giấy tờ đè lên (user 20/11/2026: SĐT/email Phần I cấp lại căn cước bị thay bằng của người trên giấy).
// Ô trợ lý tự ghi ở lượt trước (data-autofill-value trùng giá trị đang hiện) vẫn ghi lại được khi điền lại.
// Bản copy của auto-fill-hcc-extension/content.js — sửa một bên thì port bên kia.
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

// Chọn ngày trên LỊCH flatpickr như người dùng: mở lịch → gõ năm → chọn tháng → bấm ô ngày. Instance
// `el._flatpickr` do script TRANG gắn nên content script (isolated world) KHÔNG đọc được, còn inline script
// bị CSP cổng chặn; nhưng sự kiện DOM thì tới được listener của flatpickr → flatpickr tự setDate (điền đủ
// ô ẩn + ô hiển thị theo format riêng của form, bắn onChange cho Form.io). Mọi bước flatpickr xử lý đồng bộ.
// Trả false khi không mở được lịch / lịch không có dropdown tháng / ngày bị khoá → để fallback gõ chữ.
// Gõ chữ "11/10/2010" vào ô ngày Form.io (cổng Bộ GD&ĐT) bị đọc kiểu Mỹ (10/11) rồi đổi lại thành 20/10/2011.
function pickFlatpickrCalendarDate(el, dateObj) {
  if (!el || !dateObj) return false;
  const container = el.closest?.(".formio-component-datetime") || el.closest?.(".formio-component") || standardMarkTarget(el);
  const inputs = container ? Array.from(container.querySelectorAll("input")) : [el];
  const visible = inputs.find((n) => n.type !== "hidden" && n.classList.contains("input")) ||
    inputs.find((n) => n.type !== "hidden") || el;
  if (visible.disabled) return false;

  const close = () => document.body?.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
  // Lịch đang mở sẵn (cán bộ vừa bấm vào ô, lịch lượt trước chưa đóng) bị loại khỏi "lịch vừa mở" bên dưới, kể cả
  // khi đó là lịch của chính ô này → rơi xuống gõ chữ, flatpickr xoá lại khi lịch đóng. Đóng hết rồi mới mở.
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

function choiceDisplayText(el) {
  if (!el) return "";
  const span = el.querySelector?.("span");
  const text = span ? span.textContent : el.textContent;
  return String(text || "").replace(/Remove item:.*/i, "").trim();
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

// Dân tộc Bru - Vân Kiều: mỗi cổng ghi một kiểu ("Bru Vân Kiều", "Bru-Vân Kiều", "Bru - Vân Kiều"), giấy tờ có khi chỉ
// ghi "Bru" / "Vân Kiều" → coi là một; ô có gõ lọc thì gõ "Bru". Không gồm nhóm địa phương "Bru Vân Kiều (Bru)".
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

// tinhnhankq/xanhankq: Tỉnh / Phường-xã nhận kết quả của form đăng ký xe cổng DVC Bộ Công an
//   (CongDan__fsTinhNhanKQ → CongDan__fsXaNhanKQ, danh mục xã nạp theo tỉnh). Ghi chú đặt ngoài hàm:
//   tests/moet-so-agency-contract.test.js chỉ dò 1500 ký tự đầu thân hàm.
// quequanmapx: Phường/xã địa chỉ cơ quan của form đăng ký mẫu con dấu cổng DVC Bộ Công an
//   (CongDan__fs_BCAQueQuanMaTinh → CongDan__fs_BCAQueQuanMaPX; ô tỉnh đã khớp "matinh"), xã nạp qua API theo tỉnh.
// quequanmaqh/noiohientaimaqh: Phường/Xã thường trú / tạm trú của form cấp hộ chiếu phổ thông 1.001456 cùng cổng
//   (CongDan__fs_BCAQueQuanMaTinh → _BCAQueQuanMaQH, _BCANoiOHienTaiMaTinh → _BCANoiOHienTaiMaQH).
// bcatinh/bcaxa + tamtru|thuongtru: ba nhóm Tỉnh → Phường/xã của form cấp thị thực 1.001194 cùng cổng
//   (CongDan__fs_BCATinhTamTru → _BCAXaTamTru, _BCATinhThuongTru → _BCAXaThuongTru, _BCATinhTamTruBaoLanh →
//   _BCAXaTamTruBaoLanh) — tên không chứa mẫu nào ở trên.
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
  return /province|district|village|ward|matinh|maphuongxa|maxa|tinhthanhphonopdon|tinhthanhpho|quanhuyen|tinhtp|px1|country_idfld|city_idfld|ward_idfld|street_numberfld|addr[a-z]*ctl|change_owner_type_idfld|diachihoatdong\]\[(tinhthanh|xaphuong)|tinhnhankq|xanhankq|quequanmapx|quequanmaqh|noiohientaimaqh|bca(tinh|xa)(tamtru|thuongtru)/.test(String(name || "").toLowerCase());
}

function isAreaSelectField(f) {
  return f?.comp === "dom-select" && fieldCandidates(f).some(isAreaSelectName);
}

// Đổi Tỉnh xong, ô Phường/Xã con VẪN GIỮ danh sách của tỉnh CŨ tới khi AJAX của cổng về (eForm Nth Lai Châu:
// CongDan_maPhuongXa nạp lại theo #maTinhThanh). Danh sách cũ là select thường đã có option nên bị coi "đã ổn định,
// không có giá trị" → dừng sớm, hụt xã (9/11, 1.115578 "Xã Phong Thổ"). Chụp dấu option của các ô địa bàn khác TRƯỚC
// khi chọn Tỉnh; Tỉnh đổi giá trị thì ô nào còn y nguyên danh sách cũ trong STANDARD_AREA_CASCADE_RELOAD_MS được coi
// là ĐANG NẠP. Cùng cách với Auto Fill (content.js).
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

async function pickChoicesItem(select, value, deadline = 0) {
  const group = standardMarkTarget(select);
  const choices = group?.classList?.contains("choices") ? group : group?.querySelector?.(".choices");
  if (!choices || choices.classList.contains("is-disabled") || choices.getAttribute("aria-disabled") === "true") {
    return false;
  }
  if (standardSelectBudgetLeft(deadline) <= 0) return false;
  const raw = String(value ?? "");
  const current = choices.querySelector(".choices__list--single .choices__item");
  if (current && !isPlaceholderText(choiceDisplayText(current)) && choiceMatches(current, value)) {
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
  if (!target) {
    // Chưa thấy option khớp (có thể cascade con chưa nạp xong) → thử lại ở lượt retry/stabilize sau.
    // Không kết luận "vô vọng" nếu nguồn còn đang tải; deadline RIÊNG của ô chặn việc lặp quá lâu.
    return false;
  }

  if (typeof target.scrollIntoView === "function") target.scrollIntoView({ block: "nearest" });
  const search = choices.querySelector(".choices__input--cloned");
  const isSelected = () => {
    const label = currentChoicesValue(choices);
    return !!label && !isPlaceholderText(label) &&
      choiceMatches({ textContent: label, getAttribute: () => "" }, value);
  };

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
    // Còn danh sách của tỉnh cũ: CHƯA chọn (khớp lỏng trên danh sách cũ là chọn nhầm), chờ thêm lượt trong ngân sách
    // của ô cho tới khi cổng nạp xong danh sách mới.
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

function radioLabelText(radio) {
  if (!radio) return "";
  const explicit = radio.id ? document.querySelector(`label[for="${CSS.escape(radio.id)}"]`) : null;
  const wrapping = radio.closest("label");
  return String(explicit?.textContent || wrapping?.textContent || radio.parentElement?.textContent || "").trim();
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
    // iCheck (cổng DVC Bộ Công an): ô gốc trong suốt, lớp ins.iCheck-helper phủ trên và iCheck chặn click vào ô gốc →
    // bấm lớp phủ để iCheck tự tích, đổi giao diện, bắn sự kiện cho cổng.
    const iCheckHelper = target.parentElement?.querySelector("ins.iCheck-helper");
    (iCheckHelper || label || target).click();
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
    for (let guard = 0; guard < 12 && standardDatagridRows(grid).length <= maxIndex; guard++) {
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

// Field `clear`: BE xoá giá trị cổng đổ sẵn (vd ngày sinh từ tài khoản VNeID khi người nộp theo tờ khai không
// có ngày sinh đầy đủ). Ô vừa xoá là ô TRỐNG nên không mang viền xanh; `markEmpty` → tô đỏ để cán bộ nhập tay.
// Bản copy của auto-fill-hcc-extension/content.js.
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

function markStandardCleared(f, candidates, occurrence, root = document) {
  const el = findStandardInputForField(f, candidates, occurrence, root) || findStandardSelect(candidates, occurrence, root);
  const target = standardMarkTarget(el);
  if (!target?.classList) return;
  target.classList.remove("autofill-filled");
  if (f.markEmpty) target.classList.add("autofill-not-filled");
}

// Field `enableInput`: ô cổng khoá (disabled) theo tài khoản VNeID nhưng người nộp theo tờ khai là người
// khác → bỏ disabled ở MỌI input của component (ô ngày Form.io = input ẩn flatpickr + ô hiển thị) rồi
// mới ghi, để cán bộ còn sửa được khi OCR sai. Bản copy của auto-fill-hcc-extension/content.js.
function enableStandardFieldInputs(f, candidates, occurrence, root = document) {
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

// comp "dom-click": NÚT Form.io mở panel nhập liệu (vd "Thêm phương tiện" của cổng Bộ Xây dựng, thủ tục cấp
// phù hiệu) — phải bấm TRƯỚC các ô trong panel (BE phát field này ngay trước các ô đó). f.buttonKey = key
// component (wrapper .formio-component-<key>); f.waitName = một ô trong panel: đã hiện thì KHÔNG bấm lại (điền
// lần 2 không đóng/mở panel), bấm xong chờ ô đó render rồi mới điền tiếp.
// Nút này là CÔNG TẮC (bấm lần nữa là đóng panel) → mỗi lượt chỉ MỘT cú click, và chỉ bấm lại khi panel
// vẫn chưa mở sau khi chờ đủ. Nút trong khối Thẩm định render trễ → chờ nút xuất hiện + hết disabled.
// Không có waitName (vd nút "Thêm" đưa xe trong panel vào danh sách, BE phát SAU các ô panel) → bấm một lần.
// f.skipIfListed = chữ định danh bản ghi (vd biển số xe): đã có trong một ô bảng trên trang (bản ghi đã thêm
// ở lượt điền trước) → vòng điền bỏ nút + các ô cùng panel, không thêm trùng (xem fillFormStandard).
// Bản copy của auto-fill-hcc-extension/content.js.
function standardListHasText(text) {
  const want = norm(text);
  if (!want) return false;
  return Array.from(document.querySelectorAll("table td")).some((td) => norm(td.textContent) === want);
}

// f.removeListed = bản ghi trợ lý đã thêm ở lượt điền TRƯỚC mà bộ giấy mới không còn (BE ghi nhớ theo phiên) →
// bấm nút xoá của chính dòng đó trên cổng trước khi thêm bản ghi mới, không thì "Điền lại" sau khi điều chỉnh
// giấy tờ để lại xe của bộ giấy cũ trong danh sách. Nút xoá dòng của cổng Bộ Xây dựng: data-dsp-action="delete"
// (cổng nghe click trên khung bảng rồi tự vẽ lại) — dò cả nút đỏ / nút "×" phòng cổng khác.
async function removeStandardListedRows(fields) {
  const texts = fields.flatMap((f) => (f.comp === "dom-click" && Array.isArray(f.removeListed) ? f.removeListed : []));
  for (const text of new Set(texts.map(norm).filter(Boolean))) {
    const rowOf = () => Array.from(document.querySelectorAll("table tr"))
      .find((tr) => Array.from(tr.querySelectorAll("td")).some((td) => norm(td.textContent) === text));
    for (let attempt = 0; attempt < 3; attempt++) {
      const row = rowOf();
      if (!row) break;
      const btn = row.querySelector('[data-dsp-action="delete"]')
        || Array.from(row.querySelectorAll("button")).find((b) => b.classList.contains("btn-danger") || /^(×|x[oó]a)$/i.test(norm(b.textContent)));
      if (!btn) { console.warn(`[AutoFill-STD] Không thấy nút xoá dòng "${text}"`); break; }
      btn.click();
      await waitFor(() => !rowOf(), 2000, 100);
    }
    console.log(`[AutoFill-STD] Xoá bản ghi lượt điền trước "${text}": ${rowOf() ? "chưa xoá được" : "đã xoá"}`);
  }
}

// Khối cha của panel mà nút dom-click phục vụ: theo ô chờ (nút mở panel) hoặc theo chính tên nút (nút "Thêm"
// nằm trong panel).
function standardClickPanelPrefix(f) {
  return String(f.waitName || f.name || "").replace(/\[[^\]]*\]$/, "");
}

async function clickStandardButton(f, candidates) {
  // Panel coi là ĐÃ MỞ khi ô chờ hiện, HOẶC bất kỳ ô nào cùng khối cha của nó (data[A][B][x] → data[A][B])
  // hiện ra — phòng tên ô chờ lệch so với form thật mà bấm lần 2 lại đóng mất panel.
  const panelPrefix = String(f.waitName || "").replace(/\[[^\]]*\]$/, "");
  const panelReady = () => {
    if (!f.waitName) return null;
    const el = document.querySelector(`[name="${CSS.escape(f.waitName)}"]`);
    if (el && standardControlVisible(el)) return el;
    if (!panelPrefix.includes("[")) return null;
    return Array.from(document.querySelectorAll(`[name^="${CSS.escape(panelPrefix)}["]`))
      .find(standardControlVisible) || null;
  };
  const findButton = () => {
    const btn = candidates.map((n) => document.querySelector(`button[name="${CSS.escape(n)}"]`)).find(Boolean) ||
      (f.buttonKey ? document.querySelector(`.formio-component-${CSS.escape(f.buttonKey)} button`) : null);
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

// "scope" = CSS selector của KHỐI chứa ô, giới hạn vùng dò DOM cho đúng MỘT ô.
//
// Cổng DVCQG dựng nhiều khối trên CÙNG một trang bằng các form Form.io riêng nên field-key lặp lại:
// data[birthday] vừa là ngày sinh người nộp hồ sơ (cổng tự đổ tài khoản VNeID đang đăng nhập), vừa là
// ngày sinh trong tờ đơn — hai ô đó là HAI NGƯỜI khác nhau khi nộp thay. Không giới hạn vùng dò thì
// querySelector luôn trúng ô ĐẦU TIÊN theo thứ tự tài liệu, tức khối người nộp.
//
// "scopeAway" = tên ô CHỈ có ở KHỐI CẤM (khối người nộp). Selector scope có thể trỏ vào panel BỌC cả khối
// cấm — lúc đó querySelector vẫn trúng ô của khối cấm. Khai scopeAway để phát hiện vùng dò còn quá rộng.
//
// "scopeNear" = tên một ô CÙNG KHỐI với ô đang điền nhưng KHÔNG trùng tên với khối cấm. Dùng làm neo để
// leo ngược lên đúng khối.
//
// Trả về: document (không khai scope) | Element (khối cần dò) | null (không tách được → BỎ ô).
// Bản copy của auto-fill-hcc-extension/content.js.
function standardScopeRoot(field) {
  const selector = String(field?.scope || "").trim();
  const away = standardScopeAwayNames(field);
  let root = document;
  if (selector) {
    try {
      root = document.querySelector(selector);
    } catch (e) {
      // Selector hỏng → KHÔNG được rơi về cả trang: dò cả trang là ghi đè thẳng lên khối cấm.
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
  console.warn(`[AutoFill-STD] ${field?.name}: không tách được vùng dò khỏi khối "${away.join(", ")}" → bỏ ô.`);
  return null;
}

function standardScopeAwayNames(field) {
  const raw = field?.scopeAway;
  return (Array.isArray(raw) ? raw : [raw]).map((name) => String(name ?? "").trim()).filter(Boolean);
}

function standardScopeHasControl(root, names) {
  if (!root) return false;
  // Dò theo cùng bộ biến thể tên mà vòng điền dùng: khối người nộp do Angular dựng mang name TRẦN, còn BE gửi
  // khoá Form.io "data[...]" — so nguyên văn thì không thấy mốc, vùng dò tưởng đã đủ hẹp.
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
// BE không phát ô nào của khối này nên MỌI giá trị của ta xuất hiện ở đó đều là ghi đè ngoài ý muốn (vùng
// dò trượt, vòng điền lại, hoặc cổng tự sao chép sang). Chụp giá trị khối cấm TRƯỚC khi điền, xong xuôi ô
// nào đổi thành ĐÚNG dữ liệu ta vừa ghi thì trả lại giá trị cũ. Giá trị lạ (do cổng tự đổi) không đụng tới.
// Khối cấm nhận từ payload: mốc scopeAway nào KHÔNG phải ô dữ liệu ta sẽ điền thì chỉ có ở khối cấm.
const STANDARD_DATA_COMPS = new Set(["dom-input", "dom-date", "dom-datetime", "dom-select", "raw"]);

function standardUnscopedDataNames(fields) {
  const names = new Set();
  for (const f of fields || []) {
    // Ô khai scope dùng chung field-key với khối cấm → không phải mốc. Checkbox/radio không phải ô nhân thân.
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

// Khoá so khớp "giá trị này là của ta": bỏ dấu, bỏ khoảng trắng.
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

// Vùng dò của ô khai scope, CÓ CHỜ khối render: khối tờ đơn do Form.io dựng trễ hơn khối đầu trang, không
// chờ thì ô của tờ đơn bị bỏ trắng oan.
async function standardScopeRootWaiting(field) {
  const root = standardScopeRoot(field);
  if (root || !field?.scope) return root;
  return await waitFor(() => standardScopeRoot(field), 3000, 100);
}

// Panel Form.io "collapsible" (vd khối "Thông tin chủ hồ sơ" cổng iGate Quảng Trị, icon ⊞) mặc định ĐÓNG:
// header có aria-expanded="false", thân panel chưa render nên ô bên trong không điền được. Bấm header để mở
// TRƯỚC khi điền (cùng cách Auto Fill). Chỉ nhắm panel Form.io nên không đụng accordion khác của trang.
async function expandCollapsedFormioPanels() {
  const headers = Array.from(
    document.querySelectorAll('.formio-component-panel [aria-expanded="false"][role="button"]')
  ).filter((el) => el.querySelector?.(".formio-collapse-icon") || el.classList?.contains("card-header"));
  let opened = 0;
  for (const header of headers) {
    try {
      header.click();
      opened += 1;
    } catch (e) { /* panel lỗi không được chặn cả lượt điền */ }
  }
  // Form.io render thân panel sau một nhịp; chờ ngắn để querySelector thấy ô bên trong.
  if (opened) await sleep(300);
  return opened;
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
  const orderedFields = orderStandardFields(fields);
  await removeStandardListedRows(fields);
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
    // Ô khai scope mà trang không có khối đó → bỏ qua, không tính notFound. Khối render TRỄ → chờ khối.
    let root = await standardScopeRootWaiting(f);
    // Chốt chặn cuối: vùng dò của ô khai scope lại nằm trong khối cấm ghi → BỎ ô, thà để trống còn hơn ghép
    // nhân thân người trong hồ sơ vào khối của tài khoản đang đăng nhập.
    if (f.scope && standardInsideForbidden(forbiddenRoots, root)) {
      console.warn(`[AutoFill-STD] ${f.name}: vùng dò rơi vào khối cấm ghi → bỏ ô.`);
      root = null;
    }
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
        ok = await clickStandardButton(f, candidates);
      } else if (f.comp === "dom-checkbox") {
        const el = findStandardCheckbox(candidates, f.optionValue, root);
        ok = await fillStandardCheckbox(el, f.value);
      } else if (f.comp === "dom-radio") {
        // Radio có thể render ĐỘNG sau khi chọn radio cha (vd bảng dạng khuyết tật: chọn nhóm "Có" thì
        // Angular mới bật các radio con) → chờ như dom-input/date, tránh bỏ sót mục con render trễ.
        const el = findStandardRadio(candidates, root) || await waitFor(() => findStandardRadio(candidates, root), 1500, 80);
        ok = await fillStandardRadio(el, f.value);
      } else if (f.comp === "dom-select") {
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
          // Ô Tỉnh/Xã giữ luồng cascade + ngân sách riêng; ô khác hỏi cầu nối MAIN world trước, bỏ qua thì đi đường cũ.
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
            ok = await fillStandardSelectAny(el, f.value, candidates, occurrence, 0, root);
          }
          return ok;
        };
        ok = await trySelect(0);
        // waitMs (BE gửi theo ô): danh sách nạp chậm qua API (eForm cổng DVC Bộ Công an: Phường/xã nạp theo Tỉnh, Loại
        // hình cơ quan nạp lại sau Nơi tiếp nhận) → chưa khớp thì thử lại tới hết waitMs thay vì bỏ ngay.
        const waitUntil = Date.now() + standardFieldWaitMs(f);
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
  await reapplyEmptyStandardTextFields(writable);
  await reapplyOwnerDossierCopy(writable);
  await reselectOwnerSelectsAfterCopy(writable);
  // Trả lại khối cấm ghi trước khi tô đỏ, để ô vừa hoàn nguyên được đánh dấu đúng là đang trống.
  const reverted = restoreStandardForbidden(forbiddenSnapshot, standardWrittenValueKeys(fields));
  if (reverted.length) {
    console.warn(`[AutoFill-STD] Hoàn nguyên khối không được ghi đè: ${reverted.join(", ")}`);
  }
  await settleBcaDatepickers(writable);
  markAllStandardEmptyFieldsRed();
  markStandardDefaultsYellow(fields);
  scheduleBusinessLineCodeSubmit(fields, result);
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

// Ô BE điền theo MẶC ĐỊNH (field.default, không đọc từ giấy tờ) → viền VÀNG thay vì xanh để công dân soát lại,
// giống markDefaultsYellow của engine Angular.
function markStandardDefaultsYellow(fields) {
  for (const f of fields || []) {
    if (!f?.default || f.clear) continue;
    const root = standardScopeRoot(f);
    if (!root) continue;
    const candidates = fieldCandidates(f);
    const target = standardMarkTarget(findStandardSelect(candidates, null, root) || findStandardInputForField(f, candidates, null, root));
    if (!target?.classList?.contains("autofill-filled")) continue;
    target.classList.remove("autofill-filled");
    target.classList.add("autofill-default");
  }
}

// Cổng DVC Bộ Công an: ô ngày là bootstrap-datepicker (data-provide="datepicker", dd/mm/yyyy). Gõ chữ thì lịch bật
// lên và TREO, giá trị không vào model của picker (đóng lịch là mất). Gán lại qua API $.fn.datepicker ở MAIN world
// (background bcaSetDatepickers) rồi đóng lịch; không gọi được thì ít nhất bấm Esc đóng lịch.
async function settleBcaDatepickers(fields) {
  if (location.hostname !== "dichvucong.dancuquocgia.gov.vn") return;
  const dates = fields
    .filter((f) => (f.comp === "dom-date" || f.comp === "dom-datetime") && f.value && !f.clear)
    .map((f) => ({ id: f.name, value: String(f.value) }));
  if (!dates.length) return;
  const res = await new Promise((resolve) => {
    try {
      chrome.runtime.sendMessage({ action: "bcaSetDatepickers", dates }, (r) => {
        void chrome.runtime.lastError;
        resolve(r || null);
      });
    } catch (_) { resolve(null); }
  });
  console.log("[AutoFill-STD] BCA datepicker:", res);
  if (!res?.ok) {
    for (const { id } of dates) {
      const el = document.getElementById(id);
      el?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", keyCode: 27, which: 27, bubbles: true }));
      el?.blur?.();
    }
  }
}

// ── Cổng DVC Bộ Công an — Thông báo lưu trú: thêm người lưu trú qua modal (comp "bca-guest-list") ──
// value = [{hoTen, soDinhDanh, fields: [{id, comp, value}]}], mỗi người một lượt: bấm "THÊM MỚI NGƯỜI LƯU TRÚ" →
// modal #addpersonLT → điền theo id (guest_*) đúng thứ tự BE gửi → "Lưu". Trang chỉ thêm dòng vào bảng
// #listTTNguoiLuuTru khi hợp lệ; lỗi thì hiện toastr đỏ và GIỮ modal → dừng ở người đó cho công dân sửa tay, không
// mở thêm modal chồng lên. Người khai (tài khoản) cũng là người lưu trú → tích "Người khai thông tin là Người lưu
// trú" để cổng tự đổ dữ liệu VNeID và khoá ô nhân thân; ô bị khoá thì không ghi đè.
const BCA_GUEST_MODAL = "addpersonLT";

function bcaGuestFold(s) {
  return String(s || "").replace(/Đ/g, "D").replace(/đ/g, "d")
    .normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, " ").trim().toLowerCase();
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
  return await new Promise((resolve) => {
    try {
      chrome.runtime.sendMessage({ action: "bcaSetDatepickers", dates }, (r) => {
        void chrome.runtime.lastError;
        resolve(r || null);
      });
    } catch (_) { resolve(null); }
  });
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
// Bản copy của auto-fill-hcc-extension/content.js (fillBcaPhotoField) — sửa một bên thì port bên kia.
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
// Bản copy của auto-fill-hcc-extension/content.js (fillBcaAgencyField) — sửa một bên thì port bên kia.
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
// "Địa chỉ cơ quan Công an tiếp nhận" của trang cấp đổi căn cước) → chọn luôn; nhiều lựa chọn thì để công dân chọn.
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
// Bản copy của auto-fill-hcc-extension/content.js (fillBcaDeclarantField) — sửa một bên thì port bên kia.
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
// Bản copy của auto-fill-hcc-extension/content.js (bcaAccountIs) — sửa một bên thì port bên kia.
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
// Bản copy của auto-fill-hcc-extension/content.js (fillBcaRelationField) — sửa một bên thì port bên kia.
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
  console.log(`[TroLy-STD] BCA quan hệ người kê khai: tài khoản "${nameEl.value}" → ${relation || "(không chọn)"}`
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
    // Hộp còn mở với lỗi của người này: dừng, những người sau công dân tự thêm.
    for (const rest of guests.slice(i + 1)) result.notFound.push(`Người lưu trú ${rest?.hoTen || ""}`.trim());
    return;
  }
}

async function retryStandardAreaSelects(fields, result, deadlines, failedFieldKeys) {
  const pending = fields.filter((f) => isAreaSelectField(f) && failedFieldKeys.has(standardFieldIdentity(f)));
  if (!pending.length) return;

  for (const f of pending) {
    // Vòng retry cũng phải tôn trọng scope: không thì select của tờ đơn rơi vào ô ĐẦU TIÊN trên trang (khối
    // người nộp hồ sơ).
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

async function stabilizeStandardAreaSelects(fields, result, failedFieldKeys) {
  const targets = fields.filter((f) =>
    isAreaSelectField(f) && !failedFieldKeys.has(standardFieldIdentity(f))
  );
  if (!targets.length) return;
  const deadlines = new Map();

  const isStable = (f) => {
    const root = standardScopeRoot(f);
    if (!root) return true; // Ô bị scope loại khỏi trang này → không có gì để ổn định.
    const selects = findStandardSelects(fieldCandidates(f), standardOccurrence(f.occurrence), root);
    return selects.length && selects.every((sel) => currentStandardSelectMatches(sel, f.value));
  };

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


// ── Dispatcher "fillFields" (bóc + rút gọn từ content.js cũ dòng 496-525) ──
// Content script chạy trên mọi frame (all_frames) — chỉ frame THẬT SỰ chứa form mới trả lời;
// frame khác im lặng (không sendResponse) để đúng frame giành quyền phản hồi.
// Ngân sách thời gian cho ô area-select (Tỉnh/Xã cascade) + sổ theo dõi select đã gõ search —
// các hàm engine bên dưới THAM CHIẾU trực tiếp; thiếu là mọi ô select tỉnh/xã ném ReferenceError
// (bị try/catch per-field nuốt → hiện tượng "text điền được, select chết").
const STANDARD_AREA_FIELD_BUDGET_MS = 5000;
const STANDARD_AREA_STABILIZE_BUDGET_MS = 1800;
const searchedStandardSelects = new WeakSet();

// ── Đồng bộ engine standard/Form.io từ auto-fill-hcc-extension/content.js (bản mới):
// máy chọn select Form.io (dataSrc url/values — KHÔNG bịa value object), lịch điền + deadline
// theo ô, helper Choices.js — cần cho cổng iGate MAE/moet (idIssuePlace, identityAgency22,
// TinhTP/PX1 cascade...).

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

function choicesSelectedItems(choices) {
  return Array.from(choices?.querySelectorAll?.(
    ".choices__list--single .choices__item, .choices__list--multiple .choices__item",
  ) || []).filter((item) => !isPlaceholderText(choiceDisplayText(item)));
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
  // Nguồn tìm từ xa trả chậm hơn search client-side → chờ lâu hơn.
  return !!await waitForStandardSelect(() => {
    const after = choicesListSignature(choices);
    return after !== before || choicesHasNoChoices(choices) ? true : null;
  }, 1500, 80, deadline);
}

// BE gắn f.searchOnce cho ô Choices tìm TỪ XA mà mở/gõ lại nhiều lần là HỎNG (cổng Bộ XD cấp phù hiệu: Màu
// sơn, Loại phương tiện… — mỗi lượt mở lại không chọn gì là ô render sang mã id '63d…'). Chỉ MỘT lượt đúng
// thao tác tay: mở ô → gõ chữ → thêm MỘT dấu cách vào đầu → chờ kết quả → bấm chọn. Không thấy option thì
// đóng dropdown để trống cho cán bộ; KHÔNG thử từ khác. Bản copy của auto-fill-hcc-extension/content.js.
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
  await waitForStandardSelect(() => {
    const after = choicesListSignature(choices);
    return after !== before || choicesHasNoChoices(choices) ? true : null;
  }, 450, 50, deadline);
  if (select) searchedStandardSelects.add(select);
  return true;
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

// Ô select Form.io: nhờ content/formio-select-main.js (MAIN world) gọi chính API component. Isolated world không
// thấy instance Form.io (__ngContext__ là expando của trang) nên fillFormioSelectComponent bên dưới không tìm được
// component, đường gõ DOM chỉ đoán thời gian chờ và khớp lỏng ("Chồng" trúng "Ông", "Cô" trúng "Chưa có thông tin").
// handled=false (không phải Form.io, cầu nối chưa nạp — vd tab tiêm lại chưa F5) → bên gọi đi đường DOM cũ.
// handled=true, ok=false → đã có danh sách mà không option nào khớp: để trống, KHÔNG thử đường DOM khớp lỏng.
const FORMIO_SELECT_REQUEST_EVENT = "__TLND_FORMIO_SELECT_REQUEST__";
const FORMIO_SELECT_RESULT_EVENT = "__TLND_FORMIO_SELECT_RESULT__";
const FORMIO_SELECT_READY_ATTR = "data-tlnd-formio-select-ready";
const FORMIO_SELECT_TARGET_ATTR = "data-tlnd-formio-select-target";

async function fillFormioRemoteSelectViaMain(select, value) {
  if (!select?.closest?.(".formio-component") || !String(value ?? "").trim()) return { handled: false };
  if (document.documentElement?.getAttribute(FORMIO_SELECT_READY_ATTR) !== "1") {
    return { handled: false, reason: "bridge-not-ready" };
  }
  const requestId = globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`;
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
      // Lớn hơn ngân sách bên MAIN (20s) để không bỏ cuộc trong lúc MAIN vẫn đang setValue.
      timer = setTimeout(() => {
        document.removeEventListener(FORMIO_SELECT_RESULT_EVENT, onResult);
        resolve({ handled: false, reason: "timeout" });
      }, 23000);
      document.addEventListener(FORMIO_SELECT_RESULT_EVENT, onResult);
      document.dispatchEvent(new CustomEvent(FORMIO_SELECT_REQUEST_EVENT, {
        detail: JSON.stringify({ requestId, value: String(value ?? "") }),
      }));
    });
    if (result.handled && result.ok) markFilled(standardMarkTarget(select));
    else if (result.handled) console.warn(`[TLND-STD] ${select.name}: không có option khớp "${value}" (${result.reason || "?"}) → để trống.`);
    return result;
  } finally {
    select.removeAttribute(FORMIO_SELECT_TARGET_ATTR);
  }
}

async function fillFormioSelectComponent(select, value, names = [], deadline = 0) {
  if (!select) return false;
  const key = formioKeyFromSelect(select, names);
  if (!key) return false;
  const holder = formioFindHolderNear(select);
  const comp = holder?.formio?.getComponent?.(key);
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

  // KHÔNG bịa value khi option chưa nạp. identityAgency (và các select dataSrc:"url" khác) có value là
  // OBJECT thật (id ObjectId + tag/parent…). Trước đây bịa {name,id} cho identityAgency → Form.io nhận
  // GIẢ (verify khớp chính data vừa set) nên ô rỗng mà vẫn báo thành công, không rơi xuống pickChoicesItem.
  // Nay: option chưa có → trả false → pickChoicesItem mở dropdown (kích hoạt nạp option remote) rồi CLICK
  // đúng option để lấy TRỌN object value thật.
  const finalValue = option ? formioOptionToValue(option, comp) : null;
  if (!finalValue) return false;

  holder.submission.data[key] = finalValue;
  try { comp.setValue(finalValue, { modified: true }); } catch (e) { console.warn("[AutoFill-STD] Form.io setValue lỗi:", key, e); }
  try { comp.updateValue(finalValue, { modified: true }); } catch (e) { console.warn("[AutoFill-STD] Form.io updateValue lỗi:", key, e); }
  try { comp.triggerChange?.({ modified: true }); } catch { /* ignore */ }
  try { comp.redraw?.(); } catch (e) { console.warn("[AutoFill-STD] Form.io redraw lỗi:", key, e); }

  const ok = await waitForStandardSelect(() => currentStandardSelectMatches(select, raw) ||
    choiceMatches({ textContent: formioOptionText(comp.dataValue || holder.submission.data[key]), getAttribute: () => "" }, raw),
    800,
    80,
    deadline
  );
  if (!ok) return false;
  markFilled(standardMarkTarget(select));
  return true;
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

// Thời gian chờ thêm cho ô chọn có danh sách nạp chậm (field.waitMs do BE gửi), chặn trần 10 s.
function standardFieldWaitMs(field) {
  const ms = Number(field?.waitMs) || 0;
  return ms > 0 ? Math.min(ms, 10000) : 0;
}

function standardFieldDeadline(deadlines, field, budgetMs = STANDARD_AREA_FIELD_BUDGET_MS) {
  const key = standardFieldIdentity(field);
  if (!deadlines.has(key)) deadlines.set(key, Date.now() + budgetMs);
  return deadlines.get(key);
}

function standardSelectOptionState(select, value, names = []) {
  if (!select) return { settled: false, hasValue: false };
  const texts = [];
  const key = formioKeyFromSelect(select, names);
  const holder = key ? formioFindHolderNear(select) : null;
  const comp = holder?.formio?.getComponent?.(key);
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

function standardCheckboxWantsTrue(field) {
  return field?.value === true || String(field?.value).toLowerCase() === "true" || String(field?.value) === "1";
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

// Helper phụ trợ đi kèm engine standard mới (đồng bộ từ auto-fill content.js).
function parseDmyDate(text) {
  const m = String(text || "").trim().match(/^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})$/);
  if (!m) return null;
  const d = +m[1], mo = +m[2], y = +m[3];
  if (mo < 1 || mo > 12 || d < 1 || d > 31) return null;
  const obj = new Date(y, mo - 1, d);
  return isNaN(obj.getTime()) ? null : obj;
}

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

function isOwnerDossierCheckboxField(field) {
  if (field?.comp !== "dom-checkbox") return false;
  const candidates = fieldCandidates(field);
  return candidates.includes("data[isOwnerDossierCheck]") || candidates.includes("data[isOwnerDossier]");
}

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

// Datagrid phương tiện (đồng bộ từ auto-fill — fillVehicleAddRows tham chiếu).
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

function handleFillMessage(msg, _sender, sendResponse) {
  if (!msg) return;
  if (msg.action === "collectFormContext") {
    if (!detectFormKind()) return; // all_frames: chỉ frame chứa form thật trả lời
    const formContext = collectFormContext();
    collectMojAccountContext()
      .then((account) => sendResponse({ ok: true, formContext: { ...formContext, ...account } }))
      .catch(() => sendResponse({ ok: true, formContext }));
    return true;
  }
  // Điền đợt 2: sidebar hoãn ảnh chụp form của lượt điền tới sau bước này, nên frame chứa form luôn bắt đầu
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
        console.warn("[TLND] điền đợt 2 lỗi:", e);
        return { filled: 0, skipped: [] };
      })
      .then((res) => {
        console.info("[TLND] Điền đợt 2:", { formKind, patcher: !!patcher, fields: patch.length, ...res });
        H.formSnapshot?.track?.(msg.formSnapshot, [...base, ...patch.filter((f) => !known.has(f?.name))], formKind);
        sendResponse(res);
      });
    return true;
  }
  if (msg.action !== "fillFields") return;
  H.formSnapshot?.arm?.(msg.formSnapshot);
  const formKind = detectFormKind();
  if (!formKind) return; // frame không chứa form thật
  let fields = Array.isArray(msg.fields) ? msg.fields : [];
  if (!fields.length) { sendResponse({ error: "Không có trường nào để điền." }); return; }
  const isStandardField = (f) =>
    String(f?.comp || "").startsWith("dom-") || String(f?.name || "").startsWith("data[");
  const isLegacyField = (f) => String(f?.comp || "").startsWith("x-");
  // Một thủ tục có thể trả HAI bộ ô cho hai frame (vd Xác nhận thông tin hộ tịch: trang cổng Form.io
  // data[...] + eForm hộ tịch x-* trong iframe tokhaidientu). Không tách thì ô data[...] ép frame eForm
  // sang engine standard và toàn bộ ô x-* bị bỏ. Frame nào chỉ giữ bộ của mình; không còn ô nào thì im
  // lặng để frame kia trả lời sidebar.
  if (fields.some(isStandardField) && fields.some(isLegacyField)) {
    fields = formKind === "legacy"
      ? fields.filter((f) => !isStandardField(f))
      : fields.filter((f) => !isLegacyField(f));
    if (!fields.length) return;
  }
  const forceStandard = fields.some(isStandardField);
  // deferSnapshot: còn điền đợt 2 phía sau, lệnh patchFields mới bắt đầu theo dõi.
  const trackSnapshot = (res) => {
    if (!res?.error && !msg.deferSnapshot) H.formSnapshot?.track?.(msg.formSnapshot, fields, formKind);
  };
  // Bắc Ninh engine riêng (khớp theo NHÃN) — ưu tiên trước mọi nhánh khác.
  if (formKind === "surveyjs") {
    if (typeof H.fillFormSurveyJs !== "function") {
      sendResponse({ error: "Engine điền chưa nạp (formKind=surveyjs)." });
      return;
    }
    // toolAccount: tỉnh/xã tài khoản quầy để điền "Kính gửi"/"Tại" (BE gửi kèm lệnh fill_fields).
    H.fillFormSurveyJs(fields, msg.toolAccount || null)
      .then((res) => { trackSnapshot(res); sendResponse(res); })
      .catch((e) => sendResponse({ error: `Lỗi điền: ${e?.message || e}` }));
    return true;
  }
  const filler = formKind === "bacninh"
    ? H.fillFormBacNinh
    : (forceStandard
      ? fillFormStandard
      : (formKind === "liz" ? H.fillFormLiz
        : (formKind === "angular" ? H.fillFormAngular : (formKind === "legacy" ? H.fillForm : fillFormStandard))));
  if (typeof filler !== "function") {
    sendResponse({ error: `Engine điền chưa nạp (formKind=${formKind}).` });
    return;
  }
  // Trang Bắc Ninh gồm nhiều tab CÙNG TRANG (Liferay Tabs): phải mở đúng tab
  // "Nhập đơn đăng ký" trước, nếu không ô đơn nằm trong pane ẩn — điền được nhưng
  // công dân không thấy, còn markFilled/legend lệch.
  // Luồng tab Bắc Ninh: BE gửi kèm tên tab của lượt điền (khối người ủy quyền nằm ở tab "Chọn cơ quan tiếp nhận").
  const prepare = (formKind === "bacninh" && typeof H.activateBacNinhTab === "function")
    ? Promise.resolve(H.activateBacNinhTab(String(msg.bnTab || "") || "nhapdondangky"))
    : Promise.resolve(null);
  // LUÔN trả response (kể cả engine ném lỗi) → tránh sidebar retry gây điền lặp.
  prepare.then(() => filler(fields))
    .then((res) => {
      // Bắc Ninh: điền xong đưa trang về đầu (thanh tab + đầu đơn) — engine cuộn theo từng ô tới cuối đơn.
      if (formKind === "bacninh") window.scrollTo({ top: 0, behavior: "smooth" });
      trackSnapshot(res);
      sendResponse(res);
    })
    .catch((e) => sendResponse({ error: `Lỗi điền: ${e?.message || e}` }));
  return true; // giữ kênh phản hồi bất đồng bộ (cascade địa danh cần chờ)
}
chrome.runtime.onMessage.addListener(handleFillMessage);

// Bước "Đính kèm giấy tờ" của trợ lý (đăng ký xe nhập khẩu 1.013066, user 24/11): gắn ô tải ảnh đầu trang kê khai (comp
// bca-photo, ảnh BE đưa qua phiên — sidebar.js attachPagePhotos). Lệnh riêng chứ không qua fillFields: fillFields chạy cả
// vòng điền (xoá dấu tô ô của lượt điền, tô đỏ ô trống), ở đây chỉ gắn ảnh. Chỉ khung trên cùng trả lời (ô ảnh nằm trên
// trang kê khai; popup iframe của cổng không có).
function handleBcaPagePhotos(msg, _sender, sendResponse) {
  if (msg?.action !== "bcaPagePhotos" || window.top !== window) return;
  const fields = (Array.isArray(msg.fields) ? msg.fields : []).filter((f) => f?.comp === "bca-photo" && f?.name);
  (async () => {
    const result = { filled: 0, notFound: [] };
    for (const f of fields) {
      try {
        await fillBcaPhotoField(f, result);
      } catch (e) {
        console.warn(`[TLND] gắn ảnh ${f.name} lỗi:`, e);
        if (!result.notFound.includes(f.name)) result.notFound.push(f.name);
      }
    }
    return result;
  })().then(sendResponse, (e) => sendResponse({ filled: 0, notFound: fields.map((f) => f.name), error: String(e) }));
  return true;
}
chrome.runtime.onMessage.addListener(handleBcaPagePhotos);

Object.assign(H, {
  sleep, norm, setNativeValue, dispatchInputEvent, dispatchKeyboardEvent, isVisible, waitFor,
  fieldCandidates, findFormControl, markFilled, markUnfilled, markDefaultsYellow,
  clearAutofillMarks, _convertGreenToYellow, injectAutofillStyles, markAllEmptyFieldsRed,
  FIELD_NAME_ALIASES, LEGACY_MIRROR_FIELDS,
  fillFormStandard, patchFormStandard, findStandardInput, findStandardSelect, isPostbackAddressField,
  detectFormKind, collectFormContext, readInputLikeValue, foldChoiceText, nodeText,
});

})(); // end guard chống nạp trùng
