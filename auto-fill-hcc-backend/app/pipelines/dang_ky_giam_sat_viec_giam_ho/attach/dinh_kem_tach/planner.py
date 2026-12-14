"""Đính kèm "Đăng ký giám sát việc giám hộ" (3.000323) — chế độ TÁCH giấy tờ theo cài đặt của extension.

Người dân hay scan cả bộ (tờ khai Mẫu 11 + văn bản thỏa thuận cử người giám sát + bản chụp thẻ căn cước) thành MỘT PDF.
Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt thẻ là một giấy), cắt từng giấy rồi chạy planner không tách
trên các giấy đã cắt → văn bản thỏa thuận vào dòng 2, văn bản ủy quyền vào dòng 3, thẻ căn cước / giấy khác thành phần
mới, tờ khai bản giấy không đính. Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ
không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import TO_KHAI
from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đăng ký giám sát việc giám hộ",
    (
        "TỜ KHAI ĐĂNG KÝ GIÁM SÁT VIỆC GIÁM HỘ",
        "VĂN BẢN THỎA THUẬN CỬ NGƯỜI GIÁM SÁT VIỆC GIÁM HỘ",
        "VĂN BẢN ỦY QUYỀN",
        "TRÍCH LỤC ĐĂNG KÝ GIÁM HỘ",
        "BẢN CHỤP THẺ CĂN CƯỚC",
    ),
    "Văn bản thỏa thuận kèm trang \"Ý KIẾN CỦA NGƯỜI ĐƯỢC CỬ LÀM NGƯỜI GIÁM SÁT\" và \"LỜI CHỨNG CHỨNG THỰC CHỮ KÝ\" là "
    "MỘT giấy. Trang tờ khai tiếp nối (cam đoan, đề nghị cấp bản sao, chữ ký người yêu cầu) thuộc tờ khai.",
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    result = await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
    classified = (result.get("extracted") or {}).get("classified") or []
    # Giấy duy nhất không đính là tờ khai bản giấy (cố ý, đã có cảnh báo riêng) → bỏ báo lỗi "chưa được đính".
    if all(c.get("skipped") in (None, TO_KHAI) for c in classified):
        result["errors"] = [e for e in result.get("errors") or [] if not str(e).startswith("Giấy chưa được đính")]
    return result
