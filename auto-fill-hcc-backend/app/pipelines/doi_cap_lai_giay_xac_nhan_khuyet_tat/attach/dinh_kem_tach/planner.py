"""Đính kèm đổi, cấp lại Giấy xác nhận khuyết tật (1.001653) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính
kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → cổng chỉ có một dòng Đơn đề nghị nên mọi giấy vẫn vào dòng đó,
nhưng mỗi giấy là một tài liệu mang tên riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi
→ chạy chế độ không tách trên tệp gốc.

Tên tệp: Đơn và Giấy xác nhận khuyết tật cũ giữ tên planner đặt; giấy khác (CCCD, giấy y tế, giấy chưa rõ loại — planner
không tách đặt theo tiêu đề LLM hoặc tên tệp cắt) mang tên giấy của bước chia trang.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import (
    dat_ten_theo_giay,
    plan_tach_theo_trang,
    ten_giay_de_doc,
)
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import _LABELS
from ..dinh_kem_khong_tach.planner import plan as plan_without_split

_GIU_TEN = {_LABELS["don_de_nghi"], _LABELS["giay_xac_nhan_khuyet_tat"]}

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị đổi, cấp lại Giấy xác nhận khuyết tật',
    (
        'ĐƠN ĐỀ NGHỊ XÁC ĐỊNH, XÁC ĐỊNH LẠI MỨC ĐỘ KHUYẾT TẬT VÀ CẤP, ĐỔI, CẤP LẠI GIẤY XÁC NHẬN KHUYẾT TẬT'
        ' (MẪU SỐ 01)',
        'GIẤY XÁC NHẬN KHUYẾT TẬT',
    ),
)


def dat_ten_giay_da_cat(result: dict) -> dict:
    return dat_ten_theo_giay(result, ten_giay_de_doc, lambda item: item.get("documentName") in _GIU_TEN)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    result = await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
    return dat_ten_giay_da_cat(result)
