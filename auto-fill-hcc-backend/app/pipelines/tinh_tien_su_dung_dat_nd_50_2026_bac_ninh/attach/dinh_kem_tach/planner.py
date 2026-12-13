"""Đính kèm 1.115148 Bắc Ninh — chế độ TÁCH giấy tờ theo cài đặt "Tách giấy tờ".

Dùng lại hàm chia trang chung (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM chia giấy theo trang trong
một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy rồi chạy planner không tách trên các giấy đã cắt →
Văn bản đề nghị vào dòng TP-G12.00011111, giấy khác vào "File đính kèm khác". OCR / LLM lỗi → chế độ không tách.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị tính hoặc tính lại tiền sử dụng đất",
    (
        "VĂN BẢN ĐỀ NGHỊ TÍNH HOẶC TÍNH LẠI TIỀN SỬ DỤNG ĐẤT",
        "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT",
        "QUYẾT ĐỊNH",
        "THÔNG BÁO NỘP TIỀN SỬ DỤNG ĐẤT",
        "GIẤY NỘP TIỀN VÀO NGÂN SÁCH NHÀ NƯỚC",
        "GIẤY ỦY QUYỀN",
    ),
    ghi_chu=(
        "Văn bản đề nghị có các mục I–VI (thông tin người đề nghị, thửa đất, trường hợp đề nghị, nội dung, cam kết, "
        "tài liệu kèm theo) và trang ký \"NGƯỜI ĐỀ NGHỊ\": tất cả là MỘT giấy, dù mục VI có liệt kê tên giấy khác."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
