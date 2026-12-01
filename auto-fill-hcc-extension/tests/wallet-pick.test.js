// Nguồn "Cổng DVC": lấy giấy tờ trong Ví cá nhân (giấy đã ký số lên đầu) (cổng Bộ Tư pháp), đính bằng nút "Chọn" của ví.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const strip = (src) => src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const read = (file) => strip(fs.readFileSync(path.join(root, file), "utf8"));
const popup = read("popup.js");
const content = read("content.js");

test("quyền tải tệp ví nằm trong phạm vi content_scripts sẵn có (không bắt duyệt lại)", () => {
  const manifest = JSON.parse(fs.readFileSync(path.join(root, "manifest.json"), "utf8"));
  assert.ok(manifest.host_permissions.includes("https://apidvc.moj.gov.vn/*"));
  assert.ok(manifest.content_scripts[0].matches.includes("https://*.gov.vn/*"));
});

test("khối nghe danh sách ví giống hệt bản handfree (cùng cờ, cùng sự kiện)", (t) => {
  const sibling = path.join(root, "..", "tro-ly-nguoi-dan-extension", "content", "moj-upload-watch-main.js");
  if (!fs.existsSync(sibling)) return t.skip("thiếu repo handfree bên cạnh");
  const block = (src) => src.slice(src.indexOf("(() => {"), src.indexOf("})();") + 5);
  assert.strictEqual(block(fs.readFileSync(path.join(root, "content/moj-upload-watch-main.js"), "utf8")),
    block(fs.readFileSync(sibling, "utf8")));
});

test("content: đọc danh sách ví + bấm Chọn khi kế hoạch có walletPick", () => {
  assert.match(content, /msg\?\.action === "listWalletDocuments"/);
  assert.match(content, /if \(planItem\.walletPick\) \{[\s\S]*?pickExistingWalletDocument\(dialog, planItem\.walletPick\)/);
  assert.match(content, /wallet-file-not-persisted/);
});

test("popup: nút chỉ hiện khi thủ tục có walletReuse và tài khoản bật cài đặt", () => {
  assert.match(popup, /currentConfig\(\)\?\.walletReuse && walletReuseSetting/);
  assert.match(popup, /reuseWalletDocuments === true/);
  assert.match(popup, /inTab\.sort\(\(a, b\) => Number\(b\.signed\) - Number\(a\.signed\)\)/);
  assert.match(popup, /inTab\.slice\(0, WALLET_SHOW_LIMIT\)/);
});

test("popup: gửi walletFiles theo vị trí tệp để BE gắn walletPick", () => {
  assert.match(popup, /options\.walletFiles = walletFiles/);
  assert.match(popup, /fromWallet: it\.fromWallet \|\| null/);
});
