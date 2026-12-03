"""Đính kèm TÁCH giấy tờ cho đăng ký biến động chuyển mục đích sử dụng đất không phải xin phép (iGate Quảng Trị, 1.013992)
— cài đặt "Có tách hồ sơ khi đính kèm" bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``, như cấp đổi /
đính chính GCN Quảng Trị): OCR tệp gốc, LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt
CCCD; trang 2 của công văn, quyết định là trang nối tiếp; trang trắng thuộc giấy liền trước), cắt mỗi giấy thành PDF con
rồi chạy planner không tách của thủ tục này trên các giấy đã cắt → Đơn → dòng 1, Giấy chứng nhận → dòng 2, mảnh trích đo
→ dòng 3, giấy giới thiệu / quyết định ủy quyền → dòng 4, căn cước / công văn liên quan → "+ Thêm giấy tờ"; kế hoạch đổi về
tệp gốc bằng ``sourceSegments``. Hồ sơ mẫu ho-so-agribank.pdf 10 trang: tr.1 → dòng 1, tr.7–8 → dòng 2, tr.2 và tr.9–10 →
dòng 4, tr.3–4 và tr.5–6 → "+ Thêm giấy tờ". OCR / LLM chia giấy lỗi → planner chạy trên tệp gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_with_split(plan_without_split, files, options, session)
