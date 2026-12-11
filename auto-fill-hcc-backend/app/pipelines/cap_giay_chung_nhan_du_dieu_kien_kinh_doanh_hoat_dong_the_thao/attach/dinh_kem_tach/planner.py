"""Đính kèm cấp Giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao (1.002396) — chế độ TÁCH giấy tờ (cài đặt
"Tách giấy tờ" bật).

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách trên các giấy đã cắt → tệp gộp (Thông tin GCN ĐKDN, Đơn Mẫu 02, Bản tóm tắt Mẫu 3) thành 3 giấy: GCN
dòng 1, Đơn dòng 2, Bản tóm tắt dòng 3 (cả 2 trang của Bản tóm tắt là MỘT giấy). Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc (đính chung).
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp Giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao",
    (
        "THÔNG TIN GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP / GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP",
        "ĐƠN ĐỀ NGHỊ CẤP GIẤY CHỨNG NHẬN ĐỦ ĐIỀU KIỆN KINH DOANH HOẠT ĐỘNG THỂ THAO",
        "TÓM TẮT TÌNH HÌNH CHUẨN BỊ CÁC ĐIỀU KIỆN KINH DOANH",
        "CĂN CƯỚC CÔNG DÂN",
        "HỘ CHIẾU",
    ),
    ghi_chu=(
        "Bản tóm tắt tình hình chuẩn bị các điều kiện kinh doanh gồm mục 1–7 (tên doanh nghiệp, trụ sở, người đại diện, "
        "tóm tắt, nhân viên chuyên môn, nguồn tài chính, cơ sở vật chất) tiếp sang trang sau rồi trang ký là MỘT giấy — "
        "trang chỉ có mục 6, mục 7 hoặc chữ ký không mở giấy mới. Đơn đề nghị mục 1–7 kèm chữ ký là MỘT giấy."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
