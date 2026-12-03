"""Đính kèm cấp giấy chứng nhận đăng ký tàu cá, tàu phục vụ nuôi trồng thủy sản (1.003650) — chế độ TÁCH giấy tờ theo
cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → mỗi giấy vào đúng dòng trong bảng 16 dòng (tệp gộp không còn dồn
cả bộ vào một dòng). Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách
trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị cấp giấy chứng nhận đăng ký tàu cá, tàu phục vụ nuôi trồng thủy sản',
    (
        'TỜ KHAI ĐĂNG KÝ TÀU CÁ (MẪU SỐ 02A.ĐKT)',
        'HỢP ĐỒNG MUA BÁN / CHUYỂN NHƯỢNG TÀU CÁ',
        'GIẤY CHỨNG NHẬN ĐĂNG KÝ TÀU CÁ',
        'GIẤY CHỨNG NHẬN XÓA ĐĂNG KÝ TÀU CÁ',
        'THÔNG BÁO NỘP LỆ PHÍ TRƯỚC BẠ',
        'GIẤY CHỨNG NHẬN AN TOÀN KỸ THUẬT TÀU CÁ',
        'GIẤY CHỨNG NHẬN CẢI HOÁN / XUẤT XƯỞNG',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
