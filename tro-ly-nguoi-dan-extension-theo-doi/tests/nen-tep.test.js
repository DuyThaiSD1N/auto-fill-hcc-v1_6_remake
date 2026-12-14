// lib/nenTep.js — nén giấy tờ trước khi gửi (bản dùng chung 2 extension + 2 trang điện thoại của BE).
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { Blob } = require("node:buffer");
const PDFLib = require("../vendor/pdf-lib.min.js");

const KB = 1000, MB = 1024 * 1024;
const jpegBytes = (size) => { const b = new Uint8Array(size); b.set([0xff, 0xd8, 0xff]); return b; };

// Canvas giả: kích thước tệp mã hóa = chatLuong × heSo — đủ để kiểm phép dò chất lượng theo dung lượng.
const state = { heSo: 400 * KB, dims: { width: 3000, height: 4000 }, decodeFails: false, chatLuong: [] };
class FakeCanvas {
  constructor(width, height) { this.width = width; this.height = height; }
  getContext() {
    const c = this;
    return {
      fillRect() {}, drawImage() {}, putImageData() {},
      getImageData: (x, y, w, h) => ({ width: w, height: h, data: new Uint8ClampedArray(w * h * 4).fill(255) }),
      set fillStyle(_) {}, set imageSmoothingQuality(_) {}, canvas: c,
    };
  }
  async convertToBlob({ quality }) {
    state.chatLuong.push(quality);
    return new Blob([jpegBytes(Math.round(quality * state.heSo))], { type: "image/jpeg" });
  }
}
const context = {
  window: { PDFLib }, Blob, Uint8Array, Uint8ClampedArray, Uint32Array, Int32Array, Array, Math, Promise, Error, Number,
  Object, String, RegExp, Set,
  OffscreenCanvas: FakeCanvas,
  createImageBitmap: async () => {
    if (state.decodeFails) throw new Error("hỏng");
    return { ...state.dims, close() {} };
  },
};
vm.createContext(context);
vm.runInContext(`${fs.readFileSync(path.join(__dirname, "..", "lib", "nenTep.js"), "utf8")}\nglobalThis.NenTep = NenTep;`, context);
const { NenTep } = context;
const anh = (size, type = "image/jpeg") => new Blob([jpegBytes(size)], { type });

async function pdfWithImage({ width, height, size, extra = "" }) {
  const doc = await PDFLib.PDFDocument.create();
  doc.addPage([595, 842]);
  const dict = doc.context.obj({ Type: "XObject", Subtype: "Image", Width: width, Height: height,
    ColorSpace: "DeviceRGB", BitsPerComponent: 8, Filter: "DCTDecode" });
  doc.context.register(PDFLib.PDFRawStream.of(dict, jpegBytes(size)));
  const bytes = await doc.save();
  return new Blob([bytes, extra], { type: "application/pdf" });
}
async function anhTrongPdf(blob) {
  const doc = await PDFLib.PDFDocument.load(new Uint8Array(await blob.arrayBuffer()));
  return doc.context.enumerateIndirectObjects()
    .filter(([, o]) => o instanceof PDFLib.PDFRawStream && o.dict.lookup(PDFLib.PDFName.of("Subtype")) === PDFLib.PDFName.of("Image"))
    .map(([, o]) => ({ width: o.dict.lookup(PDFLib.PDFName.of("Width")).asNumber(), bytes: o.contents.length }));
}

