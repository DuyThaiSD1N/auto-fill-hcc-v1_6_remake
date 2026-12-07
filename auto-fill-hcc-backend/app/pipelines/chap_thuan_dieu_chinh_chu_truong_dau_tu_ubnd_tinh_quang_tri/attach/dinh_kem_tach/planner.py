"""Đính kèm TÁCH giấy tờ cho chấp thuận điều chỉnh chủ trương đầu tư (iGate Quảng Trị, 1.009646) — cài đặt "Có tách hồ
sơ khi đính kèm" bật.

Dùng lại hàm chia trang của các thủ tục iGate cùng cổng (``_shared.khanh_hoa_tach_giay_to.plan_with_split``, như 1.009645):
OCR tệp gốc, LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt CCCD), cắt mỗi giấy thành
PDF con rồi chạy planner không tách của thủ tục này trên các giấy đã cắt → mỗi giấy vào dòng cùng vai trên bảng thật của cổng
(giấy không có dòng riêng, kể cả trang bìa – danh mục, đính chung dòng Văn bản đề nghị); kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → planner chạy trên tệp gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
