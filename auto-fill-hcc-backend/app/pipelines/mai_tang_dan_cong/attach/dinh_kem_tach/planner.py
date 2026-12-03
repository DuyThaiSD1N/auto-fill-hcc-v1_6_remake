"""Đính kèm mai táng phí dân công hỏa tuyến (QĐ 49/2015/QĐ-TTg) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi
đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Quyết định trợ cấp một lần và Trích lục khai tử vào hai ô cố định;
Bản khai 02-MTP, Biên bản 80A và CCCD vào dòng của chúng như khi tải riêng. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị giải quyết chế độ mai táng phí đối với dân công hỏa tuyến',
    (
        'BẢN KHAI CỦA THÂN NHÂN ĐỀ NGHỊ HƯỞNG CHẾ ĐỘ MAI TÁNG PHÍ (MẪU 02-MTP)',
        'BẢN TRÍCH SAO QUYẾT ĐỊNH HƯỞNG TRỢ CẤP MỘT LẦN',
        'TRÍCH LỤC KHAI TỬ / GIẤY CHỨNG TỬ',
        'BIÊN BẢN HỌP ĐỒNG THUẬN CỦA NHỮNG NGƯỜI CÙNG HÀNG THỪA KẾ (MẪU SỐ 80A)',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
