"""Đính kèm Hòa giải tranh chấp đất đai (1.012812) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ khi đính kèm".

Người dân hay scan cả bộ (Đơn yêu cầu hòa giải + hợp đồng, phiếu đo đạc, mảnh trích đo…) thành MỘT PDF; chế độ không
tách đính nguyên tệp đó vào dòng 2 (Đơn) nên dòng 1 trống. Dùng lại hàm chia trang chung của các thủ tục cổng Bộ
(``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang,
hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy planner không tách trên các giấy đã cắt → Đơn vào dòng
2 (Bản chính), các giấy tờ sử dụng đất vào dòng 1 (Bản sao). Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR /
LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.

Dòng có nhiều giấy: planner không tách đặt tên theo tên tệp (ở đây là tên đoạn cắt "…_trang_3-5") → đổi sang tên
giấy do bước chia trang đọc trên giấy, giữ tên mỗi tệp một khác (FE so 24 ký tự đầu).
"""

from collections import Counter

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import _fingerprint
from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ yêu cầu hòa giải tranh chấp đất đai",
    (
        "ĐƠN YÊU CẦU HÒA GIẢI TRANH CHẤP ĐẤT ĐAI",
        "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT",
        "HỢP ĐỒNG CHUYỂN NHƯỢNG / ỦY QUYỀN",
        "THÔNG BÁO NỘP THUẾ",
        "BẢN MÔ TẢ RANH GIỚI, MỐC GIỚI THỬA ĐẤT",
        "PHIẾU XÁC NHẬN KẾT QUẢ ĐO ĐẠC",
        "MẢNH TRÍCH ĐO ĐỊA CHÍNH",
    ),
    "Đơn yêu cầu hòa giải nhiều trang (trình bày sự việc, trang ký \"Người viết đơn\") là MỘT giấy; tiêu đề in sẵn "
    "\"ĐƠN ĐỀ NGHỊ GIẢI QUYẾT TRANH CHẤP ĐẤT\" sửa tay thành \"HÒA GIẢI\" vẫn là Đơn. Hợp đồng kèm lời chứng công "
    "chứng / chứng thực ở trang cuối là MỘT giấy.",
)


def _ten_theo_giay(result: dict) -> None:
    """Dòng có từ hai mục trở lên: documentName = tên giấy bước chia trang đọc được (vắng thì giữ tên cũ)."""
    ten = {
        (part.get("fileName"), tuple(part["pages"])): str(part.get("name") or "").strip()
        for part in (result.get("extracted") or {}).get("tachGiayTo") or []
        if isinstance(part.get("pages"), list)
    }
    items = result.get("attachments") or []
    per_row = Counter(item.get("componentIndex") for item in items)
    used: set[str] = set()
    for item in items:
        name = item.get("documentName") or ""
        segments = item.get("sourceSegments") or []
        if per_row[item.get("componentIndex")] > 1 and len(segments) == 1 and segments[0].get("pageIndexes"):
            key = (item.get("fileName"), tuple(p + 1 for p in segments[0]["pageIndexes"]))
            name = ten.get(key) or name
        base, n = name, 2
        while _fingerprint(name) in used:
            name, n = f"{n}. {base}", n + 1
        used.add(_fingerprint(name))
        item["documentName"] = name


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    result = await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
    if (result.get("extracted") or {}).get("attachmentMode") == "split":
        _ten_theo_giay(result)
    return result
