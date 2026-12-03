"""Đính kèm đăng ký hoạt động khuyến mại mang tính may rủi trên địa bàn 01 tỉnh (2.000004) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Đăng ký / Thể lệ / Mẫu bằng chứng vào ba dòng tương ứng (tệp gộp không còn dồn cả bộ vào một dòng); giấy chất lượng hàng hóa và giấy khác đính chung dòng Đăng ký. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký hoạt động khuyến mại mang tính may rủi',
    (
        'ĐĂNG KÝ THỰC HIỆN KHUYẾN MẠI (MẪU SỐ 02 ĐP)',
        'THỂ LỆ CHƯƠNG TRÌNH KHUYẾN MẠI (MẪU SỐ 03 ĐP)',
        'MẪU BẰNG CHỨNG XÁC ĐỊNH TRÚNG THƯỞNG (PHIẾU BỐC THĂM / THẺ CÀO)',
        'GIẤY CHỨNG NHẬN CHẤT LƯỢNG HÀNG HÓA (CO / CQ)',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
