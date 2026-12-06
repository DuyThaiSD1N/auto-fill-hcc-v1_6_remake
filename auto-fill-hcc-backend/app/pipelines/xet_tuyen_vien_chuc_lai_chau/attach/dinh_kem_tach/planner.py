"""Đính kèm xét tuyển viên chức Lai Châu (NĐ 85/2023) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách trên các giấy đã cắt. Cổng chỉ có một ô Phiếu đăng ký nên mọi giấy vẫn vào ô đó, nhưng mỗi giấy là
một tệp nhỏ (cổng chặn 6 MB/tệp). Mỗi giấy đã cắt mang tên giấy của bước chia trang (``dat_ten_theo_giay``); giấy
bước chia trang không đặt được tên thì giữ tên planner không tách đặt (tiêu đề LLM / tên Phiếu).
Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import dat_ten_theo_giay, plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đăng ký xét tuyển viên chức",
    (
        "PHIẾU ĐĂNG KÝ DỰ TUYỂN (MẪU SỐ 01)",
        "HỢP ĐỒNG LAO ĐỘNG",
        "BẰNG TỐT NGHIỆP / BẢNG ĐIỂM",
        "CHỨNG CHỈ",
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return dat_ten_theo_giay(await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session))
