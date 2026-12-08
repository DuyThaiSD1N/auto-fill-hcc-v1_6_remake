"""Đính kèm công nhận điểm du lịch (1.004528) — chế độ TÁCH giấy tờ (cài đặt "Tách giấy tờ" bật).

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách trên các giấy đã cắt → Đơn đề nghị dòng 1, Bản thuyết minh dòng 2 (hồ sơ mẫu: trang 1 / trang 2–5).
Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc (tệp gộp
đính chung 2 dòng).
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị công nhận điểm du lịch",
    (
        "ĐƠN ĐỀ NGHỊ CÔNG NHẬN ĐIỂM DU LỊCH (MẪU SỐ 01)",
        "BẢN THUYẾT MINH VỀ ĐIỀU KIỆN CÔNG NHẬN ĐIỂM DU LỊCH",
        "BẢN ĐỒ RANH GIỚI ĐIỂM DU LỊCH",
        "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP",
    ),
    ghi_chu=(
        "Bản thuyết minh nhiều trang (mục I–IV, bảng tổng hợp đánh giá chạy sang trang sau, trang ký) là MỘT giấy, kể cả "
        "khi dưới tiêu đề có dòng \"Kèm theo Đơn đề nghị…\". Đơn đề nghị thường chỉ một trang."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
