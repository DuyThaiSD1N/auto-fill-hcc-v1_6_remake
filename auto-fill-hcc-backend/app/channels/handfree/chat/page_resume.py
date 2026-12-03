"""Đi tiếp từ trang hồ sơ công dân đã mở sẵn (wizard tư pháp 4 bước của dichvucongnganhtuphap).

Công dân / cán bộ có thể đã tự mở hồ sơ trên cổng trước khi bấm Bắt đầu ở trợ lý. Mở lại trang thủ tục lúc đó là tạo
hồ sơ mới và mất phần đã làm, nên trợ lý nhận ra trang rồi đi tiếp từ đúng bước đang mở.

Nhận ra bằng snapshot trang, không đoán theo cú bấm:
  - THỦ TỤC: tên thủ tục ở đầu thanh bước (`div.step h2`) khớp nguyên văn (đã fold dấu) nhãn registry. Chỉ thủ tục khai
    `pageResume`.
  - BƯỚC: thanh bước (`wizardStep`) và nút đi tiếp đang hiện (`wizardButtonStep`, mỗi bước một id riêng) phải chỉ CÙNG
    một bước — lệch nhau là trang đang chuyển bước, chưa kết luận.
  - Chỉ bước 1–3. Bước 4 (Thông tin nhận kết quả) hồ sơ gần nộp xong: không đi tiếp, chào như thường.

Extension khai `supportsPageResume` mới gửi tên thủ tục + bước theo nút; bản cũ không có → giữ luồng cũ.
"""

from app.channels.handfree.chat.intents import fold
from app.channels.handfree.procedure_registry import PROCEDURES

CAPABILITY = "supportsPageResume"
# Nhãn bước nguyên văn trên thanh bước của cổng — trợ lý nói đúng chữ công dân đang thấy.
STEP_LABELS = {1: "Thông tin chủ hồ sơ", 2: "Kê khai thông tin", 3: "Thành phần hồ sơ"}
RESUME_STEPS = tuple(STEP_LABELS)


def read(page_context: dict | None) -> dict:
    """Phần snapshot trang dùng để nhận ra hồ sơ mở sẵn (lấy từ page_context của lượt)."""
    ctx = page_context if isinstance(page_context, dict) else {}

    def _int(value) -> int:
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    return {
        "title": str(ctx.get("procedureTitle") or "")[:400],
        "step": _int(ctx.get("wizardStep")),
        "buttonStep": _int(ctx.get("wizardButtonStep")),
    }


def target(conv: dict, page: dict | None) -> dict | None:
    """{key, step} khi trang đang mở hồ sơ của một thủ tục pageResume ở bước 1–3; không thì None."""
    if (conv.get("client_capabilities") or {}).get(CAPABILITY) is not True:
        return None
    page = page or {}
    title = fold(page.get("title") or "")
    step = page.get("step") or 0
    if not title or step not in RESUME_STEPS or page.get("buttonStep") != step:
        return None
    for proc in PROCEDURES:
        if proc.get("pageResume") and fold(proc.get("label") or "") == title:
            return {"key": proc["key"], "step": step}
    return None
