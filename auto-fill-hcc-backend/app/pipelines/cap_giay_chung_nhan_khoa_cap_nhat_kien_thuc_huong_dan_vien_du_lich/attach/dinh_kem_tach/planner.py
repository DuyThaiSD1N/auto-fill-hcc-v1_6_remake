"""Đính kèm cấp Giấy chứng nhận khóa cập nhật kiến thức cho hướng dẫn viên du lịch (1.004605) — chế độ TÁCH giấy tờ theo
cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → cổng chỉ có một dòng Đăng ký tham dự; CCCD / thẻ hướng dẫn viên
chỉ để điền, không đính — tách thì chỉ các trang đăng ký vào dòng đó. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``.
OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký tham dự khóa cập nhật kiến thức cho hướng dẫn viên du lịch',
    (
        'ĐĂNG KÝ THAM DỰ KHÓA CẬP NHẬT KIẾN THỨC CHO HƯỚNG DẪN VIÊN DU LỊCH (MẪU SỐ 06)',
        'THẺ HƯỚNG DẪN VIÊN DU LỊCH',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
