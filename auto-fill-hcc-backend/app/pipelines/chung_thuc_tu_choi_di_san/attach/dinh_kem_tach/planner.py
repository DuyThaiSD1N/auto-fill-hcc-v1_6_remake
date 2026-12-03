"""Đính kèm chứng thực văn bản từ chối nhận di sản (2.001016) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính
kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → văn bản từ chối vào dòng STT 1, GCN / CCCD / trích lục khai tử gộp
vào dòng STT 2, ủy quyền / giấy khác thêm thành phần hồ sơ mới. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR /
LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ yêu cầu chứng thực văn bản từ chối nhận di sản',
    (
        'VĂN BẢN TỪ CHỐI NHẬN DI SẢN',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở',
        'TRÍCH LỤC KHAI TỬ / GIẤY CHỨNG TỬ',
        'VĂN BẢN ỦY QUYỀN',
    ),
    ghi_chu=(
        'Trang "LỜI CHỨNG THỰC" và trang chữ ký thuộc văn bản liền trước, KHÔNG phải giấy mới. Giấy chứng nhận nhiều '
        'trang là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
