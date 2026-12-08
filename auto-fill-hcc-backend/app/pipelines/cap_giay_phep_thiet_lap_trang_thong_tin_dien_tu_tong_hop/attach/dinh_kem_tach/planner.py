"""Đính kèm cấp giấy phép thiết lập trang TTĐT tổng hợp (2.001098) — chế độ TÁCH giấy tờ (cài đặt "Tách giấy tờ" bật).

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách trên các giấy đã cắt → Đơn dòng 1, Đề án dòng 2, giao diện dòng 3, thỏa thuận dòng 4, GCN ĐKDN dòng 5
(hồ sơ mẫu 20 trang: Đơn 1–4, GCN 5–6, Đề án 7–11, giao diện 12–17, thỏa thuận 18–20). Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc (tệp gộp đính chung mọi dòng).
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp giấy phép thiết lập trang thông tin điện tử tổng hợp",
    (
        "ĐƠN ĐỀ NGHỊ CẤP GIẤY PHÉP THIẾT LẬP TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP (MẪU SỐ 16)",
        "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP / QUYẾT ĐỊNH THÀNH LẬP",
        "ĐỀ ÁN HOẠT ĐỘNG TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP",
        "BẢN IN MÀU GIAO DIỆN TRANG CHỦ VÀ CÁC TRANG CHUYÊN MỤC CHÍNH",
        "VĂN BẢN THỎA THUẬN HỢP TÁC CUNG CẤP NGUỒN TIN",
        "CĂN CƯỚC CÔNG DÂN",
    ),
    ghi_chu=(
        "Đơn đề nghị dài 3–5 trang (Phần I–IV, trang ký, dòng đầu mối liên hệ) là MỘT giấy. Đề án hoạt động nhiều trang "
        "(kể cả dòng \"Kèm theo Đơn đề nghị…\" dưới tiêu đề) là MỘT giấy. Bản in giao diện cùng các trang ảnh chụp trang "
        "chủ / chuyên mục là MỘT giấy. Văn bản thỏa thuận hợp tác kèm trang lời chứng thực bản sao là MỘT giấy."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
