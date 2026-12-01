"""Prompt chia giấy tờ theo trang khi TÁCH đính kèm cấp, cấp lại, chuyển đổi GCNKNCM, CCCM.

Khung chung của ATTP Bộ Y tế 1.013855 (``build_system_prompt``); thủ tục này chỉ khai tên hồ sơ và tiêu đề các giấy hay
gặp. Lượt chia không phân loại — dòng của từng giấy do planner không tách quyết định.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import (  # noqa: F401
    build_system_prompt,
    build_user_prompt,
)

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp, cấp lại, chuyển đổi Giấy chứng nhận khả năng chuyên môn, Chứng chỉ chuyên môn",
    (
        "ĐƠN ĐỀ NGHỊ",
        "GIẤY CHỨNG NHẬN SỨC KHỎE",
        "GIẤY CHỨNG NHẬN KHẢ NĂNG CHUYÊN MÔN THUYỀN TRƯỞNG / MÁY TRƯỞNG",
        "CHỨNG CHỈ CHUYÊN MÔN",
        "VĂN BẰNG / CHỨNG CHỈ ĐÀO TẠO",
    ),
)
