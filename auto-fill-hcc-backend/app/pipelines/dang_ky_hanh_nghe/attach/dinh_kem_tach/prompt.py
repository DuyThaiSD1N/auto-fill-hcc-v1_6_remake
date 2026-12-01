"""Prompt chia giấy tờ theo trang khi TÁCH đính kèm đăng ký hành nghề (1.012275).

Khung chung của ATTP Bộ Y tế 1.013855 (``build_system_prompt``); thủ tục này chỉ khai tên hồ sơ và tiêu đề các giấy hay
gặp. Lượt chia không phân loại — dòng của từng giấy do planner không tách quyết định.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import (  # noqa: F401
    build_system_prompt,
    build_user_prompt,
)

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đăng ký hành nghề khám bệnh, chữa bệnh",
    (
        "DANH SÁCH ĐĂNG KÝ HÀNH NGHỀ (MẪU 01)",
        "BÁO CÁO",
        "VĂN BẰNG / CHỨNG CHỈ HÀNH NGHỀ",
        "HỢP ĐỒNG LAO ĐỘNG",
    ),
)
