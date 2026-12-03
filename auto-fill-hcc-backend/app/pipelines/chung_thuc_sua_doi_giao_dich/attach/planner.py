"""Điều phối hai chế độ đính kèm chứng thực việc sửa đổi, bổ sung, hủy bỏ giao dịch (2.000913) theo cài đặt "Có tách hồ
sơ khi đính kèm".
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


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    planner = tach.plan if _tach_giay_to(options) else khong_tach.plan
    return await planner(files, options, session)