(async () => {
  // JPEG đã nhỏ (≤ 300 KB, cạnh ≤ 2000) → gửi nguyên, không mã hóa lại.
  state.dims = { width: 1500, height: 2000 }; state.chatLuong = [];
  const nho = anh(250 * KB);
  assert.equal(await NenTep.forUpload(nho), nho);
  assert.equal(state.chatLuong.length, 0);

  // Ảnh lớn → dò chất lượng cao nhất mà ≤ 300 KB, không dưới sàn 0,55.
  state.dims = { width: 3000, height: 4000 }; state.heSo = 400 * KB; state.chatLuong = [];
  const lon = await NenTep.forUpload(anh(3 * MB));
  assert.equal(lon.type, "image/jpeg");
  assert.ok(lon.size <= 300 * KB, `phải ≤ 300 KB, được ${lon.size}`);
  assert.ok(lon.size > 260 * KB, "dò sát mục tiêu, không nén thừa");
  assert.ok(Math.min(...state.chatLuong) >= 0.55);

  // Mục tiêu không đạt ngay cả ở sàn → lấy bản ở sàn, không hạ thêm (giữ chữ nhỏ/dấu đỏ).
  state.heSo = 1000 * KB; state.chatLuong = [];
  const san = await NenTep.forUpload(anh(3 * MB));
  assert.equal(san.size, Math.round(0.55 * 1000 * KB));
  assert.ok(Math.min(...state.chatLuong) >= 0.55);

  // Nén ra không nhỏ hơn gốc / giải mã hỏng → bản gốc.
  state.heSo = 10 * MB;
  const goc = anh(2 * MB, "image/png");
  assert.equal(await NenTep.forUpload(goc), goc);
  state.decodeFails = true; state.heSo = 400 * KB;
  const hong = anh(3 * MB);
  assert.equal(await NenTep.forUpload(hong), hong);
  state.decodeFails = false;

  // PDF: thay ảnh quét lớn bên trong; PDF nhỏ và PDF có chữ ký số giữ nguyên từng byte.
  state.dims = { width: 3400, height: 4400 }; state.heSo = 400 * KB;
  const pdf = await pdfWithImage({ width: 3400, height: 4400, size: 2 * MB });
  const pdfNen = await NenTep.forUpload(pdf);
  assert.ok(pdfNen.size < pdf.size);
  const [img] = await anhTrongPdf(pdfNen);
  assert.ok(img.width <= 2000 && img.bytes <= 300 * KB);
  const pdfNho = await pdfWithImage({ width: 1000, height: 1400, size: 200 * KB });
  assert.equal(await NenTep.forUpload(pdfNho), pdfNho);
  const kySo = await pdfWithImage({ width: 3400, height: 4400, size: 2 * MB, extra: "\n<< /Type /Sig /ByteRange [0 10 20 30] >>\n" });
  assert.equal(await NenTep.forUpload(kySo), kySo, "PDF ký số không được ghi lại");

  // Tên tệp theo định dạng sau nén.
  const jpg = anh(10);
  assert.equal(NenTep.tenTep("CCCD.png", jpg), "CCCD.jpg");
  assert.equal(NenTep.tenTep("mat-truoc.HEIC", jpg), "mat-truoc.jpg");
  assert.equal(NenTep.tenTep("anh.JPG", jpg), "anh.JPG");
  assert.equal(NenTep.tenTep("", jpg), "anh.jpg");
  assert.equal(NenTep.tenTep("ho-so.pdf", new Blob(["%PDF"], { type: "application/pdf" })), "ho-so.pdf");

  // Cấu hình máy chủ gửi: chỉ nhận số hợp lệ, khóa lạ bỏ qua.
  const cfg = NenTep.cauHinh({ mucTieu: 250000, lamPhang: "x", khongCo: 1 });
  assert.equal(cfg.mucTieu, 250000); assert.equal(cfg.lamPhang, 0); assert.equal(cfg.khongCo, undefined);
  NenTep.cauHinh({ mucTieu: 300000 });

  // Một bản dùng chung: 2 extension + trang điện thoại BE phải giống hệt từng byte.
  const ban = fs.readFileSync(path.join(__dirname, "..", "lib", "nenTep.js"));
  for (const p of ["../../auto-fill-hcc-extension/lib/nenTep.js", "../../tro-ly-nguoi-dan-extension/lib/nenTep.js",
    "../../auto-fill-hcc-backend/app/upload_session/static/nen-tep.js"]) {
    const f = path.join(__dirname, p);
    if (fs.existsSync(f)) assert.ok(fs.readFileSync(f).equals(ban), `${p} lệch bản dùng chung`);
  }
  console.log("nen-tep: ok");
})().catch((e) => { console.error(e); process.exit(1); });
