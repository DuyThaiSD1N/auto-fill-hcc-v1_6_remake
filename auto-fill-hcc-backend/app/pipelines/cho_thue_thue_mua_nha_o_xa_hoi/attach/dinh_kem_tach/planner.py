"""Đính kèm cho thuê, cho thuê mua nhà ở xã hội (cổng Bộ Xây dựng) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ
khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Đơn, giấy chứng minh điều kiện, giấy chứng minh đối
tượng, CCCD → đúng dòng như chế độ không tách. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy
lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đăng ký thuê, thuê mua nhà ở xã hội",
    (
        "ĐƠN ĐĂNG KÝ THUÊ NHÀ Ở XÃ HỘI",
        "GIẤY XÁC NHẬN VỀ ĐỐI TƯỢNG",
        "GIẤY XÁC NHẬN VỀ ĐIỀU KIỆN NHÀ Ở",
        "GIẤY XÁC NHẬN THU NHẬP / HỘ NGHÈO, CẬN NGHÈO",
        "HỢP ĐỒNG LAO ĐỘNG",
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
