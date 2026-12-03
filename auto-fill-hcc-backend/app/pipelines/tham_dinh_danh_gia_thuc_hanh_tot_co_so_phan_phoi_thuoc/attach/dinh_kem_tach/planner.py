"""Đính kèm 1.014203 — chế độ TÁCH giấy tờ theo cài đặt.

Dùng lại hàm chia trang của ATTP Bộ Y tế 1.013855 (``plan_tach_theo_trang``): OCR tệp gốc, LLM chia giấy theo trang
trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy planner không tách của
thủ tục này trên các giấy đã cắt → mỗi giấy vào đúng dòng (Hồ sơ tổng thể bộ C và Tài liệu kỹ thuật thay đổi cùng dòng
8; trang Danh mục hồ sơ đi dòng chính của trường hợp); kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia
giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split
from .prompt import SYSTEM_PROMPT


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
