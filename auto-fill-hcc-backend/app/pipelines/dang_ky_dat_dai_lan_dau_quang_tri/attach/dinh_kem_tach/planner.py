"""Đính kèm TÁCH giấy tờ cho đăng ký đất đai lần đầu (iGate Quảng Trị, 1.013978) — cài đặt "Có tách hồ sơ khi đính kèm"
bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``): OCR tệp gốc,
LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang), cắt mỗi giấy thành PDF con rồi chạy planner
không tách của thủ tục này trên các giấy đã cắt → mỗi giấy vào đúng dòng của nó (Đơn → 19, tờ khai thuế → 6, giấy
chuyển quyền → 12, phiếu đo đạc / bản mô tả ranh giới → 18, giấy thừa kế → 20); kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → planner chạy trên tệp gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
