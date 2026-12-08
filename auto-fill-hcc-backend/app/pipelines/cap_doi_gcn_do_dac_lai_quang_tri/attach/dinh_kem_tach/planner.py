"""Đính kèm TÁCH giấy tờ cho cấp đổi Giấy chứng nhận do đo đạc lại (iGate Quảng Trị, 1.117058) — cài đặt "Có tách hồ sơ
khi đính kèm" bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``, như các thủ tục
đất đai Quảng Trị khác): OCR tệp gốc, LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt
CCCD; trang hướng dẫn kê khai và Bảng 16a là trang nối tiếp của Đơn Mẫu 16, trang 2 "Những thay đổi sau khi cấp" là trang
nối tiếp của Giấy chứng nhận), cắt mỗi giấy thành PDF con rồi chạy planner không tách của thủ tục này trên các giấy đã cắt
→ Đơn Mẫu 16 → dòng 1, mảnh trích đo → dòng 2, Giấy chứng nhận / căn cước / ủy quyền → "+ Thêm giấy tờ"; kế hoạch đổi về
tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → planner chạy trên tệp gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
