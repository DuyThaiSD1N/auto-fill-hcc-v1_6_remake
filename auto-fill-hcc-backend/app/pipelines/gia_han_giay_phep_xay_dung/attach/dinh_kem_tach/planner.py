"""Đính kèm gia hạn giấy phép xây dựng (1.013227, cổng Bộ Xây dựng) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ
khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Đơn, CCCD, ủy quyền → dòng 1 (Đơn đứng trước); GPXD
đã cấp → dòng 2; GCN QSDĐ → "Thêm giấy tờ". Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy
lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị gia hạn giấy phép xây dựng",
    (
        "ĐƠN ĐỀ NGHỊ GIA HẠN GIẤY PHÉP XÂY DỰNG",
        "GIẤY PHÉP XÂY DỰNG",
        "GIẤY ỦY QUYỀN",
        "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT",
    ),
    ghi_chu="Các tờ bản vẽ đóng dấu \"kèm theo giấy phép\" nằm ngay sau Giấy phép xây dựng thuộc giấy phép đó.",
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
