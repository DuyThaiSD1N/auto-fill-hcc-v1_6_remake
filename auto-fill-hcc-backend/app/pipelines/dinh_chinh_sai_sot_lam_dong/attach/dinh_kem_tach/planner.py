"""Đính kèm đính chính GCN có sai sót Lâm Đồng (1.116358) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính
kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Đơn Mẫu 18 (+ Bảng 18a) + CCCD → ô Đơn, GCN → ô GCN, giấy chứng
minh sai sót → ô chứng minh, giấy ủy quyền → ô đại diện như khi tải riêng. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị đính chính Giấy chứng nhận đã cấp có sai sót',
    (
        'ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 18) KÈM BẢNG 18A',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT ĐÃ CẤP',
        'GIẤY KHAI SINH / GIẤY TỜ CHỨNG MINH SAI SÓT',
        'GIẤY ỦY QUYỀN',
    ),
    ghi_chu='Giấy chứng nhận nhiều trang là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
