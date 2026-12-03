"""Đính kèm [Lai Châu] giao đất, cho thuê đất (1.115577) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính
kèm".

Dùng lại hàm chia trang chung (``an_toan_thuc_pham…plan_tach_theo_trang``, như các thủ tục đất đai Bắc Ninh / Lâm Đồng):
OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành
PDF con rồi chạy planner không tách của thủ tục trên các giấy đã cắt → Đơn Mẫu 01 và các tài liệu gửi kèm Đơn → dòng 1
(Đơn đứng đầu), quyết định chủ trương / phê duyệt dự án → dòng 9, CCCD và giấy ủy quyền → "Giấy tờ khác". Kế hoạch đổi
về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị giao đất, cho thuê đất',
    (
        'ĐƠN ĐỀ NGHỊ GIAO ĐẤT, CHO THUÊ ĐẤT (MẪU SỐ 01)',
        'BIÊN BẢN CHỈNH LÝ GIẤY CHỨNG NHẬN',
        'TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH KHU ĐẤT',
        'VĂN BẢN XÁC NHẬN HOÀN THÀNH BỒI THƯỜNG, GIẢI PHÓNG MẶT BẰNG',
        'BIỂU TỔNG HỢP DIỆN TÍCH',
        'QUYẾT ĐỊNH THU HỒI ĐẤT',
        'QUYẾT ĐỊNH CHỦ TRƯƠNG ĐẦU TƯ / PHÊ DUYỆT DỰ ÁN ĐẦU TƯ',
    ),
    ghi_chu='Đơn Mẫu số 01 nhiều trang là MỘT giấy. Quyết định kèm phụ lục / bản đồ ở các trang sau là MỘT giấy.',
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
