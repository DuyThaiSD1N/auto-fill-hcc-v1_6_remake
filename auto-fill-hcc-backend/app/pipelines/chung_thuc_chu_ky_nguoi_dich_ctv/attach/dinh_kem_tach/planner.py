"""Đính kèm chứng thực chữ ký người dịch (2.000992 / 2.001008) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi
đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → giấy đầu vào dòng cố định, các giấy sau thêm thành phần hồ sơ mới;
mỗi giấy mang tên của bước chia trang. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy
chế độ không tách trên tệp gốc.
"""

from app.pipelines._shared.ten_tai_lieu_tu_phap import ten_sach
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
    """Ô "Tên tài liệu" của cổng chỉ nhận chữ, số, khoảng trắng, gạch; ≤ 45 ký tự."""
    return ten_sach(name, "Bản dịch")


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    # Mỗi giấy đã cắt lấy tên giấy của bước chia trang; mục đính cả tệp giữ tên planner không tách đặt.
    result = await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
    return dat_ten_theo_giay(result, _ten_tai_lieu)
