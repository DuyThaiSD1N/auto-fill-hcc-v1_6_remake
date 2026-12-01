"""Prompt chia giấy tờ theo trang khi TÁCH đính kèm cấp lại giấy phép hành nghề được cấp trước ngày 01/01/2024.

Khung chung của ATTP Bộ Y tế 1.013855 (``build_system_prompt``); thủ tục này chỉ khai tên hồ sơ và tiêu đề các giấy hay
gặp. Lượt chia không phân loại — dòng của từng giấy do planner không tách quyết định.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import (  # noqa: F401
    build_system_prompt,
    build_user_prompt,
)

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp lại giấy phép hành nghề khám bệnh, chữa bệnh",
    (
        "ĐƠN ĐỀ NGHỊ (MẪU 08 PHỤ LỤC I)",
        "CHỨNG CHỈ / GIẤY PHÉP HÀNH NGHỀ",
        "GIẤY KHÁM SỨC KHỎE",
        "KẾT QUẢ ĐÁNH GIÁ NĂNG LỰC",
        "SƠ YẾU LÝ LỊCH TỰ THUẬT (MẪU 09)",
        "GIẤY XÁC NHẬN HOÀN THÀNH QUÁ TRÌNH THỰC HÀNH (MẪU 07)",
        "QUYẾT ĐỊNH THU HỒI GIẤY PHÉP HÀNH NGHỀ",
    ),
)
