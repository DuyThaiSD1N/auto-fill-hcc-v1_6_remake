"""Đính kèm chứng thực chữ ký người dịch (2.000992 / 2.001008) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi
đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → giấy đầu vào dòng cố định, các giấy sau thêm thành phần hồ sơ mới;
mỗi giấy mang tên của bước chia trang. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy
chế độ không tách trên tệp gốc.
"""

from app.pipelines._shared import normalize_document_name
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import dat_ten_theo_giay, plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ yêu cầu chứng thực chữ ký người dịch',
    (
        'BẢN DỊCH',
        'GIẤY TỜ, VĂN BẢN CẦN DỊCH',
    ),
    ghi_chu='Trang LỜI CHỨNG / lời cam đoan của người dịch thuộc bản dịch liền trước, KHÔNG phải giấy mới.',
)


def _ten_tai_lieu(name: str) -> str:
    """Ô "Tên tài liệu" của cổng chỉ nhận chữ, số, khoảng trắng, gạch; bỏ "/" "." trước để Path.stem không cắt tên."""
    return normalize_document_name(name.replace("/", " ").replace(".", " "), "Bản dịch")


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    # Planner không tách không đọc chữ, đặt tên theo tên tệp ("bo_trang_1-2") → mỗi giấy đã cắt lấy tên giấy của bước
    # chia trang.
    result = await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
    return dat_ten_theo_giay(result, _ten_tai_lieu)
