const SPLIT_DOCUMENTS_SETTING_KEY = "autofill_attach_split_documents";
const SUBMITTER_OWNER_MODE_KEY = "autofill_submitter_owner_mode";
// Không gộp giấy tờ — CHỈ thủ tục chứng thực phân chia di sản (gửi BE qua options.splitDocuments).
const ESTATE_SPLIT_ATTACH_KEY = "autofill_estate_split_attachments";

const splitDocumentsSetting = document.getElementById("splitDocumentsSetting");
const submitterOwnerModeSetting = document.getElementById("submitterOwnerModeSetting");
const estateSplitAttachmentsSetting = document.getElementById("estateSplitAttachmentsSetting");
const saveStatus = document.getElementById("saveStatus");
let statusTimer = null;

function showStatus(message, error = false) {
  saveStatus.textContent = message;
  saveStatus.className = error ? "save-status error" : "save-status";
  if (statusTimer) clearTimeout(statusTimer);
  statusTimer = setTimeout(() => {
    saveStatus.textContent = "";
  }, 2200);
}

async function restoreSettings() {
  try {
    const values = await chrome.storage.local.get({
      [SPLIT_DOCUMENTS_SETTING_KEY]: false,
      [SUBMITTER_OWNER_MODE_KEY]: false,
      [ESTATE_SPLIT_ATTACH_KEY]: false,
    });
    splitDocumentsSetting.checked = values[SPLIT_DOCUMENTS_SETTING_KEY] === true;
    submitterOwnerModeSetting.checked = values[SUBMITTER_OWNER_MODE_KEY] === true;
    estateSplitAttachmentsSetting.checked = values[ESTATE_SPLIT_ATTACH_KEY] === true;
  } catch (error) {
    splitDocumentsSetting.checked = false;
    submitterOwnerModeSetting.checked = false;
    estateSplitAttachmentsSetting.checked = false;
    showStatus("Không đọc được cài đặt. Đang dùng mặc định.", true);
  }
}

function bindToggle(input, key) {
  input.addEventListener("change", async () => {
    try {
      await chrome.storage.local.set({ [key]: input.checked === true });
      showStatus("Đã lưu cài đặt.");
    } catch (error) {
      showStatus("Không lưu được cài đặt. Vui lòng thử lại.", true);
      await restoreSettings();
    }
  });
}

bindToggle(splitDocumentsSetting, SPLIT_DOCUMENTS_SETTING_KEY);
bindToggle(submitterOwnerModeSetting, SUBMITTER_OWNER_MODE_KEY);
bindToggle(estateSplitAttachmentsSetting, ESTATE_SPLIT_ATTACH_KEY);

void restoreSettings();

// ── Hỏi đánh giá sau khi gửi hồ sơ — cài đặt THEO TÀI KHOẢN ────────────────────────────────
// Máy quầy có nhiều cán bộ dùng chung nên không thể lưu một cờ chung: lưu bảng
// {tên đăng nhập: bật/tắt}. Tài khoản chưa có trong bảng = BẬT (mọi máy đang chạy không đổi).
// Trang này mở ở TAB RIÊNG, không giữ token nên không tự hỏi được /auth/me — popup ghi sẵn tên
// đăng nhập ra CURRENT_USERNAME_KEY. Chưa có tên thì KHÓA công tắc: lưu lúc đó là lưu nhầm cho
// tài khoản khác đang có trong bảng.
const RATING_ENABLED_BY_USER_KEY = "autofill_rating_enabled_by_user";
const CURRENT_USERNAME_KEY = "autofill_current_username";

const ratingCardSetting = document.getElementById("ratingCardSetting");
const ratingAccountName = document.getElementById("ratingAccountName");
const ratingSaveStatus = document.getElementById("ratingSaveStatus");
let ratingUsername = "";
let ratingStatusTimer = null;

function showRatingStatus(message, error = false) {
  ratingSaveStatus.textContent = message;
  ratingSaveStatus.className = error ? "save-status error" : "save-status";
  if (ratingStatusTimer) clearTimeout(ratingStatusTimer);
  ratingStatusTimer = setTimeout(() => { ratingSaveStatus.textContent = ""; }, 2200);
}

