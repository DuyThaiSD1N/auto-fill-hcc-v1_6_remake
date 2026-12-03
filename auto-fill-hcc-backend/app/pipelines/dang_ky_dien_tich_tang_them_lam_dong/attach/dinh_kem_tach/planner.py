"""Đính kèm đăng ký, cấp GCN thửa đất có diện tích tăng thêm Lâm Đồng (1.116356) — chế độ TÁCH giấy tờ theo cài đặt "Có
tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Đơn Mẫu 18 + CCCD → dòng 1, GCN → dòng 2, giấy chứng minh diện
tích tăng thêm → dòng 3, mảnh trích đo → dòng 4, tờ khai thuế → dòng 5, văn bản đại diện → dòng 6 như khi tải riêng; tệp
quét gộp mảnh đo đạc + bản mô tả ranh giới được cắt nên dòng 3 và dòng 4 đều có giấy. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký, cấp Giấy chứng nhận đối với thửa đất có diện tích tăng thêm',
    (
        'ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 18)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT ĐÃ CẤP',
        'BẢN MÔ TẢ RANH GIỚI, MỐC GIỚI THỬA ĐẤT / GIẤY TỜ CHỨNG MINH DIỆN TÍCH TĂNG THÊM',
        'MẢNH TRÍCH ĐO / MẢNH ĐO ĐẠC CHỈNH LÝ THỬA ĐẤT',
        'TỜ KHAI THUẾ',
        'VĂN BẢN ỦY QUYỀN',
    ),
    ghi_chu='Mảnh trích đo / mảnh đo đạc chỉnh lý và bản mô tả ranh giới, mốc giới là HAI giấy khác nhau.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
