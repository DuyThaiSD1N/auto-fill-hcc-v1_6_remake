"""Prompt chia giấy tờ theo trang khi TÁCH đính kèm xác định mức độ khuyết tật (1.001699).

Khung chung của ATTP Bộ Y tế 1.013855 (``build_system_prompt``); thủ tục này chỉ khai tên hồ sơ và tiêu đề các giấy hay
gặp. Lượt chia không phân loại — ô của từng giấy do planner không tách quyết định.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import (  # noqa: F401
    build_system_prompt,
    build_user_prompt,
)

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị xác định, xác định lại mức độ khuyết tật và cấp Giấy xác nhận khuyết tật",
    (
        "ĐƠN ĐỀ NGHỊ XÁC ĐỊNH, XÁC ĐỊNH LẠI MỨC ĐỘ KHUYẾT TẬT VÀ CẤP GIẤY XÁC NHẬN KHUYẾT TẬT",
        "TÓM TẮT BỆNH ÁN",
        "GIẤY RA VIỆN",
        "GIẤY KHÁM BỆNH / PHIẾU KHÁM",
        "GIẤY CHỨNG NHẬN PHẪU THUẬT",
        "BIÊN BẢN / KẾT LUẬN GIÁM ĐỊNH Y KHOA",
        "GIẤY XÁC NHẬN KHUYẾT TẬT",
    ),
)