async function restoreRatingSetting() {
  try {
    const store = await chrome.storage.local.get([RATING_ENABLED_BY_USER_KEY, CURRENT_USERNAME_KEY]);
    ratingUsername = String(store?.[CURRENT_USERNAME_KEY] || "").trim();
    const map = store?.[RATING_ENABLED_BY_USER_KEY];
    ratingCardSetting.checked = !(ratingUsername && map && typeof map === "object"
      && map[ratingUsername] === false);
  } catch (_) {
    ratingUsername = "";
    ratingCardSetting.checked = true;
  }
  ratingCardSetting.disabled = !ratingUsername;
  ratingAccountName.textContent = ratingUsername || "chưa đăng nhập";
  if (!ratingUsername) {
    ratingSaveStatus.textContent = "Đăng nhập trên trợ lý rồi mở lại trang này để đổi cài đặt.";
    ratingSaveStatus.className = "save-status";
  }
}

ratingCardSetting.addEventListener("change", async () => {
  if (!ratingUsername) return;
  try {
    const store = await chrome.storage.local.get([RATING_ENABLED_BY_USER_KEY]);
    const map = { ...(store?.[RATING_ENABLED_BY_USER_KEY] || {}) };
    map[ratingUsername] = ratingCardSetting.checked === true;
    await chrome.storage.local.set({ [RATING_ENABLED_BY_USER_KEY]: map });
    showRatingStatus("Đã lưu cài đặt.");
  } catch (_) {
    showRatingStatus("Không lưu được cài đặt. Vui lòng thử lại.", true);
    await restoreRatingSetting();
  }
});

void restoreRatingSetting();

// ── Đổi tên tệp khi đính kèm — cài đặt THEO TÀI KHOẢN lưu ở BE ──────────────────────────────
// Trang này không có /auth/me nhưng đọc được token trong storage (AuthStore) nên gọi thẳng BE.
// Công tắc KHOÁ cho tới khi đọc được giá trị từ BE: lưu khi chưa biết giá trị thật là ghi đè mù.
const renameAttachmentFilesSetting = document.getElementById("renameAttachmentFilesSetting");
// Cùng thẻ "theo tài khoản": lấy giấy tờ đã ký số trong Ví cá nhân (khoá dùng chung với handfree).
const reuseWalletDocumentsSetting = document.getElementById("reuseWalletDocumentsSetting");
const renameAccountName = document.getElementById("renameAccountName");
const renameSaveStatus = document.getElementById("renameSaveStatus");
let renameStatusTimer = null;

function showRenameStatus(message, error = false, sticky = false) {
  renameSaveStatus.textContent = message;
  renameSaveStatus.className = error ? "save-status error" : "save-status";
  if (renameStatusTimer) clearTimeout(renameStatusTimer);
  if (!sticky) renameStatusTimer = setTimeout(() => { renameSaveStatus.textContent = ""; }, 2200);
}

function renameErrorMessage(error) {
  return error?.unauthorized
    ? "Phiên đăng nhập đã hết hạn. Đăng nhập lại trên trợ lý rồi mở lại trang này."
    : "Không kết nối được máy chủ để đọc/lưu cài đặt. Vui lòng thử lại sau.";
}

async function restoreRenameSetting() {
  renameAttachmentFilesSetting.disabled = true;
  try {
    const store = await chrome.storage.local.get([CURRENT_USERNAME_KEY]);
    const name = String(store?.[CURRENT_USERNAME_KEY] || "").trim();
    if (name) renameAccountName.textContent = name;
  } catch (_) { /* chỉ để hiển thị */ }
  let tokens = null;
  try { tokens = await AuthStore.getTokens(); } catch (_) { tokens = null; }
  if (!tokens?.accessToken) {
    renameAccountName.textContent = "chưa đăng nhập";
    showRenameStatus("Đăng nhập trên trợ lý rồi mở lại trang này để đổi cài đặt.", false, true);
    return;
  }
  try {
    const settings = await AccountSettings.refresh();
    renameAttachmentFilesSetting.checked = settings.renameAttachmentFiles !== false;
    renameAttachmentFilesSetting.disabled = false;
    reuseWalletDocumentsSetting.checked = settings.reuseWalletDocuments === true;
    reuseWalletDocumentsSetting.disabled = false;
  } catch (error) {
    showRenameStatus(renameErrorMessage(error), true, true);
  }
}

renameAttachmentFilesSetting.addEventListener("change", async () => {
  const wanted = renameAttachmentFilesSetting.checked === true;
  renameAttachmentFilesSetting.disabled = true;
  try {
    const settings = await AccountSettings.save({ renameAttachmentFiles: wanted });
    renameAttachmentFilesSetting.checked = settings.renameAttachmentFiles !== false;
    showRenameStatus("Đã lưu cài đặt.");
  } catch (error) {
    renameAttachmentFilesSetting.checked = !wanted;
    showRenameStatus(renameErrorMessage(error), true, true);
  } finally {
    renameAttachmentFilesSetting.disabled = false;
  }
});

