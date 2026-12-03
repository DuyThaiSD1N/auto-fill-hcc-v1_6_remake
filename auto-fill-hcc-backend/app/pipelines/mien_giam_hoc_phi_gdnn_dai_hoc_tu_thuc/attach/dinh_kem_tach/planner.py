"""Đính kèm đề nghị miễn, giảm học phí GDNN, GDĐH tư thục (1.014335) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ
khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Giấy xác nhận, giấy tờ đối tượng, CCCD, khai sinh, bằng vào dòng
giấy tờ chứng minh đối tượng; Đơn PL IV, Dự toán PL VI vào dòng Đơn, mỗi giấy một tệp như khi tải riêng. Kế hoạch đổi về
tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị miễn, giảm học phí',
    (
        'ĐƠN ĐỀ NGHỊ CHI TRẢ TIỀN MIỄN, GIẢM HỌC PHÍ (PHỤ LỤC IV)',
        'DỰ TOÁN KINH PHÍ CẤP BÙ TIỀN MIỄN, GIẢM HỌC PHÍ (PHỤ LỤC VI)',
        'GIẤY XÁC NHẬN (PHỤ LỤC V / MẪU CỦA NHÀ TRƯỜNG)',
        'GIẤY KHAI SINH',
        'BẰNG TỐT NGHIỆP',
        'GIẤY TIẾP NHẬN HỒ SƠ VÀ HẸN TRẢ KẾT QUẢ',
    ),
    ghi_chu='Bằng tốt nghiệp kèm bảng điểm / phụ lục văn bằng là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
