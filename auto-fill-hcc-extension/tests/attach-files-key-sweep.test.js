const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const background = fs.readFileSync(path.join(root, "background.js"), "utf8");
const popup = fs.readFileSync(path.join(root, "popup.js"), "utf8");

function sliceFunction(source, header) {
  const start = source.indexOf(header);
  assert.ok(start >= 0, `Thiếu ${header}`);
  let depth = 0;
  for (let i = source.indexOf("{", start); i < source.length; i += 1) {
    if (source[i] === "{") depth += 1;
    if (source[i] === "}" && --depth === 0) return source.slice(start, i + 1);
  }
  throw new Error(`Không cắt được ${header}`);
}

(async () => {
  // Khoá tệp tạm >10 phút bị dọn; khoá mới (đang được content đọc) và khoá khác giữ nguyên.
  const now = Date.now();
  const store = {
    [`__af_attach_files_${now - 60 * 60 * 1000}`]: { files: [] },
    [`__af_attach_files_${now - 30 * 1000}`]: { files: [] },
    autofill_split_attach_files: { runId: "x" },
  };
  for (const withGetKeys of [true, false]) {
    const data = { ...store };
    const chrome = {
      storage: {
        local: {
          ...(withGetKeys ? { getKeys: async () => Object.keys(data) } : {}),
          get: async () => ({ ...data }),
          remove: async (keys) => { for (const key of [].concat(keys)) delete data[key]; },
        },
      },
    };
    const sweep = new Function(
      "chrome",
      `const ATTACH_FILES_KEY_PREFIX = "__af_attach_files_";
       const ATTACH_FILES_KEY_MAX_AGE_MS = 10 * 60 * 1000;
       ${sliceFunction(background, "async function sweepStaleAttachFileKeys")}
       return sweepStaleAttachFileKeys;`,
    )(chrome);
    assert.equal(await sweep(), 1);
    assert.deepEqual(Object.keys(data).sort(), [`__af_attach_files_${now - 30 * 1000}`, "autofill_split_attach_files"].sort());
  }

  // Dọn lúc mở Chrome/cập nhật và trước mỗi lần popup ghi tệp lớn vào storage.
  assert.match(background, /onStartup\.addListener\(\(\) => \{ void sweepStaleAttachFileKeys\(\); \}\)/);
  assert.match(background, /onInstalled\.addListener\(\(\) => \{ void sweepStaleAttachFileKeys\(\); \}\)/);
  assert.match(background, /msg\?\.action === "sweepStaleAttachFileKeys"/);
  assert.equal(popup.match(/sendToBackground\(\{ action: "sweepStaleAttachFileKeys" \}\)/g)?.length, 3);

  // Lỗi ghi storage của background mang theo lý do gốc để popup nhận ra đĩa đầy.
  assert.match(background, /Không lưu được hàng đợi tách hồ sơ tuần tự: \$\{lastStorageWriteError\}/);

  // Câu lỗi cho cán bộ: tiếng Việt, không lộ chuỗi kỹ thuật.
  const friendly = new Function(
    "console",
    `${sliceFunction(popup, "function friendlySplitQueueError")} return friendlySplitQueueError;`,
  )({ warn() {} });
  const diskFull = friendly("Không lưu được hàng đợi tách hồ sơ tuần tự: IO error: .../000123.log: FILE_ERROR_NO_SPACE (ChromeMethodBFE: 3::WritableFileAppend::8)");
  assert.match(diskFull, /Ổ đĩa máy tính đã đầy/);
  assert.doesNotMatch(diskFull, /FILE_ERROR|IO error/);
  const other = friendly("The message port closed before a response was received.");
  assert.match(other, /tải lại trang \(F5\)/);
  assert.doesNotMatch(other, /message port/);
  assert.match(popup, /return \{ error: friendlySplitQueueError\(queueRes\.error\) \};/);

  console.log("attach-files-key-sweep: ok");
})().catch((e) => { console.error(e); process.exit(1); });
