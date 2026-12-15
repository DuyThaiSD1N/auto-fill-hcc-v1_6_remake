// Popup = client thuần: đăng nhập, chọn thủ tục + file, gửi BE xử lý, nhận fields →
// nhờ content.js điền DOM. Toàn bộ OCR/LLM/mapping nằm ở backend.

// ===== DOM refs =====
const loginScreen = document.getElementById("loginScreen");
const mainScreen = document.getElementById("mainScreen");
const loginUsername = document.getElementById("loginUsername");
const loginPassword = document.getElementById("loginPassword");
const rememberLogin = document.getElementById("rememberLogin");
const forgetLoginBtn = document.getElementById("forgetLoginBtn");
const loginBtn = document.getElementById("loginBtn");
const loginStatus = document.getElementById("loginStatus");
const userLabel = document.getElementById("userLabel");
const logoutBtn = document.getElementById("logoutBtn");
const newSessionBtn = document.getElementById("newSessionBtn");

const procedureSelect = document.getElementById("procedureSelect");
const procedureCombo = document.getElementById("procedureCombo");
const procedureTrigger = document.getElementById("procedureTrigger");
const procedureDropdown = document.getElementById("procedureDropdown");
const procedureSearchInput = document.getElementById("procedureSearchInput");
const procedureResults = document.getElementById("procedureResults");
const selectedProcedureLabel = document.getElementById("selectedProcedureLabel");
const uploadHintEl = document.getElementById("uploadHint");
const uploadHintToggle = document.getElementById("uploadHintToggle");
const uploadHintBox = document.getElementById("uploadHintBox");
const uploadHintClose = document.getElementById("uploadHintClose");
const businessPagePanel = document.getElementById("businessPagePanel");
const businessPageButtons = document.getElementById("businessPageButtons");
const fillAllBtn = document.getElementById("fillAllBtn");
const fileInput = document.getElementById("fileInput");
const fileList = document.getElementById("fileList");
const splitModeToggle = document.getElementById("splitModeToggle");
const splitModeRow = document.getElementById("splitModeRow");
const settingsBtn = document.getElementById("settingsBtn");
// Nút ⚙ (footer) mở trang cài đặt extension (settings.html) trong tab mới.
// Handler này từng bị NUỐT khi merge nhánh → nút thành mồ côi (bấm không phản ứng); thêm lại.
settingsBtn?.addEventListener("click", async () => {
  // ?tab=: nút "Gỡ chặn đăng nhập VNeID" trong cài đặt dọn đúng cổng của tab cán bộ đang làm.
  const tabId = await getTargetTabId().catch(() => null);
  chrome.tabs.create({ url: chrome.runtime.getURL(`settings.html${tabId ? `?tab=${tabId}` : ""}`) });
});
// Tờ khai đăng ký hộ kinh doanh: thủ tục HkdOnline + bản Cổng DVC quốc gia (cùng Mẫu số 1). Mở TAB RIÊNG vì form +
// bản xem trước A4 không vừa panel; tab mở kèm ?thuTuc=<key> — bản DVCQG hỏi người nộp trước khi kê khai.
const toKhaiHkdLib = window.HccGiayDeNghiHkd || null;
const GIAY_DE_NGHI_HKD_KEY = "dang-ky-kinh-doanh";
const TO_KHAI_HKD_DVCQG_KEY = "dang-ky-thanh-lap-ho-kinh-doanh";
const TO_KHAI_HKD_KEYS = new Set([GIAY_DE_NGHI_HKD_KEY, TO_KHAI_HKD_DVCQG_KEY]);
const giayDeNghiHkdBtn = document.getElementById("giayDeNghiHkdBtn");
giayDeNghiHkdBtn?.addEventListener("click", () => {
  const key = TO_KHAI_HKD_KEYS.has(currentConfig()?.key) ? currentConfig().key : GIAY_DE_NGHI_HKD_KEY;
  chrome.tabs.create({ url: chrome.runtime.getURL(`giay-de-nghi-hkd.html?thuTuc=${encodeURIComponent(key)}`) });
});
// Tab tờ khai ghi tờ khai đang soạn vào chrome.storage.session (lib/giayDeNghiHkd.js), mỗi thủ tục một khoá. Có tờ khai
// thì lượt điền gửi thẳng tờ khai lên BE (options.giayDeNghi), BE map KHÔNG OCR; tệp chỉ còn dùng để đính kèm.
const toKhaiHkdNote = document.getElementById("toKhaiHkdNote");
const toKhaiHkdUse = document.getElementById("toKhaiHkdUse");
const toKhaiHkdName = document.getElementById("toKhaiHkdName");
const toKhaiHkdOpen = document.getElementById("toKhaiHkdOpen");
const TO_KHAI_HKD_KEY = toKhaiHkdLib?.KHOA_AUTO_FILL || "hccToKhaiHkd";
const TO_KHAI_HKD_DVCQG_STORE_KEY = toKhaiHkdLib?.KHOA_AUTO_FILL_DVCQG || "hccToKhaiHkdDvcqg";
const toKhaiHkdStoreKey = (procedure) =>
  (procedure === TO_KHAI_HKD_DVCQG_KEY ? TO_KHAI_HKD_DVCQG_STORE_KEY : TO_KHAI_HKD_KEY);
let toKhaiHkdRecord = null;

// Tờ khai còn dùng được cho thủ tục `procedure`: có bản ghi đúng thủ tục (bản DVCQG phải đã chọn người nộp) và tab soạn
// còn mở. Tab đã đóng (pagehide không kịp xoá) thì xoá luôn ở đây, để hồ sơ sau không điền nhầm tờ khai của người trước.
async function readToKhaiHkd(procedure = GIAY_DE_NGHI_HKD_KEY) {
  const store = chrome.storage?.session;
  if (!store) return null;
  const storeKey = toKhaiHkdStoreKey(procedure);
  let rec = null;
  try { rec = (await store.get(storeKey))?.[storeKey] || null; } catch (_) { return null; }
  if (!rec?.data) return null;
  if (toKhaiHkdLib && !toKhaiHkdLib.dungChoThuTuc(rec, procedure)) return null;
  if (rec.tabId != null) {
    try { await chrome.tabs.get(Number(rec.tabId)); } catch (_) {
      try { await store.remove(storeKey); } catch (_) { /* bỏ qua */ }
      return null;
    }
  }
  return rec;
}

async function renderToKhaiHkdNote() {
  if (!toKhaiHkdNote) return;
  const cfg = currentConfig();
  const rec = TO_KHAI_HKD_KEYS.has(cfg?.key) ? await readToKhaiHkd(cfg.key) : null;
  // Tờ khai của tab khác (hồ sơ khác) → mặc định dùng lại, dù cán bộ đã bỏ tích cho tờ khai trước.
  if (rec && rec.tabId !== toKhaiHkdRecord?.tabId && toKhaiHkdUse) toKhaiHkdUse.checked = true;
  toKhaiHkdRecord = rec;
  toKhaiHkdNote.hidden = !rec;
  if (rec && toKhaiHkdName) toKhaiHkdName.textContent = rec.ten || "";
  refreshAttachStepUI(); // bản DVCQG: có tờ khai thì nút điền chạy được cả khi chưa chọn tệp
  postPanelHeight();
}

// Có tờ khai dùng được cho thủ tục đang chọn (đọc đồng bộ từ lần render gần nhất) — để bật nút điền khi chưa có tệp.
function toKhaiHkdReady(cfg = currentConfig()) {
  return !!toKhaiHkdRecord && TO_KHAI_HKD_KEYS.has(cfg?.key) && !(toKhaiHkdUse && !toKhaiHkdUse.checked);
}

// Tờ khai dùng cho lượt điền này (null = quét giấy như cũ). Luồng thành lập mới trên HkdOnline + bản Cổng DVC quốc gia.
async function toKhaiHkdForFill(cfg) {
  if (!TO_KHAI_HKD_KEYS.has(cfg?.key) || cfg.businessWorkflow || cfg.enterprisePortal) return null;
  if (toKhaiHkdUse && !toKhaiHkdUse.checked) return null;
  const rec = await readToKhaiHkd(cfg.key);
  return rec?.data ? rec : null;
}

toKhaiHkdOpen?.addEventListener("click", async () => {
  const tabId = Number(toKhaiHkdRecord?.tabId);
  try {
    const tab = await chrome.tabs.update(tabId, { active: true });
    if (tab?.windowId != null) await chrome.windows?.update(tab.windowId, { focused: true });
  } catch (_) {
    void renderToKhaiHkdNote();
  }
});
toKhaiHkdUse?.addEventListener("change", () => refreshAttachStepUI());
chrome.storage.onChanged.addListener((changes, areaName) => {
  if (areaName === "session" && (changes[TO_KHAI_HKD_KEY] || changes[TO_KHAI_HKD_DVCQG_STORE_KEY])) {
    void renderToKhaiHkdNote();
  }
});
const reportBtn = document.getElementById("reportBtn");
// Nút "Xem báo cáo" (footer) mở trang thống kê của đơn vị và ĐĂNG NHẬP SẴN bằng tài khoản đang
// dùng ở extension: token đi qua FRAGMENT (#hcc=...) — fragment không gửi lên server nên không lọt
// log, và trang báo cáo tự xoá khỏi thanh địa chỉ ngay khi nhận.
// CHỈ trao access token (TTL 1h), KHÔNG trao refresh: /auth/refresh xoay vòng sẽ thu hồi refresh
// token của extension và đá cán bộ ra đăng nhập lại giữa lúc đang làm hồ sơ.
// Dùng chrome.tabs.create thay vì target="_blank": popup thường chạy NHÚNG trong iframe trên trang
// cổng, mở tab bằng link trong iframe không chắc ăn.
reportBtn?.addEventListener("click", async (e) => {
  e.preventDefault();
  if (reportBtn.getAttribute("aria-busy") === "true") return;
  reportBtn.setAttribute("aria-busy", "true");
  try {
    // Gọi /auth/me trước để apiCall tự refresh nếu access token đã hết hạn → token trao đi luôn còn sống.
    await api.me();
    const tokens = await AuthStore.getTokens();
    const accessToken = tokens?.accessToken;
    if (!accessToken) {
      setStatus("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", "err");
      return;
    }
    const base = (typeof activeBackendBase === "function") ? activeBackendBase() : BACKEND_URL;
    const url = (window.REPORT_URL_BY_BACKEND || {})[base];
    if (!url) {
      setStatus("Chưa cấu hình trang báo cáo cho máy chủ đang dùng.", "err");
      return;
    }
    await chrome.tabs.create({ url: url + "#hcc=" + encodeURIComponent(accessToken) });
  } catch (err) {
    setStatus(err, "err");
  } finally {
    reportBtn.removeAttribute("aria-busy");
  }
});
// Nút "Đăng xuất khỏi dịch vụ công" (chân panel): như nút "Gỡ chặn đăng nhập VNeID" của trợ lý — background
// logoutDvcPortals xoá dữ liệu trang của các miền đăng nhập rồi mở lại trang chủ DVCQG (vào lại từ link cũ dễ bị chặn
// tiếp). Bấm hai lần trong 5 giây vì công dân đang đăng nhập sẽ bị đăng xuất.
const dvcLogoutBtn = document.getElementById("dvcLogoutBtn");
const dvcLogoutStatus = document.getElementById("dvcLogoutStatus");
const DVC_LOGOUT_LABEL = "Đăng xuất khỏi dịch vụ công";
const DVC_LOGOUT_CONFIRM_MS = 5000;
const DVC_LOGOUT_TIMEOUT_MS = 20000;
const DVC_HOME_URL = "https://dichvucong.gov.vn/";
let dvcLogoutArmedUntil = 0;
function showDvcLogoutStatus(text, isError = false) {
  if (!dvcLogoutStatus) return;
  dvcLogoutStatus.textContent = text || "";
  dvcLogoutStatus.classList.toggle("err", !!isError);
  dvcLogoutStatus.hidden = !text;
}
function resetDvcLogoutBtn() {
  dvcLogoutArmedUntil = 0;
  dvcLogoutBtn.textContent = DVC_LOGOUT_LABEL;
}
async function runDvcLogout() {
  dvcLogoutBtn.disabled = true;
  showDvcLogoutStatus("Đang xoá dữ liệu đăng nhập cũ…");
  let res = null;
  try {
    const tabId = await getTargetTabId();
    let timer;
    res = await Promise.race([
      chrome.runtime.sendMessage({ action: "hccLogoutDvcPortals", tabId }),
      new Promise((resolve) => { timer = setTimeout(() => resolve(null), DVC_LOGOUT_TIMEOUT_MS); }),
    ]).finally(() => clearTimeout(timer));
    if (!res?.ok) {
      // Kèm lý do ngắn (tên cookie còn sót / lỗi trình duyệt, không giá trị) để chụp màn hình là chẩn đoán được.
      const why = res ? String(res.reason || res.error || "").slice(0, 120) : "extension không phản hồi";
      showDvcLogoutStatus(`Chưa xoá hết dữ liệu đăng nhập cũ${why ? ` (${why})` : ""}. Bấm lại để thử lần nữa.`, true);
      return;
    }
    showDvcLogoutStatus("✓ Đã đăng xuất — đang mở lại trang chủ Dịch vụ công.");
    try {
      if (!tabId) throw new Error("no-tab");
      await chrome.tabs.update(Number(tabId), { url: DVC_HOME_URL });
    } catch (_) {
      showDvcLogoutStatus("✓ Đã đăng xuất. Vui lòng mở lại trang chủ Dịch vụ công.");
    }
  } catch (err) {
    showDvcLogoutStatus(`Chưa xoá hết dữ liệu đăng nhập cũ (${String(err?.message || err).slice(0, 120)}).`, true);
  } finally {
    dvcLogoutBtn.disabled = false;
  }
}
dvcLogoutBtn?.addEventListener("click", () => {
  if (dvcLogoutBtn.disabled) return;
  if (Date.now() > dvcLogoutArmedUntil) {
    dvcLogoutArmedUntil = Date.now() + DVC_LOGOUT_CONFIRM_MS;
    dvcLogoutBtn.textContent = "Bấm lần nữa để xác nhận";
    setTimeout(() => {
      if (Date.now() >= dvcLogoutArmedUntil) resetDvcLogoutBtn();
    }, DVC_LOGOUT_CONFIRM_MS + 100);
    return;
  }
  resetDvcLogoutBtn();
  void runDvcLogout();
});
const agencyFillBtn = document.getElementById("agencyFillBtn");
const proxyFillBtn = document.getElementById("proxyFillBtn");
const ocrBtn = document.getElementById("ocrBtn");
const attachStepBtn = document.getElementById("attachStepBtn");
const fillAttachBtn = document.getElementById("fillAttachBtn");
const dangKyBySelect = document.getElementById("dangKyBy");
const dangKyByLabel = document.querySelector('label[for="dangKyBy"]');
const requestModeSelect = document.getElementById("requestMode");
const requestModeLabel = document.querySelector('label[for="requestMode"]');
const statusEl = document.getElementById("status");
const statusDetailsToggle = document.getElementById("statusDetailsToggle");
const splitSubmitDoneBtn = document.getElementById("splitSubmitDoneBtn");
const statusDetailsEl = document.getElementById("statusDetails");
const attachResultEl = document.getElementById("attachResult");
const attachResultFailedEl = document.getElementById("attachResultFailed");
const attachResultToggle = document.getElementById("attachResultToggle");
const attachResultListEl = document.getElementById("attachResultList");
const attachRetryBtn = document.getElementById("attachRetryBtn");
// Khai ngay cạnh tham chiếu DOM: setStatus (gọi từ rất sớm) đọc biến này qua hideAttachResult.
let attachRetryContext = null;
const reviewCardEl = document.getElementById("reviewCard");
const supportCodeBtn = document.getElementById("supportCode");
const supportCodeValueEl = document.getElementById("supportCodeValue");
const uploadLabel = document.querySelector('label[for="fileInput"]');
 
// Danh sách thủ tục lấy từ BE: [{ key, label, roles:[{value,label}], useDangKyBy }]

// Các thủ tục Bắc Ninh có khối "Thông tin trong trường hợp được ủy quyền". Mỗi thủ tục chọn một
// loại đối tượng và một chủ thể nguồn khác nhau; dùng map để thủ tục mới không phải rải if/else.
const BAC_NINH_AUTHORIZED_PERSON_CONFIG = new Map([
  ["ho-tro-nguoi-cao-tuoi-bac-ninh", {
    subjectOption: "Người cao tuổi",
    sourceLabel: "người cao tuổi",
    missingFilesMessage: "Chưa có CCCD hoặc tờ khai để đọc thông tin người cao tuổi.",
  }],
  ["ho-tro-chi-phi-hoa-tang-bac-ninh", {
    subjectOption: "Cá nhân khác là Công dân Việt Nam",
    sourceLabel: "người được ủy quyền",
    missingFilesMessage: "Chưa có Biên bản/Văn bản ủy quyền để đọc thông tin người được ủy quyền.",
  }],
  ["dang-ky-bien-dong-dat-dai-bac-ninh", {
    subjectOption: "Cá nhân khác là Công dân Việt Nam",
    sourceLabel: "người được ủy quyền",
    missingFilesMessage: "Chưa có Giấy/Văn bản ủy quyền để đọc thông tin người được ủy quyền.",
  }],
  // 1.115470 — cùng đơn Mẫu 18 và pipeline với 1.115468, chỉ khác tên thủ tục.
  ["dang-ky-bien-dong-thoa-thuan-bac-ninh", {
    subjectOption: "Cá nhân khác là Công dân Việt Nam",
    sourceLabel: "người được ủy quyền",
    missingFilesMessage: "Chưa có Giấy/Văn bản ủy quyền để đọc thông tin người được ủy quyền.",
  }],
  // 1.115446 — Đính chính GCN lần đầu có sai sót: khối điền = bên ủy quyền (chủ hồ sơ) trên Giấy ủy quyền.
  ["dinh-chinh-sai-sot-bac-ninh", {
    subjectOption: "Cá nhân khác là Công dân Việt Nam",
    sourceLabel: "người ủy quyền",
    missingFilesMessage: "Chưa có Giấy/Văn bản ủy quyền để đọc thông tin người ủy quyền.",
  }],
  // 1.115465 — Cấp lại GCN do bị mất: khối điền = chủ hồ sơ (người đứng Đơn Mẫu 18), đọc từ Đơn + CCCD.
  ["cap-lai-giay-chung-nhan-do-bi-mat-bac-ninh", {
    subjectOption: "Cá nhân khác là Công dân Việt Nam",
    sourceLabel: "người ủy quyền (chủ hồ sơ)",
    missingFilesMessage: "Chưa có Đơn Mẫu 18 hoặc CCCD để đọc thông tin chủ hồ sơ.",
  }],
  // 1.115460 — Đăng ký biến động do đổi tên / thay đổi thông tin người SDĐ: khối điền = chủ hồ sơ, như 1.115465.
  ["dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-bac-ninh", {
    subjectOption: "Cá nhân khác là Công dân Việt Nam",
    sourceLabel: "người ủy quyền (chủ hồ sơ)",
    missingFilesMessage: "Chưa có Đơn Mẫu 18 hoặc CCCD để đọc thông tin chủ hồ sơ.",
  }],
  // 1.115462 — Xác nhận tiếp tục sử dụng đất NN: khối điền = bên ủy quyền (chủ hồ sơ); BE trả authorizedSubject
  // "Người cao tuổi" khi chủ hồ sơ từ 60 tuổi.
  ["xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-bac-ninh", {
    subjectOption: "Cá nhân khác là Công dân Việt Nam",
    sourceLabel: "người ủy quyền (chủ hồ sơ)",
    missingFilesMessage: "Chưa có Giấy ủy quyền, Đơn Mẫu 09 hoặc CCCD để đọc thông tin chủ hồ sơ.",
  }],
  // 1.115443 — Đăng ký đất đai, cấp GCN lần đầu: khối điền = chủ hồ sơ (người đứng Đơn Mẫu 15 / bên A Giấy ủy quyền);
  // BE trả authorizedSubject "Người cao tuổi" khi chủ hồ sơ từ 60 tuổi.
  ["dang-ky-dat-dai-lan-dau-bac-ninh", {
    subjectOption: "Cá nhân khác là Công dân Việt Nam",
    sourceLabel: "người ủy quyền (chủ hồ sơ)",
    missingFilesMessage: "Chưa có Giấy ủy quyền, Đơn Mẫu 15 hoặc CCCD để đọc thông tin chủ hồ sơ.",
  }],
  // 1.115148 — Tính / tính lại tiền SDĐ (chỉ đính kèm): khối điền = chủ hồ sơ (người đề nghị mục I Văn bản đề nghị /
  // bên A Giấy ủy quyền); BE trả authorizedSubject "Người cao tuổi" khi chủ hồ sơ từ 60 tuổi.
  ["tinh-tien-su-dung-dat-nd-50-2026-bac-ninh", {
    subjectOption: "Cá nhân khác là Công dân Việt Nam",
    sourceLabel: "người ủy quyền (chủ hồ sơ)",
    missingFilesMessage: "Chưa có Văn bản đề nghị, Giấy ủy quyền hoặc CCCD để đọc thông tin chủ hồ sơ.",
  }],
  // 1.115474 — Đăng ký tài sản gắn liền với thửa đất đã cấp GCN: khối điền = chủ hồ sơ (người đứng Đơn Mẫu 18 / bên A
  // Giấy ủy quyền); BE trả authorizedSubject "Người cao tuổi" khi chủ hồ sơ từ 60 tuổi.
  ["dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-bac-ninh", {
    subjectOption: "Cá nhân khác là Công dân Việt Nam",
    sourceLabel: "người ủy quyền (chủ hồ sơ)",
    missingFilesMessage: "Chưa có Giấy ủy quyền, Đơn Mẫu 18 hoặc CCCD để đọc thông tin chủ hồ sơ.",
  }],
  // 1.011442 — Đăng ký thay đổi BPBĐ: khối điền = bên cấp Giấy giới thiệu (thường ngân hàng → "Doanh nghiệp");
  // BE đọc ra loại khác (Tổ chức / Cá nhân) thì trả authorizedSubject và nút dùng loại đó.
  ["dang-ky-thay-doi-bien-phap-bao-dam-bac-ninh", {
    subjectOption: "Doanh nghiệp",
    sourceLabel: "người ủy quyền (bên cấp Giấy giới thiệu)",
    missingFilesMessage: "Chưa có Giấy giới thiệu / văn bản ủy quyền và Phiếu yêu cầu để đọc thông tin người ủy quyền.",
  }],
]);
const BAC_NINH_THREE_STEP_PROCEDURES = new Set([
  "ho-tro-chi-phi-hoa-tang-bac-ninh",
  "dang-ky-bien-dong-dat-dai-bac-ninh",
  "dang-ky-bien-dong-thoa-thuan-bac-ninh",
  "dang-ky-thay-doi-bien-phap-bao-dam-bac-ninh",
  "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-bac-ninh",
  "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-bac-ninh",
  "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-bac-ninh",
]);
const currentBacNinhAuthorizedPersonConfig = () =>
  BAC_NINH_AUTHORIZED_PERSON_CONFIG.get(currentConfig()?.key) || null;
const isBacNinhAuthorizedPersonProcedure = () =>
  !!currentBacNinhAuthorizedPersonConfig();
// Thủ tục có kế hoạch điền hộ khối "Chọn cơ quan thực hiện" (registry.agencyFillPlan). Gắn theo
// SỰ CÓ MẶT của kế hoạch, không theo key: thêm cổng khác chỉ cần sửa BE, khỏi phát hành lại.
const currentAgencyFillPlan = () => {
  const plan = currentConfig()?.agencyFillPlan;
  return Array.isArray(plan) && plan.length ? plan : null;
};
const isBacNinhThreeStepProcedure = (config = currentConfig()) =>
  BAC_NINH_THREE_STEP_PROCEDURES.has(config?.key);

let PROCEDURES = [];
let lastProcessSession = null; // { procedure, sessionId }
// Luật nút rời bước kê khai (BE: app/form_snapshots/step_rules.py); BE bản cũ không trả → không chụp form.
let PORTAL_STEP_RULES = null;
// Khóa MỘT HỒ SƠ (gửi BE qua options.dossierId → traces.dossier_id + collection dossiers).
// KHÁC lastProcessSession.sessionId: cái đó là request_id của LƯỢT QUÉT, cố ý đổi mỗi lần quét
// lại để planner đính kèm bám đúng lượt mới nhất — không phải danh tính hồ sơ.
// Sinh LƯỜI ở lượt process/đính kèm đầu tiên; sống qua reload nhờ nằm trong session của tab;
// chết khi: bấm Gửi hồ sơ · đổi thủ tục · Tạo phiên mới · đăng xuất · đóng tab.
let dossierId = "";
// Hồ sơ này đã có ít nhất một lần bấm "Gửi hồ sơ". Không xoá khóa ngay lúc đó (chứng thực tách
// nhiều tab còn nộp tiếp trên cùng khóa) — chỉ đánh dấu để LƯỢT process/đính kèm SAU xoay khóa.
let dossierSubmitted = false;
// Lúc sinh khóa hồ sơ — background bỏ chữ "nộp thành công" đã nằm sẵn trên trang từ TRƯỚC mốc
// này (làm hồ sơ mới ngay trên màn kết quả của hồ sơ cũ).
let dossierCreatedAt = 0;
let selectedProcedureKey = "";
// Thủ tục sở hữu file/kết quả của phiên đang làm. Khác selectedProcedureKey ở màn chọn chung
// HKD: lúc đó selection tạm rỗng nhưng vẫn phải nhớ file cũ thuộc thủ tục nào để không mang sang hồ sơ khác.
let workProcedureKey = "";
let selectedBusinessPageKey = "";
let procedureSearchQuery = "";
let procedureAutoDetected = false; // chỉ dùng để hiển thị nguồn lựa chọn; ô thủ tục luôn cho phép sửa tay
let manualProcedureOverride = false; // giữ lựa chọn tay trên URL hiện tại, reset khi reload/chuyển URL
let procedureDetectRun = 0;  // bỏ kết quả detect cũ nếu SPA đã phát sinh nhịp render mới hơn
let currentUser = null; // user đang đăng nhập; dùng cho default theo phường/tài khoản ở HKD.
// Mã của lượt FILL từ nút gộp HKD. Lưu cùng phiên theo tab để panel dựng lại sau mỗi
// WebForms postback vẫn hiện đúng mã; requestId của attachment plan không được ghi đè vào đây.
let businessFillSupportCode = "";
const DEFAULT_PROCEDURE_KEYS = [];
const SEARCH_PROCEDURE_LIMIT = 5;

// Chế độ đính kèm "tách hồ sơ" (split): CHỈ cho chứng thực. Mặc định TẮT = 1 hồ sơ nhiều file (merge).
const SPLIT_MODE_KEY = "autofill_attach_split_mode";
// Cài đặt "tách GIẤY TỜ trong 1 file" (bật/tắt ở settings.html) — KHÁC splitMode (tách hồ sơ).
const SPLIT_DOCUMENTS_SETTING_KEY = "autofill_attach_split_documents";
// Cài đặt "Lấy người nộp theo tờ khai" (settings.html) — gửi BE qua options.submitterMode.
const SUBMITTER_OWNER_MODE_KEY = "autofill_submitter_owner_mode";
// Cài đặt "Không gộp giấy tờ" — CHỈ thủ tục chứng thực phân chia di sản (gửi BE qua options.splitDocuments).
const ESTATE_SPLIT_ATTACH_KEY = "autofill_estate_split_attachments";
const ESTATE_SPLIT_PROCEDURE_KEY = "chung-thuc-phan-chia-di-san";
// Cài đặt "Gợi ý tệp đã quét gần đây" (settings.html) — CHỈ tài khoản xã Bát Xát; chưa ghi = BẬT.
const SCAN_RECENT_SUGGEST_KEY = "autofill_scan_recent_suggest";
// Bundle tách hồ sơ chứa dataUrl base64 có thể vượt trần 64 MiB của runtime.sendMessage.
// Popup ghi vào key cố định này; background nhận key, chuyển sang queue chính rồi xóa staging.
const SPLIT_ATTACH_QUEUE_STAGE_KEY = "autofill_split_attach_queue_stage";
const SPLIT_ATTACH_PROGRESS_KEY = "autofill_split_attach_progress";
// Danh sách tệp theo từng hồ sơ của lượt tách đang chạy — popup đóng/mở lại giữa chừng vẫn báo được đúng tệp lỗi.
const SPLIT_ATTACH_FILES_KEY = "autofill_split_attach_files";
const SPLIT_MODE_PROCEDURES = new Set(["chung-thuc-ban-sao", "chung-thuc-chu-ky"]);
const SPLIT_RELOADABLE_WALLET_CODES = new Set([
  "wallet-stale-modal",
  "wallet-modal-not-opened",
  "wallet-device-upload-not-opened",
]);
let attachSplitMode = false; // hiệu lực từ ô tick (đã khôi phục từ storage)
// Tách GIẤY TỜ bên trong một file (khác splitMode). Cài đặt toàn extension, đọc từ storage (settings.html).
let attachSplitDocuments = false;
// Cài đặt "Lấy người nộp theo tờ khai" — gửi BE qua options.submitterMode="owner_as_submitter".
let submitterOwnerMode = false;
// Cài đặt "Không gộp giấy tờ" (phân chia di sản) — BẬT → gửi options.splitDocuments=true cho thủ tục đó.
let estateSplitAttachments = false;
let scanRecentSuggestEnabled = true;
let activeSplitRunId = null;
let splitProgressOriginTabId = null;

function isSplitEligibleProcedure() {
  return isAttachMode() && (
    SPLIT_MODE_PROCEDURES.has(currentConfig().key) ||
    // Thủ tục khác bật đa tab bằng cờ registry BE (chứng thực giao dịch tài sản), không chép cứng ở đây.
    currentConfig()?.supportsSplitTabs === true ||
    isClientLocalSplitProcedure()
  );
}

function clientAttachmentCase(config = currentConfig()) {
  const value = config?.clientAttachmentCase;
  return value && typeof value === "object" ? value : null;
}

function isClientLocalSplitProcedure(config = currentConfig()) {
  return clientAttachmentCase(config)?.type === "single-row-local-split";
}

// ===== Embedded (floating panel) =====
const URL_PARAMS = new URLSearchParams(location.search);
const IS_EMBEDDED = URL_PARAMS.get("embedded") === "1";
const EMBEDDED_TAB_ID = URL_PARAMS.get("tabId") ? parseInt(URL_PARAMS.get("tabId"), 10) : null;
if (IS_EMBEDDED) document.body.classList.add("embedded");

async function getTargetTabId() {
  if (EMBEDDED_TAB_ID) return EMBEDDED_TAB_ID;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab?.id;
}

// Xong điền / đính kèm → background chụp trang cổng (background/page-snapshot.js), kết quả engine vào nhật ký bản chụp.
const PAGE_SNAPSHOT_MARKS = {
  fillFields: "fill", patchFields: "fill", attachFilesByPlan: "attach", attachFilesViaWallet: "attach",
};
function notePageSnapshot(tabId, payload, res) {
  const mark = PAGE_SNAPSHOT_MARKS[payload?.action];
  if (!mark) return;
  const bad = !!res?.error || (Array.isArray(res?.notFound) && res.notFound.length > 0)
    || (Array.isArray(res?.errors) && res.errors.length > 0) || Number(res?.failed) > 0;
  let result = "";
  try { result = JSON.stringify(res ?? null).slice(0, 300); } catch (_) { }
  try {
    chrome.runtime.sendMessage({ action: "pageSnapshotMark", tabId, trigger: bad ? "error" : mark,
      source: payload.action, result }, () => void chrome.runtime.lastError);
  } catch (_) { }
}

async function sendToContent(payload) {
  const tabId = await getTargetTabId();
  if (!tabId) return { error: "Không xác định được tab form." };
  const isAttachmentAction = [
    "collectAttachmentContext",
    "listWalletDocuments",
    "attachFilesByPlan",
    "attachFilesViaWallet",
    "getDossierUrl",
  ].includes(payload?.action);

  const sendOnce = () => new Promise((resolve) => {
    chrome.tabs.sendMessage(tabId, payload, (res) => {
      const err = chrome.runtime.lastError;
      if (err) resolve({ __messageError: err.message || String(err) });
      else if (res === undefined) resolve({ __messageError: "NO_RESPONSE" });
      else resolve(res);
    });
  });
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  let res = await sendOnce();
  if (!res?.__messageError) { notePageSnapshot(tabId, payload, res); return res; }

  // Sau khi reload extension, tab đang mở có thể chưa có content.js mới.
  // Inject lại rồi gửi message thêm vài lần để chịu được WebForms postback/reload ngắn.
  for (const waitMs of [250, 800, 1600]) {
    if (waitMs) await sleep(waitMs);
    try {
      // Modal NNMT phải chạy cùng MAIN world với Angular/Zone.js. Inject riêng trước bridge
      // isolated để tab đang mở vẫn hoạt động ngay sau khi người dùng reload extension.
      // allFrames bị Chrome từ chối CẢ LƯỢT nếu trang nhúng iframe tên miền ngoài manifest (vd cổng
      // Quảng Ngãi) → lùi về chỉ trang chính, nơi form thường nằm.
      const inject = async (opts) => {
        if (isAttachmentAction) return chrome.scripting.executeScript({ ...opts, target: { tabId } });
        try {
          return await chrome.scripting.executeScript({ ...opts, target: { tabId, allFrames: true } });
        } catch (e) {
          console.warn("[Popup] Inject mọi frame lỗi, thử riêng trang chính:", e?.message || e);
          return chrome.scripting.executeScript({ ...opts, target: { tabId } });
        }
      };
      await inject({
        world: "MAIN",
        // formio-select-main.js: cầu nối select Form.io nguồn từ xa — thiếu thì ô đó lùi về đường gõ DOM.
        files: ["content/attach-mae-main.js", "content/formio-select-main.js"],
      });
      await inject({
        // PHẢI khớp danh sách js của content_scripts trong manifest.json (trừ khối world: MAIN ở
        // trên). Thiếu một file thì tab vừa re-inject sẽ chạy thiếu tính năng một cách IM LẶNG —
        // vd thiếu enterprise-registration.js là mất nhận diện + tự tiến bước ở cổng ĐKKD qua mạng.
        files: ["content/page-snapshot.js", "api/config.js", "content/locations.js", "content/bbox-overlay.js", "content.js", "content/attach-mae.js", "content/fill-angular.js", "content/fill-liz.js", "content/fill-legacy.js", "content/fill-bacninh.js", "content/fill-surveyjs.js", "content/procedures/business-registration.js", "content/procedures/enterprise-registration.js", "content/agency-select.js", "content/review.js", "content/form-snapshot/read.js", "content/form-snapshot/labels.js", "content/form-snapshot/rules.js", "content/form-snapshot/tracker.js"],
      });
      res = await sendOnce();
      if (!res?.__messageError) { notePageSnapshot(tabId, payload, res); return res; }
    } catch (e) {
      console.warn("[Popup] Không inject được content script:", e?.message || e);
    }
  }

  return { error: "Không kết nối được trang. Hãy mở đúng trang form và tải lại trang." };
}

function sendToBackground(payload) {
  return new Promise((resolve) => {
    chrome.runtime.sendMessage(payload, (res) => {
      const err = chrome.runtime.lastError;
      resolve(err ? { error: err.message || String(err) } : res);
    });
  });
}

// Lỗi bước lưu hàng đợi tách hồ sơ là chuỗi kỹ thuật (đĩa đầy: "FILE_ERROR_NO_SPACE", hạn mức: "QUOTA_BYTES", cổng
// message đóng…) → đổi sang câu cán bộ làm theo được; chuỗi gốc chỉ ghi console để tra lỗi.
function friendlySplitQueueError(raw) {
  const text = String(raw || "");
  console.warn("[AutoFill] Lưu hàng đợi tách hồ sơ lỗi:", text);
  if (/NO_SPACE|QUOTA|disk|space/i.test(text)) {
    return "Ổ đĩa máy tính đã đầy nên chưa lưu được giấy tờ để mở các hồ sơ tách. "
      + "Cán bộ xoá bớt tệp không dùng (thư mục máy quét, Tải về, Thùng rác) rồi bấm “Đính kèm giấy tờ” lại.";
  }
  return "Chưa mở được các hồ sơ tách. Cán bộ tải lại trang (F5) rồi bấm “Đính kèm giấy tờ” lại.";
}

function setStatusDetails(details = []) {
  if (!statusDetailsToggle || !statusDetailsEl) return;
  const safeDetails = [...new Set((Array.isArray(details) ? details : [])
    .map((item) => String(item || "").replace(/\s+/g, " ").trim().slice(0, 240))
    .filter(Boolean))].slice(0, 8);
  statusDetailsEl.textContent = "";
  statusDetailsEl.hidden = true;
  statusDetailsToggle.hidden = safeDetails.length === 0;
  statusDetailsToggle.textContent = "Xem chi tiết";
  statusDetailsToggle.setAttribute("aria-expanded", "false");
  if (!safeDetails.length) return;
  const list = document.createElement("ul");
  for (const detail of safeDetails) {
    const item = document.createElement("li");
    item.textContent = detail;
    list.appendChild(item);
  }
  statusDetailsEl.appendChild(list);
}

if (statusDetailsToggle && statusDetailsEl) {
  statusDetailsToggle.addEventListener("click", () => {
    const expanded = statusDetailsToggle.getAttribute("aria-expanded") === "true";
    statusDetailsToggle.setAttribute("aria-expanded", String(!expanded));
    statusDetailsToggle.textContent = expanded ? "Xem chi tiết" : "Ẩn chi tiết";
    statusDetailsEl.hidden = expanded;
    postPanelHeight();
  });
}

// friendlyError() + errorSupportCode() nằm ở api/errors.js (nạp trước popup.js) — 1 nguồn chân lý.
// setStatus nhận input là Error (ưu tiên map theo MÃ lỗi BE) hoặc string; lỗi luôn được rút gọn an toàn.
function setStatus(input, type, details = []) {
  setStatusDetails(details);
  hideAttachResult();
  // Nút thoát chỉ đi kèm đúng dòng "Đã nộp X/N hồ sơ" — trạng thái khác thay chỗ thì ẩn theo.
  if (splitSubmitDoneBtn) splitSubmitDoneBtn.hidden = true;
  if (type === "err") {
    const code = (typeof errorSupportCode === "function") ? errorSupportCode(input) : null;
    if (code) showSupportCode(code);
    statusEl.textContent = friendlyError(input);
  } else {
    statusEl.textContent = String(input == null ? "" : input);
  }
  statusEl.className = "status" + (type ? " " + type : "");
  statusEl.setAttribute("role", type === "err" ? "alert" : "status");
}

// ── Khối kết quả đính kèm theo từng tệp ──
// Panel thấp: chỉ hiện dòng đỏ tóm tắt + tối đa ATTACH_FAILED_PREVIEW tệp lỗi; danh sách đủ (tệp lỗi, tệp đã đính,
// lưu ý khác) nằm sau "Xem chi tiết", cuộn trong khung. Gọi SAU setStatus (setStatus ẩn khối này).
const ATTACH_FAILED_PREVIEW = 3;

function attachFileLine(f, withReason = true) {
  const dossier = f?.dossier ? `Hồ sơ ${f.dossier} — ` : "";
  const renamed = f?.renamed ? ` (${f.renamed})` : "";
  const reason = withReason && f?.reason
    ? ` — ${ATTACH_FAIL_REASON_TEXT[f.reason] || ATTACH_FAIL_REASON_TEXT.other}` : "";
  return `${dossier}${f?.name || ""}${renamed}${reason}`;
}

function attachSummaryMessage(outcome) {
  const attached = outcome.attached.length;
  const total = attached + outcome.failed.length;
  return attached ? `Đã đính kèm thành công ${attached}/${total} tệp vào hồ sơ.` : "Chưa đính kèm được tệp nào vào hồ sơ.";
}

function hideAttachResult() {
  if (!attachResultEl) return;
  attachResultEl.hidden = true;
  attachRetryContext = null;
}

function appendAttachSection(title, tone, lines) {
  if (!lines.length) return;
  const h = document.createElement("h3");
  h.className = tone;
  h.textContent = title;
  const list = document.createElement("ul");
  for (const line of lines) {
    const li = document.createElement("li");
    li.textContent = line;
    list.appendChild(li);
  }
  attachResultListEl.append(h, list);
}

// retry = { procedure, files } khi đính 1 tab (đính lại riêng tệp lỗi); đa tab không có nút này.
function renderAttachResult(outcome, retry = null, notes = []) {
  if (!attachResultEl || !outcome) return;
  const failed = outcome.failed || [];
  attachRetryContext = retry && failed.length ? { ...retry, outcome } : null;
  attachResultFailedEl.textContent = "";
  attachResultFailedEl.hidden = !failed.length;
  if (failed.length) {
    const head = document.createElement("li");
    head.className = "attach-result-head";
    head.textContent = `❗ Có ${failed.length} tệp chưa đính kèm được:`;
    attachResultFailedEl.appendChild(head);
    for (const f of failed.slice(0, ATTACH_FAILED_PREVIEW)) {
      const li = document.createElement("li");
      li.textContent = attachFileLine(f);
      attachResultFailedEl.appendChild(li);
    }
    if (failed.length > ATTACH_FAILED_PREVIEW) {
      const more = document.createElement("li");
      more.textContent = `… và ${failed.length - ATTACH_FAILED_PREVIEW} tệp khác (bấm Xem chi tiết)`;
      attachResultFailedEl.appendChild(more);
    }
  }
  attachResultListEl.textContent = "";
  appendAttachSection(`Chưa đính kèm được (${failed.length})`, "err", failed.map((f) => attachFileLine(f)));
  appendAttachSection(`Đã đính kèm thành công (${outcome.attached.length})`, "ok",
    outcome.attached.map((f) => attachFileLine(f, false)));
  appendAttachSection("Lưu ý khác", "", [...new Set((notes || []).map((n) => String(n || "").trim()).filter(Boolean))]);
  attachResultListEl.hidden = true;
  attachResultToggle.textContent = "Xem chi tiết";
  attachResultToggle.setAttribute("aria-expanded", "false");
  attachRetryBtn.hidden = !attachRetryContext;
  attachResultEl.hidden = false;
  postPanelHeight();
}

if (attachResultToggle && attachResultListEl) {
  attachResultToggle.addEventListener("click", () => {
    const expanded = attachResultToggle.getAttribute("aria-expanded") === "true";
    attachResultToggle.setAttribute("aria-expanded", String(!expanded));
    attachResultToggle.textContent = expanded ? "Xem chi tiết" : "Ẩn chi tiết";
    attachResultListEl.hidden = expanded;
    postPanelHeight();
  });
}

// Đính lại riêng tệp lỗi: gửi lại đúng các dòng kế hoạch còn lỗi (engine tự bỏ qua tệp đã nằm trên trang), tệp đã
// đính giữ nguyên. Không gọi lại BE lập kế hoạch.
if (attachRetryBtn) {
  attachRetryBtn.addEventListener("click", async () => {
    const ctx = attachRetryContext;
    if (!ctx) return;
    const failedItems = ctx.outcome.failed.map((f) => f.item).filter(Boolean);
    if (!failedItems.length) return;
    attachRetryBtn.disabled = true;
    try {
      setStatus("Đang đính lại các tệp lỗi...", "info");
      const res = await sendAttachPlan(ctx.procedure, ctx.files, failedItems, "merge");
      const retried = attachFileOutcome(failedItems, ctx.files, res) || { attached: [], failed: ctx.outcome.failed };
      const merged = { attached: [...ctx.outcome.attached, ...retried.attached], failed: retried.failed };
      setStatus(attachSummaryMessage(merged), merged.failed.length ? "warn" : "ok");
      renderAttachResult(merged, { procedure: ctx.procedure, files: ctx.files });
    } catch (e) {
      console.warn("[AutoFill-Attach] Đính lại tệp lỗi:", e);
      setStatus("Chưa đính lại được. Vui lòng thử lại.", "err");
    } finally {
      attachRetryBtn.disabled = false;
    }
  });
}

function splitProgressPresentation(progress) {
  const total = Math.max(0, Number(progress?.total) || 0);
  const completed = Math.max(0, Math.min(total, Number(progress?.completed) || 0));
  const succeeded = Math.max(0, Math.min(completed, Number(progress?.succeeded) || 0));
  const failed = Math.max(0, Math.min(completed, Number(progress?.failed) || 0));
  const activeOrdinal = Math.max(0, Number(progress?.activeOrdinal) || 0);

  if (!total) return null;
  if (progress?.status === "paused") {
    const ordinal = Number(progress?.paused?.ordinal) || activeOrdinal || completed + 1;
    return {
      type: "warn",
      message: `Đã đính kèm ${succeeded}/${total} hồ sơ.\nHồ sơ ${ordinal} chưa nhận được file; hàng đợi đang dừng tại tab đó.`,
    };
  }
  if (progress?.status === "completed") {
    if (failed > 0) {
      return {
        type: "warn",
        message: `Đã xử lý ${completed}/${total} hồ sơ: ${succeeded} thành công, ${failed} chưa thành công.\nVui lòng kiểm tra các tab được báo lỗi.`,
      };
    }
    return { type: "ok", message: `Đã đính kèm thành công ${succeeded}/${total} hồ sơ.` };
  }
  if (failed > 0) {
    return {
      type: "warn",
      message: `Đã xử lý ${completed}/${total} hồ sơ: ${succeeded} thành công, ${failed} chưa thành công.` +
        (activeOrdinal ? `\nĐang xử lý hồ sơ ${activeOrdinal}/${total}…` : ""),
    };
  }
  return {
    type: "info",
    message: `Đã đính kèm ${succeeded}/${total} hồ sơ.` +
      (activeOrdinal ? `\nĐang xử lý hồ sơ ${activeOrdinal}/${total}…` : ""),
  };
}

function renderSplitProgress(progress) {
  if (!progress || (Number(progress.expiresAt) || 0) <= Date.now()) return false;
  if (activeSplitRunId && progress.runId !== activeSplitRunId) return false;
  if (splitProgressOriginTabId && Number(progress.originTabId) !== Number(splitProgressOriginTabId)) return false;
  const presentation = splitProgressPresentation(progress);
  if (!presentation) return false;
  activeSplitRunId = progress.runId || activeSplitRunId;
  setStatus(presentation.message, presentation.type);
  if (progress.status === "completed") void renderSplitAttachFiles(progress);
  return true;
}

async function renderSplitAttachFiles(progress) {
  try {
    const stored = (await chrome.storage.local.get(SPLIT_ATTACH_FILES_KEY))?.[SPLIT_ATTACH_FILES_KEY];
    if (!stored || stored.runId !== progress.runId) return;
    const outcome = splitFileOutcome(stored.dossierFiles, progress.failures);
    // Trạng thái khác đã thay chỗ trong lúc đọc storage → không vẽ đè.
    if (outcome && activeSplitRunId === progress.runId) renderAttachResult(outcome);
  } catch (_) { /* thiếu danh sách tệp → giữ câu tóm tắt số hồ sơ */ }
}

async function restoreSplitProgressStatus() {
  try {
    splitProgressOriginTabId = splitProgressOriginTabId || await getTargetTabId();
    const stored = await chrome.storage.local.get(SPLIT_ATTACH_PROGRESS_KEY);
    const progress = stored?.[SPLIT_ATTACH_PROGRESS_KEY];
    if (!progress || Number(progress.originTabId) !== Number(splitProgressOriginTabId)) return false;
    return renderSplitProgress(progress);
  } catch (_) {
    return false;
  }
}

async function clearSplitProgressForCurrentTab() {
  activeSplitRunId = null;
  try {
    const tabId = await getTargetTabId();
    splitProgressOriginTabId = tabId || null;
    if (!tabId) return false;
    const stored = await chrome.storage.local.get(SPLIT_ATTACH_PROGRESS_KEY);
    const progress = stored?.[SPLIT_ATTACH_PROGRESS_KEY];
    // Key tiến độ dùng chung cho extension. Chỉ xóa banner do đúng tab/phiên này tạo ra,
    // không làm mất trạng thái hàng đợi đang hiển thị ở tab hồ sơ khác.
    if (!progress || Number(progress.originTabId) !== Number(tabId)) return false;
    await chrome.storage.local.remove([SPLIT_ATTACH_PROGRESS_KEY, SPLIT_ATTACH_FILES_KEY]);
    return true;
  } catch (_) {
    return false;
  }
}

chrome.storage?.onChanged?.addListener?.((changes, areaName) => {
  if (areaName !== "local") return;
  const progress = changes?.[SPLIT_ATTACH_PROGRESS_KEY]?.newValue;
  if (!progress) return;
  renderSplitProgress(progress);
});

async function showPageToast(message, kind = "success") {
  const text = String(message || "").replace(/\s+/g, " ").trim();
  if (!text) return false;
  try {
    const res = await sendToContent({ action: "showPageToast", message: text, kind });
    if (res?.error) console.warn("[AutoFill] Không hiện được toast:", res.error);
    return !!res?.shown;
  } catch (error) {
    console.warn("[AutoFill] Không hiện được toast:", error);
    return false;
  }
}

// ===== Mã hỗ trợ: hiện request_id của lượt vừa chạy để cán bộ copy khi báo lỗi =====
let _supportCodeResetTimer = null;
function showSupportCode(id) {
  if (!supportCodeBtn || !supportCodeValueEl) return;
  if (!id) { hideSupportCode(); return; }
  supportCodeValueEl.textContent = id;
  supportCodeValueEl.title = id;  // chip co lại thì mã bị cắt "…" → rê chuột xem đủ
  supportCodeBtn.dataset.code = id;
  supportCodeBtn.classList.remove("copied");
  supportCodeBtn.hidden = false;
}
function hideSupportCode() {
  if (!supportCodeBtn) return;
  supportCodeBtn.hidden = true;
  supportCodeBtn.classList.remove("copied");
  delete supportCodeBtn.dataset.code;
  if (_supportCodeResetTimer) { clearTimeout(_supportCodeResetTimer); _supportCodeResetTimer = null; }
}
if (supportCodeBtn) {
  supportCodeBtn.addEventListener("click", async () => {
    const code = supportCodeBtn.dataset.code || "";
    if (!code) return;
    let ok = false;
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(code);
        ok = true;
      }
    } catch { ok = false; }
    if (!ok) {
      // Fallback khi clipboard API bị chặn/không có focus (iframe sau khi đính kèm): textarea + execCommand
      // trong user-gesture. focus() trước khi select để execCommand không bị bỏ qua.
      try {
        const ta = document.createElement("textarea");
        ta.value = code; ta.style.position = "fixed"; ta.style.top = "0"; ta.style.opacity = "0";
        document.body.appendChild(ta); ta.focus(); ta.select();
        ok = document.execCommand("copy");
        ta.remove();
      } catch { ok = false; }
    }
    supportCodeBtn.classList.add("copied");
    // Chip nằm chung hàng nút chân nên câu báo phải ngắn; lỗi thì 3s sau hiện lại mã để bôi đen copy tay.
    supportCodeValueEl.textContent = ok ? "Đã chép ✓" : "Chưa chép được";
    if (_supportCodeResetTimer) clearTimeout(_supportCodeResetTimer);
    _supportCodeResetTimer = setTimeout(() => {
      supportCodeBtn.classList.remove("copied");
      supportCodeValueEl.textContent = code;
    }, ok ? 1500 : 3000);
  });
}

// ===== Auth UI =====
const CAN_REMEMBER_LOGIN = chrome.extension?.inIncognitoContext !== true;
let rememberedLoginLoaded = false;
let loginPrefillRun = 0;

function renderRememberedLoginState(hasSaved) {
  rememberedLoginLoaded = Boolean(hasSaved);
  rememberLogin.checked = Boolean(hasSaved) && CAN_REMEMBER_LOGIN;
  rememberLogin.disabled = !CAN_REMEMBER_LOGIN;
  forgetLoginBtn.hidden = !hasSaved || !CAN_REMEMBER_LOGIN;
  if (!CAN_REMEMBER_LOGIN) {
    rememberLogin.title = "Không thể ghi nhớ đăng nhập trong cửa sổ ẩn danh.";
  }
}

function showLogin() {
  currentUser = null;
  // Mọi lối ĐĂNG XUẤT/hết phiên đều qua đây (nút Đăng xuất, 401, token hỏng) -> quên tỉnh/xã đã chọn tay
  // để lần đăng nhập sau seed lại TỪ TÀI KHOẢN. Khôi phục phiên còn hạn đi thẳng showMain() nên KHÔNG
  // reset ở lần mở lại bình thường (lựa chọn tay vẫn giữ khi chưa đăng xuất).
  void forgetStoredLocation();
  void AccountSettings.forget().catch(() => {});
  loginScreen.hidden = false;
  mainScreen.hidden = true;
  // Footer nằm NGOÀI mainScreen nên luôn hiển thị → phải tự ẩn nút báo cáo khi chưa đăng nhập.
  if (reportBtn) reportBtn.hidden = true;
  prefillLogin();
}

async function prefillLogin() {
  const run = ++loginPrefillRun;
  try {
    await RememberedLoginStore.clearLegacyPrefill();
    if (!CAN_REMEMBER_LOGIN) {
      if (run === loginPrefillRun) renderRememberedLoginState(false);
      return;
    }
    const saved = await RememberedLoginStore.get();
    if (run !== loginPrefillRun) return;
    renderRememberedLoginState(Boolean(saved));
    if (!saved) return;
    if (!loginUsername.value) loginUsername.value = saved.username;
    if (!loginPassword.value) loginPassword.value = saved.password;
  } catch (_) {
    if (run === loginPrefillRun) renderRememberedLoginState(false);
  }
}

async function clearRememberedLogin({ clearFields = false, announce = false } = {}) {
  ++loginPrefillRun; // vô hiệu hóa lượt đọc IndexedDB cũ nếu người dùng bấm xóa ngay lúc popup mở
  try {
    await RememberedLoginStore.clear();
    renderRememberedLoginState(false);
    if (clearFields) {
      loginUsername.value = "";
      loginPassword.value = "";
      loginUsername.focus();
    }
    if (announce) {
      loginStatus.textContent = "Đã xóa thông tin đăng nhập được ghi nhớ.";
      loginStatus.className = "status ok";
    }
  } catch (e) {
    console.warn("[Popup] Không xóa được thông tin đăng nhập đã nhớ:", e);
    if (announce) {
      loginStatus.textContent = "Chưa xóa được thông tin đã nhớ. Vui lòng thử lại.";
      loginStatus.className = "status err";
    }
  }
}

function showMain(user) {
  currentUser = user || null;
  loginScreen.hidden = true;
  mainScreen.hidden = false;
  if (reportBtn) reportBtn.hidden = false;
  userLabel.textContent = user?.name || user?.username || "";
  // settings.html mở ở TAB RIÊNG, không có token nên không tự hỏi được /auth/me. Ghi tên đăng
  // nhập ra storage để trang đó biết đang chỉnh cài đặt CHO AI (cài đặt lưu theo tài khoản).
  // Thiếu dòng này thì trang Cài đặt báo "chưa đăng nhập" và KHOÁ công tắc đánh giá.
  void rememberCurrentUsername(user?.username || "");
  // Cài đặt theo tài khoản (đổi tên tệp khi đính kèm…) → bản sao cho content script. BE lỗi thì giữ
  // bản sao đang có; chưa có bản sao thì content dùng mặc định.
  void AccountSettings.refresh().catch((e) => console.warn("[Popup] Không tải được cài đặt tài khoản:", e));
  // /auth/me về sau khi khối địa chỉ đã dựng -> áp lại để lấy tỉnh/xã gắn trong tài khoản.
  void applyStoredLocation();
  // Danh mục "Đi đến thủ tục" lọc theo tỉnh tài khoản -> đăng nhập tài khoản khác thì nạp lại.
  void reloadKeKhaiLinksForUser().catch((e) => console.warn("[Popup] Không nạp lại được danh mục thủ tục:", e));
}

async function bootstrap() {
  const tokens = await AuthStore.getTokens();
  if (!tokens?.accessToken) {
    showLogin();
    return;
  }
  let me;
  try {
    me = await api.me();
  } catch (e) {
    // CHỈ phiên hết thật (BE từ chối refresh token) mới về màn đăng nhập. Mất mạng / BE đang khởi
    // động lại / bảo trì thì GIỮ phiên: panel dựng lại sau mỗi lần chuyển trang, xoá token ở đây là
    // cán bộ bị đá ra đúng lúc BE chập chờn vài giây.
    if (e?.unauthorized) {
      await AuthStore.clearTokens();
      showLogin();
      return;
    }
    console.warn("[Popup] Chưa kết nối được máy chủ, giữ phiên và thử lại:", e);
    showMain(await lastKnownUser());
    setStatus("Chưa kết nối được máy chủ — đang thử lại…", "err");
    clearTimeout(bootstrapRetryTimer);
    bootstrapRetryTimer = setTimeout(() => { void bootstrap(); }, BOOTSTRAP_RETRY_MS);
    return;
  }
  void rememberLastUser(me);
  try {
    showMain(me);
    await loadProcedures();
    await restoreSplitMode();
    await restoreSplitDocumentsSetting();
    await restoreSession();
    await restoreScanWatermark(); // mốc "giấy tờ này của công dân trước" phải sống qua redirect
    await restoreScanDaGo();      // file cán bộ đã gỡ tay cũng phải sống qua redirect
    await restoreConsent();   // khôi phục trạng thái đồng ý của phiên qua reload trang
    await autoDetectProcedure();
    await restorePhoneUpload(); // panel dựng lại giữa lúc điện thoại đang gửi → nghe tiếp, kéo nốt
    restoreBusinessFillSupportCode();
    await restoreSplitProgressStatus();
    await restoreFillAllResult();
    // Chặng 2 của luồng doanh nghiệp: wizard vừa đưa tới khối dữ liệu thì quét + điền luôn.
    await resumeEnterpriseFillIfPending();
    // Cán bộ vừa bấm nộp ở lượt trước, trang điều hướng làm panel nạp lại → mở lại màn đánh giá.
    await resumePendingRating();
  } catch (e) {
    // Lỗi ở các bước khôi phục (tải thủ tục, khôi phục phiên…) KHÔNG phải lý do đăng xuất.
    if (e?.unauthorized) {
      await AuthStore.clearTokens();
      showLogin();
      return;
    }
    console.warn("[Popup] Khôi phục panel lỗi (giữ phiên):", e);
    setStatus("Có lỗi khi tải lại panel — thử tải lại trang nếu thiếu thông tin.", "warn");
  }
}

// Tên tài khoản lần đăng nhập gần nhất — để panel vẫn hiện đúng người khi tạm mất kết nối máy chủ.
const LAST_USER_KEY = "autofill_last_user";
const BOOTSTRAP_RETRY_MS = 8000;
let bootstrapRetryTimer = null;
async function rememberLastUser(me) {
  try {
    await chrome.storage.local.set({
      [LAST_USER_KEY]: { name: me?.name || "", username: me?.username || "", tinh: me?.tinh || "", xa: me?.xa || "" },
    });
  } catch (_) { /* không chặn */ }
}
async function lastKnownUser() {
  try { return (await chrome.storage.local.get([LAST_USER_KEY]))?.[LAST_USER_KEY] || null; }
  catch (_) { return null; }
}

loginBtn.addEventListener("click", async () => {
  const username = loginUsername.value.trim();
  const password = loginPassword.value;
  if (!username || !password) {
    loginStatus.textContent = "Nhập tên đăng nhập và mật khẩu.";
    loginStatus.className = "status err";
    return;
  }
  loginBtn.disabled = true;
  loginStatus.textContent = "Đang đăng nhập...";
  loginStatus.className = "status info";
  try {
    const data = await api.login(username, password);
    await AuthStore.saveTokens(data);
    if (CAN_REMEMBER_LOGIN && rememberLogin.checked) {
      try {
        await RememberedLoginStore.save(username, password);
        renderRememberedLoginState(true);
      } catch (e) {
        console.warn("[Popup] Đăng nhập thành công nhưng không lưu được thông tin ghi nhớ:", e);
        renderRememberedLoginState(false);
      }
    } else {
      await clearRememberedLogin();
    }
    loginPassword.value = "";
    loginStatus.textContent = "";
    showMain(data.user);
    await loadProcedures();
    await restoreSplitMode();
    await restoreSplitDocumentsSetting();
    await restoreSession();
    await restoreScanWatermark(); // mốc "giấy tờ này của công dân trước" phải sống qua redirect
    await restoreScanDaGo();      // file cán bộ đã gỡ tay cũng phải sống qua redirect
    await restoreConsent();   // khôi phục trạng thái đồng ý của phiên qua reload trang
    await autoDetectProcedure();
    await restorePhoneUpload(); // panel dựng lại giữa lúc điện thoại đang gửi → nghe tiếp, kéo nốt
    restoreBusinessFillSupportCode();
    await restoreSplitProgressStatus();
    await restoreFillAllResult();
    // Chặng 2 của luồng doanh nghiệp: wizard vừa đưa tới khối dữ liệu thì quét + điền luôn.
    await resumeEnterpriseFillIfPending();
    // Cán bộ vừa bấm nộp ở lượt trước, trang điều hướng làm panel nạp lại → mở lại màn đánh giá.
    await resumePendingRating();
  } catch (e) {
    console.warn("[Popup] Đăng nhập lỗi:", e);
    const invalidRememberedLogin = rememberedLoginLoaded
      && (e?.status === 401 || e?.data?.error === "INVALID_CREDENTIALS");
    if (invalidRememberedLogin) {
      await clearRememberedLogin();
      loginPassword.value = "";
    }
    loginStatus.textContent = invalidRememberedLogin
      ? `${friendlyError(e)} Thông tin đã nhớ đã được xóa.`
      : friendlyError(e);   // INVALID_CREDENTIALS → "Sai tên đăng nhập hoặc mật khẩu."
    loginStatus.className = "status err";
  } finally {
    loginBtn.disabled = false;
  }
});

loginPassword.addEventListener("keydown", (e) => {
  if (e.key === "Enter") loginBtn.click();
});

rememberLogin.addEventListener("change", async () => {
  if (!rememberLogin.checked) await clearRememberedLogin();
});

forgetLoginBtn.addEventListener("click", async () => {
  await clearRememberedLogin({ clearFields: true, announce: true });
});

logoutBtn.addEventListener("click", async () => {
  await AuthStore.clearTokens();
  clearTimeout(bootstrapRetryTimer);
  try { await chrome.storage.local.remove(LAST_USER_KEY); } catch (_) { /* không chặn */ }
  currentUser = null;
  await clearSession();
  files.length = 0;
  lastProcessSession = null;
  resetScanRecentSuggestState(); // tài khoản sau có thể không thuộc xã được bật gợi ý
  renderFiles();
  refreshAttachStepUI();
  hideSupportCode();
  setStatus("", "");
  showLogin();
});

// Tạo phiên mới (người dùng chốt 03/12/2026): XOÁ file + kết quả + tiến độ tách + QR điện thoại + đồng ý theo phiên
// của TAB hiện tại (giữ đăng nhập) RỒI đưa tab về trang chủ Cổng DVC quốc gia. Phải xoá storage TRƯỚC khi đổi URL:
// điều hướng phá iframe panel, panel dựng lại ở trang chủ đọc storage — còn bản lưu là khôi phục tệp của người trước.
const DVCQG_HOME_URL = "https://dichvucong.gov.vn/";
if (newSessionBtn) {
  newSessionBtn.addEventListener("click", async () => {
    newSessionBtn.disabled = true;
    try {
      // files[], kết quả, khoá hồ sơ, QR điện thoại, gợi ý tệp quét (watermark người trước), card rà soát.
      resetProcedureWorkState();
      selectedProcedureKey = "";
      selectedBusinessPageKey = "";
      procedureAutoDetected = false;
      manualProcedureOverride = false;
      closeProcedureDropdown();   // render lại trigger về "Chưa có thủ tục nào được chọn!"
      await clearSession();
      await clearSplitProgressForCurrentTab();
      await clearConsent();       // phiên mới → phải đồng ý lại (mỗi phiên 1 lần)
      renderFiles();
      applyFormUI();
      refreshAttachStepUI();
      const tabId = await getTargetTabId();
      if (tabId) await chrome.tabs.update(tabId, { url: DVCQG_HOME_URL });
      else await chrome.tabs.create({ url: DVCQG_HOME_URL });
    } finally {
      newSessionBtn.disabled = false;
    }
  });
}

// ===== Thủ tục + cấu hình form =====
function normalizeProcedureSearch(value) {
  return String(value || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase()
    .trim();
}

const XUAN_HUONG_BUSINESS_ACT_TEXT =
  "(Hộ kinh doanh phải thực hiện đúng các quy định của pháp luật về đất đai, xây dựng, phòng cháy chữa cháy, bảo vệ môi trường, các quy định khác của pháp luật hiện hành và các điều kiện kinh doanh đối với ngành nghề có điều kiện)";

function isXuanHuongBusinessUser(user) {
  const haystack = [user?.xa, user?.name, user?.username].filter(Boolean).join(" ");
  return normalizeProcedureSearch(haystack).includes("xuan huong");
}

/** Tài khoản gắn tỉnh/thành Đà Nẵng (/auth/me trả `tinh`). */
function isDaNangBusinessUser(user) {
  return normalizeProcedureSearch(user?.tinh).includes("da nang");
}

// ===== Nghiệp vụ riêng phường Hải Châu — thành phố Đà Nẵng (chỉ áp cho tài khoản của địa bàn này) =====
// 1. Ô "Lý do giải thể" (trang Chấm dứt hoạt động) LUÔN là câu cố định, bất kể Thông báo chấm dứt
//    trong hồ sơ ghi lý do gì — kể cả khi backend không đọc được lý do nào.
const HAI_CHAU_DISSOLUTION_REASON = "Chấm dứt hoạt động kinh doanh";
// 2. Ô "Địa chỉ nhận kết quả" (trang Người nộp hồ sơ) LUÔN là Trung tâm Phục vụ Hành chính công của
//    phường, cho MỌI thủ tục hộ kinh doanh. Cổng để trống ô này và cán bộ phải gõ tay mỗi hồ sơ.
const HAI_CHAU_POSTAL_ADDRESS =
  "Trung tâm Phục vụ Hành chính công phường Hải Châu - 15 Lê Hồng Phong, thành phố Đà Nẵng (Quầy số 5 - khu A)";

/** Tài khoản phường Hải Châu — thành phố Đà Nẵng (/auth/me trả `xa` + `tinh`). */
function isHaiChauDaNangUser(user) {
  // Phải khớp CẢ phường lẫn tỉnh/thành: danh mục hành chính còn một "Xã Hải Châu" ở Thanh Hóa.
  return isDaNangBusinessUser(user) && normalizeProcedureSearch(user?.xa).includes("hai chau");
}

// ===== Nghiệp vụ riêng phường Đắk Bla (chỉ áp cho tài khoản của địa bàn này) =====
// 1. Ô "Lý do giải thể" (trang Chấm dứt hoạt động) LUÔN là câu cố định, bất kể Thông báo chấm dứt
//    trong hồ sơ ghi lý do gì — kể cả khi backend không đọc được lý do nào.
// 2. Ô "Địa chỉ nhận kết quả" (trang Người nộp hồ sơ) LUÔN là địa chỉ nhận trực tiếp của phường, cho
//    MỌI thủ tục hộ kinh doanh — giống phường Hải Châu.
const DAK_BLA_DISSOLUTION_REASON = "Hộ kinh doanh không hiệu quả";
const DAK_BLA_POSTAL_ADDRESS = "Nhận trực tiếp tại 54 Đặng Tiến Đông, Phường ĐăkBla, Tỉnh Quảng Ngãi";

/** Tài khoản phường Đắk Bla (/auth/me trả `xa` + `tinh`). */
function isDakBlaUser(user) {
  // Phải khớp CẢ phường lẫn tỉnh. Phường thuộc Tỉnh Quảng Ngãi (Kon Tum cũ) theo danh mục hành chính,
  // nhưng tài khoản test cũ đặt Tỉnh Lâm Đồng → nhận cả hai. Tên phường bỏ khoảng trắng khi so
  // ("Đăk Bla" / "Đắk Bla" / "ĐăkBla").
  const tinh = normalizeProcedureSearch(user?.tinh);
  return (tinh.includes("quang ngai") || tinh.includes("lam dong"))
    && normalizeProcedureSearch(user?.xa).replace(/\s+/g, "").includes("dakbla");
}

// ===== Nghiệp vụ riêng tỉnh Lâm Đồng (trừ xã Đơn Dương) =====
// Ô "Ngành, nghề chưa khớp mã với Hệ thống ngành kinh tế Việt Nam" (trang Ngành nghề kinh doanh) điền
// câu cố định này. Phường Xuân Hương giữ câu riêng có ngoặc (XUAN_HUONG_BUSINESS_ACT_TEXT).
const LAM_DONG_BUSINESS_ACT_TEXT =
  "Hộ kinh doanh phải thực hiện đúng các quy định của pháp luật về đất đai, xây dựng , phòng cháy chữa cháy, bảo vệ môi trường, các quy định khác của pháp luật hiện hành và các điều kiện kinh doanh đối với ngành nghề có điều kiện";

/** Tài khoản tỉnh Lâm Đồng, trừ xã Đơn Dương (/auth/me trả `xa` + `tinh`). */
function isLamDongBusinessActUser(user) {
  return normalizeProcedureSearch(user?.tinh).includes("lam dong")
    && !normalizeProcedureSearch(user?.xa).includes("don duong");
}

// ===== Nghiệp vụ riêng xã Bát Xát (chỉ áp cho tài khoản của địa bàn này) =====
// Gợi ý tệp máy quét đã có sẵn trong thư mục (quét trước rồi mới mở trợ lý) — xem attemptScanRecentSuggest.
/** Tài khoản xã Bát Xát (/auth/me trả `xa`). */
function isBatXatUser(user) {
  return normalizeProcedureSearch(user?.xa).includes("bat xat");
}

function buildBusinessDefaults(user) {
  const defaults = {};
  if (isXuanHuongBusinessUser(user)) defaults.businessActText = XUAN_HUONG_BUSINESS_ACT_TEXT;
  else if (isLamDongBusinessActUser(user)) defaults.businessActText = LAM_DONG_BUSINESS_ACT_TEXT;
  // Đà Nẵng: vai trò người nộp LUÔN là "Người có thẩm quyền ký Giấy đề nghị đăng ký Hộ kinh doanh",
  // kể cả khi nhân thân tài khoản khác chủ hộ (nghiệp vụ địa phương yêu cầu). Chỉ áp cho tài khoản
  // Đà Nẵng — tỉnh khác vẫn tự chốt vai trò theo đối chiếu tài khoản với chủ hộ như cũ.
  if (isDaNangBusinessUser(user)) defaults.forceSelfSubmitter = true;
  if (isHaiChauDaNangUser(user)) {
    defaults.dissolutionReason = HAI_CHAU_DISSOLUTION_REASON;
    defaults.postalServiceAddress = HAI_CHAU_POSTAL_ADDRESS;
    // Bước đính kèm của "Đăng ký hộ kinh doanh": tên tệp tải lên cổng KHÔNG dấu tiếng Việt.
    defaults.asciiAttachmentFileNames = true;
  }
  if (isDakBlaUser(user)) {
    defaults.dissolutionReason = DAK_BLA_DISSOLUTION_REASON;
    defaults.postalServiceAddress = DAK_BLA_POSTAL_ADDRESS;
  }
  return Object.keys(defaults).length ? defaults : null;
}

function selectedProcedureConfig() {
  // CHƯA chọn → null (KHÔNG mặc định về thủ tục đầu tiên). Panel hiển thị "chưa chọn thủ tục".
  const key = selectedProcedureKey || procedureSelect.value;
  return PROCEDURES.find((p) => p.key === key) || null;
}

function currentBusinessPages() {
  const pages = selectedProcedureConfig()?.pages;
  return Array.isArray(pages) ? pages : [];
}

function selectedBusinessPage() {
  const pages = currentBusinessPages();
  if (!pages.length) return null;
  return pages.find((p) => p.key === selectedBusinessPageKey) || pages[0];
}

async function navigateSelectedBusinessPage(page) {
  if (!page) return;
  setStatus(`Đang mở trang "${page.label}"...`, "info");
  const res = await sendToContent({
    action: "navigateBusinessPage",
    page: page.key,
    label: page.label,
  });
  if (res?.error) {
    setStatus(res.error, "err");
    return;
  }
  const suffix = res?.already ? "đang ở trang này" : "đã gửi lệnh mở trang";
  setStatus(`Trang "${page.label}": ${suffix}.`, "ok");
}

function renderBusinessPages() {
  const pages = currentBusinessPages();
  if (!businessPagePanel || !businessPageButtons) return;
  businessPagePanel.hidden = !pages.length;
  businessPageButtons.innerHTML = "";
  if (!pages.length) {
    selectedBusinessPageKey = "";
    postPanelHeight();
    return;
  }

  if (!pages.some((p) => p.key === selectedBusinessPageKey)) {
    selectedBusinessPageKey = pages[0].key;
  }

  for (const page of pages) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "business-page-btn" + (page.key === selectedBusinessPageKey ? " active" : "");
    btn.setAttribute("role", "tab");
    btn.setAttribute("aria-selected", page.key === selectedBusinessPageKey ? "true" : "false");
    btn.textContent = page.label;
    btn.addEventListener("click", async () => {
      selectedBusinessPageKey = page.key;
      renderBusinessPages();
      try {
        await navigateSelectedBusinessPage(page);
      } catch (e) {
        console.warn("[Popup] Mở trang HKD lỗi:", e);
        setStatus("Không mở được trang. Vui lòng thử lại.", "err");
      }
    });
    businessPageButtons.appendChild(btn);
  }
  postPanelHeight();
}

// Mã TTHC dùng CHUNG một nguồn với ô "Đi đến thủ tục": danh mục ke_khai_links.json của backend,
// khớp theo `key` (cùng hệ key với registry). Không nhân bản mã sang chỗ thứ hai để khỏi lệch nhau.
function procedureCode(key) {
  if (!key) return "";
  const link = keKhaiLinks().find((item) => item.key === key);
  return (link && link.code) || "";
}

function getVisibleProcedures(query) {
  const q = normalizeProcedureSearch(query);
  if (!q) return [];  // CHƯA gõ tìm → KHÔNG gợi ý thủ tục nào (không mặc định chung-thuc-ban-sao)
  // Mã gõ tay hay rơi rụng/thừa dấu chấm ("2000815", "2.000.815") nên so theo phần SỐ. Cần ≥4
  // chữ số mới coi là đang tra mã, nếu không chữ "2" lẫn trong tên sẽ khớp mọi mã. Mã cũng KHÔNG
  // trộn vào haystack tên vì đúng lý do đó.
  const digits = q.replace(/\D+/g, "");
  const codeNeedle = digits.length >= 4 ? digits : "";
  return PROCEDURES.filter((p) => {
    const haystack = normalizeProcedureSearch(`${p.label || ""} ${p.key || ""}`);
    if (haystack.includes(q)) return true;
    return !!codeNeedle && procedureCode(p.key).replace(/\D+/g, "").includes(codeNeedle);
  }).slice(0, SEARCH_PROCEDURE_LIMIT);
}

function renderProcedureResults(query = procedureSearchQuery) {
  if (!procedureResults) return;
  const selected = selectedProcedureConfig();
  const prefix = procedureAutoDetected
    ? "Tự nhận diện: "
    : (manualProcedureOverride ? "Đã chọn thủ công: " : "Đang chọn: ");
  if (selectedProcedureLabel) {
    selectedProcedureLabel.textContent = "";
    if (selected) {
      selectedProcedureLabel.append(prefix);
      const strong = document.createElement("strong");
      strong.textContent = selected.label;
      selectedProcedureLabel.appendChild(strong);
    } else {
      // Chưa chọn thủ tục nào → hiện thông báo rõ trên UI.
      const none = document.createElement("span");
      none.className = "procedure-none";
      none.textContent = "Chưa có thủ tục nào được chọn!";
      selectedProcedureLabel.appendChild(none);
    }
  }

  // Tooltip tên ĐẦY ĐỦ (nhãn trong trigger chỉ 2 dòng nên có thể bị cắt "...").
  if (procedureTrigger) {
    procedureTrigger.title = selected ? prefix + selected.label : "";
  }

  // Đã tự nhận diện được thủ tục theo trang → KHÓA ô chọn, cán bộ không đổi tay được nữa.
  // Mở khóa khi trang không còn khớp (clearAutoDetectedSelection) hoặc chuyển URL / Hồ sơ mới.
  const locked = isProcedureLocked();
  if (procedureTrigger) {
    procedureTrigger.disabled = locked;
    procedureTrigger.classList.toggle("locked", locked);
    procedureTrigger.setAttribute("aria-disabled", locked ? "true" : "false");
    if (locked && procedureTrigger.title) procedureTrigger.title += " (đã khóa theo trang đang mở)";
  }
  if (locked && procedureDropdown && !procedureDropdown.hidden) {
    procedureDropdown.hidden = true;
    procedureTrigger?.setAttribute("aria-expanded", "false");
  }
  procedureResults.innerHTML = "";
  const visible = getVisibleProcedures(query);
  if (!visible.length) {
    // CHỈ báo "Không tìm thấy" khi ĐÃ gõ tìm; chưa gõ → để TRỐNG (không gợi ý gì).
    if (normalizeProcedureSearch(query)) {
      const empty = document.createElement("div");
      empty.className = "procedure-empty";
      empty.textContent = "Không tìm thấy thủ tục.";
      procedureResults.appendChild(empty);
    }
    postPanelHeight();
    return;
  }

  for (const p of visible) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "procedure-option" + (p.key === selected?.key ? " active" : "");
    btn.setAttribute("role", "option");
    btn.setAttribute("aria-selected", p.key === selected?.key ? "true" : "false");
    const code = procedureCode(p.key);
    btn.title = code ? `${code} — ${p.label}` : p.label;

    const label = document.createElement("span");
    label.className = "procedure-option-label";
    label.textContent = p.label;
    btn.appendChild(label);

    btn.addEventListener("click", () => { void selectProcedure(p.key); });
    procedureResults.appendChild(btn);
  }
  postPanelHeight();
}

// ── Khóa một hồ sơ (dossierId) ─────────────────────────────────────────────────────────
function newDossierId() {
  try { return crypto.randomUUID(); } catch (_) { }
  return "d-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
}

/** Sinh LƯỜI ở lượt process/đính kèm đầu tiên = đúng mốc "bắt đầu làm hồ sơ" phía BE.
 *
 *  Hồ sơ đã có sự kiện nộp thì LƯỢT NÀY là hồ sơ mới → xoay khóa. Cố ý xoay ở đây chứ không
 *  xoay ngay lúc bấm nộp: chứng thực tách nhiều tab dùng CHUNG một khóa và nộp N lần, xoay
 *  sớm là mất các lần nộp sau. Luật này đúng cho mọi thủ tục nên không phải khai cấu hình
 *  riêng cho nhóm đa tab — mà quên khai cấu hình là kiểu lỗi âm thầm, rất lâu sau mới lộ. */
function ensureDossierId() {
  if (!dossierId || dossierSubmitted) {
    dossierId = newDossierId();
    dossierSubmitted = false;
    dossierCreatedAt = Date.now();
    void saveSession(); // phải nằm trong storage trước khi trang reload, nếu không 1 hồ sơ đếm thành 2
  }
  return dossierId;
}

/** Kết thúc hồ sơ (đã nộp hoặc bỏ dở) → lượt sau tự sinh khóa mới.
 *  Không báo BE: hồ sơ không có submit_clicked_at đã đủ nghĩa "làm dở", và lối "đóng tab"
 *  thì không gọi được BE nữa nên báo cũng không đầy đủ. */
function closeDossier(reason) {
  if (!dossierId) return;
  console.log("[AutoFill] Kết thúc hồ sơ", { dossierId, reason });
  dossierId = "";
  dossierSubmitted = false;
}

function shouldResetProcedureWork(nextKey) {
  const previousKey = workProcedureKey || selectedProcedureKey;
  return !!(previousKey && nextKey && previousKey !== nextKey && !sameProcedureFamily(previousKey, nextKey));
}

// Hai FORM của cùng một thủ tục (vd quy trình VBDLIS / iLis trên cổng iGate Tuyên Quang): BE khai `formVariantOf` =
// key form gốc. Đi từ link kê khai (form gốc) sang trang của quy trình kia vẫn là CÙNG hồ sơ, cùng giấy tờ → được tự
// nhận diện sang form đúng mà không xoá file.
function sameProcedureFamily(a, b) {
  const root = (key) => PROCEDURES.find((p) => p.key === key)?.formVariantOf || key;
  return !!a && !!b && root(a) === root(b);
}

function shouldPreserveProcedureWorkOnAutoDetect(previousKey, nextKey, source, fileCount, confirmedNavigation = false) {
  // Auto-detect ở bước kế tiếp chỉ là tín hiệu của trang, không phải xác nhận cán bộ đã mở hồ sơ mới.
  // Một số cổng bỏ mã thủ tục hoặc render text của thủ tục liên quan ở bước đính kèm; nếu tin tín hiệu
  // đó và reset ngay, toàn bộ file vừa dùng để điền sẽ biến mất. Chỉ thao tác chọn tay/phiên mới được
  // quyền đổi chủ sở hữu khi hồ sơ hiện tại vẫn còn file.
  return source === "auto"
    && !confirmedNavigation
    && !!previousKey
    && !!nextKey
    && previousKey !== nextKey
    && !sameProcedureFamily(previousKey, nextKey)
    && Number(fileCount || 0) > 0;
}

function resetProcedureWorkState() {
  // Vô hiệu mọi saveSession cũ đang đọc file lớn; bản lưu đó không được ghi file thủ tục trước trở lại.
  sessionWriteRevision++;
  files.length = 0;
  lastProcessSession = null;
  closeDossier("procedure-change");
  businessFillSupportCode = "";
  if (fileInput) fileInput.value = "";
  clearReviewCard();
  hideSupportCode();
  closePhoneUpload();
  currentConsentContext = null;
  pendingConsentTrigger = null;
  resetScanRecentSuggestState(); // phiên làm việc mới → gợi ý lại từ đầu
  void sendToContent({ action: "clearPanelAutoRestore" });
  showView("main");
  setStatus("", "");
}

function isProcedureLocked() {
  return procedureAutoDetected && !!selectedProcedureConfig();
}

async function selectProcedure(key, { source = "manual", confirmedNavigation = false } = {}) {
  const next = PROCEDURES.find((p) => p.key === key) || PROCEDURES[0];
  if (!next) return;
  if (source === "manual") {
    // Thủ tục đã tự nhận diện theo trang thì không cho chọn tay đè lên.
    if (isProcedureLocked()) {
      renderProcedureResults();
      return next.key === selectedProcedureKey ? true : false;
    }
    manualProcedureOverride = true;
    procedureAutoDetected = false;
  }
  const previousKey = workProcedureKey || selectedProcedureKey;
  if (shouldPreserveProcedureWorkOnAutoDetect(
    previousKey,
    next.key,
    source,
    files.length,
    confirmedNavigation,
  )) {
    console.warn("[Popup] Bỏ qua auto-detect khác thủ tục để giữ hồ sơ đang làm", {
      previousKey,
      detectedKey: next.key,
      fileCount: files.length,
    });
    return false;
  }
  const selectionChanged = selectedProcedureKey !== next.key;
  const workOwnerChanged = workProcedureKey !== next.key;
  if (shouldResetProcedureWork(next.key)) {
    resetProcedureWorkState();
    await clearSplitProgressForCurrentTab();
  }
  selectedProcedureKey = next.key;
  workProcedureKey = next.key;
  selectedBusinessPageKey = Array.isArray(next.pages) && next.pages.length ? next.pages[0].key : "";
  procedureSelect.value = next.key;
  closeProcedureDropdown();  // đã chọn → đóng combobox, trigger hiện "Đang chọn: X"
  syncKeKhaiSelection(next.key);
  // KHÔNG tự đặt cờ chạy wizard ở đây: chọn/nhận diện thủ tục là việc của panel, còn việc bấm
  // radio + Tiếp theo trên cổng phải do CÁN BỘ ra lệnh (nút "Quét và nhập dữ liệu"). Chỉ dọn cờ
  // khi chuyển sang thủ tục KHÁC, để lần mở dở trước không lỡ tay điều khiển hồ sơ đang mở.
  if (!next.enterprisePortal) await clearEnterpriseAutostart();
  applyFormUI();
  // Có thủ tục đang làm việc (tự nhận diện hay chọn tay đều tính) → dò máy quét, không đợi
  // cán bộ bấm gì. Hàm tự bỏ qua nếu đã kết nối từ lần chọn trước.
  ensureScanAgentConnected();
  // Agent có thể đã kết nối sẵn (đổi thủ tục, "Phiên mới" trong cùng popup) → gợi ý ngay, không
  // đợi onConnected (chỉ bắn lúc SSE mở).
  void attemptScanRecentSuggest();
  // Detect lại cùng thủ tục (reload/chuyển bước/DOM đổi) không ghi lại cả khối base64 lớn vào storage.
  if (selectionChanged || workOwnerChanged) await saveSession();
  return true;
}

async function clearEnterpriseAutostart() {
  try { await chrome.storage.local.remove(ENTERPRISE_ARM_KEY); } catch (_) { /* ignore */ }
}

/**
 * "Lên đạn" cho content/procedures/enterprise-registration.js chạy wizard 3 bước (loại đăng ký →
 * loại hình → Bắt đầu) vào khối dữ liệu hồ sơ trên cổng ĐKKD qua mạng.
 *
 * CHỈ gọi từ hành động CÓ CHỦ Ý của cán bộ (nút "Quét và nhập dữ liệu"), không gọi lúc nhận diện
 * thủ tục — trợ lý không được tự bấm radio trên trang cán bộ tự mở.
 *
 * Dữ liệu wizard lấy từ REGISTRY (enterpriseEntityLabel) nên chạy được cả khi cán bộ vào thẳng cổng
 * thay vì đi qua ô "Đi đến thủ tục".
 */
async function armEnterpriseAutostart(procedure) {
  if (!procedure?.enterprisePortal) return false;
  try {
    const stored = await chrome.storage.local.get(ENTERPRISE_ARM_KEY);
    const existing = stored?.[ENTERPRISE_ARM_KEY];
    // Cờ của ĐÚNG thủ tục này đang chạy dở: giữ nguyên để không reset bộ đếm chống lặp (tries) và
    // không ghi đè entityValue chi tiết hơn mà ô "Đi đến thủ tục" đã đặt.
    if (existing?.procedureKey === procedure.key) return true;
    await chrome.storage.local.set({
      [ENTERPRISE_ARM_KEY]: {
        registrationType: "NEW",
        registrationLabel: "Thành lập mới",
        entityLabel: procedure.enterpriseEntityLabel || "",
        entityValue: procedure.enterpriseEntityValue || "",
        procedureKey: procedure.key,
        procedureLabel: procedure.label,
        at: Date.now(),
      },
    });
    return true;
  } catch (error) {
    console.warn("[Popup] Không đặt được cờ mở hồ sơ doanh nghiệp:", error);
    return false;
  }
}

/**
 * Xử lý phần "vào hồ sơ" của cổng ĐKKD qua mạng cho nút "Quét và nhập dữ liệu".
 * Trả TRUE nghĩa là lượt bấm đã được tiêu thụ (đang mở hồ sơ) → người gọi phải dừng, chưa quét.
 * Trả FALSE khi không liên quan (cổng khác) hoặc đã ở trong khối dữ liệu → quét như bình thường.
 */
async function startEnterpriseDossierIfNeeded() {
  const cfg = currentConfig();
  if (!cfg.enterprisePortal) return false;
  // Hỏi THẲNG engine của cổng doanh nghiệp. Trước đây đọc enterpriseProcedureHint trong tín hiệu
  // detectProcedure của content.js — đường vòng đó phụ thuộc việc namespace đã gắn kịp hay chưa,
  // hint vắng một nhịp là cả bước "mở hồ sơ" bị bỏ qua im lặng và cán bộ bấm mãi không vào được.
  const res = await sendToContent({ action: "getEnterpriseStage" });
  if (!res?.ok) return false;         // không phải cổng doanh nghiệp / engine chưa nạp
  if (res.inDossier) return false;    // đã ở khối dữ liệu → quét như bình thường
  console.log("[Popup] Cổng doanh nghiệp đang ở bước:", res.stage);
  if (!(await armEnterpriseAutostart(cfg))) {
    setStatus("Không mở được hồ sơ đăng ký. Vui lòng thử lại.", "err");
    return true;
  }
  // Nối liền hai chặng: đánh dấu "vào hồ sơ xong thì quét luôn" để lượt bootstrap của panel trên
  // trang khối dữ liệu tự chạy tiếp, cán bộ chỉ bấm MỘT lần.
  await setEnterprisePendingFill(cfg.key);
  return true;
}

// Chặng 2 của luồng doanh nghiệp: sau khi wizard đưa tới khối dữ liệu, panel được dựng lại (trang
// tải lại) và tự bấm tiếp hộ. Cờ sống theo TAB và có hạn để lần mở dở dang không tự chạy về sau.
const ENTERPRISE_PENDING_FILL_KEY = "autofill_enterprise_pending_fill_" + (EMBEDDED_TAB_ID ?? "popup");
const ENTERPRISE_PENDING_TTL_MS = 15 * 60 * 1000;

async function setEnterprisePendingFill(procedureKey) {
  try {
    await chrome.storage.local.set({
      [ENTERPRISE_PENDING_FILL_KEY]: { procedureKey, at: Date.now() },
    });
  } catch (error) {
    console.warn("[Popup] Không ghi được cờ quét tiếp sau khi vào hồ sơ:", error);
  }
}

async function clearEnterprisePendingFill() {
  try { await chrome.storage.local.remove(ENTERPRISE_PENDING_FILL_KEY); } catch (_) { /* ignore */ }
}

/** Bootstrap gọi: đã vào tới khối dữ liệu và đang có cờ chờ → chạy tiếp chặng quét + điền. */
async function resumeEnterpriseFillIfPending() {
  let pending = null;
  try {
    const stored = await chrome.storage.local.get(ENTERPRISE_PENDING_FILL_KEY);
    pending = stored?.[ENTERPRISE_PENDING_FILL_KEY] || null;
  } catch (_) { return; }
  if (!pending) return;
  if (Date.now() - Number(pending.at || 0) > ENTERPRISE_PENDING_TTL_MS) return void clearEnterprisePendingFill();

  const cfg = currentConfig();
  if (!cfg.enterprisePortal || cfg.key !== pending.procedureKey) return;
  const stage = await sendToContent({ action: "getEnterpriseStage" });
  if (!stage?.ok) return;
  if (!stage.inDossier) return;              // wizard còn chạy dở → giữ cờ, chờ lượt tải trang sau
  await clearEnterprisePendingFill();
  // Không còn giấy tờ (phiên bị xoá giữa chừng) thì thôi, để cán bộ tự bấm.
  if (!files.length) return;
  if (fillAllBtn && !fillAllBtn.hidden && !fillAllBtn.disabled) fillAllBtn.click();
}

function hasStrongProcedureIdentity(key, signals) {
  const procedure = PROCEDURES.find((item) => item.key === key);
  if (!procedure?.detect || !signals) return false;
  const url = String(signals.url || "").toLowerCase();
  const detect = procedure.detect;
  if (detectUrlScopeOk(detect, url)) {
    const urlMatch = (detect.urlIncludes || [])
      .some((part) => part && url.includes(String(part).toLowerCase()));
    if (urlMatch) return true;
  }
  // Mã TTHC in trên trang khớp (detect.codeOnPage) → chắc chắn đã sang thủ tục này, được đổi kể cả khi panel còn tệp
  // của hồ sơ trước.
  if (pageCodeMatches(procedure, signals)) return true;
  // Heading đúng toàn bộ tên thủ tục là bằng chứng điều hướng mạnh. Không dùng bodyText vì trang
  // đính kèm thường liệt kê tên nhiều thủ tục/tài liệu liên quan và dễ gây đổi nhầm pipeline.
  const expected = normDetect(detect.heading || procedure.label);
  return expected.length >= 6
    && (signals.visibleHeadings || []).some((heading) => normDetect(heading) === expected);
}

function commitProcedureSearch() {
  procedureSearchQuery = procedureSearchInput?.value.trim() || "";
  renderProcedureResults(procedureSearchQuery);
}

// ---- Combobox: mở/đóng dropdown thủ tục (nổi, không đẩy layout) ----
function isProcedureDropdownOpen() {
  return !!procedureDropdown && !procedureDropdown.hidden;
}
function openProcedureDropdown() {
  if (!procedureDropdown) return;
  if (isProcedureLocked()) return;
  procedureDropdown.hidden = false;
  procedureTrigger?.setAttribute("aria-expanded", "true");
  procedureSearchQuery = "";
  if (procedureSearchInput) procedureSearchInput.value = "";
  renderProcedureResults("");          // mở ra để trống, chờ gõ
  procedureSearchInput?.focus();
  postPanelHeight();
}
function closeProcedureDropdown() {
  if (!procedureDropdown) return;
  procedureDropdown.hidden = true;
  procedureTrigger?.setAttribute("aria-expanded", "false");
  procedureSearchQuery = "";
  if (procedureSearchInput) procedureSearchInput.value = "";
  renderProcedureResults("");           // cập nhật lại nhãn trigger
  postPanelHeight();
}
function toggleProcedureDropdown() {
  if (isProcedureDropdownOpen()) closeProcedureDropdown();
  else openProcedureDropdown();
}

// ---- Tự nhận diện thủ tục theo trang đang mở ----
function normDetect(value) {
  return normalizeProcedureSearch(value).replace(/\s+/g, " ").trim();
}

// Cổng gate: rule có `urlScope` chỉ được xét khi URL đang mở thuộc cổng đó (OR nhiều mảnh).
// Khác `urlIncludes` (tự khớp một mình) — `urlScope` KHÔNG tự nhận diện, chỉ giới hạn phạm vi để
// các cụm text/heading bên dưới được so khớp. Dùng khi URL chỉ có ObjectId theo phường (không định
// danh thủ tục) nhưng vẫn muốn chắc chắn đúng cổng trước khi tin vào text (vd Lâm Đồng lamdong.gov.vn).
function detectUrlScopeOk(detect, url) {
  const scope = detect.urlScope || [];
  if (!scope.length) return true;
  return scope.some((u) => u && url.includes(String(u).toLowerCase()));
}

// Mã TTHC in trên trang (signals.pageProcedureCodes, content.js quét cả trang) trùng mã của thủ tục trong
// ke_khai_links → bằng chứng mạnh như khớp URL. Chỉ cho thủ tục BE khai `detect.codeOnPage` + `urlScope` (cổng in
// đúng mã của thủ tục đang làm ở đầu form, vd Bộ Công an "1.001456 - Cấp hộ chiếu…"); trang danh sách in nhiều mã
// của cổng khác không lọt vào.
function pageCodeMatches(procedure, signals) {
  const detect = procedure?.detect;
  if (!detect?.codeOnPage || !(detect.urlScope || []).length || typeof procedureCode !== "function") return false;
  if (!detectUrlScopeOk(detect, String(signals?.url || "").toLowerCase())) return false;
  const code = procedureCode(procedure.key);
  return !!code && (signals?.pageProcedureCodes || []).includes(code);
}

// Cổng DVC quốc gia (dichvucong.gov.vn): chỉ biểu mẫu /nop-ho-so mới là trang của MỘT thủ tục. Mọi trang
// còn lại (chi tiết thủ tục /thu-tuc-hanh-chinh/<uuid>, trang chủ, danh sách, tra cứu...) là trang THÔNG TIN,
// in kèm tên NHIỀU thủ tục khác: cột "Tìm kiếm nhiều nhất", "Thủ tục hành chính liên quan", menu. Khớp
// textIncludes/heading ở đây là nhận nhầm (vd đang xem "Công nhận đăng kiểm viên tàu biển" mà tự chọn
// "Thông báo phát triển nguồn điện mặt trời mái nhà" chỉ vì tên này nằm ở cột bên phải) → chỉ tin URL.
function dvcqgPageUrl(url) {
  try {
    const parsed = new URL(String(url || ""));
    const host = parsed.hostname.toLowerCase();
    return host === "dichvucong.gov.vn" || host === "www.dichvucong.gov.vn" ? parsed : null;
  } catch (_) {
    return null;
  }
}

function isDvcqgInfoPageUrl(url) {
  const parsed = dvcqgPageUrl(url);
  return !!parsed && !parsed.pathname.toLowerCase().startsWith("/nop-ho-so");
}

function isDvcqgProcedureDetailUrl(url) {
  const parsed = dvcqgPageUrl(url);
  return !!parsed && /^\/thu-tuc-hanh-chinh\/[^/]+/i.test(parsed.pathname);
}

function dvcqgDetailPath(url) {
  const parsed = dvcqgPageUrl(url);
  return parsed ? parsed.pathname.toLowerCase().replace(/\/+$/, "") : "";
}

// Trang chi tiết thủ tục khớp ĐÚNG UUID một link "Đi đến thủ tục" (ke_khai_links của backend) → thủ tục đó.
// So nguyên path, không so chữ trên trang.
function dvcqgKeKhaiLinkKey(url, detectables) {
  if (!isDvcqgProcedureDetailUrl(url) || typeof keKhaiLinks !== "function") return "";
  const path = dvcqgDetailPath(url);
  const link = (keKhaiLinks() || []).find((item) => item?.key
    && isDvcqgProcedureDetailUrl(item.url)
    && dvcqgDetailPath(item.url) === path
    && detectables.some((p) => p.key === item.key));
  return link ? link.key : "";
}

// Mã loại hình doanh nghiệp của cổng ĐKKD qua mạng (trùng value radio $CtlEntType: SC = công ty
// cổ phần, LLC1/LLC2 = TNHH một/hai thành viên trở lên, PRI = doanh nghiệp tư nhân, PARTNER = hợp
// danh). Cổng in nhãn loại hình MỖI CHỖ MỘT KIỂU — khối "Thông tin về hồ sơ" có bản ghi "Công ty
// TNHH hai thành viên trở lên", nhãn radio của wizard ghi đủ "Công ty trách nhiệm hữu hạn hai thành
// viên trở lên", có bản dùng số "2 thành viên" — nên so NGUYÊN VĂN với registry là trượt. Rút cả hai
// vế về mã rồi mới so.
//
// Không suy ra được mã thì trả "" và để bên gọi bỏ qua: thà không nhận diện còn hơn nhận nhầm loại
// hình (chọn sai là hồ sơ thật phải bỏ đi làm lại).
function enterpriseEntityCode(label) {
  const text = normDetect(label);
  if (!text) return "";
  if (text.includes("hop danh")) return "PARTNER";
  if (text.includes("tu nhan")) return "PRI";
  if (text.includes("trach nhiem huu han") || /\btnhh\b/.test(text)) {
    // "một thành viên" / "1 thành viên" / "MTV" vs "hai thành viên" / "2 thành viên".
    if (/\bmtv\b/.test(text) || /\b(mot|1) thanh vien\b/.test(text)) return "LLC1";
    if (/\b(hai|2) thanh vien\b/.test(text)) return "LLC2";
    return "";   // TNHH nhưng không rõ một hay hai thành viên → không đoán
  }
  if (text.includes("co phan")) return "SC";
  return "";
}

// Mã loại hình của một thủ tục trong registry: ưu tiên `enterpriseEntityValue` (value radio, backend
// khai tay) rồi mới suy từ nhãn.
function enterpriseEntityCodeOf(procedure) {
  return String(procedure?.enterpriseEntityValue || "").trim().toUpperCase()
    || enterpriseEntityCode(procedure?.enterpriseEntityLabel || "");
}

// Trang chủ cổng hộ kinh doanh: /, /HkdOnline/, /HkdOnline/Default.aspx (kèm query/hash).
function isHkdOnlineHomeUrl(url) {
  const m = String(url || "").toLowerCase().match(/^https?:\/\/([^/?#]+)([^?#]*)/);
  if (!m || !m[1].includes("hokinhdoanh.dkkd.gov.vn")) return false;
  const path = m[2].replace(/\/+$/, "");
  return path === "" || path === "/hkdonline" || path === "/hkdonline/default.aspx" || path === "/default.aspx";
}

// Khớp tín hiệu trang (URL + heading) với rule `detect` của thủ tục từ backend.
function detectProcedureKeyFromSignals(signals) {
  if (!signals) return "";
  // `detectDisabled` (backend đặt) = thủ tục này CHỈ được chọn tay, không bao giờ tự nhận diện.
  // Lọc ngay từ đây nên mọi bước nhận diện bên dưới (URL / heading / textIncludes) đều bỏ qua nó.
  const detectables = PROCEDURES.filter((p) => p && p.detect && !p.detectDisabled);
  const url = String(signals.url || "").toLowerCase();
  const body = normDetect(signals.bodyText || "");

  // HkdOnline dùng chung domain/URL. DOM procedure hint phải thắng rule URL chung:
  // - choice: màn chọn có nhiều option, không được đoán theo text option;
  // - change/create: loại hồ sơ đã được xác nhận bởi active step hoặc khối thông tin hồ sơ.
  const selected = selectedProcedureConfig();

  // Cổng ĐKKD qua mạng dùng CHUNG Registration.aspx/DW_DOCUMENTEdit.aspx cho MỌI loại hình doanh
  // nghiệp: URL, heading và body ("ĐĂNG KÝ DOANH NGHIỆP", "Thành lập mới...") không phân biệt được
  // CTCP với TNHH/DNTN, và các nhánh đoán theo text bên dưới từng trả nhầm thành thủ tục HỘ kinh doanh.
  //
  // Gate theo DOMAIN chứ không chỉ theo `enterpriseProcedureHint`: hint do content script của cổng
  // sinh ra, lượt postback nào nó chưa gắn kịp là hint rỗng và cả khối này bị bỏ qua → rơi xuống rule
  // urlIncludes, nơi CTCP và TNHH hai thành viên khai TRÙNG domain nên luôn trả về entry đứng trước
  // (CTCP). Đó chính là lỗi "đang điền hồ sơ TNHH tự nhảy sang công ty cổ phần". Trong phạm vi cổng
  // này, loại hình CHỈ được chốt bằng dòng "Loại hình doanh nghiệp" của chính hồ sơ.
  if (url.includes("dangkyquamang.dkkd.gov.vn") || String(signals.enterpriseProcedureHint || "")) {
    const entityLabel = normDetect(signals.enterpriseEntityLabel || "");
    if (entityLabel) {
      // Hồ sơ đã tạo: cổng in rõ "Loại hình doanh nghiệp" → chốt đúng thủ tục theo loại hình đó.
      // Loại hình chưa có thủ tục tương ứng (vd TNHH một thành viên) thì để TRỐNG, không nhận bừa.
      // Nhánh này dò THẲNG trong PROCEDURES (không qua `detectables`) nên phải tự loại thủ tục
      // bật detectDisabled — nếu không, loại hình khớp là nó vẫn tự chọn bất chấp cờ.
      const wantedCode = enterpriseEntityCode(entityLabel);
      const matched = PROCEDURES.find((item) => item.enterpriseEntityLabel
        && !item.detectDisabled
        && (normDetect(item.enterpriseEntityLabel) === entityLabel
          || (!!wantedCode && enterpriseEntityCodeOf(item) === wantedCode)));
      if (matched) return matched.key;
      // Không nhận diện được (loại hình chưa có thủ tục, hoặc thủ tục đó chỉ cho chọn tay):
      // GIỮ lựa chọn doanh nghiệp đang có thay vì trả rỗng. Cổng postback ở mọi bước nên trả rỗng
      // là mỗi lần tải trang lại xoá tên thủ tục cán bộ vừa chọn.
      if (isEnterprisePortalProcedure(selected)) return selected.key;
      return "";
    }
    // Chưa chốt loại hình (wizard chọn loại đăng ký/loại hình, trang chủ cổng, màn đăng nhập):
    // GIỮ thủ tục doanh nghiệp đang chọn; chưa chọn gì thì để TRỐNG cho cán bộ tự chọn.
    // KHÔNG rơi xuống rule urlIncludes như trước: domain này có nhiều loại hình cùng khai, đoán theo
    // domain là cầm chắc 50% sai và còn ghi đè lựa chọn tay sau mỗi lần postback.
    if (isEnterprisePortalProcedure(selected)) return selected.key;
    return "";
  }

  if (url.includes("hokinhdoanh.dkkd.gov.vn")) {
    const hint = String(signals.businessProcedureHint || "");
    const changeProcedure = PROCEDURES.find((item) => item.businessWorkflow === "change");
    const hintedWorkflowProcedure = PROCEDURES.find((item) => item.businessWorkflow === hint);
    const createProcedure = PROCEDURES.find((item) => item.key === "dang-ky-kinh-doanh");
    if (hintedWorkflowProcedure && hint !== "change") return hintedWorkflowProcedure.key;
    if (hint === "change-exact" && changeProcedure) return changeProcedure.key;
    // Màn tìm kiếm được dùng chung cho CHN/REI. Chỉ giữ workflow đã được người dùng chọn;
    // nếu chưa có thì để dropdown mở, không tự đoán thành thủ tục thay đổi nội dung.
    if (hint === "shared-business-search") {
      return selected?.businessWorkflow ? selected.key : "";
    }
    // Các bước tìm kiếm/xác nhận dùng chung cho mọi nhánh CHN. Nếu popup đã chọn một nhánh
    // cụ thể (vd chấm dứt), phải giữ nhánh đó thay vì đổi về thủ tục thay đổi nội dung chung.
    if (hint === "change" && selected?.businessWorkflow) return selected.key;
    if (hint === "change" && changeProcedure) return changeProcedure.key;
    if (hint === "create" && createProcedure) return createProcedure.key;
    // Registration.aspx chỉ liệt kê các loại đăng ký. Text của các option không chứng minh
    // người dùng đã chọn loại nào, kể cả khi popup vừa khôi phục một thủ tục từ session cũ.
    if (hint === "choice") return "";
    // Trang chủ HkdOnline (Default.aspx) dùng chung cho mọi loại đăng ký HKD (thành lập, thay đổi,
    // chấm dứt, tạm ngừng, cấp lại) → KHÔNG nhận diện, kể cả lựa chọn cũ của phiên trước. Nếu rơi
    // xuống rule domain bên dưới sẽ tự chọn + khóa "thành lập", cán bộ không chọn được thủ tục khác.
    if (isHkdOnlineHomeUrl(url)) return "";
    // Trang phụ/đính kèm không còn marker wizard: giữ loại HKD đã chọn qua phiên popup.
    if (selected && (selected.key === createProcedure?.key || selected.businessWorkflow)) {
      return selected.key;
    }
  }

  // Trang thông tin của Cổng DVC quốc gia: bỏ mọi bước khớp chữ/heading (xem isDvcqgInfoPageUrl).
  const dvcqgInfoPage = isDvcqgInfoPageUrl(url);

  // 0a) Mã TTHC in trên trang (detect.codeOnPage): đúng MỘT thủ tục khớp mới nhận, nhiều thủ tục cùng mã / trang in
  //     nhiều mã thì để các bước chữ bên dưới phân xử.
  if (!dvcqgInfoPage) {
    const byCode = detectables.filter((p) => pageCodeMatches(p, signals));
    if (byCode.length === 1) return byCode[0].key;
  }

  // 0) Một số thủ tục dùng chung URL cổng chứng thực, nên cần ưu tiên cụm tên thủ tục
  //    rất đặc trưng trước rule URL chung.
  if (body && !dvcqgInfoPage) {
    let bestPriority = "";
    let bestPriorityScore = 0;
    for (const p of detectables) {
      if (!p.detect.textPriority) continue;
      if (!detectUrlScopeOk(p.detect, url)) continue;
      const phrases = (p.detect.textIncludes || []).map(normDetect).filter(Boolean);
      if (!phrases.length) continue;
      if (!phrases.every((ph) => body.includes(ph))) continue;
      const score = phrases.reduce((s, ph) => s + ph.length, 0);
      // Hoà điểm (nhiều thủ tục cùng một form, vd thu hồi đăng ký xe cấp tỉnh / cấp xã / tại Cục của Bộ Công an) → giữ
      // thủ tục đang chọn thay vì luôn nhảy về thủ tục đứng trước trong danh sách.
      if (score > bestPriorityScore || (score === bestPriorityScore && p.key === selected?.key)) {
        bestPriority = p.key;
        bestPriorityScore = score;
      }
    }
    if (bestPriority) return bestPriority;
  }

  // 1) URL khớp — đặc trưng từng thủ tục (mạnh nhất). Vd liên thông mã 2.000986, moj nop-ho-so/<id>.
  //    urlScope (nếu có) GIỚI HẠN host: mã QG như maThuTucHanhChinh=1.013949 dùng chung nhiều cổng iGate
  //    (Bắc Ninh vs Lâm Đồng) → chỉ khớp khi đúng cổng đã khai urlScope.
  for (const p of detectables) {
    const inc = p.detect.urlIncludes || [];
    if (!detectUrlScopeOk(p.detect, url)) continue;
    if (inc.some((u) => u && url.includes(String(u).toLowerCase()))) return p.key;
  }

  // Trang thông tin DVCQG: ngoài rule URL ở trên chỉ còn khớp đúng UUID link "Đi đến thủ tục".
  // Không khớp gì thì để TRỐNG cho cán bộ tự chọn, thà không nhận diện còn hơn nhận nhầm.
  if (dvcqgInfoPage) return dvcqgKeKhaiLinkKey(url, detectables);

  // 2) Heading khớp tên thủ tục (eForm hộ tịch/chứng thực moj). Chọn label DÀI NHẤT khớp
  //    để tránh nhầm (vd "đăng ký khai sinh" vs "đăng ký lại khai sinh").
  const headings = (signals.headings || []).map(normDetect).filter(Boolean);
  let best = "";
  let bestLen = 0;
  for (const p of detectables) {
    if (p.detect.headingDisabled) continue;
    if (!detectUrlScopeOk(p.detect, url)) continue;
    const want = normDetect(p.detect.heading || p.label);
    if (want.length < 6) continue;
    const hit = headings.some((h) => h === want || h.startsWith(want) || want.startsWith(h));
    if (hit && want.length > bestLen) {
      best = p.key;
      bestLen = want.length;
    }
  }
  if (best) return best;

  // 3) Văn bản trang chứa ĐỦ các cụm đặc trưng (cổng SPA dùng chung URL, vd laichau). Chọn match
  //    có TỔNG độ dài cụm dài nhất (đặc trưng nhất) để tránh nhầm giữa các thủ tục cùng cổng.
  if (body) {
    let bestScore = 0;
    for (const p of detectables) {
      if (!detectUrlScopeOk(p.detect, url)) continue;
      const phrases = (p.detect.textIncludes || []).map(normDetect).filter(Boolean);
      if (!phrases.length) continue;
      if (!phrases.every((ph) => body.includes(ph))) continue;
      const score = phrases.reduce((s, ph) => s + ph.length, 0);
      if (score > bestScore || (score === bestScore && p.key === selected?.key)) {  // hoà điểm: giữ thủ tục đang chọn
        best = p.key;
        bestScore = score;
      }
    }
  }
  return best;
}

// Cổng ĐKKD qua mạng (dangkyquamang.dkkd.gov.vn) chỉ phục vụ nhóm thủ tục thành lập/thay đổi
// DOANH NGHIỆP. Thủ tục hộ kinh doanh (cổng hokinhdoanh) không bao giờ đúng ở đây.
function isEnterprisePortalProcedure(procedure) {
  return !!procedure?.enterprisePortal;
}

function setProcedureDetected(detected) {
  procedureAutoDetected = detected;
  renderProcedureResults();
}

// Đang ở cổng ĐKKD qua mạng mà lựa chọn hiện tại là thủ tục của cổng KHÁC (điển hình: hộ kinh
// doanh còn lại từ phiên trước) → phải xóa, nếu không panel hiển thị sai tên thủ tục cho cán bộ.
function shouldClearProcedureOnEnterprisePortal(signals) {
  if (!String(signals?.enterpriseProcedureHint || "")) return false;
  if (!selectedProcedureKey) return false;
  return !isEnterprisePortalProcedure(selectedProcedureConfig());
}

// Màn "Chọn loại đăng ký trực tuyến" là điểm bắt đầu dùng chung của mọi thủ tục HKD.
// Không được mang lựa chọn đã lưu từ hồ sơ trước sang đây; chỉ xóa loại thủ tục, giữ file
// để người dùng vẫn có thể chọn đúng thủ tục rồi tiếp tục mà không phải tải lại tài liệu.
async function enterBusinessProcedureChoiceMode() {
  const hadSelectedProcedure = !!selectedProcedureKey;
  selectedProcedureKey = "";
  selectedBusinessPageKey = "";
  procedureSelect.value = "";
  procedureAutoDetected = false;
  manualProcedureOverride = false;
  closeProcedureDropdown();
  applyFormUI();
  if (hadSelectedProcedure) await saveSession();
}

// Trang hiện tại KHÔNG khớp thủ tục nào (detectProcedureKeyFromSignals=null) mà lựa chọn đang có là
// do TỰ nhận diện → xóa, để panel không kẹt "Đang chọn: A" khi đã sang trang/thủ tục B chưa hỗ trợ
// detect. CHỈ xóa nhãn lựa chọn; workProcedureKey (sở hữu file/kết quả) KHÔNG đụng → không mất tài liệu.
async function clearAutoDetectedSelection() {
  const hadSelected = !!selectedProcedureKey;
  selectedProcedureKey = "";
  if (procedureSelect) procedureSelect.value = "";
  closeProcedureDropdown();
  applyFormUI();
  setProcedureDetected(false);   // procedureAutoDetected=false + render → "Chưa có thủ tục nào được chọn!"
  if (hadSelected) await saveSession();
}

// Đang ở trang chi tiết một thủ tục DVCQG chưa hỗ trợ (UUID không khớp thủ tục nào). Lựa chọn còn lại từ
// trang trước chắc chắn không phải thủ tục đang xem → xóa nhãn (giữ file như clearAutoDetectedSelection),
// panel về "Chưa có thủ tục nào được chọn!" để cán bộ tự chọn. Hai nơi gọi đã bỏ qua khi chọn tay.
async function enterUnknownDvcqgProcedureMode() {
  await clearAutoDetectedSelection();
}

// Gọi content script lấy tín hiệu trang → nếu nhận diện được thì chọn và ghi nhận nguồn tự động.
async function autoDetectProcedure({ clearChoiceSelection = true } = {}) {
  // Người dùng đã sửa detect sai: giữ lựa chọn tay đến khi reload/chuyển URL.
  if (manualProcedureOverride) {
    setProcedureDetected(false);
    return !!selectedProcedureKey;
  }
  try {
    // Cổng WebForms (ĐKKD qua mạng, HkdOnline) tải lại trang ở mỗi bước: lượt hỏi đầu tiên có thể
    // rơi đúng lúc content script chưa gắn xong listener → res không có `signals`. Trước đây bỏ cuộc
    // ngay và panel KẸT ở "Đang chọn:" (thay vì "Tự nhận diện:") cho tới khi cán bộ chọn tay, vì
    // không còn nhịp nào gọi lại. Thử lại vài nhịp ngắn rồi mới chịu thua.
    let res = null;
    for (const waitMs of [0, 400, 1200]) {
      if (waitMs) await new Promise((resolve) => setTimeout(resolve, waitMs));
      res = await sendToContent({ action: "detectProcedure" });
      if (res?.signals) break;
    }
    if (!res?.signals) {
      console.warn("[Popup] Không lấy được tín hiệu trang để nhận diện thủ tục:", res?.error || res);
    }
    if (res?.signals?.businessProcedureHint === "choice") {
      // Khi vừa mở popup/chuyển URL: bỏ lựa chọn cũ. Khi người dùng đã chọn tay rồi bấm
      // xử lý: giữ lựa chọn đó để engine biết phải bấm loại đăng ký nào trên cổng.
      if (clearChoiceSelection) await enterBusinessProcedureChoiceMode();
      else setProcedureDetected(false);
      return false;
    }
    const key = detectProcedureKeyFromSignals(res?.signals);
    if (key && PROCEDURES.some((p) => p.key === key)) {
      const applied = await selectProcedure(key, {
        source: "auto",
        confirmedNavigation: hasStrongProcedureIdentity(key, res.signals),
      });
      setProcedureDetected(applied !== false);
      return applied !== false;
    }
    // Không nhận diện được mà đang ở cổng doanh nghiệp: phải XÓA lựa chọn cũ (điển hình là thủ tục
    // hộ kinh doanh còn lại từ phiên trước), nếu không panel hiển thị sai tên thủ tục cho cán bộ.
    if (shouldClearProcedureOnEnterprisePortal(res?.signals)) {
      await enterBusinessProcedureChoiceMode();
      return false;
    }
    // Trang chi tiết DVCQG chưa hỗ trợ: bỏ lựa chọn cũ, để trống cho cán bộ tự chọn.
    if (isDvcqgProcedureDetailUrl(res?.signals?.url)) {
      await enterUnknownDvcqgProcedureMode();
      return false;
    }
    // Cổng THƯỜNG: không nhận ra thủ tục nào + đang có lựa chọn TỰ nhận diện (không phải chọn tay) →
    // xóa để panel không kẹt "Đang chọn: A" khi đã sang trang/thủ tục khác. CHỈ xóa khi có res.signals
    // (trang thật) — tránh xóa oan lúc content script chưa gắn kịp (đã retry [0,400,1200] ở trên).
    if (res?.signals && selectedProcedureKey && !manualProcedureOverride) {
      await clearAutoDetectedSelection();
      return false;
    }
  } catch (e) {
    /* không nhận diện được → quay về chọn tay */
  }
  setProcedureDetected(false);
  return false;
}

// Panel nổi (embedded) nhận tín hiệu trang dvc đổi URL (SPA, không F5) → nhận diện lại thủ tục.
// CHỈ đổi khi thủ tục KHÁC hiện tại để tránh reset file/UI khi trang đổi URL nhưng cùng thủ tục.
async function reDetectProcedureOnNav(run = 0) {
  if (manualProcedureOverride) return;
  try {
    const res = await sendToContent({ action: "detectProcedure" });
    if (run && run !== procedureDetectRun) return;
    if (res?.signals?.businessProcedureHint === "choice") {
      await enterBusinessProcedureChoiceMode();
      return;
    }
    const key = detectProcedureKeyFromSignals(res?.signals);
    if (key && PROCEDURES.some((p) => p.key === key)) {
      const applied = key === selectedProcedureKey
        ? true
        : await selectProcedure(key, {
          source: "auto",
          confirmedNavigation: hasStrongProcedureIdentity(key, res.signals),
        });
      setProcedureDetected(applied !== false);
      return;
    }
    // Không nhận diện được mà đang ở cổng doanh nghiệp: xóa lựa chọn cũ của cổng khác (xem
    // autoDetectProcedure ở trên).
    if (shouldClearProcedureOnEnterprisePortal(res?.signals)) {
      await enterBusinessProcedureChoiceMode();
    } else if (isDvcqgProcedureDetailUrl(res?.signals?.url)) {
      await enterUnknownDvcqgProcedureMode();
    } else if (res?.signals && selectedProcedureKey && !manualProcedureOverride) {
      // Cổng THƯỜNG: sang trang/thủ tục KHÁC không detect được + lựa chọn hiện tại là do TỰ nhận diện →
      // xóa để không kẹt "Đang chọn: A". Chỉ khi có res.signals (trang thật) và không phải chọn tay.
      await clearAutoDetectedSelection();
    }
  } catch (e) {
    /* không nhận diện được → giữ nguyên trạng thái hiện tại */
  }
}

if (IS_EMBEDDED) {
  window.addEventListener("message", (e) => {
    if (e.source !== window.parent) return;
    if (e.data?.type !== "autofill-hcc-page-changed"
      && e.data?.type !== "autofill-hcc-url-changed") return;
    const isUrlNavigation = e.data.type === "autofill-hcc-url-changed" || e.data.reason === "url";
    if (isUrlNavigation) {
      manualProcedureOverride = false;
      setProcedureDetected(false);
    } else if (manualProcedureOverride) {
      return;
    }
    const run = ++procedureDetectRun;
    // Nhiều nhịp render SPA có thể báo liên tiếp. Chỉ lượt mới nhất được quyền đổi thủ tục.
    void reDetectProcedureOnNav(run);
  });
}

async function loadProcedures() {
  try {
    const res = await api.procedures();
    PROCEDURES = res.procedures || [];
    // Luật nhận nút "Gửi hồ sơ" (BE: portal_submit.py) + base đang chạy → để content script và
    // background dùng được kể cả khi panel đã đóng. Ghi vào storage vì hai nơi đó không thấy
    // biến của popup. BE bản cũ không trả portalSubmit → bỏ qua, tính năng tắt lặng lẽ.
    if (res.portalSubmit && typeof res.portalSubmit === "object") {
      const base = (typeof activeBackendBase === "function") ? activeBackendBase() : BACKEND_URL;
      try {
        await chrome.storage.local.set({
          // bases: background gửi lại mốc nộp qua base còn sống khi base trên lỗi hạ tầng.
          [SUBMIT_WATCH_KEY]: {
            rules: res.portalSubmit, base,
            bases: [BACKEND_URL, typeof BACKEND_URL_FALLBACK === "string" ? BACKEND_URL_FALLBACK : ""]
              .filter(Boolean),
          },
        });
      } catch (_) { /* không chặn luồng nạp thủ tục */ }
    }
    // Câu chữ phiếu đánh giá do BE giữ (app/dossiers/rating_card.py) — CÙNG bộ với Handfree.
    // Không chép cứng nhãn nào vào extension: sửa câu chữ hay đổi danh sách lý do chỉ cần
    // deploy BE. BE bản cũ không trả → màn đánh giá tắt lặng lẽ, không vỡ gì.
    if (res.ratingCard && Array.isArray(res.ratingCard.scale)) RATING_CARD = res.ratingCard;
    if (res.portalStep && typeof res.portalStep === "object") PORTAL_STEP_RULES = res.portalStep;
    // Chụp trang cổng ở các mốc hồ sơ (background/page-snapshot.js) — BE bật/tắt tức thì; BE cũ không trả → tắt.
    try {
      const ps = res.pageSnapshot;
      await chrome.storage.local.set({
        autofill_page_snapshot: { enabled: ps?.enabled === true, maxPerDossier: Number(ps?.maxPerDossier) || 0 },
      });
    } catch (_) { /* không chặn luồng nạp thủ tục */ }
  } catch (e) {
    if (e.unauthorized) {
      await AuthStore.clearTokens();
      showLogin();
      return;
    }
    console.warn("[Popup] Tải danh sách thủ tục lỗi:", e);
    setStatus("Không tải được danh sách thủ tục. Kiểm tra mạng rồi thử lại.", "err");
    return;
  }
  procedureSelect.innerHTML = "";
  for (const p of PROCEDURES) {
    const opt = document.createElement("option");
    opt.value = p.key;
    opt.textContent = p.label;
    procedureSelect.appendChild(opt);
  }
  // Không mặc định chọn thủ tục nào khi mở: key không hợp lệ/rỗng → để TRỐNG, chờ user chọn
  // hoặc trang tự nhận diện (autoDetectProcedure).
  if (!PROCEDURES.some((p) => p.key === selectedProcedureKey)) {
    selectedProcedureKey = "";
  }
  const selectedCfg = PROCEDURES.find((p) => p.key === selectedProcedureKey);
  selectedBusinessPageKey = Array.isArray(selectedCfg?.pages) && selectedCfg.pages.length ? selectedCfg.pages[0].key : "";
  procedureSelect.value = selectedProcedureKey;
  procedureSearchQuery = "";
  if (procedureSearchInput) procedureSearchInput.value = "";
  renderProcedureResults();
  applyFormUI();
}

function currentConfig() {
  return selectedProcedureConfig() || { roles: [] };
}

// Khi thủ tục dùng requestMode và chọn "Bản thân" → chỉ cần 1 CCCD (role requester).
function isSelfMode() {
  const cfg = currentConfig();
  return !!cfg.useRequestMode && requestModeSelect.value === "self";
}

function effectiveRoles() {
  const cfg = currentConfig();
  if (isSelfMode()) return cfg.roles.filter((r) => r.value === "requester");
  return cfg.roles || [];
}

function isAttachMode() {
  const cfg = currentConfig();
  return cfg.mode === "attach";
}

function hasAttachmentStep() {
  const cfg = currentConfig();
  return !!cfg.hasAttachmentStep;
}

// Thủ tục agent: BE tự suy luận loại giấy tờ → không cần chọn role.
function isAgentMode() {
  const cfg = currentConfig();
  return cfg.mode === "agent" || (!isAttachMode() && !(cfg.roles && cfg.roles.length));
}

// ===== File picker =====
const files = []; // { file, role, dataUrl?, restored? }

// ===== Lưu/khôi phục phiên (thủ tục + file) qua các lần chuyển trang =====
// Khi WebForms reload sang trang mới, panel được content.js tự bật lại; phần này khôi phục
// thủ tục + file đã chọn để user chỉ cần chọn file 1 lần rồi điền cho mọi trang.
// Session lưu THEO TAB (autofill_session_<tabId>) → mỗi tab 1 phiên; tab mới không bị
// kéo thủ tục/file của tab cũ sang. Bản popup đứng riêng (không nhúng) dùng key "popup".
const SESSION_KEY = "autofill_session_" + (EMBEDDED_TAB_ID ?? "popup");
const UNKNOWN_WORK_PROCEDURE_KEY = "__legacy_unknown__";
let sessionWriteRevision = 0;
let sessionWriteQueue = Promise.resolve();

function enqueueSessionWrite(operation) {
  sessionWriteQueue = sessionWriteQueue.catch(() => { }).then(operation);
  return sessionWriteQueue;
}

// Hai hàm ánh xạ item files[] ↔ snapshot lưu trữ, dùng cho saveSession/restoreSession — bộ field
// fromScan/rel/hash/canhBaoScan từng bị sót một lần khi chép tay, không chép lần hai.
function fileItemToSnapshot(it) {
  return {
    name: it.file.name,
    type: it.file.type || "image/jpeg",
    dataUrl: it.dataUrl,
    role: it.role || "doc",
    fromScan: it.fromScan || false,
    rel: it.rel || null,
    hash: it.hash || null,
    canhBaoScan: it.canhBaoScan || null,
    fromPhone: it.fromPhone || false,
    phoneFid: it.phoneFid || null,
    fromWallet: it.fromWallet || null,
  };
}
function fileItemFromSnapshot(f) {
  // File khôi phục không có File object thật, nhưng đã có sẵn dataUrl nên đủ để gửi BE.
  // rel/hash/canhBaoScan phục hồi lại để reconcileScanAgentFiles còn đối soát tiếp được.
  return {
    file: { name: f.name, type: f.type }, role: f.role || "doc", dataUrl: f.dataUrl,
    restored: true,
    fromScan: !!f.fromScan,
    rel: f.rel || null,
    hash: f.hash || null,
    canhBaoScan: f.canhBaoScan || null,
    fromPhone: !!f.fromPhone,
    phoneFid: f.phoneFid || null,
    fromWallet: f.fromWallet && typeof f.fromWallet === "object" ? f.fromWallet : null,
  };
}

async function saveSession() {
  const revision = sessionWriteRevision;
  try {
    await ensureSelectedFilesLoaded();
    if (revision !== sessionWriteRevision) return;
    const snapshot = {
      procedureKey: selectedProcedureKey,
      workProcedureKey,
      businessFillSupportCode,
      dossierId,
      dossierSubmitted,
      dossierCreatedAt,
      files: files.map(fileItemToSnapshot),
    };
    await enqueueSessionWrite(async () => {
      if (revision !== sessionWriteRevision) return;
      await chrome.storage.local.set({ [SESSION_KEY]: snapshot });
    });
    return true;
  } catch (e) {
    console.warn("[Popup] Không lưu được phiên thủ tục/file", {
      sessionKey: SESSION_KEY,
      procedureKey: workProcedureKey || selectedProcedureKey,
      fileCount: files.length,
      error: e,
    });
    return false;
  }
}

async function clearSession() {
  businessFillSupportCode = "";
  workProcedureKey = "";
  dossierId = "";
  dossierSubmitted = false;
  sessionWriteRevision++;
  void sendToContent({ action: "clearPanelAutoRestore" });
  try {
    await enqueueSessionWrite(() => chrome.storage.local.remove(SESSION_KEY));
  } catch (e) { /* ignore */ }
}

async function restoreSession() {
  let saved = null;
  try {
    const res = await chrome.storage.local.get(SESSION_KEY);
    saved = res?.[SESSION_KEY];
  } catch (e) {
    console.warn("[Popup] Không đọc được phiên thủ tục/file", { sessionKey: SESSION_KEY, error: e });
  }
  if (!saved) return;
  businessFillSupportCode = String(saved.businessFillSupportCode || "").trim();
  // Khóa hồ sơ phải sống qua reload, nếu không một hồ sơ sẽ bị đếm thành nhiều.
  dossierId = String(saved.dossierId || "").trim();
  dossierSubmitted = !!saved.dossierSubmitted;
  dossierCreatedAt = Number(saved.dossierCreatedAt) || 0;
  const savedFiles = Array.isArray(saved.files) ? saved.files : [];
  workProcedureKey = String(saved.workProcedureKey || saved.procedureKey || "").trim();
  // Session từ bản extension cũ có thể đã giữ file sau khi selection bị đưa về rỗng ở màn HKD.
  // Đánh dấu không rõ nguồn để lần chọn thủ tục cụ thể kế tiếp phải xóa, tránh dùng nhầm hồ sơ.
  if (!workProcedureKey && savedFiles.length) workProcedureKey = UNKNOWN_WORK_PROCEDURE_KEY;
  if (saved.procedureKey && PROCEDURES.some((p) => p.key === saved.procedureKey)) {
    selectedProcedureKey = saved.procedureKey;
    selectedBusinessPageKey = "";
    procedureSelect.value = saved.procedureKey;
  }
  files.length = 0;
  for (const f of savedFiles) {
    if (!f?.dataUrl) continue;
    files.push(fileItemFromSnapshot(f));
  }
  renderProcedureResults();
  applyFormUI();
}

// Tính năng "dùng lại hồ sơ trước" ĐÃ GỠ (chốt nghiệp vụ 23/09/2026). Nó chép NGUYÊN ẢNH giấy tờ
// công dân vào chrome.storage.local (autofill_prev_session_<tab>) để mời dùng lại. Gỡ code thôi
// thì dữ liệu đó nằm lại trên máy quầy mãi, vì TTL 30 phút chỉ chạy khi còn code đọc nó. Dọn một
// lần mỗi lần popup dựng — rẻ, và máy nào cập nhật lúc nào cũng được dọn.
async function purgeLegacyPrevSessions() {
  try {
    const all = await chrome.storage.local.get(null);
    const keys = Object.keys(all || {}).filter((k) => k.startsWith("autofill_prev_session_"));
    if (keys.length) await chrome.storage.local.remove(keys);
  } catch (_) { /* không chặn khởi động */ }
}
void purgeLegacyPrevSessions();

// Lượt điền/đính nhiều trang chạy khi panel đã gỡ; content.js ghi kết quả theo tab ngay trước khi dựng
// lại panel (reopenPanelWithFillAllResult) → hiện ở dòng trạng thái rồi xoá để lần mở sau không lặp lại.
const FILLALL_RESULT_KEY = "autofill_fillall_result_" + (EMBEDDED_TAB_ID ?? "");
const FILLALL_RESULT_TTL_MS = 10 * 60 * 1000;

async function restoreFillAllResult() {
  let result = null;
  try {
    const stored = await chrome.storage.local.get(FILLALL_RESULT_KEY);
    result = stored?.[FILLALL_RESULT_KEY] || null;
    if (result) await chrome.storage.local.remove(FILLALL_RESULT_KEY);
  } catch (_) { return; }
  if (!result?.text || Date.now() - Number(result.at || 0) > FILLALL_RESULT_TTL_MS) return;
  setStatus(result.text, result.type === "ok" ? "ok" : "warn");
  // Cảnh báo trùng tên hộ kinh doanh nối sau câu "đã điền xong" (màu xanh) → tô riêng để không lẫn vào câu báo xong.
  const at = result.text.indexOf("\n⚠ Kiểm trùng tên");
  if (at >= 0) {
    statusEl.textContent = result.text.slice(0, at);
    const warn = document.createElement("strong");
    warn.className = "status-danger";
    warn.textContent = result.text.slice(at);
    statusEl.appendChild(warn);
  }
}

function restoreBusinessFillSupportCode() {
  // Chỉ khôi phục trên thủ tục HKD; cùng tab có thể được điều hướng sang một thủ tục/cổng khác.
  if (businessFillSupportCode && currentBusinessPages().length) {
    showSupportCode(businessFillSupportCode);
  }
}

function defaultRoleFor(file) {
  if (isAttachMode()) return "attachment";
  if (isAgentMode()) return "doc"; // role không quan trọng, BE tự suy luận
  const roles = effectiveRoles();
  // PDF thường là giấy tờ chứng minh (chứng sinh / khai sinh cũ / báo tử...).
  if (file.type === "application/pdf") {
    const docRole = roles.find((r) =>
      ["birthProof", "birthCert", "deathNotif"].includes(r.value)
    );
    if (docRole) return docRole.value;
  }
  return roles[0]?.value;
}

// ===== Sửa tên file ngay trong danh sách =====
// File máy quét: đổi luôn tên THẬT trên đĩa qua agent (POST /v1/files/rename),
// rồi cập nhật item TẠI CHỖ — không xoá-thêm lại, để giữ nguyên vị trí trong
// danh sách và loại giấy tờ (role) cán bộ đã chọn.
//
// Đổi tên trên đĩa làm watcher bắn ra cặp `file.removed` (tên cũ) +
// `file.added` (tên mới). Cặp đó TỰ TIÊU nếu item đã kịp mang `rel` mới: handler
// xoá không tìm thấy rel cũ, handler thêm thấy trùng rel + trùng hash nên bỏ
// qua. Nhưng event có thể về TRƯỚC phản hồi API — nên đánh dấu rel vào
// `scanDangDoiTen` trước khi gọi, handler xoá thấy dấu này thì không gỡ item.
const scanDangDoiTen = new Set();

function batDauSuaTen(item, li, nameEl) {
  if (li.querySelector(".rename-input")) return; // dang sua roi
  const o = document.createElement("input");
  o.type = "text";
  o.className = "rename-input";
  o.value = item.file.name;
  o.setAttribute("aria-label", "Tên file mới");
  let xong = false;
  const huy = () => { if (!xong) { xong = true; renderFiles(); } };
  o.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); if (!xong) { xong = true; void ketThucSuaTen(item, o.value); } }
    else if (e.key === "Escape") { e.preventDefault(); huy(); }
  });
  o.addEventListener("blur", huy); // bấm ra ngoài = huỷ, không tự lưu (tránh sửa nhầm mà không hay)
  nameEl.replaceWith(o);
  o.focus();
  // Bôi đen phần tên, chừa đuôi file — đuôi gần như không bao giờ cần sửa.
  const cham = item.file.name.lastIndexOf(".");
  o.setSelectionRange(0, cham > 0 ? cham : item.file.name.length);
}

async function ketThucSuaTen(item, tenNhap) {
  const ten = String(tenNhap || "").trim();
  if (!ten || ten === item.file.name) { renderFiles(); return; }
  // File thêm tay/ảnh điện thoại: không có gì trên đĩa để đụng, chỉ đổi tên gửi lên BE.
  if (!item.fromScan || !item.rel) {
    item.file = { name: ten, type: item.file.type };
    renderFiles();
    capNhatTenTrenPreview(item);
    saveSession();
    return;
  }
  if (!scanAgentHelpers?.renameFile) {
    setStatus("Chưa kết nối được máy quét nên chưa đổi tên file trên đĩa được.", "err");
    renderFiles();
    return;
  }
  const relCu = item.rel;
  scanDangDoiTen.add(relCu);
  try {
    const res = await scanAgentHelpers.renameFile(relCu, ten);
    const relMoi = res?.rel || ten;
    scanDangDoiTen.add(relMoi); // chan luon event `file.added` cua chinh minh
    item.rel = relMoi;
    item.file = { name: String(relMoi).split("/").pop(), type: item.file.type };
    renderFiles();
    capNhatTenTrenPreview(item);
    saveSession();
    setStatus(`Đã đổi tên thành "${item.file.name}" (cả trên đĩa).`, "ok");
  } catch (e) {
    // Phân biệt đúng lý do để cán bộ biết phải làm gì, không nuốt thành "lỗi chung".
    const msg = e?.code === "NAME_EXISTS"
      ? `Trong thư mục quét đã có file tên "${ten}" rồi — đặt tên khác.`
      : e?.code === "BAD_NAME"
        ? "Tên không hợp lệ: phải là tên file trần và giữ đuôi .pdf."
        : `Không đổi tên được trên đĩa: ${e?.message || e}`;
    console.warn("[Popup] Đổi tên file máy quét lỗi:", relCu, e);
    setStatus(msg, "err");
    renderFiles();
  } finally {
    // Nới sau một nhịp để cặp event do chính lần đổi tên này sinh ra kịp đi qua.
    const cu = relCu, moi = item.rel;
    setTimeout(() => { scanDangDoiTen.delete(cu); scanDangDoiTen.delete(moi); }, 5000);
  }
}

// ===== Xem trước giấy tờ khi rê chuột =====
// Khung xem trước nằm TRÊN TRANG GỐC (content.js dựng) chứ không trong panel: panel chỉ rộng
// 360px, không xem nổi một tờ A4. Ở đây chỉ phát hiện hover rồi báo sang, không tự vẽ gì.
//
// Chỉ chạy ở chế độ panel nhúng (IS_EMBEDDED). Mở dạng popup toolbar thì không có "trang gốc"
// nào để vẽ lên, mà bản thân popup cũng tự đóng khi mất focus.
const PREVIEW_TRE_MS = 350; // re chuot luot qua danh sach thi khong nhay preview lien tuc
let previewHenHien = null;
let previewKeySeq = 0;
// Key của file ĐANG hiện trên khung xem trước. Theo dõi bằng KEY chứ không phải phần tử <li>:
// renderFiles() dựng lại toàn bộ danh sách nên tham chiếu <li> cũ thành rác ngay sau lần render
// kế tiếp, còn key thì sống theo item.
let previewKeyDangXem = "";
// Key file ĐANG GHIM ("" = không). Nhấn vào dòng file = ghim; content.js giữ trạng thái thật,
// đây chỉ là bản sao để tô dòng và để rê chuột không gửi lệnh đổi file vô ích.
let previewKeyGhim = "";
const previewDaGui = new Set(); // key da gui kem dataUrl -> lan sau chi gui key

function previewKeyCua(item) {
  // Khoá tạm trong bộ nhớ: saveSession() liệt kê field tường minh nên `_previewKey` không bị
  // ghi vào storage; mở lại popup thì sinh khoá mới, content.js cache lại — không sao.
  if (!item._previewKey) item._previewKey = "p" + (++previewKeySeq);
  return item._previewKey;
}

function batDauHoverPreview(item) {
  if (!IS_EMBEDDED) return;
  // Đang ghim file KHÁC → rê chuột không đổi khung (content.js cũng chặn, đây là để khỏi gửi).
  if (previewKeyGhim && item._previewKey !== previewKeyGhim) return;
  huyHenHienPreview();
  // VÀO LẠI ĐÚNG FILE ĐANG XEM → gửi NGAY, không đợi 350ms.
  // Vì sao cần: renderFiles() dựng lại toàn bộ <ul> (đổi tên, file quét mới về, đối soát...),
  // phá luôn <li> đang nằm dưới con trỏ → trình duyệt tự bắn mouseleave + mouseenter. Nếu vẫn
  // đợi 350ms thì lệnh ẩn (hẹn 300ms từ mouseleave) kịp nổ trước → khung TẮT rồi BẬT lại, kèm
  // dựng lại trình xem PDF từ đầu. Gửi ngay thì `hienPreview` bên content.js huỷ luôn lệnh ẩn
  // đang chờ, không có nhịp tắt nào cả.
  if (item._previewKey && previewKeyDangXem === item._previewKey) {
    parent.postMessage({
      type: "autofill-hcc-preview-show",
      key: item._previewKey, name: item.file.name, mime: item.file.type || "",
    }, "*");
    danhDauDongDangXem();
    return;
  }
  previewHenHien = setTimeout(() => {
    previewHenHien = null;
    void guiPreview(item, false);
  }, PREVIEW_TRE_MS);
}

// Gửi file sang content.js để hiện. Dùng chung cho rê chuột (ghim=false) và nhấn dòng (ghim=true).
async function guiPreview(item, ghim) {
  const key = previewKeyCua(item);
  // File vừa thêm bằng "+ Thêm file"/kéo-thả mới chỉ có File object, dataUrl phải đọc ra đã —
  // không đọc thì khung xem trước hiện trắng đúng lúc cán bộ cần kiểm tra nhất.
  if (!item.dataUrl && item.file instanceof Blob) {
    try { item.dataUrl = await readAsDataUrl(item.file); }
    catch (e) { console.warn("[Popup] Không đọc được file để xem trước:", e); }
  }
  const goi = { type: "autofill-hcc-preview-show", key, name: item.file.name, mime: item.file.type || "", ghim };
  if (!previewDaGui.has(key)) {
    goi.dataUrl = item.dataUrl || "";
    if (item.dataUrl) previewDaGui.add(key);
  }
  parent.postMessage(goi, "*");
  previewKeyDangXem = key;
  if (ghim) previewKeyGhim = key;
  danhDauDongDangXem();
}

// Nhấn vào dòng file → GHIM khung xem trước. Nhấn dòng khác khi đang ghim → chuyển ghim sang đó.
function ghimPreview(item) {
  if (!IS_EMBEDDED) return;
  huyHenHienPreview();
  void guiPreview(item, true);
}

// Xin content.js đóng hẳn (bỏ ghim). Nó báo lại "preview-hidden" → mới bỏ tô dòng.
function xinDongPreview() {
  if (!IS_EMBEDDED || !previewKeyDangXem) return;
  huyHenHienPreview();
  parent.postMessage({ type: "autofill-hcc-preview-close" }, "*");
}

// Sửa tên file trong lúc khung xem trước đang hiện chính file đó → đẩy tên mới sang ngay.
// Không gửi kèm dataUrl: nội dung không đổi, content.js đã cache rồi (xem preview-show ở đó).
function capNhatTenTrenPreview(item) {
  if (!IS_EMBEDDED || !item._previewKey || previewKeyDangXem !== item._previewKey) return;
  parent.postMessage({
    type: "autofill-hcc-preview-show",
    key: item._previewKey, name: item.file.name, mime: item.file.type || "",
  }, "*");
}

function huyHenHienPreview() {
  if (previewHenHien) { clearTimeout(previewHenHien); previewHenHien = null; }
}

// Tô sáng đúng dòng đang hiện trên khung xem trước. Gọi lại sau mỗi renderFiles() vì danh sách
// được dựng lại từ đầu, class cũ mất theo.
function danhDauDongDangXem() {
  if (!fileList) return;
  fileList.querySelectorAll("li.dang-xem, li.dang-ghim")
    .forEach((li) => li.classList.remove("dang-xem", "dang-ghim"));
  if (!previewKeyDangXem) return;
  const i = files.findIndex((it) => it._previewKey === previewKeyDangXem);
  const li = i >= 0 ? fileList.children[i] : null;
  li?.classList.add("dang-xem");
  if (li && previewKeyGhim === previewKeyDangXem) li.classList.add("dang-ghim");
}

function ketThucHoverPreview() {
  if (!IS_EMBEDDED) return;
  huyHenHienPreview();
  // Chỉ XIN ẩn — content.js mới là bên quyết định, vì nó biết con trỏ có đang ở trên khung
  // xem trước hay không (rê từ dòng file sang khung thì phải giữ nguyên để còn cuộn xem).
  // Cũng vì thế KHÔNG bỏ tô sáng ở đây: rê chuột sang khung để cuộn thì khung vẫn đang hiện
  // file đó, bỏ tô là mất luôn thông tin "đang xem file nào". Đợi content.js báo đã tắt hẳn.
  parent.postMessage({ type: "autofill-hcc-preview-hide" }, "*");
}

function renderFiles() {
  const roles = effectiveRoles();
  const agent = isAgentMode();
  const attach = isAttachMode();
  fileList.innerHTML = "";
  files.forEach((item, i) => {
    const li = document.createElement("li");
    li.addEventListener("mouseenter", () => batDauHoverPreview(item));
    li.addEventListener("mouseleave", ketThucHoverPreview);
    li.addEventListener("click", (e) => {
      // Nút sửa tên / xoá, ô chọn vai trò, ô nhập tên có việc riêng — bấm vào chúng không ghim.
      if (e.target.closest("button, select, input, a, label")) return;
      ghimPreview(item);
    });
    const name = document.createElement("span");
    name.className = "fname";
    // Chỉ còn MỘT loại cảnh báo: nội dung file trên đĩa đã đổi so với bản đang
    // kẹp (reconcileScanAgentFiles). Nhãn "Đã xoá" đã bỏ — file biến mất khỏi
    // thư mục quét là chuyện bình thường sau khi nộp xong, cảnh báo chỉ gây nhiễu.
    // `canhBaoScan === "xoa"` còn sót trong session cũ sẽ rơi xuống nhánh else,
    // hiện tên trơn — không cần dọn dữ liệu cũ.
    if (item.canhBaoScan === "capNhat") {
      name.textContent = `Cập nhật — ${item.file.name}`;
      name.classList.add("fname-capnhat");
      name.title = "Nội dung file trên đĩa đã đổi — đã tự lấy lại bản mới nhất.";
    } else {
      name.textContent = item.file.name;
      name.title = item.file.name;
    }
    if (item._justAdded) {
      // Vừa kéo-thả vào khung xong — flash ngắn để cán bộ thấy rõ đã "vào khung"
      // thật, không phải thả hụt ra ngoài. Tự gỡ cờ + class sau khi hiệu ứng chạy
      // xong, không gọi lại renderFiles() (đỡ vẽ lại toàn bộ danh sách chỉ vì việc này).
      name.classList.add("fname-just-added");
      delete item._justAdded;
      setTimeout(() => name.classList.remove("fname-just-added"), 1500);
    }
    li.append(name);
    if (item.fromPhone) {
      const badge = document.createElement("span");
      badge.className = "from-phone";
      badge.textContent = "📱";
      badge.title = "Ảnh tải từ điện thoại";
      li.append(badge);
    }
    if (item.fromWallet) {
      const badge = document.createElement("span");
      badge.className = "from-wallet";
      badge.textContent = "📂";
      badge.title = "Giấy tờ đã ký số lấy từ Ví cá nhân trên Cổng DVC — khi đính kèm trợ lý bấm Chọn trên cổng";
      li.append(badge);
    }
    if (item.fromScan) {
      const badge = document.createElement("span");
      badge.className = "from-scan";
      badge.textContent = "🖨️";
      badge.title = "File tự về từ máy quét";
      li.append(badge);
    }
    // Nút sửa tên. File máy quét chỉ hiện khi agent CÓ khả năng "rename" — agent
    // bản cũ chưa có endpoint thì ẩn hẳn, đỡ để cán bộ bấm rồi mới ăn 404.
    // File thêm tay/ảnh điện thoại không có file trên đĩa để đụng tới nên luôn sửa được.
    if (!item.fromScan || scanAgentCaps.includes("rename")) {
      const edit = document.createElement("button");
      edit.type = "button";
      edit.className = "rename";
      edit.textContent = "✎";
      edit.title = item.fromScan
        ? "Sửa tên file (đổi luôn tên trên đĩa trong thư mục quét)"
        : "Sửa tên file";
      edit.addEventListener("click", () => batDauSuaTen(item, li, name));
      li.append(edit);
    }
    // Agent: không hiện dropdown role (BE tự suy luận).
    if (!agent && !attach) {
      const sel = document.createElement("select");
      for (const r of roles) {
        const o = document.createElement("option");
        o.value = r.value;
        o.textContent = r.label;
        if (r.value === item.role) o.selected = true;
        sel.appendChild(o);
      }
      sel.addEventListener("change", () => {
        item.role = sel.value;
      });
      li.append(sel);
    }
    const rm = document.createElement("button");
    rm.className = "rm";
    rm.textContent = "×";
    rm.addEventListener("click", () => {
      ghiNhanDaGo(item); // gỡ là một QUYẾT ĐỊNH — đừng tự pin lại ở lượt gom sau
      files.splice(i, 1);
      renderFiles();
      refreshAttachStepUI();
      saveSession();
    });
    li.append(rm);
    fileList.appendChild(li);
  });
  danhDauDongDangXem(); // danh sach vua dung lai -> to sang lai dong dang xem
}

function refreshAttachStepUI() {
  refreshWalletPickUI();
  // Cập nhật trạng thái nút ủy quyền theo số file (chạy cả khi thêm/bớt file, trước early-return).
  if (proxyFillBtn) {
    proxyFillBtn.hidden = !isBacNinhAuthorizedPersonProcedure();
    proxyFillBtn.disabled = !files.length || !!window.__AUTOFILL_HCC_POPUP_BUSY__;
  }
  if (agencyFillBtn) {
    // KHÔNG phụ thuộc số tệp: bước 01 diễn ra TRƯỚC khi chọn giấy tờ.
    agencyFillBtn.hidden = !currentAgencyFillPlan();
    agencyFillBtn.disabled = !!window.__AUTOFILL_HCC_POPUP_BUSY__;
  }
  if (!attachStepBtn) return;
  const cfg = currentConfig();
  // Không bắt buộc process bước 2 trước: chỉ cần thủ tục có bước đính kèm + đã chọn file.
  // ĐKKD đã gộp đính kèm vào nút "Quét nhập thông tin và đính kèm" → ẩn nút đính kèm riêng.
  // Thủ tục fillWithAttach cũng vậy: nút quét điền xong tự đính kèm (xem attachAfterFill).
  attachStepBtn.hidden = !cfg.hasAttachmentStep || isAttachMode() || !!currentBusinessPages().length ||
    !!cfg.fillWithAttach;
  attachStepBtn.disabled = !cfg.hasAttachmentStep || !files.length || window.__AUTOFILL_HCC_POPUP_BUSY__;
  if (fillAttachBtn) {
    fillAttachBtn.hidden = !fillAttachAvailable();
    // Tờ khai đã nhập (bản DVCQG) thay cho giấy cần quét: điền được cả khi chưa chọn tệp, đính kèm thì bỏ qua.
    fillAttachBtn.disabled = (!files.length && !toKhaiHkdReady(cfg)) || !!window.__AUTOFILL_HCC_POPUP_BUSY__;
  }
}

// ===== "Điền biểu mẫu và đính kèm hồ sơ" — trang nộp hồ sơ mới của Cổng DVC quốc gia =====
// Trang SurveyJS có form, bảng Thành phần hồ sơ và hình thức nhận kết quả cùng MỘT trang → điền
// xong đính kèm luôn được, không chờ chuyển bước. Cổng khác (wizard) đính kèm ở trang sau nên nút
// chỉ hiện khi CHÍNH trang đang mở là form mới — cùng mã thủ tục có thể còn chạy trên cổng cũ.
let pageFormKind = "";
let fillAttachRequested = false;

function fillAttachAvailable() {
  const cfg = currentConfig();
  return pageFormKind === "surveyjs" && !!cfg.hasAttachmentStep && !cfg.fillWithAttach &&
    !isAttachMode() && !currentBusinessPages().length;
}

// Hỏi THẲNG một lần, không thử lại / tiêm lại script như sendToContent: hỏi định kỳ mà gặp trang
// không có content script (trang chrome://, tab đang tải) thì im lặng chờ nhịp sau.
async function probeFormKind() {
  if (!currentConfig().hasAttachmentStep) return;
  const tabId = await getTargetTabId();
  if (!tabId) return;
  const kind = await new Promise((resolve) => {
    try {
      chrome.tabs.sendMessage(tabId, { action: "getFormKind" }, (res) => {
        void chrome.runtime.lastError;
        resolve(typeof res?.formKind === "string" ? res.formKind : pageFormKind);
      });
    } catch (_) { resolve(pageFormKind); }
  });
  if (kind !== pageFormKind) {
    pageFormKind = kind;
    refreshAttachStepUI();
  }
}
setInterval(() => { void probeFormKind(); }, 2500);

// ===== Hàng "← Quay lại" | "Bước tiếp theo": bấm nút chuyển bước của wizard cổng (giống trợ lý "quay lại bước trước") =====
// Gửi THẲNG một lần (không thử lại / tiêm lại như sendToContent): frame có nút trả lời, không frame nào có thì im lặng
// → ẩn cả hàng. Content tự chặn bấm hai lần liền (đi / lùi 2 bước), chặn form submit tải lại trang khi quay lại, và chỉ
// bấm nút đúng chữ đi tiếp (không bao giờ bấm Gửi / Nộp hồ sơ).
const portalNavBar = document.getElementById("portalNavBar");
const portalBackBtn = document.getElementById("portalBackBtn");
const portalNextBtn = document.getElementById("portalNextBtn");
let portalNav = null; // { back: {found, disabled}, next: {found, disabled} } của lần hỏi gần nhất
let portalNavPressing = false;

async function askPortalNav(action) {
  const tabId = await getTargetTabId();
  if (!tabId) return null;
  return new Promise((resolve) => {
    try {
      chrome.tabs.sendMessage(tabId, { action }, (res) => {
        void chrome.runtime.lastError;
        resolve(res && typeof res === "object" ? res : null);
      });
    } catch (_) { resolve(null); }
  });
}

function portalNavUsable(side) {
  return !!(portalNav?.[side]?.found && !portalNav[side].disabled);
}

function refreshPortalNavUI() {
  if (!portalNavBar) return;
  portalNavBar.hidden = !(portalNav?.back?.found || portalNav?.next?.found);
  const busy = !!window.__AUTOFILL_HCC_POPUP_BUSY__ || portalNavPressing;
  portalBackBtn.disabled = busy || !portalNavUsable("back");
  portalNextBtn.disabled = busy || !portalNavUsable("next");
}

async function probePortalNav() {
  if (!portalNavBar) return;
  const res = await askPortalNav("findPortalNav");
  portalNav = res?.ok ? res : null;
  refreshPortalNavUI();
}
setInterval(() => { void probePortalNav(); }, 2500);
void probePortalNav();

async function pressPortalNav(goBack) {
  if (window.__AUTOFILL_HCC_POPUP_BUSY__) {
    setStatus("Đang xử lý — chờ xong rồi hãy chuyển bước.", "info");
    return;
  }
  const name = goBack ? "Quay lại" : "Bước tiếp theo";
  portalNavPressing = true;
  refreshPortalNavUI();
  try {
    const res = await askPortalNav(goBack ? "clickPortalBack" : "clickPortalNext");
    const side = res?.[goBack ? "back" : "next"];
    if (res?.clicked) {
      setStatus(goBack
        ? "Đã quay lại bước trước trên cổng. Nếu tờ khai bị trống, bấm “Quét và nhập dữ liệu” để điền lại."
        : "Đã bấm Bước tiếp theo trên cổng. Nếu trang chưa chuyển bước, xem thông báo của cổng trên trang.", "ok");
    } else if (side?.found && side.disabled) {
      setStatus(`Nút ${name} của cổng đang bị khoá — chờ trang xử lý xong rồi thử lại.`, "warn");
    } else {
      setStatus(`Không thấy nút ${name} của cổng trên trang này.`, "err");
    }
  } finally {
    // Chờ cổng vẽ xong bước mới rồi mới hỏi lại (bước đầu không còn Quay lại, bước cuối không còn Bước tiếp theo).
    setTimeout(() => {
      portalNavPressing = false;
      void probePortalNav();
    }, 1200);
  }
}

if (portalBackBtn) portalBackBtn.addEventListener("click", () => { void pressPortalNav(true); });
if (portalNextBtn) portalNextBtn.addEventListener("click", () => { void pressPortalNav(false); });

if (fillAttachBtn) {
  fillAttachBtn.addEventListener("click", async () => {
    if (window.__AUTOFILL_HCC_POPUP_BUSY__ || ocrBtn.disabled) return;
    // Hỏi đồng ý ở ĐÂY trước: nút quét bên dưới cũng hỏi, nhưng đồng ý xong nó tự bấm lại CHÍNH
    // nó (không phải nút này) → cờ đính kèm sau khi điền sẽ mất.
    if (!(await requireConsent(fillAttachBtn))) return;
    fillAttachRequested = true;
    ocrBtn.click(); // cùng một đường quét–điền với nút "Quét và nhập dữ liệu", xong thì đính luôn
  });
}

// Mở/đóng khối chi tiết giấy tờ + báo lại chiều cao để panel (iframe) co giãn theo.
function setUploadHintOpen(open) {
  if (!uploadHintBox || !uploadHintToggle) return;
  uploadHintBox.hidden = !open;
  uploadHintToggle.setAttribute("aria-expanded", open ? "true" : "false");
  postPanelHeight();
}
if (uploadHintToggle) {
  uploadHintToggle.addEventListener("click", () => {
    setUploadHintOpen(uploadHintToggle.getAttribute("aria-expanded") !== "true");
  });
}
if (uploadHintClose) {
  uploadHintClose.addEventListener("click", () => setUploadHintOpen(false));
}

function applyFormUI() {
  const cfg = currentConfig();
  const showDangKy = !!cfg.useDangKyBy;
  dangKyBySelect.style.display = showDangKy ? "" : "none";
  if (dangKyByLabel) dangKyByLabel.style.display = showDangKy ? "" : "none";

  const showMode = !!cfg.useRequestMode;
  requestModeSelect.style.display = showMode ? "" : "none";
  if (requestModeLabel) requestModeLabel.style.display = showMode ? "" : "none";

  // Mô tả giấy tờ cần tải lên: mặc định THU GỌN (chỉ 1 dòng trigger), bấm mới mở.
  // Đổi thủ tục → luôn reset về đóng để không mang khối chi tiết dài từ thủ tục trước sang.
  if (uploadHintEl) uploadHintEl.textContent = cfg.uploadHint || "";
  if (uploadHintToggle) uploadHintToggle.hidden = !cfg.uploadHint;
  setUploadHintOpen(false);
  if (giayDeNghiHkdBtn) giayDeNghiHkdBtn.hidden = !TO_KHAI_HKD_KEYS.has(cfg.key);
  void renderToKhaiHkdNote();
  if (uploadLabel) {
    uploadLabel.textContent = isAttachMode() ? "+ Thêm tệp đính kèm" : "+ Thêm file ảnh/PDF/DOCX";
  }
  renderBusinessPages();
  if (fileInput) {
    fileInput.accept = isAttachMode()
      ? ".pdf,.jpg,.jpeg,.png,.xml,.mp3,.mp4,.wav,.mov,.docx,audio/*,video/*,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
      : "image/*,application/pdf,.docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document";
  }
  // ĐKKD gộp quét + đính kèm vào 1 nút "Quét nhập thông tin và đính kèm" → ẩn nút "Quét và nhập dữ liệu".
  const isBusiness = !!currentBusinessPages().length;
  if (ocrBtn) {
    ocrBtn.hidden = isBusiness;
    refreshOcrButtonLabel();
  }
  // Nút gộp (quét cả 8 trang + tự đính kèm) chỉ hiện cho thủ tục đăng ký kinh doanh.
  if (fillAllBtn) fillAllBtn.hidden = !isBusiness;
  // Nút "Điền thông tin người ủy quyền" chỉ hiện cho thủ tục Bắc Ninh có khối ủy quyền.
  if (proxyFillBtn) {
    proxyFillBtn.hidden = !isBacNinhAuthorizedPersonProcedure();
    proxyFillBtn.disabled = !files.length || !!window.__AUTOFILL_HCC_POPUP_BUSY__;
  }
  // Nút "Chọn cơ quan thực hiện" hiện cho thủ tục có agencyFillPlan (liên thông khai sinh).
  // KHÔNG khoá theo số tệp: bước 01 diễn ra trước khi cán bộ chọn giấy tờ.
  if (agencyFillBtn) {
    agencyFillBtn.hidden = !currentAgencyFillPlan();
    agencyFillBtn.disabled = !!window.__AUTOFILL_HCC_POPUP_BUSY__;
  }
  // Ô tick "tách hồ sơ" hiện cho MỌI thủ tục split-eligible, gồm cả case local (chứng thực chữ ký
  // người dịch CTV): tick = đa tab (mỗi file 1 hồ sơ), bỏ tick = 1 tab (gộp vào 1 hồ sơ) — giống
  // chứng thực bản sao/chữ ký.
  if (splitModeRow) {
    splitModeRow.style.display = isSplitEligibleProcedure() ? "" : "none";
  }
  if (!currentConfig().hasAttachmentStep) {
    lastProcessSession = null;
  } else if (lastProcessSession?.procedure !== currentConfig().key) {
    lastProcessSession = null;
  }

  if (!isAgentMode()) {
    // Role hợp lệ theo chế độ hiện tại (self → chỉ requester).
    const validRoles = new Set(effectiveRoles().map((r) => r.value));
    for (const it of files) {
      if (isAttachMode()) it.role = "attachment";
      else if (!validRoles.has(it.role)) it.role = effectiveRoles()[0]?.value;
    }
  } else {
    for (const it of files) it.role = "doc";
  }
  renderFiles();
  refreshAttachStepUI();
}

// Nút "Chọn cơ quan thực hiện" (bước 01 liên thông khai sinh). Không đọc giấy tờ, không gọi BE:
// kế hoạch đã nằm sẵn trong registry, chỉ thay {province}/{ward} bằng địa bàn đang chọn rồi nhờ
// content điền. Cố ý KHÔNG tự bấm "Chuyển bước tiếp theo" — cán bộ rà lại cơ quan rồi tự bấm.
function resolveAgencyPlan(plan) {
  const subs = { "{province}": currentLocation.province || "", "{ward}": currentLocation.ward || "" };
  const sub = (v) => {
    if (typeof v === "string") return Object.prototype.hasOwnProperty.call(subs, v) ? subs[v] : v;
    if (v && typeof v === "object") {
      return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, sub(x)]));
    }
    return v;
  };
  return plan.map((step) => Object.fromEntries(Object.entries(step).map(([k, v]) => [k, sub(v)])));
}

if (agencyFillBtn) {
  agencyFillBtn.addEventListener("click", async () => {
    if (window.__AUTOFILL_HCC_POPUP_BUSY__) return;
    const plan = currentAgencyFillPlan();
    if (!plan) return;
    // Thiếu địa bàn thì chặn NGAY: gửi đi là ô Tỉnh/Xã bị bỏ trống giữa chừng, cán bộ phải dọn
    // lại chữ lọc còn sót trong ô.
    if (!locationIsComplete()) {
      setStatus("Chọn Tỉnh/Thành và Phường/Xã ở mục Địa bàn trước đã.", "err");
      return;
    }
    window.__AUTOFILL_HCC_POPUP_BUSY__ = true;
    agencyFillBtn.disabled = true;
    try {
      setStatus("Đang chọn cơ quan thực hiện...", "info");
      const res = await sendToContent({ action: "fillAgencyByPlan", fields: resolveAgencyPlan(plan) });
      if (res?.error) throw new Error(res.error);
      if (!res?.ok) throw new Error("Trang chưa sẵn sàng — mở đúng bước Chọn cơ quan thực hiện rồi thử lại.");
      const sot = (res.notFound || []).length;
      setStatus(
        `Đã chọn cơ quan (${res.filled} mục)${sot ? ` — còn ${sot} mục cần chọn tay` : ""}. `
        + "Cán bộ rà lại rồi bấm Chuyển bước tiếp theo.",
        sot ? "info" : "ok",
      );
    } catch (e) {
      setStatus(e.message || "Không chọn được cơ quan thực hiện.", "err");
    } finally {
      window.__AUTOFILL_HCC_POPUP_BUSY__ = false;
      agencyFillBtn.disabled = false;
    }
  });
}

// Nút "Điền thông tin người ủy quyền" (Bắc Ninh): đọc file bằng purpose=authorized_person rồi
// gửi content điền khối "Thông tin trong trường hợp được ủy quyền" trên cổng.
if (proxyFillBtn) {
  proxyFillBtn.addEventListener("click", async () => {
    if (window.__AUTOFILL_HCC_POPUP_BUSY__) return;
    const authorizedConfig = currentBacNinhAuthorizedPersonConfig();
    if (!authorizedConfig) return;
    if (!(await requireConsent(proxyFillBtn))) return;
    window.__AUTOFILL_HCC_POPUP_BUSY__ = true;
    proxyFillBtn.disabled = true;
    try {
      await ensureSelectedFilesLoaded();
      const payloadFiles = buildPayloadFiles();
      if (!payloadFiles.length) throw new Error(authorizedConfig.missingFilesMessage);
      setStatus(`Đang đọc thông tin ${authorizedConfig.sourceLabel}...`, "info");
      const cfg = currentConfig();
      const res = await api.process({
        procedure: cfg.key,
        options: { purpose: "authorized_person" },
        files: payloadFiles,
      });
      if (!Array.isArray(res.fields) || !res.fields.length) {
        const specific = (Array.isArray(res.errors) ? res.errors : []).find((message) =>
          /ủy quyền|uy quyen/i.test(String(message || ""))
        );
        throw new Error(specific || `Không trích xuất được thông tin ${authorizedConfig.sourceLabel} từ hồ sơ.`);
      }
      const fillRes = await sendToContent({
        action: "fillBacNinhAuthorizedPerson",
        procedure: cfg.key,
        // BE đọc được loại bên ủy quyền (doanh nghiệp / tổ chức / cá nhân) thì chọn đúng loại đó.
        subjectOption: res.authorizedSubject || authorizedConfig.subjectOption,
        fields: res.fields,
      });
      if (fillRes?.error) throw new Error(fillRes.error);
      setStatus(`Đã điền ${fillRes?.filled || res.fields.length} trường thông tin ${authorizedConfig.sourceLabel}.`, "ok");
    } catch (e) {
      console.warn("[AutoFill-BN] Điền thông tin người ủy quyền lỗi:", e);
      setStatus(e?.message || String(e), "err");
    } finally {
      window.__AUTOFILL_HCC_POPUP_BUSY__ = false;
      refreshAttachStepUI();
      if (proxyFillBtn) proxyFillBtn.disabled = !files.length;
    }
  });
}

procedureSelect.addEventListener("change", () => { void selectProcedure(procedureSelect.value); });
// Trigger giống ô select → bấm mở/đóng dropdown.
if (procedureTrigger) procedureTrigger.addEventListener("click", toggleProcedureDropdown);
// Bấm ra ngoài combobox → đóng dropdown.
document.addEventListener("mousedown", (e) => {
  if (isProcedureDropdownOpen() && procedureCombo && !procedureCombo.contains(e.target)) {
    closeProcedureDropdown();
  }
});
if (procedureSearchInput) {
  // Combobox realtime: gõ tới đâu lọc tới đó (tối đa SEARCH_PROCEDURE_LIMIT kết quả).
  procedureSearchInput.addEventListener("input", commitProcedureSearch);
  procedureSearchInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      const first = getVisibleProcedures(procedureSearchInput.value.trim())[0];
      if (first) void selectProcedure(first.key);  // Enter → chọn kết quả đầu tiên (tự đóng)
    } else if (e.key === "Escape") {
      e.preventDefault();
      closeProcedureDropdown();
    }
  });
}
requestModeSelect.addEventListener("change", applyFormUI);
if (splitModeToggle) {
  splitModeToggle.addEventListener("change", () => {
    attachSplitMode = !!splitModeToggle.checked;
    chrome.storage.local.set({ [SPLIT_MODE_KEY]: attachSplitMode });
  });
}

async function restoreSplitMode() {
  try {
    const res = await chrome.storage.local.get(SPLIT_MODE_KEY);
    attachSplitMode = !!res[SPLIT_MODE_KEY];
  } catch (_) { attachSplitMode = false; }
  if (splitModeToggle) splitModeToggle.checked = attachSplitMode;
}

// Cài đặt "hỏi đánh giá sau khi gửi hồ sơ" — lưu THEO TÀI KHOẢN vì một máy quầy nhiều cán bộ dùng
// chung: bảng {tên đăng nhập: bật/tắt}. Tài khoản chưa có trong bảng = BẬT (giữ nguyên hành vi cũ).
// Hai khoá này PHẢI trùng chữ với settings.js — hai file đọc/ghi chéo nhau qua storage.
const RATING_ENABLED_BY_USER_KEY = "autofill_rating_enabled_by_user";
const CURRENT_USERNAME_KEY = "autofill_current_username";
let ratingEnabled = true;

async function rememberCurrentUsername(username) {
  try { await chrome.storage.local.set({ [CURRENT_USERNAME_KEY]: String(username || "") }); }
  catch (_) { /* không chặn đăng nhập */ }
  await restoreRatingEnabled();
}

async function restoreRatingEnabled() {
  try {
    const store = await chrome.storage.local.get([RATING_ENABLED_BY_USER_KEY, CURRENT_USERNAME_KEY]);
    ratingEnabled = ratingEnabledFor(store?.[RATING_ENABLED_BY_USER_KEY], store?.[CURRENT_USERNAME_KEY]);
  } catch (_) { ratingEnabled = true; }
}

/** Chỉ tắt khi tài khoản này được ghi rõ là false — thiếu bảng/thiếu tên = bật. */
function ratingEnabledFor(map, username) {
  const name = String(username || "").trim();
  if (!name || !map || typeof map !== "object") return true;
  return map[name] !== false;
}

// Đọc cài đặt "tách giấy tờ trong file" từ storage (do settings.html ghi). Không có ô tick ở popup.
async function restoreSplitDocumentsSetting() {
  try {
    const result = await chrome.storage.local.get([SPLIT_DOCUMENTS_SETTING_KEY, SUBMITTER_OWNER_MODE_KEY, ESTATE_SPLIT_ATTACH_KEY, SCAN_RECENT_SUGGEST_KEY]);
    attachSplitDocuments = result[SPLIT_DOCUMENTS_SETTING_KEY] === true;
    scanRecentSuggestEnabled = result[SCAN_RECENT_SUGGEST_KEY] !== false;
    submitterOwnerMode = result[SUBMITTER_OWNER_MODE_KEY] === true;
    estateSplitAttachments = result[ESTATE_SPLIT_ATTACH_KEY] === true;
  } catch (_) { attachSplitDocuments = false; submitterOwnerMode = false; estateSplitAttachments = false; }
  await restoreRatingEnabled();
}
// settings.html bật/tắt → đồng bộ ngay vào popup đang mở (không cần mở lại popup).
chrome.storage.onChanged.addListener((changes, areaName) => {
  if (areaName !== "local") return;
  if (changes[SPLIT_DOCUMENTS_SETTING_KEY]) attachSplitDocuments = changes[SPLIT_DOCUMENTS_SETTING_KEY].newValue === true;
  if (changes[SUBMITTER_OWNER_MODE_KEY]) submitterOwnerMode = changes[SUBMITTER_OWNER_MODE_KEY].newValue === true;
  if (changes[ESTATE_SPLIT_ATTACH_KEY]) estateSplitAttachments = changes[ESTATE_SPLIT_ATTACH_KEY].newValue === true;
  if (changes[SCAN_RECENT_SUGGEST_KEY]) {
    scanRecentSuggestEnabled = changes[SCAN_RECENT_SUGGEST_KEY].newValue !== false;
    scanRecentAttempted = false;
    if (scanRecentSuggestEnabled) void attemptScanRecentSuggest();
    else { scanRecentPending = []; renderScanRecentList(); }
  }
  // Tắt ở tab Cài đặt phải ăn ngay vào bảng đang mở, không bắt đóng/mở lại trợ lý.
  if (changes[RATING_ENABLED_BY_USER_KEY] || changes[CURRENT_USERNAME_KEY]) void restoreRatingEnabled();
});

// Ảnh HEIC (mặc định camera iPhone): cổng DVC từ chối ("…tệp đúng định dạng!") và Chrome không giải mã được
// → nhờ BE đổi sang JPG NGAY khi thêm, để quét lẫn đính kèm đều dùng bản JPG. Đổi lỗi thì giữ tệp gốc.
function isHeicFile(f) {
  return /\.(heic|heif)$/i.test(f?.name || "") || /^image\/hei[cf]/i.test(f?.type || "");
}

async function convertHeicFiles(list) {
  const out = [];
  let failed = 0;
  for (const f of list) {
    if (!isHeicFile(f)) { out.push(f); continue; }
    try {
      const blob = await api.convertHeic(f);
      const name = `${String(f.name || "anh").replace(/\.(heic|heif)$/i, "")}.jpg`;
      out.push(new File([blob], name, { type: "image/jpeg", lastModified: Date.now() }));
    } catch (e) {
      console.warn("[Popup] Không đổi được HEIC sang JPG:", f.name, e);
      failed++;
      out.push(f);
    }
  }
  if (failed) {
    setStatus(`${failed} ảnh HEIC chưa đổi được sang JPG — cổng có thể không nhận, nên chụp lại dạng JPG.`, "warn");
  }
  return out;
}

fileInput.addEventListener("change", async () => {
  const picked = Array.from(fileInput.files);
  fileInput.value = "";
  for (const f of await convertHeicFiles(picked)) files.push({ file: f, role: defaultRoleFor(f) });
  renderFiles();
  refreshAttachStepUI();
  saveSession();
});

// Kéo-thả file từ NGOÀI vào TOÀN BỘ nội dung popup — lối vào thủ công SONG
// SONG với nút "+ Thêm file" ở trên. ĐỘC LẬP với luồng nhận file máy quét
// (handleScanAgentFile phía dưới) — không liên quan, không phụ thuộc nhau.
//
// Nghe trên document CỦA CHÍNH popup.html (dù chạy độc lập hay nhúng trong
// iframe panel nổi) — vẫn là "ở extension", KHÔNG đụng gì tới trang gốc. Xem
// content.js (wireExternalFileDrop): tầng đó CHỈ nghe trên chính
// #autofill-hcc-panel (không nghe trên document trang gốc, cùng lý do) — lo
// phần diện tích thật sự thuộc trang gốc (header, viền quanh iframe); phần
// còn lại (toàn bộ nội dung bên trong iframe) do khối này lo, và khi rơi
// đúng vào #autofill-hcc-panel (ngoài iframe) thì content.js postMessage
// file sang đây (mục dưới) thay vì tự thêm được — file[] chỉ có ở đây.
function isFileDrag(e) {
  const types = e.dataTransfer?.types;
  return !!types && Array.from(types).includes("Files");
}

// Thêm file kéo-thả/nhận qua postMessage vào files[] — dùng chung cho cả 2 đường.
async function addDroppedFiles(fileListLike) {
  const dropped = Array.from(fileListLike || []);
  console.log("[Popup][DnD] addDroppedFiles nhận", dropped.length, "file:", dropped.map((f) => f.name));
  if (!dropped.length) return;
  const list = await convertHeicFiles(dropped);
  for (const f of list) files.push({ file: f, role: defaultRoleFor(f), _justAdded: true });
  renderFiles();
  refreshAttachStepUI();
  saveSession();
}

const dropOverlayEl = document.getElementById("dropOverlay");
if (dropOverlayEl) {
  let dragDepth = 0; // dragenter/dragleave long nhau khi re qua cac phan tu con - dem thay vi bat/tat theo 1 su kien
  // BUG ĐÃ SỬA: chỉ gỡ attribute `hidden` KHÔNG đủ để hiện — `.drop-overlay` trong popup.css có
  // sẵn `display: none` như một rule CSS thường (không gắn với [hidden]), nên gỡ `hidden` xong
  // phần tử vẫn `display:none` y nguyên, không bao giờ hiện. Phải tự set `style.display` (giống
  // hệt cách content.js làm với mask của nó).
  const showOverlay = () => {
    dropOverlayEl.hidden = false;
    dropOverlayEl.style.display = "flex";
    requestAnimationFrame(() => { dropOverlayEl.style.opacity = "1"; });
  };
  const hideOverlay = () => {
    dragDepth = 0;
    dropOverlayEl.style.opacity = "0";
    setTimeout(() => {
      if (dropOverlayEl.style.opacity === "0") { dropOverlayEl.style.display = "none"; dropOverlayEl.hidden = true; }
    }, 150);
  };
  document.addEventListener("dragenter", (e) => {
    if (!isFileDrag(e)) return;
    dragDepth++;
    showOverlay();
  });
  document.addEventListener("dragover", (e) => {
    if (isFileDrag(e)) e.preventDefault(); // bat buoc phai preventDefault thi drop moi ban ra
  });
  document.addEventListener("dragleave", (e) => {
    if (!isFileDrag(e)) return;
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) hideOverlay();
  });
  document.addEventListener("drop", (e) => {
    if (!isFileDrag(e)) return;
    e.preventDefault();
    hideOverlay();
    addDroppedFiles(e.dataTransfer?.files);
  });
}

// Panel nổi (embedded, xem content.js hàm wireExternalFileDrop): file rơi
// đúng vào #autofill-hcc-panel nhưng NGOÀI iframe (header, viền quanh) thì
// content.js postMessage file sang đây — files[] chỉ có ở popup.js, content.js
// không tự thêm được. `e.data.files` là mảng File thật (File/Blob clone được
// nguyên vẹn qua postMessage, không cần serialize).
console.log("[Popup][DnD] khởi tạo — IS_EMBEDDED:", IS_EMBEDDED, "dropOverlay:", !!dropOverlayEl);
if (IS_EMBEDDED) {
  // content.js báo khung xem trước đã tắt hẳn → bỏ tô sáng dòng file.
  window.addEventListener("message", (e) => {
    if (e.source !== window.parent || e.data?.type !== "autofill-hcc-preview-hidden") return;
    previewKeyDangXem = "";
    previewKeyGhim = "";
    danhDauDongDangXem();
  });
  // Bấm ra ngoài khung xem trước — kể cả bấm chỗ khác TRONG panel — là đóng. Trừ bấm vào một dòng
  // file: đó là ghim / chuyển ghim (xem renderFiles). Bắt ở pha capture để nút nào tự
  // stopPropagation cũng không nuốt mất.
  document.addEventListener("pointerdown", (e) => {
    if (!previewKeyDangXem || e.target.closest?.(".file-list li")) return;
    xinDongPreview();
  }, true);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") xinDongPreview();
  });
  // Con trỏ TRONG panel nhưng ngoài dòng file → báo content.js: bằng chứng đã rời khung xem tạm (khi
  // con trỏ nằm trên khung, panel không nhận được mousemove nào). Xem choChuotRoiDi bên content.js.
  let lucBaoChuotORaNgoai = 0;
  document.addEventListener("mousemove", (e) => {
    if (!previewKeyDangXem || previewKeyGhim || e.target.closest?.(".file-list li")) return;
    const gio = Date.now();
    if (gio - lucBaoChuotORaNgoai < 150) return; // mousemove bắn liên tục — gom bớt
    lucBaoChuotORaNgoai = gio;
    parent.postMessage({ type: "autofill-hcc-preview-chuot-o-panel" }, "*");
  }, { capture: true, passive: true });
  // content.js hỏi trước khi hiện hộp xác nhận "Cập nhật": panel có đang xử lý dở không. Cờ bận và bộ đếm
  // request chỉ sống trong iframe này, trang gốc không đọc được.
  window.addEventListener("message", (e) => {
    if (e.source !== window.parent || e.data?.type !== "autofill-hcc-hoi-ban") return;
    const ban = !!window.__AUTOFILL_HCC_POPUP_BUSY__
      || (window.HccTrangThai?.soRequestDangChay?.() || 0) > 0;
    parent.postMessage({ type: "autofill-hcc-tra-loi-ban", ban }, "*");
  });
  console.log("[Popup][DnD] đã gắn listener message (chờ content.js gửi autofill-hcc-drop-files).");
  window.addEventListener("message", (e) => {
    if (e.source !== window.parent) return; // khong phai tu trang cha (content.js) - bo qua
    if (e.data?.type !== "autofill-hcc-drop-files") return; // message khac (resize, page-changed...) khong phai viec o day
    console.log("[Popup][DnD] nhận message autofill-hcc-drop-files từ parent:", e.data);
    addDroppedFiles(e.data.files);
  });
}

function readAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result);
    r.onerror = () => reject(r.error);
    r.readAsDataURL(file);
  });
}

// Hash toàn vẹn nội dung file (hex) — dùng để đối soát file kéo về từ máy
// quét với đúng nội dung đang nằm thật trên đĩa (xem reconcileScanAgentFiles).
async function sha256Hex(blob) {
  const buf = await blob.arrayBuffer();
  const digest = await crypto.subtle.digest("SHA-256", buf);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// ===== Thêm ảnh từ điện thoại qua QR =====
// Phiên upload BE chỉ là CẦU NỐI: ảnh điện thoại được kéo về files[] y như ảnh chọn tay,
// rồi "Quét và nhập"/"Đính kèm" chạy như thường (không đụng /process).
const phoneUploadBtn = document.getElementById("phoneUploadBtn");
const qrCard = document.getElementById("qrCard");
let phoneUploadSid = null;
let phoneUploadQr = "";
let phoneUploadWs = null;
let phoneReconcile = null;     // poll ĐỐI SOÁT: LUÔN chạy làm lưới an toàn (kể cả khi WS không kết nối/miss event)
let phone404 = 0;              // đếm 404 liên tiếp → chỉ đóng khi phiên THẬT SỰ hết hạn (không phải chớp mạng)
const pulledFids = new Set();  // fid đã kéo về files[] → chống trùng (WS và poll dùng chung)
const pullingFids = new Set(); // fid ĐANG kéo dở — thả ra khi xong/hỏng để còn thử lại

function stopPhoneUploadChannel() {
  if (phoneUploadWs) {
    try { phoneUploadWs.onclose = null; phoneUploadWs.onmessage = null; phoneUploadWs.onerror = null; phoneUploadWs.close(); } catch (_) { }
    phoneUploadWs = null;
  }
  if (phoneReconcile) { clearInterval(phoneReconcile); phoneReconcile = null; }
}

// Phiên QR sống THEO TAB qua các lần panel dựng lại (trang cổng chuyển bước/tải lại). Trước đây chỉ
// nằm trong bộ nhớ panel: dựng lại là mất mã phiên, điện thoại vẫn gửi được (máy chủ báo thành công)
// mà không còn ai kéo tệp về. `pulled` giữ cả tệp cán bộ đã bấm × để không kéo lại.
const PHONE_UPLOAD_KEY = "autofill_phone_upload_" + (EMBEDDED_TAB_ID ?? "popup");
const PHONE_UPLOAD_MAX_AGE_MS = 24 * 60 * 60 * 1000;

function savePhoneUpload() {
  if (!phoneUploadSid) return;
  try {
    void chrome.storage.local.set({
      [PHONE_UPLOAD_KEY]: { sid: phoneUploadSid, qr: phoneUploadQr, pulled: [...pulledFids], at: Date.now() },
    });
  } catch (_) { /* mất bản lưu chỉ làm mất khả năng nối lại, không hỏng luồng đang chạy */ }
}

async function restorePhoneUpload() {
  if (phoneUploadSid || !currentUser) return;
  let saved = null;
  try { saved = (await chrome.storage.local.get(PHONE_UPLOAD_KEY))?.[PHONE_UPLOAD_KEY] || null; }
  catch (_) { return; }
  if (!saved?.sid) return;
  if (Date.now() - Number(saved.at || 0) > PHONE_UPLOAD_MAX_AGE_MS) {
    try { await chrome.storage.local.remove(PHONE_UPLOAD_KEY); } catch (_) { /* ignore */ }
    return;
  }
  phoneUploadSid = saved.sid;
  phoneUploadQr = saved.qr || "";
  pulledFids.clear();
  for (const fid of saved.pulled || []) pulledFids.add(fid);
  // Tệp đã vào hồ sơ nhưng chưa kịp ghi vào `pulled` (panel dựng lại đúng giữa hai lần ghi).
  for (const it of files) if (it.phoneFid) pulledFids.add(it.phoneFid);
  if (phoneUploadQr) renderQrCard({ qr_png_base64: phoneUploadQr });
  const n = files.filter((it) => it.fromPhone).length;
  if (n) setQrStatus(`✅ Đã nhận ${n} ảnh từ điện thoại — có thể gửi tiếp hoặc bấm "Quét và nhập".`);
  subscribePhoneUpload(saved.sid);
  phoneReconcile = setInterval(reconcilePhoneOnce, 2000);
  void reconcilePhoneOnce(); // kéo ngay các tệp điện thoại gửi trong lúc panel đang dựng lại
}

function closePhoneUpload() {
  phoneUploadSid = null; // đặt null TRƯỚC để mọi guard bằng sid tự vô hiệu
  phoneUploadQr = "";
  try { void chrome.storage.local.remove(PHONE_UPLOAD_KEY); } catch (_) { /* ignore */ }
  pulledFids.clear();
  phone404 = 0;
  stopPhoneUploadChannel();
  if (qrCard) { qrCard.hidden = true; qrCard.innerHTML = ""; }
}

function setQrStatus(text) {
  const el = qrCard && qrCard.querySelector(".qr-stat");
  if (el) el.textContent = text;
}

// Kéo các fid CHƯA có về files[] (bọc như ảnh chọn tay). Tải SONG SONG cho nhanh.
// Nhận `list` từ WS (chỉ lô mới) HOẶC từ poll đối soát (toàn bộ) — pulledFids khử trùng.
async function pullPhoneFiles(list) {
  if (!phoneUploadSid) return 0;
  const sid = phoneUploadSid;
  const fresh = (list || []).filter((f) => f && f.fid && !pulledFids.has(f.fid) && !pullingFids.has(f.fid));
  // Đánh dấu ĐANG kéo (khác với ĐÃ kéo): lượt poll 2s sau không kéo trùng, nhưng nếu lượt này
  // hỏng/treo thì fid được thả ra để thử lại. Trước đây đánh dấu thẳng vào pulledFids nên tải
  // treo là file bị khoá VĨNH VIỄN, không bao giờ kéo lại và không báo gì.
  fresh.forEach((f) => pullingFids.add(f.fid));
  // Kéo TUẦN TỰ: mỗi file đi qua service worker (fetch + base64 + cắt mảnh). Kéo song song
  // nhiều tệp lớn làm SW phình bộ nhớ rồi bị Chrome giết → mất cả lô.
  const results = [];
  try {
    for (const f of fresh) {
      const res = await api.fetchUploadFileDataUrl(sid, f.fid);
      if (!res || !res.dataUrl) {
        console.warn("[AutoFill] Không kéo được tệp từ điện thoại:", f.name || f.fid);
        setQrStatus("⚠️ Đang tải tài liệu từ điện thoại chậm/lỗi — tôi thử lại…");
        continue; // để dành cho lượt poll sau
      }
      pulledFids.add(f.fid);
      results.push({ f, res });
    }
  } finally {
    fresh.forEach((f) => pullingFids.delete(f.fid));
  }
  if (phoneUploadSid !== sid) return 0; // phiên đã đổi/đóng giữa chừng → bỏ kết quả
  let added = 0;
  for (const r of results) {
    if (!r) continue;
    const type = r.res.type || r.f.type || "image/jpeg";
    files.push({
      file: { name: r.f.name || "anh-dien-thoai.jpg", type },
      role: defaultRoleFor({ type }), dataUrl: r.res.dataUrl,
      fromPhone: true, phoneFid: r.f.fid,
    });
    added++;
  }
  if (added) {
    renderFiles();
    refreshAttachStepUI();
    // Đợi hồ sơ ghi xong rồi mới ghi `pulled`: ngược lại mà panel dựng lại giữa chừng thì tệp bị
    // đánh dấu đã kéo nhưng không nằm trong hồ sơ → mất.
    await saveSession();
    if (phoneUploadSid !== sid) return added;
    savePhoneUpload();
    const n = files.filter((it) => it.fromPhone).length;
    setQrStatus(`✅ Đã nhận ${n} ảnh từ điện thoại — có thể gửi tiếp hoặc bấm "Quét và nhập".`);
  }
  return added;
}

// 1 lượt đối soát: đọc toàn bộ danh sách file của phiên, kéo cái còn thiếu.
// Lỗi CHỚP MẠNG → bỏ qua, thử lại lượt sau (KHÔNG đóng kênh). Chỉ đóng khi 404 lặp lại (hết hạn thật).
async function reconcilePhoneOnce() {
  if (!phoneUploadSid) return;
  const sid = phoneUploadSid;
  try {
    const s = await api.getUploadSession(sid);
    phone404 = 0;
    await pullPhoneFiles(s.files);
  } catch (e) {
    if (e && e.status === 404) {
      if (++phone404 >= 2 && phoneUploadSid === sid) {
        closePhoneUpload();
        setStatus("Phiên tải ảnh đã hết hạn. Bấm lại để tạo mã QR mới.", "err");
      }
    }
    // lỗi khác (timeout/chớp mạng 4G) → im lặng, lượt sau thử lại
  }
}

async function openPhoneUpload() {
  if (!currentUser) { setStatus("Bà con đăng nhập trước khi tải ảnh từ điện thoại ạ.", "err"); return; }
  try {
    closePhoneUpload();
    setStatus("Đang tạo mã QR…", "info");
    const s = await api.createUploadSession();
    phoneUploadSid = s.session_id;
    phoneUploadQr = s.qr_png_base64 || "";
    savePhoneUpload();
    renderQrCard(s);
    subscribePhoneUpload(s.session_id);                 // WS: giao tức thì (nếu proxy cho WS)
    phoneReconcile = setInterval(reconcilePhoneOnce, 2000); // lưới an toàn: LUÔN chạy, bắt cả lô WS bỏ sót
    setStatus("", "");
  } catch (e) {
    if (e.unauthorized) { await AuthStore.clearTokens(); setStatus("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", "err"); showLogin(); return; }
    console.warn("[Popup] Tạo mã QR lỗi:", e);
    setStatus("Không tạo được mã QR. Vui lòng thử lại.", "err");
  }
}

function renderQrCard(s) {
  if (!qrCard) return;
  qrCard.hidden = false;
  qrCard.innerHTML =
    `<button type="button" class="qr-close" title="Đóng mã QR">×</button>
     <div class="qr-body">
       <img class="qr-img" alt="Mã QR tải ảnh từ điện thoại" src="data:image/png;base64,${s.qr_png_base64}">
       <div class="qr-info">
         <div class="qr-cap">Quét mã bằng camera điện thoại để thêm ảnh. Ảnh sẽ tự về danh sách bên dưới.</div>
         <div class="qr-stat">Đang chờ điện thoại quét mã…</div>
       </div>
     </div>`;
  const close = qrCard.querySelector(".qr-close");
  if (close) close.addEventListener("click", closePhoneUpload);
}

// WS chỉ để GIAO NHANH; nếu proxy không cho WS thì reconcile poll (2s) vẫn gánh đủ.
function subscribePhoneUpload(sid) {
  try {
    phoneUploadWs = new WebSocket(`${window.WS_BASE}/ws/upload-sessions/${encodeURIComponent(sid)}`);
    phoneUploadWs.onmessage = async (ev) => {
      let d; try { d = JSON.parse(ev.data); } catch (_) { return; }
      if (d.type === "session_opened") setQrStatus("📱 Điện thoại đã kết nối — mời bà con chụp/chọn ảnh…");
      else if (d.type === "files_added") await pullPhoneFiles(d.files);
    };
    phoneUploadWs.onerror = () => { try { phoneUploadWs && phoneUploadWs.close(); } catch (_) { } };
    // onclose: KHÔNG cần làm gì — reconcile poll đã luôn chạy làm lưới an toàn.
  } catch (_) { /* WS không mở được cũng không sao, đã có reconcile poll */ }
}

if (phoneUploadBtn) phoneUploadBtn.addEventListener("click", openPhoneUpload);

// ===== Nguồn "Cổng DVC": giấy tờ trong Ví cá nhân (cổng Bộ Tư pháp), giấy ĐÃ KÝ SỐ lên đầu mỗi mục =====
// Bật khi thủ tục có `walletReuse` (BE registry) + tài khoản bật cài đặt reuseWalletDocuments (dùng chung handfree).
// Danh sách do TRANG tự gọi API (cần token của cổng) khi content mở hộp thoại ví của dòng đính kèm → chỉ đọc được ở
// bước Thành phần hồ sơ. Tệp được chọn tải về panel (đường tải không cần token) để BE đọc nội dung đặt tên thành phần;
// khi đính kèm BE gắn walletPick → content bấm "Chọn" trên dòng của ví (cổng chỉ tính "dùng lại giấy tờ" khi chọn từ ví).
const WALLET_READ_LIMIT = 50;   // mỗi mục: tệp trợ lý tải lên ở các hồ sơ trước (chưa ký số) chiếm đầu mục tải lên
const WALLET_SHOW_LIMIT = 20;   // mỗi mục, cắt sau khi xếp giấy ký số lên đầu
const WALLET_DOWNLOAD_PATH = "/api/File/download-minio?fileName=";
// Origin API ví do trang báo về — chỉ nhận đúng máy chủ đã khai quyền trong manifest.
const WALLET_ORIGIN_RE = /^https:\/\/apidvc\.moj\.gov\.vn$/i;
const WALLET_TABS = [
  { key: "uploaded", label: "📤 Tài liệu tải lên" },
  { key: "issued", label: "🏛️ Tài liệu được cấp" },
];
const walletPickBtn = document.getElementById("walletPickBtn");
const walletCard = document.getElementById("walletCard");
let walletReuseSetting = false;
let walletState = null; // { origin, docs:[{key,no,id,uri,name,size,createdAt,tab,signed}], tab, picked:Set }

function walletPickAvailable() {
  return !!currentConfig()?.walletReuse && walletReuseSetting;
}

function refreshWalletPickUI() {
  if (!walletPickBtn) return;
  walletPickBtn.hidden = !walletPickAvailable();
  walletPickBtn.disabled = !!window.__AUTOFILL_HCC_POPUP_BUSY__;
  if (walletPickBtn.hidden && walletCard) {
    walletCard.hidden = true;
    walletState = null;
  }
}

async function loadWalletReuseSetting() {
  try {
    const stored = await chrome.storage.local.get(ACCOUNT_SETTINGS_KEY);
    walletReuseSetting = stored?.[ACCOUNT_SETTINGS_KEY]?.reuseWalletDocuments === true;
  } catch (_) {
    walletReuseSetting = false;
  }
  refreshWalletPickUI();
}
chrome.storage.onChanged.addListener((changes, areaName) => {
  if (areaName === "local" && changes[ACCOUNT_SETTINGS_KEY]) void loadWalletReuseSetting();
});
void loadWalletReuseSetting();

function walletKey(tab, id) {
  return `${tab}:${id}`;
}

// Tên gốc + dung lượng giống nhau = một tệp tải lên nhiều lần ("(1)", "- Copy" do máy đặt). Mục được cấp không có
// dung lượng → không đủ căn cứ coi là trùng.
function walletSameFileKey(item) {
  const stem = normalizeProcedureSearch(item.name).replace(/\.[a-z0-9]{2,4}$/i, "")
    .replace(/(\s*(\(\d+\)|-\s*copy))+$/i, "").trim();
  return `${item.tab}|${stem}|${Number(item.size) || 0}`;
}

function buildWalletState(res) {
  const docs = [];
  const seen = new Set();
  let duplicates = 0;
  for (const tab of ["uploaded", "issued"]) {
    const inTab = [];
    for (const raw of (res.items || []).filter((it) => (it?.tab === "issued" ? "issued" : "uploaded") === tab)) {
      const item = { id: String(raw?.id || ""), uri: String(raw?.uri || ""), name: String(raw?.name || "").trim(),
        size: Number(raw?.size) || 0, createdAt: String(raw?.createdAt || ""), tab, signed: raw?.signed === true };
      if (!item.id || !/^[A-Za-z0-9._-]{1,120}$/.test(item.uri)) continue;
      const same = walletSameFileKey(item);
      if (item.size && seen.has(same)) { duplicates += 1; continue; }
      seen.add(same);
      inTab.push(item);
    }
    // Sort ổn định: trong từng nhóm vẫn mới nhất ở trên; cắt sau khi xếp để giấy ký số cũ hơn không bị đẩy ra.
    inTab.sort((a, b) => Number(b.signed) - Number(a.signed));
    for (const item of inTab.slice(0, WALLET_SHOW_LIMIT)) {
      docs.push({ ...item, key: walletKey(tab, item.id), no: docs.length + 1 });
    }
  }
  const picked = new Set(files.filter((it) => it.fromWallet?.id).map((it) => walletKey(it.fromWallet.tab, it.fromWallet.id)));
  const tab = docs.some((d) => d.tab === "uploaded") || !docs.length ? "uploaded" : "issued";
  return { origin: String(res.origin || ""), docs, duplicates, tab, picked };
}

function walletEl(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text != null) el.textContent = text;
  return el;
}

function walletCardShell(title) {
  walletCard.replaceChildren();
  const head = walletEl("div", "wc-head");
  head.append(walletEl("span", "", title));
  const close = walletEl("button", "wc-x", "✕");
  close.type = "button";
  close.setAttribute("aria-label", "Đóng");
  close.addEventListener("click", closeWalletPicker);
  head.append(close);
  walletCard.append(head);
  walletCard.hidden = false;
}

function walletCardMessage(text) {
  walletCardShell("📂 Giấy tờ trên Cổng DVC");
  walletCard.append(walletEl("div", "wc-msg", text));
}

function closeWalletPicker() {
  if (walletCard) walletCard.hidden = true;
  walletState = null;
}

function walletMeta(doc) {
  const date = doc.createdAt ? doc.createdAt.slice(0, 10).split("-").reverse().join("/") : "";
  const size = doc.size ? `${(doc.size / 1048576).toFixed(2)} MB` : "";
  return [date, size].filter(Boolean).join(" · ");
}

function renderWalletPicker() {
  const st = walletState;
  if (!st) return;
  walletCardShell("📂 Giấy tờ trên Cổng DVC");
  const tabs = walletEl("div", "wc-tabs");
  tabs.setAttribute("role", "tablist");
  for (const t of WALLET_TABS) {
    const count = st.docs.filter((d) => d.tab === t.key).length;
    const b = walletEl("button", "wc-tab", `${t.label} (${count})`);
    b.type = "button";
    b.setAttribute("role", "tab");
    b.setAttribute("aria-selected", st.tab === t.key ? "true" : "false");
    b.addEventListener("click", () => { st.tab = t.key; renderWalletPicker(); });
    tabs.append(b);
  }
  const legend = walletEl("div", "wc-legend");
  legend.append(walletEl("span", "wc-sig", "✓"), "Giấy tờ đã ký số (dấu ✓ ở cột “Đã ký số” trên cổng) xếp lên đầu mỗi mục.");
  const list = walletEl("div", "wc-list");
  const shown = st.docs.filter((d) => d.tab === st.tab);
  if (!shown.length) list.append(walletEl("div", "wc-empty", "Cổng báo “Không có kết quả” ở mục này."));
  for (const doc of shown) {
    const on = st.picked.has(doc.key);
    const row = walletEl("button", "wc-row");
    row.type = "button";
    row.setAttribute("role", "checkbox");
    row.setAttribute("aria-checked", on ? "true" : "false");
    const txt = walletEl("span", "wc-txt");
    txt.append(walletEl("b", "", doc.name || doc.uri));
    const meta = walletEl("small", "");
    if (doc.signed) meta.append(walletEl("span", "wc-sig", "✓"), "Đã ký số");
    const info = walletMeta(doc);
    if (info) meta.append(doc.signed ? ` · ${info}` : info);
    txt.append(meta);
    row.append(walletEl("span", "wc-box", "✓"), walletEl("span", "wc-no", String(doc.no)), txt);
    row.addEventListener("click", () => {
      if (st.picked.has(doc.key)) st.picked.delete(doc.key); else st.picked.add(doc.key);
      const keep = list.scrollTop;
      renderWalletPicker();
      const again = walletCard.querySelector(".wc-list");
      if (again) again.scrollTop = keep;
    });
    list.append(row);
  }
  const foot = walletEl("div", "wc-foot");
  const cancel = walletEl("button", "wc-cancel", "Huỷ");
  cancel.type = "button";
  cancel.addEventListener("click", closeWalletPicker);
  const add = walletEl("button", "wc-add", st.picked.size ? `✓ Thêm ${st.picked.size} giấy tờ vào danh sách`
    : "Xong · không lấy giấy tờ nào");
  add.type = "button";
  add.addEventListener("click", () => void confirmWalletPicker());
  foot.append(cancel, add);
  walletCard.append(tabs, legend, list, foot);
}

async function openWalletPicker() {
  if (!walletPickAvailable() || window.__AUTOFILL_HCC_POPUP_BUSY__) return;
  walletCardMessage("🔎 Đang mở Ví cá nhân trên Cổng DVC… Cán bộ chưa cần bấm gì trên trang.");
  walletPickBtn.disabled = true;
  let res = null;
  try {
    res = await sendToContent({ action: "listWalletDocuments", limit: WALLET_READ_LIMIT });
  } finally {
    walletPickBtn.disabled = !!window.__AUTOFILL_HCC_POPUP_BUSY__;
  }
  if (!res?.ok || !WALLET_ORIGIN_RE.test(String(res.origin || ""))) {
    walletCardMessage(res?.error === "attachment-row-not-found" || /Không kết nối được trang/.test(String(res?.error || ""))
      ? "Tới bước Thành phần hồ sơ trên cổng rồi bấm lại — Ví cá nhân mở từ dòng đính kèm của bước đó."
      : "Chưa đọc được Ví cá nhân trên cổng. Đóng hộp thoại ví nếu còn mở rồi bấm lại.");
    return;
  }
  walletState = buildWalletState(res);
  if (!walletState.docs.length) {
    walletCardMessage("Ví cá nhân chưa có giấy tờ nào.");
    walletState = null;
    return;
  }
  renderWalletPicker();
}

function walletFileName(doc, type) {
  const name = String(doc.name || doc.uri || "giay-to").trim();
  if (/\.[a-z0-9]{2,5}$/i.test(name)) return name;
  return name + (/pdf/i.test(type) ? ".pdf" : /png/i.test(type) ? ".png" : /jpe?g/i.test(type) ? ".jpg" : "");
}

async function confirmWalletPicker() {
  const st = walletState;
  if (!st) return;
  const want = st.docs.filter((d) => st.picked.has(d.key));
  // Bỏ chọn giấy đã lấy trước đó → gỡ khỏi danh sách.
  let removed = 0;
  for (let i = files.length - 1; i >= 0; i--) {
    const w = files[i].fromWallet;
    if (w?.id && !st.picked.has(walletKey(w.tab, w.id))) { files.splice(i, 1); removed += 1; }
  }
  const have = new Set(files.filter((it) => it.fromWallet?.id).map((it) => walletKey(it.fromWallet.tab, it.fromWallet.id)));
  const todo = want.filter((d) => !have.has(d.key));
  let added = 0;
  let failed = 0;
  for (const [index, doc] of todo.entries()) {
    walletCardMessage(`📥 Đang tải giấy tờ ${index + 1}/${todo.length} từ Ví cá nhân…`);
    try {
      const res = await fetch(st.origin + WALLET_DOWNLOAD_PATH + encodeURIComponent(doc.uri), { credentials: "omit" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      const type = blob.type && blob.type !== "application/octet-stream" ? blob.type : "application/pdf";
      files.push({
        file: { name: walletFileName(doc, type), type },
        role: defaultRoleFor({ type }),
        dataUrl: await readAsDataUrl(blob),
        fromWallet: { id: doc.id, name: doc.name, tab: doc.tab },
      });
      added += 1;
    } catch (e) {
      failed += 1;
      console.warn("[AutoFill-Wallet] Không tải được giấy tờ trong Ví cá nhân:", doc.name, e);
    }
  }
  closeWalletPicker();
  renderFiles();
  refreshAttachStepUI();
  await saveSession();
  if (!added && !removed && !failed) {
    setStatus("Danh sách giấy tờ không thay đổi.", "info");
    return;
  }
  const parts = [];
  if (added) parts.push(`Đã thêm ${added} giấy tờ đã ký số từ Cổng DVC vào danh sách.`);
  if (removed) parts.push(`Đã bỏ ${removed} giấy tờ lấy từ Cổng DVC khỏi danh sách.`);
  if (failed) parts.push(`${failed} giấy tờ chưa tải được — bấm lại “Lấy từ Cổng DVC” để thử lần nữa.`);
  setStatus(parts.join(" "), failed ? "warn" : "ok");
}

if (walletPickBtn) walletPickBtn.addEventListener("click", () => void openWalletPicker());

// ===== Đính kèm tự động từ máy quét (scan-bridge agent chạy trên máy cán bộ) =====
// Khi có một thủ tục đang được làm việc (nhận diện tự động hoặc chọn tay), dò agent
// chạy cục bộ (xem lib/scanAgent.js); nếu có, nghe SSE và kéo file MỚI quét ra về
// files[] y hệt ảnh chọn tay/ảnh điện thoại — cán bộ không phải bấm "Thêm file" nữa.
// Máy không cài scan-bridge (đa số) thì dò mãi không thấy, không hiện gì, không ảnh
// hưởng luồng cũ.
const scanAgentStatusEl = document.getElementById("scanAgentStatus");
const scanRecentListEl = document.getElementById("scanRecentList");
let scanAgentConn = null; // giữ ĐÚNG MỘT kết nối suốt phiên popup, không dò lại mỗi lần detect

function setScanAgentStatus(state) {
  if (!scanAgentStatusEl) return;
  const TEXT = {
    da_ket_noi: "🖨️ Đã kết nối — file quét ra sẽ tự thêm vào danh sách.",
    mat_ket_noi: "🖨️ Mất kết nối, đang thử lại…",
    chua_chon_thu_muc: "🖨️ Đã thấy máy quét nhưng chưa chọn thư mục quét — mở icon agent ở khay hệ thống để chọn.",
  };
  // "dang_do": đa số máy không cài scan-bridge nên phần lớn thời gian sẽ dừng ở
  // trạng thái này — im lặng, không hiện gì, đỡ rối cho người không dùng tính năng.
  const text = TEXT[state] || "";
  scanAgentStatusEl.textContent = text;
  scanAgentStatusEl.hidden = !text;
}

// Tải + hash + thêm/cập nhật MỘT file quét vào files[] — dùng chung cho sự kiện sống
// (SSE, handleScanAgentFile) và cán bộ bấm chọn từ danh sách gợi ý (addScanRecentItems).
// Tệp có sẵn trên đĩa KHÔNG BAO GIỜ tự vào hồ sơ. KHÔNG tự renderFiles/
// saveSession ở đây: bên gọi tự quyết định gọi 1 lần sau khi xử lý xong cả
// loạt, tránh vẽ lại/ghi session nhiều lần khi thêm nhiều file liên tiếp.
// Trả true nếu files[] thực sự đổi (thêm mới hoặc cập nhật nội dung khác).
// tuDong=true: lượt thêm do MÁY quyết định (event file.added của agent). Chỉ những lượt đó mới bị bộ nhớ "đã gỡ thủ công" chặn — cán bộ tự bấm
// thêm lại thì phải được, và lúc đó dấu cũ bị gỡ luôn (họ đã đổi ý).
async function importOneScanFile(evt, fetchBlob, { tuDong = false } = {}) {
  // Chốt mốc thứ tự TRƯỚC await đầu tiên: nếu trong lúc đang tải mà có event xoá đúng rel này
  // (rất hay xảy ra khi đổi tên hàng loạt, và file 3MB tải mất cả giây) thì bỏ luôn kết quả —
  // không được push một file vừa bị xoá khỏi đĩa trở vào danh sách chờ gửi lên server.
  const seqBatDau = scanEventSeq;
  const blob = await fetchBlob();
  const dataUrl = await readAsDataUrl(blob);
  const hash = await sha256Hex(blob); // toan ven noi dung luc keo ve, dung de doi soat sau nay
  const seqXoa = scanRemovedAt.get(evt.rel);
  if (seqXoa != null && seqXoa > seqBatDau) return false; // da bi xoa/doi ten giua chung - bo qua
  // Mốc tệp quét mới nhất PHIÊN NÀY đã nhận — làm watermark cho phiên sau (resetScanRecentSuggestState).
  // Tệp chọn từ danh sách gợi ý có `mtimeMs`; đường SSE sống chỉ có `at` (lúc agent phát event).
  const ts = Number(evt.mtimeMs) || Date.parse(evt.at || "") || 0;
  if (ts > scanNewestMs) scanNewestMs = ts;
  // Đã bị cán bộ gỡ thủ công → không tự đưa lại vào. Kiểm SAU khi có hash vì
  // bộ nhớ này khoá theo nội dung, không theo tên.
  if (tuDong) {
    if (scanDaGo.has(hash)) return false;
  } else if (scanDaGo.delete(hash)) {
    luuScanDaGo(); // cán bộ chủ động thêm lại → bỏ dấu, lần sau tự pin bình thường
  }
  const name = String(evt.rel || "scan").split("/").pop();
  const type = blob.type || "application/pdf";
  const cu = files.find((it) => it.fromScan && it.rel === evt.rel);
  if (cu) {
    if (cu.hash === hash) return false; // dung noi dung, khong co gi de cap nhat
    cu.dataUrl = dataUrl;
    cu.hash = hash;
    cu.file = { name, type };
    cu.canhBaoScan = "capNhat";
  } else {
    files.push({
      file: { name, type }, role: defaultRoleFor({ type }), dataUrl, fromScan: true,
      rel: evt.rel || null, hash, canhBaoScan: null,
    });
  }
  return true;
}

// Agent bắn "file.added" cho CẢ file mới lẫn file đã có `rel` nhưng vừa bị
// ghi đè nội dung khác (không có event "file.changed" riêng — xem
// lib/scanAgent.js). Vì vậy PHẢI tự kiểm rel đã có trong files[] chưa: có
// rồi thì CẬP NHẬT lại đúng item đó (dataUrl/hash mới), không được thêm một
// dòng mới rồi bỏ mặc dòng cũ mang nội dung sai. (Việc kiểm/cập nhật nằm
// trong importOneScanFile ở trên.)
async function handleScanAgentFile(evt, fetchBlob) {
  try {
    const changed = await importOneScanFile(evt, fetchBlob, { tuDong: true });
    if (!changed) return;
    renderFiles();
    refreshAttachStepUI();
    saveSession();
  } catch (e) {
    console.warn("[Popup] Không tải được file từ máy quét:", e);
  }
}

// File quét biến mất khỏi thư mục sau khi đã kéo về: CỐ Ý KHÔNG báo gì.
// File quét biến mất khỏi thư mục → GỠ HẲN khỏi files[], không phải gắn nhãn.
//
// Nguy hiểm nếu không gỡ: file đã bị xoá/đổi tên vẫn nằm chờ và VẪN ĐƯỢC GỬI
// LÊN SERVER khi đính kèm — mà lý do nó bị xoá thường chính là vì nó sai
// (quét lỗi, quét nhầm người). Đây là hỏng SAI DỮ LIỆU, nặng hơn nhiều so với
// phiền phức "mất file đang muốn giữ".
//
// Đổi tên = một cặp `file.added` (tên mới) + `file.removed` (tên cũ), trùng
// `size` và trùng `at` — agent không có event "renamed" riêng. Xử lý gỡ theo
// `rel` là tự khớp luôn ca này: tên mới được thêm vào, tên cũ bị gỡ đi.
function handleScanAgentFileRemoved(evt) {
  if (!evt?.rel) return;
  // Cặp event do CHÍNH TA gây ra khi đổi tên: item đã được cập nhật tại chỗ rồi,
  // gỡ nó đi là xoá oan đúng file vừa đổi tên (xem ketThucSuaTen).
  if (scanDangDoiTen.has(evt.rel)) return;
  // Ghi mốc thứ tự để chặn ĐUA với lượt tải đang dở: importOneScanFile chạy
  // bất đồng bộ (fetch + hash + đọc dataUrl), file 3MB mất cả giây. Nếu event
  // xoá tới giữa chừng mà chỉ gỡ trong files[] thì lượt tải xong sau đó lại
  // push bản vừa bị xoá trở vào — đúng cái bug đang sửa, chỉ khó thấy hơn.
  scanRemovedAt.set(evt.rel, ++scanEventSeq);
  const truoc = files.length;
  for (let i = files.length - 1; i >= 0; i--) {
    const it = files[i];
    if (it.fromScan && it.rel === evt.rel) files.splice(i, 1);
  }
  if (files.length === truoc) return;
  // Gỡ im lặng, KHÔNG báo status: đổi tên hàng loạt sinh ra một loạt event xoá,
  // báo từng cái là đúng kiểu nhiễu vừa bỏ đi. Danh sách tự ngắn lại là phản hồi.
  renderFiles();
  refreshAttachStepUI();
  saveSession();
}

// Đối soát 1 LẦN mỗi phiên popup (không phải mỗi lần EventSource tự nối lại)
// giữa file đã kéo về (fromScan, còn rel) với trạng thái THẬT trên đĩa — bắt
// đúng ca "đã đính kèm rồi nhưng bị xoá/ghi đè thủ công trong lúc popup đóng",
// thứ mà riêng sự kiện sống (SSE) không thấy được vì lúc đó popup chưa mở.
let scanAgentReconciled = false;
async function reconcileScanAgentFiles({ listFiles, fetchBlob }) {
  if (scanAgentReconciled) return;
  scanAgentReconciled = true;
  const targets = files.filter((it) => it.fromScan && it.rel);
  if (!targets.length) return;
  let current;
  try {
    current = await listFiles();
  } catch (e) {
    console.warn("[Popup] Không đối soát được file máy quét (đọc /v1/files lỗi):", e);
    scanAgentReconciled = false; // loi tam thoi - lan noi lai ke tiep thu lai, khong coi la xong
    return;
  }
  // Chốt chặn XOÁ OAN: listFiles() của scanAgent.js trả `{files: []}` KHÔNG kèm `folder` khi
  // request hỏng (agent chưa chọn thư mục, 500, ổ mạng rớt...). Tin vào danh sách rỗng đó mà gỡ
  // là quét sạch mọi giấy tờ đang chờ của cán bộ. Chỉ gỡ khi chắc chắn đọc được thư mục thật.
  const listDangTinCay = typeof current?.folder === "string";
  const conThat = new Set((current.files || []).map((f) => f?.rel).filter(Boolean));
  let changed = false;
  for (const it of targets) {
    // Không còn trên đĩa → GỠ khỏi files[] (cùng chính sách với handleScanAgentFileRemoved):
    // file đã bị xoá/đổi tên trong lúc popup đóng thì không được lặng lẽ gửi lên server.
    if (!conThat.has(it.rel)) {
      if (!listDangTinCay) continue;
      const i = files.indexOf(it);
      if (i >= 0) { files.splice(i, 1); changed = true; }
      continue;
    }
    // Rel còn tồn tại — tải lại NỘI DUNG THẬT để so hash, không suy từ size/mtime
    // (đúng yêu cầu toàn vẹn: kích thước trùng không có nghĩa nội dung không đổi).
    try {
      const blob = await fetchBlob(it.rel);
      const hash = await sha256Hex(blob);
      if (hash !== it.hash) {
        it.hash = hash;
        it.dataUrl = await readAsDataUrl(blob); // dinh kem phai gui dung noi dung MOI, khong phai ban cu
        it.canhBaoScan = "capNhat";
        changed = true;
      } else if (it.canhBaoScan) {
        it.canhBaoScan = null; // xac nhan lai van con nguyen -> bo canh bao cu (vd tung bao xoa nham)
        changed = true;
      }
    } catch (e) {
      console.warn("[Popup] Không đối soát được nội dung file máy quét:", it.rel, e);
    }
  }
  if (changed) {
    renderFiles();
    refreshAttachStepUI(); // doi soat gio co the GO file -> trang thai nut dinh kem phai theo
    saveSession();
  }
}

let scanAgentHelpers = null; // cache {listFiles, fetchBlob, renameFile} tu lan onConnected gan nhat
let scanAgentCaps = []; // kha nang agent tu khai qua /v1/ping (agent ban cu -> rong -> an chuc nang)

// Mốc thứ tự sự kiện xoá, dùng để chặn đua với lượt tải đang dở (xem
// handleScanAgentFileRemoved/importOneScanFile). Chỉ tăng, không bao giờ reset trong phiên.
let scanEventSeq = 0;
const scanRemovedAt = new Map(); // rel -> seq cua lan xoa gan nhat

// ===== Nhớ file cán bộ đã GỠ THỦ CÔNG: không bao giờ tự pin lại =====
//
// Gỡ một dòng khỏi danh sách đính kèm là một QUYẾT ĐỊNH, không phải thao tác
// tạm: agent bắn lại `file.added` khi file bị quét đè CÙNG nội dung, không có bộ
// nhớ này thì file cán bộ vừa loại tự quay lại danh sách — và nếu không để ý
// thì vẫn đi lên server.
//
// Nhớ theo HASH NỘI DUNG chứ không theo `rel`: quét đè lên đúng tên file cũ ra
// nội dung KHÁC thì đó là giấy tờ khác, phải được đưa vào bình thường — đúng
// với logic đối soát checksum đang có. Cùng nội dung, dù đổi tên hay nhân bản
// sang rel khác, vẫn là thứ đã bị loại.
const SCAN_DA_GO_KEY = "autofill_scan_da_go_" + (EMBEDDED_TAB_ID ?? "popup");
const SCAN_DA_GO_MAX = 200;                     // trần số bản ghi giữ lại
const SCAN_DA_GO_TTL_MS = 24 * 60 * 60 * 1000;  // quá một ngày thì không còn ý nghĩa
let scanDaGo = new Map(); // hash -> {rel, luc}

async function restoreScanDaGo() {
  try {
    const res = await chrome.storage.local.get(SCAN_DA_GO_KEY);
    const ds = Array.isArray(res?.[SCAN_DA_GO_KEY]) ? res[SCAN_DA_GO_KEY] : [];
    const now = Date.now();
    scanDaGo = new Map(
      ds.filter((e) => e && typeof e.hash === "string" && now - Number(e.luc || 0) < SCAN_DA_GO_TTL_MS)
        .map((e) => [e.hash, { rel: e.rel || null, luc: Number(e.luc) || now }])
    );
  } catch (e) { /* mất bộ nhớ này chỉ làm mất phép chặn, không làm hỏng gì */ }
}

function luuScanDaGo() {
  try {
    const ds = [...scanDaGo.entries()]
      .map(([hash, v]) => ({ hash, rel: v.rel, luc: v.luc }))
      .sort((a, b) => b.luc - a.luc)
      .slice(0, SCAN_DA_GO_MAX);
    scanDaGo = new Map(ds.map((e) => [e.hash, { rel: e.rel, luc: e.luc }]));
    void chrome.storage.local.set({ [SCAN_DA_GO_KEY]: ds });
  } catch (e) { /* ignore */ }
}

// Gọi từ nút × trên từng dòng. File kéo-thả không có hash/rel máy quét → bỏ qua.
function ghiNhanDaGo(item) {
  if (!item?.fromScan || !item.hash) return;
  scanDaGo.set(item.hash, { rel: item.rel || null, luc: Date.now() });
  luuScanDaGo();
}

// ---- Tự nạp lại khi agent đã đặt bản extension mới lên đĩa ----------------
//
// Vì sao extension phải tự làm: máy trạm không join domain nên Chrome TỪ CHỐI
// tự cập nhật extension tự host (đo 2026-09-11 — Chrome gắn nhãn [BLOCKED] cho
// chính sách tự host trên máy không được quản trị tập trung). Đường còn lại là
// chạy dạng unpacked: agent ghi đè thư mục, và chrome.runtime.reload() là thứ
// DUY NHẤT khiến Chrome đọc lại thư mục đó. Xem
// docs/superpowers/specs/2026-09-11-tu-cap-nhat-extension-qua-agent-design.md
// Nhịp kiểm lại khi đang bận. Ngắn lúc đầu (cán bộ vừa bấm xong một việc là
// rảnh ngay), rồi giãn ra: lý do bận phổ biến nhất là "panel đang mở" — thứ có
// thể kéo dài cả buổi, hỏi mỗi 2 giây suốt buổi chỉ tổ đánh thức service worker
// liên tục mà không được gì.
const EXT_UPDATE_CHU_KY_CHO_MS = 2000;
const EXT_UPDATE_CHU_KY_CHO_DAI_MS = 30000;
const EXT_UPDATE_SO_LUOT_NHANH = 10;
const EXT_UPDATE_THU_KEY = "autofill_ext_update_thu";
// Trần số lần thử cho CÙNG một version. Van an toàn: nếu vì lý do nào đó nạp
// lại xong mà version đang chạy vẫn không đổi (thư mục Chrome nạp KHÁC thư mục
// agent ghi — cán bộ trỏ nhầm chỗ), thì không có trần nghĩa là extension nạp
// lại vô tận và không dùng được nữa.
const EXT_UPDATE_TRAN_THU = 3;
let extUpdateChoSan = "";
let extUpdateHenGio = null;
let extUpdateSoLuotCho = 0;

function extUpdateVersionDangChay() {
  try { return chrome.runtime.getManifest()?.version || ""; } catch (_) { return ""; }
}

// Khởi động bộ theo dõi trạng thái. Cờ bận NGOÀI (luồng điền/đính kèm đang
// chạy) do popup.js tự khai, vì lib/trangThai.js không biết gì về nghiệp vụ.
if (window.HccTrangThai) {
  window.HccTrangThai.batDau({
    layCoBanNgoai: () => !!window.__AUTOFILL_HCC_POPUP_BUSY__,
  });
}

// Bận = nạp lại lúc này sẽ cắt ngang việc cán bộ đang làm dở.
//
// Ba tầng, cố ý tách rời:
//   1. Trạng thái của CHÍNH panel này — lib/trangThai.js gộp request đang chạy,
//      thao tác chuột/phím trên panel LẪN trên trang gốc, con trỏ trong ô nhập,
//      tab ẩn, cửa sổ mất focus.
//   2. Hàng đợi tách hồ sơ — sống trong chrome.storage, không thuộc panel nào.
//   3. Các TAB KHÁC — panel ở tab khác cũng bị giết khi nạp lại, nên phải hỏi.
// Hàng đợi tách hồ sơ nằm trong chrome.storage (sống qua tắt Chrome). Tab đang xử lý không bao giờ
// báo xong (Chrome tắt giữa chừng → mở lại mã tab đổi) thì nó nằm đó mãi và máy KHÔNG BAO GIỜ tự
// cập nhật cho tới lượt tách kế tiếp. Bỏ dở = tab đang xử lý không còn, hoặc chạy quá 2 giờ.
const HANG_DOI_TACH_TOI_DA_MS = 2 * 60 * 60 * 1000;
async function hangDoiTachBoDo(q) {
  let boDo = Date.now() - Number(q.startedAt || 0) > HANG_DOI_TACH_TOI_DA_MS;
  if (!boDo && q.activeTabId) {
    try { await chrome.tabs.get(Number(q.activeTabId)); } catch (_) { boDo = true; }
  }
  if (boDo) {
    console.info("[Popup] Dọn hàng đợi tách hồ sơ bỏ dở", { startedAt: q.startedAt, activeTabId: q.activeTabId });
    try { await chrome.runtime.sendMessage({ action: "clearAllPendingAttach" }); } catch (_) { /* lượt sau dọn */ }
  }
  return boDo;
}

async function extUpdateDangBanRon() {
  // Thiếu module (nạp lỗi) thì coi như bận vĩnh viễn: thà không bao giờ tự cập
  // nhật còn hơn nạp lại giữa lúc cán bộ đang làm.
  const tt = window.HccTrangThai ? window.HccTrangThai.hienTai() : "dang-lam-viec";
  if (tt === "dang-lam-viec") return true;

  try {
    const o = await chrome.storage.local.get("autofill_split_attach_queue");
    const q = o && o.autofill_split_attach_queue;
    if (q && !(await hangDoiTachBoDo(q))) return true; // hàng đợi tách hồ sơ đang chạy
  } catch (_) { /* không đọc được storage thì coi như rảnh */ }

  try {
    const res = await chrome.runtime.sendMessage({ action: "hccCoTabNaoDangLamViec" });
    // Đòi câu trả lời RÕ RÀNG. `res` là undefined trên trình duyệt cũ (sendMessage
    // chưa trả Promise) mà KHÔNG ném lỗi; đọc `res?.co` rồi coi falsy là "rảnh"
    // nghĩa là ở đúng những máy đó extension sẽ nạp lại bất kể cán bộ đang làm gì.
    if (!res || typeof res.co !== "boolean") return true;
    if (res.co) return true;
  } catch (_) {
    return true; // không hỏi được background thì coi như bận
  }
  return false;
}

async function extUpdateDocSoLanThu(version) {
  try {
    const o = await chrome.storage.local.get(EXT_UPDATE_THU_KEY);
    const d = o?.[EXT_UPDATE_THU_KEY];
    return d && d.version === version ? Number(d.so) || 0 : 0;
  } catch (_) { return 0; }
}

async function extUpdateGhiSoLanThu(version, so) {
  try { await chrome.storage.local.set({ [EXT_UPDATE_THU_KEY]: { version, so, luc: Date.now() } }); }
  catch (_) { /* ghi hỏng thì mất van an toàn, không đáng chặn cập nhật */ }
}

async function extUpdateThuNapLai() {
  if (!extUpdateChoSan) return;
  if (await extUpdateDangBanRon()) { extUpdateHenLaiSau(); return; }
  extUpdateSoLuotCho = 0;

  const soDaThu = await extUpdateDocSoLanThu(extUpdateChoSan);
  if (soDaThu >= EXT_UPDATE_TRAN_THU) {
    console.warn("[Popup] Đã thử nạp lại", soDaThu, "lần mà vẫn chưa lên được bản",
      extUpdateChoSan, "— dừng lại. Kiểm tra thư mục Chrome đang nạp có đúng thư mục agent quản không.");
    extUpdateChoSan = "";
    return;
  }
  await extUpdateGhiSoLanThu(extUpdateChoSan, soDaThu + 1);

  // Ghi phiên xuống đĩa TRƯỚC khi nạp lại: reload dựng lại cả trang, files[]
  // chỉ sống sót nhờ restoreSession(). Không chờ ghi xong là mất đúng file vừa ghim.
  try { await saveSession(); } catch (_) { /* vẫn nạp lại: phiên cũ còn hơn kẹt bản cũ */ }

  // Gỡ panel ở MỌI tab trước khi nạp lại. Đo 2026-09-11: nạp lại KHÔNG làm panel
  // biến mất — nó ở nguyên đó nhưng mọi chrome.* bên trong ném "Extension
  // context invalidated", cán bộ bấm nút mà không có gì xảy ra. Gỡ đi thì hỏng
  // trở nên NHÌN THẤY ĐƯỢC, và tự lành: cờ "panel đang mở" được giữ nên lần
  // điều hướng kế tiếp content script mới tự mở lại panel.
  try { await chrome.runtime.sendMessage({ action: "hccGoPanelMoiTab" }); } catch (_) { /* ignore */ }

  console.info("[Popup] Nạp lại extension để lên bản", extUpdateChoSan);
  chrome.runtime.reload();
}

function extUpdateHenLaiSau() {
  extUpdateSoLuotCho++;
  const nhip = extUpdateSoLuotCho <= EXT_UPDATE_SO_LUOT_NHANH
    ? EXT_UPDATE_CHU_KY_CHO_MS
    : EXT_UPDATE_CHU_KY_CHO_DAI_MS;
  // Đang hẹn ĐÚNG nhịp cần thì thôi; đổi nhịp thì đặt lại đồng hồ.
  if (extUpdateHenGio && extUpdateHenGio.nhip === nhip) return;
  if (extUpdateHenGio) clearInterval(extUpdateHenGio.id);
  const id = setInterval(() => {
    if (!extUpdateChoSan) {
      clearInterval(id);
      extUpdateHenGio = null;
      return;
    }
    void extUpdateThuNapLai();
  }, nhip);
  extUpdateHenGio = { id, nhip };
}

// Gọi khi biết version đang nằm TRÊN ĐĨA — lúc SSE mở (onConnected) và khi agent
// báo vừa tráo xong (event extension.updated).
function extUpdateGhiNhan(versionTrenDia) {
  if (!versionTrenDia) return;
  const dangChay = extUpdateVersionDangChay();
  if (!dangChay) return;
  if (versionTrenDia === dangChay) {
    // Đã lên đúng bản: xoá bộ đếm để lần cập nhật SAU lại có đủ 3 lượt thử.
    extUpdateChoSan = "";
    extUpdateSoLuotCho = 0;
    chrome.storage.local.remove(EXT_UPDATE_THU_KEY).catch(() => { });
    return;
  }
  // So KHÁC chứ không so LỚN HƠN: hạ cấp (CMS lùi về bản cũ để chữa cháy) cũng
  // phải tới được máy trạm — đó đúng là lúc cần nó nhất.
  extUpdateChoSan = versionTrenDia;
  // Nhờ background kiểm ngay: nó ghi "bản mới đang chờ" để header hiện nút Cập nhật, khỏi chờ nhịp 1 phút.
  // Bắt cả hai kiểu hỏng: ném đồng bộ (context đã mất) và Promise bị reject (trình duyệt trả Promise dù có
  // callback) — reject không ai bắt là lỗi "unhandled rejection" nổi lên ngoài.
  try {
    const p = chrome.runtime.sendMessage({ action: "hccKiemBanMoiNgay" }, () => void chrome.runtime.lastError);
    if (p && typeof p.catch === "function") p.catch(() => { });
  } catch (_) { /* ignore */ }
  void extUpdateThuNapLai();
}

// ===== Gợi ý tệp đã quét gần đây (CHỈ xã Bát Xát, tắt được ở Cài đặt) =====
// Quầy hay quét TRƯỚC rồi mới mở trợ lý → các tệp đó không đi qua sự kiện sống (SSE). Đọc thư mục
// quét, liệt kê tệp trong 2 giờ gần nhất chưa có trong hồ sơ để CÁN BỘ tự chọn. KHÔNG tự thêm:
// tên tệp máy quét toàn dạng 2026xxxx.pdf, đoán lô theo khoảng cách thời gian từng kéo nhầm giấy
// của người khác vào hồ sơ.
const RECENT_LIST_WINDOW_MS = 2 * 60 * 60 * 1000;
const RECENT_LIST_MAX = 30;
let scanRecentAttempted = false; // riêng theo PHIÊN LÀM VIỆC (reset cùng "files.length = 0")
let scanRecentPending = []; // [{rel, name, mtimeMs}]

// ===== Watermark: không gợi ý giấy tờ của CÔNG DÂN TRƯỚC cho hồ sơ mới =====
// "Phiên mới" xong, files[] rỗng nên không còn gì để loại trừ, mà loạt tệp mới nhất trên đĩa vẫn là
// của công dân vừa xong. Nhớ mốc tệp quét mới nhất phiên trước đã dùng; phiên sau chỉ gợi ý tệp MỚI
// HƠN mốc đó. Quét người mới trước hay bấm "Phiên mới" trước đều ra đúng.
const SCAN_WATERMARK_KEY = "autofill_scan_watermark_" + (EMBEDDED_TAB_ID ?? "popup");
let scanWatermarkMs = 0; // tệp có mtime <= mốc này thuộc một phiên TRƯỚC
let scanNewestMs = 0;    // mtime mới nhất PHIÊN NÀY đã nhận từ máy quét

function scanRecentSuggestOn() {
  return scanRecentSuggestEnabled && isBatXatUser(currentUser);
}

function resetScanRecentSuggestState() {
  // Giữ trong biến (không đọc lại storage lúc cần): attemptScanRecentSuggest chạy ngay sau vài
  // mili giây, đợi storage ghi xong mới đọc là vớ phải mốc cũ.
  if (scanNewestMs > scanWatermarkMs) scanWatermarkMs = scanNewestMs;
  scanNewestMs = 0;
  try {
    void chrome.storage.local.set({ [SCAN_WATERMARK_KEY]: scanWatermarkMs });
  } catch (e) { /* mất watermark chỉ làm mất lọc, không làm hỏng gì */ }
  scanRecentAttempted = false;
  scanRecentPending = [];
  renderScanRecentList();
}

// Panel dựng lại liên tục sau redirect/postback — mất mốc là gợi ý lại giấy tờ của công dân trước.
async function restoreScanWatermark() {
  try {
    const res = await chrome.storage.local.get(SCAN_WATERMARK_KEY);
    const ms = Number(res?.[SCAN_WATERMARK_KEY] || 0);
    if (Number.isFinite(ms) && ms > scanWatermarkMs) scanWatermarkMs = ms;
  } catch (e) { /* ignore */ }
}

function formatRelativeTime(mtimeMs) {
  const diffMin = Math.max(0, Math.round((Date.now() - mtimeMs) / 60000));
  if (diffMin < 1) return "vừa xong";
  if (diffMin < 60) return `${diffMin} phút trước`;
  return `${Math.round(diffMin / 60)} giờ trước`;
}

function renderScanRecentList() {
  if (!scanRecentListEl) return;
  scanRecentListEl.textContent = "";
  if (!scanRecentPending.length || !scanRecentSuggestOn()) {
    scanRecentListEl.hidden = true;
    return;
  }
  scanRecentListEl.hidden = false;
  const hint = document.createElement("div");
  hint.className = "scan-recent-hint";
  hint.textContent = "Máy quét có tệp quét trong 2 giờ gần đây — chọn đúng tệp của hồ sơ này để đính kèm:";
  scanRecentListEl.appendChild(hint);
  const addAllBtn = document.createElement("button");
  addAllBtn.type = "button";
  addAllBtn.className = "scan-recent-add-all";
  addAllBtn.textContent = "+ Thêm tất cả";
  addAllBtn.addEventListener("click", () => void addScanRecentItems([...scanRecentPending]));
  scanRecentListEl.appendChild(addAllBtn);
  for (const item of scanRecentPending) {
    const row = document.createElement("div");
    row.className = "scan-recent-row";
    const label = document.createElement("span");
    label.textContent = `${item.name} — ${formatRelativeTime(item.mtimeMs)}`;
    const addBtn = document.createElement("button");
    addBtn.type = "button";
    addBtn.textContent = "+";
    addBtn.title = "Thêm tệp này vào danh sách đính kèm";
    addBtn.addEventListener("click", () => void addScanRecentItems([item]));
    row.append(label, addBtn);
    scanRecentListEl.appendChild(row);
  }
}

async function addScanRecentItems(items) {
  if (!scanAgentHelpers) return;
  let any = false;
  for (const item of items) {
    try {
      // Không truyền tuDong: cán bộ tự bấm thì thêm được cả tệp từng gỡ tay (xem importOneScanFile).
      const changed = await importOneScanFile({ rel: item.rel, mtimeMs: item.mtimeMs }, () => scanAgentHelpers.fetchBlob(item.rel));
      if (changed) any = true;
    } catch (e) {
      console.warn("[Popup] Không thêm được tệp từ danh sách gợi ý:", item.rel, e);
    }
    scanRecentPending = scanRecentPending.filter((it) => it.rel !== item.rel);
  }
  renderScanRecentList();
  if (any) {
    renderFiles();
    refreshAttachStepUI();
    saveSession();
  }
}

// Gọi 1 lần/phiên làm việc từ selectProcedure() (agent đã kết nối từ trước) và onConnected (agent
// kết nối muộn hơn). Cờ phải đặt TRƯỚC await đầu tiên để 2 điểm gọi sát nhau không chạy đúp.
async function attemptScanRecentSuggest() {
  if (scanRecentAttempted || !scanRecentSuggestOn()) return;
  if (!scanAgentHelpers) return; // agent chưa kết nối kịp - onConnected sẽ tự gọi lại
  scanRecentAttempted = true;
  let current;
  try {
    current = await scanAgentHelpers.listFiles();
  } catch (e) {
    console.warn("[Popup] Không đọc được /v1/files để gợi ý tệp quét gần đây:", e);
    scanRecentAttempted = false; // lỗi tạm thời - lần sau thử lại
    return;
  }
  const daCo = new Set(files.filter((it) => it.fromScan && it.rel).map((it) => it.rel));
  const now = Date.now();
  scanRecentPending = (current.files || [])
    .filter((f) => f?.rel && !daCo.has(f.rel))
    .map((f) => ({ rel: f.rel, name: f.name || String(f.rel).split("/").pop(), mtimeMs: new Date(f.mtime).getTime() }))
    .filter((f) => Number.isFinite(f.mtimeMs) && f.mtimeMs > scanWatermarkMs && now - f.mtimeMs <= RECENT_LIST_WINDOW_MS)
    .sort((a, b) => b.mtimeMs - a.mtimeMs)
    .slice(0, RECENT_LIST_MAX);
  console.info("[Popup] Gợi ý tệp quét gần đây:", {
    tren_dia: (current.files || []).length,
    goi_y: scanRecentPending.length,
    watermark: scanWatermarkMs ? new Date(scanWatermarkMs).toLocaleString() : "chưa có",
  });
  renderScanRecentList();
}

function ensureScanAgentConnected() {
  if (scanAgentConn || typeof ScanAgent === "undefined") return;
  scanAgentConn = ScanAgent.connect({
    onStatus: setScanAgentStatus,
    onFile: handleScanAgentFile,
    onFileRemoved: handleScanAgentFileRemoved, // GỠ khỏi files[], xem hàm đó
    onExtensionVersion: extUpdateGhiNhan, // bắn cả lúc dò thấy agent lẫn lúc agent tráo xong
    onConnected: (helpers) => {
      scanAgentHelpers = helpers;
      // Agent bản cũ không khai `caps` → mảng rỗng → nút sửa tên bị ẩn (xem renderFiles).
      const capsMoi = Array.isArray(helpers?.caps) ? helpers.caps : [];
      const doiCaps = capsMoi.join() !== scanAgentCaps.join();
      scanAgentCaps = capsMoi;
      if (doiCaps) renderFiles(); // vua biet agent ho tro gi -> ve lai de hien/an nut sua ten
      void (async () => {
        await reconcileScanAgentFiles(helpers);
        await attemptScanRecentSuggest();
      })();
    },
  });
}

async function ensureSelectedFilesLoaded() {
  for (const it of files) if (!it.dataUrl) it.dataUrl = await readAsDataUrl(it.file);
}

function buildPayloadFiles() {
  return files.map((it) => ({
    name: it.file.name,
    type: it.file.type || "image/jpeg",
    dataUrl: it.dataUrl,
    role: it.role || "doc",
  }));
}

// ĐÍNH KÈM: chuyển ảnh (jpg/png) sang PDF (lossless) trước khi đưa lên cổng. File vốn đã là PDF/khác → giữ nguyên.
// Chỉ áp cho luồng attach; OCR vẫn gửi ảnh gốc. Lỗi convert 1 file → giữ nguyên file đó, không chặn cả lô.
async function toPdfForAttach(payloadFiles) {
  if (!window.PdfConvert) return payloadFiles; // thiếu lib → không chặn attach
  const out = [];
  for (const f of payloadFiles) {
    if (f.dataUrl && PdfConvert.isImage(f.type, f.name)) {
      try {
        const pdf = await PdfConvert.imageToPdf(f.dataUrl, f.name, f.type);
        out.push({ ...f, ...pdf }); // name/type/dataUrl thành PDF; giữ role
      } catch (e) {
        console.warn("[PdfConvert] Không chuyển được ảnh sang PDF, giữ nguyên:", f.name, e);
        out.push(f);
      }
    } else {
      out.push(f);
    }
  }
  return out;
}

// `pageFields` của kế hoạch BE: ô trên trang kê khai mà bước đính kèm gắn luôn — ô tải ảnh comp "bca-photo" đầu trang
// cổng Bộ Công an: ảnh chân dung filename46 (hộ chiếu 1.001456, thẻ tạm trú 1.003460) + ảnh trang nhân thân hộ chiếu
// filenamehc (thẻ tạm trú). Bước đính kèm nhận ảnh đã đổi sang PDF, BE lấy lại ảnh gốc / vẽ lại trang hộ chiếu. Gửi
// xuống trang bằng lệnh fillFields như bước điền. Không có ô nào → null; có → { ok, note } để ghép vào câu kết quả.
async function fillAttachPageFields(procedure, fields) {
  const list = (Array.isArray(fields) ? fields : []).filter((f) => f && f.name);
  if (!list.length) return null;
  const photos = list.filter((f) => f.comp === "bca-photo");
  const labels = { filename46: "ảnh chân dung", filenamehc: "ảnh trang nhân thân hộ chiếu" };
  // Ô khác (đăng ký xe nhập khẩu 1.013066: Ảnh phương tiện, Ảnh chứng từ nguồn gốc mặt trước / mặt sau) BE gửi kèm nhãn.
  const label = (f) => labels[f.name] || (f.label ? String(f.label).toLowerCase() : "") || "ảnh";
  setStatus(photos.length ? `Đang gắn ${photos.map(label).join(" + ")} vào biểu mẫu...`
    : "Đang điền biểu mẫu từ giấy tờ đính kèm...", "info");
  let res = null;
  try {
    res = await sendToContent({ action: "fillFields", fields: list, procedure });
  } catch (e) {
    res = { error: String(e?.message || e) };
  }
  const ok = !res?.error && Number(res?.filled || 0) >= list.length;
  if (!ok) console.warn("[AutoFill-Attach] Chưa gắn được ô trang kê khai:", res);
  if (!photos.length) {
    return { ok, note: ok ? `Đã điền ${list.length} ô trên biểu mẫu từ giấy tờ đính kèm.`
      : "⚠ Chưa điền được ô trên biểu mẫu từ giấy tờ đính kèm." };
  }
  // Ô nào trượt: notFound của content script; lỗi chung / thiếu mà không rõ ô nào → coi như trượt hết.
  let missed = new Set(res?.error ? [] : (res?.notFound || []));
  if (!ok && !photos.some((f) => missed.has(f.name))) missed = new Set(photos.map((f) => f.name));
  const done = photos.filter((f) => !missed.has(f.name));
  const failed = photos.filter((f) => missed.has(f.name));
  const lines = [];
  if (done.length) {
    lines.push(`Đã gắn ${done.map(label).join(" + ")} vào ô tải ảnh đầu biểu mẫu — kiểm tra đúng ảnh`
      + (done.some((f) => f.name === "filename46") ? " 4x6 nền trắng" : "") + ".");
  }
  if (failed.length) {
    lines.push(`⚠ Chưa gắn được ${failed.map(label).join(" + ")} vào ô đầu biểu mẫu — bấm Tải ảnh trên cổng để chọn `
      + "ảnh .jpg.");
  }
  return { ok, note: lines.join("\n") };
}

// Thay tệp theo `replaceFiles` của kế hoạch BE ({fileIndex: {name, type, dataUrl}}); giữ role của tệp gốc.
function applyReplaceFiles(payloadFiles, replaceFiles) {
  if (!replaceFiles || typeof replaceFiles !== "object") return payloadFiles;
  return payloadFiles.map((f, i) => {
    const r = replaceFiles[String(i)];
    return r?.dataUrl ? { ...f, name: r.name || f.name, type: r.type || f.type, dataUrl: r.dataUrl } : f;
  });
}

// DỰNG file theo kế hoạch BE:
// - sourceSegments: trích/gộp đúng các trang từ một hoặc nhiều file;
// - sourceFileIndexes: contract cũ, gộp nguyên các file.
// Tách trang lỗi phải dừng, không được đính nhầm cả PDF gốc vào một thành phần.
async function applyMergeGroups(payloadFiles, attachments) {
  const hasSegments = (attachments || []).some(
    (a) => Array.isArray(a.sourceSegments) && a.sourceSegments.length > 0
  );
  const hasMerge = (attachments || []).some(
    (a) => Array.isArray(a.sourceFileIndexes) && a.sourceFileIndexes.length > 1
  );
  if (!hasMerge && !hasSegments) return { files: payloadFiles, attachments };
  if (!window.PdfConvert) throw new Error("Thiếu bộ xử lý PDF để tách hoặc gộp tài liệu.");

  const outFiles = [];
  const outAtts = [];
  for (const item of attachments) {
    const segments = Array.isArray(item.sourceSegments) && item.sourceSegments.length
      ? item.sourceSegments
      : null;
    const src = Array.isArray(item.sourceFileIndexes) && item.sourceFileIndexes.length
      ? item.sourceFileIndexes
      : [item.fileIndex];
    const sources = src.map((i) => payloadFiles[i]).filter(Boolean);
    if (!segments && !sources.length) continue;

    let file = segments
      ? payloadFiles[Number(segments[0]?.fileIndex)]
      : sources[0];
    if (segments) {
      // Không fallback sang file đầu: làm vậy sẽ đưa toàn bộ PDF hỗn hợp vào sai hàng.
      const composed = await PdfConvert.composeSegmentsToPdf(
        payloadFiles,
        segments,
        item.documentName || file?.name || "tai-lieu"
      );
      file = { ...(file || {}), ...composed };
    } else if (sources.length > 1) {
      try {
        const merged = await PdfConvert.mergeToPdf(sources, item.documentName || sources[0].name);
        file = { ...sources[0], ...merged }; // giữ role, thay name/type/dataUrl
      } catch (e) {
        console.warn("[PdfConvert] Gộp PDF thất bại, đính file đầu:", e);
        file = sources[0];
      }
    }
    const newIndex = outFiles.length;
    outFiles.push(file);
    // Tên tệp cán bộ chọn: tệp gửi cổng có thể đã gộp/tách thành PDF tên khác — danh sách kết quả từng tệp
    // phải ghi tên gốc để cán bộ nhận ra.
    const sourceNames = (segments ? segments.map((s) => payloadFiles[Number(s?.fileIndex)]) : sources)
      .map((f) => f?.name).filter(Boolean);
    const rewritten = {
      ...item, fileIndex: newIndex, sourceFileIndexes: [newIndex], sourceNames: [...new Set(sourceNames)],
    };
    delete rewritten.sourceSegments;
    outAtts.push(rewritten);
  }
  return { files: outFiles, attachments: outAtts };
}

// ── Kết quả đính kèm theo từng tệp ──
// Câu lỗi kỹ thuật của engine (tiếng Việt có dấu) xếp về 6 nhóm; cán bộ chỉ thấy câu dễ hiểu bên dưới.
const ATTACH_FAIL_REASON_TEXT = {
  too_large: "Tệp vượt dung lượng cổng cho phép",
  corrupt: "Tệp bị hỏng, không mở được",
  portal: "Cổng chưa nhận tệp, vui lòng thử lại",
  network: "Mạng chập, chưa gửi được",
  no_slot: "Chưa tìm thấy mục phù hợp trên cổng",
  other: "Chưa đính kèm được, vui lòng thử lại",
};

function attachFailReason(text) {
  const raw = String(text || "");
  if (/dung lượng|vượt quá|quá lớn|\bMB\b|\b413\b/i.test(raw)) return "too_large";
  if (/không đọc được|bị hỏng|notreadable|could not be read|định dạng/i.test(raw)) return "corrupt";
  if (/mạng|kết nối|timeout|timed out|failed to fetch|\b50[0-4]\b|máy chủ/i.test(raw)) return "network";
  if (/không tìm thấy (dòng|thành phần|ô|input|nút|mục)|không mở được|không có ô upload|chưa thấy bảng|không thấy dòng/i
    .test(raw)) return "no_slot";
  if (/cổng chưa|cổng báo|chưa ghi nhận|chưa tải xong|không gắn được|không thêm được/i.test(raw)) return "portal";
  return "other";
}

const foldFileName = (name) => String(name || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "")
  .replace(/đ/gi, "d").toLowerCase().replace(/\.[a-z0-9]{2,5}$/, "").replace(/[^a-z0-9]+/g, " ").trim();

// Một dòng kế hoạch → tên tệp gốc (nhiều tệp gộp thì nối dấu phẩy) + tên giấy tờ đặt trên cổng.
function planFileEntry(item, files) {
  const names = (Array.isArray(item?.sourceNames) && item.sourceNames.length
    ? item.sourceNames : [files?.[item?.fileIndex]?.name || item?.fileName]).filter(Boolean);
  const name = [...new Set(names)].join(", ");
  const renamed = String(item?.documentName || "").trim();
  return { name: name || renamed, renamed: renamed && foldFileName(renamed) !== foldFileName(name) ? renamed : "" };
}

// Kết quả engine 1 tab → { attached, failed }. Engine ví giấy tờ trả failedFiles theo fileIndex; engine khác chỉ trả
// tên tệp đã lên trang → đối chiếu tên. Không đủ dữ liệu để biết tệp nào hỏng → null (giữ câu báo cũ).
function attachFileOutcome(attachments, files, res) {
  const rows = (attachments || []).filter((item) => item && !item.virtualCopy)
    .map((item) => ({ item, entry: planFileEntry(item, files) }));
  if (!rows.length) return null;
  const errorText = !res ? "chưa thấy bảng Thành phần hồ sơ" : [res.error, ...(res.errors || [])].filter(Boolean).join("; ");
  const failedAt = new Map();
  if (Array.isArray(res?.failedFiles)) {
    res.failedFiles.forEach((f) => failedAt.set(Number(f?.fileIndex), String(f?.error || errorText)));
  } else if (res && !errorText) {
    // Không lỗi nào → mọi tệp đã lên (hoặc đã có sẵn trên hồ sơ).
  } else if (!res || Array.isArray(res.fileNames) || Array.isArray(res.skippedNames)) {
    const landed = [...(res?.fileNames || []), ...(res?.skippedNames || [])].map(foldFileName).filter((x) => x.length >= 3);
    const hit = (name) => {
      const n = foldFileName(name);
      return n.length >= 3 && landed.some((l) => l.includes(n) || n.includes(l));
    };
    for (const { item, entry } of rows) {
      const candidates = [entry.renamed, files?.[item.fileIndex]?.name, ...String(entry.name).split(", ")];
      if (!candidates.some(hit)) failedAt.set(Number(item.fileIndex), errorText);
    }
  } else {
    return null;
  }
  const out = { attached: [], failed: [] };
  for (const { item, entry } of rows.slice(0, 200)) {
    if (failedAt.has(Number(item.fileIndex))) {
      out.failed.push({ ...entry, reason: attachFailReason(failedAt.get(Number(item.fileIndex))), item });
    } else {
      out.attached.push(entry);
    }
  }
  return out;
}

// Đa tab: mỗi hồ sơ (ordinal) là một bộ tệp; hồ sơ hỏng → mọi tệp của hồ sơ đó vào danh sách lỗi.
function splitDossierFiles(bundles) {
  return (bundles || []).map((bundle, index) => ({
    ordinal: index + 1,
    entries: (bundle.planItems || []).filter((item) => item && !item.virtualCopy)
      .map((item) => planFileEntry(item, bundle.files)),
  }));
}

// failures = [{ordinal, error}] (background ghi theo từng tab); hồ sơ không có trong failures là đã đính xong.
function splitFileOutcome(dossierFiles, failures) {
  if (!Array.isArray(dossierFiles) || !dossierFiles.length) return null;
  const many = dossierFiles.length > 1;
  const out = { attached: [], failed: [] };
  for (const dossier of dossierFiles) {
    const failure = (failures || []).find((f) => Number(f?.ordinal) === Number(dossier.ordinal));
    for (const entry of dossier.entries || []) {
      const row = { ...entry, ...(many ? { dossier: dossier.ordinal } : {}) };
      if (failure) out.failed.push({ ...row, reason: attachFailReason(failure.error || failure.code) });
      else out.attached.push(row);
    }
  }
  return out;
}

// Đăng ký hộ kinh doanh (cổng HkdOnline): luồng đính kèm nhiều postback → giao content chạy state machine.
async function runBusinessAttach(cfg, options) {
  const payloadFiles = await toPdfForAttach(buildPayloadFiles());
  if (!payloadFiles.length) return { error: "Chưa có file nào." };

  setStatus("Đang phân tích & phân loại tài liệu...", "info");
  if (cfg.supportsSplitDocuments) options.splitDocuments = !!attachSplitDocuments;
  const planRes = await api.attachmentPlan({
    procedure: cfg.key, options, files: payloadFiles, compressUpload: cfg.attachCompress === true,
  });
  console.log("[BE AttachmentPlan][HKD]", {
    attachments: planRes.attachments, extracted: planRes.extracted, errors: planRes.errors,
  });
  if (!(planRes.attachments || []).length) {
    // Lý do của BE vào "Xem chi tiết" (dạng error sẽ bị lọc thành câu chung khi dài / có ngoặc kép).
    const reasons = (Array.isArray(planRes.errors) ? planRes.errors : []).filter(Boolean);
    if (!reasons.length) return { error: "Backend chưa trả về kế hoạch đính kèm.", requestId: planRes.requestId };
    return { ok: true, warn: true, requestId: planRes.requestId, details: reasons,
      message: "Chưa đính kèm tệp nào vào hồ sơ — bấm Xem chi tiết để biết lý do." };
  }
  // Tệp nhiều giấy được BE chia theo trang (sourceSegments) → cắt PDF trước khi engine HkdOnline đính.
  const { files: attachFiles, attachments } = await applyMergeGroups(payloadFiles, planRes.attachments);

  const startRes = await sendToContent({
    action: "startAttachAllBusiness",
    files: attachFiles,
    attachments,
    businessDefaults: buildBusinessDefaults(currentUser),
  });
  if (startRes?.error) return startRes;
  return {
    ok: true,
    message: "Đang tự đính kèm hồ sơ (khai báo loại → tải file → gán loại → lưu). Đừng thao tác trên trang tới khi xong.",
  };
}

// File GỐC mà một mục kế hoạch lấy trang từ đó: sourceSegments (tách theo trang, có thể ghép trang
// nhiều file) > sourceFileIndexes (gộp nguyên file) > fileIndex.
function planItemSourceIndexes(item) {
  const segmentIndexes = Array.isArray(item?.sourceSegments)
    ? item.sourceSegments.map((segment) => Number(segment?.fileIndex)).filter(Number.isInteger)
    : [];
  if (segmentIndexes.length) return [...new Set(segmentIndexes)];
  if (Array.isArray(item?.sourceFileIndexes) && item.sourceFileIndexes.length) return item.sourceFileIndexes;
  return [item?.fileIndex];
}

// Gửi kế hoạch đính kèm xuống trang. File lớn (hợp đồng vài chục MB) → tổng payload base64 vượt giới hạn 64MiB của
// tabs.sendMessage → chuyển file qua chrome.storage.local (unlimitedStorage), chỉ gửi KEY; content.js đọc lại rồi xoá.
async function sendAttachPlan(procedure, files, attachments, mode) {
  const approxBytes = files.reduce((s, f) => s + String(f?.dataUrl || "").length, 0);
  let attachMsg = { action: "attachFilesByPlan", procedure, files, attachments, mode };
  let attachFilesKey = "";
  if (approxBytes > 45 * 1024 * 1024) {
    await sendToBackground({ action: "sweepStaleAttachFileKeys" });
    attachFilesKey = "__af_attach_files_" + Date.now();
    try {
      await chrome.storage.local.set({ [attachFilesKey]: { files } });
      attachMsg = { action: "attachFilesByPlan", procedure, attachments, mode, filesStorageKey: attachFilesKey };
    } catch (e) {
      attachFilesKey = ""; // ghi storage lỗi → gửi trực tiếp (có thể vẫn vượt nhưng còn cơ hội)
    }
  }
  const res = await sendToContent(attachMsg);
  if (attachFilesKey) { try { await chrome.storage.local.remove(attachFilesKey); } catch (e) { /* ignore */ } }
  return res;
}

async function runAttachmentPlanForCurrentFiles(options = {}) {
  const cfg = currentConfig();
  // Gắn ở ĐÂY (không ở từng call site) để mọi nhánh đính kèm — kể cả client-local split và
  // đăng ký kinh doanh — đều mang cùng một khóa hồ sơ. Thủ tục attach-only không gọi /process
  // nên đây là chỗ DUY NHẤT chấm được mốc bắt đầu cho nhóm đó.
  options.dossierId = ensureDossierId();
  if (cfg.key === "dang-ky-kinh-doanh") return await runBusinessAttach(cfg, options);
  const payloadFiles = await toPdfForAttach(buildPayloadFiles());
  if (!payloadFiles.length) return { error: "Chưa có file nào." };

  setStatus("Đang đọc thành phần hồ sơ trên trang...", "info");
  const ctxRes = await sendToContent({ action: "collectAttachmentContext", procedure: cfg.key });
  if (ctxRes?.error) return { error: ctxRes.error };
  if (ctxRes?.attachmentContext) options.attachmentContext = ctxRes.attachmentContext;

  // Case metadata-only: toàn bộ plan + đổi tên + chia tab chạy tại extension.
  // Backend chỉ nhận tên/type/size để ghi trace, KHÔNG nhận dataUrl hay binary file.
  if (isClientLocalSplitProcedure(cfg)) {
    // Ô tick "tách hồ sơ" quyết định: đa tab (mỗi file 1 hồ sơ) hay 1 tab (gộp vào hồ sơ hiện tại).
    // 1 file thì luôn 1 hồ sơ, không cần điều phối đa-tab.
    const splitOn = !!attachSplitMode && payloadFiles.length > 1;
    options.splitMode = splitOn;
    const local = buildClientLocalSplitPlan(payloadFiles, clientAttachmentCase(cfg), { merge: !splitOn });
    if (local.error) return { error: local.error };
    setStatus("Đang tạo mã hỗ trợ cho lượt đính kèm...", "info");
    const traceRes = await api.clientAttachmentTrace({
      procedure: cfg.key,
      options,
      files: local.files.map((file) => ({
        name: file.name,
        type: file.type || "application/octet-stream",
        role: file.role || "attachment",
        size: attachmentPayloadByteSize(file),
      })),
      attachments: local.attachments,
    });
    if (splitOn) {
      const localAttachRes = await attachSplitAcrossTabs(
        local.files,
        local.attachments,
        cfg.key,
        traceRes,
      );
      return {
        ...localAttachRes,
        requestId: localAttachRes?.requestId || traceRes?.requestId,
      };
    }
    // 1 tab (gộp): đính TẤT CẢ tài liệu vào hồ sơ hiện tại; file thứ 2 trở đi tự thêm thành phần mới.
    setStatus("Đang đính kèm tài liệu vào hồ sơ...", "info");
    const mergeMsg = await buildLocalMergeAttachMessage(cfg.key, local.files, local.attachments);
    const mergeRes = await sendToContent(mergeMsg.message);
    if (mergeMsg.storageKey) { try { await chrome.storage.local.remove(mergeMsg.storageKey); } catch (_) { /* ignore */ } }
    return {
      ...mergeRes,
      requestId: mergeRes?.requestId || traceRes?.requestId,
    };
  }

  // Gửi lựa chọn "tách hồ sơ" về BE để lưu vào trace (phục vụ thống kê tách/gộp).
  // Chỉ gắn với thủ tục có ô tick (chứng thực bản sao/chữ ký) — true/false theo người dùng chọn.
  if (isSplitEligibleProcedure()) options.splitMode = !!attachSplitMode;
  if (cfg.supportsSplitDocuments) options.splitDocuments = !!attachSplitDocuments;
  // Tệp lấy từ Ví cá nhân: BE gắn walletPick cho mục dùng nguyên tệp đó → content bấm "Chọn" trên dòng của ví.
  // index = vị trí trong payloadFiles (cùng thứ tự files[]).
  const walletFiles = files.map((it, index) => (it.fromWallet?.id ? { index, ...it.fromWallet } : null)).filter(Boolean);
  if (walletFiles.length) options.walletFiles = walletFiles;
  // Toggle "Không gộp giấy tờ" chỉ áp dụng riêng thủ tục phân chia di sản → BẬT = tách mỗi giấy tờ 1 dòng.
  if (cfg.key === ESTATE_SPLIT_PROCEDURE_KEY) options.splitDocuments = !!estateSplitAttachments;

  setStatus("Đang phân tích tài liệu đính kèm...", "info");
  const planRes = await api.attachmentPlan({
    procedure: cfg.key, options, files: payloadFiles, compressUpload: cfg.attachCompress === true,
  });
  console.log("[BE AttachmentPlan]", {
    attachments: planRes.attachments,
    extracted: planRes.extracted,
    stats: planRes.stats,
    errors: planRes.errors,
  });
  const rawAttachments = planRes.attachments || [];
  // Ô trên trang kê khai mà bước đính kèm gắn luôn (hộ chiếu 1.001456: ảnh chân dung 4x6 vào ô filename46) — cán bộ
  // bấm "Đính kèm" mà không điền lại vẫn có ảnh. Gắn TRƯỚC khi đính tệp vào Thành phần hồ sơ.
  const pageFill = await fillAttachPageFields(cfg.key, planRes.pageFields);
  // Kế hoạch rỗng CÓ CHỦ Ý theo cấu hình tài khoản (vd TTHN Đông Hà chỉ đính ủy quyền, hồ sơ không có) → xong.
  if (!rawAttachments.length && planRes.nothingToAttach === true) {
    return pageFill ? { ok: true, warn: !pageFill.ok, message: pageFill.note } : { ok: true, message: "" };
  }
  if (!rawAttachments.length) {
    // Backend trả lý do cụ thể trong errors (vd hồ sơ chưa có hộ chiếu cũ, không tìm thấy giấy chứng sinh) → đưa
    // vào "Xem chi tiết". KHÔNG trả về dạng error: setStatus("err") lọc câu > 160 ký tự / có ngoặc kép thành câu
    // chung "Không thực hiện được thao tác", người dùng mất hẳn lý do.
    const reasons = (Array.isArray(planRes.errors) ? planRes.errors : []).filter(Boolean);
    if (!reasons.length && !pageFill) {
      return { error: "Backend chưa trả về kế hoạch đính kèm file.", requestId: planRes.requestId };
    }
    return { ok: true, warn: true, requestId: planRes.requestId, details: reasons,
      message: (pageFill ? `${pageFill.note}\n` : "")
        + "Chưa đính kèm tệp nào vào hồ sơ — bấm Xem chi tiết để biết lý do." };
  }

  // Cổng giới hạn dung lượng (DVC quốc gia mới < 2 MB): BE trả bản nén thay tệp gốc, OCR đã đọc bản gốc.
  const shrunkFiles = applyReplaceFiles(payloadFiles, planRes.replaceFiles);

  // GỘP file theo kế hoạch (CCCD mặt trước/sau → 1 PDF) trước khi gửi content.
  const { files: sendFiles, attachments } = await applyMergeGroups(shrunkFiles, rawAttachments);

  // Chế độ TÁCH HỒ SƠ (split): mỗi tài liệu 1 hồ sơ riêng → điều phối đa-tab.
  if (attachSplitMode && isSplitEligibleProcedure() && sendFiles.length > 1) {
    return await attachSplitAcrossTabs(sendFiles, attachments, cfg.key, planRes);
  }

  // Hotfix Hải Châu (Đà Nẵng) — merge 1 tab: chèn 1 file ẢO vào STT1 (BE đã đẩy giấy tờ thật xuống dòng
  // "Thêm thành phần"). Directive `stt1VirtualCopy` chỉ có với tài khoản Hải Châu → account khác không đổi.
  let sendAttachments = attachments;
  if (planRes.stt1VirtualCopy) {
    const src = attachments.find((a) => a && Number.isInteger(a.fileIndex) && sendFiles[a.fileIndex]) || attachments[0];
    const virtual = buildStt1VirtualItem(planRes.stt1VirtualCopy, src, sendFiles);
    if (virtual) sendAttachments = [virtual, ...attachments];
  }

  setStatus("Đang đính kèm file vào hồ sơ...", "info");
  const attachMode = attachSplitMode && isSplitEligibleProcedure() ? "split" : "merge";
  const attachRes = await sendAttachPlan(cfg.key, sendFiles, sendAttachments, attachMode);
  // Danh sách từng tệp (tên gốc, tên đổi, lý do dễ hiểu) thay cho câu lỗi kỹ thuật của engine.
  const attachFiles = attachFileOutcome(sendAttachments, sendFiles, attachRes);
  const attachRetry = { procedure: cfg.key, files: sendFiles };
  if (attachRes?.error && attachFiles?.failed.length) {
    return { ok: true, warn: true, message: attachSummaryMessage(attachFiles), attachFiles, attachRetry,
      requestId: planRes.requestId, details: planRes.errors || [] };
  }
  // Kèm mã hỗ trợ (BE đã tạo trace dù đính kèm phía trang lỗi) để cán bộ báo lỗi có mã tra.
  if (attachRes?.error) return { ...attachRes, requestId: planRes.requestId };

  const names = (attachRes?.fileNames || []).join(", ");
  const skippedNames = (attachRes?.skippedNames || []).join(", ");
  const attachedCount = Number.isInteger(attachRes?.attached) ? attachRes.attached : sendFiles.length;
  const skippedCount = Number.isInteger(attachRes?.skipped) ? attachRes.skipped : 0;

  // Người dùng tải `payloadFiles.length` file GỐC; BE có thể GỘP nhiều file thành 1 nhóm (1 PDF) hoặc
  // TÁCH một file thành nhiều tài liệu theo trang (sourceSegments) → còn `sendFiles.length` nhóm. Phải
  // báo rõ số file gốc + gộp/tách thành nhóm nào, tránh hiểu nhầm "4/4" là đã mất 3 file. Không gộp
  // không tách thì giữ câu cũ cho gọn.
  const uploadedCount = payloadFiles.length;
  const hasRecomposedDocuments = (rawAttachments || []).some((item) =>
    (Array.isArray(item?.sourceSegments) && item.sourceSegments.length > 0) ||
    (Array.isArray(item?.sourceFileIndexes) && item.sourceFileIndexes.length > 1)
  );
  const transformLabel = uploadedCount > sendFiles.length
    ? "gộp thành"
    : uploadedCount < sendFiles.length
      ? "tách thành"
      : "xử lý thành";
  let msg = hasRecomposedDocuments
    ? `Đã tải lên ${uploadedCount} file, ${transformLabel} ${sendFiles.length} nhóm hồ sơ; đã đính kèm ${attachedCount}/${sendFiles.length} nhóm.`
    : `Đã đính kèm ${attachedCount}/${sendFiles.length} file vào hồ sơ.`;
  // Có danh sách từng tệp → câu chính chỉ còn tóm tắt; tên tệp, tệp đã có, tệp lỗi nằm trong khối "Xem chi tiết".
  if (attachFiles) {
    msg = attachSummaryMessage(attachFiles);
  } else if (hasRecomposedDocuments) {
    // Liệt kê từng nhóm gồm những file gốc nào theo contract TRƯỚC khi FE tách/gộp PDF.
    const groupLines = (rawAttachments || [])
      .map((a) => {
        const src = planItemSourceIndexes(a);
        const srcNames = src.map((i) => payloadFiles[i]?.name).filter(Boolean).join(" + ");
        return srcNames ? `• ${a.documentName || "Hồ sơ"} ← ${srcNames}` : "";
      })
      .filter(Boolean);
    if (groupLines.length) msg += `\n${groupLines.join("\n")}`;
  } else if (names) {
    msg += `\n${names}`;
  }
  if (skippedCount && !attachFiles) msg += `\nBỏ qua ${skippedCount} file đã có trong hồ sơ.`;
  if (skippedNames && !attachFiles) msg += `\nĐã có: ${skippedNames}`;
  const failedNames = (attachRes?.failedNames || []).join(", ");
  if (failedNames && !attachFiles) msg += `\nKhông đính kèm được, đã bỏ qua: ${failedNames}`;
  // Tệp BỊ LOẠI TỪ ĐẦU: planner bỏ tệp vượt trần dung lượng của cổng (Lào Cai 6 MB) TRƯỚC khi OCR nên
  // nó không có mặt trong kế hoạch, và số "đã đính kèm x/x" vẫn đẹp. Trước đây chỉ ghi console →
  // cán bộ đọc "Đã đính kèm 9/9 file" rồi bấm nộp, trong khi hồ sơ thiếu hẳn Giấy chứng nhận.
  // Nhận ra bằng cách soi tệp nào KHÔNG được mục kế hoạch nào tham chiếu. Tệp bị bỏ có chủ đích
  // (CCCD — planner ghi vào extracted.classified) thì không tính, để hồ sơ bình thường vẫn dọn được.
  const droppedNames = (() => {
    const used = new Set();
    for (const item of rawAttachments) {
      for (const i of planItemSourceIndexes(item)) if (Number.isInteger(i)) used.add(i);
    }
    const classified = planRes.extracted?.classified;
    // Pipeline không khai classified → không phân biệt được "bỏ có chủ đích" với "bị loại" → im lặng
    // như cũ, không làm phiền các thủ tục khác.
    if (!Array.isArray(classified)) return [];
    const known = new Set(classified.map((c) => String(c?.fileName || "")));
    return payloadFiles
      .map((file, i) => (used.has(i) || known.has(String(file?.name || "")) ? "" : file?.name || ""))
      .filter(Boolean);
  })();
  if (droppedNames.length) {
    msg += `\n⚠ CHƯA vào hồ sơ ${droppedNames.length} tệp (thường do vượt dung lượng cổng cho phép):`
      + `\n${droppedNames.join(", ")}`
      + "\nHãy giảm DPI/quét lại cho nhẹ bớt rồi đính kèm lại — cổng cũng không nhận tệp quá nặng.";
  }
  // errors[] từ BE có thể chứa chi tiết kỹ thuật → đưa xuống "Xem chi tiết", KHÔNG nối thô vào câu chính.
  if (planRes.errors?.length) console.warn("[AutoFill-Attach] Cảnh báo xử lý:", planRes.errors);
  // Đính chưa đủ (attachedCount < số nhóm) hoặc có tệp bị loại → cảnh báo (warn) thay vì báo thành công
  // trọn vẹn.
  // notes[] = engine phải đi đường dự phòng (vd không thêm được dòng qua "Thêm giấy tờ" nên đính chung
  // vào dòng khác) — tệp đã lên nhưng cán bộ còn việc phải làm tay.
  const attachNotes = (attachRes?.notes || []).filter(Boolean);
  if (attachNotes.length) msg += `\n⚠ ${attachNotes.join("\n⚠ ")}`;
  if (pageFill) msg += `\n${pageFill.note}`;
  const warn = attachedCount < sendFiles.length || droppedNames.length > 0 || attachNotes.length > 0
    || !!attachFiles?.failed.length || (!!pageFill && !pageFill.ok);
  // errors[] của ENGINE đính kèm nói rõ dòng nào trượt ("Không khớp thành phần …", "Chỉ lên được 0/1
  // tệp …"). Trước đây bị nuốt hoàn toàn nên cán bộ thấy "đã đính kèm" mà hồ sơ vẫn thiếu.
  const attachErrors = (attachRes?.errors || []).filter(Boolean);
  if (attachErrors.length) {
    console.warn("[AutoFill-Attach] Lỗi khi gắn file vào trang:", attachErrors);
    if (warn && !attachFiles) msg += `\nChưa xong: ${attachErrors.join("; ")}`;
  }
  const toastMessage = warn
    ? "Đã xử lý xong bước đính kèm. Vui lòng rà soát hồ sơ."
    : "Đã đính kèm xong hồ sơ.";
  await showPageToast(toastMessage, warn ? "warn" : "success");
  return { ok: true, message: msg, warn, requestId: planRes.requestId, details: planRes.errors || [],
    ...(attachFiles ? { attachFiles, attachRetry } : {}) };
}

// Lấy plan item của BE cho file thứ `origIndex`, rồi đổi sang vị trí của file trong bundle gửi cho tab.
// sourceFileIndexes là fallback khi PdfConvert chưa gộp được nhiều mặt giấy tùy thân.
function planItemForFile(attachments, origIndex, file, bundleIndex = 0) {
  const it = (attachments || []).find((a) => a && a.fileIndex === origIndex) ||
    (attachments || []).find((a) => Array.isArray(a?.sourceFileIndexes) && a.sourceFileIndexes.includes(origIndex)) ||
    {};
  return {
    ...it,
    fileIndex: bundleIndex,
    fileName: file?.name || it.fileName,
    documentName: it.documentName || file?.name,
    detectedType: it.detectedType || it.documentName || file?.name,
  };
}

function attachmentPayloadByteSize(file) {
  const dataUrl = String(file?.dataUrl || "");
  const comma = dataUrl.indexOf(",");
  const payload = comma >= 0 ? dataUrl.slice(comma + 1) : dataUrl;
  if (!payload) return 0;
  const padding = payload.endsWith("==") ? 2 : payload.endsWith("=") ? 1 : 0;
  return Math.max(Math.floor(payload.length * 3 / 4) - padding, 0);
}

function clientLocalDocumentName(fileName) {
  const raw = String(fileName || "");
  const dot = raw.lastIndexOf(".");
  const stem = dot > 0 ? raw.slice(0, dot) : raw;
  const normalized = stem
    .normalize("NFC")
    .replace(/[^\p{L}\p{N}_\-\s]+/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
  // Cổng dùng Zod string.max(50), tức giới hạn theo JS string.length.
  return (normalized || "Ban_dich_va_giay_to_can_dich").slice(0, 50).trim();
}

function clientLocalFileExtension(fileName) {
  const match = String(fileName || "").match(/(\.[^.\s]+)$/);
  return match ? match[1] : "";
}

// merge=false (đa tab): mỗi file 1 hồ sơ/tab riêng — appendOnOccupied:false (mỗi tab ô trống, đính 1 file).
// merge=true (1 tab): tất cả file vào CÙNG hồ sơ hiện tại — appendOnOccupied:true để file thứ 2 trở đi
// tự thêm thành phần mới trong cùng hồ sơ (giống chứng thực bản sao/chữ ký gộp).
function buildClientLocalSplitPlan(payloadFiles, config, { merge = false } = {}) {
  const componentName = String(config?.componentName || "").trim();
  const componentIndex = Number(config?.componentIndex);
  if (!componentName || !Number.isInteger(componentIndex) || componentIndex < 1) {
    return { error: "Cấu hình thành phần hồ sơ đính kèm cục bộ không hợp lệ." };
  }

  const files = [];
  const attachments = [];
  for (let index = 0; index < payloadFiles.length; index++) {
    const source = payloadFiles[index];
    const documentName = clientLocalDocumentName(source?.name);
    const safeFileName = documentName + clientLocalFileExtension(source?.name);
    const file = { ...source, name: safeFileName, originalName: source?.name || safeFileName };
    files.push(file);
    attachments.push({
      fileIndex: index,
      fileName: safeFileName,
      documentName,
      componentName,
      componentIndex,
      target: "existing",
      needsAddComponent: false,
      appendOnOccupied: merge,
      detectedType: componentName,
      // Nếu tên bản dịch có chữ CCCD vẫn phải vào hàng 1; không được áp heuristic giấy tùy thân.
      forceFirstRow: true,
    });
  }
  return { files, attachments };
}

// Gửi lệnh đính kèm 1 tab (gộp) cho case local (CTV bản dịch). File lớn → chuyển qua
// chrome.storage.local để tránh vượt trần 64 MiB của tabs.sendMessage (giống nhánh đính kèm thường).
async function buildLocalMergeAttachMessage(procedure, files, attachments) {
  const approxBytes = files.reduce((sum, file) => sum + String(file?.dataUrl || "").length, 0);
  if (approxBytes > 45 * 1024 * 1024) {
    await sendToBackground({ action: "sweepStaleAttachFileKeys" });
    const storageKey = "__af_attach_files_" + Date.now();
    try {
      await chrome.storage.local.set({ [storageKey]: { files } });
      return {
        message: { action: "attachFilesByPlan", procedure, attachments, mode: "merge", filesStorageKey: storageKey },
        storageKey,
      };
    } catch (_) { /* ghi storage lỗi → gửi trực tiếp bên dưới */ }
  }
  return {
    message: { action: "attachFilesByPlan", procedure, files, attachments, mode: "merge" },
    storageKey: "",
  };
}

function isSignatureIdentityPlanItem(item) {
  if (item?.bundleRole === "identity") return true;
  if (item?.bundleRole === "signature_document") return false;
  return Number(item?.componentIndex) === 2;
}

async function buildSignatureSplitBundles(payloadFiles, attachments) {
  const entries = payloadFiles.map((file, index) => ({
    file,
    planItem: planItemForFile(attachments, index, file),
  }));
  const identityEntries = entries.filter((entry) => isSignatureIdentityPlanItem(entry.planItem));
  const documentEntries = entries.filter((entry) => !isSignatureIdentityPlanItem(entry.planItem));
  if (!documentEntries.length) {
    return { error: "Không tìm thấy giấy tờ, văn bản cần chứng thực chữ ký để đính vào STT1." };
  }

  const hasBundleContract = entries.some((entry) =>
    entry.planItem?.bundleId || entry.planItem?.bundleRole || entry.planItem?.identityScope);
  if (hasBundleContract) {
    // Tệp không có quan hệ hồ sơ (vd giấy tùy thân không khớp người ký nào) thì BỎ RIÊNG tệp đó rồi
    // đính tiếp phần còn lại. Trước đây hủy cả lượt: hỏng 1 tệp là mất sạch, mà kế hoạch được phát
    // lại y nguyên nên thử lại hỏng mãi (sự cố Nghĩa Hưng 21/09/2026, bản Handfree cùng bệnh).
    const usable = entries.filter((entry) => entry.planItem?.bundleId
      && ["signature_document", "identity"].includes(entry.planItem?.bundleRole));
    const skippedNames = entries.filter((entry) => !usable.includes(entry))
      .map((entry) => entry.file?.name || entry.planItem?.fileName || "một tệp");
    if (!usable.some((entry) => entry.planItem.bundleRole === "signature_document")) {
      return { error: "Kế hoạch nhiều hồ sơ không có giấy tờ, văn bản cần chứng thực chữ ký." };
    }
    if (skippedNames.length) {
      console.warn("[AutoFill-Split] bỏ tệp không có quan hệ hồ sơ:", skippedNames);
    }

    const bundleOrder = [];
    const grouped = new Map();
    for (const entry of usable) {
      const bundleId = String(entry.planItem.bundleId);
      if (!grouped.has(bundleId)) grouped.set(bundleId, []);
      grouped.get(bundleId).push(entry);
      if (entry.planItem.bundleRole === "signature_document" && !bundleOrder.includes(bundleId)) {
        bundleOrder.push(bundleId);
      }
    }
    if (bundleOrder.length !== grouped.size) {
      return { error: "Có bundle giấy tờ tùy thân nhưng thiếu văn bản cần chứng thực chữ ký." };
    }

    const bundles = [];
    for (const bundleId of bundleOrder) {
      const group = grouped.get(bundleId) || [];
      const documents = group.filter((entry) => entry.planItem.bundleRole === "signature_document");
      const identities = group.filter((entry) => entry.planItem.bundleRole === "identity");
      if (documents.length !== 1) {
        return { error: `Bundle ${bundleId} phải có đúng một văn bản cần chứng thực chữ ký.` };
      }
      if (identities.length > 1) {
        return { error: `Bundle ${bundleId} có nhiều nhóm giấy tờ tùy thân chưa được backend gộp.` };
      }

      const ordered = [...documents, ...identities];
      const files = ordered.map((entry) => entry.file);
      const planItems = ordered.map((entry, bundleIndex) => ({
        ...entry.planItem,
        fileIndex: bundleIndex,
        sourceFileIndexes: [bundleIndex],
        fileName: entry.file?.name || entry.planItem.fileName,
        documentName: entry.planItem.documentName || entry.file?.name,
        target: "existing",
        componentIndex: entry.planItem.bundleRole === "identity" ? 2 : 1,
        needsAddComponent: false,
        appendOnOccupied: false,
      }));
      bundles.push({ files, planItems });
    }
    return { bundles, skippedNames };
  }

  // Contract cũ chỉ an toàn khi có tối đa một identity dùng chung. Nhiều identity nhưng không có
  // bundleId không đủ dữ liệu để biết file nào thuộc người ký nào, nên phải dừng thay vì gộp liều.
  if (identityEntries.length > 1) {
    return { error: "Backend chưa trả quan hệ ghép hồ sơ cho nhiều giấy tờ tùy thân." };
  }

  let sharedIdentityFile = null;
  let sharedIdentityPlan = null;
  if (identityEntries.length) {
    const firstIdentity = identityEntries[0];
    sharedIdentityFile = firstIdentity.file;
    sharedIdentityPlan = firstIdentity.planItem;
  }

  return {
    bundles: documentEntries.map((entry, bundleIndex) => {
      const files = [entry.file];
      const planItems = [planItemForFile([entry.planItem], 0, entry.file, 0)];
      // CCCD chỉ thuộc hồ sơ/tab đầu tiên. Các bundle đưa vào queue từ tab thứ hai trở đi
      // chỉ có đúng một giấy tờ STT1, không lặp giấy tùy thân sang hồ sơ mới.
      if (bundleIndex === 0 && sharedIdentityFile && sharedIdentityPlan) {
        files.push(sharedIdentityFile);
        planItems.push({
          ...sharedIdentityPlan,
          fileIndex: 1,
          sourceFileIndexes: [1],
          fileName: sharedIdentityFile.name || sharedIdentityPlan.fileName,
          target: "existing",
          componentIndex: 2,
          needsAddComponent: false,
          appendOnOccupied: false,
        });
      }
      return { files, planItems };
    }),
  };
}

// Hotfix Hải Châu (Đà Nẵng) — Chứng thực bản sao: BE ra directive `stt1VirtualCopy` và đã đẩy HẾT giấy tờ
// thật xuống dòng "Thêm thành phần" (target=new). Ô cố định STT1 cần 1 file ẢO = COPY (DÙNG LẠI byte, đổi
// tên) của 1 file thật. Trả về plan item ảo (cờ `virtualCopy`) trỏ tới ĐÚNG fileIndex của file nguồn nên
// KHÔNG tốn payload. No-op (null) cho mọi tài khoản/thủ tục khác (directive không có).
function buildStt1VirtualItem(directive, source, files) {
  if (!directive || !source) return null;
  const idx = Number.isInteger(source.fileIndex) ? source.fileIndex : -1;
  if (idx < 0 || !Array.isArray(files) || !files[idx]) return null;
  const srcName = files[idx]?.name || source.documentName || "tai-lieu";
  return {
    ...source,
    virtualCopy: true,
    target: "existing",
    componentIndex: directive.componentIndex || 1,
    componentName: directive.componentName || source.componentName || "",
    needsAddComponent: false,
    appendOnOccupied: false,
    documentName: directive.documentName || srcName,
    fileIndex: idx,
    sourceFileIndexes: [idx],
    fileName: srcName,
  };
}

function buildDefaultSplitBundles(payloadFiles, attachments, stt1Virtual = null) {
  return payloadFiles.map((file, index) => {
    const real = planItemForFile(attachments, index, file, 0);
    const planItems = [real];
    // Hải Châu: mỗi tab thêm 1 file ẢO vào STT1 = copy chính file của tab (real.fileIndex = 0 trong bundle).
    if (stt1Virtual) {
      const virtual = buildStt1VirtualItem(stt1Virtual, real, [file]);
      if (virtual) planItems.push(virtual);
    }
    return { files: [file], planItems };
  });
}

// Tách hồ sơ: bundle[0] → tab hiện tại; bundle[1..] → hàng đợi tuần tự, mỗi lần chỉ 1 tab active.
// Riêng chứng thực chữ ký: ưu tiên bundleId từ BE; identity shared chỉ có ở bundle đầu, identity
// matched đi theo đúng người ký. Contract cũ chỉ fallback cho tối đa một identity dùng chung.
async function attachSplitAcrossTabs(payloadFiles, attachments, procedure, planRes) {
  const built = procedure === "chung-thuc-chu-ky"
    ? await buildSignatureSplitBundles(payloadFiles, attachments)
    : { bundles: buildDefaultSplitBundles(payloadFiles, attachments, planRes?.stt1VirtualCopy) };
  if (built.error) return built;
  if (built.skippedNames?.length) {
    showPageToast(`Bỏ qua ${built.skippedNames.length} tệp chưa xếp được vào hồ sơ nào: `
      + built.skippedNames.join(", "), "warn");
  }
  const bundles = built.bundles || [];
  if (!bundles.length) return { error: "Không có tài liệu để tách hồ sơ." };
  const firstBundle = bundles[0];
  const rest = bundles.slice(1);
  const dossierFiles = splitDossierFiles(bundles);
  const originTabId = await getTargetTabId();
  splitProgressOriginTabId = originTabId || splitProgressOriginTabId;
  activeSplitRunId = null;
  await sendToBackground({ action: "clearAllPendingAttach" }); // dọn hàng đợi cũ

  // URL hồ sơ SẠCH (chỉ giữ maThuTuc/tinhThanhId) — lấy TRƯỚC khi đính để tab mới là hồ sơ MỚI.
  const urlRes = await sendToContent({ action: "getDossierUrl" });
  const dossierUrl = urlRes?.url;
  if (!dossierUrl) {
    return { error: "Không lấy được URL hồ sơ để mở tab mới. Hãy mở đúng trang nộp hồ sơ chứng thực." };
  }

  // Bundle đầu → tab hiện tại.
  setStatus("Đang đính kèm tài liệu 1 vào hồ sơ hiện tại...", "info");
  const firstRes = await sendToContent({
    action: "attachFilesByPlan",
    procedure,
    files: firstBundle.files,
    attachments: firstBundle.planItems,
    mode: "split",
  });
  let currentTabRecovery = null;
  if (firstRes?.error) {
    if (!SPLIT_RELOADABLE_WALLET_CODES.has(String(firstRes.code || ""))) {
      // Một hồ sơ duy nhất = như đính 1 tab: báo đúng tệp lỗi thay cho câu lỗi kỹ thuật.
      const files = !rest.length ? attachFileOutcome(firstBundle.planItems, firstBundle.files, firstRes) : null;
      if (files?.failed.length) {
        return { ok: true, warn: true, message: attachSummaryMessage(files), attachFiles: files,
          requestId: planRes?.requestId };
      }
      return firstRes;
    }
    const tabId = await getTargetTabId();
    const staged = await sendToBackground({
      action: "stageDossierTabAttach",
      tabId,
      files: firstBundle.files,
      attachments: firstBundle.planItems,
      procedure,
      recoveryCode: firstRes.code,
    });
    if (staged?.error) return { error: staged.error, code: firstRes.code };
    currentTabRecovery = { tabId, code: firstRes.code };
  }

  // Không mở đồng thời: background chỉ tạo tab kế tiếp sau khi tab active báo thành công/thất bại.
  // Cả bản sao và chữ ký đều đi qua cùng queue này; khác nhau chỉ ở nội dung từng bundle.
  let queueRes = { ok: true, remaining: 0 };
  let splitRunId = null;
  if (rest.length) {
    splitRunId = globalThis.crypto?.randomUUID?.() || `split-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    activeSplitRunId = splitRunId;
    const queueItems = rest.map((bundle, index) => ({
      ordinal: index + 2,
      url: dossierUrl,
      files: bundle.files,
      attachments: bundle.planItems,
      procedure,
      // Tab mới là hồ sơ KHÁC trên cổng nhưng vẫn thuộc cùng LƯỢT đính kèm này → dùng CHUNG
      // khóa. Số hồ sơ đếm bằng số sự kiện nộp, nên mỗi tab bấm nộp là một sự kiện trên khóa
      // này. Không mang theo thì tab mới không có session → cú bấm bị bỏ im lặng.
      dossierId,
    }));
    try {
      await sendToBackground({ action: "sweepStaleAttachFileKeys" });
      await chrome.storage.local.set({
        [SPLIT_ATTACH_QUEUE_STAGE_KEY]: { items: queueItems, stagedAt: Date.now() },
        [SPLIT_ATTACH_FILES_KEY]: { runId: splitRunId, dossierFiles },
      });
      // Chỉ gửi key nhẹ qua runtime message; tuyệt đối không nhét dataUrl của cả queue vào message.
      queueRes = await sendToBackground({
        action: "startSplitAttachQueue",
        waitForTabId: currentTabRecovery?.tabId || null,
        itemsStorageKey: SPLIT_ATTACH_QUEUE_STAGE_KEY,
        runId: splitRunId,
        originTabId,
        procedure,
        totalBundles: bundles.length,
        initialCompleted: currentTabRecovery ? 0 : 1,
        initialSucceeded: currentTabRecovery ? 0 : 1,
      });
    } catch (e) {
      queueRes = { error: e?.message || String(e) };
    } finally {
      // Background cũng xóa sau khi nhận; popup xóa lần nữa để dọn khi message thất bại giữa chừng.
      try { await chrome.storage.local.remove(SPLIT_ATTACH_QUEUE_STAGE_KEY); } catch (_) { /* ignore */ }
    }
    if (queueRes?.error) {
      activeSplitRunId = null;
      await sendToBackground({ action: "clearAllPendingAttach" });
      return { error: friendlySplitQueueError(queueRes.error) };
    }
  }

  // Khi tab đầu lỗi modal, queue chờ chính tab đó. Reload xong, content báo terminal thì background
  // mới được tạo tab thứ hai; popup bị hủy bởi reload cũng không làm mất tiến trình.
  if (currentTabRecovery) {
    const reloadRes = await sendToBackground({
      action: "reloadDossierTabAttach",
      tabId: currentTabRecovery.tabId,
    });
    if (reloadRes?.error) {
      return { error: `Không tải lại được tab hiện tại để phục hồi modal: ${reloadRes.error}` };
    }
  }

  let msg = `Đã đính kèm thành công 1/1 hồ sơ.`;
  let msgType = "ok";
  if (splitRunId) {
    try {
      const stored = await chrome.storage.local.get(SPLIT_ATTACH_PROGRESS_KEY);
      const progress = stored?.[SPLIT_ATTACH_PROGRESS_KEY];
      const presentation = progress?.runId === splitRunId ? splitProgressPresentation(progress) : null;
      msg = presentation?.message || (currentTabRecovery
        ? `Đang xử lý hồ sơ 1/${bundles.length}…`
        : `Đã đính kèm 1/${bundles.length} hồ sơ.\nĐang xử lý hồ sơ 2/${bundles.length}…`);
      msgType = presentation?.type || "info";
    } catch (_) {
      msg = currentTabRecovery
        ? `Đang xử lý hồ sơ 1/${bundles.length}…`
        : `Đã đính kèm 1/${bundles.length} hồ sơ.\nĐang xử lý hồ sơ 2/${bundles.length}…`;
      msgType = "info";
    }
  }
  if (planRes?.errors?.length) console.warn("[AutoFill-Attach] Cảnh báo xử lý:", planRes.errors);
  if (!currentTabRecovery) await showPageToast("Đã đính kèm xong hồ sơ hiện tại.", "success");
  // Một hồ sơ duy nhất đã xong ngay tại tab này → kèm danh sách tệp để xem chi tiết như đính 1 tab.
  const singleFiles = !splitRunId && !currentTabRecovery
    ? attachFileOutcome(firstBundle.planItems, firstBundle.files, firstRes) : null;
  return {
    ok: true,
    message: singleFiles ? attachSummaryMessage(singleFiles) : msg,
    warn: msgType === "warn" || !!singleFiles?.failed.length,
    inProgress: msgType === "info",
    requestId: planRes?.requestId,
    ...(singleFiles ? { attachFiles: singleFiles } : {}),
  };
}

// ===== BƯỚC CHẤP THUẬN XỬ LÝ DỮ LIỆU (PDPL) =====
// Mỗi PHIÊN đồng ý 1 lần: gate ở ocrBtn/attachStepBtn. Đồng ý → BE lưu bằng chứng PDF → view-result
// (CHƯA fill) → "Về màn hình" → bấm lại mới điền thật. Reset khi "Tạo phiên mới".
// v1.1 (12/09/2026): đổi tên hệ thống trong lời xin phép thành "Trợ lý nhân dân".
// Đổi số khi SỬA nội dung xin phép (phạm vi/lời cam kết) — bằng chứng đã ký giữ số cũ.
// Nội dung thẻ lấy từ BE (loadConsentNotice); số + chữ viết sẵn ở đây và popup.html chỉ dùng khi tải lỗi.
const CONSENT_VERSION = "v1.2";
// 2 kho grants: (1) theo PHIÊN/tab — reset khi "Tạo phiên mới"; (2) theo NGƯỜI (CCCD) — TOÀN CỤC, BỀN
// qua phiên vì consent gắn theo (người + thủ tục): cùng CCCD làm lại đúng thủ tục thì không hỏi lại.
const CONSENT_KEY = "autofill_consent_" + (EMBEDDED_TAB_ID ?? "popup");
const CONSENT_CCCD_KEY = "autofill_consent_cccd";
const CONSENT_STATEMENTS = [
  "Tôi đã đọc, hiểu phạm vi giấy tờ, thông tin được xử lý và mục đích nêu trên; đồng ý cho Trợ lý nhân dân đọc, xử lý và tự động điền dữ liệu vào biểu mẫu.",
  "Tôi xác nhận tự chịu trách nhiệm về tính chính xác, hợp pháp của các thông tin nêu trên và về việc thực hiện thủ tục hành chính của mình.",
];
// Mục TÙY CHỌN (không chặn nút Đồng ý): xin lưu data lần xử lý khi điền lỗi để tối ưu hệ thống.
const CONSENT_OPTIMIZE_STATEMENT =
  "Khi hệ thống điền bị lỗi hoặc thiếu sót, tôi đồng ý cho Trợ lý lưu lại dữ liệu của lần xử lý này để phân tích, cải thiện và tối ưu hệ thống.";
const CONSENT_DOCS = [
  "Giấy tờ tùy thân (căn cước công dân/căn cước) của người liên quan trong hồ sơ",
  "Giấy tờ hộ tịch, giấy tờ phù hợp với thủ tục đang thực hiện",
  "Các tài liệu khác bạn chủ động tải lên cho hồ sơ này",
];
// Consent theo (người + thủ tục): key = "cccd:<CCCD tài khoản VNeID>|<mã thủ tục>" (bền qua phiên), hoặc
// "session|<mã thủ tục>" khi cổng không đọc được CCCD (reset khi "Tạo phiên mới").
let consentGrants = {};            // { "<key>": { logId, at } }
let currentConsentContext = null;  // {key, principal, proc} của lượt đang xét — acceptConsent lưu đúng key

const csViews = {
  main: document.getElementById("view-main"),
  consent: document.getElementById("view-consent"),
  result: document.getElementById("view-result"),
  legal: document.getElementById("view-legal"),
  rating: document.getElementById("view-rating"),
};
function showView(which) {
  for (const [k, el] of Object.entries(csViews)) if (el) el.hidden = k !== which;
}

// ── Đánh giá trải nghiệm sau khi bấm nộp hồ sơ ─────────────────────────────────────────────
// Câu chữ do BE cấp (dùng chung Handfree); BE bản cũ không trả → RATING_CARD rỗng → tắt lặng lẽ.
let RATING_CARD = null;
const RATING_PENDING_KEY = "autofill_rating_pending";
const RATING_DONE_KEY = "autofill_rating_done";
const RATING_DONE_MAX = 200;
// Sổ đếm tab của lượt đính tách — background ghi (SPLIT_SUBMIT_KEY), sửa thì sửa cả hai.
const SPLIT_SUBMIT_KEY = "autofill_split_submit";
// Mặt cười theo mức: 5 → 1. Vẽ bằng SVG thay vì emoji để cùng nét trên mọi máy cán bộ.
const RATING_FACE_COLOR = { 5: "#12a06a", 4: "#4aa96c", 3: "#c79a2b", 2: "#d97036", 1: "#cf4b3f" };
function ratingFaceSvg(v) {
  const mouth = v >= 4 ? "M8.5 14.5c1 1.6 2.2 2.4 3.5 2.4s2.5-.8 3.5-2.4"
    : v === 3 ? "M8.5 15h7"
      : "M8.5 16.6c1-1.6 2.2-2.4 3.5-2.4s2.5.8 3.5 2.4";
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
    stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9.2"/>
    <circle cx="9" cy="10" r=".9" fill="currentColor" stroke="none"/>
    <circle cx="15" cy="10" r=".9" fill="currentColor" stroke="none"/><path d="${mouth}"/></svg>`;
}
function ratingEsc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/** Hồ sơ đã hỏi rồi → không hỏi lại. Đánh dấu theo dossierId (không theo tab) vì chứng thực
 *  tách nhiều tab dùng CHUNG một khóa và tab nào cũng bấm nộp. */
async function markRatingDone(dossierId) {
  try {
    const store = await chrome.storage.local.get([RATING_PENDING_KEY, RATING_DONE_KEY]);
    const done = Array.isArray(store?.[RATING_DONE_KEY]) ? store[RATING_DONE_KEY] : [];
    if (dossierId && !done.includes(dossierId)) done.push(dossierId);
    await chrome.storage.local.set({
      [RATING_DONE_KEY]: done.slice(-RATING_DONE_MAX),
      [RATING_PENDING_KEY]: null,
    });
  } catch (_) { /* không chặn luồng */ }
}

/** Gửi phiếu. Lỗi mạng KHÔNG được chặn UI: cán bộ đã đánh giá xong thì không có gì để họ làm
 *  lại, và giữ màn hình lại chỉ khiến họ không quay về làm hồ sơ tiếp được. */
async function postRating(dossierId, payload) {
  try {
    await api.dossierRating({ dossierId, ...payload });
    return true;
  } catch (e) {
    console.warn("[AutoFill] Không gửi được đánh giá:", e?.message || e);
    return false;
  }
}

let ratingState = null; // { dossierId, level, reasons:Set, note }

function renderRatingView() {
  const card = RATING_CARD;
  const box = document.getElementById("ratingInner");
  if (!card || !box || !ratingState) return;
  const st = ratingState;

  const close = async (done) => {
    await markRatingDone(st.dossierId);
    ratingState = null;
    if (done) {
      // Cảm ơn hiện NGAY trong khung rồi tự về màn chính — cán bộ không phải bấm thêm nút nào.
      box.innerHTML = `<div class="rt-thanks"><span class="rt-thanks-face">${ratingFaceSvg(st.level || 5)}</span>
        <div class="rt-thanks-tt">${ratingEsc(card.thanks || "Cảm ơn đã đánh giá!")}</div>
        <div class="rt-thanks-sub">${ratingEsc(card.thanksSub || "")}</div></div>`;
      setTimeout(() => { if (!ratingState) showView("main"); }, 2600);
    } else {
      showView("main");
    }
  };

  // ── Bước 1: chọn mức ──
  if (!st.level) {
    box.innerHTML = `
      <div class="rt-title">${ratingEsc(card.title || "")}</div>
      <div class="rt-sub">${ratingEsc(card.subtitle || "")}</div>
      <div class="rt-scale">
        ${(card.scale || []).map((m) => `
          <button type="button" class="rt-opt" data-lv="${m.value}"
                  style="--rc:${RATING_FACE_COLOR[m.value] || "#12a06a"}">
            <span class="rt-face">${ratingFaceSvg(m.value)}</span>
            <span class="rt-nm">${ratingEsc(m.label)}</span>
          </button>`).join("")}
      </div>
      <div class="rt-privacy">🔒 ${ratingEsc(card.privacy || "")}</div>
      <div class="rt-actions"><button type="button" class="rt-skip">${ratingEsc(card.skipLabel || "Bỏ qua")}</button></div>`;

    box.querySelectorAll(".rt-opt").forEach((b) => b.addEventListener("click", () => {
      st.level = Number(b.dataset.lv);
      // GHI NGAY, không chờ bấm "Gửi đánh giá". Bước 2 là bước hay bị bỏ dở nhất; gom lại chờ
      // nó là mất phần lớn phiếu. Giống hệt rate_level của Handfree.
      void postRating(st.dossierId, { level: st.level });
      renderRatingView();
    }));
    box.querySelector(".rt-skip")?.addEventListener("click", () => {
      void postRating(st.dossierId, { skipped: true });
      void close(false);
    });
    return;
  }

  // ── Bước 2: lý do + ý kiến ──
  const good = st.level >= (Number(card.goodThreshold) || 4);
  const list = (good ? card.reasonsGood : card.reasonsBad) || [];
  const picked = (card.scale || []).find((m) => m.value === st.level);
  box.innerHTML = `
    <div class="rt-picked" style="--rc:${RATING_FACE_COLOR[st.level] || "#12a06a"}">
      <span class="rt-face">${ratingFaceSvg(st.level)}</span>
      <span class="rt-picked-nm">${ratingEsc(picked ? picked.label : "")}</span>
      <button type="button" class="rt-change">Chọn lại</button>
    </div>
    <div class="rt-reason-h">${ratingEsc(good ? (card.reasonPromptGood || "") : (card.reasonPromptBad || ""))}</div>
    <div class="rt-sub">${ratingEsc(card.reasonHint || "")}</div>
    <div class="rt-chips">
      ${list.map((t, k) => `<button type="button" class="rt-chip${st.reasons.has(t) ? " sel" : ""}" data-rs="${k}">
        <span class="rt-bx">${st.reasons.has(t) ? "✓" : ""}</span><span>${ratingEsc(t)}</span></button>`).join("")}
    </div>
    <textarea class="rt-note" rows="2" placeholder="${ratingEsc(card.notePlaceholder || "")}">${ratingEsc(st.note)}</textarea>
    <div class="rt-actions">
      <button type="button" class="rt-skip">${ratingEsc(card.skipLabel || "Bỏ qua")}</button>
      <button type="button" class="rt-send">${ratingEsc(card.submitLabel || "Gửi đánh giá")}</button>
    </div>`;

  const readNote = () => { st.note = box.querySelector(".rt-note")?.value || ""; };
  box.querySelector(".rt-change")?.addEventListener("click", () => {
    readNote(); st.level = 0; renderRatingView();
  });
  box.querySelectorAll(".rt-chip").forEach((b) => b.addEventListener("click", () => {
    readNote();
    const t = list[Number(b.dataset.rs)];
    if (st.reasons.has(t)) st.reasons.delete(t); else st.reasons.add(t);
    renderRatingView();
  }));
  box.querySelector(".rt-send")?.addEventListener("click", () => {
    readNote();
    void postRating(st.dossierId, {
      level: st.level, reasons: [...st.reasons], note: st.note.trim(),
    });
    void close(true);
  });
  // "Bỏ qua" ở bước 2 KHÔNG gửi skipped: mức đã chọn ở bước 1 vẫn là ý kiến thật, gửi
  // skipped=true sẽ ghi đè phiếu đó thành "bỏ qua" và xóa mất con số.
  box.querySelector(".rt-skip")?.addEventListener("click", () => { void close(false); });
}

/** Mở màn đánh giá cho một hồ sơ, nếu hồ sơ đó chưa từng được hỏi. */
function openRating(dossierId) {
  // Cán bộ tắt "Hỏi đánh giá" trong Cài đặt → không hiện phiếu. Chặn ở ĐÂY vì cả hai đường vào
  // (bấm nộp xong, và dựng lại bảng sau postback) đều đi qua hàm này. Mốc nộp hồ sơ do service
  // worker gửi riêng (/dossiers/submit-click) nên báo cáo số hồ sơ KHÔNG bị ảnh hưởng.
  if (!ratingEnabled) return;
  if (!dossierId || !RATING_CARD || ratingState) return;
  ratingState = { dossierId, level: 0, reasons: new Set(), note: "" };
  showView("rating");
  renderRatingView();
}

/** Đính tách nhiều tab: tab này đã nộp mà tab khác chưa → báo tiến độ thay vì hỏi đánh giá, kèm
 *  nút thoát cho khi cú bấm ở tab còn lại bị lọt. `progress` thiếu (panel vừa dựng lại sau điều
 *  hướng) thì đọc sổ ở storage. */
async function showSplitSubmitNotice(progress) {
  if (!splitSubmitDoneBtn || !RATING_CARD) return;
  let p = progress;
  if (!p) {
    const book = (await chrome.storage.local.get(SPLIT_SUBMIT_KEY))?.[SPLIT_SUBMIT_KEY];
    if (!book || book.released || !book.tabs?.includes(EMBEDDED_TAB_ID)) return;
    p = { done: book.done, total: book.expected };
  }
  await restoreRatingEnabled();
  if (!ratingEnabled) return;
  setStatus(`Đã nộp ${p.done}/${p.total} hồ sơ. Nộp nốt các tab còn lại, xong sẽ hỏi đánh giá.`, "ok");
  splitSubmitDoneBtn.hidden = false;
}

splitSubmitDoneBtn?.addEventListener("click", async () => {
  setStatus("");
  await sendToBackground({ action: "splitSubmitRelease" });
  await resumePendingRating();
});

/** Đọc cờ ở storage rồi mở màn đánh giá. Gọi lúc panel dựng xong — bấm nộp thường kéo theo
 *  điều hướng/postback làm panel nạp lại, nên cờ ở storage mới là đường sống sót, không phải
 *  message runtime (message đó bắn lúc panel còn chưa tồn tại). */
async function resumePendingRating() {
  if (!RATING_CARD || ratingState) return;
  try {
    const store = await chrome.storage.local.get([RATING_PENDING_KEY, RATING_DONE_KEY]);
    const pending = store?.[RATING_PENDING_KEY];
    const dossierId = String(pending?.dossierId || "").trim();
    if (!dossierId) {
      await showSplitSubmitNotice();
      return;
    }
    const done = Array.isArray(store?.[RATING_DONE_KEY]) ? store[RATING_DONE_KEY] : [];
    if (done.includes(dossierId)) return;
    // Cờ quá cũ (cán bộ đóng trình duyệt rồi mở lại hôm sau) thì bỏ — hỏi lúc đó là vô nghĩa.
    if (pending.at && Date.now() - Number(pending.at) > 30 * 60 * 1000) {
      await markRatingDone(dossierId);
      return;
    }
    // Đọc cài đặt NGAY TẠI ĐÂY: popup vừa dựng thì ratingEnabled còn là giá trị mặc định (true)
    // cho tới khi storage trả về — chạy sớm là phiếu bật lên đúng một lần dù đã tắt.
    await restoreRatingEnabled();
    if (!ratingEnabled) {
      // Đánh dấu đã xử lý: bật lại cài đặt sau này không được đội lên phiếu của hồ sơ cũ.
      await markRatingDone(dossierId);
      return;
    }
    openRating(dossierId);
  } catch (_) { /* không chặn luồng */ }
}
// Đọc danh tính tài khoản VNeID trên cổng → dựng consent key (người + thủ tục). Đọc không ra CCCD →
// key theo phiên. Không throw: cổng lạ/không có content script → principal null → fallback phiên.
async function resolveConsentContext() {
  let principal = null;
  try {
    const r = await sendToContent({ action: "getPortalPrincipal" });
    principal = r?.principal || null;
  } catch (e) { /* cổng không đọc được → fallback phiên */ }
  const proc = currentConfig()?.key || selectedProcedureKey || "";
  const base = principal && principal.cccd ? "cccd:" + principal.cccd : "session";
  return { key: base + "|" + proc, principal, proc };
}
// Nút đang chờ chạy tiếp sau khi đồng ý (ocrBtn/attachStepBtn/fillAllBtn). Đồng ý xong → về màn chính
// rồi tự bấm lại đúng nút này để "đồng ý phát chạy luôn", không qua màn trung gian.
let pendingConsentTrigger = null;
// Chốt chặn PDPL: (người/phiên + thủ tục) này đã đồng ý → cho qua; chưa → nhớ nút + context, mở điều khoản.
async function requireConsent(triggerEl) {
  // Một số luồng chỉ xử lý file hoàn toàn tại extension và được registry miễn consent riêng.
  // Dùng cờ BE để không vô tình miễn consent cho mọi thủ tục đính kèm local về sau.
  if (currentConfig()?.skipConsent === true) {
    currentConsentContext = null;
    pendingConsentTrigger = null;
    return true;
  }
  const ctx = await resolveConsentContext();
  currentConsentContext = ctx;
  if (consentGrants[ctx.key]) return true;
  pendingConsentTrigger = triggerEl || null;
  await openConsent();
  return false;
}
function escapeConsent(s) { const d = document.createElement("div"); d.textContent = String(s || ""); return d.innerHTML; }
function consentRich(s) { return escapeConsent(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>"); }

// Nội dung thẻ do BE cấp ({version, notice}) — sửa chữ thẻ chỉ ở BE. Tải lỗi → giữ chữ viết sẵn trong
// popup.html + hằng CONSENT_* (bản CONSENT_VERSION) để không chặn cán bộ.
let consentNotice = null;
async function loadConsentNotice() {
  if (consentNotice) return consentNotice;
  try {
    const data = await api.consentNotice();
    const n = data?.notice;
    if (data?.version && n && Array.isArray(n.statements) && n.statements.length === 2) consentNotice = data;
  } catch (e) {
    console.warn("[Popup] Không tải được nội dung thẻ xác nhận, dùng bản có sẵn:", e);
  }
  return consentNotice;
}
function renderConsentNotice(n, label) {
  const view = document.getElementById("view-consent");
  if (!view) return;
  const setRich = (sel, s) => { const el = view.querySelector(sel); if (el && s) el.innerHTML = consentRich(s); };
  setRich(".cs-title", n.title);
  setRich(".cs-lead", String(n.intro || "").replace("{procedure}", label ? `“${label}”` : "của thủ tục này"));
  setRich(".cs-list-title", n.documents_title);
  const list = document.getElementById("consentDocList");
  if (list && Array.isArray(n.documents)) list.innerHTML = n.documents.map((d) => `<li>${consentRich(d)}</li>`).join("");
  setRich(".cs-scope", n.scope);
  setRich(".cs-purpose", n.purpose);
  const ai = view.querySelector(".cs-ai");
  if (ai) {
    const items = Array.isArray(n.automated) ? n.automated : [];
    ai.hidden = !items.length;
    if (items.length) ai.innerHTML = `${consentRich(n.automated_title)}<ul>${items.map((d) => `<li>${consentRich(d)}</li>`).join("")}</ul>`;
  }
  setRich("#consentC0 + span", n.statements[0]);
  setRich("#consentC1 + span", n.statements[1]);
  const opt = view.querySelector("#consentC2 + span");
  if (opt && n.optional_statement) opt.innerHTML = `${consentRich(n.optional_statement)} <i class="cs-opt-tag">Không bắt buộc</i>`;
  const accept = document.getElementById("consentAcceptBtn"), decline = document.getElementById("consentDeclineBtn");
  if (accept && n.accept_label) accept.textContent = n.accept_label;
  if (decline && n.decline_label) decline.textContent = n.decline_label;
}

async function restoreConsent() {
  consentGrants = {};
  try {
    const r = await chrome.storage.local.get([CONSENT_KEY, CONSENT_CCCD_KEY]);
    const byCccd = r && r[CONSENT_CCCD_KEY];   // grants theo người (bền)
    const sess = r && r[CONSENT_KEY];          // grants theo phiên/tab
    if (byCccd && typeof byCccd === "object") Object.assign(consentGrants, byCccd);
    // Bỏ qua bản cũ (lưu 1 flag {granted,...}); chỉ nhận map key mới.
    if (sess && typeof sess === "object" && !("granted" in sess)) Object.assign(consentGrants, sess);
  } catch (e) { consentGrants = {}; }
}
async function clearConsent() {
  // "Tạo phiên mới": chỉ xoá grants theo PHIÊN; GIỮ grants theo CCCD (nhớ theo người + thủ tục).
  for (const k of Object.keys(consentGrants)) if (!k.startsWith("cccd:")) delete consentGrants[k];
  try { await chrome.storage.local.remove(CONSENT_KEY); } catch (e) { /* ignore */ }
}
async function persistConsent() {
  // Tách kho: cccd:* → key toàn cục bền; còn lại (session:*) → key theo tab.
  const sess = {};
  const byCccd = {};
  for (const [k, v] of Object.entries(consentGrants)) {
    if (k.startsWith("cccd:")) byCccd[k] = v; else sess[k] = v;
  }
  try {
    await chrome.storage.local.set({ [CONSENT_KEY]: sess, [CONSENT_CCCD_KEY]: byCccd });
  } catch (e) { /* ignore */ }
}

async function openConsent() {
  const label = (currentConfig() && currentConfig().label) || "";
  const procName = document.getElementById("consentProcName");
  if (procName) procName.textContent = label ? `“${label}”` : "của thủ tục này";
  const list = document.getElementById("consentDocList");
  if (list) list.innerHTML = CONSENT_DOCS.map((d) => `<li>${escapeConsent(d)}</li>`).join("");
  const c0 = document.getElementById("consentC0"), c1 = document.getElementById("consentC1"), c2 = document.getElementById("consentC2");
  if (c0) c0.checked = false;
  if (c1) c1.checked = false;
  if (c2) c2.checked = false;
  document.getElementById("consentErr")?.remove(); // bỏ lỗi cũ (nếu lần trước upload lỗi)
  const data = await loadConsentNotice();
  if (data) renderConsentNotice(data.notice, label);
  syncConsent();
  showView("consent");
}
function syncConsent() {
  const a = document.getElementById("consentC0")?.checked;
  const b = document.getElementById("consentC1")?.checked;
  const c = document.getElementById("consentC2")?.checked; // TÙY CHỌN, không chặn nút Đồng ý
  const accept = document.getElementById("consentAcceptBtn");
  if (accept) accept.disabled = !(a && b); // chỉ 2 mục bắt buộc mới quyết định
  const sa = document.getElementById("consentSelectAll");
  if (sa) { if (a && b && c) { sa.textContent = "✓ Đã chọn tất cả"; sa.disabled = true; } else { sa.textContent = "Chọn tất cả"; sa.disabled = false; } }
}
function selectAllConsent() {
  const c0 = document.getElementById("consentC0"), c1 = document.getElementById("consentC1"), c2 = document.getElementById("consentC2");
  if (c0) c0.checked = true;
  if (c1) c1.checked = true;
  if (c2) c2.checked = true;
  syncConsent();
}
function consentStamp() {
  const d = new Date(), p = (n) => String(n).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())} ${d.getDate()}/${d.getMonth() + 1}/${d.getFullYear()}`;
}
function newConsentLogId() { return "HS-C" + String(Math.floor(10000 + Math.random() * 90000)); } // HS-C + 5 số
function setConsentError(msg) {
  let box = document.getElementById("consentErr");
  if (!box) {
    box = document.createElement("div");
    box.id = "consentErr"; box.className = "cs-msg warn"; box.style.margin = "0 0 8px";
    const actions = document.querySelector("#view-consent .cs-actions");
    if (actions) actions.insertBefore(box, actions.firstChild);
  }
  box.textContent = msg;
}

async function acceptConsent() {
  const accept = document.getElementById("consentAcceptBtn");
  if (accept && accept.disabled) return;
  const cfg = currentConfig();
  const logId = newConsentLogId();
  const at = consentStamp();
  const optimize = !!document.getElementById("consentC2")?.checked;
  // Ghi vào bằng chứng ĐÚNG những gì đã tick: 2 mục bắt buộc + mục tối ưu nếu người dùng chọn.
  // Chữ cam kết + version gửi BE phải đúng bản đang hiện trên thẻ (BE cấp, hoặc bản viết sẵn khi tải lỗi).
  const notice = consentNotice?.notice;
  const required = notice ? notice.statements : CONSENT_STATEMENTS;
  const optionalStatement = notice?.optional_statement || CONSENT_OPTIMIZE_STATEMENT;
  const acceptLabel = notice?.accept_label || "Đồng ý và tự động điền";
  const statements = optimize ? [...required, optionalStatement] : [...required];
  // Context (key + principal) do requireConsent tính khi mở điều khoản; nếu thiếu thì tính lại tại đây.
  const ctx = currentConsentContext || await resolveConsentContext();
  if (accept) { accept.disabled = true; accept.textContent = "Đang ghi nhận…"; }
  try {
    // Chỉ khi BE lưu bằng chứng THÀNH CÔNG mới coi phiên là đã đồng ý.
    await api.saveConsent({
      logId, version: consentNotice?.version || CONSENT_VERSION,
      procedure: cfg?.key || "", procedureLabel: cfg?.label || "",
      statements, optimize, at,
      principalCccd: ctx?.principal?.cccd || null,   // chủ thể dữ liệu (VNeID) — ghi vào biên bản
      principalName: ctx?.principal?.name || null,
    });
  } catch (e) {
    if (accept) { accept.disabled = false; accept.textContent = acceptLabel; }
    if (e.unauthorized) { await AuthStore.clearTokens(); setStatus("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", "err"); showLogin(); return; }
    console.warn("[Popup] Lưu bằng chứng chấp thuận lỗi:", e);
    setConsentError("Không lưu được bằng chứng chấp thuận. Vui lòng thử lại.");
    return;
  }
  if (accept) accept.textContent = acceptLabel;
  // Đánh dấu ĐÚNG key (người/phiên + thủ tục) này đã đồng ý — lần sau cùng key sẽ không hỏi lại.
  consentGrants[ctx.key] = { logId, at };
  await persistConsent();
  // Đồng ý xong → về thẳng màn chính và CHẠY LUÔN hành động đang chờ (không qua màn "đã ghi nhận").
  showView("main");
  const trigger = pendingConsentTrigger;
  pendingConsentTrigger = null;
  if (trigger) trigger.click(); // gate giờ đã pass (granted=true) → handler chạy tiếp OCR/điền/đính kèm
}
function declineConsent() {
  const inner = document.getElementById("consentResultInner");
  if (inner) inner.innerHTML =
    `<div class="cs-msg warn"><b>✍️ Bạn đã chọn không cho Trợ lý xử lý giấy tờ.</b><br>Các trường sẽ ở chế độ <b>tự nhập thủ công</b>. Bạn có thể quay lại và đồng ý bất cứ lúc nào để dùng tự động điền.</div>`;
  showView("result");
}

document.getElementById("consentC0")?.addEventListener("change", syncConsent);
document.getElementById("consentC1")?.addEventListener("change", syncConsent);
document.getElementById("consentSelectAll")?.addEventListener("click", selectAllConsent);
document.getElementById("consentAcceptBtn")?.addEventListener("click", acceptConsent);
document.getElementById("consentDeclineBtn")?.addEventListener("click", declineConsent);
document.getElementById("consentBackBtn")?.addEventListener("click", () => showView("main"));
document.getElementById("consentLegalBtn")?.addEventListener("click", () => showView("legal"));
document.getElementById("consentLegalBack")?.addEventListener("click", () => showView("consent"));

// ===== OCR & điền =====
ocrBtn.addEventListener("click", async () => {
  if (window.__AUTOFILL_HCC_POPUP_BUSY__) return;
  // Bấm từ nút "Điền biểu mẫu và đính kèm hồ sơ" → điền xong đính kèm luôn (attachAfterFill).
  const attachAfter = fillAttachRequested;
  fillAttachRequested = false;
  // Chốt chặn PDPL phải đứng TRƯỚC bước mở hồ sơ của cổng doanh nghiệp.
  //
  // Bấm nút khi chưa vào khối dữ liệu là lệnh "mở hồ sơ": wizard chạy 3 bước rồi trang tải lại,
  // panel dựng lại và TỰ bấm nút này lần nữa để quét. Nếu hỏi đồng ý sau bước mở hồ sơ thì màn
  // điều khoản chỉ hiện ở lượt tự bấm đó — tức là cán bộ đã bị đưa vào hồ sơ rồi mới được hỏi.
  // Hỏi trước thì trình tự đúng như nghiệp vụ yêu cầu: đồng ý → vào hồ sơ → quét và điền.
  // Khoá đồng ý là (người/phiên + thủ tục) và restoreConsent() giữ qua reload, nên lượt tự bấm
  // sau khi vào hồ sơ không bị hỏi lại.
  if (!(await requireConsent(ocrBtn))) return;
  // Cổng ĐKKD qua mạng: trước khối dữ liệu hồ sơ còn wizard 3 bước (loại đăng ký → loại hình →
  // Bắt đầu). Bấm nút này CHÍNH LÀ lệnh vào hồ sơ; chưa vào tới nơi thì mở hồ sơ rồi dừng lượt —
  // chưa có form để điền nên gọi backend lúc này chỉ tốn lượt OCR.
  if (await startEnterpriseDossierIfNeeded()) return;
  // Kiểm file SAU bước mở hồ sơ: khi chưa vào khối dữ liệu, lượt bấm này là lệnh MỞ HỒ SƠ nên
  // vẫn phải chạy được dù cán bộ chưa đính giấy tờ nào. Hộ kinh doanh bản Cổng DVC quốc gia có tờ khai đã nhập
  // (tab "Tạo tờ khai") thì điền theo tờ khai, không cần tệp.
  if (!files.length && !(await toKhaiHkdForFill(currentConfig()))) {
    setStatus(currentConfig()?.key === TO_KHAI_HKD_DVCQG_KEY
      ? "Chưa có file nào. Có thể bấm \"📝 Tạo tờ khai đăng ký hộ kinh doanh\" để nhập tờ khai, Auto Fill điền theo đó."
      : "Chưa có file nào.", "err");
    return;
  }
  // Cổng DVC quốc gia còn chặn một modal "Thông tin chung" trước bước kê khai — bấm hộ rồi mới
  // quét. Chưa qua được thì dừng lượt bấm, KHÔNG gọi backend cho phí lượt OCR.
  if (!(await passInfoModalIfAny())) return;
  window.__AUTOFILL_HCC_POPUP_BUSY__ = true;
  ocrBtn.disabled = true;
  clearReviewCard(); // xoá card rà soát của lần trước trước khi chạy lại
  hideSupportCode(); // ẩn mã hỗ trợ của lượt trước tới khi có kết quả mới
  refreshAttachStepUI();
  try {
    setStatus("Đang đọc file...", "info");
    await ensureSelectedFilesLoaded();

    // Nhận diện lại thủ tục theo TRANG HIỆN TẠI ngay trước khi gửi (tránh dùng thủ tục cũ bị khóa
    // stale từ trang trước khi đổi trang/đăng nhập lại trong cùng tab).
    await autoDetectProcedure({ clearChoiceSelection: false });
    if (!selectedProcedureKey) {
      setStatus("Chưa chọn thủ tục. Hãy tìm & chọn thủ tục, hoặc mở đúng trang biểu mẫu rồi thử lại.", "err");
      return;
    }

    const cfg = currentConfig();
    const options = {};
    // Tờ khai đã nhập thay cho bước đọc giấy (chỉ hộ kinh doanh bản Cổng DVC quốc gia đi qua nút này; bản HkdOnline đi
    // nút 8 trang): BE map thẳng, lượt điền không gửi tệp — tệp vẫn đính kèm sau đó.
    const toKhai = cfg.key === TO_KHAI_HKD_DVCQG_KEY ? await toKhaiHkdForFill(cfg) : null;
    if (toKhai) options.giayDeNghi = toKhai.data;
    const payloadFiles = toKhai ? [] : buildPayloadFiles();
    if (!payloadFiles.length && !toKhai) {
      setStatus("Chưa có file nào.", "err");
      return;
    }
    // Bắc Ninh 3 bước: bước quét đầu là đọc ĐƠN đăng ký (registration_form).
    if (isBacNinhThreeStepProcedure(cfg)) options.purpose = "registration_form";
    if (cfg.useDangKyBy) options.dangKyBy = dangKyBySelect.value;
    if (cfg.useRequestMode) options.requestMode = requestModeSelect.value;
    let page = null;
    if (currentBusinessPages().length) {
      // Tự nhận trang đang mở từ breadcrumb (đã bỏ nút chọn trang thủ công).
      const det = await sendToContent({ action: "detectBusinessPage" });
      const key = det && !det.error ? det.pageKey : null;
      if (!key) {
        setStatus("Chưa nhận diện được trang đăng ký kinh doanh đang mở. Hãy mở đúng trang biểu mẫu rồi thử lại.", "err");
        return;
      }
      page = currentBusinessPages().find((p) => p.key === key) || { key, label: det.label || key };
      options.page = key;
      options.businessPage = key;
    }

    if (isAttachMode()) {
      const attachRes = await runAttachmentPlanForCurrentFiles(options);
      showSupportCode(attachRes?.requestId);
      if (attachRes?.error) setStatus(attachRes.error, "err");
      else if (attachRes.attachFiles) {
        setStatus(attachRes.message, attachRes.warn ? "warn" : "ok");
        renderAttachResult(attachRes.attachFiles, attachRes.attachRetry, attachRes.details);
      } else setStatus(attachRes.message, attachRes.warn ? "warn" : (attachRes.inProgress ? "info" : "ok"), attachRes.details);
      return;
    }

    // Các thủ tục cần đối chiếu người yêu cầu cổng đã điền sẵn (VNeID) với CCCD upload.
    if (
      cfg.key === "ho-tro-mai-tang" ||
      cfg.key === "ho-tro-mai-tang-1116910" ||
      cfg.key === "ho-tro-mai-tang-huu-tri-xa-hoi" ||
      cfg.key === "dieu-chinh-huu-tri-xa-hoi" ||
      cfg.key === "mai-tang-dan-cong-hoa-tuyen" ||
      // Người có công từ trần: người khai ≠ tài khoản nộp hộ → BE chỉ điền Phần I khi mốc khớp người khai.
      cfg.key === "uu-dai-ncc-tu-tran" ||
      // GPXD: đơn đứng tên nhiều chủ đầu tư → người đăng nhập VNeID là người nộp kiêm chủ hộ.
      cfg.key === "cap-giay-phep-xay-dung-moi-nha-o-rieng-le" ||
      cfg.key === "xac-nhan-tinh-trang-hon-nhan" ||
      // Kết hôn: bên nam/nữ trùng chủ tài khoản được BE điền lại theo dữ liệu VNeID.
      cfg.key === "ket-hon" ||
      cfg.key === "ket-hon-nuoc-ngoai" ||
      cfg.key === "dang-ky-lai-ket-hon" ||
      cfg.key === "khai-sinh-dang-ky-lai" ||
      // Khai sinh cho người đã có hồ sơ: không có tờ khai thì BE nhận người yêu cầu bằng tài khoản
      // (chính chủ → "Bản thân"; người nộp hộ kèm CCCD của mình → lấy nơi cư trú mục I từ thẻ đó).
      cfg.key === "khai-sinh-da-co-ho-so" ||
      cfg.key === "khai-sinh-ket-hop-nhan-cha-me-con" ||
      cfg.key === "khai-tu" ||
      cfg.key === "khai-tu-dang-ky-lai" ||
      // Khai tử có yếu tố nước ngoài (eForm Bộ Tư pháp): mục I đổ theo tài khoản → mốc tài khoản để BE biết nộp thay
      // (ghi đè theo người yêu cầu trên hồ sơ, xoá ngày sinh / ngày cấp của chủ tài khoản).
      cfg.key === "khai-tu-nuoc-ngoai" ||
      // Khai tử lưu động (cùng eForm khai tử Bộ Tư pháp): mốc tài khoản để BE biết nộp thay.
      cfg.key === "khai-tu-luu-dong" ||
      cfg.key === "thay-doi-cai-chinh-ho-tich" ||
      cfg.key === "trich-luc-ks" ||
      // Khai sinh trên Cổng DVC quốc gia mới: khối người nộp khóa theo tài khoản → cần tên + số định danh để
      // tính quan hệ Cha / Mẹ / Khác với người được khai sinh.
      cfg.key === "khai-sinh-dang-ky-thuong" ||
      // Khai sinh có yếu tố nước ngoài (eForm Bộ Tư pháp): mốc tài khoản tính ô Quan hệ + nơi cư trú mục I.
      cfg.key === "khai-sinh-nuoc-ngoai" ||
      cfg.key === "xac-nhan-thong-tin-ho-tich" ||
      cfg.key === "xet-tuyen-vien-chuc" ||
      cfg.key === "cap-giay-chung-nhan-co-so-du-dieu-kien-an-toan-thuc-pham" ||
      cfg.key === "cap-lai-giay-chung-nhan-du-dieu-kien-an-toan-thuc-pham" ||
      // [Bộ Công Thương] 2.001474: khối "Thông tin tài khoản" chỉ được điền từ CCCD khớp tài khoản đăng
      // nhập — thiếu mốc là BE để trống khối đó.
      cfg.key === "thong-bao-sua-doi-bo-sung-noi-dung-chuong-trinh-khuyen-mai" ||
      // [Bộ Công Thương] 2.000004: như trên — khối tài khoản chỉ lấy từ giấy tờ khớp họ tên + số định danh
      // của tài khoản đăng nhập (CCCD, người liên hệ / chủ hộ trên Đơn); thiếu mốc là BE để trống khối đó.
      cfg.key === "dang-ky-khuyen-mai-may-rui-mot-tinh" ||
      cfg.key === "dinh-chinh-sai-sot-lam-dong" ||
      cfg.key === "giai-quyet-che-do-khang-chien" ||
      cfg.key === "di-chuyen-ho-so-nguoi-huong-tro-cap" ||
      // [Bộ Nội vụ] 1.010828 trích lục/sao hồ sơ NCC: Phần I khoá theo tài khoản → mốc quyết định tự nộp (tích "Người
      // nộp là chủ hồ sơ", điền Phần I) hay nộp thay; thiếu mốc là BE luôn coi tự nộp.
      cfg.key === "cap-trich-luc-sao-ho-so-nguoi-co-cong" ||
      cfg.key === "sua-doi-thong-tin-ho-so-nguoi-co-cong" ||
      cfg.key === "tro-cap-xa-hoi-hang-thang" ||
      // [Bộ Y tế] 1.116908 tiếp nhận đối tượng cần bảo vệ khẩn cấp: Họ tên + CCCD Phần I khoá theo tài khoản → mốc
      // chọn người giám hộ hay đối tượng khớp tài khoản; cài đặt "Lấy người nộp theo tờ khai" bật thì BE bỏ mốc.
      cfg.key === "tiep-nhan-doi-tuong-can-bao-ve-khan-cap-vao-co-so-tro-giup-xa-hoi" ||
      // [Bộ Y tế] 1.116907: cùng form + cùng pipeline với 1.116908.
      cfg.key === "tiep-nhan-doi-tuong-bao-tro-xa-hoi-co-hoan-canh-dac-biet-kho-khan-vao-co-so-tro-giup-xa-hoi" ||
      cfg.key === "xac-dinh-muc-do-khuyet-tat" ||
      cfg.key === "cap-gcn-attp-nong-lam-thuy-san" ||
      cfg.key === "cap-moi-giay-phep-hanh-nghe-chuyen-tiep" ||
      cfg.key === "dieu-chinh-giay-phep-hanh-nghe-chuyen-tiep" ||
      cfg.key === "cap-moi-giay-phep-hoat-dong-kham-benh-chua-benh" ||
      // Cấp lại GPHN (cấp trước 01/01/2024): chế độ theo tài khoản so tài khoản với người hành nghề để
      // quyết tự nộp / nộp thay — thiếu mốc là BE luôn coi tự nộp.
      cfg.key === "cap-lai-giay-phep-hanh-nghe-truoc-2024" ||
      // Điều chỉnh GPHĐ KCB: chủ hồ sơ là cơ sở, tài khoản so với người ký Đơn để quyết tự nộp / nộp thay.
      cfg.key === "dieu-chinh-giay-phep-hoat-dong-kcb" ||
      cfg.key === "cap-chung-chi-hanh-nghe-duoc" ||
      // [Bộ Y tế] 1.012275 (đăng ký hành nghề): chủ hồ sơ là cơ sở; Phần I cổng chỉ đổ họ tên/CCCD/ngày sinh
      // theo VNeID → mốc tài khoản chỉ ra CCCD nào là của người nộp để BE bù giới tính, nơi cấp, địa chỉ.
      cfg.key === "dang-ky-hanh-nghe" ||
      // [Bộ Y tế] 1.014104: Họ tên + CCCD người nộp bị khoá theo tài khoản, hay nộp thay → mốc tài khoản
      // quyết định Phần I lấy nhân thân chủ cơ sở hay CCCD người nộp; thiếu mốc là BE không đụng Phần I.
      cfg.key === "cap-lai-dieu-chinh-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te" ||
      // [Bộ Y tế] 1.014076 (cấp GCN dược lần đầu): như 1.014104 — mốc tài khoản chọn tự nộp / nộp thay; bật "Lấy
      // người nộp theo tờ khai" thì BE so mốc để biết có phải mở khoá Họ tên + CCCD người nộp không.
      cfg.key === "cap-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te" ||
      cfg.key === "cap-van-ban-chap-thuan-tau-ca" ||
      // Cấp GCN đăng ký tàu cá: Phần I prefill từ tài khoản (số định danh bị khóa) → thiếu mốc là BE
      // luôn coi là tự nộp, ghi đè họ tên chủ tàu lên Phần I và tích "Người nộp là chủ hồ sơ".
      cfg.key === "cap-gcn-dang-ky-tau-ca" ||
      cfg.key === "cap-giay-phep-khai-thac-thuy-san" ||
      cfg.key === "cap-lai-chung-chi-hanh-nghe-thu-y" ||
      cfg.key === "gia-han-chung-chi-hanh-nghe-thu-y" ||
      cfg.key === "cong-bo-co-so-du-dieu-kien-tiem-chung" ||
      cfg.key === "dang-ky-bien-phap-bao-dam-qsdd" ||
      cfg.key === "xoa-dang-ky-tau-ca" ||
      cfg.key === "xoa-dang-ky-phuong-tien-thuy" ||
      cfg.key === "dang-ky-bien-dong-dat-dai-da-nang" ||
      // [Đà Nẵng] 1.013995: họ tên + CCCD người nộp khoá theo tài khoản, chủ hồ sơ hay là tổ chức → mốc tài
      // khoản chọn đúng thẻ CCCD để điền giới tính/ngày cấp/nơi cấp; thiếu mốc là BE để trống các ô đó.
      cfg.key === "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn" ||
      // [Đà Nẵng] 1.013977: như trên; mốc tài khoản còn dùng để đối chiếu bên được ủy quyền trên giấy UQ.
      cfg.key === "dang-ky-bien-dong-chia-tach-hop-nhat-sap-nhap-to-chuc-cap-gcn-tung-thua" ||
      // [Đà Nẵng] 1.012756: chủ hồ sơ là tổ chức → mốc tài khoản đối chiếu người đại diện theo pháp luật (GCN
      // ĐKDN) / bên được ủy quyền để lấy giới tính, ngày cấp, nơi cấp; thiếu mốc là BE để trống các ô đó.
      cfg.key === "dang-ky-dat-dai-lan-dau-nha-nuoc-giao-quan-ly" ||
      // [Đà Nẵng] 1.011442 đăng ký thay đổi BPBĐ: như 1.012756 — chủ hồ sơ hay là tổ chức, người nộp là người
      // đại diện theo pháp luật hoặc người được ủy quyền; thiếu mốc là BE để trống giới tính, ngày cấp, nơi cấp.
      cfg.key === "dang-ky-thay-doi-bien-phap-bao-dam-qsdd" ||
      // [Sở Xây dựng] 1.012906: Phần I khoá họ tên/ngày sinh/CCCD theo tài khoản → mốc tài khoản quyết định tự nộp
      // hay nộp thay; thiếu mốc là BE để trống giới tính, ngày cấp, nơi cấp, địa chỉ người nộp.
      cfg.key === "cap-moi-chung-chi-hanh-nghe-moi-gioi-bat-dong-san" ||
      cfg.key === "cap-gcn-so-nha-da-nang" ||
      cfg.key === "xac-nhan-ho-so-so-nha-da-nang" ||
      cfg.key === "cap-phep-long-duong-via-he" ||
      cfg.key === "cap-giay-phep-chat-ha-cay-xanh" ||
      // [Bộ Xây dựng] 2.002288 cấp phù hiệu: người nộp thường là xã viên (Bên B hợp đồng) và hồ sơ hay
      // không kèm CCCD → họ tên tài khoản là mốc duy nhất để lấy đúng SĐT Bên B thay cho SĐT đơn vị.
      cfg.key === "cap-cap-lai-phu-hieu-xe-kinh-doanh-van-tai" ||
      cfg.key === "cap-ban-sao-van-bang-so-goc" ||
      // [Bộ GD&ĐT] 1.014335 miễn, giảm học phí GDNN/ĐH tư thục: Phần I khoá theo VNeID, hồ sơ có thể kèm CCCD
      // cha/mẹ/cán bộ nộp thay → họ tên + số định danh tài khoản là mốc chọn đúng CCCD người nộp.
      cfg.key === "mien-giam-hoc-phi-gdnn-dai-hoc-tu-thuc" ||
      // [Bộ Nội vụ] 2.001955 đăng ký nội quy lao động: người nộp thường là Bên B Giấy ủy quyền, chủ hồ sơ là doanh
      // nghiệp → họ tên + số định danh tài khoản là mốc tách người nộp khỏi người đại diện theo pháp luật.
      cfg.key === "dang-ky-noi-quy-lao-dong" ||
      cfg.key === "chap-thuan-dau-noi-tam" ||
      // [Lào Cai] 1.115667: tài khoản prefill CongDan_tenCongDan/CongDan_soCmnd → mốc chọn CCCD người nộp.
      cfg.key === "dang-ky-cap-gcn-nhan-chuyen-nhuong-du-an-bat-dong-san-lao-cai" ||
      // [Lào Cai - cổng iGate mới] 1.115667: mốc tài khoản chọn đúng CCCD người nộp giữa bên nhận chuyển nhượng /
      // vợ chồng cùng đứng tên / bên được ủy quyền.
      cfg.key === "dang-ky-cap-gcn-nhan-chuyen-nhuong-du-an-bat-dong-san-igate-lao-cai" ||
      cfg.key === "dang-ky-cap-gcn-nhan-chuyen-nhuong-du-an-bat-dong-san-igate-lao-cai-test" ||
      // 1.115668 cổng iGate mới: Họ tên/CCCD người nộp khoá theo tài khoản → mốc chọn người nộp trong hồ sơ.
      cfg.key === "dang-ky-bien-dong-dat-dai-igate-lao-cai" ||
      cfg.key === "dang-ky-bien-dong-dat-dai-igate-lao-cai-test" ||
      cfg.key === "dang-ky-bien-dong-dat-dai-lao-cai" ||
      cfg.key === "chuyen-muc-dich-su-dung-dat-lao-cai" ||
      // [Lào Cai - cổng iGate mới] 1.115651: data[fullname]/data[identityNumber] khoá theo tài khoản → mốc chọn
      // CCCD người nộp và biết người nộp có phải chủ hồ sơ không (SĐT/Email trên Đơn).
      cfg.key === "chuyen-muc-dich-su-dung-dat-igate-lao-cai" ||
      cfg.key === "chuyen-muc-dich-su-dung-dat-igate-lao-cai-test" ||
      // [Lào Cai] 1.115679 (bản nộp ở Phường/Xã): hồ sơ hay nộp thay theo Giấy uỷ quyền, và khối
      // người nộp có 6 ô (*) phải điền theo giấy tờ của CHÍNH người đăng nhập → thiếu mốc tài khoản
      // là BE bỏ trống cả khối.
      cfg.key === "chuyen-muc-dich-su-dung-dat-khoan-1-dieu-175" ||
      cfg.key === "chuyen-muc-dich-su-dung-dat-khoan-1-dieu-175-igate-lao-cai" ||
      cfg.key === "chuyen-muc-dich-su-dung-dat-khoan-1-dieu-175-igate-lao-cai-test" ||
      // [Lào Cai] 1.115694: bắt buộc có mốc tài khoản, nếu không BE sẽ bỏ trống khối người nộp.
      cfg.key === "dang-ky-cap-gcn-dien-tich-tang-them-nhan-chuyen-quyen-mot-phan-thua" ||
      // [Lào Cai] 1.115693: chủ hộ hay thường trú ở tỉnh khác nơi có thửa đất nên gần như luôn ủy
      // quyền cho người tại địa phương đi nộp → mốc tài khoản là thứ DUY NHẤT tách được người nộp
      // khỏi chủ hồ sơ; thiếu nó BE phải đoán mode từ giấy tờ.
      cfg.key === "dang-ky-cap-gcn-dien-tich-tang-them-thay-doi-ranh-gioi" ||
      // [Lào Cai] 1.115677: Mẫu 39 hay do vợ/chồng ký nộp thay → phải có mốc tài khoản mới biết ai đi nộp.
      cfg.key === "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep" ||
      // [Lào Cai - cổng iGate mới] 1.115677: cùng mốc tài khoản — vợ/chồng ký Đơn Mẫu 39 hay đi nộp thay.
      cfg.key === "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-igate-lao-cai" ||
      cfg.key === "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-igate-lao-cai-test" ||
      // [Lào Cai] 1.013947: cùng form bước 2 + mapper với 1.115677 → cũng cần mốc tài khoản.
      cfg.key === "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-lao-cai" ||
      // [Lào Cai] 1.013831: cùng form bước 2 + mapper với 1.115668; hồ sơ chuyển nhượng hay nộp qua người
      // được ủy quyền → cần mốc tài khoản để tách người nộp khỏi chủ hồ sơ.
      cfg.key === "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-dvcqg-lao-cai" ||
      // [Lào Cai] 1.013833 (đổi tên/thay đổi thông tin người SDĐ): cùng mapper với 1.115668; mốc tài khoản
      // quyết định người nộp có phải chủ hồ sơ không (bù nhân thân, cảnh báo Di động khi nộp thay).
      cfg.key === "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-lao-cai" ||
      // [Lào Cai] 1.012790 (đính chính GCN đã cấp): cùng mapper với 1.013833 → cần mốc tài khoản.
      cfg.key === "dinh-chinh-gcn-da-cap-dvcqg-lao-cai" ||
      // [Lào Cai] 1.115671: người nộp thường là NGƯỜI ĐẠI DIỆN ký thay tổ chức → phải có mốc tài
      // khoản mới tách được nhân thân người nộp khỏi nhân thân chủ hồ sơ là tổ chức.
      cfg.key === "dang-ky-bien-dong-thoa-thuan-thanh-vien-ho-gia-dinh-theo-ban-an" ||
      // [Lào Cai - cổng iGate mới] 1.115671: mốc tài khoản chọn CCCD người nộp (địa chỉ người nộp lấy theo thẻ).
      cfg.key === "dang-ky-bien-dong-thoa-thuan-thanh-vien-ho-gia-dinh-igate-lao-cai" ||
      cfg.key === "dang-ky-bien-dong-thoa-thuan-thanh-vien-ho-gia-dinh-igate-lao-cai-test" ||
      // [Lào Cai] 1.115650: chủ hồ sơ thường là DOANH NGHIỆP, hồ sơ đầy người có số định danh (người
      // đại diện, thành viên góp vốn) → thiếu mốc tài khoản thì không biết ai đang đi nộp.
      cfg.key === "giao-thue-dat-lao-cai" ||
      // [Lào Cai - cổng iGate mới] 1.115650: mốc tài khoản chọn đúng người nộp giữa người đại diện / bên được ủy quyền.
      cfg.key === "giao-thue-dat-igate-lao-cai" ||
      cfg.key === "giao-thue-dat-igate-lao-cai-test" ||
      // [Lào Cai] 1.115678: hồ sơ giao đất sau trúng đấu giá rất hay nộp thay theo Hợp đồng ủy quyền
      // → mốc tài khoản là thứ DUY NHẤT phân biệt "người trúng đấu giá tự nộp" với "người được ủy
      // quyền nộp thay"; thiếu nó BE phải đoán mode từ giấy tờ.
      cfg.key === "cho-thue-dat-thue-rung" ||
      // [Lào Cai - cổng iGate mới] 1.115678: cùng lý do — mốc tài khoản tách người được ủy quyền khỏi người trúng đấu giá.
      cfg.key === "cho-thue-dat-thue-rung-igate-lao-cai" ||
      cfg.key === "cho-thue-dat-thue-rung-igate-lao-cai-test" ||
      // [Lào Cai] 1.011443.H38 (xóa đăng ký biện pháp bảo đảm): khối người nộp chỉ được điền theo giấy tờ
      // của CHÍNH người đăng nhập (cổng xác thực với CSDLQG) → thiếu mốc là BE bỏ trống cả khối.
      cfg.key === "xoa-dang-ky-bien-phap-bao-dam-lao-cai" ||
      // [Lào Cai - cổng iGate mới] 1.011443: Họ tên/CCCD người nộp khoá theo tài khoản → cùng contract mốc tài khoản.
      cfg.key === "xoa-dang-ky-bien-phap-bao-dam-igate-lao-cai" ||
      cfg.key === "xoa-dang-ky-bien-phap-bao-dam-igate-lao-cai-test" ||
      // [Lào Cai] 1.115690 (hiến đất làm đường): bộ hồ sơ mẫu luôn có Giấy ủy quyền, người đi nộp là
      // người được ủy quyền chứ không phải người tặng cho → mốc tài khoản là thứ DUY NHẤT chốt được
      // mode; thiếu nó BE phải đoán từ giấy tờ và cảnh báo.
      cfg.key === "tang-cho-qsdd-nha-nuoc-chua-cap-gcn" ||
      // [Lào Cai] 1.115681: hồ sơ của TỔ CHỨC KINH TẾ, gần như luôn ủy quyền cho một pháp nhân
      // khác đi nộp → mốc tài khoản vừa chốt mode, vừa quyết định ô "Tên cơ quan/tổ chức" của
      // khối người nộp mang tên đơn vị được ủy quyền hay tên chủ hồ sơ; thiếu nó BE bỏ trống cả khối.
      cfg.key === "to-chuc-kinh-te-nhan-chuyen-nhuong-qsdd-du-an" ||
      cfg.key === "to-chuc-kinh-te-nhan-chuyen-nhuong-qsdd-du-an-igate-lao-cai" ||
      cfg.key === "to-chuc-kinh-te-nhan-chuyen-nhuong-qsdd-du-an-igate-lao-cai-test" ||
      // [Lào Cai] 1.115685: hồ sơ thường là người dân TỰ NỘP, nhưng khối "Thông tin người nộp" chỉ
      // được điền khi đối chiếu khớp với tài khoản đang đăng nhập → thiếu mốc là BE bỏ trống cả khối.
      cfg.key === "xac-dinh-lai-dien-tich-dat-o-truoc-01-7-2004" ||
      cfg.key === "xac-dinh-lai-dien-tich-dat-o-truoc-01-7-2004-igate-lao-cai" ||
      cfg.key === "xac-dinh-lai-dien-tich-dat-o-truoc-01-7-2004-igate-lao-cai-test" ||
      // [Lào Cai] 1.115682: ca thường gặp là CÁN BỘ MỘT CỬA nộp thay người dân (chủ hồ sơ thường
      // trú tỉnh khác nơi có thửa đất) → mốc tài khoản là thứ DUY NHẤT tách được người nộp khỏi chủ
      // hồ sơ; thiếu nó BE cố ý bỏ trống cả khối "Thông tin người nộp" thay vì điền nhầm nhân thân.
      cfg.key === "su-dung-dat-ket-hop-da-muc-dich-cap-xa" ||
      cfg.key === "su-dung-dat-ket-hop-da-muc-dich-cap-xa-igate-lao-cai" ||
      cfg.key === "su-dung-dat-ket-hop-da-muc-dich-cap-xa-igate-lao-cai-test" ||
      // [Bộ VHTTDL] 1.004623 (thẻ HDV nội địa): khối "Thông tin người nộp hồ sơ" chỉ được điền khi CCCD
      // tài khoản TRÙNG CCCD trên đơn; thiếu mốc là BE bỏ trống khối đó, chỉ điền phần cấp thẻ.
      cfg.key === "cap-the-huong-dan-vien-du-lich-noi-dia" ||
      // [Bộ VHTTDL] 1.004628 (thẻ HDV quốc tế): cùng contract với 1.004605 — mốc tài khoản quyết định tự nộp (điền
      // khối người nộp) hay nộp thay (tích "Thông tin người ủy quyền"); thiếu mốc là BE chỉ điền khối cấp thẻ.
      cfg.key === "cap-the-huong-dan-vien-du-lich-quoc-te" ||
      // [Đà Nẵng · Bộ VHTTDL] 1.001440 (thẻ HDV tại điểm): cùng cổng, cùng contract với 1.004623.
      cfg.key === "cap-the-huong-dan-vien-du-lich-tai-diem-da-nang" ||
      // [Đà Nẵng · Bộ VHTTDL] 1.001432 (cấp đổi thẻ HDV quốc tế/nội địa): cùng cổng, cùng contract.
      cfg.key === "cap-doi-the-huong-dan-vien-du-lich-da-nang" ||
      // [Đà Nẵng · Bộ VHTTDL] 1.004614 (cấp lại thẻ HDV): cùng cổng, cùng contract.
      cfg.key === "cap-lai-the-huong-dan-vien-du-lich-da-nang" ||
      // [Bộ VHTTDL] 1.001822 (CCHN bảo quản, tu bổ, phục hồi di tích): mốc tài khoản quyết định tự nộp (điền khối
      // người nộp) hay nộp thay (tích "Thông tin người ủy quyền"); thiếu mốc là BE chỉ điền Đơn Mẫu 51.
      cfg.key === "cap-chung-chi-hanh-nghe-bao-quan-tu-bo-phuc-hoi-di-tich" ||
      // [Bộ VHTTDL] 1.002003 (cấp lại CCHN di tích): cùng trang, cùng contract người nộp với 1.001822.
      cfg.key === "cap-lai-chung-chi-hanh-nghe-bao-quan-tu-bo-phuc-hoi-di-tich" ||
      // [Bộ VHTTDL] 1.009397 (tổ chức biểu diễn nghệ thuật): tài khoản đăng nhập trùng tên/mã số tổ chức đề nghị thì
      // BE không tích "Thông tin người ủy quyền"; thiếu mốc là BE luôn tích khi đọc được tên + mã số.
      cfg.key === "to-chuc-bieu-dien-nghe-thuat" ||
      // [Bộ VHTTDL] 1.004605 (GCN khóa cập nhật kiến thức HDV): cùng contract với CCHN di tích 1.001822 — mốc tài khoản
      // (CCCD, hoặc họ tên khi đơn chưa có số thật) quyết định tự nộp (điền khối người nộp) hay nộp thay (tích "Thông tin
      // người ủy quyền"); thiếu mốc là BE chỉ điền khối đơn đề nghị.
      cfg.key === "cap-giay-chung-nhan-khoa-cap-nhat-kien-thuc-huong-dan-vien-du-lich" ||
      // [Lào Cai] 1.115652: cùng cổng, cùng bẫy — hồ sơ tổ chức nhiều người có số định danh, phải có
      // mốc tài khoản mới biết ai trong số đó đang đi nộp.
      cfg.key === "dieu-chinh-quyet-dinh-giao-dat-lao-cai" ||
      // [Lào Cai - cổng iGate mới] 1.115652: mốc tài khoản chọn đúng người nộp giữa người ký đơn / bên được ủy quyền.
      cfg.key === "dieu-chinh-quyet-dinh-giao-dat-igate-lao-cai" ||
      cfg.key === "dieu-chinh-quyet-dinh-giao-dat-igate-lao-cai-test" ||
      // [Lào Cai] 1.115680 (bản cấp xã của 1.115652): cùng contract hai chế độ người nộp.
      cfg.key === "dieu-chinh-quyet-dinh-giao-dat-cap-xa-lao-cai" ||
      // [Lào Cai] 1.115687 (thu hồi GCN cấp sai): mapper chỉ điền nhân thân khối người nộp khi khớp mốc
      // tài khoản; thiếu mốc là cả khối "Thông tin người nộp" luôn trống.
      cfg.key === "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-cap-lai" ||
      // [Lào Cai - cổng iGate mới] 1.115687: mốc tài khoản chọn đúng người nộp giữa người đứng đơn / Bên B ủy quyền.
      cfg.key === "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-igate-lao-cai" ||
      cfg.key === "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-igate-lao-cai-test" ||
      // [Lào Cai] 1.115688 (đăng ký đất đai lần đầu cho tổ chức): cùng contract mốc tài khoản với 1.115687.
      cfg.key === "dang-ky-dat-dai-cap-gcn-lan-dau-to-chuc" ||
      // [Lào Cai - cổng iGate mới] 1.115688: mốc tài khoản chọn đúng người nộp giữa người đại diện tổ chức / bên được
      // ủy quyền.
      cfg.key === "dang-ky-dat-dai-cap-gcn-lan-dau-to-chuc-igate-lao-cai" ||
      cfg.key === "dang-ky-dat-dai-cap-gcn-lan-dau-to-chuc-igate-lao-cai-test" ||
      // [Lào Cai] 1.115666 / 1.115670 / 1.115686 / 1.115689: cổng xác thực Họ tên/Số Căn cước/Ngày sinh
      // khối người nộp với CSDLQG dân cư → chế độ theo tài khoản cần mốc để chỉ lấy nhân thân của chính
      // người đang đăng nhập.
      cfg.key === "dang-ky-gcn-chuyen-quyen-truoc-2024-lao-cai" ||
      // [Lào Cai - cổng iGate mới] 1.115666: mốc tài khoản chọn đúng người nộp giữa bên nhận chuyển quyền / bên được
      // ủy quyền (bên chuyển quyền đứng tên GCN cũng có số định danh trong hồ sơ).
      cfg.key === "dang-ky-gcn-chuyen-quyen-truoc-2024-igate-lao-cai" ||
      cfg.key === "dang-ky-gcn-chuyen-quyen-truoc-2024-igate-lao-cai-test" ||
      cfg.key === "dang-ky-bien-dong-chia-tach-to-chuc-lao-cai" ||
      // [Lào Cai - cổng iGate mới] 1.115670: mốc tài khoản chọn đúng người nộp giữa người đại diện tổ chức / bên được
      // ủy quyền.
      cfg.key === "dang-ky-bien-dong-chia-tach-to-chuc-igate-lao-cai" ||
      cfg.key === "dang-ky-bien-dong-chia-tach-to-chuc-igate-lao-cai-test" ||
      cfg.key === "dinh-chinh-gcn-da-cap-lao-cai" ||
      cfg.key === "dinh-chinh-gcn-da-cap-igate-lao-cai" ||
      cfg.key === "dinh-chinh-gcn-da-cap-igate-lao-cai-test" ||
      cfg.key === "dang-ky-dat-dai-lan-dau-ho-gia-dinh-lao-cai" ||
      // [Lào Cai - cổng iGate mới] 1.115689: mốc tài khoản chọn đúng người nộp giữa chủ hồ sơ / bên được ủy quyền.
      cfg.key === "dang-ky-dat-dai-lan-dau-ho-gia-dinh-igate-lao-cai" ||
      cfg.key === "dang-ky-dat-dai-lan-dau-ho-gia-dinh-igate-lao-cai-test" ||
      // [Lào Cai - cổng iGate mới] 1.115690: mốc tài khoản chọn đúng người nộp giữa người tặng cho / người được ủy quyền.
      cfg.key === "tang-cho-qsdd-nha-nuoc-chua-cap-gcn-igate-lao-cai" ||
      cfg.key === "tang-cho-qsdd-nha-nuoc-chua-cap-gcn-igate-lao-cai-test" ||
      // [Lào Cai - cổng iGate mới] 1.115693: mốc tài khoản chọn đúng người nộp giữa chủ hồ sơ / người được ủy quyền.
      cfg.key === "dang-ky-cap-gcn-dien-tich-tang-them-thay-doi-ranh-gioi-igate-lao-cai" ||
      cfg.key === "dang-ky-cap-gcn-dien-tich-tang-them-thay-doi-ranh-gioi-igate-lao-cai-test" ||
      // [Lào Cai] 1.011441 / 1.011442 (đăng ký / đăng ký thay đổi biện pháp bảo đảm): người đi nộp hay là
      // cán bộ ngân hàng/quỹ tín dụng theo Giấy giới thiệu, khác người yêu cầu đăng ký → chế độ theo tài
      // khoản cần mốc để chỉ lấy nhân thân của chính người đăng nhập.
      cfg.key === "dang-ky-bien-phap-bao-dam-lao-cai" ||
      // [Lào Cai - cổng iGate mới] 1.011441 / 1.011442: Họ tên/CCCD người nộp khoá theo tài khoản → cùng contract mốc tài khoản.
      cfg.key === "dang-ky-bien-phap-bao-dam-igate-lao-cai" ||
      cfg.key === "dang-ky-bien-phap-bao-dam-igate-lao-cai-test" ||
      cfg.key === "dang-ky-thay-doi-bien-phap-bao-dam-igate-lao-cai" ||
      cfg.key === "dang-ky-thay-doi-bien-phap-bao-dam-igate-lao-cai-test" ||
      cfg.key === "dang-ky-thay-doi-bien-phap-bao-dam-lao-cai" ||
      // [Lào Cai] 1.009759 / 1.009646 / 1.009645 (chủ trương đầu tư): cổng xác thực khối người nộp với CSDLQG
      // dân cư, hồ sơ ghi nhân thân người đại diện theo pháp luật của nhà đầu tư → chế độ theo tài khoản cần
      // mốc để chỉ lấy nhân thân của chính người đăng nhập.
      cfg.key === "chap-thuan-dieu-chinh-chu-truong-dau-tu-bql-lao-cai" ||
      cfg.key === "dieu-chinh-du-an-dau-tu-ubnd-tinh-lao-cai" ||
      cfg.key === "chap-thuan-chu-truong-dau-tu-ubnd-tinh-lao-cai" ||
      // [Bộ Nội vụ] Thi tuyển công chức: Phần I (họ tên, ngày sinh, CCCD) cổng khoá theo VNeID → chế độ
      // theo tài khoản cần mốc để biết tài khoản có phải người dự tuyển không (tự nộp → tích ô "Người
      // nộp là chủ hồ sơ"); thiếu mốc là BE để trống Phần I.
      cfg.key === "thi-tuyen-cong-chuc" ||
      // [Bộ Nội vụ] Chia, tách, sáp nhập, hợp nhất hội: chủ hồ sơ = Chủ tịch dự kiến; chế độ theo tài khoản cần mốc
      // để biết tài khoản có phải chủ hồ sơ không (tích "Người nộp là chủ hồ sơ") — thiếu mốc BE để trống Phần I.
      cfg.key === "chia-tach-sap-nhap-hop-nhat-hoi-cap-tinh" ||
      // [Bắc Ninh] Điền thông tin tài khoản: cổng prefill Họ tên + Số định danh (VNeID) → mốc chọn người.
      cfg.key === "dien-thong-tin-tai-khoan-bac-ninh" ||
      // [Bộ Công an] 1.001456 (cấp hộ chiếu phổ thông): Họ và tên / Số CCCD / cha mẹ cổng khoá theo VNeID → mốc tài khoản
      // (CongDan_tenCongDan / CongDan_soCmnd) để BE không điền khi giấy tờ là của người khác chủ tài khoản.
      cfg.key === "cap-ho-chieu-pho-thong-o-trong-nuoc" ||
      // [Bộ Công an] 1.010386 (trình báo mất hộ chiếu cấp xã): cùng ô khoá theo VNeID → mốc tài khoản để BE bỏ ngày cấp /
      // nơi cấp CCCD khi giấy tờ là của người khác (cha mẹ khai thay cho con) — không chặn điền.
      cfg.key === "trinh-bao-mat-ho-chieu-pho-thong-cap-xa" ||
      // [Bộ Công an] 1.001445 (trình báo mất hộ chiếu cấp tỉnh): cùng ô khoá theo VNeID như bản cấp xã.
      cfg.key === "trinh-bao-mat-ho-chieu-pho-thong-cap-tinh" ||
      // Cờ do registry BE gửi: bật mốc tài khoản cho thủ tục mới mà không phải phát hành lại extension. Danh sách
      // cứng phía trên giữ cho BE bản cũ chưa trả cờ.
      cfg.collectFormContext === true
    ) {
      const ctxRes = await sendToContent({ action: "collectFormContext" });
      if (ctxRes?.formContext) options.formContext = ctxRes.formContext;
      if (
        cfg.key === "khai-sinh-ket-hop-nhan-cha-me-con" &&
        (
          !["birth_registration", "parent_child_recognition"].includes(options.formContext?.formVariant) ||
          !Array.isArray(options.formContext?.formSignature) ||
          options.formContext.formSignature.length !== 3
        )
      ) {
        setStatus(
          "Không nhận diện được mẫu khai sinh hoặc mẫu nhận cha, mẹ, con đang mở. Hãy mở đúng eForm rồi thử lại.",
          "err"
        );
        return;
      }
    }

    setStatus(page
      ? `Đang xử lý trang "${page.label}" trên máy chủ...`
      : (toKhai ? "Đang lấy thông tin từ tờ khai đã nhập..." : "Đang xử lý trên máy chủ (OCR + trích trường)..."),
      "info"
    );
    // Toggle "Lấy người nộp theo tờ khai": bỏ so khớp mỏ neo UI (BE thủ tục nào hỗ trợ mới honor).
    if (submitterOwnerMode) options.submitterMode = "owner_as_submitter";
    if (cfg.hasAttachmentStep) {
      lastProcessSession = null;
      refreshAttachStepUI();
    }
    options.dossierId = ensureDossierId();
    // Thủ tục có điền đợt 2 (BE khai secondPass): báo BE bản này biết hỏi kết quả soát và ghi lại ô. Chỉ lượt điền
    // cả biểu mẫu ở đây mới khai — lượt nào khai mà không hỏi là BE soát thừa.
    // "secondPassLegacy": bản này ghi lại được ô trên form cũ (x-*) — thủ tục form cũ chỉ chạy lớp soát khi có.
    // "secondPassAngular": ghi lại được ô trên form Angular (cổng liên thông).
    // "secondPassArea": ghi lại được ô địa chỉ gộp SurveyJS (dò ô con theo nhãn).
    // "secondPassFormio": ghi lại được ô trên form Form.io (data[...], content.js::patchFormStandard).
    // "secondPassBacNinh": ghi lại được ô trên form Liferay cổng Bắc Ninh (content/fill-bacninh.js::patchFormBacNinh).
    if (cfg.secondPass && !page) {
      options.fillSupports = ["secondPass", "secondPassLegacy", "secondPassAngular", "secondPassArea", "secondPassFormio", "secondPassBacNinh"];
    }
    const res = await api.process({ procedure: cfg.key, options, files: payloadFiles });
    console.log("[BE]", { extracted: res.extracted, stats: res.stats });
    lastProcessSession = res.sessionId ? { procedure: cfg.key, sessionId: res.sessionId } : null;
    showSupportCode(res.requestId || res.sessionId);

    // BE cố ý không điền (vd giấy tờ của người khác chủ tài khoản VNeID, mapper.account_block): hiện đúng câu BE gửi,
    // không rơi xuống câu chung "Không đọc được thông tin từ giấy tờ", không chạy đính kèm.
    if (res.blocked?.message) {
      console.warn("[AutoFill] BE không điền:", res.blocked);
      setStatus(String(res.blocked.message), "err");
      await showPageToast(String(res.blocked.message), "warn");
      return;
    }

    const fillOutcome = await dispatchFill(res.fields || [], res.errors || [], page, res.requestId);

    // Rà soát bbox: thủ tục bật review → nạp sources + đẩy xuống content + hiện card "Xem trên ảnh".
    try { await maybeShowReview(res.requestId || res.sessionId, res.reviewToken); }
    catch (err) { console.warn("[AutoFill] review:", err); }

    if (cfg.fillWithAttach || attachAfter) await attachAfterFill(fillOutcome, res.sessionId);
  } catch (e) {
    if (e.unauthorized) {
      await AuthStore.clearTokens();
      setStatus("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", "err");
      showLogin();
    } else {
      console.warn("[AutoFill] Quét & nhập dữ liệu lỗi:", e);
      setStatus(e, "err");   // map theo mã lỗi BE / status; text kỹ thuật bị lược
    }
  } finally {
    window.__AUTOFILL_HCC_POPUP_BUSY__ = false;
    ocrBtn.disabled = false;
    refreshAttachStepUI();
  }
});

// ===== Fill TẤT CẢ 8 trang đăng ký kinh doanh: 1 lần OCR/LLM → extension tự lặp fill→lưu→sang trang =====
if (fillAllBtn) {
  fillAllBtn.addEventListener("click", async () => {
    if (window.__AUTOFILL_HCC_POPUP_BUSY__) return;
    // Chốt chặn PDPL đứng TRƯỚC bước mở hồ sơ — xem chú thích cùng chỗ ở nút "Quét và nhập dữ liệu":
    // phải đồng ý điều khoản rồi mới vào hồ sơ, không phải vào hồ sơ rồi mới được hỏi.
    if (!(await requireConsent(fillAllBtn))) return;
    // Cổng ĐKKD qua mạng: khai "pages" nên panel hiện nút này thay cho "Quét và nhập dữ liệu".
    // Chưa vào khối dữ liệu thì lượt bấm này là lệnh MỞ HỒ SƠ (wizard 3 bước), chưa quét.
    if (await startEnterpriseDossierIfNeeded()) return;
    window.__AUTOFILL_HCC_POPUP_BUSY__ = true;
    fillAllBtn.disabled = true;
    // Lượt mới phải bỏ mã cũ trước khi gọi BE. Mã mới chỉ lấy từ /process (fill),
    // tuyệt đối không thay bằng requestId của /attachments/plan chạy ngay sau đó.
    businessFillSupportCode = "";
    hideSupportCode();
    try {
      setStatus("Đang đọc file...", "info");
      await ensureSelectedFilesLoaded();
      // Ghi trạng thái đã xóa mã cũ ngay trong phiên hiện tại. Nếu /process lỗi hoặc người dùng
      // reload thủ công, panel không được khôi phục nhầm mã của hồ sơ trước.
      await saveSession();
      await autoDetectProcedure({ clearChoiceSelection: false });
      const cfg = currentConfig();
      if (!currentBusinessPages().length) {
        setStatus("Chỉ dùng cho thủ tục đăng ký kinh doanh.", "err");
        return;
      }
      const payloadFiles = buildPayloadFiles();
      const toKhai = await toKhaiHkdForFill(cfg);
      if (!payloadFiles.length && !toKhai) {
        setStatus(cfg.key === GIAY_DE_NGHI_HKD_KEY
          ? "Chưa có file để quét. Có thể bấm \"📝 Tạo tờ khai đăng ký hộ kinh doanh\" để nhập tờ khai, Auto Fill điền theo đó."
          : "Chưa có file để quét.", "err");
        return;
      }
      const options = { page: "__all__", allPages: true };
      // Tờ khai đã nhập thay cho bước đọc giấy: BE map thẳng, không gửi tệp ở lượt điền (tệp vẫn đính kèm bên dưới).
      if (toKhai) options.giayDeNghi = toKhai.data;
      const isAmendmentWorkflow = !!cfg.businessWorkflow;
      if (isAmendmentWorkflow) {
        const detected = await sendToContent({ action: "detectBusinessChangeStage" });
        if (!detected || detected.stage === "unknown") {
          setStatus("Trang hiện tại không thuộc luồng nghiệp vụ hộ kinh doanh đã chọn. Hãy mở đúng hồ sơ rồi chạy lại.", "err");
          return;
        }
        options.businessStage = detected.stage;
        // Pipeline thay đổi tự quyết định page theo nội dung hồ sơ, không chạy đủ 8 trang.
        delete options.allPages;
        options.page = `__${cfg.businessWorkflow}__`;
      }
      // Điền đợt 2 hộ kinh doanh (BE khai secondPass "hkd"): BE soát lại ở nền, engine đính kèm TRƯỚC rồi lấy các trang đã
      // soát mới điền 8 trang. Chỉ hồ sơ thành lập mới đọc từ tệp (tờ khai nhập tay không có giấy để soát).
      const hkdSecondPass = cfg.secondPass === "hkd" && !isAmendmentWorkflow && !cfg.enterprisePortal && !toKhai;
      if (hkdSecondPass) options.fillSupports = ["secondPassHkd"];

      setStatus(toKhai ? "Đang lấy thông tin từ tờ khai đã nhập..." : " Đang phân tích tài liệu...", "info");
      options.dossierId = ensureDossierId();
      const res = await api.process({ procedure: cfg.key, options, files: toKhai ? [] : payloadFiles });
      console.log("[BE fill-all]", { extracted: res.extracted, stats: res.stats });
      businessFillSupportCode = String(res.requestId || res.sessionId || "").trim();
      // BE chỉ soát khi bật đợt 2 / tài khoản thuộc diện / còn chỗ chạy: hỏi một lần, chưa soát ("none") thì giữ thứ tự cũ
      // (điền rồi mới đính kèm).
      const secondPassAt = Date.now();
      let secondPassOn = false;
      if (hkdSecondPass && businessFillSupportCode) {
        const sp = await api.secondPass(businessFillSupportCode).catch(() => null);
        secondPassOn = sp?.status === "pending" || sp?.status === "done";
      }
      showSupportCode(businessFillSupportCode);
      // Ghi trước khi content bắt đầu state machine: các postback sẽ phá iframe/popup hiện tại.
      await saveSession();
      const pages = res.pages || {};
      if (!Object.keys(pages).length) {
        setStatus(isAmendmentWorkflow
          ? "Backend không xác định được trang thay đổi/người nộp từ hồ sơ. Kiểm tra lại tài liệu."
          : "Backend không trả dữ liệu 8 trang. Kiểm tra lại.", "err");
        return;
      }
      if (isAmendmentWorkflow && (!res.businessFlow || res.businessFlow.workflow !== cfg.businessWorkflow)) {
        setStatus("Backend chưa trả đúng metadata luồng nghiệp vụ hộ kinh doanh.", "err");
        return;
      }
      const businessSearch = res.businessFlow?.search || res.extracted?.businessSearch || null;
      if (isAmendmentWorkflow) {
        console.log("[HKD businessFlow]", JSON.stringify({
          workflow: res.businessFlow?.workflow,
          search: businessSearch,
          pageOrder: res.businessFlow?.pageOrder,
        }));
      }

      // Gộp bước đính kèm: lấy kế hoạch đính kèm cho CÙNG bộ file để tự đính kèm sau khi điền xong 8 trang.
      let attachPayload = null;
      if (payloadFiles.length) try {
        setStatus("Đang phân tích & phân loại tài liệu đính kèm...", "info");
        const attachFiles = await toPdfForAttach(payloadFiles);
        const attachOptions = cfg.supportsSplitDocuments ? { splitDocuments: !!attachSplitDocuments } : {};
        const planRes = await api.attachmentPlan({
          procedure: cfg.key, options: attachOptions, files: attachFiles, compressUpload: cfg.attachCompress === true,
        });
        console.log("[BE AttachmentPlan][HKD merged]", { attachments: planRes.attachments, errors: planRes.errors });
        const attachments = planRes.attachments || [];
        // Tệp nhiều giấy được BE chia theo trang (sourceSegments) → cắt PDF trước khi engine HkdOnline đính.
        if (attachments.length) attachPayload = await applyMergeGroups(attachFiles, attachments);
        else console.warn("[HKD] Không có kế hoạch đính kèm — chỉ điền 8 trang:", planRes.errors);
      } catch (e) {
        console.warn("[HKD] Lỗi lấy kế hoạch đính kèm — chỉ điền 8 trang:", e?.message || e);
      }

      // Cổng ĐKKD qua mạng có engine điền RIÊNG (content/procedures/enterprise-registration.js):
      // menu trang, nút Lưu và id control khác hẳn HkdOnline nên không dùng chung state machine.
      const startRes = await sendToContent({
        action: cfg.enterprisePortal
          ? "startEnterpriseFillAll"
          : (isAmendmentWorkflow ? "startChangeBusiness" : "startFillAllBusiness"),
        // Gửi kèm dữ liệu wizard để engine tự mở hồ sơ nếu lượt bấm này rơi vào lúc còn ở wizard
        // (lưới đỡ cho bước tiền kiểm getEnterpriseStage).
        enterpriseFlow: cfg.enterprisePortal ? {
          registrationType: "NEW",
          registrationLabel: "Thành lập mới",
          entityLabel: cfg.enterpriseEntityLabel || "",
          entityValue: cfg.enterpriseEntityValue || "",
          procedureKey: cfg.key,
          procedureLabel: cfg.label,
        } : null,
        pages,
        businessFlow: res.businessFlow || null,
        businessSearch,
        attachPayload,
        businessDefaults: buildBusinessDefaults(currentUser),
        // Mốc tính hạn chờ kết quả soát là lúc BE trả lượt điền (lượt soát bắt đầu từ đó).
        secondPass: secondPassOn ? { requestId: businessFillSupportCode, at: secondPassAt } : null,
      });
      if (startRes?.error) {
        setStatus(startRes.error, "err");
        return;
      }
      if (startRes?.openingDossier) {
        // Chặng mở hồ sơ đang chạy trên cổng; panel sẽ tự quét tiếp khi tới khối dữ liệu.
        await setEnterprisePendingFill(cfg.key);
        setStatus("", "");
        return;
      }
      if (isAmendmentWorkflow) {
        const pageCount = res.businessFlow.pageOrder?.length || Object.keys(pages).length;
        setStatus(attachPayload
          ? `Đang tiếp tục từ bước hiện tại, sửa ${pageCount} trang cần thiết rồi tự đính kèm. Đừng thao tác trên trang.`
          : `Đang tiếp tục từ bước hiện tại và sửa ${pageCount} trang cần thiết. Đừng thao tác trên trang.`, "ok");
      } else {
        setStatus(attachPayload && secondPassOn
          ? "Đang tự đính kèm rồi điền & lưu 8 trang. Đừng thao tác trên trang cho tới khi xong."
          : attachPayload
          ? "Đang tự điền & lưu 8 trang rồi TỰ ĐÍNH KÈM. Đừng thao tác trên trang cho tới khi xong."
          : "Đang tự điền & lưu lần lượt 8 trang. Đừng thao tác trên trang cho tới khi xong.", "ok");
      }
    } catch (e) {
      if (e.unauthorized) {
        await AuthStore.clearTokens();
        setStatus("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", "err");
        showLogin();
      } else {
        console.warn("[AutoFill] Điền & lưu 8 trang lỗi:", e);
        setStatus(e, "err");
      }
    } finally {
      window.__AUTOFILL_HCC_POPUP_BUSY__ = false;
      fillAllBtn.disabled = false;
    }
  });
}

if (attachStepBtn) {
  attachStepBtn.addEventListener("click", async () => {
    if (window.__AUTOFILL_HCC_POPUP_BUSY__) return;
    await autoDetectProcedure({ clearChoiceSelection: false }); // giữ lựa chọn tay ở màn HKD dùng chung
    const cfg = currentConfig();
    if (!cfg.hasAttachmentStep) {
      setStatus("Thủ tục này chưa có bước đính kèm tự động.", "err");
      return;
    }
    if (!files.length) {
      setStatus("Chưa có file nào để đính kèm.", "err");
      return;
    }
    // Chốt chặn PDPL: đính kèm cũng xử lý dữ liệu → cần đồng ý trong phiên (đồng ý xong tự chạy lại).
    if (!(await requireConsent(attachStepBtn))) return;

    window.__AUTOFILL_HCC_POPUP_BUSY__ = true;
    if (ocrBtn) ocrBtn.disabled = true;
    attachStepBtn.disabled = true;
    hideSupportCode(); // ẩn mã hỗ trợ của lượt trước tới khi có kết quả mới
    try {
      setStatus("Đang đọc file...", "info");
      await ensureSelectedFilesLoaded();
      // Bắc Ninh 3 bước: bước đính kèm phải mở đúng tab "Thành phần hồ sơ" trước.
      if (isBacNinhThreeStepProcedure(cfg)) {
        const tabRes = await sendToContent({ action: "openBacNinhTab", tabName: "taithanhphan" });
        if (tabRes?.error) throw new Error(tabRes.error);
      }
      // Không bắt buộc đã process bước 2: nếu có session đúng thủ tục thì truyền để backend dùng hint,
      // không có thì vẫn đính kèm bình thường (planner xử lý session=None).
      const sid = lastProcessSession?.procedure === cfg.key ? lastProcessSession.sessionId : null;
      const res = await runAttachmentPlanForCurrentFiles(sid ? { sessionId: sid } : {});
      showSupportCode(res?.requestId);
      if (res?.error) {
        console.warn("[Popup] Attach step failed", res);
        setStatus(res.error, "err");
      } else if (res.attachFiles) {
        setStatus(res.message, res.warn ? "warn" : "ok");
        renderAttachResult(res.attachFiles, res.attachRetry, res.details);
      } else {
        setStatus(res.message, res.warn ? "warn" : "ok", res.details);
      }
    } catch (e) {
      if (e.unauthorized) {
        await AuthStore.clearTokens();
        setStatus("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", "err");
        showLogin();
      } else {
        console.warn("[AutoFill] Đính kèm lỗi:", e);
        setStatus(e, "err");
      }
    } finally {
      window.__AUTOFILL_HCC_POPUP_BUSY__ = false;
      if (ocrBtn) ocrBtn.disabled = false;
      refreshAttachStepUI();
    }
  });
}

function hasMeaningfulFieldValue(field) {
  if (!field || field.default === true) return false;
  const value = field.value;
  if (value == null) return false;
  if (typeof value === "string") return value.trim().length > 0;
  if (Array.isArray(value)) return value.length > 0;
  if (typeof value === "object") return Object.keys(value).length > 0;
  return true; // số 0 và boolean false vẫn là giá trị hợp lệ
}

function hasUsableProcessData(fields) {
  return Array.isArray(fields) && fields.some(hasMeaningfulFieldValue);
}

function safeFieldCodes(values) {
  return [...new Set((Array.isArray(values) ? values : [])
    .map((value) => String(value || "").trim())
    .filter((value) => value && value.length <= 80 && /^[\p{L}\p{N}_$.[\]-]+$/u.test(value)))]
    .slice(0, 12);
}

function buildFillDetails(fillRes, processErrors, totalFields) {
  const details = [];
  const filled = Math.max(0, Number(fillRes?.filled || 0));
  const notFound = safeFieldCodes(fillRes?.notFound);
  const fillErrors = Array.isArray(fillRes?.errors) ? fillRes.errors : [];
  const extractWarnings = Array.isArray(processErrors) ? processErrors : [];
  if (filled < totalFields) details.push(`Có ${Math.max(0, totalFields - filled)} thông tin chưa được điền.`);
  // Câu engine báo nguyên văn cho cán bộ (vd ngành cổng không có trong danh mục ngành nghề).
  for (const notice of (Array.isArray(fillRes?.notices) ? fillRes.notices : []).slice(0, 5)) {
    if (notice) details.push(String(notice).slice(0, 300));
  }
  if (notFound.length) details.push(`Mã ô hỗ trợ: ${notFound.join(", ")}.`);
  if (fillErrors.length) details.push(`Có ${fillErrors.length} cảnh báo khi điền biểu mẫu.`);
  if (extractWarnings.length) details.push(`Có ${extractWarnings.length} cảnh báo khi đọc hồ sơ.`);
  return details;
}

// Thủ tục fillWithAttach (form + bảng thành phần hồ sơ CHUNG một trang): điền xong tự đính kèm luôn cùng
// bộ file, giống nút gộp của đăng ký kinh doanh. Mã hỗ trợ giữ mã của lượt điền (/process).
async function attachAfterFill(fillOutcome, sessionId) {
  // Bước điền hỏng (sai trang, không đọc được giấy tờ) → dừng, giữ thông báo lỗi của bước điền.
  if (!fillOutcome?.ok) return;
  // Điền theo tờ khai đã nhập mà chưa chọn tệp nào: không có gì để đính, giữ thông báo của bước điền.
  if (!files.length) return;
  setStatus("Đã điền xong. Đang phân loại & đính kèm giấy tờ...", "info");
  const res = await runAttachmentPlanForCurrentFiles(sessionId ? { sessionId } : {});
  const details = [...(fillOutcome.details || []), ...(res?.details || [])];
  if (res?.error) {
    setStatus(`${fillOutcome.message} Chưa đính kèm được: ${res.error}`, "warn", details);
    return;
  }
  const type = fillOutcome.partial || res.warn ? "warn" : (res.inProgress ? "info" : "ok");
  // Có danh sách từng tệp: một nút "Xem chi tiết" duy nhất — lưu ý của bước điền gộp vào khối đó.
  setStatus(`${fillOutcome.message} ${res.message || ""}`.trim(), type, res.attachFiles ? [] : details);
  if (res.attachFiles) renderAttachResult(res.attachFiles, res.attachRetry, details);
}

// Điền đợt 2: BE soát lại ở nền trong lúc lượt đầu đang điền, popup hỏi kết quả rồi ghi lại các ô BE sửa. Điền xong
// chờ thêm tối đa SECOND_PASS_WAIT_MS; quá hạn thì thôi, không ghi muộn lên biểu mẫu cán bộ đang rà. Luôn gửi
// patchFields kể cả khi không có ô nào: ảnh chụp form của lượt điền được hoãn tới bước này.
const SECOND_PASS_WAIT_MS = 8000;
const SECOND_PASS_POLL_MS = 1500;

async function applySecondPass(requestId, baseFields, formSnapshot) {
  let fields = [];
  const deadline = Date.now() + SECOND_PASS_WAIT_MS;
  try {
    for (;;) {
      const res = await api.secondPass(requestId);
      console.info("[AutoFill] Kết quả soát đợt 2:", res?.status, Array.isArray(res?.fields) ? res.fields.length : res);
      if (res?.status === "done") {
        fields = Array.isArray(res.fields) ? res.fields : [];
        break;
      }
      if (res?.status !== "pending" || Date.now() + SECOND_PASS_POLL_MS > deadline) break;
      await new Promise((resolve) => setTimeout(resolve, SECOND_PASS_POLL_MS));
    }
  } catch (e) {
    console.warn("[AutoFill] Hỏi kết quả điền đợt 2 lỗi:", e);
  }
  const res = await sendToContent({ action: "patchFields", fields, baseFields, formSnapshot });
  if (res?.error) console.warn("[AutoFill] Điền đợt 2 lỗi:", res.error);
}

async function dispatchFill(allFields, errors, page = null, requestId = "") {
  // errors[] từ BE có thể chứa chi tiết OCR/LLM kỹ thuật → chỉ log, KHÔNG hiện thô lên UI.
  if (errors && errors.length) console.warn("[AutoFill] Cảnh báo trích xuất:", errors);
  if (!hasUsableProcessData(allFields)) {
    const details = Array.isArray(errors) && errors.length
      ? [`Có ${errors.length} cảnh báo khi đọc hồ sơ.`]
      : [];
    setStatus("Không đọc được thông tin từ giấy tờ. Kiểm tra lại ảnh/tệp rồi thử lại.", "err", details);
    return { ok: false, reason: "no-usable-data", filled: 0 };
  }
  setStatus(page
    ? `Đang điền dữ liệu vào trang "${page.label}"...`
    : "Đang điền dữ liệu vào biểu mẫu...",
    "info"
  );
  const procedure = currentConfig()?.key || "";
  const secondPass = !!(requestId && !page && currentConfig()?.secondPass);
  // Ảnh chụp form sau khi điền (content/form-snapshot) — gắn với lượt /process vừa xong.
  const formSnapshot = requestId && PORTAL_STEP_RULES && !page ? { requestId, stepRules: PORTAL_STEP_RULES } : null;
  let panelMinimized = false;
  try {
    // Bắc Ninh 3 bước: trước khi điền phải mở đúng tab "Nhập đơn đăng ký".
    if (BAC_NINH_THREE_STEP_PROCEDURES.has(procedure)) {
      const tabRes = await sendToContent({ action: "openBacNinhTab", tabName: "nhapdondangky" });
      if (tabRes?.error) {
        setStatus(tabRes.error, "err");
        return { ok: false, reason: "registration-tab-unavailable", filled: 0 };
      }
    }
    // Trang có thể reload ngay sau khi cán bộ bấm sang bước đính kèm. Chốt session trước khi ẩn
    // iframe để panel mới luôn dựng lại được đúng file, kể cả lượt save từ input còn đang chạy.
    const sessionSaved = await saveSession();
    if (sessionSaved === false) {
      console.warn("[AutoFill] Điền tiếp nhưng phiên file chưa được lưu bền vững", {
        procedure,
        fileCount: files.length,
      });
    }
    // Chỉ ẩn SAU khi BE đã trả dữ liệu dùng được, nhưng TRƯỚC khi content bắt đầu điền DOM.
    const panelRes = await sendToContent({ action: "minimizePanelForFill", procedure });
    panelMinimized = !!panelRes?.minimized;
    if (panelRes?.error) console.warn("[AutoFill] Không thu nhỏ được panel trước khi điền:", panelRes.error);

    const fillRes = await sendToContent({
      action: "fillFields",
      fields: allFields,
      procedure,
      businessPage: page?.key || "",
      // Mọi trang HKD đều cần defaults theo địa bàn (ghi chú ngành nghề, lý do giải thể, địa chỉ
      // nhận kết quả...), không riêng trang ngành nghề như trước.
      businessDefaults: page?.key ? buildBusinessDefaults(currentUser) : null,
      // Biểu mẫu Cổng DVC quốc gia mới: "Kính gửi" / "Tại" lấy theo địa bàn của tài khoản trợ lý.
      toolAccount: { tinh: currentUser?.tinh || "", xa: currentUser?.xa || "" },
      formSnapshot,
      // Có điền đợt 2 thì chụp sau khi đợt 2 ghi xong (applySecondPass), để ảnh là giá trị engine điền cuối cùng.
      deferSnapshot: secondPass,
    });
    if (secondPass && !fillRes?.error) await applySecondPass(requestId, allFields, formSnapshot);
    const filled = Math.max(0, Number(fillRes?.filled || 0));
    const details = buildFillDetails(fillRes, errors, allFields.length);
    if (fillRes?.error || filled === 0) {
      console.warn("[AutoFill] Điền form lỗi:", fillRes?.error || fillRes);
      if (panelMinimized) await sendToContent({ action: "restorePanelAfterFillFailure" });
      setStatus(
        fillRes?.error || "Không điền được dữ liệu vào biểu mẫu. Vui lòng kiểm tra trang và thử lại.",
        "err",
        details
      );
      return { ok: false, reason: "fill-failed", filled: 0, details };
    }

    const hasWarnings = filled < allFields.length
      || !!fillRes?.notFound?.length
      || !!fillRes?.errors?.length
      || !!fillRes?.notices?.length
      || !!errors?.length;
    const pageSuffix = page ? ` ở trang "${page.label}"` : "";
    const message = hasWarnings
      ? `Đã điền ${filled} thông tin${pageSuffix}. Vui lòng rà soát các ô còn trống.`
      : `Đã điền ${filled} thông tin${pageSuffix}.`;
    setStatus(message, hasWarnings ? "warn" : "ok", details);
    await showPageToast(
      hasWarnings
        ? `Đã điền ${filled} thông tin. Vui lòng rà soát các ô còn trống.`
        : `Đã điền xong ${filled} thông tin.`,
      hasWarnings ? "warn" : "success"
    );
    if (panelMinimized) await sendToContent({ action: "markPanelFillComplete" });
    return { ok: true, filled, partial: hasWarnings, details, message };
  } catch (error) {
    console.warn("[AutoFill] Điền form lỗi:", error);
    if (panelMinimized) {
      try { await sendToContent({ action: "restorePanelAfterFillFailure" }); } catch (_) { /* ignore */ }
    }
    setStatus("Không điền được dữ liệu vào biểu mẫu. Vui lòng kiểm tra trang và thử lại.", "err");
    return { ok: false, reason: "fill-exception", filled: 0 };
  }
}

// ===== Rà soát bbox: card "Xem trên ảnh" cho từng ô AI đã điền =====
function clearReviewCard() {
  if (!reviewCardEl) return;
  reviewCardEl.hidden = true;
  reviewCardEl.innerHTML = "";
  postPanelHeight();
}

// Nạp sources theo requestId (BE trả 404 nếu thủ tục không bật review) → đẩy xuống content + render card.
async function maybeShowReview(requestId, reviewToken) {
  clearReviewCard();
  if (!requestId || !reviewToken) return;
  const sources = await api.getReviewSources(requestId, reviewToken);
  const byName = sources && sources.fields;
  if (!byName || !Object.keys(byName).length) return;
  await sendToContent({
    action: "attachSources",
    sourcesByName: byName,
    baseUrl: window.BACKEND_URL,
    requestId,
    reviewToken,
  });
  renderReviewCard(byName);
}

function renderReviewCard(byName) {
  if (!reviewCardEl) return;
  const entries = Object.entries(byName);
  const withBbox = entries.filter(([, s]) => Array.isArray(s.bbox)).length;
  reviewCardEl.innerHTML = "";

  // Thu gọn mặc định: chỉ hiện nút tiêu đề; bấm mới xổ danh sách (tránh khối dài choán panel).
  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "review-card__toggle";
  toggle.setAttribute("aria-expanded", "false");
  const tLabel = document.createElement("span");
  tLabel.textContent = `🔍 Rà soát thông tin AI đã điền (${entries.length} mục, ${withBbox} có ảnh nguồn)`;
  const caret = document.createElement("span");
  caret.className = "review-card__caret";
  caret.setAttribute("aria-hidden", "true");
  caret.textContent = "▾";
  toggle.append(tLabel, caret);
  reviewCardEl.appendChild(toggle);

  const body = document.createElement("div");
  body.className = "review-card__body";
  body.hidden = true;
  toggle.addEventListener("click", () => {
    const open = toggle.getAttribute("aria-expanded") !== "true";
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    body.hidden = !open;
    postPanelHeight();
  });

  if (entries.length > 1) {
    const allBtn = document.createElement("button");
    allBtn.type = "button";
    allBtn.className = "review-card__all";
    allBtn.textContent = "▶ Rà soát tất cả (dùng ‹ › để lướt)";
    allBtn.addEventListener("click", () => sendToContent({ action: "reviewAll" }));
    body.appendChild(allBtn);
  }

  const list = document.createElement("ul");
  list.className = "review-card__list";
  for (const [name, src] of entries) {
    const li = document.createElement("li");
    li.className = "review-item";
    const text = document.createElement("div");
    text.className = "review-item__text";
    const lab = document.createElement("div");
    lab.className = "review-item__label";
    lab.textContent = src.label || name;
    const val = document.createElement("div");
    val.className = "review-item__value";
    val.textContent = src.value || "";
    val.title = src.value || "";
    text.append(lab, val);
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "review-item__btn" + (src.bbox ? "" : " no-bbox");
    btn.textContent = src.bbox ? "Xem trên ảnh" : "Xem ảnh";
    btn.addEventListener("click", () => sendToContent({ action: "reviewField", name }));
    li.append(text, btn);
    list.appendChild(li);
  }
  body.appendChild(list);
  reviewCardEl.appendChild(body);

  reviewCardEl.hidden = false;
  postPanelHeight();
}

// ===== Auto-fit chiều cao: báo chiều cao nội dung cho panel cha (content.js) =====
function postPanelHeight() {
  if (!IS_EMBEDDED) return;
  // Đo body.scrollHeight (chiều cao NỘI DUNG thật) chứ KHÔNG dùng documentElement.scrollHeight:
  // documentElement luôn ≥ viewport iframe, nên khi panel đã cao rồi thì nó không bao giờ báo nhỏ hơn
  // → panel bị "bánh cóc" chỉ phình không co lại (thừa khoảng trắng ở cuối khi thu gọn nội dung).
  const h = Math.ceil(document.body.scrollHeight) + 2;
  parent.postMessage({ type: "autofill-hcc-resize", height: h }, "*");
}
if (IS_EMBEDDED) {
  // Panel cha có thể bị display:none trong lúc fill, khiến iframe giữ chiều cao tối thiểu.
  // Khi panel được mở lại ở bước đính kèm, đo lại theo yêu cầu thay vì chờ ResizeObserver tự phát hiện.
  window.addEventListener("message", (e) => {
    if (e.source !== window.parent || e.data?.type !== "autofill-hcc-request-resize") return;
    postPanelHeight();
  });
}
if (IS_EMBEDDED && typeof ResizeObserver !== "undefined") {
  const ro = new ResizeObserver(() => postPanelHeight());
  // Quan sát body (chiều cao nội dung) — đổi thủ tục / mở-đóng khối giấy tờ đều đổi body → báo lại panel.
  ro.observe(document.body);
  window.addEventListener("load", postPanelHeight);
}

// ===== Khởi động =====
// Các khối UI phía dưới cũng khởi tạo bất đồng bộ. Giữ Promise này để ô "Đi đến thủ tục"
// không được selectProcedure()/saveSession() trước khi file của tab đã restore xong.
const popupBootstrapReady = bootstrap();

// ===== Lịch sử cập nhật (changelog) — thuần FE, dữ liệu ở changelog.js =====
// Trigger là nút "★ Lịch sử" trên HEADER panel (content.js) → gửi postMessage vào iframe này.
(function initReleaseHistory() {
  const pop = document.getElementById("releasePopover");
  const closeBtn = document.getElementById("releaseClose");
  const list = document.getElementById("releaseList");
  if (!pop || !list) return;

  // Version hiện tại lấy TỰ ĐỘNG từ manifest → đánh dấu bản "đang dùng" trong danh sách.
  let current = "";
  try { current = (chrome.runtime.getManifest() || {}).version || ""; } catch (_) { }

  const releases = (typeof APP_RELEASES !== "undefined" && Array.isArray(APP_RELEASES)) ? APP_RELEASES : [];
  list.innerHTML = "";
  for (const r of releases) {
    const isCurrent = String(r.version) === String(current);
    const art = document.createElement("article");
    art.className = "release" + (isCurrent ? " current" : "");

    const meta = document.createElement("div");
    meta.className = "release-meta";
    const ver = document.createElement("span");
    ver.className = "release-version";
    ver.textContent = "Phiên bản " + r.version;
    meta.appendChild(ver);
    if (isCurrent) {
      const b = document.createElement("span");
      b.className = "badge-current";
      b.textContent = "ĐANG DÙNG";
      meta.appendChild(b);
    }
    if (r.date) {
      const d = document.createElement("span");
      d.className = "release-date";
      d.textContent = r.date;
      meta.appendChild(d);
    }
    art.appendChild(meta);

    const ul = document.createElement("ul");
    for (const it of (r.items || [])) {
      const li = document.createElement("li");
      li.textContent = it;
      ul.appendChild(li);
    }
    art.appendChild(ul);
    list.appendChild(art);
  }

  function setOpen(open) { pop.hidden = !open; }
  // Nút "★ Lịch sử" trên header panel (content.js) gửi message vào iframe → toggle popover.
  window.addEventListener("message", (e) => {
    if (e.data && e.data.type === "autofill-hcc-open-history") setOpen(pop.hidden);
  });
  closeBtn && closeBtn.addEventListener("click", () => setOpen(false));
  document.addEventListener("click", (e) => {
    if (!pop.hidden && !pop.contains(e.target)) setOpen(false);
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") setOpen(false); });
})();


// ===== LOCATION MANAGEMENT: Chọn tỉnh/xã =====
const provinceSelect = document.getElementById("provinceSelect");
const wardSelect = document.getElementById("wardSelect");
const locationStatus = document.getElementById("locationStatus");
const locationSection = document.getElementById("locationSection");

const LOCATION_STORAGE_KEY = "autofill_user_location";
// Cờ MỘT LẦN cho content/agency-select.js: mở trang thủ tục xong thì tự chọn Tỉnh/Xã ở khối
// "Chọn cơ quan thực hiện". Chỉ đặt khi người dùng bấm "Mở trang kê khai" → không tự động can
// thiệp khi cán bộ tự duyệt cổng bằng tay.
const AGENCY_ARM_KEY = "autofill_agency_autoselect";
// Cờ tương ứng cho content/procedures/enterprise-registration.js: thủ tục thành lập doanh nghiệp
// nộp thẳng trên dangkyquamang.dkkd.gov.vn (không qua khối "Chọn cơ quan thực hiện" của cổng QG),
// nên phần "lên đạn" là loại đăng ký + loại hình cần chọn ở wizard ba bước đầu.
const ENTERPRISE_ARM_KEY = "autofill_enterprise_autostart";
let currentLocation = { province: "", provinceSlug: "", ward: "" };

// Popup chạy trong iframe extension, KHÔNG có content/locations.js (đó là bản cho content script).
// Bản dùng ở đây là popup-locations.js → window.popupLocationManager; nhận cả hai tên cho chắc.
function locationStore() {
  return window.popupLocationManager || window.locationManager || null;
}

async function initLocationManager() {
  const store = locationStore();
  if (!store) {
    locationStatus.textContent = '✗ Chưa nạp được dữ liệu tỉnh/xã';
    locationStatus.className = 'status err';
    console.error('[Popup] Thiếu popup-locations.js — không có dữ liệu tỉnh/xã');
    return;
  }
  if (!store.loaded) {
    try {
      await store.load();
    } catch (error) {
      locationStatus.textContent = '✗ Lỗi nạp dữ liệu tỉnh/xã';
      locationStatus.className = 'status err';
      console.error('[Popup] Failed to load LocationManager:', error);
      return;
    }
  }

  // Danh sách tỉnh dựng trước; địa chỉ mặc định do applyStoredLocation() chốt (có thể phải chờ
  // /auth/me trả về nên tách riêng, gọi lại được nhiều lần).
  for (const prov of store.getProvinces()) {
    const option = document.createElement('option');
    option.value = prov.slug;
    // Nhãn đọc cho cán bộ (BE trả "label", vd "Thành phố Bắc Ninh"); tên khớp option trên cổng
    // DVC vẫn là prov.text và chỉ lấy theo slug ở handler 'change' bên dưới.
    option.textContent = prov.label || prov.text;
    provinceSelect.appendChild(option);
  }
  await applyStoredLocation();

  // Event listeners — KHÔNG có nút Lưu: chọn tới đâu ghi tới đó.
  provinceSelect.addEventListener('change', (e) => {
    const slug = e.target.value;
    currentLocation.provinceSlug = slug;
    // Tên tỉnh lưu lại phải là tên trong danh mục (khớp option trên cổng DVC), KHÔNG phải nhãn
    // đang hiển thị — nhãn có thể khác ("Thành phố Bắc Ninh") thì cổng không tìm ra option.
    currentLocation.province = slug
      ? (locationStore()?.getProvinces?.().find((p) => p.slug === slug)?.text || '')
      : '';
    currentLocation.ward = '';
    currentLocation.source = "manual";   // đã tự chọn -> đừng để mặc định tài khoản ghi đè nữa
    loadWards(slug, '');
    void persistLocation();
  });

  wardSelect.addEventListener('change', (e) => {
    currentLocation.ward = e.target.value;
    currentLocation.source = "manual";
    void persistLocation();
  });

  postPanelHeight();   // applyStoredLocation() ở trên đã đồng bộ nhãn + tóm tắt + gợi ý kê khai
}

async function persistLocation() {
  try {
    await chrome.storage.local.set({
      [LOCATION_STORAGE_KEY]: { username: currentUser?.username || "", ...currentLocation },
    });
  } catch (error) {
    locationStatus.textContent = '✗ Lỗi lưu địa chỉ';
    locationStatus.className = 'status err';
    console.error('[Popup] Failed to save location:', error);
    return;
  }
  showLocationSummary();
  refreshKeKhaiHint();
}

/**
 * Chốt địa chỉ đang dùng rồi đổ lên UI. Thứ tự ưu tiên:
 *   1. Lựa chọn cán bộ TỰ đổi (source: "manual") — không bao giờ bị ghi đè.
 *   2. Mặc định đã lưu của CHÍNH tài khoản đang đăng nhập.
 *   3. Tỉnh/xã gắn trong tài khoản (/auth/me) — giống cách tro-ly-nguoi-dan-backend seed location
 *      cho phiên chat mới (app/chat/router.py: location_for(user.tinh, user.xa)).
 * Gọi được nhiều lần: bootstrap() lấy /auth/me xong sẽ gọi lại để áp mặc định của tài khoản.
 */
async function applyStoredLocation() {
  const store = locationStore();
  if (!store?.loaded || !provinceSelect?.options.length) return;

  let stored = null;
  try { stored = (await chrome.storage.local.get(LOCATION_STORAGE_KEY))[LOCATION_STORAGE_KEY]; }
  catch (_) { /* dùng mặc định tài khoản */ }

  const keepStored = stored
    && (stored.source === "manual" || stored.username === currentUser?.username);
  const fromAccount = keepStored ? null : accountLocation(store);
  if (fromAccount) {
    currentLocation = fromAccount;
    await persistLocation();
  } else if (stored) {
    currentLocation = { ...currentLocation, ...stored };
  }

  provinceSelect.value = currentLocation.provinceSlug || "";
  loadWards(currentLocation.provinceSlug, currentLocation.ward);
  showLocationSummary();
  syncDestCombos();
  refreshKeKhaiHint();
}

/**
 * Đăng xuất -> QUÊN lựa chọn tỉnh/xã đã lưu (kể cả "manual"). Nhờ vậy phiên đăng nhập SAU (kể cả
 * cùng tài khoản) sẽ seed lại tỉnh/xã TỪ TÀI KHOẢN (accountLocation) thay vì giữ lựa chọn tay cũ.
 * Trước đây source="manual" giữ mãi -> đổi tay rồi logout/login vẫn ra chỗ đã đổi, không về theo tài khoản.
 */
async function forgetStoredLocation() {
  try { await chrome.storage.local.remove(LOCATION_STORAGE_KEY); } catch (_) { /* ignore */ }
  currentLocation = { province: "", provinceSlug: "", ward: "" };
  if (provinceSelect) provinceSelect.value = "";
  if (wardSelect) { wardSelect.innerHTML = ""; wardSelect.disabled = true; }
}

/** Tỉnh/xã gắn trong tài khoản -> địa chỉ mặc định, kèm dấu vết để biết là máy tự điền. */
function accountLocation(store) {
  const mapped = store?.locationFor?.(currentUser?.tinh, currentUser?.xa);
  if (!mapped?.provinceSlug) return null;
  return { ...mapped, source: "account", username: currentUser?.username || "" };
}

function locationIsComplete() {
  return !!(currentLocation.provinceSlug && currentLocation.ward);
}

/**
 * Tỉnh mà thủ tục ĐẶC THÙ của địa phương bắt buộc phải chọn, đọc từ tiền tố nhãn trong
 * ke_khai_links.json ("Quảng Ninh - Tách thửa…"). Thủ tục chung trả null.
 */
function procedureProvinceFor(link) {
  const match = /^(.+?)\s+-\s+/.exec(String(link?.label || "").normalize("NFC"));
  if (!match) return null;
  return locationStore()?.findProvince?.(match[1]) || null;
}

/**
 * Địa bàn trợ lý sẽ chọn cho thủ tục này. Thủ tục riêng của một tỉnh (vd Quảng Ninh) LUÔN chọn
 * đúng tỉnh đó dù địa chỉ đang lưu là tỉnh khác — chọn tỉnh khác thì cổng không ra thẻ/biểu mẫu
 * của tỉnh. Xã chỉ giữ khi địa chỉ đang lưu thuộc chính tỉnh đó.
 *
 * Thủ tục khai `agencyWard` (vd "Đặc khu Cô Tô") luôn chọn đúng xã đó, bỏ qua xã đang lưu.
 */
function agencyLocationFor(link) {
  const forced = procedureProvinceFor(link);
  const area = (!forced || forced.slug === currentLocation.provinceSlug)
    ? currentLocation
    : { province: forced.text, provinceSlug: forced.slug, ward: "" };
  const fixedWard = String(link?.agencyWard || "").trim();
  return fixedWard ? { ...area, ward: fixedWard } : area;
}

/** Đủ địa chỉ để "lên đạn" cho MỘT thủ tục cụ thể.
 *
 * Chỉ cần Tỉnh/Thành phố: cổng cho tìm cơ quan khi mới chọn tỉnh, Phường/Xã là tuỳ chọn. Có xã thì
 * trợ lý chọn luôn xã, không có thì chỉ chọn tỉnh rồi bấm tìm.
 */
function locationIsCompleteFor(link) {
  return !!agencyLocationFor(link).provinceSlug;
}

/** Chưa chọn xã (hoặc thủ tục cấp tỉnh) -> trợ lý chỉ chọn ô Tỉnh/Thành phố trên cổng. */
function agencyProvinceOnly(link) {
  return !!(link && link.provinceOnlyAgency) || !agencyLocationFor(link).ward;
}

/**
 * Thủ tục "Sở hoặc UBND xã" (`agencyLevelByAccount` = {xa: {...}, so: {...}}): tài khoản HCC tỉnh luôn nộp Sở;
 * tài khoản khác có xã đang chọn thì nộp UBND xã đó, chưa có xã thì nộp Sở. Cùng luật với BE
 * (app/procedures/agency_level.py) — BE chỉ trải sẵn nhánh theo xã CỦA TÀI KHOẢN, còn xã chọn tay trên popup
 * thì chỉ popup biết nên phải chọn lại ở đây.
 */
function agencyLevelFor(link) {
  const ward = String(agencyLocationFor(link).ward || "").trim();
  return currentUser?.role === "province" || !ward ? "so" : "xa";
}

/**
 * Lựa chọn "Phường/ Xã | Sở" (link khai `agencySoToggle`, vd đất đai Quảng Trị cấp tỉnh; BE chỉ gửi cho tài khoản cấp
 * xã của đúng tỉnh, bảng ở `agencySoToggles`). Mặc định "Sở"; cán bộ tích "Phường/ Xã" thì luồng cũ. Lựa chọn nhớ theo
 * từng thủ tục trong lượt mở panel. "" = thủ tục không có lựa chọn này.
 */
let agencySoToggleTable = {};
const agencySoChoice = {};
// Văn phòng đất đai cán bộ chọn trong ô chọn dưới hai ô tròn ({link.key: {name, ward}}, người dùng chốt 03/12/2026: chọn
// trong list, không khoá theo xã). Nhớ kèm xã lúc chọn — đổi xã thì về chi nhánh của xã mới.
const agencySoOfficeChoice = {};

function agencySoToggleOf(link) {
  const toggle = agencySoToggleTable[String(link?.agencySoToggle || "")];
  return toggle && typeof toggle === "object" ? toggle : null;
}

function agencySoLevelFor(link) {
  if (!agencySoToggleOf(link)) return "";
  return agencySoChoice[link.key] === "xa" ? "xa" : "so";
}

/** Văn phòng đã chọn trong list (đang tích ô thứ hai, tên có trong danh sách, xã chưa đổi); "" = theo chi nhánh của xã. */
function agencySoOfficeFor(link) {
  if (agencySoLevelFor(link) !== "so") return "";
  const chosen = agencySoOfficeChoice[link.key];
  if (!chosen?.name) return "";
  const norm = (s) => String(s || "").normalize("NFC").trim().toLowerCase();
  if (norm(chosen.ward) !== norm(agencyLocationFor(link).ward)) return "";
  const names = (agencySoToggleOf(link)?.soOptions || []).map((o) => o?.name);
  return names.includes(chosen.name) ? chosen.name : "";
}

/** Cấu hình thủ tục đã gộp nhánh cấp cơ quan; thủ tục không khai `agencyLevelByAccount` giữ nguyên. Đang tích "Sở" ở
 * lựa chọn "Phường/ Xã | Sở" thì gộp thêm nhánh `so` (selectSo, soAgencyByProvince, thẻ chi nhánh theo xã). */
function withAgencyLevel(link) {
  const branches = link?.agencyLevelByAccount;
  let merged = (!branches || typeof branches !== "object")
    ? link
    : { ...link, ...(branches[agencyLevelFor(link)] || {}) };
  if (agencySoLevelFor(link) === "so") {
    merged = { ...merged, ...(agencySoToggleOf(link).so || {}) };
    // Văn phòng chọn trong list đè chi nhánh theo xã ở thẻ "Nộp trực tuyến" (ô thứ hai trên cổng vẫn Sở NN&MT).
    const office = agencySoOfficeFor(link);
    if (office) merged = { ...merged, soOffice: office };
  }
  return merged;
}

/**
 * Thủ tục này có tick radio "Sở" cho ĐỊA BÀN đang chọn không.
 *
 * `selectSo` = bật cho mọi tỉnh. `selectSoProvinces` = CHỈ bật ở những tỉnh liệt kê (slug theo
 * /locations/catalog, vd "danang") — cùng một mã TTHC nhưng tỉnh khác vẫn nộp ở Phường/Xã, bật
 * tràn cho cả nước là hồ sơ đi lạc cấp tiếp nhận ngay từ bước chọn cơ quan.
 */
function selectSoFor(link) {
  if (!link) return false;
  link = withAgencyLevel(link);
  if (link.selectSo) return true;
  const provinces = Array.isArray(link.selectSoProvinces) ? link.selectSoProvinces : [];
  return provinces.includes(agencyLocationFor(link).provinceSlug);
}

/**
 * Cơ quan phải chọn ở ô thứ hai sau khi tick "Sở", theo TỈNH đang chọn.
 *
 * `soAgencyByProvince` = {slug tỉnh: tên cơ quan} — vd Đà Nẵng 2.000591 nộp ở "Chi cục An toàn thực
 * phẩm thành phố", không phải Sở cổng tự điền sẵn. Tỉnh vắng trong bảng trả "" = giữ Sở điền sẵn như cũ.
 */
/**
 * Cơ quan chọn ở ô thứ hai sau khi tick "Sở", theo tỉnh (`soAgencyByProvince`). Văn phòng đất đai Quảng Trị chọn trong
 * list (soOffice) KHÔNG vào ô này — ô thứ hai vẫn là Sở NN&MT (người dùng chốt 03/12/2026), văn phòng chỉ chốt thẻ
 * "Nộp trực tuyến" (submitCardIncludesFor).
 */
function soAgencyFor(link) {
  if (!selectSoFor(link)) return "";
  const byProvince = withAgencyLevel(link)?.soAgencyByProvince || {};
  return String(byProvince[agencyLocationFor(link).provinceSlug] || "").trim();
}

/**
 * Chuỗi chốt thẻ "Nộp trực tuyến" phải bấm cho ĐỊA BÀN đang chọn.
 *
 * `submitCardIncludesByWard` = {tên xã: chuỗi} — vd Đà Nẵng ra nhiều thẻ "Chi nhánh VPĐKĐĐ Khu vực N",
 * xã Liên Chiểu phải vào thẻ Khu vực 5. Xã không có trong bảng giữ nguyên `submitCardIncludes`.
 */
function submitCardIncludesFor(link) {
  link = withAgencyLevel(link);
  if (link?.soOffice) return link.soOffice;
  const byWard = link?.submitCardIncludesByWard;
  const ward = String(agencyLocationFor(link).ward || "").normalize("NFC").trim().toLowerCase();
  if (byWard && ward) {
    for (const [name, card] of Object.entries(byWard)) {
      if (String(name).normalize("NFC").trim().toLowerCase() === ward) return String(card || "");
    }
  }
  return link?.submitCardIncludes || "";
}

/** Tên tỉnh để IN RA cho cán bộ đọc; chỗ điền hộ trên cổng vẫn dùng area.province. */
function provinceLabel(provinceText) {
  return locationStore()?.labelFor?.(provinceText) || provinceText;
}

/** Phần địa bàn trợ lý sẽ chọn hộ, để in ra status/toast cho khớp số ô thật trên cổng. */
function agencyAreaLabel(link) {
  const area = agencyLocationFor(link);
  const prov = provinceLabel(area.province);
  // Tick Sở thì cổng KHÔNG dùng tới ô Phường/Xã — in tên xã ra là báo sai việc trợ lý sắp làm.
  if (selectSoFor(link)) {
    const soAgency = soAgencyFor(link);
    const base = soAgency ? `${soAgency}, ${prov}` : `Sở của ${prov}`;
    // Lựa chọn "Sở" của đất đai Quảng Trị: nói rõ chi nhánh VPĐK theo xã đang chọn ("…khu vực VI - tỉnh…" → "…khu vực VI").
    const branch = agencySoLevelFor(link) === "so" ? submitCardIncludesFor(link).split(" - ")[0] : "";
    return branch ? `${base} (${branch})` : base;
  }
  if (agencyProvinceOnly(link)) return prov;
  return `${area.ward}, ${prov}`;
}

function showLocationSummary() {
  const prov = provinceLabel(currentLocation.province);
  if (locationIsComplete()) {
    locationStatus.textContent = `✓ ${currentLocation.ward}, ${prov}`;
    locationStatus.className = 'status ok';
  } else if (currentLocation.provinceSlug) {
    locationStatus.textContent = `✓ ${prov} (có thể chọn thêm Phường/Xã)`;
    locationStatus.className = 'status ok';
  } else {
    locationStatus.textContent = '';
    locationStatus.className = 'status';
  }
}

/** Địa chỉ đổi -> cập nhật lại gợi ý ở mục "Mở trang kê khai" (mục đó init sau, có thể chưa sẵn). */
function refreshKeKhaiHint() {
  try {
    if (keKhaiSection && !keKhaiSection.hidden) updateKeKhaiUI();
  } catch (_) { /* mục kê khai chưa khởi tạo xong */ }
}

/** Chọn thủ tục ở "Loại thủ tục" -> thanh kê khai bám theo (nếu thủ tục đó có link). */
function syncKeKhaiSelection(key) {
  try {
    if (!keKhaiSelect || !keKhaiLinks().some((item) => item.key === key)) return;
    keKhaiSelect.value = key;
    updateKeKhaiUI();
  } catch (_) { /* mục kê khai chưa khởi tạo xong */ }
}

function loadWards(provinceSlug, selectedWard) {
  wardSelect.innerHTML = '';
  const placeholder = document.createElement('option');
  placeholder.value = '';
  placeholder.textContent = '-- Chọn phường/xã --';
  wardSelect.appendChild(placeholder);

  const data = provinceSlug ? locationStore()?.getWards(provinceSlug) : null;
  wardSelect.disabled = !data;
  if (!data) return;

  for (const ward of data.communes) {
    const option = document.createElement('option');
    option.value = ward;
    option.textContent = ward;
    if (ward === selectedWard) {
      option.selected = true;
      currentLocation.ward = ward;
    }
    wardSelect.appendChild(option);
  }
  syncDestCombos();
}

// Init location UI when popup loads
if (locationSection) {
  initLocationManager().catch(err => {
    console.error('[Popup] LocationManager init error:', err);
  });
}


// ===== Ô "Thủ tục" trong khối Đi đến thủ tục: 13 thủ tục có link kê khai =====
// Chọn ở đây set luôn pipeline điền tự động (cùng hệ key với auto-fill-hcc-backend).
const keKhaiSection = document.getElementById("keKhaiSection");
const keKhaiSelect = document.getElementById("keKhaiSelect");
const keKhaiStatus = document.getElementById("keKhaiStatus");

const KE_KHAI_STORAGE_KEY = "autofill_last_ke_khai_key";

// Danh mục link kê khai do BACKEND giữ (/api/v1/procedures/ke-khai-links) — extension không đóng gói
// data/procedure-links.js nữa. initKeKhaiPicker() nạp một lần rồi mọi chỗ đọc qua hàm này.
let keKhaiLinkList = [];
// Tài khoản mà danh mục đang nạp thuộc về: BE chỉ trả thủ tục riêng của tỉnh cho tài khoản đúng
// tỉnh, nên đăng nhập tài khoản khác ngay trong panel phải nạp lại. null = chưa nạp lần nào.
let keKhaiLinksUser = null;
let keKhaiLoadRun = 0;

function keKhaiLinks() {
  return keKhaiLinkList;
}

/** Nạp danh mục link kê khai theo tài khoản đang đăng nhập. false = có lượt nạp mới hơn chen ngang. */
async function fetchKeKhaiLinks() {
  const run = ++keKhaiLoadRun;
  keKhaiLinksUser = currentUser?.username || "";
  let list;
  try {
    const res = await api.keKhaiLinks();
    const tuBackend = Array.isArray(res?.links) ? res.links : [];
    // Bảng lựa chọn "Phường/ Xã | Sở" (chỉ có với tài khoản cấp xã của tỉnh khai bảng, vd Quảng Trị).
    agencySoToggleTable = (res?.agencySoToggles && typeof res.agencySoToggles === "object") ? res.agencySoToggles : {};
    // Lĩnh vực quầy (BE bản mới): bảng ghim dịch vụ lọc theo lĩnh vực. BE cũ không trả → không lọc được, vẫn ghim được.
    pinCategories = Array.isArray(res?.categories) ? res.categories : [];
    // Thủ tục cổng tỉnh chưa liên thông DVC quốc gia đi vòng qua thủ tục cầu — cấu hình ở
    // popup-ke-khai-di-vong.js, không phụ thuộc backend.
    list = window.KeKhaiDiVong ? window.KeKhaiDiVong.apDungDiVong(tuBackend) : tuBackend;
  } catch (error) {
    list = [];
    console.error('[Popup] Không lấy được danh mục link kê khai từ backend:', error);
  }
  if (run !== keKhaiLoadRun) return false;
  keKhaiLinkList = list;
  savePinCatalog();
  return true;
}

function renderKeKhaiOptions() {
  for (const option of Array.from(keKhaiSelect.options)) {
    if (option.value !== '') option.remove();
  }
  for (const item of pinnedFirst(keKhaiLinks())) {
    const option = document.createElement('option');
    option.value = item.key;
    option.textContent = (isPinned(item.key) ? "📌 " : "") + item.label;
    // Mã TTHC (backend khai ở data/ke_khai_links.json) để cán bộ tra bằng mã in trên giấy.
    // Để ở data-* chứ KHÔNG ghép vào textContent — ghép vào thì gõ "2" trong tên khớp mọi mã.
    if (item.code) option.dataset.code = item.code;
    keKhaiSelect.appendChild(option);
  }
  // Danh mục nạp xong SAU lần vẽ khối ghim đầu tiên → vẽ lại để có tên thủ tục ghim.
  renderPinBlock();
}

/** Đổi tài khoản ngay trong panel -> nạp lại danh mục theo tỉnh của tài khoản mới. */
async function reloadKeKhaiLinksForUser() {
  if (keKhaiLinksUser === null || !keKhaiSection || keKhaiSection.dataset.unavailable === "1") return;
  if (keKhaiLinksUser === (currentUser?.username || "")) return;
  const current = keKhaiSelect.value;
  if (!(await fetchKeKhaiLinks())) return;
  renderKeKhaiOptions();
  keKhaiSelect.value = keKhaiLinks().some((item) => item.key === current) ? current : '';
  syncDestCombos();
  updateKeKhaiUI();
}

function selectedKeKhaiLink() {
  return keKhaiLinks().find((item) => item.key === keKhaiSelect.value) || null;
}

/** Hiện / ẩn hai ô tròn "Phường/ Xã | Sở" theo thủ tục đang chọn và đánh dấu lựa chọn hiện tại. */
function renderAgencySoToggle(link) {
  const box = document.getElementById("agencySoToggle");
  if (!box) return;
  const level = link ? agencySoLevelFor(link) : "";
  box.hidden = !level;
  // Chữ ô thứ hai theo bảng BE (soText, vd "Văn phòng đất đai"); BE cũ chưa gửi thì "Sở".
  const soText = box.querySelector("[data-so-text]");
  if (soText && level) soText.textContent = agencySoToggleOf(link)?.soText || "Sở";
  for (const input of box.querySelectorAll('input[name="agencySoLevel"]')) input.checked = input.value === level;
  renderAgencySoOffice(link, level);
}

/**
 * Ô chọn văn phòng đất đai (BE gửi soOptions): tích "Văn phòng đất đai" thì ô này THAY CHỖ ô Phường/Xã ở khối địa chỉ
 * (người dùng chốt 03/12/2026: thay thế, không chèn thêm dòng), tích "Phường/ Xã" thì trả lại ô Phường/Xã. Mặc định chi
 * nhánh của xã đang lưu (submitCardIncludesFor), cán bộ chọn văn phòng khác thì trợ lý chọn đúng văn phòng đó trên cổng.
 */
function renderAgencySoOffice(link, level) {
  const select = document.getElementById("agencySoOffice");
  if (!select) return;
  const options = (link && agencySoToggleOf(link)?.soOptions) || [];
  const on = level === "so" && options.length > 0;
  // Ô chọn dạng combobox (enhanceSelectWithSearch) nằm ngay sau <select> gốc.
  const comboOf = (el) => (el?.nextElementSibling?.classList.contains("combo") ? el.nextElementSibling : null);
  const setHidden = (el, hidden) => { if (el) el.hidden = hidden; };
  setHidden(document.querySelector('label[for="wardSelect"]'), on);
  setHidden(comboOf(wardSelect), on);
  setHidden(document.querySelector('label[for="agencySoOffice"]'), !on);
  setHidden(comboOf(select), !on);
  // Dòng "✓ Xã …, Tỉnh …" nói về ô Phường/Xã đang ẩn → ẩn theo; nơi nộp đã in ở dòng trạng thái dưới ô Thủ tục.
  setHidden(locationStatus, on);
  if (!on) return;
  const current = submitCardIncludesFor(link);
  select.replaceChildren(...[{ name: "", wards: [] }, ...options].map((o) => {
    const opt = document.createElement("option");
    opt.value = o.name || "";
    opt.textContent = o.name || "-- Chọn văn phòng đất đai --";
    if (Array.isArray(o.wards) && o.wards.length) opt.title = o.wards.join(", ");
    return opt;
  }));
  select.value = options.some((o) => o.name === current) ? current : "";
  destCombos.office?.syncTrigger();
}

document.getElementById("agencySoOffice")?.addEventListener("change", (event) => {
  const link = selectedKeKhaiLink();
  if (!link || agencySoLevelFor(link) !== "so") return;
  const name = String(event.target?.value || "");
  agencySoOfficeChoice[link.key] = name ? { name, ward: agencyLocationFor(link).ward || "" } : null;
  updateKeKhaiUI();
});

document.getElementById("agencySoToggle")?.addEventListener("change", (event) => {
  const link = selectedKeKhaiLink();
  const value = event.target?.value;
  if (!link || !agencySoToggleOf(link) || (value !== "so" && value !== "xa")) return;
  agencySoChoice[link.key] = value;
  updateKeKhaiUI();
});

function updateKeKhaiUI() {
  const link = selectedKeKhaiLink();
  renderAgencySoToggle(link);
  if (!link) {
    keKhaiStatus.textContent = '';
    keKhaiStatus.className = 'status';
    return;
  }
  // Thủ tục doanh nghiệp nộp thẳng trên cổng ĐKKD qua mạng: không có khối chọn cơ quan, trợ lý đi
  // tiếp bằng ba bước wizard (loại đăng ký → loại hình → Bắt đầu) để vào khối dữ liệu hồ sơ.
  if (link.enterpriseFlow) {
    keKhaiStatus.textContent = `Trợ lý sẽ mở cổng đăng ký doanh nghiệp qua mạng, chọn "Thành lập mới doanh nghiệp" và "${link.enterpriseFlow.entityLabel}" rồi bấm "Bắt đầu" để vào hồ sơ. Cần đăng nhập tài khoản ĐKKD trước.`;
    keKhaiStatus.className = 'status info';
    return;
  }
  // Trang thủ tục không bắt chọn Tỉnh/Xã (directSubmit): bấm thẳng "Nộp hồ sơ" rồi "Nộp trực tuyến".
  if (link.directSubmit && link.bcaSubmit && opensOnBcaPortal(link)) {
    keKhaiStatus.textContent =
      'Trợ lý sẽ mở trang thủ tục trên Cổng DVC Bộ Công an rồi bấm "Nộp hồ sơ".';
    keKhaiStatus.className = 'status info';
    return;
  }
  if (link.directSubmit && link.bcaSubmit) {
    keKhaiStatus.textContent =
      'Trợ lý sẽ bấm "Nộp hồ sơ", "Nộp trực tuyến" rồi bấm tiếp "Nộp hồ sơ" trên Cổng DVC Bộ Công an.';
    keKhaiStatus.className = 'status info';
    return;
  }
  if (link.directSubmit) {
    keKhaiStatus.textContent = link.autoConfirm
      ? 'Trợ lý sẽ bấm "Nộp hồ sơ", "Nộp trực tuyến" rồi "Xác nhận" để vào hồ sơ.'
      : 'Trợ lý sẽ bấm "Nộp hồ sơ" rồi "Nộp trực tuyến" để mở biểu mẫu kê khai.';
    keKhaiStatus.className = 'status info';
    return;
  }
  // Cổng React mới bắt chọn Tỉnh/Xã trước khi vào biểu mẫu → trợ lý điền hộ nếu đã có địa chỉ.
  if (link.needsAgencySelect && !locationIsCompleteFor(link)) {
    keKhaiStatus.textContent =
      'Thủ tục này cần chọn Tỉnh/Thành phố trên cổng — chọn địa chỉ ở mục trên để trợ lý điền hộ.';
    keKhaiStatus.className = 'status warn';
  } else if (link.needsAgencySelect) {
    const area = agencyAreaLabel(link);
    keKhaiStatus.textContent = link.autoConfirm
      ? `Trợ lý sẽ chọn ${area}, bấm "Nộp trực tuyến" rồi "Xác nhận" để vào hồ sơ.`
      : `Trợ lý sẽ tự chọn ${area} và mở biểu mẫu kê khai.`;
    keKhaiStatus.className = 'status info';
  } else {
    keKhaiStatus.textContent = 'Sẽ mở tại tab hiện tại: ' + link.url;
    keKhaiStatus.className = 'status info';
  }
}

async function initKeKhaiPicker() {
  try {
    await popupBootstrapReady;
  } catch (error) {
    console.warn("[Popup] Khởi tạo chính chưa hoàn tất trước ô Đi đến thủ tục:", error);
  }
  // Lượt nạp lại theo tài khoản (reloadKeKhaiLinksForUser) chen ngang thì dùng luôn kết quả của nó.
  await fetchKeKhaiLinks();

  const links = keKhaiLinks();
  if (!links.length) {
    keKhaiSection.hidden = true;
    keKhaiSection.dataset.unavailable = "1";   // chế độ "Toàn bộ" không được bật lại mục rỗng
    // applyDestOpen() có thể đã chạy trước lúc này và lỡ hiện nút "Chuyển thủ tục khác" -> thu lại.
    try { refreshSwitchProcBtn(); } catch (_) { /* khối Đi đến thủ tục chưa init xong */ }
    console.error('[Popup] Không có link kê khai nào — kiểm tra /api/v1/procedures/ke-khai-links');
    return;
  }

  renderKeKhaiOptions();

  const saved = await chrome.storage.local.get(KE_KHAI_STORAGE_KEY);
  const savedKey = saved[KE_KHAI_STORAGE_KEY];
  // Ưu tiên thủ tục đang chọn ở "Loại thủ tục" (cùng hệ key với auto-fill-hcc-backend).
  const preferred = links.some((item) => item.key === selectedProcedureKey)
    ? selectedProcedureKey
    : (links.some((item) => item.key === savedKey) ? savedKey : '');
  keKhaiSelect.value = preferred;

  keKhaiSelect.addEventListener('change', () => {
    updateKeKhaiUI();
    void onKeKhaiProcedureChosen();
  });
  // savedKey là lựa chọn tiện ích dùng chung để lần sau mở nhanh, KHÔNG phải pipeline của tab này.
  // Chỉ event change hoặc nút mở trang mới được quyền gọi onKeKhaiProcedureChosen(); nếu gọi ngay
  // khi init, tab mới chưa có session sẽ kế thừa nhầm tên thủ tục của tab trước.
  syncDestCombos();
  updateKeKhaiUI();
  // initKeKhaiPicker() chạy async, chốt danh mục SAU applyDestOpen() đầu tiên -> phải chỉnh lại nút.
  try { refreshSwitchProcBtn(); } catch (_) { /* khối Đi đến thủ tục chưa init xong */ }
  postPanelHeight();
}

/** Chọn thủ tục ở chế độ Toàn bộ = chọn luôn pipeline điền tự động (cùng hệ key với backend). */
async function onKeKhaiProcedureChosen() {
  const link = selectedKeKhaiLink();
  if (!link) return;
  try { await chrome.storage.local.set({ [KE_KHAI_STORAGE_KEY]: link.key }); } catch (_) { /* ignore */ }
  if (PROCEDURES.some((p) => p.key === link.key) && selectedProcedureKey !== link.key) {
    await selectProcedure(link.key, { source: "manual" });
  }
}

/**
 * Link `bcaSubmit` trỏ THẲNG trang thủ tục Cổng DVC Bộ Công an (/bocongan/bothutuc/tthc?matt=…): thủ tục không
 * có trang DVCQG (vd 1.013066 đăng ký xe nhập khẩu) nên không có chặng "Nộp hồ sơ" → "Nộp trực tuyến" bên DVCQG.
 */
function opensOnBcaPortal(link) {
  try {
    return new URL(String(link?.url || "")).hostname === "dichvucong.bocongan.gov.vn";
  } catch (_) {
    return false;
  }
}

/** Mở trang kê khai của thủ tục đang chọn, kèm "lên đạn" cho content/agency-select.js. */
async function openKeKhaiPage() {
  const link = selectedKeKhaiLink();
  if (!link) return false;
  await onKeKhaiProcedureChosen();
  if (link.directSubmit) {
    // Không có khối Tỉnh/Xã: content/agency-select.js chỉ bấm "Nộp hồ sơ" rồi đi tiếp như thường.
    await chrome.storage.local.set({
      [AGENCY_ARM_KEY]: {
        // Link mở thẳng trang thủ tục cổng Bộ Công an → vào luôn chặng "bca" (bấm "Nộp hồ sơ" bên đó). Để trống
        // stage thì agency-select.js bên dichvucong.gov.vn sẽ bấm nhầm "Nộp hồ sơ" của trang DVCQG nào mở kế tiếp.
        ...(link.bcaSubmit && opensOnBcaPortal(link) ? { stage: "bca" } : {}),
        directSubmit: true,
        // "Nộp trực tuyến" ném sang Cổng DVC Bộ Công an -> bấm tiếp "Nộp hồ sơ" bên đó, chỉ ở trang đúng mã.
        bcaSubmit: !!link.bcaSubmit,
        procedureCode: link.code || "",
        submitCardIncludes: submitCardIncludesFor(link),
        submitCardIndex: Number(link.submitCardIndex) || 0,
        procedureKey: link.key,
        procedureLabel: link.cauLabel || link.label,
        autoConfirm: !!link.autoConfirm,
        at: Date.now(),
      },
    });
  } else if (link.needsAgencySelect && locationIsCompleteFor(link)) {
    const area = agencyLocationFor(link);
    await chrome.storage.local.set({
      [AGENCY_ARM_KEY]: {
        province: area.province,
        ward: area.ward,
        // Thủ tục cấp tỉnh: cổng chỉ render ô Tỉnh/Thành phố -> content script bỏ hẳn bước xã.
        // Chưa chọn xã cũng đi theo nhánh này: chỉ chọn tỉnh rồi bấm tìm cơ quan.
        provinceOnly: agencyProvinceOnly(link),
        // Thủ tục cấp Sở: tick radio "Sở" rồi chọn option đầu tiên trong dropdown thay vì chọn Phường/Xã.
        // Cờ chốt theo TỈNH đang chọn (xem selectSoFor) nên phải tính ở đây, không đọc thẳng link.
        selectSo: selectSoFor(link),
        // Tick Sở xong chọn lại đúng cơ quan này ở ô thứ hai (rỗng = giữ Sở cổng điền sẵn). Chốt theo TỈNH.
        soAgency: soAgencyFor(link),
        // Trang kết quả cổng QG ra nhiều thẻ khác nhau ở CƠ QUAN THỰC HIỆN -> chuỗi này chốt đúng
        // thẻ phải bấm, thay cho quy ước "lấy thẻ đầu". Chốt theo XÃ đang chọn (xem submitCardIncludesFor).
        submitCardIncludes: submitCardIncludesFor(link),
        // Không thấy thẻ đó (kể cả sau khi lật trang "Sau") thì dừng cho cán bộ bấm, KHÔNG lùi về thẻ đầu (lựa chọn "Sở"
        // đất đai Quảng Trị: thẻ đầu là chi nhánh khu vực khác).
        submitCardRequired: !!withAgencyLevel(link).submitCardRequired,
        // Chốt thẻ theo VỊ TRÍ (đếm từ 1) khi không có chuỗi đủ phân biệt; 0 = theo quy ước cũ.
        submitCardIndex: Number(link.submitCardIndex) || 0,
        // Thủ tục đặc thù của tỉnh: sau "Nộp trực tuyến" cổng QG ném sang cổng tỉnh, còn ba việc
        // nữa (bấm "Nộp hồ sơ" đúng dòng, đăng nhập riêng, chọn cơ quan tiếp nhận) do
        // content/portal-quangninh.js làm nốt theo đúng cấu hình này.
        provincePortalFlow: link.provincePortalFlow || null,
        // Thủ tục đi vòng (popup-ke-khai-di-vong.js): tới eform cổng tỉnh thì content/portal-doi-ma-tthc.js
        // đổi mã TTHC cầu sang mã đích. Không nhét vào provincePortalFlow — engine Quảng Ninh chỉ kiểm
        // host nên sẽ chạy nhầm trên cổng tỉnh khác.
        doiMaThuTuc: link.doiMaThuTuc || null,
        procedureKey: link.key,
        // Trang kết quả có thể liệt kê nhiều dịch vụ -> content script cần tên để bấm đúng thẻ. Thủ tục đi
        // vòng: trang DVC là của thủ tục CẦU nên dò thẻ theo tên cầu.
        procedureLabel: link.cauLabel || link.label,
        // Bấm hộ "Xác nhận" ở modal Thông tin chung để vào thẳng wizard hồ sơ.
        autoConfirm: !!link.autoConfirm,
        at: Date.now(),
      },
    });
  } else {
    await chrome.storage.local.remove(AGENCY_ARM_KEY);
  }
  // Thủ tục doanh nghiệp: "lên đạn" cho content/procedures/enterprise-registration.js bấm hộ ba
  // bước wizard trên dangkyquamang.dkkd.gov.vn. Thủ tục khác phải XÓA cờ để lần mở trước bỏ dở
  // không lỡ tay điều khiển wizard của hồ sơ đang mở.
  if (link.enterpriseFlow) {
    await chrome.storage.local.set({
      [ENTERPRISE_ARM_KEY]: {
        ...link.enterpriseFlow,
        procedureKey: link.key,
        procedureLabel: link.label,
        at: Date.now(),
      },
    });
  } else {
    await chrome.storage.local.remove(ENTERPRISE_ARM_KEY);
  }
  // Điều hướng phá iframe popup hiện tại; chốt file xuống storage trước khi đổi URL.
  await saveSession();
  const tabId = await getTargetTabId();
  if (tabId) await chrome.tabs.update(tabId, { url: link.url });
  else await chrome.tabs.create({ url: link.url });
  return true;
}

if (keKhaiSection) {
  initKeKhaiPicker().catch(err => {
    console.error('[Popup] KeKhaiPicker init error:', err);
  });
}





// ===== Combobox có ô tìm kiếm cho <select> dài (34 tỉnh / 3321 xã / 13 thủ tục) =====
// <select> gốc VẪN là nguồn dữ liệu và nơi phát sự kiện `change` — mọi code sẵn có (loadWards,
// persistLocation, onKeKhaiProcedureChosen…) không phải sửa gì. Widget này chỉ là lớp nhìn:
// đọc <option> mỗi lần mở, lọc theo từ khoá, chọn xong thì set .value rồi dispatch change.
function enhanceSelectWithSearch(select, { searchPlaceholder }) {
  if (!select || select.dataset.enhanced === "1") return null;
  select.dataset.enhanced = "1";

  const combo = document.createElement("div");
  combo.className = "combo";
  const trigger = document.createElement("button");
  trigger.type = "button";
  trigger.className = "combo-trigger";
  trigger.setAttribute("aria-haspopup", "listbox");
  trigger.setAttribute("aria-expanded", "false");
  const label = document.createElement("span");
  label.className = "combo-label";
  const caret = document.createElement("span");
  caret.className = "combo-caret";
  caret.textContent = "▾";
  caret.setAttribute("aria-hidden", "true");
  trigger.append(label, caret);

  const dropdown = document.createElement("div");
  dropdown.className = "combo-dropdown";
  dropdown.hidden = true;
  const search = document.createElement("input");
  search.type = "text";
  search.className = "combo-search";
  search.autocomplete = "off";
  search.placeholder = searchPlaceholder || "Tìm...";
  const list = document.createElement("div");
  list.className = "combo-list";
  list.setAttribute("role", "listbox");
  dropdown.append(search, list);
  combo.append(trigger, dropdown);
  select.after(combo);

  const options = () => Array.from(select.options).filter((opt) => opt.value !== "");
  const currentOption = () => select.options[select.selectedIndex] || null;
  const placeholderText = () => select.options[0]?.textContent || "-- Chọn --";

  function syncTrigger() {
    const picked = select.value ? currentOption() : null;
    label.textContent = picked ? picked.textContent : placeholderText();
    label.classList.toggle("placeholder", !picked);
    trigger.disabled = select.disabled;
    if (select.disabled) close();
  }

  function renderList(query) {
    const needle = normalizeProcedureSearch(query);
    // Mã TTHC gõ tay hay rơi rụng/thừa dấu chấm ("2000815", "2.000.815") nên so theo phần SỐ.
    // Cần ≥4 chữ số mới coi là đang tra mã — nếu không, chữ "2" lẫn trong tên thủ tục sẽ khớp
    // mọi mã. Mã cũng KHÔNG nằm trong textContent của <option> vì lý do đó: nó ở data-code,
    // nên danh sách tỉnh/xã (dùng chung widget này, không khai mã) không bị ảnh hưởng.
    const digits = needle.replace(/\D+/g, "");
    const codeNeedle = digits.length >= 4 ? digits : "";
    list.innerHTML = "";
    const matched = options().filter((opt) => {
      if (!needle) return true;
      if (normalizeProcedureSearch(opt.textContent).includes(needle)) return true;
      return !!codeNeedle && (opt.dataset.code || "").replace(/\D+/g, "").includes(codeNeedle);
    });
    if (!matched.length) {
      const empty = document.createElement("div");
      empty.className = "combo-empty";
      empty.textContent = "Không tìm thấy";
      list.appendChild(empty);
      return;
    }
    for (const opt of matched) {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "combo-option" + (opt.value === select.value ? " active" : "");
      item.setAttribute("role", "option");
      item.textContent = opt.textContent;
      // Mã chỉ để tra cứu và xem khi rê chuột, KHÔNG hiện thành dòng riêng cho đỡ rối danh sách.
      if (opt.dataset.code) item.title = `${opt.dataset.code} — ${opt.textContent}`;
      item.addEventListener("click", () => {
        select.value = opt.value;
        // Phát `change` để handler gốc của select chạy y như người dùng bấm select thật.
        select.dispatchEvent(new Event("change", { bubbles: true }));
        syncTrigger();
        close();
      });
      list.appendChild(item);
    }
  }

  function open() {
    if (select.disabled) return;
    dropdown.hidden = false;
    trigger.setAttribute("aria-expanded", "true");
    search.value = "";
    renderList("");
    search.focus();
    postPanelHeight();
  }

  function close() {
    if (dropdown.hidden) return;
    dropdown.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
    postPanelHeight();
  }

  trigger.addEventListener("click", () => (dropdown.hidden ? open() : close()));
  search.addEventListener("input", () => renderList(search.value));
  search.addEventListener("keydown", (e) => { if (e.key === "Escape") { close(); trigger.focus(); } });
  document.addEventListener("click", (e) => {
    if (!dropdown.hidden && !combo.contains(e.target)) close();
  });
  // loadWards()/initKeKhaiPicker() đổi option hoặc value bằng code -> nhãn phải bám theo.
  select.addEventListener("change", syncTrigger);

  syncTrigger();
  return { syncTrigger };
}

// ===== ĐI ĐẾN THỦ TỤC =====
// KHÔNG có nút bật/tắt: panel tự đổi màn theo trang cổng đang mở.
//   đang ở trang chủ / tra cứu DVC  -> hiện khối chọn Địa chỉ + Thủ tục + nút mở trang
//   đã vào trang thủ tục / hồ sơ    -> trả về màn Giấy tờ + Quét như cũ
// Trạng thái do content/agency-select.js báo (atPortalHome), cổng khác trả unsupported -> luôn ẩn.
const destSection = document.getElementById("destSection");
const destPickers = document.getElementById("destPickers");
const destGoBtn = document.getElementById("destGoBtn");
const destBackBtn = document.getElementById("destBackBtn");
const switchProcedureBtn = document.getElementById("switchProcedureBtn");
const switchProcSection = document.getElementById("switchProcSection");
const procedureSection = document.getElementById("procedureSection");
const docsSection = document.getElementById("docsSection");

// Cán bộ TỰ bấm "Chuyển thủ tục khác" -> giữ màn "Đi đến thủ tục" mở dù đang đứng trong trang thủ
// tục (atPortalHome = false). Cờ tắt khi bấm "Quay lại", khi mở trang thủ tục mới, hoặc khi trang
// về lại trang chủ cổng (lúc đó panel tự mở, không cần cờ tay nữa).
let destManualOpen = false;

/** Không có danh mục link kê khai (backend lỗi) thì màn "Đi đến thủ tục" vô dụng -> giấu luôn nút. */
function refreshSwitchProcBtn() {
  if (!switchProcSection) return;
  // Đang ở màn "Đi đến thủ tục" thì đã có ô chọn thủ tục đầy đủ -> giấu khối này như "Loại thủ tục".
  switchProcSection.hidden = keKhaiSection?.dataset.unavailable === "1" || !destSection?.hidden;
}

function applyDestOpen(open) {
  if (!destSection || !destPickers) return;
  const usable = keKhaiSection?.dataset.unavailable !== "1";
  const showDest = open && usable;
  destSection.hidden = !showDest;
  destPickers.hidden = !showDest;
  // Đang chọn điểm đến thì ẩn combo "Loại thủ tục" (ô "Thủ tục" bên dưới đã set luôn pipeline)
  // và ẩn khối Giấy tờ — chưa vào form thì chưa có gì để quét.
  if (procedureSection) procedureSection.hidden = showDest;
  if (docsSection) docsSection.hidden = showDest;
  // Panel tự mở vì đang ở trang chủ cổng thì KHÔNG có màn nào để quay về -> chỉ hiện nút khi mở tay.
  if (destBackBtn) destBackBtn.hidden = !(showDest && destManualOpen);
  renderPinBlock(showDest);
  refreshSwitchProcBtn();
  if (showDest) refreshKeKhaiHint();
  postPanelHeight();
}

/** Hỏi content script đang ở đâu rồi đổi màn cho khớp. */
async function refreshDestVisibility() {
  const state = await sendToContent({ action: "getPortalFlowState" });
  const atPortalHome = !!state && !state.unsupported && !!state.atPortalHome;
  if (atPortalHome) destManualOpen = false;
  applyDestOpen(atPortalHome || destManualOpen);
}

// ===== DỊCH VỤ GHIM CỦA MÁY =====
// Máy quầy thường chỉ làm vài thủ tục của một lĩnh vực: ghim sẵn (tối đa 8) để bấm 1 lần là mở trang thủ tục.
// Lưu THEO MÁY (chrome.storage.local, không theo tài khoản, đăng xuất vẫn giữ); bật + cấu hình ở trang Cài đặt
// (settings.js đọc danh mục panel lưu sẵn vì trang đó không giữ token). Nơi làm thủ tục = Tỉnh/Xã đang chọn như cũ.
const MACHINE_PINS_KEY = "autofill_machine_pins";
const MACHINE_PIN_CATALOG_KEY = "autofill_machine_pin_catalog";
const PIN_MAX = 8;
const pinBlock = document.getElementById("pinBlock");
const pinMoreBtn = document.getElementById("pinMoreBtn");
let machinePins = { on: false, name: "", field: "", pins: [] };
let pinCategories = [];
// Cán bộ mở ô chọn tay (Tỉnh/Xã/Thủ tục) dưới khối ghim; về lại thu gọn khi vào trang thủ tục.
let pinPickersOpen = false;

function cleanMachinePins(raw) {
  const v = raw && typeof raw === "object" ? raw : {};
  const pins = Array.isArray(v.pins) ? v.pins.map(String).filter(Boolean) : [];
  return {
    on: v.on === true,
    name: String(v.name || "").slice(0, 60),
    field: String(v.field || ""),
    pins: [...new Set(pins)].slice(0, PIN_MAX),
  };
}

function isPinned(key) {
  return machinePins.on && machinePins.pins.includes(key);
}

/** Danh mục với dịch vụ ghim lên đầu theo thứ tự ghim; phần còn lại giữ thứ tự BE. */
function pinnedFirst(links) {
  if (!machinePins.on || !machinePins.pins.length) return links;
  const rank = new Map(machinePins.pins.map((key, i) => [key, i]));
  const pinned = links.filter((l) => rank.has(l.key)).sort((a, b) => rank.get(a.key) - rank.get(b.key));
  return [...pinned, ...links.filter((l) => !rank.has(l.key))];
}

function savePinCatalog() {
  const links = keKhaiLinks().map((l) => ({
    key: l.key, label: l.label, code: l.code || "", category: l.category || "",
  }));
  if (!links.length) return;
  chrome.storage.local.set({ [MACHINE_PIN_CATALOG_KEY]: { links, categories: pinCategories } },
    () => void chrome.runtime.lastError);
}

/** Tên đầy đủ bỏ chữ "Thủ tục" đầu câu (viết hoa lại chữ đầu) — dòng ghim hẹp, chữ đó không thêm thông tin. */
function pinDisplayName(link) {
  const name = String(link?.label || "").replace(/^Thủ tục\s+/i, "");
  return name.charAt(0).toUpperCase() + name.slice(1);
}

function pinCategoryLabel(id) {
  return pinCategories.find((c) => c.id === id)?.label || "";
}

function openPinSettings() {
  chrome.tabs.create({ url: chrome.runtime.getURL("settings.html#ghim") });
}

function selectedLocationText() {
  const pick = (sel) => (sel && sel.value ? String(sel.selectedOptions[0]?.textContent || "").trim() : "");
  return [pick(wardSelect), pick(provinceSelect)].filter(Boolean).join(", ");
}

function renderPinBlock(showDest = !destSection?.hidden) {
  if (!pinBlock || !pinMoreBtn) return;
  const on = showDest && machinePins.on;
  pinBlock.hidden = !on;
  const byKey = new Map(keKhaiLinks().map((l) => [l.key, l]));
  const pins = machinePins.pins.map((key) => byKey.get(key)).filter(Boolean);
  const collapse = on && pins.length > 0 && !pinPickersOpen;
  pinMoreBtn.hidden = !(on && pins.length);
  pinMoreBtn.textContent = `${collapse ? "▸" : "▾"} Chọn thủ tục khác (tỉnh, phường, thủ tục)`;
  pinMoreBtn.setAttribute("aria-expanded", String(!collapse));
  if (showDest && destPickers) destPickers.hidden = collapse;
  if (destGoBtn) destGoBtn.hidden = collapse;
  if (!on) { postPanelHeight(); return; }
  pinBlock.replaceChildren();

  const head = document.createElement("div");
  head.className = "pin-head";
  const title = document.createElement("span");
  title.className = "pin-title";
  title.textContent = `📌 Dịch vụ ghim (${pins.length})`;
  const edit = document.createElement("button");
  edit.type = "button";
  edit.className = "pin-edit";
  edit.textContent = "✎ Sửa ghim";
  edit.addEventListener("click", openPinSettings);
  head.append(title, edit);
  pinBlock.appendChild(head);
  if (machinePins.name) {
    const name = document.createElement("div");
    name.className = "pin-machine";
    name.textContent = `🖥 ${machinePins.name}`;
    pinBlock.appendChild(name);
  }

  if (!pins.length) {
    const empty = document.createElement("div");
    empty.className = "pin-empty";
    empty.textContent = "Máy này chưa ghim dịch vụ nào. Ghim vài thủ tục quầy hay làm để lần sau bấm 1 lần là mở được trang thủ tục.";
    const add = document.createElement("button");
    add.type = "button";
    add.className = "secondary-btn";
    add.textContent = "＋ Ghim dịch vụ cho máy này";
    add.addEventListener("click", openPinSettings);
    empty.appendChild(add);
    pinBlock.appendChild(empty);
    postPanelHeight();
    return;
  }

  const loc = document.createElement("div");
  loc.className = "pin-loc";
  const locText = document.createElement("span");
  locText.textContent = `📍 ${selectedLocationText() || "Chưa chọn nơi làm thủ tục"}`;
  const change = document.createElement("button");
  change.type = "button";
  change.className = "pin-link";
  change.textContent = "Đổi";
  change.addEventListener("click", () => { pinPickersOpen = true; renderPinBlock(); provinceSelect?.focus(); });
  loc.append(locText, change);
  pinBlock.appendChild(loc);

  const list = document.createElement("div");
  list.className = "pin-list";
  pins.forEach((link, i) => {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "pin-row";
    row.title = link.code ? `${link.code} — ${link.label}` : link.label;
    const n = document.createElement("span");
    n.className = "pin-n";
    n.textContent = String(i + 1);
    const t = document.createElement("span");
    t.className = "pin-t";
    const b = document.createElement("b");
    b.textContent = pinDisplayName(link);
    const small = document.createElement("small");
    small.textContent = [link.code ? `Mã ${link.code}` : "", pinCategoryLabel(link.category)].filter(Boolean).join(" · ");
    t.append(b, small);
    const go = document.createElement("span");
    go.className = "pin-go";
    go.textContent = "Mở ›";
    row.append(n, t, go);
    row.addEventListener("click", () => void openPinned(link.key, row));
    list.appendChild(row);
  });
  pinBlock.appendChild(list);
  postPanelHeight();
}

/** Bấm 1 dòng ghim = chọn thủ tục đó rồi đi đúng luồng "Mở trang thủ tục" như chọn tay. */
async function openPinned(key, row) {
  if (destGoBtn?.disabled) return;
  keKhaiSelect.value = key;
  syncDestCombos();
  updateKeKhaiUI();
  const link = selectedKeKhaiLink();
  if (!link) return;
  if (link.needsAgencySelect && !locationIsCompleteFor(link)) {
    pinPickersOpen = true;
    renderPinBlock();
    locationStatus.textContent = "Chưa chọn Tỉnh/Thành phố.";
    locationStatus.className = "status err";
    return;
  }
  const rows = pinBlock.querySelectorAll(".pin-row");
  rows.forEach((r) => { r.disabled = true; });
  if (row) row.querySelector(".pin-go").textContent = "Đang mở…";
  try {
    await onDestGoClick();
  } finally {
    rows.forEach((r) => { r.disabled = false; });
    if (row) row.querySelector(".pin-go").textContent = "Mở ›";
  }
  // Mở trang lỗi thì thông báo nằm ở ô chọn tay đang thu → đưa ra dòng trạng thái chính.
  if (keKhaiStatus.classList.contains("err")) setStatus(keKhaiStatus.textContent, "err");
}

function applyMachinePins(raw) {
  machinePins = cleanMachinePins(raw);
  if (keKhaiLinks().length) {
    const current = keKhaiSelect.value;
    renderKeKhaiOptions();
    keKhaiSelect.value = current;
    syncDestCombos();
  }
  renderPinBlock();
}

pinMoreBtn?.addEventListener("click", () => { pinPickersOpen = !pinPickersOpen; renderPinBlock(); });
// Dòng "📍 nơi làm thủ tục" của khối ghim theo Tỉnh/Xã đang chọn.
provinceSelect?.addEventListener("change", () => renderPinBlock());
wardSelect?.addEventListener("change", () => renderPinBlock());
chrome.storage.local.get(MACHINE_PINS_KEY, (res) => {
  void chrome.runtime.lastError;
  applyMachinePins(res?.[MACHINE_PINS_KEY]);
});
// Trang Cài đặt sửa ghim ở tab khác → panel đang mở cập nhật ngay.
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && changes[MACHINE_PINS_KEY]) applyMachinePins(changes[MACHINE_PINS_KEY].newValue);
});

// ===== "Chuyển thủ tục khác": picker thả xuống ngay dưới nút =====
// Chỉ chọn THỦ TỤC — Tỉnh/Xã dùng luôn địa chỉ đang lưu. Chọn xong là mở trang thủ tục đó ngay.
// Thủ tục cần chọn cơ quan mà chưa có Tỉnh thì mới mở màn "Đi đến thủ tục" đầy đủ để chọn địa chỉ.
const switchProcDropdown = document.getElementById("switchProcDropdown");
const switchProcSearch = document.getElementById("switchProcSearch");
const switchProcList = document.getElementById("switchProcList");

function renderSwitchProcList(query) {
  const needle = normalizeProcedureSearch(query);
  // Mã TTHC gõ tay hay rơi rụng/thừa dấu chấm -> so theo phần số, cần ≥4 chữ số mới coi là tra mã.
  const digits = needle.replace(/\D+/g, "");
  const codeNeedle = digits.length >= 4 ? digits : "";
  switchProcList.innerHTML = "";
  const matched = pinnedFirst(keKhaiLinks()).filter((link) => {
    if (!needle) return true;
    if (normalizeProcedureSearch(link.label).includes(needle)) return true;
    return !!codeNeedle && String(link.code || "").replace(/\D+/g, "").includes(codeNeedle);
  });
  if (!matched.length) {
    const empty = document.createElement("div");
    empty.className = "combo-empty";
    empty.textContent = "Không tìm thấy";
    switchProcList.appendChild(empty);
    return;
  }
  for (const link of matched) {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "combo-option" + (link.key === selectedProcedureKey ? " active" : "");
    item.setAttribute("role", "option");
    item.textContent = (isPinned(link.key) ? "📌 " : "") + link.label;
    if (link.code) item.title = `${link.code} — ${link.label}`;
    item.addEventListener("click", () => void onSwitchProcedurePicked(link.key));
    switchProcList.appendChild(item);
  }
}

function setSwitchProcOpen(open) {
  if (!switchProcDropdown || !switchProcedureBtn) return;
  switchProcDropdown.hidden = !open;
  switchProcedureBtn.setAttribute("aria-expanded", open ? "true" : "false");
  if (open) {
    switchProcSearch.value = "";
    renderSwitchProcList("");
    switchProcSearch.focus();
  }
  postPanelHeight();
}

function onSwitchProcedureClick() {
  setSwitchProcOpen(switchProcDropdown?.hidden !== false);
}

async function onSwitchProcedurePicked(key) {
  setSwitchProcOpen(false);
  keKhaiSelect.value = key;
  updateKeKhaiUI();
  const link = selectedKeKhaiLink();
  // Thiếu Tỉnh cho thủ tục phải chọn cơ quan -> mở màn đầy đủ để chọn địa chỉ rồi bấm mở trang.
  if (link?.needsAgencySelect && !locationIsCompleteFor(link)) {
    destManualOpen = true;
    syncDestCombos();
    applyDestOpen(true);
    return;
  }
  await onDestGoClick();
  // Mở trang lỗi thì thông báo nằm ở khối đang ẩn -> đưa ra dòng trạng thái chính.
  if (keKhaiStatus.classList.contains("err")) setStatus(keKhaiStatus.textContent, "err");
}

/** "Quay lại": bỏ cờ mở tay rồi để trạng thái trang quyết định như cũ. */
function onDestBackClick() {
  destManualOpen = false;
  void refreshDestVisibility();
}

async function onDestGoClick() {
  const link = selectedKeKhaiLink();
  if (!link) {
    keKhaiStatus.textContent = "Chưa chọn thủ tục.";
    keKhaiStatus.className = "status err";
    return;
  }
  if (link.needsAgencySelect && !locationIsCompleteFor(link)) {
    locationStatus.textContent = "Chưa chọn Tỉnh/Thành phố.";
    locationStatus.className = "status err";
    return;
  }
  destGoBtn.disabled = true;
  try {
    await openKeKhaiPage();
    destManualOpen = false;   // đã đi tới thủ tục mới -> lần sau lại theo trạng thái trang
    pinPickersOpen = false;
    keKhaiStatus.textContent = "Đang mở trang thủ tục…";
    keKhaiStatus.className = "status ok";
  } catch (error) {
    keKhaiStatus.textContent = "✗ Không mở được trang thủ tục";
    keKhaiStatus.className = "status err";
    console.error("[Popup] Mở trang thủ tục lỗi:", error);
  } finally {
    destGoBtn.disabled = false;
  }
}

const destCombos = {};

/** Code nạp dữ liệu (loadWards, khôi phục lựa chọn cũ…) set .value/.selected mà KHÔNG phát `change`
 *  -> nhãn trigger phải được đồng bộ tay sau mỗi lần đổi danh sách. */
function syncDestCombos() {
  for (const combo of Object.values(destCombos)) combo?.syncTrigger();
}

async function initDestSection() {
  if (!destSection || !destGoBtn) return;
  destCombos.province = enhanceSelectWithSearch(provinceSelect, { searchPlaceholder: "Tìm tỉnh/thành phố..." });
  destCombos.ward = enhanceSelectWithSearch(wardSelect, { searchPlaceholder: "Tìm phường/xã..." });
  // Ô văn phòng đất đai thay chỗ ô Phường/Xã khi tích "Văn phòng đất đai" (renderAgencySoOffice bật / tắt).
  destCombos.office = enhanceSelectWithSearch(document.getElementById("agencySoOffice"),
    { searchPlaceholder: "Tìm văn phòng (vd khu vực XI)..." });
  renderAgencySoOffice(selectedKeKhaiLink(), selectedKeKhaiLink() ? agencySoLevelFor(selectedKeKhaiLink()) : "");
  destCombos.keKhai = enhanceSelectWithSearch(keKhaiSelect, { searchPlaceholder: "Tìm theo tên hoặc mã (vd 2.000815)..." });

  destGoBtn.addEventListener("click", () => void onDestGoClick());
  destBackBtn?.addEventListener("click", onDestBackClick);
  switchProcedureBtn?.addEventListener("click", onSwitchProcedureClick);
  switchProcSearch?.addEventListener("input", () => renderSwitchProcList(switchProcSearch.value));
  switchProcSearch?.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { setSwitchProcOpen(false); switchProcedureBtn.focus(); }
  });
  document.addEventListener("click", (e) => {
    if (switchProcDropdown && !switchProcDropdown.hidden
      && !switchProcDropdown.contains(e.target) && !switchProcedureBtn.contains(e.target)) setSwitchProcOpen(false);
  });
  // Ẩn trước, chờ biết đang ở trang nào rồi mới quyết -> không chớp khối sai màn lúc mở panel.
  applyDestOpen(false);
  await refreshDestVisibility();

  // content/agency-select.js bắn tin mỗi khi trang cổng đổi (kể cả SPA giữ nguyên URL).
  chrome.runtime.onMessage.addListener((msg) => {
    if (msg?.action === "portalFlowChanged") void refreshDestVisibility();
    // Background vừa ghi mốc nộp. Đánh dấu vào RAM để lượt process/đính kèm SAU xoay khóa;
    // nếu chỉ ghi ở storage thì saveSession kế tiếp sẽ đè cờ mất và hồ sơ sau bị gộp vào hồ sơ
    // đã nộp. KHÔNG xoá khóa ở đây — tab tách còn nộp tiếp trên chính khóa này.
    if (msg?.action === "dossierSubmitted" && String(msg.tabId ?? "") === String(EMBEDDED_TAB_ID ?? "")) {
      dossierSubmitted = true;
      // Panel còn sống → mở màn đánh giá ngay. Trang điều hướng làm panel nạp lại thì message
      // này mất, nhưng cờ ở storage vẫn còn và resumePendingRating() sẽ mở.
      if (msg.splitSubmit) void showSplitSubmitNotice(msg.splitSubmit);
      else void resumePendingRating();
    }
  });
}

function refreshOcrButtonLabel() {
  if (!ocrBtn) return;
  // Nhãn nút riêng theo thủ tục (BE cấu hình fillButtonLabel, vd "Điền thông tin tài khoản").
  const customLabel = selectedProcedureConfig()?.fillButtonLabel;
  ocrBtn.textContent = isBacNinhThreeStepProcedure()
    ? "Nhập đơn đăng ký"
    : (isAttachMode() ? "Đính kèm vào hồ sơ" : (customLabel || "Quét và nhập dữ liệu"));
}

/**
 * Cổng DVC quốc gia chèn thêm modal "Thông tin chung" giữa lúc vào hồ sơ (xem luồng
 * tro-ly-nguoi-dan-backend/app/chat/flow.py): thấy modal thì bấm Xác nhận hộ rồi mới quét & điền.
 * Cổng khác trả unsupported -> đi thẳng như cũ.
 */
async function passInfoModalIfAny() {
  const state = await sendToContent({ action: "getPortalFlowState" });
  // Cổng khác (không có wizard này) hoặc đã ở bước kê khai -> quét luôn như cũ.
  if (!state || state.unsupported || state.formReady) return true;

  // Cổng đang chặn ở màn/modal đăng nhập VNeID: chưa đăng nhập thì chưa có bước kê khai nào để
  // điền, gọi backend lúc này chỉ tốn lượt OCR. content/agency-select.js đã đỗ ở chặng "login" và
  // sẽ tự vào hồ sơ khi công dân xác thực xong — cán bộ chỉ cần bấm quét lại sau đó.
  if (state.loginRequired) {
    setStatus(state.loginHint || "Cổng yêu cầu đăng nhập để vào hồ sơ.", "warn");
    return false;
  }

  if (state.infoModal) {
    setStatus("Đang xác nhận Thông tin chung…", "info");
    const res = await sendToContent({ action: "confirmInfoModal" });
    if (res?.formReady) return true;
    // Xác nhận xong thường rơi vào bước "Thông tin chủ hồ sơ" -> dặn luôn cho khỏi bấm quét hụt.
    const after = await sendToContent({ action: "getPortalFlowState" });
    if (after?.formReady) return true;
    setStatus(after?.ownerInfo ? after.ownerStepHint
      : 'Đã bấm Xác nhận. Chờ cổng mở bước kê khai rồi bấm lại "Quét và nhập dữ liệu".', "warn");
    return false;
  }

  // Bước "Thông tin chủ hồ sơ": cổng chưa dựng biểu mẫu kê khai nên quét cũng không điền được gì.
  if (state.ownerInfo) {
    setStatus(state.ownerStepHint, "warn");
    return false;
  }
  return true;
}

initDestSection().catch((err) => console.error("[Popup] Dest section init error:", err));
