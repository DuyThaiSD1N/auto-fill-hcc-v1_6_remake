"""Đính kèm cấp Chứng chỉ hành nghề bảo quản, tu bổ, phục hồi di tích (1.001822) — chế độ TÁCH giấy tờ theo cài đặt "Có
tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → đơn, văn bằng, chứng chỉ, ảnh vào đúng dòng như khi tải riêng. Kế
hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị cấp Chứng chỉ hành nghề bảo quản, tu bổ, phục hồi di tích',
    (
        'ĐƠN ĐỀ NGHỊ CẤP CHỨNG CHỈ HÀNH NGHỀ BẢO QUẢN, TU BỔ, PHỤC HỒI DI TÍCH (MẪU SỐ 51)',
        'CHỨNG CHỈ HÀNH NGHỀ HOẠT ĐỘNG XÂY DỰNG / KIẾN TRÚC',
        'BẰNG TỐT NGHIỆP ĐẠI HỌC',
        'CHỨNG CHỈ BỒI DƯỠNG KIẾN THỨC BẢO QUẢN, TU BỔ, PHỤC HỒI DI TÍCH',
        'ẢNH MÀU 4x6',
    ),
    ghi_chu='Trang chỉ có ẢNH là một giấy riêng.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
