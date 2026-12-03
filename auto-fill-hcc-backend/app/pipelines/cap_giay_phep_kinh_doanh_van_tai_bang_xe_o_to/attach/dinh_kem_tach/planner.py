"""Đính kèm cấp Giấy phép kinh doanh vận tải bằng xe ô tô (1.000703) — chế độ TÁCH giấy tờ theo cài đặt.

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục này trên các giấy đã cắt → Giấy đề nghị → dòng 1, QĐ thành lập bộ phận an toàn → dòng 2,
văn bằng → dòng 3, QĐ giao nhiệm vụ → dòng 4; trang bìa danh mục đính chung dòng 1; kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp Giấy phép kinh doanh vận tải bằng xe ô tô",
    ("GIẤY ĐỀ NGHỊ CẤP GIẤY PHÉP KINH DOANH VẬN TẢI BẰNG XE Ô TÔ",
     "QUYẾT ĐỊNH THÀNH LẬP VÀ QUY ĐỊNH CHỨC NĂNG, NHIỆM VỤ CỦA BỘ PHẬN QUẢN LÝ AN TOÀN GIAO THÔNG",
     "QUYẾT ĐỊNH VỀ VIỆC GIAO NHIỆM VỤ NGƯỜI TRỰC TIẾP ĐIỀU HÀNH VẬN TẢI", "BẰNG TỐT NGHIỆP / VĂN BẰNG / CHỨNG CHỈ",
     "DANH MỤC THÀNH PHẦN HỒ SƠ", "GIẤY CHỨNG NHẬN ĐĂNG KÝ HỘ KINH DOANH / DOANH NGHIỆP"),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
