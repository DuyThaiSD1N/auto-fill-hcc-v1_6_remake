"""Prompt chia giấy tờ theo trang khi TÁCH đính kèm thực hiện trợ cấp xã hội và nhận chăm sóc, nuôi dưỡng hằng tháng
(1.116909, NĐ 335/2026/NĐ-CP).

Khung chung của ATTP Bộ Y tế 1.013855 (``build_system_prompt``); thủ tục này chỉ khai tên hồ sơ và tiêu đề các giấy hay
gặp. Lượt chia không phân loại — dòng của từng giấy do planner không tách quyết định.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import (  # noqa: F401
    build_system_prompt,
    build_user_prompt,
)

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị trợ cấp xã hội, nhận chăm sóc, nuôi dưỡng và hỗ trợ kinh phí nhận chăm sóc, nuôi dưỡng hằng tháng",
    (
        "TỜ KHAI ĐỀ NGHỊ TRỢ CẤP XÃ HỘI, TRỢ CẤP HƯU TRÍ XÃ HỘI (MẪU SỐ 01)",
        "TỜ KHAI NHẬN CHĂM SÓC, NUÔI DƯỠNG (MẪU SỐ 02)",
        "GIẤY XÁC NHẬN KHUYẾT TẬT",
        "GIẤY KHAI SINH / TRÍCH LỤC KHAI SINH",
        "GIẤY XÁC NHẬN THÔNG TIN VỀ CƯ TRÚ",
        "GIẤY ĐỀ NGHỊ ỦY QUYỀN CHI TRẢ AN SINH XÃ HỘI",
    ),
)
