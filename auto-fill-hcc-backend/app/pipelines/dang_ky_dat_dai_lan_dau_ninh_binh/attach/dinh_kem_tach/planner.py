"""Đính kèm [Ninh Bình] đăng ký đất đai, tài sản gắn liền với đất, cấp GCN lần đầu (Mẫu số 15) — chế độ TÁCH giấy tờ
theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung (``an_toan_thuc_pham…plan_tach_theo_trang``, như các thủ tục đất đai Bắc Ninh / Lâm Đồng):
OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành
PDF con rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Đơn Mẫu 15 + CCCD + giấy nhân thân → dòng 20,
giấy tờ Điều 137 → dòng 11, thừa kế → dòng 6, trích đo → dòng 10, văn bản đại diện → dòng 14… như khi tải riêng (bảng 20
dòng). Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký đất đai, tài sản gắn liền với đất, cấp Giấy chứng nhận lần đầu',
    (
        'ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 15)',
        'GIẤY TỜ VỀ QUYỀN SỬ DỤNG ĐẤT (ĐIỀU 137 LUẬT ĐẤT ĐAI)',
        'VĂN BẢN THỪA KẾ / PHÂN CHIA DI SẢN QUYỀN SỬ DỤNG ĐẤT',
        'MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH THỬA ĐẤT',
        'VĂN BẢN THỎA THUẬN CẤP CHUNG MỘT GIẤY CHỨNG NHẬN',
        'CHỨNG TỪ THỰC HIỆN NGHĨA VỤ TÀI CHÍNH',
        'VĂN BẢN ỦY QUYỀN',
    ),
    ghi_chu='Đơn Mẫu số 15 và danh sách kèm đơn (Mẫu số 15a/15b/15c) là các giấy riêng.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
