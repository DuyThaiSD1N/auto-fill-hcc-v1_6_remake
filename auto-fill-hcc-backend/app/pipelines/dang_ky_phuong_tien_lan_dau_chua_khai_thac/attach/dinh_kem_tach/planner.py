"""Đính kèm đăng ký phương tiện thủy nội địa lần đầu, phương tiện chưa khai thác (1.004088) — chế độ TÁCH giấy tờ.

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy; bản chính và bản sao chứng thực của cùng
giấy có thể là hai giấy, cùng vào một dòng), cắt từng giấy thành PDF con rồi chạy planner không tách của thủ tục này trên
các giấy đã cắt → hợp đồng + biên bản bàn giao → dòng 4, biên lai lệ phí trước bạ → dòng 5, Đơn + CCCD → dòng 6, Bản kê
khai điều kiện an toàn → dòng 9; kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ
không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đăng ký phương tiện thủy nội địa lần đầu",
    ("ĐƠN ĐỀ NGHỊ ĐĂNG KÝ PHƯƠNG TIỆN THỦY NỘI ĐỊA",
     "BẢN KÊ KHAI ĐIỀU KIỆN AN TOÀN CỦA PHƯƠNG TIỆN THỦY NỘI ĐỊA", "HỢP ĐỒNG MUA BÁN PHƯƠNG TIỆN THỦY NỘI ĐỊA",
     "BIÊN BẢN BÀN GIAO PHƯƠNG TIỆN", "GIẤY NỘP TIỀN VÀO NGÂN SÁCH NHÀ NƯỚC", "BIÊN LAI THU LỆ PHÍ TRƯỚC BẠ",
     "GIẤY CHỨNG NHẬN AN TOÀN KỸ THUẬT VÀ BẢO VỆ MÔI TRƯỜNG"),
    "Trang xác nhận của UBND cấp xã và trang ký của Đơn thuộc Đơn; biên bản bàn giao mở đầu bằng quốc hiệu là giấy "
    "MỚI.",
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
