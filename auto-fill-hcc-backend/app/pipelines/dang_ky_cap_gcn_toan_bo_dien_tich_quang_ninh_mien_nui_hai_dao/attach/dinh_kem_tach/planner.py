"""Đính kèm [Quảng Ninh] đăng ký, cấp GCN toàn bộ diện tích đất đang sử dụng (miền núi, hải đảo) — chế độ TÁCH giấy tờ
theo cài đặt "Có tách hồ sơ khi đính kèm".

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
    'hồ sơ đăng ký, cấp Giấy chứng nhận đối với toàn bộ diện tích đất đang sử dụng',
    (
        'ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 18)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'PHIẾU ĐO ĐẠC CHỈNH LÝ / MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH',
        'PHIẾU XÁC NHẬN KẾT QUẢ ĐO ĐẠC HIỆN TRẠNG THỬA ĐẤT',
        'GIẤY TỜ CHỨNG MINH PHẦN DIỆN TÍCH TĂNG THÊM',
        'CÔNG VĂN XÁC NHẬN NHÀ Ở',
        'TỜ KHAI LỆ PHÍ TRƯỚC BẠ / TỜ KHAI THUẾ',
        'VĂN BẢN ỦY QUYỀN / VĂN BẢN VỀ VIỆC ĐẠI DIỆN',
    ),
    ghi_chu=(
        'Bản photo Giấy chứng nhận, đơn đăng ký cũ, công văn quét chung với phiếu đo đạc là các giấy riêng. '
        'Giấy chứng nhận nhiều trang (trang sơ đồ thửa đất, trang những thay đổi sau khi cấp, trang bổ sung) '
        'là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
