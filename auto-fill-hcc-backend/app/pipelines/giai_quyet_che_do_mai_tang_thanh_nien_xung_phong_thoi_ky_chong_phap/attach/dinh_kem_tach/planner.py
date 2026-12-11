"""Đính kèm "Giải quyết chế độ mai táng phí đối với thanh niên xung phong thời kỳ chống Pháp" (2.002308) — chế độ TÁCH
giấy tờ.

Người dân hay scan cả bộ (bản khai + giấy chứng nhận TNXP + trích lục khai tử + giấy tiếp nhận hồ sơ) thành MỘT PDF; chế
độ không tách đính nguyên tệp đó vào mọi dòng của các giấy nó chứa. Dùng lại hàm chia trang chung của các thủ tục cổng Bộ
(``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang, hai
mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy planner không tách trên các giấy đã cắt → mỗi dòng chỉ nhận
đúng trang của giấy đó (bản khai → dòng 1 / 2, giấy chứng nhận TNXP → dòng 3, trích lục → dòng 4), giấy tiếp nhận hồ sơ
không đính, dòng không dùng của trường hợp a / b vẫn bỏ tích. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM
chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị giải quyết chế độ trợ cấp mai táng đối với thanh niên xung phong đã chết",
    (
        "BẢN KHAI CỦA CÁ NHÂN HOẶC TỔ CHỨC ĐỀ NGHỊ GIẢI QUYẾT CHẾ ĐỘ TRỢ CẤP MAI TÁNG ĐỐI VỚI THANH NIÊN XUNG PHONG ĐÃ CHẾT",
        "GIẤY CHỨNG NHẬN LÀ THANH NIÊN XUNG PHONG",
        "TRÍCH LỤC KHAI TỬ",
        "GIẤY CHỨNG TỬ",
        "GIẤY TIẾP NHẬN HỒ SƠ VÀ HẸN TRẢ KẾT QUẢ",
    ),
    "Bản khai (Mẫu số 03 / 04) kèm mục \"Xác nhận của UBND cấp xã\" trên cùng trang là MỘT giấy. Trang bản sao chỉ còn "
    "khung \"BẢN SAO / CHỨNG THỰC BẢN SAO ĐÚNG VỚI BẢN CHÍNH\" mà có tiêu đề giấy khác với trang trước là giấy MỚI.",
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
