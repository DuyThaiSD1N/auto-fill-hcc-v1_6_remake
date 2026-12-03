"""Đính kèm cấp mới/cấp lại Giấy chứng nhận số nhà Đà Nẵng (Đà Nẵng) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ
khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Đơn (kèm sơ đồ) vào dòng 1 Bản chính, Giấy chứng nhận QSDĐ / biển
số nhà cũ vào dòng 2 Bản sao; CCCD về dòng 1 như khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR /
LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị cấp mới / cấp lại Giấy chứng nhận số nhà',
    (
        'ĐƠN ĐỀ NGHỊ CẤP / CẤP LẠI GIẤY CHỨNG NHẬN BIỂN SỐ NHÀ',
        'SƠ ĐỒ VỊ TRÍ NHÀ',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'GIẤY CHỨNG NHẬN BIỂN SỐ NHÀ',
        'HỢP ĐỒNG ỦY QUYỀN',
    ),
    ghi_chu='Sơ đồ vị trí nhà vẽ ngay sau Đơn đề nghị thuộc CÙNG giấy với Đơn.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
