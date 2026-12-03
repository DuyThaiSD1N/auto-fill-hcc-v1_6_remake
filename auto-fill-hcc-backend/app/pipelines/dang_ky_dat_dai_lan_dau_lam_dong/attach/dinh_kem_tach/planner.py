"""Đính kèm đăng ký đất đai, cấp GCN lần đầu Lâm Đồng (1.116360) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi
đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → mỗi giấy vào đúng dòng của bảng 20 dòng (Quyết định
40/2026/QĐ-UBND) như khi tải riêng: giấy tờ nguồn gốc → STT 1, mảnh trích đo → STT 14, chứng từ tài chính → STT 16, giấy
ủy quyền → STT 18, Đơn Mẫu 15 + CCCD → STT 19. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi
→ chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký đất đai, cấp Giấy chứng nhận lần đầu',
    (
        'ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 15) KÈM DANH SÁCH 15A/15B/15C',
        'GIẤY TỜ VỀ NGUỒN GỐC SỬ DỤNG ĐẤT (ĐIỀU 137 LUẬT ĐẤT ĐAI)',
        'VĂN BẢN XÁC ĐỊNH CÁC THÀNH VIÊN CÓ CHUNG QUYỀN SỬ DỤNG ĐẤT CỦA HỘ GIA ĐÌNH',
        'BẢN MÔ TẢ RANH GIỚI, MỐC GIỚI THỬA ĐẤT',
        'MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH THỬA ĐẤT',
        'BIÊN LAI / CHỨNG TỪ THỰC HIỆN NGHĨA VỤ TÀI CHÍNH',
        'GIẤY ỦY QUYỀN',
    ),
    ghi_chu='Đơn Mẫu 15 và các bảng danh sách kèm đơn (Mẫu 15a/15b/15c) là các giấy riêng.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
