"""Đính kèm cấp thẻ hướng dẫn viên du lịch tại điểm Đà Nẵng (1.001440) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ
khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → đơn, ảnh chân dung và giấy kèm theo vào đúng dòng như khi tải
riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị cấp thẻ hướng dẫn viên du lịch tại điểm',
    (
        'ĐƠN ĐỀ NGHỊ CẤP THẺ HƯỚNG DẪN VIÊN DU LỊCH TẠI ĐIỂM (MẪU SỐ 06)',
        'ẢNH CHÂN DUNG 3x4',
        'CHỨNG CHỈ / GIẤY CHỨNG NHẬN NGHIỆP VỤ HƯỚNG DẪN DU LỊCH',
        'BẰNG TỐT NGHIỆP',
    ),
    ghi_chu='Trang chỉ có ẢNH CHÂN DUNG là một giấy riêng.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
