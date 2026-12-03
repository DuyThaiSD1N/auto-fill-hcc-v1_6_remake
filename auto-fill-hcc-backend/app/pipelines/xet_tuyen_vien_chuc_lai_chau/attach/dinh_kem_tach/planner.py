"""Đính kèm xét tuyển viên chức Lai Châu (NĐ 85/2023) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách trên các giấy đã cắt. Cổng chỉ có một ô Phiếu đăng ký nên mọi giấy vẫn vào ô đó, nhưng mỗi giấy là
một tệp nhỏ (cổng chặn 6 MB/tệp). Planner không tách không đọc chữ nên đặt tên trung tính "Hồ sơ dự tuyển viên chức N";
ở chế độ tách, mỗi giấy đã cắt mang tên giấy của bước chia trang (không trùng tên: extension coi trùng tên là đã đính).
Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

import re

from app.pipelines._shared import fold
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đăng ký xét tuyển viên chức",
    (
        "PHIẾU ĐĂNG KÝ DỰ TUYỂN (MẪU SỐ 01)",
        "HỢP ĐỒNG LAO ĐỘNG",
        "BẰNG TỐT NGHIỆP / BẢNG ĐIỂM",
        "CHỨNG CHỈ",
    ),
)

_MAX_NAME = 50


def _ten(raw: str) -> str:
    return re.sub(r"\s+", " ", raw or "").strip()[:_MAX_NAME].strip()


def dat_ten_theo_giay(result: dict) -> dict:
    """Mục đính một giấy đã cắt → documentName = tên giấy của bước chia trang (bỏ qua khi tên rỗng / trùng)."""
    by_part = {}
    for part in (result.get("extracted") or {}).get("tachGiayTo") or []:
        if isinstance(part.get("pages"), list):
            by_part[(part.get("fileName"), tuple(part["pages"]))] = _ten(str(part.get("name") or ""))
    items = result.get("attachments") or []
    used = {fold(str(i.get("documentName") or "")) for i in items}
    for item in items:
        segments = item.get("sourceSegments") or []
        if len(segments) != 1 or segments[0].get("pageIndexes") is None:
            continue
        name = by_part.get((item.get("fileName"), tuple(p + 1 for p in segments[0]["pageIndexes"])))
        if not name:
            continue
        candidate, n = name, 2
        while fold(candidate) in used:
            candidate = f"{name[:_MAX_NAME - 3].strip()} {n}"
            n += 1
        used.discard(fold(str(item.get("documentName") or "")))
        used.add(fold(candidate))
        item["documentName"] = candidate
    return result


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return dat_ten_theo_giay(await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session))
