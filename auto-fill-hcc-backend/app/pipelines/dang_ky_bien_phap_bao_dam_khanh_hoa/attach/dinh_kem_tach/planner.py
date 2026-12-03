"""Đính kèm TÁCH giấy tờ cho đăng ký biện pháp bảo đảm (iGate Khánh Hòa, 1.011441) — cài đặt "Có tách hồ sơ khi đính
kèm" bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``, như bản Quảng
Trị cùng mã): OCR tệp gốc, LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt CCCD), cắt
mỗi giấy thành PDF con rồi chạy planner không tách của thủ tục này trên các giấy đã cắt → Giấy chứng nhận → dòng 1, Phiếu
yêu cầu → dòng 14 (+ 18 khi nhiều bên), hợp đồng thế chấp (kèm lời chứng) và biên bản định giá → dòng 15, văn bản của
pháp nhân → dòng 17, ủy quyền → dòng 19; kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi →
planner chạy trên tệp gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
