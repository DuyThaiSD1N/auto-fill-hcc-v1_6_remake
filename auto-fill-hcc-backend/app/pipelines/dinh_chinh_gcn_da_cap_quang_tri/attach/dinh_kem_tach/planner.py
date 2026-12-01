"""Đính kèm TÁCH giấy tờ cho đính chính Giấy chứng nhận đã cấp (iGate Quảng Trị, 1.012790) — cài đặt "Có tách hồ sơ khi
đính kèm" bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``, như cấp đổi GCN
Quảng Trị): OCR tệp gốc, LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt CCCD; trang 2
của Đơn Mẫu 18 và trang sơ đồ / số vào sổ của Giấy chứng nhận là trang nối tiếp), cắt mỗi giấy thành PDF con rồi chạy
planner không tách của thủ tục này trên các giấy đã cắt → Đơn → dòng 1, Giấy chứng nhận → dòng 2, giấy tờ chứng minh sai
sót → dòng 3, ủy quyền → dòng 4, căn cước → "+ Thêm giấy tờ"; kế hoạch đổi về tệp gốc bằng ``sourceSegments``. Tệp chỉ có
một giấy (hồ sơ mẫu: Don_nam.pdf, So_nam.pdf, Cccd_nam.pdf mỗi tệp 2 trang) vẫn đính nguyên tệp. OCR / LLM chia giấy lỗi
→ planner chạy trên tệp gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
