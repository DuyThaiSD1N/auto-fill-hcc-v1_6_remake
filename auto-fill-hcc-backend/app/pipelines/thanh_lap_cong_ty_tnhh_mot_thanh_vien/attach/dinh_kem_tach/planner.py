"""Đính kèm đăng ký thành lập công ty TNHH một thành viên (ĐKKD) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi
đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → mỗi giấy một dòng đúng loại tài liệu của cổng (Giấy đề nghị, Điều
lệ, Danh sách chủ sở hữu hưởng lợi vào "Khác"…). Giấy chỉ có một bản trong hồ sơ (Giấy đề nghị, Điều lệ, Danh sách chủ sở
hữu hưởng lợi) mà vừa nằm trong tệp gộp vừa có tệp lẻ thì chỉ đính một lần (planner không tách tự lọc). Kế hoạch đổi về
tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký thành lập công ty trách nhiệm hữu hạn một thành viên',
    (
        'DANH MỤC HỒ SƠ ĐĂNG KÝ THÀNH LẬP DOANH NGHIỆP',
        'GIẤY ĐỀ NGHỊ ĐĂNG KÝ DOANH NGHIỆP',
        'ĐIỀU LỆ CÔNG TY',
        'DANH SÁCH CHỦ SỞ HỮU HƯỞNG LỢI CỦA DOANH NGHIỆP',
        'GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP CỦA CHỦ SỞ HỮU LÀ TỔ CHỨC',
        'VĂN BẢN ỦY QUYỀN',
    ),
    ghi_chu=('Giấy đề nghị kèm Phụ lục cam kết của nhà đầu tư nước ngoài in ngay sau là MỘT giấy; Điều lệ nhiều trang '
             'kèm trang chữ ký là MỘT giấy; Danh sách chủ sở hữu hưởng lợi kèm trang chữ ký là MỘT giấy.'),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
