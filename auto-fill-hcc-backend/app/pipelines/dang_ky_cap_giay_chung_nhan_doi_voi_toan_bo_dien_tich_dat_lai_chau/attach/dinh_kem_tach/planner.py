"""Đính kèm [Lai Châu] đăng ký, cấp GCN đối với toàn bộ diện tích đất đang sử dụng (1.115590) — chế độ TÁCH giấy tờ theo
cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung (``an_toan_thuc_pham…plan_tach_theo_trang``, như các thủ tục đất đai Bắc Ninh / Lâm Đồng):
OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành
PDF con rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Đơn Mẫu 16 → dòng 1, Giấy chứng nhận → dòng 2,
Giấy ủy quyền → dòng 3, trích đo → dòng 4, CCCD → "Giấy tờ khác" (tệp scan chung Đơn + Giấy ủy quyền nay tách đúng hai
dòng thay vì đính nguyên tệp vào cả hai). Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi →
chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký, cấp Giấy chứng nhận đối với toàn bộ diện tích đất đang sử dụng',
    (
        'ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 16)',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'GIẤY ỦY QUYỀN',
        'MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH / PHIẾU ĐO ĐẠC CHỈNH LÝ THỬA ĐẤT',
        'HỢP ĐỒNG / GIẤY CHUYỂN NHƯỢNG, TẶNG CHO PHẦN DIỆN TÍCH TĂNG THÊM',
    ),
    ghi_chu=(
        'Giấy ủy quyền scan chung tệp với Đơn là giấy RIÊNG; lời chứng chứng thực ở trang cuối thuộc Giấy ủy '
        'quyền. Giấy chứng nhận nhiều trang (trang sơ đồ thửa đất, trang những thay đổi sau khi cấp) là MỘT '
        'giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