reuseWalletDocumentsSetting.addEventListener("change", async () => {
  const wanted = reuseWalletDocumentsSetting.checked === true;
  reuseWalletDocumentsSetting.disabled = true;
  try {
    const settings = await AccountSettings.save({ reuseWalletDocuments: wanted });
    reuseWalletDocumentsSetting.checked = settings.reuseWalletDocuments === true;
    showRenameStatus("Đã lưu cài đặt.");
  } catch (error) {
    reuseWalletDocumentsSetting.checked = !wanted;
    showRenameStatus(renameErrorMessage(error), true, true);
  } finally {
    reuseWalletDocumentsSetting.disabled = false;
  }
});

void restoreRenameSetting();

// ── Gợi ý tệp đã quét gần đây — CHỈ tài khoản xã Bát Xát ────────────────────────────────────
// Trang này không có /auth/me: đọc tài khoản đăng nhập gần nhất popup ghi ra LAST_USER_KEY.
// Chưa ghi = BẬT. Phải khớp cách popup.js isBatXatUser nhận tài khoản.
const SCAN_RECENT_SUGGEST_KEY = "autofill_scan_recent_suggest";
const LAST_USER_KEY = "autofill_last_user";

const scanRecentSection = document.getElementById("scanRecentSection");
const scanRecentSuggestSetting = document.getElementById("scanRecentSuggestSetting");
const scanRecentSaveStatus = document.getElementById("scanRecentSaveStatus");
let scanRecentStatusTimer = null;

