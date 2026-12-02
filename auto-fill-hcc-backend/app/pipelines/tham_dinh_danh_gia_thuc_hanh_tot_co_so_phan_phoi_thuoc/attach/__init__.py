"""Attachment planner cho 1.014203 (cổng Bộ Y tế — bảng thành phần hồ sơ checkbox+radio+file, engine FE `attp-row`;
bật "Tách giấy tờ" thì tách PDF gộp theo trang, tắt thì đính nguyên tệp vào mọi dòng có giấy của tệp)."""

from .planner import plan

__all__ = ["plan"]
