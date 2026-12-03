"""Đính kèm đăng ký đất đai lần đầu Bắc Ninh (1.115443) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Đơn Mẫu 15, Mẫu 15a, giấy tờ nguồn gốc đất, chứng từ tài chính,
CCCD vào đúng dòng như khi tải riêng. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy
chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký đất đai, tài sản gắn liền với đất, cấp Giấy chứng nhận lần đầu',
    (
        'ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 15)',
        'DANH SÁCH NGƯỜI SỬ DỤNG CHUNG (MẪU SỐ 15A)',
        'GIẤY CHỨNG NHẬN KẾT HÔN',
        'PHIẾU THU / CHỨNG TỪ NỘP TIỀN',
        'GIẤY TỜ VỀ NGUỒN GỐC ĐẤT',
        'HỢP ĐỒNG ỦY QUYỀN',
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
