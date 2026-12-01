"""Prompt chia giấy tờ theo trang khi TÁCH đính kèm điều chỉnh giấy phép hoạt động khám bệnh, chữa bệnh.

Khung chung của ATTP Bộ Y tế 1.013855 (``build_system_prompt``); thủ tục này chỉ khai tên hồ sơ và tiêu đề các giấy hay
gặp. Lượt chia không phân loại — dòng của từng giấy do planner không tách quyết định.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import (  # noqa: F401
    build_system_prompt,
    build_user_prompt,
)

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị điều chỉnh giấy phép hoạt động cơ sở khám bệnh, chữa bệnh",
    (
        "ĐƠN ĐỀ NGHỊ CẤP ĐIỀU CHỈNH GIẤY PHÉP HOẠT ĐỘNG (MẪU 02)",
        "GIẤY PHÉP HOẠT ĐỘNG",
        "QUYẾT ĐỊNH CỦA SỞ Y TẾ",
        "BẢN KÊ KHAI CƠ SỞ VẬT CHẤT, THIẾT BỊ, NHÂN SỰ",
        "QUYẾT ĐỊNH TỔ CHỨC LẠI / ĐỔI TÊN",
    ),
)
