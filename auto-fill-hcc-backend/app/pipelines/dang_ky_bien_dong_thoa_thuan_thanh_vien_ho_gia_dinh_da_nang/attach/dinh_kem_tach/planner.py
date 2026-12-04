"""Đính kèm [Đà Nẵng] đăng ký biến động theo thỏa thuận thành viên hộ gia đình (1.013980) — chế độ TÁCH giấy tờ theo cài
đặt "Có tách hồ sơ khi đính kèm".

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
    'hồ sơ đăng ký biến động quyền sử dụng đất theo thỏa thuận, bản án, quyết định',
    (
        'ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 18)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'HỢP ĐỒNG CHUYỂN NHƯỢNG / MUA BÁN TÀI SẢN ĐẤU GIÁ / THẾ CHẤP QUYỀN SỬ DỤNG ĐẤT',
        'BẢN VẼ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (MẪU SỐ 22)',
        'BIÊN BẢN HÒA GIẢI THÀNH / BẢN ÁN / QUYẾT ĐỊNH THI HÀNH ÁN',
        'VĂN BẢN THỎA THUẬN HỘ GIA ĐÌNH / VỢ CHỒNG',
        'TỜ KHAI LỆ PHÍ TRƯỚC BẠ / TỜ KHAI THUẾ',
        'VĂN BẢN ỦY QUYỀN / VĂN BẢN VỀ VIỆC ĐẠI DIỆN',
    ),
    ghi_chu=(
        'Hợp đồng kèm lời chứng công chứng / chứng thực ở trang cuối là MỘT giấy. Giấy chứng nhận nhiều trang '
        '(trang sơ đồ thửa đất, trang những thay đổi sau khi cấp, trang bổ sung) là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
