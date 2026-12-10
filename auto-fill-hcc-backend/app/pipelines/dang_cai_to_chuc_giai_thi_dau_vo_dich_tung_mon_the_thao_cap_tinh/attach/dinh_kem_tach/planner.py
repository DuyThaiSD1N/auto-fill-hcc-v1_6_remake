"""Đính kèm đăng cai tổ chức giải thi đấu vô địch từng môn thể thao cấp tỉnh (1.001782) — chế độ TÁCH giấy tờ (cài đặt
"Tách giấy tờ" bật).

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách trên các giấy đã cắt → tệp gộp cả 3 giấy (Đơn trang 1–4, Điều lệ 5–9, Chương trình 10–12) thành 3 giấy:
Điều lệ dòng 1, Đơn dòng 2, Chương trình thi đấu dòng 3, mỗi dòng chỉ nhận đúng trang của giấy đó. Kế hoạch đổi về tệp gốc
bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc (đính chung).
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị đăng cai tổ chức giải thi đấu vô địch từng môn thể thao cấp tỉnh",
    (
        "ĐƠN XIN ĐĂNG CAI TỔ CHỨC GIẢI THI ĐẤU",
        "ĐIỀU LỆ (giải thi đấu)",
        "CHƯƠNG TRÌNH THI ĐẤU",
        "CĂN CƯỚC CÔNG DÂN",
    ),
    ghi_chu=(
        "Đơn xin đăng cai dài nhiều trang (thông tin đơn vị, nội dung đề nghị, bảng cơ sở vật chất, bảng thu chi, biện "
        "pháp bảo đảm an toàn, hồ sơ kèm theo, cam kết, trang ký) là MỘT giấy. Điều lệ nhiều Chương / Điều, bảng Ban tổ "
        "chức, bảng khen thưởng, trang ký là MỘT giấy — tiêu đề \"Chương II\", \"Chương III\" không mở giấy mới. Chương "
        "trình thi đấu gồm thông tin chung, bảng hoạt động, bảng lịch từng trận tiếp nhiều trang, ghi chú, trang ký là MỘT "
        "giấy — trang chỉ có bảng lịch tiếp theo không mở giấy mới."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
