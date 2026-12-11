// Engine fill form LEGACY (web-component x-*). Tách từ content.js — dùng namespace window.__TLND__.
(() => {
  const H = window.__TLND__ || (window.__TLND__ = {});
  const { sleep, norm, setNativeValue, isVisible, waitFor, fieldCandidates, findFormControl, markFilled, markUnfilled, clearAutofillMarks, _convertGreenToYellow, injectAutofillStyles, markAllEmptyFieldsRed, FIELD_NAME_ALIASES, LEGACY_MIRROR_FIELDS } = H;

function findNamedElement(tag, names) {
  for (const n of names) {
    const el = document.querySelector(`${tag}[name="${CSS.escape(n)}"]`);
    if (el) return { el, usedName: n };
  }
  const wanted = new Set(names.map((n) => String(n).toLowerCase()));
  const el = Array.from(document.querySelectorAll(tag)).find((node) =>
    wanted.has(String(node.getAttribute("name") || "").toLowerCase())
  );
  return { el: el || null, usedName: el?.getAttribute("name") || names[0] };
}

function findLegacyInputByName(name) {
  const names = [name, ...(FIELD_NAME_ALIASES[name] || [])];
  const input = findNamedElement("input", names).el;
  const container = findNamedElement("x-input", names).el || findNamedElement("x-input-number", names).el;
  return input || (container && (findNamedElement("input", names).el || container.querySelector("input")));
}

function requestedFieldName(fields, name) {
  const field = fields.find((f) => fieldCandidates(f).includes(name));
  return field ? field.name : null;
}

function removeResultName(list, name) {
  return Array.isArray(list) ? list.filter((n) => n !== name) : list;
}

const LEGACY_REPAIRABLE_COMPS = new Set([
  "raw",
  // Địa chỉ Tỉnh/Phường: eForm có thể dựng lại khối và xóa sau khi đã điền.
  "x-select-area",
  "x-input",
  "x-input-number",
  "x-date",
  "x-date-text",
  "x-radio",
  "x-select",
  "x-select-default",
]);
const LEGACY_DRIVER_COMPS = new Set(["x-radio", "x-select", "x-select-default"]);

const LEGACY_BIRTH_RELATION_NAME = "quanhe";
const LEGACY_BIRTH_DEPENDENT_NAMES = new Set([
  "hotenks",
  "ngaysinhchon",
  "gioitinhks",
  "dantocks",
  "quoctichks",
  "nksnoisinh",
  "nksnoisinh_trongnuoc",
  "nksnoisinh_nuocngoai",
  "nksquequan",
  "nksquequan_trongnuoc",
  "nksquequan_nuocngoai",
]);

function legacyFieldHasName(field, expectedName) {
  const wanted = String(expectedName || "").toLowerCase();
  return fieldCandidates(field).some((name) => String(name || "").toLowerCase() === wanted);
}

function isLegacyBirthDependentField(field) {
  return fieldCandidates(field).some((name) => {
    const normalized = String(name || "").toLowerCase();
    if (LEGACY_BIRTH_DEPENDENT_NAMES.has(normalized)) return true;
    // Các field cha/mẹ của mẫu khai sinh có nhiều hậu tố nhưng đều theo hai nhóm này.
    return /^(hoten|sodinhdanh|sogiaytodinhdanh|loaigiaytodinhdanh|ngaycapdd|noicapdd|namsinh|dantoc|quoctich)(cha|me)(ks)?$/.test(normalized)
      || /^(cha|me)(loaicutru|noicutru(?:_trongnuoc|_nuocngoai)?)$/.test(normalized);
  });
}

function isLegacyBirthRelationshipForm(fields) {
  return Array.isArray(fields)
    && fields.some((field) => legacyFieldHasName(field, LEGACY_BIRTH_RELATION_NAME))
    && fields.some(isLegacyBirthDependentField);
}

function orderLegacyFields(fields) {
  const ordered = Array.isArray(fields) ? [...fields] : [];
  const relationIndex = ordered.findIndex((field) => legacyFieldHasName(field, LEGACY_BIRTH_RELATION_NAME));
  const firstDependentIndex = ordered.findIndex(isLegacyBirthDependentField);

  // QuanHe là driver của mẫu khai sinh: cổng reset các khối con/cha/mẹ khi field này đổi.
  // Chỉ di chuyển khi BE trả nó quá muộn; giữ nguyên mọi thứ tự khác để không ảnh hưởng form cũ.
  if (relationIndex < 0 || firstDependentIndex < 0 || relationIndex < firstDependentIndex) return ordered;
  const [relation] = ordered.splice(relationIndex, 1);
  const targetIndex = ordered.findIndex(isLegacyBirthDependentField);
  ordered.splice(targetIndex < 0 ? ordered.length : targetIndex, 0, relation);
  return ordered;
}

function legacyScalarMatches(actual, expected) {
  const left = String(actual ?? "").trim();
  const right = String(expected ?? "").trim();
  if (!left || !right) return false;
  if (/^\d{6,}$/.test(right.replace(/\D/g, ""))) {
    return left.replace(/\D/g, "") === right.replace(/\D/g, "");
  }
  if (/^\d+$/.test(left) && /^\d+$/.test(right)) return Number(left) === Number(right);
  return norm(left) === norm(right);
}

function legacyChoiceMatches(actual, expected) {
  const left = norm(String(actual || "").replace(/[▲▼▾▿]/g, "").trim());
  const right = norm(String(expected || "").trim());
  if (!left || !right || left.includes("chọn") || left.includes("vui lòng chọn")) return false;
  return left === right || left.includes(right) || right.includes(left);
}

function findLegacyRadioTarget(container, value) {
  const wanted = foldLegacyChoice(value);
  return Array.from(container?.querySelectorAll('input[type="checkbox"]') || []).find((box) => {
    if (String(box.id || "").toLowerCase().endsWith("-" + String(value).toLowerCase())) return true;
    const label = container.querySelector(`label[for="${CSS.escape(box.id)}"]`);
    // BE trả mã option KHÔNG dấu ("Khac") còn nhãn hiển thị CÓ dấu ("Khác") → so sánh bỏ dấu,
    // nếu không ô "Khác" của mục quan hệ chỉ tick được khi id đúng hậu tố "-khac".
    return label && foldLegacyChoice(label.textContent) === wanted;
  }) || null;
}

// Ô bọc riêng của MỘT option. Có mẫu dựng option bằng <p class="p_checkbox_custom radio-custom">
// chứa input ẩn + text nhãn, KHÔNG có <label for>, nên phải lần ngược lên phần tử cha gần nhất
// mà chỉ chứa đúng checkbox này.
function legacyRadioOptionWrap(container, box) {
  let wrap = null;
  let node = box?.parentElement || null;
  // Leo tới ông cha XA NHẤT vẫn chỉ chứa đúng checkbox này: nhãn có thể nằm ở cấp trên input.
  while (node && node !== container) {
    if (node.querySelectorAll('input[type="checkbox"]').length !== 1) break;
    wrap = node;
    node = node.parentElement;
  }
  return wrap;
}

function legacyRadioOptionLabel(container, box) {
  const label = container.querySelector(`label[for="${CSS.escape(box.id)}"]`);
  if (label) return label.textContent;
  return legacyRadioOptionWrap(container, box)?.textContent || "";
}

// Ô nhập free-text đi kèm option "Khác" của một ô tích. Cổng đổi tên ô này giữa các phiên bản
// eForm (BE đã gửi kèm alias), nên khi không tên nào khớp thì tìm theo CẤU TRÚC: ô nhập nằm trong
// hoặc ngay cạnh option đang được tích của ô tích tương ứng.
const LEGACY_OTHER_TEXT_DRIVERS = {
  quanhekhac: "quanhevoinguoiduocxacminh",
  // Xác nhận thông tin hộ tịch: ô ghi quan hệ ("Con đẻ") cạnh option "Khác" dùng chung name nycQuanHe.
  nycquanhekhac: "nycQuanHe",
};

function isLegacyTextInput(el) {
  if (!el || el.tagName !== "INPUT") return false;
  // Thuộc tính .type của input DOM đã chuẩn hóa sẵn ("text" khi thẻ không ghi type).
  const type = String(el.type || el.getAttribute("type") || "text").toLowerCase();
  return !["checkbox", "radio", "hidden", "button", "submit"].includes(type);
}

function hasLegacyOtherTextDriver(field) {
  return !!LEGACY_OTHER_TEXT_DRIVERS[String(field?.name || "").toLowerCase()];
}

function findLegacyOtherTextInput(field) {
  const driverName = LEGACY_OTHER_TEXT_DRIVERS[String(field?.name || "").toLowerCase()];
  if (!driverName) return null;
  const container = findNamedElement("x-radio", [driverName]).el
    || document.querySelector(`x-radio[name="${CSS.escape(driverName)}" i]`)
    || document.querySelector(`[name="${CSS.escape(driverName)}"]`)?.closest?.("x-radio");
  if (!container) return null;

  // 1) eForm đặt ô nhập của option "Khác" ngay trong khối x-radio, DÙNG CHUNG name với ô tích và
  //    chỉ khác ở class input-field-radio (không có thuộc tính type).
  const byClass = Array.from(container.querySelectorAll("input.input-field-radio")).find(isLegacyTextInput);
  if (byClass) return byClass;
  // 2) Ô nhập nằm trong chính ô bọc của option đang tích ("Khác").
  const checked = Array.from(container.querySelectorAll('input[type="checkbox"]')).find((box) => box.checked);
  const wrap = checked ? legacyRadioOptionWrap(container, checked) : null;
  const inWrap = wrap ? Array.from(wrap.querySelectorAll("input")).find(isLegacyTextInput) : null;
  if (inWrap) return inWrap;
  // 3) Ô nhập nằm trong khối ô tích nhưng ngoài các option.
  const inContainer = Array.from(container.querySelectorAll("input")).find(isLegacyTextInput);
  if (inContainer) return inContainer;
  // 4) Ô nhập render thành phần tử anh em ngay sau khối ô tích.
  let node = container.nextElementSibling;
  for (let step = 0; node && step < 3; step++, node = node.nextElementSibling) {
    if (isLegacyTextInput(node)) return node;
    const el = Array.from(node.querySelectorAll?.("input") || []).find(isLegacyTextInput);
    if (el) return el;
  }
  return null;
}

// "raw" = input trần theo name; fallback theo cấu trúc cho ô "Khác" render động.
function findLegacyRawInput(field) {
  return findNamedElement("input", fieldCandidates(field)).el || findLegacyOtherTextInput(field);
}

// Trạng thái THẬT của một x-select-area sau khi điền. eForm hộ tịch có lúc dựng lại cả khối một nhịp
// SAU khi dropdown đi trước đổi giá trị: Tỉnh/Phường vừa điền bị xóa trắng. Phải đọc lại được để pass
// sửa lỗi điền bù. Chỉ xét hai dạng đã biết cấu trúc: chuỗi ghi tay và địa chỉ {tinh, xa, diaChi};
// dạng khác (bản án ly hôn, khoảng thời gian...) coi như đã đạt để không điền lại lung tung.
function legacySelectAreaState(container, usedName, field) {
  if (isPlainSelectAreaValue(field.value)) {
    const input = selectAreaPlainTextInput(container, usedName);
    return {
      supported: true,
      filled: !!input && legacyScalarMatches(input.value, field.value),
      container,
      target: input?.parentElement || container,
    };
  }
  const data = normalizeAreaValue(field.value);
  if (!data || typeof data !== "object" || hasDivorceDecisionAreaValue(data) || (!data.tinh && !data.xa)) {
    return { supported: false, filled: true };
  }
  const filled = legacyAreaRolesFilled(container, data) && legacyAreaDetailFilled(container, data);
  return { supported: true, filled, container, target: container };
}

function legacyFieldState(field) {
  if (!field || !LEGACY_REPAIRABLE_COMPS.has(field.comp)) return { supported: false, filled: true };
  const names = fieldCandidates(field);
  if (field.comp === "raw") {
    const input = findLegacyRawInput(field);
    const matched = field.clear
      ? !String(input?.value || "").trim()
      : legacyScalarMatches(input?.value, field.value);
    return { supported: true, filled: !!input && matched, target: input?.parentElement || input };
  }

  const found = findNamedElement(field.comp, names);
  const container = found.el;
  if (!container) return { supported: true, filled: false, container: null, target: null };

  if (field.comp === "x-input" || field.comp === "x-input-number") {
    const input = container.querySelector("input");
    // Field "clear": đạt yêu cầu khi ô đã TRỐNG, không phải khi khớp giá trị.
    const empty = !String(input?.value || "").trim();
    return {
      supported: true,
      filled: !!input && (field.clear ? empty : legacyScalarMatches(input.value, field.value)),
      container,
      target: input?.parentElement || container,
    };
  }
  if (field.comp === "x-date" || field.comp === "x-date-text") {
    const suffix = field.comp === "x-date" ? "name" : "id";
    const day = container.querySelector(`input[${suffix}$="-day"]`);
    const month = container.querySelector(`input[${suffix}$="-month"]`);
    const year = container.querySelector(`input[${suffix}$="-year"]`);
    if (field.clear) {
      const empty = [day, month, year].every((el) => !String(el?.value || "").trim());
      return { supported: true, filled: empty, container, target: (day || month || year)?.parentElement || container };
    }
    const raw = String(field.value || "").trim();
    const full = raw.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
    const yearOnly = raw.match(/^\d{4}$/);
    const filled = full
      ? legacyScalarMatches(day?.value, full[1]) &&
        legacyScalarMatches(month?.value, full[2]) &&
        legacyScalarMatches(year?.value, full[3])
      : !!yearOnly && legacyScalarMatches(year?.value, raw);
    return { supported: true, filled, container, target: (day || month || year)?.parentElement || container };
  }
  if (field.comp === "x-select-area") {
    return legacySelectAreaState(container, found.usedName, field);
  }
  if (field.comp === "x-radio") {
    const target = findLegacyRadioTarget(container, field.value);
    const label = target ? container.querySelector(`label[for="${CSS.escape(target.id)}"]`) : null;
    return { supported: true, filled: !!target?.checked, container, target: label || target || container };
  }
  if (field.comp === "x-select") {
    const target = container.querySelector(".input-field-select");
    if (field.clear) {
      const empty = isPlaceholderOpt(norm(String(target?.textContent || "").replace(/[▲▼▾▿]/g, "")));
      return { supported: true, filled: empty, container, target: target || container };
    }
    return { supported: true, filled: legacyChoiceMatches(target?.textContent, field.value), container, target: target || container };
  }
  const root = container.querySelector('[id^="custom-select-default-"]');
  const target = root?.querySelector("div[tabindex]");
  return { supported: true, filled: legacyChoiceMatches(target?.textContent, field.value), container, target: target || container };
}

// Field mang cờ "clear": cổng đã điền sẵn ô này từ tài khoản VNeID đang đăng nhập, nhưng hồ sơ
// cho biết đó là dữ liệu của NGƯỜI KHÁC (người nộp hộ). Giữ lại nghĩa là ghép họ tên người này
// với giấy tờ tùy thân người kia, nên phải xóa cho trống — ô sẽ hiện đỏ để người dùng gõ lại.
async function clearLegacyComponent(container, field) {
  switch (field.comp) {
    case "raw":
    case "x-input":
    case "x-input-number": return clearLegacyInput(container, field);
    case "x-date":
    case "x-date-text": return clearLegacyDate(container, field);
    case "x-select": return clearLegacySelect(container);
    default: return false;
  }
}

function clearLegacyInput(container, f) {
  const escaped = CSS.escape(f.name);
  const containers = Array.from(document.querySelectorAll(`x-input[name="${escaped}"], x-input-number[name="${escaped}"]`));
  const targets = containers.length ? containers : [container];
  let any = false;
  for (const target of targets) {
    const el = target.querySelector(`input[name="${escaped}"]`) || target.querySelector("input");
    if (!el) continue;
    setNativeValue(el, "", { typing: true, commit: true });
    any = true;
  }
  return any;
}

function clearLegacyDate(container, f) {
  // x-date đặt tên ô con qua name, x-date-text qua id (xem legacyFieldState).
  const suffix = f.comp === "x-date" ? "name" : "id";
  const parts = ["day", "month", "year"].map((part) => container.querySelector(`input[${suffix}$="-${part}"]`));
  parts.push(container.querySelector(`input[name$="-name-date-input"]`));
  let any = false;
  for (const el of parts) {
    if (!el) continue;
    setNativeValue(el, "", { typing: true, commit: true });
    any = true;
  }
  return any;
}

async function clearLegacySelect(container) {
  const root = container.querySelector('[id^="custom-select-"]');
  const header = root?.querySelector(".input-field-select");
  if (!header) return false;
  header.click();
  const options = () => Array.from(root.querySelector(".input-field-select-options")?.querySelectorAll("div") || []);
  await waitFor(() => options().length > 0, 1500);
  // Dropdown chỉ về trống được bằng chính option giữ chỗ ("-- Chọn --").
  const placeholder = options().find((o) => isPlaceholderOpt(norm(o.textContent)));
  if (!placeholder) { header.click(); return false; }
  placeholder.click();
  await sleep(150);
  return true;
}

async function fillLegacyComponent(container, field, { birthRelationshipForm = false } = {}) {
  if (field.clear) return clearLegacyComponent(container, field);
  switch (field.comp) {
    case "x-input": return fillInput(container, field);
    case "x-input-number": return fillInput(container, field);
    case "x-date": return fillDate(container, field);
    case "x-date-text": return fillDateText(container, field);
    case "x-radio": {
      const ok = fillRadio(container, field);
      // QuanHe làm eForm dựng lại đồng thời ba khối con/cha/mẹ nên cần thêm một nhịp ổn định
      // trước khi vòng fill tiếp tục. Radio thường giữ mức chờ cũ để không làm chậm toàn bộ form.
      if (ok) {
        const isBirthRelationDriver = birthRelationshipForm
          && legacyFieldHasName(field, LEGACY_BIRTH_RELATION_NAME);
        await sleep(isBirthRelationDriver ? 350 : 200);
      }
      return ok;
    }
    case "x-select": return fillSelect(container, field);
    case "x-select-default": return fillSelectDefault(container, field);
    case "x-select-area": return fillSelectArea(container, field);
    default: return false;
  }
}

async function repairLostLegacyFields(fields, eligibleNames = null) {
  const lost = (fields || [])
    .filter((field) => field?.value != null && LEGACY_REPAIRABLE_COMPS.has(field.comp))
    // Không retry field đã thất bại ngay từ đầu (vd dropdown không có option): guard chỉ chữa
    // race condition của field đã từng điền thành công rồi bị web-component xóa.
    // Ô ghi tay "Khác" của dropdown (otherOf) render động: ô chỉ hiện sau khi dropdown đổi sang
    // "Khác" nên lượt đầu hay hụt — cho retry cả khi pass đầu chưa tìm thấy ô nhập.
    .filter((field) => !eligibleNames || eligibleNames.has(field.name) || !!field.otherOf)
    .filter((field) => !legacyFieldState(field).filled)
    // Dropdown/radio có thể render lại cả khối; sửa chúng trước rồi mới chốt input/date.
    .sort((left, right) => Number(LEGACY_DRIVER_COMPS.has(right.comp)) - Number(LEGACY_DRIVER_COMPS.has(left.comp)));
  const repaired = new Set();
  for (const field of lost) {
    const names = fieldCandidates(field);
    if (field.comp === "raw") {
      const input = findLegacyRawInput(field);
      if (!input) continue;
      setNativeValue(input, field.value, { typing: true, commit: true });
      markFilled(input.parentElement || input);
      repaired.add(field.name);
      continue;
    }
    const found = findNamedElement(field.comp, names);
    if (!found.el) continue;
    const effective = found.usedName === field.name ? field : { ...field, name: found.usedName };
    if (await fillLegacyComponent(found.el, effective, { birthRelationshipForm: true })) {
      repaired.add(field.name);
    }
  }
  return repaired;
}

function refreshRequestedLegacyMarks(fields) {
  for (const field of fields || []) {
    const state = legacyFieldState(field);
    if (!state.supported || !state.target) continue;
    const marked = [state.container, state.target, ...(state.container?.querySelectorAll?.(".autofill-filled, .autofill-not-filled, .autofill-default") || [])];
    for (const node of marked) {
      node?.classList?.remove("autofill-filled", "autofill-not-filled", "autofill-default");
    }
    if (state.filled) {
      markFilled(state.target);
      if (field.default) _convertGreenToYellow(state.container || state.target);
    } else {
      markUnfilled(state.target);
    }
  }
}

// Ô điền đợt 2 đã ghi lại sau lượt điền gần nhất. Bộ giữ của lượt đầu bỏ qua các ô này: không thì nó tưởng ô bị cổng
// xoá, ghi đè lại giá trị lượt đầu và tô đỏ ô đang đúng giá trị mới.
const legacyPatchedNames = new Set();

// Không chặn popup thêm thời gian: trong khoảng ngắn sau khi fill, nếu web-component render lại
// thì chỉ sửa đúng field bị mất. Checkpoint bắt cả trường hợp cổng gán input.value mà không đổi DOM.
function armLegacyStabilityGuard(fields, filledNames) {
  if (typeof MutationObserver !== "function" || !document.body) return;
  legacyPatchedNames.clear();
  const guarded = () => fields.filter((field) => !legacyPatchedNames.has(field?.name));
  let stopped = false;
  let running = false;
  let repairCount = 0;
  let debounceTimer = null;
  const timers = [];

  const repair = async () => {
    if (stopped || running || repairCount >= 4) return;
    running = true;
    repairCount++;
    try {
      const repaired = await repairLostLegacyFields(guarded(), filledNames);
      // Dropdown vừa sửa có thể lại reset input trong cùng khối; chốt input/date thêm một lần ngắn.
      if (repaired.size) {
        await sleep(80);
        await repairLostLegacyFields(guarded(), filledNames);
      }
      refreshRequestedLegacyMarks(guarded());
    } finally {
      running = false;
    }
  };
  const schedule = (delay = 100) => {
    if (stopped) return;
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => { void repair(); }, delay);
  };
  const observer = new MutationObserver(() => schedule());
  observer.observe(document.body, { childList: true, subtree: true });
  for (const delay of [350, 1000, 1800]) timers.push(setTimeout(() => { void repair(); }, delay));
  timers.push(setTimeout(() => {
    stopped = true;
    clearTimeout(debounceTimer);
    observer.disconnect();
  }, 2300));
}

async function applyLegacyMirrorFields(fields, result, filledNames) {
  for (const [sourceName, targetName] of LEGACY_MIRROR_FIELDS) {
    const sourceInput = findLegacyInputByName(sourceName);
    const sourceValue = sourceInput?.value?.trim();
    if (!sourceValue) continue;

    const targetInput = findLegacyInputByName(targetName);
    if (targetInput) {
      if (targetInput.value !== sourceValue) {
        setNativeValue(targetInput, sourceValue, { typing: true, commit: true });
        await sleep(50);
      }
      markFilled(targetInput.parentElement || targetInput);
    }

    const requestedName = requestedFieldName(fields, targetName);
    if (!requestedName) continue;

    // Một số phiên bản form không render field "số giấy tờ" riêng; nó được derive
    // từ số định danh sau khi nhập tay. Khi source đã có giá trị thì coi field mirror
    // là đã được xử lý, tránh báo "Không khớp" giả.
    result.notFound = removeResultName(result.notFound, targetName);
    result.notFound = removeResultName(result.notFound, requestedName);
    result.errors = removeResultName(result.errors, targetName);
    result.errors = removeResultName(result.errors, requestedName);
    if (!filledNames.has(requestedName)) {
      result.filled++;
      filledNames.add(requestedName);
    }
  }
}

// Ô ghi tay đi kèm option "Khác" của một DROPDOWN (vd dân tộc "Khác" → ghi "Cill"). BE gửi
// `otherOf` = name dropdown gốc. Tên ô ghi tay đổi theo eForm ("DanTocKhacBenNu", "DanTocBenNuKhac",
// "DanTocBenNu_Khac"...) nên khớp theo quy tắc: bỏ chữ "khac" và gạch nối thì phải TRÙNG name dropdown.
// Chỉ nhận ô có chữ "khac" trong name → không bao giờ ghi nhầm vào ô khác của form.
function guessOtherTextOfSelect(field) {
  const driverKey = String(field?.otherOf || "").toLowerCase().replace(/[_-]/g, "");
  if (!driverKey) return null;
  return Array.from(document.querySelectorAll("x-select-area[name], x-input[name], input[name]")).find((node) => {
    const name = String(node.getAttribute("name") || "").toLowerCase().replace(/[_-]/g, "");
    return name.includes("khac") && name.replace("khac", "") === driverKey;
  }) || null;
}


// ---- Đăng ký lại khai sinh: giữ dữ liệu khi người dùng đổi "Quan hệ với người được khai sinh" ----
// eForm dựng lại ba khối con/cha/mẹ mỗi lần QuanHe đổi: Bản thân → chép người yêu cầu sang khối con, xóa
// khối cha/mẹ; Cha/Mẹ → chép sang khối cha/mẹ, xóa khối con và một phần khối còn lại. Ô do tool điền hoặc
// người dùng đã sửa phải giữ nguyên (không bị xóa, không bị chép đè); ô chưa ai điền thì để eForm chép/xóa.
// Chỉ mẫu đăng ký lại khai sinh (có ô thông tin đăng ký trước đây soDKTruocDay).
const RELATION_KEEPER_COMPS = [
  "x-input", "x-input-number", "x-date", "x-date-text", "x-radio", "x-select", "x-select-default", "x-select-area",
];
const RELATION_KEEPER_DRIVERS = new Set(["x-radio", "x-select", "x-select-default"]);
const relationKeeper = { installed: false, protectedNames: new Set(), restoring: false, busy: false, again: false };

function isBirthReRegistrationForm() {
  return !!document.querySelector('x-radio[name="QuanHe"]') && !!document.querySelector('[name="soDKTruocDay"]');
}

const keeperText = (el) => String(el?.textContent || "").replace(/[▲▼▾▿]/g, "").replace(/\s+/g, " ").trim();
const keeperChoice = (el) => {
  const text = keeperText(el);
  return isPlaceholderOpt(norm(text)) ? "" : text;
};

// Giá trị đang hiện của một ô, đúng dạng các hàm điền nhận lại (chuỗi / dd/mm/yyyy / mã option / {tinh, xa}).
function readLegacyComponent(el) {
  const comp = el.tagName.toLowerCase();
  if (comp === "x-input" || comp === "x-input-number") return String(el.querySelector("input")?.value || "").trim();
  if (comp === "x-date" || comp === "x-date-text") {
    const attr = comp === "x-date" ? "name" : "id";
    const part = (suffix) => String(el.querySelector(`input[${attr}$="-${suffix}"]`)?.value || "").trim();
    const [day, month, year] = [part("day"), part("month"), part("year")];
    if (day && month && year) return `${day.padStart(2, "0")}/${month.padStart(2, "0")}/${year}`;
    return comp === "x-date-text" && year && !day && !month ? year : "";
  }
  if (comp === "x-radio") {
    const box = Array.from(el.querySelectorAll('input[type="checkbox"]')).find((b) => b.checked);
    return box ? String(box.id || "").split("-").pop() : "";
  }
  if (comp === "x-select") return keeperChoice(el.querySelector(".input-field-select"));
  if (comp === "x-select-default") return keeperChoice(el.querySelector('[id^="custom-select-default-"] div[tabindex]'));
  const widgets = Array.from(el.querySelectorAll('[id^="custom-select-"]'));
  if (!widgets.length) return String(selectAreaPlainTextInput(el, el.getAttribute("name"))?.value || "").trim();
  const area = {};
  for (const widget of widgets) {
    const role = areaRoleOf(widget);
    if (role && !(role in area)) area[role] = keeperChoice(widget.querySelector(".input-field-select"));
  }
  const detail = String(el.querySelector("input.input-field")?.value || "").trim();
  if (detail) area.diaChi = detail;
  return area.tinh || area.xa || area.diaChi ? area : "";
}

const keeperSame = (a, b) => JSON.stringify(a ?? "") === JSON.stringify(b ?? "");

function snapshotKeptFields() {
  const snap = new Map();
  for (const el of document.querySelectorAll(RELATION_KEEPER_COMPS.join(","))) {
    const name = el.getAttribute("name");
    if (!name || name === "QuanHe" || snap.has(name) || !relationKeeper.protectedNames.has(name)) continue;
    const value = readLegacyComponent(el);
    if (value !== "") snap.set(name, { name, comp: el.tagName.toLowerCase(), value });
  }
  return [...snap.values()];
}

// Chờ eForm dựng lại xong: DOM lặng 350ms (tối đa 3s).
function waitLegacySettle(maxMs = 3000, quietMs = 350) {
  return new Promise((resolve) => {
    let quiet = null;
    let cap = null;
    const observer = new MutationObserver(() => { clearTimeout(quiet); quiet = setTimeout(done, quietMs); });
    function done() {
      observer.disconnect();
      clearTimeout(quiet);
      clearTimeout(cap);
      resolve();
    }
    observer.observe(document.body, { childList: true, subtree: true, attributes: true, characterData: true });
    quiet = setTimeout(done, quietMs);
    cap = setTimeout(done, maxMs);
  });
}

// Ghi lại ô bị xóa / bị chép đè. Radio + dropdown trước (dựng lại khối phía sau), ô chữ / ngày sau; soát lại
// vì đổi tỉnh làm eForm xóa xã.
async function restoreKeptFields(snap) {
  relationKeeper.restoring = true;
  try {
    const ordered = [
      ...snap.filter((f) => RELATION_KEEPER_DRIVERS.has(f.comp)),
      ...snap.filter((f) => !RELATION_KEEPER_DRIVERS.has(f.comp)),
    ];
    for (let pass = 0; pass < 3; pass++) {
      let changed = false;
      for (const field of ordered) {
        const el = findNamedElement(field.comp, [field.name]).el;
        if (!el || keeperSame(readLegacyComponent(el), field.value)) continue;
        changed = true;
        // Khối địa bàn đã hết lượt điền của fillSelectArea sau lần điền đầu → gọi thẳng bộ điền widget.
        if (field.comp === "x-select-area" && typeof field.value === "object") await fillAreaWidgets(el, field.value);
        else await fillLegacyComponent(el, field);
        await sleep(RELATION_KEEPER_DRIVERS.has(field.comp) ? 250 : 40);
      }
      if (!changed) break;
      await sleep(500);
    }
  } finally {
    relationKeeper.restoring = false;
  }
}

function armLegacyRelationKeeper(fields, filledNames) {
  if (!isBirthReRegistrationForm()) return;
  for (const field of fields || []) {
    if (!filledNames.has(field.name)) continue;
    const found = findNamedElement(field.comp, fieldCandidates(field));
    if (found.el) relationKeeper.protectedNames.add(found.usedName);
  }
  if (relationKeeper.installed) return;
  relationKeeper.installed = true;
  // Người dùng gõ / chọn ở ô nào thì ô đó thành dữ liệu cần giữ (sự kiện thật, không phải lệnh của tool).
  const markEdited = (event) => {
    if (!event.isTrusted || relationKeeper.restoring) return;
    const name = event.target?.closest?.(RELATION_KEEPER_COMPS.join(","))?.getAttribute("name");
    if (name && name !== "QuanHe") relationKeeper.protectedNames.add(name);
  };
  document.addEventListener("input", markEdited, true);
  document.addEventListener("click", markEdited, true);
  // Chụp ở pha capture của pointerdown / phím — chạy TRƯỚC khi eForm xử lý lần đổi QuanHe.
  const onRelation = (event) => {
    if (!event.isTrusted || relationKeeper.restoring) return;
    if (event.type === "keydown" && event.key !== " " && event.key !== "Enter") return;
    if (!event.target?.closest?.('x-radio[name="QuanHe"]')) return;
    if (relationKeeper.busy) { relationKeeper.again = true; return; }
    const snap = snapshotKeptFields();
    if (!snap.length) return;
    relationKeeper.busy = true;
    (async () => {
      try {
        do {
          relationKeeper.again = false;
          await sleep(150);
          await waitLegacySettle();
          await restoreKeptFields(snap);
        } while (relationKeeper.again);
      } finally {
        relationKeeper.busy = false;
      }
    })();
  };
  document.addEventListener("pointerdown", onRelation, true);
  document.addEventListener("keydown", onRelation, true);
}

// Ô nằm lồng trong khối x-select-area mà KHÔNG có thẻ x-* bọc riêng (khối mẹ nuôi / cha nuôi của tờ khai nuôi con nuôi):
// ô ngày chỉ có ba ô con `<tên>-day/-month/-year`, ô tích chỉ có các checkbox cùng name, ô chọn thì không có name nào —
// BE gửi kèm `containers` (các khối có thể chứa ô, tùy trường hợp) + `label` (nhãn đứng trước ô) để tìm đúng dropdown
// trong khối đang hiện. Trả phần tử bọc để filler sẵn có (fillDate / fillRadio / fillSelect) dùng lại nguyên.
function findNestedLegacyControl(f) {
  const names = fieldCandidates(f);
  if (f.comp === "x-date") {
    const day = names.map((n) => document.querySelector(`input[name="${CSS.escape(n)}-day"]`)).find(Boolean);
    return day ? day.parentElement : null;
  }
  if (f.comp === "x-radio") {
    const box = names.map((n) => document.querySelector(`input[type="checkbox"][name="${CSS.escape(n)}"]`))
      .find(Boolean);
    return box ? box.parentElement : null;
  }
  if ((f.comp !== "x-select" && f.comp !== "x-select-default") || !f.label || !Array.isArray(f.containers)) return null;
  const wanted = foldLegacyChoice(f.label);
  const selector = f.comp === "x-select-default"
    ? '[id^="custom-select-default-"]'
    : '[id^="custom-select-"]:not([id^="custom-select-default-"])';
  for (const name of f.containers) {
    const area = document.querySelector(`x-select-area[name="${CSS.escape(name)}"]`);
    if (!area || !area.getClientRects().length) continue;
    for (const widget of area.querySelectorAll(selector)) {
      if (foldLegacyChoice(nestedControlLabel(widget)).includes(wanted)) return widget.parentElement;
    }
  }
  return null;
}

// Nhãn đứng ngay trước dropdown trong cùng ô bọc ("(15) Dân tộc:"), bỏ span giá trị ẩn.
function nestedControlLabel(widget) {
  for (let n = widget.previousElementSibling; n; n = n.previousElementSibling) {
    if (n.classList.contains("input-hidden") || n.classList.contains("hidden")) continue;
    const text = String(n.textContent || "").trim();
    if (text) return text;
  }
  return "";
}

async function fillForm(fields) {
  injectAutofillStyles();
  clearAutofillMarks();
  legacyFillRun++;   // mở lại hạn mức hai lượt điền cho mỗi khối địa chỉ
  const result = { filled: 0, notFound: [], errors: [] };
  const filledNames = new Set();

  const isBirthRelationshipForm = isLegacyBirthRelationshipForm(fields);
  const orderedFields = isBirthRelationshipForm ? orderLegacyFields(fields) : fields;
  for (const f of orderedFields) {
    // Tên cần thử: name chính + các alias (form khác phiên bản có thể đổi tên field).
    const candidates = fieldCandidates(f);

    // "raw": input trần theo name (vd SoLuong nằm trong x-select-area, không có x-input bọc)
    if (f.comp === "raw") {
      let el = findLegacyRawInput(f);
      // Ô nhập của option "Khác" chỉ được cổng dựng SAU khi ô tích vừa đổi sang "Khác" → chờ thêm
      // thay vì bỏ cuộc ngay, vì pass sửa lỗi chỉ retry field đã từng điền được.
      if (!el && hasLegacyOtherTextDriver(f)) {
        await waitFor(() => {
          el = findLegacyRawInput(f);
          return !!el;
        }, 3000, 100);
      }
      if (el) {
        setNativeValue(el, f.value, { typing: true, commit: true });
        markFilled(el.parentElement || el);
        result.filled++;
        filledNames.add(f.name);
      }
      else { result.notFound.push(f.name); console.warn(`[AutoFill] Không tìm thấy input[name="${f.name}"]`); }
      continue;
    }
    // Tìm container theo name chính rồi tới alias; ghi nhận tên KHỚP để filler dùng đúng.
    let found = findNamedElement(f.comp, candidates);
    // x-select-area động (vd khối "Số bản án/Quyết định ly hôn") chỉ được cổng render SAU KHI
    // field driver (x-select "Tình trạng hôn nhân") vừa chọn xong — container có thể CHƯA có
    // trong DOM ngay lúc này, nên chờ thêm thay vì bỏ cuộc ngay ở lần thử đầu.
    if (!found.el && f.comp === "x-select-area") {
      await waitFor(() => {
        found = findNamedElement(f.comp, candidates);
        return !!found.el;
      }, 3000, 100);
    }
    // Vẫn không thấy theo name → định vị qua chính ô con (xem guessDivorceDecisionContainer).
    if (!found.el && f.comp === "x-select-area") {
      let guessed = guessDivorceDecisionContainer(f);
      if (!guessed) {
        await waitFor(() => {
          guessed = guessDivorceDecisionContainer(f);
          return !!guessed;
        }, 3000, 100);
      }
      if (guessed) found = { el: guessed, usedName: f.name };
    }
    // Ô ghi tay của option "Khác" trong dropdown (render sau khi chọn "Khác") — tìm theo dropdown gốc.
    let compOverride = null;
    if (!found.el && f.otherOf) {
      let other = guessOtherTextOfSelect(f);
      if (!other) {
        await waitFor(() => {
          other = guessOtherTextOfSelect(f);
          return !!other;
        }, 3000, 100);
      }
      if (other && other.tagName === "INPUT") {
        setNativeValue(other, f.value, { typing: true, commit: true });
        markFilled(other.parentElement || other);
        result.filled++;
        filledNames.add(f.name);
        continue;
      }
      if (other) {
        found = { el: other, usedName: other.getAttribute("name") || f.name };
        if (other.tagName === "X-INPUT") compOverride = "x-input";
      }
    }
    // Ô lồng trong khối x-select-area không có thẻ x-* riêng (khối mẹ/cha nuôi) → tìm theo ô con / khối + nhãn.
    if (!found.el) {
      const nested = findNestedLegacyControl(f);
      if (nested) found = { el: nested, usedName: f.name };
    }
    const container = found.el;
    const usedName = found.usedName;
    if (!container) {
      result.notFound.push(f.name);
      console.warn(`[AutoFill] Không tìm thấy ${f.comp}[name="${f.name}"] (kể cả alias)`);
      continue;
    }
    const renamed = usedName === f.name ? f : { ...f, name: usedName };
    // compOverride: ô tìm được qua dropdown gốc là x-input, không còn là comp gốc (x-select-area)
    // mà BE gửi — không đổi comp thì filler chạy sai nhánh và trượt.
    const ff = compOverride ? { ...renamed, comp: compOverride } : renamed;
    try {
      const ok = await fillLegacyComponent(container, ff, { birthRelationshipForm: isBirthRelationshipForm });
      // Việc đánh dấu xanh giờ do từng filler tự làm cho element thực sự nhận giá trị,
      // tránh tô cả khối x-select-area khi chỉ có vài sub-widget được điền.
      if (ok) {
        result.filled++;
        filledNames.add(f.name);
      }
      else {
        result.notFound.push(f.name);
        markUnfilled(container);
        console.warn(`[AutoFill] Không điền được ${f.name}`);
      }
    } catch (e) {
      result.errors.push(f.name);
      console.warn(`[AutoFill] Lỗi điền ${f.name}:`, e);
    }
  }

  if (isBirthRelationshipForm) {
    // Chỉ mẫu khai sinh có QuanHe mới dùng pass kiểm tra trạng thái thật và guard nền.
    // Các thủ tục legacy khác giữ nguyên nhịp fill cũ để tránh thay đổi hành vi đã vận hành.
    await sleep(120);
    const repaired = await repairLostLegacyFields(fields, filledNames);
    for (const name of repaired) {
      result.notFound = removeResultName(result.notFound, name);
      result.errors = removeResultName(result.errors, name);
      if (!filledNames.has(name)) {
        result.filled++;
        filledNames.add(name);
      }
    }
  } else {
    await sleep(400);
    await reapplyEmptyTextFields(fields);
  }
  await applyLegacyMirrorFields(fields, result, filledNames);
  // Pass 3: x-date-text trong eform render ô con (day/month/year) TRỄ → thử lại có chờ.
  await retryLateDateTextFields(fields, result, filledNames);

  if (isBirthRelationshipForm) {
    // Màu phải phản ánh giá trị cuối trong DOM, không phản ánh việc extension từng gọi setValue.
    refreshRequestedLegacyMarks(fields);
  }
  // Quét toàn bộ form: ô nào còn rỗng (chưa được fill) → mark đỏ.
  markAllEmptyFieldsRed();
  // Field mặc định (default=true) → đổi viền XANH sang VÀNG (chạy sau cùng để không bị đè).
  markLegacyDefaultsYellow(fields);
  if (isBirthRelationshipForm) armLegacyStabilityGuard(fields, filledNames);
  armLegacyRelationKeeper(fields, filledNames);
  H.resolveAltNameGroups(result, fields);
  console.log("[AutoFill] Kết quả:", result);
  return result;
}

function markLegacyDefaultsYellow(fields) {
  for (const f of fields || []) {
    if (!f || !f.default) continue;
    // "raw": input trần theo name → đổi vàng ở parent (đúng phần tử nhánh fill đã tô xanh).
    if (f.comp === "raw") {
      const el = findLegacyRawInput(f);
      if (el) _convertGreenToYellow(el.parentElement || el);
      continue;
    }
    const found = findNamedElement(f.comp, fieldCandidates(f));
    if (found.el) _convertGreenToYellow(found.el);
  }
}

async function reapplyEmptyTextFields(fields) {
  const SIMPLE = ["x-input", "x-input-number", "x-date", "x-date-text", "raw"];
  for (const f of fields) {
    if (!SIMPLE.includes(f.comp)) continue;
    const names = fieldCandidates(f);

    if (f.comp === "raw") {
      const el = findNamedElement("input", names).el;
      if (el && (!el.value || !el.value.trim())) setNativeValue(el, f.value);
      continue;
    }
    const found = findNamedElement(f.comp, names);
    const container = found.el;
    const usedName = found.usedName;
    if (!container) continue;
    const inp = container.querySelector("input");
    if (inp && inp.value && inp.value.trim()) continue;
    const ff = usedName === f.name ? f : { ...f, name: usedName };
    if (f.comp === "x-date") fillDate(container, ff);
    else if (f.comp === "x-date-text") fillDateText(container, ff);
    else fillInput(container, ff);
  }
}

async function retryLateDateTextFields(fields, result, filledNames) {
  const targets = fields.filter(
    (f) => f.comp === "x-date-text" && f.value && !filledNames.has(f.name)
  );
  if (!targets.length) return;

  const pending = () => targets.some((f) => !filledNames.has(f.name));
  for (let round = 0; round < 8 && pending(); round++) {
    for (const f of targets) {
      if (filledNames.has(f.name)) continue;
      const found = findNamedElement(f.comp, fieldCandidates(f));
      const c = found.el;
      if (!c) continue;

      const year = c.querySelector('input[id$="-year"]');
      if (year && year.value && year.value.trim()) {
        // Đã có giá trị (ta/form điền) → coi như xong.
        markFilled(c.querySelector('input[id$="-day"]')?.parentElement || c);
        markFilled(c);
      } else if (c.querySelector('input[id$="-day"]')) {
        const ff = found.usedName === f.name ? f : { ...f, name: found.usedName };
        if (!fillDateText(c, ff)) continue;
        markFilled(c);
      } else {
        continue; // ô con chưa render → chờ vòng sau
      }
      result.notFound = removeResultName(result.notFound, f.name);
      result.filled++;
      filledNames.add(f.name);
    }
    if (pending()) await sleep(500);
  }
}

function fillInput(container, f) {
  const escaped = CSS.escape(f.name);
  const containers = Array.from(document.querySelectorAll(`x-input[name="${escaped}"], x-input-number[name="${escaped}"]`));
  const targets = containers.length ? containers : [container];
  let any = false;
  for (const target of targets) {
    const el = target.querySelector(`input[name="${escaped}"]`) || target.querySelector("input");
    if (!el) continue;
    setNativeValue(el, f.value, { typing: true, commit: true });
    markFilled(el.parentElement || el);
    any = true;
  }
  return any;
}

function fillDate(container, f) {
  const [dd, mm, yyyy] = f.value.split("/");
  if (!dd || !mm || !yyyy) return false;
  const day = container.querySelector(`input[name="${f.name}-day"]`);
  const month = container.querySelector(`input[name="${f.name}-month"]`);
  const year = container.querySelector(`input[name="${f.name}-year"]`);
  const dateInput = container.querySelector(`input[name="${f.name}-name-date-input"]`);
  let any = false;
  if (day) { setNativeValue(day, dd); any = true; }
  if (month) { setNativeValue(month, mm); any = true; }
  if (year) { setNativeValue(year, yyyy); any = true; }
  if (dateInput) { setNativeValue(dateInput, `${yyyy}-${mm}-${dd}`); any = true; }
  if (any) markFilled((day || month || year)?.parentElement || container);
  return any;
}

function fillDateText(container, f) {
  const day = container.querySelector('input[id$="-day"]');
  const month = container.querySelector('input[id$="-month"]');
  const year = container.querySelector('input[id$="-year"]');
  const raw = String(f.value || "").trim();
  let dd = "", mm = "", yyyy = "";

  const full = raw.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  const yearOnly = raw.match(/^\d{4}$/);
  if (full) {
    dd = full[1].padStart(2, "0");
    mm = full[2].padStart(2, "0");
    yyyy = full[3];
  } else if (yearOnly) {
    yyyy = raw;
  } else {
    return false;
  }

  let any = false;
  if (day && dd) { setNativeValue(day, dd, { typing: true, commit: true }); any = true; }
  if (month && mm) { setNativeValue(month, mm, { typing: true, commit: true }); any = true; }
  if (year && yyyy) { setNativeValue(year, yyyy, { typing: true, commit: true }); any = true; }
  if (any) markFilled((day || month || year)?.parentElement || container);
  return any;
}

function fillRadio(container, f) {
  const boxes = Array.from(container.querySelectorAll('input[type="checkbox"]'));
  if (!boxes.length) return false;
  const isBirthRelation = legacyFieldHasName(f, LEGACY_BIRTH_RELATION_NAME)
    && boxes.some((box) => /-(BanThan|ChaDe|MeDe)$/i.test(String(box.id || "")));

  const wanted = norm(String(f.value));
  const target = isBirthRelation
    ? findLegacyRadioTarget(container, f.value)
    : boxes.find((box) => {
        if (box.id.toLowerCase().endsWith("-" + String(f.value).toLowerCase())) return true;
        const label = container.querySelector(`label[for="${CSS.escape(box.id)}"]`);
        return label && norm(label.textContent) === wanted;
      });
  if (!target) return false;

  if (!isBirthRelation) {
    // Giữ nguyên hành vi cũ cho toàn bộ radio của các thủ tục khác.
    boxes.forEach((box) => {
      if (box !== target && box.checked) {
        box.checked = false;
        box.dispatchEvent(new Event("change", { bubbles: true }));
      }
    });
    if (!target.checked) target.click();
    target.checked = true;
    target.dispatchEvent(new Event("change", { bubbles: true }));
    const label = container.querySelector(`label[for="${CSS.escape(target.id)}"]`);
    markFilled(label || target);
    return true;
  }

  // Không phát change khi option đã đúng. Một số eForm dùng QuanHe làm driver và sẽ xóa
  // toàn bộ khối con/cha/mẹ sau mỗi change, kể cả giá trị thực tế không đổi.
  if (target.checked) {
    const currentLabel = container.querySelector(`label[for="${CSS.escape(target.id)}"]`);
    markFilled(currentLabel || target);
    return true;
  }

  // click() đã phát chuỗi click/input/change như thao tác thật; không phát change lần hai.
  // Riêng QuanHe, chỉ click đúng option như người dùng; chính web-component sẽ bỏ option cũ.
  // Nếu tự change option cũ trước rồi click option mới, cổng sẽ reset khối nhân thân hai lần.
  target.click();
  // Fallback cho bản web-component chặn click tổng hợp nhưng vẫn cho phép cập nhật checkbox.
  if (!target.checked) {
    target.checked = true;
    target.dispatchEvent(new Event("change", { bubbles: true }));
  }
  const lbl = container.querySelector(`label[for="${CSS.escape(target.id)}"]`);
  markFilled(lbl || target);
  return true;
}

const isPlaceholderOpt = (t) =>
  !t || t.includes("không tìm thấy") || t === "-- chọn --" || t === "-- chon --";

// Khớp option địa bàn không phân biệt dấu. Một số form legacy tự lọc option
// theo chuỗi có dấu, trong khi OCR có thể đọc "Hướng" thay vì "Hương".
// Chuẩn hóa cả dấu gạch để tên phường sáp nhập có hậu tố "- Đà Lạt" vẫn khớp.
function foldLegacyChoice(value) {
  return String(value || "")
    .replace(/Đ/g, "D")
    .replace(/đ/g, "d")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/\s*[-–—‐‑]+\s*/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

// Dân tộc Bru - Vân Kiều: mỗi cổng ghi một kiểu ("Bru Vân Kiều", "Bru-Vân Kiều", "Bru - Vân Kiều"), giấy tờ có khi chỉ
// ghi "Bru" / "Vân Kiều" → coi là một; ô có gõ lọc thì gõ "Bru" rồi chọn option tên chính (không chọn nhóm địa phương
// "Bru Vân Kiều (Bru)").
function laBruVanKieu(value) {
  const key = foldLegacyChoice(value).replace(/[^a-z0-9]/g, "");
  return key === "bru" || key === "bruvankieu" || key === "vankieu";
}

async function pickInWidget(root, value, { markMissing = true } = {}) {
  const header = root.querySelector(".input-field-select");
  if (!header) return false;
  header.click();
  const want = norm(value);
  const bru = laBruVanKieu(value);
  const getOpts = () => {
    const box = root.querySelector(".input-field-select-options");
    return box ? Array.from(box.querySelectorAll("div")) : [];
  };
  const match = () => {
    const opts = getOpts().filter((o) => !isPlaceholderOpt(norm(o.textContent)));
    return opts.find((o) => norm(o.textContent) === want) ||
           (bru ? opts.find((o) => laBruVanKieu(o.textContent)) : null) ||
           opts.find((o) => norm(o.textContent).includes(want));
  };

  // Chờ option thật xuất hiện (list có thể load AJAX sau khi mở)
  await waitFor(() => getOpts().some((o) => !isPlaceholderOpt(norm(o.textContent))), 3000);

  // 1) Thử khớp trên danh sách ĐẦY ĐỦ (không gõ search) — quan trọng cho Quốc gia,
  //    vì bộ lọc của dropdown có thể khắt khe dấu/hoa-thường và lọc sạch hết.
  let target = match();

  // 2) Nếu chưa thấy và có ô tìm kiếm: lọc rồi khớp; nếu lọc ra rỗng thì xóa search, quét lại.
  if (!target) {
    const search = root.querySelector('input[placeholder="Tìm kiếm..."]');
    if (search) {
      setNativeValue(search, bru ? "Bru" : value);
      await waitFor(() => match() ||
        getOpts().some((o) => norm(o.textContent).includes("không tìm thấy")), 2000);
      target = match();
      if (!target) { setNativeValue(search, ""); await sleep(400); target = match(); }
    } else {
      await waitFor(() => match(), 1500);
      target = match();
    }
  }

  if (!target) {
    console.warn(`[AutoFill] pickInWidget: không khớp "${value}". Option hiện có:`,
      getOpts().map((o) => o.textContent.trim()).filter(Boolean).slice(0, 20));
    header.click();
    // markMissing=false: khối địa chỉ ở lượt điền đầu còn một lượt nữa sau khi tick lại ô phạm vi,
    // tô đỏ ngay bây giờ chỉ làm ô nháy đỏ rồi xanh — để lượt cuối quyết định màu.
    if (markMissing) markUnfilled(root.querySelector(".input-field-select") || root);
    return false;
  }
  target.click();
  await sleep(150);
  markFilled(root.querySelector(".input-field-select") || root);
  return true;
}

async function fillSelect(container, f) {
  const cs = container.querySelector('[id^="custom-select-"]');
  if (!cs) return false;
  return pickInWidget(cs, f.value);
}

function normalizeAreaValue(v) {
  if (!v) return {};
  if (!Array.isArray(v.selects)) return v;
  const out = { diaChi: v.diaChi };
  for (const s of v.selects) {
    const n = norm(s);
    if (!n) continue;
    if (n === "việt nam" || n.includes("quốc gia") || n.includes("country")) out.quocGia = s;
    else if (n.includes("tỉnh") || n.includes("thành phố") || /\btp\b/.test(n)) out.tinh = s;
    else if (n.includes("xã") || n.includes("phường") || n.includes("thị trấn")) out.xa = s;
  }
  return out;
}

function areaRoleOf(widget) {
  const ctx = norm(widget.parentElement ? widget.parentElement.textContent : "");
  if (ctx.includes("tỉnh") || ctx.includes("thành phố")) return "tinh";
  if (ctx.includes("xã") || ctx.includes("phường")) return "xa";
  return "quocGia";
}

// Nhãn hiển thị gần nhất của một ô nhập. Leo cha tới khi gặp text không rỗng và còn ĐỦ NGẮN —
// leo cao hơn thì textContent gộp cả khối và nhãn nào cũng "khớp".
function nearbyLabelText(node, maxUp = 4, maxLen = 200) {
  let el = node;
  for (let up = 0; up < maxUp && el; up += 1) {
    el = el.parentElement;
    const text = norm(el?.textContent || "");
    if (text && text.length <= maxLen) return text;
  }
  return "";
}

function closestCommonAncestor(nodes) {
  let node = nodes[0]?.parentElement || null;
  while (node && !nodes.every((n) => node.contains(n))) node = node.parentElement;
  return node;
}

// Nới container lên tới khi bọc ĐỦ cả ba ô. closest("div") hay cha của một ô duy nhất thường chỉ
// bọc RIÊNG dòng đó — điền được ô số rồi bỏ sót ngày cấp và cơ quan cấp. Dừng ngay khi đã thấy ô
// ngày hoặc đã có từ 3 ô nhập trở lên, để không nới ra ngoài khối.
function widenToDivorceBlock(container, maxUp = 3) {
  let node = container;
  for (let up = 0; up < maxUp && node?.parentElement; up += 1) {
    const hasDate = node.querySelector('x-date, input[name$="-day"], input[id$="-day"], input[type="date"]');
    const inputs = node.querySelectorAll('input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"]), textarea');
    if (hasDate || inputs.length >= 3) break;
    node = node.parentElement;
  }
  return node || container;
}

// Ô nhập của khối bản án/quyết định ly hôn thuộc ĐÚNG một bên, tìm theo NHÃN chứ không theo name.
// Phạm vi của bên được chặn bằng chính dropdown "Tình trạng hôn nhân" của hai bên: khối bản án
// luôn nằm ngay sau dropdown của bên mình và trước dropdown của bên kia.
function divorceDecisionInputsByLabel(side) {
  const other = side === "Nam" ? "Nu" : "Nam";
  const self = findNamedElement("x-select", [`LoaiTinhTrangHonNhan_Ben${side}`]).el;
  if (!self) return [];
  const otherSelect = findNamedElement("x-select", [`LoaiTinhTrangHonNhan_Ben${other}`]).el;
  // Chỉ dùng dropdown bên kia làm biên khi nó đứng SAU bên này (bên nữ ở mục I, bên nam ở mục II).
  const boundary = otherSelect && otherSelect !== self
    && (self.compareDocumentPosition(otherSelect) & Node.DOCUMENT_POSITION_FOLLOWING)
    ? otherSelect : null;

  return Array.from(document.querySelectorAll("input, textarea")).filter((node) => {
    const type = String(node.getAttribute("type") || "").toLowerCase();
    if (type === "hidden" || type === "file" || type === "checkbox" || type === "radio") return false;
    if (!(self.compareDocumentPosition(node) & Node.DOCUMENT_POSITION_FOLLOWING)) return false;
    if (boundary && (boundary.compareDocumentPosition(node) & Node.DOCUMENT_POSITION_FOLLOWING)) return false;
    return nearbyLabelText(node).includes("bản án");
  });
}

// Fallback khi KHÔNG tìm được container theo name (cổng không đặt name TTHN_LyHonBenNam/BenNu lên
// x-select-area, hoặc khối chỉ render sau khi dropdown tình trạng hôn nhân vừa đổi): định vị qua
// chính ô con. Chỉ áp dụng cho field mang dữ liệu bản án/quyết định ly hôn.
function guessDivorceDecisionContainer(field) {
  const value = field?.value;
  const looksLikeDivorceDecision = value && typeof value === "object" && (
    "soBanAnQuyetDinhLyHon" in value ||
    "ngayCapBanAnQuyetDinhLyHon" in value ||
    "coQuanCapBanAnQuyetDinhLyHon" in value
  );
  if (!looksLikeDivorceDecision) return null;
  const suffixMatch = /Ben(Nam|Nu)$/.exec(String(field.name || ""));
  if (!suffixMatch) return null;
  const side = suffixMatch[1];

  // Tên thật xác nhận trên cổng cho thủ tục Đăng ký kết hôn trong nước.
  const anchorInput = document.querySelector(`input[name="${CSS.escape(`Ben${side}_SoBanAn`)}"]`);
  if (anchorInput) {
    const byName = anchorInput.closest("x-select-area")
      || anchorInput.closest("div")
      || anchorInput.parentElement;
    return widenToDivorceBlock(byName);
  }

  // Tầng CUỐI: neo theo nhãn. Tên input khác nhau giữa các thủ tục (kết hôn trong nước dùng
  // BenNam_SoBanAn/BenNu_SoBanAn; bản CÓ YẾU TỐ NƯỚC NGOÀI đặt tên khác) nhưng ba nhãn
  // "Số bản án/Quyết định ly hôn", "Ngày cấp bản án…", "Cơ quan cấp bản án…" thì giữ nguyên.
  const labelled = divorceDecisionInputsByLabel(side);
  if (!labelled.length) return null;
  const container = labelled.length > 1
    ? closestCommonAncestor(labelled)
    : labelled[0].parentElement;
  return widenToDivorceBlock(container || labelled[0].parentElement);
}

// Khớp TỪNG ô trong khối bản án theo NHÃN. Chắc hơn đếm thứ tự: cổng có thể đổi tên input giữa
// các thủ tục (kết hôn trong nước vs có yếu tố nước ngoài) hoặc chèn thêm ô, lúc đó đếm là lệch.
function divorceControlsByLabel(container) {
  const found = { number: null, date: null, agency: null };
  for (const node of container.querySelectorAll("input, textarea")) {
    const type = String(node.getAttribute("type") || "").toLowerCase();
    if (type === "hidden" || type === "file" || type === "checkbox" || type === "radio") continue;
    const label = nearbyLabelText(node);
    if (!label.includes("bản án")) continue;
    if (label.includes("ngày cấp")) {
      found.date = found.date || node.closest("x-date") || node.parentElement;
    } else if (label.includes("cơ quan cấp")) {
      found.agency = found.agency || node;
    } else if (label.includes("số bản án")) {
      found.number = found.number || node;
    }
  }
  return found;
}

function hasDivorceDecisionAreaValue(data) {
  return !!(
    data &&
    (
      data.soBanAnQuyetDinhLyHon ||
      data.ngayCapBanAnQuyetDinhLyHon ||
      data.coQuanCapBanAnQuyetDinhLyHon ||
      data.voChongHoTen ||  // vùng "đang có vợ/chồng" (=2) có thêm tên vợ/chồng
      // vùng =5 ("Từ ngày… đến ngày… chưa ĐKKH với ai; hiện tại đang có vợ/chồng"): thêm hai mốc
      // thời gian của khoảng cần xác nhận.
      data.thoiDiemBatDau ||
      data.thoiDiemKetThuc
    )
  );
}

function selectAreaTextControls(container) {
  const controls = [];
  for (const node of container.querySelectorAll("x-input, x-input-number, textarea, input")) {
    const tag = node.tagName.toLowerCase();
    if (tag === "input") {
      const type = String(node.getAttribute("type") || "").toLowerCase();
      const name = String(node.getAttribute("name") || "");
      if (type === "hidden" || type === "file" || type === "checkbox" || type === "radio") continue;
      if (node.closest("x-input, x-input-number, x-date")) continue;
      if (/-day$|-month$|-year$|-name-date-input$/.test(name)) continue;
    }
    controls.push(node);
  }
  return controls;
}

function setGenericTextControl(control, value) {
  if (!control || value == null || value === "") return false;
  const input = control.matches?.("textarea,input")
    ? control
    : control.querySelector("input, textarea");
  if (!input) return false;
  setNativeValue(input, value, { typing: true, commit: true });
  markFilled(input.parentElement || input);
  return true;
}

function selectAreaDateControls(container) {
  const controls = Array.from(container.querySelectorAll("x-date"));
  if (controls.length) return controls;
  const dateInputs = Array.from(container.querySelectorAll('input[type="date"], input[id$="-day"], input[name$="-day"]'))
    .filter((node) => !node.closest("x-input, x-input-number"));
  return dateInputs.map((node) => node.closest("div") || node.parentElement || node);
}

/**
 * Tìm ô ngày theo NHÃN dài đứng cạnh nó, thay vì đếm thứ tự.
 *
 * Vùng =5 có ba ô ngày ("Ngày cấp giấy chứng nhận kết hôn", "Thời điểm bắt đầu…", "Thời điểm kết
 * thúc…") nên đếm thứ tự lệch ngay: ô ngày cấp nuốt mất mốc bắt đầu, rồi field raw ngayCapGiayTo-*
 * ghi đè lên nó, kết quả là mốc bắt đầu biến mất còn mốc kết thúc nhảy vào ô bắt đầu. Nhãn "thời
 * điểm bắt đầu/kết thúc" là chuỗi dài, riêng biệt — khớp chắc hơn hẳn.
 */
function findLabelledDateControl(controls, keyword) {
  const want = norm(keyword);
  for (const control of controls) {
    let node = control;
    for (let up = 0; up < 4 && node; up += 1) {
      node = node.parentElement;
      const text = norm(node?.textContent || "");
      if (!text) continue;
      // Kiểm tra dừng phải chạy TRƯỚC: leo tới khối bọc cả vùng thì text đã gộp mọi nhãn, khớp ở
      // đó sẽ trả về đúng ô đầu danh sách (ô "Ngày cấp giấy chứng nhận kết hôn") — sai hoàn toàn.
      if (text.includes("thời điểm bắt đầu") && text.includes("thời điểm kết thúc")) break;
      if (text.includes(want)) return control;
    }
  }
  return null;
}


function setGenericDateControl(control, value) {
  const raw = String(value || "").trim();
  const m = raw.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (!control || !m) return false;
  const dd = m[1].padStart(2, "0");
  const mm = m[2].padStart(2, "0");
  const yyyy = m[3];
  const day = control.querySelector?.('input[id$="-day"], input[name$="-day"]');
  const month = control.querySelector?.('input[id$="-month"], input[name$="-month"]');
  const year = control.querySelector?.('input[id$="-year"], input[name$="-year"]');
  const dateInput = control.querySelector?.('input[type="date"], input[id$="-id-date-input"], input[name$="-name-date-input"]');
  let any = false;
  if (day) { setNativeValue(day, dd, { typing: true, commit: true }); any = true; }
  if (month) { setNativeValue(month, mm, { typing: true, commit: true }); any = true; }
  if (year) { setNativeValue(year, yyyy, { typing: true, commit: true }); any = true; }
  if (dateInput) { setNativeValue(dateInput, `${yyyy}-${mm}-${dd}`, { typing: true, commit: true }); any = true; }
  if (any) markFilled((day || month || year || dateInput)?.parentElement || control);
  return any;
}

function isPlainSelectAreaValue(value) {
  if (value == null) return false;
  if (typeof value === "string" || typeof value === "number") {
    return String(value).trim() !== "";
  }
  return false;
}

function selectAreaPlainTextInput(container, name) {
  const directNames = [name, `Nhap${name}`].filter(Boolean);
  for (const n of directNames) {
    const input = container.querySelector(`input[name="${CSS.escape(n)}"]`);
    if (input) return input;
  }
  return (
    container.querySelector('input[name^="Nhap"]') ||
    container.querySelector('input[placeholder*="Nhập"]') ||
    container.querySelector("input.input-field")
  );
}

// Ô nhập của vùng "Khác" (vd NhapDanTocBenNuKhac) được eForm để display:none cho tới khi dropdown đi
// trước đổi sang "Khác". Ghi vào lúc ô còn ẩn thì eForm bật hiện ô là XÓA giá trị → ô trống viền đỏ.
// Chờ ô hiện rồi mới ghi, và ghi lại nếu vừa ghi xong đã bị xóa.
async function fillPlainTextSelectArea(container, f) {
  const text = String(f.value ?? "").trim();
  if (!text) return false;
  const liveInput = () => selectAreaPlainTextInput(container, f.name);
  if (!liveInput()) return false;
  await waitFor(() => {
    const el = liveInput();
    return el && isVisible(el);
  }, 2500, 100);
  let input = liveInput();
  for (let attempt = 0; attempt < 3 && input; attempt++) {
    setNativeValue(input, text, { typing: true, commit: true });
    await sleep(250);
    input = liveInput();
    if (input && String(input.value || "").trim() === text) break;
  }
  if (!input || String(input.value || "").trim() !== text) return false;
  const display = input.parentElement?.querySelector(".hidden");
  if (display) display.textContent = text;
  markFilled(input.parentElement || input);
  return true;
}

function fillDivorceDecisionAreaByKnownNames(container, data) {
  const used = new Set();
  let any = false;
  // Vùng động =2 có ô này; vùng ly hôn/góa (=3/=4) không có nên selector tự bỏ qua.
  const spouseInput = container.querySelector('input[name="voChongHoTen"]');
  if (spouseInput && data.voChongHoTen) {
    setNativeValue(spouseInput, data.voChongHoTen, { typing: true, commit: true });
    markFilled(spouseInput.parentElement || spouseInput);
    used.add(spouseInput);
    any = true;
  }
  // "soGiayTo" = tên dùng ở thủ tục Xác nhận TTHN; "*_SoBanAn" (vd BenNam_SoBanAn/BenNu_SoBanAn)
  // = tên thật trên cổng cho thủ tục Đăng ký kết hôn — khớp CẢ HAI cho chắc.
  const numberInput = container.querySelector('input[name="soGiayTo"], input[name$="_SoBanAn"]');
  const numberHandled = !!(numberInput && data.soBanAnQuyetDinhLyHon);
  if (numberHandled) {
    setNativeValue(numberInput, data.soBanAnQuyetDinhLyHon, { typing: true, commit: true });
    markFilled(numberInput.parentElement || numberInput);
    used.add(numberInput);
    any = true;
  }

  const dateValue = String(data.ngayCapBanAnQuyetDinhLyHon || "").trim();
  const dateMatch = dateValue.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  let dateHandled = false;
  if (dateMatch) {
    const dd = dateMatch[1].padStart(2, "0");
    const mm = dateMatch[2].padStart(2, "0");
    const yyyy = dateMatch[3];
    const day = container.querySelector('input[name="ngayCapGiayTo-day"]');
    const month = container.querySelector('input[name="ngayCapGiayTo-month"]');
    const year = container.querySelector('input[name="ngayCapGiayTo-year"]');
    const dateInput = container.querySelector('input[name="ngayCapGiayTo-name-date-input"]');
    if (day) { setNativeValue(day, dd, { typing: true, commit: true }); used.add(day); any = true; dateHandled = true; }
    if (month) { setNativeValue(month, mm, { typing: true, commit: true }); used.add(month); any = true; dateHandled = true; }
    if (year) { setNativeValue(year, yyyy, { typing: true, commit: true }); used.add(year); any = true; dateHandled = true; }
    if (dateInput) { setNativeValue(dateInput, `${yyyy}-${mm}-${dd}`, { typing: true, commit: true }); used.add(dateInput); any = true; dateHandled = true; }
    if (day || month || year || dateInput) markFilled((day || month || year || dateInput).parentElement || container);
  }

  const agencyInput = container.querySelector('input[name="coQuanCapGiayTo"]');
  const agencyHandled = !!(agencyInput && data.coQuanCapBanAnQuyetDinhLyHon);
  if (agencyHandled) {
    setNativeValue(agencyInput, data.coQuanCapBanAnQuyetDinhLyHon, { typing: true, commit: true });
    markFilled(agencyInput.parentElement || agencyInput);
    used.add(agencyInput);
    any = true;
  }
  return { any, used, numberHandled, dateHandled, agencyHandled };
}

async function fillDivorceDecisionArea(container, data) {
  await waitFor(() => container.querySelector("x-input, x-date, input, textarea"), 3500);
  const byName = fillDivorceDecisionAreaByKnownNames(container, data);
  let any = byName.any;

  // Tầng 2 — theo NHÃN, chạy trước khi phải suy theo vị trí. Chỉ đụng ô tầng tên chưa xử lý.
  const labelled = divorceControlsByLabel(container);
  if (data.soBanAnQuyetDinhLyHon && !byName.numberHandled && labelled.number) {
    setNativeValue(labelled.number, data.soBanAnQuyetDinhLyHon, { typing: true, commit: true });
    markFilled(labelled.number.parentElement || labelled.number);
    byName.used.add(labelled.number);
    byName.numberHandled = true;
    any = true;
  }
  if (data.ngayCapBanAnQuyetDinhLyHon && !byName.dateHandled && labelled.date) {
    if (setGenericDateControl(labelled.date, data.ngayCapBanAnQuyetDinhLyHon)) {
      byName.used.add(labelled.date);
      byName.dateHandled = true;
      any = true;
    }
  }
  if (data.coQuanCapBanAnQuyetDinhLyHon && !byName.agencyHandled && labelled.agency) {
    setNativeValue(labelled.agency, data.coQuanCapBanAnQuyetDinhLyHon, { typing: true, commit: true });
    markFilled(labelled.agency.parentElement || labelled.agency);
    byName.used.add(labelled.agency);
    byName.agencyHandled = true;
    any = true;
  }

  // Tầng 3 — suy theo thứ tự hiển thị: Số bản án -> Ngày cấp -> Cơ quan cấp. Ô nào hai tầng trên
  // ĐÃ xử lý thì loại khỏi danh sách, nếu không index lệch và ô ngày bị điền đè lần hai.
  const isUsed = (el) => byName.used.has(el)
    || [...byName.used].some((node) => el?.contains?.(node));
  const textControls = selectAreaTextControls(container).filter((el) => !isUsed(el));
  const dateControls = selectAreaDateControls(container).filter((el) => !isUsed(el));

  if (data.soBanAnQuyetDinhLyHon && !byName.numberHandled) {
    any = setGenericTextControl(textControls.shift(), data.soBanAnQuyetDinhLyHon) || any;
  }
  if (data.ngayCapBanAnQuyetDinhLyHon && !byName.dateHandled) {
    if (dateControls.length) {
      any = setGenericDateControl(dateControls.shift(), data.ngayCapBanAnQuyetDinhLyHon) || any;
    } else {
      // Không có control ngày riêng → ô ngày thực chất là input text thường (đã nằm trong
      // textControls), lấy đúng slot kế tiếp.
      any = setGenericTextControl(textControls.shift(), data.ngayCapBanAnQuyetDinhLyHon) || any;
    }
  }
  if (data.coQuanCapBanAnQuyetDinhLyHon && !byName.agencyHandled) {
    any = setGenericTextControl(textControls.shift(), data.coQuanCapBanAnQuyetDinhLyHon) || any;
  }

  // Vùng =5 có THÊM hai ô ngày: "Thời điểm bắt đầu/kết thúc của khoảng thời gian mong muốn xác nhận
  // chưa đăng ký kết hôn với ai". Tên DOM của hai ô này chưa được xác nhận trên cổng nên KHÔNG đoán
  // tên — ưu tiên khớp theo NHÃN, hụt mới suy theo VỊ TRÍ.
  // Ô "Ngày cấp giấy chứng nhận kết hôn" do các field raw ngayCapGiayTo-* điền ở tầng trên nên KHÔNG
  // nằm trong `used` của vùng này — loại theo cả name lẫn id (eForm đặt tên bằng id ở nhiều ô).
  const positional = dateControls.filter(
    (el) => !el?.querySelector?.('input[name^="ngayCapGiayTo"], input[id^="ngayCapGiayTo"]')
  );
  const usedPeriod = new Set();
  const takePeriodControl = (label) => {
    const free = dateControls.filter((el) => !usedPeriod.has(el));
    const byLabel = findLabelledDateControl(free, label);
    if (byLabel) { usedPeriod.add(byLabel); return byLabel; }
    const next = positional.find((el) => !usedPeriod.has(el));
    if (next) usedPeriod.add(next);
    return next || null;
  };
  for (const [label, value] of [
    ["thời điểm bắt đầu", data.thoiDiemBatDau],
    ["thời điểm kết thúc", data.thoiDiemKetThuc],
  ]) {
    if (!value) continue;
    const control = takePeriodControl(label);
    if (!control) break;
    any = setGenericDateControl(control, value) || any;
  }
  return any;
}

async function fillSelectArea(container, f) {
  if (isPlainSelectAreaValue(f.value)) {
    await waitFor(() => selectAreaPlainTextInput(container, f.name), 1500);
    return fillPlainTextSelectArea(container, f);
  }

  const data = normalizeAreaValue(f.value);
  if (hasDivorceDecisionAreaValue(data)) {
    return fillDivorceDecisionArea(container, data);
  }
  // Không có Tỉnh/Xã để đối chiếu thì không kết luận được khối đúng hay sai → điền một lượt như cũ.
  if (!data.tinh && !data.xa) return fillAreaWidgets(container, data);

  const state = legacyAreaFillState(container);
  // ĐÃ ĐIỀN ĐƯỢC: giữ nguyên khối xanh — không tick lại ô phạm vi, không chọn lại dropdown.
  if (state.fills && legacyAreaRolesFilled(container, data) && legacyAreaDetailFilled(container, data)) {
    return true;
  }
  // Hết hai lượt mà vẫn trượt → dừng, nhường cho pass đánh dấu cuối cùng tô đỏ.
  if (state.fills >= LEGACY_AREA_MAX_FILLS) return false;

  // LƯỢT 1 — chưa phân biệt được "cổng dựng hỏng khối" với "khối render chậm" nên KHÔNG tô đỏ:
  // còn nguyên một lượt điền nữa sau khi tick lại ô phạm vi, tô đỏ bây giờ chỉ làm khối nháy đỏ.
  state.fills++;
  const any = await fillAreaWidgets(container, data, { markMissing: false });
  if (legacyAreaRolesFilled(container, data)) return any;
  // Tỉnh đã vào, chỉ Xã trượt → khối KHÔNG hỏng (danh sách xã nạp chậm, hoặc xã cũ đã sáp nhập không còn
  // trên cổng). Tick lại ô phạm vi làm cổng xóa trắng cả khối, mất luôn Tỉnh vừa điền → chỉ chọn lại Xã
  // MỘT lần; vẫn trượt thì giữ nguyên Tỉnh + Địa chỉ, tô đỏ riêng ô Xã cho người dùng tự chọn.
  if (data.tinh && data.xa && legacyAreaRoleFilled(container, data, "tinh")) {
    state.fills = LEGACY_AREA_MAX_FILLS;
    await retryLegacyAreaWard(container, data);
    return true;
  }
  if (!(await resetLegacyAreaScope(container))) {
    // Không tìm được ô "Trong nước/Khác" để tick lại thì điền lần 2 cũng ra kết quả cũ → tô đỏ luôn.
    state.fills = LEGACY_AREA_MAX_FILLS;
    markMissingAreaRoles(container, data);
    return any;
  }
  // Tick lại có thể làm cổng dựng phần tử MỚI → lấy lại khối theo name trước khi điền lần 2.
  let fresh = container;
  if (!container.isConnected) {
    fresh = findNamedElement("x-select-area", fieldCandidates(f)).el || container;
  }
  // LƯỢT 2 là lượt cuối → tô bình thường: vào được thì xanh, vẫn trượt thì đỏ.
  state.fills = LEGACY_AREA_MAX_FILLS;
  legacyAreaFillState(fresh).fills = LEGACY_AREA_MAX_FILLS;
  const retried = await fillAreaWidgets(fresh, data);
  return any || retried;
}

function legacyAreaWidgetsByRole(container) {
  const byRole = {};
  for (const widget of container.querySelectorAll('[id^="custom-select-"]')) {
    const role = areaRoleOf(widget);
    if (role && !byRole[role]) byRole[role] = widget;
  }
  return byRole;
}

function legacyAreaRoleFilled(container, data, role) {
  const widget = legacyAreaWidgetsByRole(container)[role];
  return !!widget && legacyChoiceMatches(widget.querySelector(".input-field-select")?.textContent, data[role]);
}

// Tỉnh/Xã đã chọn đúng chưa — dùng để biết có phải dựng lại khối địa chỉ rồi điền lần 2 không.
function legacyAreaRolesFilled(container, data) {
  return ["tinh", "xa"].every((role) => !data[role] || legacyAreaRoleFilled(container, data, role));
}

// Lượt 2 khi Tỉnh đã vào mà Xã trượt: chờ danh sách xã nạp nốt rồi chọn lại riêng Xã. Không đụng Tỉnh.
async function retryLegacyAreaWard(container, data) {
  console.warn(`[AutoFill] Xã "${data.xa}" chưa vào — chọn lại Xã lần 2, giữ nguyên Tỉnh.`);
  await sleep(600);
  const ward = legacyAreaWidgetsByRole(container).xa;
  const ok = ward ? await pickInWidget(ward, data.xa) : false;
  if (!ward) markMissingAreaRoles(container, data);
  // Chọn Xã có thể làm cổng xóa ô Địa chỉ → ghi lại nếu mất.
  const addr = container.querySelector("input.input-field");
  if (addr && !legacyAreaDetailFilled(container, data)) {
    setNativeValue(addr, data.diaChi);
    markFilled(addr.parentElement || addr);
  }
  return ok;
}

// Ô "Địa chỉ" (số nhà/đường) trong khối đã đúng giá trị cần điền chưa.
function legacyAreaDetailFilled(container, data) {
  if (!data.diaChi) return true;
  return legacyScalarMatches(container.querySelector("input.input-field")?.value, data.diaChi);
}

// Lượt 1 điền với markMissing=false; khi không còn lượt 2 thì phải tự tô đỏ ô Tỉnh/Xã còn trượt.
function markMissingAreaRoles(container, data) {
  const byRole = legacyAreaWidgetsByRole(container);
  for (const role of ["tinh", "xa"]) {
    const w = byRole[role];
    if (!w || !data[role]) continue;
    const header = w.querySelector(".input-field-select");
    if (!legacyChoiceMatches(header?.textContent, data[role])) markUnfilled(header || w);
  }
}

// Ô tích phạm vi địa chỉ ("Trong nước" / "Nước ngoài" / "Khác") chi phối khối x-select-area đứng
// ngay dưới. Tìm NGƯỢC LÊN tối đa 5 cấp, bỏ qua ô tích nằm trong chính khối địa chỉ.
function legacyAreaScopeGroup(container) {
  let node = container.parentElement;
  for (let level = 0; node && level < 5; level++, node = node.parentElement) {
    for (const group of node.querySelectorAll("x-radio")) {
      if (group.contains(container) || container.contains(group)) continue;
      const boxes = Array.from(group.querySelectorAll('input[type="checkbox"]'));
      if (boxes.length < 2) continue;
      const labelOf = (box) => foldLegacyChoice(legacyRadioOptionLabel(group, box));
      if (!boxes.some((box) => labelOf(box).includes("trong nuoc"))) continue;
      const current = boxes.find((box) => box.checked);
      if (!current) continue;
      const others = boxes.filter((box) => box !== current);
      // Ưu tiên nhảy sang "Khác"/"Nước ngoài" — hai option này chắc chắn làm cổng dựng lại khối.
      const other = others.find((box) => /khac|nuoc ngoai/.test(labelOf(box))) || others[0];
      if (other) return { group, current, other };
    }
  }
  return null;
}

async function clickLegacyRadioOption(group, box) {
  box.click();
  const wrap = legacyRadioOptionWrap(group, box);
  if (!box.checked && wrap && wrap !== box) wrap.click();
  // Fallback cho bản web-component chặn click tổng hợp (giống fillRadio).
  if (!box.checked) {
    box.checked = true;
    box.dispatchEvent(new Event("change", { bubbles: true }));
  }
}

// Cổng dichvucong thỉnh thoảng dựng HỎNG khối địa chỉ: dropdown Tỉnh/Xã không có option hoặc chọn
// không ăn, nên pass sửa lỗi điền lại bao nhiêu lần cũng trượt. Tick sang option KHÁC của ô "Trong
// nước/Nước ngoài" rồi tick lại option cũ → cổng dựng lại khối từ đầu, lúc đó điền mới ăn.
async function resetLegacyAreaScope(container) {
  const scope = legacyAreaScopeGroup(container);
  if (!scope) return false;
  console.warn("[AutoFill] Khối địa chỉ lỗi — tick lại ô phạm vi rồi điền lần 2.");
  await clickLegacyRadioOption(scope.group, scope.other);
  await sleep(400);
  await clickLegacyRadioOption(scope.group, scope.current);
  await sleep(600);
  return true;
}

// Mỗi khối địa chỉ chỉ được điền TỐI ĐA hai lượt trong một lần fill: lượt đầu, rồi nếu TỈNH chưa vào
// thì tick lại ô phạm vi ("Khác" → "Trong nước") cho cổng dựng lại khối và điền lượt hai; Tỉnh vào mà
// chỉ Xã trượt thì lượt hai chỉ chọn lại Xã (retryLegacyAreaWard), không xóa Tỉnh.
// Hết hai lượt là CHỐT: các pass sửa lỗi phía sau không chọn lại dropdown nữa. Chọn đi chọn lại
// không chữa được khối cổng dựng hỏng, mà mỗi lượt lại làm mất ô "Địa chỉ" và tốn vài giây.
const LEGACY_AREA_MAX_FILLS = 2;
let legacyFillRun = 0;
const legacyAreaFills = new WeakMap();

function legacyAreaFillState(container) {
  const state = legacyAreaFills.get(container);
  if (state && state.run === legacyFillRun) return state;
  const fresh = { run: legacyFillRun, fills: 0 };
  legacyAreaFills.set(container, fresh);
  return fresh;
}

async function fillAreaWidgets(container, data, { markMissing = true } = {}) {
  // Area thường được hiện ra sau khi tick radio "Trong nước" ngay trước đó →
  // sub-widget có thể chưa kịp render. Chờ tối đa 1.5s.
  await waitFor(() => container.querySelector('[id^="custom-select-"]'), 1500);
  const byRole = legacyAreaWidgetsByRole(container);
  let any = false;
  for (const role of ["quocGia", "tinh", "xa"]) {
    const w = byRole[role];
    const val = data[role];
    if (!w || !val) continue;
    // Ô đã đúng sẵn → giữ nguyên viền xanh: chọn lại chỉ làm cổng load lại tầng dưới và xóa mất
    // xã/phường vừa chọn ở lượt trước.
    if (legacyChoiceMatches(w.querySelector(".input-field-select")?.textContent, val)) {
      markFilled(w.querySelector(".input-field-select") || w);
      any = true;
      continue;
    }
    const ok = await pickInWidget(w, val, { markMissing });
    if (ok) { any = true; await sleep(700); } // chờ tầng dưới load qua AJAX
  }
  if (data.diaChi) {
    const addr = container.querySelector("input.input-field");
    if (addr) { setNativeValue(addr, data.diaChi); markFilled(addr.parentElement || addr); any = true; }
  }
  return any;
}

async function fillSelectDefault(container, f) {
  const cs = container.querySelector('[id^="custom-select-default-"]');
  if (!cs) return false;
  const header = cs.querySelector("div[tabindex]");
  if (!header) return false;
  header.click();
  await sleep(350);
  const want = norm(f.value);
  const cands = Array.from(cs.querySelectorAll("div, li")).filter(
    (d) => d !== header && d.childElementCount <= 1 && norm(d.textContent)
  );
  let target = cands.find((d) => norm(d.textContent) === want);
  if (!target) target = cands.find((d) => norm(d.textContent).includes(want));
  if (!target) {
    header.click();
    markUnfilled(header);
    return false;
  }
  target.click();
  await sleep(150);
  markFilled(header);
  return true;
}

  // ---- Điền đợt 2 trên form cũ (x-*) ----
  // BE soát lại sau lượt điền đầu rồi gửi RIÊNG các ô cần ghi lại, mỗi ô kèm `from` = giá trị lượt đầu. Chỉ ghi ô
  // còn trống hoặc còn đúng giá trị lượt đầu: ô cán bộ đã sửa tay (hoặc cổng đã đổi) thì bỏ qua. Trả null khi form
  // chưa có ô đó (khối chỉ hiện sau khi ô khác trong bản vá đổi, vd khối ly hôn sau ô tình trạng hôn nhân).
  function legacyPatchUntouched(field) {
    const hasFirst = field.from != null && field.from !== "";
    if (field.comp === "raw") {
      const input = findLegacyRawInput(field);
      if (!input) return null;
      const now = String(input.value || "").trim();
      return !now || (hasFirst && legacyScalarMatches(now, field.from));
    }
    const found = findNamedElement(field.comp, fieldCandidates(field));
    if (!found.el) return null;
    const shown = readLegacyComponent(found.el);
    if (shown === "") return true;
    if (!hasFirst) return false;
    if (field.comp === "x-select-area" && typeof field.from === "object" && !Array.isArray(field.from)
        && !hasDivorceDecisionAreaValue(normalizeAreaValue(field.from))) {
      return legacyAreaPatchUntouched(shown, field.from);
    }
    return !!legacyFieldState({ ...field, value: field.from, clear: false }).filled;
  }

  // Khối địa chỉ xét TỪNG phần: phần lượt đầu không ghi lên được (form còn trống — tên xã không có trong danh sách của
  // cổng) hoặc lượt đầu không gửi (form còn chữ cổng điền sẵn theo tài khoản) thì không phải cán bộ sửa. Chỉ phần lượt
  // đầu đã ghi rồi bị đổi mới coi là sửa tay → bỏ qua cả khối.
  function legacyAreaPatchUntouched(shown, first) {
    if (!shown || typeof shown !== "object") return true;
    const from = normalizeAreaValue(first);
    for (const role of ["quocGia", "tinh", "xa"]) {
      if (from[role] && shown[role] && !legacyChoiceMatches(shown[role], from[role])) return false;
    }
    return !(from.diaChi && shown.diaChi && !legacyScalarMatches(shown.diaChi, from.diaChi));
  }

  async function patchFormLegacy(fields) {
    injectAutofillStyles();
    const result = { filled: 0, skipped: [] };
    for (const f of fields || []) if (f?.name) legacyPatchedNames.add(f.name);
    const done = [];
    const filledNames = new Set();
    for (const f of orderLegacyFields((fields || []).filter((x) => x && x.value != null && x.value !== ""))) {
      const untouched = legacyPatchUntouched(f);
      const isNew = f.from == null || f.from === "";
      if (untouched === false || (untouched === null && !isNew)) {
        result.skipped.push({ name: f.name, reason: untouched === false ? "changed" : "not-found" });
        continue;
      }
      try {
        let ok = false;
        if (f.comp === "raw") {
          const input = findLegacyRawInput(f);
          if (input) {
            setNativeValue(input, f.value, { typing: true, commit: true });
            markFilled(input.parentElement || input);
            ok = true;
          }
        } else {
          let found = findNamedElement(f.comp, fieldCandidates(f));
          // Khối động (vd khối bản án ly hôn) chỉ được cổng dựng sau khi ô tình trạng vừa ghi ở trên đổi xong.
          if (!found.el && f.comp === "x-select-area") {
            await waitFor(() => {
              found = findNamedElement(f.comp, fieldCandidates(f));
              if (!found.el) {
                const guessed = guessDivorceDecisionContainer(f);
                if (guessed) found = { el: guessed, usedName: f.name };
              }
              return !!found.el;
            }, 3000, 100);
          }
          if (found.el) {
            const ff = found.usedName === f.name ? f : { ...f, name: found.usedName };
            const area = f.comp === "x-select-area" && f.value && typeof f.value === "object"
              ? normalizeAreaValue(f.value) : null;
            // Khối địa bàn đã điền ở lượt đầu: fillSelectArea coi khối xanh là xong / đã hết lượt → gọi thẳng bộ điền
            // widget để đổi tỉnh, xã, địa chỉ chi tiết.
            ok = area && !hasDivorceDecisionAreaValue(area) && (area.tinh || area.xa)
              ? await fillAreaWidgets(found.el, area)
              : await fillLegacyComponent(found.el, ff);
          }
        }
        if (ok) {
          result.filled++;
          filledNames.add(f.name);
          done.push(f);
        } else {
          result.skipped.push({ name: f.name, reason: "not-filled" });
        }
      } catch (e) {
        result.skipped.push({ name: f.name, reason: String(e?.message || e) });
      }
    }
    if (done.length) {
      // eForm có thể dựng lại khối và xoá ô vừa ghi: soát một lần như sau lượt điền đầu, rồi tô theo giá trị cuối.
      await sleep(150);
      await repairLostLegacyFields(done, filledNames);
      refreshRequestedLegacyMarks(done);
      markLegacyDefaultsYellow(done);
    }
    return result;
  }

  // Ảnh chụp form (content/form-snapshot): đọc lại ô theo đúng cách tìm ô lúc điền.
  H.readLegacyField = (f) => {
    const { el } = findNamedElement(f.comp, fieldCandidates(f));
    return el ? readLegacyComponent(el) : null;
  };
  H.fillForm = fillForm;
  H.patchFormLegacy = patchFormLegacy;
})();
