"""Điều phối hai chế độ đính kèm đăng ký thay đổi biện pháp bảo đảm (1.011442, Lào Cai, cổng iGate mới) theo cài đặt
"Tách giấy tờ" của extension. Module dùng chung bản thật và bản -test.
"""

from app.process.schemas import FileItem

from .dinh_kem_khong_tach.planner import plan as plan_without_split
from .dinh_kem_tach.planner import plan as plan_with_split


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    """Chỉ boolean ``True`` mới tách; client cũ / tắt tách luôn đính nguyên tệp."""
    planner = plan_with_split if (options or {}).get("splitDocuments") is True else plan_without_split
    return await planner(files, options, session)
