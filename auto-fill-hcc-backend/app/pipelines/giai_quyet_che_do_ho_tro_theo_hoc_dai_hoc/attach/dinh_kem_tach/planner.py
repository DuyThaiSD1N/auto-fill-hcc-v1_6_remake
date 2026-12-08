"""Đính kèm "Giải quyết chế độ hỗ trợ để theo học đến trình độ đại học…" (1.010821) — chế độ TÁCH giấy tờ.

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``, như 1.010828 cùng cổng
Bộ Nội vụ): OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy
thành PDF con rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Đơn và Phiếu cung cấp thông tin về dòng 1,
Giấy xác nhận và mọi giấy còn lại về dòng 2, mỗi giấy một tài liệu mang tên riêng. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị giải quyết chế độ hỗ trợ để theo học đến trình độ đại học (chế độ ưu đãi giáo dục, miễn giảm học phí)",
    (
        "ĐƠN ĐỀ NGHỊ", "PHIẾU CUNG CẤP THÔNG TIN NHẬN CHẾ ĐỘ", "GIẤY XÁC NHẬN", "QUYẾT ĐỊNH", "DANH SÁCH HỌC SINH, SINH VIÊN",
        "DỰ TOÁN KINH PHÍ CẤP BÙ TIỀN MIỄN, GIẢM HỌC PHÍ", "HÓA ĐƠN GIÁ TRỊ GIA TĂNG", "BẰNG TỐT NGHIỆP",
        "XÁC NHẬN THÔNG TIN VỀ CƯ TRÚ", "GIẤY KHAI SINH",
    ),
    "Hai bản sao chứng thực của CÙNG một bằng (khác số chứng thực) là HAI giấy. Danh sách kèm quyết định (bảng xoay "
    "ngang) là giấy riêng, không gộp vào quyết định.",
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
