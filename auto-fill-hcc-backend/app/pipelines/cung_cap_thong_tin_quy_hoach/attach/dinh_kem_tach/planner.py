"""Đính kèm cung cấp thông tin quy hoạch đô thị và nông thôn (1.014159) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ
sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → cổng chỉ có một ô Văn bản đề nghị nên mọi giấy vẫn vào ô đó, theo
thứ tự Đơn → GCN → ủy quyền → CCCD, mỗi giấy mang tên riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM
chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị cung cấp thông tin quy hoạch đô thị và nông thôn',
    (
        'VĂN BẢN / ĐƠN ĐỀ NGHỊ CUNG CẤP THÔNG TIN QUY HOẠCH',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'GIẤY ỦY QUYỀN',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
