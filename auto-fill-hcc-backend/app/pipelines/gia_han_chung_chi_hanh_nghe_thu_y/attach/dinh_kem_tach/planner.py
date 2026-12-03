"""Đính kèm gia hạn Chứng chỉ hành nghề thú y (2.001064) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính
kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Đơn 02.HNTY và giấy khám sức khỏe vào dòng của chúng, văn bằng
chuyên môn qua "+ Thêm giấy tờ". Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ
không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị gia hạn Chứng chỉ hành nghề thú y',
    (
        'ĐƠN ĐĂNG KÝ GIA HẠN CHỨNG CHỈ HÀNH NGHỀ THÚ Y (MẪU 02.HNTY)',
        'GIẤY KHÁM SỨC KHỎE',
        'BẰNG TỐT NGHIỆP / VĂN BẰNG CHUYÊN MÔN',
        'CHỨNG CHỈ HÀNH NGHỀ THÚ Y',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
