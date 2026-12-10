"""Điều phối hai chế độ đính kèm theo cài đặt "Tách giấy tờ" của extension (cấp GCN cơ sở đủ điều kiện an toàn thực phẩm (Bộ Y tế, 1.013855)).

Cổng iGate Bộ Y tế không nhận tệp quá nặng (vd giấy khám sức khỏe scan 10 trang 53 MB → "Cổng chưa nhận
tệp"): tệp trên 6 MB được vẽ lại thành PDF ảnh JPEG (giữ số trang) trước khi planner chạy, bản nén trả ở
``replaceFiles`` để extension đính thay bản gốc — dùng lại lớp bọc của cổng iGate Lào Cai (cùng trần 6 MB).
"""

from app.pipelines._shared.lao_cai_nen_tep import nen_tep_qua_6mb
from app.process.schemas import FileItem

from .dinh_kem_khong_tach.planner import plan as plan_without_split
from .dinh_kem_tach.planner import plan as plan_with_split


async def _plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    """Chỉ boolean ``True`` mới tách; client cũ / tắt tách luôn đính nguyên tệp."""
    planner = plan_with_split if (options or {}).get("splitDocuments") is True else plan_without_split
    return await planner(files, options, session)


_plan_nen_tep = nen_tep_qua_6mb(_plan)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    """Hàm khai ngay trong gói này (không gán thẳng lớp bọc ``_shared``): test / danh mục suy gói pipeline từ tệp
    nguồn của ``plan`` — trỏ sang ``_shared`` thì tìm nhầm ``app.pipelines._shared.attach``."""
    return await _plan_nen_tep(files, options, session)


# Lớp bọc đọc dung lượng tệp gốc → bước đính phải nhận bản gốc, không nhận bản extension đã nén (attach_compress).
plan.reads_file_size = True
