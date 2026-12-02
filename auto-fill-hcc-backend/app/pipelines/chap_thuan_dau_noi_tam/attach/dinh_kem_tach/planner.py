"""Đính kèm chấp thuận vị trí đấu nối tạm vào đường bộ đang khai thác (cổng Bộ Xây dựng) — chế độ TÁCH giấy tờ theo
cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → hợp đồng thi công / văn bản chấp thuận chủ trương →
dòng 1, Đơn → dòng 2, bản vẽ nút giao → dòng 3; CCCD → dòng 2. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR
/ LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị chấp thuận vị trí đấu nối tạm vào đường bộ đang khai thác",
    (
        "VĂN BẢN ĐỀ NGHỊ CHẤP THUẬN VỊ TRÍ ĐẤU NỐI TẠM",
        "HỢP ĐỒNG THI CÔNG XÂY DỰNG",
        "VĂN BẢN CHẤP THUẬN CHỦ TRƯƠNG ĐẦU TƯ / CÔNG VĂN / NGHỊ QUYẾT",
        "HỒ SƠ THIẾT KẾ BẢN VẼ THI CÔNG NÚT GIAO",
    ),
    ghi_chu=(
        "Bộ bản vẽ thiết kế gồm nhiều tờ liên tiếp (mặt bằng, mặt đứng, mặt cắt, móng, mỗi tờ có khung tên riêng) "
        "là MỘT giấy, không tách từng tờ."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
