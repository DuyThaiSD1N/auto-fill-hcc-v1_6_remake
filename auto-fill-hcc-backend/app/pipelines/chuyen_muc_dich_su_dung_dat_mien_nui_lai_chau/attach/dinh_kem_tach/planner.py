"""Đính kèm [Lai Châu] chuyển mục đích sử dụng đất (xã miền núi, biên giới; đảo; vùng khó khăn, 1.115578) — chế độ TÁCH
giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung (``an_toan_thuc_pham…plan_tach_theo_trang``, như các thủ tục đất đai Bắc Ninh / Lâm Đồng):
OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành
PDF con rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Đơn Mẫu 02 → dòng 1, trích lục / trích đo → dòng
2, Giấy chứng nhận / quyết định giao đất → dòng 3, CCCD và giấy ủy quyền → "Giấy tờ khác". Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị chuyển mục đích sử dụng đất',
    (
        'ĐƠN ĐỀ NGHỊ CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT (MẪU SỐ 02)',
        'TRÍCH LỤC / TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'QUYẾT ĐỊNH GIAO ĐẤT, CHO THUÊ ĐẤT, CHO PHÉP CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT',
        'GIẤY ỦY QUYỀN',
    ),
    ghi_chu=(
        'Đơn Mẫu số 02 hai trang là MỘT giấy. Giấy chứng nhận nhiều trang (trang sơ đồ thửa đất, trang những '
        'thay đổi sau khi cấp) là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
