"""Đính kèm TÁCH giấy tờ cho tách thửa hoặc hợp thửa đất (iGate Khánh Hòa, 1.012784) — cài đặt "Có tách hồ sơ khi đính
kèm" bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``, như bản Quảng
Trị cùng mã và các thủ tục đất đai Khánh Hòa): OCR tệp gốc, LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không
bỏ trang, ghép hai mặt CCCD; Giấy chứng nhận 2 trang và Đơn Mẫu 21 kèm trang "II. Ý kiến của văn phòng đăng ký đất đai"
mỗi thứ là một giấy), cắt mỗi giấy thành PDF con rồi chạy planner không tách của thủ tục này trên các giấy đã cắt → Bản
vẽ → dòng 1, Đơn Mẫu 21 (+ căn cước, ủy quyền) → dòng 2, văn bản cơ quan có thẩm quyền → dòng 3, Giấy chứng nhận → dòng
4; kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → planner chạy trên tệp gốc như chế độ không
tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
