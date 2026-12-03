"""Điều phối hai chế độ đính kèm chuyển mục đích / chuyển hình thức / gia hạn / điều chỉnh thời hạn sử dụng đất Lâm Đồng
(1.116365) theo cài đặt "Có tách hồ sơ khi đính kèm".
"""

from app.pipelines.di_chuyen_ho_so_nguoi_huong_tro_cap.attach.planner import split_requested
from app.process.schemas import FileItem

from .dinh_kem_khong_tach import planner as khong_tach
from .dinh_kem_tach import planner as tach


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    """Chỉ ``splitDocuments`` là boolean ``True`` (và client cắt được trang) mới tách; còn lại đính nguyên tệp."""
    planner = tach.plan if split_requested(options) else khong_tach.plan
    return await planner(files, options, session)
