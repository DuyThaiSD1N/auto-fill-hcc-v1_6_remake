"""Đính kèm TÁCH giấy tờ cho cấp đổi Giấy chứng nhận (iGate Quảng Trị, 1.012783) — cài đặt "Có tách hồ sơ khi đính kèm"
bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``): OCR tệp gốc,
LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt CCCD; trang 2 của Đơn Mẫu 18 — cam kết,
khung xác nhận UBND xã, hướng dẫn kê khai — là trang nối tiếp của Đơn), cắt mỗi giấy thành PDF con rồi chạy planner không
tách của thủ tục này trên các giấy đã cắt → Giấy chứng nhận → dòng 1, Đơn Mẫu 18 → dòng 2, mảnh trích đo → dòng 3, căn
cước / giấy chứng minh / ủy quyền → "+ Thêm giấy tờ"; kế hoạch đổi về tệp gốc bằng ``sourceSegments``. Tệp chỉ có một giấy
(hồ sơ mẫu: Đơn 2 trang) vẫn đính nguyên 2 trang vào dòng 2. OCR / LLM chia giấy lỗi → planner chạy trên tệp gốc như chế
độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
