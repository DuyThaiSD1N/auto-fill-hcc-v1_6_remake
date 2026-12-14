// Cổng Bộ Xây dựng (dvc.moc.gov.vn, iGate: stepper 4 bước mat-horizontal-stepper) — phần trang CHUNG của luồng do BE
// điều phối (auto-fill-hcc-backend chat/bxd):
//   - bấm "Tiếp tục" của bước đang mở rồi đọc lời cổng báo nếu bị chặn (popup / snackbar / lỗi dưới ô);
//   - bước 3: đọc / đổi ô chọn "Hình thức nhận kết quả" (mat-select, hoặc nhóm radio dưới tiêu đề như cổng Quảng Trị),
//     liệt kê ô bắt buộc vừa hiện ra sau khi đổi;
//   - bấm "Nộp hồ sơ" sau khi soát ô "Tôi chắc chắn…" + mã xác nhận, chờ cổng sang bước 4 hoặc báo lỗi.
// Bước đang mở do content.js đọc (wizardStep theo mat-step-header aria-selected); sidebar đối chiếu để biết đã qua.
(() => {
  if (window.__TLND_BXD_PORTAL__) return;
  window.__TLND_BXD_PORTAL__ = true;
  const H = (window.__TLND__ = window.__TLND__ || {});

  // Cổng Bộ Y tế, Bộ Nội vụ, Bộ GD&ĐT, Bộ NN&MT, Bộ Công Thương và cổng tỉnh Tuyên Quang, Khánh Hòa, Lâm Đồng, Ninh Bình,
  // Quảng Trị cùng nền iGate: cùng stepper 4 bước, cùng bước nhận kết quả + cam đoan + mã xác nhận.
  const HOSTS = ["dvc.moc.gov.vn", "dichvucongbyt.moh.gov.vn", "dichvucongbnv.moha.gov.vn", "dvc.moet.gov.vn",
    "dichvucongnnmt.mae.gov.vn", "dichvucong-tthc.moit.gov.vn", "dichvucong.tuyenquang.gov.vn",
    "dichvucong.khanhhoa.gov.vn", "dichvucong.lamdong.gov.vn", "dichvucong.ninhbinh.gov.vn",
    "dichvucong.quangtri.gov.vn"];
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const fold = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/đ/gi, "d").replace(/\s+/g, " ").trim().toLowerCase();
  const textOf = (el) => String(el?.textContent || "").replace(/\s+/g, " ").trim();
  const shown = (el) => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
  const byName = (name) => document.querySelector(`[formcontrolname="${CSS.escape(name)}"]`);

  // Các bước của stepper cùng nằm trong DOM, chỉ bước đang mở có aria-expanded="true".
  const openPanel = () => document.querySelector('[id^="cdk-step-content"][aria-expanded="true"]') || document;
  const selectedStep = () => {
    const headers = Array.from(document.querySelectorAll("mat-step-header"));
    return headers.findIndex((h) => h.getAttribute("aria-selected") === "true") + 1;
  };

  // ── Lời cổng báo khi chặn ──
  const MESSAGE_SELECTORS = [".swal2-popup .swal2-title", ".swal2-popup .swal2-html-container", "mat-snack-bar-container",
                             ".ngx-toastr .toast-message", ".toast-message", "mat-error", ".formio-errors .error"];
  const messageNodes = () => MESSAGE_SELECTORS.flatMap((sel) => Array.from(document.querySelectorAll(sel)))
    .filter((el) => shown(el) && textOf(el));

  async function watchMessage(before, ms, done) {
    for (let waited = 0; waited < ms; waited += 150) {
      if (done?.()) return "";
      const fresh = messageNodes().find((el) => !before.has(el)
        && !(fold(textOf(el)).includes("thanh cong") && !fold(textOf(el)).includes("khong thanh cong")));
      if (fresh) return textOf(fresh).slice(0, 200);
      await sleep(150);
    }
    return "";
  }

  function buttonIn(panel, texts) {
    return Array.from(panel.querySelectorAll("button"))
      .find((b) => shown(b) && !b.disabled && texts.some((t) => fold(b.textContent) === t)) || null;
  }

  async function moveNext() {
    const step = selectedStep();
    const button = buttonIn(openPanel(), ["tiep tuc"]);
    if (!button) return { clicked: false, message: "" };
    const before = new Set(messageNodes());
    button.click();
    return { clicked: true, message: await watchMessage(before, 2500, () => selectedStep() !== step) };
  }

  // ── Bước 3: hình thức nhận kết quả ──

  function valueOf(host) {
    if (!host) return "";
    const picked = host.querySelector?.(".mat-select-value-text, .ng-value-label");
    if (picked) return textOf(picked);
    // <select> thường (matNativeControl): giá trị là lựa chọn đang chọn, không phải chữ trong khung.
    const native = host.matches?.("select") ? host : host.querySelector?.("select");
    if (native) return native.value ? textOf(native.selectedOptions?.[0]) || String(native.value) : "";
    const input = host.matches?.("input") ? host : host.querySelector?.("input");
    return String(input?.value || "").trim();
  }

  const overlayOptions = () => Array.from(document.querySelectorAll(".cdk-overlay-container mat-option"));

  // Chọn đúng một lựa chọn của mat-select theo NGUYÊN VĂN. Không dùng engine điền chung: engine coi ô đã đúng khi chữ
  // đang chọn CHỨA / NẰM TRONG chữ cần chọn ("Nhận trực tiếp" ⊂ "Nhận trực tiếp tại nhà qua bưu điện") nên không đổi.
  const sameText = (a, b) => fold(a).replace(/[.\s]+$/, "") === fold(b).replace(/[.\s]+$/, "");
  // Nhãn radio dài (tên cơ quan) mà BE gửi bị cắt → không khớp nguyên văn thì nhận nhãn BẮT ĐẦU bằng chữ BE gửi, chỉ khi
  // đủ dài và duy nhất.
  function matchLabel(items, labelOf, value) {
    const exact = items.find((x) => sameText(labelOf(x), value));
    if (exact) return exact;
    const head = fold(value).replace(/[.\s…]+$/, "");
    const starts = head.length >= 20 ? items.filter((x) => fold(labelOf(x)).startsWith(head)) : [];
    return starts.length === 1 ? starts[0] : null;
  }

  // Cổng Quảng Trị (cấu hình qbhFormOnlineFee kế thừa cổng Quảng Bình cũ): bước 3 tên "Đăng ký nhận kết quả và thanh
  // toán phí, lệ phí", cách nhận là các mat-radio-button ĐỨNG RIÊNG (không mat-radio-group, không formcontrolname; giá
  // trị 0 nhận trực tiếp / 1 bưu chính / 2 trực tuyến) ngay dưới tiêu đề ".s_head" "Hình thức nhận kết quả" → không có ô
  // chọn theo tên thì đọc nhóm radio đầu tiên dưới tiêu đề trùng nhãn nhóm khai trong registry.
  const radioLabel = (b) => textOf(b.querySelector(".mat-radio-label-content, .mdc-label") || b);
  const radioChecked = (b) => b.classList.contains("mat-radio-checked") || b.classList.contains("mat-mdc-radio-checked")
    || !!b.querySelector('input[type="radio"]')?.checked;
  const radioDisabled = (b) => b.classList.contains("mat-radio-disabled")
    || !!b.querySelector('input[type="radio"]')?.disabled;
  const headText = (el) => fold(textOf(el)).replace(/[(*):\s]+$/, "");

  // Nhóm ô đầu tiên (radio / ô tích) ngay dưới tiêu đề .s_head trùng nhãn nhóm, dừng ở tiêu đề kế tiếp.
  function controlsUnder(label, tag) {
    const want = headText({ textContent: label });
    const head = Array.from(openPanel().querySelectorAll(".s_head")).find((el) => shown(el) && headText(el) === want);
    for (let el = head?.nextElementSibling; el && !el.matches(".s_head"); el = el.nextElementSibling) {
      const found = el.matches(tag) ? [el] : Array.from(el.querySelectorAll(tag));
      if (found.length) return found.filter(shown);
    }
    return [];
  }
  const radiosOf = (group) => controlsUnder(group?.label || "Hình thức nhận kết quả", "mat-radio-button");

  // Quảng Trị: "Đăng ký nhận thông báo về việc giải quyết hồ sơ" = ba mat-checkbox SMS / Zalo / Gmail (rcSendSMS,
  // rcReceiveZalo, rcReceiveGmail) dưới tiêu đề .s_head — nhóm khai multi trong registry, bấm là tích / bỏ tích.
  const checksOf = (group) => controlsUnder(group?.label || "", "mat-checkbox");
  const checkLabel = (b) => textOf(b.querySelector(".mat-checkbox-label, .mdc-label") || b);
  const checkTicked = (b) => b.classList.contains("mat-checkbox-checked")
    || b.classList.contains("mat-mdc-checkbox-checked") || !!b.querySelector('input[type="checkbox"]')?.checked;

  function readChecks(group) {
    const boxes = checksOf(group);
    if (!boxes.length) return null;
    const values = boxes.filter(checkTicked).map(checkLabel).filter(Boolean);
    const options = [...new Set(boxes.filter((b) => !b.classList.contains("mat-checkbox-disabled"))
      .map(checkLabel).filter(Boolean))];
    return { name: group.name, present: true, multi: true, value: values.join("; "), values, options,
             fixed: !options.length, place: "" };
  }

  async function toggleCheck(group, value) {
    const hit = matchLabel(checksOf(group), checkLabel, value);
    if (!hit) return false;
    const was = checkTicked(hit);
    (hit.querySelector("label") || hit).click();
    for (let waited = 0; waited < 1500; waited += 150) {
      await sleep(150);
      const now = matchLabel(checksOf(group), checkLabel, value);
      if (now && checkTicked(now) !== was) return true;
    }
    return false;
  }

  function readRadios(group) {
    const radios = radiosOf(group);
    if (!radios.length) return null;
    const picked = radios.find(radioChecked);
    const options = [...new Set(radios.filter((b) => !radioDisabled(b)).map(radioLabel).filter(Boolean))];
    return { name: group.name, present: true, radio: true, value: picked ? radioLabel(picked) : "", options,
             fixed: !options.length, place: "" };
  }

  // Bấm nhãn như người dùng (cổng chạy onRadioFeePaymentChange, hiện ô địa chỉ khi chọn bưu chính); cổng vẽ lại radio
  // theo selectedLevel → tìm lại theo nhãn rồi mới kiểm.
  async function pickRadio(group, value) {
    const hit = matchLabel(radiosOf(group), radioLabel, value);
    if (!hit) return false;
    if (radioChecked(hit)) return true;
    (hit.querySelector("label") || hit).click();
    for (let waited = 0; waited < 1500; waited += 150) {
      await sleep(150);
      const now = matchLabel(radiosOf(group), radioLabel, value);
      if (now && radioChecked(now)) return true;
    }
    const again = matchLabel(radiosOf(group), radioLabel, value);
    again?.querySelector('input[type="radio"]')?.click();
    await sleep(300);
    const now = matchLabel(radiosOf(group), radioLabel, value);
    return !!now && radioChecked(now);
  }

  // Đổi lựa chọn là cổng VẼ LẠI ô chọn (phần tử cũ bị gỡ khỏi trang, vẫn mang giá trị cũ) → bấm xong tìm lại ô theo
  // tên rồi mới kiểm.
  const selectOf = (name) => {
    const host = byName(name);
    return host && (host.matches("mat-select") ? host : host.querySelector("mat-select"));
  };

  async function pickMatOption(name, value) {
    const select = selectOf(name);
    if (!select) return false;
    if (sameText(valueOf(select), value)) return true;
    const trigger = select.querySelector(".mat-select-trigger") || select;
    trigger.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
    trigger.click();
    for (let waited = 0; waited < 2500 && !overlayOptions().length; waited += 100) await sleep(100);
    const hit = overlayOptions().find((o) => sameText(textOf(o), value));
    if (!hit) {
      document.querySelector(".cdk-overlay-backdrop")?.click();
      return false;
    }
    hit.click();
    for (let waited = 0; waited < 1500; waited += 150) {
      await sleep(150);
      if (!overlayOptions().length && sameText(valueOf(selectOf(name)), value)) return true;
    }
    return sameText(valueOf(selectOf(name)), value);
  }

  async function matOptions(select) {
    const trigger = select.querySelector(".mat-select-trigger") || select;
    trigger.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
    trigger.click();
    for (let waited = 0; waited < 2500 && !overlayOptions().length; waited += 100) await sleep(100);
    const options = [...new Set(overlayOptions().map(textOf).filter(Boolean))];
    document.querySelector(".cdk-overlay-backdrop")?.click();
    for (let waited = 0; waited < 1200 && overlayOptions().length; waited += 100) await sleep(100);
    return options;
  }

  async function readGroup(group) {
    const host = byName(group.name);
    if (!host || !shown(host)) {
      return (group.multi ? readChecks(group) : readRadios(group)) || { name: group.name, present: false };
    }
    const select = host.matches("mat-select") ? host : host.querySelector("mat-select");
    const place = group.place ? valueOf(byName(group.place)) : "";
    if (!select) return { name: group.name, present: true, value: valueOf(host), fixed: true, place };
    const locked = select.classList.contains("mat-select-disabled") || select.getAttribute("aria-disabled") === "true";
    const options = locked ? [] : await matOptions(select);
    return { name: group.name, present: true, value: valueOf(select), options, fixed: locked || !options.length, place };
  }

  async function readGroups(groups) {
    const out = [];
    for (const group of groups || []) out.push(await readGroup(group));
    return out;
  }

  const REQUIRED_MARK = ".mat-form-field-required-marker, .mat-placeholder-required, [required]";
  // Nhãn của ô: mat-label / label trong khung; không có thì dòng chữ đứng ngay trên khung (cổng Quảng Trị: dòng
  // "Chọn hình thức thanh toán(*)" là phần tử riêng phía trên ô chọn, dấu * nằm ở đó chứ không trong khung ô).
  function fieldLabel(box) {
    const own = textOf(box.querySelector("mat-label, label"));
    if (own) return own;
    for (let el = box, i = 0; el && i < 3; el = el.parentElement, i++) {
      const prev = el.previousElementSibling;
      const text = prev && shown(prev) ? textOf(prev) : "";
      if (text && text.length <= 120) return text;
    }
    return "";
  }
  const cleanLabel = (label) => label.replace(/\(\s*\*\s*\)|\*/g, "").trim();
  // Khung ô cần soát: mat-form-field, cộng ô chọn đứng ngoài mat-form-field.
  const fieldBoxes = () => openPanel().querySelectorAll("mat-form-field, mat-select:not(mat-form-field mat-select)");
  // Ô bắt buộc còn trống ở bước đang mở (vd địa chỉ nhận khi chọn bưu chính) — trừ mã xác nhận (nhắc lúc nộp) và
  // chính các ô chọn cách nhận. Khoá "nhãn" để so trước / sau một lần đổi.
  // all: lấy MỌI ô trống, cả ô không bắt buộc / đang khoá (cổng Quảng Trị chọn bưu chính hiện Tên, Số điện thoại, Email,
  // Tỉnh/TP, Phường/xã — khoá tới khi chọn tỉnh —, Địa chỉ chi tiết; chỉ Tỉnh/TP có dấu *) → ô bắt buộc ghi "(bắt buộc)".
  function missingFields(groups, all = false) {
    const skip = new Set((groups || []).map((g) => g.name));
    const out = new Map();
    for (const box of fieldBoxes()) {
      const rawLabel = fieldLabel(box);
      const required = !!box.querySelector(REQUIRED_MARK) || box.matches("[required]") || rawLabel.includes("*");
      if (!shown(box) || (!required && !all) || valueOf(box)) continue;
      const control = box.querySelector("[formcontrolname]");
      const name = control?.getAttribute("formcontrolname") || "";
      if (name === "captcha" || skip.has(name)) continue;
      const input = box.querySelector("input");
      if (!all && input && (input.disabled || input.readOnly)) continue;
      // Ô chọn đang khoá (cổng tự đặt, công dân không đổi được) không tính là thiếu.
      if (!all && (box.matches(".mat-select-disabled") || box.querySelector(".mat-select-disabled, select:disabled"))) continue;
      const label = cleanLabel(rawLabel);
      if (label) out.set(`${name}|${label}`, all && required ? `${label} (bắt buộc)` : label);
    }
    return out;
  }

  async function setGroup(msg) {
    let ok = false;
    const group = (msg.groups || []).find((g) => g?.name === msg.name) || { name: msg.name };
    const host = byName(msg.name);
    const select = !!host && shown(host);
    // Bản radio / ô tích (Quảng Trị): báo đủ mọi ô vừa hiện ra để công dân tự điền, không chỉ ô có dấu *.
    const before = missingFields(msg.groups, !select);
    try {
      if (select) ok = await pickMatOption(msg.name, msg.value);
      else if (group.multi) ok = await toggleCheck(group, msg.value); // ô tích nhận thông báo (Quảng Trị)
      else ok = await pickRadio(group, msg.value); // radio đứng riêng (Quảng Trị)
      await sleep(900); // ô địa chỉ / người nhận hiện ra sau khi đổi
    } catch (e) {
      console.warn("[TLND] đổi hình thức nhận kết quả lỗi:", e);
    }
    const fresh = [...missingFields(msg.groups, !select)].filter(([key]) => !before.has(key)).map(([, label]) => label);
    return { ok, groups: await readGroups(msg.groups), missing: [...new Set(fresh)] };
  }

  // ── Nộp hồ sơ ──

  // Cổng gọi máy chủ lưu hồ sơ rồi mới sang bước "Nộp hồ sơ thành công" — lúc chậm mất hơn chục giây.
  const SUBMIT_WATCH_MS = 15000;
  // Bấm nộp mà form còn ô sai: Angular tô đỏ các ô đó (không có popup / thông báo) → đọc nhãn để báo công dân.
  function invalidFields() {
    const out = new Set();
    for (const box of fieldBoxes()) {
      if (!shown(box) || !box.matches(".mat-form-field-invalid, .mat-mdc-form-field-invalid, .ng-invalid.ng-touched")
          || box.querySelector('[formcontrolname="captcha"]')) continue;
      const label = cleanLabel(fieldLabel(box));
      if (label) out.add(label.slice(0, 60));
    }
    return [...out].slice(0, 6);
  }

  async function submit() {
    const panel = openPanel();
    const missing = [];
    // Cổng Quảng Trị có ô "Đăng ký nhận thông báo qua SMS / Zalo / Gmail" TRƯỚC ô cam đoan, khung của chúng CŨNG mang
    // class chkAgree → tìm ô cam đoan theo chữ trước, rồi mới theo khung chkAgree / chkAgreeNew (giao diện mới).
    const boxes = Array.from(panel.querySelectorAll("mat-checkbox"));
    const agree = boxes.find((b) => /toi chac chan|cam doan/.test(fold(textOf(b))))
      || panel.querySelector(".chkAgree mat-checkbox, .chkAgreeNew mat-checkbox") || boxes[0];
    // Bản radio (Quảng Trị) mở bước 3 khi CHƯA chọn cách nhận nào → nhắc chọn trước khi nộp; chọn bưu chính mà còn
    // trống ô bắt buộc (Tỉnh/TP) → nhắc điền.
    const radios = radiosOf({ label: "Hình thức nhận kết quả" });
    if (radios.length && !radios.some(radioChecked)) missing.push("nhanKetQua");
    const fields = radios.length ? [...new Set(missingFields([]).values())] : [];
    if (fields.length) missing.push("oTrong");
    const ticked = !!(agree?.classList.contains("mat-checkbox-checked") || agree?.querySelector("input")?.checked);
    if (agree && !ticked) missing.push("camDoan");
    const captcha = panel.querySelector('input[formcontrolname="captcha"]');
    if (captcha && !String(captcha.value || "").trim()) missing.push("captcha");
    if (missing.length) return { clicked: false, missing, fields };
    const button = Array.from(panel.querySelectorAll('button[form="captchaForm"]')).find((b) => shown(b) && !b.disabled)
      || buttonIn(panel, ["nop ho so"]);
    if (!button) return { clicked: false, missing: [], message: "Không thấy nút Nộp hồ sơ trên trang" };
    const step = selectedStep();
    const before = new Set(messageNodes());
    button.click();
    // Panel "Nộp hồ sơ thành công" có sẵn trong DOM từ đầu → chỉ tin khi stepper thật sự sang bước sau.
    const message = await watchMessage(before, SUBMIT_WATCH_MS, () => selectedStep() > step);
    const moved = selectedStep() > step;
    // Trang vẫn đứng ở bước nộp: báo moved=false + các ô cổng đang tô đỏ để BE nói "cổng chưa nhận", không im lặng
    // như khi đã nộp xong.
    return { clicked: true, missing: [], message: moved ? "" : message, moved, invalid: moved ? [] : invalidFields() };
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    const action = String(msg?.action || "");
    if (!action.startsWith("bxd") || !HOSTS.includes(location.hostname) || !selectedStep()) return;
    const run = {
      bxdMove: moveNext,
      bxdResultScan: async () => ({ groups: await readGroups(msg.groups), missing: [] }),
      bxdResultSet: () => setGroup(msg),
      bxdSubmit: submit,
    }[action];
    if (!run) return;
    run().then(sendResponse).catch((e) => sendResponse({ clicked: false, error: String(e?.message || e) }));
    return true;
  });
})();
