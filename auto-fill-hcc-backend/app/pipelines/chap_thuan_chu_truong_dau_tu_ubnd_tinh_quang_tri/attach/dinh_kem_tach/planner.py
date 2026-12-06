"""Đính kèm TÁCH giấy tờ cho chấp thuận chủ trương đầu tư (iGate Quảng Trị, 1.009645) — cài đặt "Có tách hồ sơ khi đính
kèm" bật.

Dùng lại hàm chia trang của các thủ tục iGate cùng cổng (``_shared.khanh_hoa_tach_giay_to.plan_with_split``, như các thủ
tục đất đai Quảng Trị): OCR tệp gốc, LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt
CCCD), cắt mỗi giấy thành PDF con rồi chạy planner không tách của thủ tục này trên các giấy đã cắt → Đề xuất dự án, giải
trình công nghệ → dòng 1; xác nhận số dư, cam kết tín dụng → dòng 2; Giấy chứng nhận, văn bản của UBND → dòng 3; Văn bản đề
nghị, CCCD → dòng 8 (mỗi giấy một tệp); kế hoạch đổi về tệp gốc bằng ``sourceSegments``. Bìa – danh mục hồ sơ không đính
(file mapping: "Không đính TP0") — bỏ cả dòng "Giấy tờ khác" hàm chung tự thêm cho đoạn không đính. OCR / LLM chia giấy lỗi
→ planner chạy trên tệp gốc như chế độ không tách.
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import _DANH_MUC
from ..dinh_kem_khong_tach.planner import plan as plan_without_split

_GIAY_TO_KHAC = "Giấy không có dòng thành phần hồ sơ tương ứng"


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    danh_muc: set[str] = set()

    async def plan_split_documents(virtual: list[FileItem], opts: dict | None, sess: dict | None) -> dict:
        result = await plan_without_split(virtual, opts, sess)
        for item in (result.get("extracted") or {}).get("classified") or []:
            types = item.get("docTypes") or []
            if types and all(doc_type == _DANH_MUC for doc_type in types):
                danh_muc.add(str(item.get("fileName")))
        return result

    result = await plan_with_split(plan_split_documents, files, options, session)
    if danh_muc:
        result["attachments"] = [item for item in result.get("attachments") or []
                                 if not (item.get("target") == "new" and item.get("fileName") in danh_muc)]
        if not any(item.get("target") == "new" for item in result["attachments"]):
            result["errors"] = [text for text in result.get("errors") or [] if not text.startswith(_GIAY_TO_KHAC)]
    return result
