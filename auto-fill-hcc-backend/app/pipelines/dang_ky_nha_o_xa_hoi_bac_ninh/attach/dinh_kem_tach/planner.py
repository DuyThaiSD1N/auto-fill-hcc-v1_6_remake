"""Đính kèm đăng ký mua, thuê mua, thuê nhà ở xã hội Bắc Ninh (1.014632) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ
sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Mẫu 02 vào Bản chính, CCCD + Giấy chứng nhận kết hôn vào Bản sao
của thành phần điều kiện nhà ở; giấy chứng minh đối tượng vào ô đính kèm bổ sung. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký mua, thuê mua, thuê nhà ở xã hội',
    (
        'GIẤY XÁC NHẬN VỀ ĐIỀU KIỆN NHÀ Ở (MẪU SỐ 02)',
        'GIẤY CHỨNG NHẬN KẾT HÔN',
        'VĂN BẢN / GIẤY ỦY QUYỀN',
        'GIẤY XÁC NHẬN CỦA DOANH NGHIỆP / NƠI LÀM VIỆC',
    ),
    ghi_chu='Hồ sơ hộ gia đình hay có HAI Mẫu số 02 (vợ và chồng): mỗi bản là MỘT giấy riêng.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
