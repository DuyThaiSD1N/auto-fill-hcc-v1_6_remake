"""Đính kèm TÁCH giấy tờ cho đăng ký đất đai lần đầu (iGate Quảng Trị, 1.013978) — cài đặt "Có tách hồ sơ khi đính kèm"
bật.

Dùng lại hàm chia trang của các thủ tục đất đai iGate (``_shared.khanh_hoa_tach_giay_to.plan_with_split``): OCR tệp gốc,
LLM xét từng trang mở giấy mới hay nối tiếp (một lượt, không bỏ trang), cắt mỗi giấy thành PDF con rồi chạy planner
không tách của thủ tục này trên các giấy đã cắt → mỗi giấy vào đúng dòng của nó (Đơn → 19, tờ khai thuế → 6, giấy
chuyển quyền → 12, phiếu đo đạc / bản mô tả ranh giới → 18, giấy thừa kế → 20); kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → planner chạy trên tệp gốc như chế độ không tách.

Riêng Quảng Trị (không đụng hàm chia trang dùng chung), để trợ lý và Auto Fill đính như nhau (req_d3cc268d8a4d /
req_6891c0bb28fe, 01/12/2026):
- mỗi tệp đã cắt là MỘT giấy → planner không tách chạy với ``one_doc_files``: Đơn giữ tên "Đơn đăng ký…", không bị
  coi là tệp gộp chỉ vì LLM phân loại trả kèm loại của giấy tờ Đơn nhắc tới;
- giấy không phải Đơn mà vào dòng 19 (CCCD, giấy khai sinh, trích lục khai tử, giấy chưa nhận diện) mang tên giấy do bước
  chia trang đặt ("Trích lục khai tử 83-2024-TLKT-BS") thay vì tên tệp ảo "scan-…_trang_11.pdf" hay tên chung "Giấy tờ
  nhân thân" — LLM phân loại lúc ra ``identity`` lúc ra ``other`` thì tệp lên cổng vẫn cùng dòng, cùng tên.
"""

from pathlib import Path

from app.pipelines._shared.khanh_hoa_tach_giay_to import plan_with_split
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import _DON_ROW
from ..dinh_kem_khong_tach.planner import plan as plan_without_split

# Loại giấy vào dòng Đơn mà KHÔNG phải Đơn: tên tài liệu lấy theo tên giấy của bước chia trang.
_NAMED_BY_SPLIT = {"identity", "xac_nhan_cmnd_cccd", "other"}


def _plan_cut_files_as_one_doc(originals: list[FileItem]):
    """Planner cho tệp ảo: tệp đã cắt (tên khác tệp gốc) là một giấy; tệp nguyên (tách lỗi / một giấy) giữ luật gộp."""
    original_names = {f.name for f in originals}

    async def run(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
        cut = {index for index, f in enumerate(files) if f.name not in original_names}
        return await plan_without_split(files, options, session, one_doc_files=cut)

    return run


def segment_names(split_log: list[dict]) -> dict[str, str]:
    """Tên tệp ảo (như ``build_segments`` đặt: "<gốc>_trang_<a>-<b>.pdf") -> tên giấy LLM chia trang đặt."""
    out: dict[str, str] = {}
    for seg in split_log or []:
        name, pages = str(seg.get("name") or "").strip(), seg.get("pages")
        if not name:
            continue
        source = str(seg.get("fileName") or "")
        if not isinstance(pages, list) or not pages:
            out[source] = name
            continue
        label = f"{pages[0]}" if len(pages) == 1 else f"{pages[0]}-{pages[-1]}"
        out[f"{Path(source).stem}_trang_{label}.pdf"] = name
    return out


def name_by_split(attachments: list[dict], split_log: list[dict]) -> list[dict]:
    names = segment_names(split_log)
    for item in attachments:
        name = names.get(str(item.get("fileName") or ""))
        if name and item.get("componentIndex") == _DON_ROW and item.get("detectedType") in _NAMED_BY_SPLIT:
            item["documentName"] = name
    return attachments


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    result = await plan_with_split(_plan_cut_files_as_one_doc(files), files, options, session)
    split_log = (result.get("extracted") or {}).get("tachGiayTo") or []
    result["attachments"] = name_by_split(result.get("attachments") or [], split_log)
    return result
