"""Đính kèm đăng ký biện pháp bảo đảm Bắc Ninh (1.011441) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính
kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Phiếu 01a, hợp đồng thế chấp, GCN, giấy tờ tư cách pháp lý vào
đúng dòng như khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ
không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ yêu cầu đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất',
    (
        'PHIẾU YÊU CẦU ĐĂNG KÝ BIỆN PHÁP BẢO ĐẢM (MẪU SỐ 01A)',
        'HỢP ĐỒNG THẾ CHẤP / HỢP ĐỒNG BẢO ĐẢM',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP',
        'GIẤY GIỚI THIỆU / VĂN BẢN ỦY QUYỀN',
    ),
    ghi_chu=(
        'Trang "LỜI CHỨNG" công chứng và trang chữ ký thuộc hợp đồng liền trước, KHÔNG phải giấy mới. Giấy '
        'chứng nhận nhiều trang là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