function isBatXatAccount(user) {
  return String(user?.xa || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase()
    .includes("bat xat");
}

function showScanRecentStatus(message, error = false) {
  scanRecentSaveStatus.textContent = message;
  scanRecentSaveStatus.className = error ? "save-status error" : "save-status";
  if (scanRecentStatusTimer) clearTimeout(scanRecentStatusTimer);
  scanRecentStatusTimer = setTimeout(() => { scanRecentSaveStatus.textContent = ""; }, 2200);
}

async function restoreScanRecentSetting() {
  try {
    const store = await chrome.storage.local.get([LAST_USER_KEY, SCAN_RECENT_SUGGEST_KEY]);
    scanRecentSection.hidden = !isBatXatAccount(store?.[LAST_USER_KEY]);
    scanRecentSuggestSetting.checked = store?.[SCAN_RECENT_SUGGEST_KEY] !== false;
  } catch (_) {
    scanRecentSection.hidden = true;
  }
}

scanRecentSuggestSetting.addEventListener("change", async () => {
  try {
    await chrome.storage.local.set({ [SCAN_RECENT_SUGGEST_KEY]: scanRecentSuggestSetting.checked === true });
    showScanRecentStatus("Đã lưu cài đặt.");
  } catch (_) {
    showScanRecentStatus("Không lưu được cài đặt. Vui lòng thử lại.", true);
    await restoreScanRecentSetting();
  }
});

void restoreScanRecentSetting();

// ── Dịch vụ ghim của máy — lưu THEO MÁY ─────────────────────────────────────────────────────
// Panel (popup.js) đọc cùng khoá này để hiện khối ghim ở màn "Đi đến thủ tục". Danh mục thủ tục do panel lưu sẵn
// mỗi lần nạp từ BE (trang này không gọi BE): chưa mở trợ lý lần nào trên máy thì chưa có danh mục để chọn.
const MACHINE_PINS_KEY = "autofill_machine_pins";
const MACHINE_PIN_CATALOG_KEY = "autofill_machine_pin_catalog";
const PIN_MAX = 8;
const PIN_RESULT_LIMIT = 30;
const pinsOnSetting = document.getElementById("pinsOnSetting");
const pinConfig = document.getElementById("pinConfig");
const pinNameInput = document.getElementById("pinNameInput");
const pinFieldSelect = document.getElementById("pinFieldSelect");
const pinCount = document.getElementById("pinCount");
const pinList = document.getElementById("pinList");
const pinSearch = document.getElementById("pinSearch");
const pinFilters = document.getElementById("pinFilters");
const pinResults = document.getElementById("pinResults");
const pinSaveStatus = document.getElementById("pinSaveStatus");
let machinePins = { on: false, name: "", field: "", pins: [] };
let pinCatalog = { links: [], categories: [] };
let pinFilter = "";
let pinStatusTimer = null;

function pinStatus(message, error = false) {
  pinSaveStatus.textContent = message;
  pinSaveStatus.className = error ? "save-status error" : "save-status";
  if (pinStatusTimer) clearTimeout(pinStatusTimer);
  pinStatusTimer = setTimeout(() => { pinSaveStatus.textContent = ""; }, 2600);
}

function foldText(value) {
  return String(value || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D")
    .toLowerCase().replace(/\s+/g, " ").trim();
}

const pinDisplayName = (link) => {
  const name = String(link?.label || "").replace(/^Thủ tục\s+/i, "");
  return name.charAt(0).toUpperCase() + name.slice(1);
};
const pinCategoryLabel = (id) => pinCatalog.categories.find((c) => c.id === id)?.label || "";

async function savePins(message) {
  try {
    await chrome.storage.local.set({ [MACHINE_PINS_KEY]: machinePins });
    if (message) pinStatus(message);
  } catch (error) {
    pinStatus("Không lưu được dịch vụ ghim. Vui lòng thử lại.", true);
  }
  renderPinSettings();
}

function renderPinFilters() {
  pinFilters.replaceChildren();
  const chips = [{ id: "", label: "Tất cả" }, ...pinCatalog.categories];
  for (const c of chips) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "pin-chip";
    chip.textContent = c.label;
    chip.setAttribute("aria-pressed", String(pinFilter === c.id));
    chip.addEventListener("click", () => { pinFilter = c.id; renderPinFilters(); renderPinResults(); });
    pinFilters.appendChild(chip);
  }
}

function renderPinList() {
  const byKey = new Map(pinCatalog.links.map((l) => [l.key, l]));
  pinCount.textContent = `${machinePins.pins.length}/${PIN_MAX}`;
  pinList.replaceChildren();
  if (!machinePins.pins.length) {
    const empty = document.createElement("p");
    empty.className = "pin-empty";
    empty.textContent = "Chưa ghim dịch vụ nào — chọn ở danh sách bên dưới.";
    pinList.appendChild(empty);
    return;
  }
  machinePins.pins.forEach((key, i) => {
    const link = byKey.get(key);
    const row = document.createElement("div");
    row.className = "pin-row";
    const n = document.createElement("span");
    n.className = "pin-n";
    n.textContent = String(i + 1);
    const t = document.createElement("span");
    t.className = "pin-t";
    const b = document.createElement("b");
    b.textContent = link ? pinDisplayName(link) : `${key} (không còn trong danh mục)`;
    const small = document.createElement("small");
    small.textContent = link ? [link.code ? `Mã ${link.code}` : "", pinCategoryLabel(link.category)].filter(Boolean).join(" · ") : "";
    t.append(b, small);
    const acts = document.createElement("span");
    acts.className = "pin-acts";
    const mk = (text, label, disabled, onClick) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = text;
      btn.setAttribute("aria-label", label);
      btn.disabled = disabled;
      btn.addEventListener("click", onClick);
      return btn;
    };
    const move = (to) => () => {
      const pins = machinePins.pins;
      [pins[i], pins[to]] = [pins[to], pins[i]];
      void savePins();
    };
    acts.append(
      mk("↑", "Đưa lên", i === 0, move(i - 1)),
      mk("↓", "Đưa xuống", i === machinePins.pins.length - 1, move(i + 1)),
      mk("✕", `Bỏ ghim ${link ? pinDisplayName(link) : key}`, false, () => {
        machinePins.pins.splice(i, 1);
        void savePins("Đã bỏ ghim.");
      }),
    );
    row.append(n, t, acts);
    pinList.appendChild(row);
  });
}

