"""Đính kèm cấp Chứng chỉ hành nghề luật sư (miễn đào tạo, miễn tập sự) (1.000688) — chế độ TÁCH giấy tờ theo cài đặt
"Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → mỗi giấy vào đúng dòng thành phần như khi tải riêng (trước đây
phải tải mỗi giấy một tệp). Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không
tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị cấp Chứng chỉ hành nghề luật sư đối với người được miễn đào tạo, miễn tập sự',
    (
        'VĂN BẢN / GIẤY ĐỀ NGHỊ CẤP CHỨNG CHỈ HÀNH NGHỀ LUẬT SƯ',
        'BẰNG CỬ NHÂN LUẬT / THẠC SỸ LUẬT',
        'QUYẾT ĐỊNH BỔ NHIỆM',
        'QUYẾT ĐỊNH XUẤT NGŨ / NGHỈ HƯU',
        'PHIẾU LÝ LỊCH TƯ PHÁP',
        'GIẤY CHỨNG NHẬN SỨC KHỎE',
        'VĂN BẢN GIẢI TRÌNH / CAM KẾT',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
