"""Đính kèm xác định, xác định lại mức độ khuyết tật (cổng Bộ Y tế, 1.001699) — chế độ TÁCH giấy tờ theo cài đặt.

Dùng lại hàm chia trang của ATTP Bộ Y tế 1.013855 (``plan_tach_theo_trang``): OCR tệp gốc, LLM chia giấy theo trang
trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy planner không tách của
thủ tục này trên các giấy đã cắt → Đơn Mẫu số 01 vào ô Đơn, bệnh án / giấy ra viện / CCCD vào ô giấy tờ liên quan, kết
luận GĐYK trước 01/6/2012 vào ô kết luận; kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi →
chạy chế độ không tách trên tệp gốc.

Tên tệp: planner không tách đặt tên theo ô ("Giấy tờ liên quan đến khuyết tật") nên bộ hồ sơ y tế cắt ra chục giấy
cùng một tên (req_3a66de465bf7). Mỗi giấy đã cắt mang tên giấy của bước chia trang ("Kết quả xét nghiệm", "Bệnh án ung
bướu", "Phiếu kết quả chụp Xquang 2"…); riêng Đơn Mẫu số 01 đã nhận ra giữ tên chuẩn của ô.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import (
    dat_ten_theo_giay,
    plan_tach_theo_trang,
    ten_giay_de_doc,
)
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import _DOC_APPLICATION, _DOC_OTHER
from ..dinh_kem_khong_tach.planner import plan as plan_without_split
from .prompt import SYSTEM_PROMPT


def _la_don(item: dict) -> bool:
    """Đơn Mẫu số 01 đã nhận ra (giấy chưa rõ loại cũng vào ô Đơn nhưng detectedType "other")."""
    return item.get("slotKey") == _DOC_APPLICATION and item.get("detectedType") != _DOC_OTHER


def dat_ten_giay_da_cat(result: dict) -> dict:
    """Mục đính một giấy đã cắt → tên giấy của bước chia trang, trừ Đơn Mẫu số 01 đã nhận ra (tên ô đã đúng)."""
    return dat_ten_theo_giay(result, ten_giay_de_doc, _la_don)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    result = await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
    return dat_ten_giay_da_cat(result)
