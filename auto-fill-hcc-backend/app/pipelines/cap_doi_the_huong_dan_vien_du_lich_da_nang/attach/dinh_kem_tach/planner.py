"""Đính kèm cấp đổi thẻ hướng dẫn viên du lịch Đà Nẵng (1.001432) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi
đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → đơn, thẻ cũ, giấy chứng nhận khóa cập nhật kiến thức, ảnh chân
dung vào đúng dòng như khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy
chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị cấp đổi thẻ hướng dẫn viên du lịch',
    (
        'ĐƠN ĐỀ NGHỊ CẤP ĐỔI THẺ HƯỚNG DẪN VIÊN DU LỊCH (MẪU SỐ 05)',
        'THẺ HƯỚNG DẪN VIÊN DU LỊCH',
        'GIẤY CHỨNG NHẬN ĐÃ QUA KHÓA CẬP NHẬT KIẾN THỨC CHO HƯỚNG DẪN VIÊN DU LỊCH',
        'ẢNH CHÂN DUNG 3x4',
    ),
    ghi_chu='Hai mặt của CÙNG một thẻ hướng dẫn viên là MỘT giấy. Trang chỉ có ẢNH CHÂN DUNG là một giấy riêng.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
