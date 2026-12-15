"""Trang mobile chụp/scan giấy tờ — HTML/JS vanilla inline (docs/05 §3).

Luồng cũ dùng camera native vẫn được giữ làm fallback cho HTTP/máy cũ. Trên HTTPS, scanner
camera sống nhận diện bốn góc, crop phối cảnh từng trang rồi ghép cả lượt thành MỘT PDF;
backend chỉ OCR/phân loại sau khi PDF hoàn chỉnh được upload.
"""
import base64
from pathlib import Path

# Robot nhỏ của bộ nhận diện Trợ lý (cùng ảnh header sidebar) — nhúng data URI: trang mobile là một tệp HTML duy nhất,
# không có đường phục vụ tệp tĩnh riêng.
_ROBOT_DATA_URI = "data:image/png;base64," + base64.b64encode(
    (Path(__file__).with_name("robot-nho.png")).read_bytes()).decode()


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
<title>Trợ lý nhân dân — Tải giấy tờ</title>
<style>
  /* Cùng bộ nhận diện với khung Trợ lý trên máy tính (thiết kế Figma "Trợ lý nhân dân"): xanh dương chủ đạo,
     header gradient lượn sóng, thẻ trắng bo tròn, nút chính gradient. */
  :root {{ --teal:#2461ad; --teal-d:#1d4f8f; --ink:#24231f; --muted:#56584d; --line:#e7e7e4;
    --page:#e3ebf1; --soft:#f4f5f4; --ok:#039732; --grad:linear-gradient(90deg,#235caa,#2da6d5);
    --shadow:0 4px 15px rgba(0,0,0,.06); }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;
    background:var(--page); color:var(--ink); }}
  button {{ font-family:inherit; }}
  .hd {{ display:flex; align-items:center; gap:8px; padding:16px 16px 28px; color:#fff;
    background:linear-gradient(180deg,#2460ac 0%,#2a8cc6 62%,#31bfe4 100%);
    -webkit-mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 100' preserveAspectRatio='none'%3E%3Cpath d='M0 0H400V86C330 100 250 74 170 84S40 100 0 90Z'/%3E%3C/svg%3E") 0 0/100% 100% no-repeat;
    mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 100' preserveAspectRatio='none'%3E%3Cpath d='M0 0H400V86C330 100 250 74 170 84S40 100 0 90Z'/%3E%3C/svg%3E") 0 0/100% 100% no-repeat; }}
  .hd img {{ width:32px; height:42px; flex:none; filter:drop-shadow(0 4px 10px rgba(0,0,0,.16)); }}
  .hd .t {{ font-size:16px; line-height:24px; font-weight:700; }}
  .hd .u {{ font-size:11px; line-height:16px; font-weight:500; opacity:.9; }}
  .bd {{ padding:4px 16px 20px; display:flex; flex-direction:column; gap:12px; }}
  .voice {{ display:flex; gap:8px; align-items:flex-start; background:#fff; border-radius:4px 16px 16px 4px;
    padding:10px 12px; font-size:14px; line-height:22px; color:var(--ink); }}
  .upload-workspace {{ display:flex; flex-direction:column; gap:8px; }}
  .upload-workspace[hidden] {{ display:none; }}
  .doc {{ display:flex; align-items:center; gap:10px; background:#fff; border:1px solid transparent; border-radius:12px;
    padding:10px 12px; box-shadow:var(--shadow); }}
  .doc.done {{ border-color:#c6ead3; background:#f3fbf6; }}
  .doc .ic {{ width:32px; height:32px; border-radius:50%; background:var(--soft); display:grid; place-items:center;
    font-size:16px; flex:none; }}
  .doc .nm {{ font-size:14px; line-height:20px; font-weight:600; flex:1; min-width:0; }}
  .doc .st {{ font-size:12px; font-weight:600; color:var(--muted); white-space:nowrap; }}
  .doc .st.ok {{ color:var(--ok); }}
  .doc .snap {{ border:0; color:var(--ink); background:var(--soft); border-radius:999px; min-width:40px; height:36px;
    padding:0 10px; font-size:16px; }}
  .btn {{ width:100%; min-height:48px; border:0; border-radius:999px; padding:12px 16px; font-weight:500;
    font-size:15px; background:var(--grad); color:#fff; box-shadow:0 7px 18px rgba(36,97,173,.22); }}
  .btn.alt {{ background:#fff; color:#1c1c17; box-shadow:var(--shadow); }}
  .btn.stop {{ background:var(--grad); color:#fff; font-size:16px; margin-top:4px; }}
  .btn:disabled {{ opacity:.5; }}
  .prog {{ height:6px; background:#d3dfea; border-radius:6px; overflow:hidden; }}
  .prog i {{ display:block; height:100%; background:var(--grad); width:0; transition:width .4s; }}
  #stat {{ font-size:12px; color:var(--muted); text-align:center; }}
  .donebox {{ text-align:center; padding:18px 0; }}
  .donebox .big {{ font-size:44px; }}
  .warn {{ background:#fff7e6; border:1px solid #f5d98a; border-radius:8px; padding:8px 10px; font-size:11.5px; color:#7a5a12; }}
  .zalo-guide {{ display:none; flex-direction:column; gap:12px; background:#fff; border:0;
    border-radius:16px; padding:16px; box-shadow:var(--shadow); }}
  .zalo-guide .eyebrow {{ color:var(--teal-d); font-size:10px; line-height:1; font-weight:800;
    letter-spacing:.13em; text-transform:uppercase; }}
  .zalo-guide h1 {{ margin:5px 0 4px; font-size:18px; line-height:1.35; color:#10233b; }}
  .zalo-guide .lead {{ margin:0; color:var(--muted); font-size:12px; line-height:1.5; }}
  .zalo-step {{ display:flex; align-items:flex-start; gap:10px; padding:12px; border-radius:13px; }}
  .zalo-step.step-one {{ background:#f2f7ff; border:1px solid #cbdcfb; }}
  .zalo-step.step-two {{ background:#f2f7ff; border:1px solid #cbdcfb; }}
  .zalo-step .number {{ width:25px; height:25px; flex:0 0 25px; display:grid; place-items:center;
    border-radius:50%; color:#fff; font-size:12px; font-weight:800; }}
  .zalo-step.step-one .number {{ background:#2461ad; }}
  .zalo-step.step-two .number {{ background:#2461ad; }}
  .zalo-step .copy {{ flex:1; min-width:0; font-size:13px; line-height:1.45; font-weight:700; color:#10233b; }}
  .zalo-menu-bar {{ margin-top:9px; display:flex; align-items:center; justify-content:space-between; gap:10px;
    background:#fff; border:1px solid #cbdcfb; border-radius:10px; padding:8px 10px; color:#41618f;
    font-size:11px; font-weight:600; }}
  .zalo-dots {{ width:31px; height:31px; display:flex; flex-direction:row; align-items:center;
    justify-content:center; gap:3px; flex:0 0 31px; border:2px solid #2461ad; border-radius:50%;
    box-shadow:0 0 0 4px rgba(36,97,173,.10); animation:zalo-blue-pulse 1.35s ease-in-out infinite; }}
  .zalo-dots i {{ width:3px; height:3px; display:block; border-radius:50%; background:#10233b; }}
  .safari-choice {{ margin-top:9px; display:flex; align-items:center; gap:9px; background:#fff;
    border:2px solid #2461ad; border-radius:10px; padding:9px 10px; color:#1655bd; font-size:12px;
    font-weight:800; animation:safari-blue-pulse 1.35s ease-in-out infinite; }}
  .safari-choice .compass {{ width:27px; height:27px; display:grid; place-items:center; border-radius:50%;
    color:#fff; background:linear-gradient(145deg,#54b7ff,#2461ad); font-size:15px; }}
  .zalo-guide .foot {{ margin:0; padding-top:1px; color:#41618f; font-size:11.5px; line-height:1.5; }}
  @keyframes zalo-blue-pulse {{
    0%,100% {{ transform:scale(1); box-shadow:0 0 0 4px rgba(36,97,173,.10); }}
    50% {{ transform:scale(1.08); box-shadow:0 0 0 8px rgba(36,97,173,.22); }}
  }}
  @keyframes safari-blue-pulse {{
    0%,100% {{ border-color:#2461ad; box-shadow:0 0 0 0 rgba(36,97,173,0); }}
    50% {{ border-color:#2da6d5; box-shadow:0 0 0 5px rgba(36,97,173,.16); }}
  }}
  @media (prefers-reduced-motion: reduce) {{
    .zalo-dots, .safari-choice {{ animation:none; }}
  }}
  /* Overlay camera scanner: chụp thủ công, crop tự động, xem lại và ghép nhiều trang. */
  .scan {{ position:fixed; inset:0; z-index:50; background:#000; display:none; flex-direction:column; }}
  .scan.on {{ display:flex; }}
  .scan-stage {{ position:relative; flex:1; overflow:hidden; }}
  .scan-stage video {{ width:100%; height:100%; object-fit:cover; }}
  .scan-stage canvas {{ position:absolute; inset:0; width:100%; height:100%; }}
  .scan-hint {{ position:absolute; top:14px; left:50%; transform:translateX(-50%); max-width:92%;
    background:rgba(0,0,0,.6); color:#fff; padding:8px 15px; border-radius:20px; font-size:13px;
    font-weight:600; text-align:center; }}
  .scan-thumbs {{ position:absolute; left:0; right:0; bottom:8px; display:flex; gap:6px;
    padding:0 10px; overflow-x:auto; }}
  .scan-thumbs .th {{ position:relative; flex:0 0 auto; }}
  .scan-thumbs img {{ height:54px; width:44px; object-fit:cover; border-radius:6px; border:2px solid #fff; cursor:pointer; }}
  .scan-thumbs .del {{ position:absolute; top:-6px; right:-6px; width:20px; height:20px; border-radius:50%;
    border:2px solid #fff; background:#c0181f; color:#fff; font-size:12px; line-height:15px; padding:0; }}
  .scan-preview {{ position:absolute; inset:0; background:#000; display:none; flex-direction:column; }}
  .scan-preview.on {{ display:flex; }}
  .scan-preview img {{ flex:1; width:100%; min-height:0; object-fit:contain; }}
  .scan-prev-bar {{ display:flex; gap:10px; padding:12px; }}
  .scan-prev-bar button {{ flex:1; border:0; border-radius:999px; padding:14px; font-weight:600; font-size:15px; }}
  .scan-prev-bar .retake {{ background:#33383f; color:#fff; }}
  .scan-prev-bar .use {{ background:var(--grad); color:#fff; }}
  .scan-preview .view-bar {{ display:none; }}
  .scan-preview.view .cap-bar {{ display:none; }}
  .scan-preview.view .view-bar {{ display:flex; }}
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
<div class="hd"><img src="{_ROBOT_DATA_URI}" alt=""><div><div class="t">Trợ lý nhân dân</div><div class="u">Tải giấy tờ · Phiên {sid}</div></div></div>
<div class="bd" id="app">
  <div class="voice">🔊 <span id="hint">Công dân chụp lần lượt từng giấy tờ theo danh sách, hoặc chọn nhiều ảnh có sẵn trong máy ạ.</span></div>
  <section class="zalo-guide" id="zaloSafariGuide" aria-labelledby="zaloSafariTitle">
    <div>
      <div class="eyebrow">Chỉ 2 bước</div>
      <h1 id="zaloSafariTitle">Mở trang này bằng Safari để chụp giấy tờ</h1>
      <p class="lead">Trình duyệt trong Zalo trên iPhone, iPad có thể chặn máy ảnh hoặc làm chế độ scan không ổn định.</p>
    </div>
    <div class="zalo-step step-one">
      <span class="number">1</span>
      <div class="copy">Bấm dấu 3 chấm ở góc trên bên phải
        <div class="zalo-menu-bar"><span>Nằm trên đầu màn hình Zalo</span><span class="zalo-dots" aria-hidden="true"><i></i><i></i><i></i></span></div>
      </div>
    </div>
    <div class="zalo-step step-two">
      <span class="number">2</span>
      <div class="copy">Chọn “Mở bằng Safari” trong danh sách
        <div class="safari-choice"><span class="compass" aria-hidden="true">↗</span><span>Mở bằng Safari</span></div>
      </div>
    </div>
    <p class="foot">Trang sẽ mở lại đúng phiên hiện tại. Trong Safari, công dân bấm <strong>Chụp ảnh</strong> hoặc <strong>Scan tài liệu</strong> như bình thường.</p>
  </section>
  <div class="upload-workspace" id="uploadWorkspace">
    <div id="docs"></div>
    <div class="prog"><i id="bar"></i></div>
    <div id="stat">Đang tải…</div>
    <div id="unknowns"></div>
    <button class="btn alt" id="gallery">🖼️ Chọn nhiều ảnh có sẵn từ máy</button>
    <button class="btn alt" id="pdfBtn">📄 Chọn tệp PDF</button>
    <button class="btn alt" id="scanBtn" style="display:none">📐 Scan tài liệu</button>
    <button class="btn stop" id="finish">Gửi tất cả</button>
    <!-- Input ảnh và PDF tách riêng: trộn application/pdf làm Android rơi khỏi Photo Picker,
         khiến thao tác chọn nhiều ảnh khó hơn. -->
    <input type="file" id="cam" accept="image/*" capture="environment" hidden>
    <input type="file" id="gal" accept="image/*" multiple hidden>
    <input type="file" id="galdoc" accept="image/*" multiple hidden>
    <input type="file" id="pdf" accept="application/pdf" multiple hidden>
  </div>
</div>
<div class="scan" id="scanWrap">
  <div class="scan-stage">
    <video id="scanVideo" autoplay muted playsinline></video>
    <canvas id="scanCanvas"></canvas>
    <div class="scan-hint" id="scanHint">Đang mở camera…</div>
    <div class="scan-thumbs" id="scanThumbs"></div>
    <div class="scan-preview" id="scanPreview">
      <img id="scanPrevImg" alt="Ảnh xem lại">
      <div class="scan-prev-bar cap-bar">
        <button class="retake" id="scanRetake">↺ Chụp lại</button>
        <button class="use" id="scanUse">✓ Dùng ảnh</button>
      </div>
      <div class="scan-prev-bar view-bar">
        <button class="retake" id="scanViewDel">🗑 Xóa ảnh</button>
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
const SCANIC_ON = {scanic_on};
const SCANIC_BASES = {scanic_bases!r};  // gốc scanic: chính trước, dự phòng sau; rỗng = tắt
// Capability nằm ở fragment (#token=...), không đi vào HTTP access log/referrer.
const UPLOAD_TOKEN = new URLSearchParams(location.hash.slice(1)).get("token") || "";
function uploadFetch(path = "", init = {{}}) {{
  const headers = new Headers(init.headers || {{}});
  if (UPLOAD_TOKEN) headers.set("X-Upload-Token", UPLOAD_TOKEN);
  return fetch(`/api/v1/assistant/document-sessions/${{SID}}${{path}}`, {{ ...init, headers }});
}}
const $ = (id) => document.getElementById(id);
let state = null;
let hintKey = "";
let pending = [];   // các lần upload ĐANG BAY — nút "gửi" phải đợi xong (chống đua /complete vs /files)
let activeUploads = 0;
let inFlightFileCount = 0;
let uploadGeneration = 0;
let refreshSequence = 0;
let appliedRefreshSequence = 0;
let lastProgress = null;
let lastProgressRevision = 0;
let lastKnownFileCount = 0;
let khoaDaGui = false;   // nút đang khoá vì phiên đã chốt (progress.complete)
function track(p) {{ pending.push(p); p.finally(() => {{ pending = pending.filter(x => x !== p); }}); return p; }}

async function refresh() {{
  const sequence = ++refreshSequence;
  const generationAtStart = uploadGeneration;
  const hadActiveUploads = activeUploads > 0;
  const r = await uploadFetch("", {{ cache: "no-store" }});
  if (!r.ok) {{ $("stat").textContent = "Phiên đã hết hạn — công dân quét lại mã QR mới nhé."; return; }}
  const nextState = await r.json();
  // GET bắt đầu trước/trong lúc POST upload có thể mang progress=0 và về sau phản hồi upload.
  // Bỏ phản hồi đó thay vì cho nó ghi đè số file vừa nhận.
  if (sequence < appliedRefreshSequence || hadActiveUploads
      || generationAtStart !== uploadGeneration || activeUploads > 0) return;
  state = nextState;
  if (render(state.progress, {{ source: "refresh" }})) appliedRefreshSequence = sequence;
}}

function progressFileCount(p) {{
  return (typeof p?.files_count === "number") ? p.files_count : (p?.received || 0);
}}

function renderUploadingStatus() {{
  const confirmed = lastKnownFileCount > 0 ? ` Đã nhận ${{lastKnownFileCount}} tệp.` : "";
  $("stat").textContent = `⏳ Đang gửi và xử lý ${{inFlightFileCount}} tệp…${{confirmed}}`;
}}

function render(p, {{ source = "unknown" }} = {{}}) {{
  if (!p) return false;
  const revision = Number(p.revision || 0);
  const got = progressFileCount(p);
  // Backend mới dùng revision để vẫn cho phép giảm số lượng khi công dân chủ động xoá file.
  // Với backend cũ chưa có revision, upload chỉ được tăng nên chặn phản hồi giảm số lượng.
  const staleRevision = revision > 0 && lastProgressRevision > 0
    && (revision < lastProgressRevision
      || (revision === lastProgressRevision && got < lastKnownFileCount));
  const staleLegacyCount = revision <= 0 && got < lastKnownFileCount;
  if (staleRevision || staleLegacyCount) {{
    console.debug("[TLND upload] bỏ progress cũ", {{ source, got, revision, lastKnownFileCount, lastProgressRevision }});
    return false;
  }}
  lastProgress = p;
  lastKnownFileCount = got;
  if (revision > 0) lastProgressRevision = revision;
  const docs = p.docs || [];
  $("docs").innerHTML = docs.map(d => {{
    const repeatable = !!d.repeatable;
    const done = !repeatable && d.received >= d.sides;
    const st = repeatable ? `<span class="st ok">Đã nhận ${{d.receivedCount || 0}} tệp</span>`
      : done ? '<span class="st ok">✓ Đã nhận</span>'
      : `<span class="st">${{d.received}}/${{d.sides}}${{d.sides > 1 ? " mặt" : ""}}</span>`;
    // 📸 chụp 1 ảnh (camera) · 🖼️ chọn NHIỀU ảnh từ thư viện cho ĐÚNG dòng này.
    const snap = done ? "" : `<button class="snap" data-k="${{d.key}}">📸</button>
      <button class="snap galx" data-k="${{d.key}}">🖼️</button>`;
    return `<div class="doc ${{done ? "done" : ""}}"><div class="ic">${{d.icon || "📄"}}</div>
      <div class="nm">${{d.name}}${{d.sides > 1 ? ' <span style="color:#8a94a6;font-weight:500">(2 mặt)</span>' : ""}}</div>${{st}}${{snap}}</div>`;
  }}).join("");
  document.querySelectorAll(".snap:not(.galx)").forEach(b => b.addEventListener("click", () => {{
    hintKey = b.dataset.k; $("cam").click();
  }}));
  document.querySelectorAll(".snap.galx").forEach(b => b.addEventListener("click", () => {{
    hintKey = b.dataset.k; $("galdoc").click();
  }}));
  $("bar").style.width = p.total ? (p.received / p.total * 100) + "%" : "0";
  // Chỉ hiện SỐ ĐÃ NHẬN, không hiện "/tổng" — tổng gồm slot tuỳ chọn dễ làm công dân
  // tưởng còn thiếu (chốt 2026-08-02). Đếm TỔNG tệp (files_count), không chỉ giấy bắt buộc.
  if (activeUploads > 0 && !p.complete) {{
    renderUploadingStatus();
  }} else {{
    $("stat").textContent = p.complete
      ? `✅ Đã gửi ${{got}} tệp — hệ thống đang xử lý, công dân quay lại máy tính nhé.`
      : `Đã nhận ${{got}} tệp` + (p.unknown ? ` · ${{p.unknown}} tệp chưa nhận ra loại` : "");
  }}
  if (p.complete) {{
    $("gallery").disabled = true; $("pdfBtn").disabled = true;
    $("scanBtn").disabled = true; $("finish").disabled = true;
    document.querySelectorAll(".snap").forEach(b => b.remove());
    khoaDaGui = true;
  }} else if (khoaDaGui) {{
    // Cán bộ bấm "Điều chỉnh giấy tờ" → BE mở lại CÙNG phiên (complete=false): mở khoá để gửi thêm.
    $("gallery").disabled = false; $("pdfBtn").disabled = false;
    $("scanBtn").disabled = false; $("finish").disabled = false;
    khoaDaGui = false;
  }}
  return true;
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

async function upload(files, hint, scanTiming = null, nguon = "") {{
  if (!files.length) return false;
  activeUploads += 1;
  inFlightFileCount += files.length;
  uploadGeneration += 1;
  let succeeded = false;
  renderUploadingStatus();
  try {{
    const t0 = Date.now();
    const fd = new FormData();
    const tep = [];
    for (const f of files) {{
      const isPdf = f.type === "application/pdf" || /[.]pdf$/i.test(f.name || "");
      const tNen = Date.now();
      const out = await nenTruocKhiGui(f, isPdf);
      tep.push({{ nen_ms: Date.now() - tNen, kb_goc: Math.round((f.size || 0) / 1024), kb_nen: Math.round((out.size || 0) / 1024), bo_nen: nenQuaHan.has(f) ? 1 : undefined }});
      fd.append("files", out, isPdf ? (f.name || "tai-lieu.pdf") : tenSauNen(f.name, out, "anh.jpg"));
    }}
    if (hint) fd.append("doc_key", hint);
    // Số đo phía điện thoại (nén, số lần gửi, cấu hình máy) đi kèm lượt tải → máy chủ ghi vào lượt phân loại.
    const soDo = {{
      ...(scanTiming || {{}}), nguon: scanTiming ? "scan" : nguon, tep,
      nen_ms: tep.reduce((s, x) => s + x.nen_ms, 0),
      cpu: navigator.hardwareConcurrency || undefined,
      ram_mb: navigator.deviceMemory ? Math.round(navigator.deviceMemory * 1024) : undefined,
    }};
    // THỬ LẠI khi lỗi MẠNG hoặc lỗi máy chủ (5xx). Trước đây hỏng một lần là tệp mất luôn —
    // trang này gửi ngay lúc chụp nên không có khay để công dân bấm gửi lại. 4G ở quầy hay
    // chớp, và cổng cũng có lúc 5xx nhất thời.
    // KHÔNG thử lại với 4xx (tệp sai định dạng, quá nặng, phiên hết hạn): thử lại cũng hỏng.
    const MAX_TRIES = 3;
    let r = null, lastDetail = "";
    for (let attempt = 1; attempt <= MAX_TRIES; attempt++) {{
      fd.set("scan_timing", JSON.stringify({{ ...soDo, lan_gui: attempt, truoc_gui_ms: Date.now() - t0 }}));
      try {{
        r = await uploadFetch("/files", {{ method: "POST", body: fd }});
      }} catch (_) {{
        r = null;   // lỗi mạng
      }}
      if (r && r.ok) break;
      if (r && r.status >= 400 && r.status < 500) {{
        const e = await r.json().catch(() => null);
        $("stat").textContent = "⚠️ " + ((e && e.detail) || "Gửi tệp lỗi, công dân thử lại nhé.");
        return false;
      }}
      lastDetail = r ? `máy chủ báo lỗi ${{r.status}}` : "mất mạng";
      if (attempt < MAX_TRIES) {{
        $("stat").textContent = `⏳ ${{lastDetail}} — tôi đang gửi lại (${{attempt}}/${{MAX_TRIES - 1}})…`;
        await new Promise((ok) => setTimeout(ok, 1500 * attempt));
      }}
    }}
    if (!r || !r.ok) {{
      $("stat").textContent = `⚠️ Chưa gửi được tệp (${{lastDetail}}) — công dân chụp lại giúp tôi nhé.`;
      return false;
    }}
    const data = await r.json();
    render(data.progress, {{ source: "upload" }});
    const unknown = (data.accepted || []).filter(a => !a.doc_key);
    $("unknowns").innerHTML = unknown.length
      ? `<div class="warn">⚠️ ${{unknown.length}} tệp chưa nhận ra loại giấy tờ — công dân chụp lại rõ hơn, đủ 4 góc giúp tôi nhé.</div>`
      : "";
    succeeded = true;
    return true;
  }} catch (_) {{
    // Lỗi ngoài vòng gửi (nén ảnh, dựng FormData) — vòng thử lại ở trên đã lo phần mạng.
    $("stat").textContent = "⚠️ Chưa chuẩn bị được tệp để gửi, công dân thử lại nhé.";
    return false;
  }} finally {{
    activeUploads = Math.max(0, activeUploads - 1);
    inFlightFileCount = Math.max(0, inFlightFileCount - files.length);
    if (activeUploads > 0) renderUploadingStatus();
    else if (succeeded && lastProgress) render(lastProgress, {{ source: "upload-finished" }});
  }}
}}

$("cam").addEventListener("change", (e) => {{ track(upload([...e.target.files], hintKey, null, "camera")); e.target.value = ""; hintKey = ""; }});
$("galdoc").addEventListener("change", (e) => {{ track(upload([...e.target.files], hintKey, null, "thu_vien")); e.target.value = ""; hintKey = ""; }});
$("gal").addEventListener("change", (e) => {{ track(upload([...e.target.files], "", null, "thu_vien")); e.target.value = ""; }});
$("pdf").addEventListener("change", (e) => {{ track(upload([...e.target.files], "", null, "pdf")); e.target.value = ""; }});
$("gallery").addEventListener("click", () => $("gal").click());
$("pdfBtn").addEventListener("click", () => $("pdf").click());

// ── Scan tài liệu: runtime camera-first + fallback — chụp thủ công, xem lại, ghép 1 PDF ──
// getUserMedia bắt buộc secure context. HTTP/máy cũ/Zalo iOS vẫn dùng input camera native.
const SCAN_MSG = {{
  starting: "Đang mở camera…",
  searching: "Đưa một giấy tờ vào khung rồi bấm Chụp",
  "move-closer": "Đưa giấy tờ lại gần hơn",
  "hold-still": "Căn đủ bốn góc giấy tờ",
  locked: "Khung đã rõ — bấm Chụp",
  error: "Lỗi camera/bộ quét",
}};
let scanner = null;
let scanMode = "native";
let pendingImageId = "";
let viewImageId = "";
let pdfLibLoading = null;

const userAgent = navigator.userAgent || "";
// iPadOS có thể tự nhận là Macintosh khi bật giao diện desktop; maxTouchPoints giúp
// màn hướng dẫn Safari vẫn xuất hiện đúng trên iPad dùng trình duyệt nhúng của Zalo.
const isIOS = /iPad|iPhone|iPod/i.test(userAgent)
  || (/Macintosh/i.test(userAgent) && Number(navigator.maxTouchPoints || 0) > 1);
const isZaloIOS = /zalo/i.test(userAgent) && isIOS;
if (window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia && !isZaloIOS) {{
  $("scanBtn").style.display = "";
  loadScanic();   // nạp widget scanic hosted (nếu bật) → bộ quét CHÍNH; lỗi thì rơi về local
}} else if (isZaloIOS) {{
  $("zaloSafariGuide").style.display = "flex";
  $("uploadWorkspace").hidden = true;
  $("hint").textContent = "Công dân mở trang bằng Safari theo hai bước bên dưới để chụp và scan giấy tờ ổn định hơn ạ.";
}}

function scanImages() {{
  return scanner && typeof scanner.getImages === "function" ? scanner.getImages() : [];
}}

function scanStateMessage(scanState) {{
  if ((scanMode === "native" || scanMode === "snapshot") && (scanState === "ready" || scanState === "searching")) {{
    return "Căn giấy tờ ngay ngắn trong màn hình rồi bấm Chụp";
  }}
  return SCAN_MSG[scanState] || "";
}}

function loadPdfLib() {{
  if (window.PDFLib) return Promise.resolve();
  if (!pdfLibLoading) {{
    pdfLibLoading = new Promise((resolve, reject) => {{
      const s = document.createElement("script");
      s.src = "/static/mobile/handfree/vendor/pdf-lib.min.js";
      s.onload = resolve;
      s.onerror = () => reject(new Error("Không tải được thư viện tạo PDF"));
      document.head.appendChild(s);
    }});
  }}
  return pdfLibLoading;
}}

function updateScanCount() {{
  const count = scanImages().length;
  $("scanCnt").textContent = count + " trang";
  $("scanDone").textContent = count ? `✓ Xong (${{count}})` : "✕ Đóng";
}}

function renderThumbs() {{
  const wrap = $("scanThumbs");
  wrap.innerHTML = "";
  scanImages().forEach((image) => {{
    const th = document.createElement("div"); th.className = "th";
    const img = document.createElement("img"); img.src = image.url;
    img.addEventListener("click", () => openThumb(image.id));
    const del = document.createElement("button"); del.className = "del"; del.textContent = "×";
    del.addEventListener("click", () => {{
      scanner.removeImage(image.id);
      renderThumbs(); updateScanCount();
    }});
    th.append(img, del); wrap.appendChild(th);
  }});
}}

async function openScanner() {{
  $("scanWrap").classList.add("on");
  document.body.style.overflow = "hidden";
  $("scanHint").textContent = "Đang tải bộ quét…";
  loadPdfLib().catch((e) => console.warn("[TLND scan] pdf-lib:", e));
  try {{
    if (!scanner) {{
      const mod = await import("/static/mobile/handfree/scanner/index.js");
      scanner = mod.createDocumentScanner({{
        video: $("scanVideo"),
        overlayCanvas: $("scanCanvas"),
        mode: "auto",
        performance: {{ warmup: true, adaptive: true }},
        tuning: {{ autoCapture: false }},
      }});
      scanner.on("statechange", ({{ state: scanState }}) => {{
        const message = scanStateMessage(scanState);
        if (message) $("scanHint").textContent = message;
      }});
      scanner.on("modechange", ({{ mode, reason }}) => {{
        scanMode = mode;
        console.info("[TLND scan] mode:", mode, reason);
        if (mode === "native" || mode === "snapshot") {{
          $("scanHint").textContent = "Căn giấy tờ ngay ngắn trong màn hình rồi bấm Chụp";
        }}
      }});
      scanner.on("performance", (metrics) => {{
        console.debug("[TLND scan] performance:", metrics);
      }});
      scanner.on("error", ({{ phase, error }}) => {{
        console.error("[TLND scan]", phase, error && error.code ? error.code : "", error);
        // Lỗi detector là lỗi enhancement: runtime tự hạ mode, camera vẫn tiếp tục.
        if (phase === "camera") $("scanHint").textContent = "Không mở được camera. Công dân dùng nút Chụp ảnh nhé.";
        if (phase === "capture") $("scanHint").textContent = "Chưa chụp được, công dân căn lại giấy tờ nhé.";
      }});
    }}
    await scanner.start();
  }} catch (e) {{
    console.error("[TLND scan] open:", e);
    $("scanHint").textContent = "Không mở được camera. Công dân dùng nút Chụp ảnh nhé.";
  }}
}}

async function takeShot() {{
  if (!scanner) return;
  $("scanShot").disabled = true;
  try {{
    let res = await scanner.capture();
    // scanic ưu tiên crop theo bốn góc nhưng giấy bóng, nền ít tương phản hoặc tài liệu nằm
    // ngoài khung có thể khiến detector trả null. Đây chỉ là lỗi enhancement: vẫn phải cho
    // công dân chụp toàn bộ frame, không bắt họ căn lại cho tới khi detector nhận ra.
    if ((!res || !res.blob) && scanMode === "scanic" && typeof scanner.switchMode === "function") {{
      console.info("[TLND scan] không detect được khung, fallback chụp toàn frame");
      $("scanHint").textContent = "Chưa nhận ra khung — đang chụp toàn bộ ảnh…";
      await scanner.switchMode("native");
      res = await scanner.capture();
      // Sau khi đã lưu ảnh fallback, trả runtime về auto để trang kế tiếp vẫn được crop nếu
      // detector nhận ra; CaptureStore đã giữ ảnh vừa chụp nên đổi mode không làm mất ảnh.
      if (res && res.blob) {{
        scanner.switchMode("auto").catch((e) => console.debug("[TLND scan] restore auto:", e));
      }}
    }}
    const images = scanImages();
    const image = images.length ? images[images.length - 1] : null;
    if (res && res.blob && image) showPreview(image);
    else $("scanHint").textContent = "Chưa chụp được ảnh, công dân thử lại nhé.";
  }} catch (e) {{
    console.warn("[TLND scan] capture:", e);
    $("scanHint").textContent = "Chưa chụp được ảnh, công dân thử lại nhé.";
  }} finally {{
    if (!pendingImageId) $("scanShot").disabled = false;
  }}
}}

function showPreview(image) {{
  pendingImageId = image.id; viewImageId = "";
  $("scanPrevImg").src = image.url;
  $("scanPreview").classList.remove("view");
  $("scanPreview").classList.add("on");
  $("scanShot").disabled = true;
  $("scanDone").disabled = true;
}}

function openThumb(id) {{
  const image = scanImages().find((item) => item.id === id);
  if (!image) return;
  pendingImageId = ""; viewImageId = id;
  $("scanPrevImg").src = image.url;
  $("scanPreview").classList.add("on", "view");
  $("scanShot").disabled = true;
  $("scanDone").disabled = true;
}}

function closePreview(discardPending = false) {{
  if (discardPending && pendingImageId && scanner) scanner.removeImage(pendingImageId);
  $("scanPrevImg").src = "";
  pendingImageId = ""; viewImageId = "";
  $("scanPreview").classList.remove("on", "view");
  $("scanShot").disabled = false;
  $("scanDone").disabled = false;
  renderThumbs(); updateScanCount();
}}

function deleteViewShot() {{
  if (viewImageId && scanner) scanner.removeImage(viewImageId);
  closePreview(false);
}}

function useShot() {{
  const image = scanImages().find((item) => item.id === pendingImageId);
  if (image) nenTrang(image.blob);
  closePreview(false);
}}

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
  closePreview(false);
  $("scanWrap").classList.remove("on");
  document.body.style.overflow = "";
}}

// Mỗi lượt scan là một giấy tờ nhiều trang. Chỉ sau khi ghép PDF thành công mới upload
// để backend OCR/phân loại đúng một đơn vị tài liệu; lỗi ghép/gửi thì giữ ảnh để bấm lại.
async function finishScan() {{
  const images = scanImages();
  if (!images.length) {{ closeScanner(); return; }}
  $("scanDone").disabled = true;
  $("scanShot").disabled = true;
  $("scanHint").textContent = "Đang tạo và gửi PDF…";
  try {{
    const t0 = Date.now();
    const pdfBlob = await imagesToPdf(images.map((image) => image.blob));
    const pdf = new File([pdfBlob], `scan-${{Date.now()}}.pdf`, {{ type: "application/pdf" }});
    pdfDaNen.add(pdf);
    const trangBoNen = images.filter((image) => nenQuaHan.has(image.blob)).length;
    const job = upload([pdf], "", {{ bo_quet: "local", so_trang: images.length, nen_ghep_ms: Date.now() - t0, trang_bo_nen: trangBoNen }});
    track(job);
    const ok = await job;
    if (!ok) {{
      $("scanHint").textContent = "Chưa gửi được PDF — kiểm tra mạng rồi bấm Xong lại nhé.";
      return;
    }}
    scanner.clearImages();
    renderThumbs(); updateScanCount();
    closeScanner();
  }} catch (e) {{
    console.error("[TLND scan] PDF:", e);
    $("scanHint").textContent = "Chưa tạo được PDF — ảnh vẫn còn, công dân bấm Xong lại nhé.";
  }} finally {{
    $("scanDone").disabled = false;
    $("scanShot").disabled = false;
  }}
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

// PRIMARY: mở widget Trường → chờ ảnh enhanced → gộp 1 PDF → UPLOAD ngay (upload/track như handfree).
async function openScanicWidget() {{
  scanicSeq += 1;
  const ref = SID + "-" + scanicSeq;   // phiên scanic riêng cho lượt quét này
  scanicEnh.clear();
  scanicCollecting = true;
  loadPdfLib().catch((e) => console.warn("[TLND scan] pdf-lib:", e));
  // Widget nạp từ gốc chính mà mở lỗi → thử API gốc dự phòng một lần; hết gốc mới về bộ quét local.
  const bases = scanicBase === SCANIC_BASES[0] ? SCANIC_BASES : [scanicBase];
  let images = null;
  for (const base of bases) {{
    try {{
      const res = await scanicCam.open({{ apiUrl: base + "/api", clientRef: ref }});
      images = (res && res.images) || [];
      break;
    }} catch (e) {{
      console.warn("[TLND scan] scanic mở lỗi tại " + base, e);
    }}
  }}
  if (images === null) {{
    scanicCollecting = false;
    console.warn("[TLND scan] scanic lỗi ở mọi gốc → dùng bộ quét local");
    return openScanner();               // fallback ngay
  }}
  if (!images.length) {{ scanicCollecting = false; return; }}  // bấm Xong mà chưa chụp
  $("stat").textContent = "⏳ Đang xử lý ảnh…";
  // Chờ enhanced cho các ảnh xác định id (≤15s); id nào thiếu thì dùng ảnh cropped của open().
  const ids = images.map((im) => im && im.id).filter(Boolean);
  const t0 = Date.now();
  while (ids.length && ids.some((id) => !scanicEnh.has(id)) && Date.now() - t0 < 15000) {{
    await new Promise((r) => setTimeout(r, 300));
  }}
  scanicCollecting = false;
  // Theo THỨ TỰ trang: ưu tiên enhanced (theo id); thiếu → ảnh cropped im.blob của open().
  const blobs = images.map((im) => (im && im.id && scanicEnh.get(im.id)) || (im && im.blob)).filter(Boolean);
  if (!blobs.length) {{ $("stat").textContent = "⚠️ Chưa lấy được ảnh scan, công dân thử lại nhé."; return; }}
  try {{
    const t1 = Date.now();
    const pdfBlob = await imagesToPdf(blobs);
    const pdf = new File([pdfBlob], `scan-${{Date.now()}}.pdf`, {{ type: "application/pdf" }});
    pdfDaNen.add(pdf);
    const timing = {{ bo_quet: "scanic", so_trang: blobs.length, cho_lam_net_ms: t1 - t0, nen_ghep_ms: Date.now() - t1,
                     trang_bo_nen: blobs.filter((b) => nenQuaHan.has(b)).length }};
    const ok = await track(upload([pdf], "", timing));   // upload NGAY như finishScan handfree
    if (!ok) $("stat").textContent = "⚠️ Chưa gửi được PDF — kiểm tra mạng rồi thử lại nhé.";
  }} catch (e) {{
    console.warn("[TLND scan] gộp PDF lỗi", e);
    $("stat").textContent = "⚠️ Chưa tạo được PDF, công dân thử lại nhé.";
  }}
}}

// Bấm Scan: có scanic hosted sẵn sàng → dùng CHÍNH; ngược lại → scanner local (fallback).
$("scanBtn").addEventListener("click", () => {{
  if (scanReady && scanicCam) openScanicWidget();
  else openScanner();
}});
$("scanShot").addEventListener("click", takeShot);
$("scanUse").addEventListener("click", useShot);
$("scanRetake").addEventListener("click", () => closePreview(true));
$("scanViewClose").addEventListener("click", () => closePreview(false));
$("scanViewDel").addEventListener("click", deleteViewShot);
$("scanDone").addEventListener("click", finishScan);
window.addEventListener("beforeunload", () => {{ if (scanner) scanner.stop(); }});

$("finish").addEventListener("click", async () => {{
  const btn = $("finish");
  btn.disabled = true;
  $("stat").textContent = "⏳ Đang gửi nốt tệp, chờ chút…";
  try {{ await Promise.allSettled(pending); }} catch (_) {{}}   // ĐỢI mọi upload xong rồi mới chốt
  const r = await uploadFetch("/complete", {{ method: "POST" }});
  const data = await r.json().catch(() => null);
  if (!r.ok || !data) {{
    $("stat").textContent = "⚠️ Chưa gửi được hồ sơ, công dân kiểm tra mạng rồi thử lại nhé.";
    btn.disabled = false;
    return;
  }}
  if (data.ok === false) {{   // BE báo chưa có ảnh (đua sót) → mở lại nút cho bấm lại
    $("stat").textContent = "⚠️ " + (data.detail || "Chưa nhận được tệp — công dân thử lại nhé.");
    btn.disabled = false;
    return;
  }}
  if (data.progress) render(data.progress, {{ source: "complete" }});
  else await refresh();
}});

// WS realtime (đồng bộ với sidebar); rớt thì polling 3s.
try {{
  const ws = new WebSocket(
    `${{location.protocol === "https:" ? "wss" : "ws"}}://${{location.host}}/ws/assistant/document-sessions/${{SID}}?role=mobile`,
    ["tlnd-upload", `tlnd-token.${{UPLOAD_TOKEN}}`],
  );
  ws.onmessage = (ev) => {{ try {{ const d = JSON.parse(ev.data); if (d.docs) render(d, {{ source: "ws" }}); }} catch (_) {{}} }};
  ws.onclose = () => setInterval(refresh, 3000);
}} catch (_) {{ setInterval(refresh, 3000); }}

// Mở lại phiên không đẩy sự kiện xuống WS, và quét lại QR cũ trên iPhone chỉ đưa tab cũ lên trước (không tải lại
// trang) → đang khoá vì đã gửi thì tự hỏi lại server: ngay khi tab hiện lại, và 5 giây/lần lúc tab đang mở.
document.addEventListener("visibilitychange", () => {{ if (!document.hidden && khoaDaGui) refresh(); }});
window.addEventListener("pageshow", () => {{ if (khoaDaGui) refresh(); }});
setInterval(() => {{ if (khoaDaGui && !document.hidden) refresh(); }}, 5000);

refresh();
</script>
</body>
</html>"""
