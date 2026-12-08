"""Đính kèm TÁCH giấy tờ cho chấp thuận chủ trương đầu tư thuộc thẩm quyền của Ban quản lý (iGate Quảng Trị, 1.009748) —
cài đặt "Có tách hồ sơ khi đính kèm" bật.

Dùng hàm chia trang của các thủ tục iGate cùng cổng (``_shared.khanh_hoa_tach_giay_to.plan_with_split``): OCR tệp gốc, LLM
xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang, ghép hai mặt CCCD), cắt mỗi giấy thành PDF con rồi chạy
planner không tách của thủ tục này trên các giấy đã cắt → tệp trọn bộ (bìa – danh mục, Văn bản đề nghị, căn cước, năng lực
tài chính, Đề xuất, bản kê + Giấy chứng nhận, văn bản của UBND, giải trình công nghệ) chia đúng 10 dòng; kế hoạch đổi về tệp
gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → planner chạy trên tệp gốc như chế độ không tách.

Ảnh ánh xạ ghi "bản kê + 3 GCN: 1 tệp, không tách", "xác nhận số dư + cam kết tín dụng: 1 tệp" → các giấy CÙNG LOẠI, CÙNG
DÒNG, LIỀN TRANG của cùng tệp gốc gộp lại thành một tệp (``merge_adjacent``).
"""

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split


def _item_pages(item: dict) -> tuple[int, list[int]] | None:
    segments = item.get("sourceSegments") or []
    if len(segments) != 1 or not segments[0].get("pageIndexes"):
        return None
    return int(segments[0]["fileIndex"]), list(segments[0]["pageIndexes"])


def merge_adjacent(attachments: list[dict]) -> list[dict]:
    """Gộp mục liền nhau trong kế hoạch: cùng dòng, cùng loại giấy, cùng tệp gốc, trang nối tiếp → một tệp, giữ tên mục đầu."""
    out: list[dict] = []
    for item in attachments:
        prev = out[-1] if out else None
        cur, last = _item_pages(item), _item_pages(prev) if prev else None
        if (prev and cur and last and item.get("target") == prev.get("target") == "attp-row"
                and item.get("componentIndex") == prev.get("componentIndex")
                and item.get("detectedType") == prev.get("detectedType")
                and cur[0] == last[0] and cur[1][0] == last[1][-1] + 1):
            prev["sourceSegments"] = [{"fileIndex": last[0], "pageIndexes": last[1] + cur[1]}]
            continue
        out.append(dict(item))
    return out


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    result = await plan_with_split(plan_without_split, files, options, session)
    result["attachments"] = merge_adjacent(result.get("attachments") or [])
    return result
