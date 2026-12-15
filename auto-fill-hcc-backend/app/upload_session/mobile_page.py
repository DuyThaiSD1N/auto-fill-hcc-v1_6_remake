"""Trang điện thoại chụp/chọn ảnh giấy tờ — HTML/JS vanilla inline. Không build, không dependency.

ĐƠN GIẢN, KHÔNG phân loại. Luồng: chụp/chọn ảnh → gom vào DANH SÁCH CHỜ (xem lại, xoá được)
→ bấm "Gửi" mới tải lên phiên. Camera dùng <input capture="environment"> (mở app camera native,
chạy cả HTTP; không cần getUserMedia/HTTPS). Ảnh nén canvas ~2000px trước khi gửi (mạng 4G yếu).
"""


# DPI khai cho trang PDF gộp từ ảnh scan. Vintern đọc chuẩn nhất quanh 200 DPI (250/300 đọc
# SAI SỐ) — khai đúng con số này để dịch vụ OCR render lại gần 1:1 pixel gốc, không phóng to.
PDF_DPI = 200


def render_mobile_page(sid: str) -> str:
    # {sid} nhúng thẳng; API cùng origin nên fetch dùng đường dẫn tương đối.
    from app.config import settings

    # Bộ quét CHÍNH = scanic hosted khi bật cờ + có base; ngược lại scanner local (fallback).
    # Gốc dự phòng đứng sau gốc chính; trang thử lần lượt từng gốc rồi mới về scanner local.
    scanic_bases = list(dict.fromkeys(
        b.rstrip("/") for b in (settings.scanic_base_url, settings.scanic_base_url_fallback) if b))
    scanic_on = "true" if (settings.scanic_enabled and settings.scanic_base_url) else "false"
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0">
<title>Tải ảnh giấy tờ</title>
<style>
  /* Cùng bộ nhận diện với trang điện thoại của Trợ lý (xanh dương chủ đạo, header gradient lượn sóng, thẻ trắng bo
     tròn, nút chính gradient) — một phường dùng cả hai kênh thì công dân thấy cùng một kiểu trang. */
  :root {{ --teal:#2461ad; --teal-d:#1d4f8f; --ink:#24231f; --muted:#56584d; --line:#e7e7e4;
    --page:#e3ebf1; --soft:#f4f5f4; --grad:linear-gradient(90deg,#235caa,#2da6d5);
    --shadow:0 4px 15px rgba(0,0,0,.06); }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;
    background:var(--page); color:var(--ink); }}
  button {{ font-family:inherit; }}
  .hd {{ padding:18px 16px 30px; color:#fff; font-size:16px; line-height:24px; font-weight:700;
    background:linear-gradient(180deg,#2460ac 0%,#2a8cc6 62%,#31bfe4 100%);
    -webkit-mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 100' preserveAspectRatio='none'%3E%3Cpath d='M0 0H400V86C330 100 250 74 170 84S40 100 0 90Z'/%3E%3C/svg%3E") 0 0/100% 100% no-repeat;
    mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 100' preserveAspectRatio='none'%3E%3Cpath d='M0 0H400V86C330 100 250 74 170 84S40 100 0 90Z'/%3E%3C/svg%3E") 0 0/100% 100% no-repeat; }}
  .hd .u {{ font-size:11px; line-height:16px; font-weight:500; opacity:.9; }}
  .bd {{ padding:4px 16px 20px; display:flex; flex-direction:column; gap:12px; }}
  .voice {{ display:flex; gap:8px; align-items:flex-start; background:#fff; border-radius:4px 16px 16px 4px;
    padding:10px 12px; font-size:14px; line-height:22px; color:var(--ink); }}
  .row2 {{ display:flex; gap:8px; }}
  .row2 .btn {{ flex:1; }}
  .count {{ text-align:center; font-size:13px; font-weight:600; color:var(--ink); }}
  .staged {{ display:grid; grid-template-columns:repeat(3,1fr); gap:8px; }}
  .cell {{ position:relative; }}
  .cell img {{ width:100%; aspect-ratio:1; object-fit:cover; border-radius:12px; border:0; box-shadow:var(--shadow); }}
  .cell .pdf {{ width:100%; aspect-ratio:1; border-radius:12px; border:0; box-shadow:var(--shadow); background:#fff;
    display:flex; flex-direction:column; align-items:center; justify-content:center; gap:4px; padding:4px; }}
  .cell .pdf-ic {{ font-size:19px; font-weight:800; color:#c0392b; }}
  .cell .pdf-nm {{ font-size:9px; color:var(--muted); text-align:center; line-height:1.2; word-break:break-all;
    max-height:2.4em; overflow:hidden; }}
  .cell .x {{ position:absolute; top:-7px; right:-7px; width:23px; height:23px; border-radius:50%;
    border:2px solid #fff; background:#c0181f; color:#fff; font-size:14px; line-height:19px; padding:0;
    box-shadow:0 1px 4px rgba(0,0,0,.35); }}
  .btn {{ width:100%; min-height:48px; border:0; border-radius:999px; padding:12px 16px; font-weight:500; font-size:15px;
    background:var(--grad); color:#fff; box-shadow:0 7px 18px rgba(36,97,173,.22); }}
  .btn.alt {{ background:#fff; color:#1c1c17; box-shadow:var(--shadow); }}
  .btn.send {{ background:var(--grad); font-size:16px; }}
  .btn:disabled {{ opacity:.45; box-shadow:none; }}
  /* Trạng thái gửi của từng tài liệu trong khay (chờ / % đang gửi / lỗi) */
  .cell .st {{ position:absolute; left:4px; right:4px; bottom:4px; background:rgba(36,97,173,.9); color:#fff;
    font-size:11px; font-weight:700; text-align:center; border-radius:6px; padding:2px 0; }}
  .cell .st.err {{ background:rgba(192,24,31,.9); }}
  #stat {{ font-size:12px; color:var(--muted); text-align:center; min-height:16px; }}
  /* ── Overlay Scan (camera sống, khử nền) — chụp thủ công + xem lại + gộp 1 PDF ── */
  .scan {{ position:fixed; inset:0; z-index:50; background:#000; display:none; flex-direction:column; }}
  .scan.on {{ display:flex; }}
  .scan-stage {{ position:relative; flex:1; overflow:hidden; }}
  .scan-stage video {{ width:100%; height:100%; object-fit:cover; }}
  .scan-stage canvas {{ position:absolute; inset:0; width:100%; height:100%; }}
  .scan-hint {{ position:absolute; top:14px; left:50%; transform:translateX(-50%); max-width:92%;
    background:rgba(0,0,0,.6); color:#fff; padding:8px 15px; border-radius:20px; font-size:13px;
    font-weight:600; text-align:center; }}
  /* Dải ảnh đã chụp trong phiên (đáy khung camera) */
  .scan-thumbs {{ position:absolute; left:0; right:0; bottom:8px; display:flex; gap:6px;
    padding:0 10px; overflow-x:auto; }}
  .scan-thumbs .th {{ position:relative; flex:0 0 auto; }}
  .scan-thumbs img {{ height:54px; width:44px; object-fit:cover; border-radius:6px; border:2px solid #fff; }}
  .scan-thumbs .del {{ position:absolute; top:-6px; right:-6px; width:20px; height:20px; border-radius:50%;
    border:2px solid #fff; background:#c0181f; color:#fff; font-size:12px; line-height:15px; padding:0; }}
  /* Màn xem lại ảnh vừa chụp (đông cứng trên khung camera) */
  .scan-preview {{ position:absolute; inset:0; background:#000; display:none; flex-direction:column; }}
  .scan-preview.on {{ display:flex; }}
  .scan-preview img {{ flex:1; width:100%; min-height:0; object-fit:contain; }}
  .scan-prev-bar {{ display:flex; gap:10px; padding:12px; }}
  .scan-prev-bar button {{ flex:1; border:0; border-radius:999px; padding:14px; font-weight:600; font-size:15px; }}
  .scan-prev-bar .retake {{ background:#33383f; color:#fff; }}
  .scan-prev-bar .use {{ background:var(--grad); color:#fff; }}
  /* 2 bộ nút: vừa-chụp (cap-bar) vs xem ảnh đã chụp (view-bar) — đổi theo class .view */
  .scan-preview .view-bar {{ display:none; }}
  .scan-preview.view .cap-bar {{ display:none; }}
  .scan-preview.view .view-bar {{ display:flex; }}
  .scan-thumbs img {{ cursor:pointer; }}
  /* Thanh điều khiển chụp */
  .scan-bar {{ display:flex; gap:10px; align-items:center; padding:12px; background:#0b0b0b; }}
  .scan-bar .cnt {{ flex:0 0 auto; min-width:64px; color:#fff; font-size:12.5px; font-weight:700; }}
  .scan-bar button {{ flex:1; border:0; border-radius:999px; padding:14px; font-weight:600; font-size:15px; }}
  .scan-bar button:disabled {{ opacity:.5; }}
  .scan-bar .shot {{ background:var(--grad); color:#fff; }}
  .scan-bar .done {{ background:#fff; color:#1c1c17; }}
</style>
<script src="/static/nen-tep.js"></script>
</head>
<body>
<div class="hd">Tải ảnh giấy tờ<div class="u">Phiên {sid[:8]}…</div></div>
<div class="bd">
  <div class="voice">📷 <span>Bà con chụp/chọn nhiều ảnh hoặc chọn tệp PDF, xem lại cho đủ rồi bấm <b>Gửi</b> ạ. Chụp rõ chữ, đủ 4 góc giúp tôi nhé.</span></div>
  <div class="row2">
    <button class="btn" id="camBtn">📸 Chụp ảnh</button>
    <button class="btn alt" id="galBtn">🖼️ Chọn ảnh</button>
  </div>
  <button class="btn alt" id="pdfBtn">📄 Chọn tệp PDF</button>
  <!-- Scan camera sống (khử nền, tự cắt gọn giấy tờ). Ẩn mặc định; JS bật khi máy hỗ trợ
       camera + HTTPS. Ảnh scan đổ vào CHUNG danh sách chờ bên dưới. -->
  <button class="btn alt" id="scanBtn" style="display:none">📐 Scan tài liệu (tự khử nền)</button>
  <div id="count" class="count">Chưa chọn tài liệu nào</div>
  <div id="staged" class="staged"></div>
  <button class="btn send" id="sendBtn" disabled>📤 Chưa có tài liệu để gửi</button>
  <div id="stat">Bà con giữ trang này mở tới khi gửi xong ạ.</div>
  <!-- Ảnh và PDF dùng INPUT RIÊNG: trộn application/pdf vào input ảnh làm Android rơi khỏi
       Photo Picker (mất chọn-nhiều-ảnh) → nút PDF riêng, chỉ accept application/pdf. -->
  <input type="file" id="cam" accept="image/*" capture="environment" hidden>
  <input type="file" id="gal" accept="image/*" multiple hidden>
  <input type="file" id="pdf" accept="application/pdf" multiple hidden>
</div>
<!-- Overlay scan toàn màn hình: chụp thủ công → xem lại → gộp cả phiên thành 1 PDF -->
<div class="scan" id="scanWrap">
  <div class="scan-stage">
    <video id="scanVideo" autoplay muted playsinline></video>
    <canvas id="scanCanvas"></canvas>
    <div class="scan-hint" id="scanHint">Đang mở camera…</div>
    <div class="scan-thumbs" id="scanThumbs"></div>
    <!-- Màn xem lại ảnh vừa chụp -->
    <div class="scan-preview" id="scanPreview">
      <img id="scanPrevImg" alt="Ảnh xem lại">
      <!-- Bộ nút khi VỪA CHỤP -->
      <div class="scan-prev-bar cap-bar">
        <button class="retake" id="scanRetake">↺ Chụp lại</button>
        <button class="use" id="scanUse">✓ Dùng ảnh</button>
      </div>
      <!-- Bộ nút khi XEM lại ảnh đã chụp (bấm thumbnail) -->
      <div class="scan-prev-bar view-bar">
        <button class="retake" id="scanViewDel">🗑 Xoá ảnh</button>
        <button class="use" id="scanViewClose">✕ Đóng</button>
      </div>
    </div>
  </div>
  <div class="scan-bar">
    <span class="cnt" id="scanCnt">0 trang</span>
    <button class="shot" id="scanShot">📸 Chụp</button>
    <button class="done" id="scanDone">✓ Xong</button>
  </div>
</div>
<script>
const SID = {sid!r};
const SCANIC_ON = {scanic_on};          // bộ quét CHÍNH = scanic hosted của Trường
const SCANIC_BASES = {scanic_bases!r};  // gốc scanic: chính trước, dự phòng sau; rỗng = tắt
const UPLOAD_TOKEN = new URLSearchParams(location.hash.slice(1)).get("token") || "";
const $ = (id) => document.getElementById(id);
let staged = [];   // {{ id, file, url, isPdf }} — tài liệu ĐANG CHỜ, chưa gửi
let uid = 0;
let sentTotal = 0; // tổng đã gửi thành công (server "received")

function renderStaged() {{
  const wrap = $("staged");
  wrap.innerHTML = "";
  for (const s of staged) {{
    const cell = document.createElement("div");
    cell.className = "cell";
    let media;
    if (s.isPdf) {{
      // PDF không xem trước bằng <img> → ô placeholder icon + tên tệp.
      media = document.createElement("div");
      media.className = "pdf";
      const ic = document.createElement("div"); ic.className = "pdf-ic"; ic.textContent = "📄 PDF";
      const nm = document.createElement("div"); nm.className = "pdf-nm"; nm.textContent = s.file.name || "tài liệu.pdf";
      media.append(ic, nm);
    }} else {{
      media = document.createElement("img");
      media.src = s.url;
    }}
    cell.append(media);
    // Tệp ĐANG gửi không cho xoá (đã có byte trên đường đi); tệp chờ/lỗi xoá được như cũ.
    if (s.state !== "sending") {{
      const x = document.createElement("button");
      x.className = "x"; x.textContent = "×"; x.title = "Xoá tài liệu này";
      x.addEventListener("click", () => {{
        if (s.url) URL.revokeObjectURL(s.url);
        staged = staged.filter((a) => a.id !== s.id);
        renderStaged();
      }});
      cell.append(x);
    }}
    s.badge = null;
    if (s.state) {{
      const st = document.createElement("div");
      st.className = "st" + (s.state === "error" ? " err" : "");
      cell.append(st);
      s.badge = st;
      paintBadge(s);
    }}
    wrap.appendChild(cell);
  }}
  $("sendBtn").disabled = sending || staged.length === 0;
  $("sendBtn").textContent = sending ? "⏳ Đang gửi…"
    : (staged.length ? `📤 Gửi ${{staged.length}} tài liệu` : "📤 Chưa có tài liệu để gửi");
  $("count").textContent = sentTotal
    ? `✅ Đã gửi ${{sentTotal}} tài liệu` + (staged.length ? ` · ${{staged.length}} đang chờ` : "")
    : (staged.length ? `${{staged.length}} tài liệu đang chờ gửi` : "Chưa chọn tài liệu nào");
}}

function paintBadge(s) {{
  if (!s.badge) return;
  s.badge.textContent = s.state === "sending" ? `⏳ ${{s.pct || 0}}%`
    : s.state === "queued" ? "⏳ chờ" : s.state === "error" ? "⚠️ chưa gửi" : "";
}}

function newClientKey() {{
  if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 12);
}}

function addFiles(fileList, isPdf) {{
  // `key` sinh MỘT lần cho mỗi tệp và giữ qua mọi lần gửi lại: máy chủ nhận ra lần gửi lại của
  // tệp đã lưu (lỡ câu trả lời vì 4G) và không lưu bản trùng.
  for (const f of fileList) staged.push({{ id: ++uid, key: newClientKey(), file: f, isPdf: !!isPdf, url: isPdf ? "" : URL.createObjectURL(f) }});
  renderStaged();
}}

// Nén trước khi gửi bằng /static/nen-tep.js (dùng chung với 2 extension): ảnh về ~300 KB (dò chất lượng JPEG, cắt
// viền khi chắc chắn không mất nội dung), PDF thay ảnh quét bên trong (bỏ qua PDF ký số). Lỗi/không nhỏ hơn → bản gốc.
// Nén quá NEN_TOI_DA_MS thì gửi bản gốc: trên điện thoại đang yếu (hết RAM, nóng máy, trình duyệt hãm trang) một
// ảnh có thể nén mất cả phút, còn gửi bản gốc vài MB qua 4G chỉ thêm vài giây. Lần nén dở không huỷ được, chạy nốt
// trong nền rồi bị bỏ.
const NEN_TOI_DA_MS = 8000;
const nenQuaHan = new WeakSet();   // tệp/ảnh gốc đã gửi nguyên vì nén quá hạn
function nenCoHan(viecNen, goc) {{
  let hen;
  const quaHan = new Promise((ok) => {{ hen = setTimeout(() => {{ nenQuaHan.add(goc); ok(goc); }}, NEN_TOI_DA_MS); }});
  return Promise.race([Promise.resolve(viecNen).catch(() => goc), quaHan]).finally(() => clearTimeout(hen));
}}
async function nenTruocKhiGui(f, isPdf) {{
  if (typeof NenTep === "undefined" || pdfDaNen.has(f)) return f;
  return nenCoHan((async () => {{
    if (isPdf) {{ try {{ await loadPdfLib(); }} catch (_) {{ return f; }} }}
    return NenTep.forUpload(f);
  }})(), f);
}}
// Ảnh đổi sang JPEG (PNG, HEIC…) thì đổi đuôi tên cho khớp loại tệp.
function tenSauNen(name, blob, fallback) {{
  return typeof NenTep === "undefined" ? (name || fallback) : (NenTep.tenTep(name || fallback, blob) || fallback);
}}
// Trang scan nén NGAY khi có ảnh, trong lúc công dân còn chụp trang sau — dồn cả lô tới lúc bấm Xong thì giấy nhiều
// trang phải chờ nén lần lượt từng trang (mỗi trang vài lượt mã hóa JPEG). Xếp hàng một trang một lúc: camera đang
// chạy, điện thoại ít RAM. Cùng một ảnh chỉ nén một lần.
const nenSan = new WeakMap();   // Blob ảnh trang → Promise<Blob đã nén>
let hangNen = Promise.resolve();
function nenTrang(blob) {{
  if (!blob || typeof NenTep === "undefined") return Promise.resolve(blob);
  if (!nenSan.has(blob)) {{
    const p = hangNen.then(() => nenCoHan(NenTep.forUpload(blob, {{ giayTo: false }}), blob));
    hangNen = p;
    nenSan.set(blob, p);
  }}
  return nenSan.get(blob);
}}
// PDF do chính trang này ghép từ ảnh đã nén → gửi thẳng, không cho bộ nén mở PDF ra xét lại từng ảnh.
const pdfDaNen = new WeakSet();

// ── Gửi: MỖI TỆP MỘT LƯỢT, tối đa 2 tệp cùng lúc ──
// Gửi cả khay trong một lượt thì máy tính phải chờ tệp CUỐI mới thấy tệp ĐẦU, đứt mạng là gửi lại
// cả cục, và không có tiến độ nên bà con tưởng treo rồi đóng trang. 2 luồng tận dụng 4G (trễ cao,
// hay rớt gói) tốt hơn 1; nhiều hơn thì tranh băng thông, dễ treo cả loạt.
const SEND_CONCURRENCY = 2;
const MAX_TRIES = 3;
const STALL_MS = 30000;     // 30s không nhích byte nào = mạng "đứng hình" → huỷ, gửi lại
const RESPONSE_MS = 60000;  // đã đẩy xong byte, chờ máy chủ trả lời
let sending = false;
let wakeLock = null;

// Màn hình tắt thì trình duyệt điện thoại (nhất là iPhone) dừng luôn lượt gửi.
async function keepAwake(on) {{
  try {{
    if (on && !wakeLock && navigator.wakeLock) {{
      wakeLock = await navigator.wakeLock.request("screen");
      wakeLock.addEventListener("release", () => {{ wakeLock = null; }});
    }} else if (!on && wakeLock) {{
      await wakeLock.release();
      wakeLock = null;
    }}
  }} catch (_) {{ wakeLock = null; }}
}}
// Wake lock tự nhả khi trang bị ẩn — quay lại mà vẫn đang gửi thì xin lại.
document.addEventListener("visibilitychange", () => {{
  if (sending && document.visibilityState === "visible") keepAwake(true);
}});
window.addEventListener("beforeunload", (e) => {{
  if (sending) {{ e.preventDefault(); e.returnValue = ""; }}
}});

function uploadOne(s, onProgress) {{
  return new Promise((resolve) => {{
    const xhr = new XMLHttpRequest();
    let timer = null, settled = false, why = "mạng đứng";
    const finish = (res) => {{ if (settled) return; settled = true; clearTimeout(timer); resolve(res); }};
    const arm = (ms) => {{ clearTimeout(timer); timer = setTimeout(() => xhr.abort(), ms); }};
    xhr.open("POST", `/api/v1/upload-sessions/${{SID}}/files`);
    if (UPLOAD_TOKEN) xhr.setRequestHeader("X-Upload-Token", UPLOAD_TOKEN);
    xhr.upload.onprogress = (e) => {{ arm(STALL_MS); if (e.lengthComputable) onProgress(e.loaded, e.total); }};
    xhr.upload.onload = () => {{ why = "máy chủ chưa trả lời"; arm(RESPONSE_MS); }};
    xhr.onload = () => {{
      let data = null;
      try {{ data = JSON.parse(xhr.responseText); }} catch (_) {{ data = null; }}
      const detail = data && typeof data.detail === "string" ? data.detail : `máy chủ báo lỗi ${{xhr.status}}`;
      finish({{ ok: xhr.status >= 200 && xhr.status < 300, status: xhr.status, data, detail }});
    }};
    xhr.onerror = () => finish({{ ok: false, status: 0, detail: "mất mạng" }});
    xhr.onabort = () => finish({{ ok: false, status: 0, detail: why }});
    const fd = new FormData();
    fd.append("files", s.payload, s.isPdf ? (s.file.name || "tai-lieu.pdf") : tenSauNen(s.file.name, s.payload, "anh.jpg"));
    fd.append("client_key", s.key);
    arm(STALL_MS);
    xhr.send(fd);
  }});
}}

// THỬ LẠI khi lỗi MẠNG hoặc 5xx (4G ở quầy hay chớp, cổng cũng có lúc 5xx nhất thời). KHÔNG thử
// lại với 4xx (tệp quá nặng, phiên hết hạn) — thử lại cũng hỏng y vậy.
async function sendWithRetry(s, progress) {{
  let r = null;
  for (let attempt = 1; attempt <= MAX_TRIES; attempt++) {{
    s.pct = 0;
    r = await uploadOne(s, (loaded, total) => {{
      s.pct = Math.min(100, Math.round((loaded / (total || 1)) * 100));
      s.sentBytes = Math.min(s.payload.size, loaded);
      paintBadge(s);
      progress();
    }});
    if (r.ok || (r.status >= 400 && r.status < 500)) return r;
    if (attempt < MAX_TRIES) {{
      $("stat").textContent = `⏳ ${{r.detail}} — tôi đang gửi lại "${{s.file.name || "tài liệu"}}" (${{attempt}}/${{MAX_TRIES - 1}})…`;
      await new Promise((ok) => setTimeout(ok, 1500 * attempt));
    }}
  }}
  return r;
}}

function mb(n) {{ return (n / 1048576).toFixed(n >= 10485760 ? 0 : 1); }}

async function send() {{
  if (sending || !staged.length) return;
  sending = true;
  keepAwake(true);
  const items = staged.slice();
  items.forEach((s) => {{ s.state = "queued"; s.err = ""; s.sentBytes = 0; }});
  renderStaged();
  $("stat").textContent = "⏳ Đang chuẩn bị " + items.length + " tài liệu…";
  let done = 0;
  const failed = [];
  try {{
    // Nén một lần, giữ lại cho các lần gửi lại. TUẦN TỰ từng tệp: nhận diện viền + dò chất lượng chạy song song nhiều
    // ảnh 2000 px dễ làm điện thoại ít RAM treo trang.
    for (const s of items) {{ if (!s.payload) s.payload = await nenTruocKhiGui(s.file, s.isPdf); }}
  }} catch (_) {{
    sending = false;
    keepAwake(false);
    items.forEach((s) => {{ s.state = ""; }});
    renderStaged();
    $("stat").textContent = "⚠️ Chưa chuẩn bị được tài liệu để gửi, bà con thử lại nhé.";
    return;
  }}
  const totalBytes = items.reduce((n, s) => n + (s.payload.size || 0), 0);
  const progress = () => {{
    const sent = items.reduce((n, s) => n + (s.sentBytes || 0), 0);
    const pct = totalBytes ? Math.round((sent / totalBytes) * 100) : 0;
    const active = items.filter((s) => s.state === "sending").length;
    $("stat").textContent = `⏳ Đang gửi ${{Math.min(items.length, done + failed.length + active)}}/${{items.length}}`
      + ` · ${{mb(sent)}}/${{mb(totalBytes)}}MB · ${{pct}}%`;
  }};
  const queue = items.slice();
  async function worker() {{
    while (queue.length) {{
      const s = queue.shift();
      if (!staged.includes(s)) continue; // bà con xoá khỏi khay trong lúc chờ tới lượt
      s.state = "sending";
      renderStaged();
      progress();
      const r = await sendWithRetry(s, progress);
      if (r.ok) {{
        done += 1;
        s.sentBytes = s.payload.size;
        sentTotal = Math.max(sentTotal + 1, Number(r.data && r.data.received) || 0);
        // Gửi xong tệp nào RỜI KHAY ngay: đứt giữa chừng thì khay chỉ còn tệp chưa gửi, bấm
        // Gửi lại không đẩy trùng tệp đã lên.
        if (s.url) URL.revokeObjectURL(s.url);
        staged = staged.filter((a) => a.id !== s.id);
      }} else {{
        s.state = "error";
        s.err = r.detail;
        failed.push(s);
      }}
      renderStaged();
      progress();
    }}
  }}
  await Promise.all(Array.from({{ length: Math.min(SEND_CONCURRENCY, queue.length) }}, worker));
  sending = false;
  keepAwake(false);
  renderStaged();
  $("stat").textContent = failed.length
    ? `⚠️ Đã gửi ${{done}}/${{items.length}} tài liệu. ${{failed.length}} tài liệu chưa gửi được (${{failed[0].err}}) — vẫn còn trong khay, bà con bấm Gửi lại giúp tôi.`
    : "✅ Đã gửi! Bà con gửi thêm hoặc quay lại máy tính ạ.";
}}

$("cam").addEventListener("change", (e) => {{ addFiles([...e.target.files], false); e.target.value = ""; }});
$("gal").addEventListener("change", (e) => {{ addFiles([...e.target.files], false); e.target.value = ""; }});
$("pdf").addEventListener("change", (e) => {{ addFiles([...e.target.files], true); e.target.value = ""; }});
$("camBtn").addEventListener("click", () => $("cam").click());
$("galBtn").addEventListener("click", () => $("gal").click());
$("pdfBtn").addEventListener("click", () => $("pdf").click());
$("sendBtn").addEventListener("click", send);

// ── Scan tài liệu: camera sống + khử nền — CHỤP THỦ CÔNG, xem lại, gộp cả phiên thành 1 PDF ──
// Chỉ bật khi secure context (HTTPS) + có getUserMedia. HTTP/máy cũ → ẩn nút, giữ luồng chụp/chọn cũ.
const SCAN_MSG = {{
  starting: "Đang mở camera…",
  searching: "Đưa giấy tờ vào khung rồi bấm Chụp",
  "move-closer": "Đưa lại gần hơn",
  "hold-still": "Căn cho giấy tờ vào khung",
  locked: "Khung đã rõ — bấm Chụp",
  error: "Lỗi camera/bộ quét",
}};
let scanner = null;       // tạo 1 lần, nạp lazy lần mở đầu (kéo theo model ML)
let scanShots = [];       // {{ blob, url }} — ảnh đã chụp TRONG PHIÊN này (chưa gộp)
let previewBlob = null;   // ảnh VỪA CHỤP đang chờ Dùng/Bỏ
let viewIndex = -1;       // chỉ số ảnh đang XEM lại từ thumbnail (-1 = không xem)
let pdfLibLoading = null; // promise nạp pdf-lib 1 lần

if (window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {{
  $("scanBtn").style.display = "";
  loadScanic();   // nạp widget scanic hosted (nếu bật) → bộ quét CHÍNH; lỗi thì rơi về local
}}

// Nạp pdf-lib (gộp ảnh → PDF) 1 lần, lazy — không phạt người không dùng scan.
function loadPdfLib() {{
  if (window.PDFLib) return Promise.resolve();
  if (!pdfLibLoading) {{
    pdfLibLoading = new Promise((resolve, reject) => {{
      const s = document.createElement("script");
      s.src = "/static/vendor/pdf-lib.min.js";
      s.onload = () => resolve();
      s.onerror = () => reject(new Error("pdf-lib load failed"));
      document.head.appendChild(s);
    }});
  }}
  return pdfLibLoading;
}}

function renderThumbs() {{
  const wrap = $("scanThumbs");
  wrap.innerHTML = "";
  scanShots.forEach((s, i) => {{
    const th = document.createElement("div"); th.className = "th";
    const img = document.createElement("img"); img.src = s.url;
    img.addEventListener("click", () => openThumb(i));   // bấm ảnh → xem chi tiết
    const del = document.createElement("button"); del.className = "del"; del.textContent = "×";
    del.addEventListener("click", () => {{
      URL.revokeObjectURL(s.url);
      scanShots.splice(i, 1);
      renderThumbs(); updateScanCount();
    }});
    th.append(img, del); wrap.appendChild(th);
  }});
}}

function updateScanCount() {{
  $("scanCnt").textContent = scanShots.length + " trang";
  $("scanDone").textContent = scanShots.length ? `✓ Xong (${{scanShots.length}})` : "✓ Xong";
}}

async function openScanner() {{
  $("scanWrap").classList.add("on");
  $("scanHint").textContent = "Đang tải bộ quét…";
  loadPdfLib().catch((e) => console.warn("[scan] pdf-lib:", e));  // nạp sẵn nền cho lúc bấm Xong
  try {{
    if (!scanner) {{
      const mod = await import("/static/scanner/index.js");
      // autoCapture=false: KHÔNG tự chụp — chỉ chụp khi bấm nút → hết ảnh rác.
      scanner = mod.createDocumentScanner({{
        video: $("scanVideo"), overlayCanvas: $("scanCanvas"),
        tuning: {{ autoCapture: false }},
      }});
      scanner.on("statechange", ({{ state }}) => {{
        if (SCAN_MSG[state]) $("scanHint").textContent = SCAN_MSG[state];
      }});
      scanner.on("error", ({{ phase, error }}) => {{
        console.error("[scan]", phase, error);
        $("scanHint").textContent = "Lỗi camera/bộ quét";
      }});
    }}
    await scanner.start();
  }} catch (e) {{
    console.error(e);
    $("scanHint").textContent = "Không mở được camera. Bà con dùng nút Chụp ảnh nhé.";
  }}
}}

// Bấm Chụp → capture 1 khung (đã khử nền) → hiện màn xem lại.
async function takeShot() {{
  if (!scanner) return;
  $("scanShot").disabled = true;
  try {{
    const res = await scanner.capture();
    if (res && res.blob) showPreview(res.blob);
    else $("scanHint").textContent = "Chưa bắt được giấy tờ, thử lại nhé";
  }} catch (e) {{
    console.warn("[scan] capture:", e);
  }} finally {{
    $("scanShot").disabled = false;
  }}
}}

// Xem ảnh VỪA CHỤP (chế độ cap-bar: Chụp lại / Dùng ảnh).
function showPreview(blob) {{
  previewBlob = blob; viewIndex = -1;
  const img = $("scanPrevImg");
  if (img.src && img.src.startsWith("blob:")) URL.revokeObjectURL(img.src);
  img.src = URL.createObjectURL(blob);
  $("scanPreview").classList.remove("view");   // chế độ vừa-chụp
  $("scanPreview").classList.add("on");
}}

// Xem lại ảnh ĐÃ CHỤP từ thumbnail (chế độ view-bar: Xoá / Đóng). Dùng URL RIÊNG để khi đóng
// revoke không đụng URL của thumbnail (ảnh trên dải vẫn còn).
function openThumb(i) {{
  const s = scanShots[i];
  if (!s) return;
  previewBlob = null; viewIndex = i;
  const img = $("scanPrevImg");
  if (img.src && img.src.startsWith("blob:")) URL.revokeObjectURL(img.src);
  img.src = URL.createObjectURL(s.blob);
  $("scanPreview").classList.add("on", "view");
}}

function closePreview() {{
  const img = $("scanPrevImg");
  if (img.src && img.src.startsWith("blob:")) URL.revokeObjectURL(img.src);
  img.src = "";
  previewBlob = null; viewIndex = -1;
  $("scanPreview").classList.remove("on", "view");
}}

// Xoá ảnh đang xem lại (từ thumbnail).
function deleteViewShot() {{
  if (viewIndex >= 0 && scanShots[viewIndex]) {{
    URL.revokeObjectURL(scanShots[viewIndex].url);
    scanShots.splice(viewIndex, 1);
    renderThumbs(); updateScanCount();
  }}
  closePreview();
}}

// Dùng ảnh → thêm vào bộ đệm phiên (blob giữ nguyên; chỉ revoke URL preview).
function useShot() {{
  if (previewBlob) {{
    nenTrang(previewBlob);
    scanShots.push({{ blob: previewBlob, url: URL.createObjectURL(previewBlob) }});
    renderThumbs(); updateScanCount();
  }}
  closePreview();
}}

// Xong → gộp ảnh cả phiên thành 1 PDF → đẩy 1 item vào staged (tái dùng gửi + WS).
async function finishScan() {{
  if (!scanShots.length) {{ closeScanner(); return; }}
  $("scanDone").disabled = true;
  $("scanHint").textContent = "Đang tạo PDF…";
  try {{
    const pdfBlob = await imagesToPdf(scanShots.map((s) => s.blob));
    const pdf = new File([pdfBlob], `scan-${{Date.now()}}.pdf`, {{ type: "application/pdf" }});
    pdfDaNen.add(pdf);
    addFiles([pdf], true);
  }} catch (e) {{
    // Gộp lỗi → KHÔNG mất ảnh: đính từng ảnh vào staged.
    console.warn("[scan] gộp PDF lỗi, đính từng ảnh:", e);
    scanShots.forEach((s, i) =>
      addFiles([new File([s.blob], `scan-${{Date.now()}}-${{i + 1}}.jpg`, {{ type: s.blob.type || "image/jpeg" }})], false));
  }} finally {{
    $("scanDone").disabled = false;
  }}
  scanShots.forEach((s) => URL.revokeObjectURL(s.url));
  scanShots = [];
  renderThumbs(); updateScanCount();
  closeScanner();
}}

// Gộp mảng ảnh (Blob) → 1 PDF nhiều trang: mỗi ảnh 1 trang cỡ đúng ảnh.
async function imagesToPdf(blobs) {{
  // Ảnh quét nén từng trang trước khi gộp (đã cắt/khử nền ở bộ quét → không cắt viền lại). Trang đã nén sẵn lúc
  // chụp thì lấy ngay; trang chưa kịp thì vào hàng nén. Nạp pdf-lib song song.
  [blobs] = await Promise.all([Promise.all(blobs.map(nenTrang)), loadPdfLib()]);
  const {{ PDFDocument }} = window.PDFLib;
  const doc = await PDFDocument.create();
  for (const b of blobs) {{
    const bytes = new Uint8Array(await b.arrayBuffer());
    const img = (b.type || "").includes("png") ? await doc.embedPng(bytes) : await doc.embedJpg(bytes);
    // Khổ trang tính theo ĐIỂM (1pt = 1/72 inch), KHÔNG phải pixel. Đặt thẳng số pixel làm khổ
    // trang = khai ảnh ở 72 DPI; OCR render 200 DPI sẽ PHÓNG TO ~2,8 lần từ dữ liệu không có
    // thêm chi tiết — vừa phí, vừa đẩy cỡ chữ ra xa vùng 200 DPI mà Vintern đọc chuẩn nhất.
    // Đo trên 3 hồ sơ chứng thực thật: sửa xong 2 file giữ nguyên từng ký tự, 1 file đọc RA
    // THÊM số giấy tờ và ngày mà bản cũ bỏ sót. Không tốn thêm byte nào.
    const pw = img.width / {PDF_DPI} * 72, ph = img.height / {PDF_DPI} * 72;
    const page = doc.addPage([pw, ph]);
    page.drawImage(img, {{ x: 0, y: 0, width: pw, height: ph }});
  }}
  return new Blob([await doc.save()], {{ type: "application/pdf" }});
}}

function closeScanner() {{
  if (scanner) scanner.stop();
  $("scanWrap").classList.remove("on");
}}

// ===== Scanic HOSTED (bộ quét CHÍNH của Trường) — nạp widget; tắt/lỗi thì fallback scanner local =====
let scanReady = false;        // widget nạp xong + window.ScanicCam sẵn sàng
let scanicSeq = 0;            // mỗi lượt quét = 1 clientRef riêng → không lẫn ảnh giữa các lần
let scanicCollecting = false; // chỉ gom sự kiện enhanced trong lúc đang mở widget
const scanicEnh = new Map();  // id ảnh -> Blob đã ENHANCE (từ sự kiện)

let scanicBase = "";          // gốc đã nạp được widget
let scanicCam = null;         // giữ đúng bản widget đã đăng ký listener (gốc chậm nạp xong sau vẫn ghi đè window.ScanicCam)

// Nạp scanic-cam.js 1 lần (chỉ khi bật + HTTPS). ?t= phá cache CDN. Gốc lỗi hoặc quá 6s chưa có widget
// → thử gốc kế tiếp (dự phòng); hết gốc → coi như không có, nút Scan dùng bộ quét local.
function loadScanic(i = 0) {{
  if (!SCANIC_ON || i >= SCANIC_BASES.length || !window.isSecureContext) return;
  const base = SCANIC_BASES[i];
  let settled = false;
  const next = () => {{ if (!settled) {{ settled = true; loadScanic(i + 1); }} }};
  const s = document.createElement("script");
  s.src = base + "/embed/scanic-cam.js?t=" + Date.now();
  s.onload = () => {{
    if (settled) return;
    if (!window.ScanicCam) return next();
    settled = true;
    scanicCam = window.ScanicCam;
    scanicBase = base;
    scanReady = true;
    // Đăng ký TRƯỚC open(): enhanced thường tới SAU khi bấm Xong. Gom theo id ảnh, giữ thứ tự trang.
    try {{
      scanicCam.listener({{
        enhanced: (e) => {{
          if (!(scanicCollecting && e && e.blob && e.id)) return;
          scanicEnh.set(e.id, e.blob);
          nenTrang(e.blob);   // nén luôn trong lúc công dân còn chụp trang sau
        }},
      }});
    }} catch (_) {{}}
  }};
  s.onerror = next;
  document.head.appendChild(s);
  setTimeout(next, 6000);
}}

// PRIMARY: mở widget Trường → chờ ảnh enhanced → gộp 1 PDF → vào khay chờ gửi (giữ nguyên send()/WS).
async function openScanicWidget() {{
  scanicSeq += 1;
  const ref = SID + "-" + scanicSeq;   // phiên scanic riêng cho lượt quét này
  scanicEnh.clear();
  scanicCollecting = true;
  loadPdfLib().catch((e) => console.warn("[scan] pdf-lib:", e));
  // Widget nạp từ gốc chính mà mở lỗi → thử API gốc dự phòng một lần; hết gốc mới về bộ quét local.
  const bases = scanicBase === SCANIC_BASES[0] ? SCANIC_BASES : [scanicBase];
  let images = null;
  for (const base of bases) {{
    try {{
      const res = await scanicCam.open({{ apiUrl: base + "/api", clientRef: ref }});
      images = (res && res.images) || [];
      break;
    }} catch (e) {{
      console.warn("[scan] scanic mở lỗi tại " + base, e);
    }}
  }}
  if (images === null) {{
    scanicCollecting = false;
    console.warn("[scan] scanic lỗi ở mọi gốc → dùng bộ quét local");
    return openScanner();               // fallback ngay
  }}
  if (!images.length) {{ scanicCollecting = false; return; }}  // bấm Xong mà chưa chụp
  $("stat").textContent = "⏳ Đang xử lý ảnh…";
  // Chờ enhanced cho các ảnh xác định được id (tối đa 15s); id nào thiếu thì dùng bản cropped của open().
  const ids = images.map((im) => im && im.id).filter(Boolean);
  const t0 = Date.now();
  while (ids.length && ids.some((id) => !scanicEnh.has(id)) && Date.now() - t0 < 15000) {{
    await new Promise((r) => setTimeout(r, 300));
  }}
  scanicCollecting = false;
  // Theo THỨ TỰ trang: ưu tiên enhanced (theo id); thiếu → ảnh cropped im.blob của open().
  const blobs = images.map((im) => (im && im.id && scanicEnh.get(im.id)) || (im && im.blob)).filter(Boolean);
  if (!blobs.length) {{ $("stat").textContent = "⚠️ Chưa lấy được ảnh scan, bà con thử lại nhé."; return; }}
  try {{
    const pdfBlob = await imagesToPdf(blobs);
    const pdf = new File([pdfBlob], `scan-${{Date.now()}}.pdf`, {{ type: "application/pdf" }});
    pdfDaNen.add(pdf);
    addFiles([pdf], true);
    $("stat").textContent = "✓ Đã thêm bản scan — bà con bấm Gửi ạ.";
  }} catch (e) {{
    console.warn("[scan] gộp PDF lỗi → đính từng ảnh", e);
    blobs.forEach((b, i) => addFiles([new File([b], `scan-${{Date.now()}}-${{i + 1}}.jpg`, {{ type: b.type || "image/jpeg" }})], false));
  }}
}}

// Bấm Scan: có scanic hosted sẵn sàng → dùng CHÍNH; ngược lại → scanner local (fallback).
$("scanBtn").addEventListener("click", () => {{
  if (scanReady && scanicCam) openScanicWidget();
  else openScanner();
}});
$("scanShot").addEventListener("click", takeShot);
$("scanUse").addEventListener("click", useShot);
$("scanRetake").addEventListener("click", closePreview);
$("scanViewClose").addEventListener("click", closePreview);
$("scanViewDel").addEventListener("click", deleteViewShot);
$("scanDone").addEventListener("click", finishScan);
window.addEventListener("beforeunload", () => {{ if (scanner) scanner.stop(); }});

// Báo popup biết điện thoại đã mở trang (đổi trạng thái "đang chờ quét" → "đã kết nối").
try {{
  const ws = new WebSocket(
    `${{location.protocol === "https:" ? "wss" : "ws"}}://${{location.host}}/ws/upload-sessions/${{SID}}?role=mobile`,
    ["tlnd-upload", `tlnd-token.${{UPLOAD_TOKEN}}`],
  );
  ws.onopen = () => {{}};
}} catch (_) {{}}
</script>
</body>
</html>"""
