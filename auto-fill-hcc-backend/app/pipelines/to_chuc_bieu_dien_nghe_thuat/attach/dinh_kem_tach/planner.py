"""Đính kèm tổ chức biểu diễn nghệ thuật (1.009397) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → văn bản đề nghị, kịch bản / danh mục tác phẩm và giấy kèm theo vào
đúng dòng như khi tải riêng (trước đây phải tải mỗi giấy một tệp). Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR
/ LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị tổ chức biểu diễn nghệ thuật',
    (
        'VĂN BẢN ĐỀ NGHỊ TỔ CHỨC BIỂU DIỄN NGHỆ THUẬT (MẪU SỐ 02)',
        'KỊCH BẢN / DANH MỤC TÁC PHẨM',
        'BẢN DỊCH TIẾNG VIỆT',
        'GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP',
        'VĂN BẢN CHẤP THUẬN ĐỊA ĐIỂM',
    ),
    ghi_chu='Kịch bản / danh mục tác phẩm nhiều trang (kèm tên tác giả, người chịu trách nhiệm) là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
