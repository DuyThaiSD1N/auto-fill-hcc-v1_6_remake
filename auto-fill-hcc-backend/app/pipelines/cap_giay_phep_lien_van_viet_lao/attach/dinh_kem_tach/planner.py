"""Đính kèm cấp, cấp lại Giấy phép liên vận Việt Nam – Lào (cổng Bộ Xây dựng) — chế độ TÁCH giấy tờ theo cài đặt "Có
tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Giấy đề nghị, đăng ký xe, hợp đồng / dự án, quyết
định cử đi công tác → đúng dòng của nhóm thương mại / phi thương mại; CCCD → dòng Giấy đề nghị của nhóm. Kế hoạch
đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp, cấp lại Giấy phép liên vận giữa Việt Nam và Lào",
    (
        "GIẤY ĐỀ NGHỊ CẤP GIẤY PHÉP LIÊN VẬN VIỆT – LÀO",
        "GIẤY CHỨNG NHẬN ĐĂNG KÝ XE",
        "HỢP ĐỒNG VẬN CHUYỂN / HỢP ĐỒNG THUÊ PHƯƠNG TIỆN",
        "QUYẾT ĐỊNH CỬ ĐI CÔNG TÁC",
    ),
    ghi_chu="Chứng nhận đăng ký của TỪNG xe là một giấy riêng.",
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
