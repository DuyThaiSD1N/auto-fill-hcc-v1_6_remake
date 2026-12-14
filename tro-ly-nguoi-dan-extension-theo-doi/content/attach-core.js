// attach-core.js — MÁY ĐÍNH KÈM, bóc từ auto-fill-hcc-extension/content.js (dòng 706-2188).
// Toàn bộ cơ chế: tìm dòng thành phần hồ sơ (khớp text fold), ví giấy tờ (moj), menu-slot
// (khai sinh liên thông), thêm thành phần mới, gộp/chuẩn hoá kế hoạch, dispatcher.
// Nạp SAU fill-core + các engine (dùng helper qua namespace __TLND__).
(() => {
  if (window.__TLND_ATTACH_CORE__) return; // guard chống nạp trùng
  window.__TLND_ATTACH_CORE__ = true;

const H = (window.__TLND__ = window.__TLND__ || {});
const {
  sleep, norm, waitFor, isVisible, markFilled, markUnfilled, injectAutofillStyles,
  setNativeValue, dispatchInputEvent, dispatchKeyboardEvent, detectFormKind, foldChoiceText,
} = H;

// Trang "Thông tin chủ hồ sơ" nhánh ỦY QUYỀN có MỘT bảng đính kèm riêng cho văn bản ủy quyền
// ("Tên hồ sơ | Đính kèm | Hành động", đúng một dòng, nút cũng ghi "Chọn tệp đính kèm").
// Nó KHÔNG phải bảng thành phần hồ sơ: nhận nhầm là bot bỏ qua cả bước chủ hồ sơ và có thể
// đính giấy tờ cần chứng thực vào đúng ô giấy ủy quyền.
const AUTHORIZATION_ROW_MARKERS = ["tai lieu uy quyen", "van ban uy quyen", "giay uy quyen"];
// Tiêu đề bảng THÀNH PHẦN HỒ SƠ ("Tên giấy tờ" — iGate Bộ Nội vụ; "Tên thành phần hồ sơ" — tư
// pháp). Trong bảng này, dòng tên "Văn bản ủy quyền" là một THÀNH PHẦN THẬT phải đính (vd thờ cúng
// liệt sĩ, dòng 1) chứ không phải bảng ủy quyền của bước chủ hồ sơ — marker chữ ở trên không được
// áp vào đây.
const COMPONENT_TABLE_HEADER_MARKERS = ["ten giay to", "ten thanh phan ho so"];

// Chỉ đọc hàng TIÊU ĐỀ (thead, hoặc các ô th khi cổng không dựng thead), không đọc cả bảng: tên
// dòng thường chứa đúng những chữ đó ("thành phần hồ sơ"…) và làm lệch phân loại.
function attachmentTableHeaderText(table) {
  const thead = table?.querySelector?.("thead");
  if (thead) return foldedNodeText(thead);
  return Array.from(table?.querySelectorAll?.("th") || []).map(foldedNodeText).join(" ");
}

function isAuthorizationAttachmentRow(row) {
  if (!row) return false;
  const table = row.closest?.("table");
  const header = table ? attachmentTableHeaderText(table) : "";
  if (COMPONENT_TABLE_HEADER_MARKERS.some((marker) => header.includes(marker))) return false;
  if (AUTHORIZATION_ROW_MARKERS.some((marker) => foldedNodeText(row).includes(marker))) return true;
  if (!table) return false;
  // Bảng ủy quyền dùng "Tên hồ sơ"/"Hành động"; bảng thành phần hồ sơ dùng "Tên thành phần
  // hồ sơ"/"Thao Tác". Chỉ loại khi chắc chắn KHÔNG phải bảng thành phần hồ sơ.
  const head = foldedNodeText(table.querySelector("thead") || table);
  return head.includes("ten ho so") && head.includes("hanh dong")
    && !head.includes("thanh phan ho so");
}

function findAuthorizationAttachmentRow() {
  return Array.from(document.querySelectorAll("tr")).find(
    (row) => isAuthorizationAttachmentRow(row) && hasAttachmentChooseControl(row),
  ) || null;
}

// Giấy ủy quyền đính vào ô RIÊNG ở bước chủ hồ sơ, không đi qua kế hoạch đính kèm của bước
// Thành phần hồ sơ (dòng này đã bị loại khỏi danh sách thành phần có chủ ý). Dùng lại đúng
// engine ví tài liệu của cổng nên không phát sinh đường đính kèm thứ hai.
async function attachAuthorizationFile(payloadFile) {
  const row = findAuthorizationAttachmentRow();
  if (!row) return { error: "Không thấy dòng đính kèm giấy ủy quyền trên trang." };
  // Dòng này chỉ chứa MỘT tệp. Đã có tệp thì coi như xong, không đính đè: cổng đổi tên tệp khi
  // lưu (bỏ dấu) nên so tên để quyết định đính lại là dễ đính thành hai bản.
  const existing = rowAttachedFileName(row);
  if (existing) return { ok: true, attached: 1, fileNames: [existing], skipped: true };
  // KHÔNG truyền componentName: nếu dòng bị dựng lại, bộ dò theo tên sẽ tìm trong danh sách
  // thành phần hồ sơ — nơi dòng này cố tình không có mặt.
  return await attachOneFileViaDocumentWallet(row, payloadFile, {
    documentName: attachmentDocumentName(payloadFile),
  });
}

function hasAuthorizationAttachmentBlock() {
  // Mốc CHẮC NHẤT là nhãn khối: nhánh ủy quyền đổi "Thông tin chủ hồ sơ" thành "Thông tin
  // người nộp hồ sơ" và mọc thêm khối "Thông tin ủy quyền cá nhân". Bảng đính kèm giấy ủy
  // quyền chỉ là dấu hiệu phụ — nó có thể đổi markup, nhãn khối thì không.
  const headingFound = Array.from(document.querySelectorAll("h1,h2,h3")).some(
    (el) => foldedNodeText(el).includes("thong tin uy quyen"),
  );
  if (headingFound) return true;
  return Array.from(document.querySelectorAll("tr")).some(
    (row) => isAuthorizationAttachmentRow(row) && hasAttachmentChooseControl(row),
  );
}

function hasAttachmentTarget() {
  if (document.querySelector('input[type="file"][name*="filethanhPhanHoSo"]')) return true; // Bắc Ninh
  // Cổng Bộ Công an: bảng giấy tờ chưa nạp tới khi bấm nhóm → nhận theo khung nhóm #tphs_new_<i>; trang một trường hợp
  // (điều chỉnh thông tin cư trú) có sẵn bảng #tblGiayToDinhKem, ô chọn tệp ẩn trong label.btn-file.
  if (globalThis.location?.hostname === "dichvucong.dancuquocgia.gov.vn"
    && document.querySelector('[id^="tphs_new_"], #tblGiayToDinhKem, input[type="file"][id^="fileUpload"]')) return true;
  // Cổng DVC Bộ Công an eForm Nth: trang KÊ KHAI có khối tải ảnh 4x6 / trang hộ chiếu (isBcaPhotoUploadInput) mà chưa
  // có ô tệp của bảng thành phần hồ sơ (GiayToCuaHoSoOnline_<id>_fileGiayTo, Giấy tờ khác) → chưa phải trang đính kèm.
  // Đặt SAU khối dancuquocgia (hai host khác nhau, thứ tự không đổi kết quả): tests/bca-guest-list.test.js dò
  // #tblGiayToDinhKem trong 600 ký tự đầu thân hàm.
  if (globalThis.location?.hostname === "dichvucong.bocongan.gov.vn") {
    // eForm Nth: bảng Thành phần hồ sơ (ô GiayToCuaHoSoOnline_*) có thể nằm CÙNG trang form kê khai (thị thực 1.001194,
    // ảnh chạy thật 18/11: bảng ngay dưới "Nơi nhận thị thực") → chỉ tính khi dòng của bảng thật sự HIỆN. Thứ tự điền
    // trước / đính sau do BE quyết theo cờ bcaKeKhaiForm của page_status, không chặn ở đây (chặn là không đính được).
    const slots = Array.from(document.querySelectorAll(
      'input[type="file"][name^="GiayToCuaHoSoOnline_"], input[name="HoSoOnline_giayToKhac[]"]',
    ));
    if (slots.length) return slots.some((input) => isVisible(input.closest?.("tr, li") || input));
    if (Array.from(document.querySelectorAll('input[type="file"]')).some(isBcaPhotoUploadInput)) return false;
  }
  if (findCopyCertificationAttachmentRow()) return true;
  // Cổng Bộ VHTTDL (liz): input file trong <app-upload-flie-multi>, nút upload là icon (không chữ "Chọn tệp").
  if (document.querySelector('app-upload-flie-multi input[type="file"]')) return true;
  // Mọi dòng đã có tệp thì cổng tư pháp không còn nút chọn tệp nào, nhưng vẫn là bảng thành phần hồ
  // sơ: đính kèm lại phải tới được engine để bỏ qua tệp đã có, không im lặng.
  if (findAttachmentRows().length) return true;
  // Xét MỌI nút chọn tệp, không chỉ nút đầu: nút đầu rơi vào dòng bị loại (bảng ủy quyền) không
  // có nghĩa trang không còn dòng đính kèm hợp lệ nào. Trả false ở đây là listener im lặng và
  // sidebar nhận "0 tệp" không lý do.
  const wants = ["Chọn tệp đính kèm", "Chọn tệp"].map((label) => foldChoiceText(label));
  return Array.from(document.querySelectorAll("button")).some((button) => {
    if (!isVisible(button)) return false;
    const text = foldedNodeText(button);
    if (!wants.some((want) => text === want || text.includes(want))) return false;
    return !isAuthorizationAttachmentRow(button.closest?.("tr"));
  });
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
  const seen = new Set();
  const push = (raw) => {
    const s = String(raw || "").replace(/\s+/g, " ").trim();
    if (s.length >= 6 && s.length <= 250 && !seen.has(s)) {
      seen.add(s);
      headings.push(s);
    }
  };
  // Heading chuẩn của eForm hộ tịch/chứng thực (moj) = đúng tên thủ tục; kèm h1/h2 dự phòng.
  document.querySelectorAll(".text-2xl.font-bold, h1, h2").forEach((el) => push(nodeText(el)));
  // Văn bản hiển thị (cắt ngắn) — để nhận diện cổng SPA không có heading (vd laichau): khớp tên thủ tục.
  const bodyText = String(document.body?.innerText || "").replace(/\s+/g, " ").trim().slice(0, 6000);
  return { url: location.href, title: document.title || "", headings, bodyText };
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

/** Modal ví tài liệu MỚI hiện ra so với `before` — thứ duy nhất chứng minh cú click của TA
 *  đã mở được modal.
 *
 *  "Có modal mang tiêu đề đó" là KHÔNG đủ: cổng vừa 502 thì modal của tệp trước có thể chưa
 *  kịp đóng, và ta sẽ thao tác trên đúng cái modal cũ đó — nút "Thêm vào ví" còn disabled từ
 *  lần tải hỏng, ô Tên tài liệu còn tên cũ → tệp lành cũng chờ hết hạn rồi báo hỏng.
 *
 *  So theo NODE nhưng chỉ tính node ĐANG HIỆN: Radix giữ modal trong DOM với data-state
 *  ="closed", mở lại thì dùng lại chính node đó. Đóng đúng cách → node không nằm trong
 *  `before` (vì lúc đó nó vô hình) → mở lại vẫn được nhận là mới. */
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
  const row = button?.closest?.("tr") || null;
  return isAuthorizationAttachmentRow(row) ? null : row;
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
// có, đếm dòng theo STT bị lệch, và khi mọi dòng đã đủ tệp thì trang bị coi là không có bảng đính kèm.
// Chỉ nhận dòng dữ liệu (td) trong bảng có tiêu đề cột thành phần hồ sơ để không vơ bảng khác.
function isFilledComponentTableRow(row, componentTables = new Map()) {
  if (row?.cells?.[0]?.tagName !== "TD") return false;
  const table = row.closest?.("table");
  if (!table) return false;
  if (!componentTables.has(table)) {
    componentTables.set(table, textContainsAll(table, ["ten thanh phan ho so", "dinh kem tep tin"]));
  }
  return componentTables.get(table) && rowHasAttachedFile(row);
}

// Cổng DVC Bộ Công an (dichvucong.bocongan.gov.vn — form cấp thị thực 1.001194, hộ chiếu 1.001456): khối tải ảnh ĐẦU
// trang kê khai (#A08-checkimg; "Ảnh chân dung" filename46 / "Trang nhân thân hộ chiếu" filenamehc, input
// .custom-file-input id custom-file-input-* mang thuộc tính typeimg) nằm trong <tr> có input file. Nó KHÔNG phải dòng
// thành phần hồ sơ: nhận nhầm là page_status báo attachmentTarget ngay trên trang kê khai → BE nhảy sang đính kèm trước
// khi điền (user 18/11), rồi engine bấm nút "Tải ảnh" làm bật hộp chọn tệp của Windows.
function isBcaPhotoUploadInput(input) {
  return !!input && (input.hasAttribute?.("typeimg") || /^custom-file-input-/i.test(input.id || "")
    || /^filename(46|hc)$/i.test(input.name || "") || !!input.closest?.("#A08-checkimg"));
}

function isBcaPhotoUploadRow(row) {
  if (row?.closest?.("#A08-checkimg")) return true;
  const inputs = Array.from(row?.querySelectorAll?.('input[type="file"]') || []);
  return inputs.length > 0 && inputs.every(isBcaPhotoUploadInput);
}

function findAttachmentCandidateRows() {
  const componentTables = new Map();
  return Array.from(document.querySelectorAll("tr")).filter((row) => {
    if (isAddAttachmentRow(row)) return false;
    if (isBcaPhotoUploadRow(row)) return false; // khối tải ảnh đầu form Bộ Công an, không phải thành phần hồ sơ
    if (isAuthorizationAttachmentRow(row)) return false; // dòng giấy ủy quyền ở bước chủ hồ sơ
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
  // Tên ngắn nằm lẫn trong chữ dòng khác (iGate Quảng Trị: "Bản gốc Giấy chứng nhận đã cấp" có trong cả dòng tặng cho
  // và dòng ghi chú; thứ tự dòng mỗi cơ quan một khác nên STT không giữ được) → dòng BẮT ĐẦU bằng tên đó thắng trước.
  const want = foldChoiceText(componentName || "");
  const leading = want && rows.find((row) => {
    const rowText = foldChoiceText(attachmentComponentName(row)).replace(/^[\d\s.\-)]+/, "");
    return rowText.startsWith(want) && componentTextMatches(row, componentName);
  });
  return leading || rows.find((row) => componentTextMatches(row, componentName)) || null;
}

function collectAttachmentContext() {
  const rows = findAttachmentRows();
  const tables = Array.from(new Set(rows.map((row) => row.closest?.("table")).filter(Boolean)));
  const hasAttachmentTableHeader = tables.some((table) =>
    isVisible(table) && (
      textContainsAll(table, ["ten thanh phan ho so", "dinh kem tep tin"])  // cổng cũ
      // Cổng liên thông (Angular) đổi tên cột: "Tên giấy tờ" + "Số bản" + "Tệp tin" — dùng 3 cột
      // đặc trưng để không nhầm với bảng ở trang kê khai.
      || textContainsAll(table, ["ten giay to", "so ban", "tep tin"])
      // Cổng Bộ NN&MT (MAE): "Tên giấy tờ" + "Loại bản" + "Đính kèm giấy tờ".
      || textContainsAll(table, ["ten giay to", "dinh kem giay to"])
    )
  );
  return {
    // Hai cờ này chỉ dùng làm bằng chứng trang đính kèm khi stepper React không đọc được.
    // Không coi một nút "Chọn tệp" bất kỳ là đủ vì trang kê khai cũng có thể có upload.
    hasAttachmentTableHeader,
    hasFileControl: rows.some((row) => hasAttachmentChooseControl(row)),
    components: rows.map((row, index) => ({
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

// Cài đặt THEO TÀI KHOẢN "đổi tên tệp theo loại giấy tờ khi đính kèm": sidebar chép từ BE vào storage
// (khoá phải trùng chữ với ACCOUNT_SETTINGS_KEY trong sidebar.js). Thiếu bản sao = BẬT, đúng hành vi cũ.
const ACCOUNT_SETTINGS_KEY = "tlnd_account_settings";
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

// Ô "Tên tài liệu" (Ví cá nhân / cổng có ký số): thực nghiệm DẤU CÁCH + chữ tiếng Việt có dấu đều OK —
// chỉ DẤU CHẤM (kể cả đuôi ".pdf") gây "Tên tài liệu không hợp lệ". Giữ chữ/số/dấu cách/_/-, bỏ đuôi
// file + dấu chấm + ký tự lạ. KHÔNG fold dấu, KHÔNG đổi dấu cách thành "_".
function walletSafeDocumentName(name) {
  const s = String(name || "")
    .normalize("NFC")                         // tên NFD (macOS) → dấu không bị lọc mất, xem attachmentDocumentName
    .replace(/\.[^.\s]+$/, "")               // bỏ đuôi file (.pdf, .jpg…)
    .replace(/[^\p{L}\p{N}_\-\s]+/gu, " ")   // giữ chữ (mọi ngôn ngữ), số, _, -, dấu cách; bỏ dấu chấm & ký tự khác
    .replace(/\s+/g, " ")
    .trim();
  return s.slice(0, 100) || "Tài liệu";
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
  // Bỏ đuôi ".pdf" + dấu chấm (giữ dấu cách/chữ có dấu) kẻo cổng báo "Tên tài liệu không hợp lệ".
  const safeName = walletSafeDocumentName(String(documentName || "").trim() || "Tài liệu chứng thực");
  setNativeValue(input, safeName, { typing: true, commit: true });
  await sleep(150);
  return true;
}

async function waitForUploadCompletion(dialog, previousText, uploadFailed = null) {
  await waitFor(() => {
    if (uploadFailed?.()) return true;
    const doneButton = findWalletUploadDoneButton(dialog);
    if (!doneButton) return true;
    if (!document.documentElement.contains(dialog)) return true;
    const text = foldedNodeText(doneButton);
    return !text.includes("dang tai len") && !doneButton.disabled && text !== previousText;
  }, 6000, 150);
}

async function waitForWalletDialogClosed(dialog, uploadFailed = null) {
  await waitFor(() =>
    !!uploadFailed?.() ||
    !document.documentElement.contains(dialog) ||
    dialog.getAttribute("data-state") === "closed" ||
    !isVisible(dialog),
    2500,
    100
  );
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
  await waitFor(() => !findLatestDialogByText("Danh sách tài liệu điện tử"), 3000, 100);
}

// ── Dùng lại giấy tờ trong Ví cá nhân (BE: chat/wallet_reuse.py, action wallet_list) ──
// API danh sách của ví chỉ trả cho token đăng nhập của cổng — extension không đọc token: mở hộp thoại ví của dòng hồ
// sơ để TRANG tự gọi, moj-upload-watch-main.js (MAIN world) chuyển phần dữ liệu trả về qua sự kiện dưới. Mỗi trang 10
// tệp, mới nhất trước → bấm "Sau" tới khi đủ số cần.
const WALLET_LIST_EVENT = "__HCC_MOJ_WALLET_LIST__";

// Nút "Close" mặc định của Radix trong hộp thoại này bị ẩn và bấm không đóng → bấm nút X ở tiêu đề trước.
async function closeWalletListDialog() {
  for (const dialog of findDialogsByText(WALLET_DIALOG_TITLE).filter(isVisible)) {
    Array.from(dialog.querySelectorAll("button")).filter((b) => isVisible(b) && b.querySelector("svg.lucide-x"))
      .forEach((b) => b.click());
  }
  if (await waitFor(() => !findLatestDialogByText(WALLET_DIALOG_TITLE), 1500, 100)) return;
  await closeDocumentWalletDialogs();
}

const WALLET_TAB_LABELS = { uploaded: "Tài liệu tải lên", issued: "Tài liệu được cấp" };

function walletTabButton(dialog, tab) {
  return findButtonByText(dialog, [WALLET_TAB_LABELS[tab] || WALLET_TAB_LABELS.uploaded]);
}

// tabs (bản BE có supportsWalletPick): đọc thêm tab "Tài liệu được cấp" sau tab tải lên. Tab được cấp không trả danh
// sách (trống / cổng gọi API khác) thì chỉ trả tab tải lên.
async function listWalletDocuments(limit, tabs) {
  const want = Math.max(1, Math.min(Number(limit) || 20, 50));
  const withIssued = Array.isArray(tabs) && tabs.includes("issued");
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
    if (withIssued) {
      const button = walletTabButton(opened.dialog, "issued");
      if (button) {
        button.click();
        await readTab("issued", 6000);
      }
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

// ── Đính giấy có sẵn trong ví bằng nút "Chọn" của đúng dòng (mục kế hoạch có walletPick) ──
// Cổng chỉ tính "dùng lại giấy tờ" khi chọn từ ví; tải lên lại là tạo tệp mới. Ví có thể hàng nghìn tệp, nhiều tệp
// trùng tên → tìm theo ô "Tìm kiếm tài liệu" rồi khớp ĐÚNG id qua danh sách API trả về (thứ tự dòng bảng = thứ tự
// danh sách). Không nghe được danh sách (trang chưa có hook) mới khớp theo tên trên dòng.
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
    // Chưa nghe được danh sách sau khi đổi tab (tab đang mở sẵn thì cổng không gọi lại) → chưa khớp theo tên vội: tìm
    // kiếm để có danh sách mang id, tránh chọn nhầm tệp trùng tên.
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
  const attachCell = attachmentFileCell(row);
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
    // Tên file là định danh tài liệu, không phải nhãn component. Phải so CHÍNH XÁC để
    // "Bảng điểm Đại học Duy Tân" không bị "Bảng điểm Đại học Duy Tân 2" nuốt, và HÒA
    // không nuốt HOÀN. Đã gặp thật: lượt đính đầu hỏng, lượt hai bị coi là trùng với bản
    // tự đánh số "… 2" của tài liệu khác → bỏ retry và tô xanh, dòng bắt buộc vẫn trống.
    return labels.some((label) => attachmentKeyEquals(attachedName, label));
  }) || null;
}

function findEmptyAttachmentRowByComponent(componentName) {
  return findAttachmentRows().find((row) =>
    componentTextMatches(row, componentName) && !rowHasAttachedFile(row)
  ) || null;
}

// Bảng thành phần hồ sơ có 5 cột (STT | Tên thành phần | Đính kèm tệp tin | Loại chứng thực |
// Thao Tác) nên ô tệp là cột 3. Bảng giấy ủy quyền ở bước chủ hồ sơ chỉ có 3 cột (Tên hồ sơ |
// Đính kèm | Hành động) → ô tệp là cột 2; đọc cứng cột 3 là trúng cột Hành động, sau khi bỏ
// nút view/delete thì còn rỗng, nên đính xong vẫn báo "cổng chưa ghi nhận".
function attachmentFileCell(row) {
  const cells = Array.from(row?.cells || []);
  if (isAuthorizationAttachmentRow(row)) return cells[1] || row || null;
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

// Toast lỗi của cổng, vd "Upload thất bại (File Service): Upload failed: 500 Internal Server Error".
// Đọc được câu này thì log ghi RÕ LÝ DO thay vì chỉ "ô vẫn trống", và lời nhắn cho cán bộ cũng
// nói đúng chuyện gì xảy ra. Không thấy toast → trả rỗng, không bịa.
function portalUploadErrorNodes() {
  return Array.from(document.querySelectorAll(
    '[role="alert"], [role="status"], [class*="toast" i], [class*="notification" i], [class*="snackbar" i]'
  )).filter(isVisible).map((node) => {
    const text = nodeText(node).replace(/\s+/g, " ").trim();
    if (!text || text.length > 300) return null;
    // Khớp trên chữ CÓ DẤU. Fold dấu là hỏng: "lỗi", "lời", "lợi" đều thành "loi" nên
    // "Lời nhắn…" và "Quyền lợi…" bị coi là lỗi. Cũng KHÔNG dò số mã HTTP trần: "500" khớp
    // cả "1.500.000 đồng"; câu lỗi thật luôn kèm chữ ("Error 500", "Upload failed: 502").
    if (!/lỗi|thất bại|không thành công|failed|error/.test(text.toLowerCase())) return null;
    return { node, text: text.slice(0, 200) };
  }).filter(Boolean);
}

/** Ảnh chụp toast lỗi CÒN SÓT sau khi đã dọn — lưới thứ hai cho toast không đóng được.
 *
 *  Chụp theo NỘI DUNG, không theo node: thư viện toast React hay dựng lại node mới cho cùng
 *  một lời than, so theo node là lại tưởng lỗi mới. */
function snapshotPortalUploadErrors() {
  return portalUploadErrorNodes().map((hit) => foldChoiceText(hit.text));
}

/** Toast lỗi MỚI so với `before` (danh sách nội dung đã thấy trước lượt này).
 *
 *  Đánh đổi cố ý: hai tệp liên tiếp hỏng với lời than Y HỆT thì tệp sau không được bỏ cuộc
 *  sớm — nó chờ hết hạn rồi mới báo. CHẬM còn hơn KHAI HỎNG OAN một tệp lành: chậm thì cán bộ
 *  chờ thêm vài giây, còn khai oan thì tệp không bao giờ được đính. */
function newPortalUploadError(before = []) {
  const seen = new Set(before);
  for (const hit of portalUploadErrorNodes()) {
    if (!seen.has(foldChoiceText(hit.text))) return hit.text;
  }
  return "";
}

// NGOẠI LỆ HẸP cho nguyên tắc "toast không phán quyết": chỉ câu lỗi TẢI TỆP của chính cổng
// ("Upload thất bại (File Service): Upload failed: 500…") mới được cắt vòng chờ. Không có nó, mỗi
// tệp hỏng phải chờ hết ~20s × 3 lượt ≈ 1 phút+ trong khi cổng đã báo hỏng ngay giây đầu.
// Ba lần khai hỏng oan trước đây đều do bắt chữ "lỗi" CHUNG CHUNG / gỡ toast; ở đây:
//   - chỉ khớp cụm upload-thất-bại, không khớp "lỗi" trơn → không bắt "Lời nhắn…", "1.500.000 đồng";
//   - chỉ toast MỚI theo nội dung so với mốc trước tệp này → toast tệp trước còn treo thì KHÔNG cắt
//     (chờ hết giờ như cũ — chậm chứ không oan);
//   - không bao giờ gỡ/bấm toast.
// Cắt sớm chỉ là HOÃN tệp sang lượt sau, không phải kết luận cuối: lượt sau bỏ qua dòng đã có tệp
// và bước soi lại bảng cuối cùng vẫn vớt tệp cổng ghi nhận trễ, nên không mất/không đính trùng.
function newPortalUploadFailure(before = []) {
  const seen = new Set(before);
  for (const hit of portalUploadErrorNodes()) {
    if (seen.has(foldChoiceText(hit.text))) continue;
    if (UPLOAD_FAILURE_RE.test(hit.text)) return hit.text;
  }
  return "";
}
// Hai câu cổng thật: "Upload thất bại (File Service): Upload failed: 500…" và
// "Tải lên tài liệu thất bại, vui lòng thử lại".
const UPLOAD_FAILURE_RE = /upload thất bại|upload failed|tải lên thất bại|tải lên tài liệu thất bại|tải tệp thất bại|không tải được (?:file|tệp)/i;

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

/** Đóng toast "Upload thất bại…" (nút X) TRƯỚC khi sang tệp kế.
 *
 *  Toast này của cổng treo rất lâu; còn trên màn thì tệp kế tiếp — dù chưa đính — bị đọc nhầm là
 *  hỏng, và một tệp hỏng thật với CÙNG câu than lại không được nhận là lỗi mới. Chỉ đóng đúng toast
 *  upload-thất-bại, không đụng thông báo khác của cổng. Không có nút X → để nguyên; mốc so theo
 *  nội dung (snapshot trước mỗi tệp) vẫn chặn đọc nhầm. */
async function dismissUploadFailureToasts() {
  const hits = portalUploadErrorNodes().filter((hit) => UPLOAD_FAILURE_RE.test(hit.text));
  let clicked = 0;
  for (const { node } of hits) {
    // Nút X có thể nằm ở khung toast bao ngoài vùng chữ → leo lên tối đa 4 cấp tìm nút đóng.
    let box = node;
    let closeBtn = null;
    for (let depth = 0; box && depth < 5 && !closeBtn; depth++, box = box.parentElement) {
      closeBtn = Array.from(box.querySelectorAll("button, [role='button'], [aria-label]")).find((b) => {
        if (!isVisible(b)) return false;
        const label = foldChoiceText(`${b.getAttribute("aria-label") || ""} ${b.getAttribute("title") || ""}`);
        const text = nodeText(b).trim();
        return label.includes("close") || label.includes("dong") || text === "×" || text === "x"
          || text === "✕" || b.hasAttribute("toast-close") || b.hasAttribute("data-close-button")
          || !!b.querySelector("svg.lucide-x");
      }) || null;
    }
    if (closeBtn) { clickLikeUser(closeBtn); clicked++; }
  }
  if (clicked) {
    await waitFor(() => !portalUploadErrorNodes().some((hit) => UPLOAD_FAILURE_RE.test(hit.text)), 1500, 100);
  }
  return clicked;
}

// Modal đóng CHỈ chứng minh cú click đã chạy. Cổng moj có thể đóng modal trong khi File Service
// trả 500 → dòng vẫn trống mà ta đã tô xanh và báo ok (đã gặp thật: 4 tệp chỉ vào được 2-3).
// Hậu điều kiện DUY NHẤT đáng tin: TÊN FILE xuất hiện thật trên dòng, và khác tên cũ.
// Poll bằng vòng lặp RIÊNG, KHÔNG dùng waitFor: waitFor không `await` callback nên với hàm async
// nó nhận về Promise (luôn truthy) và thoát ngay lần đầu → verify chỉ chạy 1 LẦN, không poll thật.
// Ngoài ra cổng moj hay ĐƠ (block main thread) rất lâu sau "Thêm vào ví & Chọn": phải nới thời gian
// (freeze có thể >12s) VÀ CHECK LẦN CUỐI sau khi hết đơ (Date.now vượt hạn ngay trong lúc đơ; thoát
// mà không check là bỏ sót đúng lúc dòng vừa gắn xong → báo "chưa ghi nhận" oan).
async function waitForPersistedAttachment(row, planItem = {}, previousName = "", timeout = 8000,
  uploadFailed = null) {
  const start = Date.now();
  const probe = async () => {
    const liveRow = await resolveLiveAttachmentRow(row, planItem);
    if (!liveRow) return null;
    const attachedName = rowAttachedFileName(liveRow);
    if (!attachedName || attachedName === previousName) return null;
    return { row: liveRow, fileName: attachedName };
  };
  while (Date.now() - start < timeout) {
    const hit = await probe();
    if (hit) return hit;
    if (uploadFailed?.()) break; // vẫn probe lần cuối bên dưới: tên đã lên thì vẫn là thành công
    await sleep(300);
  }
  return await probe(); // lần cuối: dòng có thể vừa cập nhật ngay khi cổng hết đơ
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
  if (!liveRow) return { error: "Không tìm thấy dòng hồ sơ để chọn tệp." };

  // Dọn tàn dư của tệp TRƯỚC trước khi click: modal cũ còn mở là cú click này thành vô nghĩa,
  // và ta sẽ làm việc trên đúng cái modal hỏng đó. Cổng vừa 502 thì nó rất hay chưa kịp đóng.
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
  if (!buttons.length) return { error: "Không tìm thấy nút Chọn tệp đính kèm.", row: liveRow };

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
      clickLikeUser(button);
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
    code: stuckDialog ? "wallet-stale-modal" : "wallet-modal-not-opened",
    error: stuckDialog
      ? "Modal Danh sách tài liệu điện tử của tệp trước còn treo, không mở được modal mới."
      : "Không mở được modal Danh sách tài liệu điện tử.",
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

async function addAttachmentComponent(componentName) {
  const reusableBlankRow = findReusableBlankAttachmentRow();
  if (reusableBlankRow) {
    const beforeRows = findAttachmentCandidateRows();
    await fillAttachmentComponentName(reusableBlankRow, componentName);
    const row = await waitFor(() => {
      if (document.documentElement.contains(reusableBlankRow) && componentTextMatches(reusableBlankRow, componentName)) {
        return reusableBlankRow;
      }
      const rows = findAttachmentRows();
      return rows.find((candidate) =>
        !beforeRows.includes(candidate) && componentTextMatches(candidate, componentName)
      ) || null;
    }, 3000, 100);
    if (row) {
      // KHÔNG tô xanh ở đây: mới tạo được DÒNG, chưa có FILE nào. Tô xanh sớm thì dù bước
      // đính sau đó hỏng, dòng vẫn giữ màu xanh từ trước → cán bộ tưởng đã xong.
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
      await fillAttachmentComponentName(dialog, componentName);
      await submitComponentName(dialog);
    }
  } else {
    const newRow = await waitFor(() => {
      const rows = findAttachmentCandidateRows();
      if (rows.length > beforeCount) return rows[rows.length - 1];
      return null;
    }, 1500, 100);
    if (newRow && findComponentNameInput(newRow)) {
      await fillAttachmentComponentName(newRow, componentName);
      await submitComponentName(newRow);
    }
  }

  const row = await waitFor(() => {
    const rows = findAttachmentCandidateRows();
    if (rows.length > beforeCount) {
      const newRows = rows.filter((row) => !beforeRows.includes(row));
      const matched = newRows.find((candidate) =>
        componentTextMatches(candidate, componentName) && !rowHasAttachedFile(candidate)
      );
      return matched || newRows.find((candidate) => !rowHasAttachedFile(candidate)) || null;
    }
    return rows.find((candidate) =>
      componentTextMatches(candidate, componentName) && !rowHasAttachedFile(candidate)
    ) || null;
  }, 4000, 120);

  if (!row) throw new Error(`Không thêm được thành phần hồ sơ "${componentName}".`);
  // KHÔNG tô xanh: xem chú thích ở nhánh dùng lại dòng trống phía trên.
  return row;
}

async function attachOneFileViaDocumentWallet(row, payloadFile, planItem = {}) {
  const intendedDocumentName = planItem.documentName || attachmentDocumentName(payloadFile);
  row = await resolveLiveAttachmentRow(row, planItem);
  if (!row) return { error: `Không tìm thấy dòng hồ sơ "${planItem.componentName || ""}".`, fileNames: [payloadFile.name] };
  // Không đóng modal ở đây: openDocumentWalletForRow đã dọn ngay trước khi chụp mốc, đóng ba
  // lần cho một tệp là mỗi lần hỏng phải trả thêm vài giây vô ích.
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
    return { code: openResult.code || null, error: openResult.error,
      fileNames: [payloadFile.name], debug: openResult.debug };
  }
  const dialog = openResult.dialog;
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

  const firstUploadButton = findButtonByText(dialog, ["Tải lên từ thiết bị"]);
  if (firstUploadButton) {
    firstUploadButton.click();
    await sleep(400);
  }

  const uploadInput = await waitFor(() =>
    dialog.querySelector("#upload-container input[type='file']") ||
    dialog.querySelector("input[type='file']"),
    2500,
    100
  );
  if (!uploadInput) return {
    code: "wallet-device-upload-not-opened",
    error: "Không tìm thấy input tải tệp trong modal.",
  };

  const file = dataUrlToFile(payloadFile, intendedDocumentName, { forceRename: planItem.virtualCopy === true });
  // Mốc toast để SOẠN CÂU BÁO LỖI cho đúng tệp này. Toast KHÔNG kết luận thành công; riêng câu
  // "upload thất bại" MỚI được hoãn tệp sớm (newPortalUploadFailure).
  const errorsBefore = snapshotPortalUploadErrors();
  const apiMark = mojFileApiMark();
  if (!setFilesOnInput(uploadInput, [file], { allowMultiple: false })) {
    markAttachmentResult(dialog, false);
    return { error: `Không gắn được file ${file.name} vào input tải tệp.`, fileNames: [file.name] };
  }

  // Cổng 502 ở bước tải tệp → dừng NGAY, trả câu cổng báo. Chờ hết hạn ở đây chỉ làm các tệp
  // còn lại phải xếp hàng; việc thử lại đã có vòng round-robin lo.
  // Cổng hiện đúng câu "upload thất bại" → hoãn tệp NGAY (xem newPortalUploadFailure).
  const uploadFailed = () => newPortalUploadFailure(errorsBefore) || newMojFileApiFailure(apiMark);
  await waitFor(
    () => uploadFailed() || dialog.querySelector('input[name="documentName"]') || findWalletUploadDoneButton(dialog),
    4000,
    100,
  );
  let doneButton = null;
  if (!uploadFailed()) {
    // Cổng hiển thị "Tên tài liệu" (không phải tên tệp) trên dòng thành phần → tắt đổi tên thì ô này cũng
    // mang tên tệp vừa tải lên; tệp ảo vẫn giữ tên loại giấy như tên tệp của nó.
    const walletDocumentName = renameAttachmentFiles || planItem.virtualCopy === true ? intendedDocumentName : file.name;
    const nameOk = await ensureWalletDocumentName(dialog, walletDocumentName);
    if (!nameOk) {
      markAttachmentResult(dialog, false);
      return { error: `Không tìm thấy ô Tên tài liệu cho file ${file.name}.`, fileNames: [file.name] };
    }
    doneButton = await waitFor(() => {
      if (uploadFailed()) return "upload-failed";
      const button = findWalletUploadDoneButton(dialog);
      if (button && !button.disabled) return button;
      return null;
    }, 6000, 100);
    if (doneButton === "upload-failed") doneButton = null;
  }
  if (!doneButton) {
    markAttachmentResult(dialog, false);
    const portalError = newPortalUploadError(errorsBefore) || newMojFileApiFailure(apiMark);
    return {
      code: "wallet-upload-rejected",
      error: `Cổng chưa tải xong ${file.name}${portalError ? ` — cổng báo: ${portalError}` : ""}.`,
      portalError,
      fileNames: [file.name],
    };
  }

  const previousText = foldedNodeText(doneButton);
  doneButton.click();
  await waitForUploadCompletion(dialog, previousText, uploadFailed);
  await waitForWalletDialogClosed(dialog, uploadFailed);
  if (document.documentElement.contains(dialog) && isVisible(dialog)) {
    await closeDocumentWalletDialogs();
  }
  const persisted = await waitForPersistedAttachment(row, planItem, existingName, 8000, uploadFailed);
  if (!persisted) {
    const liveRow = (await resolveLiveAttachmentRow(row, planItem)) || row;
    markAttachmentResult(liveRow || dialog, false);
    const portalError = newPortalUploadError(errorsBefore) || newMojFileApiFailure(apiMark);
    return {
      code: "wallet-file-not-persisted",
      error: `Cổng chưa ghi nhận ${file.name} vào dòng hồ sơ${portalError ? ` — cổng báo: ${portalError}` : ""}.`,
      fileNames: [file.name],
      portalError,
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

// ===== Engine đính kèm bảng-checkbox "attp-row" (port từ auto-fill-hcc-extension/content.js) =====
// Bảng mat-table/CDK: mỗi dòng giấy tờ có mat-checkbox (chọn) + radio rdo_File "Bản chính/Bản
// sao" (có cổng KHÔNG render radio, vd MAE — bỏ qua) + ô upload input[type=file] ở CUỐI dòng
// (KHÔNG phải cells[2] như findAttachmentFileInput mặc định). Khớp dòng bằng componentName
// (substring fold). Dùng cho cổng Bộ NN&MT (thủy sản) và các bảng cùng dạng.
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
// untickRows, vd "Quyết định hỗ trợ" của hỗ trợ vận chuyển hỏa táng) → bỏ tick. KHÔNG đụng dòng đã có tệp.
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
  const want = foldChoiceText(loaiBan || ""); // "ban chinh" | "ban sao" | "scan tep tin"
  if (!want) return;
  const radios = Array.from(row.querySelectorAll("mat-radio-button"));
  const target = radios.find((r) => foldChoiceText(nodeText(r)).includes(want));
  if (!target) {
    // Dòng tạo qua "Thêm giấy tờ" (iGate Quảng Trị): loại bản là mat-select "Bản chính / Bản sao" ngay trên dòng.
    const select = Array.from(row.querySelectorAll("mat-select"))
      .find((node) => /\bban (chinh|sao)\b/.test(foldChoiceText(nodeText(node))));
    if (!select || foldChoiceText(nodeText(select)).includes(want)) return; // MAE: không có gì để chọn
    (select.querySelector(".mat-select-trigger") || select).click();
    const option = await waitFor(() => Array.from(document.querySelectorAll(".cdk-overlay-container mat-option"))
      .filter(isVisible).find((node) => foldChoiceText(nodeText(node)).includes(want)), 2000, 100);
    if (option) option.click();
    else document.dispatchEvent(new KeyboardEvent("keydown", { bubbles: true, key: "Escape", code: "Escape" }));
    await sleep(200);
    return;
  }
  const input = target.querySelector('input[type="radio"]');
  if (input?.checked || target.classList.contains("mat-radio-checked")) return;
  (target.querySelector("label") || target).click();
  await sleep(150);
}

// Fingerprint tên tài liệu: bỏ đuôi file + mọi ký tự không phải chữ/số → chịu được dấu phân
// cách khác nhau hoặc tên bị cắt ngắn khi hiển thị.
function attpDocFingerprint(value) {
  return foldChoiceText(value || "").replace(/\.[a-z0-9]{2,5}$/i, "").replace(/[^a-z0-9]/g, "");
}

// Fingerprint các file ĐÃ đính trong ô upload của dòng (ô chứa input[type=file] — cột CUỐI,
// KHÁC cells[2] = cột "Loại bản") → không dùng rowAttachedFileName.
function attpRowAttachedFingerprints(row) {
  const input = row?.querySelector?.('input[type="file"]');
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

// CHỐNG TRÙNG: dòng đã có file trùng tài liệu này chưa? So 24 ký tự đầu (chịu tên bị cắt "...").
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
  // Gom item theo DÒNG (componentName) — 1 dòng có thể nhận NHIỀU file; set 1 lần với đủ
  // file để không ghi đè lẫn nhau (ô upload là multiple).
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
    // Ô upload ở CUỐI dòng (không phải cells[2]) → tìm trong cả dòng.
    const input = row.querySelector('input[type="file"]');
    if (!input) { errors.push(`Dòng "${first.documentName}" không có ô upload.`); continue; }
    const files = [];
    const sent = [];
    for (const item of pending) {
      const payload = payloadForPlanItem(payloadFiles, item);
      if (!payload) { errors.push(`Thiếu file cho "${item.fileName}".`); continue; }
      try { files.push(dataUrlToFile(payload, item.documentName)); sent.push({ item, payload }); }
      catch (e) {
        console.warn("[TLND-Attach] Đọc file lỗi:", item.fileName, e);
        errors.push(`Không đọc được tệp "${item.fileName}".`);
      }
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

// ===== Engine modal "Thêm giấy tờ" (target "add-document-dialog") — port từ auto-fill-hcc-extension/content/attach-mae.js =====
// Cổng iGate/Angular Material có nút "+ Thêm giấy tờ" mở modal app-add-form: input/mat-select[formcontrolname="form"]
// (Giấy tờ) → mat-select[formcontrolname="type"] (Loại giấy tờ) → input[formcontrolname="quantity"] (Số bản) →
// button[type="submit"] (Đồng ý). Modal tạo một dòng mới trong bảng, rồi engine attp-row đính tệp vào dòng đó.
// Chỉ chép nhánh chạy thẳng trong isolated world (cổng Bộ Nội vụ, Bộ Y tế…). Auto Fill có thêm cầu nối MAIN world
// riêng cho cổng NN&MT (attach-mae-main.js) — trợ lý chưa có thủ tục nào dùng modal này trên cổng NN&MT.
const ensureAddDocumentRows = (() => {
  const textOf = (node) => String(node?.textContent || "").replace(/\s+/g, " ").trim();
  const fold = (value) => String(value || "")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();

  function clickControl(node) {
    node.scrollIntoView?.({ block: "center", inline: "center" });
    node.focus?.();
    node.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, view: window }));
    node.click();
  }

  function setInput(input, value) {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set;
    if (setter) setter.call(input, String(value));
    else input.value = String(value);
    input.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: String(value) }));
    input.dispatchEvent(new KeyboardEvent("keyup", { bubbles: true, key: String(value).slice(-1) }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function documentRows() {
    return Array.from(document.querySelectorAll("tr")).filter((row) => !!row.querySelector('input[type="file"]'));
  }

  function documentRowName(row) {
    const cells = Array.from(row?.cells || []);
    const cell = cells[1] || cells[0] || row;
    const clone = cell.cloneNode(true);
    clone.querySelectorAll("button, svg, input, textarea, select").forEach((node) => node.remove());
    return textOf(clone)
      .replace(/\bBắt buộc\b/gi, "")
      .replace(/^Tên Hồ Sơ:\s*/i, "")
      .replace(/\s+/g, " ")
      .trim() || textOf(row);
  }

  function findDocumentRow(componentName) {
    const want = fold(componentName);
    if (!want) return null;
    return documentRows().find((row) => {
      const actual = fold(documentRowName(row));
      return actual === want || actual.includes(want) || want.includes(actual);
    }) || null;
  }

  function visibleOptions() {
    return Array.from(document.querySelectorAll(".cdk-overlay-container mat-option")).filter(isVisible);
  }

  function matchingOption(value) {
    const want = fold(value);
    const options = visibleOptions();
    return options.find((option) => fold(textOf(option)) === want) ||
      options.find((option) => fold(textOf(option)).includes(want)) ||
      options.find((option) => want.includes(fold(textOf(option)))) || null;
  }

  function visibleNotices() {
    const selector = [
      "snack-bar-container", ".mat-snack-bar-container", "simple-snack-bar",
      ".swal2-container", ".toast", ".toastr", "[role='alert']",
    ].join(",");
    return Array.from(document.querySelectorAll(selector)).filter(isVisible).map(textOf).filter(Boolean);
  }

  function documentHints(item) {
    const hints = Array.isArray(item?.formOptionHints) ? item.formOptionHints : [];
    return [...hints, String(item?.componentName || "")].map((hint) => String(hint || "").trim()).filter(Boolean);
  }

  // Chọn mục "Giấy tờ" trong các option đang hiện, theo thứ tự ưu tiên:
  //   1. formOptionHints của plan (BE khai, cụ thể → chung) rồi componentName — mục nào CHỨA chuỗi đó;
  //   2. (allowLoose) mục trùng ≥ 60% số từ của componentName, rồi mục chung "… khác".
  // Không đạt thì trả null — KHÔNG chọn bừa.
  function chooseDocumentOption(item, { allowLoose = false } = {}) {
    const entries = visibleOptions().map((option) => ({ option, text: textOf(option), key: fold(textOf(option)) }))
      .filter((entry) => entry.key);
    if (!entries.length) return null;
    for (const hint of documentHints(item).map(fold)) {
      const hit = entries.find((entry) => entry.key === hint) || entries.find((entry) => entry.key.includes(hint));
      if (hit) return hit;
    }
    if (!allowLoose) return null;
    const want = new Set(fold(item?.componentName).split(" ").filter((word) => word.length > 1));
    let best = null;
    let bestScore = 0;
    for (const entry of entries) {
      const words = new Set(entry.key.split(" "));
      const score = want.size ? [...want].filter((word) => words.has(word)).length / want.size : 0;
      if (score > bestScore) { bestScore = score; best = entry; }
    }
    if (best && bestScore >= 0.6) return best;
    return entries.find((entry) => /\bkhac\b/.test(entry.key)) || null;
  }

  function logDocumentCatalog() {
    const texts = visibleOptions().map(textOf).filter(Boolean);
    if (texts.length) console.info("[TLND-AddDoc] Danh mục Giấy tờ đang hiện:", texts);
    return texts;
  }

  // Ô "Giấy tờ" dạng DANH SÁCH CHỌN (mat-select).
  async function pickDocumentFromSelect(select, item) {
    clickControl(select.querySelector(".mat-select-trigger") || select);
    if (!(await waitFor(() => visibleOptions().length, 5000, 120))) {
      throw new Error("Không mở được danh sách Giấy tờ trong modal.");
    }
    const texts = logDocumentCatalog();
    const picked = chooseDocumentOption(item, { allowLoose: true });
    if (!picked) {
      throw new Error(`Danh mục Giấy tờ của cổng không có mục khớp "${item?.componentName}". `
        + `Một số mục: ${texts.slice(0, 8).join(" | ")}`);
    }
    clickControl(picked.option);
    const selected = await waitFor(() => fold(textOf(select.querySelector(".mat-select-value") || select))
      .includes(picked.key), 3000, 100);
    if (!selected) throw new Error(`Danh sách Giấy tờ chưa nhận mục "${picked.text}".`);
    return picked.text;
  }

  // Ô "Giấy tờ" dạng GÕ + GỢI Ý (input + mat-autocomplete). Nút Đồng ý chỉ mở khi đã CHỌN một gợi ý, nên lần
  // lượt: gõ từng hint → chọn mục chứa hint; hết hint thì xoá ô, mở toàn bộ danh mục bằng mũi tên ▾ và chọn
  // lỏng. Trả null khi không chọn được (bên gọi để tên tự gõ).
  async function pickDocumentFromAutocomplete(input, item) {
    const select = async (entry) => {
      clickControl(entry.option);
      const ok = await waitFor(() => fold(input.value) === entry.key, 3000, 100);
      if (!ok) throw new Error(`Ô Giấy tờ chưa nhận mục "${entry.text}".`);
      return entry.text;
    };
    for (const hint of documentHints(item)) {
      input.focus();
      setInput(input, hint);
      // Gợi ý có thể gọi API → chờ option chứa đúng hint (hoặc tới hạn).
      await waitFor(() => chooseDocumentOption(item), 2500, 150);
      logDocumentCatalog();
      const picked = chooseDocumentOption(item);
      if (picked) return await select(picked);
    }
    setInput(input, "");
    input.focus();
    input.dispatchEvent(new FocusEvent("focusin", { bubbles: true }));
    clickControl(input);
    const arrow = input.closest("mat-form-field")?.querySelector(".mat-form-field-suffix mat-icon");
    if (arrow && !visibleOptions().length) clickControl(arrow);
    await waitFor(() => visibleOptions().length, 4000, 150);
    logDocumentCatalog();
    const picked = chooseDocumentOption(item, { allowLoose: true });
    return picked ? await select(picked) : null;
  }

  // Tạo MỘT hàng giấy tờ qua modal. Trả về tên hàng thực tế được render để engine upload khớp đúng.
  async function ensureOneDocumentRow(item) {
    const componentName = String(item?.componentName || "").trim();
    if (!componentName) throw new Error("Plan Thêm giấy tờ thiếu componentName.");

    const existing = findDocumentRow(componentName);
    if (existing) return documentRowName(existing) || componentName;

    const beforeCount = documentRows().length;
    const addButton = Array.from(document.querySelectorAll("a, button")).find((node) =>
      isVisible(node) && fold(textOf(node)).endsWith("them giay to"));
    if (!addButton) throw new Error("Không tìm thấy nút Thêm giấy tờ trên cổng.");

    clickControl(addButton);
    const dialog = await waitFor(() =>
      Array.from(document.querySelectorAll("[role='dialog'], mat-dialog-container"))
        .filter(isVisible)
        .find((node) => fold(textOf(node)).includes("them giay to")), 5000, 100);
    if (!dialog) throw new Error("Không mở được modal Thêm giấy tờ.");

    let optionText = componentName;
    const formSelect = dialog.querySelector('mat-select[formcontrolname="form"]');
    if (formSelect) {
      // Cổng iGate tỉnh: ô "Giấy tờ" là DANH SÁCH CHỌN cố định, không gõ được tên.
      optionText = await pickDocumentFromSelect(formSelect, item);
    } else {
      const formInput = dialog.querySelector('input[formcontrolname="form"]');
      if (!formInput) throw new Error("Modal Thêm giấy tờ không có ô Giấy tờ.");
      if (Array.isArray(item?.formOptionHints) && item.formOptionHints.length) {
        // Plan có gợi ý danh mục: chọn mục cổng theo gợi ý.
        const chosen = await pickDocumentFromAutocomplete(formInput, item);
        if (chosen) optionText = chosen;
        else {
          // Không chọn được: thử tên tự gõ; cổng bắt chọn gợi ý thì Đồng ý vẫn khóa → báo lỗi bên dưới.
          setInput(formInput, componentName);
          formInput.dispatchEvent(new Event("blur", { bubbles: true }));
        }
      } else {
        formInput.focus();
        setInput(formInput, componentName);

        const documentOption = await waitFor(() => matchingOption(componentName), 6000, 150);
        if (documentOption) {
          optionText = textOf(documentOption);
          clickControl(documentOption);
          const documentSelected = await waitFor(() => fold(formInput.value) === fold(optionText), 3000, 100);
          if (!documentSelected) throw new Error("Autocomplete chưa nhận option Giấy tờ đã chọn.");
        } else {
          // Ô Giấy tờ nhận TÊN TỰ GÕ: giữ chữ đã gõ; form không hợp lệ thì nút Đồng ý vẫn disabled và báo lỗi bên dưới.
          formInput.dispatchEvent(new Event("blur", { bubbles: true }));
          if (fold(formInput.value) !== fold(componentName)) setInput(formInput, componentName);
        }
      }
    }
    await sleep(500);

    // iGate Quảng Trị: modal CHỈ có ô "Giấy tờ"; Số bản + Loại bản nằm ngay trên dòng mới tạo (engine attp-row
    // chọn loại bản sau). Thiếu hai ô này thì bỏ qua, không báo lỗi (trước đây lỗi → cả nhóm dồn về dòng Đơn).
    const typeSelect = dialog.querySelector('mat-select[formcontrolname="type"]');
    if (typeSelect) {
      clickControl(typeSelect.querySelector(".mat-select-trigger") || typeSelect);
      const typeName = item?.loaiBan || "Bản chính";
      const typeOption = await waitFor(() => matchingOption(typeName), 4000, 100);
      if (!typeOption) throw new Error(`Không tìm thấy Loại giấy tờ "${typeName}".`);
      clickControl(typeOption);
      await sleep(300);
    }

    const quantityInput = dialog.querySelector('input[formcontrolname="quantity"]');
    if (quantityInput) {
      quantityInput.focus();
      setInput(quantityInput, String(item?.quantity || 1));
      quantityInput.dispatchEvent(new Event("blur", { bubbles: true }));
    }

    const submit = await waitFor(() => {
      const btn = dialog.querySelector('button[type="submit"]');
      return btn && !btn.disabled ? btn : null;
    }, 4000, 120);
    if (!submit) throw new Error("Nút Đồng ý chưa sẵn sàng (form chưa hợp lệ).");
    clickControl(submit);
    const closed = await waitFor(() => !document.documentElement.contains(dialog) || !isVisible(dialog), 6000, 120);
    if (!closed) throw new Error("Modal không đóng sau khi bấm Đồng ý.");

    const row = await waitFor(() => {
      const matched = findDocumentRow(optionText) || findDocumentRow(componentName);
      if (matched) return matched;
      const rows = documentRows();
      // 8s như mốc "dòng nhận file" của máy đính kèm (Auto Fill chờ 15s; trợ lý cấm mốc chờ dài).
      return rows.length > beforeCount ? rows[beforeCount] || rows[rows.length - 1] : null;
    }, 8000, 120);
    if (!row) {
      const notices = visibleNotices();
      throw new Error(
        `Cổng đóng modal nhưng số hàng không tăng (${beforeCount} → ${documentRows().length})` +
        `${notices.length ? `. Thông báo cổng: ${notices.join(" | ")}` : "."}`);
    }
    return documentRowName(row) || optionText || componentName;
  }

  // Modal lỗi giữa chừng vẫn mở → đóng (nút X / Hủy, rồi Escape) để lần "Thêm giấy tờ" sau còn bấm được.
  async function closeOpenDialog() {
    const dialogs = () => Array.from(document.querySelectorAll("[role='dialog'], mat-dialog-container"))
      .filter(isVisible).filter((node) => fold(textOf(node)).includes("them giay to"));
    for (const dialog of dialogs()) {
      const close = dialog.querySelector(".close-button, button[mat-dialog-close], [mat-dialog-close]")
        || Array.from(dialog.querySelectorAll("button")).find((btn) => /^(close|clear|huy|dong)$/.test(fold(textOf(btn))));
      if (close) clickControl(close);
      else document.dispatchEvent(new KeyboardEvent("keydown", { bubbles: true, key: "Escape", code: "Escape" }));
    }
    await waitFor(() => !dialogs().length, 3000, 120);
  }

  // Tạo dòng cho TỪNG mục: dòng nào lỗi (vd danh mục cổng không có mục khớp) chỉ mục đó bị đánh dấu `failed`,
  // các dòng khác vẫn tạo và nhận tệp của mình.
  return async function ensureAddDocumentRows(items) {
    // Nhiều tệp cùng một dòng: chỉ tạo dòng MỘT lần. Tên dòng thật là tên mục danh mục cổng (có thể khác
    // componentName) nên phải nhớ theo componentName gốc.
    const created = new Map();
    const failed = new Map();
    for (const item of items || []) {
      const key = fold(item?.componentName);
      item.addDocumentFailed = false; // plan có thể dùng lại khi "Đính kèm lại"
      if (failed.has(key)) {
        item.addDocumentFailed = true;
        continue;
      }
      try {
        const componentName = created.get(key) || await ensureOneDocumentRow(item);
        created.set(key, componentName);
        // Engine upload phải khớp theo NHÃN thực tế Angular render (có thể khác chuỗi gửi lên).
        if (componentName) item.componentName = componentName;
      } catch (error) {
        console.warn("[TLND-AddDoc] Không tạo được hàng giấy tờ:", item?.componentName, error);
        failed.set(key, `${item?.componentName}: ${error?.message || String(error)}`);
        item.addDocumentFailed = true;
        await closeOpenDialog();
      }
    }
    if (!failed.size) return { ok: true };
    return { error: [...failed.values()].join("; "), failedCount: failed.size };
  };
})();

// Bảng attp-row trộn với dòng phải tạo qua modal "Thêm giấy tờ" (vd Đăng ký nội quy lao động, Bộ Nội vụ: 4 dòng cố
// định + dòng Giấy ủy quyền). Chạy fixed-slot + attp-row trước, rồi tạo dòng động và đính bằng chính engine attp-row.
// Modal không tạo được dòng mà BE có dòng dự phòng (fallbackComponentName) → đính chung vào dòng đó.
async function attachFilesWithAddDocumentDialog(payloadFiles, allAttachments) {
  const attachedNames = [];
  const skippedNames = [];
  const partial = (error) => ({
    error, attached: attachedNames.length, skipped: skippedNames.length, fileNames: attachedNames, skippedNames,
  });
  const collect = (result) => {
    attachedNames.push(...(result.fileNames || []));
    skippedNames.push(...(result.skippedNames || []));
    return result.error;
  };
  const addDocumentItems = allAttachments.filter((item) => item.target === "add-document-dialog");
  const fixedSlotItems = allAttachments.filter((item) => item.target === "fixed-slot");
  const attpItems = allAttachments.filter((item) => item.target === "attp-row");

  if (fixedSlotItems.length) {
    const error = collect(await attachFilesByFixedSlot(payloadFiles, fixedSlotItems));
    if (error) return partial(error);
  }
  if (attpItems.length) {
    const error = collect(await attachFilesByAttpRow(payloadFiles, attpItems));
    if (error) return partial(error);
  }

  // Chỉ mục KHÔNG tạo được dòng mới rơi về dòng dự phòng; mục đã có dòng vẫn đính vào dòng của nó.
  const ensureResult = await ensureAddDocumentRows(addDocumentItems);
  const failedItems = addDocumentItems.filter((item) => item.addDocumentFailed);
  const dynamicRowItems = addDocumentItems.filter((item) => !item.addDocumentFailed)
    .map((item) => ({ ...item, target: "attp-row", needsAddComponent: false }));
  if (failedItems.some((item) => !item.fallbackComponentName)) return partial(ensureResult.error);

  if (dynamicRowItems.length) {
    const dynamicError = collect(await attachFilesByAttpRow(payloadFiles, dynamicRowItems));
    if (dynamicError) return partial(dynamicError);
  }
  const notes = [];
  if (failedItems.length) {
    const fallbackItems = failedItems.map((item) => ({
      ...item,
      target: "attp-row",
      needsAddComponent: false,
      componentName: item.fallbackComponentName,
      loaiBan: "", // giữ loại bản của dòng dự phòng, không đổi sang loại của giấy tờ gốc
    }));
    const fallbackError = collect(await attachFilesByAttpRow(payloadFiles, fallbackItems));
    const rowNames = [...new Set(failedItems.map((item) => item.componentName))].join("; ");
    const fallbackNames = [...new Set(failedItems.map((item) => item.fallbackComponentName))].join("; ");
    const note = `Không thêm được dòng "${rowNames}" qua nút Thêm giấy tờ (${ensureResult.error}) — `
      + `đã đính kèm chung vào dòng "${fallbackNames}". Vui lòng ghi rõ ở phần Ghi chú hồ sơ.`;
    if (fallbackError) return partial(`${note} ${fallbackError}`);
    notes.push(note);
  }
  return {
    ok: true,
    method: failedItems.length ? "attp-row+add-document-dialog-fallback" : "attp-row+add-document-dialog",
    attached: attachedNames.length,
    skipped: skippedNames.length,
    fileNames: attachedNames,
    skippedNames,
    ...(notes.length ? { notes } : {}),
  };
}

function isIdentityAttachmentItem(item) {
  // Chứng thực chữ ký định tuyến giấy tờ tùy thân bằng ô cố định STT2. Dựa vào chỉ số ô
  // trước để cả Hộ chiếu/Giấy chứng nhận căn cước cũng không bị ép nhầm về STT1 khi split.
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

  // 1 file ảo vào STT1). KHÔNG chạy heuristic đảo CCCD↔STT1 nữa kẻo đẩy nhầm giấy tờ thật lên STT1.
  if (procedure === "chung-thuc-ban-sao" && items.length > 1 && !items.some((it) => it.virtualCopy)) {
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

async function rowForPlanItem(planItem) {
  const componentName = planItem?.componentName || "Tài liệu chứng thực";
  const wantsNewComponent = planItem?.target === "new" || planItem?.needsAddComponent;
  // Thành phần thêm mới: dòng trống phải TRÙNG KHÍT tên. So chứa nhau thì "X 2" (BE đánh số tài liệu cùng loại) lấy
  // mất dòng trống "X" của tài liệu đang chờ đính lại → tài liệu đó thêm dòng "X" thứ hai, cổng chặn chuyển bước
  // "Tên hồ sơ không được trùng nhau".
  const emptyExistingRow = wantsNewComponent
    ? findAttachmentRows().find((row) =>
      !rowHasAttachedFile(row) && attachmentKeyEquals(attachmentComponentName(row), componentName)) || null
    : findEmptyAttachmentRowByComponent(componentName);
  if (emptyExistingRow) return emptyExistingRow;
  if (wantsNewComponent) {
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
  if (isBcaPhotoUploadInput(input)) return false; // ô ảnh 4x6 / trang hộ chiếu đầu form Bộ Công an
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

function findFixedSlotInput(item, usedInputs) {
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
  await chooseBootstrapFileOptionForInput(input);
  const ok = setFilesOnInput(input, [file], { assumeConsumed: true });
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

/** Lời cổng báo VƯỢT DUNG LƯỢNG, vd "Tổng dung lượng file của 1 loại giấy tờ không được quá 2.6MB".
 *  Tách riêng khỏi portalUploadErrorNodes: câu này KHÔNG chứa "lỗi/thất bại/500" nên bộ lọc lỗi
 *  chung không bắt được, mà đây lại là tín hiệu cần xử lý khác hẳn — dời sang ô khác, không phải
 *  thử lại cùng chỗ (thử lại bao nhiêu lần cũng vẫn quá dung lượng). */
function sizeLimitToastNodes() {
  return Array.from(document.querySelectorAll(
    '[role="alert"], [role="status"], [class*="toast" i], [class*="notification" i],'
    + ' [class*="snackbar" i], [class*="message" i]'
  )).filter(isVisible).map((node) => {
    const text = nodeText(node).replace(/\s+/g, " ").trim();
    if (!text || text.length > 300) return null;
    const folded = foldChoiceText(text);
    if (!folded.includes("dung luong")) return null;
    if (!/khong duoc qua|vuot qua|toi da|khong vuot|gioi han/.test(folded)) return null;
    return { node, text: text.slice(0, 200) };
  }).filter(Boolean);
}

/** Ảnh chụp toast quá-dung-lượng ĐANG hiện, để lượt sau phân biệt được cái MỚI với cái còn sót.
 *  Toast của cổng sống vài giây; lần thử ô dự phòng diễn ra ngay sau lần thử ô chính nên toast
 *  cũ gần như chắc chắn còn trên màn hình. Không chụp trước thì lần thử thứ hai đọc lại đúng
 *  câu cũ và báo hỏng oan — đã gặp thật: tệp VÀO ĐƯỢC dòng 2 nhưng vẫn bị báo không đính được. */
function snapshotSizeLimitToasts() {
  return sizeLimitToastNodes().map((hit) => foldChoiceText(hit.text));
}

/** Toast quá dung lượng MỚI so với `before` (danh sách nội dung đã thấy trước lượt này).
 *
 *  So theo NỘI DUNG, không theo node: thư viện toast React hay dựng node mới cho cùng một lời
 *  than, so theo node là lại tưởng toast mới — đúng cái bẫy đã làm hỏng đường toast lỗi tải tệp. */
function newSizeLimitError(before = []) {
  const seen = new Set(before);
  for (const hit of sizeLimitToastNodes()) {
    if (!seen.has(foldChoiceText(hit.text))) return hit.text;
  }
  return "";
}

/** Chờ toast quá dung lượng MỚI xuất hiện sau `before`. Ngắn thôi: toast hiện gần như tức thì,
 *  chờ lâu là làm chậm mọi tệp đính THÀNH CÔNG (đường đi thường xuyên nhất). */
async function waitPortalSizeLimitError(before = [], ms = 1200) {
  const deadline = Date.now() + ms;
  while (Date.now() < deadline) {
    const text = newSizeLimitError(before);
    if (text) return text;
    await sleep(150);
  }
  return "";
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
//  - Cổng lưu tệp dưới tên mới: bỏ dấu, dấu cách → "_", thêm mốc giờ (eForm Nth Bộ Công an, ảnh chạy thật 19/11:
//    "Hộ chiếu phổ thông cấp lần gần nhất.pdf" hiện thành "Ho_chieu_pho_thong_cap_lan_gan_nhat_1795056740.pdf") → so cả
//    bản bỏ mốc giờ (10 chữ số giây / 13 chữ số mili giây ở cuối), vẫn đòi trùng trọn tên.
function shownIndexForFile(shown, file, memory) {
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

const ATTACH_LANDED_STYLE_ID = "tlnd-attach-landed-style";

// Tô xanh + dấu ✓ đúng chip tên tệp đã lên cổng (viền <tr> không hiện trên bảng của cổng nên tô ô chứa chip).
function markLandedFileChips(row, files) {
  if (!document.getElementById(ATTACH_LANDED_STYLE_ID)) {
    const st = document.createElement("style");
    st.id = ATTACH_LANDED_STYLE_ID;
    st.textContent = ".tlnd-attach-landed{color:#2e7d32 !important;font-weight:600 !important}"
      + ".tlnd-attach-landed::before{content:\"\\2713  \";color:#2e7d32;font-weight:700}";
    (document.head || document.documentElement).appendChild(st);
  }
  const memory = readUploadedNames();
  const fileRe = /\.(pdf|jpe?g|png|webp|docx?|xlsx?)\b/i;
  const chips = Array.from(row?.querySelectorAll?.("*") || []).filter((el) => !el.children.length
    && fileRe.test(el.textContent || "")
    && files.some((file) => shownIndexForFile([attpDocFingerprint(el.textContent)], file, memory) >= 0));
  chips.forEach((el) => el.classList.add("tlnd-attach-landed"));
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

  const bySlot = new Map();
  attachments.forEach((item, i) => {
    const key = item.repeatUpload
      ? `${item.slotKey || `idx-${item.slotIndex}`}-repeat-${i}`
      : item.slotKey || `idx-${item.slotIndex}`;
    if (!bySlot.has(key)) bySlot.set(key, { item, indices: [] });
    bySlot.get(key).indices.push(i);
  });
  // Cổng tick sẵn mọi dòng (bảng 29 dòng GPXD, dvc.moc Bộ Xây dựng): dòng tick mà trống chặn chuyển bước → bỏ tích hết
  // trước khi đính, dòng nào đính được thì tích lại.
  const untick = attachments.some((item) => item.untickUnplannedRows);
  if (untick) await uncheckAllAttpRows();

  for (const { item, indices } of bySlot.values()) {
    const slotLabel = item.slotName || item.componentName || "";
    const files = dataUrlFilesForBatch(indices
      .map((i) => ({ payload: payloadForPlanItem(payloadFiles, attachments[i], i), documentName: attachments[i].documentName }))
      .filter((entry) => entry.payload));
    if (!files.length) {
      errors.push(`Không tìm thấy file cho ô "${slotLabel}".`);
      continue;
    }
    const fileNames = files.map((f) => f.name);

    // (1) Ô upload trực tiếp: input ẩn cạnh .btn_upload (vd mai táng).
    const input = findFixedSlotInput(item, usedInputs);
    if (input) {
      if (!item.repeatUpload) usedInputs.add(input);
      console.log("[AutoFill-FixedSlot] attaching (input)", { slotIndex: item.slotIndex, slotName: slotLabel, fileNames });
      const markTarget = input.closest("tr") || input.closest("td") || input.parentElement || input;
      const pending = filesNotOnRow(markTarget, files);
      skippedNames.push(...fileNames.filter((name) => !pending.some((f) => f.name === name)));
      if (!pending.length) {
        markAttachmentResult(markTarget, true);
        continue;
      }
      await chooseBootstrapFileOptionForInput(input);
      // assumeConsumed: form mai táng reset input.files sau khi đọc → lấy kết quả gán trước dispatch.
      const ok = setFilesOnInput(input, pending, { assumeConsumed: true });
      if (!ok) {
        markAttachmentResult(markTarget, false);
        errors.push(`Không gắn được file vào ô "${slotLabel}".`);
        continue;
      }
      // Gán được vào input chưa phải là đã lên cổng: cổng tải tệp lên File Service bất đồng bộ và có thể hỏng
      // im lặng. Chỉ nhận thành công khi tên tệp hiện trên dòng. Nhớ tệp nguồn trước để so khớp chịu được tên
      // bị cổng cắt ngắn khi hiển thị.
      rememberUploadedFiles(pending);
      const liveRow = () => (markTarget.isConnected ? markTarget
        : findFixedSlotInput(item, new Set())?.closest("tr") || markTarget);
      const landed = await waitFor(() => fixedSlotFilesLanded(liveRow(), pending), FIXED_SLOT_LAND_TIMEOUT_MS, 300);
      if (!landed) {
        markAttachmentResult(liveRow(), false);
        errors.push(`Cổng chưa ghi nhận tệp ở ô "${slotLabel}" — tên tệp không hiện trên dòng.`);
        continue;
      }
      markLandedFileChips(liveRow(), pending);
      if (untick && liveRow().matches?.("tr")) await tickAttpRowCheckbox(liveRow());
      attachedNames.push(...pending.map((f) => f.name));
      continue;
    }

    // (2) Ô kiểu bảng + menu: mở "Chọn tệp tin" → input ẩn trong overlay (vd khai sinh liên thông).
    // Gắn vào MỘT ô, trả về lý do cổng chặn (nếu có) để người gọi quyết định dời ô.
    const tryMenuSlot = async (slotItem, label) => {
      const trigger = findMenuSlotTrigger(slotItem, usedTriggers);
      if (!trigger) return { found: false };
      if (!slotItem.repeatUpload) usedTriggers.add(trigger);
      const markTarget = trigger.closest("tr") || trigger.closest("td") || trigger.parentElement || trigger;
      const pending = filesNotOnRow(markTarget, files);
      const pendingNames = pending.map((f) => f.name);
      const skipped = fileNames.filter((name) => !pendingNames.includes(name));
      if (!pending.length) {
        markAttachmentResult(markTarget, true);
        return { found: true, ok: true, attached: [], skipped };
      }
      console.log("[AutoFill-FixedSlot] attaching (menu)", {
        slotIndex: slotItem.slotIndex, slotName: label, fileNames: pendingNames,
      });
      const menuInput = await openMenuGetFileInput(trigger);
      if (!menuInput) {
        await closeOpenMenu();
        return { found: true, ok: false, error: `Không mở được ô đính kèm "${label}".` };
      }
      // Chụp toast ĐANG hiện TRƯỚC khi gắn: lần thử ô dự phòng chạy ngay sau lần thử ô chính
      // nên toast cũ còn nguyên trên màn hình, không chụp trước là đọc lại chính nó.
      const toastsBefore = snapshotSizeLimitToasts();
      const ok = setFilesOnInput(menuInput, pending, { assumeConsumed: true });
      await sleep(500);
      await closeOpenMenu();
      // THÀNH CÔNG = BẰNG CHỨNG DƯƠNG: tên tệp hiện thật trong dòng. POLL tới ~7s vì cổng cập nhật
      // bất đồng bộ; song song canh toast "quá dung lượng". Hết giờ mà tên CHƯA hiện = ô KHÔNG nhận
      // (tổng dung lượng 1 loại giấy tờ vượt ngưỡng, hoặc ô 1-tệp đã đầy) → coi là HỎNG để dời ô dự
      // phòng. TRƯỚC ĐÂY coi "vắng toast" là thành công → toast lỡ nhịp (chỉ chờ 1.2s) thành "thành
      // công giả": tệp không vào mà cũng không dời sang ô khác.
      let landed = false, sizeError = "";
      if (ok) {
        const deadline = Date.now() + 7000;
        while (Date.now() < deadline) {
          if (pendingNames.every((name) => menuSlotRowText(trigger).includes(foldChoiceText(name)))) { landed = true; break; }
          const t = newSizeLimitError(toastsBefore);
          if (t) { sizeError = t; break; }
          await sleep(200);
        }
      }
      if (!ok || !landed) {
        markAttachmentResult(markTarget, false);
        return { found: true, ok: false, sizeError, row: markTarget,
          error: sizeError || `Ô "${label}" không nhận thêm tệp.` };
      }
      if (untick && trigger.closest("tr")) await tickAttpRowCheckbox(trigger.closest("tr"));
      rememberUploadedFiles(pending);
      markLandedFileChips(markTarget, pending);
      return { found: true, ok: true, attached: pendingNames, skipped };
    };

    const first = await tryMenuSlot(item, slotLabel);
    if (first.found) {
      if (first.ok) {
        attachedNames.push(...first.attached);
        skippedNames.push(...first.skipped);
        continue;
      }
      // Ô chính KHÔNG nhận tệp (quá dung lượng, ô 1-tệp đã đầy…) → thử ô DỰ PHÒNG do BE chỉ định
      // (chỉ giấy tờ được phép dời mới có). Trước đây chỉ dời khi bắt được toast size; giờ dời khi
      // ô chính HỎNG bất kể lý do — vì tệp đằng nào cũng không vào được ô chính, dời còn hơn bỏ sót.
      const fallbackLabel = item.fallbackSlotName || "";
      if (item.fallbackSlotKey || Number.isInteger(item.fallbackSlotIndex)) {
        console.warn("[AutoFill-FixedSlot] ô chính không nhận → chuyển sang ô dự phòng", {
          from: slotLabel, to: fallbackLabel, sizeError: first.sizeError, error: first.error, fileNames,
        });
        const second = await tryMenuSlot({
          ...item,
          slotKey: item.fallbackSlotKey,
          slotIndex: item.fallbackSlotIndex,
          slotName: fallbackLabel,
        }, fallbackLabel || `ô ${Number(item.fallbackSlotIndex) + 1}`);
        if (second.found && second.ok) {
          attachedNames.push(...second.attached);
          skippedNames.push(...second.skipped);
          continue;
        }
        // Cả hai ô đều không nhận → nói RÕ tệp nào để cán bộ tự đính, kèm nguyên văn cổng báo (nếu có).
        const reason = second.sizeError || first.sizeError || second.error || first.error || "cổng từ chối";
        errors.push(
          `Không đính được ${fileNames.join(", ")}: ô "${slotLabel}" và ô "${fallbackLabel}" đều `
          + `không nhận thêm — ${reason}`
        );
        continue;
      }
      errors.push(first.error);
      continue;
    }

    errors.push(`Không tìm thấy ô đính kèm "${slotLabel}".`);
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
    method: "fixed-slot",
    attached: attachedNames.length,
    skipped: skippedNames.length,
    fileNames: attachedNames,
    skippedNames,
  };
}

// Chế độ TÁCH HỒ SƠ: chứng thực bản sao luôn đưa tài liệu của tab hiện tại vào STT1.
// Riêng chứng thực chữ ký mới giữ giấy tùy thân ở STT2.
function forceRow1PlanItem(item, procedure) {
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

// Nút thùng rác ở cột Thao Tác — CHỈ dòng do "Thêm thành phần hồ sơ" sinh ra mới có (dòng có sẵn
// trong form chỉ có xem/in). Bấm là xóa cả dòng lẫn tệp của nó.
function findAddedRowDeleteButton(row) {
  return Array.from(row?.querySelectorAll?.('img[alt="delete"]') || [])
    .map((img) => img.closest("button"))
    .find((b) => b && isVisible(b)) || null;
}

// Cổng hiện HỘP XÁC NHẬN role="alertdialog" ("Bạn có muốn xóa tệp đính kèm" / nút "Xác nhận") — role
// KHÁC "dialog" nên findLatestDialog không bắt được.
function findDeleteConfirmDialog() {
  return Array.from(document.querySelectorAll('[role="alertdialog"], [role="dialog"]'))
    .filter(isVisible)
    .find((d) => foldedNodeText(d).includes("xoa")) || null;
}

async function confirmDeleteDialog(dialog) {
  const yes = dialog ? findButtonByText(dialog, ["Xác nhận", "Đồng ý", "Xóa", "Có"]) : null;
  if (yes) { yes.click(); await sleep(300); }
}

async function clearAddedAttachmentRows() {
  let removed = 0;
  for (let guard = 0; guard < 20; guard++) {
    const btn = findAttachmentRows().map(findAddedRowDeleteButton).find(Boolean);
    if (!btn) break;
    const before = findAttachmentRows().length;
    btn.click();
    await confirmDeleteDialog(await waitFor(findDeleteConfirmDialog, 2000, 100));
    const shrank = await waitFor(() => findAttachmentRows().length < before, 2500, 100);
    if (!shrank) break; // không xóa được → dừng, tránh lặp vô hạn
    removed++;
  }
  return removed;
}

// Cổng Bộ VHTTDL (liz): mỗi tệp đã đính trong dòng có <app-upload-flie-multi> là
// <span><span class="file_name" title="…">…</span><div>[Ký số][Download][…]<button class="warn"><i class="fas fa-trash-alt">
// </i></button></div></span>. Cổng nhận thêm bản trùng chứ không thay tệp → đính kèm lại mà không bấm thùng rác thì
// mỗi dòng mang hai bản. Nút "warn btn primary mdc-button" đứng cạnh KHÔNG phải nút xoá — nhận theo icon thùng rác.
const LIZ_DIALOGS = 'mat-dialog-container, .mat-mdc-dialog-container, .swal2-popup, [role="dialog"], [role="alertdialog"]';

function isLizAttachPage() {
  return !!document.querySelector("app-upload-flie-multi");
}

function lizAttachedFiles() {
  return Array.from(document.querySelectorAll("tr"))
    .filter((row) => row.querySelector("app-upload-flie-multi"))
    .flatMap((row) => Array.from(row.querySelectorAll(".file_name")))
    .map((name) => {
      const entry = name.parentElement;
      return { entry, button: entry?.querySelector("i.fa-trash-alt, i.fa-trash")?.closest("button") || null };
    })
    .filter(({ entry, button }) => entry && button && isVisible(button) && !button.disabled);
}

async function clearLizAttachedFiles() {
  let removedFiles = 0;
  const failed = new Set();
  for (let guard = 0; guard < 40; guard++) {
    const files = lizAttachedFiles();
    const target = files.find(({ entry }) => !failed.has(entry));
    if (!target) break;
    const dialogsBefore = new Set(Array.from(document.querySelectorAll(LIZ_DIALOGS)).filter(isVisible));
    target.button.click();
    // Cổng xoá xong thì bớt một tệp (Angular có thể vẽ lại cả danh sách → đếm, không bám node cũ).
    const gone = () => lizAttachedFiles().length < files.length;
    // Có cổng hỏi lại trước khi xoá (hộp Material / SweetAlert) → chỉ bấm hộp MỚI mọc sau cú bấm.
    const dialog = await waitFor(() => Array.from(document.querySelectorAll(LIZ_DIALOGS))
      .find((d) => isVisible(d) && !dialogsBefore.has(d)) || (gone() ? "gone" : null), 2000, 100);
    if (dialog && dialog !== "gone") {
      const yes = findButtonByText(dialog, ["Xác nhận", "Đồng ý", "Xóa", "Có", "OK"]);
      if (yes) { yes.click(); await sleep(300); }
    }
    if (await waitFor(gone, 4000, 100)) removedFiles++;
    else failed.add(target.entry); // không xoá được → bỏ qua tệp này, tránh lặp vô hạn
  }
  console.log("[TLND-Attach] gỡ tệp lượt trước (liz)", { removedFiles, failed: failed.size });
  return { removedRows: 0, removedFiles };
}

// eForm Nth cổng DVC Bộ Công an (dichvucong.bocongan.gov.vn — hộ chiếu, mẫu con dấu, thị thực, thẻ tạm trú): mỗi tệp đã
// đính trong cột "Tệp tin" của bảng Thành phần hồ sơ là [thùng rác][tải về][biểu tượng + tên tệp]. Cổng nhận thêm bản
// trùng chứ không thay (ảnh chạy thật 19/11: "Hoàn tất điều chỉnh, đính kèm lại" xong dòng hộ chiếu mang HAI tệp) → gỡ
// từng tệp bằng thùng rác. DOM nút thùng rác SUY từ ảnh (chưa crawl): icon fa-trash / glyphicon-trash, ảnh delete/trash
// hoặc title "Xóa" nằm trong ô chứa input[type=file]; khối tải ảnh chân dung đầu trang không đụng tới.
const BCA_NTH_HOST = "dichvucong.bocongan.gov.vn";
// DOM thật (user gửi 19/11): ul[id^="ul_file_info_"] > li > span.trash-file[title="Remove this file"] > i.fa-trash-o —
// đứng đầu; phần còn lại giữ làm dự phòng cho bản cổng khác.
const BCA_NTH_TRASH = "span.trash-file, [title='Remove this file'], i.fa-trash, i.fa-trash-o, i.fa-trash-alt, "
  + ".glyphicon-trash, img[src*='delete'], img[src*='trash'], "
  + "[title='Xóa'], [title='Xoá'], [title='Xóa tệp'], [title='Xóa file'], [title='Xoá tệp']";
const BCA_NTH_DIALOGS = ".modal.in, .modal.show, .bootbox, .jconfirm-box, .swal2-popup, [role='dialog'], [role='alertdialog']";

function isBcaNthAttachPage() {
  return typeof location !== "undefined" && location.hostname === BCA_NTH_HOST;
}

function bcaNthTrashButtons() {
  const seen = new Set();
  return Array.from(document.querySelectorAll("tr"))
    .filter((row) => row.querySelector('input[type="file"]') && !isBcaPhotoUploadRow(row))
    .flatMap((row) => {
      const cell = row.querySelector('input[type="file"]').closest("td") || row;
      // Icon <i> nằm trong span.trash-file (nơi cổng gắn sự kiện) → quy về span để không bấm hai lần cùng một tệp.
      return Array.from(cell.querySelectorAll(BCA_NTH_TRASH))
        .map((icon) => icon.closest("span.trash-file, a, button, [onclick]") || icon);
    })
    .filter((button) => {
      if (seen.has(button) || !isVisible(button) || button.disabled) return false;
      seen.add(button);
      return true;
    });
}

async function clearBcaNthAttachedFiles() {
  let removedFiles = 0;
  const failed = new Set();
  for (let guard = 0; guard < 30; guard++) {
    const buttons = bcaNthTrashButtons();
    const target = buttons.find((button) => !failed.has(button));
    if (!target) break;
    const dialogsBefore = new Set(Array.from(document.querySelectorAll(BCA_NTH_DIALOGS)).filter(isVisible));
    // Dòng tệp (li) mới là thứ phải mất: cổng có thể ẩn icon trước rồi mới gỡ li sau khi máy chủ trả lời.
    const item = target.closest("li");
    target.click();
    const gone = () => (item
      ? !item.isConnected || !isVisible(item)
      : !target.isConnected || !isVisible(target) || bcaNthTrashButtons().length < buttons.length);
    // Cổng hỏi lại "Bạn có chắc chắn muốn xóa?" (hộp bootstrap / bootbox / jconfirm) → chỉ bấm hộp MỚI mọc sau cú bấm.
    const dialog = await waitFor(() => Array.from(document.querySelectorAll(BCA_NTH_DIALOGS))
      .find((d) => isVisible(d) && !dialogsBefore.has(d)) || (gone() ? "gone" : null), 2000, 100);
    if (dialog && dialog !== "gone") {
      const yes = findButtonByText(dialog, ["Đồng ý", "Xác nhận", "Xóa", "Xoá", "Có", "OK"])
        || Array.from(dialog.querySelectorAll("a.btn")).find((a) => isVisible(a)
          && /^(dong y|xac nhan|xoa|co|ok)\b/.test(foldedNodeText(a)));
      if (yes) { yes.click(); await sleep(300); }
    }
    if (await waitFor(gone, 4000, 100)) removedFiles++;
    else failed.add(target); // không gỡ được → bỏ qua tệp này, tránh lặp vô hạn
  }
  console.log("[TLND-Attach] gỡ tệp lượt trước (Bộ Công an)", { removedFiles, failed: failed.size });
  return { removedRows: 0, removedFiles };
}

// Đính kèm LẠI trên cùng hồ sơ (đổi gộp/tách, điều chỉnh giấy tờ): gỡ sạch tệp của lượt trước rồi
// mới đính theo kế hoạch mới — giữ tệp cũ thì đổi gộp ↔ tách vẫn ra bảng của lượt trước.
//  - dòng thêm từ "Thêm thành phần hồ sơ" → bấm thùng rác (xóa cả dòng);
//  - dòng có sẵn trong form → bấm X trên tên tệp (dòng giữ nguyên, chỉ bỏ tệp);
//  - cổng Bộ VHTTDL (liz) → bấm thùng rác trên từng tệp (clearLizAttachedFiles);
//  - eForm Nth cổng Bộ Công an → bấm thùng rác trên từng tệp (clearBcaNthAttachedFiles).
// Dòng không có X (vd Tờ khai do cổng tự sinh ở STT1) và dòng giấy ủy quyền thì không đụng tới.
async function clearPreviousAttachments() {
  if (isLizAttachPage()) return await clearLizAttachedFiles();
  if (isBcaNthAttachPage()) return await clearBcaNthAttachedFiles();
  const removedRows = await clearAddedAttachmentRows();
  let removedFiles = 0;
  const failed = new Set();
  for (let guard = 0; guard < 30; guard++) {
    const row = findAttachmentRows().find((r) =>
      !failed.has(r) && rowAttachedFileName(r) && findRemoveAttachmentButton(r));
    if (!row) break;
    findRemoveAttachmentButton(row).click();
    const dialog = await waitFor(() => findDeleteConfirmDialog() || (!rowAttachedFileName(row) ? "gone" : null),
      2000, 100);
    if (dialog && dialog !== "gone") await confirmDeleteDialog(dialog);
    const gone = await waitFor(() => !row.isConnected || !rowAttachedFileName(row), 2500, 100);
    if (gone) removedFiles++;
    else failed.add(row); // không gỡ được → bỏ qua dòng này, tránh lặp vô hạn
  }
  console.log("[TLND-Attach] gỡ tệp lượt trước", { removedRows, removedFiles, failed: failed.size });
  return { removedRows, removedFiles };
}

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

function bcaLoadGroupInMainWorld(index) {
  return new Promise((resolve) => {
    try {
      chrome.runtime.sendMessage({ action: "bcaLoadGroup", index }, (r) => {
        void chrome.runtime.lastError;
        resolve(r || null);
      });
    } catch (_) { resolve(null); }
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
      console.log("[TLND-Attach] BCA đồng ý chuyển nhóm giấy tờ", { index });
    } else if (!confirmed && (!triggered || Date.now() - startedAt > 2500)
        && !document.getElementById(`tphs_new_${index}`)?.innerHTML.trim() && !bcaSwitchConfirmButton()) {
      // Bấm link "javascript:" từ content script có thể bị CSP của extension chặn (không hộp hỏi, khung vẫn trống)
      // → nhờ background gọi thẳng load_table_tphs_new(i) trong MAIN world của trang. Chỉ một lần.
      if (triggered !== "main") {
        console.log("[TLND-Attach] BCA mở nhóm qua MAIN world", { index, res: await bcaLoadGroupInMainWorld(index) });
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

// Đính kèm gán tệp thẳng vào input bằng DataTransfer (setFilesOnInput) — KHÔNG bao giờ cần hộp chọn tệp của hệ điều
// hành. Nhưng cổng hay tự gọi input.click() khi engine bấm mục "Chọn tệp tin" / nút "Tải ảnh" (eForm Nth Bộ Công an),
// và cú bấm "Đã đưa đủ giấy tờ" trong sidebar vừa cấp user activation cho trang → cửa sổ chọn tệp Windows bật ra giữa
// lượt đính (user 18/11). Suốt lượt đính kèm, chặn hành vi mặc định (mở hộp chọn tệp) của mọi cú click vào
// input[type=file]; gỡ chặn trễ một nhịp vì trang có thể gọi input.click() ngay sau thao tác cuối.
let nativePickerBlockers = 0;
function blockNativeFilePicker(event) {
  const target = event.target;
  if (target?.tagName === "INPUT" && String(target.type || "").toLowerCase() === "file") event.preventDefault();
}

async function withNativeFilePickerBlocked(run) {
  nativePickerBlockers += 1;
  document.addEventListener("click", blockNativeFilePicker, true);
  try {
    return await run();
  } finally {
    setTimeout(() => {
      nativePickerBlockers -= 1;
      if (nativePickerBlockers <= 0) {
        nativePickerBlockers = 0;
        document.removeEventListener("click", blockNativeFilePicker, true);
      }
    }, 1500);
  }
}

async function attachFilesByPlan(payloadFiles, attachments, procedure = "", opts = {}) {
  await accountSettingsReady; // cờ đổi tên tệp phải có trước khi dựng File đầu tiên
  if (isBcaPortal() && Array.isArray(attachments) && attachments.some((item) => item?.target === "bca-row")) {
    return attachFilesByBcaPlan(payloadFiles, attachments);
  }
  // Cổng Bắc Ninh: DOM đính kèm khác hẳn (checkbox + input file theo thành phần) → engine riêng.
  // Ô đính kèm nằm ở tab "Tải thành phần hồ sơ" CÙNG TRANG với đơn (Liferay Tabs) — mở đúng
  // tab trước để công dân nhìn thấy bot thao tác và trạng thái file hiển thị đúng pane.
  if (detectFormKind() === "bacninh" && typeof H.attachBacNinhByPlan === "function") {
    if (typeof H.activateBacNinhTab === "function") {
      try { await H.activateBacNinhTab("taithanhphan"); } catch (_) { /* pane vẫn trong DOM */ }
    }
    return H.attachBacNinhByPlan(payloadFiles, attachments, opts);
  }
  if (window.__AUTOFILL_HCC_ATTACH_BUSY__) {
    return { error: "Đang có lượt đính kèm khác đang chạy, vui lòng đợi hoàn tất." };
  }
  window.__AUTOFILL_HCC_ATTACH_BUSY__ = true;
  const splitMode = opts.mode === "split";
  try {
    const attachedNames = [];
    const skippedNames = [];
    const errors = [];
    // Tệp hỏng thật theo fileIndex của payload — sidebar dựng báo cáo theo từng tệp (supportsAttachFileReport).
    const failedFiles = [];
    let fixedFailed = false;
    let terminalCode = null;
    const allAttachments = Array.isArray(attachments) ? attachments.filter(Boolean) : [];

    // Bảng-checkbox "attp-row" (cổng Bộ NN&MT — thủy sản): toàn bộ plan là dòng cố định
    // → engine riêng, không đi qua ví giấy tờ/thêm thành phần.
    const attpItems = allAttachments.filter((item) => item.target === "attp-row");
    if (attpItems.length && attpItems.length === allAttachments.length) {
      return await attachFilesByAttpRow(payloadFiles, attpItems);
    }

    // Có dòng phải tạo qua modal "Thêm giấy tờ": chính target từ BE là contract bật engine, không khóa theo
    // procedure key. Luồng hỗn hợp chỉ nhận thêm dòng cố định (attp-row / fixed-slot).
    if (allAttachments.some((item) => item.target === "add-document-dialog")) {
      const unsupported = allAttachments.filter((item) =>
        item.target !== "attp-row" && item.target !== "add-document-dialog" && item.target !== "fixed-slot"
      );
      if (unsupported.length) {
        return { error: "Kế hoạch đính kèm chứa target chưa hỗ trợ trong luồng hỗn hợp Thêm giấy tờ." };
      }
      return await attachFilesWithAddDocumentDialog(payloadFiles, allAttachments);
    }

    if (opts.clearExisting) {
      try { await clearPreviousAttachments(); } catch (e) { console.warn("[TLND-Attach] gỡ tệp lượt trước:", e); }
    }

    const fixedItems = allAttachments.filter((item) => item.target === "fixed-slot");
    const normalItems = allAttachments.filter((item) => item.target !== "fixed-slot");

    // Thủ tục có ô upload cố định vẫn có thể kèm giấy tờ thêm mới (vd cấp nước sạch có CCCD
    // ở "Giấy tờ khác"). Chạy fixed-slot trước rồi tiếp tục xử lý phần còn lại.
    if (fixedItems.length) {
      const fixedResult = await attachFilesByFixedSlot(payloadFiles, fixedItems);
      attachedNames.push(...(fixedResult.fileNames || []));
      skippedNames.push(...(fixedResult.skippedNames || []));
      if (fixedResult.error) { errors.push(fixedResult.error); fixedFailed = true; }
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

    // SPLIT + có dòng phải "Thêm thành phần" (flow file ảo Hải Châu): dọn các dòng đã thêm còn DÍNH từ
    // tab/hồ sơ TRƯỚC để mỗi hồ sơ chỉ giữ đúng dòng của nó. No-op ở cổng không có nút xóa dạng này.
    if (splitMode && normalItems.some((it) => it && (it.target === "new" || it.needsAddComponent === true))) {
      try { await clearAddedAttachmentRows(); } catch (e) { console.warn("[TLND-Attach] clear leftover rows:", e); }
    }

    // file ảo target=STT1), KHÔNG ép mọi file về STT1. Split thường vẫn ép hết về STT1.
    const plannedAttachments = (splitMode && !normalItems.some((it) => it && it.virtualCopy))
      // keepPlannedRow (BE chỉ định dòng, vd "Dự thảo giao dịch") giữ dòng kế hoạch thay vì ép về STT1.
      ? normalItems.map((item) => (item?.keepPlannedRow === true
        ? { ...item, appendOnOccupied: false }
        : forceRow1PlanItem(item, procedure)))
      : normalizeAttachmentPlan(normalItems, procedure);

    // ROUND-ROBIN: hỏng thì HOÃN lại rồi đi tiếp, hết lượt mới quay lại thử phần hoãn.
    // Không thử lại tại chỗ vì (1) cổng vừa trả 500 thì thử ngay cũng 500, (2) sleep tại chỗ là
    // thời gian chết, (3) hỏng một tệp không được chặn các tệp còn lại. Khoảng cách giữa hai
    // lần thử của cùng một tệp = thời gian đính các tệp khác, giãn hơn nhiều so với sleep(2000).
    // 5 lượt: File Service của cổng hay trả 500/đơ ở bước "Thêm vào ví" — lỗi TẠM THỜI, và lỗi HTTP
    // giờ được bắt ngay (newMojFileApiFailure) nên lượt hỏng tốn ít thời gian. Không thử lại TẠI CHỖ vì cổng vừa 500 thì thử ngay cũng 500; round-robin giãn cách
    // bằng thời gian đính tệp khác + backoff tăng dần để server kịp hồi. Hỏng 1 tệp không chặn tệp khác.
    const MAX_ROUNDS = 5;
    const lastErrorByIndex = new Map();
    let queue = plannedAttachments.map((item, index) => ({ item: item || {}, index }));
    // Báo sidebar MỘT lần mỗi lượt khi cổng làm hỏng một tệp và tệp đó còn lượt thử lại: trong lúc
    // chờ cổng hồi, công dân không thấy gì chuyển động và tưởng máy treo. Báo ngay lúc hoãn (không
    // đợi hết lượt) để câu đọc chạy song song với các tệp còn lại.
    let retryAnnounced = false;
    const announceRetry = (round) => {
      if (retryAnnounced || round >= MAX_ROUNDS) return;
      retryAnnounced = true;
      try {
        chrome.runtime.sendMessage({ __tlnd: "attachRetrying" }, () => void chrome.runtime.lastError);
      } catch (_) { /* extension vừa reload → bỏ câu báo, không ảnh hưởng đính kèm */ }
    };

    let lastFailAt = 0; // mốc hỏng gần nhất — đo khoảng nghỉ cổng đã có trước lượt thử lại
    for (let round = 1; round <= MAX_ROUNDS && queue.length; round++) {
      const deferred = [];
      if (round > 1) {
        console.warn(`[AutoFill-AttachPlan] lượt ${round}: thử lại ${queue.length} tệp bị hoãn`);
        await closeDocumentWalletDialogs();
        // Cổng 500/đơ cần thời gian hồi (thử lại ngay cũng 500) — nhưng thời gian đính các tệp SAU tệp
        // lỗi đã là khoảng nghỉ rồi. Chỉ chờ PHẦN CÒN THIẾU tính từ lần hỏng GẦN NHẤT: tệp 3/5 hỏng thì
        // lúc xong tệp 5 cổng đã nghỉ đủ → thử lại ngay; tệp CUỐI hỏng thì mới phải chờ đủ khoảng này.
        const minGapMs = round === 2 ? 500 : 1000;
        const backoffMs = Math.max(0, minGapMs - (Date.now() - lastFailAt));
        if (backoffMs) await sleep(backoffMs);
      }
      for (const { item, index: i } of queue) {
        const payloadFile = payloadForPlanItem(payloadFiles, item, i);
        if (!payloadFile) {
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
          const result = await attachOneFileToOtherListFile(payloadFile, item);
          if (result?.error) {
            lastErrorByIndex.set(i, result.error);
            await dismissUploadFailureToasts(); // toast treo → tệp kế bị đọc nhầm là hỏng
            announceRetry(round);
            lastFailAt = Date.now();
            deferred.push({ item, index: i });
            continue;
          }
          attachedNames.push(...(result.fileNames || []));
          skippedNames.push(...(result.skippedNames || []));
          await sleep(400);
          continue;
        }

        let row;
        try {
          row = await rowForPlanItem(item);
        } catch (e) {
          lastErrorByIndex.set(i, e?.message || String(e));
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
          console.warn("[AutoFill-AttachPlan] attach item failed", {
            round,
            error: result.error,
            portalError: result.portalError || null,
            debug: result.debug,
            item,
            payloadFile: { name: payloadFile?.name, type: payloadFile?.type },
          });
          terminalCode = result.code || terminalCode;
          lastErrorByIndex.set(i, result.error);
          await dismissUploadFailureToasts(); // toast treo → tệp kế bị đọc nhầm là hỏng
          announceRetry(round);
          lastFailAt = Date.now();
          deferred.push({ item, index: i });
          continue;
        }
        lastErrorByIndex.delete(i);
        attachedNames.push(...(result.fileNames || []));
        await sleep(600);
      }
      queue = deferred;
    }

    // TRƯỚC KHI THAN, SOI LẠI BẢNG. Cổng moj ghi nhận CHẬM và báo lỗi TRỄ: tệp ta đã bỏ cuộc
    // vẫn có thể nằm sẵn trên dòng vài giây sau đó. Đã gặp thật — 8/8 dòng có file mà trợ lý
    // vẫn báo "đính được 6, còn lỗi", bắt cán bộ đi tìm thứ không hề thiếu.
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

    // Hết lượt mà còn hoãn = hỏng thật. Báo TỪNG tệp để cán bộ biết đính tay ô nào.
    for (const { item, index } of queue) {
      const message = lastErrorByIndex.get(index);
      if (message) errors.push(message);
      failedFiles.push({ fileIndex: item.fileIndex, error: message || "" });
    }

    if (errors.length) {
      return {
        code: terminalCode,
        error: errors.join("; "),
        attached: attachedNames.length,
        skipped: skippedNames.length,
        fileNames: attachedNames,
        skippedNames,
        // Lỗi của nhánh ô cố định không gắn được với tệp nào → để sidebar đối chiếu theo tên tệp đã lên trang.
        ...(fixedFailed ? {} : { failedFiles }),
      };
    }
    return {
      ok: true,
      method: "wallet-plan",
      attached: attachedNames.length,
      skipped: skippedNames.length,
      fileNames: attachedNames,
      skippedNames,
    };
  } catch (e) {
    console.warn("[AutoFill-Attach] Lỗi đính kèm file theo plan:", e);
    return { error: "Lỗi đính kèm file theo plan: " + (e?.message || e) };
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
    return { error: "Lỗi đính kèm file: " + (e?.message || e) };
  }
}

// Bôi xanh/đỏ component đã điền/không điền được, để dễ nhận biết trên UI.

// ── Message handlers (bóc + rút gọn từ listener cũ dòng 444-495) ──
// all_frames: chỉ frame có bảng thành phần hồ sơ mới trả lời; frame khác im lặng.
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.action === "collectAttachmentContext") {
    if (!hasAttachmentTarget()) return;
    sendResponse({ ok: true, url: location.href, attachmentContext: collectAttachmentContext() });
    return;
  }
  if (msg?.action === "attachAuthorizationFile") {
    // Chỉ frame có ĐÚNG bảng giấy ủy quyền trả lời; frame khác im (all_frames).
    if (!findAuthorizationAttachmentRow()) return;
    if (!msg.file) { sendResponse({ error: "Không có tệp giấy ủy quyền." }); return; }
    withNativeFilePickerBlocked(() => attachAuthorizationFile(msg.file))
      .then(sendResponse)
      .catch((e) => sendResponse({ error: `Lỗi đính giấy ủy quyền: ${e?.message || e}` }));
    return true; // async
  }
  if (msg?.action === "attachFilesByPlan") {
    if (!hasAttachmentTarget()) return;
    const files = Array.isArray(msg.files) ? msg.files : [];
    const attachments = Array.isArray(msg.attachments) ? msg.attachments : [];
    if (!files.length) { sendResponse({ error: "Không có file nào để đính kèm." }); return; }
    if (!attachments.length) { sendResponse({ error: "Không có kế hoạch đính kèm từ backend." }); return; }
    withNativeFilePickerBlocked(() => attachFilesByPlan(files, attachments, msg.procedure || "", {
      mode: msg.mode || "merge", clearExisting: msg.clearExisting === true,
    }))
      .then(sendResponse)
      .catch((e) => sendResponse({ error: `Lỗi đính kèm: ${e?.message || e}` }));
    return true; // async
  }
  if (msg?.action === "attachFilesViaWallet") {
    if (!hasAttachmentTarget()) return;
    const files = Array.isArray(msg.files) ? msg.files : [];
    if (!files.length) { sendResponse({ error: "Không có file nào để đính kèm." }); return; }
    withNativeFilePickerBlocked(() => attachFilesToRequiredCopyCertification(files)).then(sendResponse);
    return true;
  }
  if (msg?.action === "listWalletDocuments") {
    // Chỉ frame có dòng hồ sơ chứng thực trả lời (all_frames).
    if (!findCopyCertificationAttachmentRow()) return;
    listWalletDocuments(msg.limit, msg.tabs)
      .then(sendResponse)
      .catch((e) => sendResponse({ ok: false, error: String(e?.message || e).slice(0, 200) }));
    return true; // async
  }
});

Object.assign(H, {
  // split-attach.js gọi qua H → cũng đi qua lớp chặn hộp chọn tệp như listener.
  attachFilesByPlan: (...args) => withNativeFilePickerBlocked(() => attachFilesByPlan(...args)),
  collectAttachmentContext, hasAttachmentTarget,
  hasAuthorizationAttachmentBlock,
  dataUrlToFile, dataUrlFilesForBatch, setFilesOnInput, payloadForPlanItem, collectProcedureSignals,
});

})(); // end guard
