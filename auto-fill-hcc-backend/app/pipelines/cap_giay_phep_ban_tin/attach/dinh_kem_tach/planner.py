"""Đính kèm cấp giấy phép xuất bản bản tin (1.009374) — chế độ TÁCH giấy tờ (cài đặt "Tách giấy tờ" bật).

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách trên các giấy đã cắt → tờ khai / đơn / công văn vào dòng 1, quyết định thành lập / sơ yếu lý lịch vào
dòng 2, măng-sét vào dòng 3, như khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi
→ chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp giấy phép xuất bản bản tin",
    (
        "TỜ KHAI ĐỀ NGHỊ CẤP GIẤY PHÉP XUẤT BẢN BẢN TIN (MẪU SỐ 01)",
        "ĐƠN XIN CẤP GIẤY PHÉP XUẤT BẢN BẢN TIN",
        "CÔNG VĂN (V/V ĐIỀU CHỈNH GIẤY PHÉP XUẤT BẢN)",
        "QUYẾT ĐỊNH (V/V THÀNH LẬP …)",
        "SƠ YẾU LÝ LỊCH NGƯỜI CHỊU TRÁCH NHIỆM XUẤT BẢN",
        "MĂNG-SÉT BẢN TIN (BÌA, MỤC LỤC, NỘI DUNG)",
    ),
    ghi_chu=(
        "Măng-sét bản tin nhiều trang (bìa, mục lục, các bài, trang thông tin 'Chịu trách nhiệm xuất bản') là MỘT giấy. "
        "Sơ yếu lý lịch nhiều trang (kể cả trang xác nhận của cơ quan) là MỘT giấy."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
