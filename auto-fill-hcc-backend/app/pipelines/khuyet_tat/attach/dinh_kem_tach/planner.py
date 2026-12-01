"""Đính kèm xác định, xác định lại mức độ khuyết tật (cổng Bộ Y tế, 1.001699) — chế độ TÁCH giấy tờ theo cài đặt.

Dùng lại hàm chia trang của ATTP Bộ Y tế 1.013855 (``plan_tach_theo_trang``): OCR tệp gốc, LLM chia giấy theo trang
trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy planner không tách của
thủ tục này trên các giấy đã cắt → Đơn Mẫu số 01 vào ô Đơn, bệnh án / giấy ra viện / CCCD vào ô giấy tờ liên quan, kết
luận GĐYK trước 01/6/2012 vào ô kết luận; kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi →
chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split
from .prompt import SYSTEM_PROMPT


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
