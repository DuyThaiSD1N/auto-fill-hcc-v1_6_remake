"""Đính kèm đăng ký biến động chuyển nhượng, thừa kế, tặng cho Bắc Ninh (1.013831) — chế độ TÁCH giấy tờ theo cài đặt
"Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Đơn Mẫu 18, GCN, hợp đồng / văn bản chuyển quyền, CCCD các bên vào
đúng dòng như khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ
không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký biến động quyền sử dụng đất do chuyển nhượng, thừa kế, tặng cho, góp vốn',
    (
        'ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 18)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'HỢP ĐỒNG CHUYỂN NHƯỢNG / TẶNG CHO / VĂN BẢN THỪA KẾ / GÓP VỐN',
    ),
    ghi_chu=(
        'Trang "LỜI CHỨNG" công chứng / chứng thực và trang chữ ký thuộc hợp đồng liền trước, KHÔNG phải giấy'
        ' mới. Giấy chứng nhận nhiều trang là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
