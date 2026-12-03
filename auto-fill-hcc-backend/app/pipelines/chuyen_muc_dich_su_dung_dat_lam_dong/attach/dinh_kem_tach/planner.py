"""Đính kèm chuyển mục đích / chuyển hình thức / gia hạn / điều chỉnh thời hạn sử dụng đất Lâm Đồng (1.116365) — chế độ
TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Đơn + giấy ủy quyền + CCCD → dòng của mẫu đơn tương ứng, trích lục
/ trích đo → STT 23, GCN → STT 22 (theo các dòng cổng đang hiện), như khi tải riêng. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị chuyển mục đích sử dụng đất, chuyển hình thức, gia hạn, điều chỉnh thời hạn sử dụng đất',
    (
        'ĐƠN ĐỀ NGHỊ CHO PHÉP CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT (MẪU SỐ 02)',
        'ĐƠN ĐỀ NGHỊ CHUYỂN HÌNH THỨC SỬ DỤNG ĐẤT (MẪU SỐ 03)',
        'ĐƠN ĐỀ NGHỊ GIA HẠN / ĐIỀU CHỈNH THỜI HẠN SỬ DỤNG ĐẤT (MẪU SỐ 4A / 4B)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'TRÍCH LỤC / TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH',
        'GIẤY ỦY QUYỀN',
    ),
    ghi_chu='Giấy chứng nhận nhiều trang (kể cả trang bổ sung) là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
