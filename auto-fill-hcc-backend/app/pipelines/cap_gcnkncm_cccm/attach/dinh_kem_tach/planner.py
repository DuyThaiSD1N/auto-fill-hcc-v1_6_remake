"""Đính kèm cấp, cấp lại, chuyển đổi GCNKNCM, CCCM — chế độ TÁCH giấy tờ theo cài đặt.

Dùng lại hàm chia trang của ATTP Bộ Y tế 1.013855 (``plan_tach_theo_trang``): OCR tệp gốc, LLM chia giấy theo trang
trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy planner không tách của
thủ tục này trên các giấy đã cắt → mỗi giấy vào đúng dòng thành phần hồ sơ; kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split
from .prompt import SYSTEM_PROMPT


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    result = await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
    # Cổng dvc.moc (Bộ Xây dựng) tick sẵn mọi dòng → mục nào cũng phải mang cờ bỏ tick dòng không đính.
    result["attachments"] = [{**item, "untickUnplannedRows": True} for item in result.get("attachments") or []]
    return result
