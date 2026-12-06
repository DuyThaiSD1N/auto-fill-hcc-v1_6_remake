"""Đính kèm TÁCH giấy tờ cho đăng ký tách thửa, hợp thửa đất đồng thời với chuyển quyền sử dụng đất (iGate Quảng Trị,
1.014365) — cài đặt "Có tách hồ sơ khi đính kèm" bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``, như các thủ tục
đất đai Quảng Trị khác): OCR tệp gốc, LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt
CCCD), cắt mỗi giấy thành PDF con rồi chạy planner không tách của thủ tục này trên các giấy đã cắt → Đơn Mẫu 21 → dòng 1,
Bản vẽ Mẫu 22 → dòng 2, Đơn Mẫu 18 → dòng 3, Giấy chứng nhận → dòng 4, hợp đồng chuyển quyền → dòng 6; kế hoạch đổi về tệp
gốc bằng ``sourceSegments``. Bảng kê thành phần hồ sơ không đính (file mapping: "chỉ lưu trữ") — bỏ cả dòng "Giấy tờ khác"
hàm chung tự thêm cho đoạn không đính (như danh mục hồ sơ của 1.009645). OCR / LLM chia giấy lỗi → planner chạy trên tệp
gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import BANG_KE
from ..dinh_kem_khong_tach.planner import plan as plan_without_split

_GIAY_TO_KHAC = "Giấy không có dòng thành phần hồ sơ tương ứng"


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    bang_ke: set[str] = set()

    async def plan_split_documents(virtual: list[FileItem], opts: dict | None, sess: dict | None) -> dict:
        result = await plan_without_split(virtual, opts, sess)
        for item in (result.get("extracted") or {}).get("classified") or []:
            types = item.get("docTypes") or []
            if types and all(doc_type == BANG_KE for doc_type in types):
                bang_ke.add(str(item.get("fileName")))
        return result

    result = await plan_with_split(plan_split_documents, files, options, session)
    if bang_ke:
        result["attachments"] = [item for item in result.get("attachments") or []
                                 if not (item.get("target") == "new" and item.get("fileName") in bang_ke)]
        if not any(item.get("target") == "new" for item in result["attachments"]):
            result["errors"] = [text for text in result.get("errors") or [] if not text.startswith(_GIAY_TO_KHAC)]
    return result
