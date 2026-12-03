"""Đính kèm TÁCH giấy tờ cho giao đất ở không đấu giá (iGate Quảng Trị, 1.013962) — cài đặt "Có tách hồ sơ khi đính
kèm" bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``): OCR tệp gốc,
LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt CCCD), cắt mỗi giấy thành PDF con
rồi chạy planner không tách của thủ tục này trên các giấy đã cắt → Đơn Mẫu 01 → dòng 1; quyết định (kèm phụ lục), trích
lục, chỉnh lý bản đồ, bản vẽ cắm mốc, căn cước… → "+ Thêm giấy tờ" (vd tệp "chỉnh lý bản vẽ" 2 trang: trang chỉnh lý và
trang cắm mốc vào hai dòng riêng); kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → planner
chạy trên tệp gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
