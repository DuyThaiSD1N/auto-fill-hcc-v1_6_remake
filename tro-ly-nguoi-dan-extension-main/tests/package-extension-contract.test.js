// Gói phát hành phải có MỌI tệp gốc mà extension mở lúc chạy: danh sách cứng trong package-extension.sh từng bỏ sót
// companion.html (khung hồ sơ phụ khi đính đa tab → tab phụ hiện trang lỗi "Tệp này có thể đã bị di chuyển…"),
// preview.html, authorization-letter.html, uy-quyen-linh-luong.html.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const script = fs.readFileSync(path.join(root, "package-extension.sh"), "utf8");

test("đóng gói lấy mọi tệp gốc git đang theo dõi, không liệt kê tay", () => {
  assert.match(script, /done < <\(git ls-files\)/);
  assert.match(script, /\*\/\*\|\.gitignore\|build-zip\.sh\|package-extension\.sh\) continue ;;/);
  assert.doesNotMatch(script, /ROOT_FILES=\(\n\s+manifest\.json/);
});

test("kiểm trên gói đã dựng: tệp manifest nhắc tới + trang .html mà code gọi tới phải có trong gói", () => {
  assert.match(script, /raise SystemExit\("Gói thiếu tệp đang được dùng: "/);
  assert.match(script, /for js in stage\.rglob\("\*\.js"\):/);
});

test("các trang gốc mà code mở lúc chạy đều được git theo dõi (mới vào được gói)", () => {
  for (const page of ["companion.html", "companion.js", "preview.html", "preview.js", "authorization-letter.html",
    "authorization-letter.js", "uy-quyen-linh-luong.html", "sidebar.html", "offscreen.html", "permission.html"]) {
    assert.ok(fs.existsSync(path.join(root, page)), page);
  }
});
