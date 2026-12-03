"""Đính kèm cấp mới chứng chỉ hành nghề hoạt động xây dựng (1.013237) — chế độ TÁCH giấy tờ theo cài đặt.

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách của thủ tục này trên các giấy đã cắt → Đơn → dòng 1 (kèm danh mục, công văn tổ chức), ảnh 4x6 → dòng 2,
văn bằng / bảng điểm → dòng 3, chứng chỉ đã cấp → dòng 4, QĐ phân công / xác nhận chủ đầu tư → dòng 5; kế hoạch đổi về tệp
gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp chứng chỉ hành nghề hoạt động xây dựng",
    ("ĐƠN ĐỀ NGHỊ CẤP CHỨNG CHỈ HÀNH NGHỀ HOẠT ĐỘNG XÂY DỰNG", "ẢNH CHÂN DUNG 4x6",
     "BẰNG TỐT NGHIỆP / BẢNG KẾT QUẢ HỌC TẬP", "CHỨNG CHỈ HÀNH NGHỀ HOẠT ĐỘNG XÂY DỰNG",
     "QUYẾT ĐỊNH VỀ VIỆC PHÂN CÔNG / GIAO NHIỆM VỤ", "VĂN BẢN XÁC NHẬN CỦA CHỦ ĐẦU TƯ",
     "CÔNG VĂN ĐỀ NGHỊ CỦA TỔ CHỨC", "DANH MỤC HỒ SƠ"),
    ghi_chu=("Đơn đề nghị kèm bảng quá trình hoạt động chuyên môn và trang ký là MỘT giấy. Mỗi quyết định phân công là một "
             "giấy riêng; bằng tốt nghiệp và bảng điểm là hai giấy."),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
