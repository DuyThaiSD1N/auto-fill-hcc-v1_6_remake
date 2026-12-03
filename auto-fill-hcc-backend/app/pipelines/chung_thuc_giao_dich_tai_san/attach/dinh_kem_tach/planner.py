"""Đính kèm chứng thực giao dịch liên quan đến tài sản (2.001035) — chế độ TÁCH giấy tờ theo cài đặt "Tách giấy tờ".

Cán bộ hay scan cả bộ hồ sơ (giấy chứng nhận, CCCD, giấy ủy quyền… rồi hợp đồng + lời chứng ở các trang cuối) thành
MỘT PDF; planner không tách xếp nguyên tệp vào một dòng. Dùng lại hàm chia trang chung của các thủ tục cổng Bộ
(``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang,
hai mặt CCCD là một giấy, lời chứng thuộc hợp đồng liền trước), cắt từng giấy thành PDF con rồi chạy planner không
tách trên các giấy đã cắt → giấy chứng nhận → dòng giấy chứng nhận, dự thảo giao dịch → dòng "Dự thảo giao dịch",
CCCD / ủy quyền / giấy khác → thêm thành phần hồ sơ mới. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM
chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ yêu cầu chứng thực hợp đồng, giao dịch liên quan đến tài sản là động sản, quyền sử dụng đất, nhà ở",
    (
        "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT",
        "GIẤY CHỨNG NHẬN ĐĂNG KÝ XE",
        "HỢP ĐỒNG CHUYỂN NHƯỢNG / TẶNG CHO / MUA BÁN / THẾ CHẤP / ỦY QUYỀN",
        "GIẤY ỦY QUYỀN",
    ),
    ghi_chu=(
        "Trang \"LỜI CHỨNG THỰC\" (lời chứng của người thực hiện chứng thực) và các trang chữ ký của các bên thuộc "
        "hợp đồng / giao dịch liền trước, KHÔNG phải giấy mới. Giấy chứng nhận nhiều trang (trang sơ đồ thửa đất, "
        "trang những thay đổi sau khi cấp) là MỘT giấy."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
