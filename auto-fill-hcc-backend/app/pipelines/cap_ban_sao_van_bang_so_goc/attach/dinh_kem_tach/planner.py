"""Đính kèm cấp bản sao văn bằng, chứng chỉ từ sổ gốc (3.000465) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi
đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Phiếu BM04, bản photo văn bằng, CCCD vào dòng "Đơn đề nghị"; giấy
ủy quyền / chứng minh quan hệ vào dòng riêng, như khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR /
LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị cấp bản sao văn bằng, chứng chỉ từ sổ gốc',
    (
        'PHIẾU YÊU CẦU CẤP BẢN SAO VĂN BẰNG, CHỨNG CHỈ TỪ SỔ GỐC (MẪU BM04)',
        'BẰNG TỐT NGHIỆP / VĂN BẰNG, CHỨNG CHỈ (BẢN PHOTO)',
        'GIẤY ỦY QUYỀN / GIẤY TỜ CHỨNG MINH QUAN HỆ',
    ),
    ghi_chu='Bản photo văn bằng mặt trước và mặt sau là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
