"""Đính kèm [Lai Châu] đăng ký đất đai, tài sản gắn liền với đất, cấp GCN lần đầu (1.115583) — chế độ TÁCH giấy tờ theo
cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung (``an_toan_thuc_pham…plan_tach_theo_trang``, như các thủ tục đất đai Bắc Ninh / Lâm Đồng):
OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành
PDF con rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Đơn + danh sách Mẫu 13a + CCCD → dòng 1, trích đo
/ mô tả ranh giới → dòng 5, giấy chuyển quyền → dòng 8… như khi tải riêng (bảng 20 dòng). Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký đất đai, tài sản gắn liền với đất, cấp Giấy chứng nhận lần đầu',
    (
        'ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 13 HOẶC MẪU SỐ 15)',
        'DANH SÁCH NGƯỜI SỬ DỤNG CHUNG (MẪU SỐ 13A)',
        'SƠ ĐỒ / TRÍCH LỤC BẢN ĐỒ ĐỊA CHÍNH / MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH THỬA ĐẤT',
        'BẢN MÔ TẢ RANH GIỚI, MỐC GIỚI THỬA ĐẤT',
        'GIẤY TỜ VỀ VIỆC CHUYỂN QUYỀN SỬ DỤNG ĐẤT / BẢN CAM KẾT NGUỒN GỐC ĐẤT',
        'CHỨNG TỪ THỰC HIỆN NGHĨA VỤ TÀI CHÍNH',
        'GIẤY ỦY QUYỀN',
    ),
    ghi_chu=(
        'Đơn đăng ký và danh sách người sử dụng chung Mẫu số 13a là các giấy riêng. Giấy chứng nhận nhiều '
        'trang (trang sơ đồ thửa đất, trang những thay đổi sau khi cấp) là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
