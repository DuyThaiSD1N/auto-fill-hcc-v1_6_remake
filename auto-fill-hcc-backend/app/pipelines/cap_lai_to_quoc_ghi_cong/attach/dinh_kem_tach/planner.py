"""Đính kèm cấp lại Bằng "Tổ quốc ghi công" (1.010778) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Đơn Mẫu 16 và Bằng cũ vào đúng ô của chúng; CCCD / Công văn / Danh
sách vào "Thêm giấy tờ". Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không
tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị cấp đổi / cấp lại Bằng "Tổ quốc ghi công"',
    (
        'ĐƠN ĐỀ NGHỊ CẤP ĐỔI / CẤP LẠI BẰNG "TỔ QUỐC GHI CÔNG" (MẪU SỐ 16)',
        'BẰNG TỔ QUỐC GHI CÔNG',
        'CÔNG VĂN',
        'DANH SÁCH ĐỀ NGHỊ CẤP LẠI',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
