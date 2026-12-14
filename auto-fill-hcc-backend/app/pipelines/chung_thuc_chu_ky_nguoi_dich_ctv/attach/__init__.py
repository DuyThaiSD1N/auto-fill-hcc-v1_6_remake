"""Đính kèm cho thủ tục chứng thực chữ ký người dịch là cộng tác viên dịch thuật."""
from app.pipelines.chung_thuc_chu_ky_nguoi_dich_ctv.attach.planner import plan, plan_ctv

__all__ = ["plan", "plan_ctv"]
