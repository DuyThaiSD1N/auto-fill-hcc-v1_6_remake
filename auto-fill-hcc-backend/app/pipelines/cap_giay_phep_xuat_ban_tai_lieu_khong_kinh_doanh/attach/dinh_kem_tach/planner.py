"""Đính kèm cấp giấy phép xuất bản tài liệu không kinh doanh (1.003868) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ
sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → đơn, bản thảo, giấy tờ của cơ sở in và giấy kèm theo vào đúng dòng
như khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách
trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị cấp giấy phép xuất bản tài liệu không kinh doanh',
    (
        'ĐƠN ĐỀ NGHỊ CẤP GIẤY PHÉP XUẤT BẢN TÀI LIỆU KHÔNG KINH DOANH (MẪU SỐ 04)',
        'BẢN THẢO TÀI LIỆU',
        'GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP',
        'GIẤY PHÉP HOẠT ĐỘNG IN',
        'BẢN DỊCH TIẾNG VIỆT',
        'VĂN BẢN NÊU Ý KIẾN CỦA CƠ QUAN CÓ THẨM QUYỀN',
    ),
    ghi_chu='Bản thảo tài liệu nhiều trang (kể cả bìa, mục lục, nội dung) là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
