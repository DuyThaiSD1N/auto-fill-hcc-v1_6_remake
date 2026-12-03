"""Đính kèm công bố cơ sở đủ điều kiện tiêm chủng (2.000655) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính
kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Thông báo (kèm Tờ trình / Danh sách) vào dòng Văn bản thông báo;
CCCD chỉ dùng ở bước thông tin, không đính. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi →
chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ công bố cơ sở đủ điều kiện tiêm chủng',
    (
        'TỜ TRÌNH',
        'DANH SÁCH CƠ SỞ ĐỦ ĐIỀU KIỆN TIÊM CHỦNG',
        'THÔNG BÁO CƠ SỞ ĐỦ ĐIỀU KIỆN TIÊM CHỦNG',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
