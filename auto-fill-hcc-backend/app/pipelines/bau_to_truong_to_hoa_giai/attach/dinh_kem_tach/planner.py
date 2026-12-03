"""Đính kèm bầu tổ trưởng tổ hòa giải (2.000950) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → biên bản vào dòng STT 1, văn bản đề nghị vào dòng STT 2 (nhiều
giấy cùng dòng gộp một PDF). Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ
không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị công nhận tổ trưởng tổ hòa giải',
    (
        'BIÊN BẢN KẾT QUẢ BIỂU QUYẾT BẦU TỔ TRƯỞNG TỔ HÒA GIẢI (MẪU 04)',
        'BIÊN BẢN BẦU HÒA GIẢI VIÊN (MẪU 01)',
        'GIẤY ĐỀ NGHỊ CÔNG NHẬN TỔ TRƯỞNG TỔ HÒA GIẢI (MẪU 07)',
        'DANH SÁCH ĐỀ NGHỊ CÔNG NHẬN HÒA GIẢI VIÊN (MẪU 06)',
        'TỔNG HỢP DANH SÁCH HÒA GIẢI VIÊN (MẪU 10)',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
