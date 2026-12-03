"""Điều phối hai chế độ đính kèm đăng ký biến động QSDĐ Bắc Ninh (1.115468 chuyển quyền / 1.115470 thỏa thuận) theo cài
đặt "Có tách hồ sơ khi đính kèm". Hai thủ tục chung planner, phân biệt bằng ``ma`` (catalog / prompt riêng).
"""

from app.pipelines.di_chuyen_ho_so_nguoi_huong_tro_cap.attach.planner import split_requested
from app.process.schemas import FileItem

from .dinh_kem_khong_tach import catalog
from .dinh_kem_khong_tach import planner as khong_tach
from .dinh_kem_tach import planner as tach


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None,
               ma: str = catalog.MA_CHUYEN_QUYEN) -> dict:
    """Chỉ ``splitDocuments`` là boolean ``True`` (và client cắt được trang) mới tách; còn lại đính nguyên tệp."""
    planner = tach.plan if split_requested(options) else khong_tach.plan
    return await planner(files, options, session, ma=ma)
