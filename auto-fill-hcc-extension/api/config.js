const BACKEND_URL = "http://localhost:12105";     // Backend CHÍNH (LOCAL — docker app cổng 12105, stack riêng của repo web-kiem-thu; production: https://trolyhoso-hcc-admin.tiengnoi.vn)
// Backend PHỤ (dự phòng) — điền domain server phụ để BẬT failover; để TRỐNG = tắt (chạy như cũ).
// ⚠ 2 backend PHẢI dùng chung JWT_ACCESS_SECRET/JWT_REFRESH_SECRET và có cùng tài khoản,
// nếu không khi chuyển sang phụ user sẽ bị đá ra đăng nhập lại.

// TẮT: server phụ hiện KHÁC database với server chính — chuyển sang đó thì refresh token không tồn
// tại (cán bộ bị đá ra màn đăng nhập) và hồ sơ/mốc nộp ghi lệch sang database kia. Chỉ bật lại khi
// server phụ dùng CHUNG database + JWT secret với server chính.
const BACKEND_URL_FALLBACK = "";
// Timeout mỗi request. PHẢI đủ dài cho request nặng (OCR+LLM có thể ~25s+, nhiều file lâu hơn) —
// đặt ngắn sẽ abort NHẦM khi server vẫn đang xử lý → báo "không kết nối" oan. Chỉ dùng để cắt
// server TREO thật (không phản hồi trong 100s) rồi mới chuyển sang phụ.
const BACKEND_TIMEOUT_MS = 100000;
// Sau khi backend chính lỗi, trong khoảng này ưu tiên gọi PHỤ trước (khỏi chờ chết lại mỗi lần);
// quá hạn thì thử lại CHÍNH → tự phục hồi khi chính sống lại.
const BACKEND_FAILOVER_COOLDOWN_MS = 30000;

// WS cho phiên tải ảnh QR: https→wss (http→ws). WebSocket chạy THẲNG từ popup iframe
// (không proxy qua background — SW MV3 bị kill sẽ rớt kết nối).
// LƯU Ý: phiên QR có TRẠNG THÁI (session + file nằm ở 1 server) nên GHIM vào backend chính,
// KHÔNG auto-failover giữa chừng — chính chết thì làm lại phiên trên phụ.
const WS_BASE = BACKEND_URL.replace(/^http/, "ws");
const WS_BASE_FALLBACK = BACKEND_URL_FALLBACK ? BACKEND_URL_FALLBACK.replace(/^http/, "ws") : "";

// Trang báo cáo (nút "Xem báo cáo" ở footer). Mỗi backend có FE riêng và SỐ LIỆU RIÊNG, nên phải
// mở đúng trang của backend đang chạy — mở nhầm là cán bộ xem nhầm số liệu server kia.
// URL phải KHÔNG có dấu "/" cuối: nginx khai báo `location = /thong-ke/dashboard` (exact match),
// thêm dấu "/" sẽ rơi về SPA quản trị.
const REPORT_URL_BY_BACKEND = {
  "https://trolyhoso-hcc-admin.tiengnoi.vn": "https://trolyhoso-hcc.tiengnoi.vn/thong-ke/dashboard",
  "http://localhost:12105": "http://localhost:12106/thong-ke/dashboard",
};

// chrome.storage.local: { rules, base } — luật nhận nút "Gửi hồ sơ" do BE cấp + base đang chạy.
// popup ghi (sau khi nạp /procedures), content script và background đọc; ba nơi không thấy biến
// của nhau nên phải đi qua storage. background.js khai lại chuỗi này (service worker không nạp
// được file cấu hình) — sửa ở đây thì sửa cả bên đó.
const SUBMIT_WATCH_KEY = "autofill_submit_watch";

if (typeof window !== "undefined") {
  window.SUBMIT_WATCH_KEY = SUBMIT_WATCH_KEY;
  window.BACKEND_URL = BACKEND_URL;
  window.BACKEND_URL_FALLBACK = BACKEND_URL_FALLBACK;
  window.WS_BASE = WS_BASE;
  window.WS_BASE_FALLBACK = WS_BASE_FALLBACK;
  window.REPORT_URL_BY_BACKEND = REPORT_URL_BY_BACKEND;
}
