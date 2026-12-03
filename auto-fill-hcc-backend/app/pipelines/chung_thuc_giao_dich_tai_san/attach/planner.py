"""Điều phối hai chế độ đính kèm chứng thực giao dịch liên quan đến tài sản (2.001035) theo cài đặt "Tách giấy tờ"."""

from app.pipelines.di_chuyen_ho_so_nguoi_huong_tro_cap.attach.planner import split_requested
from app.process.schemas import FileItem

from .dinh_kem_khong_tach import planner as khong_tach
from .dinh_kem_tach import planner as tach


def _tach_giay_to(options: dict | None) -> bool:
    """Chỉ ``splitDocuments`` là boolean ``True`` (và client cắt được trang) mới tách. Ô "tách hồ sơ" (``splitMode``,
    mỗi tệp một hồ sơ / tab) đang bật thì KHÔNG tách giấy: mỗi tệp vẫn là nguyên một bộ hồ sơ vào dòng dự thảo của tab
    mình — cắt tệp ra thì giấy chứng nhận, CCCD cũng thành hồ sơ riêng."""
    return split_requested(options) and (options or {}).get("splitMode") is not True


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    planner = tach.plan if _tach_giay_to(options) else khong_tach.plan
    return await planner(files, options, session)


# Bí danh tương thích tên cũ (router/shim gọi plan_chung_thuc_giao_dich_tai_san_attachments).
plan_chung_thuc_giao_dich_tai_san_attachments = plan
