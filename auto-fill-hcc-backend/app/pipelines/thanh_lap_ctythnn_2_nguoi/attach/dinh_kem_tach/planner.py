"""Đính kèm đăng ký thành lập công ty TNHH hai thành viên trở lên (ĐKKD) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ
sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → mỗi giấy khai đúng loại tài liệu trên cổng (Giấy đề nghị, Điều lệ,
Danh sách thành viên, Danh sách chủ sở hữu hưởng lợi, giấy tờ pháp lý…) như khi tải riêng. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký thành lập công ty trách nhiệm hữu hạn hai thành viên trở lên',
    (
        'GIẤY ĐỀ NGHỊ ĐĂNG KÝ DOANH NGHIỆP',
        'ĐIỀU LỆ CÔNG TY',
        'DANH SÁCH THÀNH VIÊN',
        'DANH SÁCH CHỦ SỞ HỮU HƯỞNG LỢI CỦA DOANH NGHIỆP',
        'GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP CỦA THÀNH VIÊN LÀ TỔ CHỨC',
        'VĂN BẢN ỦY QUYỀN',
    ),
    ghi_chu='Điều lệ / danh sách nhiều trang kèm trang chữ ký các thành viên là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
