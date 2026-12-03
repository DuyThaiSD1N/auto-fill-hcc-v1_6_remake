"""Đính kèm liên thông đăng ký khai tử, xóa đăng ký thường trú, trợ cấp mai táng phí (1.006714) — chế độ TÁCH giấy tờ
theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → giấy báo tử và tờ khai vào dòng 1, giấy thay thế giấy báo tử vào
dòng 2; CCCD chỉ để đọc, không đính. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế
độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ liên thông đăng ký khai tử, xóa đăng ký thường trú, trợ cấp mai táng phí',
    (
        'TỜ KHAI ĐĂNG KÝ KHAI TỬ',
        'GIẤY BÁO TỬ',
        'GIẤY TỜ THAY THẾ GIẤY BÁO TỬ',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
