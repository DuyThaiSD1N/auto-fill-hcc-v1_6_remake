"""Đính kèm đăng ký thường trú (1.004222) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → cả hồ sơ vẫn chọn MỘT nhóm trường hợp chỗ ở; mỗi giấy vào đúng
dòng của nhóm đó như khi tải riêng, giấy có loại rõ mà nhóm không có dòng → "+ Thêm" mang tên giấy, CCCD và giấy chưa rõ
loại về dòng Tờ khai. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách
trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký thường trú',
    (
        'TỜ KHAI THAY ĐỔI THÔNG TIN CƯ TRÚ (MẪU CT01)',
        'HỢP ĐỒNG CHO THUÊ / CHO MƯỢN / CHO Ở NHỜ',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT',
        'GIẤY XÁC NHẬN ĐIỀU KIỆN VỀ DIỆN TÍCH NHÀ Ở',
        'GIẤY CHỨNG NHẬN KẾT HÔN / GIẤY KHAI SINH (QUAN HỆ NHÂN THÂN)',
    ),
    ghi_chu='Hợp đồng thuê / mượn / ở nhờ nhiều trang kèm trang chữ ký, lời chứng là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
