"""Đính kèm hỗ trợ chi phí vận chuyển người tử vong đến cơ sở hỏa táng (3.000721) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Đơn vào dòng 1, Hợp đồng + Biên bản giao nhận vào dòng 3 (PDF gộp không còn phải đính chung vào cả hai dòng). Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị hỗ trợ chi phí vận chuyển người tử vong đến cơ sở hỏa táng',
    (
        'ĐƠN ĐỀ NGHỊ HỖ TRỢ CHI PHÍ VẬN CHUYỂN NGƯỜI TỬ VONG ĐẾN CƠ SỞ HỎA TÁNG',
        'HỢP ĐỒNG DỊCH VỤ HỎA TÁNG',
        'BIÊN BẢN GIAO NHẬN HŨ ĐỰNG TRO CỐT',
        'GIẤY ỦY QUYỀN / GIẤY GIỚI THIỆU',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