function renderPinResults() {
  pinResults.replaceChildren();
  if (!pinCatalog.links.length) {
    const note = document.createElement("p");
    note.className = "pin-empty";
    note.textContent = "Chưa có danh mục thủ tục trên máy này. Mở trợ lý trên trang Cổng dịch vụ công một lần rồi quay lại trang này.";
    pinResults.appendChild(note);
    return;
  }
  const q = foldText(pinSearch.value);
  const digits = q.replace(/\D+/g, "");
  const isCode = /^[\d.]+$/.test(q) && digits.length >= 4;
  const words = q.split(" ").filter(Boolean);
  const items = pinCatalog.links.filter((l) => (!pinFilter || l.category === pinFilter) && (
    !q || (isCode ? String(l.code || "").replace(/\D+/g, "").includes(digits)
      : words.every((w) => foldText(`${l.label} ${l.code || ""}`).includes(w)))
  ));
  if (!items.length) {
    const none = document.createElement("p");
    none.className = "pin-empty";
    none.textContent = pinFilter ? "Không có thủ tục khớp trong lĩnh vực đang lọc — chọn \"Tất cả\" để tìm rộng hơn." : "Không tìm thấy thủ tục.";
    pinResults.appendChild(none);
    return;
  }
  for (const link of items.slice(0, PIN_RESULT_LIMIT)) {
    const on = machinePins.pins.includes(link.key);
    const row = document.createElement("div");
    row.className = "pin-res" + (on ? " on" : "");
    const t = document.createElement("span");
    t.className = "pin-t";
    const b = document.createElement("b");
    b.textContent = pinDisplayName(link);
    const small = document.createElement("small");
    small.textContent = [link.code ? `Mã ${link.code}` : "", pinCategoryLabel(link.category)].filter(Boolean).join(" · ");
    t.append(b, small);
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "pin-toggle";
    btn.setAttribute("aria-pressed", String(on));
    btn.textContent = on ? "✓ Đã ghim" : "📌 Ghim";
    btn.addEventListener("click", () => {
      const i = machinePins.pins.indexOf(link.key);
      if (i >= 0) {
        machinePins.pins.splice(i, 1);
        void savePins("Đã bỏ ghim.");
      } else if (machinePins.pins.length >= PIN_MAX) {
        pinStatus(`Tối đa ${PIN_MAX} dịch vụ — bỏ bớt trước khi ghim thêm.`, true);
      } else {
        machinePins.pins.push(link.key);
        void savePins("Đã ghim.");
      }
    });
    row.append(t, btn);
    pinResults.appendChild(row);
  }
  if (items.length > PIN_RESULT_LIMIT) {
    const more = document.createElement("p");
    more.className = "pin-more-note";
    more.textContent = `Còn ${items.length - PIN_RESULT_LIMIT} thủ tục nữa — gõ thêm tên hoặc mã để thu hẹp.`;
    pinResults.appendChild(more);
  }
}

function renderPinSettings() {
  pinsOnSetting.checked = machinePins.on;
  pinConfig.hidden = !machinePins.on;
  if (document.activeElement !== pinNameInput) pinNameInput.value = machinePins.name;
  pinFieldSelect.replaceChildren(new Option("— Chưa chọn —", ""),
    ...pinCatalog.categories.map((c) => new Option(c.label, c.id)));
  pinFieldSelect.value = pinCatalog.categories.some((c) => c.id === machinePins.field) ? machinePins.field : "";
  renderPinList();
  renderPinFilters();
  renderPinResults();
}

async function restorePinSettings() {
  try {
    const values = await chrome.storage.local.get([MACHINE_PINS_KEY, MACHINE_PIN_CATALOG_KEY]);
    const raw = values[MACHINE_PINS_KEY] || {};
    machinePins = {
      on: raw.on === true,
      name: String(raw.name || "").slice(0, 60),
      field: String(raw.field || ""),
      pins: [...new Set((Array.isArray(raw.pins) ? raw.pins : []).map(String).filter(Boolean))].slice(0, PIN_MAX),
    };
    const catalog = values[MACHINE_PIN_CATALOG_KEY] || {};
    pinCatalog = {
      links: Array.isArray(catalog.links) ? catalog.links : [],
      categories: Array.isArray(catalog.categories) ? catalog.categories : [],
    };
  } catch (error) {
    pinStatus("Không đọc được dịch vụ ghim.", true);
  }
  // Lĩnh vực quầy của máy = bộ lọc mặc định của danh sách thêm dịch vụ.
  pinFilter = pinCatalog.categories.some((c) => c.id === machinePins.field) ? machinePins.field : "";
  renderPinSettings();
}

pinsOnSetting.addEventListener("change", () => {
  machinePins.on = pinsOnSetting.checked === true;
  void savePins(machinePins.on ? "Đã bật dịch vụ ghim." : "Đã tắt dịch vụ ghim.");
});
pinNameInput.addEventListener("change", () => {
  machinePins.name = pinNameInput.value.trim().slice(0, 60);
  void savePins("Đã lưu tên máy.");
});
pinFieldSelect.addEventListener("change", () => {
  machinePins.field = pinFieldSelect.value;
  pinFilter = machinePins.field;
  void savePins("Đã lưu lĩnh vực quầy.");
});
pinSearch.addEventListener("input", renderPinResults);

void restorePinSettings();
