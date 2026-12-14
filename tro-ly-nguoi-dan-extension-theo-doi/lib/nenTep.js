// Nén giấy tờ TRƯỚC KHI GỬI lên máy chủ. MỘT bản dùng chung, chép giống hệt từng byte ở 3 nơi (test so sánh):
//   tro-ly-nguoi-dan-extension/lib/nenTep.js · auto-fill-hcc-extension/lib/nenTep.js ·
//   auto-fill-hcc-backend/app/upload_session/static/nen-tep.js (2 trang điện thoại tải /static/nen-tep.js).
// Ở handfree bản gửi lên cũng là bản đính lên cổng, nên chỉ ra JPEG/PDF (cổng nhận), không ra WebP.
//
// Ảnh: thu cạnh dài về 2000 px (OCR đọc trang ~200 DPI, đo trên tệp thật không lệch chữ) → tùy chọn làm giấy tờ
// (cắt viền khi chắc chắn không mất nội dung, làm phẳng bóng/nền) → dò chất lượng JPEG cao nhất mà tệp ≤ mục tiêu,
// không xuống dưới sàn 0,55 (giữ chữ nhỏ, dấu đỏ). Không đổi màu sang xám/đen trắng (mất màu con dấu).
// PDF: chỉ thay ảnh JPEG bên trong (RGB/xám, không mặt nạ) bằng bản nén cùng cách; bỏ qua PDF có chữ ký số
// (ghi lại là hỏng chữ ký) và PDF mã hóa. Nén ra nặng hơn hoặc lỗi bất kỳ → gửi bản gốc.
// Phần nhận diện viền chép từ KNM_Scan_Server_v1.0.0/dist/scan-engine.mjs (detectDocument và các hàm phụ).
// PDF cần window.PDFLib (pdf-lib) đã nạp; thiếu thì PDF gửi nguyên.
const NenTep = (() => {
  "use strict";
  const cfg = {
    mucTieu: 300 * 1000,   // byte mỗi ảnh/trang
    canhDai: 2000,         // px cạnh dài tối đa
    chatLuongCao: 0.85,
    chatLuongSan: 0.55,
    soLanDo: 6,
    pdfToiThieu: 500 * 1000, // PDF nhỏ hơn mức này gửi nguyên
    lamPhang: 0,           // 0..1 — kéo nền tối/bóng đổ về trắng. Tắt: đo trên 70 ảnh trace không nhỏ thêm mà đổi màu ảnh đính
  };

  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const distance = (a, b) => Math.hypot(b.x - a.x, b.y - a.y);
  const cross = (a, b, c) => (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
  const polygonArea = (p) => Math.abs(p.reduce((s, a, i) => { const b = p[(i + 1) % p.length]; return s + a.x * b.y - b.x * a.y; }, 0)) / 2;

  // ── Nhận diện viền (KNM scan-engine.mjs) ──────────────────────────────────────────────────────────────────
  function orderCorners(points) {
    const center = points.reduce((a, p) => ({ x: a.x + p.x / 4, y: a.y + p.y / 4 }), { x: 0, y: 0 });
    const p = points.map((q) => ({ x: +q.x, y: +q.y })).sort((a, b) => Math.atan2(a.y - center.y, a.x - center.x) - Math.atan2(b.y - center.y, b.x - center.x));
    let first = 0;
    for (let i = 1; i < 4; i++) if (p[i].x + p[i].y < p[first].x + p[first].y) first = i;
    return p.slice(first).concat(p.slice(0, first));
  }
  function validateQuad(corners, width, height) {
    if (corners.some((p) => p.x < -0.01 || p.y < -0.01 || p.x > width - 1 + 0.01 || p.y > height - 1 + 0.01)) return { valid: false, area: 0 };
    const signs = corners.map((p, i) => cross(p, corners[(i + 1) % 4], corners[(i + 2) % 4]));
    if (signs.some((v) => Math.abs(v) < 0.1) || !(signs.every((v) => v > 0) || signs.every((v) => v < 0))) return { valid: false, area: 0 };
    const area = polygonArea(corners);
    if (area < Math.max(16, width * height * 0.00005) || corners.some((p, i) => distance(p, corners[(i + 1) % 4]) < 3)) return { valid: false, area };
    return { valid: true, area };
  }
  function boxBlur(data, width, height, radius = 2) {
    const r = Math.max(1, Math.round(radius)), tmp = new Uint8Array(data.length), out = new Uint8Array(data.length);
    for (let y = 0; y < height; y++) {
      const row = y * width; let sum = 0;
      for (let i = -r; i <= r; i++) sum += data[row + clamp(i, 0, width - 1)];
      for (let x = 0; x < width; x++) { tmp[row + x] = Math.round(sum / (2 * r + 1)); sum += data[row + clamp(x + r + 1, 0, width - 1)] - data[row + clamp(x - r, 0, width - 1)]; }
    }
    for (let x = 0; x < width; x++) {
      let sum = 0; for (let i = -r; i <= r; i++) sum += tmp[clamp(i, 0, height - 1) * width + x];
      for (let y = 0; y < height; y++) { out[y * width + x] = Math.round(sum / (2 * r + 1)); sum += tmp[clamp(y + r + 1, 0, height - 1) * width + x] - tmp[clamp(y - r, 0, height - 1) * width + x]; }
    }
    return out;
  }
  function extremaFilter(data, width, height, radius, isMax = true) {
    const tmp = new Uint8Array(data.length), out = new Uint8Array(data.length), r = Math.max(1, Math.round(radius));
    const deque = new Int32Array(Math.max(width, height));
    const better = (a, b) => (isMax ? a >= b : a <= b);
    for (let y = 0; y < height; y++) {
      const row = y * width; let head = 0, tail = 0, right = -1;
      for (let x = 0; x < width; x++) {
        const end = Math.min(width - 1, x + r);
        while (right < end) { right++; while (tail > head && better(data[row + right], data[row + deque[tail - 1]])) tail--; deque[tail++] = right; }
        while (tail > head && deque[head] < x - r) head++;
        tmp[row + x] = data[row + deque[head]];
      }
    }
    for (let x = 0; x < width; x++) {
      let head = 0, tail = 0, right = -1;
      for (let y = 0; y < height; y++) {
        const end = Math.min(height - 1, y + r);
        while (right < end) { right++; while (tail > head && better(tmp[right * width + x], tmp[deque[tail - 1] * width + x])) tail--; deque[tail++] = right; }
        while (tail > head && deque[head] < y - r) head++;
        out[y * width + x] = tmp[deque[head] * width + x];
      }
    }
    return out;
  }
  const closeMask = (data, width, height, radius = 2) => extremaFilter(extremaFilter(data, width, height, radius, true), width, height, radius, false);
  function histogram(data) { const hist = new Uint32Array(256); for (const v of data) hist[v]++; return hist; }
  function quantile(hist, q, total) { const target = total * q; let sum = 0; for (let i = 0; i < 256; i++) { sum += hist[i]; if (sum >= target) return i; } return 255; }
  function otsu(hist, total) {
    let sum = 0; for (let i = 0; i < 256; i++) sum += i * hist[i];
    let w0 = 0, sum0 = 0, best = -1, t = 127;
    for (let i = 0; i < 255; i++) { w0 += hist[i]; sum0 += i * hist[i]; if (!w0 || w0 === total) continue; const d = sum0 / w0 - (sum - sum0) / (total - w0), v = w0 * (total - w0) * d * d; if (v > best) { best = v; t = i; } }
    return t;
  }
  function sobel(data, width, height) {
    const out = new Uint8Array(data.length);
    for (let y = 1; y < height - 1; y++) for (let x = 1; x < width - 1; x++) {
      const i = y * width + x, a = data[i - width - 1], b = data[i - width], c = data[i - width + 1], d = data[i - 1], f = data[i + 1], g = data[i + width - 1], h = data[i + width], j = data[i + width + 1];
      out[i] = Math.min(255, Math.round(Math.hypot(-a + c - 2 * d + 2 * f - g + j, -a - 2 * b - c + g + 2 * h + j) / 4));
    }
    return out;
  }
  function convexHull(points) {
    points.sort((a, b) => a.x - b.x || a.y - b.y);
    const lower = [], upper = [];
    for (const p of points) { while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], p) <= 0) lower.pop(); lower.push(p); }
    for (let i = points.length - 1; i >= 0; i--) { const p = points[i]; while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], p) <= 0) upper.pop(); upper.push(p); }
    lower.pop(); upper.pop(); return lower.concat(upper);
  }
  function hullToQuad(hull) {
    if (hull.length < 4) return null;
    const p = hull.slice();
    while (p.length > 4) {
      let smallest = Infinity, index = -1;
      for (let i = 0; i < p.length; i++) {
        const loss = Math.abs(cross(p[(i + p.length - 1) % p.length], p[i], p[(i + 1) % p.length]));
        if (loss < smallest) { smallest = loss; index = i; }
      }
      p.splice(index, 1);
    }
    return orderCorners(p);
  }
  function components(mask, width, height, minCount, maxCount = 18) {
    const visited = new Uint8Array(mask.length), queue = new Int32Array(mask.length), result = [];
    for (let start = 0; start < mask.length; start++) {
      if (!mask[start] || visited[start]) continue;
      let head = 0, tail = 1; queue[0] = start; visited[start] = 1;
      let minX = width, minY = height, maxX = 0, maxY = 0;
      while (head < tail) {
        const index = queue[head++], x = index % width, y = (index / width) | 0;
        if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y;
        for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
          if (!dx && !dy) continue; const nx = x + dx, ny = y + dy; if (nx < 0 || nx >= width || ny < 0 || ny >= height) continue;
          const n = ny * width + nx; if (mask[n] && !visited[n]) { visited[n] = 1; queue[tail++] = n; }
        }
      }
      if (tail >= minCount && (maxX - minX) * (maxY - minY) > width * height * 0.025) {
        const rowMin = new Int32Array(height).fill(width), rowMax = new Int32Array(height).fill(-1);
        for (let i = 0; i < tail; i++) { const index = queue[i], x = index % width, y = (index / width) | 0; if (x < rowMin[y]) rowMin[y] = x; if (x > rowMax[y]) rowMax[y] = x; }
        const boundary = []; for (let y = minY; y <= maxY; y++) { if (rowMax[y] >= 0) { boundary.push({ x: rowMin[y], y }); if (rowMax[y] !== rowMin[y]) boundary.push({ x: rowMax[y], y }); } }
        result.push({ count: tail, boundary });
        result.sort((a, b) => b.count - a.count); if (result.length > maxCount) result.length = maxCount;
      }
    }
    return result;
  }
  const pointSample = (data, width, height, x, y) => data[clamp(Math.round(y), 0, height - 1) * width + clamp(Math.round(x), 0, width - 1)];
  function scoreQuad(q, component, kind, gray, gradient, width, height) {
    const valid = validateQuad(q, width, height); if (!valid.valid) return null;
    const fraction = valid.area / (width * height); if (fraction < 0.065 || fraction > 0.965) return null;
    const edgeLengths = q.map((p, i) => distance(p, q[(i + 1) % 4]));
    if (Math.min(...edgeLengths) < Math.min(width, height) * 0.1) return null;
    const angleCos = q.map((p, i) => { const a = q[(i + 3) % 4], b = q[(i + 1) % 4]; return ((a.x - p.x) * (b.x - p.x) + (a.y - p.y) * (b.y - p.y)) / (distance(a, p) * distance(b, p)); });
    if (angleCos.some((c) => Math.abs(c) > 0.9)) return null;
    const touching = q.filter((p) => p.x < 3 || p.y < 3 || p.x > width - 4 || p.y > height - 4).length;
    if (touching >= 3) return null;
    const offset = Math.max(3, Math.min(width, height) * 0.012);
    let totalContrast = 0, totalSupport = 0, validSides = 0, minContrast = Infinity;
    const sideContrasts = [];
    for (let e = 0; e < 4; e++) {
      const a = q[e], b = q[(e + 1) % 4], len = edgeLengths[e], nx = -(b.y - a.y) / len, ny = (b.x - a.x) / len;
      let contrast = 0, support = 0, n = 0;
      for (let k = 2; k <= 18; k++) {
        const t = k / 20, x = a.x + (b.x - a.x) * t, y = a.y + (b.y - a.y) * t;
        const outX = x - nx * offset, outY = y - ny * offset;
        if (outX < 1 || outY < 1 || outX > width - 2 || outY > height - 2) continue;
        contrast += Math.abs(pointSample(gray, width, height, x + nx * offset, y + ny * offset) - pointSample(gray, width, height, outX, outY));
        let strongest = 0;
        for (let d = -3; d <= 3; d++) strongest = Math.max(strongest, pointSample(gradient, width, height, x + nx * d, y + ny * d));
        support += Math.min(1, strongest / 35); n++;
      }
      if (n) { const c = contrast / n; sideContrasts.push(c); totalContrast += c; totalSupport += support / n; minContrast = Math.min(minContrast, c); validSides++; }
    }
    if (validSides < 3) return null;
    const meanContrast = totalContrast / validSides, boundarySupport = totalSupport / validSides;
    if (meanContrast < 4 || boundarySupport < 0.11 || sideContrasts.filter((c) => c >= 7).length < 3) return null;
    const solidity = Math.min(1, component.count / valid.area);
    if (kind === "segment" && solidity < 0.56) return null;
    const center = q.reduce((a, p) => ({ x: a.x + p.x / 4, y: a.y + p.y / 4 }), { x: 0, y: 0 });
    const centrality = 1 - Math.min(1, Math.hypot(center.x - width / 2, center.y - height / 2) / (Math.hypot(width, height) / 2));
    const geometry = 1 - angleCos.reduce((s, c) => s + Math.abs(c), 0) / 4;
    const sizeScore = Math.min(1, Math.sqrt(fraction / 0.58));
    const contrastScore = clamp(meanContrast / 60, 0, 1), allEdges = clamp(minContrast / 24, 0, 1);
    let score = 0.21 * contrastScore + 0.16 * boundarySupport + 0.16 * geometry + 0.16 * sizeScore + 0.09 * centrality + 0.13 * allEdges + 0.09 * (kind === "segment" ? solidity : 0.85);
    if (touching) score -= 0.06 * touching;
    return { score, fraction, corners: q };
  }
  // gray/width/height: ảnh xám đã thu nhỏ (≤ ~850 px). Trả { corners, confidence } theo tọa độ ảnh xám, hoặc null.
  function detectDocument(gray0, width, height) {
    const gray = boxBlur(gray0, width, height, 1), hist = histogram(gray), count = gray.length;
    let sum = 0, sum2 = 0; for (let i = 0; i < 256; i++) { sum += i * hist[i]; sum2 += i * i * hist[i]; }
    const mean = sum / count, std = Math.sqrt(Math.max(0, sum2 / count - mean * mean));
    if (std < 4) return null;
    const gradient = sobel(gray, width, height), candidates = [];
    const thresholds = [otsu(hist, count), Math.round(mean + 0.12 * std), quantile(hist, 0.68, count), quantile(hist, 0.85, count)];
    const seen = new Set();
    for (const rawThreshold of thresholds) {
      const t = clamp(rawThreshold, 8, 247); if (seen.has(t)) continue; seen.add(t);
      for (const bright of [true, false]) {
        const mask = new Uint8Array(count); for (let i = 0; i < count; i++) mask[i] = (bright ? gray[i] > t : gray[i] < t) ? 255 : 0;
        for (const comp of components(closeMask(mask, width, height, 2), width, height, Math.max(70, count * 0.035), 8)) {
          const quad = hullToQuad(convexHull(comp.boundary)); if (!quad) continue;
          const scored = scoreQuad(quad, comp, "segment", gray, gradient, width, height); if (scored) candidates.push(scored);
        }
      }
    }
    let gsum = 0, gsum2 = 0; for (const v of gradient) { gsum += v; gsum2 += v * v; }
    const gm = gsum / count, gs = Math.sqrt(Math.max(0, gsum2 / count - gm * gm));
    for (const t of [clamp(gm + gs * 0.9, 10, 60), clamp(gm + gs * 0.5, 7, 40)]) {
      const mask = new Uint8Array(count); for (let i = 0; i < count; i++) mask[i] = gradient[i] >= t ? 255 : 0;
      for (const comp of components(closeMask(mask, width, height, 2), width, height, Math.max(60, count * 0.001), 14)) {
        const quad = hullToQuad(convexHull(comp.boundary)); if (!quad) continue;
        const scored = scoreQuad(quad, comp, "edge", gray, gradient, width, height); if (scored) candidates.push(scored);
      }
    }
    candidates.sort((a, b) => b.score - a.score);
    const best = candidates[0]; if (!best || best.score < 0.53) return null;
    let confidence = clamp(best.score, 0.15, 0.96);
    const distinct = candidates.find((c) => c !== best && c.corners.reduce((s, p, i) => s + distance(p, best.corners[i]), 0) / 4 > Math.min(width, height) * 0.08);
    if (distinct && best.score - distinct.score < 0.035) confidence = Math.min(confidence, 0.62);
    return { corners: best.corners, confidence, fraction: best.fraction };
  }

  // ── Xử lý giấy tờ (cắt viền an toàn + làm phẳng nền) ───────────────────────────────────────────────────────
  function anhXam(img, maxDim) {
    const { width: W, height: H, data: src } = img;
    const s = Math.min(1, maxDim / Math.max(W, H));
    const width = Math.max(2, Math.round(W * s)), height = Math.max(2, Math.round(H * s));
    const data = new Uint8Array(width * height), sx = W / width, sy = H / height;
    for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
      const i = (Math.min(H - 1, Math.floor((y + 0.5) * sy)) * W + Math.min(W - 1, Math.floor((x + 0.5) * sx))) * 4;
      data[y * width + x] = Math.round(src[i] * 0.2126 + src[i + 1] * 0.7152 + src[i + 2] * 0.0722);
    }
    return { data, width, height, sx, sy };
  }
  // Tỉ lệ điểm có nét (chữ, mép, hoa văn) trong/ngoài khung chữ nhật — để biết ngoài viền còn nội dung không.
  function matDoNet(g, box) {
    const { data, width, height } = g; let inN = 0, inE = 0, outN = 0, outE = 0;
    for (let y = 1; y < height - 1; y++) for (let x = 1; x < width - 1; x++) {
      const i = y * width + x, e = Math.abs(data[i - 1] - data[i + 1]) + Math.abs(data[i - width] - data[i + width]) > 40;
      if (x >= box.x0 && x <= box.x1 && y >= box.y0 && y <= box.y1) { inN++; if (e) inE++; } else { outN++; if (e) outE++; }
    }
    return { trong: inN ? inE / inN : 0, ngoai: outN ? outE / outN : 0, phanNgoai: outN / (inN + outN) };
  }
  // Khung cắt (tọa độ ảnh làm việc) hoặc null khi không chắc: chỉ cắt khi viền rõ VÀ ngoài viền gần như không có nét —
  // ảnh chụp 2 giấy tờ cạnh nhau (2 mặt CCCD…) thì tờ còn lại có chữ → không cắt, không bao giờ làm mất giấy tờ.
  function khungCat(img) {
    const g = anhXam(img, 800);
    const doc = detectDocument(g.data, g.width, g.height);
    if (!doc || doc.confidence < 0.78 || doc.fraction > 0.9) return null;
    const pad = Math.round(Math.min(g.width, g.height) * 0.02);
    const xs = doc.corners.map((p) => p.x), ys = doc.corners.map((p) => p.y);
    const box = { x0: Math.max(0, Math.floor(Math.min(...xs)) - pad), y0: Math.max(0, Math.floor(Math.min(...ys)) - pad),
      x1: Math.min(g.width - 1, Math.ceil(Math.max(...xs)) + pad), y1: Math.min(g.height - 1, Math.ceil(Math.max(...ys)) + pad) };
    const net = matDoNet(g, box);
    if (net.phanNgoai < 0.12) return null; // bỏ được quá ít, không đáng rủi ro
    if (net.ngoai > 0.02 || net.ngoai > net.trong * 0.25) return null;
    return { x: Math.round(box.x0 * g.sx), y: Math.round(box.y0 * g.sy),
      w: Math.round((box.x1 - box.x0 + 1) * g.sx), h: Math.round((box.y1 - box.y0 + 1) * g.sy) };
  }
  // Kéo vùng nền tối/bóng đổ về trắng, giữ màu (KNM enhance, tham số shadow). Lớp nền tính trên ảnh thu nhỏ rồi nội
  // suy — nền vốn trơn nên không mất gì mà nhanh hơn nhiều trên điện thoại.
  function lamPhangNen(img, muc) {
    const g = anhXam(img, 600);
    const r = clamp(Math.round(Math.min(g.width, g.height) / 90), 3, 18);
    const nen = boxBlur(extremaFilter(g.data, g.width, g.height, r, true), g.width, g.height, clamp(r * 3, 8, 48));
    const target = Math.max(180, quantile(histogram(nen), 0.85, nen.length));
    const { width: W, height: H, data } = img, gw = g.width, gh = g.height;
    for (let y = 0; y < H; y++) {
      const fy = clamp((y + 0.5) / H * gh - 0.5, 0, gh - 1), y0 = Math.floor(fy), y1 = Math.min(gh - 1, y0 + 1), ty = fy - y0;
      for (let x = 0; x < W; x++) {
        const fx = clamp((x + 0.5) / W * gw - 0.5, 0, gw - 1), x0 = Math.floor(fx), x1 = Math.min(gw - 1, x0 + 1), tx = fx - x0;
        const b = (nen[y0 * gw + x0] * (1 - tx) + nen[y0 * gw + x1] * tx) * (1 - ty) + (nen[y1 * gw + x0] * (1 - tx) + nen[y1 * gw + x1] * tx) * ty;
        const gain = 1 + muc * (clamp(target / Math.max(60, b), 1, 1.85) - 1);
        if (gain <= 1.001) continue;
        const i = (y * W + x) * 4;
        data[i] = Math.min(255, data[i] * gain); data[i + 1] = Math.min(255, data[i + 1] * gain); data[i + 2] = Math.min(255, data[i + 2] * gain);
      }
    }
  }

  // ── Mã hóa ──────────────────────────────────────────────────────────────────────────────────────────────────
  function taoCanvas(w, h) {
    if (typeof OffscreenCanvas !== "undefined") return new OffscreenCanvas(w, h);
    const c = document.createElement("canvas"); c.width = w; c.height = h; return c;
  }
  function maHoa(canvas, q) {
    if (canvas.convertToBlob) return canvas.convertToBlob({ type: "image/jpeg", quality: q });
    return new Promise((res, rej) => canvas.toBlob((b) => (b ? res(b) : rej(new Error("toBlob"))), "image/jpeg", q));
  }
  // Chất lượng JPEG cao nhất mà tệp ≤ mục tiêu; không đạt ngay ở sàn thì lấy bản ở sàn (không hạ thêm).
  async function nenTheoDungLuong(canvas) {
    const cao = await maHoa(canvas, cfg.chatLuongCao);
    if (cao.size <= cfg.mucTieu) return cao;
    let lo = cfg.chatLuongSan, hi = cfg.chatLuongCao;
    let best = await maHoa(canvas, lo);
    if (best.size > cfg.mucTieu) return best;
    for (let i = 0; i < cfg.soLanDo; i++) {
      const mid = (lo + hi) / 2, b = await maHoa(canvas, mid);
      if (b.size <= cfg.mucTieu) { best = b; lo = mid; } else hi = mid;
    }
    return best;
  }
  async function giaiMa(blob) {
    if (typeof createImageBitmap === "function") {
      try { return await createImageBitmap(blob, { imageOrientation: "from-image" }); } catch (_) { /* thử <img> */ }
    }
    if (typeof Image === "undefined") throw new Error("không giải mã được ảnh");
    const url = URL.createObjectURL(blob);
    try { const img = new Image(); img.src = url; await img.decode(); return img; } finally { URL.revokeObjectURL(url); }
  }
  // Ảnh → canvas ≤ canhDai (nền trắng cho ảnh trong suốt), xử lý giấy tờ nếu bật, rồi nén theo dung lượng.
  async function nenAnh(blob, { giayTo = true } = {}) {
    const anh = await giaiMa(blob);
    const w0 = anh.width, h0 = anh.height, canh = Math.max(w0, h0);
    if (!w0 || !h0) throw new Error("ảnh rỗng");
    // Đã nhỏ sẵn (JPEG dưới mục tiêu, không quá cạnh dài) → gửi nguyên, không mã hóa lại thêm một lần mất chất lượng.
    if (blob.size <= cfg.mucTieu && canh <= cfg.canhDai && /jpe?g/i.test(blob.type || "")) { if (anh.close) anh.close(); return blob; }
    const s = Math.min(1, cfg.canhDai / canh);
    let w = Math.max(1, Math.round(w0 * s)), h = Math.max(1, Math.round(h0 * s));
    let canvas = taoCanvas(w, h), ctx = canvas.getContext("2d", { willReadFrequently: giayTo });
    ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, w, h);
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(anh, 0, 0, w, h);
    if (anh.close) anh.close();
    if (giayTo) {
      let img = ctx.getImageData(0, 0, w, h);
      const cat = khungCat(img);
      if (cat) {
        const c2 = taoCanvas(cat.w, cat.h), x2 = c2.getContext("2d", { willReadFrequently: true });
        x2.drawImage(canvas, cat.x, cat.y, cat.w, cat.h, 0, 0, cat.w, cat.h);
        canvas = c2; ctx = x2; w = cat.w; h = cat.h;
        img = ctx.getImageData(0, 0, w, h);
      }
      if (cfg.lamPhang > 0) { lamPhangNen(img, cfg.lamPhang); ctx.putImageData(img, 0, 0); }
    }
    return nenTheoDungLuong(canvas);
  }

  // ── PDF ─────────────────────────────────────────────────────────────────────────────────────────────────────
  // Chữ ký số = trường /ByteRange (+ /Sig) băm đúng các byte hiện có; pdf-lib ghi lại cả tệp là hỏng chữ ký.
  async function coChuKySo(blob) {
    const bytes = new Uint8Array(await blob.arrayBuffer());
    let s = "";
    for (let i = 0; i < bytes.length; i += 65536) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 65536));
    return /\/ByteRange\s*\[|\/Type\s*\/Sig\b|\/DocMDP\b/.test(s);
  }
  function thayDuoc(dict, PDFLib) {
    const { PDFName, PDFArray } = PDFLib, N = (n) => PDFName.of(n);
    if (dict.lookup(N("Subtype")) !== N("Image")) return false;
    const f = dict.lookup(N("Filter"));
    if (!(f === N("DCTDecode") || (f instanceof PDFArray && f.size() === 1 && f.lookup(0) === N("DCTDecode")))) return false;
    if (["SMask", "Mask", "Decode", "ImageMask", "DecodeParms"].some((k) => dict.has(N(k)))) return false;
    const cs = dict.lookup(N("ColorSpace"));
    if (cs === N("DeviceRGB") || cs === N("DeviceGray")) return true;
    if (cs instanceof PDFArray && cs.lookup(0) === N("ICCBased")) {
      const n = cs.lookup(1) && cs.lookup(1).dict && cs.lookup(1).dict.lookup(N("N"));
      return !!n && (n.asNumber() === 1 || n.asNumber() === 3);
    }
    return false;
  }
  async function nenPdf(blob) {
    const PDFLib = typeof window !== "undefined" ? window.PDFLib : undefined;
    if (!PDFLib || blob.size <= cfg.pdfToiThieu || await coChuKySo(blob)) return null;
    const { PDFDocument, PDFName, PDFNumber, PDFRawStream } = PDFLib;
    const pdf = await PDFDocument.load(new Uint8Array(await blob.arrayBuffer()), { updateMetadata: false });
    if (pdf.isEncrypted) return null;
    let changed = false;
    // Từng ảnh một: điện thoại ít RAM, giải mã song song vài ảnh quét 3–4 nghìn px dễ treo trang.
    for (const [ref, obj] of pdf.context.enumerateIndirectObjects()) {
      if (!(obj instanceof PDFRawStream) || !thayDuoc(obj.dict, PDFLib)) continue;
      const w = obj.dict.lookup(PDFName.of("Width")), h = obj.dict.lookup(PDFName.of("Height"));
      if (!w || !h) continue;
      if (obj.contents.length <= cfg.mucTieu && Math.max(w.asNumber(), h.asNumber()) <= cfg.canhDai) continue;
      let anh;
      try { anh = await giaiMa(new Blob([obj.contents], { type: "image/jpeg" })); } catch (_) { continue; }
      const s = Math.min(1, cfg.canhDai / Math.max(anh.width, anh.height));
      const cw = Math.max(1, Math.round(anh.width * s)), ch = Math.max(1, Math.round(anh.height * s));
      const canvas = taoCanvas(cw, ch), ctx = canvas.getContext("2d");
      ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, cw, ch); ctx.imageSmoothingQuality = "high"; ctx.drawImage(anh, 0, 0, cw, ch);
      if (anh.close) anh.close();
      const out = await nenTheoDungLuong(canvas);
      if (out.size >= obj.contents.length) continue;
      obj.dict.set(PDFName.of("Width"), PDFNumber.of(cw));
      obj.dict.set(PDFName.of("Height"), PDFNumber.of(ch));
      obj.dict.set(PDFName.of("BitsPerComponent"), PDFNumber.of(8));
      obj.dict.set(PDFName.of("ColorSpace"), PDFName.of("DeviceRGB"));
      pdf.context.assign(ref, PDFRawStream.of(obj.dict, new Uint8Array(await out.arrayBuffer())));
      changed = true;
    }
    return changed ? new Blob([await pdf.save()], { type: "application/pdf" }) : null;
  }

  // ── API ─────────────────────────────────────────────────────────────────────────────────────────────────────
  async function dauTep(blob) { return new Uint8Array(await blob.slice(0, 4).arrayBuffer()); }
  // giayTo: ảnh chụp giấy tờ (cắt viền an toàn + làm phẳng nền). Mặc định bật; ảnh không phải giấy tờ thì truyền false.
  async function forUpload(blob, { giayTo = true } = {}) {
    if (!blob || !blob.size) return blob;
    try {
      const head = await dauTep(blob);
      let out = null;
      if (head[0] === 0x25 && head[1] === 0x50 && head[2] === 0x44 && head[3] === 0x46) out = await nenPdf(blob);
      else if (/^image\//i.test(blob.type || "") || head[0] === 0xff || head[0] === 0x89) out = await nenAnh(blob, { giayTo });
      return out && out.size < blob.size ? out : blob;
    } catch (_) {
      return blob;
    }
  }
  // Tên tệp khớp định dạng sau nén: ảnh PNG/HEIC… ra JPEG thì đổi đuôi (cổng và máy chủ đọc theo đuôi + loại).
  function tenTep(name, blob) {
    const ten = String(name || "");
    if (!blob || blob.type !== "image/jpeg" || /\.jpe?g$/i.test(ten)) return ten;
    return ten ? ten.replace(/\.[a-z0-9]{1,5}$/i, "") + ".jpg" : "anh.jpg";
  }
  // Cấu hình do máy chủ gửi (chỉnh mục tiêu/sàn không phải phát hành lại extension). Chỉ nhận số hợp lệ.
  function cauHinh(next) {
    for (const [k, v] of Object.entries(next || {})) if (k in cfg && Number.isFinite(Number(v))) cfg[k] = Number(v);
    return { ...cfg };
  }
  return { forUpload, tenTep, cauHinh, _khungCat: khungCat };
})();
