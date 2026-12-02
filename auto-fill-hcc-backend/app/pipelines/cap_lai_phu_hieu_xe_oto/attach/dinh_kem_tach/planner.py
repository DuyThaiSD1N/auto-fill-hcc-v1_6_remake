"""Đính kèm cấp, cấp lại phù hiệu xe ô tô kinh doanh vận tải (cổng Bộ Xây dựng) — chế độ TÁCH giấy tờ theo cài đặt "Có
tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → chứng nhận đăng ký xe + hợp đồng thuê → dòng 1, Giấy
đề nghị → dòng 2; GPKDVT / ĐKDN / CCCD → dòng 2. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia
giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp, cấp lại phù hiệu cho xe ô tô kinh doanh vận tải",
    (
        "GIẤY ĐỀ NGHỊ CẤP (CẤP LẠI) PHÙ HIỆU",
        "CHỨNG NHẬN ĐĂNG KÝ XE Ô TÔ",
        "HỢP ĐỒNG THUÊ PHƯƠNG TIỆN",
        "GIẤY PHÉP KINH DOANH VẬN TẢI BẰNG XE Ô TÔ",
        "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP",
    ),
    ghi_chu="Chứng nhận đăng ký của TỪNG xe là một giấy riêng.",
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
