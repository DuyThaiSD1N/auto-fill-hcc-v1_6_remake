"""Đính kèm cấp lại giấy phép khai thác khoáng sản (1.116659) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi
đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Văn bản đề nghị / Bản đồ / BC kết quả khai thác / BC ĐTM vào bốn
dòng tương ứng, quyết định phê duyệt ĐTM vào dòng ĐTM, giấy khác đính chung dòng Văn bản đề nghị. Phụ lục ranh giới đi
cùng Văn bản đề nghị, sơ đồ hiện trạng đi cùng BC kết quả (ảnh ánh xạ: không tách). Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị cấp lại giấy phép khai thác khoáng sản',
    (
        'VĂN BẢN ĐỀ NGHỊ CẤP LẠI GIẤY PHÉP KHAI THÁC KHOÁNG SẢN (MẪU SỐ 03)',
        'BẢN ĐỒ KHU VỰC KHAI THÁC KHOÁNG SẢN (MẪU SỐ 19)',
        'BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KHAI THÁC KHOÁNG SẢN',
        'BÁO CÁO ĐÁNH GIÁ TÁC ĐỘNG MÔI TRƯỜNG',
        'QUYẾT ĐỊNH PHÊ DUYỆT KẾT QUẢ THẨM ĐỊNH BÁO CÁO ĐTM / GIẤY PHÉP MÔI TRƯỜNG',
    ),
    ghi_chu=(
        'Trang "PHỤ LỤC RANH GIỚI, TỌA ĐỘ, MỨC SÂU … (Kèm theo Văn bản đề nghị …)" thuộc Văn bản đề nghị liền trước dù đầu '
        'trang có tên công ty. Bìa chính, bìa phụ, mục lục, danh mục viết tắt và các chương của Báo cáo ĐTM là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
