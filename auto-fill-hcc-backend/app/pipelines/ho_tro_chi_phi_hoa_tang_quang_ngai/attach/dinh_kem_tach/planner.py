"""Đính kèm hỗ trợ chi phí khuyến khích hỏa táng Quảng Ngãi (Quảng Ngãi) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ
sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Tờ khai vào dòng Mẫu 01 / 02, Hợp đồng + hóa đơn chung một dòng,
giấy khác về dòng Tờ khai như khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi →
chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị hỗ trợ chi phí khuyến khích sử dụng hình thức hỏa táng',
    (
        'TỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ KHUYẾN KHÍCH SỬ DỤNG HÌNH THỨC HỎA TÁNG (MẪU SỐ 01 / MẪU SỐ 02)',
        'HỢP ĐỒNG DỊCH VỤ HỎA TÁNG',
        'HÓA ĐƠN GIÁ TRỊ GIA TĂNG / HÓA ĐƠN BÁN HÀNG',
        'TRÍCH LỤC KHAI TỬ / GIẤY BÁO TỬ',
        'GIẤY ỦY QUYỀN / GIẤY GIỚI THIỆU',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
