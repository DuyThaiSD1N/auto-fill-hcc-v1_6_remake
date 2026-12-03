"""Đính kèm [Ninh Bình] đăng ký biến động quyền sử dụng đất (Mẫu số 18) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ
sơ khi đính kèm".

Dùng lại hàm chia trang chung (``an_toan_thuc_pham…plan_tach_theo_trang``, như các thủ tục đất đai Bắc Ninh / Lâm Đồng):
OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành
PDF con rồi chạy planner không tách của thủ tục trên các giấy đã cắt → văn bản ủy quyền → dòng 1, Giấy chứng nhận → dòng
2, hợp đồng chuyển quyền → dòng 5, Đơn Mẫu 18 + CCCD + tờ khai thuế + giấy hộ tịch → dòng 11… như khi tải riêng (bảng 13
dòng). Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký biến động quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất',
    (
        'ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 18)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'HỢP ĐỒNG / VĂN BẢN CHUYỂN NHƯỢNG, TẶNG CHO, THỪA KẾ QUYỀN SỬ DỤNG ĐẤT',
        'MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH',
        'BẢN VẼ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (MẪU SỐ 22)',
        'TỜ KHAI THUẾ, LỆ PHÍ',
        'VĂN BẢN ỦY QUYỀN',
    ),
    ghi_chu=(
        'Hợp đồng kèm lời chứng công chứng / chứng thực ở trang cuối là MỘT giấy. Giấy chứng nhận nhiều trang '
        '(trang sơ đồ thửa đất, trang những thay đổi sau khi cấp) là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
