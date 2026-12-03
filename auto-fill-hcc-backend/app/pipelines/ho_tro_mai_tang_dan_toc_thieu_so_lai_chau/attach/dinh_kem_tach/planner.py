"""Đính kèm hỗ trợ chi phí mai táng người dân tộc thiểu số Lai Châu (2.002862) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Biên bản dòng 1, Trích lục khai tử dòng 2, Giấy hộ nghèo dòng 3, Tờ khai dòng 4, Giấy xác nhận hỏa táng dòng 5; CCCD vào Giấy tờ khác. File Word gộp Mẫu 01 + 02 không OCR được nên vẫn đính nguyên vào cả hai dòng. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị hỗ trợ chi phí mai táng đối với người dân tộc thiểu số',
    (
        'TỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ MAI TÁNG (MẪU SỐ 01)',
        'BIÊN BẢN XÁC NHẬN VIỆC MAI TÁNG (MẪU SỐ 02)',
        'TRÍCH LỤC KHAI TỬ',
        'GIẤY CHỨNG NHẬN HỘ NGHÈO / HỘ CẬN NGHÈO',
        'GIẤY XÁC NHẬN HỎA TÁNG',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
