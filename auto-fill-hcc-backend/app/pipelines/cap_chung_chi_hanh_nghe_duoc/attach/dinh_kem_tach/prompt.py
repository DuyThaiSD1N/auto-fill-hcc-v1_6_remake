"""Prompt chia giấy tờ theo trang khi TÁCH đính kèm cấp Chứng chỉ hành nghề dược (1.014092).

Khung chung của ATTP Bộ Y tế 1.013855 (``build_system_prompt``); thủ tục này chỉ khai tên hồ sơ và tiêu đề các giấy hay
gặp. Lượt chia không phân loại — dòng của từng giấy do planner không tách quyết định.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import (  # noqa: F401
    build_system_prompt,
    build_user_prompt,
)

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp Chứng chỉ hành nghề dược",
    (
        "ĐƠN ĐỀ NGHỊ CẤP CHỨNG CHỈ HÀNH NGHỀ DƯỢC",
        "BẰNG TỐT NGHIỆP / VĂN BẰNG CHUYÊN MÔN",
        "GIẤY CÔNG NHẬN TƯƠNG ĐƯƠNG",
        "PHIẾU LÝ LỊCH TƯ PHÁP",
        "GIẤY KHÁM SỨC KHỎE",
        "GIẤY XÁC NHẬN THỜI GIAN THỰC HÀNH",
        "GIẤY XÁC NHẬN HOÀN THÀNH CHƯƠNG TRÌNH ĐÀO TẠO, CẬP NHẬT KIẾN THỨC CHUYÊN MÔN VỀ DƯỢC",
    ),
)
