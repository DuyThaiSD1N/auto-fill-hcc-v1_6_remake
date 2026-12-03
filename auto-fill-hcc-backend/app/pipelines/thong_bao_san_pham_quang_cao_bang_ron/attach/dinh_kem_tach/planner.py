"""Đính kèm thông báo sản phẩm quảng cáo trên bảng quảng cáo, băng-rôn (1.004650) — chế độ TÁCH giấy tờ theo cài đặt "Có
tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → mỗi giấy vào đúng dòng thành phần như khi tải riêng (ma-két / phối
cảnh, hợp chuẩn hợp quy, địa điểm…). Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế
độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ thông báo sản phẩm quảng cáo trên bảng quảng cáo, băng-rôn',
    (
        'THÔNG BÁO SẢN PHẨM QUẢNG CÁO TRÊN BẢNG QUẢNG CÁO, BĂNG-RÔN (MẪU SỐ 01)',
        'GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP',
        'MA-KÉT / BẢN PHỐI CẢNH SẢN PHẨM QUẢNG CÁO',
        'GIẤY CHỨNG NHẬN HỢP CHUẨN / HỢP QUY',
        'THÔNG BÁO KHUYẾN MẠI',
        'VĂN BẢN VỀ QUYỀN SỬ DỤNG ĐỊA ĐIỂM',
        'GIẤY PHÉP XÂY DỰNG',
    ),
    ghi_chu='Ma-két / bản phối cảnh nhiều trang (nhiều góc nhìn của cùng sản phẩm quảng cáo) là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
