"""Đính kèm TÁCH giấy tờ cho đăng ký thay đổi biện pháp bảo đảm bằng QSDĐ (iGate Khánh Hòa, 1.011442) — cài đặt "Có tách
hồ sơ khi đính kèm" bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``, như bản Quảng
Trị cùng mã và đăng ký / xóa biện pháp bảo đảm Khánh Hòa): OCR tệp gốc, LLM xét từng trang mở giấy mới hay nối tiếp (một
lượt, không bỏ trang, ghép hai mặt CCCD; Giấy chứng nhận nhiều trang kể cả trang bổ sung là một giấy; trang trắng mặt sau
thuộc giấy liền trước), cắt mỗi giấy thành PDF con rồi chạy planner không tách của thủ tục này trên các giấy đã cắt →
Giấy chứng nhận + hồ sơ kỹ thuật thửa đất → dòng 1, văn bản căn cứ + Phiếu 02a + CCCD → dòng 2; kế hoạch đổi về tệp gốc
bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → planner chạy trên tệp gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
