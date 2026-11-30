"""Đính kèm TÁCH giấy tờ cho đăng ký biến động chuyển nhượng, thừa kế, tặng cho (iGate Quảng Trị, 1.013831) — cài đặt
"Có tách hồ sơ khi đính kèm" bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``): OCR tệp gốc,
LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang), cắt mỗi giấy thành PDF con rồi chạy planner
không tách của thủ tục này trên các giấy đã cắt → Đơn → 5, hợp đồng → 7, Giấy chứng nhận → 9, ủy quyền → 3, tờ khai lệ
phí trước bạ / thuế TNCN → "+ Thêm giấy tờ"; kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi →
planner chạy trên tệp gốc như chế độ không tách.

Riêng Quảng Trị (không đụng hàm chia trang dùng chung): mặt sau gần trắng (OCR rỗng, vài chữ, hoặc dòng vô nghĩa lặp)
mà LLM tách thành giấy riêng rồi xếp `other` → gộp về giấy liền trước, không để thành tệp lẻ dồn vào dòng Đơn
(req 30/11/2026: mặt sau giấy khai sinh, trích lục khai tử, phiếu đo đạc thành 6 tệp "chưa nhận diện").
"""

import re

from app.pipelines._shared import fold
from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split, split_pages
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

_OTHER = "other"
_MIN_LETTERS = 40
_TRANG_RE = re.compile(r"_trang_\d+(?:-\d+)?\.pdf$", re.IGNORECASE)


def blank_page(text: str) -> bool:
    """Trang mặt sau / trang trắng: OCR gần như không có chữ, hoặc chỉ vài dòng vô nghĩa lặp hàng chục lần."""
    lines = [line for line in (fold(raw) for raw in str(text or "").splitlines()) if line]
    unique = set(lines)
    if sum(len(line.replace(" ", "")) for line in unique) < _MIN_LETTERS:
        return True
    return len(lines) >= 8 and len(unique) / len(lines) < 0.3


def _only_segment(item: dict) -> dict | None:
    segments = item.get("sourceSegments") or []
    if len(segments) != 1 or not segments[0].get("pageIndexes"):
        return None
    return segments[0]


def merge_blank_pages(attachments: list[dict], pages_by_file: dict[int, list[str]],
                      unnamed: set[tuple[int, int]] | None = None) -> tuple[list[dict], list[str]]:
    """Mục `other` chỉ gồm trang trắng (hoặc trang LLM không đặt được tên) → trả trang về mục liền trước cùng tệp.

    ``unnamed``: (tệp, trang 0-based đầu đoạn) mà LLM chia giấy để tên rỗng. Trả (kế hoạch mới, tên tệp đã gộp).
    """
    unnamed = unnamed or set()
    by_end: dict[tuple[int, int], list[dict]] = {}
    out: list[dict] = []
    merged: list[str] = []
    for item in sorted(attachments, key=lambda a: (_only_segment(a) or {}).get("pageIndexes", [10**6])[0]):
        segment = _only_segment(item)
        if segment is None:
            out.append(item)
            continue
        source, pages = int(segment["fileIndex"]), list(segment["pageIndexes"])
        texts = pages_by_file.get(source) or []
        is_blank = item.get("detectedType") == _OTHER and all(
            (source, page) in unnamed or (page < len(texts) and blank_page(texts[page])) for page in pages)
        previous = by_end.get((source, pages[0] - 1))
        if is_blank and previous:
            for target in previous:
                target_pages = target["sourceSegments"][0]["pageIndexes"]
                target_pages.extend(pages)
                target["fileName"] = _TRANG_RE.sub(f"_trang_{target_pages[0] + 1}-{target_pages[-1] + 1}.pdf",
                                                   str(target.get("fileName") or ""))
            by_end[(source, pages[-1])] = previous
            merged.append(str(item.get("fileName") or ""))
            continue
        out.append(item)
        by_end.setdefault((source, pages[-1]), []).append(item)
    order = {id(item): index for index, item in enumerate(attachments)}
    out.sort(key=lambda a: order[id(a)])
    return out, merged


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    from app.services import ocr

    result = await plan_with_split(plan_without_split, files, options, session)
    segments = (result.get("extracted") or {}).get("tachGiayTo") or []
    if not any(isinstance(seg.get("pages"), list) for seg in segments):
        return result  # không tách được → không có trang để gộp
    try:
        # Cache OCR vừa chạy trong plan_with_split → không OCR lại.
        raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl, "role": f.role} for f in files]
        ocr_results = await ocr.ocr_per_file(raw_files)
    except Exception:  # noqa: BLE001 — không đọc được chữ thì giữ nguyên kế hoạch
        return result
    pages_by_file = {index: split_pages(str(item.get("text") or "")) for index, item in enumerate(ocr_results)
                     if not item.get("error")}
    index_of = {f.name: index for index, f in enumerate(files)}
    unnamed = {(index_of[seg["fileName"]], seg["pages"][0] - 1) for seg in segments
               if isinstance(seg.get("pages"), list) and not seg.get("name") and seg.get("fileName") in index_of}
    attachments, merged = merge_blank_pages(result.get("attachments") or [], pages_by_file, unnamed)
    if merged:
        result["attachments"] = attachments
        result["errors"] = [msg for msg in result.get("errors") or [] if not any(f"'{name}'" in msg for name in merged)]
        result["errors"].append(f"Trang trắng / mặt sau đã gộp vào giấy liền trước: {', '.join(merged)}.")
    return result
