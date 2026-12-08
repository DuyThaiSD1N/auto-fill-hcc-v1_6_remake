"""Đính kèm sửa đổi, bổ sung GP trang TTĐT tổng hợp (1.005452) — chế độ TÁCH giấy tờ (cài đặt "Tách giấy tờ" bật).

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách trên các giấy đã cắt → Đơn Mẫu 22 dòng 2; bản sao GCN ĐKDN, bản sao giấy phép, tài liệu mô tả ứng dụng
dòng 1 (mỗi giấy một tệp mang tên giấy). Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy
chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị sửa đổi, bổ sung giấy phép thiết lập trang thông tin điện tử tổng hợp",
    (
        "ĐƠN ĐỀ NGHỊ SỬA ĐỔI, BỔ SUNG GIẤY PHÉP THIẾT LẬP TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP (MẪU SỐ 22)",
        "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP",
        "GIẤY PHÉP THIẾT LẬP TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP (đã cấp)",
        "TÀI LIỆU MÔ TẢ ỨNG DỤNG",
        "CĂN CƯỚC CÔNG DÂN",
    ),
    ghi_chu=(
        "Đơn đề nghị dài 2–3 trang (Phần I–IV, trang ký, dòng đầu mối liên hệ) là MỘT giấy. Tiêu đề Đơn có cụm \"GIẤY PHÉP "
        "THIẾT LẬP TRANG…\" sau \"SỬA ĐỔI, BỔ SUNG\" — không phải giấy phép đã cấp. Giấy phép đã cấp (Điều 1 bảng thông "
        "tin, Điều 2, nơi nhận, chữ ký) là MỘT giấy."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
