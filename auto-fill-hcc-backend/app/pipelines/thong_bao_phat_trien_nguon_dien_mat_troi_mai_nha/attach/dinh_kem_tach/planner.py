"""Đính kèm thông báo phát triển nguồn điện mặt trời mái nhà tự sản xuất, tự tiêu thụ (1.115377) — chế độ TÁCH giấy tờ
theo cài đặt "Có tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục trên các giấy đã cắt → Thông báo vào dòng Mẫu số 01; Bản vẽ thiết kế và tài liệu công
trình có mái nhà thêm dòng qua "+ Thêm giấy tờ"; giấy khác đính chung dòng Thông báo. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ thông báo phát triển nguồn điện mặt trời mái nhà tự sản xuất, tự tiêu thụ',
    (
        'THÔNG BÁO PHÁT TRIỂN NGUỒN ĐIỆN MẶT TRỜI MÁI NHÀ (MẪU SỐ 01)',
        'BẢN VẼ THIẾT KẾ LẮP ĐẶT NGUỒN ĐIỆN',
        'GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT / QUYỀN SỞ HỮU NHÀ',
        'GIẤY PHÉP XÂY DỰNG',
        'BIÊN BẢN NGHIỆM THU PHÒNG CHÁY CHỮA CHÁY',
        'CHỨNG NHẬN XUẤT XỨ (C/O) / CHỨNG NHẬN CHẤT LƯỢNG (CQ)',
    ),
    ghi_chu='Bộ bản vẽ thiết kế nhiều tờ liên tiếp là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
