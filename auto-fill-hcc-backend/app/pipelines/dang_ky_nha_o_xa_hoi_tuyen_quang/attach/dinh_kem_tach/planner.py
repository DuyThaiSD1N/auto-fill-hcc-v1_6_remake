"""Đính kèm đăng ký mua, thuê mua, thuê nhà ở xã hội Tuyên Quang (1.014632) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → mỗi giấy vào đúng dòng Mẫu 05 / 01 / 01a / 07 / 06 / 03 / 02 (tệp gộp không còn phải đính vào nhiều dòng). Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký mua, thuê mua, thuê nhà ở xã hội, vay vốn tự xây dựng hoặc cải tạo, sửa chữa nhà ở',
    (
        'GIẤY XÁC NHẬN VỀ ĐIỀU KIỆN NHÀ Ở (MẪU SỐ 02 / MẪU SỐ 03)',
        'GIẤY XÁC NHẬN VỀ ĐỐI TƯỢNG (MẪU SỐ 01 / 01A)',
        'GIẤY XÁC NHẬN VỀ ĐIỀU KIỆN THU NHẬP (MẪU SỐ 05)',
        'GIẤY ĐỀ NGHỊ VAY VỐN (MẪU SỐ 06 / MẪU SỐ 07)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'GIẤY CHỨNG NHẬN KẾT HÔN',
        'XÁC NHẬN THÔNG TIN VỀ CƯ TRÚ (CT07)',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
