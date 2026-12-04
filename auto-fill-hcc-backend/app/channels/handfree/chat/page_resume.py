"""Đi tiếp từ trang hồ sơ công dân đã mở sẵn (wizard tư pháp 4 bước của dichvucongnganhtuphap).

Công dân / cán bộ có thể đã tự mở hồ sơ trên cổng trước khi bấm Bắt đầu ở trợ lý. Mở lại trang thủ tục lúc đó là tạo
hồ sơ mới và mất phần đã làm, nên trợ lý nhận ra trang rồi đi tiếp từ đúng bước đang mở.

Nhận ra bằng snapshot trang, không đoán theo cú bấm:
  - THỦ TỤC: tên thủ tục ở đầu thanh bước (`div.step h2`) khớp trọn nhãn registry sau khi fold dấu, bỏ chữ "Thủ tục" ở
    đầu và phần ngoặc ở cuối — cổng ghi không thống nhất ("Đăng ký lại khai tử", "Thủ tục xác nhận thông tin hộ tịch
    (Cấp Xã)"). Chỉ thủ tục khai `pageResume` (profile tư pháp cũ).
  - BƯỚC: thanh bước (`wizardStep`) và nút đi tiếp đang hiện (`wizardButtonStep`, mỗi bước một id riêng) phải chỉ CÙNG
    một bước — lệch nhau là trang đang chuyển bước, chưa kết luận.
  - Chỉ bước 1–3. Bước 4 (Thông tin nhận kết quả) hồ sơ gần nộp xong: không đi tiếp, chào như thường.

Tư pháp mới (trang nộp MỘT TRANG dichvucong.gov.vn/nop-ho-so, profile tu-phap-moi): không có thanh bước, form + bảng thành
phần hồ sơ cùng trang. Nhận ra bằng URL `formalityId=<id>` (trùng id cuối `keKhaiUrl` của thủ tục) + form SurveyJS đã dựng
(`formKind` = surveyjs) — URL đúng mà form chưa hiện thì chưa kết luận.

Extension khai `supportsPageResume` mới gửi tên thủ tục + bước theo nút; bản cũ không có → giữ luồng cũ.
"""

import re

from app.channels.handfree.chat.intents import fold
from app.channels.handfree.procedure_registry import PROCEDURES

CAPABILITY = "supportsPageResume"
# Extension chưa khai thì flow báo "cổng đổi mẫu mới, chưa hỗ trợ" (chat/tu_phap_moi.py) → không mời đi tiếp trang một trang.
TU_PHAP_MOI_CAPABILITY = "supportsTuPhapMoi"
# Extension gửi khi đang ở màn danh sách thủ tục mà trang đổi sang hồ sơ (mở sau khi bấm Bắt đầu).
PROBE_EVENT = "page_resume_probe"
# Nút "Chọn thủ tục khác" trên thẻ mời đi tiếp: về danh sách thủ tục trong phiên hiện tại.
DECLINE_ACTION = "page_resume_decline"
# Nhãn bước nguyên văn trên thanh bước của cổng — trợ lý nói đúng chữ công dân đang thấy.
STEP_LABELS = {1: "Thông tin chủ hồ sơ", 2: "Kê khai thông tin", 3: "Thành phần hồ sơ"}
RESUME_STEPS = tuple(STEP_LABELS)
# Trang nộp một trang: cả trang là một bước.
SINGLE_PAGE = "mot-trang"
STEP_LABELS[SINGLE_PAGE] = "Kê khai thông tin và thành phần hồ sơ"
_SINGLE_PAGE_URL = re.compile(r"^https://dichvucong\.gov\.vn/nop-ho-so\?(?:.*&)?formalityId=([0-9a-f-]{36})(?:&|$)")


def read(page_context: dict | None, url: str = "") -> dict:
    """Phần snapshot trang dùng để nhận ra hồ sơ mở sẵn (lấy từ page_context + URL tab của lượt)."""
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
        "formKind": str(ctx.get("formKind") or "")[:40],
        "url": str(url or "")[:2000],
    }


def _title_key(title: str) -> str:
    key = fold(title or "")
    key = re.sub(r"^thu tuc\s+", "", key)
    return re.sub(r"\s*\([^()]*\)$", "", key).strip()


def target(conv: dict, page: dict | None) -> dict | None:
    """{key, step} khi trang đang mở hồ sơ của một thủ tục pageResume (wizard bước 1–3, hoặc trang nộp một trang); không
    thì None."""
    caps = conv.get("client_capabilities") or {}
    if caps.get(CAPABILITY) is not True:
        return None
    page = page or {}
    single = _SINGLE_PAGE_URL.match(page.get("url") or "")
    if single and page.get("formKind") == "surveyjs":
        if caps.get(TU_PHAP_MOI_CAPABILITY) is not True:
            return None
        for proc in PROCEDURES:
            if (proc.get("pageResume") and proc.get("singlePageDossier")
                    and str(proc.get("keKhaiUrl") or "").endswith("/" + single.group(1))):
                return {"key": proc["key"], "step": SINGLE_PAGE}
        return None
    title = _title_key(page.get("title") or "")
    step = page.get("step") or 0
    if not title or step not in RESUME_STEPS or page.get("buttonStep") != step:
        return None
    for proc in PROCEDURES:
        # Thủ tục một trang trùng tên thủ tục wizard (khai sinh, khai tử…) nhưng không có thanh bước → chỉ xét wizard.
        if (proc.get("pageResume") and not proc.get("singlePageDossier")
                and _title_key(proc.get("label") or "") == title):
            return {"key": proc["key"], "step": step}
    return None
