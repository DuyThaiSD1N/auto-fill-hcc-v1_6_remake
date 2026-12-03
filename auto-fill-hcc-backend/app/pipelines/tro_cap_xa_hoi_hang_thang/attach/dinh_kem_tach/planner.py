"""Đính kèm thực hiện, điều chỉnh, thôi hưởng trợ cấp xã hội hàng tháng (cổng Bộ Y tế) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → mỗi giấy tick vào đúng dòng thành phần (Mẫu 1x / 2a / 2b / 03, CCCD / cư trú, khai sinh, HIV, mang thai, khuyết tật). Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị thực hiện, điều chỉnh, thôi hưởng trợ cấp xã hội hằng tháng, hỗ trợ kinh phí chăm sóc, nuôi dưỡng',
    (
        'TỜ KHAI ĐỀ NGHỊ TRỢ GIÚP XÃ HỘI (MẪU SỐ 1A / 1B / 1C / 1D / 1Đ)',
        'TỜ KHAI NHẬN CHĂM SÓC, NUÔI DƯỠNG (MẪU SỐ 2A / 2B / 03)',
        'GIẤY XÁC NHẬN KHUYẾT TẬT / BIÊN BẢN GIÁM ĐỊNH Y KHOA',
        'GIẤY KHAI SINH / TRÍCH LỤC KHAI SINH',
        'GIẤY XÁC NHẬN THÔNG TIN VỀ CƯ TRÚ',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
