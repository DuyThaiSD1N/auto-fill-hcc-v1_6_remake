"""Đính kèm [Quảng Ninh] chuyển mục đích sử dụng đất (miền núi, hải đảo) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ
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
    'hồ sơ đề nghị chuyển mục đích, chuyển hình thức hoặc gia hạn sử dụng đất',
    (
        'ĐƠN ĐỀ NGHỊ CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT (MẪU SỐ 02 / 03 / 10 / 23)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'QUYẾT ĐỊNH GIAO ĐẤT, CHO THUÊ ĐẤT, CHO PHÉP CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT',
        'GIẤY TỜ CHỨNG MINH THUỘC ĐỐI TƯỢNG MIỄN, GIẢM NGHĨA VỤ TÀI CHÍNH',
        'TỜ KHAI LỆ PHÍ TRƯỚC BẠ / TỜ KHAI THUẾ',
        'VĂN BẢN ỦY QUYỀN / VĂN BẢN VỀ VIỆC ĐẠI DIỆN',
    ),
    ghi_chu=(
        'Giấy chứng nhận nhiều trang (trang sơ đồ thửa đất, trang những thay đổi sau khi cấp, trang bổ sung) '
        'là MỘT giấy. Tờ khai lệ phí trước bạ, tờ khai thuế sử dụng đất phi nông nghiệp, tờ khai thuế thu '
        'nhập cá nhân là các giấy riêng.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
