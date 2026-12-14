// Tự chọn "Chọn cơ quan thực hiện" (Tỉnh/Thành phố + Phường/Xã) trên cổng DVC quốc gia
// (dichvucong.gov.vn, React). Tương ứng action `select_agency` của tro-ly-nguoi-dan-backend
// (app/chat/flow.py) — bên đó chỉ phát {province, ward}, phần thao tác DOM nằm ở client.
//
// Kích hoạt MỘT LẦN: popup ghi cờ autofill_agency_autoselect khi bấm "Mở trang kê khai"; script
// đọc cờ, điền hộ rồi XÓA cờ. Người dùng tự duyệt cổng bằng tay sẽ không bị can thiệp.
//
// BỐN ĐẶC ĐIỂM CỦA CỔNG BẮT BUỘC PHẢI CHIỀU:
// 1. Ô chọn ĐỔI DẠNG theo trạng thái: chưa chọn là <button aria-haspopup="listbox"><span>…</span>,
//    chọn rồi thì React thay bằng <input value="…"> kèm nút x. Giữ tham chiếu node cũ = cầm rác,
//    nên mọi thao tác đều PHẢI dò lại ô theo THỨ TỰ trong thẻ, không cache node.
// 2. Panel dropdown là PORTAL gắn cuối <body> (position:fixed), KHÔNG nằm trong thẻ; ô tìm kiếm là
//    ANH EM của <ul role="listbox">, không nằm trong listbox.
// 3. Option chốt lựa chọn ở MOUSEDOWN (chạy trước blur) -> .click() đơn thuần KHÔNG ăn, phải bắn
//    đủ chuỗi pointerdown -> mousedown -> mouseup -> click.
// 4. Thủ tục do CẤP TỈNH tiếp nhận chỉ render MỘT ô (Tỉnh/Thành phố). Popup gắn cờ arm.provinceOnly
//    (từ `provinceOnlyAgency` trong ke_khai_links.json của backend) -> bỏ hẳn bước Phường/Xã.
(() => {
  // Thủ tục `bcaSubmit`: "Nộp trực tuyến" trên DVCQG ném sang trang thủ tục của Cổng DVC Bộ Công an,
  // ở đó còn một nút "Nộp hồ sơ" nữa. Trên host này script CHỈ làm đúng việc đó (xem bcaStart).
  const BCA_HOST = "dichvucong.bocongan.gov.vn";
  const ON_BCA = location.hostname === BCA_HOST;
  if (location.hostname !== "dichvucong.gov.vn" && !ON_BCA) return;
  if (window.top !== window) return;  // khối cơ quan chỉ có ở top frame

  // Cho content.js biết có script này -> nó khỏi trả lời thay ở action getPortalFlowState.
  if (!ON_BCA) window.__HCC_AGENCY_FLOW__ = true;

  const ARM_KEY = "autofill_agency_autoselect";
  const ARM_TTL_MS = 10 * 60 * 1000;   // cờ quá cũ = người dùng đã bỏ giữa chừng
  // Chặng đăng nhập dài hơn hẳn: công dân phải mở app VNeID, quét QR, nhập passcode. Dùng chung
  // 10 phút là cờ hết hạn ngay giữa lúc chờ, trợ lý bỏ rơi hồ sơ dù người ta vẫn đang làm.
  const LOGIN_TTL_MS = 30 * 60 * 1000;
  const CARD_TITLE = "chon co quan thuc hien";
  const CONFIRM_LABELS = ["nop ho so", "dong y"];
  const SUBMIT_LABEL = "nop truc tuyen";
  const COMBO_SELECTOR =
    'button[aria-haspopup="listbox"], input:not([type="radio"]):not([type="checkbox"])';

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  function fold(value) {
    return String(value || "")
      .replace(/đ/g, "d").replace(/Đ/g, "D")
      .normalize("NFD").replace(/[̀-ͯ]/g, "")
      .toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  }

  /** Bỏ tiền tố cấp hành chính để "Tỉnh Lâm Đồng" khớp "Lâm Đồng" và ngược lại. */
  function foldArea(value) {
    return fold(value).replace(/^(tinh|thanh pho|tp|quan|huyen|thi xa|phuong|xa|thi tran|dac khu)\s+/, "").trim();
  }

  /**
   * Nhãn địa bàn để in toast. Thủ tục cấp tỉnh (arm.provinceOnly) không có ô Phường/Xã nên chỉ
   * đọc tên tỉnh — ghép "undefined, Quảng Ninh" vào toast là báo sai cho cán bộ.
   */
  function areaLabel(arm) {
    if (!arm) return "";
    if (arm.directSubmit) return "cơ quan thực hiện";
    if (arm.soAgency) return `${arm.soAgency}, ${arm.province}`;
    return arm.provinceOnly ? String(arm.province || "") : `${arm.ward}, ${arm.province}`;
  }

  function visible(node) {
    if (!node || !node.getBoundingClientRect) return false;
    const rect = node.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return false;
    const style = getComputedStyle(node);
    return style.display !== "none" && style.visibility !== "hidden";
  }

  async function waitFor(fn, timeout = 8000, step = 200) {
    const deadline = Date.now() + timeout;
    for (; ;) {
      let value;
      try { value = fn(); } catch (_) { value = null; }
      if (value) return value;
      if (Date.now() > deadline) return null;
      await sleep(step);
    }
  }

  /**
   * Bấm "như người thật": nhiều dropdown tự dựng chốt lựa chọn ở mousedown để chạy TRƯỚC blur,
   * nên riêng .click() sẽ mở được dropdown mà KHÔNG chọn được option.
   */
  function realClick(node) {
    if (!node) return false;
    try { node.scrollIntoView?.({ block: "nearest" }); } catch (_) { /* ignore */ }
    const init = { bubbles: true, cancelable: true, view: window, button: 0 };
    const fire = (Ctor, type) => {
      if (typeof Ctor !== "function") return;
      try { node.dispatchEvent(new Ctor(type, init)); } catch (_) { /* ignore */ }
    };
    fire(window.PointerEvent, "pointerdown");
    fire(window.MouseEvent, "mousedown");
    fire(window.PointerEvent, "pointerup");
    fire(window.MouseEvent, "mouseup");
    try { node.click(); } catch (_) { /* ignore */ }
    return true;
  }

  /** Thẻ "Chọn cơ quan thực hiện": tìm theo TIÊU ĐỀ rồi lấy container có combobox bên trong. */
  function findAgencyCard() {
    const heads = Array.from(document.querySelectorAll("div, h1, h2, h3, span"))
      .filter((node) => fold(node.textContent) === CARD_TITLE && visible(node));
    for (const head of heads) {
      let node = head;
      for (let depth = 0; node && depth < 5; depth += 1) {
        if (node.querySelector('button[aria-haspopup="listbox"]')) return node;
        node = node.parentElement;
      }
    }
    return null;
  }

  /** Hai ô chọn theo THỨ TỰ tài liệu: [0] Tỉnh/Thành phố, [1] Phường/Xã. Dò LẠI mỗi lần dùng. */
  function comboControls(card) {
    return Array.from(card.querySelectorAll(COMBO_SELECTOR)).filter(visible);
  }

  function controlValue(control) {
    if (!control) return "";
    if (control.tagName === "INPUT") return String(control.value || "").trim();
    // Nhãn nằm ở <span> đầu tiên; icon mũi tên nằm ở div sau nên không lẫn vào.
    return (control.querySelector("span")?.textContent || control.textContent || "").trim();
  }

  /** Ô còn "-- Chọn … --" (hoặc rỗng) = chưa chọn gì. */
  function isPlaceholder(control) {
    const label = fold(controlValue(control));
    return !label || label.startsWith("chon");
  }

  /**
   * Panel dropdown của cổng là PORTAL gắn cuối <body> (position: fixed), KHÔNG nằm trong thẻ
   * "Chọn cơ quan thực hiện":
   *   <div style="position:fixed" class="bg-white border shadow-lg">
   *     <div class="p-2 border-b"><input type="text"></div>   ← ô tìm kiếm, ANH EM của ul
   *     <ul role="listbox" class="max-h-56 overflow-auto">…</ul>
   *   </div>
   * nên phải dò từ document rồi leo lên từ <ul> để lấy panel, không tìm input BÊN TRONG listbox.
   */
  function openListbox() {
    const lists = Array.from(document.querySelectorAll('[role="listbox"]')).filter(visible);
    return lists.length ? lists[lists.length - 1] : null;
  }

  function dropdownPanel() {
    let node = openListbox()?.parentElement || null;
    for (let depth = 0; node && depth < 3; depth += 1) {
      if (node.querySelector("input")) return node;
      node = node.parentElement;
    }
    return null;
  }

  /**
   * Từng dòng lựa chọn. Cổng KHÔNG gắn role="option" nên sau khi thử role, lấy thẳng CON TRỰC TIẾP
   * của listbox — <li> hay <div> gì cũng đúng, khỏi phải đoán class.
   */
  function optionNodes() {
    const list = openListbox();
    if (!list) return null;
    const tagged = Array.from(list.querySelectorAll('[role="option"]')).filter(visible);
    if (tagged.length) return tagged;
    const direct = Array.from(list.children).filter(visible);
    return direct.length ? direct : null;
  }

  // Ô Phường/Xã có xã ra HAI dòng cùng tên và cổng lỗi ở xã đó: chọn thẳng dòng đúng không ăn. Khai các dòng phải
  // bấm LẦN LƯỢT (vị trí trong danh sách, đếm từ 1), khoá theo tên tỉnh trần rồi tên xã trần. Cổng gộp còn một dòng
  // thì mỗi lượt lấy dòng đó. Bản sao ở trợ lý content/portal-dvc.js (PORTAL_AGENCY_WARD_PICKS).
  const WARD_PICKS = {
    // Phường Bắc Nha Trang: chọn dòng trên rồi chọn lại dòng dưới (10/11/2026).
    "khanh hoa": { "bac nha trang": [1, 2] },
  };

  function wardPicks(province, ward) {
    return WARD_PICKS[foldArea(province)]?.[foldArea(ward)] || [1];
  }

  /** Nhiều dòng cùng tên: lấy dòng thứ `occurrence`, ít dòng hơn thì dòng cuối. */
  function matchOption(options, wanted, occurrence = 1) {
    const exact = fold(wanted);
    const loose = foldArea(wanted);
    const nth = (list) => list[Math.min(occurrence, list.length) - 1] || null;
    return nth(options.filter((node) => fold(node.textContent) === exact))
      || nth(options.filter((node) => foldArea(node.textContent) === loose))
      || null;
  }

  /** Gõ vào ô tìm kiếm của panel — danh sách 34 tỉnh/3321 xã bị cắt max-h-56 nên phải lọc mới thấy. */
  function typeIntoSearch(wanted) {
    const panel = dropdownPanel();
    const input = panel && Array.from(panel.querySelectorAll("input")).filter(visible)[0];
    if (!input) return false;
    const setter = window.__HCC__?.setNativeValue;
    if (setter) {
      setter(input, wanted, { typing: true, commit: false });
    } else {
      // React kiểm soát value -> phải qua native setter, gán thẳng .value sẽ bị bỏ qua.
      const proto = window.HTMLInputElement?.prototype;
      const native = proto && Object.getOwnPropertyDescriptor(proto, "value")?.set;
      if (native) native.call(input, wanted); else input.value = wanted;
      input.dispatchEvent(new Event("input", { bubbles: true }));
    }
    return true;
  }

  async function pickCombo(card, index, wanted, label, occurrence = 1, force = false) {
    if (!wanted) return false;
    // Dò LẠI ô mỗi lần: React thay <button> bằng <input> sau khi chọn nên node cũ thành rác.
    const control = () => comboControls(card)[index] || null;
    const done = () => foldArea(controlValue(control())) === foldArea(wanted);

    if (!control()) {
      console.warn("[AgencySelect] không thấy ô", label);
      return false;
    }
    // force (xã trùng tên phải bấm lần lượt): chữ trên ô đúng chưa chắc là đúng dòng → vẫn mở danh sách bấm.
    if (done() && !force) {
      console.log("[AgencySelect]", label, "đã đúng sẵn:", wanted);
      return true;
    }

    realClick(control());
    if (!await waitFor(openListbox, 4000, 150)) {
      console.warn("[AgencySelect] không mở được danh sách", label);
      return false;
    }

    const findTarget = () => {
      const options = optionNodes();
      return options ? matchOption(options, wanted, occurrence) : null;
    };
    let target = await waitFor(findTarget, 1200, 150);
    if (!target && typeIntoSearch(wanted)) {
      target = await waitFor(findTarget, 3000, 150);   // danh sách lọc lại sau khi gõ
    }
    if (!target) {
      console.warn("[AgencySelect] không thấy lựa chọn", label, "=", wanted);
      realClick(control());   // đóng dropdown, trả trang về nguyên trạng
      return false;
    }

    realClick(target);
    const ok = await waitFor(done, 3000, 150);
    // Bấm lần lượt: chữ trên ô đã đúng từ lượt trước nên `done` qua ngay — chờ cổng nhận lựa chọn rồi mới mở lại.
    if (force) await sleep(600);
    console.log("[AgencySelect]", label, ok ? `đã chọn (dòng ${occurrence}):` : "click xong nhưng ô chưa đổi:", wanted);
    return !!ok;
  }

  function findConfirmButton(card) {
    return Array.from(card.querySelectorAll("button"))
      .filter(visible)
      .find((node) => CONFIRM_LABELS.includes(fold(node.textContent))) || null;
  }

  function toast(message, kind) {
    try { window.__HCC__?.showPageToast?.(message, kind); } catch (_) { /* panel chưa sẵn */ }
  }

  /**
   * Trạng thái đăng nhập do content/portal-login.js đọc. Thiếu module (bản đóng gói cũ) thì trả
   * null -> mọi nhánh dưới coi như KHÔNG bị chặn, luồng chạy y như trước khi có chặng này.
   */
  function loginState(fresh = false) {
    try {
      return window.__HCC_LOGIN__?.detectLoginState?.(document, fresh ? { maxAgeMs: 0 } : undefined) || null;
    } catch (_) { return null; }
  }

  function loginBlocked(fresh = false) {
    return !!loginState(fresh)?.loginRequired;
  }

  function loginHint(state) {
    try { return window.__HCC_LOGIN__?.loginHint?.(state) || ""; } catch (_) { return ""; }
  }

  async function readArm() {
    try {
      const res = await chrome.storage.local.get(ARM_KEY);
      return res?.[ARM_KEY] || null;
    } catch (_) { return null; }
  }

  async function clearArm() {
    try { await chrome.storage.local.remove(ARM_KEY); } catch (_) { /* ignore */ }
  }

  async function setArm(value) {
    try { await chrome.storage.local.set({ [ARM_KEY]: value }); } catch (_) { /* ignore */ }
  }

  /**
   * Nút "Nộp trực tuyến" ở thẻ kết quả (trang "Danh sách dịch vụ công"):
   *   <button class="… bg-primary …"><div><span>Nộp trực tuyến</span></div></button>
   */
  function submitButtons(scope) {
    return Array.from((scope || document).querySelectorAll("button, a"))
      .filter(visible)
      .filter((node) => fold(node.textContent) === SUBMIT_LABEL);
  }

  /** Tên cơ quan/thủ tục của thẻ chứa nút nộp — chỉ để in log cho biết đã chọn thẻ nào. */
  function submitButtonContext(button) {
    let node = button && button.parentElement;
    for (let depth = 0; node && depth < 6; depth += 1) {
      const text = String(node.textContent || "").replace(/\s+/g, " ").trim();
      if (text.length > 30) return text.slice(0, 160);
      node = node.parentElement;
    }
    return "";
  }

  /**
   * Thẻ kết quả bao quanh một nút nộp: leo lên tới ancestor LỚN NHẤT vẫn chỉ chứa đúng nút đó.
   * Leo thêm một bậc nữa là ôm luôn nút của thẻ bên cạnh -> đọc nhầm cơ quan của thẻ khác.
   */
  function submitCard(button) {
    let node = button?.parentElement || null;
    let card = null;
    for (let depth = 0; node && depth < 8; depth += 1) {
      if (submitButtons(node).length !== 1) break;
      card = node;
      node = node.parentElement;
    }
    return card;
  }

  /**
   * Chọn nút "Nộp trực tuyến" trong danh sách kết quả.
   *
   * Một thủ tục thường ra NHIỀU thẻ vì cùng một dịch vụ được cả Sở lẫn phường/xã tiếp nhận. Bản cũ
   * gặp cảnh đó là trả null rồi nhường lại cho người dùng bấm tay — mà đây lại là cảnh THƯỜNG GẶP,
   * nên trợ lý gần như luôn dừng giữa chừng ở bước này.
   *
   * Quy ước chốt theo yêu cầu nghiệp vụ: LUÔN lấy thẻ ĐẦU TIÊN (cấp Sở đứng đầu danh sách).
   * Vẫn ưu tiên các thẻ mang đúng tên thủ tục; chỉ khi không thẻ nào khớp tên mới lấy thẻ đầu của
   * cả danh sách — nhãn trên cổng có thể viết gọn hơn nhãn trong danh mục nên khớp hụt là bình thường.
   *
   * `cardIncludes` (khai ở ke_khai_links.json) ĐÈ quy ước trên: thủ tục đất đai Quảng Ninh ra nhiều
   * thẻ khác nhau ở CƠ QUAN THỰC HIỆN, phải vào đúng thẻ "Văn phòng Đăng ký đất đai" — thẻ đầu là
   * cơ quan khác thì hồ sơ đi lạc ngay từ bước này.
   *
   * `cardIndex` (khai `submitCardIndex`, đếm từ 1) chốt thẻ theo VỊ TRÍ khi không có chuỗi đủ phân
   * biệt: Đà Nẵng 1.013980 tick Sở xong thì Văn phòng Đăng ký đất đai là thẻ thứ 2. Danh sách chưa vẽ
   * tới vị trí đó thì trả null để submitStage chờ tiếp — bấm thẻ đầu thay vào là hồ sơ đi lạc.
   */
  function pickSubmitButton(procedureLabel, cardIncludes, cardIndex) {
    const all = submitButtons();
    const index = Math.trunc(Number(cardIndex) || 0);
    if (all.length <= 1 && index <= 1) return all[0] || null;

    const wantedCard = fold(cardIncludes);
    if (wantedCard) {
      const byCard = all.find((button) => fold(submitCard(button)?.textContent).includes(wantedCard));
      if (byCard) {
        console.log("[AgencySelect] chọn thẻ theo cơ quan thực hiện:", cardIncludes);
        return byCard;
      }
      console.warn(
        `[AgencySelect] không thấy thẻ nào chứa "${cardIncludes}" — rơi về quy ước thẻ đầu`,
        all.map((button) => submitButtonContext(button)),
      );
    }

    if (index > 0) {
      const byIndex = all[index - 1] || null;
      if (byIndex) console.log(`[AgencySelect] chọn thẻ thứ ${index}:`, submitButtonContext(byIndex));
      return byIndex;
    }

    const wanted = fold(procedureLabel);
    const narrowed = !wanted ? [] : all.filter((button) => {
      let node = button.parentElement;
      for (let depth = 0; node && depth < 6; depth += 1) {
        // Thẻ kết quả nhỏ nhất có chứa tên thủ tục, và chỉ chứa ĐÚNG 1 nút nộp.
        if (fold(node.textContent).includes(wanted)) return submitButtons(node).length === 1;
        node = node.parentElement;
      }
      return false;
    });
    // querySelectorAll trả theo THỨ TỰ TÀI LIỆU nên phần tử [0] đúng là thẻ trên cùng màn hình.
    const chosen = narrowed[0] || all[0] || null;
    console.log("[AgencySelect] danh sách kết quả:", {
      soThe: all.length, soTheKhopTen: narrowed.length,
      chonTheDauTien: submitButtonContext(chosen),
    });
    return chosen;
  }

  /**
   * Giai đoạn 2: trang kết quả đã hiện -> bấm "Nộp trực tuyến" để vào biểu mẫu kê khai.
   * Chạy được cả khi trang KHÔNG reload (gọi thẳng sau khi bấm xác nhận) lẫn khi cổng tải lại trang
   * (instance mới đọc cờ stage="submit").
   */
  /** Nút "Sau" (title="Trang sau") của phân trang danh sách kết quả, chỉ khi còn bấm được (trang cuối cổng để disabled). */
  function nextResultPageButton() {
    return Array.from(document.querySelectorAll("button, a"))
      .find((b) => visible(b) && !b.disabled && b.getAttribute("aria-disabled") !== "true"
        && (b.getAttribute("title") === "Trang sau" || fold(b.textContent) === "sau")) || null;
  }

  const RESULT_PAGE_LIMIT = 6;

  /**
   * Thẻ BẮT BUỘC (arm.submitCardRequired, vd lựa chọn "Sở" đất đai Quảng Trị: Sở NN&MT ra 19 thẻ, 10 thẻ/trang): dò thẻ
   * chứa arm.submitCardIncludes trên từng trang, trang này không có thì bấm "Sau" rồi dò tiếp. Không thấy → null, KHÔNG
   * lùi về thẻ đầu (thẻ đầu là chi nhánh khu vực khác). Cùng cách với trợ lý người dân (portal-dvc.js).
   */
  async function findRequiredCard(arm) {
    const want = fold(arm.submitCardIncludes);
    for (let page = 1; page <= RESULT_PAGE_LIMIT; page += 1) {
      if (!await waitFor(() => submitButtons()[0] || null, page === 1 ? 15000 : 7000, 300)) return null;
      let count = submitButtons().length;
      for (let round = 0; round < 5; round += 1) {
        await sleep(400);
        const now = submitButtons().length;
        if (now === count) break;
        count = now;
      }
      const hit = submitButtons().find((button) => fold(submitCard(button)?.textContent).includes(want));
      if (hit) {
        console.log(`[AgencySelect] chọn thẻ theo cơ quan thực hiện (trang ${page}):`, arm.submitCardIncludes);
        return hit;
      }
      const next = nextResultPageButton();
      if (!next) return null;
      const signature = () => submitButtons().map((b) => fold(submitCard(b)?.textContent)).join("|");
      const before = signature();
      realClick(next);
      if (!await waitFor(() => submitButtons().length && signature() !== before, 7000, 200)) return null;
    }
    return null;
  }

  async function submitStage(arm) {
    if (arm.submitCardRequired && arm.submitCardIncludes) {
      const button = await findRequiredCard(arm);
      if (!button) {
        if (loginBlocked(true)) return void await parkForLogin(arm);
        await clearArm();
        return void toast(`Không thấy thẻ "${arm.submitCardIncludes}" — mời bấm "Nộp trực tuyến" đúng thẻ đó.`, "warning");
      }
      const next = arm.autoConfirm ? { ...arm, stage: "confirm", at: Date.now() } : null;
      if (next) await setArm(next); else await clearArm();
      notifyPopup();
      realClick(button);
      if (!next) return void toast(`Đã chọn ${areaLabel(arm)} và mở biểu mẫu kê khai.`, "success");
      return void await confirmStage(next);
    }
    const found = await waitFor(() => pickSubmitButton(arm.procedureLabel, arm.submitCardIncludes, arm.submitCardIndex), 15000, 300);
    // Danh sách kết quả là React render DẦN: thẻ đầu tiên nhìn thấy chưa chắc là thẻ đứng đầu khi
    // danh sách vẽ xong. Vì quy ước là "luôn lấy thẻ đầu", phải đợi số thẻ đứng yên rồi mới chốt —
    // bấm sớm là mở nhầm cơ quan tiếp nhận.
    let button = found;
    if (found) {
      let count = submitButtons().length;
      for (let round = 0; round < 5; round += 1) {
        await sleep(400);
        const now = submitButtons().length;
        if (now === count) break;      // hai nhịp liền không đổi -> danh sách đã vẽ xong
        count = now;
      }
      button = pickSubmitButton(arm.procedureLabel, arm.submitCardIncludes, arm.submitCardIndex) || found;
    }
    if (!button) {
      // Chưa đăng nhập thì cổng không dựng danh sách kết quả. Xoá cờ ở đây là bắt cán bộ bấm
      // "Đi đến thủ tục" lại từ đầu sau khi đăng nhập xong -> đỗ vào chặng login thay vì bỏ cuộc.
      if (loginBlocked(true)) return void await parkForLogin(arm);
      await clearArm();
      return void toast(`Đã chọn ${areaLabel(arm)}. Mời bấm "Nộp trực tuyến".`, "success");
    }
    // Đổi cờ TRƯỚC khi bấm: bấm xong là cổng điều hướng, không được bấm "Nộp trực tuyến" lần hai.
    if (arm.bcaSubmit) {
      // Cổng ném sang Cổng DVC Bộ Công an -> chặng "bca" bấm "Nộp hồ sơ" bên đó (bcaStage).
      await setArm({ ...arm, stage: "bca", at: Date.now() });
      notifyPopup();
      realClick(button);
      return void toast('Đã bấm "Nộp trực tuyến", đang chuyển sang Cổng DVC Bộ Công an…', "success");
    }
    const next = arm.autoConfirm ? { ...arm, stage: "confirm", at: Date.now() } : null;
    if (next) await setArm(next); else await clearArm();
    // Đã vào được hồ sơ -> panel tự đổi về màn giấy tờ nhờ atPortalHome, chỉ cần báo cho nó biết.
    notifyPopup();
    realClick(button);
    if (!next) {
      toast(`Đã chọn ${areaLabel(arm)} và mở biểu mẫu kê khai.`, "success");
      return;
    }
    await confirmStage(next);
  }

  /**
   * Giai đoạn 3 (chỉ thủ tục có autoConfirm): cổng chặn modal "Thông tin chung" trước wizard hồ sơ
   * -> bấm "Xác nhận" hộ. Tương ứng action `confirm_info_modal` bên tro-ly-nguoi-dan-backend.
   *
   * Modal CHỈ hiện khi đã đăng nhập. Chưa đăng nhập thì chờ hết giờ rồi nhường lại cho người dùng —
   * nút "Quét và nhập dữ liệu" vẫn bấm hộ modal ở lượt sau (popup.passInfoModalIfAny).
   */
  async function confirmStage(arm) {
    for (let round = 0; round < 3; round += 1) {
      const seen = await waitFor(
        () => (formReady() ? "form" : (findInfoModal() ? "modal" : (loginBlocked() ? "login" : null))),
        round === 0 ? 8000 : 4000, 300,
      );
      if (seen === "form") {
        await clearArm();
        return void toast("Đã vào bước kê khai. Mời quét và nhập dữ liệu.", "success");
      }
      // Cổng đá sang màn/modal VNeID -> sang chặng chờ đăng nhập, KHÔNG chờ mò rồi bỏ cuộc.
      if (seen === "login") return void await parkForLogin(arm);
      if (seen !== "modal") {
        // Không nhận ra đang ở đâu (cổng còn tải, hoặc màn đăng nhập chưa kịp render marker).
        // GIỮ NGUYÊN cờ: watcher dưới gọi lại run() ở nhịp điều hướng kế — người dùng KHÔNG phải
        // bấm "Đi đến thủ tục" lần nữa. Cờ tự hết hạn theo ARM_TTL_MS nếu bỏ giữa chừng.
        console.log("[AgencySelect] chưa thấy modal Thông tin chung — chờ lần điều hướng kế");
        return;
      }
      const modal = findInfoModal();
      realClick(modal.button);
      // Cổng có thể render lại modal một nhịp nữa -> chờ nó đóng hẳn rồi mới xét vòng sau.
      await waitFor(() => !findInfoModal(), 4000, 250);
    }

    await clearArm();
    if (formReady()) return void toast("Đã vào bước kê khai. Mời quét và nhập dữ liệu.", "success");
    if (ownerInfoStep()) return void toast("Đã xác nhận Thông tin chung. " + OWNER_STEP_HINT, "success");
    toast("Đã xác nhận Thông tin chung.", "success");
  }

  /**
   * Giai đoạn 2.5 — CHỜ ĐĂNG NHẬP. Đây là cầu nối giữa "Nộp trực tuyến" và bước kê khai.
   *
   * Cổng chỉ mở modal "Thông tin chung" khi ĐÃ đăng nhập; chưa đăng nhập thì nó đá sang màn VNeID.
   * Đổi cờ sang stage "login" + đóng lại mốc thời gian: công dân quét QR/nhập passcode bao lâu cũng
   * được (LOGIN_TTL_MS), xong là watcher gọi lại run() và đi tiếp — không phải chọn lại thủ tục.
   */
  async function parkForLogin(arm) {
    if (arm.stage === "login") {
      // Đã đỗ sẵn rồi: chỉ gia hạn, đừng bắn toast lần hai cho mỗi nhịp watcher.
      await setArm({ ...arm, at: Date.now() });
      return;
    }
    await setArm({ ...arm, stage: "login", at: Date.now() });
    notifyPopup();
    const hint = loginHint(loginState(true));
    toast(`${hint || "Cổng yêu cầu đăng nhập."} Xong là trợ lý tự vào hồ sơ.`, "info");
  }

  /**
   * Giai đoạn 2.6 — đăng nhập xong thì đi tiếp TỪ ĐÚNG CHỖ cổng trả về. Cổng không nhất quán:
   * có lúc quay lại thẳng hồ sơ (modal Thông tin chung), có lúc quăng về trang thủ tục và bắt bấm
   * "Nộp trực tuyến" lại. Nhìn DOM để chọn nhánh thay vì đoán rồi bấm vào khoảng không.
   */
  async function loginStage(arm) {
    if (loginBlocked(true)) {
      await setArm({ ...arm, at: Date.now() });   // vẫn đang xác thực -> gia hạn, chờ nhịp sau
      return;
    }
    notifyPopup();
    if (formReady() || findInfoModal()) {
      const next = { ...arm, stage: "confirm", at: Date.now() };
      await setArm(next);
      return void await confirmStage(next);
    }
    if (pickSubmitButton(arm.procedureLabel, arm.submitCardIncludes, arm.submitCardIndex)) {
      const next = { ...arm, stage: "submit", at: Date.now() };
      await setArm(next);
      return void await submitStage(next);
    }
    if (arm.directSubmit && findDirectSubmitButton()) {
      // Về lại trang thủ tục không có ô Tỉnh/Xã -> bấm "Nộp hồ sơ" lại từ đầu.
      const next = { ...arm, at: Date.now() };
      delete next.stage;
      await setArm(next);
      return void await run();
    }
    const card = findAgencyCard();
    if (card && comboControls(card).some(isPlaceholder)) {
      // Về hẳn trang thủ tục với ô cơ quan trống -> chạy lại từ giai đoạn 1 (chọn Tỉnh/Xã).
      const next = { ...arm, at: Date.now() };
      delete next.stage;
      await setArm(next);
      return void await run();
    }
    console.log("[AgencySelect] đăng nhập xong nhưng chưa nhận ra trang — chờ nhịp điều hướng kế");
  }

  /**
   * Thủ tục nộp tại Sở: tick radio "Sở" trong khối "Chọn cơ quan thực hiện", chờ dropdown Sở
   * render, rồi chọn option đầu tiên (Sở tương ứng tỉnh đã chọn).
   *
   * DOM cổng: <input type="radio"> kèm nhãn "Sở" nằm trong card — tick bằng realClick vào label
   * hoặc trực tiếp vào input. Sau khi tick, cổng React render lại combobox thứ 2 với danh sách
   * Sở (thay cho danh sách Phường/Xã). Chọn option đầu tiên không phải placeholder.
   */
  async function pickRadioAndFirstSo(card) {
    // Tìm radio "Sở" — nhãn có thể là "Sở", "Cấp Sở", "Sở/Ban ngành"…
    const SO_LABEL = "so";
    // Radio của cổng là loại sr-only (ẩn, chỉ nhãn hiện) → KHÔNG lọc theo visible ở input, chỉ xét nhãn.
    const radios = Array.from(card.querySelectorAll('input[type="radio"]'));
    const soRadio = radios.find((r) => {
      const label = r.closest("label") || (r.id && card.querySelector(`label[for="${CSS.escape(r.id)}"]`));
      const text = fold(label ? label.textContent : (r.parentElement?.textContent || ""));
      return text.includes(SO_LABEL) && !text.includes("phuong") && !text.includes("xa");
    });
    if (!soRadio) {
      // Không có radio mang nhãn "Sở" → bấm thẳng chữ "Sở" như trợ lý người dân (portal-dvc.js: switchToSoToggle).
      const text = Array.from(card.querySelectorAll("label, button, span, div"))
        .find((el) => el.children.length === 0 && visible(el) && fold(el.textContent) === SO_LABEL);
      if (!text) {
        console.warn("[AgencySelect] không tìm thấy lựa chọn Sở trong card");
        return false;
      }
      realClick(text.closest("label, button") || text);
      await waitFor(() => comboControls(card).length >= 2, 4000, 150);
      console.log('[AgencySelect] đã bấm chữ "Sở" trong card');
      return true;
    }

    // Tick radio Sở nếu chưa được chọn — cổng tự điền sẵn Sở đầu tiên, không cần chọn thêm.
    if (!soRadio.checked) {
      const label = soRadio.closest("label") || (soRadio.id && card.querySelector(`label[for="${CSS.escape(soRadio.id)}"]`));
      realClick(label || soRadio);
      // Chờ React re-render để cổng điền sẵn giá trị Sở vào dropdown.
      await waitFor(() => comboControls(card).length >= 2, 4000, 150);
    }

    console.log("[AgencySelect] đã tick radio Sở — cổng tự điền sẵn Sở đầu tiên");
    return true;
  }

  /**
   * Nút x của ô đã có giá trị (<input> kèm nút x): tìm trong khung NHỎ NHẤT chỉ chứa đúng ô này — leo
   * thêm bậc nữa là vớ nút x của ô Tỉnh bên cạnh, xoá nhầm tỉnh.
   */
  function clearButtonOf(control, card) {
    let node = control?.parentElement || null;
    for (let depth = 0; node && node !== card && depth < 4; depth += 1) {
      if (comboControls(node).length > 1) break;
      const clear = Array.from(node.querySelectorAll('button, [role="button"]'))
        .filter(visible)
        .find((el) => el !== control && el.getAttribute("aria-haspopup") !== "listbox");
      if (clear) return clear;
      node = node.parentElement;
    }
    return null;
  }

  /**
   * Tick "Sở" xong cổng điền sẵn Sở ĐẦU danh sách ở ô thứ hai. Thủ tục khai `soAgencyByProvince` (popup chốt
   * theo tỉnh thành arm.soAgency, vd Đà Nẵng 2.000591 → "Chi cục An toàn thực phẩm thành phố") thì chọn lại
   * đúng cơ quan đó. Khớp theo CHỨA chuỗi đã fold: nhãn trên cổng dài hơn (thêm tên tỉnh), ô hiển thị bị cắt.
   */
  async function pickSoAgency(card, wanted) {
    const want = fold(wanted);
    const control = () => comboControls(card)[1] || null;
    const done = () => fold(controlValue(control())).includes(want);
    const findTarget = () => (optionNodes() || []).find((node) => fold(node.textContent).includes(want)) || null;

    // Cổng nạp danh sách Sở rồi mới điền sẵn option đầu: chọn trước nhịp đó là bị nó đè lại.
    await waitFor(() => control() && !isPlaceholder(control()), 4000, 150);
    if (!control()) {
      console.warn("[AgencySelect] không thấy ô chọn Sở");
      return false;
    }
    if (done()) {
      console.log("[AgencySelect] cơ quan đã đúng sẵn:", wanted);
      return true;
    }

    realClick(control());
    let opened = await waitFor(openListbox, 1500, 150);
    if (!opened && control()?.tagName === "INPUT") {
      // Bấm vào ô đã có giá trị không mở danh sách → bấm x cho ô về dạng nút chọn rồi mở lại.
      const clear = clearButtonOf(control(), card);
      if (clear) {
        realClick(clear);
        await waitFor(() => isPlaceholder(control()), 3000, 150);
        realClick(control());
        opened = await waitFor(openListbox, 4000, 150);
      }
    }
    if (!opened) {
      console.warn("[AgencySelect] không mở được danh sách Sở");
      return false;
    }

    let target = await waitFor(findTarget, 1200, 150);
    if (!target && typeIntoSearch(wanted)) target = await waitFor(findTarget, 3000, 150);
    if (!target) {
      console.warn("[AgencySelect] không thấy cơ quan", wanted, "trong:",
        (optionNodes() || []).map((node) => String(node.textContent || "").trim()).slice(0, 10));
      realClick(control());   // đóng dropdown, trả trang về nguyên trạng
      return false;
    }
    realClick(target);
    const ok = await waitFor(done, 3000, 150);
    console.log("[AgencySelect]", ok ? "đã chọn cơ quan:" : "click xong nhưng ô chưa đổi:", wanted);
    return !!ok;
  }

  async function run() {
    const arm = await readArm();
    if (!arm) return;
    // Chặng chờ đăng nhập được sống lâu hơn hẳn các chặng bấm nút.
    const ttl = arm.stage === "login" ? LOGIN_TTL_MS : ARM_TTL_MS;
    if (Date.now() - Number(arm.at || 0) > ttl) return void clearArm();
    if (arm.stage === "submit") return void await submitStage(arm);
    if (arm.stage === "login") return void await loginStage(arm);
    if (arm.stage === "confirm") return void await confirmStage(arm);
    // Đã bấm "Nộp trực tuyến", chờ sang Cổng Bộ Công an — đừng bấm lại gì trên DVCQG.
    if (arm.stage === "bca") return;
    if (arm.directSubmit) return void await directSubmitStage(arm);
    // Chỉ cần tên tỉnh: popup gắn provinceOnly khi thủ tục cấp tỉnh HOẶC cán bộ không chọn xã.
    if (!arm.province || (!arm.provinceOnly && !arm.selectSo && !arm.ward)) return;

    // Trang thủ tục render bằng React → chờ khối cơ quan xuất hiện; không có thì thôi, giữ nguyên cờ
    // cho lần điều hướng kế (cổng hay chuyển trang trung gian trước khi tới trang chi tiết).
    const card = await waitFor(findAgencyCard, 15000, 300);
    if (!card) return;

    // Thủ tục cấp tỉnh render ĐÚNG một ô (Tỉnh/Thành phố); chờ đủ 2 ô là chờ vô ích rồi bỏ cuộc.
    // Thủ tục chọn Sở: ban đầu có thể chỉ 1 ô, radio Sở sẽ render thêm dropdown Sở sau khi tick.
    const comboCount = (arm.provinceOnly || arm.selectSo) ? 1 : 2;
    if (comboControls(card).length < comboCount) {
      console.warn(`[AgencySelect] khối cơ quan chưa đủ ${comboCount} ô chọn`);
      return;
    }

    if (!await pickCombo(card, 0, arm.province, "Tỉnh/Thành phố")) {
      await clearArm();
      return void toast("Không tự chọn được Tỉnh/Thành phố — mời chọn tay.", "warning");
    }
    if (arm.selectSo) {
      // Thủ tục nộp tại Sở: tick radio "Sở" để cổng đổi dropdown từ Phường/Xã sang danh sách Sở,
      // rồi chọn option đầu tiên (Sở duy nhất hoặc Sở mặc định tương ứng Tỉnh đã chọn).
      if (!await pickRadioAndFirstSo(card)) {
        await clearArm();
        return void toast("Không tự chọn được Sở — mời chọn tay.", "warning");
      }
      // Tỉnh tiếp nhận ở cơ quan khác Sở cổng điền sẵn (soAgencyByProvince) → chọn lại đúng cơ quan đó.
      if (arm.soAgency && !await pickSoAgency(card, arm.soAgency)) {
        await clearArm();
        return void toast(`Không tự chọn được "${arm.soAgency}" — mời chọn tay rồi bấm "Nộp hồ sơ".`, "warning");
      }
    } else if (!arm.provinceOnly) {
      // Chọn tỉnh xong cổng mới nạp danh sách phường/xã.
      await waitFor(() => !isPlaceholder(comboControls(card)[0]), 3000, 150);
      // Xã cổng lỗi (WARD_PICKS) bấm lần lượt từng dòng, vd Bắc Nha Trang: dòng trên rồi dòng dưới.
      const picks = wardPicks(arm.province, arm.ward);
      for (const occurrence of picks) {
        if (!await pickCombo(card, 1, arm.ward, "Phường/Xã", occurrence, picks.length > 1)) {
          await clearArm();
          return void toast("Không tự chọn được Phường/Xã — mời chọn tay.", "warning");
        }
      }
    }

    // Sang GIAI ĐOẠN 2 trước khi bấm: trang kết quả cũng có khối cơ quan, giữ cờ giai đoạn 1 là
    // chạy lại thành vòng lặp; đổi stage vừa chặn lặp vừa sống sót nếu cổng tải lại trang.
    const next = { ...arm, stage: "submit", at: Date.now() };
    await setArm(next);
    const confirm = findConfirmButton(card);
    if (!confirm || confirm.disabled) {
      await clearArm();
      return void toast(`Đã chọn ${areaLabel(arm)}. Mời bấm nút xác nhận.`, "success");
    }
    realClick(confirm);
    await submitStage(next);
  }

  /**
   * Thủ tục `directSubmit` (ke_khai_links.json): trang chi tiết không có ô Tỉnh/Xã, chỉ có nút
   * "Nộp hồ sơ" -> bấm nó rồi sang giai đoạn 2 ("Nộp trực tuyến") như luồng thường.
   */
  function findDirectSubmitButton() {
    // Bỏ menu đầu trang: thanh điều hướng của cổng cũng có thể có mục cùng chữ.
    return Array.from(document.querySelectorAll("button, a"))
      .filter(visible)
      .filter((node) => !node.closest("header, nav"))
      .find((node) => fold(node.textContent) === "nop ho so" && !node.disabled) || null;
  }

  async function directSubmitStage(arm) {
    // Trang kết quả đã hiện sẵn (cổng nhớ lượt trước) -> vào thẳng giai đoạn 2.
    const seen = await waitFor(
      () => (submitButtons().length ? "submit" : (findDirectSubmitButton() ? "button" : null)),
      15000, 300,
    );
    if (!seen) return;   // trang chưa tới -> giữ cờ cho nhịp điều hướng kế
    const next = { ...arm, stage: "submit", at: Date.now() };
    await setArm(next);
    if (seen === "button") realClick(findDirectSubmitButton());
    await submitStage(next);
  }

  // Vòng theo dõi SPA có thể gọi run() trong lúc lượt trước còn đang chờ nút -> khoá lại, nếu không
  // hai lượt cùng thấy nút và bấm hai lần.
  let running = false;
  // ---------- bước sau khi đăng nhập: modal "Thông tin chung" -> wizard "Kê khai thông tin" ----------
  // Theo luồng của tro-ly-nguoi-dan-backend (app/chat/flow.py): thấy infoModal thì bấm Xác nhận,
  // tới wizardStep 2 / có form kê khai thì mới đến lượt quét & điền.
  const INFO_MODAL_TITLE = "thong tin chung";
  const CONFIRM_MODAL_LABELS = ["xac nhan", "dong y", "tiep tuc"];
  const FORM_MARKERS = ["ke khai thong tin", "thong tin ke khai"];
  // Wizard hồ sơ bước 1: người dân TỰ điền rồi TỰ bấm "Xác nhận" (bot bên tro-ly cũng chỉ dặn,
  // xem app/chat/flow.py nhánh wizardStep == 1). Quét/điền chỉ chạy được từ bước 2 trở đi.
  const OWNER_STEP_MARKER = "thong tin chu ho so";
  const OWNER_STEP_HINT =
    'Đang ở bước "Thông tin chủ hồ sơ" — mời điền rồi bấm "Xác nhận" ở bước này, xong mới quét được.';

  function textNodes() {
    return Array.from(document.querySelectorAll("div, span, h1, h2, h3, p, label, li, button"))
      .filter(visible);
  }

  function confirmButtonIn(scope) {
    return Array.from(scope.querySelectorAll("button"))
      .filter(visible)
      .find((node) => CONFIRM_MODAL_LABELS.includes(fold(node.textContent))) || null;
  }

  /**
   * Chỗ "Thông tin chung" + nút xác nhận của nó. Cổng dựng theo HAI dạng tuỳ thủ tục:
   *  - modal nổi ([role="dialog"] / .modal)
   *  - MỤC trong wizard: chỉ là tiêu đề "Thông tin chung" nằm cùng khối với nút "Xác nhận"
   * nên dò dialog trước, không có thì bám theo tiêu đề rồi leo lên tìm khối chứa nút.
   */
  function findInfoModal() {
    const dialogs = Array.from(document.querySelectorAll('[role="dialog"], .modal, [class*="modal"]'))
      .filter(visible);
    for (const scope of dialogs) {
      if (!fold(scope.textContent).includes(INFO_MODAL_TITLE)) continue;
      const button = confirmButtonIn(scope);
      if (button) return { scope, button };
    }

    // Dạng mục trong wizard: lấy TIÊU ĐỀ (text ngắn, đúng "Thông tin chung") rồi leo lên tối đa 5
    // cấp. Khối hợp lệ phải chứa ĐÚNG 1 nút xác nhận — nhiều hơn nghĩa là đã leo quá tay ra ngoài,
    // bấm bừa sẽ nhầm nút của bước khác.
    const headings = textNodes().filter((node) => {
      const text = fold(node.textContent);
      return text.length < 40 && text.includes(INFO_MODAL_TITLE);
    });
    for (const heading of headings) {
      let scope = heading.parentElement;
      for (let depth = 0; scope && depth < 5; depth += 1) {
        const buttons = Array.from(scope.querySelectorAll("button"))
          .filter(visible)
          .filter((node) => CONFIRM_MODAL_LABELS.includes(fold(node.textContent)));
        if (buttons.length === 1) return { scope, button: buttons[0] };
        if (buttons.length > 1) break;
        scope = scope.parentElement;
      }
    }
    return null;
  }

  /** Đã tới bước kê khai chưa: có heading "Kê khai thông tin" hoặc eform trong iframe. */
  function formReady() {
    if (document.querySelector('iframe[src*="eform"], iframe[src*="ke-khai"]')) return true;
    // Trang nộp hồ sơ bản mới (/nop-ho-so, biểu mẫu SurveyJS) không có tiêu đề "Kê khai thông tin"
    // cũng không có iframe eform → nhận theo route và câu hỏi survey đã render.
    if (/^\/nop-ho-so\/?$/.test(location.pathname) || document.querySelector(".sd-question[data-name]")) return true;
    return textNodes().some((node) => {
      const text = fold(node.textContent);
      return text.length < 60 && FORM_MARKERS.some((marker) => text.includes(marker));
    });
  }

  /** Đang ở bước "Thông tin chủ hồ sơ" của wizard (chưa tới bước kê khai). */
  function ownerInfoStep() {
    if (formReady()) return false;
    return textNodes().some((node) => {
      const text = fold(node.textContent);
      return text.length < 60 && text.includes(OWNER_STEP_MARKER);
    });
  }

  // Trang chi tiết DVCQG đã định danh thủ tục ngay trong route. Không chờ thẻ "Chọn cơ quan
  // thực hiện" render mới kết luận, vì trong nhịp tải đầu popup sẽ hiểu nhầm đây là trang chủ và
  // hiện lại màn tìm/chọn thủ tục dù URL đã đủ để auto-detect.
  // Trang nộp hồ sơ của cổng mới (/nop-ho-so?formalityId=…, form SurveyJS) cũng là trang thủ tục:
  // không có iframe eform hay chữ "Kê khai thông tin" nên formReady() không nhận ra, thiếu nhánh này
  // panel kẹt ở màn "Đi đến thủ tục" và giấu khối giấy tờ dù đã nhận diện đúng thủ tục.
  function isProcedureDetailPage(rawUrl = location.href) {
    try {
      const url = new URL(rawUrl);
      if (url.hostname !== "dichvucong.gov.vn") return false;
      if (/^\/nop-ho-so\/?$/.test(url.pathname)) return !!url.searchParams.get("formalityId");
      return /^\/thu-tuc-hanh-chinh\/[^/]+\/?$/.test(url.pathname);
    } catch (_) {
      return false;
    }
  }

  function flowState() {
    const onProcedurePage = isProcedureDetailPage() || !!findAgencyCard();
    const infoModal = !!findInfoModal();
    const ownerInfo = ownerInfoStep();
    const ready = formReady();
    const login = loginState() || {};
    return {
      onProcedurePage,
      infoModal,
      ownerInfo,
      formReady: ready,
      loggedIn: !!login.loggedIn,
      loginRequired: !!login.loginRequired,
      loginHint: loginHint(login),
      // Chưa dính gì tới một thủ tục cụ thể (trang chủ, tra cứu, danh mục…) -> panel hiện khối
      // chọn điểm đến; vào tới trang thủ tục/hồ sơ rồi thì trả màn về giấy tờ + quét.
      // Màn đăng nhập KHÔNG tính là trang chủ: trả panel về khối "Đi đến thủ tục" giữa lúc công
      // dân đang quét QR là bắt cán bộ chọn lại thủ tục từ đầu dù luồng vẫn đang chạy.
      atPortalHome: !(onProcedurePage || infoModal || ownerInfo || ready || login.loginRequired),
      ownerStepHint: OWNER_STEP_HINT,
    };
  }

  // ---------- Cổng DVC Bộ Công an: trang thủ tục /bocongan/bothutuc/tthc?...MaTTHC=<mã> ----------
  // Nút: <a href="/bo-cong-an/tiep-nhan-online/chon-truong-hop-ho-so?..." class="btn bca-search-btn">Nộp hồ sơ</a>.
  // Menu đỏ đầu trang có "Nộp hồ sơ trực tuyến" — so khớp đúng cả cụm nên không dính.
  function findBcaSubmitButton() {
    const nodes = [
      ...document.querySelectorAll("a.bca-search-btn, button.bca-search-btn"),
      ...document.querySelectorAll("a, button"),
    ];
    return nodes
      .filter(visible)
      .filter((node) => !node.closest("header, nav, .dvc-header"))
      .find((node) => fold(node.textContent) === "nop ho so") || null;
  }

  /**
   * Mã TTHC của trang thủ tục BCA. Đi vòng từ DVCQG thì URL mang MaTTHC (hoặc MaTTHCDP); link mở THẲNG trang
   * (tthc?matt=58712, thủ tục không có trang DVCQG) thì chỉ có matt → đọc mục "Mã thủ tục" trên trang:
   * <div class="tthc-list-item"><div class="item-title">Mã thủ tục</div>…<div class="tthc-list-item-detail">1.013066</div>.
   */
  function bcaPageCode() {
    const params = new URLSearchParams(location.search);
    const fromUrl = params.get("MaTTHC") || params.get("MaTTHCDP") || "";
    if (fromUrl) return fromUrl;
    for (const item of document.querySelectorAll(".tthc-list-item")) {
      if (fold(item.querySelector(".item-title")?.textContent) !== "ma thu tuc") continue;
      const code = String(item.querySelector(".tthc-list-item-detail")?.textContent || "").trim();
      if (code) return code;
    }
    return "";
  }

  async function bcaStage(arm) {
    // Chỉ bấm ở đúng trang thủ tục vừa chọn: mã TTHC trên URL / trên trang = mã của link.
    // Script chạy ở document_start: trang mở thẳng chưa kịp dựng mục "Mã thủ tục" -> chờ một nhịp.
    const code = await waitFor(bcaPageCode, 8000, 300) || "";
    if (!code) return;   // trang trung gian -> giữ cờ cho lần tải kế
    if (arm.procedureCode && code !== arm.procedureCode) {
      await clearArm();
      return;
    }
    const button = await waitFor(findBcaSubmitButton, 15000, 300);
    if (!button) return void toast('Không thấy nút "Nộp hồ sơ" — mời bấm tay.', "warning");
    await clearArm();
    realClick(button);
    toast('Đã bấm "Nộp hồ sơ" trên Cổng DVC Bộ Công an.', "success");
  }

  if (ON_BCA) {
    (async () => {
      const arm = await readArm();
      if (!arm || arm.stage !== "bca") return;
      if (Date.now() - Number(arm.at || 0) > ARM_TTL_MS) return void await clearArm();
      await bcaStage(arm);
    })();
    return;   // phần dưới (watcher, trạng thái luồng) chỉ dành cho dichvucong.gov.vn
  }

  // Popup hỏi trạng thái / nhờ bấm hộ modal. Chỉ top frame trả lời.
  chrome.runtime?.onMessage?.addListener((msg, _sender, sendResponse) => {
    if (window.top !== window) return;
    if (msg?.action === "getPortalFlowState") {
      sendResponse({ ok: true, ...flowState() });
      return;
    }
    if (msg?.action === "confirmInfoModal") {
      const modal = findInfoModal();
      if (!modal) { sendResponse({ ok: false, reason: "no-modal" }); return; }
      realClick(modal.button);
      waitFor(formReady, 8000, 250).then((ready) => sendResponse({ ok: true, formReady: !!ready }));
      return true;   // trả lời bất đồng bộ
    }
  });

  const start = () => {
    if (running) return;
    running = true;
    void run().finally(() => { running = false; });
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start, { once: true });
  else start();

  // SPA: cổng đổi route mà không tải lại trang → chạy lại khi URL đổi (cờ hết thì run() tự thoát).
  // Đăng nhập VNeID xong có khi chỉ render lại DOM mà giữ nguyên URL, nên còn rà thêm: đang có cờ
  // dở dang mà trang xuất hiện modal "Thông tin chung" thì vào tiếp luôn.
  function notifyPopup() {
    // Panel là iframe riêng, không thấy được DOM cổng -> phải bắn tin để nó đổi màn kịp thời.
    try { chrome.runtime?.sendMessage?.({ action: "portalFlowChanged" }); } catch (_) { /* ignore */ }
  }

  let lastUrl = location.href;
  let lastHome = null;
  let lastLoginRequired = null;
  let lastFormReady = null;
  setInterval(() => {
    if (location.href !== lastUrl) {
      lastUrl = location.href;
      notifyPopup();
      return void start();
    }
    // SPA đổi màn mà giữ URL: bám theo chính trạng thái luồng.
    const state = flowState();
    if (state.atPortalHome !== lastHome) {
      lastHome = state.atPortalHome;
      notifyPopup();
    }
    if (state.loginRequired !== lastLoginRequired) {
      const wasBlocked = lastLoginRequired;
      lastLoginRequired = state.loginRequired;
      notifyPopup();
      // Vừa qua được màn đăng nhập: đi tiếp NGAY. Cổng hay giữ nguyên URL sau khi xác thực nên
      // nhánh "đổi URL" ở trên không bắt được nhịp này.
      if (wasBlocked && !state.loginRequired) return void start();
    }
    // Có cổng vào THẲNG bước kê khai sau khi đăng nhập, không qua modal "Thông tin chung" — thiếu
    // nhánh này thì cờ nằm lại ở chặng login tới lúc hết hạn dù hồ sơ đã mở.
    if (state.formReady !== lastFormReady) {
      lastFormReady = state.formReady;
      if (state.formReady) return void start();
    }
    if (!running && findInfoModal()) start();
  }, 1000);
})();
