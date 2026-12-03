"""Đính kèm [Lai Châu] đính chính Giấy chứng nhận đã cấp lần đầu có sai sót — chế độ TÁCH giấy tờ theo cài đặt "Có tách
hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung (``an_toan_thuc_pham…plan_tach_theo_trang``, như các thủ tục đất đai Bắc Ninh / Lâm Đồng):
OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành
PDF con rồi chạy planner không tách của thủ tục trên các giấy đã cắt → giấy nào vào đúng ô của nhóm Mẫu 11/ĐK (dòng 1–4)
hay Mẫu 16/18 (dòng 5–8) như khi tải riêng (nhóm chọn theo Đơn trên giấy đã cắt). Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị đính chính Giấy chứng nhận đã cấp lần đầu có sai sót',
    (
        'ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 11/ĐK, MẪU SỐ 16 HOẶC MẪU SỐ 18)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'GIẤY TỜ CHỨNG MINH SAI SÓT (GIẤY KHAI SINH, TRÍCH LỤC, QUYẾT ĐỊNH, GIẤY XÁC NHẬN)',
        'VĂN BẢN ỦY QUYỀN',
    ),
    ghi_chu='Giấy chứng nhận nhiều trang (trang sơ đồ thửa đất, trang những thay đổi sau khi cấp) là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
