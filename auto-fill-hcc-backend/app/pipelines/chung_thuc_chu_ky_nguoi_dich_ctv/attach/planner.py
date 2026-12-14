"""Điều phối hai chế độ đính kèm chứng thực chữ ký người dịch (2.000992 / 2.001008) theo cài đặt "Có tách hồ sơ khi đính
kèm".
"""

from app.pipelines.di_chuyen_ho_so_nguoi_huong_tro_cap.attach.planner import split_requested
from app.process.schemas import FileItem

from .dinh_kem_khong_tach import planner as khong_tach
from .dinh_kem_tach import planner as tach


def _tach_giay_to(options: dict | None) -> bool:
    """Chỉ ``splitDocuments`` là boolean ``True`` (và client cắt được trang) mới tách. Ô "tách hồ sơ" (``splitMode``,
    mỗi tệp một hồ sơ / tab) đang bật thì KHÔNG tách giấy, như chứng thực giao dịch tài sản 2.001035: cắt tệp ra thì
    CCCD, giấy kèm theo cũng thành hồ sơ riêng."""
    return split_requested(options) and (options or {}).get("splitMode") is not True


def _auto_fill(options: dict | None) -> bool:
    """Auto Fill luôn gửi ``options.extVersion`` ở bước đính kèm (api/endpoints.js attachmentPlan); kênh Handfree gọi
    planner ngay trong BE nên không có khoá này."""
    return bool(str((options or {}).get("extVersion") or "").strip())


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    planner = tach.plan if _tach_giay_to(options) else khong_tach.plan
    return await planner(files, options, session)


async def plan_ctv(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    """Riêng 2.000992 (bản CTV). Auto Fill: giữ đúng kế hoạch extension từng tự lập cục bộ (tên theo tên tệp, không
    OCR/LLM, không tách giấy) — chuyển sang gửi tệp lên BE chỉ để lưu và chuyển kho, trên cổng không khác gì.
    Handfree và bản không CTV (2.001008) đi `plan` như cũ."""
    if _auto_fill(options):
        return khong_tach.plan_theo_ten_tep(files, options)
    return await plan(files, options, session)
