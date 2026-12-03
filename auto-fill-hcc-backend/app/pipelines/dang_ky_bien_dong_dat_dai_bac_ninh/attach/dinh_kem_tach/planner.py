"""Đính kèm đăng ký biến động QSDĐ Bắc Ninh (1.115468 / 1.115470) — chế độ TÁCH giấy tờ theo cài đặt "Có tách
hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → mỗi giấy vào đúng dòng của bảng thủ tục (bản chuyển quyền 1.115468
hoặc bản thỏa thuận 1.115470) như khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy
lỗi → chạy chế độ không tách trên tệp gốc.
"""

from functools import partial

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach import catalog
from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký biến động quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất',
    (
        'ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 18)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'HỢP ĐỒNG / VĂN BẢN CHUYỂN QUYỀN',
        'VĂN BẢN THỎA THUẬN CỦA CÁC THÀNH VIÊN HỘ GIA ĐÌNH / CỦA VỢ VÀ CHỒNG',
        'BẢN ÁN / QUYẾT ĐỊNH CỦA TÒA ÁN',
        'GIẤY ỦY QUYỀN / VĂN BẢN ĐẠI DIỆN',
    ),
    ghi_chu=(
        'Trang "LỜI CHỨNG" công chứng / chứng thực và trang chữ ký thuộc văn bản liền trước, KHÔNG phải giấy '
        'mới. Giấy chứng nhận nhiều trang là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None,
               ma: str = catalog.MA_CHUYEN_QUYEN) -> dict:
    # Giấy đã cắt chạy planner không tách của ĐÚNG thủ tục (bảng 1.115468 hay 1.115470).
    return await plan_tach_theo_trang(partial(plan_without_split, ma=ma), SYSTEM_PROMPT, files, options, session)
