"""Đính kèm liên thông đăng ký khai tử, xóa đăng ký thường trú, trợ cấp mai táng phí (1.006714) — chế độ TÁCH giấy tờ
theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → giấy báo tử và tờ khai đăng ký khai tử vào dòng 1, giấy thay thế
giấy báo tử vào dòng 2, tờ khai đề nghị hỗ trợ chi phí mai táng (Mẫu số 04) vào dòng 3; CCCD chỉ để đọc, không đính. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế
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
        'TỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ MAI TÁNG',
    ),
    'Tờ khai đề nghị hỗ trợ chi phí mai táng (Mẫu số 04): trang ký "Người khai" và phần XÁC NHẬN CỦA ỦY BAN NHÂN DÂN '
    'CẤP XÃ cuối tờ khai thuộc tờ khai đó, không phải giấy mới.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
