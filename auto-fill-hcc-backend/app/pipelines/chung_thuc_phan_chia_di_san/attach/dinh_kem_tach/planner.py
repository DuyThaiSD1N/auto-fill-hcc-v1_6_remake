"""Đính kèm chứng thực văn bản thỏa thuận phân chia di sản (2.001406) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ
khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → dự thảo vào dòng STT 2, giấy bổ trợ đầu tiên vào dòng STT 1, các
giấy sau thêm thành phần hồ sơ mới (chế độ "không gộp" sẵn có của planner). Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ yêu cầu chứng thực văn bản thỏa thuận phân chia di sản',
    (
        'VĂN BẢN THỎA THUẬN PHÂN CHIA DI SẢN',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở',
        'TRÍCH LỤC KHAI TỬ / GIẤY CHỨNG TỬ',
        'PHIẾU ĐO ĐẠC / CHỈNH LÝ THỬA ĐẤT',
        'GIẤY ỦY QUYỀN',
    ),
    ghi_chu=(
        'Trang "LỜI CHỨNG THỰC" và trang chữ ký thuộc văn bản liền trước, KHÔNG phải giấy mới. Giấy chứng nhận nhiều '
        'trang là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
