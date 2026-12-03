"""Đính kèm TÁCH giấy tờ cho đăng ký tài sản gắn liền với thửa đất đã cấp GCN (iGate Quảng Trị, 1.013995) — cài đặt "Có
tách hồ sơ khi đính kèm" bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``): OCR tệp gốc,
LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt CCCD; Giấy chứng nhận nhiều trang kể
cả trang bổ sung là một giấy), cắt mỗi giấy thành PDF con rồi chạy planner không tách của thủ tục này trên các giấy đã cắt
→ giấy phép xây dựng → dòng 1, bìa + bản vẽ → dòng 7, Đơn → dòng 4, Giấy chứng nhận → dòng 6, tờ khai / giấy nộp tiền /
CCCD → "+ Thêm giấy tờ"; kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → planner chạy trên tệp
gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
