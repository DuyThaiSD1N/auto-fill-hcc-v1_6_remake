"""Đính kèm [Đà Nẵng] giao đất, cho thuê đất, chuyển mục đích sử dụng đất — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ
sơ khi đính kèm".

Dùng lại hàm chia trang chung (``an_toan_thuc_pham…plan_tach_theo_trang``, như các thủ tục đất đai Bắc Ninh / Lâm Đồng /
Lai Châu / Ninh Bình): OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy),
cắt từng giấy thành PDF con rồi chạy planner không tách của thủ tục trên các giấy đã cắt → mỗi giấy vào đúng dòng như
khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên
tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị giao đất, cho thuê đất, chuyển mục đích hoặc gia hạn sử dụng đất',
    (
        'ĐƠN ĐỀ NGHỊ GIAO ĐẤT, CHO THUÊ ĐẤT, CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT (MẪU SỐ 01)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'QUYẾT ĐỊNH GIAO ĐẤT, CHO THUÊ ĐẤT',
        'VĂN BẢN PHÊ DUYỆT DỰ ÁN / CHẤP THUẬN CHỦ TRƯƠNG ĐẦU TƯ',
        'PHƯƠNG ÁN SỬ DỤNG TẦNG ĐẤT MẶT (MẪU SỐ 26)',
        'TỜ KHAI LỆ PHÍ TRƯỚC BẠ / TỜ KHAI THUẾ',
        'VĂN BẢN ỦY QUYỀN / VĂN BẢN VỀ VIỆC ĐẠI DIỆN',
    ),
    ghi_chu=(
        'Giấy chứng nhận nhiều trang (trang sơ đồ thửa đất, trang những thay đổi sau khi cấp, trang bổ sung) '
        'là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
