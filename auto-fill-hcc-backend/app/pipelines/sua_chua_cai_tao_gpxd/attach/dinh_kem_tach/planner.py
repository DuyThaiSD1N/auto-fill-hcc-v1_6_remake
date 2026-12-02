"""Đính kèm cấp GPXD sửa chữa, cải tạo (cổng Bộ Xây dựng) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính
kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc,
LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con
rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Đơn, GCN QSDĐ, bản vẽ hiện trạng, bản vẽ thiết kế,
ảnh hiện trạng → đúng dòng; CCCD / ủy quyền / chứng chỉ → dòng Đơn. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp giấy phép xây dựng sửa chữa, cải tạo",
    (
        "ĐƠN ĐỀ NGHỊ CẤP GIẤY PHÉP XÂY DỰNG",
        "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT",
        "BẢN VẼ HIỆN TRẠNG",
        "BẢN VẼ THIẾT KẾ SỬA CHỮA, CẢI TẠO",
        "ẢNH CHỤP HIỆN TRẠNG CÔNG TRÌNH",
    ),
    ghi_chu=(
        "Bộ bản vẽ thiết kế gồm nhiều tờ liên tiếp (mặt bằng, mặt đứng, mặt cắt, móng, mỗi tờ có khung tên riêng) "
        "là MỘT giấy, không tách từng tờ. Bản vẽ hiện trạng và bản vẽ thiết kế là HAI giấy."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
