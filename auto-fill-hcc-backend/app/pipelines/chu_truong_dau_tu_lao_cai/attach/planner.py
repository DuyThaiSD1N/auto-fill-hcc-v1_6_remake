"""Điều phối hai chế độ đính kèm 3 thủ tục [Lào Cai] chấp thuận / điều chỉnh chủ trương đầu tư (1.009759, 1.009646,
1.009645) theo cài đặt "Có tách hồ sơ khi đính kèm".
"""

from app.pipelines.di_chuyen_ho_so_nguoi_huong_tro_cap.attach.planner import split_requested
from app.process.schemas import FileItem

from .dinh_kem_khong_tach import planner as khong_tach
from .dinh_kem_tach import planner as tach


async def plan_dieu_chinh_bql(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    planner = tach.plan_dieu_chinh_bql if split_requested(options) else khong_tach.plan_dieu_chinh_bql
    return await planner(files, options, session)


async def plan_dieu_chinh_ubnd(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    planner = tach.plan_dieu_chinh_ubnd if split_requested(options) else khong_tach.plan_dieu_chinh_ubnd
    return await planner(files, options, session)


async def plan_chap_thuan_ubnd(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    planner = tach.plan_chap_thuan_ubnd if split_requested(options) else khong_tach.plan_chap_thuan_ubnd
    return await planner(files, options, session)
