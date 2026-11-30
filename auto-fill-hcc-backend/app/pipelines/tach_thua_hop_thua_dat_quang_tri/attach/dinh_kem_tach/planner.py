"""Đính kèm TÁCH giấy tờ cho tách thửa hoặc hợp thửa đất (iGate Quảng Trị, 1.012784) — cài đặt "Có tách hồ sơ khi đính
kèm" bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``): OCR tệp gốc,
LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt CCCD; các trang xoay ngang của Bản vẽ
Mẫu 22 — sơ đồ, bảng độ dài cạnh, mô tả ranh giới, chữ ký — là trang nối tiếp của Bản vẽ), cắt mỗi giấy thành PDF con
rồi chạy planner không tách của thủ tục này trên các giấy đã cắt → Đơn Mẫu 21 → dòng 1, Giấy chứng nhận → dòng 2, văn bản
cơ quan có thẩm quyền → dòng 3, Bản vẽ → dòng 4, căn cước / Đơn đề nghị và cam kết / ủy quyền → "+ Thêm giấy tờ"; kế hoạch
đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → planner chạy trên tệp gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
