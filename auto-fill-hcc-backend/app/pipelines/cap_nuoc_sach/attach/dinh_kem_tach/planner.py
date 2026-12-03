"""Đính kèm đăng ký lắp đặt sử dụng nước sạch — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính
kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Đơn, CCCD, GCN quyền sử dụng đất, giấy ĐKKD vào đúng ô của nhánh
hộ gia đình / tổ chức như khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy
chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký lắp đặt sử dụng nước sạch',
    (
        'ĐƠN ĐĂNG KÝ / ĐƠN ĐỀ NGHỊ CẤP NƯỚC SẠCH (HỘ GIA ĐÌNH)',
        'ĐƠN ĐỀ NGHỊ CẤP NƯỚC (CƠ QUAN, TỔ CHỨC, DOANH NGHIỆP)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT',
        'GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP / QUYẾT ĐỊNH THÀNH LẬP',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
