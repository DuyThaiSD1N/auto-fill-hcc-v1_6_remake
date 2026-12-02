"""Đính kèm thẩm định BCNCKT đầu tư xây dựng (cổng Bộ Xây dựng) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi
đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Tờ trình, văn bản chủ trương, ĐTM, quy hoạch, khảo
sát, BCNCKT, giấy phép đầu tư… → đúng dòng như chế độ không tách; giấy không có dòng → dòng Tờ trình. Kế hoạch đổi
về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ trình thẩm định Báo cáo nghiên cứu khả thi đầu tư xây dựng",
    (
        "TỜ TRÌNH THẨM ĐỊNH BÁO CÁO NGHIÊN CỨU KHẢ THI",
        "QUYẾT ĐỊNH CHẤP THUẬN CHỦ TRƯƠNG ĐẦU TƯ",
        "QUYẾT ĐỊNH PHÊ DUYỆT BÁO CÁO ĐÁNH GIÁ TÁC ĐỘNG MÔI TRƯỜNG",
        "QUYẾT ĐỊNH PHÊ DUYỆT QUY HOẠCH",
        "BÁO CÁO KẾT QUẢ KHẢO SÁT XÂY DỰNG",
        "BÁO CÁO NGHIÊN CỨU KHẢ THI ĐẦU TƯ XÂY DỰNG",
        "DANH SÁCH NHÀ THẦU",
    ),
    ghi_chu=(
        "Báo cáo / thuyết minh nhiều chương, nhiều trang (kể cả mục lục, chương mới, bản vẽ, phụ lục kèm theo) là "
        "MỘT giấy."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
