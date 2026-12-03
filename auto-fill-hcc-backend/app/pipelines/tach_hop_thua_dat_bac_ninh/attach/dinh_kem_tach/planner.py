"""Đính kèm tách thửa, hợp thửa đất Bắc Ninh (1.115458) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Đơn Mẫu 22, bản vẽ Mẫu 22a, GCN, CCCD, giấy phép đo đạc vào đúng
dòng như khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không
tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị tách thửa / hợp thửa đất',
    (
        'ĐƠN ĐỀ NGHỊ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (MẪU SỐ 22)',
        'BẢN VẼ TÁCH THỬA / HỢP THỬA (MẪU SỐ 22A)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'GIẤY PHÉP HOẠT ĐỘNG ĐO ĐẠC VÀ BẢN ĐỒ',
        'VĂN BẢN ỦY QUYỀN',
    ),
    ghi_chu='Bản vẽ tách thửa nhiều tờ là MỘT giấy. Giấy chứng nhận nhiều trang là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
