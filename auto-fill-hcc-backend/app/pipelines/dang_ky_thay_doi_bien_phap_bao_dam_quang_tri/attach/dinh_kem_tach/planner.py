"""Đính kèm TÁCH giấy tờ cho đăng ký thay đổi biện pháp bảo đảm bằng QSDĐ (iGate Quảng Trị, 1.011442) — cài đặt "Có tách
hồ sơ khi đính kèm" bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``): OCR tệp gốc,
LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt CCCD; trang phụ lục của quyết định,
trang 2 của Phiếu yêu cầu là trang nối tiếp; trang trắng thuộc giấy liền trước), cắt mỗi giấy thành PDF con rồi chạy
planner không tách của thủ tục này trên các giấy đã cắt → Giấy chứng nhận → dòng 1, Phiếu 02a → dòng 2, quyết định đổi tên
→ dòng 5, giấy ủy quyền + CCCD → dòng 7; kế hoạch đổi về tệp gốc bằng ``sourceSegments``. Hồ sơ mẫu mỗi tệp một giấy, riêng
qd.pdf gộp QĐ 1919 (tr.1–4) + QĐ 322 (tr.5–6) → hai giấy cùng vào dòng 5. OCR / LLM chia giấy lỗi → planner chạy trên
tệp gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
