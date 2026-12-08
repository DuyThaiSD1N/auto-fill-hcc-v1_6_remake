"""Đính kèm cấp lại Chứng chỉ hành nghề dược (1.014100) — chế độ TÁCH giấy tờ theo cài đặt.

Dùng lại hàm chia trang của ATTP Bộ Y tế 1.013855 (``plan_tach_theo_trang``): OCR tệp gốc, LLM chia giấy theo trang
trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy planner không tách trên
các giấy đã cắt → Đơn Mẫu 04 (hồ sơ mẫu trang 1–2) dòng 1, bản chứng chỉ đã cấp (trang 3) dòng 2; kế hoạch đổi về tệp
gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp lại Chứng chỉ hành nghề dược",
    (
        "ĐƠN ĐỀ NGHỊ CẤP LẠI CHỨNG CHỈ HÀNH NGHỀ DƯỢC (MẪU SỐ 04)",
        "CHỨNG CHỈ HÀNH NGHỀ DƯỢC (đã được cấp)",
        "CĂN CƯỚC CÔNG DÂN",
    ),
    ghi_chu=(
        "Đơn đề nghị cấp lại dài 2 trang (trang 2 có ảnh chân dung 4x6, chữ ký \"NGƯỜI LÀM ĐƠN\", ghi chú) là MỘT giấy. "
        "Tiêu đề Đơn có cụm \"Chứng chỉ hành nghề dược\" — không phải bản chứng chỉ. Bản chứng chỉ đã cấp (\"GIÁM ĐỐC SỞ "
        "Y TẾ\", \"CHỨNG NHẬN:\", phạm vi hoạt động chuyên môn) là MỘT giấy."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
