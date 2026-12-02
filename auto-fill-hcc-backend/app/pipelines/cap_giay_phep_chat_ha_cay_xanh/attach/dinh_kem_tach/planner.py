"""Đính kèm cấp giấy phép chặt hạ, dịch chuyển cây xanh (cổng Bộ Xây dựng) — chế độ TÁCH giấy tờ theo cài đặt "Có tách
hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Đơn (Mẫu 01) → dòng 1, ảnh chụp hiện trạng cây xanh
→ dòng 2; CCCD / GCN QSDĐ → dòng 1. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy
chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp giấy phép chặt hạ, dịch chuyển cây xanh",
    (
        "ĐƠN ĐỀ NGHỊ CẤP GIẤY PHÉP CHẶT HẠ, DỊCH CHUYỂN CÂY XANH",
        "ẢNH CHỤP HIỆN TRẠNG CÂY XANH",
        "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT",
    ),
    ghi_chu="Nhiều trang ảnh chụp hiện trạng cây xanh liên tiếp là MỘT giấy.",
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
