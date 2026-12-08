"""Đính kèm công nhận hạng cơ sở lưu trú du lịch (1.004594) — chế độ TÁCH giấy tờ (cài đặt "Tách giấy tờ" bật).

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách trên các giấy đã cắt → danh sách nhân viên dòng 1, bản sao văn bằng / giấy xác nhận dòng 2, Đơn Mẫu
07 dòng 3, bản tự đánh giá dòng 4; trang bìa danh mục đi cùng dòng Đơn. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc (bộ hồ sơ gộp đính chung 4 dòng).
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị công nhận hạng cơ sở lưu trú du lịch",
    (
        "HỒ SƠ ĐỀ NGHỊ CÔNG NHẬN HẠNG CƠ SỞ LƯU TRÚ DU LỊCH (TRANG BÌA, DANH MỤC)",
        "ĐƠN ĐỀ NGHỊ CÔNG NHẬN HẠNG CƠ SỞ LƯU TRÚ DU LỊCH (MẪU SỐ 07)",
        "BẢN TỰ ĐÁNH GIÁ CHẤT LƯỢNG CỦA CƠ SỞ LƯU TRÚ DU LỊCH",
        "BẰNG / CHỨNG CHỈ (BẢN SAO CÓ CHỨNG THỰC)",
        "GIẤY XÁC NHẬN THỜI GIAN LÀM VIỆC TRONG LĨNH VỰC DU LỊCH",
        "DANH SÁCH NGƯỜI QUẢN LÝ VÀ NHÂN VIÊN TRONG CƠ SỞ LƯU TRÚ DU LỊCH",
    ),
    ghi_chu=(
        "Đơn đề nghị, bản tự đánh giá, danh sách nhân viên nhiều trang (bảng chạy sang trang sau, trang ký) mỗi loại là "
        "MỘT giấy. Mỗi văn bằng / chứng chỉ / giấy xác nhận thời gian làm việc kèm khung chứng thực là một giấy riêng. "
        "Trang bìa có bảng danh mục là một giấy riêng."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
